"""Caption Worker: Faster-Whisper word-level timestamps, Shorts-grade ASS karaoke captions, and editable sync."""

from datetime import datetime, timezone
import difflib
import hashlib
import logging
import os
import re
import shutil
import subprocess
import time
from typing import Any

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.formats import get_format_profile
from app.cost.engine import CostEngine
from app.db.models import AgentRun, AssetRights, ChannelProfile, MediaAsset, Production, ScriptVersion
from app.providers.storage_r2 import get_storage_provider
from app.workers.niche_blueprint import get_channel_niche_blueprint

logger = logging.getLogger("ytbat.caption_worker")

# YouTube Shorts safe-zone ASS defaults (1080x1920 canvas; MarginV=340 clears bottom Shorts UI)
DEFAULT_ASS_FONT = "Liberation Sans"
DEFAULT_ASS_FONT_SIZE = 72
DEFAULT_ASS_MARGIN_V = 340
DEFAULT_ASS_MARGIN_LR = 120
ACTIVE_WORD_COLOR_BGR = "&H0015CCFF&"  # Vibrant amber-gold highlight in ASS BGR format
BASE_WORD_COLOR_BGR = "&H00FFFFFF&"

# Per-PID cold-start flag so rolling ETA ranges exclude one-time Faster-Whisper model loads
_WHISPER_WEIGHTS_LOADED: bool = False


def format_srt_timestamp(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3600000)
    mins, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def build_srt_from_segments(segments: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for idx, seg in enumerate(segments, start=1):
        start = format_srt_timestamp(float(seg["start"]))
        end = format_srt_timestamp(float(seg["end"]))
        text = str(seg["text"]).strip()
        lines.append(f"{idx}\n{start} --> {end}\n{text}\n")
    return "\n".join(lines)


def parse_srt_timestamp(ts: str) -> float:
    hms, ms = ts.strip().replace(".", ",").split(",")
    hrs, mins, secs = [int(p) for p in hms.split(":")]
    return round(hrs * 3600 + mins * 60 + secs + int(ms) / 1000.0, 3)


def parse_srt_to_segments(srt_text: str) -> list[dict[str, Any]]:
    segments: list[dict[str, Any]] = []
    blocks = [b.strip() for b in srt_text.strip().split("\n\n") if b.strip()]
    for block in blocks:
        lines = [line.rstrip() for line in block.splitlines() if line.strip()]
        if len(lines) >= 3 and "-->" in lines[1]:
            start_s, end_s = [p.strip() for p in lines[1].split("-->", 1)]
            segments.append(
                {
                    "start": parse_srt_timestamp(start_s),
                    "end": parse_srt_timestamp(end_s),
                    "text": " ".join(lines[2:]),
                }
            )
    return segments


def format_ass_timestamp(seconds: float) -> str:
    cs_total = max(0, int(round(seconds * 100)))
    hrs, rem = divmod(cs_total, 360000)
    mins, rem = divmod(rem, 6000)
    secs, cs = divmod(rem, 100)
    return f"{hrs:d}:{mins:02d}:{secs:02d}.{cs:02d}"


def parse_ass_timestamp(ts: str) -> float:
    hms, cs = ts.strip().split(".")
    hrs, mins, secs = [int(p) for p in hms.split(":")]
    return round(hrs * 3600 + mins * 60 + secs + int(cs) / 100.0, 3)


def _clean_ass_text(text: str) -> str:
    cleaned = re.sub(r"[{}]", "", str(text))
    cleaned = re.sub(r"\s+", " ", cleaned.replace("\\", " ")).strip()
    return cleaned


def synthesize_word_timings(text: str, start: float, end: float) -> list[dict[str, Any]]:
    """Distribute start..end proportionally across words by character weight."""
    tokens = [t for t in _clean_ass_text(text).split(" ") if t]
    if not tokens:
        return []
    safe_start = max(0.0, float(start))
    safe_end = max(safe_start + 0.15, float(end))
    total_span = safe_end - safe_start
    weights = [max(2, len(re.sub(r"[^\w]", "", tok))) for tok in tokens]
    weight_sum = sum(weights) or len(tokens)

    words: list[dict[str, Any]] = []
    cursor = safe_start
    for idx, (tok, w) in enumerate(zip(tokens, weights)):
        w_end = safe_end if idx == len(tokens) - 1 else min(safe_end, cursor + total_span * (w / weight_sum))
        w_end = max(cursor + 0.05, w_end)
        words.append({"word": tok, "start": round(cursor, 3), "end": round(w_end, 3)})
        cursor = w_end
    return words


def align_whisper_words_to_script(
    whisper_words: list[dict[str, Any]],
    script_text: str,
    similarity_threshold: float = 0.68,
) -> list[dict[str, Any]]:
    """Snap phonetically misheard Faster-Whisper tokens (e.g. 'wailing' -> 'whaling') to canonical script spelling.

    Preserves Whisper's exact word-level start/end timestamps and only substitutes high-similarity matches.
    """
    if not whisper_words or not (script_text or "").strip():
        return whisper_words

    script_tokens = [tok for tok in re.findall(r"\S+", script_text) if re.search(r"[A-Za-z0-9]", tok)]
    if not script_tokens:
        return whisper_words

    def _norm(tok: str) -> str:
        return re.sub(r"[^a-z0-9]", "", tok.lower())

    w_norms = [_norm(str(w.get("word", ""))) for w in whisper_words]
    s_norms = [_norm(tok) for tok in script_tokens]

    aligned = [dict(w) for w in whisper_words]
    matcher = difflib.SequenceMatcher(a=w_norms, b=s_norms, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                src_tok = script_tokens[j1 + offset]
                # Preserve exact capitalization & punctuation from script
                aligned[i1 + offset]["word"] = src_tok
        elif tag == "replace" and (i2 - i1) == (j2 - j1):
            for offset in range(i2 - i1):
                wn = w_norms[i1 + offset]
                sn = s_norms[j1 + offset]
                if not wn or not sn:
                    continue
                ratio = difflib.SequenceMatcher(a=wn, b=sn).ratio()
                if ratio >= similarity_threshold:
                    aligned[i1 + offset]["word"] = script_tokens[j1 + offset]
    return aligned


def build_word_beats(
    words: list[dict[str, Any]],
    max_words: int = 3,
    max_chars: int = 24,
) -> list[dict[str, Any]]:
    """Chunk word-level timestamps into tight 2-4 word Shorts beats for high visual retention."""
    cleaned_words: list[dict[str, Any]] = []
    for item in words:
        tok = _clean_ass_text(str(item.get("word", "")))
        if not tok:
            continue
        w_start = max(0.0, float(item.get("start", 0.0)))
        w_end = max(w_start + 0.06, float(item.get("end", w_start + 0.25)))
        if cleaned_words and (tok in {".", ",", "?", "!", ";", ":"} or re.fullmatch(r"\.[A-Za-z]+\.?", tok)):
            cleaned_words[-1]["word"] = f"{cleaned_words[-1]['word']}{tok}"
            cleaned_words[-1]["end"] = max(cleaned_words[-1]["end"], round(w_end, 3))
            continue
        cleaned_words.append({"word": tok, "start": round(w_start, 3), "end": round(w_end, 3)})

    if not cleaned_words:
        return []

    beats: list[dict[str, Any]] = []
    buf: list[dict[str, Any]] = []
    buf_chars = 0

    def _flush() -> None:
        nonlocal buf, buf_chars
        if not buf:
            return
        beats.append(
            {
                "start": buf[0]["start"],
                "end": max(buf[-1]["end"], buf[0]["start"] + 0.12),
                "text": " ".join(w["word"] for w in buf),
                "words": list(buf),
            }
        )
        buf = []
        buf_chars = 0

    for w in cleaned_words:
        word_len = len(w["word"])
        projected = buf_chars + (1 if buf else 0) + word_len
        # Break before adding if beat already has >= 2 words and would overflow safe width
        if buf and (len(buf) >= max_words or (len(buf) >= 2 and projected > max_chars)):
            _flush()
        buf.append(w)
        buf_chars = buf_chars + (1 if len(buf) > 1 else 0) + word_len
        # Break cleanly on sentence/clause punctuation once we have at least 2 words
        if len(buf) >= 2 and w["word"][-1] in ".?!;:":
            _flush()

    _flush()

    # Merge a dangling single-word tail into previous beat if short enough
    if len(beats) >= 2 and len(beats[-1]["words"]) == 1:
        prev = beats[-2]
        tail = beats[-1]
        if len(prev["words"]) <= max_words and len(prev["text"]) + 1 + len(tail["text"]) <= max_chars + 6:
            merged_words = prev["words"] + tail["words"]
            beats[-2] = {
                "start": merged_words[0]["start"],
                "end": merged_words[-1]["end"],
                "text": " ".join(w["word"] for w in merged_words),
                "words": merged_words,
            }
            beats.pop()

    return beats


def build_ass_from_segments(
    segments: list[dict[str, Any]],
    font_name: str = DEFAULT_ASS_FONT,
    font_size: int = DEFAULT_ASS_FONT_SIZE,
    margin_v: int = DEFAULT_ASS_MARGIN_V,
    margin_lr: int = DEFAULT_ASS_MARGIN_LR,
    border_style: int = 1,
    outline: int = 6,
    back_colour_bgr: str = "&H96000000&",
    highlight_color_bgr: str = ACTIVE_WORD_COLOR_BGR,
    uppercase: bool = False,
    play_res_x: int = 1080,
    play_res_y: int = 1920,
) -> str:
    """Build aspect-aware .ass subtitles with active-word highlight and UI safe-zone positioning."""
    shadow = 0 if border_style == 3 else 3
    header = "\n".join(
        [
            "[Script Info]",
            "Title: YouTube Automation Studio Captions",
            "ScriptType: v4.00+",
            f"PlayResX: {int(play_res_x)}",
            f"PlayResY: {int(play_res_y)}",
            "WrapStyle: 2",
            "ScaledBorderAndShadow: yes",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            (
                f"Style: ShortsCaption,{font_name},{font_size},{BASE_WORD_COLOR_BGR},"
                f"{highlight_color_bgr},&H00000000,{back_colour_bgr},-1,0,0,0,100,100,1,0,{border_style},{outline},{shadow},2,"
                f"{margin_lr},{margin_lr},{margin_v},1"
            ),
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )

    event_lines: list[str] = []
    for seg in segments:
        raw_seg_text = _clean_ass_text(str(seg.get("text", "")))
        clean_text = raw_seg_text.upper() if uppercase else raw_seg_text
        if not clean_text:
            continue
        seg_start = max(0.0, float(seg.get("start", 0.0)))
        seg_end = max(seg_start + 0.15, float(seg.get("end", seg_start + 1.0)))

        # Canonical beat comment (ignored by libass renderer, enables lossless round-trip editing in /review)
        event_lines.append(
            f"Comment: 0,{format_ass_timestamp(seg_start)},{format_ass_timestamp(seg_end)},ShortsCaption,,0,0,0,BEAT,{clean_text}"
        )

        raw_words = seg.get("words")
        if isinstance(raw_words, list) and raw_words and " ".join(
            _clean_ass_text(str(w.get("word", ""))) for w in raw_words
        ) == raw_seg_text:
            words = raw_words
        else:
            words = synthesize_word_timings(clean_text, seg_start, seg_end)

        if not words:
            event_lines.append(
                f"Dialogue: 0,{format_ass_timestamp(seg_start)},{format_ass_timestamp(seg_end)},ShortsCaption,,0,0,0,,{clean_text}"
            )
            continue

        for active_idx, active_word in enumerate(words):
            w_start = max(seg_start, float(active_word["start"]))
            if active_idx < len(words) - 1:
                next_start = float(words[active_idx + 1]["start"])
                w_end = max(w_start + 0.04, min(seg_end, next_start))
            else:
                w_end = max(w_start + 0.04, seg_end)

            parts: list[str] = []
            for idx, w in enumerate(words):
                tok = _clean_ass_text(str(w["word"]))
                if uppercase:
                    tok = tok.upper()
                if idx == active_idx:
                    parts.append(f"{{\\c{highlight_color_bgr}\\fscx108\\fscy108}}{tok}{{\\c{BASE_WORD_COLOR_BGR}\\fscx100\\fscy100}}")
                else:
                    parts.append(tok)
            rendered = " ".join(parts)
            event_lines.append(
                f"Dialogue: 0,{format_ass_timestamp(w_start)},{format_ass_timestamp(w_end)},ShortsCaption,,0,0,0,,{rendered}"
            )

    return header + "\n" + "\n".join(event_lines) + "\n"


def parse_ass_to_segments(ass_text: str) -> list[dict[str, Any]]:
    """Parse canonical beat segments from a Shorts .ass subtitle file."""
    beat_segments: list[dict[str, Any]] = []
    dialogue_fallback: list[dict[str, Any]] = []

    for line in ass_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("Comment:"):
            fields = stripped[len("Comment:") :].strip().split(",", 9)
            if len(fields) == 10 and fields[8].strip() == "BEAT":
                beat_segments.append(
                    {
                        "start": parse_ass_timestamp(fields[1]),
                        "end": parse_ass_timestamp(fields[2]),
                        "text": fields[9].strip(),
                    }
                )
        elif stripped.startswith("Dialogue:"):
            fields = stripped[len("Dialogue:") :].strip().split(",", 9)
            if len(fields) == 10:
                plain = re.sub(r"\{[^}]*\}", "", fields[9]).strip()
                dialogue_fallback.append(
                    {
                        "start": parse_ass_timestamp(fields[1]),
                        "end": parse_ass_timestamp(fields[2]),
                        "text": plain,
                    }
                )

    return beat_segments if beat_segments else dialogue_fallback


def parse_captions_to_segments(raw_text: str) -> list[dict[str, Any]]:
    """Auto-detect .ass or .srt subtitle text and parse into editable beat segments."""
    if "[Script Info]" in raw_text or "[Events]" in raw_text:
        return parse_ass_to_segments(raw_text)
    return parse_srt_to_segments(raw_text)


class CaptionWorker:
    """Generates word-timed Shorts-grade .ass captions locally via Faster-Whisper or deterministic pacing."""

    worker_name = "caption_worker"

    def __init__(self, db: Session, settings: Settings | None = None):
        self.db = db
        self.settings = settings or get_settings()
        self.storage = get_storage_provider(self.settings)

    def _align_from_script(
        self,
        script: ScriptVersion,
        total_duration: float,
        max_words: int = 3,
        max_chars: int = 24,
    ) -> list[dict[str, Any]]:
        words = synthesize_word_timings(script.full_narration, 0.0, max(1.0, total_duration))
        if not words:
            return []
        return build_word_beats(words, max_words=max_words, max_chars=max_chars)

    def _decode_audio_pcm_16k(self, audio_path: str):
        """Decode audio to 16kHz mono float32 PCM via FFmpeg, bypassing PyAV version drift in faster-whisper."""
        if shutil.which(self.settings.ffmpeg_bin) is None:
            return None
        try:
            import numpy as np
        except ImportError:
            return None
        proc = subprocess.run(
            [
                self.settings.ffmpeg_bin,
                "-v",
                "error",
                "-i",
                audio_path,
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "f32le",
                "pipe:1",
            ],
            check=True,
            capture_output=True,
        )
        if not proc.stdout:
            return None
        return np.frombuffer(proc.stdout, dtype=np.float32).copy()

    def generate_captions(
        self,
        production: Production,
        script: ScriptVersion,
        audio_asset: MediaAsset,
        use_faster_whisper: bool = True,
        style_overrides: dict[str, Any] | None = None,
    ) -> tuple[MediaAsset, list[dict[str, Any]]]:
        global _WHISPER_WEIGHTS_LOADED
        run_t0 = time.monotonic()
        fmt = get_format_profile(getattr(production, "output_format", "shorts_9x16"))
        is_cold = bool(use_faster_whisper and not _WHISPER_WEIGHTS_LOADED)
        run = AgentRun(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            worker_name=self.worker_name,
            stage="CAPTIONING",
            provider="local_faster_whisper",
            model=self.settings.faster_whisper_model,
            status="running",
            input_summary={
                "audio_asset_id": str(audio_asset.id),
                "audio_duration_sec": float(audio_asset.duration_sec or 0),
                "output_format": getattr(production, "output_format", "shorts_9x16"),
                "render_mode": "faster_whisper" if use_faster_whisper else "script_forced_alignment",
                "is_cold_start": is_cold,
                "host_profile": {"cpu_count": os.cpu_count() or 1},
            },
        )
        self.db.add(run)
        self.db.commit()

        segments: list[dict[str, Any]] = []
        engine_used = "script_forced_alignment"
        fallback_reason: str | None = None
        try:
            audio_path = self.storage.get_local_path(audio_asset.storage_key)
            if use_faster_whisper:
                try:
                    from faster_whisper import WhisperModel

                    model = WhisperModel(
                        self.settings.faster_whisper_model,
                        device=self.settings.faster_whisper_device,
                        compute_type="int8",
                    )
                    _WHISPER_WEIGHTS_LOADED = True
                    audio_input = self._decode_audio_pcm_16k(audio_path)
                    transcribe_target = audio_input if audio_input is not None else audio_path
                    script_prompt = (script.full_narration or "").strip()[:600] or None
                    fw_segments, _info = model.transcribe(
                        transcribe_target,
                        word_timestamps=True,
                        initial_prompt=script_prompt,
                    )
                    collected_words: list[dict[str, Any]] = []
                    for seg in fw_segments:
                        seg_words = getattr(seg, "words", None) or []
                        if seg_words:
                            for w in seg_words:
                                tok = str(getattr(w, "word", "")).strip()
                                if tok:
                                    collected_words.append(
                                        {
                                            "word": tok,
                                            "start": float(getattr(w, "start", seg.start)),
                                            "end": float(getattr(w, "end", seg.end)),
                                        }
                                    )
                        elif seg.text.strip():
                            collected_words.extend(
                                synthesize_word_timings(seg.text.strip(), float(seg.start), float(seg.end))
                            )
                    if collected_words:
                        collected_words = align_whisper_words_to_script(
                            collected_words,
                            script.full_narration or "",
                        )
                        segments = build_word_beats(
                            collected_words,
                            max_words=fmt.caption_max_words,
                            max_chars=fmt.caption_max_chars,
                        )
                        engine_used = "faster_whisper_script_aligned"
                except Exception as fw_exc:
                    fallback_reason = f"{type(fw_exc).__name__}: {str(fw_exc)[:240]}"
                    logger.warning(
                        "Faster-Whisper failed for production %s (%s); falling back to script_forced_alignment.",
                        production.id,
                        fallback_reason,
                    )
                    segments = []

            if not segments:
                total_dur = float(audio_asset.duration_sec or script.estimated_duration_sec or 45.0)
                segments = self._align_from_script(
                    script,
                    total_dur,
                    max_words=fmt.caption_max_words,
                    max_chars=fmt.caption_max_chars,
                )

            fmt = get_format_profile(getattr(production, "output_format", "shorts_9x16"))
            channel = self.db.get(ChannelProfile, production.channel_id) if production.channel_id else None
            bp_caption = get_channel_niche_blueprint(channel)["caption_style"]
            ovr = style_overrides or {}
            font_name = str(ovr.get("font_name") or DEFAULT_ASS_FONT)
            font_size = int(ovr.get("font_size") or fmt.ass_font_size)
            margin_v = int(ovr.get("margin_v") or fmt.ass_margin_v)
            margin_lr = int(ovr.get("margin_lr") or fmt.ass_margin_lr)
            border_style = int(ovr.get("border_style") or 1)
            outline = int(ovr.get("outline") or 6)
            back_colour = str(ovr.get("back_colour_bgr") or "&H96000000&")
            highlight_colour = str(ovr.get("highlight_color_bgr") or bp_caption.get("highlight_color_bgr") or ACTIVE_WORD_COLOR_BGR)
            uppercase = bool(ovr["uppercase"]) if "uppercase" in ovr else bool(bp_caption.get("uppercase", False))

            ass_text = build_ass_from_segments(
                segments,
                font_name=font_name,
                font_size=font_size,
                margin_v=margin_v,
                margin_lr=margin_lr,
                border_style=border_style,
                outline=outline,
                back_colour_bgr=back_colour,
                highlight_color_bgr=highlight_colour,
                uppercase=uppercase,
                play_res_x=fmt.width,
                play_res_y=fmt.height,
            )
            ass_bytes = ass_text.encode("utf-8")

            rights = AssetRights(
                owner_user_id=production.owner_user_id,
                source_type="channel_owned",
                licensor_name="local_caption_worker",
                license_name="Generated from channel-owned script",
                commercial_use_allowed=True,
                verified_by_owner=True,
            )
            self.db.add(rights)
            self.db.flush()

            storage_key = f"productions/{production.id}/captions/captions_v{script.version_number}.ass"
            self.storage.save_bytes(storage_key, ass_bytes, content_type="text/x-ssa")

            cap_asset = MediaAsset(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                rights_id=rights.id,
                asset_type="captions_ass",
                storage_backend=self.storage.backend_name,
                storage_key=storage_key,
                mime_type="text/x-ssa",
                file_size_bytes=len(ass_bytes),
                duration_sec=audio_asset.duration_sec,
                sha256=hashlib.sha256(ass_bytes).hexdigest(),
                provider="local_faster_whisper",
                model=engine_used,
                is_intermediate=False,
                ffprobe_metadata={
                    "format": "ass",
                    "beat_count": len(segments),
                    "safe_zone_margin_v": DEFAULT_ASS_MARGIN_V,
                    "font_name": DEFAULT_ASS_FONT,
                },
            )
            self.db.add(cap_asset)
            self.db.flush()
            production.captions_asset_id = cap_asset.id

            CostEngine(self.db, self.settings).record_usage(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                provider="local_faster_whisper",
                model=self.settings.faster_whisper_model,
                operation_type="transcription",
                usage_units=float(audio_asset.duration_sec or 0),
                unit_type="audio_second",
                estimated_cost_usd=0.0,
                actual_cost_usd=0.0,
                credit_bucket="free_tier",
                is_estimated=False,
            )

            run.status = "completed"
            run.completed_at = datetime.now(timezone.utc)
            run.duration_ms = int(round((time.monotonic() - run_t0) * 1000))
            run.output_summary = {
                "engine": engine_used,
                "format": "ass",
                "segment_count": len(segments),
                "asset_id": str(cap_asset.id),
                "fallback_reason": fallback_reason,
            }
            self.db.commit()
            self.db.refresh(cap_asset)
            return cap_asset, segments
        except Exception as exc:
            run.status = "failed"
            run.completed_at = datetime.now(timezone.utc)
            run.error_message = str(exc)
            self.db.commit()
            raise

    def update_captions_text(self, production: Production, segments: list[dict[str, Any]]) -> MediaAsset:
        """Allow owner to edit caption text/timing prior to final render or upload, re-compiling styled .ass."""
        fmt = get_format_profile(getattr(production, "output_format", "shorts_9x16"))
        ass_bytes = build_ass_from_segments(
            segments,
            font_size=fmt.ass_font_size,
            margin_v=fmt.ass_margin_v,
            margin_lr=fmt.ass_margin_lr,
            play_res_x=fmt.width,
            play_res_y=fmt.height,
        ).encode("utf-8")
        if production.captions_asset_id:
            existing = self.db.get(MediaAsset, production.captions_asset_id)
            if existing is not None:
                key = existing.storage_key
                if not key.endswith(".ass"):
                    key = f"productions/{production.id}/captions/captions_edited.ass"
                    existing.storage_key = key
                self.storage.save_bytes(key, ass_bytes, content_type="text/x-ssa")
                existing.asset_type = "captions_ass"
                existing.mime_type = "text/x-ssa"
                existing.file_size_bytes = len(ass_bytes)
                existing.sha256 = hashlib.sha256(ass_bytes).hexdigest()
                existing.ffprobe_metadata = {
                    "format": "ass",
                    "beat_count": len(segments),
                    "safe_zone_margin_v": DEFAULT_ASS_MARGIN_V,
                    "font_name": DEFAULT_ASS_FONT,
                }
                self.db.commit()
                self.db.refresh(existing)
                return existing

        rights = AssetRights(
            owner_user_id=production.owner_user_id,
            source_type="channel_owned",
            license_name="Owner-edited captions",
            commercial_use_allowed=True,
            verified_by_owner=True,
        )
        self.db.add(rights)
        self.db.flush()
        key = f"productions/{production.id}/captions/captions_edited.ass"
        self.storage.save_bytes(key, ass_bytes, content_type="text/x-ssa")
        asset = MediaAsset(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            rights_id=rights.id,
            asset_type="captions_ass",
            storage_backend=self.storage.backend_name,
            storage_key=key,
            mime_type="text/x-ssa",
            file_size_bytes=len(ass_bytes),
            sha256=hashlib.sha256(ass_bytes).hexdigest(),
            is_intermediate=False,
            ffprobe_metadata={
                "format": "ass",
                "beat_count": len(segments),
                "safe_zone_margin_v": DEFAULT_ASS_MARGIN_V,
                "font_name": DEFAULT_ASS_FONT,
            },
        )
        self.db.add(asset)
        self.db.flush()
        production.captions_asset_id = asset.id
        self.db.commit()
        return asset

    def restyle_existing_captions(
        self,
        production: Production,
        style_overrides: dict[str, Any],
    ) -> MediaAsset | None:
        """Re-compile existing captions with adaptive luminance/safe-zone styling without re-running ASR."""
        if not production.captions_asset_id:
            return None
        existing = self.db.get(MediaAsset, production.captions_asset_id)
        if existing is None:
            return None
        try:
            raw_text = self.storage.read_bytes(existing.storage_key).decode("utf-8")
        except Exception:
            return None
        segments = parse_captions_to_segments(raw_text)
        if not segments:
            return None

        fmt = get_format_profile(getattr(production, "output_format", "shorts_9x16"))
        ass_bytes = build_ass_from_segments(
            segments,
            font_name=str(style_overrides.get("font_name") or DEFAULT_ASS_FONT),
            font_size=int(style_overrides.get("font_size") or fmt.ass_font_size),
            margin_v=int(style_overrides.get("margin_v") or fmt.ass_margin_v),
            margin_lr=int(style_overrides.get("margin_lr") or fmt.ass_margin_lr),
            border_style=int(style_overrides.get("border_style") or 1),
            outline=int(style_overrides.get("outline") or 6),
            back_colour_bgr=str(style_overrides.get("back_colour_bgr") or "&H96000000&"),
            play_res_x=fmt.width,
            play_res_y=fmt.height,
        ).encode("utf-8")

        key = existing.storage_key
        if not key.endswith(".ass"):
            key = f"productions/{production.id}/captions/captions_styled.ass"
            existing.storage_key = key
        self.storage.save_bytes(key, ass_bytes, content_type="text/x-ssa")
        existing.asset_type = "captions_ass"
        existing.mime_type = "text/x-ssa"
        existing.file_size_bytes = len(ass_bytes)
        existing.sha256 = hashlib.sha256(ass_bytes).hexdigest()
        existing.ffprobe_metadata = {
            "format": "ass",
            "beat_count": len(segments),
            "safe_zone_margin_v": int(style_overrides.get("margin_v") or DEFAULT_ASS_MARGIN_V),
            "border_style": int(style_overrides.get("border_style") or 1),
            "font_name": str(style_overrides.get("font_name") or DEFAULT_ASS_FONT),
        }
        self.db.commit()
        self.db.refresh(existing)
        return existing

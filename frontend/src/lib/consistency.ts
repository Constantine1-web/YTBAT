/**
 * Niche-aware Script-to-Clip Consistency Engine (frontend read-only analyzer).
 *
 * Combines existing backend Gemini Vision alignment scores (`visual_alignment`),
 * watermark/clutter flags, asset origin tiers, lexical script-to-prompt overlap,
 * and cross-scene sequence coherence against the active channel's niche rubric.
 *
 * NOTE: Does NOT call external APIs or modify backend state.
 */

import type { ChannelProfile } from "./types";

export type NicheRubricKey =
  | "vox_editorial"
  | "voxel_3d"
  | "documentary"
  | "science_data"
  | "general";

export type ConsistencyVerdict = "aligned" | "review" | "mismatch" | "pending";

export interface NicheRubric {
  key: NicheRubricKey;
  label: string;
  description: string;
  prefersOriginalVisuals: boolean;
  minAlignedScore: number;
  idealTreatments: string[];
  expectations: string[];
}

export interface SceneConsistencyResult {
  sceneId: string;
  sceneNumber: number;
  verdict: ConsistencyVerdict;
  compositeScore: number | null;
  visionScore: number | null;
  lexicalScore: number;
  nicheFitScore: number;
  hasClutter: boolean;
  isFallbackCard: boolean;
  isStockClip: boolean;
  missingAsset: boolean;
  overlapKeywords: string[];
  missingKeywords: string[];
  reasons: string[];
  suggestedAction: "Keep" | "Swap Visual" | "Regenerate Scene" | "Tighten Prompt" | "Wait for Render";
}

export interface ProductionConsistencyReport {
  rubric: NicheRubric;
  overallScore: number | null;
  alignedCount: number;
  reviewCount: number;
  mismatchCount: number;
  pendingCount: number;
  fallbackCount: number;
  clutterCount: number;
  sourceMix: {
    aiGenerated: number;
    stock: number;
    fallbackCard: number;
    uploaded: number;
    missing: number;
  };
  crossSceneWarnings: string[];
  scenes: SceneConsistencyResult[];
  flaggedScenes: SceneConsistencyResult[];
}

const STOPWORDS = new Set([
  "about", "above", "across", "after", "again", "against", "along", "also", "always",
  "among", "around", "because", "before", "behind", "below", "between", "both", "could",
  "does", "doing", "down", "during", "each", "either", "even", "every", "first", "from",
  "have", "having", "here", "into", "just", "know", "like", "make", "many", "more", "most",
  "much", "must", "need", "never", "next", "only", "other", "over", "really", "same",
  "should", "since", "some", "still", "such", "take", "than", "that", "their", "them",
  "then", "there", "these", "they", "thing", "think", "this", "those", "through", "time",
  "under", "until", "very", "want", "well", "were", "what", "when", "where", "which",
  "while", "will", "with", "within", "without", "would", "your", "actually", "literally",
]);

function extractKeywords(text: string): string[] {
  const words = (text || "")
    .toLowerCase()
    .replace(/[^a-z0-9\s-]/g, " ")
    .split(/\s+/)
    .map((w) => w.replace(/^-+|-+$/g, ""))
    .filter((w) => w.length >= 4 && !STOPWORDS.has(w));
  return Array.from(new Set(words));
}

export function detectNicheRubric(
  channel?: Partial<ChannelProfile> | null,
  workingTopic = ""
): NicheRubric {
  const hay = `${channel?.niche || ""} ${channel?.visual_style_guide || ""} ${channel?.editorial_direction || ""} ${workingTopic}`.toLowerCase();

  if (/(voxel|blocky|minecraft|isometric cube|3d voxel)/.test(hay)) {
    return {
      key: "voxel_3d",
      label: "3D Voxel Studio",
      description: "Checks that every scene preserves stylized 3D voxel geometry and matches spoken actions without flat stock drift.",
      prefersOriginalVisuals: true,
      minAlignedScore: 72,
      idealTreatments: ["ai_video", "ai_image", "motion_graphic"],
      expectations: [
        "Stylized 3D voxel subjects matching narration",
        "No flat stock footage breaking world continuity",
        "Clean frame with zero watermark or baked clutter",
      ],
    };
  }

  if (/(vox|editorial|explainer|investigative|visual journalism|collage|map|cutaway|diagram)/.test(hay)) {
    return {
      key: "vox_editorial",
      label: "Vox Editorial Explainer",
      description: "Tailored for visual journalism: clean annotated diagrams, charts, cutaways, and direct narrative alignment.",
      prefersOriginalVisuals: true,
      minAlignedScore: 75,
      idealTreatments: ["motion_graphic", "data_viz", "animated_map", "ai_video", "ai_image"],
      expectations: [
        "Direct visual metaphor, chart, or diagram for spoken claim",
        "Original vector/animated artwork over generic stock",
        "Low text clutter & crisp Shorts safe-zone margins",
      ],
    };
  }

  if (/(science|physics|space|engineering|math|data|kurzgesagt|biology|chemistry|tech)/.test(hay)) {
    return {
      key: "science_data",
      label: "Science & Data Explainer",
      description: "Prioritizes accurate visual demonstrations, clean schematics, and clear cause-and-effect sync with narration.",
      prefersOriginalVisuals: true,
      minAlignedScore: 74,
      idealTreatments: ["data_viz", "motion_graphic", "ai_video", "ai_image"],
      expectations: [
        "Diagram or visual illustrates the exact concept spoken",
        "Minimal visual distortion or misleading text labels",
        "Consistent visual polish across consecutive beats",
      ],
    };
  }

  if (/(documentary|history|true crime|biography|war|mystery|geopolit|archive)/.test(hay)) {
    return {
      key: "documentary",
      label: "Documentary & Archive",
      description: "Balances period-authentic visuals, atmospheric B-roll, and clear narrative grounding without off-era stock.",
      prefersOriginalVisuals: false,
      minAlignedScore: 68,
      idealTreatments: ["historical_illustration", "licensed_stock", "ai_image", "ai_video", "animated_map"],
      expectations: [
        "Era- and mood-accurate imagery matching spoken timeline",
        "Zero intrusive watermarks or anachronistic stock",
        "Varied pacing across scenes (no flat card streaks)",
      ],
    };
  }

  return {
    key: "general",
    label: "Creator Standard",
    description: "Verifies each generated or sourced clip visually matches the spoken line and keeps viewers engaged.",
    prefersOriginalVisuals: false,
    minAlignedScore: 65,
    idealTreatments: ["ai_video", "ai_image", "licensed_stock", "motion_graphic"],
    expectations: [
      "Clip directly supports spoken narration beat",
      "No watermarks, unreadable text, or blank cards",
      "Balanced visual variety across the Short",
    ],
  };
}

export function evaluateSceneConsistency(
  scene: Record<string, any>,
  rubric: NicheRubric
): SceneConsistencyResult {
  const sceneId = String(scene.id || "");
  const sceneNumber = Number(scene.scene_number || 0);
  const narration = String(scene.narration_segment || "");
  const promptText = `${scene.visual_description || ""} ${scene.generation_prompt || ""} ${scene.on_screen_text || ""}`;

  const narKeys = extractKeywords(narration);
  const promptKeys = new Set(extractKeywords(promptText));

  const overlapKeywords = narKeys.filter((k) => promptKeys.has(k)).slice(0, 6);
  const missingKeywords = narKeys.filter((k) => !promptKeys.has(k)).slice(0, 5);
  const lexicalScore =
    narKeys.length === 0
      ? 70
      : Math.min(100, Math.round(35 + (overlapKeywords.length / Math.max(1, Math.min(narKeys.length, 5))) * 65));

  const tier = String(scene.visual_source_tier || "").toLowerCase();
  const provider = String(scene.asset_provider || "").toLowerCase();
  const isFallbackCard =
    tier.includes("fallback") || provider === "ffmpeg_editorial" || tier === "degraded_fallback_card";
  const isStockClip = tier.includes("stock");
  const missingAsset = !scene.selected_asset_id;

  const alignment = scene.visual_alignment || null;
  const visionScore =
    typeof alignment?.match_score === "number" ? Math.max(0, Math.min(100, Math.round(alignment.match_score))) : null;
  const hasClutter = Boolean(alignment?.has_watermark_or_text_clutter);
  const visionAligned = alignment?.aligned;

  // Niche fit score
  let nicheFitScore = 88;
  const reasons: string[] = [];

  if (missingAsset) {
    nicheFitScore = 0;
    reasons.push("No clip or visual asset generated yet.");
  } else if (isFallbackCard) {
    nicheFitScore = 30;
    reasons.push("Used a fallback editorial text card instead of custom artwork or video.");
  } else if (isStockClip && rubric.prefersOriginalVisuals) {
    nicheFitScore = 62;
    reasons.push(`Stock footage used for a ${rubric.label} channel — original visuals score higher.`);
  } else if (tier.includes("ai_generated") || provider.includes("vox") || provider.includes("svg")) {
    nicheFitScore = 94;
  }

  if (hasClutter) {
    nicheFitScore = Math.max(15, nicheFitScore - 35);
    reasons.push("Detected watermark or heavy/unreadable text clutter on frame.");
  }

  if (typeof alignment?.reason === "string" && alignment.reason.trim()) {
    reasons.push(alignment.reason.trim());
  }

  if (narKeys.length >= 3 && overlapKeywords.length === 0) {
    reasons.push(
      `Scene prompt shares few script keywords (${missingKeywords.slice(0, 3).join(", ")}) — check visual alignment.`
    );
  }

  if (missingAsset && visionScore === null) {
    return {
      sceneId,
      sceneNumber,
      verdict: "pending",
      compositeScore: null,
      visionScore: null,
      lexicalScore,
      nicheFitScore,
      hasClutter,
      isFallbackCard,
      isStockClip,
      missingAsset,
      overlapKeywords,
      missingKeywords,
      reasons,
      suggestedAction: "Wait for Render",
    };
  }

  const compositeRaw =
    visionScore !== null
      ? visionScore * 0.62 + nicheFitScore * 0.25 + lexicalScore * 0.13
      : nicheFitScore * 0.6 + lexicalScore * 0.4;
  const compositeScore = Math.max(0, Math.min(100, Math.round(compositeRaw)));

  let verdict: ConsistencyVerdict = "aligned";
  let suggestedAction: SceneConsistencyResult["suggestedAction"] = "Keep";

  if (isFallbackCard || hasClutter || visionAligned === false || compositeScore < 58) {
    verdict = "mismatch";
    suggestedAction = isStockClip ? "Swap Visual" : "Regenerate Scene";
  } else if (compositeScore < rubric.minAlignedScore || (isStockClip && rubric.prefersOriginalVisuals)) {
    verdict = "review";
    suggestedAction = overlapKeywords.length === 0 ? "Tighten Prompt" : "Swap Visual";
  }

  return {
    sceneId,
    sceneNumber,
    verdict,
    compositeScore,
    visionScore,
    lexicalScore,
    nicheFitScore,
    hasClutter,
    isFallbackCard,
    isStockClip,
    missingAsset,
    overlapKeywords,
    missingKeywords,
    reasons: reasons.length > 0 ? reasons : [`Matches ${rubric.label} expectations.`],
    suggestedAction,
  };
}

export function analyzeProductionConsistency(
  scenes: Array<Record<string, any>>,
  channel?: Partial<ChannelProfile> | null,
  workingTopic = ""
): ProductionConsistencyReport {
  const rubric = detectNicheRubric(channel, workingTopic);
  const results = scenes.map((sc) => evaluateSceneConsistency(sc, rubric));

  const sourceMix = {
    aiGenerated: 0,
    stock: 0,
    fallbackCard: 0,
    uploaded: 0,
    missing: 0,
  };

  for (const sc of scenes) {
    if (!sc.selected_asset_id) {
      sourceMix.missing += 1;
      continue;
    }
    const tier = String(sc.visual_source_tier || "").toLowerCase();
    const prov = String(sc.asset_provider || "").toLowerCase();
    if (tier.includes("fallback") || prov === "ffmpeg_editorial") sourceMix.fallbackCard += 1;
    else if (tier.includes("upload")) sourceMix.uploaded += 1;
    else if (tier.includes("stock")) sourceMix.stock += 1;
    else sourceMix.aiGenerated += 1;
  }

  // Cross-scene coherence checks
  const crossSceneWarnings: string[] = [];
  if (sourceMix.fallbackCard > 0) {
    crossSceneWarnings.push(
      `${sourceMix.fallbackCard} scene(s) fell back to plain editorial text cards instead of visual clips.`
    );
  }
  if (rubric.prefersOriginalVisuals && sourceMix.stock > 0 && sourceMix.aiGenerated > 0) {
    crossSceneWarnings.push(
      `Visual mix blends ${sourceMix.aiGenerated} original AI scene(s) with ${sourceMix.stock} stock clip(s); consider regenerating stock beats for ${rubric.label} continuity.`
    );
  }

  let repeatRun = 1;
  let maxRepeatRun = 1;
  let repeatedType = "";
  for (let i = 1; i < scenes.length; i += 1) {
    const prevType = String(scenes[i - 1]?.visual_type || "");
    const curType = String(scenes[i]?.visual_type || "");
    if (curType && curType === prevType && curType !== "ai_video" && curType !== "ai_image") {
      repeatRun += 1;
      if (repeatRun > maxRepeatRun) {
        maxRepeatRun = repeatRun;
        repeatedType = curType.replace(/_/g, " ");
      }
    } else {
      repeatRun = 1;
    }
  }
  if (maxRepeatRun >= 3) {
    crossSceneWarnings.push(
      `${maxRepeatRun} consecutive scenes share the same "${repeatedType}" treatment — vary motion or layout for retention.`
    );
  }

  const clutterCount = results.filter((r) => r.hasClutter).length;
  if (clutterCount > 0) {
    crossSceneWarnings.push(`${clutterCount} scene(s) triggered watermark or text-clutter detection.`);
  }

  const scored = results.filter((r) => r.compositeScore !== null);
  const overallScore =
    scored.length > 0
      ? Math.round(scored.reduce((sum, r) => sum + (r.compositeScore ?? 0), 0) / scored.length)
      : null;

  const flaggedScenes = results
    .filter((r) => r.verdict === "mismatch" || r.verdict === "review")
    .sort((a, b) => (a.compositeScore ?? 0) - (b.compositeScore ?? 0));

  return {
    rubric,
    overallScore,
    alignedCount: results.filter((r) => r.verdict === "aligned").length,
    reviewCount: results.filter((r) => r.verdict === "review").length,
    mismatchCount: results.filter((r) => r.verdict === "mismatch").length,
    pendingCount: results.filter((r) => r.verdict === "pending").length,
    fallbackCount: sourceMix.fallbackCard,
    clutterCount,
    sourceMix,
    crossSceneWarnings,
    scenes: results,
    flaggedScenes,
  };
}

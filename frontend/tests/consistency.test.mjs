import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import ts from "typescript";

const targetPath = path.resolve(process.cwd(), "src/lib/consistency.ts");
const source = fs.readFileSync(targetPath, "utf8");
const transpiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText;

const mod = await import(`data:text/javascript;base64,${Buffer.from(transpiled).toString("base64")}`);
const { detectNicheRubric, evaluateSceneConsistency, analyzeProductionConsistency } = mod;

// 1. Niche rubric detection
const vox = detectNicheRubric({ niche: "Vox-style investigative animation, visual journalism" });
assert.equal(vox.key, "vox_editorial");
assert.equal(vox.prefersOriginalVisuals, true);

const voxel = detectNicheRubric({ niche: "3D voxel animated storytelling" });
assert.equal(voxel.key, "voxel_3d");
assert.equal(voxel.prefersOriginalVisuals, true);

const doc = detectNicheRubric({ niche: "World history documentary archives" });
assert.equal(doc.key, "documentary");
assert.equal(doc.prefersOriginalVisuals, false);

// 2. Fallback card ALWAYS flagged as mismatch
const fallbackRes = evaluateSceneConsistency(
  {
    id: "s-fb",
    scene_number: 1,
    selected_asset_id: "asset-1",
    visual_source_tier: "degraded_fallback_card",
    asset_provider: "ffmpeg_editorial",
    narration_segment: "Ships paint hulls red to block barnacles and drag.",
    generation_prompt: "Text card",
  },
  vox
);
assert.equal(fallbackRes.verdict, "mismatch");
assert.equal(fallbackRes.isFallbackCard, true);
assert.equal(fallbackRes.suggestedAction, "Regenerate Scene");

// 3. Aligned Vox scene with Gemini Vision match + overlapping keywords
const alignedRes = evaluateSceneConsistency(
  {
    id: "s-ok",
    scene_number: 2,
    selected_asset_id: "asset-2",
    visual_source_tier: "ai_generated",
    asset_provider: "gemini_vox_svg",
    narration_segment: "Copper oxide coatings release ions beneath the ship waterline.",
    generation_prompt: "Animated cutaway diagram of copper oxide hull coating beneath ship waterline.",
    visual_alignment: { match_score: 95, aligned: true, has_watermark_or_text_clutter: false, reason: "Clear diagram match." },
  },
  vox
);
assert.equal(alignedRes.verdict, "aligned");
assert.ok(alignedRes.compositeScore >= 85);
assert.ok(alignedRes.overlapKeywords.includes("copper"));

// 4. Watermark clutter forces mismatch even if high vision score
const clutterRes = evaluateSceneConsistency(
  {
    id: "s-wm",
    scene_number: 3,
    selected_asset_id: "asset-3",
    visual_source_tier: "stock_video",
    narration_segment: "Cargo tankers burn extra fuel.",
    generation_prompt: "Cargo tankers crossing ocean.",
    visual_alignment: { match_score: 70, aligned: false, has_watermark_or_text_clutter: true, reason: "Shutterstock watermark." },
  },
  vox
);
assert.equal(clutterRes.verdict, "mismatch");
assert.equal(clutterRes.hasClutter, true);

// 5. Cross-scene report mixes warnings cleanly
const report = analyzeProductionConsistency(
  [
    {
      id: "1",
      scene_number: 1,
      selected_asset_id: "a1",
      visual_source_tier: "ai_generated",
      visual_type: "data_viz",
      narration_segment: "Fuel drag rises steeply with barnacle growth.",
      generation_prompt: "Fuel drag exponential chart with barnacle growth.",
      visual_alignment: { match_score: 92, aligned: true },
    },
    {
      id: "2",
      scene_number: 2,
      selected_asset_id: "a2",
      visual_source_tier: "stock_video",
      visual_type: "data_viz",
      narration_segment: "Dry docks repaint vessels every few years.",
      generation_prompt: "Generic ocean sunset.",
      visual_alignment: { match_score: 52, aligned: false, reason: "Ocean sunset unrelated to dry dock." },
    },
    {
      id: "3",
      scene_number: 3,
      selected_asset_id: "a3",
      visual_source_tier: "ai_generated",
      visual_type: "data_viz",
      narration_segment: "Modern polymers mimic copper red.",
      generation_prompt: "Modern polymer red ship coating diagram.",
      visual_alignment: { match_score: 90, aligned: true },
    },
  ],
  { niche: "Vox-style investigative animation" }
);

assert.equal(report.rubric.key, "vox_editorial");
assert.equal(report.mismatchCount, 1);
assert.equal(report.alignedCount, 2);
assert.equal(report.flaggedScenes.length, 1);
assert.equal(report.flaggedScenes[0].sceneNumber, 2);
assert.ok(report.crossSceneWarnings.some((w) => w.includes("stock clip")));
assert.ok(report.crossSceneWarnings.some((w) => w.includes("consecutive scenes")));

console.log(`PASS: consistency engine tests passed (overall=${report.overallScore}%, rubric=${report.rubric.key}).`);

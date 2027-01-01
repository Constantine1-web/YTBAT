import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import ts from "typescript";

// Compile status.ts to an ESM temp module in memory via data URL import
const statusPath = path.resolve(process.cwd(), "src/lib/status.ts");
const source = fs.readFileSync(statusPath, "utf8");
const transpiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText;

const mod = await import(`data:text/javascript;base64,${Buffer.from(transpiled).toString("base64")}`);
const {
  getPlainStatus,
  getMediaOriginPlain,
  getIdeaSourcePlain,
  getMusicLicenseInfo,
  formatVerifiedCurrency,
  formatDurationShort,
} = mod;

const EXPECTED_STATES = [
  ["IDEA_CREATED", "New Pitch"],
  ["RESEARCHING", "Researching Facts"],
  ["EDITORIAL_EVALUATION", "Checking Originality"],
  ["SCRIPT_DEVELOPMENT", "Writing Script"],
  ["STORYBOARD_GENERATION", "Planning Storyboard"],
  ["MEDIA_GENERATION", "Finding Matching Visuals"],
  ["AUDIO_PRODUCTION", "Preparing Narration"],
  ["VIDEO_EDITING", "Rendering Final Video"],
  ["QUALITY_ASSURANCE", "Running Quality Checks"],
  ["AWAITING_PRODUCTION_APPROVAL", "Ready to Preview"],
  ["APPROVED_FOR_UPLOAD", "Queued for Private Upload"],
  ["UPLOADED_AS_PRIVATE", "Uploaded Privately"],
  ["YOUTUBE_PROCESSING", "Processing on YouTube"],
  ["AWAITING_PUBLICATION_APPROVAL", "Ready to Publish"],
  ["PUBLICATION_APPROVED", "Publishing to YouTube"],
  ["SCHEDULED", "Scheduled"],
  ["PUBLISHED", "Live on YouTube"],
  ["AWAITING_OWNER_ACTION", "Attention Needed"],
  ["FAILED", "Attention Needed"],
  ["PAUSED", "Attention Needed"],
  ["BUDGET_EXCEEDED", "Attention Needed"],
  ["CANCELLED", "Archived"],
];

for (const [state, label] of EXPECTED_STATES) {
  const res = getPlainStatus(state);
  assert.equal(res.label, label, `State ${state} expected "${label}", got "${res.label}"`);
  assert.ok(res.progressPct >= 0 && res.progressPct <= 100, `Invalid progressPct for ${state}`);
}

assert.equal(getPlainStatus("AWAITING_OWNER_ACTION", { pausedReason: "script review" }).label, "Script Ready for Review");
assert.equal(getPlainStatus("PUBLICATION_APPROVED", { scheduledAt: "2026-12-30T18:00:00Z" }).label, "Scheduled");

// Media origin labels (ai_image must NOT be mislabeled as stock!)
assert.equal(getMediaOriginPlain("ai_image").label, "Original AI Art");
assert.equal(getMediaOriginPlain("ai_video").label, "Original AI Art");
assert.equal(getMediaOriginPlain("stock_video").label, "Stock Clip");
assert.equal(getMediaOriginPlain("fallback_card").label, "Editorial Card");

// Idea source buckets
assert.equal(getIdeaSourcePlain("trend_scan").bucket, "trending");
assert.equal(getIdeaSourcePlain("comment_sequel").bucket, "audience");
assert.equal(getIdeaSourcePlain("manual").bucket, "saved");
assert.equal(getIdeaSourcePlain("evergreen").bucket, "evergreen");

// Music license info supports BOTH flat /music-library and nested /productions/{id} shapes
const flat = getMusicLicenseInfo({ license_name: "CC-BY-4.0", licensor_name: "Artist A" });
assert.equal(flat.licenseName, "CC-BY-4.0");
assert.equal(flat.requiresAttribution, true);

const nested = getMusicLicenseInfo({ rights: { license_name: "CC0-1.0", licensor_name: "Archive" } });
assert.equal(nested.licenseName, "CC0-1.0");
assert.equal(nested.requiresAttribution, false);

// Verified currency formatting
assert.equal(formatVerifiedCurrency(0, false), "—");
assert.equal(formatVerifiedCurrency(0, true), "$0.00");
assert.equal(formatVerifiedCurrency(1.5, true), "$1.50");
assert.equal(formatDurationShort(52.4), "52s");
assert.equal(formatDurationShort(null), "—");

console.log(`PASS: All ${EXPECTED_STATES.length} ProductionState mappings and helper assertions verified.`);

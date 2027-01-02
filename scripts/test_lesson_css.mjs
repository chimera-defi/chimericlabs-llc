// Regression: lesson summaries keep the native marker and drop disclose.css's duplicate caret.
// Run: node scripts/test_lesson_css.mjs
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";

const css = readFileSync(new URL("../assets/lesson.css", import.meta.url), "utf8");
const rule = css.match(/\.lesson details > summary\s*\{([^}]*)\}/)?.[1] ?? "";
assert.match(rule, /\bdisplay:\s*list-item\b/, "summary keeps its disclosure marker");
assert.match(rule, /\blist-style:\s*revert\b/, "lesson summary overrides disclose.css list-style none");
assert.match(rule, /\bmin-height:\s*44px\b/, "summary keeps a 44px touch target");
assert.match(css, /\.lesson details > summary::-webkit-details-marker\s*\{[^}]*display:\s*revert/, "marker pseudo-element restored");
assert.match(css, /\.lesson details > summary::before\s*\{[^}]*content:\s*none/, "disclose.css caret suppressed on lessons");
console.log("ok");

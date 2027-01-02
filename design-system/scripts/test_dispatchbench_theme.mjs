// DispatchBench theme keeps Fable's 12px label floor. Run: node design-system/scripts/test_dispatchbench_theme.mjs
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";

const css = readFileSync(new URL("../dispatchbench/dispatchbench-theme.css", import.meta.url), "utf8");
for (const [, value] of css.matchAll(/font-size\s*:\s*([^;}]+)/g)) {
  for (const px of value.matchAll(/(\d+(?:\.\d+)?)px/g)) {
    assert.ok(Number(px[1]) >= 12, `font-size ${value.trim()} is below the 12px label floor`);
  }
}

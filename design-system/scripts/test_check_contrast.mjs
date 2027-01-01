// Verifies the semi-transparent input border is composited over the input's own surface background before measuring it against the page bg.
// Run: node design-system/scripts/test_check_contrast.mjs
import { execFileSync } from "node:child_process";
import { cpSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = mkdtempSync(join(tmpdir(), "check-contrast-"));
try {
  cpSync(new URL("./", import.meta.url).pathname, join(dir, "scripts"), { recursive: true });
  cpSync(new URL("../tokens/", import.meta.url).pathname, join(dir, "tokens"), { recursive: true });
  const out = execFileSync(process.execPath, [join(dir, "scripts/check-contrast.mjs")], { encoding: "utf8" });
  const line = out.split("\n").find((l) => l.includes("input border text 45% on bg")) ?? "";
  const ok = line.includes("4.30:1");
  console.log(`${ok ? "ok" : "FAIL"} input border on bg is measured over the input surface`);
  process.exit(ok ? 0 : 1);
} finally { rmSync(dir, { recursive: true, force: true }); }

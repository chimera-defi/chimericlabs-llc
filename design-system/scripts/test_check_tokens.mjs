// Runs check-tokens.mjs on small fixtures: colour literals are caught in every attribute form,
// and text that is not style (prose, HTML comments) is not.
// Run: node design-system/scripts/test_check_tokens.mjs
import { execFileSync, spawnSync } from "node:child_process";
import { linkSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const script = new URL("./check-tokens.mjs", import.meta.url).pathname;
const h = (digits) => "#" + digits; // built, not spelled out: this file is checked too
const w = (...letters) => letters.join(""); // same: colour words are built, not spelled
let failed = 0;

const case_ = (name, html, wantFail) => {
  const dir = mkdtempSync(join(tmpdir(), "check-tokens-"));
  try {
    writeFileSync(join(dir, "page.html"), html + "\n");
    let fail;
    try { execFileSync(process.execPath, [script, dir], { stdio: "pipe" }); fail = false; }
    catch { fail = true; }
    const ok = fail === wantFail;
    if (!ok) failed++;
    console.log(`${ok ? "ok" : "FAIL"} ${name}`);
  } finally { rmSync(dir, { recursive: true, force: true }); }
};

case_("quoted short hex attribute", `<svg><rect fill="${h("f00")}"/></svg>`, true);
case_("unquoted short hex attribute", `<svg><rect fill=${h("f00")}/></svg>`, true);
case_("unquoted 6-digit hex attribute", `<svg><rect stroke=${h("ff0000")}/></svg>`, true);
case_("hex in a style block", `<style>.a { color: ${h("ff0000")}; }</style>`, true);
case_("hex in prose", `<p>spec ${h("5975")} and ACDC ${h("193")}</p>`, false);
case_("hex in an HTML comment", `<p>text</p>\n<!-- the old accent was ${h("ff6a3a")} -->\n`, false);
case_("named colours inside color-mix", `<style>.a{background:color-mix(in srgb, ${w("r", "e", "d")}, ${w("b", "l", "u", "e")})}</style>`, true);
case_("named colour after a var() inside color-mix", `<style>.a{--b:color-mix(in srgb, var(--accent) 40%, ${w("r", "e", "d")})}</style>`, true);
case_("tokens named after a colour inside color-mix", `<style>.a{--b:color-mix(in srgb, var(--${w("r", "e", "d")}), var(--${w("b", "l", "u", "e")}-2))}</style>`, false);
case_("named colour after a nested var() inside color-mix", `<style>.a{--b:color-mix(in srgb, var(--x, var(--y)), ${w("r", "e", "d")})}</style>`, true);
case_("named colour inside a nested function argument", `<style>.a{background:color-mix(in srgb, var(--x, ${w("r", "g", "b")}(0 0 0)), ${w("r", "e", "d")})}</style>`, true);
case_("mixed-case named colours in a declaration and color-mix", `<style>.a{color:${w("R", "e", "d")}}.b{background:color-mix(in srgb, var(--x), ${w("B", "l", "u", "e")})}</style>`, true);
case_("mixed-case function and named colour inside color-mix", `<style>.a{--b:COLOR-MIX(in srgb, var(--x), ${w("R", "e", "d")})}</style>`, true);

{
  const dir = mkdtempSync(join(tmpdir(), "check-tokens-"));
  try {
    execFileSync("mkfifo", [join(dir, "pipe.css")]);
    writeFileSync(join(dir, "page.html"), "<p>ok</p>\n");
    const r = spawnSync(process.execPath, [script, dir], { stdio: "pipe", timeout: 2000 });
    const ok = r.status === 0;
    if (!ok) failed++;
    console.log(`${ok ? "ok" : "FAIL"} non-regular file is skipped`);
  } finally { rmSync(dir, { recursive: true, force: true }); }
}

{
  const dir = mkdtempSync(join(tmpdir(), "check-tokens-"));
  try {
    const root = join(dir, "root");
    execFileSync("mkdir", [root]);
    writeFileSync(join(dir, "outside.css"), `<style>.a{color:${h("ff0000")}}</style>\n`);
    linkSync(join(dir, "outside.css"), join(root, "leak.css"));
    const r = spawnSync(process.execPath, [script, root], { stdio: "pipe", timeout: 2000 });
    const ok = r.status === 0;
    if (!ok) failed++;
    console.log(`${ok ? "ok" : "FAIL"} hardlinked file is skipped`);
  } finally { rmSync(dir, { recursive: true, force: true }); }
}

{
  const dir = mkdtempSync(join(tmpdir(), "check-tokens-"));
  try {
    const root = join(dir, "root");
    execFileSync("mkdir", [root]);
    const link = join(dir, "linkroot");
    execFileSync("ln", ["-s", root, link]);
    writeFileSync(join(root, "leak.css"), `<style>.a{color:${h("ff0000")}}</style>\n`);
    const r = spawnSync(process.execPath, [script, link], { stdio: "pipe", timeout: 2000 });
    const ok = r.status === 0;
    if (!ok) failed++;
    console.log(`${ok ? "ok" : "FAIL"} symlinked root is skipped`);
  } finally { rmSync(dir, { recursive: true, force: true }); }
}

process.exit(failed ? 1 : 0);

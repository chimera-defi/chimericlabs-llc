// Fails if a colour literal appears outside the token files. Run from the repo root:
//   node design-system/scripts/check-tokens.mjs
// Token files (tokens/*.css, any tokens.css) and guidelines/ specimen sheets may hold literals.
import { readdirSync, readFileSync, lstatSync } from "node:fs";
import { join, relative } from "node:path";

const named = "red|green|blue|black|white|gray|grey|orange|yellow|purple|pink|brown|cyan|magenta|teal|navy|maroon|crimson|tomato|coral|gold|silver|lime|olive|indigo|violet|salmon|khaki|ivory|beige";
const hex = "#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{4}|[0-9a-fA-F]{3})";
const patterns = [
  new RegExp(`(?<![\\w"'=.\\[])${hex}(?![\\w-])`),                       // hex in CSS values (not JS selectors such as "#feed")
  /(?<=["'])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6})(?=["'])/,                       // quoted 6/8-digit hex: fill="#ff0000"
  /(?<![\w-])(?:fill|stroke|color|stop-color|flood-color|lighting-color|bgcolor)\s*=\s*["']#(?:[0-9a-fA-F]{3,4})["']/i, // short hex only in colour attributes; "#abc" selectors and href="#top" stay allowed
  /(?<![\w-])(?:fill|stroke|color|stop-color|flood-color|lighting-color|bgcolor)\s*=\s*#(?:[0-9a-fA-F]{3,8})(?![\w-])/i, // the same attributes unquoted, which HTML allows
  /\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch)\(\s*(?!var\(|from\b)[\d.]/,       // colour functions with literal args
  /\bcolor\(\s*(?!var\(|from\b)[\w-]+\s+[\d.]/,                              // color(display-p3 1 0 0)
  new RegExp(`(?:color|background(?:-color)?|border(?:-[a-z]+)*|fill|stroke|outline(?:-color)?|box-shadow)\\s*:[^;{}]*\\b(?:${named})\\b`, "i"), // named colour values
  new RegExp(`\\.style\\.(?:color|background\\w*|fill|stroke|borderColor)\\s*=\\s*["'\`][^"'\`]*(?:\\b(?:${named})\\b|${hex})`, "i"), // node.style.color = "..."
];
// field-lab and research pages keep their own frozen Field Lab palette, dispatchbench/ is the bench report downloaded for local preview; this checks the rest
const skipDirs = new Set(["node_modules", ".git", "tokens", "guidelines", "field-lab", "research", "dispatchbench"]);
const root = process.argv[2] ?? ".";

const walk = (dir) => readdirSync(dir).flatMap((name) => {
  const path = join(dir, name);
  const info = lstatSync(path);
  if (info.isSymbolicLink()) return [];
  if (info.isDirectory()) return skipDirs.has(name) || name.startsWith(".") ? [] : walk(path);
  return info.isFile() && info.nlink === 1 && /\.(html|css|js|mjs|svg)$/.test(name) && name !== "tokens.css" && name !== "check-tokens.mjs" && relative(root, path) !== "demos/breach/game.card.html" ? [path] : [];
});

// Text between tags is prose ("spec #5975") and comments are not style: blank both, keeping <style>/<script> bodies and line numbers.
const markupOnly = (src) => src.replace(/(<(style|script)\b[\s\S]*?<\/\2>)|(<!--[\s\S]*?-->)|>[^<]+(?=<)/gi,
  (m, raw, _tag, comment) => raw ?? (comment ? comment.replace(/[^\n]/g, " ") : m.replace(/[^\n>]/g, " ")));
// A custom-property name such as var(--blue) is a reference, not a named colour.
const dropVarNames = (line) => line.replace(/var\(--[\w-]+/g, "var(");
// Named colour literals inside color-mix()/light-dark() args, which carry no property in front.
const colorFunc = /\b(?:color-mix|light-dark)\(/gi;
const namedColor = new RegExp(`(?<![\\w-])(?:${named})\\b`, "i");
const hasNamedInColorFunc = (text) => {
  for (const m of text.matchAll(colorFunc)) {
    let depth = 1, i = m.index + m[0].length;
    while (i < text.length && depth > 0) {
      if (text[i] === "(") depth++;
      else if (text[i] === ")") depth--;
      i++;
    }
    if (namedColor.test(text.slice(m.index + m[0].length, depth > 0 ? i : i - 1))) return true;
  }
  return false;
};

let bad = 0;
const rootInfo = lstatSync(root);
const files = rootInfo.isSymbolicLink() || !rootInfo.isDirectory() ? [] : walk(root);
for (const file of files) {
  const src = readFileSync(file, "utf8");
  const lines = src.split("\n");
  const checked = (/\.(html|svg)$/.test(file) ? markupOnly(src) : src).split("\n");
  for (const [i, line] of lines.entries()) {
    // theme-color meta and the data-URI favicon cannot read CSS variables; mask #000 is alpha, not colour
    if (/name="theme-color"|rel="icon"|mask-image/.test(line)) continue;
    const text = dropVarNames(checked[i]);
    if (patterns.some((re) => re.test(text)) || hasNamedInColorFunc(text)) { console.log(`${file}:${i + 1}: ${line.trim().slice(0, 100)}`); bad++; }
  }
}

// The maroon token file must only use values recorded in theme.json.
const themeJson = readFileSync(new URL("../theme.json", import.meta.url), "utf8").toLowerCase();
const maroon = readFileSync(new URL("../tokens/fable-maroon.css", import.meta.url), "utf8");
for (const hex of new Set(maroon.match(/#[0-9a-fA-F]{6}\b/g) ?? [])) {
  if (!themeJson.includes(hex.toLowerCase())) { console.log(`tokens/fable-maroon.css: ${hex} not in theme.json`); bad++; }
}
console.log(bad ? `${bad} literal(s) outside token files` : "ok: no colour literals outside token files");
process.exit(bad ? 1 : 0);

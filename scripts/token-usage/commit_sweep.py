#!/usr/bin/env python3
"""One pass over every git repo on this host: one row per commit, with its actor, scope, landed flag and lines by file category.

Replaces the three sweeps that disagreed with each other (commit_sweep.py, commit_scope.py, loc_sweep.py):
they walked the repos separately and gave 27,671, 28,776 and 28,780 commits.

Rules (the doc is docs/commit-and-token-series.md):
- Refs: --branches --remotes --tags plus the HEAD of every worktree. Never --all. --all also reads per-worktree
  refs (refs/rewritten/*, refs/bisect/*), which only the checkout you ask can see, so the count depended on which
  worktree the sweep happened to open. In one monorepo that was 687 commits (646 pre-rewrite backup refs).
- One row per SHA across all clones and worktrees of a repo (object store).
- date_utc is the author date converted to UTC. Every series on the page uses the same day.
- landed = non-merge commit reachable from main/master (local or origin). Merge commits are kept, flagged is_merge.
- Lines are counted per file category (rules below). Binary files count as 0 lines. Renames are not followed,
  so a moved file is an add plus a delete. Merge commits carry 0 lines (git log --numstat prints no diff for them);
  the lines of a merged branch are counted on its own commits.
- If a commit is in several clones of one project, it is landed when it is on main in any of them.
Incremental: a commit's row never changes (only on_main can), so rows are cached by SHA in ~/.cache/token-usage/commit_rows.json and
`git log --numstat` runs only for SHAs not seen before; the ref set and on_main are recomputed every run. The cache version hashes only
the row rules and parser (everything before main), so edits to the CLI or reporting do not force a full resweep. --full ignores the cache.
usage: commit_sweep.py OUT_CSV [--roots DIR ...] [--full]   Python 3 standard library only, no network.
"""
import argparse
import csv
import datetime
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from safe_write import refuse_symlinked_parent, write_text  # noqa: E402

# restored/ holds repos archived on 2026-11-08 (extracted from the archive tgz) so their commits stay in the series
ROOTS = [os.path.expanduser(p) for p in ("~/workspace", "~/.sessions", "~/worktrees", "~/claude-usage-audit/restored")]
CATS = ["src", "test", "doc", "cfg", "other", "noise"]

# Path rules. noise = never counted as code: dependencies, build output, lockfiles, generated or vendored files,
# data dumps (.csv/.tsv/.jsonl/.parquet and non-config .json), snapshots, images/notebooks/logs/databases, chain artifacts.
NOISE = re.compile(
    r"(^|/)(node_modules|vendor|third_party|dist|build|out|\.next|\.nuxt|coverage|__snapshots__|\.terraform|broadcast|"
    r"artifacts|cache|deployments|generated|__generated__|\.venv|site-packages)/"
    r"|(\.lock|\.min\.js|\.min\.css|\.map|\.snap|\.tfstate|\.pb\.go|_pb2\.py|\.csv|\.tsv|\.jsonl|\.ndjson|\.parquet|\.svg|"
    r"\.ipynb|\.log|\.sqlite|\.db|\.wasm|\.abi)$"
    r"|(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|Cargo\.lock|poetry\.lock|go\.sum|uv\.lock|Gemfile\.lock|"
    r"composer\.lock|bun\.lockb)$", re.IGNORECASE)
JSON_DATA = re.compile(r"\.json$", re.IGNORECASE)
JSON_CFG = re.compile(r"(^|/)(package|tsconfig[^/]*|composer|\.eslintrc|\.prettierrc|vercel|turbo|biome|deno|jsconfig)\.json$", re.IGNORECASE)
DOC = re.compile(r"\.(md|mdx|txt|rst|adoc)$", re.IGNORECASE)
CFG = re.compile(r"\.(ya?ml|toml|ini|cfg|conf|env\.example|gitignore|dockerignore)$|(^|/)(Dockerfile|Makefile|\.github/)", re.IGNORECASE)
TEST = re.compile(r"(^|/)(tests?|__tests__|spec|specs|e2e|mocks?|__mocks__|fixtures)/|(\.|_)(test|spec)\.[a-z]+$|(^|/)test_[^/]+$", re.IGNORECASE)
CODE = re.compile(r"\.(py|js|jsx|ts|tsx|go|rs|sol|sh|bash|rb|java|kt|c|h|cc|cpp|hpp|cs|swift|php|lua|sql|html|css|scss|vue|svelte|nix|tf|proto|vy|move|zig)$", re.IGNORECASE)

# Scope: who wrote it. third_party = upstream authors in forks and vendored clones; dropped from every series.
OPERATOR = re.compile(r"^(chimera|root$)", re.IGNORECASE)
AGENT_AUTHOR = re.compile(r"^(Claude$|Claude (Sonnet|Opus|Haiku|Fable)|Claude Code|Claude Agent|GPT|Codex|Cursor Agent|Devin|OpenClaw|Agent Host|Worktree Recovery|Fable|Opus|Sonnet|Haiku|DeepSeek|Gemini|Grok|SubQ|MiMo|HY4|opencode)", re.IGNORECASE)


def category(path):
    if NOISE.search(path) or (JSON_DATA.search(path) and not JSON_CFG.search(path)):
        return "noise"
    if TEST.search(path):
        return "test"
    if DOC.search(path):
        return "doc"
    if CODE.search(path):
        return "src"
    if CFG.search(path) or JSON_CFG.search(path):
        return "cfg"
    return "other"


def coauthors(text):
    names = re.findall(r"(?im)^\s*co-authored-by:\s*([^<\n]+)", text)
    return "|".join(dict.fromkeys(n.strip()[:60] for n in names if n.strip()))


def tools_from_message(text, author, email):
    t = set()
    if re.search(r"Co-Authored-By:\s*Claude", text, re.IGNORECASE) or re.search(r"Generated with \[?Claude Code", text):
        t.add("claude")
    if re.search(r"Co-authored-by:\s*[^<\n]*(?:Codex|GPT|OpenAI)", text, re.IGNORECASE) or re.search(r"\[Agent:\s*[^\]]*(GPT|Codex)", text):
        t.add("codex")
    if re.search(r"cursoragent|Cursor Agent|cursor\.com|Co-authored-by:\s*Cursor", text, re.IGNORECASE):
        t.add("cursor")
    if re.search(r"copilot", text + author + email, re.IGNORECASE):
        t.add("other_agent")
    if re.search(r"aider|Co-authored-by:\s*(Gemini|Devin|Grok)|devin-ai|gemini", text, re.IGNORECASE):
        t.add("other_agent")
    return t


def tools_from_author(author):
    t = set()
    if re.search(r"^(Claude|Fable|Opus|Sonnet|Haiku)", author, re.IGNORECASE):
        t.add("claude")
    if re.search(r"^(GPT|Codex)", author, re.IGNORECASE):
        t.add("codex")
    for name, pat in (("cursor", r"^Cursor"), ("devin", r"^Devin"), ("openclaw", r"^OpenClaw"),
                      ("other_agent", r"^(DeepSeek|Gemini|Grok|SubQ|MiMo|HY4|opencode)")):
        if re.search(pat, author, re.IGNORECASE):
            t.add(name)
    return t


def git(d, *args):
    return subprocess.run(["git", "-C", d, *args], capture_output=True, text=True, errors="replace", timeout=1500, check=False)


def git_ok(d, *args):
    """Like git(), but a failure stops the sweep: a broken ref must not turn into silently missing history."""
    p = git(d, *args)
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:3])} failed in {d}: {p.stderr.strip()[:200]}")
    return p.stdout


def find_checkouts(roots):
    found = set()
    errors = []
    for r in roots:
        if not os.path.isdir(r):
            errors.append(f"root {r} is not a directory")
            continue
        for dp, dn, fn in os.walk(r):
            if ".git" in dn or ".git" in fn:
                if not os.path.islink(os.path.join(dp, ".git")):
                    found.add(dp)
                dn[:] = [x for x in dn if x not in (".git", "node_modules", ".venv")]
            if dp[len(r):].count("/") >= 3:
                dn[:] = []
    stores = {}
    for d in sorted(found):
        p = git(d, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if p.returncode != 0:
            errors.append(f"git rev-parse failed in {d}: {p.stderr.strip()[:200]}")
            continue
        stores.setdefault(p.stdout.strip(), d)
    return stores, errors


def sweep_store(common, d, cache):
    """Yield one row per commit of one object store. Deterministic: does not depend on which worktree d is."""
    project = os.path.basename(os.path.dirname(common)) if common.endswith("/.git") else os.path.basename(common)
    tips = [h for h in (git(d, "rev-parse", "--verify", "-q", "HEAD").stdout.strip(),) if h]
    for line in git(d, "worktree", "list", "--porcelain").stdout.splitlines():
        if line.startswith("HEAD ") and line.split()[1].strip("0"):  # a repo with no commits yet lists HEAD as 000…0
            tips.append(line.split()[1])
    main = set()
    for ref in ("refs/heads/main", "refs/heads/master", "refs/remotes/origin/main", "refs/remotes/origin/master"):
        if git(d, "rev-parse", "--verify", "-q", ref).returncode == 0:
            main |= set(git_ok(d, "rev-list", "--no-merges", ref).split())
    # NUL separators and -z numstat: git metadata and paths cannot inject rows or fake diff lines.
    nul = "%x00"
    fmt = nul + nul.join(["%H", "%P", "%an", "%ae", "%aI", "%s", "%B"]) + nul + "END"
    shas = git_ok(d, "rev-list", "--branches", "--remotes", "--tags", *sorted(set(tips))).split()
    for k in set(cache) - set(shas):
        del cache[k]  # history was rewritten or a ref was deleted
    new = [h for h in shas if h not in cache]
    out = ""
    if new:
        p = subprocess.run(["git", "-C", d, "log", "--no-walk", "--stdin", "--no-renames", "--numstat", "-z", "--format=" + fmt], input="\n".join(new) + "\n",
                           capture_output=True, text=True, errors="replace", timeout=1500, check=False)
        if p.returncode != 0:
            raise RuntimeError(f"git log failed in {d}: {p.stderr.strip()[:200]}")
        out = p.stdout
    tokens = out.split("\0")
    i = 1 if tokens and tokens[0] == "" else 0
    while i < len(tokens) and tokens[i]:
        if i + 8 > len(tokens) or tokens[i + 7] != "END":
            raise RuntimeError(f"git log returned a malformed record in {d}")
        sha, parents, author, email, adate, subject, body = tokens[i], tokens[i + 1].split(), tokens[i + 2], tokens[i + 3], tokens[i + 4], tokens[i + 5], tokens[i + 6]
        i += 8
        stat = []
        while i < len(tokens) and tokens[i]:
            stat.append(tokens[i])
            i += 1
        i += 1  # empty token after the previous record's NUL terminator
        add = dict.fromkeys(CATS, 0)
        rem = dict.fromkeys(CATS, 0)
        files = binary = 0
        for entry in stat:
            x = entry.lstrip("\n").split("\t", 2)
            if len(x) != 3:
                continue
            files += 1
            if not x[0].isdigit():
                binary += 1
                continue
            c = category(x[2])
            add[c] += int(x[0])
            rem[c] += int(x[1]) if x[1].isdigit() else 0
        scope = "operator" if OPERATOR.search(author) else "agent_author" if AGENT_AUTHOR.search(author) else "third_party"
        tools = tools_from_message(body + " " + subject, author, email)
        if scope == "agent_author":
            tools |= tools_from_author(author)
        date_utc = datetime.datetime.fromisoformat(adate).astimezone(datetime.UTC).strftime("%Y-%m-%d")
        cache[sha] = [sha[:12], project, date_utc, author, scope, "|".join(sorted(tools)), len(parents) > 1, files, binary,
                      0, subject[:100]] + [add[c] for c in CATS] + [rem[c] for c in CATS] + [coauthors(body)]
    for sha in shas:
        if sha in cache:
            yield cache[sha][:9] + [1 if sha in main else 0] + cache[sha][10:], sha


def rules_version():
    """Hash only the code that determines a cached row, not the CLI around it."""
    with open(__file__, "rb") as fh:
        src = fh.read()
    return hashlib.sha1(src.split(b"\ndef main(", 1)[0]).hexdigest()[:12]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out")
    ap.add_argument("--roots", nargs="*", default=ROOTS)
    ap.add_argument("--full", action="store_true", help="ignore the row cache and read every commit")
    ap.add_argument("--strict", action="store_true", help="exit 1 if any repo could not be read (default: warn, skip it, exit 0)")
    args = ap.parse_args()
    stores, errors = find_checkouts(args.roots)
    print(f"object stores: {len(stores)}", file=sys.stderr)
    seen, rows, skipped = {}, [], []
    for error in errors:
        skipped.append(error)
        print(f"WARNING skipped unreadable repo: {error}", file=sys.stderr)
    store_file = os.path.expanduser("~/.cache/token-usage/commit_rows.json")
    ver = rules_version()
    try:
        refuse_symlinked_parent(store_file)
    except ValueError as error:
        sys.exit(f"commit_sweep: {error}")
    try:
        if os.path.islink(store_file):
            raise FileNotFoundError
        with open(store_file, encoding="utf-8") as fh:
            cached = json.load(fh)
        cached = cached["rows"] if cached.get("ver") == ver and not args.full else {}
    except Exception:
        cached = {}
    if not isinstance(cached, dict):
        cached = {}
    cached = {k: ({s: r for s, r in v.items()
                  if isinstance(r, list) and len(r) >= 11 and isinstance(r[9], int) and isinstance(r[2], str)
                  and all(isinstance(x, (int, str)) for x in r)} if isinstance(v, dict) else {})
              for k, v in cached.items()}
    for common, d in stores.items():
        try:
            swept = list(sweep_store(common, d, cached.setdefault(common, {})))
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            skipped.append(str(e))
            print(f"WARNING skipped unreadable repo: {e}", file=sys.stderr)
            continue
        for row, full in swept:
            if full in seen:  # same commit in two clones of one project: keep one row, OR the landed flag
                seen[full][9] = max(seen[full][9], row[9])
                continue
            seen[full] = row
            rows.append(row)
        print(f"{os.path.basename(os.path.dirname(common)) or common}: {len(rows)}", file=sys.stderr, flush=True)
    if args.roots == ROOTS:  # a --roots run sees only some stores: keep the others' rows
        cached = {k: v for k, v in cached.items() if k in stores}
    try:
        refuse_symlinked_parent(store_file)
        os.makedirs(os.path.dirname(store_file), exist_ok=True)
        refuse_symlinked_parent(store_file)
        fd, tmp = tempfile.mkstemp(prefix=".commit_rows-", suffix=".tmp", dir=os.path.dirname(store_file))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"ver": ver, "rows": cached}, fh)
            os.replace(tmp, store_file)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
    except (OSError, ValueError) as error:
        sys.exit(f"commit_sweep: {error}")
    rows.sort(key=lambda r: (r[2], r[0]))
    header = ["sha", "project", "date_utc", "author", "scope", "tools_scoped", "is_merge", "files", "binary_files", "on_main", "subject"] \
        + ["added_" + c for c in CATS] + ["removed_" + c for c in CATS] + ["coauthors"]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    try:
        write_text(args.out, buf.getvalue())
    except (OSError, ValueError) as error:
        sys.exit(f"commit_sweep: {args.out}: {error}")
    print(f"wrote {len(rows)} commits to {args.out}; skipped {len(skipped)} unreadable repos")
    if skipped and args.strict:
        sys.exit(1)


if __name__ == "__main__":
    main()

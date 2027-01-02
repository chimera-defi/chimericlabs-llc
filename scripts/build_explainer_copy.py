#!/usr/bin/env python3
"""Build the self-contained miner-site copies of two site articles. The site files are the only sources.

  python3 scripts/build_explainer_copy.py OUT_DIR           write how-it-works-v3.html and search-complexity.html
  python3 scripts/build_explainer_copy.py OUT_DIR --check   also prove each <article> is identical and the shared pictures match

The article body is copied as is. Only host chrome changes: the shared stylesheets are inlined, the web-font links are
dropped (so the page makes no requests), site links become absolute, links between the two articles point at their
miner-site copies, the breadcrumb points back to the miner docs, and the canonical URL and favicon are set.
"""
import argparse
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
try:
    from safe_write import check_input, refuse_symlinked_parent, write_text
except ModuleNotFoundError:
    import os as _os
    import tempfile as _tempfile

    def _refuse(path):
        raw = _os.fspath(pathlib.Path(path).parent)
        if _os.path.realpath(raw) != _os.path.abspath(raw):
            raise ValueError(f"refusing to write through symlinked directory: {raw}")

    def write_text(path, text, encoding="utf-8"):
        p = pathlib.Path(path)
        _refuse(p)
        p.parent.mkdir(parents=True, exist_ok=True)
        _refuse(p)
        try:
            mode = 0o644 if p.is_symlink() else (p.stat().st_mode & 0o777)
        except OSError:
            mode = 0o644
        fd, tmp = _tempfile.mkstemp(prefix=".copy-", dir=_os.fspath(p.parent))
        try:
            with _os.fdopen(fd, "w", encoding=encoding) as fh:
                fh.write(text)
            _os.chmod(tmp, mode)
            _os.replace(tmp, p)
        except BaseException:
            try:
                _os.unlink(tmp)
            except OSError:
                pass
            raise
        return p

    refuse_symlinked_parent = _refuse

    def check_input(path):
        p = pathlib.Path(path)
        if p.is_symlink():
            raise ValueError(f"refusing symlinked input: {p}")
        try:
            if not p.is_dir() and p.stat().st_nlink > 1:
                raise ValueError(f"refusing hardlinked input: {p}")
        except OSError:
            pass
        _refuse(p)
        return p

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = "https://chimericlabs.xyz/"
MINER = "https://chimera-defi.github.io/simple-sha256-miner/"
# source page -> (file name on the miner site, canonical URL or None to keep the source's)
PAGES = {
    "research/sha256/index.html": ("how-it-works-v3.html", MINER + "how-it-works-v3.html"),
    "research/sha256-search-cost/index.html": ("search-complexity.html", None),
}
# a link to one article from the other stays on the miner site in the copy
LOCAL = {"../sha256-search-cost/": "search-complexity.html", "../sha256/": "how-it-works-v3.html"}
FAVICON = ('<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 32 32%27%3E%3Crect width=%2732%27 height=%2732%27 rx=%277%27 fill=%27%23b3263d%27/%3E'
           '%3Cpath d=%27M13 7 11 25M21 7 19 25M7.5 12.5h17M7 19.5h17%27 stroke=%27%23fff%27 stroke-width=%273%27 stroke-linecap=%27round%27 fill=%27none%27/%3E%3C/svg%3E">')
def article(html):
    m = re.search(r'<article.*?</article>', html, re.DOTALL)
    if not m:
        raise ValueError("source page has no <article>")
    return m.group(0)


pictures = lambda html: re.findall(r'<figure class="pic">.*?</figure>', html, re.DOTALL)


def shared_pictures(a, b):
    """How many pictures two articles share, matched by title id (or whole markup); None when a shared one differs."""
    def by_id(html):
        found = {}
        for fig in pictures(html):
            m = re.search(r'<title id="([^"]*)"', fig)
            found.setdefault(m.group(1) if m else fig, []).append(fig)
        return found
    a, b = by_id(a), by_id(b)
    shared = a.keys() & b.keys()
    return len(shared) if all(sorted(a[k]) == sorted(b[k]) for k in shared) else None


def inline_asset(path):
    """Read a stylesheet or module named by a source page, but never outside the site."""
    root = ROOT.resolve()
    candidate = root / path
    check_input(candidate)
    target = candidate.resolve()
    if not target.is_relative_to(root):
        raise ValueError(f"refusing to inline {path} outside the site")
    return target.read_text().strip()


def inline_css(path):
    """A stylesheet with its self-hosted fonts inlined as data URIs, so the copy requests nothing."""
    import base64 as _base64

    def font_url(match):
        quote, name = match.group(1), match.group(2)
        root = ROOT.resolve()
        candidate = root / "assets" / "fonts" / name
        check_input(candidate)
        target = candidate.resolve()
        if not target.is_relative_to(root):
            raise ValueError(f"refusing to inline font {name} outside the site")
        data = _base64.b64encode(target.read_bytes()).decode("ascii")
        return f'url({quote}data:font/woff2;base64,{data}{quote})'

    return re.sub(r'url\((["\']?)fonts/([^"\')\s]+)\1\)', font_url, inline_asset(path))


def build(html, canonical):
    if "<main" not in html:
        raise ValueError("source page has no <main>")
    html = re.sub(r'<link rel="(?:preconnect|stylesheet)"[^>]*fonts\.g[^>]*>\n?', '', html)
    html = re.sub(r'<link href="https://fonts\.googleapis[^>]*>\n?', '', html)
    html = re.sub(r'<link rel="stylesheet" href="\.\./\.\./([^"]+)">',
                  lambda m: "<style>\n" + inline_css(m.group(1)) + "\n</style>", html)
    html = re.sub(r'<script type="module" src="\.\./\.\./([^"]+)"></script>',
                  lambda m: '<script type="module">\n' + inline_asset(m.group(1)) + '\n</script>', html)
    html = re.sub(r'<link rel="icon"[^\n]*>', lambda m: FAVICON, html)
    if canonical:
        html = re.sub(r'<link rel="canonical"[^\n]*>', lambda m: f'<link rel="canonical" href="{canonical}">', html)
    html = re.sub(r'<meta property="og:url"[^\n]*\n', '', html)
    head, rest = html.split('<main', 1)
    crumb = re.search(r'<nav class="art-crumb".*?</nav>', rest, re.DOTALL)
    if not crumb:
        raise ValueError("source page has no article breadcrumb")
    rest = rest.replace(crumb.group(0), '<nav class="art-crumb" aria-label="Breadcrumb"><a href="index.html">← Back to the miner docs</a></nav>')
    html = head + '<main' + rest
    for rel, local in LOCAL.items():
        html = html.replace(f'href="{rel}', f'href="{local}')
    html = html.replace('href="../../', f'href="{SITE}').replace('href="../', f'href="{SITE}research/')
    return html


def relative(html):
    """Undo the link changes, so a built article can be compared with its source."""
    for rel, local in LOCAL.items():
        html = html.replace(f'href="{local}', f'href="{rel}')
    return html.replace(f'href="{SITE}research/', 'href="../').replace(f'href="{SITE}', 'href="../../')


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def main():
    ap = Parser(description=__doc__.split("\n")[0])
    ap.add_argument("out", metavar="OUT_DIR", type=pathlib.Path, help="directory to write the two copies into")
    ap.add_argument("--check", action="store_true", help="prove each <article> and the shared pictures match the source")
    args = ap.parse_args()
    try:
        refuse_symlinked_parent(args.out / "out")
        args.out.mkdir(parents=True, exist_ok=True)
        refuse_symlinked_parent(args.out / "out")
    except (OSError, ValueError) as error:
        sys.exit(f"build_explainer_copy: {args.out}: {error}")
    ok = True
    sources = {}
    for page, (name, canonical) in PAGES.items():
        try:
            source_path = ROOT / page
            if not source_path.resolve().is_relative_to(ROOT.resolve()):
                raise ValueError(f"refusing to read {page} outside the site")
            source = sources[page] = check_input(source_path).read_text()
            built = build(source, canonical)
            write_text(args.out / name, built)
        except (OSError, ValueError) as error:
            sys.exit(f"build_explainer_copy: {page}: {error}")
        if args.check:
            # the copy differs only outside <article> (breadcrumb row, links), so the article must match once links are made relative
            try:
                same = relative(article(built)) == article(source)
            except ValueError as error:
                sys.exit(f"build_explainer_copy: {page}: {error}")
            print(f"{name}: article identical" if same else f"{name}: ARTICLE DIFFERS")
            ok &= same
    if args.check:
        shared = shared_pictures(*sources.values())
        print("PICTURES DIFFER between the two articles" if shared is None else f"pictures shared by both articles: {shared}, identical" if shared else "no pictures shared by both articles")
        ok &= shared is not None
        sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

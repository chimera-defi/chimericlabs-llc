#!/usr/bin/env python3
"""Split a one-file game page into a small page, game.js and media files that load side by side.

Some games are built elsewhere as one page with every picture, sound and model written into it
(13 MB to download before anything starts). Run this on a fresh build:

    python3 games/split.py exit-strategy PAGE.html          # also fifth-chair, bread-or-alive

It writes index.html, game.js and media/ under games/play/. games/load.js fetches the files with a
progress bar. Spanish comes from games/es/<game>.js. Needs ffmpeg and numpy.
"""
import base64, gzip, hashlib, json, re, struct, subprocess, sys, tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
PLAY = HERE / "play"
B64 = r"[A-Za-z0-9+/]{1500,}={0,2}"
MARK = "/*! Exit Strategy • Studio */"
EXT = {"image/webp": "webp", "image/jpeg": "jpg", "image/png": "png", "font/woff2": "woff2"}


def swap(text, pattern, new, count=1):
    """re.sub that fails when the build no longer has what we patch."""
    text, n = re.subn(pattern, new, text)
    if n != count:
        sys.exit(f"expected {count} of {pattern!r}, found {n}")
    return text


def ffmpeg(data, src, dst, *args):
    with tempfile.TemporaryDirectory() as tmp:
        a, b = Path(tmp, "a." + src), Path(tmp, "b." + dst)
        a.write_bytes(data)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a, *args, b], check=True)
        return b.read_bytes()


class Media:
    def __init__(self, folder):
        self.folder, self.size = folder, {}
        folder.mkdir(parents=True, exist_ok=True)

    def add(self, data, ext):
        name = hashlib.sha1(data).hexdigest()[:10] + "." + ext
        (self.folder / name).write_bytes(data)
        self.size[name] = len(data)
        return name


def half_hdr(data):
    """Half-size copy of a flat or run-length RGBE panorama (it only lights the scene)."""
    head, at = re.match(rb"#\?.*?\n\n-Y (\d+) \+X (\d+)\n", data, re.S), 0
    h, w = int(head[1]), int(head[2])
    at, px = head.end(), np.zeros((h, w, 4), np.uint8)
    for y in range(h):
        if data[at:at + 2] != b"\x02\x02":
            sys.exit("panorama is not run-length coded")
        at += 4
        for c in range(4):
            x = 0
            while x < w:
                n = data[at]; at += 1
                if n > 128:
                    px[y, x:x + n - 128, c] = data[at]; at += 1; x += n - 128
                else:
                    px[y, x:x + n, c] = np.frombuffer(data, np.uint8, n, at); at += n; x += n
    light = px[..., :3] * np.exp2(px[..., 3:].astype(float) - 136)
    light = light.reshape(h // 2, 2, w // 2, 2, 3).mean((1, 3))
    top = light.max(2)
    m, e = np.frexp(top)
    out = np.zeros((h // 2, w // 2, 4), np.uint8)
    out[..., :3] = np.clip(light * (m * 256 / np.maximum(top, 1e-32))[..., None], 0, 255)
    out[..., 3] = np.where(top > 1e-32, e + 128, 0)
    body = bytearray()
    for row in out:
        body += struct.pack(">BBH", 2, 2, w // 2)
        for c in range(4):
            line = row[:, c].tobytes(); x = 0
            while x < len(line):
                n = 1
                while x + n < len(line) and n < 127 and line[x + n] == line[x]:
                    n += 1
                if n > 2:
                    body += bytes((128 + n, line[x])); x += n; continue
                s = x
                while x < len(line) and x - s < 128 and not (x + 2 < len(line) and line[x] == line[x + 1] == line[x + 2]):
                    x += 1
                body += bytes((x - s,)) + line[s:x]
    return data[:head.start()] + re.sub(rb"-Y \d+ \+X \d+\n", b"-Y %d +X %d\n" % (h // 2, w // 2), head[0]) + bytes(body)


def shrink(data, ext, quality=None):
    """Re-encode a picture when that saves at least a tenth."""
    if ext == "jpg":
        new, new_ext = ffmpeg(data, ext, "jpg", "-pix_fmt", "yuvj444p", "-q:v", str(quality or 3)), ext
    else:
        new, new_ext = ffmpeg(data, ext, "webp", "-quality", str(quality or 82), "-compression_level", "6"), "webp"
    return (new, new_ext) if len(new) < .9 * len(data) else (data, ext)


def pack_glb(glb):
    """Compact form of a GLB: positions in 16 bits, normals in two bytes, everything stored as
    differences from the last vertex so gzip works well. games/load.js mesh() restores the same layout."""
    n = struct.unpack_from("<I", glb, 12)[0]
    doc, start = json.loads(glb[20:20 + n]), 28 + n
    role = {}
    for mesh_ in doc["meshes"]:
        for prim in mesh_["primitives"]:
            role.update({a: k for k, a in prim["attributes"].items()})
            if "indices" in prim:
                role[prim["indices"]] = "INDEX"
    raw, parts, body, used = np.ones(len(glb), bool), [], [], set()
    for i, acc in enumerate(doc["accessors"]):
        kind, view = role.get(i), doc["bufferViews"][acc["bufferView"]]
        c, t = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}.get(acc["type"]), acc["componentType"]
        o = start + view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        if not kind or not c or o in used:
            continue
        used.add(o)
        dtype = {5121: "u1", 5123: "<u2", 5126: "<f4"}[t]
        wide, count = np.dtype(dtype).itemsize, acc["count"]
        stride = view.get("byteStride") or wide * c
        at = o + np.arange(count)[:, None] * stride + np.arange(wide * c)
        v = np.frombuffer(glb, np.uint8)[at].copy().view(dtype).reshape(count, c)
        part = {"o": o, "n": count, "c": c, "s": stride}
        if t == 5126 and kind == "NORMAL":
            d = v / np.maximum(np.abs(v).sum(1, keepdims=True), 1e-9)
            x, y = d[:, 0].copy(), d[:, 1].copy()
            back = d[:, 2] < 0
            sx, sy = np.where(x < 0, -1, 1), np.where(y < 0, -1, 1)
            x, y = np.where(back, (1 - np.abs(y)) * sx, x), np.where(back, (1 - np.abs(x)) * sy, y)
            part["k"], cols = "n", np.rint((np.stack([x, y], 1) + 1) * 127).astype(int)
        elif t == 5126:
            lo = v.min(0).astype(float); step = max(float((v.max(0) - lo).max()) / 65535, 1e-12)
            part.update(k="f", m=[float(x) for x in lo], d=step)
            cols = np.rint((v - lo) / step).astype(int)
        elif t == 5123 and kind in ("WEIGHTS_0", "COLOR_0"):
            part["k"], cols = "w", np.rint(v / 257).astype(int)
        else:
            part["k"], cols = ("i" if t == 5123 else "b"), v.astype(int)
        bits = 16 if part["k"] in "fi" else 8
        for j in range(cols.shape[1]):
            d = np.diff(cols[:, j], prepend=0)
            d = (d + (1 << bits - 1)) % (1 << bits) - (1 << bits - 1)
            z = np.where(d < 0, -2 * d - 1, 2 * d)
            body.append((z & 255).astype(np.uint8).tobytes())
            if bits == 16:
                body.append((z >> 8).astype(np.uint8).tobytes())
        raw[at] = False
        parts.append(part)
    edge = np.flatnonzero(np.diff(np.concatenate([[0], raw.astype(int), [0]])))
    spans = [[int(a), int(b - a)] for a, b in zip(edge[::2], edge[1::2])]
    head = json.dumps({"size": len(glb), "raw": spans, "parts": parts}, separators=(",", ":")).encode()
    return struct.pack("<I", len(head)) + head + b"".join(glb[a:a + k] for a, k in spans) + b"".join(body)


def kid_course(js):
    """Calls into kid.js: the gentle course that Spanish mode plays. Keyed by the run's course, so replays agree."""
    kid = 't.course==="kid"'
    for old, new, count in [
        (',sX=.94;function hi(', ',sX=.94;kidMode.world=()=>({ramp:lt,deck:Jn,height:Oi,ferry:xi,dt:Me,ground:ge,friends:ri,names:Ri});function hi(', 1),
        ('let i=n!=="new",r={tick:0', 'let i=n!=="new"&&n!=="kid",r={tick:0', 1),
        # speed: slower and never a standstill, a tank that lasts, free turbo when it matters
        ('c=17.8+o*21+t.boost*13.8', f'c={kid}?14+o*12+t.boost*14:17.8+o*21+t.boost*13.8', 1),
        ('*Me,I*Me),6,37)', f'*Me,I*Me),{kid}?12:6,37)', 1),
        ('t.boosting?-19.5:a?20:1.08', f't.boosting?({kid}?-9:-19.5):a?20:{kid}?4:1.08', 1),
        ('e.boost&&t.fuel>(t.boosting?0:4))', f'e.boost&&t.fuel>(t.boosting?0:4)||{kid}&&kidMode.rush(t))', 1),
        ('oX(t,Nn(n)),', f'{kid}&&kidMode.help(t),oX(t,Nn(n)),', 1),
        # cars always fly out of the way, trams only slow the chair, friends hop on from further off
        ('let s=t.boost>.45&&n.v>24&&', f'let s={kid}||t.boost>.45&&n.v>24&&', 1),
        ('Math.max(6.5,n.v*.39)', f'Math.max(6.5,n.v*({kid}?.75:.39))', 1),
        ('s.kind==="hire"?1.75', f's.kind==="hire"?{kid}?kidMode.reach:1.75', 1),
        # the watch and the endings
        ('t.line.length<Fs&&(e="solo")', f'!({kid})&&t.line.length<Fs&&(e="solo")', 1),
        ('Math.max(0,xr-t.time)*100', f'Math.max(0,({kid}?kidMode.clock:xr)-t.time)*100', 1),
        ('t.tick>=xr/Me&&', f't.tick>=({kid}?kidMode.limit:xr)/Me&&', 1),
        ('Math.max(0,xr-E.time)', 'Math.max(0,(E.course==="kid"?kidMode.clock:xr)-E.time)', 1),
        ('(E.free||H>Fs?5:Fs)', '(E.free||H>Fs||E.course==="kid"?5:Fs)', 1),
        ('||pK[E.outcome],', '||(E.course==="kid"?kidMode.ending(E):pK[E.outcome]),', 1),
        ('He(Q("invoice"),Lm(E.score)+', 'He(Q("invoice"),E.course==="kid"?kidMode.tally(E):Lm(E.score)+', 1),
        # replay codes
        ('demo:"ES7"}', 'demo:"ES7",kid:"ES0"}', 1), ('demo:"ES9"}', 'demo:"ES9",kid:"ES8"}', 1),
        ('ES7:"demo"}', 'ES7:"demo",ES0:"kid"}', 1), ('ES9:"demo"}', 'ES9:"demo",ES8:"kid"}', 1),
        ('dD=xr/Me,', 'dD=kidMode.limit/Me,', 1), ('t.length>2e4', 't.length>4e4', 1),
        ('ES[157]', 'ES[0157]', 2), ('ES[269]', 'ES[2689]', 4), ('ES[125679]', 'ES[01256789]', 3),
        ('c=/^ES(?:5|6|7|9)-/', 'c=/^ES[08]-/.test(o)?"kid":/^ES(?:5|6|7|9)-/', 1),
        # which course a run starts on, and no rival ghost or world board for children
        ('hi(382,z,"new")),z||', 'hi(382,z,!z&&kidMode.on?"kid":"new")),z||', 1),
        ('en==="old"?hi(382,!1,"old"):null', 'en?hi(382,!1,en==="old"||en==="kid"?en:"new"):null', 1),
        ('c.track?se||y:null', 'c.track?se||(c.course==="kid"?null:y):null', 1),
        ('c.track?.key||"best"', 'c.track?.key||(c.course==="kid"?"kidBest":"best")', 1),
        ('!c.free&&N.result(', '!c.free&&c.course!=="kid"&&N.result(', 1),
        ('function pe(z=!1,Fe=null,Xe=!1,Ge=void 0,At){', 'function pe(z=!1,Fe=null,Xe=!1,Ge=void 0,At){if(!z&&!Fe&&kidMode.how(()=>pe(z,Fe,Xe,Ge,At)))return;', 1),
        ('(I.hud(c,At,!!ee),', '(I.hud(c,At,!!ee),kidMode.hud(c,l.camera),', 1),
        # coins instead of dollars, km/h, and no English radio voices in Spanish
        # children are not sent to the three games whose people wear swimwear
        ('.map(([t,e,n,i,r])=>({id:t,title:e,hint:n,url:new URL(i,"https://chimericlabs.xyz/games/play/").href,art:r}))',
         '.filter(([t])=>!kidMode.on||!["undertow","fair/undertow","fair/onetake","breach"].includes(t)).map(([t,e,n,i,r])=>({id:t,title:e,hint:n,url:new URL(i,"https://chimericlabs.xyz/games/play/").href,art:r}))', 1),
        ('1187,"Undertow","#ff8a36"', '1187,kidMode.on?"West Wharf":"Undertow","#ff8a36"', 1),
        ('l.textContent="$",o.append(l)', 'l.textContent=kidMode.on?"":"$",o.append(l)', 1),
        ('m.textContent="$0"', 'm.textContent=kidMode.on?"0":"$0"', 1), ('(e==="exit"?"$":"")', '(e==="exit"&&!kidMode.on?"$":"")', 1),
        ('Math.abs(J)*2.23694', 'Math.abs(J)*(kidMode.on?3.6:2.23694)', 1),
        ('function h(){return!c&&$a[l]!=="Off"}', 'function h(){return!kidMode.on&&!c&&$a[l]!=="Off"}', 1),
    ]:
        js = swap(js, re.escape(old), lambda m: new, count)
    js, n = re.subn(r'"\$"\+(?=[\w$.()*]+\.toLocaleString\("en-US"\)|F\))', '(kidMode.on?"":"$")+', js)
    assert n >= 10, n
    return js


NEXT = '<svg viewBox="0 0 30 24" aria-hidden="true"><path d="M2 8.5h13V2l13 10-13 10v-6.5H2z" fill="currentColor" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>'
END_CSS = """
/* One big button to go on; everything else, the picture included, is a small link. */
#result.sr .actions,#result.sr .actions:has(#share[hidden]){display:block;margin:6px 0 14px}
#result.sr .actions :is(#retry,.advance){display:flex;width:100%;min-height:78px;margin:0;padding:8px 14px;align-items:center;justify-content:center;gap:16px;border-radius:14px;transform:none;font:italic 900 clamp(32px,10.5vw,44px)/1 Barlow,Impact,sans-serif}
#result.sr .actions .advance{box-shadow:0 6px 0 #108372,0 0 26px #47ebb780;animation:srGo 1s ease-in-out infinite alternate}
#result.sr .actions #retry{box-shadow:0 6px 0 #8d291b,0 0 26px #ff591d80}
#result.sr .actions .advance svg{width:60px;height:48px;overflow:visible}
#result.sr .actions #retry svg{width:42px;height:42px}
#result.sr .sr-more #share{display:inline;padding:5px 0;border:0;border-bottom:1px solid #ff92314d;background:none;box-shadow:none;transform:none;font:750 11px/1.2 Arial,sans-serif;letter-spacing:.04em;color:#f5dfc5}
.kids #result.sr :is(#share,#photo,#playFrame,#lesson){display:none!important}
@keyframes srGo{to{transform:scale(1.035)}}
@media (max-height:510px) and (orientation:landscape){#result.sr .actions :is(#retry,.advance){min-height:58px;font-size:32px}#result.sr .actions .advance svg{width:46px;height:36px}#result.sr .actions #retry svg{width:32px;height:32px}}
@media (prefers-reduced-motion:reduce){#result.sr .actions .advance{animation:none}}
"""

BREAD_END = """
/* One big button to play again; the locker and the menu sit under it. */
#receipt .actions{flex-wrap:wrap;justify-content:center}
#receipt #replay,[data-won=true] #receipt #replay{flex:0 0 min(84vw,380px);min-height:74px;justify-content:center;align-items:center;gap:.5em;font-size:clamp(30px,9vw,42px);border-radius:14px}
#receipt #replay svg{width:1.15em;height:1.15em}
@media (max-height:510px){#receipt #replay,[data-won=true] #receipt #replay{flex-basis:min(44vw,300px);min-height:52px;font-size:26px}}
"""


def end_screen(js):
    """Result card: the big button goes to the next level (or plays again); sharing moves to the small links."""
    js = swap(js, re.escape("r.prepend(c),r.append(a),"), lambda m: "r.prepend(c),d&&(c.innerHTML=`Next " + NEXT + "`),s.append(a),")
    return swap(js, r"#result\.sr \.sr-stamp\.slam\{animation:none\}\}\s*(?=`;)", lambda m: m[0] + END_CSS)


def squeeze(data):
    return gzip.compress(data, 9, mtime=0)


def page_common(html, media, es, prefix):
    """Fonts and pictures in the page become files; the Spanish and loading scripts go in the head."""
    html = re.sub(r'<script id="es-mod">.*?</script>\s*', "", html, count=1, flags=re.S)
    def out(m):
        data, ext = base64.b64decode(m[2]), EXT[m[1]]
        if ext == "webp" and len(data) > 200_000:
            data, ext = shrink(data, ext, 76)
        return prefix + media.add(data, ext)
    html = re.sub(rf"data:([a-z]+/[a-z0-9]+);base64,({B64})", out, html)
    tags = f'<meta charset="utf-8">\n<script src="/games/es/{es}.js"></script><script src="/games/es.js"></script><script src="/games/load.js"></script>'
    return swap(html, r'<meta charset="utf-8">(?:\n<script src="/games/es/[\w-]+\.js"></script><script src="/games/es\.js"></script>)?', tags)


def finish(folder, html, js, opts):
    (folder / "game.js").write_text(js, encoding="utf-8")
    raw = js.encode()
    opts = {"js": "game.js?v=" + hashlib.sha1(raw).hexdigest()[:8], "size": len(raw), **opts}
    html = html.replace("@START@", "<script>gameFiles.start(" + json.dumps(opts, separators=(",", ":")) + ")</script>")
    assert "@START@" not in html and not re.search(B64, html)
    (folder / "index.html").write_text(html, encoding="utf-8")
    need = sum(opts["need"].values())
    print(f"{folder.name}: page {len(squeeze(html.encode())):,} + game.js {len(squeeze(raw)):,} + {need:,} bytes of media before it starts")


def split_exit(src, name):
    main = name == "exit-strategy"
    folder = PLAY / "exit-strategy" / ("" if main else name)
    prefix = "media/" if main else "../media/"
    media = Media(PLAY / "exit-strategy" / "media")
    cut = src.index("<script>/*! Exit Strategy" if main else "<script>(()=>{var ")
    end = src.index("</script>", cut)
    html, js = src[:cut] + "@GAME@" + src[end + 9:], src[cut + 8:end]
    gi = re.search(r"([\w$]+)=Uint8Array\.fromBase64\|\|", js)[1]
    wait, later, sound = [], [], []

    def blob(m):
        data = base64.b64decode(m[1])
        if data[:3] == b"ID3":
            n = media.add(data, "mp3"); sound.append(n)
            return json.dumps(n)
        n = media.add(half_hdr(data), "hdr"); wait.append(n)
        return f'gameFiles.b("{n}")'
    js = re.sub(re.escape(gi) + rf'\("({B64})"\)', blob, js)

    def shape(m):
        n = media.add(base64.b64decode(m[2]), "bin"); wait.append(n)
        return f'{m[1]}=gameFiles.b("{n}")'
    js = swap(js, rf'([\w$]+)="({B64})"', shape)
    js = swap(js, r"Uint8Array\.from\(atob\((\w+)\),(\w)=>\2\.charCodeAt\(0\)\)\.buffer(?=,\w=new )", r"\1.slice().buffer")

    def picture(m):
        var, data, ext = m[1], base64.b64decode(m[3]), EXT[m[2]]
        if "${" + var + "}" in js:        # drawn inside an SVG, which cannot load files
            return m[0]
        if len(data) > 500_000:
            data, ext = shrink(data, ext, 3 if ext == "jpg" else 80)
        n = media.add(data, ext)
        late = f"?{var}:" in js              # only seen at the far end of the course
        if not late and (len(data) > 150_000 or f".load({var})" in js):
            wait.append(n)
        return f'{var}=gameFiles.u("{n}")'
    js = re.sub(rf'([\w$]+)="data:(image/[a-z]+);base64,({B64})"', picture, js)
    js, n = re.subn(r"\.decodeAudioData\(((?:[\w$]|\.(?!slice)|\[[\w.$]+\])+)\.slice\(\)\.buffer\)", r".DECODE(\1)", js)
    js = re.sub(r"([\w$]+)\.DECODE\(", r"gameFiles.dec(\1,", js)
    assert n == (9 if main else 1), n
    if main:
        js = swap(js, r'([\w$]+)\??\.startsWith\("data:image/"\)', r"gameFiles.img(\1)", 3)
        js = swap(js, r'\+\+r/7\)', "gameFiles.p(++r/7))")
        js = swap(js, r"function ([\w$]+)\((\w)\)\{let e=([\w$]+)\.textContent,n=\"/\*! Exit", r'function \1(\2,whole){let e=whole,n="/*! Exit')
        js = swap(js, r'document\.querySelector\("#boot img"\)\.src\.split\(","\)\[1\],Q\("livery"\)\.textContent', 'gameFiles.inline(document.querySelector("#boot img").getAttribute("src")).split(",")[1],gameFiles.inline(Q("livery").textContent)')
        js = swap(js, r'Q\("saveGame"\)\.onclick=\(\)=>\{try\{J2\(Dre\(h\(\)\),"html","Save-The-Company"\),(He\(d,"[^"]+"\))\}catch\{(He\(d,"[^"]+"\))\}\}',
                  lambda m: 'Q("saveGame").onclick=()=>{let t=h();gameFiles.save(gH.textContent).then(s=>{J2(Dre(t,"/*! Exit Strategy \\u2022 Studio */"+s),"html","Save-The-Company"),' + m[1] + "}).catch(()=>{" + m[2] + "})}")
    if main:
        js = kid_course(end_screen(js))
        kid = (folder / "kid.js").read_text(encoding="utf-8")
        js = js.replace(MARK, MARK + "\n" + kid, 1)
        assert kid in js
    opts = {"base": prefix, "need": {n: media.size[n] for n in dict.fromkeys(wait)}}
    if main:
        opts.update(text="loading", bar="departure")
        js = swap(js, r'"Cleared for takeoff!"\),le\("menu"\)', '"Cleared for takeoff!"),le("menu"),gameFiles.soon(' + json.dumps(sound) + ")")
    html = page_common(html, media, "exit-strategy", prefix)
    html = html.replace("@GAME@", "@START@")
    finish(folder, html, js, opts)


def split_bread(src):
    folder = PLAY / "bread-or-alive"
    media, names = Media(folder / "media"), {}
    def asset(m):
        data = gzip.decompress(base64.b64decode(m[2]))
        if data[:4] == b"glTF":
            names[m[1]] = media.add(squeeze(pack_glb(data)), "mesh.gz")
        elif data[:4] == b"\0asm":
            names[m[1]] = media.add(squeeze(data), "wasm.gz")
        else:
            names[m[1]] = media.add(data, "mp3")
        return ""
    src = re.sub(r'<script id="asset-(\w+)" type="application/octet-stream">([^<]+)</script>\s*', asset, src)
    cut = src.rindex("<script>", 0, src.index("async function Zc(r)"))
    end = src.index("</script>", cut)
    html, js = src[:cut] + "@START@" + src[end + 9:], src[cut + 8:end]
    js = swap(js, r"async function Zc\(r\)\{.*?return e\.remove\(\),s\}", "async function Zc(r){return gameFiles.take(breadFiles[r])}")
    js = swap(js, r"r\.decodeAudioData\(await Zc\(p\)\)", "gameFiles.dec(r,breadFiles[p])")
    js = swap(js, r'Mx=r=>\{Je\("bar"\)\.style\.width=Math\.round\(r\*100\)', 'Mx=r=>{Je("bar").style.width=Math.round(gameFiles.p(r)*100)')
    js = swap(js, r'Je\("play"\)\.disabled=!1,', f'Je("play").disabled=!1,gameFiles.soon([breadFiles.cork,breadFiles.miette]),')
    js = "const breadFiles=" + json.dumps(names) + ";" + js
    html = swap(html, "</style>", lambda m: BREAD_END + m[0])
    html = page_common(html, media, "bread-or-alive", "media/")
    need = {n: media.size[n] for k, n in names.items() if k not in ("cork", "miette")}
    finish(folder, html, js, {"need": need, "text": "load", "bar": "bar", "width": 1})


if __name__ == "__main__":
    game, page = sys.argv[1], Path(sys.argv[2]).read_text(encoding="utf-8")
    split_bread(page) if game == "bread-or-alive" else split_exit(page, game)

"""APIMart image bench: submit, poll, download, time. IPv4 only (key is allowlisted on IPv4)."""
import json, os, sys, time, pathlib, socket, requests
import urllib3.util.connection as uc
uc.allowed_gai_family = lambda: socket.AF_INET
# Key from the environment first; the local file is the fallback. Never printed.
KEY = os.environ.get("APIMART_API_KEY") or open(pathlib.Path.home() / "secrets/apimart_api_key").read().strip()
H = {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
B = "https://api.apimart.ai"
OUT = pathlib.Path(__file__).parent / "out"; OUT.mkdir(exist_ok=True)
import re as _re
from urllib.parse import urlparse, urljoin
import ipaddress as _ip

def task_path(tid):
    """A task id goes straight into a URL path, so only id-shaped strings pass."""
    t = str(tid or "")
    if not _re.fullmatch(r"[A-Za-z0-9_-]{1,128}", t):
        raise ValueError(f"bad task id: {tid!r}")
    return t

def fetch_media(url, timeout=60, max_bytes=512 * 1024 * 1024):
    """Download a provider result URL: https only, no credentials, no private host, redirects re-checked."""
    import socket as _socket
    current = url
    for _hop in range(6):
        p = urlparse(current)
        if p.scheme != "https" or p.username or p.password:
            raise ValueError(f"media url must be https without credentials: {url!r}")
        host = p.hostname
        if not host or host in ("localhost",) or host.endswith((".local", ".internal")):
            raise ValueError(f"media host refused: {host!r}")
        try:
            infos = _socket.getaddrinfo(host, None)
        except OSError:
            raise ValueError(f"media host unresolvable: {host!r}")
        for _fam, _t, _p, _c, sa in infos:
            a = _ip.ip_address(sa[0])
            if a.is_private or a.is_loopback or a.is_link_local or a.is_reserved or a.is_multicast or a.is_unspecified:
                raise ValueError(f"media host resolves to a refused address: {sa[0]}")
        r = requests.get(current, timeout=timeout, allow_redirects=False, stream=True)
        try:
            if r.status_code in (301, 302, 303, 307, 308):
                nxt = r.headers.get("Location") or ""
                if not nxt:
                    raise ValueError("redirect without a Location")
                current = urljoin(current, nxt)
                continue
            if r.status_code != 200:
                raise ValueError(f"media fetch status {r.status_code}")
            data = bytearray()
            for chunk in r.iter_content(65536):
                data += chunk
                if len(data) > max_bytes:
                    raise ValueError("media download too large")
            return bytes(data)
        finally:
            r.close()
    raise ValueError("too many redirects")

def run(model, prompt, slug, extra=None, timeout=300):
    body = {"model": model, "prompt": prompt, "size": "16:9", "n": 1, **(extra or {})}
    t0 = time.time()
    r = requests.post(f"{B}/v1/images/generations", headers=H, json=body, timeout=60)
    if r.status_code != 200:
        rec = {"model": model, "prompt": slug, "submit": {"http": r.status_code, "body": r.text[:500]}}
        return rec
    j = r.json()
    rec = {"model": model, "prompt": slug, "submit": j}
    try:
        tid = task_path(j["data"][0]["task_id"])
    except Exception:
        rec["error"] = j; return rec
    while time.time() - t0 < timeout:
        time.sleep(4)
        s = requests.get(f"{B}/v1/tasks/{task_path(tid)}", headers=H, timeout=60)
        if s.status_code != 200:
            rec["error"] = {"http": s.status_code, "body": s.text[:300]}; break
        s = s.json()
        st = (s.get("data") or {}).get("status")
        if st in ("completed", "succeeded", "failed", "error"):
            rec["task"] = s; break
    rec["seconds"] = round(time.time() - t0, 1)
    return rec

if __name__ == "__main__":
    model, slug, prompt = sys.argv[1], sys.argv[2], sys.argv[3]
    extra = json.loads(sys.argv[4]) if len(sys.argv) > 4 else None
    rec = run(model, prompt, slug, extra)
    print(json.dumps(rec, indent=1)[:1800])

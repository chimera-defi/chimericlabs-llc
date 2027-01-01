#!/usr/bin/env python3
"""Shrink large media copies inside a built site, in place.

Only the copy in the site directory is rewritten; repository sources are untouched.
A file is re-encoded when its video bitrate is above the cap for its resolution.
With --cache-dir, re-encoded outputs are cached by source content hash and encode
settings so unchanged media is copied from the cache instead of re-encoded.
"""
import argparse
import concurrent.futures
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CAP_HD = 1.2e6    # bits/s for 1080p and taller
CAP_SD = 1.0e6    # bits/s below that
RATIO = 1.25      # leave files already within RATIO of the cap


def settings_id():
    return f"v1-h264-veryfast-t2-hd{int(CAP_HD)}-sd{int(CAP_SD)}-r{RATIO}-aac96k-faststart"


def bitrate(path, seconds):
    return path.stat().st_size * 8 / seconds if seconds else 0


def cache_key(path):
    h = hashlib.sha256(settings_id().encode())
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_into(src, dst):
    fd, tmp_name = tempfile.mkstemp(dir=dst.parent, prefix=dst.name + ".", suffix=".cachetmp")
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def shrink_one(path, site, cache_dir=None):
    cached = None
    if cache_dir is not None:
        cached = Path(cache_dir) / (cache_key(path) + path.suffix)
        if cached.exists():
            copy_into(cached, path)
            return "cached"
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=height", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True)
    try:
        lines = [ln for ln in probe.stdout.splitlines() if ln.strip()]
        height = int(lines[0])
        seconds = float(lines[1])
    except (ValueError, IndexError):
        return None
    cap = CAP_HD if height > 720 else CAP_SD
    if bitrate(path, seconds) <= cap * RATIO:
        return None
    tmp = path.with_name(path.name + ".reencode" + path.suffix)
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(path),
           "-c:v", "libx264", "-preset", "veryfast", "-threads", "2",
           "-b:v", str(int(cap)), "-maxrate", str(int(cap * 1.1)),
           "-bufsize", str(int(cap * 2)), "-c:a", "aac", "-b:a", "96k",
           "-movflags", "+faststart", str(tmp)]
    run = subprocess.run(cmd, capture_output=True, text=True)
    if run.returncode or not tmp.exists() or tmp.stat().st_size >= path.stat().st_size:
        if tmp.exists():
            tmp.unlink()
        print(f"shrink_media: left {path} unchanged", flush=True)
        return None
    os.replace(tmp, path)
    if cache_dir is not None:
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        copy_into(path, cached)
    return "encoded"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("site", nargs="?", default="_site")
    ap.add_argument("--cache-dir", default=os.environ.get("SHRINK_MEDIA_CACHE"))
    args = ap.parse_args(argv)
    site = Path(args.site)
    if not shutil.which("ffmpeg"):
        print("shrink_media: ffmpeg not found, leaving media as is")
        return 0
    files = sorted(site.rglob("*.mp4"))
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(lambda p: shrink_one(p, site, args.cache_dir), files))
    done = sum(1 for r in results if r == "encoded")
    hits = sum(1 for r in results if r == "cached")
    print(f"shrink_media: re-encoded {done} of {len(files)} media files in {site}"
          + (f" ({hits} from cache)" if args.cache_dir else ""), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

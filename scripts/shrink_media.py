#!/usr/bin/env python3
"""Shrink large media copies inside a built site, in place.

Only the copy in the site directory is rewritten; repository sources are untouched.
A file is re-encoded when its video bitrate is above the cap for its resolution.
"""
import concurrent.futures
import os
import subprocess
import sys
from pathlib import Path

CAP_HD = 1.2e6    # bits/s for 1080p and taller
CAP_SD = 1.0e6    # bits/s below that
RATIO = 1.25      # leave files already within RATIO of the cap


def bitrate(path, seconds):
    return path.stat().st_size * 8 / seconds if seconds else 0


def shrink_one(path, site):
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
        return False
    cap = CAP_HD if height > 720 else CAP_SD
    if bitrate(path, seconds) <= cap * RATIO:
        return False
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
        return False
    os.replace(tmp, path)
    return True


def main(site):
    site = Path(site)
    if subprocess.run(["sh", "-c", "command -v ffmpeg"], capture_output=True).returncode:
        print("shrink_media: ffmpeg not found, leaving media as is")
        return 0
    files = sorted(site.rglob("*.mp4"))
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(lambda p: shrink_one(p, site), files))
    done = sum(1 for r in results if r)
    print(f"shrink_media: re-encoded {done} of {len(files)} media files in {site}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "_site"))

#!/usr/bin/env python3
"""Compare the scheduled jobs on this host with research/wren/jobs/index.html.

Reads `systemctl --user list-timers` and `crontab -l`, then the job names listed
on the page (the <code> items). Prints what is on the host but not the page and
the reverse, and whether each group heading's number matches its items.
Crypto jobs are never named on the page: they are only checked as a count.
Exit 1 on any difference, so it can gate a refresh.

Run on the server that owns the jobs: python3 scripts/check_wren_jobs.py
Python 3 standard library only.
"""
import os
import re
import stat
import subprocess
import sys

from safe_write import check_input

PAGE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "research", "wren", "jobs", "index.html")

# cron script basename -> name on the page, where the two differ
CRON_NAMES = {
    "qmd-refresh-all": "qmd-refresh",
    "run_paper_track_cron": "paper-track",
    "check_paper_track_cron_status": "paper-track-status",
    "run_forward_trackers_cron": "forward-trackers",
    "check_forward_trackers_cron_status": "forward-trackers-status",
}


def host_jobs():
    out = subprocess.run(["systemctl", "--user", "list-timers", "--all", "--no-legend"], capture_output=True, text=True, check=True).stdout
    timers = {w[:-6] for line in out.splitlines() for w in line.split() if w.endswith(".timer")}
    cron = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
    jobs = set(timers)
    for line in cron.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if re.match(r"^\s*[A-Za-z_][A-Za-z0-9_]*\s*=", line):
            continue
        # One job per chained command; the first script in each command is the job, not its arguments or comments.
        command = re.split(r"(?<!\S)#", line, maxsplit=1)[0]
        scripts = []
        for part in re.split(r"&&|\|\||[;|]", command):
            names = re.findall(r"([\w.-]+)\.(?:sh|py)\b", part)
            if names:
                scripts.append(names[0])
        if not scripts:
            if "crypto" in line.lower():
                jobs.add("crypto-cron")
                continue
            sys.exit("cron line with no .sh/.py script name, add it to CRON_NAMES")
        for script in scripts:
            jobs.add("crypto-cron" if "crypto" in script.lower() else CRON_NAMES.get(script, script))
    return jobs


def page_jobs(path):
    path = check_input(path)
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError(f"refusing non-regular input: {path}")
    with path.open(encoding="utf-8") as fh:
        html = fh.read()
    names = re.findall(r"<code>([\w.-]+)</code>", html)
    groups = re.findall(r"<h2[^>]*>([^<(]+)\((\d+)\)</h2>(.*?)(?=<h2|</article>)", html, re.S)
    bad = [f"{g.strip()}: heading says {n}, lists {len(re.findall('<code>', body))}" for g, n, body in groups if "crypto" not in g.lower() and int(n) != len(re.findall("<code>", body))]
    crypto_n = next((int(n) for g, n, _ in groups if "crypto" in g.lower()), 0)
    return set(names), bad, crypto_n


def main():
    try:
        host = host_jobs()
        page, bad_groups, crypto_n = page_jobs(PAGE)
    except (OSError, ValueError, subprocess.SubprocessError, UnicodeDecodeError) as error:
        sys.exit(f"check_wren_jobs: {error}")
    crypto = {j for j in host if "crypto" in j.lower()}
    if crypto_n != len(crypto):
        bad_groups.append(f"Crypto: heading says {crypto_n}, host has {len(crypto)}")
    missing = sorted(host - crypto - page)
    extra = sorted(page - host)
    print(f"host: {len(host)} jobs ({len(crypto)} crypto, not named on the page); page names {len(page)}")
    for label, items in (("on host, not on page", missing), ("on page, not on host", extra), ("group counts", bad_groups)):
        if items:
            print(f"{label}: " + "; ".join(items))
    return 1 if missing or extra or bad_groups else 0


if __name__ == "__main__":
    sys.exit(main())

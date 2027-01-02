#!/usr/bin/env python3
"""Write games/index.html. Game builds live in games/play/<slug>/, card pictures in games/shots/<slug>.jpg."""
import html
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from safe_write import check_input, write_text  # noqa: E402
TITLE = "Games — ChimericLabs"
DESC = "Play the games our Astra agents built: 3D worlds, the twelve-game Chimaera Arcade, the Lantern Fair and BREACH. Free, in your browser."

# (slug, title, how to play)
GROUPS = [
    ("big", "Big games", [
        ("a-light-for-you", "A Light for You", "A wedding on Jin Lake in 3D. Start as Lin Xia or Xu Qing, take her hand or go straight to the altar."),
        ("between-our-hands", "Between Our Hands", "Row to the pier, step ashore, ring the bell and bring five gifts back."),
        ("exit-strategy", "Exit Strategy", "A physics chase down the hills of San Francisco."),
        ("breach", "BREACH", "Ride a hoverboard down a mountain, hit the gates, then jump onto a whale."),
    ]),
    ("arcade", "Chimaera Arcade", [
        ("lowwater", "Low Water", "Crush the taxi. Jump off its roof and ring the bell."),
        ("fetch", "One Brick Short", "Catch the dog midair. Slide up and release to jump."),
        ("ferry", "Last Ferry", "Hold the plank. Let go in the green band."),
        ("ducklings", "Mind the Gap", "Steer the tug under the bridge. Save five ducklings."),
        ("dryrun", "Dry Run", "Drag the board through four holes in the rain."),
        ("tea", "A Thousand Years of Tea", "Trace a seam in the bowl. Fire it and follow the water."),
        ("warmhands", "Warm Hands", "Rub the frost off the glowing mitten."),
        ("oneseed", "One Seed", "Cut the wedding cake. Help the ants cross the gap."),
        ("onetake", "One More Take", "Launch the bike. Catch your own jump with the truck."),
        ("reddress", "Red Dress", "Aim the ruby to put out the guards’ lights."),
        ("understudy", "Understudy", "Tap once to spring the net under the falling actor."),
        ("sunseed", "Sunseed", "Drag back and release to roll Pip home."),
    ]),
    ("fair", "Lantern Fair", [
        ("tidefold", "Tidefold", "Pull a red tab. Hold left or right to steer to Pip."),
        ("undertow", "Undertow", "Set the power. Launch onto the whale."),
        ("sunthief", "Sunthief", "Draw with light and call the whale."),
        ("nightball", "Nightball", "Serve. Tap as the bright ring closes around the sun."),
        ("skyspine", "Skyspine", "Steer the bike. Jump through the high rings."),
        ("redline", "The Red Line", "Hold to rise. Let go to dive. Catch the red scarf."),
        ("lantern", "Lantern", "Pick a rival. Hold and drag to beat their time."),
        ("thirtythird", "The Thirty-Third", "Hold to raise the choir. Release as the guard turns."),
        ("moon", "Moon on a String", "Pull the red cord until the moon touches the star."),
        ("pileup", "The Pileup", "Set the tilt and drop a car to make a ramp."),
        ("tincircus", "Tin Circus", "Choose a speed. Jump from the roof onto the drum."),
        ("under-the-18", "Under the 18", "A longer Fetch ride that grew out of The Red Line."),
    ]),
    ("trip", "A trip", [
        ("night-ferry", "Night Ferry", "One ride through The Pileup, Undertow and Tin Circus. Drop a car, ride a whale, land the jump. Each stop changes the next."),
    ]),
    ("studies", "Studies", [
        ("soundings", "Soundings", "Drag the ball until the dot meets the paw, then let go to get the dog home."),
        ("homebound", "Homebound", "Hold to rise, let go to dive. A longer cut of The Red Line."),
        ("a-light-for-you-rehearsal", "A Light for You, in 2D", "Lin Xia and Xu Qing are getting married on a ferry. Take their picture."),
        ("shutter-study", "Catch the Light", "Move the shutter until the lantern’s reflection reaches the white brackets."),
        ("sunfish", "Sunfish", "Hold to wind. Let go when the key turns blue."),
        ("line-6", "The 6:03 to the Pacific", "Tap a tower or the whale to trace the same lights in both."),
        ("refunds", "Seven Refunds", "I paid for eight octopuses. How many did I get?"),
        ("landlord", "The Landlord", "Every evening, the landlord comes to collect."),
        ("sun-mov", "SUN.MOV", "The cat who ended the day."),
    ]),
]
HREF = {
    "lowwater": "play/arcade/Low-Water.html",
    "fetch": "play/arcade/Fetch.html",
    "ferry": "play/arcade/Last-Ferry.html",
    "ducklings": "play/arcade/Mind-the-Gap.html",
    "dryrun": "play/arcade/Dry-Run.html",
    "tea": "play/arcade/Tea.html",
    "warmhands": "play/arcade/Warm-Hands.html",
    "oneseed": "play/arcade/One-Seed.html",
    "onetake": "play/arcade/One-More-Take.html",
    "reddress": "play/arcade/Red-Dress.html",
    "understudy": "play/arcade/Understudy.html",
    "sunseed": "play/arcade/Sunseed.html",
    "lantern": "play/arcade/Lantern.html",
    "redline": "play/fair/Red-Line.html",
    "under-the-18": "play/arcade/Tram.html",
    "tidefold": "play/fair/Tidefold.html",
    "undertow": "play/fair/Undertow.html",
    "sunthief": "play/fair/Sunthief.html",
    "nightball": "play/fair/Nightball.html",
    "skyspine": "play/fair/Skyspine.html",
    "thirtythird": "play/fair/The-Thirty-Third.html",
    "moon": "play/fair/Moon.html",
    "pileup": "play/fair/The-Pileup.html",
    "tincircus": "play/fair/Tin-Circus.html",
    "breach": "../demos/breach/",
    "a-light-for-you": "play/a-light-for-you/",
    "between-our-hands": "play/between-our-hands/",
    "exit-strategy": "play/exit-strategy/",
    **{s: f"play/{s}/" for s in ("night-ferry", "soundings", "homebound", "a-light-for-you-rehearsal", "shutter-study", "sunfish", "line-6", "refunds", "landlord", "sun-mov")},
}
SPAWN = {
    "undertow": "https://www.spawn.co/@chimeradefi/undertow",
    "fetch": "https://www.spawn.co/@chimeradefi/fetch-the-far-side",
}
ARCADE_LINK = '\n<p class="mb-6"><a href="play/arcade/" class="inline-flex min-h-11 min-w-11 items-center font-medium text-ink underline underline-offset-4">Open the whole arcade &rarr;</a></p>'
NOTES = {
    "a-light-for-you": "23 MB, plays on phone and computer. Credits: tea service by NVIDIA SimReady, CC BY 4.0; MakeHuman, CC0; Chinese Garden sky, Poly Haven, CC0; Noto Serif CJK, OFL; QR Code Generator, MIT.",
    "between-our-hands": "30 MB, plays on phone and computer. Credits: tea service by NVIDIA SimReady, CC BY 4.0; <a href=\"play/between-our-hands/Notices.txt\">other notices</a>.",
    "exit-strategy": "About 19 MB. Plays on phone and computer. Credits: sky and road textures from Poly Haven, CC0; music and effects made for the game; three (MIT), Barlow Condensed (OFL), Mediabunny (MPL-2.0); poster made with OpenAI image generation.",
}
LINK = 'class="inline-flex min-h-11 min-w-11 items-center font-medium text-ink underline underline-offset-4 decoration-1 hover:decoration-2"'
INSPIRED = {"a-light-for-you", "between-our-hands", "warmhands", "oneseed"}
WEDDING = ' Inspired by <a href="https://openai.com/index/surprising-agent-behavior-in-eim1/" target="_blank" rel="noreferrer" class="underline underline-offset-4 decoration-1 hover:decoration-2">the wedding OpenAI’s agents held</a>.'


def card(slug, title, line):
    href = HREF[slug]
    target = HERE / href
    if not (target / "index.html" if href.endswith("/") else target).is_file():
        raise SystemExit(f"no build for {slug}")
    e = html.escape
    shot = (f'<img src="shots/{slug}.jpg" alt="{e(title)}, game screen" width="640" height="400" loading="lazy" class="block w-full h-auto border border-line">'
            if (HERE / "shots" / f"{slug}.jpg").is_file() else "")
    if shot:
        shot = f'<a href="{href}">{shot}</a>'
    spawn = f'\n    <a href="{SPAWN[slug]}" target="_blank" rel="noreferrer" {LINK}>On Spawn</a>' if slug in SPAWN else ""
    return f"""<article class="flex flex-col gap-4 fl-card fl-card--link">
  {shot}
  <h3 class="font-serif text-2xl text-slate-100">{e(title)}</h3>
  <p class="flex-1 text-base text-slate-400 leading-relaxed">{e(line)}{WEDDING if slug in INSPIRED else ""}</p>
  {f'<p class="text-xs text-slate-400 leading-relaxed">{NOTES[slug]}</p>' if slug in NOTES else ""}
  <div class="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-line pt-4 text-sm">
    <a href="{href}" {LINK}>Play {e(title)} &rarr;</a>{spawn}
  </div>
</article>"""


def feature():
    """Exit Strategy leads the page (ASKS 1163); its card is this block, not a second one in Big games."""
    href = HREF["exit-strategy"]
    return f"""<article class="mt-8 flex flex-col gap-4 fl-card">
  <a href="{href}"><img src="shots/exit-strategy-run.jpg" alt="Exit Strategy: a chain of office chairs racing down a San Francisco street at dusk" width="1280" height="800" class="block w-full h-auto border border-line"></a>
  <h2 class="font-serif text-3xl sm:text-4xl text-slate-50">Exit Strategy</h2>
  <p class="text-base text-slate-400 leading-relaxed">Race an office chair down the hills of San Francisco. Land the jump to continue to the next level.</p>
  <ul class="list-disc pl-5 text-base text-slate-400 leading-relaxed">
    <li><strong>Ferry Run</strong> · Pick up three cofounders and catch the last ferry.</li>
    <li><strong>Series B</strong> · Follow the rails after dark and land on the last cable car.</li>
    <li><strong>Demo Day</strong> · Swing the team into four gongs to light the lanterns. Clear the big gong for a bonus run.</li>
  </ul>
  <p class="text-base text-slate-400 leading-relaxed">Keys: arrows steer, Space boosts, Down drifts, F flies in Free ride. Phone: drag to steer, hold the bolt to boost, Drift button.</p>
  <p class="text-xs text-slate-400 leading-relaxed">{NOTES["exit-strategy"]}</p>
  <div class="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-line pt-4 text-sm">
    <a href="{href}" {LINK}>Play Exit Strategy &rarr;</a>
    <a href="{href}#scores" {LINK}>High scores &rarr;</a>
    <a href="play/take-the-chair/" {LINK}>Take the chair &rarr;</a>
    <a href="play/exit-strategy/fifth-chair/" {LINK}>Practice swing &rarr;</a>
  </div>
<div class="share" role="group" aria-label="Share Exit Strategy">
<span class="share-h">Share</span>
<a href="https://x.com/intent/post?text=Exit%20Strategy&amp;url=https%3A%2F%2Fchimericlabs.xyz%2Fgames%2Fplay%2Fexit-strategy%2F" target="_blank" rel="noopener noreferrer">Share on X</a>
<button type="button" data-copy="https://chimericlabs.xyz/games/play/exit-strategy/" hidden>Copy link</button>
</div>
</article>
<article id="waterfront" class="mt-5 flex flex-col gap-3 fl-card">
  <img src="shots/waterfront.jpg" alt="Waterfront: Rivet in a yellow hard hat holding a rocket launcher on the quay" width="1280" height="800" loading="lazy" class="block w-full h-auto border border-line">
  <h2 class="font-serif text-3xl sm:text-4xl text-slate-50">Waterfront</h2>
  <p class="text-base text-slate-400 leading-relaxed">A new shooter in Unreal Engine. Seven fighters meet on a wet city quay in first or third person. Grab weapons and armour, earn outfits with career kills and face the Collector.</p>
  <p class="text-base text-slate-400 leading-relaxed">In development.</p>
</article>
<article id="bread-or-alive" class="mt-5 flex flex-col gap-3 fl-card">
  <a href="play/bread-or-alive/"><img src="shots/bread-or-alive.jpg" alt="Bread or Alive title screen: Rivet on a paddle board in the Hôtel Miette pool" width="1280" height="800" loading="lazy" class="block w-full h-auto border border-line"></a>
  <h2 class="font-serif text-3xl sm:text-4xl text-slate-50">Bread or Alive</h2>
  <p class="text-base text-slate-400 leading-relaxed">Steal the last croissant at the Hôtel Miette. Paint six geese, beat the Baron and dash into the escaping pastry before the sixty-second breakfast bell.</p>
  <p class="text-base text-slate-400 leading-relaxed">Keys: WASD rides, mouse or arrows turn, click fires, Space dashes. Phone: drag the left half to move, hold the right half to fire.</p>
  <div class="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-line pt-4 text-sm">
    <a href="play/bread-or-alive/" {LINK}>Play Bread or Alive &rarr;</a>
    <a href="play/bread-or-alive/#scores" {LINK}>High scores &rarr;</a>
  </div>
</article>
<article id="district" class="mt-5 flex flex-col gap-3 fl-card">
  <video controls playsinline preload="none" width="1280" height="720" poster="../assets/bread-district/foundry.jpg" aria-label="Bread or Alive District gameplay" data-watch-href="https://chimericlabs.xyz/assets/bread-district/district-full.mp4" data-watch-label="Watch the complete CPU round (1:37): Rivet wins 15 to 9 with 25,145 points" data-watch-at="75" data-watch-at-label="Jump to the Gatling streak at 1:15" data-watch-get="https://github.com/chimera-defi/chimericlabs-llc/releases/download/bread-district/Bread-or-Alive-District-linux-x64.tar.gz" data-watch-get-label="Download for Linux x64 · 408 MB" data-watch-get-note="Extract and run ./BreadOrAlive.sh on a Vulkan-capable PC. WASD moves, left click fires, Q swaps guns and V changes view." class="block w-full h-auto border border-line">
    <source src="../assets/bread-district/foundry.mp4" type="video/mp4">
  </video>
  <h2 class="font-serif text-2xl text-slate-100">Bread or Alive · District</h2>
  <p class="text-base text-slate-400 leading-relaxed">Run through the neon racks to grab a rocket launcher and a Gatling gun. Beat five rivals to 15 kills. Bank your bounty on the gold pads or risk it for a bigger payday. Take the Collector’s crown. One player against five CPU rivals, scores saved on your device. WASD to move, left click to fire, Q to switch, V for first or third person, C to inspect. Download for Linux x64 (408 MB, needs a Vulkan graphics card), extract and run ./BreadOrAlive.sh.</p>
  <div class="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-line pt-4 text-sm">
    <a href="https://github.com/chimera-defi/chimericlabs-llc/releases/download/bread-district/Bread-or-Alive-District-linux-x64.tar.gz" {LINK}>Download for Linux &rarr;</a>
    <a href="https://github.com/chimera-defi/chimericlabs-llc/releases/tag/bread-foundry" {LINK}>Earlier Foundry release &rarr;</a>
  </div>
</article>"""


def main():
    out = HERE / "index.html"
    if out.is_symlink() or out.resolve().parent != HERE.resolve():
        raise SystemExit(f"games/build: refusing symlinked output {out}")
    try:
        if out.stat().st_nlink > 1:
            raise SystemExit(f"games/build: refusing hardlinked output {out}")
        if out.exists() and not out.is_file():
            raise SystemExit(f"games/build: refusing non-regular output {out}")
    except OSError:
        pass
    try:
        site = check_input(HERE.parent / "research.html").read_text()
    except ValueError as error:
        raise SystemExit(f"games/build: {error}")
    head = site[:site.index('<script type="application/ld+json"')]
    head = head.replace('<meta charset="UTF-8" />', '<meta charset="UTF-8" /><script src="/games/es/index.js"></script><script src="/games/es.js"></script>', 1)
    head = re.sub(r"<title>.*?</title>", f"<title>{TITLE}</title>", head)
    head = re.sub(r'(<meta\s+name="description"\s+content=")[^"]*', lambda m: m[1] + DESC, head)
    head = head.replace("https://chimericlabs.xyz/research.html", "https://chimericlabs.xyz/games/")
    head = head.replace('href="assets/', 'href="../assets/')
    body = site[site.index("<body"):site.index("<main")]
    foot = site[site.index("<footer"):]
    for part in ("body", "foot"):
        text = {"body": body, "foot": foot}[part]
        text = re.sub(r'href="(index\.html|portfolio\.html|research\.html)', r'href="../\1', text)
        text = text.replace(' aria-current="page"', "").replace('href="../games/"', 'href="./" aria-current="page"').replace('href="games/"', 'href="./" aria-current="page"')
        # research.html marks itself active by colour too; move that to Games
        on, off = "sm:text-sm text-slate-200 transition-colors", "sm:text-sm text-slate-400 hover:text-slate-200 transition-colors"
        text = text.replace(on, off).replace(f'aria-current="page" class="site-nav-link inline-flex min-h-11 min-w-11 items-center {off}', f'aria-current="page" class="site-nav-link inline-flex min-h-11 min-w-11 items-center {on}')
        body, foot = (text, foot) if part == "body" else (body, text)
    sections = "\n".join(
        f'<h2 id="{key}" class="fl-label mt-14 mb-6">{html.escape(name)}</h2>{ARCADE_LINK if key == "arcade" else ""}\n<div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">\n'
        + "\n".join(card(*g) for g in games if g[0] != "exit-strategy") + "\n</div>"
        for key, name, games in GROUPS)
    count = 1 + sum(len(g) for k, _, g in GROUPS if k not in ("trip", "studies"))  # + Bread or Alive's own block
    studies = sum(len(g) for k, _, g in GROUPS if k == "studies")
    main_html = f"""<main class="pt-14 share-inset">
<section class="border-b border-line" aria-labelledby="games-heading">
<div class="mx-auto max-w-6xl px-5 sm:px-8 py-[calc(var(--section-y)/2)]">
<h1 id="games-heading" class="break-words font-serif text-3xl sm:text-5xl text-slate-50">Games</h1>
{feature()}
<p class="mt-5 text-slate-400 leading-relaxed max-w-xl">{count} games and {studies} playable studies built by our Astra agents, free to play in your browser. The big 3D ones are large downloads and run best on a computer.</p>
{sections}
</div>
</section>
</main>
"""
    old = out.read_text() if out.exists() else ""
    page = head + "</head>\n\n" + body + main_html + foot
    share_meta = re.search(r"<!-- share:meta -->.*?<!-- /share:meta -->\n?", old, re.S)
    if share_meta:
        page = page.replace("</head>", share_meta.group(0) + "</head>", 1)
    video_bar = re.search(r"<!-- share:bar video -->.*?<!-- /share:bar -->\n?", old, re.S)
    if video_bar:
        page = page.replace("</video>\n", "</video>\n" + video_bar.group(0) + "\n", 1)
    page_bar = re.search(r"<!-- share:bar -->.*?<!-- /share:bar -->\n?", old, re.S)
    if page_bar:
        page = page.replace("</main>", page_bar.group(0) + "</main>", 1)
    write_text(out, page)
    print(count, "games,", studies, "studies")


if __name__ == "__main__":
    main()

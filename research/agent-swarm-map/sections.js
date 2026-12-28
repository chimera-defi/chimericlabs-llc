/* The article's sections: every one open, each a native disclosure the reader may shut. A section's heavy
   files are asked for only when it comes near; an address or a contents entry with its name opens it, and an
   address of a map view ("#team.all.research") goes to the map. */
function initSections() {
  "use strict";
  const $ = function (id) { return document.getElementById(id); };
  const all = Array.prototype.slice.call(document.querySelectorAll("details.sec"));
  // names the page had before still find their section
  const WAS = { moves: "talk", shift: "changed", spend: "tokens", teams: "who", "fleet-work": "finished", counting: "method" };

  const files = {};
  function load(name, src) {
    if (window[name]) return Promise.resolve();
    return (files[name] = files[name] || new Promise((done, fail) => {
      const s = document.createElement("script");
      s.src = src;
      s.onload = function () { if (window[name]) done(); else fail(); };
      s.onerror = function () { delete files[name]; s.remove(); fail(); };
      document.body.appendChild(s);
    }));
  }
  const failed = function (el) { el.textContent = "The data file did not load. Reload the page to try again."; };
  function work() {
    return load("WORK", "data/work.js").then(() => {
      document.querySelectorAll(".wk-mount").forEach((el) => {
        if (!el.firstChild) window.mountWork(el, el.dataset.parts.split(","), $("work-rules"));
      });
      if (window.fillWork) window.fillWork();
    }, () => { document.querySelectorAll(".wk-mount").forEach(failed); });
  }
  const replayData = function () { return load("REPLAY", "data/replay.js"); };
  let full = null;
  function replay() {
    return full || (full = replayData().then(() => { const box = $("replay-mount"); window.mountReplay(box, $(box.dataset.more)); motion(box.querySelector(".rp-stage"), $("rp-play"), window.replayView.begin); window.drawProviders(); }, () => { full = null; failed($("replay-mount")); }));
  }
  function mycelium() {
    return Promise.all([replayData(), load("mountMycelium", "mycelium.js")]).then(() => { window.mountMycelium($("myc-mount")); motion($("myc-mount").querySelector(".my-stage"), $("myc-play")); }, () => { failed($("myc-mount")); });
  }
  function tokens() { return replayData().then(() => { window.drawProviders(); }, () => { failed($("providers")); }); }

  function near(el, run, margin) {
    if (!el) return;
    if (!window.IntersectionObserver) { run(); return; }
    const seen = new IntersectionObserver((entries) => {
      if (entries.some((e) => { return e.isIntersecting; })) { seen.disconnect(); run(); }
    }, { rootMargin: margin });
    seen.observe(el);
  }
  near($("finished"), work, "900px");
  near($("talk"), work, "900px");
  near($("method"), work, "900px");
  near($("replay-mount"), replay, "600px");
  near($("myc-mount"), mycelium, "600px");
  near($("providers"), tokens, "900px");

  const calm = !!(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);
  const moves = !calm && !!window.IntersectionObserver;
  // the film and the demo clips play while most of one is on screen, unless the reader paused it or asked for less motion
  if (moves) {
    const clips = new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        const v = e.target;
        if (e.intersectionRatio >= .6) { delete v.dataset.away; if (!v.dataset.stopped) { v.muted = true; const p = v.play(); if (p) p.catch(() => {}); } }
        else { if (!v.paused) v.dataset.away = "1"; v.pause(); }
      });
    }, { threshold: .6 });
    document.querySelectorAll(".asm-demos video, .film video").forEach((v) => {
      v.addEventListener("pause", () => { if (!v.dataset.away) v.dataset.stopped = "1"; });
      v.addEventListener("play", () => { delete v.dataset.stopped; });
      clips.observe(v);
    });
  }
  // the replay and the mycelium the same way, through their own Play button; `begin` starts one from a day of its own
  function motion(stage, button, begin) {
    if (!moves || !stage || !button) return;
    const playing = () => button.textContent === "Pause";
    let stopped = false, ours = false;
    const press = () => { ours = true; button.click(); ours = false; };
    button.addEventListener("click", () => { if (!ours) stopped = !playing(); });
    // a reader who moves the day, or asks for the whole period, has taken over
    const took = () => { stopped = true; };
    const box = stage.closest(".asm-viz");
    box.addEventListener("input", took);
    box.addEventListener("click", (e) => { if (e.target.closest("#rp-all, .rp-chart")) took(); });
    stage.addEventListener("keydown", (e) => { if (e.target.id === "rp-swarm" && /^Arrow(Left|Right)$/.test(e.key)) took(); });
    new IntersectionObserver((entries) => {
      const on = entries[entries.length - 1].intersectionRatio >= .6;
      if (on && !stopped && !playing()) { if (begin) begin(); else press(); }
      else if (!on && playing()) press();
    }, { threshold: [0, .6] }).observe(stage);
  }

  // The pictures tilt in and out with the scroll (page.css). Where a browser has no scroll timelines, each settles
  // from a slight tilt instead, once, and is flat for good as soon as it is touched.
  const flat = function (el) { el.classList.remove("is-tilted"); };
  if (moves && !location.hash && !(window.CSS && CSS.supports("animation-timeline: view()"))) {
    const rise = new IntersectionObserver((entries) => {
      entries.forEach((e) => { if (e.isIntersecting) { rise.unobserve(e.target); flat(e.target); } });
    }, { rootMargin: "0px 0px -35% 0px" });
    document.querySelectorAll(".asm-viz").forEach((el) => {
      if (el.getBoundingClientRect().top < window.innerHeight * .65) return;
      el.classList.add("is-tilted");
      ["pointerenter", "pointerdown", "focusin"].forEach((t) => { el.addEventListener(t, () => { flat(el); }); });
      rise.observe(el);
    });
  }
  // the preview cards lean toward the pointer
  const fan = document.querySelector(".asm-fan");
  if (fan && !calm) {
    const lean = (x, y) => { fan.style.setProperty("--mx", x.toFixed(3)); fan.style.setProperty("--my", y.toFixed(3)); };
    fan.addEventListener("pointermove", (e) => {
      if (e.pointerType !== "mouse") return;
      const r = fan.getBoundingClientRect();
      lean((e.clientX - r.left) / r.width - .5, (e.clientY - r.top) / r.height - .5);
    });
    fan.addEventListener("pointerleave", () => { lean(0, 0); });
  }

  function named(hash) {
    const id = hash.slice(1), d = $(WAS[id] || id);
    return d && all.indexOf(d) >= 0 ? d : null;
  }
  // what an address points at: a section, or the map for one of its views
  function target(hash) {
    const d = named(hash);
    if (d) return { box: d, at: d };
    const viz = /^#(replay|commits-film|mycelium)$/.test(hash) ? $(hash.slice(1)) : /^#(map|team|job|kind|repo)(\.|$)/.test(hash) ? $("map-view") : null;
    return viz ? { at: viz } : null;
  }
  // Work and replay mount above later sections and move them. The place is held until the reader takes over.
  let held = null;
  function hold() { if (held) held.scrollIntoView({ behavior: "instant" }); }
  ["wheel", "touchstart", "pointerdown", "keydown"].forEach((type) => { window.addEventListener(type, () => { held = null; }, { passive: true }); });
  if (window.ResizeObserver) new ResizeObserver(hold).observe(document.body);
  function go(hash) {
    const t = target(hash);
    if (!t) return;
    if (t.box) t.box.open = true;
    held = t.at;
    if (held.classList.contains("asm-viz")) flat(held);
    hold();
    Promise.all([work(), replay()]).then(hold);
  }
  window.addEventListener("hashchange", () => { go(location.hash); });
  document.addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest('a[href^="#"]');
    if (a && target(a.hash) && a.hash === location.hash) { e.preventDefault(); go(a.hash); }
  });
  go(location.hash);
  window.addEventListener("load", hold);

  // paper shows every section
  let shut = [];
  window.addEventListener("beforeprint", () => { shut = Array.prototype.slice.call(document.querySelectorAll("details:not([open])")); shut.forEach((d) => { d.open = true; }); work(); replay(); mycelium(); });
  window.addEventListener("afterprint", () => { shut.forEach((d) => { d.open = false; }); });
}
initSections();

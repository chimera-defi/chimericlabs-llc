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
    return full || (full = replayData().then(() => { window.mountReplay($("replay-mount")); window.drawProviders(); }, () => { full = null; failed($("replay-mount")); }));
  }
  function mycelium() {
    return Promise.all([replayData(), load("mountMycelium", "mycelium.js")]).then(() => { window.mountMycelium($("myc-mount")); }, () => { failed($("myc-mount")); });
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
  near($("replay-mount"), replay, "900px");
  near($("myc-mount"), mycelium, "900px");
  near($("providers"), tokens, "900px");

  // a demo clip plays while most of it is on screen, unless the reader paused it or asked for less motion
  if (window.IntersectionObserver && !(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches)) {
    const clips = new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        const v = e.target;
        if (e.isIntersecting && !v.dataset.stopped) { const p = v.play(); if (p) p.catch(() => {}); }
        else if (!e.isIntersecting) { v.dataset.away = "1"; v.pause(); }
        if (e.isIntersecting) delete v.dataset.away;
      });
    }, { threshold: .6 });
    document.querySelectorAll(".asm-demos video").forEach((v) => {
      v.addEventListener("pause", () => { if (!v.dataset.away) v.dataset.stopped = "1"; });
      v.addEventListener("play", () => { delete v.dataset.stopped; });
      clips.observe(v);
    });
  }

  function named(hash) {
    const id = hash.slice(1), d = $(WAS[id] || id);
    return d && all.indexOf(d) >= 0 ? d : null;
  }
  // what an address points at: a section, or the map for one of its views
  function target(hash) {
    const d = named(hash);
    if (d) return { box: d, at: d };
    const map = /^#(team|job|kind|repo)(\.|$)/.test(hash) && document.querySelector(".asm-stage");
    return map ? { at: map } : null;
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
    hold();
    Promise.all([work(), replay()]).then(hold);
  }
  window.addEventListener("hashchange", () => { go(location.hash); });
  document.addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest('a[href^="#"]');
    if (a && named(a.hash) && a.hash === location.hash) { e.preventDefault(); go(a.hash); }
  });
  go(location.hash);
  window.addEventListener("load", hold);

  // paper shows every section
  let shut = [];
  window.addEventListener("beforeprint", () => { shut = Array.prototype.slice.call(document.querySelectorAll("details:not([open])")); shut.forEach((d) => { d.open = true; }); work(); replay(); mycelium(); });
  window.addEventListener("afterprint", () => { shut.forEach((d) => { d.open = false; }); });
}
initSections();

// The biggest teams from inside: each one's largest swarms on a branch, every swarm a cloud of its agents.
// The idea of a tree of processes is from tangemicioglu/daemon-swarm (MIT); no code copied.
function initDaemonMap() {
  "use strict";
  const section = document.getElementById("daemon-map"), all = (window.FLOW || {}).inside || [];
  if (!section) return;
  const asof = document.getElementById("asof"), stamp = (window.FLOW || {}).as_of;
  if (asof && !asof.textContent && stamp) asof.textContent = "Counted " + new Date(stamp).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZoneName: "short" }) + ".";
  const TONES = [["lead", "Lead session"], ["sub", "Subagents"], ["script", "Script calls"], ["codex", "Codex"], ["deepseek", "DeepSeek queue jobs"], ["queue", "Other queue jobs"]];
  const STEP = 2.35, DOT = 1.75;                    // the spiral's pitch and a dot's radius
  const fmt = function (n) { return Number(n).toLocaleString("en-US"); };
  const esc = function (s) { return String(s).replace(/[&<>"]/g, (c) => { return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]; }); };
  const title = document.querySelector("h1") ? 2 : 1;   // alone (daemon.html) its title is the page's
  const head = "<h" + title + ' class="ds-title" id="dm-title">Inside the biggest teams</h' + title + ">";
  if (!all.length) { section.innerHTML = head + '<p class="asm-sub">The data file did not load.</p>'; return; }

  const hasPeriods = all.some((t) => { return Array.isArray(t.periods) && t.periods.length; });
  const periods = (window.FLOW || {}).periods || [];
  function pickedPeriod() {
    const b = document.querySelector("[data-period][aria-pressed='true']");
    return b ? b.dataset.period : "all";
  }
  function shownTeams() {
    let key = pickedPeriod(), i = periods.map((p) => { return p.key; }).indexOf(key);
    if (!hasPeriods) return { teams: all, label: "" };
    if (i < 0) i = 0;
    return { teams: all.map((t) => { return t.periods && t.periods[i] ? t.periods[i] : { agents: t.agents, swarms: t.swarms || [] }; }),
             label: periods[i] ? periods[i].label : "" };
  }

  function render() {
    const view = shownTeams(), teams = view.teams;
    const most = Math.max.apply(null, [].concat.apply([], teams.map((t) => { return t.swarms.map((s) => { return s[1]; }); })));
    const PER = Math.max(1, 5 * Math.ceil(most / 1800));   // agents a dot, so that the largest swarm stays a cloud
    // Dots of each tone, rounded so that the cloud keeps its size; a lead and a small swarm still show.
    function dots(tones) {
      let sum = 0, had = 0;
      const out = tones.map((n) => { sum += n; const to = Math.round(sum / PER), k = to - had; had = to; return k; });
      if (tones[0] && !out[0]) out[0] = 1;
      if (!out.some(Boolean)) out[tones.indexOf(Math.max.apply(null, tones))] = 1;
      return [].concat.apply([], out.map((k, tone) => { return Array.from({ length: k }, () => { return tone; }); }));
    }
    function cloud(tones) {
      const list = dots(tones), groups = TONES.map(() => { return ""; }), r = STEP * Math.sqrt(list.length) + DOT + 1;
      list.forEach((tone, i) => {
        const far = i ? STEP * Math.sqrt(i + 0.5) : 0, turn = i * 2.39996;   // a sunflower: the lead in the middle
        groups[tone] += '<circle cx="' + (far * Math.cos(turn)).toFixed(1) + '" cy="' + (far * Math.sin(turn)).toFixed(1) + '" r="' + (i || tone ? DOT : 2.6) + '"/>';
      });
      return '<li style="--r:' + r.toFixed(1) + 'px"><svg aria-hidden="true" width="' + (2 * r).toFixed(1) + '" height="' + (2 * r).toFixed(1) + '" viewBox="' + [-r, -r, 2 * r, 2 * r].map((v) => { return v.toFixed(1); }).join(" ") + '">' +
        groups.map((g, i) => { return g && '<g class="dm-' + TONES[i][0] + '">' + g + "</g>"; }).join("") + "</svg>";
    }

    const used = TONES.filter((t, i) => { return teams.some((team) => { return team.swarms.some((s) => { return s[2][i] > 0; }); }); });
    const where = view.label && pickedPeriod() !== "all" ? " in " + view.label : "";
    const whole = hasPeriods ? "" : " This data file has no period breakdown, so it covers the whole record.";
    section.innerHTML = head + '<p class="asm-sub">Each team’s five largest swarms' + esc(where) + ': a lead session with its agents, or a batch of queue jobs.' + esc(whole) + "</p>" +
      '<ul class="dm-key">' + used.map((t) => { return '<li><i class="asm-c-' + t[0] + '"></i>' + t[1] + "</li>"; }).join("") + "<li>1 dot = " + PER + " agents</li></ul>" +
      '<div class="dm-teams">' + all.map((t, i) => {
        const team = teams[i] || { agents: 0, swarms: [] };
        return '<div><h' + (title + 1) + ' class="dm-name">' + esc(t.label) + " <small>" + fmt(team.agents) + " agents</small></h" + (title + 1) + '><ul class="dm-tree">' +
          team.swarms.map((s) => { return cloud(s[2]) + "<span>" + esc(s[0]) + " <small>" + fmt(s[1]) + "</small></span></li>"; }).join("") + "</ul></div>";
      }).join("") + "</div>";
  }

  document.querySelectorAll("[data-period]").forEach((b) => { b.addEventListener("click", render); });
  window.addEventListener("hashchange", render);
  render();
}
initDaemonMap();

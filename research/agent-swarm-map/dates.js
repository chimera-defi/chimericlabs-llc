/* One way to write a date on the pages: "15 Dec", or with the year "15 Dec 2026". */
(function (w) {
  "use strict";
  const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  // "2026-12-15", a full time stamp and "12-15" all read "15 Dec"
  function day(s, year) {
    const p = String(s).slice(0, 10).split("-");
    return Number(p[p.length - 1]) + " " + MON[p[p.length - 2] - 1] + (year && p.length === 3 ? " " + p[0] : "");
  }
  function month(m) { const p = String(m).split("-"); return MON[p[1] - 1] + " " + p[0]; }
  // dates written into notes, labels and table cells by the extractors
  const SHORT = "(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\\d|3[01])";
  const RULES = [
    [/\b20\d\d-\d\d-\d\d(?:T[\d:]+(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?)?/g, function (s) { return day(s); }],
    [/\b20\d\d-(?:0[1-9]|1[0-2])\b/g, month],
    [new RegExp("^(" + SHORT + ")(?= to |\\s\\(|$)"), function (s) { return day(s); }],
    [new RegExp("\\b(since|before|from|to|on|until) (" + SHORT + ")\\b", "gi"), function (_s, word, d) { return word + " " + day(d); }]
  ];
  function text(s) { return RULES.reduce(function (out, r) { return out.replace(r[0], r[1]); }, String(s)); }
  w.DAY = { day: day, month: month, text: text };
})(window);

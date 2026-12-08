// Regression for issue 301: headline, chart and attribution use one commit rule under "Exclude Jul-Aug Codex spike".
// Run: node scripts/token-usage/test_exclusion.mjs
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const html=readFileSync(new URL('../../research/token-usage/index.html',import.meta.url),'utf8');
const grab=re=>{const m=re.exec(html);assert(m,'missing '+re);return m[0]};
const code=[
 grab(/const spikeCommitDay=.*\n/),
 grab(/function commitsInRange\(.*\n/),
 grab(/function commitBuckets\(granularity,from\)\{[\s\S]*?\n\}\n/),
 grab(/const key=\(d,g\)=>.*\n/),
].join('\n')+';\nthis.logRows=()=>'+grab(/DATA\.commit_log\.months\.map\(r=>spikeCommitDay\(r\.date\)&&r\.codex\?\{\.\.\.r,codex:0\}:r\)/)+';';
const months=[{date:'2026-06-01',codex:3},{date:'2026-07-01',codex:469},{date:'2026-08-01',codex:769},{date:'2026-09-01',codex:4}];
const rows=[
 {date:'2026-06-30',human:1,claude:2,codex:3,claude_codex:0,other:0,total:6},
 {date:'2026-07-15',human:1,claude:2,codex:5,claude_codex:1,other:0,total:9},
 {date:'2026-07-01',human:0,claude:0,codex:2,claude_codex:0,other:0,total:2},
 {date:'2026-08-31',human:0,claude:0,codex:3,claude_codex:0,other:0,total:3},
 {date:'2026-09-01',human:0,claude:1,codex:4,claude_codex:0,other:0,total:5},
];
const run=range=>{
 const ctx={DATA:{commits:rows,commit_log:{months}},activeRange:range,commitStart:()=>'2026-06-01',rangeEnd:()=>'2026-12-07'};
 vm.createContext(ctx);vm.runInContext(code+';this.f=commitsInRange;this.b=commitBuckets;',ctx);
 const headline=ctx.f().reduce((s,r)=>s+r.total,0);
 const plotted=Object.values(ctx.b('daily')).reduce((s,v)=>s+v.human+v.claude+v.codex+v.claude_codex+v.other,0);
 return {headline,plotted,log:ctx.logRows().map(r=>r.codex)};
};
const full=run('all');
assert.equal(full.headline,25);assert.equal(full.plotted,25,'full view keeps original totals');
const ex=run('exclude');
assert.equal(ex.headline,15,'headline drops the 10 excluded Jul-Aug Codex commits, boundary days included');
assert.deepEqual(full.log,[3,469,769,4]);assert.deepEqual(ex.log,[3,0,0,4],'log chart uses the same rule');
assert.equal(ex.headline,ex.plotted,'headline equals sum of plotted classes');
console.log('ok');

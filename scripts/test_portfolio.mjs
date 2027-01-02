// Issue 302: portfolio inventory under clean fetch, first-page failure, second-page failure.
// Run: node scripts/test_portfolio.mjs
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const html=readFileSync(new URL('../portfolio.html',import.meta.url),'utf8');
const scripts=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
const code=scripts.find(s=>s.includes('fetchAllRepos'));
const snap=/id="repo-snapshot">([\s\S]*?)<\/script>/.exec(html)[1];
const el=()=>({innerHTML:'',textContent:'',value:'updated',checked:true,addEventListener(){},remove(){this.removed=true}});
const live=n=>Array.from({length:n},(_,i)=>({id:i+1,name:'live'+i,fork:false,size:1,archived:false,stargazers_count:0,updated_at:'2026-12-01T00:00:00Z',html_url:'https://x/'+i}));
async function run(responses,wait=20){
 const els={'repo-grid':el(),'repo-loading':el(),'repo-summary':el(),'repo-search':{...el(),value:''},'repo-sort':el(),'hide-archived':el(),'repo-snapshot':{textContent:snap}};
 let calls=0;
 const ctx={setTimeout:(f,ms)=>setTimeout(f,Math.min(ms,wait/2)).unref(),document:{getElementById:id=>els[id]},fetch:()=>{const r=responses[calls++];return Promise.resolve(r)},console};
 vm.createContext(ctx);vm.runInContext(code,ctx);
 await new Promise(r=>setTimeout(r,wait));
 return {els,calls};
}
const ok=rows=>({ok:true,status:200,json:async()=>rows}),fail=s=>({ok:false,status:s});
const n=JSON.parse(snap).repos.filter(r=>!r.archived).length;assert(n>0,'snapshot has repos');
let r=await run([ok(live(100)),ok(live(31).map(x=>({...x,id:x.id+1000})))]);
assert.match(r.els['repo-summary'].textContent,/^131 projects shown$/,'clean fetch shows live count');
r=await run([fail(403)]);
assert.match(r.els['repo-summary'].textContent,new RegExp('^'+n+' projects shown \\(saved list from '),'first-page failure shows snapshot');
assert(r.els['repo-grid'].innerHTML.includes('<article'),'cards rendered');
r=await run([ok(live(100)),fail(403)]);
assert.equal(r.calls,2);
assert.match(r.els['repo-summary'].textContent,new RegExp('^'+n+' projects shown \\(saved list from '),'second-page failure shows complete snapshot, not partial live data');
assert.match(r.els['repo-loading'].textContent,/Showing the saved list/);
// a request that never settles still leaves the saved list on screen at once
r=await run([new Promise(()=>{})],5);
assert.match(r.els['repo-summary'].textContent,new RegExp('^'+n+' projects shown \\(saved list from '),'stalled fetch shows snapshot immediately');
assert(r.els['repo-grid'].innerHTML.includes('<article'));
assert.match(r.els['repo-loading'].textContent,/timed out/);
// GitHub API text is untrusted HTML: escape names, descriptions, languages, tags and links before innerHTML.
const evil=[{id:1,name:'<img src=x onerror=alert(1)>',fork:false,size:1,archived:false,language:'<svg onload=alert(1)>',stargazers_count:1,updated_at:'2026-12-01T00:00:00Z',html_url:'javascript:alert(1)',description:'<script>alert(1)</script>'}];
r=await run([ok(evil)]);
const grid=r.els['repo-grid'].innerHTML;
assert(grid.includes('&lt;script&gt;alert(1)&lt;/script&gt;'),'description is escaped');
assert(!grid.includes('<script>'),'no raw script tag');
assert(!grid.includes('<img')&&!grid.includes('<svg'),'no raw markup from name or language');
assert(!grid.includes('href="javascript:'),'non-GitHub URL is dropped');
assert(!grid.includes('href=""'),'unsafe URL leaves no link to the current page');
console.log('ok');

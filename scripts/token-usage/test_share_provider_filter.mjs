// The provider filter survives a shared chart link. Ported from lane/rv-rb3-gap539-swarm (1c8e249).
// Run: node scripts/token-usage/test_share_provider_filter.mjs
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const html=readFileSync(new URL('../../research/token-usage/index.html',import.meta.url),'utf8');
const grab=re=>{const m=re.exec(html);assert(m,'missing '+re);return m[0]};
const code=[
 grab(/const providerKeys=.*\n/),
 grab(/const readProviderHash=.*\n/),
 grab(/const writeProviderHash=.*\n/),
 grab(/const SHARE_OVERLAYS=.*\n/),
 grab(/function chartState\(\)\{[\s\S]*?\n\}\n/),
 grab(/function applyShared\(hash\)\{[\s\S]*?\n\}\n/),
].join('\n');
const providers=[['claude','Claude'],['codex','Codex'],['subq','SubQ']];
const elements={
 measurement:{value:'m0',options:['m0','m1'],dispatchEvent(){}},
 'more-controls':{open:false},
};
for(const key of ['commits','added','removed','touched'])elements['show-'+key]={checked:key==='commits'};
const ctx={
 PROVIDERS:providers,
 activeProviders:new Set(providers.map(item=>item[0])),
 selectedLanes:new Set([0,1,2,3]),
 activeRange:'all',
 g_:{value:'g0',options:['g0','g1']},
 m_:{value:'m0',options:['m0','m1']},
 cum_:{checked:false},
 ev_:{checked:true},
 window:{location:{hash:''},history:{replaceState:(state,title,url)=>{ctx.window.location.hash=url}}},
 document:{getElementById:id=>elements[id]||null,querySelectorAll:()=>[]},
 draw:()=>{},
 applyProviderChips:()=>{},
 URLSearchParams,
 Event:class{constructor(type){this.type=type}},
};
vm.createContext(ctx);
vm.runInContext(code+';this.chartState=chartState;this.applyShared=applyShared;this.writeProviderHash=writeProviderHash;this.readProviderHash=readProviderHash;',ctx);
assert.deepEqual([...ctx.readProviderHash('#p=claude')],['claude'],'legacy #p= links still parse');
assert.equal(new URLSearchParams(ctx.chartState()).has('p'),false,'all providers on: no p in the link');
ctx.activeProviders=new Set(['claude']);
assert.equal(new URLSearchParams(ctx.chartState()).get('p'),'claude','a provider filter is in the shared link');
assert.equal(ctx.applyShared('#hero?p=codex'),true);
assert.deepEqual([...ctx.activeProviders],['codex'],'opening a shared link restores its provider filter');
ctx.applyShared('#hero?p=none');
assert.deepEqual([...ctx.activeProviders],[],'p=none restores an all-off filter');
ctx.activeProviders=new Set(['subq']);
ctx.writeProviderHash();
assert.match(ctx.window.location.hash,/^#hero\?.*\bp=subq\b/,'toggle writes one #hero link, not #p=');
console.log('ok');

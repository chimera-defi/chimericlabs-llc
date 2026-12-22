import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const html=readFileSync(new URL('../../research/token-usage/index.html',import.meta.url),'utf8');
const drawMatch=/(const MODEL_SHARES=[\s\S]*?\nconst drawProviders=\(\)=>\{[\s\S]*?\n\};)\nfunction drawOutcome/.exec(html);
assert(drawMatch,'model-aware provider drawer missing');
const listenerMatch=/<script id="provider-model-toggle-script">([\s\S]*?)<\/script>/.exec(html);
assert(listenerMatch,'model chip listeners missing');
const shares={
 claude:{groups:['opus','sonnet'],weekly:{'2026-12-14':[.6,.25]},shares:null},
 devin:{groups:['SWE 1.6'],weekly:{'2026-12-14':[.75]},shares:null},
};
const code=drawMatch[1].replace(/const MODEL_SHARES=.*;\nconst hiddenModels=/,`const MODEL_SHARES=${JSON.stringify(shares)};\nconst hiddenModels=`);
const chart={innerHTML:'',attributes:{},getBoundingClientRect:()=>({width:960}),setAttribute(name,value){this.attributes[name]=value;}};
const chip={dataset:{modelChip:'claude:opus'},pressed:'true',listener:null,getAttribute(name){assert.equal(name,'aria-pressed');return this.pressed;},setAttribute(name,value){assert.equal(name,'aria-pressed');this.pressed=value;},addEventListener(name,listener){assert.equal(name,'click');this.listener=listener;}};
const providers=[['claude','Claude','var(--blue)'],['codex','Codex','var(--teal)'],['deepseek','DeepSeek','var(--purple)'],['devin','Devin','var(--orange)'],['gemini','Gemini','var(--data-model-5)'],['grok','Grok','var(--data-model-6)'],['subq','SubQ','var(--data-model-7)'],['free','Free','var(--grey)']];
const row=(date,claude,codex,devin)=>[date,claude,codex,0,devin,0,0,0,0];
const context={
 DATA:{provider_rows:[row('2026-12-14',100,200,400),row('2026-12-15',100,0,0)]},
 PROVIDERS:providers,
 activeProviders:new Set(providers.map(item=>item[0])),
 g_:{value:'weekly'},activeRange:'all',rangeStart:()=> '2026-12-14',rangeEnd:()=> '2026-12-21',
 key:(date,granularity)=>granularity==='daily'?date:'2026-12-14',compact:String,shortDate:String,
 document:{getElementById:id=>id==='provider-chart'?chart:null,querySelectorAll:selector=>selector==='[data-model-chip]'?[chip]:[]},
};
vm.createContext(context);
vm.runInContext(code+';this.draw=drawProviders;',context);
vm.runInContext(listenerMatch[1],context);
const rects=()=>[...chart.innerHTML.matchAll(/<rect\b[^>]*>/g)].map(match=>Object.fromEntries([...match[0].matchAll(/(data-provider|data-model|data-value)="([^"]*)"/g)].map(item=>[item[1],item[2]])));
const total=()=>rects().reduce((sum,item)=>sum+Number(item['data-value']),0);
context.draw();
assert.equal(total(),800);
assert.equal(rects().filter(item=>item['data-model']).length,3);
assert.equal(rects().filter(item=>item['data-model']==='opus').reduce((sum,item)=>sum+Number(item['data-value']),0),120);
assert(chip.listener,'model chip click was not registered');
chip.listener();
assert.equal(chip.pressed,'false');
assert.equal(total(),680);
assert(!rects().some(item=>item['data-model']==='opus'));
chip.listener();
assert.equal(chip.pressed,'true');
assert.equal(total(),800);
context.activeProviders.delete('codex');
context.draw();
assert.equal(total(),600);
assert(!rects().some(item=>item['data-provider']==='codex'));
assert.equal(html.match(/id="provider-chart"/g).length,1);
assert.equal(html.match(/id="provider-model"/g),null);
console.log('ok');

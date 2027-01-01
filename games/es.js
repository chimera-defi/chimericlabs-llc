// Spanish mode (?lang=es) shared by the games; each page sets self.ES_DICT before loading this.
{
const q=new URLSearchParams(location.search).get('lang');
try{if(q)sessionStorage.setItem('lang',q)}catch(e){}
let lang=q;try{lang=q||sessionStorage.getItem('lang')}catch(e){}
// A tab that has browsed in Spanish stays a children's tab: switching to English changes the words, not the games.
let kid=lang==='es';try{if(kid)sessionStorage.setItem('kid','1');kid=sessionStorage.getItem('kid')==='1'}catch(e){}
if(kid){
// The two grown-up games lead on to the next ride or back to the list.
if(/\/Undertow(\.html)?$/.test(location.pathname))location.replace('Tin-Circus.html'+location.hash);
if(/\/One-More-Take(\.html)?$/.test(location.pathname))location.replace('/games/');
}
// One button to swap language: "Español" on an English page, "English" on a Spanish one.
// On <html>, not <body>: it shows while a large page is still loading and survives pages that rewrite the body.
if(self===top){
const b=document.createElement('button');
b.type='button';b.id='lang-switch';b.textContent=lang==='es'?'English':'Español';
const look='position:fixed;z-index:2147483646;margin:0;padding:5px 11px;width:auto;height:auto;min-width:0;min-height:0;border:1px solid #fff8;border-radius:999px;background:#000b;color:#fff;font:600 13px/1.2 system-ui,sans-serif;letter-spacing:0;text-transform:none;cursor:pointer;';
// Pages put their controls in different corners, so the button takes the first edge spot that covers no control or text.
const spots=['top:4px;left:calc(50% - 38px)','bottom:4px;right:4px','bottom:4px;left:calc(50% - 38px)','top:45%;left:0','top:45%;right:0','bottom:4px;left:4px','top:4px;right:4px','top:18%;left:0','top:72%;right:0'];
const covers=()=>{const r=b.getBoundingClientRect();return [.05,.5,.95].some(fx=>[.15,.5,.85].some(fy=>{
 const x=r.left+r.width*fx,y=r.top+r.height*fy,el=document.elementsFromPoint(x,y).find(e=>e!==b);
 if(!el)return false;if(el.closest('button,a,input,select,[role=button]'))return true;
 return [...el.childNodes].some(n=>{if(n.nodeType!==3||!n.nodeValue.trim())return false;const g=document.createRange();g.selectNodeContents(n);return [...g.getClientRects()].some(q=>x>=q.left&&x<=q.right&&y>=q.top&&y<=q.bottom)});
}))};
let at=0;
const place=()=>{for(let i=0;i<spots.length;i++){const s=(at+i)%spots.length;b.style.cssText=look+spots[s];if(!covers()){at=s;return}}b.style.cssText=look+spots[at]};
b.style.cssText=look+spots[0];
for(const n of ['pointerdown','pointerup','mousedown','mouseup','touchstart','touchend','keydown','keyup'])b.addEventListener(n,e=>e.stopPropagation());
b.addEventListener('click',e=>{e.stopPropagation();const u=new URL(location.href);u.searchParams.set('lang',lang==='es'?'en':'es');location.href=u.href});
document.documentElement.appendChild(b);
// Games swap screens at any time and large pages load late, so keep checking; it only moves when in the way.
setInterval(place,1000);
}
if(lang==='es'){
const D=self.ES_DICT||{exact:{},patterns:[]};
const ex=Object.assign(Object.create(null),D.exact),up=Object.create(null);
for(const k in ex)up[k.toUpperCase()]=ex[k];
const pats=[];for(const [r,s] of D.patterns){try{pats.push([new RegExp(r,'i'),s])}catch(e){}}
const memo=new Map();
// const, not function: a function here leaks a global that clashes with a page's own `const one` (Travel).
const one=t=>{
 if(ex[t]!==undefined)return ex[t];
 const caps=t===t.toUpperCase(),u=up[t.toUpperCase()];
 if(u!==undefined)return caps?u.toUpperCase():u;
 for(const [r,s] of pats)if(r.test(t)){const o=t.replace(r,s);return caps?o.toUpperCase():o}
};
const tr=s=>{
 if(typeof s!=='string'||!/[A-Za-z]{2}/.test(s))return s;
 let m=memo.get(s);if(m!==undefined)return m;
 const t=s.trim().replace(/\s+/g,' ');let o=one(t);
 if(o===undefined){const p=t.split(/(\s*[·•|—–]\s*|\s{2,}|:\s+)/);if(p.length>1){let hit=false;const r=p.map((x,i)=>{if(i%2)return x;const y=one(x.trim());if(y!==undefined){hit=true;return y}return x});if(hit)o=r.join('')}}
 m=o===undefined?s:s.match(/^\s*/)[0]+o+s.match(/\s*$/)[0];
 if(memo.size<6000)memo.set(s,m);return m;
};
self.ES_TR=tr;
for(const C of [self.CanvasRenderingContext2D,self.OffscreenCanvasRenderingContext2D]){if(!C)continue;for(const n of ['fillText','strokeText','measureText']){const f=C.prototype[n];C.prototype[n]=function(s,...a){return f.call(this,tr(String(s)),...a)}}}
const ATT=['title','aria-label','placeholder','alt'];
const walk=n=>{
 if(n.nodeType===3){const p=n.parentNode;if(p&&/^(SCRIPT|STYLE)$/.test(p.nodeName))return;const v=tr(n.nodeValue);if(v!==n.nodeValue)n.nodeValue=v;return}
 if(n.nodeType!==1||/^(SCRIPT|STYLE)$/.test(n.nodeName))return;
 for(const a of ATT){const v=n.getAttribute(a);if(v){const w=tr(v);if(w!==v)n.setAttribute(a,w)}}
 for(const c of n.childNodes)walk(c);
};
new MutationObserver(ms=>{for(const m of ms){if(m.type==='childList')m.addedNodes.forEach(walk);else walk(m.target)}}).observe(document.documentElement,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:ATT});
document.documentElement.lang='es';
const fireworks=()=>{
 const c=document.createElement('canvas');c.setAttribute('aria-hidden','true');
 c.style.cssText='position:fixed;inset:0;width:100%;height:100%;pointer-events:none;z-index:2147483647';
 document.body.appendChild(c);const g=c.getContext('2d');c.width=innerWidth;c.height=innerHeight;
 const P=[];let start=performance.now(),next=0,last=start;
 (function f(now){
  const e=(now-start)/1000,dt=Math.min(.05,(now-last)/1000);last=now;
  if(e>next&&e<3.2){next+=.22;const x=c.width*(.15+.7*Math.random()),y=c.height*(.12+.45*Math.random()),h=360*Math.random();for(let i=0;i<70;i++){const a=Math.random()*6.283,v=60+Math.random()*260;P.push({x,y,vx:Math.cos(a)*v,vy:Math.sin(a)*v,l:1,h})}}
  g.clearRect(0,0,c.width,c.height);
  for(const p of P){p.l-=dt*.75;if(p.l<=0)continue;p.vy+=140*dt;p.x+=p.vx*dt;p.y+=p.vy*dt;p.vx*=.985;p.vy*=.985;g.fillStyle='hsla('+p.h+',100%,65%,'+p.l+')';g.beginPath();g.arc(p.x,p.y,3,0,6.283);g.fill()}
  if(e<5)requestAnimationFrame(f);else c.remove();
 })(start);
};
addEventListener('load',()=>{walk(document.documentElement);document.title=tr(document.title);fireworks()});
}
}

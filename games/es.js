// Spanish mode (?lang=es) shared by the games; each page sets self.ES_DICT before loading this.
{
const q=new URLSearchParams(location.search).get('lang');
try{if(q)sessionStorage.setItem('lang',q)}catch(e){}
let lang=q;try{lang=q||sessionStorage.getItem('lang')}catch(e){}
if(lang==='es'){
// Children browse in Spanish: the two grown-up games lead on to the next ride or back to the list.
if(/\/Undertow(\.html)?$/.test(location.pathname))location.replace('Tin-Circus.html'+location.hash);
if(/\/One-More-Take(\.html)?$/.test(location.pathname))location.replace('/games/');
const D=self.ES_DICT||{exact:{},patterns:[]};
const ex=Object.assign(Object.create(null),D.exact),up=Object.create(null);
for(const k in ex)up[k.toUpperCase()]=ex[k];
const pats=[];for(const [r,s] of D.patterns){try{pats.push([new RegExp(r,'i'),s])}catch(e){}}
const memo=new Map();
function one(t){
 if(ex[t]!==undefined)return ex[t];
 const caps=t===t.toUpperCase(),low=t===t.toLowerCase(),u=up[t.toUpperCase()];
 if(u!==undefined)return caps?u.toUpperCase():low?u.toLowerCase():u;
 for(const [r,s] of pats)if(r.test(t)){const o=t.replace(r,s);return caps?o.toUpperCase():low?o.toLowerCase():o}
}
function tr(s){
 if(typeof s!=='string'||!/[A-Za-z]{2}/.test(s))return s;
 let m=memo.get(s);if(m!==undefined)return m;
 const t=s.trim().replace(/\s+/g,' ');let o=one(t);
 if(o===undefined){const p=t.split(/(\s*[·•|—–]\s*|\s{2,}|:\s+)/);if(p.length>1){let hit=false;const r=p.map((x,i)=>{if(i%2)return x;const y=one(x.trim());if(y!==undefined){hit=true;return y}return x});if(hit)o=r.join('')}}
 m=o===undefined?s:s.match(/^\s*/)[0]+o+s.match(/\s*$/)[0];
 if(memo.size<6000)memo.set(s,m);return m;
}
for(const C of [self.CanvasRenderingContext2D,self.OffscreenCanvasRenderingContext2D]){if(!C)continue;for(const n of ['fillText','strokeText','measureText']){const f=C.prototype[n];C.prototype[n]=function(s,...a){return f.call(this,tr(String(s)),...a)}}}
const ATT=['title','aria-label','placeholder','alt'];
function walk(n){
 if(n.nodeType===3){const p=n.parentNode;if(p&&/^(SCRIPT|STYLE)$/.test(p.nodeName))return;const v=tr(n.nodeValue);if(v!==n.nodeValue)n.nodeValue=v;return}
 if(n.nodeType!==1||/^(SCRIPT|STYLE)$/.test(n.nodeName))return;
 for(const a of ATT){const v=n.getAttribute(a);if(v){const w=tr(v);if(w!==v)n.setAttribute(a,w)}}
 for(const c of n.childNodes)walk(c);
}
new MutationObserver(ms=>{for(const m of ms){if(m.type==='childList')m.addedNodes.forEach(walk);else walk(m.target)}}).observe(document.documentElement,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:ATT});
document.documentElement.lang='es';
function fireworks(){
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
}
addEventListener('load',()=>{walk(document.documentElement);document.title=tr(document.title);fireworks()});
}
}

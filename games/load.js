// Loads a game's files with a progress bar, retries and a tap-to-retry message, then starts it.
// games/split.py writes the gameFiles.start() call. GAME_FILES is set only in a saved offline copy.
{
const S=self.GAME_FILES,got={},blobs={},later={},all={},me=document.currentScript?.src;
const FILE=/[0-9a-f]{10}\.(?:webp|jpg|png|mp3|hdr|bin|woff2|mesh\.gz|wasm\.gz)/g;
const MIME={webp:'image/webp',jpg:'image/jpeg',png:'image/png',mp3:'audio/mpeg',js:'text/javascript',woff2:'font/woff2'};
const ext=n=>n.split('?')[0].split('.').pop(),wait=ms=>new Promise(r=>setTimeout(r,ms));
let base='media/',opt={},size=0,have=0,last='';
const es=()=>document.documentElement.lang==='es';
const el=id=>id&&document.getElementById(id);
function say(s){const e=el(opt.text);if(e&&last!==s)e.textContent=last=s}
function bar(x){const e=el(opt.bar);if(!e)return;if(opt.width)e.style.width=Math.round(x*100)+'%';else e.style.setProperty('--progress',x)}
function tick(){const x=Math.min(1,have/size);bar(x*.8);say((es()?'Cargando… ':'Loading… ')+Math.floor(x*100)+(es()?' %':'%'))}
// One try: streams the body, gives up after 20 s without a byte.
async function pull(url,len,on){
 const c=new AbortController();let t,n=0;const arm=()=>{clearTimeout(t);t=setTimeout(()=>c.abort(),20000)};arm();
 try{
  const r=await fetch(url,{signal:c.signal});if(!r.ok)throw Error(r.status+' '+url);
  if(!r.body||!r.body.getReader){const b=new Uint8Array(await r.arrayBuffer());on(b.length);return b}
  let out=new Uint8Array(len||65536);
  for(const g=r.body.getReader();;){const {done,value}=await g.read();if(done)break;arm();
   if(n+value.length>out.length){const o=new Uint8Array(Math.max(out.length*2,n+value.length));o.set(out);out=o}
   out.set(value,n);n+=value.length;on(value.length)}
  if(len&&n<len)throw Error('short '+url);
  return n===out.length?out:out.slice(0,n);
 }catch(e){on(-n);throw e}finally{clearTimeout(t)}
}
async function get(url,len,on=()=>{},tries=4){for(let i=1;;i++)try{return await pull(url,len,on)}catch(e){if(i>=tries)throw e;await wait(400*2**i)}}
const u64=s=>{const a=atob(s.slice(s.indexOf(',')+1)),b=new Uint8Array(a.length);for(let i=0;i<a.length;i++)b[i]=a.charCodeAt(i);return b};
const data=n=>S?Promise.resolve(u64(S[n])):got[n]?Promise.resolve(got[n]):later[n]||(later[n]=get(base+n).catch(e=>{delete later[n];throw e}));
// Gzip reader for browsers without DecompressionStream (iOS before 16.4).
function gunzip(s){
 let p=10;const f=s[3];if(f&4)p+=2+s[p]+(s[p+1]<<8);if(f&8)while(s[p++]);if(f&16)while(s[p++]);if(f&2)p+=2;
 const z=s.length,out=new Uint8Array(s[z-4]+s[z-3]*256+s[z-2]*65536+s[z-1]*16777216);let o=0,hold=0,bits=0;
 const need=n=>{while(bits<n){hold|=s[p++]<<bits;bits+=8}},take=n=>{if(!n)return 0;need(n);const v=hold&(1<<n)-1;hold>>>=n;bits-=n;return v};
 const tree=l=>{const c=new Uint16Array(16),w=new Uint16Array(16),y=new Uint16Array(l.length);for(const x of l)c[x]++;c[0]=0;for(let i=1;i<16;i++)w[i]=w[i-1]+c[i-1];l.forEach((x,i)=>{if(x)y[w[x]++]=i});return [c,y]};
 const sym=([c,y])=>{let code=0,first=0,at=0;for(let i=1;i<16;i++){if(!bits){hold=s[p++];bits=8}code|=hold&1;hold>>>=1;bits--;const n=c[i];if(code-n<first)return y[at+code-first];at+=n;first=first+n<<1;code<<=1}throw Error('gzip')};
 const LB=[3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258],LE=[0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0];
 const DB=[1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577],O=[16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15];
 for(let end=0;!end;){end=take(1);const k=take(2);
  if(!k){hold=bits=0;const n=s[p]|s[p+1]<<8;p+=4;out.set(s.subarray(p,p+n),o);o+=n;p+=n;continue}
  let a,b;if(k===1){a=Array(288).fill(8);a.fill(9,144,256);a.fill(7,256,280);b=Array(30).fill(5)}
  else{const nl=take(5)+257,nd=take(5)+1,nc=take(4)+4,c=Array(19).fill(0);for(let i=0;i<nc;i++)c[O[i]]=take(3);const h=tree(c),l=[];
   while(l.length<nl+nd){const x=sym(h);if(x<16)l.push(x);else{const v=x===16?l[l.length-1]:0;let n=x===16?3+take(2):x===17?3+take(3):11+take(7);while(n--)l.push(v)}}a=l.slice(0,nl);b=l.slice(nl)}
  a=tree(a);b=tree(b);
  for(;;){const x=sym(a);if(x<256)out[o++]=x;else if(x===256)break;else{let n=LB[x-257]+take(LE[x-257]);const d=sym(b),q=DB[d]+take(d<4?0:(d>>1)-1);for(;n--;o++)out[o]=out[o-q]}}}
 return out;
}
const inflate=async b=>{if(self.DecompressionStream)try{return new Uint8Array(await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer())}catch(e){}return gunzip(b)};
// Rebuilds a GLB from the compact form split.py writes (see pack_glb there).
function mesh(b){
 const v=new DataView(b.buffer,b.byteOffset),h=JSON.parse(new TextDecoder().decode(b.subarray(4,4+v.getUint32(0,true))));
 let p=4+v.getUint32(0,true);const out=new Uint8Array(h.size),dv=new DataView(out.buffer);
 for(const [o,n] of h.raw){out.set(b.subarray(p,p+n),o);p+=n}
 for(const {k,o,n,c,s,m,d} of h.parts){
  const wide=k==='f'||k==='i',col=[];
  for(let j=0;j<(k==='n'?2:c);j++){const a=new Int32Array(n);let x=0;
   for(let i=0;i<n;i++){let z=b[p+i];if(wide)z|=b[p+n+i]<<8;x=x+(z>>1^-(z&1))&(wide?65535:255);a[i]=x}
   p+=wide?2*n:n;col.push(a)}
  if(k==='n'){const [X,Y]=col;for(let i=0;i<n;i++){let x=X[i]/127-1,y=Y[i]/127-1,z=1-Math.abs(x)-Math.abs(y);if(z<0){const t=x;x=(1-Math.abs(y))*(x<0?-1:1);y=(1-Math.abs(t))*(y<0?-1:1)}const l=Math.hypot(x,y,z),q=o+i*s;dv.setFloat32(q,x/l,true);dv.setFloat32(q+4,y/l,true);dv.setFloat32(q+8,z/l,true)}}
  else for(let j=0;j<c;j++){const a=col[j];
   if(k==='f')for(let i=0;i<n;i++)dv.setFloat32(o+i*s+4*j,m[j]+a[i]*d,true);
   else if(k==='i')for(let i=0;i<n;i++)dv.setUint16(o+i*s+2*j,a[i],true);
   else if(k==='w')for(let i=0;i<n;i++)dv.setUint16(o+i*s+2*j,a[i]*257,true);
   else for(let i=0;i<n;i++)out[o+i*s+j]=a[i]}
 }
 return out;
}
self.gameFiles={
 // Address of a picture: the copy already in memory, else its file.
 u:n=>S?S[n]:got[n]?blobs[n]||(blobs[n]=URL.createObjectURL(new Blob([got[n]],{type:MIME[ext(n)]}))):base+n,
 // Bytes of a file the game waited for.
 b:n=>S?u64(S[n]):got[n],
 // Is this an address of one of our own pictures?
 img:s=>typeof s==='string'&&(/^(data:image\/|blob:)/.test(s)||s.startsWith(base)),
 // Sound, decoded for an audio context.
 dec:(c,n)=>data(n).then(b=>{delete later[n];return c.decodeAudioData(b.slice().buffer)}),
 // Unpacked file, dropped from memory once handed over.
 async take(n){let b=await data(n);delete got[n];delete later[n];if(/\.gz$/.test(n))b=await inflate(b);if(/\.mesh\.gz$/.test(n))b=mesh(b);return b.byteOffset||b.length!==b.buffer.byteLength?b.slice().buffer:b.buffer},
 // Progress of the game's own start-up, the last fifth of the bar.
 p:x=>S?x:.8+.2*x,
 // Files worth having before they are asked for, one at a time, once the game is up.
 async soon(list){if(S)return;await wait(1500);for(const n of list)try{await data(n)}catch(e){}},
 // The whole game as one script with its files inside, for the offline copy.
 async save(own){
  if(S)return own;
  const text=async u=>new TextDecoder().decode(await get(u)),[loader,game]=await Promise.all([text(me),text(opt.js)]);
  for(const n of new Set((game+document.documentElement.outerHTML).match(FILE)||[])){const b=await get(base+n);let s='';for(let i=0;i<b.length;i+=32768)s+=String.fromCharCode.apply(null,b.subarray(i,i+32768));all[n]='data:'+(MIME[ext(n)]||'application/octet-stream')+';base64,'+btoa(s)}
  return 'self.GAME_FILES='+JSON.stringify(all)+';\n'+loader+'\n'+game;
 },
 // Text with our file addresses swapped for the files themselves, after save().
 inline:s=>s.replace(/(?:\.\.\/)?media\/([0-9a-f]{10}(?:\.[a-z0-9]+)+)/g,(m,n)=>all[n]||m),
 async start(o){
  opt=o;base=o.base||base;
  const jobs=[[o.js,o.size],...Object.entries(o.need)];size=jobs.reduce((t,j)=>t+j[1],0);
  let paint=setInterval(tick,120);tick();
  let code;
  const one=async([n,len])=>{if(n===o.js?code:got[n])return;const b=await get(n===o.js?n:base+n,len,k=>{have+=k});if(n===o.js)code=b;else got[n]=b};
  const dom=new Promise(r=>document.readyState==='loading'?addEventListener('DOMContentLoaded',r,{once:true}):r());
  for(;;){
   const bad=(await Promise.allSettled(jobs.map(one))).some(r=>r.status==='rejected');
   if(!bad)break;
   clearInterval(paint);await dom;say(es()?'Se cortó la conexión. Toca para seguir cargando.':'The connection dropped. Tap to keep loading.');
   await new Promise(r=>{for(const e of ['pointerdown','keydown','online'])addEventListener(e,r,{once:true})});paint=setInterval(tick,120);tick();
  }
  clearInterval(paint);await dom;tick();
  const s=document.createElement('script');s.src=URL.createObjectURL(new Blob([code],{type:MIME.js}));code=null;
  s.onload=()=>{URL.revokeObjectURL(s.src)};document.body.append(s);
 }
};
}

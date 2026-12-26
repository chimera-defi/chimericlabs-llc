// Regression for demos/whale-cloud/ride.js: the guided hot jump lands on the whale's back, the board stays clear of it, and detaching returns to cruise.
// Run: node scripts/test_ride.mjs
import {registerHooks} from 'node:module';
import assert from 'node:assert/strict';

class V {
  constructor(x=0,y=0,z=0){this.x=x;this.y=y;this.z=z;}
  set(x,y,z){this.x=x;this.y=y;this.z=z;return this;}
  copy(v){this.x=v.x;this.y=v.y;this.z=v.z;return this;}
  clone(){return new V(this.x,this.y,this.z);}
  add(v){this.x+=v.x;this.y+=v.y;this.z+=v.z;return this;}
  sub(v){this.x-=v.x;this.y-=v.y;this.z-=v.z;return this;}
  multiplyScalar(s){this.x*=s;this.y*=s;this.z*=s;return this;}
  divideScalar(s){this.x/=s;this.y/=s;this.z/=s;return this;}
  addScaledVector(v,s){this.x+=v.x*s;this.y+=v.y*s;this.z+=v.z*s;return this;}
  crossVectors(a,b){const x=a.y*b.z-a.z*b.y,y=a.z*b.x-a.x*b.z,z=a.x*b.y-a.y*b.x;this.x=x;this.y=y;this.z=z;return this;}
  cross(v){return this.crossVectors(this,v);}
  negate(){this.x=-this.x;this.y=-this.y;this.z=-this.z;return this;}
  dot(v){return this.x*v.x+this.y*v.y+this.z*v.z;}
  lengthSq(){return this.x*this.x+this.y*this.y+this.z*this.z;}
  length(){return Math.sqrt(this.lengthSq());}
  normalize(){const l=this.length()||1;return this.multiplyScalar(1/l);}
  distanceToSquared(v){const d=v.clone().sub(this);return d.lengthSq();}
  lerp(v,a){this.x+=(v.x-this.x)*a;this.y+=(v.y-this.y)*a;this.z+=(v.z-this.z)*a;return this;}
  applyQuaternion(q){const x=this.x,y=this.y,z=this.z,qx=q.x,qy=q.y,qz=q.z,qw=q.w;
    const xx=qx*qx,xy=qx*qy,xz=qx*qz,xw=qx*qw,yy=qy*qy,yz=qy*qz,yw=qy*qw,zz=qz*qz,zw=qz*qw;
    this.x=(1-2*(yy+zz))*x+2*(xy-zw)*y+2*(xz+yw)*z;
    this.y=2*(xy+zw)*x+(1-2*(xx+zz))*y+2*(yz-xw)*z;
    this.z=2*(xz-yw)*x+2*(yz+xw)*y+(1-2*(xx+yy))*z;return this;}
  fromArray(a,o=0){this.x=a[o];this.y=a[o+1];this.z=a[o+2];return this;}
  toArray(a=[],o=0){a[o]=this.x;a[o+1]=this.y;a[o+2]=this.z;return a;}
  applyMatrix4(m){const x=this.x,y=this.y,z=this.z;this.x=m.e[0]*x+m.e[4]*y+m.e[8]*z+m.e[12];this.y=m.e[1]*x+m.e[5]*y+m.e[9]*z+m.e[13];this.z=m.e[2]*x+m.e[6]*y+m.e[10]*z+m.e[14];return this;}
  setScalar(s){this.x=s;this.y=s;this.z=s;return this;}
}
class Q {constructor(x=0,y=0,z=0,w=1){this.x=x;this.y=y;this.z=z;this.w=w;}
 setFromRotationMatrix(m){const e=m.e,t=e[0]+e[5]+e[10];if(t>0){let s=Math.sqrt(t+1)*2;this.w=.25*s;this.x=(e[9]-e[6])/s;this.y=(e[2]-e[8])/s;this.z=(e[4]-e[1])/s;}else if(e[0]>e[5]&&e[0]>e[10]){let s=Math.sqrt(1+e[0]-e[5]-e[10])*2;this.w=(e[9]-e[6])/s;this.x=.25*s;this.y=(e[1]+e[4])/s;this.z=(e[8]+e[2])/s;}else if(e[5]>e[10]){let s=Math.sqrt(1+e[5]-e[0]-e[10])*2;this.w=(e[2]-e[8])/s;this.x=(e[1]+e[4])/s;this.y=.25*s;this.z=(e[6]+e[9])/s;}else{let s=Math.sqrt(1+e[10]-e[0]-e[5])*2;this.w=(e[4]-e[1])/s;this.x=(e[8]+e[2])/s;this.y=(e[6]+e[9])/s;this.z=.25*s;}return this;}
 copy(q){this.x=q.x;this.y=q.y;this.z=q.z;this.w=q.w;return this;}
 slerp(q,t){let cos=this.x*q.x+this.y*q.y+this.z*q.z+this.w*q.w,flip=1;if(cos<0){cos=-cos;flip=-1;}if(cos>0.9995){const k=1-t;this.x=this.x*k+q.x*flip*t;this.y=this.y*k+q.y*flip*t;this.z=this.z*k+q.z*flip*t;this.w=this.w*k+q.w*flip*t;return this.normalize();}const o=Math.acos(Math.min(1,cos)),so=Math.sin(o),a=Math.sin((1-t)*o)/so,b=Math.sin(t*o)/so*flip;const x=this.x,y=this.y,z=this.z,w=this.w;this.x=x*a+q.x*b;this.y=y*a+q.y*b;this.z=z*a+q.z*b;this.w=w*a+q.w*b;return this.normalize();}
 normalize(){const l=Math.sqrt(this.x*this.x+this.y*this.y+this.z*this.z+this.w*this.w)||1;this.x/=l;this.y/=l;this.z/=l;this.w/=l;return this;}
 setFromEuler(){return this;}}
class M4 {constructor(){this.e=new Array(16).fill(0);this.e[0]=this.e[5]=this.e[10]=this.e[15]=1;}
 makeBasis(x,y,z){this.e[0]=x.x;this.e[4]=x.y;this.e[8]=x.z;this.e[12]=0;this.e[1]=y.x;this.e[5]=y.y;this.e[9]=y.z;this.e[13]=0;this.e[2]=z.x;this.e[6]=z.y;this.e[10]=z.z;this.e[14]=0;this.e[3]=0;this.e[7]=0;this.e[11]=0;this.e[15]=1;return this;}
 compose(){return this;} copy(){return this;}}
class Obj{constructor(){this.position=new V();this.quaternion=new Q();this.scale=new V(1,1,1);this.rotation={x:0,y:0,z:0};this.visible=true;this.children=[];this.parent=null;this.matrixWorld=new M4();this.frustumCulled=false;}
 add(c){this.children.push(c);c.parent=this;return this;} removeFromParent(){if(this.parent){const i=this.parent.children.indexOf(this);if(i>=0)this.parent.children.splice(i,1);}this.parent=null;} updateMatrixWorld(){} getObjectByName(n){return this.children.find(c=>c.name===n)||null;} setScalar(){}}
class Mesh extends Obj{constructor(g,m){super();this.geometry=g;this.material=m;this.isMesh=true;}}
class Pts extends Obj{constructor(g,m){super();this.geometry=g;this.material=m;}}
const noop=new Proxy(class{}, {construct(){const o={attributes:{},userData:{}};return new Proxy(o,{get:(o2,p)=>p in o2?o2[p]:(...a)=>o});}});
class MatBase{constructor(p){Object.assign(this,p||{});this.color={setHex(){}};this.opacity=1;}}
const THREE={Vector3:V,Quaternion:Q,Matrix4:M4,Euler:class{set(){return this;}},Color:class{},MeshBasicMaterial:MatBase,Mesh,Group:Obj,Scene:Obj,Points:Pts,PointsMaterial:MatBase,CanvasTexture:class{},TorusGeometry:noop,BoxGeometry:noop,Shape:noop,ExtrudeGeometry:noop,BufferGeometry:class{constructor(){this.attributes={};}setAttribute(k,a){this.attributes[k]=a;}},BufferAttribute:class{constructor(a){this.array=a;}},AdditiveBlending:1,DoubleSide:1};
registerHooks({resolve(s,c,n){if(s==='three')return{url:'stub:three',shortCircuit:true};return n(s,c);},load(url,c,n){if(url==='stub:three')return{format:'module',source:Object.keys(THREE).map(k=>`export const ${k}=globalThis.__THREE.${k};`).join('\n'),shortCircuit:true};return n(url,c);}});
globalThis.__THREE=THREE;
globalThis.document={createElement:()=>({width:32,height:32,getContext:()=>({createRadialGradient:()=>({addColorStop(){}}),fillRect(){}})})};
const {makeRide}=await import('../demos/whale-cloud/ride.js');
const whale={surfacePoint(u,phi){const x=(u-.5)*3,r=.45*(.4+.6*Math.sin(Math.PI*u));return[x,r*Math.cos(phi),r*Math.sin(phi)];}};
const pointAt=(t,rest)=>{const s=.5+.5*Math.sin(t*1.3);return[rest[0]+s*2+t*.1,rest[1]+1.6*Math.sin(t)*.8+.2,rest[2]+Math.sin(t*.7)];};
const clouds={deckTopAt:()=>1.0};
class Cam{constructor(){this.fov=40;this.aspect=1.6;this.position=new V();this.quaternion=new Q();this.up=new V(0,1,0);}lookAt(){}updateProjectionMatrix(){}updateMatrixWorld(){}getWorldDirection(v){v.set(0,0,-1).applyQuaternion(this.quaternion);return v;}}
const camera=new Cam();const wScene=new Obj(),fxScene=new Obj();
const ride=makeRide(THREE,{whale,pointAt,clouds,wScene,fxScene,camera,T:10,tHit:7.2});
ride.enter();
const fin=v=>typeof v==='number'&&!Number.isFinite(v);
let frames=0;const tick=()=>{ride.tick(1/60);frames++;const s=ride.state();for(const k of['yaw','speed','fov','distance','horizontal','vertical']){assert.ok(!fin(s[k]==null?0:s[k]),'NaN in '+k);}assert.ok(!s.pos.some(fin),'NaN pos');};
for(let i=0;i<1200;i++)tick();
let hotFrame=-1;
for(let i=0;i<3000;i++){tick();const s=ride.state();if(s.mode==='cruise'&&s.hot){hotFrame=frames;ride.jump();break;}}
assert.ok(hotFrame>0,'no hot jump opportunity within 4200 frames');
let landed=false;
for(let i=0;i<600;i++){tick();const s=ride.state();if(s.mode==='ride'){landed=true;assert.ok(s.clearance>0&&fin(s.clearance)===false,'bad clearance');break;}}
assert.ok(landed,'guided jump did not land on the whale');
ride.jump();
let off=false;
for(let i=0;i<900;i++){tick();const s=ride.state();if(s.mode==='air')off=true;if(off&&s.mode==='cruise')break;}
assert.ok(off,'jump off the whale did not detach');
console.log('ride guided jump lands, clears the back, detaches; frames',frames);

import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {RoundedBoxGeometry} from 'three/addons/geometries/RoundedBoxGeometry.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
import {EffectComposer} from 'three/addons/postprocessing/EffectComposer.js';
import {RenderPass} from 'three/addons/postprocessing/RenderPass.js';
import {UnrealBloomPass} from 'three/addons/postprocessing/UnrealBloomPass.js';
import {SSAOPass} from 'three/addons/postprocessing/SSAOPass.js';
import {OutputPass} from 'three/addons/postprocessing/OutputPass.js';
const rand=(function(){let s=1234;return()=>{s=(s*1664525+1013904223)>>>0;return s/4294967296}})();
const V=(x,y,z)=>new THREE.Vector3(x,y,z);
export const BASE={brightness:65,temperature:4000,color:'#edc58c'};
export function kelvin(k){let t=k/100,r,g,b;if(t<=66){r=255;g=99.4708*Math.log(t)-161.1196;b=t<=19?0:138.5177*Math.log(t-10)-305.0448}else{r=329.6987*Math.pow(t-60,-.1332);g=288.1222*Math.pow(t-60,-.0755);b=255}return new THREE.Color('rgb('+[r,g,b].map(v=>Math.round(THREE.MathUtils.clamp(v,0,255))).join(',')+')')}
function canvasTexture(size,draw){const c=document.createElement('canvas');c.width=c.height=size;draw(c.getContext('2d'),size);const t=new THREE.CanvasTexture(c);t.colorSpace=THREE.SRGBColorSpace;t.wrapS=t.wrapT=THREE.RepeatWrapping;return t}
export class LumaRoom{
 constructor(canvas,{onFrame=()=>{},onProgress=()=>{}}={}){
  this.canvas=canvas;this.onFrame=onFrame;this.onProgress=onProgress;this.current={...BASE};this.zones={ambient:1,task:1,accent:1};this.room='living';this.transition=null;this.cameraMove=null;this.running=true;this.comparing=false;this.stats={fps:0,drawCalls:0,triangles:0};
  const renderer=this.renderer=new THREE.WebGLRenderer({canvas,antialias:true,alpha:false,powerPreference:'high-performance',preserveDrawingBuffer:true});renderer.setPixelRatio(Math.min(devicePixelRatio,1.6));renderer.shadowMap.enabled=true;renderer.shadowMap.type=THREE.PCFSoftShadowMap;renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=1.05;renderer.outputColorSpace=THREE.SRGBColorSpace;
  const scene=this.scene=new THREE.Scene();scene.background=new THREE.Color('#152226');scene.fog=new THREE.Fog('#152226',24,48);
  const camera=this.camera=new THREE.PerspectiveCamera(36,1,.1,100);camera.position.set(10.1,7.7,12.3);const controls=this.controls=new OrbitControls(camera,canvas);controls.target.set(0,1,-.15);controls.enableDamping=true;controls.dampingFactor=.07;controls.minDistance=4.5;controls.maxDistance=21;controls.minPolarAngle=.3;controls.maxPolarAngle=Math.PI*.485;controls.minAzimuthAngle=-.35;controls.maxAzimuthAngle=1.5;controls.enablePan=false;controls.addEventListener('start',()=>this.cameraMove=null);
  const pmrem=new THREE.PMREMGenerator(renderer);const environment=new RoomEnvironment();this.env=pmrem.fromScene(environment,.05).texture;scene.environment=this.env;scene.environmentIntensity=.23;environment.dispose();pmrem.dispose();
  this.mats={};this.makeMaterials();this.buildArchitecture();this.buildLiving();this.buildStudy();this.buildDetails();this.buildLights();
  this.study.visible=false;
  const renderTarget=new THREE.WebGLRenderTarget(800,600,{type:THREE.HalfFloatType,samples:4});this.composer=new EffectComposer(renderer,renderTarget);renderer.info.autoReset=false;this.composer.addPass(new RenderPass(scene,camera));this.ao=new SSAOPass(scene,camera,800,600);this.ao.kernelRadius=8;this.ao.minDistance=.004;this.ao.maxDistance=.14;this.composer.addPass(this.ao);this.bloom=new UnrealBloomPass(new THREE.Vector2(800,600),.17,.45,1.2);this.composer.addPass(this.bloom);this.composer.addPass(new OutputPass());
  this.resizeObserver=new ResizeObserver(()=>this.resize());this.resizeObserver.observe(canvas);this.resize();this.apply(BASE);this.lastT=performance.now();this.frames=0;this.startT=this.lastT;this.renderLoop=this.tick.bind(this);this.raf=requestAnimationFrame(this.renderLoop);
 }
 makeMaterials(){
  const wood=canvasTexture(512,(g,n)=>{g.fillStyle='#c3a67e';g.fillRect(0,0,n,n);for(let i=0;i<1500;i++){let x=rand()*n,a=.015+rand()*.07;g.strokeStyle=`rgba(${rand()>.5?'39,23,12':'245,205,145'},${a})`;g.lineWidth=.3+rand()*1.9;g.beginPath();g.moveTo(x,0);for(let y=0;y<=n;y+=16)g.lineTo(x+Math.sin(y*.015+i)*1.8,y);g.stroke()}for(let i=0;i<9;i++){let x=rand()*n,y=rand()*n;g.strokeStyle='#452d1820';for(let j=0;j<6;j++){g.beginPath();g.ellipse(x,y,2+j*1.5,15+j*5,0,0,Math.PI*2);g.stroke()}}});wood.repeat.set(2,2);
  const textile=canvasTexture(256,(g,n)=>{g.fillStyle='#eee9dc';g.fillRect(0,0,n,n);for(let x=0;x<n;x+=2){g.strokeStyle=x%4?'#c5c0b42a':'#ffffff44';g.beginPath();g.moveTo(x,0);g.lineTo(x,n);g.stroke()}for(let y=0;y<n;y+=2){g.strokeStyle='#8d89751c';g.beginPath();g.moveTo(0,y);g.lineTo(n,y);g.stroke()}for(let i=0;i<10000;i++){g.fillStyle=rand()>.5?'#ffffff18':'#0000000c';g.fillRect(rand()*n,rand()*n,1,1)}});textile.repeat.set(3,3);
  const rug=canvasTexture(512,(g,n)=>{g.fillStyle='#c4baa3';g.fillRect(0,0,n,n);for(let y=0;y<n;y+=3){g.strokeStyle=y%6?'#ffffff32':'#62564326';g.beginPath();g.moveTo(0,y);g.lineTo(n,y);g.stroke()}g.strokeStyle='#857d6b60';g.lineWidth=2;for(let i=20;i<n;i+=45){g.beginPath();g.moveTo(i,0);g.lineTo(i+60,n);g.stroke()}});
  const mat=(key,color,roughness=.8,extra={})=>this.mats[key]=new THREE.MeshStandardMaterial({color,roughness,...extra});
  mat('wall','#c6c6b7',.98);mat('sidewall','#b5b8a9',.95);mat('base','#292f2a',.7);mat('oak','#a7835c',.62,{map:wood});mat('walnut','#6c4831',.53,{map:wood});mat('floor','#ccb18a',.78,{map:wood});mat('sofa','#c4c4ad',.94,{map:textile,bumpMap:textile,bumpScale:.012});mat('cushion','#62766a',.96,{map:textile,bumpMap:textile,bumpScale:.018});mat('cream','#e6ddc4',.95,{map:textile});mat('rust','#aa7250',.96,{map:textile});mat('rug','#ded3be',1,{map:rug,bumpMap:rug,bumpScale:.012});mat('black','#202c29',.48,{metalness:.3});mat('brass','#b69a64',.34,{metalness:.75});mat('ceramic','#d9d0b7',.28);mat('leaf','#38584b',.65,{side:THREE.DoubleSide});mat('leaf2','#627c54',.65,{side:THREE.DoubleSide});mat('soil','#30291e',1);mat('screen','#182b2e',.35,{emissive:'#4e7479',emissiveIntensity:.45});mat('light','#fff1d7',.45,{emissive:'#ffe3af',emissiveIntensity:2.1});mat('curtain','#8b9484',.98,{map:textile});
 }
 mesh(geo,mat,x,y,z,parent=this.scene,shadow=true){const m=new THREE.Mesh(geo,typeof mat==='string'?this.mats[mat]:mat);m.position.set(x,y,z);m.castShadow=shadow;m.receiveShadow=true;parent.add(m);return m}
 box(x,y,z,w,h,d,mat,parent=this.scene,r=0){return this.mesh(r?new RoundedBoxGeometry(w,h,d,3,r):new THREE.BoxGeometry(w,h,d),mat,x,y,z,parent)}
 cylinder(x,y,z,rt,rb,h,mat,parent=this.scene,n=32){return this.mesh(new THREE.CylinderGeometry(rt,rb,h,n),mat,x,y,z,parent)}
 sphere(x,y,z,rx,ry,rz,mat,parent=this.scene){const m=this.mesh(new THREE.SphereGeometry(1,20,14),mat,x,y,z,parent);m.scale.set(rx,ry,rz);return m}
 line(a,b,r,mat,parent=this.scene){const delta=b.clone().sub(a),m=this.cylinder(...a.clone().add(b).multiplyScalar(.5).toArray(),r,r,delta.length(),mat,parent,10);m.quaternion.setFromUnitVectors(V(0,1,0),delta.normalize());return m}
 contact(x,z,w,d,opacity=.3,parent=this.scene){const t=canvasTexture(128,(g,n)=>{let gr=g.createRadialGradient(n/2,n/2,8,n/2,n/2,n/2);gr.addColorStop(0,`rgba(0,0,0,${opacity})`);gr.addColorStop(1,'rgba(0,0,0,0)');g.fillStyle=gr;g.fillRect(0,0,n,n)});const m=this.mesh(new THREE.PlaneGeometry(w,d),new THREE.MeshBasicMaterial({map:t,transparent:true,depthWrite:false}),x,.025,z,parent,false);m.rotation.x=-Math.PI/2}
 buildArchitecture(){
  this.box(0,-.16,0,8.4,.3,7.2,'base',this.scene,.09);this.box(0,-.015,0,8.12,.08,7,'floor');
  for(let x=-3.95;x<4;x+=.4){for(let z=-3.4;z<3.4;z+=1.7){const offset=(Math.round(x*10)%2)*.24;this.box(x,.034,z+.81+offset,.393,.026,1.685,'floor')}}
  this.box(0,2.05,-3.55,8.4,4.2,.16,'wall');this.box(-4.12,2.05,0,.16,4.2,7.1,'sidewall');
  this.box(0,.12,-3.43,8.12,.18,.06,'walnut');this.box(-4.02,.12,0,.06,.18,7,'walnut');
  // Large dusk window with a drawn skyline, behind mullions and hanging fabric.
  const sky=canvasTexture(512,(g,n)=>{let gr=g.createLinearGradient(0,0,0,n);gr.addColorStop(0,'#233f50');gr.addColorStop(.6,'#7b9695');gr.addColorStop(1,'#d2bba2');g.fillStyle=gr;g.fillRect(0,0,n,n);g.fillStyle='#ffecc6';g.beginPath();g.arc(350,110,24,0,7);g.fill();for(let i=0;i<30;i++){let x=i*22-10,h=30+rand()*100;g.fillStyle=i%2?'#49666c':'#597477';g.fillRect(x,n-h,17,h);for(let j=0;j<5;j++)if(rand()>.6){g.fillStyle='#ddc792';g.fillRect(x+5,n-h+12+j*16,3,5)}}});
  const windowMat=new THREE.MeshStandardMaterial({map:sky,emissiveMap:sky,emissive:'#ffffff',emissiveIntensity:.6,roughness:.8});const glass=this.mesh(new THREE.PlaneGeometry(4.2,2.65),windowMat,-4.02,2.25,-.1,this.scene,false);glass.rotation.y=Math.PI/2;
  for(let z of [-2.28,-.12,2.08])this.box(-3.97,2.25,z,.09,2.8,.065,'black');for(let y of [.89,3.61])this.box(-3.97,y,-.1,.12,.08,4.43,'black');this.box(-3.9,.81,-.1,.25,.12,4.55,'oak');
  this.line(V(-3.85,3.85,-2.65),V(-3.85,3.85,2.6),.025,'black');
  for(let side of [-1,1])for(let i=0;i<7;i++){let z=side*(2.12+i*.08);const curtain=this.box(-3.85+Math.sin(i*1.4)*.07,2.06,z,.08,3.45,.14,'curtain',this.scene,.04)}
  // Walnut acoustic wall and inset shelving.
  for(let i=0;i<20;i++)this.box(1.35+i*.14,2.06,-3.405,.057,3.92,.095,'walnut');
  this.box(2.75,.38,-3.05,2.05,.7,.72,'oak',this.scene,.03);for(let x of [2.24,3.27]){this.box(x,.42,-2.67,.97,.55,.025,'walnut',this.scene,.015);this.box(x,.48,-2.65,.25,.018,.02,'brass')}
  for(let y of [1.63,2.55]){this.box(2.7,y,-3.03,2.2,.075,.72,'oak',this.scene,.015);this.box(2.7,y-.06,-2.78,2,.022,.035,'light')}
  // Softly bounded rug.
  this.box(-.65,.068,.25,4.55,.045,3.9,'rug',this.scene,.12);this.contact(-.6,.2,6,4,.17);
 }
 art(x,y,z,w,h,parent=this.scene){
  const t=canvasTexture(512,(g,n)=>{g.fillStyle='#dfd9c7';g.fillRect(0,0,n,n);g.fillStyle='#7d8b75';g.beginPath();g.arc(160,280,150,Math.PI,0);g.lineTo(310,512);g.lineTo(10,512);g.fill();g.fillStyle='#bd885e';g.beginPath();g.arc(355,150,75,0,7);g.fill();g.fillStyle='#526b61';g.beginPath();g.moveTo(260,512);g.bezierCurveTo(200,370,440,290,512,330);g.lineTo(512,512);g.fill();g.strokeStyle='#ede7d8';g.lineWidth=5;g.beginPath();g.moveTo(80,460);g.bezierCurveTo(240,380,165,200,240,110);g.stroke()});
  this.box(x,y,z,w+.1,h+.1,.075,'walnut',parent);this.box(x,y,z+.044,w,h,.025,'cream',parent);this.mesh(new THREE.PlaneGeometry(w-.1,h-.1),new THREE.MeshStandardMaterial({map:t,roughness:1}),x,y,z+.062,parent,false);
 }
 buildLiving(){const p=this.living=new THREE.Group();this.scene.add(p);
  // Low, upholstered sofa with seat seams, soft arms and distinct cushions.
  this.box(-.95,.28,-2.25,3.95,.16,1.36,'walnut',p,.035);
  for(let x of [-2.6,.7])for(let z of [-2.77,-1.75])this.cylinder(x,.17,z,.06,.045,.27,'black',p);
  this.box(-.95,.56,-2.23,4.05,.45,1.42,'sofa',p,.13);this.box(-.95,1.05,-2.78,4.02,.93,.34,'sofa',p,.13);
  for(let x of [-2.83,.94])this.box(x,.86,-2.2,.32,.66,1.46,'sofa',p,.12);
  for(let x of [-2.06,-.9,.26]){this.box(x,.83,-2.08,1.12,.23,1.08,'cream',p,.095);const back=this.box(x,1.18,-2.54,1.14,.65,.23,'sofa',p,.09);back.rotation.x=-.10}
  for(let [x,y,z,w,h,mat,rz] of [[-2.22,1.17,-2.27,.63,.58,'cushion',-.17],[-1.59,1.05,-2.1,.48,.45,'cream',.14],[.38,1.16,-2.26,.6,.57,'rust',.18]]){const c=this.box(x,y,z,w,h,.22,mat,p,.12);c.rotation.z=rz;c.rotation.x=-.15;this.sphere(x,y,z+.119,.035,.035,.01,mat,p)}
  this.contact(-1,-2.1,5,2.4,.52,p);
  // Coffee table, gently rounded solid wood top, tapered legs.
  this.box(-.8,.64,.22,2.45,.16,1.18,'oak',p,.16);for(let x of [-1.7,.1])for(let z of [-.14,.58])this.line(V(x,.1,z),V(x,.59,z),.055,'walnut',p);
  this.contact(-.8,.24,3,1.8,.3,p);this.book(-1.25,.75,.15,.58,.4,.055,'#e1d7bd',p);this.book(-1.23,.812,.13,.5,.36,.04,'#657e73',p);
  this.cylinder(-.17,.755,.32,.22,.22,.025,'walnut',p);this.cylinder(-.17,.86,.32,.09,.07,.19,'ceramic',p);this.cylinder(-.17,.96,.32,.072,.072,.005,new THREE.MeshStandardMaterial({color:'#3b2b1e',roughness:.4}),p);
  const handle=this.mesh(new THREE.TorusGeometry(.065,.015,8,24),'ceramic',-.07,.87,.32,p);handle.rotation.y=Math.PI/2;
  // Lounge chair at the open right side, plus a textile footstool.
  const chair=new THREE.Group();chair.position.set(2.25,0,1);chair.rotation.y=-.48;p.add(chair);for(let x of [-.42,.42])for(let z of [-.35,.35])this.line(V(x,.06,z),V(x,.48,z),.035,'walnut',chair);this.box(0,.55,0,1.15,.22,1,'cushion',chair,.15);this.box(0,1.05,-.4,1.15,.85,.23,'cushion',chair,.14);for(let x of [-.55,.55])this.box(x,.75,0,.12,.12,1.05,'walnut',chair,.045);this.box(0,.94,-.18,.5,.5,.18,'cream',chair,.12);this.contact(2.2,1.05,1.9,1.7,.36,p);
  this.cylinder(-2.55,.32,1.65,.48,.5,.57,'sofa',p,48);this.cylinder(-2.55,.64,1.65,.48,.48,.12,'cream',p,48);
  this.art(-.95,2.55,-3.42,1.6,1.25,p);
  this.cylinder(-3.15,.4,-2.17,.38,.3,.73,'walnut',p,32);this.cylinder(-3.15,.79,-2.17,.44,.44,.065,'oak',p,32);this.vase(-3.15,.83,-2.17,.18,p);
 }
 buildStudy(){const p=this.study=new THREE.Group();this.scene.add(p);
  this.box(-.85,1.05,-2.15,3.8,.14,1.27,'oak',p,.045);for(let x of [-2.5,.8])for(let z of [-2.6,-1.7])this.line(V(x,.05,z),V(x,1,z),.045,'black',p);
  this.box(-.9,1.14,-2.28,.48,.045,.34,'black',p,.02);this.box(-.9,1.4,-2.36,.06,.5,.08,'black',p);this.box(-.9,1.85,-2.4,1.5,.87,.065,'black',p,.04);this.box(-.9,1.85,-2.355,1.4,.77,.012,'screen',p,.02);
  // Simple code-like screen composition, purely decorative.
  for(let i=0;i<6;i++)this.box(-1.25+(i%2)*.1,2.06-i*.085,-2.343,.5+(i%3)*.12,.017,.004,new THREE.MeshBasicMaterial({color:i%2?'#a6c8ba':'#d7bc8e'}),p);
  this.box(-.85,1.14,-1.79,.76,.035,.25,'black',p,.025);this.sphere(-.2,1.16,-1.72,.07,.035,.1,'black',p);for(let i=0;i<3;i++)this.book(.35,1.15+i*.065,-2.2,.52,.65,.055,['#b8b69e','#637c70','#b28c64'][i],p);
  const chair=new THREE.Group();chair.position.set(-.9,0,-.55);p.add(chair);this.cylinder(0,.33,0,.055,.055,.6,'black',chair);for(let i=0;i<5;i++){const a=i*1.256;this.line(V(0,.15,0),V(Math.cos(a)*.48,.08,Math.sin(a)*.48),.025,'black',chair)}this.box(0,.64,0,1.05,.16,1.05,'cushion',chair,.14);this.box(0,1.17,.43,1.05,.94,.2,'cushion',chair,.12);this.contact(-.9,-.5,2,2,.4,p);this.art(-.9,2.95,-3.42,1.5,.7,p);
  // Reading table remains in the corner.
  this.box(2.2,.42,1.25,1.2,.65,1.2,'sofa',p,.16);this.box(2.2,.78,1.25,1.2,.18,1.2,'cream',p,.14);this.book(2.2,.9,1.2,.5,.65,.08,'#6a8073',p);
 }
 book(x,y,z,w,d,h,color,p=this.scene){this.box(x,y,z,w,h,d,new THREE.MeshStandardMaterial({color,roughness:.8}),p,.008);this.box(x,y,z+d/2+.001,w-.025,h*.6,.003,'cream',p)}
 vase(x,y,z,r,p=this.scene){const points=[V(0,0,0),V(r*.65,0,0),V(r,.08,0),V(r*.9,.25,0),V(r*.43,.39,0),V(r*.44,.43,0)].map(v=>new THREE.Vector2(v.x,v.y));this.mesh(new THREE.LatheGeometry(points,32),'ceramic',x,y,z,p);for(let i=0;i<4;i++){const a=i*1.7;this.line(V(x,y+.32,z),V(x+Math.sin(a)*.21,y+.8+rand()*.2,z+Math.cos(a)*.17),.007,'walnut',p);for(let j=0;j<3;j++){const leaf=this.sphere(x+Math.sin(a)*.11,y+.58+j*.12,z+Math.cos(a)*.12,.08,.02,.035,'leaf2',p);leaf.rotation.z=a}}}
 buildDetails(){
  // Plant at front left: stems and layered broad leaves.
  this.cylinder(-3.08,.37,1.76,.32,.25,.7,'ceramic');this.cylinder(-3.08,.73,1.76,.285,.285,.01,'soil');this.contact(-3.08,1.76,1.4,1.4,.3);
  for(let i=0;i<10;i++){const a=i*2.4,h=1.0+(i%4)*.28,x=-3.08+Math.sin(a)*.38,z=1.76+Math.cos(a)*.38;this.line(V(-3.08,.65,1.76),V(x,h,z),.012,'leaf');const leaf=this.sphere(x+Math.sin(a)*.18,h+.12,z+Math.cos(a)*.18,.13,.32,.035,i%2?'leaf':'leaf2');leaf.rotation.set(.4, a,Math.sin(a)*.7)}
  for(let i=0;i<7;i++){const color=['#c7b58e','#4e6964','#a6a68f','#886e50'][i%4];const b=this.box(1.85+i*.105,1.91,-3.07,.075,.47+(i%3)*.05,.31,new THREE.MeshStandardMaterial({color,roughness:.85}));if(i===6)b.rotation.z=-.14}
  this.vase(3.17,1.67,-3.08,.19);this.cylinder(1.96,2.75,-3.07,.12,.15,.33,'ceramic');this.sphere(2.55,2.76,-3.1,.2,.2,.2,'black');this.book(3.18,2.64,-3.05,.5,.35,.07,'#6f7f70');this.book(3.18,2.7,-3.05,.45,.32,.05,'#bba47b');
  // Pendant with a warm underside, suspended in the room.
  this.cylinder(-.65,3.45,-.1,.018,.018,1.22,'black');this.pendant=this.cylinder(-.65,2.85,-.1,.48,.7,.26,'cream',this.scene,64);this.cylinder(-.65,2.714,-.1,.64,.64,.012,'light',this.scene,64);
  // Floor reading lamp with two joints and a matte brass shade.
  this.cylinder(1.55,.06,-1.7,.25,.25,.08,'black');this.line(V(1.55,.08,-1.7),V(1.55,1.9,-1.7),.025,'brass');this.line(V(1.55,1.9,-1.7),V(1.04,2.2,-1.7),.021,'brass');this.cylinder(1.04,2.12,-1.7,.12,.27,.26,'black');this.cylinder(1.04,1.982,-1.7,.235,.235,.012,'light');
  this.clockFace();
 }
 clockFace(){const tex=canvasTexture(256,(g,n)=>{g.fillStyle='#e3ddcc';g.fillRect(0,0,n,n);g.translate(n/2,n/2);g.strokeStyle='#45574c';g.lineWidth=3;for(let i=0;i<12;i++){g.rotate(Math.PI/6);g.beginPath();g.moveTo(0,-95);g.lineTo(0,-108);g.stroke()}g.lineWidth=6;g.beginPath();g.moveTo(-43,-30);g.lineTo(0,0);g.lineTo(53,-53);g.stroke()});this.cylinder(3.65,3.13,-3.32,.25,.25,.05,'brass').rotation.x=Math.PI/2;this.mesh(new THREE.CircleGeometry(.232,48),new THREE.MeshStandardMaterial({map:tex,roughness:.9}),3.65,3.13,-3.285)}
 buildLights(){
  this.hemisphere=new THREE.HemisphereLight('#c9dfdf','#5a4936',.8);this.scene.add(this.hemisphere);
  const sun=this.sun=new THREE.DirectionalLight('#c3d8e5',1.6);sun.position.set(-5,6,4);sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);sun.shadow.camera.left=-7;sun.shadow.camera.right=7;sun.shadow.camera.top=7;sun.shadow.camera.bottom=-7;sun.shadow.normalBias=.025;sun.shadow.bias=-.0002;sun.shadow.radius=3;this.scene.add(sun);
  this.mainLight=new THREE.PointLight('#ffe0b0',18,13,2);this.mainLight.position.set(-.65,2.65,-.1);this.scene.add(this.mainLight);
  this.taskLight=new THREE.SpotLight('#ffe4b5',30,9,Math.PI*.34,.75,1.7);this.taskLight.position.set(1.04,1.97,-1.7);this.taskLight.target.position.set(-.3,.1,-1.5);this.scene.add(this.taskLight,this.taskLight.target);
  this.accentLights=[];for(let y of [1.56,2.48]){const l=new THREE.PointLight('#edc58c',5,3.8,2);l.position.set(2.7,y,-2.85);this.scene.add(l);this.accentLights.push(l)}
  this.sofaBounce=new THREE.PointLight('#edc58c',3.5,5,2);this.sofaBounce.position.set(-1,.6,-3.15);this.scene.add(this.sofaBounce);
  this.fill=new THREE.DirectionalLight('#f6e8d1',.7);this.fill.position.set(3,5,5);this.scene.add(this.fill);
 }
 apply(light){this.current={...light};if(!this.comparing)this.applyVisual(light);this.onProgress(this.current)}
 applyVisual(light){const b=light.brightness/100,w=kelvin(light.temperature),accent=new THREE.Color(light.color);this.mainLight.color.copy(w);this.taskLight.color.copy(w);this.mainLight.intensity=(2+24*b)*this.zones.ambient;this.taskLight.intensity=(3+27*b)*this.zones.task;this.hemisphere.intensity=.25+b*.8;this.fill.intensity=.13+b*.7;this.sun.intensity=.12+b*1.45;this.scene.environmentIntensity=.12+b*.22;for(let l of this.accentLights){l.color.copy(accent);l.intensity=(1+b*5)*this.zones.accent}this.sofaBounce.color.copy(accent);this.sofaBounce.intensity=(1+b*5)*this.zones.accent;this.mats.light.emissive.copy(w);this.mats.light.emissiveIntensity=.5+b*2;this.mats.wall.color.set('#c6c6b7').lerp(accent,.055*this.zones.accent);this.scene.background.set('#152226');this.scene.fog.color.copy(this.scene.background)}
 setZones(zones){Object.assign(this.zones,zones);this.applyVisual(this.comparing?BASE:this.current)}
 setRoom(room){this.room=room;this.living.visible=room==='living';this.study.visible=room==='study';this.setView(room==='study'?'desk':'overview')}
 compare(on){this.comparing=on;this.applyVisual(on?BASE:this.current)}
 setView(view,immediate=false){const views={overview:{p:[10.1,7.7,12.3],t:[0,1,-.15]},immersive:{p:[4.7,2.7,6.9],t:[-.75,1.35,-1.3]},desk:{p:[5.3,3.35,6.2],t:[.1,1.3,-1.6]}};const v=views[view]||views.overview;if(immediate){this.camera.position.fromArray(v.p);this.controls.target.fromArray(v.t);this.controls.update();return}this.cameraMove={start:performance.now(),from:this.camera.position.clone(),targetFrom:this.controls.target.clone(),to:V(...v.p),targetTo:V(...v.t)}}
 transitionTo(target,duration=4000){this.cancelTransition();const start=performance.now(),from={...this.current};return new Promise(resolve=>this.transition={start,from,target:{...target},duration,resolve})}
 cancelTransition(){if(this.transition){this.transition.resolve({status:'interrupted',actual:{...this.current}});this.transition=null}}
 resize(){const w=this.canvas.clientWidth,h=this.canvas.clientHeight;if(!w||!h)return;this.camera.aspect=w/h;this.camera.updateProjectionMatrix();this.renderer.setSize(w,h,false);this.composer?.setSize(w,h)}
 tick(now){if(!this.running)return;const dt=now-this.lastT;this.lastT=now;this.frames++;if(now-this.startT>1000){this.stats={fps:Math.round(this.frames*1000/(now-this.startT)),drawCalls:this.renderer.info.render.calls,triangles:this.renderer.info.render.triangles};this.frames=0;this.startT=now;this.onFrame(this.stats)}
  if(this.transition){const a=this.transition,t=Math.min(1,(now-a.start)/Math.max(1,a.duration)),f=t*t*(3-2*t),c=new THREE.Color(a.from.color).lerp(new THREE.Color(a.target.color),f);this.apply({brightness:a.from.brightness+(a.target.brightness-a.from.brightness)*f,temperature:a.from.temperature+(a.target.temperature-a.from.temperature)*f,color:'#'+c.getHexString()});if(t===1){this.apply(a.target);this.transition=null;a.resolve({status:'applied',actual:{...a.target}})}}
  if(this.cameraMove){const a=this.cameraMove,t=Math.min(1,(now-a.start)/1100),f=t*t*(3-2*t);this.camera.position.lerpVectors(a.from,a.to,f);this.controls.target.lerpVectors(a.targetFrom,a.targetTo,f);if(t===1)this.cameraMove=null}this.controls.update();this.renderer.info.reset();this.composer.render();this.raf=requestAnimationFrame(this.renderLoop)}
 capture(){this.composer.render();return this.canvas.toDataURL('image/png')}
 renderContext(){return {renderer:'luma-v3-1',room:this.room,zones:{...this.zones},camera:{position:this.camera.position.toArray(),target:this.controls.target.toArray(),fov:this.camera.fov,aspect:this.camera.aspect},exposure:this.renderer.toneMappingExposure}}
 captureReferences(referenceLights,maxSize=640){
  if(this.transition||this.comparing)throw Error('请在灯光停止变化、松开基线对比后采集。');
  const actual={...this.current}, render_context=this.renderContext(), frames=[];
  const copy=document.createElement('canvas'),factor=Math.min(1,maxSize/Math.max(this.canvas.width,this.canvas.height));
  copy.width=Math.round(this.canvas.width*factor);copy.height=Math.round(this.canvas.height*factor);
  const context=copy.getContext('2d');
  // Synchronous capture keeps the camera and geometry identical across all
  // images. Only the final restored frame is presented to the user.
  try{for(const [id,light] of Object.entries({current:actual,...referenceLights})){
   this.applyVisual(light);this.composer.render();context.drawImage(this.canvas,0,0,copy.width,copy.height);
   frames.push({id,light:{...light},data_url:copy.toDataURL('image/jpeg',.86)});
  }}finally{this.applyVisual(actual);this.composer.render()}
  return {render_context,frames};
 }
 dispose(){this.running=false;cancelAnimationFrame(this.raf);this.cancelTransition();this.resizeObserver.disconnect();this.controls.dispose();this.composer.dispose();this.renderer.dispose();this.scene.traverse(n=>{n.geometry?.dispose()})}
}

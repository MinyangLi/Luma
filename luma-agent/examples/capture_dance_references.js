import {LumaRoom} from '../web/v3/room.js';
const $=id=>document.getElementById(id);
const data=await(await fetch('../candid-demo/results.json')).json();
const lights=await(await fetch('/api/scene-reference-lights')).json();
const happy=data.cases.find(x=>x.case.id==='happy');
const room=new LumaRoom($('scene'));
room.renderer.setPixelRatio(1);room.resize();
room.controls.enabled=false;room.controls.enableDamping=false;
room.cameraMove=null;room.setView('overview',true);room.apply(happy.actual_light);
$('status').textContent='Ready to capture the current happy scene.';
$('start').disabled=false;
$('start').onclick=()=>{
 try{
  const references=room.captureReferences(lights);
  const blob=new Blob([JSON.stringify({current_light:happy.actual_light,references})],{type:'application/json'});
  $('download').href=URL.createObjectURL(blob);$('download').hidden=false;
  $('status').textContent='Nine calibrated reference frames are ready.';
 }catch(e){$('status').textContent=e.message;}
};

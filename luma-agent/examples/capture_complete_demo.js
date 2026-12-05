import {LumaRoom} from '../web/v3/room.js';

const $=id=>document.getElementById(id);
const source=await(await fetch('../candid-demo/results.json')).json();
const feedback=await(await fetch('./feedback-run.json')).json();
const room=new LumaRoom($('scene'));
room.renderer.setPixelRatio(1);room.resize();
room.controls.enabled=false;room.controls.enableDamping=false;
room.cameraMove=null;room.setView('overview',true);room.apply(source.reference);
$('start').disabled=false;
$('status').textContent='已准备好真实房间渲染器。';
$('start').onclick=async()=>{
 $('start').disabled=true;
 try{
  const frames=[];
  const entries=[{id:'reference',light:source.reference},...source.cases.map(r=>({id:r.case.id,light:r.actual_light})),
   {id:'feedback-manual',light:feedback.manually_retained_light},
   {id:'feedback-result',light:feedback.decision.target}];
  for(const view of ['overview','immersive']){
   for(const entry of entries){
    room.cancelTransition();room.compare(false);room.cameraMove=null;
    room.setView(view,true);room.apply(entry.light);
    await new Promise(requestAnimationFrame);
    frames.push({id:entry.id,view,light:entry.light,render_context:room.renderContext(),data_url:room.capture()});
   }
  }
  const blob=new Blob([JSON.stringify({frames})],{type:'application/json'});
  $('download').href=URL.createObjectURL(blob);$('download').hidden=false;
  $('status').textContent='12 张实际场景帧已完成。';
 }catch(error){$('status').textContent='导出失败：'+error.message;$('start').disabled=false;}
};

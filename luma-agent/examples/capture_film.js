import {LumaRoom} from '../web/v3/room.js';

const $=id=>document.getElementById(id);
const data=await (await fetch('../results.json')).json();
const room=new LumaRoom($('scene'));
room.renderer.setPixelRatio(1);room.resize();
room.controls.enabled=false;room.controls.enableDamping=false;
room.cameraMove=null;room.setView('overview',true);room.apply(data.reference);
$('start').disabled=false;
$('status').textContent='场景已准备好：同一模型结果，两个固定镜头。';
$('start').onclick=async()=>{
 $('start').disabled=true;
 try{
  const frames=[];
  for(const view of ['overview','immersive']){
   for(const entry of [{id:'reference',light:data.reference},...data.cases.map(r=>({id:r.case.id,light:r.actual_light}))]){
    $('status').textContent='正在导出 '+view+' / '+entry.id;
    room.cancelTransition();room.cameraMove=null;room.compare(false);
    room.setView(view,true);room.apply(entry.light);
    await new Promise(requestAnimationFrame);
    frames.push({view,id:entry.id,light:entry.light,render_context:room.renderContext(),data_url:room.capture()});
   }
  }
  const blob=new Blob([JSON.stringify({reference:data.reference,frames})],{type:'application/json'});
  $('download').href=URL.createObjectURL(blob);$('download').hidden=false;
  $('status').textContent='8 张真实场景帧已完成，可下载用于剪辑。';
 }catch(e){$('status').textContent='导出失败：'+e.message;$('start').disabled=false;}
};

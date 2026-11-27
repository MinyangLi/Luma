import {LumaRoom, BASE} from './room.js';

const $=id=>document.getElementById(id), uuid=()=>crypto.randomUUID();
async function api(path,payload){
 const response=await fetch(path,payload?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}:{});
 const value=await response.json();if(!response.ok)throw Error(value.error||'接口失败');return value;
}
const room=new LumaRoom($('render-canvas'));
room.cameraMove=null;room.setView('overview',true);
const completed=[];
const cases=await api('./cases.json'),lights=await api('/api/scene-reference-lights');
$('run').disabled=false;
const state=sid=>api('/v1/state?session_id='+encodeURIComponent(sid));
async function capture(s){
 const frames=room.captureReferences(lights,1280);
 return api('/v1/scene-references',{session_id:s.session_id,expected_revision:s.revision,...frames});
}
function showResult(test,before,after,s){
 const row=document.createElement('section');row.className='case';
 const heading=document.createElement('h2');heading.textContent=test.title+' · '+test.goal_label;
 const images=document.createElement('div');images.className='pair';
 for(const [label,bundle] of [['REFERENCE',before],['RESULT',after]]){
  const frame=bundle.frames.find(f=>f.id==='current');
  const figure=document.createElement('figure'),img=document.createElement('img'),caption=document.createElement('figcaption');
  img.src=frame.url;img.alt=label+' '+test.title;
  caption.textContent=`${label} · ${frame.light.brightness}% / ${frame.light.temperature} K / ${frame.light.color}`;
  figure.append(img,caption);images.append(figure);
 }
 const reason=document.createElement('p');reason.textContent=s.agent_result.reason;
 row.append(heading,images,reason);$('results').append(row);
}
$('run').onclick=async()=>{
 $('run').disabled=true;
 completed.length=0;$('results').replaceChildren();$('manifest').textContent='';
 try{
  for(const test of cases){
   if(test.video){
    $('status').textContent=test.title+'：A 正在分析原始视频…';
    const input=await api('/api/demo/analyze-video',{filename:test.video});
    test.perception=input.perception;
   }
   $('status').textContent=test.title+'：正在采集同一房间的九张参考图…';
   room.cancelTransition();room.apply(BASE);
   let s=await api('/v1/sessions',{user_id:test.user_id,context:{goal:test.goal,room:'living',time_period:'evening'}});
   const before=await capture(s);
   s=await api('/v1/perceptions',{request_id:uuid(),session_id:s.session_id,perception:test.perception,
      instruction:test.instruction,scene_reference_id:before.id});
   $('status').textContent=test.title+'：千问正在根据情绪、目标与图片生成参数…';
   const deadline=Date.now()+240000;
   while(s.analysis.status==='processing'){
    if(Date.now()>deadline)throw Error('分析超时，请查看会话状态');
    await new Promise(resolve=>setTimeout(resolve,800));s=await state(s.session_id);
   }
   if(s.agent_result?.engine!=='vision_llm')throw Error(JSON.stringify(s.agent_result?.warnings||s.analysis));
   if(s.agent_result.decision==='propose'){
    s=await api('/v1/actions',{request_id:uuid(),session_id:s.session_id,expected_revision:s.revision,
       action:'confirm',proposal_id:s.proposal.proposal_id,render_context:room.renderContext()});
    const command=s.command;
    room.cancelTransition();room.apply(command.target);room.capture();
    s=await api('/v1/acks',{request_id:uuid(),session_id:s.session_id,command_id:command.command_id,
       status:'applied',actual_light:{...room.current}});
   }
   const after=await capture(s);
   showResult(test,before,after,s);
   completed.push({case:test.id,video:test.video||null,perception:test.perception,session_id:s.session_id,before,after,decision:s.agent_result});
   $('manifest').textContent=JSON.stringify(completed,null,2);
  }
  if(cases.every(test=>test.video)){
   const saved=await api('/api/demo/publish-video-results',{sessions:Object.fromEntries(completed.map(row=>[row.case,row.session_id]))});
   $('status').textContent='三组视频分析与场景已保存，均未写入偏好评分。';
   const link=document.createElement('a');link.href=saved.url;link.textContent=' 打开瞬切演示 →';$('status').append(link);
  }else $('status').textContent='三组模型决策与真实渲染已完成，均未写入偏好评分。';
 }catch(error){$('status').textContent='生成未完成：'+error.message;$('run').disabled=false}
};

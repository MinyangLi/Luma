import {LumaRoom, BASE} from './room.js';
import {mountRecorder} from './recorder.js';
import {mountMusic} from './music.js';

const $=id=>document.getElementById(id), uuid=()=>crypto.randomUUID();
const params=new URLSearchParams(location.search);
let room, state, samples=[], referenceLights={}, referenceId=null, busy=false, polling=false, executing=null, executionTask=null, rendered=null, toastTimer, manualTimer, manualPreview=false;
const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
let liveInput,musicUI,liveSubmitting=false;

async function api(path,payload){
 const response=await fetch(path,payload?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal:AbortSignal.timeout(15000)}:{signal:AbortSignal.timeout(15000)});
 const result=await response.json();if(!response.ok)throw Error(result.error||result.message||'接口调用失败');return result;
}
function toast(text){$('toast').textContent=text;$('toast').classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').classList.remove('show'),4000)}
function syncLight(light){
 $('value-brightness').textContent=Math.round(light.brightness);$('value-temperature').textContent=Math.round(light.temperature);
 $('color-dot').style.background=light.color;$('value-color').textContent=light.color.toUpperCase();
 if(!manualPreview){$('brightness').value=Math.round(light.brightness);$('temperature').value=Math.round(light.temperature/100)*100;$('color').value=light.color;$('brightness-output').textContent=Math.round(light.brightness)+'%';$('temperature-output').textContent=Math.round(light.temperature)+' K'}
}
function show(s){
 if(state?.session_id===s.session_id&&state.revision>s.revision)return;
 state=s;musicUI?.sync(s);const p=s.proposal,r=s.agent_result,working=s.analysis.status==='processing',pending=s.command?.status==='pending';
 const fresh=p&&Date.now()<p.expires_at_ms;
 const memoryCount=r?.personal_memory_count??new Set([...(r?.retrieved||[]).filter(d=>d.kind!=='knowledge').map(d=>d.id),...(r?.music?.memory_ids||[])]).size;
 $('source-badge').textContent=working?'正在看图分析':r?.engine==='vision_llm'?(memoryCount?`视觉模型 · 检索 ${memoryCount} 条个人记忆`:'视觉模型 · 无个人记忆'):r?.engine==='configuration_required'?'待配置视觉模型':r?.engine==='model_error'?'模型调用失败':'等待输入';
 $('suggestion-title').textContent=working?'正在理解你的感受并生成修改':r?.decision==='propose'?'本次环境方案':r?.decision==='hold'?'保持当前灯光':r?.decision==='ask'?'再说说你的感受':'让空间回应此刻的你';
 $('reply').textContent=working?'正在结合当前输入与场景。':s.analysis.status==='error'?s.analysis.message:r?.reason||'录制一小段视频，再说说此刻的感受或想法。';
 $('target-light').textContent=p?.target?`${p.target.brightness}% · ${p.target.temperature} K · ${p.target.color}`:'保持当前灯光';
 $('analyze').disabled=busy||working||pending||s.mode!=='assist';
 $('apply').disabled=busy||working||!fresh||p?.status!=='proposed'||s.mode!=='assist';
 $('apply').textContent=p?.status==='accepted'?(pending?'正在调整灯光…':'已应用建议'):'确认并应用建议';
 $('reject').disabled=busy||!fresh||!['proposed','clarify'].includes(p?.status);
 $('resume').hidden=s.mode==='assist';
 $('control-state').textContent=s.mode==='manual'?'手动控制中；重新生成时会恢复建议。':s.mode==='paused'?'已暂停，灯光保持。':pending?'正在应用环境修改。':'点击生成后自动应用；也可手动调整或评分。';
 $('feedback').hidden=s.command?.status!=='applied'||s.rated_commands.includes(s.command?.command_id);
 const jobs=Object.values(s.memory_jobs);const last=jobs.at(-1);
 $('memory-note').textContent=last?.status==='processing'?'评分已记录，正在更新个人记忆…':last?.status==='saved'?'个人记忆已更新，下次建议将检索这次体验。':last?.status==='error'?'记忆更新失败，可在记录页重试。':last?.message||'';
 for(const id of ['new-session','goal','period'])$(id).disabled=busy||pending;
 document.querySelectorAll('[data-room]').forEach(b=>b.disabled=busy||pending);
 $('pause').disabled=liveSubmitting;$('user-id').disabled=liveSubmitting;
 for(const id of ['brightness','temperature','color','zone-ambient','zone-task','zone-accent','restore'])$(id).disabled=liveSubmitting;
 syncLive();
 $('diagnostics').textContent=JSON.stringify({session_id:s.session_id,user_id:s.user_id,analysis:s.analysis,actual_light:s.actual_light,decision:r,command:s.command},null,2);
 showReferences(s.scene_references);
 if(pending&&!manualPreview&&executing!==s.command.command_id&&rendered!==s.command.command_id)executionTask=execute(s.command,s.session_id);
 if(s.mode==='paused')room.cancelTransition();
 if(!pending&&!executing&&!manualPreview){room.apply(s.actual_light);$('scene-state').textContent=s.command?.status==='applied'?'已执行 · 最终场景':r?.decision==='hold'?'保持原场景':r?.decision==='ask'?'等待澄清 · 保持原场景':'当前场景'}
}
async function refresh(){if(!state||polling)return;polling=true;try{show(await api('/v1/state?session_id='+encodeURIComponent(state.session_id)))}catch(e){$('connection').textContent='连接中断';toast(e.message)}finally{polling=false}}
async function execute(command,sid){
 executing=command.command_id;rendered=command.command_id;
 try{
  let result;
  if(Date.now()-command.created_at_ms>15000)result={status:'interrupted',actual:{...room.current}};
  else if(liveSubmitting){room.cancelTransition();room.compare(false);room.apply(command.target);room.capture();result={status:'applied',actual:{...room.current}}}
  else result=await room.transitionTo(command.target,reduced?0:command.transition_ms);
  const ack={request_id:uuid(),session_id:sid,command_id:command.command_id,status:result.status,actual_light:result.actual};
  let next;
  try{next=await api('/v1/acks',ack)}catch(e){if(!String(e).includes('Stale')){try{next=await api('/v1/acks',ack)}catch{toast('执行回执未确认，请查看接口状态。')}}}
  if(state?.session_id===sid&&next)show(next);
 }finally{if(executing===command.command_id)executing=null;if(state?.session_id===sid)show(state)}
}
async function action(action,extra={}){
 const sid=state.session_id;
 const latest=await api('/v1/state?session_id='+encodeURIComponent(sid));
 const next=await api('/v1/actions',{request_id:uuid(),session_id:sid,expected_revision:latest.revision,action,...extra,...(['manual','confirm'].includes(action)?{render_context:room.renderContext()}:{})});show(next);return next;
}
async function operation(fn){if(busy)return;busy=true;if(state)show(state);try{await fn()}catch(e){toast(e.message)}finally{busy=false;if(state)show(state)}}
function loadSample(index){
 const row=samples[index];if(!row)return;
 $('perception-json').value=JSON.stringify(row,null,2);document.querySelectorAll('[data-sample]').forEach(b=>b.classList.toggle('selected',+b.dataset.sample===index));
}
async function createSession(){
 const user=$('user-id').value.trim();
 const s=await api('/v1/sessions',{user_id:user,context:{goal:$('goal').value,room:room.room,time_period:$('period').value}});
 if(liveInput){liveInput.reset();$('feelings').value='';liveInput.status('不需要先确定目标，描述感受就可以。');}
 localStorage.setItem('luma-v3-user',user);localStorage.setItem('luma-v3-session',s.session_id);rendered=null;show(s);room.apply(s.actual_light);
}
async function setContext(){
 const latest=await api('/v1/state?session_id='+encodeURIComponent(state.session_id));
 show(await api('/v1/context',{session_id:state.session_id,expected_revision:latest.revision,context:{goal:$('goal').value,room:room.room,time_period:$('period').value}}));
}
async function analyze(){
 const perception=JSON.parse($('perception-json').value);await setContext();
 await submitPerception(perception,$('instruction').value);
}
async function submitPerception(perception,instruction){
 $('reply').textContent='正在采集当前画面及不同参数的参考图…';
 const images=room.captureReferences(referenceLights);
 const references=await api('/v1/scene-references',{session_id:state.session_id,expected_revision:state.revision,...images});
 showReferences(references);
 const request_id=uuid();
 show(await api('/v1/perceptions',{request_id,session_id:state.session_id,perception,instruction,scene_reference_id:references.id}));
 return request_id;
}
function syncLive(){
 const capture=liveInput?.recorder;
 $('generate-live').disabled=!state||busy||liveSubmitting||state.analysis.status==='processing'||state.command?.status==='pending'||!capture?.blob||['requesting','recording','stopping'].includes(capture.phase)||!$('feelings').value.trim();
}
async function analyzeLive(){
 const clip=liveInput.recorder.blob,expression=$('feelings').value.trim();
 if(!clip||!expression)throw Error('请先录制视频，再说说此刻的感受。');
 liveSubmitting=true;liveInput.setLocked(true);show(state);
 try{
  liveInput.status('1 / 3 · 正在分析这段视频…');
  $('camera-preview').pause();
  const request_id=uuid(),form=new FormData();form.append('request_id',request_id);
  form.append('clip',clip,clip.type.includes('mp4')?'recording.mp4':'recording.webm');
  const response=await fetch('/api/emotion/analyze',{method:'POST',body:form,signal:AbortSignal.timeout(150000)});
  const result=await response.json();if(!response.ok)throw Error(result.error||'视频分析失败，请重试。');
  if(result.perception?.request_id!==request_id)throw Error('视频分析结果不匹配，请重试。');
  $('perception-json').value=JSON.stringify(result.perception,null,2);
  $('instruction').value=expression;$('goal').value='adaptive';
  if(state.mode!=='assist')await action('resume');
  await setContext();
  liveInput.status('2 / 3 · 正在结合你的表达与场景生成修改…');
  const sid=state.session_id,rid=await submitPerception(result.perception,expression),deadline=Date.now()+240000;
  let latest=state;
  while(latest.analysis.status==='processing'){
   if(Date.now()>deadline)throw Error('生成仍未完成，请查看当前建议状态，稍后重试。');
   await new Promise(resolve=>setTimeout(resolve,800));latest=await api('/v1/state?session_id='+encodeURIComponent(sid));show(latest);
  }
  if(state.session_id!==sid||latest.analysis.request_id!==rid||latest.analysis.status!=='ready')throw Error(latest.analysis.message||'本次生成已中断，可以重新提交。');
  if(latest.agent_result?.engine!=='vision_llm')throw Error(latest.agent_result?.reason||'模型暂时不可用，请重试。');
  if(latest.agent_result.decision==='propose'){
   liveInput.status('3 / 3 · 正在应用环境修改…');
   await action('confirm',{proposal_id:latest.proposal.proposal_id});
   if(executionTask)await executionTask;
   if(state.command?.status!=='applied')throw Error('环境尚未确认应用，请查看当前场景状态。');
   liveInput.status('环境已更新。可以按住查看调光前，也可以调整或反馈。');
   if(matchMedia('(max-width:950px)').matches)$('stage').scrollIntoView({block:'center',behavior:'auto'});
  }else liveInput.status(latest.agent_result.decision==='ask'?'可以在上面的输入框继续补充，再次生成。':'本次保持当前环境。可以继续补充感受。');
 }catch(error){
  const message=error.name==='TimeoutError'?'分析超时，视频和文字已保留，可重试。':error.message;
  liveInput.status(message);throw Error(message);
 }finally{liveSubmitting=false;liveInput.setLocked(false);show(state)}
}
function showReferences(bundle){
 if(!bundle){referenceId=null;$('scene-references').hidden=true;return}
 if(referenceId===bundle.id)return;referenceId=bundle.id;$('scene-references').hidden=false;$('reference-grid').replaceChildren();
 const names={current:'采集时当前场景',baseline:'基准场景','accent-warm':'暖色氛围灯','accent-cool':'冷色氛围灯'};
 for(const frame of bundle.frames){const figure=document.createElement('figure'),img=document.createElement('img'),caption=document.createElement('figcaption');img.src=frame.url;img.alt=`${names[frame.id]||frame.id}：${frame.light.brightness}% / ${frame.light.temperature} K / ${frame.light.color}`;caption.textContent=img.alt;figure.append(img,caption);$('reference-grid').append(figure)}
 $('reference-count').textContent=`本次场景参考 · ${bundle.frames.length}张实际渲染图`;
}
$('analyze').onclick=()=>operation(analyze);
$('generate-live').onclick=()=>operation(analyzeLive);
$('new-session').onclick=()=>operation(createSession);
$('apply').onclick=()=>operation(()=>action('confirm',{proposal_id:state.proposal.proposal_id}));
$('reject').onclick=()=>operation(()=>action('reject',{proposal_id:state.proposal.proposal_id}));
$('pause').onclick=()=>operation(async()=>{await flushManual();room.cancelTransition();if(executionTask)await executionTask;await action('pause')});
$('resume').onclick=()=>operation(()=>action('resume'));
$('goal').onchange=()=>operation(setContext);$('period').onchange=()=>operation(setContext);
document.querySelectorAll('[data-sample]').forEach(b=>b.onclick=()=>loadSample(+b.dataset.sample));
async function flushManual(){
 clearTimeout(manualTimer);manualTimer=null;if(!manualPreview)return;
 const light={brightness:+$('brightness').value,temperature:+$('temperature').value,color:$('color').value};manualPreview=false;
 try{await action('manual',{light})}catch(e){toast(e.message);await refresh()}
}
function previewManual(){
 room.cancelTransition();manualPreview=true;
 const light={brightness:+$('brightness').value,temperature:+$('temperature').value,color:$('color').value};room.apply(light);
 $('brightness-output').textContent=light.brightness+'%';$('temperature-output').textContent=light.temperature+' K';
 clearTimeout(manualTimer);manualTimer=setTimeout(flushManual,180);
}
for(const id of ['brightness','temperature','color'])$(id).addEventListener('input',previewManual);
for(const zone of ['ambient','task','accent'])$('zone-'+zone).addEventListener('input',()=>{$('zone-'+zone+'-output').textContent=$('zone-'+zone).value+'%';room.setZones({[zone]:+$('zone-'+zone).value/100});previewManual()});
document.querySelectorAll('[data-room]').forEach(b=>b.onclick=()=>operation(async()=>{room.setRoom(b.dataset.room);$('room-name').textContent=b.dataset.room==='living'?'夜幕下的客厅':'留给自己的书房';$('room-en').textContent=b.dataset.room==='living'?'THE LIVING ROOM':'THE QUIET STUDY';document.querySelectorAll('[data-room]').forEach(x=>x.classList.toggle('selected',x===b));await setContext()}));
document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>{room.setView(b.dataset.view);document.querySelectorAll('[data-view]').forEach(x=>x.classList.toggle('selected',x===b))});
$('reset-camera').onclick=()=>room.setView('overview');
function compare(on){room.compare(on);$('compare').setAttribute('aria-pressed',String(on));$('comparison-badge').hidden=!on;syncLight(on?BASE:room.current)}
$('compare').onpointerdown=e=>{e.preventDefault();$('compare').setPointerCapture(e.pointerId);compare(true)};
for(const event of ['pointerup','pointercancel','lostpointercapture','blur'])$('compare').addEventListener(event,()=>compare(false));
$('compare').onkeydown=e=>{if([' ','Enter'].includes(e.key)){e.preventDefault();compare(true)}};$('compare').onkeyup=e=>{if([' ','Enter'].includes(e.key))compare(false)};
window.addEventListener('blur',()=>compare(false));document.addEventListener('visibilitychange',()=>{if(document.hidden){compare(false);room?.cancelTransition()}});
$('open-controls').onclick=()=>$('controls-dialog').showModal();$('about').onclick=()=>$('about-dialog').showModal();
document.querySelectorAll('.close-dialog').forEach(b=>b.onclick=async()=>{await flushManual();b.closest('dialog').close()});$('controls-dialog').addEventListener('close',flushManual);
$('restore').onclick=()=>operation(async()=>{manualPreview=false;clearTimeout(manualTimer);room.cancelTransition();room.setZones({ambient:1,task:1,accent:1});for(const z of ['ambient','task','accent']){$('zone-'+z).value=100;$('zone-'+z+'-output').textContent='100%'}await action('manual',{light:{...BASE}})});
document.querySelectorAll('[data-rating]').forEach(b=>b.onclick=()=>operation(async()=>{show(await api('/v1/feedback',{request_id:uuid(),session_id:state.session_id,command_id:state.command.command_id,rating:+b.dataset.rating}));toast('评分已记录。')}));
function download(url,name){const a=document.createElement('a');a.href=url;a.download=name;a.click()}
$('capture').onclick=()=>download(room.capture(),'Luma-final-scene.png');
$('export').onclick=async()=>{try{const result=await api('/v1/export?session_id='+encodeURIComponent(state.session_id));const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));download(url,'Luma-session.json');setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){toast(e.message)}};
async function history(){
 const data=await api('/v1/export?session_id='+encodeURIComponent(state.session_id));
 const memories=await api('/api/agent/memories?user_id='+encodeURIComponent(state.user_id));$('history-list').replaceChildren();
 for(const doc of memories.documents){const row=document.createElement('div');row.className='history-row';row.textContent=doc.kind.startsWith('music_')?(doc.kind==='music_preference'?doc.text:`音乐反馈：${doc.action} · ${doc.track_id||'安静'} ${doc.comment||''}`):doc.kind==='preference'?doc.text:`体验：${doc.final_light?.brightness??'—'}% / ${doc.final_light?.temperature??'—'} K，评分 ${doc.rating??'—'}`;$('history-list').append(row)}
 for(const [jobid,job] of Object.entries(state.memory_jobs)){if(['error','interrupted'].includes(job.status)){const b=document.createElement('button');b.textContent='重试记忆更新';b.onclick=()=>operation(async()=>{show(await api('/v1/retry-memory',{session_id:state.session_id,job_id:jobid}));await history()});$('history-list').append(b)}}
 for(const e of [...data.events].reverse()){const row=document.createElement('div');row.className='history-row';row.textContent=`${new Date(e.server_time_ms).toLocaleTimeString()} · ${e.event} · 状态 ${e.revision}`;$('history-list').append(row)}
}
document.querySelectorAll('[data-page]').forEach(b=>b.onclick=async()=>{document.querySelectorAll('[data-page]').forEach(x=>x.classList.toggle('active',x===b));$('experience').hidden=b.dataset.page!=='experience';$('history').hidden=b.dataset.page!=='history';if(b.dataset.page==='history'){try{await history()}catch(e){toast(e.message)}}else room.resize()});
$('diagnostics-toggle').onclick=()=>$('diagnostics').hidden=!$('diagnostics').hidden;
$('fullscreen').onclick=async()=>{document.body.classList.toggle('presentation');try{if(document.body.classList.contains('presentation')&&!document.fullscreenElement)await document.documentElement.requestFullscreen();else if(document.fullscreenElement)await document.exitFullscreen()}catch{}room.resize()};
try{
 musicUI=await mountMusic({api,getState:()=>state,show,toast});
 liveInput=mountRecorder(syncLive);
 room=new LumaRoom($('scene'),{onProgress:light=>syncLight(room?.comparing?BASE:light),onFrame:stats=>$('performance').textContent=`实时 3D · ${stats.fps} FPS`});
 samples=await api('/v3/samples.json');loadSample(Math.max(0,Math.min(4,+(params.get('sample')||1)-1)));
 referenceLights=await api('/api/scene-reference-lights');
 const health=await api('/health');$('connection').textContent=health.vision_ready?`${health.model} · ${health.retrieval}`:`${health.model} · 等待 API 配置`;
 $('user-id').value=params.get('user')||localStorage.getItem('luma-v3-user')||'demo_user';
 const sid=params.get('session')||(!params.has('sample')&&!params.has('user')?localStorage.getItem('luma-v3-session'):null);
 let restored=false;if(sid){try{const s=await api('/v1/state?session_id='+encodeURIComponent(sid));$('user-id').value=s.user_id;$('goal').value=s.context.goal;$('period').value=s.context.time_period;room.setRoom(s.context.room);$('room-name').textContent=s.context.room==='living'?'夜幕下的客厅':'留给自己的书房';$('room-en').textContent=s.context.room==='living'?'THE LIVING ROOM':'THE QUIET STUDY';document.querySelectorAll('[data-room]').forEach(b=>b.classList.toggle('selected',b.dataset.room===s.context.room));if(s.perception){$('perception-json').value=JSON.stringify(s.perception,null,2);document.querySelectorAll('[data-sample]').forEach(b=>b.classList.toggle('selected',samples[+b.dataset.sample].request_id===s.perception.request_id))}show(s);restored=true}catch{}}
 if(!restored)await createSession();
 if(state.user_expression)$('feelings').value=state.user_expression;
 liveInput.setLocked(false);syncLive();$('loading').hidden=true;setInterval(refresh,700);
}catch(e){console.error(e);$('loading').classList.add('error');$('loading').replaceChildren();const h=document.createElement('h2');h.textContent='空间暂时无法启动';const p=document.createElement('p');p.textContent=e.message;$('loading').append(h,p);$('connection').textContent='启动失败'}

import {LumaRoom} from './room.js';

const $=id=>document.getElementById(id);
const descriptions={
 excited:{goal:'想庆祝，延续兴奋',quote:'今天特别开心，想和朋友一起庆祝，让房间也热闹起来。',mood:'明亮暖橙',note:'提亮空间，加入鲜明暖橙，延续此刻的兴奋。',accent:'#e6a076'},
 low:{goal:'想提振精神，继续阅读',quote:'现在有点低落、没精神，但我想重新振作，继续阅读。',mood:'明亮冷白',note:'提高亮度，切换清爽冷白，让阅读空间更清晰。',accent:'#a9c8e8'},
 tense:{goal:'想降低刺激，安静放松',quote:'脑子停不下来，只想安静坐一会儿，让自己慢下来。',mood:'低亮暖光',note:'降低亮度，换成柔和暖光，营造安静的休息氛围。',accent:'#c69a6b'},
};
let room,records,base,selected=0,phase='before',tracks=[];
const player=$('music');
const musicToggle=$('music-toggle');
if(player&&musicToggle){
 musicToggle.onclick=()=>{if(player.paused)player.play().catch(()=>{});else player.pause()};
 player.onplay=()=>{musicToggle.textContent='暂停音乐'};
 player.onpause=()=>{musicToggle.textContent='播放音乐'};
 player.onended=()=>{musicToggle.textContent='重新播放'};
}
function displayLight(light){
 $('live-brightness').textContent=Math.round(light.brightness)+'%';
 $('live-temperature').textContent=Math.round(light.temperature/100)*100+' K';
 $('live-color').textContent=light.color.toUpperCase();
 $('live-swatch').style.background=light.color;
}
function showPhase(next){
 phase=next;
 const before=next==='before';
 $('stage').dataset.phase=next;
 $('scene-label').textContent=before?'调光前 · Reference':'调光后 · Result';
 $('status').textContent=before?'点击「一键调光」，立即切到结果。':'已直接切换。可切回 Reference，或换个景别对比。';
 $('apply').disabled=!before;
 $('apply').textContent=before?'一键调光 → Result':'已显示 Result';
 $('reference').disabled=before;
 $('reference').textContent='切回 Reference';
}
function selectCase(index){
 room.cancelTransition();room.compare(false);
 player?.pause();
 selected=index;room.apply(base);showPhase('before');
 const record=records[index],details=record.case.presentation||descriptions[record.case.id],target=record.decision.target||base;
 document.documentElement.style.setProperty('--scene-accent',details.accent);
 document.querySelectorAll('[data-case]').forEach((button,i)=>button.setAttribute('aria-pressed',String(i===index)));
 $('case-title').textContent=record.case.title;
 $('case-goal').textContent=details.goal;$('quote').textContent='“'+details.quote+'”';
 $('mood').textContent=details.mood;$('mood-note').textContent=details.note;
 $('target-brightness').textContent=target.brightness+'%';
 $('target-temperature').textContent=target.temperature+' K';
 $('target-color').textContent=target.color;
 $('target-swatch').style.background=target.color;
 $('reason').textContent=record.decision.reason;
 const memoryStatus=$('memory-status');
 if(memoryStatus){
  const count=record.decision.personal_memory_count??new Set((record.decision.retrieved||[]).filter(d=>d.kind!=='knowledge').map(d=>d.id)).size;
  memoryStatus.textContent=count?`本次检索了 ${count} 条个人记忆。`:'本次未使用个人记忆。';
 }
 $('original-session').href='/?session='+encodeURIComponent(record.session_id);
 $('case-count').textContent='0'+(index+1)+' / 03';
 const video=$('input-video');
 if(video&&record.case.video){video.pause();video.src=record.case.video.startsWith('/')?record.case.video:'/results/emotion-candidates/'+record.case.video;video.load();}
 if(player){
  const music=record.preview_music||record.decision.music,track=tracks.find(t=>t.id===music?.track_id);
  $('music-title').textContent=track?.title||'本次保持安静';
  $('music-artist').textContent=track?.artist||'';
  $('music-reason').textContent=(music?.reason||'').replace(/[，；。]音量.*$/,'。').replace(/低音量/g,'');
  if(track)player.src=track.url;else{player.removeAttribute('src');player.load()}
  if(musicToggle)musicToggle.hidden=!track;
 }
}
$('apply').onclick=()=>{
 if(!room)return;
 room.cancelTransition();room.compare(false);room.apply(records[selected].decision.target||base);showPhase('after');
 if(player?.hasAttribute('src'))player.play().catch(error=>{if(error.name!=='AbortError'&&phase==='after')$('music-reason').textContent+=' 点击播放器可开启声音。'});
};
$('reference').onclick=()=>{
 if(!room)return;
 room.cancelTransition();room.compare(false);room.apply(base);showPhase('before');
 player?.pause();
};
document.querySelectorAll('[data-view]').forEach(button=>button.onclick=()=>{
 if(!room)return;
 room.cameraMove=null;room.setView(button.dataset.view,true);
 document.querySelectorAll('[data-view]').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
});
document.querySelectorAll('[data-case]').forEach(button=>button.onclick=()=>selectCase(Number(button.dataset.case)));
try{
 const response=await fetch('./results.json');if(!response.ok)throw Error('场景记录读取失败');
 const data=await response.json();records=data.cases.map(record=>record.agent_result?{...record,decision:record.agent_result,case:{...record.case,title:record.case.label,presentation:{goal:{happy:'想先享受一下',sad:'想一个人待一会儿',angry:'想停下来缓一缓'}[record.case.id],quote:record.case.expression,mood:record.actual_light.brightness>=65?'明亮暖光':'柔和暖光',note:record.agent_result.reason,accent:record.actual_light.color}}}:record);base=data.reference;
 if(player)tracks=(await(await fetch('/api/music/catalog')).json()).tracks;
 room=new LumaRoom($('room'),{onProgress:displayLight});
 room.controls.enabled=false;room.controls.enableDamping=false;room.setView('overview',true);
 selectCase(0);
 document.querySelectorAll('[data-case]').forEach(button=>button.disabled=false);
 $('loading').hidden=true;
}catch(error){$('loading').textContent='演示未能加载：'+error.message;$('status').textContent='请刷新页面重试。'}
window.addEventListener('pagehide',event=>{if(!event.persisted)room?.dispose()});

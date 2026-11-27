// Unlock Web Audio during the user's interaction, before the asynchronous Agent request.
// Each command is consumed once; polling never restarts a track.
export class MusicPlayer {
 constructor({contextFactory=()=>new (globalThis.AudioContext||globalThis.webkitAudioContext)(),fetchAudio=url=>fetch(url),onStatus=()=>{}}={}){
  Object.assign(this,{contextFactory,fetchAudio,onStatus,ctx:null,gain:null,source:null,current:null,seen:null,buffer:null,track:null,offset:0,startedAt:0,token:0,cache:new Map(),loading:false});
 }
 async unlock(){
  try{
   if(!this.ctx){this.ctx=this.contextFactory();this.gain=this.ctx.createGain();this.gain.connect(this.ctx.destination)}
   await this.ctx.resume();return this.ctx.state==='running';
  }catch{return false}
 }
 emit(status,error=''){if(this.current)this.onStatus({...this.current,status,error})}
 position(){return this.source?Math.min(this.buffer?.duration||0,this.offset+this.ctx.currentTime-this.startedAt):this.offset}
 volume(value){if(this.gain)this.gain.gain.setValueAtTime(value/100,this.ctx.currentTime)}
 halt(reset=false){
  this.offset=reset?0:this.position();this.token++;this.loading=false;this.abort?.abort();
  if(this.source){this.source.onended=null;this.source.stop();this.source.disconnect();this.source=null}
 }
 reset(){this.halt(true);this.current=null;this.seen=null;this.buffer=null;this.track=null}
 async apply(command,tracks){
  const key=command?.session_id+':'+command?.command_id;
  if(!command?.command_id||key===this.seen)return;
  this.seen=key;this.current={...command};this.volume(command.volume);
  if(command.action==='pause'){this.halt();this.emit('paused');return}
  if(command.action==='stop'){this.halt(true);this.emit('stopped');return}
  if(['keep','volume'].includes(command.action)){
   if(!this.loading)this.emit(this.source?'playing':this.track?'paused':'stopped');return;
  }
  if(command.action!=='play')return;
  const track=tracks.find(t=>t.id===command.track_id);
  if(!track){this.halt(true);this.emit('error','曲目不存在');return}
  if(!this.ctx||this.ctx.state!=='running'){this.emit('blocked','浏览器暂未允许声音，点击播放即可继续。');return}
  if(this.source&&this.track===track.id){this.emit('playing');return}
  const resume=this.track===track.id;
  this.halt(!resume);const token=this.token;this.loading=true;
  try{
   let buffer=this.cache.get(track.id);
   if(!buffer){
    this.abort=new AbortController();const response=await this.fetchAudio(track.url,{signal:this.abort.signal});
    if(!response.ok)throw Error('音频加载失败');
    buffer=await this.ctx.decodeAudioData(await response.arrayBuffer());
    if(token!==this.token)return;
    this.cache.set(track.id,buffer);if(this.cache.size>2)this.cache.delete(this.cache.keys().next().value);
   }
   if(token!==this.token)return;
   if(this.ctx.state!=='running'){this.emit('blocked','点击播放以开启声音。');return}
   this.buffer=buffer;this.track=track.id;if(this.offset>=buffer.duration)this.offset=0;
   const source=this.ctx.createBufferSource();source.buffer=buffer;source.connect(this.gain);this.source=source;
   source.onended=()=>{if(this.source===source){this.source=null;this.offset=0;source.disconnect();this.emit('ended')}};
   this.startedAt=this.ctx.currentTime;source.start(0,this.offset);this.emit('playing');
  }catch(e){if(token===this.token&&e.name!=='AbortError')this.emit('error','音频暂时无法播放，请重试或换一首。')}
  finally{if(token===this.token)this.loading=false}
 }
}

export async function mountMusic({api,getState,show,toast}){
 const $=id=>document.getElementById(id),tracks=(await api('/api/music/catalog')).tracks;
 const player=new MusicPlayer({fetchAudio:(url,options)=>fetch(url,options),onStatus:async event=>{
  const payload={request_id:crypto.randomUUID(),session_id:event.session_id,command_id:event.command_id,status:event.status,error:event.error};
  try{let s;try{s=await api('/v1/music/acks',payload)}catch{s=await api('/v1/music/acks',payload)}if(getState()?.session_id===s.session_id)show(s)}catch(e){toast('音乐状态未同步：'+e.message)}
 }});
 let sid=null,queue=Promise.resolve(),selectedCategory=null;
 // This only unlocks the audio device; it never starts music before a command exists.
 document.addEventListener('pointerdown',()=>{void player.unlock()},{capture:true});
 document.addEventListener('keydown',()=>{void player.unlock()},{capture:true});
 function request(kind,action,extra={}){
  const state=getState();if(!state)return;
  const session=state.session_id,command=state.music?.command_id;
  queue=queue.catch(()=>{}).then(async()=>{
   const latest=await api('/v1/state?session_id='+encodeURIComponent(session));
   if(getState()?.session_id!==session)return;
   const result=await api('/v1/music/'+(kind==='feedback'?'feedback':'actions'),{
    request_id:crypto.randomUUID(),session_id:session,expected_revision:latest.music.revision,
    ...(kind==='feedback'?{command_id:command}:{}),action,...extra});
   if(getState()?.session_id===session)show(result);
   if(kind==='feedback'){$('music-comment').value='';toast('音乐反馈已记住，下次选曲会参考。')}
  }).catch(e=>toast(e.message));
  return queue;
 }
 $('music-play').onclick=()=>{void player.unlock();request('action','play')};
 $('music-pause').onclick=()=>request('action','pause');
 $('music-stop').onclick=()=>request('action','stop');
 $('music-next').onclick=()=>request('action','next',{category:$('music-category').value});
 $('music-category').onchange=()=>request('action','select',{category:$('music-category').value});
 $('music-track').onchange=()=>request('action','select',{track_id:$('music-track').value});
 $('music-volume').oninput=()=>{player.volume(+$('music-volume').value);$('music-volume-output').textContent=$('music-volume').value+'%'};
 $('music-volume').onchange=()=>request('action','volume',{volume:+$('music-volume').value});
 $('music-auto').onchange=()=>request('action',$('music-auto').checked?'enable_auto':'disable_auto');
 document.querySelectorAll('[data-music-rating]').forEach(b=>b.onclick=()=>request('feedback',b.dataset.musicRating));
 $('music-send').onclick=()=>request('feedback','comment',{comment:$('music-comment').value.trim()});
 function sync(s){
  if(sid!==s.session_id){player.reset();sid=s.session_id;selectedCategory=null;$('music-comment').value=''}
  const m=s.music||{},track=tracks.find(t=>t.id===m.track_id),category=track?.category||'calm';
  if(selectedCategory!==category){
   selectedCategory=category;$('music-category').value=category;$('music-track').replaceChildren();
   const placeholder=document.createElement('option');placeholder.value='';placeholder.textContent='选择一首音乐';placeholder.disabled=true;$('music-track').append(placeholder);
   for(const t of tracks.filter(t=>t.category===category)){
    const option=document.createElement('option');option.value=t.id;option.textContent=t.title+(t.preview?' · 30秒试听':'');$('music-track').append(option);
   }
  }
  if(track)$('music-track').value=track.id;
  $('music-title').textContent=track?track.title:'等待本次配乐';
  $('music-artist').textContent=track?track.artist+(track.preview?' · 30秒试听':''):'';
  $('music-reason').textContent=m.reason||'生成环境后，自动播放适合此刻的音乐。';
  const status={idle:'等待生成',pending:'准备播放…',playing:'正在播放',paused:'已暂停',stopped:'保持安静',ended:'播放结束',blocked:'点击播放开启声音',error:'播放失败，可重试',interrupted:'已中断，点击播放继续'};
  $('music-status').textContent=status[m.status]||'等待生成';
  $('music-auto').checked=s.music_auto_enabled!==false;
  if(document.activeElement!==$('music-volume')){$('music-volume').value=m.volume??20;$('music-volume-output').textContent=(m.volume??20)+'%'}
  $('music-play').disabled=!m.track_id||m.status==='playing';
  $('music-pause').disabled=!['playing','pending'].includes(m.status);
  $('music-stop').disabled=!m.track_id||m.status==='stopped';
  document.querySelectorAll('[data-music-rating]').forEach(b=>b.disabled=!m.played||b.dataset.musicRating===m.feedback_action);
  $('music-send').disabled=!m.played;
  $('music-feedback-note').textContent=m.feedback_id?'音乐反馈已保存，下次会检索这次体验。':'';
  void player.apply({...m,session_id:s.session_id},tracks);
 }
 return {sync,player,tracks};
}

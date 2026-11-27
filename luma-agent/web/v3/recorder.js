export const MAX_CLIP_BYTES=20*1024*1024;
export const MIN_RECORD_MS=2500, MAX_RECORD_MS=9000;

export class ClipRecorder {
 constructor({onChange=()=>{},mediaDevices=globalThis.navigator?.mediaDevices,Recorder=globalThis.MediaRecorder,now=()=>performance.now()}={}){
  Object.assign(this,{onChange,mediaDevices,Recorder,now,phase:'idle',stream:null,recorder:null,blob:null,generation:0,message:'',elapsed:0});
 }
 change(phase,message=''){this.phase=phase;this.message=message;this.onChange(this)}
 release(){clearTimeout(this.limitTimer);clearInterval(this.clockTimer);for(const track of this.stream?.getTracks()||[])track.stop();this.stream=null}
 cancel(){this.generation++;if(this.recorder?.state==='recording')this.recorder.stop();this.release();this.recorder=null;this.change(this.blob?'ready':'idle')}
 async start(){
  if(['requesting','recording','stopping'].includes(this.phase))return;
  if(!this.mediaDevices?.getUserMedia||!this.Recorder){this.change('error','当前浏览器不支持摄像头录制，请使用 Chrome／Edge，或选择已有视频。');return}
  const token=++this.generation;this.change('requesting','请允许使用摄像头和麦克风…');
  let stream;
  try{
   stream=await this.mediaDevices.getUserMedia({video:{facingMode:{ideal:'user'},width:{ideal:1280},height:{ideal:720},frameRate:{ideal:24,max:30}},audio:true});
   if(token!==this.generation){for(const t of stream.getTracks())t.stop();return}
   this.stream=stream;
   const mimeType=['video/webm;codecs=vp8,opus','video/webm','video/mp4'].find(t=>this.Recorder.isTypeSupported(t));
   if(!mimeType)throw Object.assign(Error(),{name:'NotSupportedError'});
   const recorder=new this.Recorder(stream,{mimeType,videoBitsPerSecond:1800000,audioBitsPerSecond:96000});
   this.recorder=recorder;this.chunks=[];this.bytes=0;this.failure=null;
   recorder.onstart=()=>{
    if(token!==this.generation)return;
    this.blob=null;this.started=this.now();this.elapsed=0;this.change('recording','约 3 秒后可点击结束；9 秒自动结束，之后可以预览。');
    this.clockTimer=setInterval(()=>{this.elapsed=this.now()-this.started;this.onChange(this)},100);
    this.limitTimer=setTimeout(()=>this.stop(true),MAX_RECORD_MS);
   };
   recorder.ondataavailable=event=>{
    if(token!==this.generation||!event.data?.size)return;
    this.bytes+=event.data.size;
    if(this.bytes>MAX_CLIP_BYTES){this.failure='视频超过 20 MiB，请重新录制。';this.stop(true);return}
    this.chunks.push(event.data);
   };
   recorder.onerror=()=>{if(token===this.generation){this.failure='录制中断，请重新录制。';this.stop(true)}};
   recorder.onstop=()=>{
    if(token!==this.generation)return;
    this.release();this.recorder=null;
    if(this.failure||!this.chunks.length){this.blob=null;this.change('error',this.failure||'没有录到视频，请重试。');return}
    this.blob=new Blob(this.chunks,{type:recorder.mimeType||mimeType});this.chunks=[];
    this.change('ready','录制已结束，摄像头已关闭。填写感受后即可生成。');
   };
   for(const track of stream.getTracks())track.addEventListener('ended',()=>{if(this.phase==='recording'){this.failure='摄像头或麦克风中断，请重新录制。';this.stop(true)}});
   recorder.start(250);
  }catch(error){
   if(token!==this.generation){for(const t of stream?.getTracks()||[])t.stop();return}
   this.release();this.recorder=null;
   const messages={NotAllowedError:'摄像头或麦克风权限未开启。请在浏览器地址栏允许访问后重试。',NotFoundError:'没有找到摄像头或麦克风，可以选择已录好的视频。',NotReadableError:'摄像头可能被其他应用占用，请关闭占用后重试。',NotSupportedError:'当前浏览器不支持 MP4／WebM 录制，请换用 Chrome／Edge。'};
   this.change('error',messages[error.name]||'无法开始录制，请检查设备后重试。');
  }
 }
 stop(force=false){
  if(this.phase!=='recording')return;
  this.elapsed=this.now()-this.started;
  if(!force&&this.elapsed<MIN_RECORD_MS)throw Error('请再录制片刻，至少需要约 3 秒。');
  this.change('stopping','正在整理录制片段…');
  if(this.recorder?.state==='recording')this.recorder.stop();
  this.release();
 }
 useFile(file){
  if(!file||file.size===0)throw Error('所选视频为空。');
  if(file.size>MAX_CLIP_BYTES)throw Error('视频不能超过 20 MiB。');
  if(!/\.(mp4|webm)$/i.test(file.name)&&!/^video\/(mp4|webm)(;|$)/.test(file.type))throw Error('请选择 MP4 或 WebM 视频。');
  this.cancel();this.blob=file;this.change('ready','已选择视频。填写感受后即可生成。');
 }
}

export function mountRecorder(onChange=()=>{}){
 const $=id=>document.getElementById(id),preview=$('camera-preview');let objectUrl=null,lastBlob=null,locked=false;
 const recorder=new ClipRecorder({onChange:update});
 function update(){
  const phase=recorder.phase,active=['requesting','recording','stopping'].includes(phase);
  $('record-start').disabled=locked||active;$('record-start').textContent=recorder.blob?'重新录制':'开始录制';
  $('record-stop').hidden=!active;$('record-stop').disabled=phase!=='recording'||recorder.elapsed<MIN_RECORD_MS;
  $('upload-clip').disabled=locked||active;$('feelings').disabled=locked;
  $('record-timer').textContent=phase==='recording'?(recorder.elapsed/1000).toFixed(1)+' / 9 秒':'';
  $('record-status').textContent=recorder.message||'录制约 3–9 秒，9 秒自动结束；结束后关闭摄像头。';
  if(phase==='recording'&&preview.srcObject!==recorder.stream){
   preview.pause();preview.removeAttribute('src');preview.srcObject=recorder.stream;preview.muted=true;preview.controls=false;preview.classList.add('mirrored');preview.play().catch(()=>{});
  }
  if(!recorder.stream&&preview.srcObject)preview.srcObject=null;
  if(recorder.blob&&recorder.blob!==lastBlob){
   preview.pause();if(objectUrl)URL.revokeObjectURL(objectUrl);objectUrl=URL.createObjectURL(recorder.blob);lastBlob=recorder.blob;
   preview.srcObject=null;preview.src=objectUrl;preview.muted=false;preview.controls=true;preview.classList.remove('mirrored');preview.load();
  }
  preview.hidden=!(recorder.stream||recorder.blob);$('camera-placeholder').hidden=!preview.hidden;
  onChange();
 }
 $('record-start').onclick=()=>recorder.start();
 $('record-stop').onclick=()=>{try{recorder.stop()}catch(e){$('record-status').textContent=e.message}};
 $('upload-clip').onclick=()=>$('clip-file').click();
 $('clip-file').onchange=()=>{try{recorder.useFile($('clip-file').files[0])}catch(e){$('record-status').textContent=e.message}$('clip-file').value=''};
 $('feelings').oninput=onChange;
 document.addEventListener('visibilitychange',()=>{if(document.hidden&&recorder.phase==='requesting')recorder.cancel();else if(document.hidden&&recorder.phase==='recording'){if(recorder.elapsed>=MIN_RECORD_MS)recorder.stop(true);else recorder.cancel()}});
 window.addEventListener('pagehide',()=>{recorder.cancel();if(objectUrl)URL.revokeObjectURL(objectUrl)});
 update();
 return {recorder,setLocked(value){locked=value;update()},status(message){$('live-progress').textContent=message},reset(){recorder.cancel();recorder.blob=null;lastBlob=null;if(objectUrl)URL.revokeObjectURL(objectUrl);objectUrl=null;preview.removeAttribute('src');preview.load();update()}};
}

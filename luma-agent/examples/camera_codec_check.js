// Explicit test fixture: exercises real browser encoding without accessing a camera.
import {ClipRecorder} from '../web/v3/recorder.js';
const $=id=>document.getElementById(id),video=$('source'),canvas=$('frames'),g=canvas.getContext('2d');
let audio,raf,tracks;
const recorder=new ClipRecorder({mediaDevices:{getUserMedia:async()=>{
 audio=new AudioContext();await audio.resume();const dest=audio.createMediaStreamDestination();
 audio.createMediaElementSource(video).connect(dest);await video.play();
 function draw(){g.drawImage(video,0,0,canvas.width,canvas.height);raf=requestAnimationFrame(draw)}draw();
 const stream=canvas.captureStream(24);for(const t of dest.stream.getAudioTracks())stream.addTrack(t);tracks=stream.getTracks();return stream;
}},onChange:async r=>{
 $('status').textContent=r.phase+' · '+(r.elapsed/1000).toFixed(1)+' 秒';
 if(r.phase==='ready'){
  video.pause();cancelAnimationFrame(raf);await audio.close();
  const id=crypto.randomUUID(),form=new FormData();form.append('request_id',id);form.append('clip',r.blob,'browser-recording.webm');
  $('status').textContent='正在将浏览器实际录制的 WebM 送入 A…';
  const response=await fetch('/api/emotion/analyze',{method:'POST',body:form});const value=await response.json();
  $('result').textContent=JSON.stringify({http_status:response.status,blob_type:r.blob.type,bytes:r.blob.size,automatic_stop_seconds:r.elapsed/1000,tracks_ended:tracks.every(t=>t.readyState==='ended'),response:value},null,2);
  $('status').textContent=response.ok?'浏览器录制 → 自动停止 → A 分析通过':'测试失败';
 }
}});
$('start').onclick=()=>{$('start').disabled=true;recorder.start()};

import test from 'node:test';
import assert from 'node:assert/strict';
import {ClipRecorder,MIN_RECORD_MS} from './recorder.js';

function fixture(){
 let time=0,stopped=0;const constraints=[];
 const tracks=[{stop(){stopped++},addEventListener(){}},{stop(){stopped++},addEventListener(){}}];
 const stream={getTracks:()=>tracks};
 class Recorder{
  static isTypeSupported(type){return type.startsWith('video/webm')}
  constructor(){this.mimeType='video/webm';this.state='inactive'}
  start(){this.state='recording';queueMicrotask(()=>this.onstart())}
  stop(){this.state='inactive';this.ondataavailable({data:new Blob(['actual recorded bytes'])});this.onstop()}
 }
 const recorder=new ClipRecorder({mediaDevices:{async getUserMedia(options){constraints.push(options);return stream}},Recorder,now:()=>time});
 return {recorder,stream,constraints,setTime:value=>time=value,get stopped(){return stopped}};
}
test('front-facing recording ends with original bytes and releases camera and microphone',async()=>{
 const f=fixture();await f.recorder.start();assert.equal(f.recorder.phase,'recording');
 assert.equal(f.constraints[0].video.facingMode.ideal,'user');assert.equal(f.constraints[0].audio,true);
 assert.throws(()=>f.recorder.stop(),/至少/);f.setTime(MIN_RECORD_MS+100);f.recorder.stop();
 assert.equal(f.recorder.phase,'ready');assert.equal(await f.recorder.blob.text(),'actual recorded bytes');assert.equal(f.stopped,2);
});
test('late camera permission after cancellation closes devices without recording',async()=>{
 const f=fixture();let grant;f.recorder.mediaDevices={getUserMedia:()=>new Promise(resolve=>grant=resolve)};
 const pending=f.recorder.start();f.recorder.cancel();grant(f.stream);await pending;
 assert.equal(f.stopped,2);assert.equal(f.recorder.blob,null);assert.equal(f.recorder.phase,'idle');
});
test('permission denial is visible and allows retry',async()=>{
 const f=fixture();f.recorder.mediaDevices={getUserMedia:async()=>{throw Object.assign(Error(),{name:'NotAllowedError'})}};
 await f.recorder.start();assert.equal(f.recorder.phase,'error');assert.match(f.recorder.message,/权限/);assert.equal(f.recorder.blob,null);
});
test('re-record cancels old capture and never retains an active stream',async()=>{
 const f=fixture();await f.recorder.start();f.setTime(3000);f.recorder.stop();
 await f.recorder.start();assert.equal(f.recorder.blob,null);f.recorder.cancel();assert.equal(f.stopped,4);assert.equal(f.recorder.phase,'idle');
});

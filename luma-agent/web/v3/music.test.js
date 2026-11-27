import test from 'node:test';
import assert from 'node:assert/strict';
import {MusicPlayer} from './music.js';

function fixture(fetchAudio){
 const events=[],sources=[];
 const ctx={state:'suspended',currentTime:0,destination:{},async resume(){this.state='running'},
  createGain(){return {connect(){},gain:{setValueAtTime(v){this.value=v}}}},
  async decodeAudioData(){return {duration:30}},
  createBufferSource(){const s={connect(){},disconnect(){},start(...args){this.args=args;this.started=true},stop(){this.stopped=true},onended:null};sources.push(s);return s}};
 const player=new MusicPlayer({contextFactory:()=>ctx,fetchAudio:fetchAudio||(async()=>({ok:true,arrayBuffer:async()=>new ArrayBuffer(8)})),onStatus:e=>events.push(e)});
 const tracks=[{id:'a',url:'/a'},{id:'b',url:'/b'}];
 const command=(id,action='play',extra={})=>({session_id:'s',command_id:id,action,track_id:'a',volume:20,...extra});
 return {player,ctx,events,sources,tracks,command};
}

test('unlocked asynchronous generation autoplays once despite repeated state polls',async()=>{
 const f=fixture();await f.player.unlock();await f.player.apply(f.command('1'),f.tracks);
 await f.player.apply(f.command('1'),f.tracks);await f.player.apply(f.command('1'),f.tracks);
 assert.equal(f.sources.length,1);assert.equal(f.events.at(-1).status,'playing');assert.equal(f.player.gain.gain.value,.2);
 f.sources[0].onended();assert.equal(f.events.at(-1).status,'ended');
 await f.player.apply(f.command('1'),f.tracks);assert.equal(f.sources.length,1);
});

test('pause and resume preserve position; volume changes do not restart music',async()=>{
 const f=fixture();await f.player.unlock();await f.player.apply(f.command('1'),f.tracks);
 f.ctx.currentTime=7;await f.player.apply(f.command('2','volume',{volume:12}),f.tracks);
 assert.equal(f.sources.length,1);assert.equal(f.player.gain.gain.value,.12);
 await f.player.apply(f.command('3','pause'),f.tracks);assert.equal(f.events.at(-1).status,'paused');
 f.ctx.currentTime=20;await f.player.apply(f.command('4'),f.tracks);
 assert.equal(f.sources[1].args[1],7);
});

test('stopping during download prevents late playback and emits no playing ACK',async()=>{
 let finish;const f=fixture(()=>new Promise(resolve=>finish=resolve));await f.player.unlock();
 const pending=f.player.apply(f.command('1'),f.tracks);
 await f.player.apply(f.command('2','stop'),f.tracks);
 finish({ok:true,arrayBuffer:async()=>new ArrayBuffer(8)});await pending;
 assert.equal(f.sources.length,0);assert.equal(f.events.at(-1).status,'stopped');
});

test('volume changed during loading applies to the current command',async()=>{
 let finish;const f=fixture(()=>new Promise(resolve=>finish=resolve));await f.player.unlock();
 const pending=f.player.apply(f.command('1'),f.tracks);
 await f.player.apply(f.command('2','volume',{volume:9}),f.tracks);
 finish({ok:true,arrayBuffer:async()=>new ArrayBuffer(8)});await pending;
 assert.equal(f.sources.length,1);assert.equal(f.events.at(-1).command_id,'2');assert.equal(f.player.gain.gain.value,.09);
});

test('blocked playback and failed download are technical events, with explicit retry',async()=>{
 const f=fixture(async()=>({ok:false}));await f.player.apply(f.command('1'),f.tracks);
 assert.equal(f.events.at(-1).status,'blocked');await f.player.unlock();
 await f.player.apply(f.command('2'),f.tracks);assert.equal(f.events.at(-1).status,'error');assert.equal(f.sources.length,0);
});

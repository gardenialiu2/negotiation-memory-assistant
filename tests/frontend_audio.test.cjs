const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const src=fs.readFileSync(path.join(__dirname,'../static/app.js'),'utf8');
const wavSource=src.slice(src.indexOf('function wav('),src.indexOf('function newGroup('));
const wav=vm.runInNewContext(wavSource+';wav',{Blob,ArrayBuffer,DataView,Math});
test('WAV output encodes ordered PCM parts and clips peaks',async()=>{
 const blob=wav([new Float32Array([-2,-.5]),new Float32Array([0,.5,2])],16000);
 const bytes=await blob.arrayBuffer(),v=new DataView(bytes);
 assert.equal(blob.type,'audio/wav');assert.equal(bytes.byteLength,54);
 assert.equal(Buffer.from(bytes).subarray(0,4).toString(),'RIFF');
 assert.equal(v.getUint32(24,true),16000);assert.equal(v.getUint16(22,true),1);
 assert.equal(v.getUint32(40,true),10);
 assert.deepEqual(Array.from({length:5},(_,i)=>v.getInt16(44+i*2,true)),[-32768,-16384,0,16383,32767]);
});
test('worklet flush emits partial audio before boundary acknowledgement',()=>{
 let Recorder;const messages=[];
 class Base{constructor(){this.port={postMessage:m=>messages.push(m)};}}
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../static/recorder-worklet.js'),'utf8'),{AudioWorkletProcessor:Base,sampleRate:16000,Float32Array,registerProcessor:(name,cls)=>Recorder=cls});
 const recorder=new Recorder();recorder.process([[new Float32Array([1,.5]),new Float32Array([-1,.5])]]);
 assert.equal(messages.length,0);recorder.port.onmessage({data:{type:'flush',token:7}});
 assert.equal(messages[0].type,'pcm');assert.deepEqual(Array.from(messages[0].pcm),[0,.5]);
 assert.equal(messages[1].type,'flushed');assert.equal(messages[1].token,7);
 recorder.port.onmessage({data:{type:'flush',token:8}});assert.equal(messages.length,3);
});
test('successful refreshed state clears previous processing error',()=>{
 const nodes=new Map();const $=id=>{if(!nodes.has(id))nodes.set(id,{hidden:false,textContent:'',innerHTML:'',dataset:{}});return nodes.get(id);};
 const session={participants:['A','B'],points:[],agreements:[],utterances:[],status:'error',last_error:'Missing response evidence'};
 const renderSource=src.slice(src.indexOf('function render('),src.indexOf('function reviewHTML('));
 const render=vm.runInNewContext(renderSource+';render',{$,session,controls(){},pointHTML(){},agreementHTML(){},utteranceHTML(){},renderAnalysis(){},document:{querySelector:()=>({dataset:{}})},esc:x=>x});
 render();assert.equal($('error').hidden,false);assert.equal($('retry').hidden,false);
 session.last_error=null;session.status='idle';render();
 assert.equal($('error').hidden,true);assert.equal($('error').textContent,'');assert.equal($('retry').hidden,true);
});
test('reconnection restores status even when saved state is unchanged',async()=>{
 const session={id:'test',status:'idle'};let renders=0;
 const refreshSource=src.slice(src.indexOf('async function refresh('),src.indexOf('async function listSessions('));
 const refresh=vm.runInNewContext(refreshSource+';refresh',{session,api:async()=>({...session}),$:()=>({textContent:'Connection interrupted · Failed to fetch'}),render:()=>renders++});
 await refresh();assert.equal(renders,1);
});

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
test('issue links are read from cited turns when the model gives none',()=>{
 const linksSource=src.slice(src.indexOf('function issueLinks('),src.indexOf('function renderIssues('));
 const session={participants:['G (Buyer)','M (Supplier)'],utterances:Array.from({length:9},(_,i)=>({id:`u${i}`}))};
 const issueLinks=vm.runInNewContext(linksSource+';issueLinks',{session});
 const points=[
  {id:'p1',speaker:'G (Buyer)',status:'unaddressed',evidence_ids:['u0'],response_ids:[]},
  {id:'p2',speaker:'M (Supplier)',status:'partially_addressed',evidence_ids:['u3'],response_ids:['u4','u6']},
  {id:'p3',speaker:'G (Buyer)',status:'unaddressed',evidence_ids:['u4'],response_ids:[]}];
 const plain=x=>JSON.parse(JSON.stringify(x));
 // p3 was raised in the turn that answered p2, so they are linked; the agreement proposed in that turn settles both
 let {replies,settles}=issueLinks(points,[{id:'a1',evidence_ids:['u8','u4']}]);
 assert.deepEqual(plain(replies),[['p2','p3']]);
 assert.deepEqual(plain(settles.get('a1')).sort(),['p2','p3']);
 // two points raised in the proposal turn: unclear which one is settled, so none is
 ({settles}=issueLinks([...points,{id:'p4',speaker:'G (Buyer)',status:'unaddressed',evidence_ids:['u4'],response_ids:[]}],[{id:'a1',evidence_ids:['u8','u4']}]));
 assert.deepEqual(plain(settles.get('a1')),[]);
 // explicit model links win over inferred ones
 ({replies,settles}=issueLinks(points.map(p=>({...p,contests:p.id==='p1'?['p2']:[]})),[{id:'a1',evidence_ids:['u4'],point_ids:['p1']}]));
 assert.deepEqual(plain(replies),[['p1','p2']]);
 assert.deepEqual(plain(settles.get('a1')),['p1']);
});
test('recap summary lists agreements, then open points by person',()=>{
 const part=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b));
 const code=part('function issueLinks(','function renderIssues(')+part('const nameRole=','function renderRecap(')+part('function recapText(','function openRecap(');
 const G='Georgia (Buyer)',M='Marnie (Supplier)',P=(id,speaker,description,status,ev,rs)=>({id,speaker,description,status,evidence_ids:ev,response_ids:rs});
 const session={participants:[G,M],utterances:Array.from({length:6},(_,i)=>({id:`u${i+1}`})),agreements:[{id:'a1',terms:'Three fifty a month.',evidence_ids:['u5','u6'],status:'current'}],
  points:[P('p1',G,'Five trucks.','unaddressed',['u1'],[]),P('p2',M,'Full payment upfront.','partially_addressed',['u2'],['u3']),P('p3',G,'Half upfront.','unaddressed',['u3'],[]),
   P('p4',M,'Four hundred a month.','partially_addressed',['u4'],['u5']),P('p5',G,'Three fifty a month.','unaddressed',['u5'],[])]};
 const recapText=vm.runInNewContext(code+';recapText',{session});
 assert.equal(recapText(),['Common Ground · Georgia (Buyer) & Marnie (Supplier)','','Agreed','- Three fifty a month.','','Still on the table',
  'Georgia','- Five trucks.','- Half upfront. (contested)','Marnie','- Full payment upfront. (contested)'].join('\n'));
});
test('reconnection restores status even when saved state is unchanged',async()=>{
 const session={id:'test',status:'idle'};let renders=0;
 const refreshSource=src.slice(src.indexOf('async function refresh('),src.indexOf("window.addEventListener('beforeunload'"));
 const refresh=vm.runInNewContext(refreshSource+';refresh',{session,api:async()=>({...session}),$:()=>({textContent:'Connection interrupted · Failed to fetch'}),render:()=>renders++});
 await refresh();assert.equal(renders,1);
});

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
test('convergence reads figures and measures the gap closed and who moved',()=>{
 const code=src.slice(src.indexOf('const MONTHS='),src.indexOf('function renderConvergence('));
 const {parseValues,convergence}=vm.runInNewContext(code+';({parseValues,convergence})',{});
 const plain=x=>JSON.parse(JSON.stringify(x));
 assert.deepEqual(plain(parseValues('Delivery by September 11th').map(v=>[v.kind,v.label])),[['date','Sep 11']]);
 assert.deepEqual(plain(parseValues('Supply in increments of 300 (300 or 600)').map(v=>v.v)),[300,300,600]);
 assert.deepEqual(plain(parseValues('Pay $3,500 upfront').map(v=>[v.kind,v.v])),[['money',3500]]);
 const P=(id,side,origin,description,settledBy=null)=>({id,side,origin,description,settledBy,closed:!!settledBy});
 const pts=[P('p1',0,0,'Delivery by September 11th','a1'),P('p2',1,1,'Delivery by September 15th','a1'),P('p3',0,2,'Delivery by September 12th','a1'),P('p4',1,3,'Free returns')];
 const issues=convergence(pts,[[pts[0],pts[1]],[pts[1],pts[2]]],[{id:'a1',terms:'300 burgers, delivery by September 12th',origin:4}]);
 assert.equal(issues.length,2);
 const [date,other]=issues;
 assert.equal(date.outcome,'agreed');assert.equal(date.title,'Delivery');assert.equal(date.settled.label,'Sep 12');
 assert.equal(date.gap0,4);assert.equal(date.gapT,0);assert.equal(date.closed,1);
 assert.deepEqual(plain(date.share),[0.25,0.75]);
 assert.equal(other.numeric,false);assert.equal(other.outcome,'waiting');
 // still apart: buyer 500, supplier 300, buyer moves to 400
 const q=[P('q1',0,0,'500 units'),P('q2',1,1,'300 units'),P('q3',0,2,'400 units')];
 const [open]=convergence(q,[[q[0],q[1]],[q[1],q[2]]],[]);
 assert.equal(open.outcome,'contested');assert.equal(open.closed,0.5);assert.deepEqual(plain(open.share),[1,0]);
});
test('figures spoken as words are read, and a revised count is one issue',()=>{
 const code=src.slice(src.indexOf('const MONTHS='),src.indexOf('function renderConvergence('));
 const {parseValues,wordsToDigits,convergence}=vm.runInNewContext(code+';({parseValues,wordsToDigits,convergence})',{});
 const plain=x=>JSON.parse(JSON.stringify(x));
 assert.equal(wordsToDigits('three hundred and fifty burgers, twenty-five crates, a thousand units'),'350 burgers, 25 crates, 1000 units');
 assert.equal(wordsToDigits('Delivery on September twelfth or May the twenty-first'),'Delivery on September 12th or May the 21th');
 assert.equal(wordsToDigits('five and three'),'5 and 3');
 assert.deepEqual(plain(parseValues('Price for three burgers is eleven dollars').map(v=>[v.kind,v.v])),[['num',3],['money',11]]);
 const P=(id,side,origin,description,settledBy=null)=>({id,side,origin,description,settledBy,closed:!!settledBy});
 const pts=[P('p1',0,1,'Order of five burgers'),P('p2',0,3,'Purchase of three burgers','a1'),P('p3',1,4,'Price for three burgers is twelve dollars','a1'),P('p4',0,5,'Price for three burgers is ten dollars','a1'),P('p5',1,6,'Price for three burgers is eleven dollars','a1')];
 const [qty,price]=convergence(pts,[[pts[2],pts[3]],[pts[3],pts[4]]],[{id:'a1',terms:'Three burgers for eleven dollars',origin:8}]);
 assert.deepEqual(plain(qty.points.map(p=>p.id)),['p1','p2']);assert.equal(qty.numeric,true);assert.equal(qty.gap0,null);assert.equal(qty.settled.v,3);
 assert.equal(price.kind,'money');assert.deepEqual(plain(price.offers.map(o=>o.v)),[12,10,11]);
 assert.equal(price.settled.v,11);assert.equal(price.gap0,2);assert.equal(price.closed,1);assert.deepEqual(plain(price.share),[0.5,0.5]);
});

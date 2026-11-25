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
 const pulse={dataset:{}};
 const render=vm.runInNewContext(renderSource+';render',{$,session,controls(){},pointHTML(){},agreementHTML(){},utteranceHTML(){},renderAnalysis(){},document:{querySelector:()=>pulse},esc:x=>x});
 render();assert.equal($('error').hidden,false);assert.equal($('retry').hidden,false);assert.equal(pulse.dataset.state,'error');
 session.last_error=null;session.status='idle';render();
 assert.equal($('error').hidden,true);assert.equal($('error').textContent,'');assert.equal($('retry').hidden,true);assert.equal(pulse.dataset.state,'idle');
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
 const code=part('function ledgerView(','const personName=')+part('function issueLinks(','function renderIssues(')+part('const nameRole=','function renderRecap(')+part('function recapText(','function openRecap(');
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
test('speaker setup uses the entered name and role and hides the conversation start',()=>{
 const nodes=new Map();const $=id=>{if(!nodes.has(id))nodes.set(id,{hidden:false,disabled:false,textContent:'',toggleAttribute(){}});return nodes.get(id);};
 const session={participants:['Alex (Buyer)','Jordan (Seller)'],audio_pipeline:'local_huit',voices_ready:false};
 const code=src.slice(src.indexOf('function automaticAudio('),src.indexOf('function lastEnd('));
 const nameRole=s=>{const [,n,r]=s.match(/^(.*?)\s*(?:\((.*)\))?\s*$/);return [n,r||''];};
 const configure=vm.runInNewContext(code+';configureVoiceControls',{$,document:{querySelector:()=>$('hint')},session,nameRole,openingContinue:null,openingAction:'',personName:s=>nameRole(s)[0],busy:false,recording:false,sending:false,openingCancel:null,openingIndex:null,openingPrompt:'',pipelineConfig:{local_huit:{problem:null}}});
 configure();assert.equal($('entranceRecord').hidden,true);assert.equal($('testAudio').textContent,'Test person 1 audio');assert.match($('voiceScript').textContent,/My name is Alex, and my role is Buyer/);
 session.voices_ready=true;configure();assert.equal($('automaticVoices').hidden,true);assert.equal($('entranceRecord').hidden,false);
 session.audio_pipeline='manual';configure();assert.match($('hint').textContent,/Tap a name/);assert.equal($('automaticVoices').hidden,true);
});
test('speaker test guides each person and waits for saved voices before completing',async()=>{
 const messages=[],scripts=[],rotations=[];let uploads=0;
 const code=src.slice(src.indexOf('async function recordOpeningIntroductions('),src.indexOf('function waitForVoiceSample('));
 const context=vm.createContext({session:{id:'pair',participants:['Alex','Jordan'],voices_ready:false},recording:true,openingIndex:0,openingPrompt:'',openingContinue:null,worklet:{},sending:false,
   audioContext:{createAnalyser:()=>({getFloatTimeDomainData(){}})},source:{connect(){},disconnect(){}},Float32Array,
   personName:s=>s,voiceIntroduction:s=>`My name is ${s}.`,requestAnimationFrame:()=>1,cancelAnimationFrame(){},
   $:id=>({style:{},toggleAttribute(){},disabled:true,set textContent(value){if(id==='voiceStatus')messages.push(value);if(id==='voiceScript')scripts.push(value);}}),setTimeout:fn=>fn(),checkOpeningCancelled(){},waitForNextVoiceSample:()=>new Promise(resolve=>{context.openingContinue=resolve;}),waitForVoiceSample:async()=>{},
   rotate:async()=>rotations.push(context.openingIndex),uploadPending:async()=>{uploads++;context.session.voices_ready=true;}});
 const completion=vm.runInContext(code+';recordOpeningIntroductions()',context);
 for(let i=0;i<30&&!context.openingContinue;i++)await Promise.resolve();
 assert.equal(typeof context.openingContinue,'function');context.openingContinue();await completion;
 assert.deepEqual(rotations,[1,null]);assert.equal(uploads,1);assert.equal(context.recording,true);
 assert.match(messages[0],/Alex: read your script/);assert.match(messages[2],/Jordan: read your script/);
 assert.match(scripts[0],/My name is Alex/);assert.match(scripts[2],/My name is Jordan/);
 assert.equal(context.session.voices_ready,true);
});
test('pending opening audio saves both references before uploading the original introductions',async()=>{
 let pending=[{id:'intro0',sessionId:'pair',intro_index:0,start_ms:0,end_ms:6000,speaker:'',blob:new Blob(['first'])},
              {id:'intro1',sessionId:'pair',intro_index:1,start_ms:6000,end_ms:12000,speaker:'',blob:new Blob(['second'])}];
 const calls=[],introFlags=[];const session={id:'pair',audio_pipeline:'local_huit',voices_ready:false};
 const code=src.slice(src.indexOf('let uploadRetry='),src.indexOf('async function checkRecovery('));
 const context=vm.createContext({session,sending:false,clearTimeout(){},setTimeout(){},FormData,Blob,encodeURIComponent,automaticAudio:()=>true,
   dbOp:async(store,action,value)=>{if(action==='getAll')return [...pending];pending=pending.filter(p=>p.id!==value);},
   api:async(url,options)=>{calls.push(url);if(url.endsWith('/audio/queue'))introFlags.push(options.body.get('intro_index'));return {...session,voices_ready:url.endsWith('/voices/1')||url.endsWith('/audio/queue')};},
   controls(){},render(){},checkRecovery:async()=>{},$:()=>({textContent:''}),fail:error=>{throw error;}});
 await vm.runInContext(code+';uploadPending()',context);
 assert.deepEqual(calls,['/api/sessions/pair/voices/0','/api/sessions/pair/voices/1','/api/sessions/pair/audio/queue','/api/sessions/pair/audio/queue']);
 assert.equal(pending.length,0);assert.equal(context.session.voices_ready,true);assert.deepEqual(introFlags,['0','1']);
});
test('automatic speaker switching ignores clicks without rotating or changing selection',async()=>{
 const code=src.slice(src.indexOf('async function switchSpeaker('),src.indexOf("$('setupForm').onsubmit"));
 let rotations=0,updates=0;
 const context=vm.createContext({automaticAudio:()=>true,selected:0,busy:false,recording:true,
   rotate:async()=>rotations++,controls:()=>updates++});
 await vm.runInContext(code+';switchSpeaker(1)',context);
 assert.equal(context.selected,0);assert.equal(rotations,0);assert.equal(updates,0);
});
test('literal UI controls referenced by the script exist in the combined page',()=>{
 const html=fs.readFileSync(path.join(__dirname,'../static/index.html'),'utf8');
 const ids=new Set([...html.matchAll(/\bid="([^"]+)"/g)].map(x=>x[1]));
 // The remote UI keeps an unused renderSummary helper after removing its panel.
 const active=src.slice(0,src.indexOf('function renderSummary('))+src.slice(src.indexOf('function renderMetrics('));
 for(const [,id] of active.matchAll(/\$\('([^']+)'\)/g))assert.ok(ids.has(id),`Missing control: ${id}`);
});
test('transcript preview and import use the same reviewed source and unlock the recap',async()=>{
 const nodes=new Map();const $=id=>{if(!nodes.has(id))nodes.set(id,{value:'',hidden:true,disabled:false,textContent:'',addEventListener(){}});return nodes.get(id);};
 const calls=[],stages=[];let refreshed=0;
 const session={id:'pair',utterances:[],audio_segments:[]};
 const code=src.slice(src.indexOf('let transcriptPreview='),src.indexOf("$('recover').onclick"));
 const context=vm.createContext({$,session,recording:false,busy:false,sending:false,guard:fn=>fn,
  dbOp:async()=>[],api:async(url,options)=>{calls.push([url,JSON.parse(options.body)]);return {utterances:[{speaker:'Alex',text:'Friday?'}]};},
  controls(){},setStage:s=>stages.push(s),refresh:async()=>refreshed++});
 vm.runInContext(code,context);
 $('transcriptText').value='Alex: Friday?';
 await $('previewTranscript').onclick();assert.equal(calls.length,1);assert.equal($('importTranscript').disabled,false);
 assert.match($('importPreview').textContent,/Alex: Friday/);
 await $('importForm').onsubmit({preventDefault(){}});
 assert.equal(calls[1][0],'/api/sessions/pair/transcript');assert.deepEqual(calls[1][1],calls[0][1]);
 assert.deepEqual(stages,['ended']);assert.equal(refreshed,1);assert.equal(context.busy,false);
 assert.equal($('transcriptText').value,'');assert.equal($('importTranscript').disabled,true);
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
test('one recap contains agreements, open points and analysis, and waits for final processing',()=>{
 const part=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b));
 const nodes=new Map();const $=id=>{if(!nodes.has(id))nodes.set(id,{hidden:true,innerHTML:'',textContent:'',dataset:{}});return nodes.get(id);};
 const session={participants:['Alex','Jordan'],status:'idle',processed_through:'u2',audio_segments:[],
  utterances:[{id:'u1',end_ms:1000},{id:'u2',end_ms:2000}],
  points:[{id:'p1',speaker:'Alex',description:'Include delivery',status:'unaddressed',evidence_ids:['u1'],response_ids:[]}],
  agreements:[{id:'a1',terms:'$350 per month',status:'current',evidence_ids:['u1','u2'],point_ids:[]}]};
 const code=part('function ledgerView(','const personName=')+part('function issueLinks(','function renderIssues(')+part('const nameRole=','function recapText(');
 const ctx=vm.createContext({session,$,sending:false,esc:x=>x});
 vm.runInContext(code+';renderRecap()',ctx);
 assert.match($('recapBody').innerHTML,/\$350 per month/);
 assert.match($('recapBody').innerHTML,/Include delivery/);
 assert.match($('recapBody').innerHTML,/View analysis/);
 assert.match($('recapFoot').innerHTML,/Copy summary/);
 assert.doesNotMatch($('recapFoot').innerHTML,/data-recap="(?:next|back)"/);
 ctx.sending=true;vm.runInContext('renderRecap()',ctx);
 assert.match($('recapBody').innerHTML,/Finishing up/);
 assert.doesNotMatch($('recapFoot').innerHTML,/Copy summary/);
 ctx.sending=false;session.status='error';vm.runInContext('renderRecap()',ctx);
 assert.match($('recapBody').innerHTML,/summary is incomplete/);
 assert.match($('recapFoot').innerHTML,/data-recap="copy" disabled/);
 session.status='idle';$('recovery').hidden=false;vm.runInContext('renderRecap()',ctx);
 assert.match($('recapFoot').innerHTML,/data-recap="copy" disabled/);
 $('recovery').hidden=true;vm.runInContext('renderRecap()',ctx);
 assert.doesNotMatch($('recapFoot').innerHTML,/data-recap="copy" disabled/);
});
test('upload acknowledgement paints its ledger even when subsequent polling is unchanged',async()=>{
 const response={id:'pair',audio_pipeline:'local_huit',voices_ready:true,points:[{id:'p1',description:'Delivery Friday'}],live_audio:{pending:0,end_ms:2000}};
 let pending=[{id:'part0',sessionId:'pair',start_ms:0,end_ms:2000,speaker:'',blob:new Blob(['audio'])}],visible=[];
 const uploadCode=src.slice(src.indexOf('let uploadRetry='),src.indexOf('async function checkRecovery('));
 const refreshCode=src.slice(src.indexOf('async function refresh('),src.indexOf("window.addEventListener('beforeunload'"));
 const context=vm.createContext({session:{id:'pair',audio_pipeline:'local_huit',voices_ready:true,points:[]},sending:false,clearTimeout(){},setTimeout(){},FormData,Blob,encodeURIComponent,
  automaticAudio:()=>true,controls(){},checkRecovery:async()=>{},$:()=>({open:false,textContent:''}),
  dbOp:async(store,action,id)=>{if(action==='getAll')return [...pending];pending=pending.filter(p=>p.id!==id);},
  api:async()=>JSON.parse(JSON.stringify(response)),render:()=>{visible=Array.from(context.session.points,p=>p.description);},fail:error=>{throw error;}});
 await vm.runInContext(uploadCode+refreshCode+';uploadPending()',context);
 await vm.runInContext('refresh()',context); // same response: refresh legitimately makes no further render
 assert.deepEqual(visible,['Delivery Friday']);assert.equal(pending.length,0);
});
test('pending uploads keep their original pipeline when the viewer changes sessions',async()=>{
 let pending=[0,1].map(i=>({id:`part${i}`,sessionId:'pair',start_ms:i*2000,end_ms:(i+1)*2000,speaker:'',blob:new Blob(['audio'])}));
 const calls=[];
 const code=src.slice(src.indexOf('let uploadRetry='),src.indexOf('async function checkRecovery('));
 const context=vm.createContext({session:{id:'pair',audio_pipeline:'local_huit',voices_ready:true},sending:false,clearTimeout(){},setTimeout(){},FormData,Blob,encodeURIComponent,
  automaticAudio:()=>context.session?.audio_pipeline==='local_huit',controls(){},render(){},checkRecovery:async()=>{},$:()=>({open:false,textContent:''}),
  dbOp:async(store,action,id)=>{if(action==='getAll')return [...pending];pending=pending.filter(p=>p.id!==id);},
  api:async url=>{calls.push(url);context.session={id:'other',audio_pipeline:'manual'};return {id:'pair',audio_pipeline:'local_huit',voices_ready:true};},fail:error=>{throw error;}});
 await vm.runInContext(code+';uploadPending()',context);
 assert.deepEqual(calls,['/api/sessions/pair/audio/queue','/api/sessions/pair/audio/queue']);
 assert.equal(context.session.id,'other');assert.equal(pending.length,0);
});

test('argument analysis excludes voice introductions while transcript retains them',()=>{
 const session={participants:['Alex','Jordan'],utterances:[
  {id:'u1',speaker:'Alex',text:'My name is Alex',start_ms:0,end_ms:6000,is_introduction:true},
  {id:'u2',speaker:'Jordan',text:'My name is Jordan',start_ms:6000,end_ms:12000,is_introduction:true},
  {id:'u3',speaker:'Alex',text:'300 units?',start_ms:12000,end_ms:13000},
  {id:'u4',speaker:'Jordan',text:'Yes',start_ms:13000,end_ms:14000}],points:[],agreements:[],processed_through:'u4'};
 const code=src.slice(src.indexOf('function ledgerView('),src.indexOf('const personName='))+src.slice(src.indexOf('const median='),src.indexOf('function renderAnalysis('));
 const data=vm.runInNewContext(code+';analysisData()',{session,issueLinks:()=>({replies:[],settles:new Map()})});
 assert.equal(session.utterances.length,4);assert.equal(data.n,2);
 assert.deepEqual(Array.from(data.u,u=>u.id),['u3','u4']);assert.deepEqual(Array.from(data.talk),[1000,1000]);
});

test('queue backpressure retains audio and retries automatically in order',async()=>{
 const code=src.slice(src.indexOf('let uploadRetry='),src.indexOf('async function checkRecovery('));
 let pending=[0,1].map(i=>({id:`part${i}`,sessionId:'pair',start_ms:i*2000,end_ms:(i+1)*2000,speaker:'',blob:new Blob(['audio'])}));
 const calls=[],timers=[],statuses=[];let full=true;
 const context=vm.createContext({session:{id:'pair',audio_pipeline:'local_huit',voices_ready:true},sending:false,FormData,Blob,encodeURIComponent,
  automaticAudio:()=>true,clearTimeout(){},setTimeout:(fn,ms)=>{timers.push({fn,ms});return timers.length;},
  controls(){},render(){},checkRecovery:async()=>{},$:()=>({open:false,set textContent(value){statuses.push(value);}}),
  dbOp:async(store,action,id)=>{if(action==='getAll')return [...pending];pending=pending.filter(p=>p.id!==id);},
  api:async(url,options)=>{calls.push(options.body.get('segment_id'));if(full){const e=Error('queue is full');e.status=429;throw e;}return context.session;},
  fail:e=>{throw e;}});
 await vm.runInContext(code+';uploadPending()',context);
 assert.equal(pending.length,2);assert.deepEqual(calls,['part0']);assert.equal(timers[0].ms,1000);
 assert.ok(statuses.some(s=>s.includes('retry automatically')));
 full=false;timers[0].fn();
 for(let i=0;i<30&&context.sending;i++)await Promise.resolve();
 assert.equal(pending.length,0);assert.deepEqual(calls,['part0','part0','part1']);
});
test('busy recognition uses fewer larger chunks and restores live cadence when caught up',()=>{
 const code=src.slice(src.indexOf('const MIN_SEGMENT_S='),src.indexOf('const cutSegment='));
 const context=vm.createContext({session:{live_audio:{pending:0}},automaticAudio:()=>true,uploadRetry:null});
 vm.runInContext(code,context);
 const limits=()=>Array.from(vm.runInContext('segmentLimits()',context));
 assert.deepEqual(limits(),[3,8]);context.session.live_audio.pending=4;assert.deepEqual(limits(),[8,15]);
 context.session.live_audio.pending=0;context.uploadRetry=1;assert.deepEqual(limits(),[8,15]);
 context.uploadRetry=null;assert.deepEqual(limits(),[3,8]);
});

test('speaker test finishes on request after enough recorded audio, not a six-second deadline',async()=>{
 let tick,cleared=false,done=false;const nodes=new Map();const $=id=>{if(!nodes.has(id))nodes.set(id,{disabled:true,textContent:''});return nodes.get(id);};
 const context=vm.createContext({$,recording:true,group:{samples:0,rate:100},openingContinue:null,openingAbort:null,openingCancel:null,controls(){},setInterval:fn=>{tick=fn;return 1;},clearInterval:()=>{cleared=true;}});
 const code=src.slice(src.indexOf('function waitForVoiceSample('));
 const completion=vm.runInContext(code+';waitForVoiceSample()',context).then(()=>{done=true;});
 assert.equal(context.openingContinue,null);context.group.samples=499;tick();assert.equal(context.openingContinue,null);
 context.group.samples=500;tick();assert.equal(typeof context.openingContinue,'function');assert.equal($('testAudio').disabled,false);
 await Promise.resolve();assert.equal(done,false);context.openingContinue();await completion;
 assert.equal(done,true);assert.equal(cleared,true);
});
test('speaker sample has a safe maximum if the person never clicks finish',async()=>{
 let tick;const context=vm.createContext({$:()=>({}),recording:true,group:{samples:0,rate:100},openingContinue:null,openingAbort:null,openingCancel:null,controls(){},setInterval:fn=>{tick=fn;return 1;},clearInterval(){}});
 const completion=vm.runInContext(src.slice(src.indexOf('function waitForVoiceSample('))+';waitForVoiceSample()',context);
 context.group.samples=900;tick();await completion;assert.equal(context.openingContinue,null);
});
test('closing IndexedDB connection reopens and retries the same idempotent write',async()=>{
 let opens=0,puts=0;const indexedDB={open(){const req={};const bad=++opens===1;
  req.result={close(){},transaction(){if(bad){const e=Error('connection is closing');e.name='InvalidStateError';throw e;}
   const tx={objectStore:()=>({put:item=>{puts++;assert.equal(item.id,'chunk1');queueMicrotask(()=>tx.oncomplete());return {result:item.id};}})};return tx;}};
  queueMicrotask(()=>req.onsuccess());return req;}};
 const code=src.slice(src.indexOf('let audioDb='),src.indexOf('const unsavedChunks='));
 const dbOp=vm.runInNewContext(code+';dbOp',{indexedDB,Promise});
 assert.equal(await dbOp('chunks','put',{id:'chunk1'}),'chunk1');assert.equal(opens,2);assert.equal(puts,1);
});
test('failed local save retains chunks and does not poison all following writes',async()=>{
 let failed=false;const saved=[],errors=[];
 const context=vm.createContext({writeChain:Promise.resolve(),dbOp:async(store,action,item)=>{if(!failed){failed=true;throw Error('temporary storage error');}saved.push(item.id);},fail:e=>errors.push(e.message)});
 const code=src.slice(src.indexOf('const unsavedChunks='),src.indexOf('async function api('));
 vm.runInContext(code+";saveAudioChunk({id:'first'})",context);
 await context.writeChain.catch(()=>{});
 vm.runInContext("saveAudioChunk({id:'second'})",context);await context.writeChain;
 assert.deepEqual(saved,['first','second']);assert.equal(errors.length,1);
 assert.equal(vm.runInContext('unsavedChunks.size',context),0);
});

test('an uncertain agreement does not remove proposals from the open list',()=>{
 const code=src.slice(src.indexOf('function issueLinks('),src.indexOf('function renderIssues('));
 const session={participants:['A','B'],utterances:[{id:'u1'},{id:'u2'}]};
 const issueLinks=vm.runInNewContext(code+';issueLinks',{session});
 const p={id:'p1',speaker:'A',evidence_ids:['u1'],response_ids:[],contests:[]};
 const {settles}=issueLinks([p],[{id:'a1',evidence_ids:['u1','u2'],point_ids:['p1'],needs_review:true}]);
 assert.equal(settles.get('a1').length,0);
});

test('proposal outcome labels distinguish rejection from acceptance',()=>{
 const code=src.slice(src.indexOf('function issueHTML('),src.indexOf('// One hairline per turn'));
 const issueHTML=vm.runInNewContext(code+';issueHTML',{ISSUE:{addressed:'Answered'},reviewHTML:()=>'',rowMenu:()=>'',esc:x=>x});
 for(const [outcome,label] of [['rejected','Rejected'],['accepted','Accepted'],['superseded','Replaced by agreement']]){
   const html=issueHTML({id:'p1',description:'Wednesday only',outcome},1,'addressed');
   assert.ok(html.includes(label));
 }
});

test('final review waits for queued and browser audio and runs once after both drain',async()=>{
 const code=src.slice(src.indexOf('// End recording requests'),src.indexOf("$('reviewConversation').onclick"));
 let pending=[{sessionId:'pair'}],calls=0,renders=0;
 const ctx=vm.createContext({session:{id:'pair',status:'idle',live_audio:{pending:1},utterances:[{id:'u1'}]},
   recording:false,busy:false,sending:false,unsavedChunks:new Map(),stage:()=>'ended',dbOp:async store=>store==='pending'?pending:[],
   api:async()=>{calls++;return {id:'pair',status:'idle'};},render:()=>renders++,$:()=>({open:false}),fail:e=>{throw e;}});
 vm.runInContext(code+";reviewRequestedFor='pair';",ctx);
 await vm.runInContext('finishReview()',ctx);assert.equal(calls,0);
 ctx.session.live_audio.pending=0;
 await vm.runInContext('finishReview()',ctx);assert.equal(calls,0);
 pending=[];
 await Promise.all([vm.runInContext('finishReview()',ctx),vm.runInContext('finishReview()',ctx)]);
 assert.equal(calls,1);assert.equal(renders,1);
 await vm.runInContext('finishReview()',ctx);assert.equal(calls,1);
});

test('content fallback labels are visibly estimates and retain speaker correction',()=>{
 const code=src.slice(src.indexOf('function utteranceHTML('),src.indexOf('function findRecord('));
 const utteranceHTML=vm.runInNewContext(code+';utteranceHTML',{session:{id:'pair',participants:['A','B']},esc:x=>x,shortName:x=>x,time:()=>''});
 const html=utteranceHTML({id:'u2',speaker:'B',text:'Monday instead.',speaker_source:'content_fallback'});
 assert.match(html,/>inferred</);assert.match(html,/voice matching was uncertain/);assert.match(html,/Edit text or speaker/);
 assert.doesNotMatch(utteranceHTML({id:'u1',speaker:'A',text:'Friday?',speaker_source:'automatic'}),/>inferred</);
});

test('final review waits for in-memory audio retained after a failed IndexedDB write',async()=>{
 const code=src.slice(src.indexOf('// End recording requests'),src.indexOf("$('reviewConversation').onclick"));
 let calls=0;const retained=new Map([['chunk',{sessionId:'pair'}]]);
 const ctx=vm.createContext({session:{id:'pair',status:'idle'},recording:false,busy:false,sending:false,
   unsavedChunks:retained,stage:()=>'ended',dbOp:async()=>[],api:async()=>{calls++;return {id:'pair',status:'idle'};},
   render(){},$:()=>({open:false}),fail:e=>{throw e;}});
 vm.runInContext(code+";reviewRequestedFor='pair';",ctx);
 await vm.runInContext('finishReview()',ctx);assert.equal(calls,0);
 retained.clear();await vm.runInContext('finishReview()',ctx);assert.equal(calls,1);
});

test('complete download refuses browser-only audio and unfinished transcription, while backup stays available',async()=>{
 const code=src.slice(src.indexOf('async function downloadSession('),src.indexOf("$('retry').onclick"));
 let pending=[{sessionId:'pair'}],report={ready:false,message:'25 audio segments await transcription'},recoveries=0;
 const context=vm.createContext({session:{id:'pair'},recording:false,busy:false,sending:false,
  writeChain:Promise.resolve(),persistUnsavedChunks:async()=>{},unsavedChunks:new Map(),
  dbOp:async store=>store==='pending'?pending:[],checkRecovery:async()=>recoveries++,
  api:async()=>report,window:{location:{href:''}}});
 const download=vm.runInContext(code+';downloadSession',context);
 await assert.rejects(download(),/saved only in this browser/);assert.equal(recoveries,1);
 assert.equal(context.window.location.href,'');pending=[];
 await assert.rejects(download(),/25 audio segments await transcription/);
 assert.equal(context.window.location.href,'');
 await download(true);assert.equal(context.window.location.href,'/api/sessions/pair/export');
 context.window.location.href='';report={ready:true};await download();
 assert.equal(context.window.location.href,'/api/sessions/pair/export');
 context.recording=true;await assert.rejects(download(),/Finish recording/);
});

test('a session change during export verification cannot download the wrong recording',async()=>{
 const code=src.slice(src.indexOf('async function downloadSession('),src.indexOf("$('retry').onclick"));
 const context=vm.createContext({session:{id:'pair'},recording:false,busy:false,sending:false,
  writeChain:Promise.resolve(),persistUnsavedChunks:async()=>{},unsavedChunks:new Map(),
  dbOp:async()=>[],checkRecovery:async()=>{},api:async()=>{context.session={id:'other'};return {ready:true};},window:{location:{href:''}}});
 const download=vm.runInContext(code+';downloadSession',context);
 await assert.rejects(download(),/session changed/);assert.equal(context.window.location.href,'');
});

test('sixty minutes of captured PCM retain every sample and the final 81ms flush',()=>{
 let Recorder,total=0,acks=0;const rate=48000,frames=rate*60*60+Math.round(rate*.081);
 class Base{constructor(){this.port={postMessage:m=>{
  if(m.type==='flushed'){acks++;return;}
  if(m.type!=='pcm')return;
  for(const sample of m.pcm){assert.equal(sample,(Math.floor(total/128)%7)/8);total++;}
 }};}}
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../static/recorder-worklet.js'),'utf8'),{AudioWorkletProcessor:Base,sampleRate:rate,Float32Array,registerProcessor:(name,cls)=>Recorder=cls});
 const recorder=new Recorder();
 for(let at=0;at<frames;at+=128){
  recorder.process([[new Float32Array(Math.min(128,frames-at)).fill((Math.floor(at/128)%7)/8)]]);
  if(at===rate*60*30)recorder.port.onmessage({data:{type:'flush',token:1}});
 }
 recorder.port.onmessage({data:{type:'flush',token:2}});
 assert.equal(total,frames);assert.equal(acks,2);assert.equal(recorder.length,0);
});

test('a full server disk retains browser audio and automatically retries the same segment',async()=>{
 let pending=[{id:'part0',sessionId:'pair',start_ms:0,end_ms:8000,speaker:'A',blob:new Blob(['actual audio'])}],attempts=0;
 const timers=[],messages=[],session={id:'pair',audio_pipeline:'manual',voices_ready:true};
 const code=src.slice(src.indexOf('let uploadRetry='),src.indexOf('async function checkRecovery('));
 const context=vm.createContext({session,sending:false,clearTimeout(){},setTimeout:(fn,ms)=>{timers.push({fn,ms});return 1;},FormData,Blob,encodeURIComponent,automaticAudio:()=>false,
  dbOp:async(store,action,id)=>{if(action==='getAll')return [...pending];pending=pending.filter(p=>p.id!==id);},
  api:async(url,options)=>{assert.equal(options.body.get('segment_id'),'part0');if(attempts++===0){const e=Error('Server storage is full');e.status=507;throw e;}return session;},
  controls(){},render(){},checkRecovery:async()=>{},$:()=>({set textContent(v){messages.push(v);}}),fail:()=>{}});
 await vm.runInContext(code+';uploadPending()',context);assert.equal(pending.length,1);assert.equal(timers.length,1);
 assert.ok(messages.some(m=>m.includes('storage is full')));assert.equal(timers[0].ms,1000);
 await vm.runInContext('uploadPending()',context);assert.equal(pending.length,0);assert.equal(attempts,2);
});

test('redo is the entrance recovery action and manual is kept in Tools',()=>{
 const html=fs.readFileSync(path.join(__dirname,'../static/index.html'),'utf8');
 const entrance=html.slice(html.indexOf('<section id="entrance"'),html.indexOf('<!-- Live view:'));
 assert.match(entrance,/id="redoVoiceSetup"/);assert.doesNotMatch(entrance,/Use manual speakers/);
 assert.match(html,/id="manualVoiceFallbackTools"/);
});

test('a voice test can be cancelled before five seconds without leaving a pending finish action',async()=>{
 let cleared=false;
 const ctx=vm.createContext({openingAbort:new AbortController(),openingCancel:null,openingContinue:null,
  recording:true,group:{samples:10,rate:100},$:()=>({}),setInterval:()=>1,clearInterval:()=>{cleared=true;},
  controls(){},cancelledVoiceSetup:()=>Object.assign(Error('restart'),{code:'VOICE_SETUP_CANCELLED'})});
 const task=vm.runInContext(src.slice(src.indexOf('function waitForVoiceSample('))+';waitForVoiceSample()',ctx);
 ctx.openingCancel();await assert.rejects(task,e=>e.code==='VOICE_SETUP_CANCELLED');
 assert.equal(cleared,true);assert.equal(ctx.openingCancel,null);assert.equal(ctx.openingContinue,null);
});

test('redo can cancel the wait before person two starts',async()=>{
 const ctx=vm.createContext({openingAbort:new AbortController(),openingCancel:null,openingContinue:null,
  controls(){},cancelledVoiceSetup:()=>Object.assign(Error('restart'),{code:'VOICE_SETUP_CANCELLED'})});
 const task=vm.runInContext(src.slice(src.indexOf('function waitForNextVoiceSample('))+';waitForNextVoiceSample()',ctx);
 ctx.openingCancel();await assert.rejects(task,e=>e.code==='VOICE_SETUP_CANCELLED');
 assert.equal(ctx.openingCancel,null);assert.equal(ctx.openingContinue,null);
});

test('cancelled voice capture flushes the last samples before stopping the microphone',async()=>{
 const actions=[],stages=[];let ctx;
 class AudioContextFake{
  state='running';sampleRate=16000;audioWorklet={addModule:async()=>{}};
  async resume(){}createMediaStreamSource(){return {connect(){},disconnect:()=>actions.push('disconnect')};}
  createGain(){return {gain:{value:0},connect(){}};}async close(){actions.push('close');this.state='closed';}
 }
 class WorkletFake{port={};connect(){}disconnect(){actions.push('worklet-stop');}}
 ctx=vm.createContext({AbortController,AudioContext:AudioContextFake,AudioWorkletNode:WorkletFake,
  session:{id:'old',audio_pipeline:'local_huit',voices_ready:false,audio_segments:[]},pipelineConfig:{},
  openingAbort:null,openingCancel:null,openingFinished:null,openingContinue:null,openingPrompt:'',openingAction:'',openingIndex:null,
  recording:false,busy:false,stream:null,audioContext:null,worklet:null,group:null,interval:null,source:null,silentGain:null,
  navigator:{mediaDevices:{getUserMedia:async()=>({getTracks:()=>[{stop:()=>actions.push('mic-stop')}]})}},
  automaticAudio:()=>true,$:()=>({value:''}),controls(){},devices:async()=>{},dbOp:async()=>[],lastEnd:()=>0,
  newGroup:at=>{ctx.group={samples:4000,rate:16000,start_ms:at};},setStage:s=>stages.push(s),setInterval:()=>1,clearInterval(){},
  recordOpeningIntroductions:()=>new Promise((resolve,reject)=>{ctx.openingAbort.signal.addEventListener('abort',()=>reject(Object.assign(Error('restart'),{code:'VOICE_SETUP_CANCELLED'})),{once:true});ctx.openingCancel=()=>ctx.openingAbort.abort();}),
  rotate:async()=>{assert.equal(ctx.group.samples,4000);actions.push('flush');},checkOpeningCancelled(){}});
 const code=src.slice(src.indexOf('async function start(){'),src.indexOf('function cancelledVoiceSetup('));
 const task=vm.runInContext(code+';start()',ctx);
 for(let i=0;i<30&&!ctx.openingCancel;i++)await Promise.resolve();
 assert.equal(typeof ctx.openingCancel,'function');ctx.openingCancel();await task;
 assert.ok(actions.indexOf('flush')<actions.indexOf('mic-stop'));assert.ok(actions.indexOf('flush')<actions.indexOf('close'));
 assert.equal(ctx.recording,false);assert.equal(ctx.busy,false);assert.equal(ctx.group,null);assert.equal(ctx.worklet,null);
 assert.deepEqual(stages,['entrance']);
});

for(const pipeline of ['local_huit','manual'])test(`restart preserves old audio and creates a fresh ${pipeline} session`,async()=>{
 const steps=[],nodes=new Map(),$=id=>{if(!nodes.has(id))nodes.set(id,{});return nodes.get(id);};
 const ctx=vm.createContext({$,document:{querySelector:()=>({open:true})},guard:f=>f,session:{id:'old',participants:['A','B'],context:'scenario',utterances:[{id:'u1'}]},
  recording:false,busy:false,sending:false,openingCancel:null,writeChain:Promise.resolve(),controls(){},
  persistUnsavedChunks:async()=>steps.push('persist-old-audio'),
  api:async(url,options)=>{assert.equal(url,'/api/sessions');assert.deepEqual(JSON.parse(options.body),{participants:['A','B'],context:'scenario',audio_pipeline:pipeline});steps.push('create');return {id:'new'};},
  load:async id=>{assert.equal(id,'new');steps.push('load');ctx.session={id};},setStage:s=>steps.push(s),clearError(){},render(){}});
 const code=src.slice(src.indexOf('async function restartAudioSetup('),src.indexOf('// A segment ends'));
 await vm.runInContext(code+`;restartAudioSetup('${pipeline}')`,ctx);
 assert.deepEqual(steps,['persist-old-audio','create','load','entrance']);assert.equal(ctx.busy,false);
});

test('restart waits for cancelled recording cleanup and refuses a failed flush',async()=>{
 let creates=0,cancelled=0;
 const ctx=vm.createContext({$:()=>({}),guard:f=>f,session:{id:'old',participants:['A','B']},
  openingCancel:()=>cancelled++,openingFinished:Promise.resolve(),recording:false,busy:false,sending:false,
  writeChain:Promise.resolve(),persistUnsavedChunks:async()=>{},controls(){},
  api:async()=>{creates++;return {id:'new'};},load:async()=>{},setStage(){},clearError(){},render(){}});
 const code=src.slice(src.indexOf('async function restartAudioSetup('),src.indexOf('// A segment ends'));
 const restart=vm.runInContext(code+';restartAudioSetup',ctx);
 ctx.openingFinished=Promise.reject(Error('flush failed'));ctx.openingFinished.catch(()=>{});
 await assert.rejects(restart('local_huit'),/flush failed/);assert.equal(cancelled,1);assert.equal(creates,0);
});

test('ordinary recording must be paused before changing speaker setup',async()=>{
 let creates=0;
 const ctx=vm.createContext({$:()=>({}),guard:f=>f,session:{id:'old',participants:['A','B']},openingCancel:null,
  recording:true,busy:false,sending:false,api:async()=>{creates++;}});
 const code=src.slice(src.indexOf('async function restartAudioSetup('),src.indexOf('// A segment ends'));
 await assert.rejects(vm.runInContext(code+";restartAudioSetup('manual')",ctx),/Pause recording/);
 assert.equal(creates,0);assert.equal(ctx.session.id,'old');
});

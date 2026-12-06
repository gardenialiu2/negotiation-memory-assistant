'use strict';
const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const time = ms => { const sec=Math.floor((ms||0)/1000);return `${Math.floor(sec/60)}:${String(sec%60).padStart(2,'0')}`; };
const uid = () => crypto.randomUUID();
let pipelineConfig={};
let openingIndex=null, openingPrompt='', openingContinue=null, openingAction='';
let openingAbort=null, openingCancel=null, openingFinished=null;
let session=null, selected=0, recording=false, busy=false, stream, audioContext, worklet, source, silentGain, interval;
let group=null, chunkIndex=0, writeChain=Promise.resolve(), flushToken=0, flushWaiters=new Map(), sending=false, correctionTarget, evidenceIds=[];
let audioDb=null, audioDbOpening=null;
function getAudioDb(){
  if(audioDb)return Promise.resolve(audioDb);
  if(audioDbOpening)return audioDbOpening;
  audioDbOpening=new Promise((resolve,reject)=>{
    const request=indexedDB.open('common-ground-audio',1);
    request.onupgradeneeded=()=>{for(const name of ['chunks','pending'])if(!request.result.objectStoreNames.contains(name))request.result.createObjectStore(name,{keyPath:'id'});};
    request.onsuccess=()=>{
      const db=request.result;audioDb=db;audioDbOpening=null;
      const invalidate=()=>{if(audioDb===db)audioDb=null;};
      db.onclose=invalidate;db.onversionchange=()=>{db.close();invalidate();};resolve(db);
    };
    request.onerror=()=>{audioDbOpening=null;reject(request.error);};
  });
  return audioDbOpening;
}
async function dbOp(store,action,value){
  for(let attempt=0;;attempt++){
    const db=await getAudioDb();
    try{return await new Promise((resolve,reject)=>{
      const tx=db.transaction(store,action==='getAll'?'readonly':'readwrite');
      const req=tx.objectStore(store)[action](...(value===undefined?[]:[value]));
      tx.oncomplete=()=>resolve(req.result);
      tx.onerror=tx.onabort=()=>reject(tx.error||req.error||Object.assign(Error('Audio storage transaction aborted'),{name:'AbortError'}));
    });}catch(error){
      if(attempt>=2||!['InvalidStateError','AbortError'].includes(error.name))throw error;
      if(audioDb===db)audioDb=null;
      db.close();
    }
  }
}
const unsavedChunks=new Map();
async function persistUnsavedChunks(){
  for(const [id,item] of unsavedChunks){await dbOp('chunks','put',item);unsavedChunks.delete(id);}
}
function saveAudioChunk(item){
  unsavedChunks.set(item.id,item);
  writeChain=writeChain.catch(()=>{}).then(persistUnsavedChunks);
  writeChain.catch(e=>{fail(Error(`Audio is waiting to save locally: ${e.message}. Keep this tab open and use Recover and upload.`));});
}
async function api(path,options={}){const res=await fetch(path,{...options,headers:options.body instanceof FormData?{}:{'Content-Type':'application/json',...options.headers}});if(!res.ok){let message=await res.text();try{const v=JSON.parse(message);message=typeof v.detail==='string'?v.detail:JSON.stringify(v.detail||v);}catch{}const error=Error(message||`Request failed (${res.status})`);error.status=res.status;throw error;}return res.status===204?null:res.json();}
function fail(error){const box=session?$('error'):$('globalError');box.textContent=error.message||String(error);box.hidden=false;console.error(error);}
function clearError(){$('error').hidden=true;$('globalError').hidden=true;}
const guard = fn => async(...args)=>{try{await fn(...args);}catch(e){fail(e);}};
function speakerName(){return session.participants[selected];}
function automaticAudio(){return session && session.audio_pipeline && session.audio_pipeline!=='manual';}
function voiceIntroduction(participant){const [name,role]=nameRole(participant);return `My name is ${name}${role?`, and my role is ${role}`:''}. I am ready to discuss the options and hear your ideas.`;}
function configureVoiceControls(){
  const auto=automaticAudio(),needsVoices=auto&&!session.voices_ready,problem=pipelineConfig[session.audio_pipeline]?.problem;
  $('automaticVoices').hidden=!needsVoices&&!openingPrompt;
  $('speakerMode').textContent=auto?'Automatic speakers':'Manual speakers';
  document.querySelector('.entrance-hint').textContent=auto?'Test both speakers first. Your conversation opens automatically after the voice check.':'Tap a name when that person starts speaking, or press 1 or 2.';
  $('voiceSetupHeading').textContent=problem?'Speaker recognition needs setup':openingPrompt?'Testing speakers':'Test each speaker';
  $('voiceStatus').textContent=problem||openingPrompt||`First: ${personName(session.participants[0])}. Read this line aloud when the test starts.`;
  $('voiceScript').textContent=needsVoices?`“${voiceIntroduction(session.participants[openingIndex??0])}”`:'';
  $('entrance').toggleAttribute('data-voice-test',needsVoices||!!openingPrompt);
  $('testAudio').textContent=openingAction||(needsVoices?`Test person ${(openingIndex??0)+1} audio`:'Test your audio');
  $('testAudio').disabled=(!openingContinue&&(busy||recording))||!!(auto&&problem);
  $('entranceMic').disabled=busy||recording;
  $('entranceRecord').hidden=needsVoices||!!openingPrompt;
  if(auto)$('record').disabled=busy||!!problem;
  $('entranceRecord').disabled=busy||(auto&&!!problem);
  for(const id of ['redoVoiceSetup','redoVoiceSetupTools','manualVoiceFallbackTools']){
    $(id).hidden=!auto;$(id).disabled=(busy||recording||sending)&&!openingCancel;
  }
  $('voiceRecoveryHelp').hidden=!auto;
  $('speakerRecoveryTools').hidden=!auto;
}

function lastEnd(){return Math.max(0,...(session?.utterances||[]).map(u=>u.end_ms||0));}
function setSpeakerButtons(){for(let i=0;i<2;i++){const b=$(`speaker${i}`);b.title=automaticAudio()?'Speakers detected automatically':`Tap when ${personName(session.participants[i])} starts speaking (or press ${i+1})`;b.classList.toggle('selected',!automaticAudio()&&selected===i);b.setAttribute('aria-pressed',String(!automaticAudio()&&selected===i));b.disabled=busy||automaticAudio();}}
// Where a session is: 'entrance' before recording starts, 'live' during the negotiation, 'ended' after End recording.
// Kept in this browser; a session reopened without one counts as ended if it has turns, so its map and analysis show.
const stageKey=id=>`common-ground-stage:${id}`;
function stage(){if(!session||openingPrompt)return 'entrance';let s;try{s=localStorage.getItem(stageKey(session.id));}catch{}const turns=(session.utterances||[]).length;if(!s)return turns?'ended':'entrance';return s==='entrance'&&turns&&(!automaticAudio()||session.voices_ready)?'live':s;}
function setStage(s){try{localStorage.setItem(stageKey(session.id),s);}catch{}}
function controls(){setSpeakerButtons();const st=stage();if(automaticAudio())delete document.body.dataset.speaker;else document.body.dataset.speaker=selected;document.body.dataset.stage=st;document.body.toggleAttribute('data-recording',recording);if(st!=='ended'&&view!=='ledger')setView('ledger');$('record').hidden=recording;$('record').textContent=st==='live'?'Resume recording':'Start recording';$('pause').hidden=!recording;$('end').hidden=!(recording||st==='live');$('microphone').disabled=recording;$('record').disabled=busy;$('pause').disabled=busy;$('end').disabled=busy;$('captureStatus').textContent=recording?'Recording':{live:'Paused',ended:'Session ended'}[st]||'Not recording yet';$('recordDot').classList.toggle('recording',recording);configureVoiceControls();}
async function load(id){if(recording)await stop();stopTest();$('entrance').classList.remove('tested');session=await api(`/api/sessions/${encodeURIComponent(id)}`);$('entryNotice').hidden=true;localStorage.setItem('common-ground-session',session.id);try{history.replaceState(null,'',`/?session=${encodeURIComponent(session.id)}`);}catch{}$('setup').hidden=true;$('workspace').hidden=false;selected=0;$('textSpeaker').innerHTML=session.participants.map(name=>`<option>${esc(name)}</option>`).join('');resetTranscriptPreview();render();await checkRecovery();}
function render(){if(!session)return;$('sessionTitle').textContent=session.participants.join(' & ');controls();const order=new Map((session.utterances||[]).map((u,i)=>[u.id,i])),raisedAt=p=>Math.min(...(p.evidence_ids||[]).map(id=>order.get(id)??Infinity)),settledAt=a=>Math.max(-1,...(a.evidence_ids||[]).map(id=>order.get(id)??-1));const ledger=ledgerView(),points=ledger.points.slice().sort((a,b)=>raisedAt(a)-raisedAt(b));const agreements=ledger.agreements.slice().sort((a,b)=>settledAt(b)-settledAt(a));renderIssues(points,agreements);$('agreementCount').textContent=agreements.length;$('agreementCount').dataset.n=agreements.length;$('agreements').innerHTML=agreements.map(agreementHTML).join('')||'<div class="empty">Terms you both explicitly accept appear here.</div>';renderTranscript();renderAnalysis();if($('recap').open)renderRecap();const st=session.status||'idle';document.querySelector('.pulse').dataset.state=session.last_error?'error':st;$('analysisStatus').textContent=`${st==='idle'?'Up to date':st[0].toUpperCase()+st.slice(1)}${session.processed_through?`, analyzed through turn ${String(session.processed_through).replace(/^u/,'')}`:', no analysis yet'}`;$('retry').hidden=!session.last_error;if(session.last_error){$('error').textContent=session.last_error;$('error').hidden=false;}else{$('error').textContent='';$('error').hidden=true;}}
// Human controls affect every view without changing the model's evidence ledger.
function ledgerView(){
  const controls=session.entry_controls||{},points=[],agreements=[];
  const originalPoints=session.points||[],originalAgreements=session.agreements||[];
  const removedAgreements=originalAgreements.filter(a=>{const c=controls[`agreement:${a.id}`]||{};return c.deleted||['left','right'].includes(c.placement);});
  const rawLinks=issueLinks(originalPoints,originalAgreements).settles;
  const stillSettled=new Set(originalAgreements.filter(a=>a.status!=='withdrawn'&&!removedAgreements.includes(a)).flatMap(a=>rawLinks.get(a.id)||[]));
  const reopen=new Set(removedAgreements.flatMap(a=>rawLinks.get(a.id)||[]).filter(id=>!stillSettled.has(id)));
  for(const [type,records] of [['point',originalPoints],['agreement',originalAgreements]])for(const original of records){
    const c=controls[`${type}:${original.id}`]||{};
    if(c.deleted)continue;
    const natural=type==='agreement'?'agreed':original.speaker===session.participants[1]?'right':'left';
    const placement=c.placement||natural;
    if(type==='agreement'&&original.status==='withdrawn'&&!c.placement)continue;
    const r={...original,source_type:type,completed:c.completed===true,manual_override:Object.keys(c).length>0};
    if(placement==='agreed'){
      agreements.push({...r,terms:original.terms||original.description,status:'current',point_ids:type==='agreement'?original.point_ids:[]});
    }else{
      const converted=type==='agreement',moved=!!c.placement;
      const reopened=type==='point'&&reopen.has(r.id)&&r.status==='addressed'&&r.outcome!=='rejected';
      points.push({...r,description:original.description||original.terms,speaker:session.participants[placement==='right'?1:0],
        status:c.completed?'addressed':converted||moved||reopened?'unaddressed':r.status,
        outcome:converted||moved||reopened||c.completed?null:r.outcome,
        response_ids:converted||moved?[]:(r.response_ids||[]),contests:converted||moved?[]:r.contests});
    }
  }
  const ids=new Set(points.map(p=>p.id));
  for(const p of points)if(Array.isArray(p.contests))p.contests=p.contests.filter(id=>ids.has(id)&&points.find(q=>q.id===id).speaker!==p.speaker);
  for(const a of agreements)if(Array.isArray(a.point_ids))a.point_ids=a.point_ids.filter(id=>ids.has(id)&&!controls[`point:${id}`]?.placement);
  return {points,agreements};
}
const personName=s=>String(s).replace(/\s*\(.*\)\s*$/,'')||String(s);
const ISSUE={partially_addressed:'Partly answered',addressed:'Answered',contested:'Contested',agreed:'Agreed'};

// One column per person, newest issue first, numbered down the column as shown. Issues that contest each other
// share a row, placed by the newer one; agreed issues are struck through at the bottom.
// Links come from the model (contests on points, point_ids on agreements) when it gives them. Until then they are
// read from the turns the model cites: when a point's reply turn is the turn where the other person raised a point,
// the two are linked; an agreement settles the one point raised in its proposal turn, plus that point's direct
// replies. Deliberately strict: when it is unclear, a point stays open rather than being struck through wrongly.
function issueLinks(points,agreements){
  const P=session.participants,side=p=>p.speaker===P[1]?1:0,order=new Map((session.utterances||[]).map((u,i)=>[u.id,i])),at=id=>order.get(id)??Infinity;
  const replies=[];
  if(points.some(p=>Array.isArray(p.contests)))for(const p of points)for(const id of p.contests||[])replies.push([p.id,id]);
  else for(const a of points)for(const b of points)if(side(a)!==side(b)&&(a.response_ids||[]).some(id=>(b.evidence_ids||[]).includes(id)))replies.push([a.id,b.id]);
  const settles=new Map(agreements.map(a=>{
    if(a.needs_review)return [a.id,[]];
    if(Array.isArray(a.point_ids))return [a.id,a.point_ids];
    const ev=a.evidence_ids||[];if(!ev.length)return [a.id,[]];
    const first=ev.reduce((m,id)=>at(id)<at(m)?id:m),base=points.filter(p=>(p.evidence_ids||[]).includes(first));
    if(base.length!==1)return [a.id,[]];
    const ids=new Set([base[0].id]);for(const [x,y] of replies){if(x===base[0].id)ids.add(y);if(y===base[0].id)ids.add(x);}
    return [a.id,[...ids]];
  }));
  return {replies,settles};
}
function renderIssues(points,agreements){
  const P=session.participants,side=p=>p.speaker===P[1]?1:0;
  const {replies,settles}=issueLinks(points,agreements);
  const agreed=new Set([...settles.values()].flat()),open=p=>!agreed.has(p.id)&&p.status!=='addressed',byId=new Map(points.map(p=>[p.id,p]));
  const group=new Map(),join=(a,b)=>{const g=new Set([...(group.get(a)||[a]),...(group.get(b)||[b])]);for(const x of g)group.set(x,g);};
  for(const [a,b] of replies){const p=byId.get(a),q=byId.get(b);if(p&&q&&side(p)!==side(q)&&open(p)&&open(q))join(a,b);}
  const rows=[],settled=[[],[]],shown=new Set();let seg=[[],[]];
  const flush=()=>{if(seg[0].length||seg[1].length)rows.push({cols:seg});seg=[[],[]];};
  for(const p of points.slice().reverse()){
    if(agreed.has(p.id)){settled[side(p)].push(p);continue;}
    const g=group.get(p.id);
    if(!g){seg[side(p)].push(p);continue;}
    if(shown.has(g))continue;shown.add(g);flush();
    const members=points.filter(x=>g.has(x.id)).reverse();rows.push({pair:true,cols:[members.filter(x=>!side(x)),members.filter(x=>side(x))]});
  }
  flush();if(settled[0].length||settled[1].length)rows.push({settled:true,cols:settled});
  const state=p=>agreed.has(p.id)?'agreed':group.has(p.id)?'contested':p.status;
  const count=[0,0],cell=(items,i)=>`<div class="stack">${items.map(p=>issueHTML(p,++count[i],state(p))).join('')}</div>`;
  $('issues').innerHTML=rows.map(r=>`<div class="row${r.pair?' contested':''}${r.settled?' settled':''}">${cell(r.cols[0],0)}${r.pair?'<span class="tie" aria-hidden="true"></span>':''}${cell(r.cols[1],1)}</div>`).join('')||'<div class="empty">Points appear under each name as they’re raised.</div>';
  [0,1].forEach(i=>{const id='AB'[i],[,name,role]=String(P[i]).match(/^(.*?)\s*(?:\((.*)\))?\s*$/);
    $(`name${id}`).textContent=name;$(`role${id}`).textContent=role||'';$(`count${id}`).textContent=points.filter(p=>side(p)===i&&open(p)).length;});
}
function issueHTML(p,n,state){const label=p.completed?'Completed':({accepted:'Accepted',rejected:'Rejected',superseded:'Replaced by agreement'})[p.outcome]||ISSUE[state],flags=reviewHTML(p);return `<article class="issue is-${esc(state)}"><span class="num">${n}</span><div class="issue-body"><button class="point-text" data-evidence="${p.source_type||'point'}:${esc(p.id)}" title="View evidence">${esc(p.description)}</button>${label||flags?`<div class="point-meta">${label?`<span class="status">${label}</span>`:''}${flags}</div>`:''}</div>${rowMenu(p.source_type||'point',p.id)}</article>`;}
// One hairline per turn, running from the speaker's side to where the sides meet. Golden-ratio spacing keeps
// earlier threads exactly where they were as new turns arrive, so nothing on screen moves.
function threadsSVG(lines){const seen=[0,0];return lines.map(({side,kind})=>{const s=(++seen[side]*.618034%1)*920,x=s<600?0:s-600,y=s<600?600-s:0;return `<line x1="${(side?1000-x:x).toFixed(1)}" y1="${y.toFixed(1)}" x2="500" y2="600" class="thread ${side?'t-b':'t-a'} ${kind||''}"/>`;}).join('');}
function renderTranscript(){
  const list=$('utterances'),all=session.utterances||[];
  const key=JSON.stringify([session.id,all]);
  if(list.dataset.transcriptKey!==key){
    list.innerHTML=all.map((u,i)=>utteranceHTML(u,all[i-1]?.speaker===u.speaker&&!!all[i-1]?.is_introduction===!!u.is_introduction)).join('')||'<div class="conversation-empty">Your conversation will appear here.<br><span>Start recording or import a transcript under Tools.</span></div>';
    list.dataset.transcriptKey=key;
    list.scrollTop=list.scrollHeight;
  }
  // Mark turns the ledger has not caught up with by class only, so playing audio is not re-rendered.
  const analyzed=all.findIndex(u=>u.id===session.processed_through);
  if(all.length)[...list.children].forEach((turn,i)=>turn.classList.toggle('pending',i>analyzed));
  // The collapsed bar shows only a count; the transcript itself opens on tap
  const waiting=all.length-1-analyzed;
  $('transcriptCount').textContent=`${all.length} turn${all.length===1?'':'s'}${all.length&&waiting>0?` · ${waiting} waiting for analysis`:''}`;
}
function reviewHTML(record){return `${record.needs_review?'<span class="review" title="The model’s interpretation is provisional. Check the evidence.">Needs review</span>':''}${record.manual_override||record.corrected||session?.overrides?.[record.id]?'<span class="review corrected">Corrected by hand</span>':''}`;}
function rowMenu(type,id){
  const r=findRecord(type,id),c=session.entry_controls?.[`${type}:${id}`]||{};
  const placement=c.placement||(type==='agreement'?'agreed':r?.speaker===session.participants[1]?'right':'left');
  const action=(name,label,value='')=>`<button type="button" data-entry="${type}:${esc(id)}" data-action="${name}" data-value="${value}">${esc(label)}</button>`;
  return `<details class="row-menu"><summary aria-label="More options" title="More options"><svg class="ico"><use href="#i-more"/></svg></summary><div class="menu"><button data-evidence="${type}:${esc(id)}">View evidence</button><button data-correct="${type}:${esc(id)}">${type==='point'?'Correct this point':'Correct these terms'}</button>${['left','right','agreed'].map((p,i)=>p===placement?'':action('placement',`Move to ${i===2?'Agreed':session.participants[i]}`,p)).join('')}${action('completed',c.completed?'Mark as incomplete':'Mark as completed',c.completed?'false':'true')}${action('deleted','Delete','true')}</div></details>`;
}
function agreementHTML(a){const flags=reviewHTML(a);return `<article class="agreement${a.completed?' is-completed':''}"><span class="num" aria-hidden="true">✓</span><div class="issue-body"><button class="point-text" data-evidence="${a.source_type||'agreement'}:${esc(a.id)}" title="View evidence">${esc(a.terms)}</button>${flags||a.completed?`<div class="point-meta">${a.completed?'<span class="status">Completed</span>':''}${flags}</div>`:''}</div>${rowMenu(a.source_type||'agreement',a.id)}</article>`;}
let entryActionPending=false,lastDeletedEntry=null;
async function changeEntry(type,id,changes){
  if(entryActionPending)return;
  entryActionPending=true;
  const sid=session.id;
  try{
    await api(`/api/sessions/${sid}/entry-controls`,{method:'POST',body:JSON.stringify({target_type:type,target_id:id,changes})});
    if(session?.id!==sid)return;
    if(changes.deleted===true){lastDeletedEntry={sid,type,id};$('entryNotice').hidden=false;}
    else if(changes.deleted===false){lastDeletedEntry=null;$('entryNotice').hidden=true;}
    await refresh();
  }finally{entryActionPending=false;}
}
function utteranceHTML(u,continued=false,role=''){const side=!session.participants.includes(u.speaker)?'unknown':u.speaker===session.participants[1]?'right':'left';const auto=u.speaker_source==='content_fallback'?'<span class="auto" title="Speaker inferred from wording after voice matching was uncertain. Review or correct in Details.">inferred</span>':u.speaker_source==='content'?'<span class="auto" title="Speaker worked out from what was said, not from the speaker button. Use Details to change it.">auto</span>':'';return `<article class="utterance message-${side}${continued?' continued':''}">${role?`<div class="turn-role">${role}</div>`:''}<div class="meta"><strong>${esc(shortName(u.speaker))}</strong><span>${time(u.start_ms)}</span>${auto}${u.is_introduction?'<span class="intro-tag" title="Kept in the transcript, excluded from points and agreements">Voice setup</span>':''}</div><div class="message-bubble"><p>${esc(u.text)}</p></div><details class="message-details"><summary>Details</summary><div class="meta">${esc(u.id)} · ${time(u.start_ms)}–${time(u.end_ms)}</div>${u.audio_file?`<audio controls preload="none" src="/api/sessions/${encodeURIComponent(session.id)}/audio/${encodeURIComponent(u.audio_file)}"></audio>`:''}<button class="link" data-correct="utterance:${esc(u.id)}">Edit text or speaker</button></details></article>`;}

function findRecord(type,id){return (type==='utterance'?session.utterances:[...(session.points||[]),...(session.agreements||[])])?.find(x=>x.id===id);}
function evidence(type,id){const record=findRecord(type,id);if(!record)return;evidenceIds=[...new Set([...(record.evidence_ids||[]),...(record.response_ids||[])])];$('evidenceTitle').textContent=record.description||record.terms||'Evidence';const rows=(session.utterances||[]).filter(u=>evidenceIds.includes(u.id));const roleOf=u=>type==='agreement'?'':(record.evidence_ids||[]).includes(u.id)?'Point raised':'Reply';$('evidenceContent').innerHTML=rows.map(u=>utteranceHTML(u,false,roleOf(u))).join('')||'<p>No supporting transcript evidence has been attached.</p>';if(type==='point'&&record.status==='unaddressed')$('evidenceContent').insertAdjacentHTML('beforeend',`<p class="muted">No addressing response identified through ${esc(session.processed_through||'the current analyzed transcript')}.</p>`);$('evidenceDialog').showModal();}
function correct(type,id){const r=findRecord(type,id);if(!r)return;correctionTarget={type,id};$('correctionText').value=r.description||r.terms||r.text||'';$('correctionStatusLabel').hidden=type==='utterance';$('correctionSpeakerLabel').hidden=type!=='utterance';const statuses=type==='point'?['unaddressed','partially_addressed','addressed']:['current','withdrawn'];$('correctionStatus').innerHTML=statuses.map(s=>`<option value="${s}">${s.replaceAll('_',' ')}</option>`).join('');$('correctionStatus').value=r.status;$('correctionSpeaker').innerHTML=session.participants.map(s=>`<option>${esc(s)}</option>`).join('');$('correctionSpeaker').value=r.speaker;$('correctionDialog').showModal();}
function wav(parts,rate){const samples=parts.reduce((n,p)=>n+p.length,0);const buffer=new ArrayBuffer(44+samples*2),view=new DataView(buffer);const str=(at,s)=>{for(let i=0;i<s.length;i++)view.setUint8(at+i,s.charCodeAt(i));};str(0,'RIFF');view.setUint32(4,36+samples*2,true);str(8,'WAVE');str(12,'fmt ');view.setUint32(16,16,true);view.setUint16(20,1,true);view.setUint16(22,1,true);view.setUint32(24,rate,true);view.setUint32(28,rate*2,true);view.setUint16(32,2,true);view.setUint16(34,16,true);str(36,'data');view.setUint32(40,samples*2,true);let at=44;for(const part of parts)for(const sample of part){const x=Math.max(-1,Math.min(1,sample));view.setInt16(at,x<0?x*32768:x*32767,true);at+=2;}return new Blob([buffer],{type:'audio/wav'});}
function newGroup(start){group={id:uid(),sessionId:session.id,speaker:automaticAudio()?'':speakerName(),intro_index:openingIndex,start_ms:start,rate:audioContext.sampleRate,samples:0};chunkIndex=0;}
async function pendingFromChunks(chunks){if(!chunks.length)return;chunks.sort((a,b)=>a.index-b.index);const first=chunks[0];const count=chunks.reduce((n,c)=>n+c.pcm.length,0);const pending={id:first.groupId,sessionId:first.sessionId,speaker:first.speaker,start_ms:first.start_ms,end_ms:first.start_ms+Math.round(count*1000/first.rate),intro_index:first.intro_index,blob:wav(chunks.map(c=>c.pcm),first.rate)};await dbOp('pending','put',pending);for(const c of chunks)await dbOp('chunks','delete',c.id);return pending;}
async function rotate(nextSpeaker=selected){if(!worklet)return;const oldGroup={...group};const token=++flushToken;await new Promise((resolve,reject)=>{const timer=setTimeout(()=>{flushWaiters.delete(token);reject(Error('Audio capture did not acknowledge a segment boundary. Pause recording and retry.'));},4000);flushWaiters.set(token,()=>{clearTimeout(timer);const next=group.start_ms+Math.round(group.samples*1000/group.rate);selected=nextSpeaker;newGroup(next);resolve();});worklet.port.postMessage({type:'flush',token});});await writeChain.catch(()=>{});await persistUnsavedChunks();const chunks=(await dbOp('chunks','getAll')).filter(c=>c.groupId===oldGroup.id);const pending=await pendingFromChunks(chunks);void uploadPending();return pending;}
let uploadRetry=null,uploadRetryDelay=1000;
async function prepareOpeningVoices(targetSession){
  if(!automaticAudio()||session.voices_ready)return true;
  const pending=(await dbOp('pending','getAll')).filter(p=>p.sessionId===targetSession).sort((a,b)=>b.start_ms-a.start_ms);
  const intros=[0,1].map(index=>pending.find(p=>p.intro_index===index));
  if(intros.some(p=>!p))return false;
  for(let index=0;index<2;index++){
    const form=new FormData();form.append('file',intros[index].blob,`${index}.wav`);
    const result=await api(`/api/sessions/${encodeURIComponent(targetSession)}/voices/${index}`,{method:'POST',body:form});
    if(session?.id!==targetSession)throw Error('Session changed while saving introductions. Reopen the original session.');
    session=result;
  }
  controls();return true;
}
async function uploadPending(){
  if(sending||!session)return;
  const targetSession=session.id,queued=automaticAudio();clearTimeout(uploadRetry);uploadRetry=null;sending=true;if($('recap').open)renderRecap();
  try{
    if(!await prepareOpeningVoices(targetSession)){
      $('savedStatus').textContent='Opening audio saved in this browser · waiting for both introductions';return;
    }
    while(true){
      const pending=(await dbOp('pending','getAll')).filter(p=>p.sessionId===targetSession).sort((a,b)=>a.start_ms-b.start_ms);
      if(!pending.length)break;
      const item=pending[0];$('savedStatus').textContent='Uploading saved audio…';const form=new FormData();form.append('file',item.blob,`${item.id}.wav`);
      for(const key of ['speaker','start_ms','end_ms'])form.append(key,String(item[key]));
      form.append('segment_id',item.id);
      if(item.intro_index!=null)form.append('intro_index',String(item.intro_index));
      const result=await api(`/api/sessions/${encodeURIComponent(item.sessionId)}/audio${queued?'/queue':''}`,{method:'POST',body:form});
      if(session?.id===item.sessionId){session=result;render();}
      await dbOp('pending','delete',item.id);uploadRetryDelay=1000;
    }
    $('savedStatus').textContent='Saved audio uploaded to the server.';
  }catch(e){
    const backpressure=e.status===429||(e.status===409&&e.message.includes('queue is full'));
    const storageFull=e.status===507;
    if(backpressure||storageFull){
      $('savedStatus').textContent=storageFull?'Hosting computer storage is full · audio saved here · uploads retry automatically':'Processing is catching up · audio saved here · uploads retry automatically';
      if(storageFull)fail(e);
      uploadRetry=setTimeout(()=>{uploadRetry=null;if(session?.id===targetSession)void uploadPending();},uploadRetryDelay);
      uploadRetryDelay=Math.min(15000,uploadRetryDelay*2);
    }else{$('savedStatus').textContent='Audio retained in this browser · upload needs retry';fail(e);}
  }
  finally{sending=false;await checkRecovery();if($('recap').open)renderRecap();}
}
async function checkRecovery(){const chunks=await dbOp('chunks','getAll'),pending=await dbOp('pending','getAll');const has=[...unsavedChunks.values()].some(c=>c.sessionId===session?.id)||chunks.some(c=>c.sessionId===session?.id&&c.groupId!==group?.id)||pending.some(p=>p.sessionId===session?.id);$('recovery').hidden=!has;}
async function devices(){if(!navigator.mediaDevices){throw Error('Microphone capture requires localhost or a secure browser connection.');}const existing=$('microphone').value;const list=await navigator.mediaDevices.enumerateDevices();$('microphone').innerHTML='<option value="">Default microphone</option>'+list.filter(d=>d.kind==='audioinput').map((d,i)=>`<option value="${esc(d.deviceId)}">${esc(d.label||`Microphone ${i+1}`)}</option>`).join('');$('microphone').value=existing;$('entranceMic').innerHTML=$('microphone').innerHTML;$('entranceMic').value=$('microphone').value;}
async function start(){if(recording||busy)return;openingFinished=startCapture();return openingFinished;}
async function startCapture(){if(recording||busy)return;const problem=pipelineConfig[session.audio_pipeline]?.problem;if(automaticAudio()&&problem)throw Error(problem);openingIndex=automaticAudio()&&!session.voices_ready?0:null;openingAbort=openingIndex===null?null:new AbortController();busy=true;controls();try{const input=$('microphone').value;stream=await navigator.mediaDevices.getUserMedia({audio:{...(input?{deviceId:{exact:input}}:{}),channelCount:1,echoCancellation:true,noiseSuppression:true}});audioContext=new AudioContext();await audioContext.audioWorklet.addModule('/static/recorder-worklet.js');await audioContext.resume();const savedChunks=await dbOp('chunks','getAll');const pendingAudio=await dbOp('pending','getAll');const audioEnds=[session.live_audio?.end_ms||0,...(session.audio_segments||[]).map(a=>a.end_ms||0)];const pendingEnds=pendingAudio.filter(a=>a.sessionId===session.id).map(a=>a.end_ms||0);const interruptedGroups=new Map();for(const a of savedChunks.filter(a=>a.sessionId===session.id)){const g=interruptedGroups.get(a.groupId)||{start:a.start_ms,samples:0,rate:a.rate};g.samples+=a.pcm.length;interruptedGroups.set(a.groupId,g);}const interruptedEnds=[...interruptedGroups.values()].map(a=>a.start+Math.round(a.samples*1000/a.rate));newGroup(Math.max(lastEnd(),...audioEnds,...pendingEnds,...interruptedEnds));worklet=new AudioWorkletNode(audioContext,'pcm-recorder');worklet.port.onmessage=({data})=>{if(data.type==='pause'){void cutSegment(segmentLimits()[0]);return;}if(data.type==='flushed'){flushWaiters.get(data.token)?.();flushWaiters.delete(data.token);return;}if(data.type==='pcm'){group.samples+=data.pcm.length;const g={...group};const item={id:`${g.id}:${chunkIndex}`,groupId:g.id,index:chunkIndex++,sessionId:g.sessionId,speaker:g.speaker,intro_index:g.intro_index,start_ms:g.start_ms,rate:g.rate,pcm:data.pcm};saveAudioChunk(item);}};source=audioContext.createMediaStreamSource(stream);silentGain=audioContext.createGain();silentGain.gain.value=0;source.connect(worklet);worklet.connect(silentGain);silentGain.connect(audioContext.destination);recording=true;if(openingIndex===null)setStage('live');else setStage('entrance');controls();interval=setInterval(()=>void cutSegment(segmentLimits()[1]),1000);await devices();if(openingIndex!==null){await recordOpeningIntroductions();checkOpeningCancelled();setStage('live');}}catch(e){
    clearInterval(interval);
    try{if(recording&&worklet&&group){source?.disconnect();await rotate();}}
    finally{recording=false;stream?.getTracks().forEach(t=>t.stop());worklet?.disconnect();if(audioContext&&audioContext.state!=='closed')await audioContext.close();worklet=null;group=null;}
    if(e.code!=='VOICE_SETUP_CANCELLED')throw e;
  }finally{openingIndex=null;openingPrompt='';openingContinue=null;openingAction='';openingCancel=null;openingAbort=null;busy=false;controls();}}
function cancelledVoiceSetup(){return Object.assign(Error('Voice setup restarted.'),{code:'VOICE_SETUP_CANCELLED'});}
function checkOpeningCancelled(){if(openingAbort?.signal.aborted)throw cancelledVoiceSetup();}
async function restartAudioSetup(pipeline){
  if(!session||!['local_huit','manual'].includes(pipeline))return;
  const previous=session.id,participants=[...session.participants],context=session.context||'';
  if(openingCancel){const finished=openingFinished;openingCancel();await finished;}
  if(recording||busy||sending)throw Error('Pause recording before restarting voice setup or choosing manual speakers.');
  if(session?.id!==previous)throw Error('The session changed. Choose the audio setup again.');
  busy=true;controls();
  try{
    await writeChain.catch(()=>{});await persistUnsavedChunks();
    const created=await api('/api/sessions',{method:'POST',body:JSON.stringify({participants,context,audio_pipeline:pipeline})});
    if(session?.id!==previous)throw Error('The session changed. Open the new session from the session list.');
    await load(created.id||created.session_id);document.querySelector('.session-tools').open=false;setStage('entrance');clearError();render();
  }finally{busy=false;controls();}
}
for(const id of ['redoVoiceSetup','redoVoiceSetupTools'])$(id).onclick=guard(()=>restartAudioSetup('local_huit'));
for(const id of ['manualVoiceFallbackTools'])$(id).onclick=guard(()=>restartAudioSetup('manual'));
// A segment ends at the first pause after MIN_SEGMENT_S of audio, so sentences are not cut in half, and at
// MAX_SEGMENT_S at the latest so the screen keeps up when nobody pauses. The worklet reports the pauses.
const MIN_SEGMENT_S=3,MAX_SEGMENT_S=8;
function segmentLimits(){
  // Avoid repeating the 12-second speaker references for many tiny chunks when behind.
  const behind=automaticAudio()&&((session.live_audio?.pending||0)>=4||uploadRetry!==null);
  return behind?[8,15]:[MIN_SEGMENT_S,MAX_SEGMENT_S];
}
const cutSegment=guard(async atLeast=>{if(busy||!recording||!group||group.samples/group.rate<atLeast)return;busy=true;controls();try{await rotate();}finally{busy=false;controls();}});
async function stop(){if(!recording||busy)return;busy=true;clearInterval(interval);controls();try{source?.disconnect();await rotate();}finally{stream?.getTracks().forEach(t=>t.stop());source?.disconnect();worklet?.disconnect();await audioContext?.close();recording=false;busy=false;worklet=null;group=null;controls();await checkRecovery();}}
async function switchSpeaker(index){if(automaticAudio()||index===selected||busy)return;if(recording){busy=true;controls();try{await rotate(index);}finally{busy=false;controls();}}else{selected=index;controls();}}
$('setupForm').onsubmit=guard(async e=>{e.preventDefault();clearError();const who=i=>{const name=$(`person${i}`).value.trim(),role=$(`role${i}`).value.trim();return name&&role?`${name} (${role})`:name;};const participants=[who(1),who(2)];if(!participants.every(Boolean)||participants[0]===participants[1])throw Error('Enter two different participant names.');const created=await api('/api/sessions',{method:'POST',body:JSON.stringify({participants,context:'',audio_pipeline:$('audioPipeline').value})});await load(created.id||created.session_id);});
const startOver=guard(async()=>{if(busy)throw Error('Finish the current operation before changing sessions.');if(recording){if(!confirm('Stop recording and open a new session?'))return;await stop();}stopTest();session=null;delete document.body.dataset.stage;localStorage.removeItem('common-ground-session');$('setup').hidden=false;$('workspace').hidden=true;});
$('record').onclick=guard(start);$('pause').onclick=guard(stop);$('end').onclick=guard(async()=>{if(busy)return;await stop();if(!recording){setStage('ended');reviewRequestedFor=session.id;session.final_review_pending=true;controls();openRecap(0);await finishReview();}});$('refreshDevices').onclick=guard(devices);for(let i=0;i<2;i++)$(`speaker${i}`).onclick=guard(()=>switchSpeaker(i));
document.addEventListener('keydown',guard(async e=>{if(!session||automaticAudio()||e.repeat||e.ctrlKey||e.metaKey||e.altKey||e.target.closest('input,textarea,select,[contenteditable]')||document.querySelector('dialog[open]'))return;if(e.key==='1'||e.key==='2'){e.preventDefault();await switchSpeaker(Number(e.key)-1);}}));
document.addEventListener('click',e=>{const evidenceButton=e.target.closest('[data-evidence]'),correctionButton=e.target.closest('[data-correct]');if(evidenceButton){const [t,...ids]=evidenceButton.dataset.evidence.split(':');evidence(t,ids.join(':'));}if(correctionButton){const [t,...ids]=correctionButton.dataset.correct.split(':');correct(t,ids.join(':'));}});
document.addEventListener('click',guard(async e=>{
  const button=e.target.closest('[data-entry]');if(!button)return;
  const [type,...ids]=button.dataset.entry.split(':'),field=button.dataset.action;
  await changeEntry(type,ids.join(':'),{[field]:field==='placement'?button.dataset.value:button.dataset.value==='true'});
}));
$('undoEntryDelete').onclick=guard(async()=>{const d=lastDeletedEntry;if(d&&session?.id===d.sid)await changeEntry(d.type,d.id,{deleted:false});});
// A row menu closes once one of its actions runs or the click lands elsewhere
document.addEventListener('click',e=>{for(const m of document.querySelectorAll('.row-menu[open]'))if(!m.contains(e.target)||e.target.closest('.menu button'))m.open=false;});
$('closeEvidence').onclick=()=>$('evidenceDialog').close();$('closeCorrection').onclick=()=>$('correctionDialog').close();$('expandContext').onclick=()=>{const all=session.utterances||[];const indexes=new Set();all.forEach((u,i)=>{if(evidenceIds.includes(u.id))for(let j=Math.max(0,i-1);j<=Math.min(all.length-1,i+1);j++)indexes.add(j);});$('evidenceContent').innerHTML=all.filter((_,i)=>indexes.has(i)).map(u=>`<div class="ctx${evidenceIds.includes(u.id)?' cited':''}">${utteranceHTML(u)}</div>`).join('');};
$('correctionForm').onsubmit=guard(async e=>{e.preventDefault();const {type,id}=correctionTarget;const changes={[type==='point'?'description':type==='agreement'?'terms':'text']:$('correctionText').value.trim()};if(type==='utterance')changes.speaker=$('correctionSpeaker').value;else changes.status=$('correctionStatus').value;await api(`/api/sessions/${session.id}/corrections`,{method:'POST',body:JSON.stringify({target_type:type,target_id:id,changes})});$('correctionDialog').close();await refresh();});
$('textForm').onsubmit=guard(async e=>{e.preventDefault();const text=$('turnText').value.trim();if(!text)return;if(recording)throw Error('Pause recording before adding a text turn.');const start=lastEnd();await api(`/api/sessions/${session.id}/utterances`,{method:'POST',body:JSON.stringify({speaker:$('textSpeaker').value||speakerName(),text,start_ms:start,end_ms:start+1000})});$('turnText').value='';await refresh();});
let transcriptPreview=null;
function resetTranscriptPreview(){transcriptPreview=null;$('importPreview').hidden=true;$('importTranscript').disabled=true;}
$('transcriptText').addEventListener('input',resetTranscriptPreview);
$('transcriptFile').onchange=guard(async()=>{
  resetTranscriptPreview();
  const file=$('transcriptFile').files[0];if(!file)return;
  if(file.size>1024*1024)throw Error('Transcript must be under 1 MB.');
  $('transcriptText').value=await file.text();
});
async function checkTranscriptDestination(){
  if(recording||busy||sending)throw Error('Finish recording and audio uploads before importing.');
  if(session.utterances.length||session.audio_segments.length)throw Error('Create a new, empty conversation for transcript import.');
  const saved=await dbOp('chunks','getAll'),pending=await dbOp('pending','getAll');
  if([...saved,...pending].some(x=>x.sessionId===session.id))throw Error('This conversation has saved browser audio. Create a new conversation for transcript import.');
}
$('previewTranscript').onclick=guard(async()=>{
  resetTranscriptPreview();await checkTranscriptDestination();
  const id=session.id,content=$('transcriptText').value;
  const result=await api(`/api/sessions/${id}/transcript/preview`,{method:'POST',body:JSON.stringify({content})});
  if(session?.id!==id||$('transcriptText').value!==content)return;
  transcriptPreview={id,content};
  $('importPreview').textContent=`${result.utterances.length} turns ready to import. Review speakers and text:\n\n`+result.utterances.map(u=>`${u.speaker}${u.is_introduction?' [voice introduction]':''}: ${u.text}`).join('\n\n');
  $('importPreview').hidden=false;$('importTranscript').disabled=false;
});
$('importForm').onsubmit=guard(async e=>{
  e.preventDefault();await checkTranscriptDestination();
  if(!transcriptPreview||transcriptPreview.id!==session.id||transcriptPreview.content!==$('transcriptText').value)throw Error('Preview this transcript before importing.');
  const {id,content}=transcriptPreview;
  busy=true;controls();$('importTranscript').disabled=true;$('previewTranscript').disabled=true;
  try{
    await api(`/api/sessions/${id}/transcript`,{method:'POST',body:JSON.stringify({content})});
    setStage('ended');resetTranscriptPreview();$('transcriptText').value='';$('transcriptFile').value='';await refresh();
  }finally{busy=false;$('previewTranscript').disabled=false;controls();}
});
$('recover').onclick=guard(async()=>{await writeChain.catch(()=>{});await persistUnsavedChunks();const all=await dbOp('chunks','getAll');const groups=new Map();for(const c of all){if(c.sessionId!==session.id||c.groupId===group?.id)continue;if(!groups.has(c.groupId))groups.set(c.groupId,[]);groups.get(c.groupId).push(c);}for(const chunks of groups.values())await pendingFromChunks(chunks);await uploadPending();});
async function downloadSession(backup=false){
  if(recording||busy||sending)throw Error('Finish recording and audio uploads before downloading.');
  const id=session.id;
  await writeChain.catch(()=>{});await persistUnsavedChunks();
  const local=[...unsavedChunks.values(),...await dbOp('chunks','getAll'),...await dbOp('pending','getAll')];
  if(local.some(item=>item.sessionId===id)){
    await checkRecovery();
    throw Error('Some audio is still saved only in this browser. Use Recover and upload before downloading. Keep this tab open.');
  }
  const report=await api(`/api/sessions/${id}/export-status`);
  if(session?.id!==id||recording||busy||sending)throw Error('The session changed. Finish recording and try downloading again.');
  if(!backup&&!report.ready)throw Error(report.message+' Wait for processing or use Retry. To preserve unfinished work, choose Download saved backup in Tools.');
  window.location.href=`/api/sessions/${id}/export`;
}
$('retry').onclick=guard(async()=>{await api(`/api/sessions/${session.id}/retry`,{method:'POST'});await refresh();});$('downloadAudio').onclick=()=>{window.location.href=`/api/sessions/${session.id}/recording`;};$('export').onclick=guard(()=>downloadSession());$('downloadBackup').onclick=guard(()=>downloadSession(true));
async function replay(mode){if(recording)throw Error('Pause recording before starting a separate replay.');if(!confirm('Create a new processing run? This may use API quota.'))return;const r=await api(`/api/sessions/${session.id}/replay`,{method:'POST',body:JSON.stringify({mode})});await load(r.id||r.session_id);}
$('replayTranscript').onclick=guard(()=>replay('transcript'));$('replayAudio').onclick=guard(()=>replay('audio'));
// End recording requests one final pass only after every local upload and server job finishes.
let reviewRequestedFor=null, reviewInFlight=false;
async function finishReview(){
  if(!session||reviewRequestedFor!==session.id||reviewInFlight)return;
  if(recording||stage()!=='ended'){reviewRequestedFor=null;return;}
  if(busy||sending||session.status!=='idle'||session.live_audio?.pending||
     (session.audio_segments||[]).some(s=>!s.transcribed))return;
  const id=session.id,local=[...unsavedChunks.values(),...await dbOp('chunks','getAll'),...await dbOp('pending','getAll')];
  if(local.some(x=>x.sessionId===id))return;
  // Two polling ticks may have overlapped while IndexedDB was being read.
  if(reviewInFlight||session?.id!==id||reviewRequestedFor!==id||recording)return;
  reviewInFlight=true;
  try{
    const result=await api(`/api/sessions/${id}/review`,{method:'POST'});
    if(session?.id===id){session=result;render();}
    reviewRequestedFor=null;
  }catch(error){
    if(error.status!==409){reviewRequestedFor=null;fail(error);}
  }finally{reviewInFlight=false;if(session?.id===id){delete session.final_review_pending;if($('recap').open)renderRecap();}}
}
$('reviewConversation').onclick=guard(async()=>{
  if(recording||busy)throw Error('End recording before reviewing the complete conversation.');
  setStage('ended');reviewRequestedFor=session.id;session.final_review_pending=true;openRecap();await finishReview();
});
async function refresh(){if(!session)return;const id=session.id;const result=await api(`/api/sessions/${id}`);if(typeof reviewRequestedFor!=='undefined'&&reviewRequestedFor===id)result.final_review_pending=true;if(session?.id===id&&(JSON.stringify(session)!==JSON.stringify(result)||$('analysisStatus').textContent.startsWith('Connection interrupted'))){session=result;render();}}
window.addEventListener('beforeunload',e=>{if(recording){e.preventDefault();e.returnValue='';}});
document.addEventListener('visibilitychange',()=>{if(document.hidden&&recording)$('savedStatus').textContent='Keep this tab active while recording; background capture may be interrupted.';});
setInterval(()=>{if(session)refresh().then(finishReview).catch(e=>{ $('analysisStatus').textContent=`Connection interrupted · ${e.message}`; });},1000);
guard(async()=>{await getAudioDb();const config=await api('/api/config');if(config.storage_warning){$('globalError').textContent=config.storage_warning;$('globalError').hidden=false;}pipelineConfig=config.audio_pipelines||{};$('audioPipeline').value=config.default_audio_pipeline||'local_huit';showPipelineInfo();const pill=$('modePill');pill.dataset.mode=config.mode;pill.textContent='Demo mode';pill.hidden=config.mode==='live';$('modelInfo').textContent=config.mode==='live'?`Live: audio and text go to HUIT for transcription and analysis (${config.model||'model not set'}, prompt ${config.prompt_version}).`:'Demo mode: nothing leaves this laptop, and the analysis is placeholder text.';$('transcriptionNote').hidden=!!config.transcription_configured;if(config.mode!=='live'){const note=document.createElement('div');note.className='notice';note.textContent='Demo mode: interpretations are placeholders. Add HUIT settings to .env to turn on live transcription and analysis.';document.querySelector('main').prepend(note);}const linked=new URLSearchParams(location.search).get('session');const previous=linked||localStorage.getItem('common-ground-session');if(previous){try{await load(previous);}catch{localStorage.removeItem('common-ground-session');}}await devices();})();

/* ---------- Session tools: fit the current viewport and keep all controls reachable ---------- */
const toolsMenu=document.querySelector('.session-tools'),toolsPanel=toolsMenu.querySelector('.tools-grid');
function positionTools(){
  if(!toolsMenu.open)return;
  const anchor=toolsMenu.querySelector('summary').getBoundingClientRect();
  const vw=window.visualViewport?.width||innerWidth,vh=window.visualViewport?.height||innerHeight;
  const width=Math.min(560,vw-24),left=Math.max(12,Math.min(anchor.right-width,vw-width-12));
  const top=Math.max(12,Math.min(anchor.bottom+8,vh-140));
  toolsPanel.style.width=`${width}px`;toolsPanel.style.left=`${left}px`;toolsPanel.style.top=`${top}px`;
  toolsPanel.style.maxHeight=`${Math.max(100,vh-top-12)}px`;
  toolsMenu.toggleAttribute('data-scrollable',toolsPanel.scrollHeight>toolsPanel.clientHeight+1);
}
toolsMenu.addEventListener('toggle',()=>{if(toolsMenu.open){toolsPanel.scrollTop=0;positionTools();}});
window.addEventListener('resize',positionTools);window.visualViewport?.addEventListener('resize',positionTools);
function closeTools(){toolsMenu.open=false;toolsMenu.querySelector('summary').focus();}
$('closeTools').onclick=closeTools;
document.addEventListener('click',e=>{if(toolsMenu.open&&!toolsMenu.contains(e.target))toolsMenu.open=false;});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&toolsMenu.open){e.preventDefault();closeTools();}});

/* ---------- Home link ---------- */
document.querySelector('.brand').addEventListener('click',e=>{e.preventDefault();if(session)startOver();});


/* ---------- Views ---------- */
const VIEWS=['ledger','analysis'];let view='ledger';try{const v=localStorage.getItem('common-ground-view');if(v==='map')view='analysis';else if(VIEWS.includes(v))view=v;}catch{}
const SVGNS='http://www.w3.org/2000/svg';
function setView(v){view=VIEWS.includes(v)?v:'ledger';try{localStorage.setItem('common-ground-view',view);}catch{}document.querySelectorAll('[data-view]').forEach(b=>{const on=b.dataset.view===view;b.classList.toggle('active',on);b.setAttribute('aria-selected',String(on));});$('ledgerView').hidden=view!=='ledger';$('analysisView').hidden=view!=='analysis';if(view==='ledger'){const list=$('utterances');list.scrollTop=list.scrollHeight;}renderAnalysis();}
document.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>setView(b.dataset.view)));

/* ---------- Measures ---------- */
const median=a=>{if(!a.length)return null;const x=[...a].sort((p,q)=>p-q),m=x.length>>1;return x.length%2?x[m]:(x[m-1]+x[m])/2;};
const num=x=>x==null?'–':Number.isInteger(x)?String(x):x.toFixed(1);
const pct=(a,b)=>b?Math.round(100*a/b):null;
const plural=(n,w)=>`${n} ${w}${n===1?'':'s'}`;
const shortName=s=>{const f=x=>String(x).replace(/\s*\(.*\)\s*$/,'')||String(x);const P=typeof session!=='undefined'&&session?.participants||[];
  // Two people with the same first name are told apart by their role instead
  if(P.length===2&&f(P[0])===f(P[1])){const r=String(s).match(/\((.*)\)\s*$/);return r?r[1].replace(/^./,c=>c.toUpperCase()):String(s);}return f(s);};
const STATUS={unaddressed:'Unaddressed',partially_addressed:'Partially addressed',addressed:'Addressed'};
function analysisData(){
  const u=(session.utterances||[]).filter(x=>!x.is_introduction&&session.participants.includes(x.speaker)),P=session.participants,n=u.length,idx=new Map(u.map((x,i)=>[x.id,i]));
  const at=ids=>(ids||[]).map(id=>idx.get(id)).filter(i=>i!=null).sort((a,b)=>a-b);
  const processed=session.processed_through&&idx.has(session.processed_through)?idx.get(session.processed_through)+1:0;
  const last=Math.max(0,(processed||n)-1);
  const sideOf=name=>name===P[1]?1:0;
  const ledger=ledgerView(),live=ledger.agreements,links=issueLinks(ledger.points,live),settledBy=new Map();
  for(const a of live)for(const id of links.settles.get(a.id)||[])settledBy.set(id,a.id);
  const pts=ledger.points.map(p=>{
    const ev=at(p.evidence_ids),rs=at(p.response_ids),origin=ev.length?ev[0]:0;
    const later=rs.filter(i=>i>origin),resp=later.length?later:rs;
    const side=sideOf(p.speaker);
    const answeredAt=resp.length?Math.max(origin,resp[0]):(p.status!=='unaddressed'?Math.max(origin,last):null);
    const addressedAt=p.status==='addressed'?Math.max(origin,resp.length?resp[resp.length-1]:last):null;
    const byOther=resp.filter(i=>sideOf(u[i].speaker)!==side);
    return {...p,ev,rs,origin,resp,side,answeredAt,addressedAt,lag:resp.length?Math.max(0,resp[0]-origin):null,otherLag:byOther.length?Math.max(0,byOther[0]-origin):null,answeredByOther:byOther.length>0,settledBy:settledBy.get(p.id)||null,closed:p.status==='addressed'||settledBy.has(p.id),waiting:Math.max(0,n-1-origin)};
  });
  const ags=ledger.agreements.map(a=>{const ev=at(a.evidence_ids);return {...a,ev,origin:ev.length?ev[ev.length-1]:last};}).sort((a,b)=>a.origin-b.origin);
  const talk=[0,0];u.forEach(x=>{talk[sideOf(x.speaker)]+=Math.max(1000,(x.end_ms||0)-(x.start_ms||0));});
  const sides=[0,1].map(s=>{const own=pts.filter(p=>p.side===s),other=pts.filter(p=>p.side!==s);const lags=other.filter(p=>p.otherLag!=null).map(p=>p.otherLag);return {name:P[s],short:shortName(P[s]),raised:own.length,addressed:own.filter(p=>p.closed).length,respondedTo:other.filter(p=>p.answeredByOther).length,otherTotal:other.length,lag:median(lags),talk:talk[s]};});
  // Competing positions that are both still open: [earlier point, the point that counters it]
  const byId=new Map(pts.map(p=>[p.id,p]));
  const contests=links.replies.map(([a,b])=>[byId.get(b),byId.get(a)]).filter(([x,y])=>x&&y&&x.side!==y.side);
  return {u,P,n,idx,pts,ags,processed,talk,sides,contests};
}
function renderAnalysis(){if(!session||view==='ledger')return;const d=analysisData();renderMetrics(d);renderConvergence(d);renderIsland(d);renderBalance(d);}

function renderMetrics(d){
  const closed=d.pts.filter(p=>p.closed).length,lags=d.pts.map(p=>p.lag).filter(x=>x!=null),open=d.pts.filter(p=>!p.closed),unans=open.filter(p=>p.answeredAt==null).length;
  const lagMed=median(lags);
  const m=[
    ['Still open',open.length,open.length?`${unans} with no answer yet, ${open.length-unans} being discussed`:'Nothing outstanding'],
    ['Closed proposals',d.pts.length?`${pct(closed,d.pts.length)}<small>%</small>`:'–',d.pts.length?`${closed} of ${plural(d.pts.length,'point')} answered, rejected, replaced or agreed`:'No points yet'],
    ['Agreements',d.ags.length,d.ags.length?'accepted by both sides':'none recorded'],
    ['Typical time to a reply',lagMed==null?'–':`${num(lagMed)}<small>${lagMed===1?'turn':'turns'}</small>`,lags.length?`median over ${plural(lags.length,'answered point')}`:'No replies yet']];
  $('metrics').innerHTML=m.map(([k,v,note])=>`<div class="metric"><dt>${k}</dt><dd><span class="metric-value">${v}</span><span class="metric-note">${note}</span></dd></div>`).join('');
}

function el(tag,attrs={},parent){const e=document.createElementNS(SVGNS,tag);for(const [k,v] of Object.entries(attrs))if(v!=null)e.setAttribute(k,v);parent?.appendChild(e);return e;}

/* ---------- Balance ---------- */
function renderBalance(d){
  const [A,B]=d.sides,t=A.talk+B.talk,tp=d.pts.length;
  const rows=[
    ['Share of points raised',pct(A.raised,tp),pct(B.raised,tp),`${A.raised}`,`${B.raised}`],
    ['Share of speaking time',t?Math.round(100*A.talk/t):null,t?100-Math.round(100*A.talk/t):null,time(A.talk),time(B.talk)],
    ['Responded to the other side’s points',pct(A.respondedTo,A.otherTotal),pct(B.respondedTo,B.otherTotal),`${A.respondedTo} of ${A.otherTotal}`,`${B.respondedTo} of ${B.otherTotal}`],
    ['Own points resolved',pct(A.addressed,A.raised),pct(B.addressed,B.raised),`${A.addressed} of ${A.raised}`,`${B.addressed} of ${B.raised}`]];
  const cell=(v,raw,side)=>v==null?`<div class="cell side-${side}"><span class="bar-value na">–</span></div>`:`<div class="cell side-${side}" title="${esc(raw)}">${side==='a'?`<span class="bar-value">${v}%</span>`:''}<span class="bar" style="--w:${v}"></span>${side==='b'?`<span class="bar-value">${v}%</span>`:''}</div>`;
  $('balanceChart').innerHTML=`<div class="balance-head pa">${esc(A.name)}</div><div class="balance-head mid"></div><div class="balance-head pb">${esc(B.name)}</div>`+rows.map(([label,a,b,ra,rb])=>`${cell(a,ra,'a')}<div class="cell label">${label}</div>${cell(b,rb,'b')}`).join('')+`<div class="cell side-a lag"><span class="bar-value">${A.lag==null?'–':`${num(A.lag)} turn${A.lag===1?'':'s'}`}</span></div><div class="cell label">Typical turns before replying</div><div class="cell side-b lag"><span class="bar-value">${B.lag==null?'–':`${num(B.lag)} turn${B.lag===1?'':'s'}`}</span></div>`;
}

/* ---------- Where things stand: an Island of Agreement ----------
   The template frontline negotiators use to sort a conversation (Ma et al. 2025): what both sides accept,
   where their positions conflict, and what has been raised but not answered. It only sorts what was said;
   it does not recommend a move. Every entry opens its transcript evidence. */
function renderIsland(d){
  const who=p=>`<span class="isle-who party-${p.side?'b':'a'}">${esc(shortName(p.speaker))}</span>`;
  const tag=p=>`<span class="isle-id">${esc(p.id.toUpperCase())}</span>`;
  const review=r=>r.needs_review?' <span class="review">Needs review</span>':'';
  const settled=a=>d.pts.filter(p=>p.settledBy===a.id);
  const agreed=d.ags.map(a=>{const s=settled(a);return `<li><button class="isle-item" data-evidence="agreement:${esc(a.id)}"><span class="isle-text">${esc(a.terms)}${review(a)}</span><span class="isle-meta">Accepted at turn ${a.origin+1}${s.length?` · settles ${s.map(p=>p.id.toUpperCase()).join(', ')}`:''}</span></button></li>`;});
  const open=d.pts.filter(p=>!p.closed),paired=new Set();
  const contested=d.contests.filter(([x,y])=>!x.closed&&!y.closed).map(([x,y])=>{paired.add(x.id);paired.add(y.id);const [l,r]=x.side?[y,x]:[x,y];
    const half=p=>`<button class="isle-item" data-evidence="point:${esc(p.id)}">${who(p)}<span class="isle-text">${tag(p)}${esc(p.description)}${review(p)}</span></button>`;
    return `<li class="isle-pair">${half(l)}<span class="isle-vs" aria-hidden="true">vs</span>${half(r)}</li>`;});
  const waiting=open.filter(p=>!paired.has(p.id)).sort((a,b)=>a.origin-b.origin).map(p=>{
    const state=p.answeredAt==null?`No reply for ${plural(p.waiting,'turn')}`:`Reply at turn ${p.answeredAt+1}, still open`;
    return `<li><button class="isle-item" data-evidence="point:${esc(p.id)}">${who(p)}<span class="isle-text">${tag(p)}${esc(p.description)}${review(p)}</span><span class="isle-meta">Raised at turn ${p.origin+1} · ${state}</span></button></li>`;});
  const col=(cls,title,note,items,empty)=>`<section class="isle-col ${cls}"><header><h3>${title}<span class="isle-n">${items.length}</span></h3><p>${note}</p></header>${items.length?`<ul>${items.join('')}</ul>`:`<p class="isle-empty">${empty}</p>`}</section>`;
  $('island').innerHTML=
    col('is-agreed','Agreed','Terms both of you explicitly accepted.',agreed,'Nothing accepted by both sides yet.')+
    col('is-contested','Contested','Positions that directly conflict and are still open.',contested,'No open conflict between your positions.')+
    col('is-waiting','Waiting for an answer','Raised by one side and not yet settled, oldest first.',waiting,'Every point raised has been answered or agreed.');
}

/* ---------- Convergence: how each side's position moved, issue by issue ----------
   Points that counter each other form one issue. When the positions are numbers or dates, each side's
   offers are plotted on that scale, so the two lines closing in on each other is the concession path.
     gap closed       = 1 - |a_T - b_T| / |a_0 - b_0|     (a, b: each side's position; 0: first offer; T: latest)
     concession share = |x_T - x_0| / (|a_T - a_0| + |b_T - b_0|)   for side x
   Values are read from the point wording, so a point whose figure cannot be read is left off the scale. */
const MONTHS=['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'];
// Spoken figures often reach the record as words ("eleven dollars", "September twelfth"); turn them into digits first
const SMALL='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(' ');
const TENS={twenty:20,thirty:30,forty:40,fifty:50,sixty:60,seventy:70,eighty:80,ninety:90},SCALE={hundred:100,thousand:1e3,million:1e6};
const ORD={first:1,second:2,third:3,fourth:4,fifth:5,sixth:6,seventh:7,eighth:8,ninth:9,tenth:10,eleventh:11,twelfth:12,thirteenth:13,fourteenth:14,fifteenth:15,sixteenth:16,seventeenth:17,eighteenth:18,nineteenth:19,twentieth:20,thirtieth:30};
const NUMWORD=[...SMALL,...Object.keys(TENS),...Object.keys(SCALE)].join('|');
function wordsToDigits(text){
  let t=String(text||'');
  // Month + ordinal word: "September twelfth", "May the twenty-first"
  t=t.replace(new RegExp(`\\b((?:${MONTHS.join('|')})[a-z]*\\.?\\s+(?:the\\s+)?)(?:(twenty|thirty)[\\s-])?(${Object.keys(ORD).join('|')})\\b`,'gi'),(m,pre,tens,ord)=>pre+((tens?TENS[tens.toLowerCase()]:0)+ORD[ord.toLowerCase()])+'th');
  // Cardinals: "three hundred and fifty", "twenty-five", "a thousand"
  return t.replace(new RegExp(`\\b(?:an?\\s+(?=hundred|thousand|million))?(?:${NUMWORD})(?:(?:(?<=hundred|thousand|million)\\s+and\\s+|[\\s-]+)(?:${NUMWORD}))*\\b`,'gi'),m=>{
    let total=0,cur=0;
    for(const w of m.toLowerCase().split(/[\s-]+/)){
      if(w==='a'||w==='an'||w==='and')continue;
      const small=SMALL.indexOf(w);
      if(small>=0)cur+=small;else if(TENS[w])cur+=TENS[w];else if(w==='hundred')cur=(cur||1)*100;else if(SCALE[w]){total+=(cur||1)*SCALE[w];cur=0;}
    }
    return String(total+cur);});
}
function parseValues(text){
  const out=[],t=wordsToDigits(text),taken=[];
  const date=/\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b|\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*/gi;
  for(const m of t.matchAll(date)){const mon=MONTHS.indexOf((m[1]||m[4]).toLowerCase()),day=+(m[2]||m[3]);
    out.push({kind:'date',v:Date.UTC(2001,mon,day)/864e5,label:`${MONTHS[mon][0].toUpperCase()+MONTHS[mon].slice(1)} ${day}`,at:m.index});taken.push([m.index,m.index+m[0].length]);}
  for(const m of t.matchAll(/([$€£])?\s?(\d[\d,]*(?:\.\d+)?)(?:\s?(%|percent\b|k\b|m\b))?(?:\s+(dollars?|bucks|usd|euros?|pounds?)\b)?(?:\s+([a-z]+))?/gi)){
    if(taken.some(([a,b])=>m.index<b&&m.index+m[0].length>a))continue;
    let v=parseFloat(m[2].replace(/,/g,''));if(!isFinite(v))continue;const unit=(m[3]||'').toLowerCase();if(unit==='k')v*=1e3;if(unit==='m')v*=1e6;
    const money=!!(m[1]||m[4]),percent=unit==='%'||unit==='percent';
    out.push({kind:money?'money':percent?'percent':'num',v,unit:money||percent?'':(m[5]||'').toLowerCase(),label:`${m[1]||(money?'$':'')}${v.toLocaleString('en-US')}${percent?'%':''}`,at:m.index});}
  return out.sort((a,b)=>a.at-b.at);
}
// Which kind of figure an issue is about: the kind most of its points carry; money, then percent, then date, then count
const KIND_ORDER=['money','percent','date','num'];
const issueKind=list=>{const n=new Map();for(const p of list)for(const k of new Set(parseValues(p.description).map(v=>v.kind)))n.set(k,(n.get(k)||0)+1);
  return [...n].sort((a,b)=>b[1]-a[1]||KIND_ORDER.indexOf(a[0])-KIND_ORDER.indexOf(b[0]))[0]?.[0]||null;};
function convergence(pts,contests,ags){
  // Issues: points joined by "counters" links. Counts of the same thing ("5 burgers", later "3 burgers")
  // are one issue even without a link, since a participant revising their own number is not a counter.
  const root=new Map(pts.map(p=>[p.id,p.id])),find=id=>{while(root.get(id)!==id)id=root.get(id);return id;},join=(a,b)=>root.set(find(a),find(b));
  for(const [x,y] of contests)join(x.id,y.id);
  const groupsOf=()=>{const g=new Map();for(const p of pts){const r=find(p.id);if(!g.has(r))g.set(r,[]);g.get(r).push(p);}return [...g.values()];};
  const byUnit=new Map();
  for(const list of groupsOf()){if(issueKind(list)!=='num')continue;
    const units=list.flatMap(p=>parseValues(p.description).filter(v=>v.kind==='num'&&v.unit).map(v=>v.unit));if(!units.length)continue;
    const unit=units.sort((a,b)=>units.filter(u=>u===b).length-units.filter(u=>u===a).length)[0];
    if(byUnit.has(unit))join(list[0].id,byUnit.get(unit));else byUnit.set(unit,list[0].id);}
  const STOP=new Set(['the','a','an','of','by','on','in','for','to','and','or','at','with','per','is','be','as','from','dollars','dollar']);
  const words=p=>wordsToDigits(p.description).toLowerCase().replace(/\d[\d,.]*(st|nd|rd|th)?\b/g,' ').replace(/[^a-z\s]/g,' ').split(/\s+/).filter(w=>w.length>1&&!STOP.has(w)&&!MONTHS.includes(w.slice(0,3)));
  return groupsOf().map(list=>{
    list.sort((a,b)=>a.origin-b.origin);
    const agreement=ags.find(a=>list.some(p=>p.settledBy===a.id))||null,sides=new Set(list.map(p=>p.side));
    const open=list.filter(p=>!p.closed);
    const outcome=agreement?'agreed':!open.length?'resolved':sides.size>1?'contested':'waiting';
    // Title: a count is "Quantity of burgers"; otherwise the words every point shares, minus the counted things
    const kind=issueKind(list),counted=new Set(list.flatMap(p=>parseValues(p.description).filter(v=>v.kind==='num'&&v.unit).map(v=>v.unit)));
    const shared=words(list[0]).filter(w=>list.every(p=>words(p).includes(w))&&(kind==='num'||!counted.has(w)));
    const title=kind==='num'&&counted.size===1?`Quantity of ${[...counted][0]}`:list.length>1&&shared.length?shared.join(' ').replace(/^./,c=>c.toUpperCase()):list[0].description;
    const issue={points:list,agreement,outcome,title,numeric:false};
    if(!kind)return issue;
    const offers=list.map(p=>({p,val:parseValues(p.description).find(v=>v.kind===kind)})).filter(x=>x.val).map(({p,val})=>({p,side:p.side,turn:p.origin,v:val.v,label:val.label}));
    let settled=null;
    if(agreement&&offers.length){const cands=parseValues(agreement.terms).filter(v=>v.kind===kind),last=offers[offers.length-1];
      settled=cands.find(c=>offers.some(o=>o.v===c.v))||cands.sort((x,y)=>Math.abs(x.v-last.v)-Math.abs(y.v-last.v))[0]||null;}
    // Worth a chart when a figure changed hands or moved: two sides, two different figures, or an agreed figure
    const twoSides=new Set(offers.map(o=>o.side)).size>1;
    if(!offers.length||!(twoSides||new Set(offers.map(o=>o.v)).size>1||settled))return issue;
    const has=s=>offers.some(o=>o.side===s),first=s=>offers.find(o=>o.side===s).v,latest=s=>settled?settled.v:[...offers].reverse().find(o=>o.side===s).v;
    const move=[0,1].map(s=>has(s)?Math.abs(latest(s)-first(s)):0),total=move[0]+move[1];
    if(!twoSides)return {...issue,numeric:true,kind,offers,settled,gap0:null,gapT:null,closed:null,share:null,move,mover:offers[0].side};
    const gap0=Math.abs(first(0)-first(1)),gapT=Math.abs(latest(0)-latest(1));
    return {...issue,numeric:true,kind,offers,settled,gap0,gapT,closed:gap0?Math.max(0,Math.min(1,1-gapT/gap0)):null,share:total?move.map(m=>m/total):null,move};
  }).sort((a,b)=>a.points[0].origin-b.points[0].origin);
}
function renderConvergence(d){
  const issues=convergence(d.pts,d.contests,d.ags),names=d.P.map(shortName),host=$('convergence');
  const OUT={agreed:'Agreed',contested:'Contested',waiting:'Waiting for an answer',resolved:'Resolved'};
  const chip=i=>`<span class="conv-chip is-${i.outcome}">${OUT[i.outcome]}</span>`;
  $('legendA').textContent=names[0];$('legendB').textContent=names[1];
  if(!issues.length){host.innerHTML='<p class="conv-empty">Positions appear here once someone makes a proposal.</p>';return;}
  const unit=(i,x)=>i.kind==='date'?plural(Math.round(x),'day'):i.kind==='money'?'$'+x.toLocaleString('en-US'):i.kind==='percent'?`${num(x)} pts`:x.toLocaleString('en-US');
  const summary=i=>{
    if(i.gap0==null){const o=i.offers,s=i.mover,from=o[0].label,to=i.settled?i.settled.label:o[o.length-1].label;
      return `Only <span class="conv-who party-${s?'b':'a'}">${esc(names[s])}</span> named a figure${from!==to?`, moving from <strong>${esc(from)}</strong> to <strong>${esc(to)}</strong>`:''}. The other side's position was not stated as a number.`;}
    if(!i.gap0)return 'Both sides started from the same figure.';
    const gap=`Gap closed <strong>${Math.round(i.closed*100)}%</strong> <span class="conv-dim">(${unit(i,i.gap0)} apart at first, ${i.gapT?unit(i,i.gapT):'none'} now)</span>`;
    if(!i.share)return gap+'. Neither side has moved.';
    if(Math.abs(i.share[0]-i.share[1])<0.01)return `${gap}. You each made <strong>half</strong> of the movement.`;
    const lead=i.share[0]>=i.share[1]?0:1;
    return `${gap}. <span class="conv-who party-${lead?'b':'a'}">${esc(names[lead])}</span> made <strong>${Math.round(i.share[lead]*100)}%</strong> of the movement.`;};
  const numeric=issues.filter(i=>i.numeric),other=issues.filter(i=>!i.numeric);
  host.innerHTML=
    (numeric.length?`<div class="conv-grid">${numeric.map((i,k)=>`<article class="conv-panel"><header><h3>${esc(i.title)}</h3>${chip(i)}</header><svg class="conv-svg" data-issue="${k}" viewBox="0 0 520 200" role="img" aria-label="${esc(i.title)}: positions over time"></svg><p class="conv-summary">${summary(i)}</p></article>`).join('')}</div>`:'')+
    (other.length?`<div class="conv-other"><h3>Not on a numeric scale</h3><ul>${other.map(i=>`<li><div class="conv-steps">${i.points.map(p=>`<button class="conv-step party-${p.side?'b':'a'}${p.closed?' closed':''}" data-evidence="point:${esc(p.id)}"><span class="conv-dot"></span>${esc(p.description)}<span class="conv-dim">turn ${p.origin+1}</span></button>`).join('<span class="conv-arrow" aria-hidden="true">→</span>')}</div>${chip(i)}</li>`).join('')}</ul></div>`:'');
  // Draw each scale: turns left to right, the value up the side, one stepped line per person
  host.insertAdjacentHTML('beforeend','<div class="conv-tip" role="tooltip" hidden></div>');
  host.querySelectorAll('.conv-svg').forEach(svg=>{
    const i=numeric[+svg.dataset.issue],W=520,H=206,L=64,R=92,T=26,B=36;
    // The whole conversation runs along the bottom, turn 1 to the last turn, so every chart shares one time scale
    const last=Math.max(1,d.n-1,...i.offers.map(o=>o.turn),i.agreement?.origin??0),X=t=>L+t/last*(W-L-R);
    const end=i.agreement?Math.max(i.agreement.origin,i.offers[i.offers.length-1].turn):last;
    const vals=[...i.offers.map(o=>o.v),...(i.settled?[i.settled.v]:[])],lo=Math.min(...vals),hi=Math.max(...vals),pad=(hi-lo||1)*0.16,Y=v=>T+(hi+pad-v)/((hi-lo||1)+2*pad)*(H-T-B);
    // Value gridlines, labeled with the wording used in the conversation
    const ticks=new Map();for(const o of i.offers)ticks.set(o.v,o.label);if(i.settled)ticks.set(i.settled.v,i.settled.label);
    let lastY=-99;for(const [v,label] of [...ticks].sort((a,b)=>b[0]-a[0])){const y=Y(v);el('line',{x1:L,x2:W-R,y1:y,y2:y,class:'cv-grid'},svg);if(y-lastY>=13){el('text',{x:L-10,y:y+4,'text-anchor':'end',class:'cv-tick'},svg).textContent=label;lastY=y;}}
    // Turn axis: a tick for every turn, numbered as often as there is room
    const axisY=H-B+8,every=Math.max(1,Math.ceil(22/((W-L-R)/last)));
    el('line',{x1:L,x2:W-R,y1:axisY,y2:axisY,class:'cv-axis'},svg);
    for(let t=0;t<=last;t++){const x=X(t),labeled=t%every===0||t===last;el('line',{x1:x,x2:x,y1:axisY,y2:axisY+(labeled?5:3),class:'cv-axis'},svg);
      if(labeled&&!(t!==last&&last-t<every))el('text',{x,y:axisY+18,'text-anchor':'middle',class:'cv-tick'},svg).textContent=t+1;}
    el('text',{x:L-10,y:axisY+18,'text-anchor':'end',class:'cv-tick cv-axis-name'},svg).textContent='Turn';
    const turns=[...new Set([...i.offers.map(o=>o.turn),end])].sort((a,b)=>a-b);
    const pos=(s,t)=>{let v=null;for(const o of i.offers)if(o.side===s&&o.turn<=t)v=o.v;return v;};
    // The gap between the two positions, shaded from the moment both have spoken
    const both=turns.filter(t=>pos(0,t)!=null&&pos(1,t)!=null);
    if(both.length){const top=[],bot=[];both.forEach((t,k)=>{const nx=k<both.length-1?X(both[k+1]):X(end);top.push(`${X(t)},${Y(pos(0,t))}`,`${nx},${Y(pos(0,t))}`);bot.push(`${X(t)},${Y(pos(1,t))}`,`${nx},${Y(pos(1,t))}`);});
      el('polygon',{points:[...top,...bot.reverse()].join(' '),class:`cv-gap is-${i.outcome}`},svg);}
    for(const s of [0,1]){const mine=i.offers.filter(o=>o.side===s);if(!mine.length)continue;
      let path=`M${X(mine[0].turn)},${Y(mine[0].v)}`;for(let k=1;k<mine.length;k++)path+=`H${X(mine[k].turn)}V${Y(mine[k].v)}`;
      path+=`H${X(end)}`;if(i.settled)path+=`V${Y(i.settled.v)}`;
      el('path',{d:path,class:`cv-line party-${s?'b':'a'}`},svg);
      if(!i.settled){const lastOffer=mine[mine.length-1];el('text',{x:X(end)+10,y:Y(lastOffer.v)+4,class:`cv-name party-${s?'b':'a'}`},svg).textContent=names[s];}}
    for(const o of i.offers){const g=el('g',{class:`cv-offer party-${o.side?'b':'a'}${o.p.needs_review?' unsure':''}`,transform:`translate(${X(o.turn)},${Y(o.v)})`,tabindex:0,role:'button','data-evidence':`point:${o.p.id}`,'data-tip':`point:${o.p.id}`,'aria-label':`${names[o.side]}, turn ${o.turn+1}: ${o.p.description}`},svg);
      el('circle',{r:6},g);if(o.p.needs_review)el('text',{y:-11,'text-anchor':'middle',class:'cv-value'},g).textContent=o.label+' ?';}
    if(i.settled){const g=el('g',{class:'cv-agreed',transform:`translate(${X(end)},${Y(i.settled.v)})`,tabindex:0,role:'button','data-evidence':`agreement:${i.agreement.id}`,'data-tip':`agreement:${i.agreement.id}`,'aria-label':`Agreed at turn ${i.agreement.origin+1}: ${i.agreement.terms}`},svg);
      el('path',{d:'M0,-8 L8,0 L0,8 L-8,0 Z'},g);el('text',{x:14,y:4,class:'cv-value'},g).textContent=`Agreed · ${i.settled.label}`;}
  });
}
// Hovering or focusing a dot shows what was actually said there; clicking still opens the full evidence
function convTip(target){
  const host=$('convergence'),tip=host.querySelector('.conv-tip');if(!tip)return;
  if(!target){tip.hidden=true;return;}
  const [type,id]=target.dataset.tip.split(':'),rec=findRecord(type,id);if(!rec){tip.hidden=true;return;}
  const u=session.utterances||[],turn=new Map(u.map((x,k)=>[x.id,k]));
  const said=u.filter(x=>(rec.evidence_ids||[]).includes(x.id));
  const head=type==='point'?`${esc(shortName(rec.speaker))} · ${esc(rec.description)}`:`Agreed · ${esc(rec.terms)}`;
  tip.innerHTML=`<p class="conv-tip-head">${head}</p>`+said.map(x=>`<blockquote class="party-${x.speaker===session.participants[1]?'b':'a'}"><span class="conv-tip-who">${esc(shortName(x.speaker))} · turn ${turn.get(x.id)+1}</span>“${esc(x.text)}”</blockquote>`).join('')+`<p class="conv-tip-foot">Click for the conversation around it</p>`;
  tip.hidden=false;
  const hb=host.getBoundingClientRect(),tb=target.getBoundingClientRect(),w=tip.offsetWidth,h=tip.offsetHeight;
  let left=tb.left+tb.width/2-hb.left-w/2,top=tb.top-hb.top-h-12;
  left=Math.max(4,Math.min(left,hb.width-w-4));if(top<4)top=tb.bottom-hb.top+12;
  tip.style.left=`${left}px`;tip.style.top=`${top}px`;
}
$('convergence').addEventListener('pointerover',e=>convTip(e.target.closest?.('[data-tip]')));
$('convergence').addEventListener('pointerleave',()=>convTip(null));
$('convergence').addEventListener('focusin',e=>convTip(e.target.closest?.('[data-tip]')));
$('convergence').addEventListener('focusout',()=>convTip(null));
$('convergence').addEventListener('click',()=>convTip(null));$('convergence').addEventListener('keydown',e=>{const t=e.target.closest?.('[data-evidence]');if(t&&t.tagName!=='BUTTON'&&(e.key==='Enter'||e.key===' ')){e.preventDefault();t.dispatchEvent(new MouseEvent('click',{bubbles:true}));}});
setView(view);

/* ---------- Entrance: check the microphone before recording ---------- */
let test=null;
async function testAudio(){if(openingContinue){const resume=openingContinue;openingContinue=null;resume();return;}if(automaticAudio()&&!session.voices_ready){stopTest();await start();return;}if(test){stopTest();return;}const input=$('microphone').value;const stream=await navigator.mediaDevices.getUserMedia({audio:{...(input?{deviceId:{exact:input}}:{}),channelCount:1,echoCancellation:true,noiseSuppression:true}});const ctx=new AudioContext(),meter=ctx.createAnalyser(),buf=new Float32Array(1024);meter.fftSize=1024;ctx.createMediaStreamSource(stream).connect(meter);test={stream,ctx,heard:0,t0:performance.now()};$('testAudio').textContent='Stop test';await devices();
  const tick=()=>{if(!test)return;meter.getFloatTimeDomainData(buf);const level=Math.min(1,Math.sqrt(Math.sqrt(buf.reduce((n,x)=>n+x*x,0)/buf.length))*2.2);$('meterLevel').style.transform=`scaleX(${level})`;if(level>.35&&++test.heard>8)$('entrance').classList.add('tested');$('testStatus').textContent=test.heard>8?'Your microphone is picking you up.':performance.now()-test.t0>4000?'Nothing heard yet. Try another microphone or move closer.':'Say something…';test.raf=requestAnimationFrame(tick);};tick();}
function stopTest(){if(!test)return;cancelAnimationFrame(test.raf);test.stream.getTracks().forEach(t=>t.stop());test.ctx.close();test=null;$('testAudio').textContent=$('entrance').classList.contains('tested')?'Test again':'Test your audio';$('meterLevel').style.transform='scaleX(0)';}
$('testAudio').onclick=guard(testAudio);
$('entranceRecord').onclick=guard(async()=>{stopTest();await start();});
$('entranceMic').onchange=()=>{$('microphone').value=$('entranceMic').value;stopTest();};
$('microphone').addEventListener('change',()=>{$('entranceMic').value=$('microphone').value;});

/* ---------- Transcript drawer ---------- */
function showTranscript(open){$('transcript').classList.toggle('open',open);$('transcriptToggle').setAttribute('aria-expanded',String(open));if(open){const list=$('utterances');list.scrollTop=list.scrollHeight;}}
$('transcriptToggle').onclick=()=>showTranscript(!$('transcript').classList.contains('open'));
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!document.querySelector('dialog[open]'))showTranscript(false);});

/* ---------- Theme: the viewer's choice is kept in this browser; until then the page follows the system ---------- */
function themeLabel(){const dark=document.documentElement.dataset.theme==='dark';$('themeToggle').setAttribute('aria-label',dark?'Switch to light theme':'Switch to dark theme');$('themeToggle').title=dark?'Light theme':'Dark theme';}
$('themeToggle').onclick=()=>{const next=document.documentElement.dataset.theme==='dark'?'light':'dark';document.documentElement.dataset.theme=next;try{localStorage.setItem('common-ground-theme',next);}catch{}themeLabel();};
matchMedia('(prefers-color-scheme: dark)').addEventListener('change',e=>{let saved;try{saved=localStorage.getItem('common-ground-theme');}catch{}if(!saved){document.documentElement.dataset.theme=e.matches?'dark':'light';themeLabel();}});
themeLabel();
$('heroThreads').innerHTML=threadsSVG(Array.from({length:150},(_,i)=>({side:i%2,kind:i%9?'':'raised'})));

// ---------- End of session: one combined, copyable recap ----------
// It re-renders with each refresh, so turns still being analyzed when recording ends appear as they land.
const nameRole=s=>{const [,n,r]=String(s).match(/^(.*?)\s*(?:\((.*)\))?\s*$/);return [n||String(s),r||''];};
function recapData(){
  const order=new Map((session.utterances||[]).map((u,i)=>[u.id,i])),at=id=>order.get(id)??Infinity;
  const raised=p=>Math.min(...(p.evidence_ids||[]).map(at)),settled=a=>Math.max(-1,...(a.evidence_ids||[]).map(id=>order.get(id)??-1));
  const ledger=ledgerView(),points=ledger.points.slice().sort((a,b)=>raised(a)-raised(b));
  const agreements=ledger.agreements.slice().sort((a,b)=>settled(a)-settled(b));
  const {replies,settles}=issueLinks(points,agreements),agreed=new Set([...settles.values()].flat());
  const P=session.participants,side=p=>p.speaker===P[1]?1:0,byId=new Map(points.map(p=>[p.id,p]));
  const open=points.filter(p=>!agreed.has(p.id)&&p.status!=='addressed'),openIds=new Set(open.map(p=>p.id));
  const contested=new Set(replies.flatMap(([a,b])=>openIds.has(a)&&openIds.has(b)&&side(byId.get(a))!==side(byId.get(b))?[a,b]:[]));
  return {agreements,open,contested,sides:[0,1].map(i=>open.filter(p=>side(p)===i))};
}
function renderRecap(){
  const d=recapData(),all=session.utterances||[],n=d.agreements.length,o=d.open.length,last=all[all.length-1];
  const min=Math.round(Math.max(0,...all.map(u=>u.end_ms||0))/60000);
  $('recapKicker').textContent=`Session ended · ${all.length} turn${all.length===1?'':'s'} · ${min<1?'under a minute':`${min} min`}`;
  // Ending a recording leaves the last segment to upload, transcribe and analyze (often 10-20 s). Until that is
  // done the recap would show "No agreements" and an empty table, so it shows what is happening instead.
  const untranscribed=!!session.live_audio?.pending||(session.audio_segments||[]).some(s=>!s.transcribed),analyzing=session.final_review_pending||session.status==='processing'||(last&&session.processed_through!==last.id);
  const stage=sending||untranscribed?0:analyzing?1:null,pending=stage!=null&&session.status!=='error';
  const next=(label,act)=>`<button type="button" class="recap-next" data-recap="${act}">${label}</button>`;
  let body,foot;
  if(pending){
    const steps=['Sending the end of the recording','Transcribing and updating the ledger','Writing your recap'];
    body=`<div class="recap-wait" role="status" aria-live="polite"><span class="spinner" aria-hidden="true"></span><h2 id="recapHeading">Finishing up…</h2>`+
      `<p class="recap-lede">Hold on while the last part of the conversation is processed. The recap appears here as soon as the saved audio and analysis finish.</p>`+
      `<ol class="recap-progress">${steps.map((t,k)=>`<li class="${k<stage?'done':k===stage?'now':''}"><span class="step-mark" aria-hidden="true"></span>${t}${k===stage?'<span class="sr-only"> (in progress)</span>':k<stage?'<span class="sr-only"> (done)</span>':''}</li>`).join('')}</ol></div>`;
    foot=`<button type="button" class="link" data-recap="resume">Ended by mistake? Resume recording</button><button type="button" class="recap-next" disabled>Please wait…</button>`;
  }else{
    const incomplete=session.status==='error'||!$('recovery').hidden;
    const col=(items,i)=>{const [name,role]=nameRole(session.participants[i]);return `<section class="recap-side"><h4>${esc(name)}${role?` <span class="side-role">${esc(role)}</span>`:''}</h4>`+
      (items.length?`<ul class="recap-list">${items.map((p,j)=>{const c=d.contested.has(p.id);return `<li style="--i:${j}"${c?' class="is-contested"':''}><span class="open-dot" aria-hidden="true"></span><span>${esc(p.description)}${c?' <span class="status">Contested</span>':''}</span></li>`;}).join('')}</ul>`:'<p class="recap-none">Nothing open</p>')+'</section>';};
    body=`<h2 id="recapHeading">Conversation summary</h2>`+
      (incomplete?'<p class="recap-note" role="alert">This summary is incomplete. Close it and retry the saved audio or analysis before copying.</p>':'')+
      `<section class="recap-section"><h3>Agreed <span class="recap-n">${n}</span></h3>`+
      (n?`<ol class="recap-list recap-agreed">${d.agreements.map((a,i)=>`<li style="--i:${i}"><span class="tick" aria-hidden="true">✓</span><span>${esc(a.terms)}${a.completed?' (completed)':''}</span></li>`).join('')}</ol>`:'<p class="recap-none">No agreements recorded.</p>')+'</section>'+
      `<section class="recap-section"><h3>Still on the table <span class="recap-n open">${o}</span></h3>`+
      (o?`<div class="recap-sides">${col(d.sides[0],0)}${col(d.sides[1],1)}</div>`:'<p class="recap-none">No individual proposals remain open. Check Agreed for the terms both people accepted.</p>')+'</section>'+
      '<section class="recap-section"><button type="button" class="secondary" data-recap="analysis">View analysis →</button></section>';
    foot=`<button type="button" class="link" data-recap="resume">Resume recording</button><div class="recap-actions"><button type="button" class="secondary" data-recap="copy"${incomplete?' disabled':''}>Copy summary</button>${next('Back to the board','close')}</div>`;
  }
  // Only redraw when something changed, so the entrance animation does not replay on every refresh
  if($('recapBody').dataset.html!==body+foot){$('recapBody').dataset.html=body+foot;$('recapBody').innerHTML=body;$('recapFoot').innerHTML=foot;}
}
function recapText(){
  const d=recapData(),out=[`Common Ground · ${session.participants.join(' & ')}`,'','Agreed',...(d.agreements.length?d.agreements.map(a=>`- ${a.terms}${a.completed?' (completed)':''}`):['- Nothing yet']),'','Still on the table'];
  [0,1].forEach(i=>{if(d.sides[i].length)out.push(nameRole(session.participants[i])[0],...d.sides[i].map(p=>`- ${p.description}${d.contested.has(p.id)?' (contested)':''}`));});
  if(!d.open.length)out.push('- Nothing');
  return out.join('\n');
}
function openRecap(){if(!session)return;$('recapBody').dataset.html='';renderRecap();if(!$('recap').open)$('recap').showModal();$('recapFoot').querySelector('.recap-next')?.focus();}
$('openRecap').onclick=()=>openRecap(0);
$('closeRecap').onclick=()=>$('recap').close();
$('recap').addEventListener('click',guard(async e=>{
  if(e.target===$('recap')){$('recap').close();return;}
  const b=e.target.closest('[data-recap]');if(!b)return;const act=b.dataset.recap;
  if(act==='close')$('recap').close();
  else if(act==='analysis'){$('recap').close();setView('analysis');}
  else if(act==='copy'){await navigator.clipboard.writeText(recapText());b.textContent='Copied';setTimeout(()=>{b.textContent='Copy summary';},1800);}
  else if(act==='resume'){$('recap').close();await start();}
}));



/* Opening introductions are part of the same durable conversation recording. */
function showPipelineInfo(){const kind=$('audioPipeline').value;$('audioPipelineInfo').textContent=pipelineConfig[kind]?.problem||(kind==='manual'?'Select speakers during recording.':'Test each speaker’s voice before opening the conversation.');}
$('audioPipeline').onchange=showPipelineInfo;
async function recordOpeningIntroductions(){
  const targetId=session.id,names=[...session.participants];
  const meter=audioContext.createAnalyser(),buf=new Float32Array(1024);meter.fftSize=1024;source.connect(meter);
  let meterFrame;
  const tick=()=>{meter.getFloatTimeDomainData(buf);const level=Math.min(1,Math.sqrt(Math.sqrt(buf.reduce((n,x)=>n+x*x,0)/buf.length))*2.2);$('meterLevel').style.transform=`scaleX(${level})`;meterFrame=requestAnimationFrame(tick);};
  tick();
  try{
    for(let index=0;index<2;index++){
      checkOpeningCancelled();
      openingPrompt=`${personName(names[index])}: read your script aloud, then finish the test.`;
      openingAction=index===0?'Finish person 1 test':'Finish test and start conversation';
      $('voiceStatus').textContent=openingPrompt;
      $('voiceScript').textContent=`“${voiceIntroduction(names[index])}”`;
      $('testAudio').textContent=openingAction;
      $('testStatus').textContent='Read the whole line clearly. Record at least 5 seconds; the other person stays quiet.';
      await waitForVoiceSample();
      openingIndex=index===0?1:null;
      await rotate();
      if(index===0){
        // Keep the meter live, but save no waiting-room audio in the second sample.
        source.disconnect(worklet);
        openingPrompt=`Next: ${personName(names[1])}. Read this line when you start the test.`;
        $('voiceStatus').textContent=openingPrompt;
        $('voiceScript').textContent=`“${voiceIntroduction(names[1])}”`;
        openingAction='Test person 2 audio';$('testAudio').textContent=openingAction;$('testAudio').disabled=false;
        $('testStatus').textContent='Person 1 recorded. Person 2 can start when ready.';
        await waitForNextVoiceSample();
        checkOpeningCancelled();
        $('testAudio').disabled=true;source.connect(worklet);
      }
    }
    openingAction='Saving voices…';$('testAudio').textContent=openingAction;$('testAudio').disabled=true;
    openingPrompt='Saving both voices…';$('voiceStatus').textContent=openingPrompt;
    while(sending){checkOpeningCancelled();await new Promise(resolve=>setTimeout(resolve,50));}
    checkOpeningCancelled();
    await uploadPending();
    if(!session.voices_ready)throw Error('Voice setup could not finish. Check the error and test both speakers again.');
    $('testStatus').textContent='Both speakers are ready.';
  }finally{cancelAnimationFrame(meterFrame);source.disconnect(meter);$('meterLevel').style.transform='scaleX(0)';}
}

function waitForVoiceSample(){
  return new Promise((resolve,reject)=>{
    let timer,finished=false;
    const signal=openingAbort?.signal;
    const cleanup=()=>{clearInterval(timer);signal?.removeEventListener('abort',cancel);openingContinue=null;openingCancel=null;controls();};
    const cancel=()=>{if(finished)return;finished=true;cleanup();reject(cancelledVoiceSetup());};
    const finish=()=>{if(finished)return;finished=true;cleanup();$('testAudio').disabled=true;resolve();};
    signal?.addEventListener('abort',cancel,{once:true});
    openingCancel=()=>openingAbort?.abort();
    if(signal?.aborted){cancel();return;}
    controls();
    const tick=()=>{
      if(!recording){finished=true;cleanup();reject(Error('Speaker test was interrupted.'));return;}
      const seconds=group.samples/group.rate;
      if(seconds>=5&&!openingContinue){openingContinue=finish;$('testAudio').disabled=false;$('testStatus').textContent='Finish whenever you have read the whole script.';}
      // Bound the reference to the server’s 10-second limit, allowing one PCM block in flight.
      if(seconds>=9)finish();
    };
    timer=setInterval(tick,100);tick();
  });
}

function waitForNextVoiceSample(){
  return new Promise((resolve,reject)=>{
    const signal=openingAbort?.signal;
    const cleanup=()=>{signal?.removeEventListener('abort',cancel);openingCancel=null;openingContinue=null;controls();};
    const cancel=()=>{cleanup();reject(cancelledVoiceSetup());};
    signal?.addEventListener('abort',cancel,{once:true});
    openingCancel=()=>openingAbort?.abort();
    if(signal?.aborted){cancel();return;}
    openingContinue=()=>{cleanup();resolve();};
    controls();
  });
}

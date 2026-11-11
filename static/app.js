'use strict';
const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const time = ms => { const sec=Math.floor((ms||0)/1000);return `${Math.floor(sec/60)}:${String(sec%60).padStart(2,'0')}`; };
const uid = () => crypto.randomUUID();
let pipelineConfig={};
let openingIndex=null, openingPrompt='';
let session=null, selected=0, recording=false, busy=false, stream, audioContext, worklet, source, silentGain, interval;
let group=null, chunkIndex=0, writeChain=Promise.resolve(), flushToken=0, flushWaiters=new Map(), sending=false, correctionTarget, evidenceIds=[];
const dbReady = new Promise((resolve,reject)=>{const r=indexedDB.open('common-ground-audio',1);r.onupgradeneeded=()=>{r.result.createObjectStore('chunks',{keyPath:'id'});r.result.createObjectStore('pending',{keyPath:'id'});};r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);});
async function dbOp(store,action,value){const db=await dbReady;return new Promise((resolve,reject)=>{const tx=db.transaction(store,action==='getAll'?'readonly':'readwrite');const req=tx.objectStore(store)[action](...(value===undefined?[]:[value]));tx.oncomplete=()=>resolve(req.result);tx.onerror=()=>reject(tx.error);});}
async function api(path,options={}){const res=await fetch(path,{...options,headers:options.body instanceof FormData?{}:{'Content-Type':'application/json',...options.headers}});if(!res.ok){let message=await res.text();try{const v=JSON.parse(message);message=typeof v.detail==='string'?v.detail:JSON.stringify(v.detail||v);}catch{}throw Error(message||`Request failed (${res.status})`);}return res.status===204?null:res.json();}
function fail(error){const box=session?$('error'):$('globalError');box.textContent=error.message||String(error);box.hidden=false;console.error(error);}
function clearError(){$('error').hidden=true;$('globalError').hidden=true;}
const guard = fn => async(...args)=>{try{await fn(...args);}catch(e){fail(e);}};
function speakerName(){return session.participants[selected];}
function automaticAudio(){return session && session.audio_pipeline && session.audio_pipeline!=='manual';}
function configureVoiceControls(){
  const auto=automaticAudio();$('automaticVoices').hidden=!auto;document.querySelector('.entrance-hint').textContent=auto?'Start with each person saying their name and role. The conversation then continues without selecting speakers.':'Tap a name at the top of its column when that person starts speaking, or press 1 or 2.';
  const problem=pipelineConfig[session.audio_pipeline]?.problem;
  $('voiceStatus').textContent=problem||openingPrompt||(session.voices_ready?'Speakers detected automatically':recording?'Saving opening introductions · continue recording':'Start recording. Each person will introduce their name and role in turn.');
  if(auto)$('record').disabled=busy||!!problem;$('entranceRecord').disabled=busy||(auto&&!!problem);
}

function lastEnd(){return Math.max(0,...(session?.utterances||[]).map(u=>u.end_ms||0));}
function setSpeakerButtons(){for(let i=0;i<2;i++){const b=$(`speaker${i}`);b.title=automaticAudio()?'Speakers detected automatically':`Tap when ${personName(session.participants[i])} starts speaking (or press ${i+1})`;b.classList.toggle('selected',!automaticAudio()&&selected===i);b.setAttribute('aria-pressed',String(!automaticAudio()&&selected===i));b.disabled=busy||automaticAudio();}}
// Where a session is: 'entrance' before recording starts, 'live' during the negotiation, 'ended' after End recording.
// Kept in this browser; a session reopened without one counts as ended if it has turns, so its map and analysis show.
const stageKey=id=>`common-ground-stage:${id}`;
function stage(){if(!session)return 'entrance';let s;try{s=localStorage.getItem(stageKey(session.id));}catch{}const turns=(session.utterances||[]).length;if(!s)return turns?'ended':'entrance';return s==='entrance'&&turns?'live':s;}
function setStage(s){try{localStorage.setItem(stageKey(session.id),s);}catch{}}
function controls(){setSpeakerButtons();const st=stage();if(automaticAudio())delete document.body.dataset.speaker;else document.body.dataset.speaker=selected;document.body.dataset.stage=st;document.body.toggleAttribute('data-recording',recording);if(st!=='ended'&&view!=='ledger')setView('ledger');$('record').hidden=recording;$('record').textContent=st==='live'?'Resume recording':'Start recording';$('pause').hidden=!recording;$('end').hidden=!(recording||st==='live');$('microphone').disabled=recording;$('record').disabled=busy;$('pause').disabled=busy;$('end').disabled=busy;$('captureStatus').textContent=recording?'Recording':{live:'Paused',ended:'Session ended'}[st]||'Not recording yet';$('recordDot').classList.toggle('recording',recording);configureVoiceControls();}
async function load(id){if(recording)await stop();stopTest();$('entrance').classList.remove('tested');session=await api(`/api/sessions/${encodeURIComponent(id)}`);localStorage.setItem('common-ground-session',session.id);$('setup').hidden=true;$('workspace').hidden=false;selected=0;$('textSpeaker').innerHTML=session.participants.map(name=>`<option>${esc(name)}</option>`).join('');resetTranscriptPreview();render();await checkRecovery();}
function render(){if(!session)return;$('sessionTitle').textContent=session.participants.join(' & ');controls();const order=new Map((session.utterances||[]).map((u,i)=>[u.id,i])),raisedAt=p=>Math.min(...(p.evidence_ids||[]).map(id=>order.get(id)??Infinity)),settledAt=a=>Math.max(-1,...(a.evidence_ids||[]).map(id=>order.get(id)??-1));const points=(session.points||[]).slice().sort((a,b)=>raisedAt(a)-raisedAt(b));const agreements=(session.agreements||[]).filter(a=>a.status!=='withdrawn').sort((a,b)=>settledAt(b)-settledAt(a));renderIssues(points,agreements);$('agreementCount').textContent=agreements.length;$('agreementCount').dataset.n=agreements.length;$('agreements').innerHTML=agreements.map(agreementHTML).join('')||'<div class="empty">Terms you both explicitly accept appear here.</div>';renderTranscript();renderAnalysis();if($('recap').open)renderRecap();const st=session.status||'idle';document.querySelector('.pulse').dataset.state=session.last_error?'error':st;$('analysisStatus').textContent=`${st==='idle'?'Up to date':st[0].toUpperCase()+st.slice(1)}${session.processed_through?`, analyzed through turn ${String(session.processed_through).replace(/^u/,'')}`:', no analysis yet'}`;$('retry').hidden=!session.last_error;if(session.last_error){$('error').textContent=session.last_error;$('error').hidden=false;}else{$('error').textContent='';$('error').hidden=true;}}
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
function issueHTML(p,n,state){const label=ISSUE[state],flags=reviewHTML(p);return `<article class="issue is-${esc(state)}"><span class="num">${n}</span><div class="issue-body"><button class="point-text" data-evidence="point:${esc(p.id)}" title="View evidence">${esc(p.description)}</button>${label||flags?`<div class="point-meta">${label?`<span class="status">${label}</span>`:''}${flags}</div>`:''}</div>${rowMenu('point',p.id)}</article>`;}
// One hairline per turn, running from the speaker's side to where the sides meet. Golden-ratio spacing keeps
// earlier threads exactly where they were as new turns arrive, so nothing on screen moves.
function threadsSVG(lines){const seen=[0,0];return lines.map(({side,kind})=>{const s=(++seen[side]*.618034%1)*920,x=s<600?0:s-600,y=s<600?600-s:0;return `<line x1="${(side?1000-x:x).toFixed(1)}" y1="${y.toFixed(1)}" x2="500" y2="600" class="thread ${side?'t-b':'t-a'} ${kind||''}"/>`;}).join('');}
function renderTranscript(){
  const list=$('utterances'),all=session.utterances||[];
  const key=JSON.stringify([session.id,all]);
  if(list.dataset.transcriptKey!==key){
    list.innerHTML=all.map((u,i)=>utteranceHTML(u,all[i-1]?.speaker===u.speaker)).join('')||'<div class="conversation-empty">Your conversation will appear here.<br><span>Start recording or import a transcript under Tools.</span></div>';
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
function rowMenu(type,id){return `<details class="row-menu"><summary aria-label="More options" title="More options"><svg class="ico"><use href="#i-more"/></svg></summary><div class="menu"><button data-evidence="${type}:${esc(id)}">View evidence</button><button data-correct="${type}:${esc(id)}">${type==='point'?'Correct this point':'Correct these terms'}</button></div></details>`;}
function agreementHTML(a){const flags=reviewHTML(a);return `<article class="agreement"><span class="num" aria-hidden="true">✓</span><div class="issue-body"><button class="point-text" data-evidence="agreement:${esc(a.id)}" title="View evidence">${esc(a.terms)}</button>${flags?`<div class="point-meta">${flags}</div>`:''}</div>${rowMenu('agreement',a.id)}</article>`;}
function utteranceHTML(u,continued=false){const side=u.speaker===session.participants[1]?'right':'left';return `<article class="utterance message-${side}${continued?' continued':''}"><div class="meta"><strong>${esc(shortName(u.speaker))}</strong><span>${time(u.start_ms)}</span></div><div class="message-bubble"><p>${esc(u.text)}</p></div><details class="message-details"><summary>Details</summary><div class="meta">${esc(u.id)} · ${time(u.start_ms)}–${time(u.end_ms)}</div>${u.audio_file?`<audio controls preload="none" src="/api/sessions/${encodeURIComponent(session.id)}/audio/${encodeURIComponent(u.audio_file)}"></audio>`:''}<button class="link" data-correct="utterance:${esc(u.id)}">Edit text or speaker</button></details></article>`;}

function findRecord(type,id){return (type==='point'?session.points:type==='agreement'?session.agreements:session.utterances)?.find(x=>x.id===id);}
function evidence(type,id){const record=findRecord(type,id);if(!record)return;evidenceIds=[...new Set([...(record.evidence_ids||[]),...(record.response_ids||[])])];$('evidenceTitle').textContent=record.description||record.terms||'Evidence';const rows=(session.utterances||[]).filter(u=>evidenceIds.includes(u.id));$('evidenceContent').innerHTML=rows.map(u=>utteranceHTML(u)).join('')||'<p>No supporting transcript evidence has been attached.</p>';if(type==='point'&&record.status==='unaddressed')$('evidenceContent').insertAdjacentHTML('beforeend',`<p class="muted">No addressing response identified through ${esc(session.processed_through||'the current analyzed transcript')}.</p>`);$('evidenceDialog').showModal();}
function correct(type,id){const r=findRecord(type,id);if(!r)return;correctionTarget={type,id};$('correctionText').value=r.description||r.terms||r.text||'';$('correctionStatusLabel').hidden=type==='utterance';$('correctionSpeakerLabel').hidden=type!=='utterance';const statuses=type==='point'?['unaddressed','partially_addressed','addressed']:['current','withdrawn'];$('correctionStatus').innerHTML=statuses.map(s=>`<option value="${s}">${s.replaceAll('_',' ')}</option>`).join('');$('correctionStatus').value=r.status;$('correctionSpeaker').innerHTML=session.participants.map(s=>`<option>${esc(s)}</option>`).join('');$('correctionSpeaker').value=r.speaker;$('correctionDialog').showModal();}
function wav(parts,rate){const samples=parts.reduce((n,p)=>n+p.length,0);const buffer=new ArrayBuffer(44+samples*2),view=new DataView(buffer);const str=(at,s)=>{for(let i=0;i<s.length;i++)view.setUint8(at+i,s.charCodeAt(i));};str(0,'RIFF');view.setUint32(4,36+samples*2,true);str(8,'WAVE');str(12,'fmt ');view.setUint32(16,16,true);view.setUint16(20,1,true);view.setUint16(22,1,true);view.setUint32(24,rate,true);view.setUint32(28,rate*2,true);view.setUint16(32,2,true);view.setUint16(34,16,true);str(36,'data');view.setUint32(40,samples*2,true);let at=44;for(const part of parts)for(const sample of part){const x=Math.max(-1,Math.min(1,sample));view.setInt16(at,x<0?x*32768:x*32767,true);at+=2;}return new Blob([buffer],{type:'audio/wav'});}
function newGroup(start){group={id:uid(),sessionId:session.id,speaker:automaticAudio()?'':speakerName(),intro_index:openingIndex,start_ms:start,rate:audioContext.sampleRate,samples:0};chunkIndex=0;}
async function pendingFromChunks(chunks){if(!chunks.length)return;chunks.sort((a,b)=>a.index-b.index);const first=chunks[0];const count=chunks.reduce((n,c)=>n+c.pcm.length,0);const pending={id:first.groupId,sessionId:first.sessionId,speaker:first.speaker,start_ms:first.start_ms,end_ms:first.start_ms+Math.round(count*1000/first.rate),intro_index:first.intro_index,blob:wav(chunks.map(c=>c.pcm),first.rate)};await dbOp('pending','put',pending);for(const c of chunks)await dbOp('chunks','delete',c.id);return pending;}
async function rotate(nextSpeaker=selected){if(!worklet)return;const oldGroup={...group};const token=++flushToken;await new Promise((resolve,reject)=>{const timer=setTimeout(()=>{flushWaiters.delete(token);reject(Error('Audio capture did not acknowledge a segment boundary. Pause recording and retry.'));},4000);flushWaiters.set(token,()=>{clearTimeout(timer);const next=group.start_ms+Math.round(group.samples*1000/group.rate);selected=nextSpeaker;newGroup(next);resolve();});worklet.port.postMessage({type:'flush',token});});await writeChain;const chunks=(await dbOp('chunks','getAll')).filter(c=>c.groupId===oldGroup.id);const pending=await pendingFromChunks(chunks);void uploadPending();return pending;}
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
  const targetSession=session.id;sending=true;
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
      await api(`/api/sessions/${encodeURIComponent(item.sessionId)}/audio`,{method:'POST',body:form});
      await dbOp('pending','delete',item.id);
    }
    $('savedStatus').textContent='Saved audio uploaded to the server.';
  }catch(e){$('savedStatus').textContent='Audio retained in this browser · upload needs retry';fail(e);}
  finally{sending=false;await checkRecovery();}
}
async function checkRecovery(){const chunks=await dbOp('chunks','getAll'),pending=await dbOp('pending','getAll');const has=chunks.some(c=>c.sessionId===session?.id&&c.groupId!==group?.id)||pending.some(p=>p.sessionId===session?.id);$('recovery').hidden=!has;}
async function devices(){if(!navigator.mediaDevices){throw Error('Microphone capture requires localhost or a secure browser connection.');}const existing=$('microphone').value;const list=await navigator.mediaDevices.enumerateDevices();$('microphone').innerHTML='<option value="">Default microphone</option>'+list.filter(d=>d.kind==='audioinput').map((d,i)=>`<option value="${esc(d.deviceId)}">${esc(d.label||`Microphone ${i+1}`)}</option>`).join('');$('microphone').value=existing;$('entranceMic').innerHTML=$('microphone').innerHTML;$('entranceMic').value=$('microphone').value;}
async function start(){if(recording||busy)return;const problem=pipelineConfig[session.audio_pipeline]?.problem;if(automaticAudio()&&problem)throw Error(problem);openingIndex=automaticAudio()&&!session.voices_ready?0:null;busy=true;controls();try{const input=$('microphone').value;stream=await navigator.mediaDevices.getUserMedia({audio:{...(input?{deviceId:{exact:input}}:{}),channelCount:1,echoCancellation:true,noiseSuppression:true}});audioContext=new AudioContext();await audioContext.audioWorklet.addModule('/static/recorder-worklet.js');await audioContext.resume();const savedChunks=await dbOp('chunks','getAll');const pendingAudio=await dbOp('pending','getAll');const audioEnds=(session.audio_segments||[]).map(a=>a.end_ms||0);const pendingEnds=pendingAudio.filter(a=>a.sessionId===session.id).map(a=>a.end_ms||0);const interruptedGroups=new Map();for(const a of savedChunks.filter(a=>a.sessionId===session.id)){const g=interruptedGroups.get(a.groupId)||{start:a.start_ms,samples:0,rate:a.rate};g.samples+=a.pcm.length;interruptedGroups.set(a.groupId,g);}const interruptedEnds=[...interruptedGroups.values()].map(a=>a.start+Math.round(a.samples*1000/a.rate));newGroup(Math.max(lastEnd(),...audioEnds,...pendingEnds,...interruptedEnds));worklet=new AudioWorkletNode(audioContext,'pcm-recorder');worklet.port.onmessage=({data})=>{if(data.type==='flushed'){flushWaiters.get(data.token)?.();flushWaiters.delete(data.token);return;}if(data.type==='pcm'){group.samples+=data.pcm.length;const g={...group};const item={id:`${g.id}:${chunkIndex}`,groupId:g.id,index:chunkIndex++,sessionId:g.sessionId,speaker:g.speaker,intro_index:g.intro_index,start_ms:g.start_ms,rate:g.rate,pcm:data.pcm};writeChain=writeChain.then(()=>dbOp('chunks','put',item));writeChain.catch(e=>{fail(Error(`Audio could not be saved locally: ${e.message}`));});}};source=audioContext.createMediaStreamSource(stream);silentGain=audioContext.createGain();silentGain.gain.value=0;source.connect(worklet);worklet.connect(silentGain);silentGain.connect(audioContext.destination);recording=true;setStage('live');controls();interval=setInterval(guard(async()=>{if(!busy&&recording){busy=true;controls();try{await rotate();}finally{busy=false;controls();}}}),15000);await devices();if(openingIndex!==null)await recordOpeningIntroductions();}catch(e){clearInterval(interval);recording=false;stream?.getTracks().forEach(t=>t.stop());await audioContext?.close();throw e;}finally{openingIndex=null;openingPrompt='';busy=false;controls();}}
async function stop(){if(!recording||busy)return;busy=true;clearInterval(interval);controls();try{source?.disconnect();await rotate();}finally{stream?.getTracks().forEach(t=>t.stop());source?.disconnect();worklet?.disconnect();await audioContext?.close();recording=false;busy=false;worklet=null;group=null;controls();await checkRecovery();}}
async function switchSpeaker(index){if(automaticAudio()||index===selected||busy)return;if(recording){busy=true;controls();try{await rotate(index);}finally{busy=false;controls();}}else{selected=index;controls();}}
$('setupForm').onsubmit=guard(async e=>{e.preventDefault();clearError();const who=i=>{const name=$(`person${i}`).value.trim(),role=$(`role${i}`).value.trim();return name&&role?`${name} (${role})`:name;};const participants=[who(1),who(2)];if(!participants.every(Boolean)||participants[0]===participants[1])throw Error('Enter two different participant names.');const created=await api('/api/sessions',{method:'POST',body:JSON.stringify({participants,context:'',audio_pipeline:$('audioPipeline').value})});await load(created.id||created.session_id);});
const startOver=guard(async()=>{if(busy)throw Error('Finish the current operation before changing sessions.');if(recording){if(!confirm('Stop recording and open a new session?'))return;await stop();}stopTest();session=null;delete document.body.dataset.stage;localStorage.removeItem('common-ground-session');$('setup').hidden=false;$('workspace').hidden=true;});
$('record').onclick=guard(start);$('pause').onclick=guard(stop);$('end').onclick=guard(async()=>{if(busy)return;await stop();if(!recording){setStage('ended');controls();openRecap(0);}});$('refreshDevices').onclick=guard(devices);for(let i=0;i<2;i++)$(`speaker${i}`).onclick=guard(()=>switchSpeaker(i));
document.addEventListener('keydown',guard(async e=>{if(!session||automaticAudio()||e.repeat||e.ctrlKey||e.metaKey||e.altKey||e.target.closest('input,textarea,select,[contenteditable]')||document.querySelector('dialog[open]'))return;if(e.key==='1'||e.key==='2'){e.preventDefault();await switchSpeaker(Number(e.key)-1);}}));
document.addEventListener('click',e=>{const evidenceButton=e.target.closest('[data-evidence]'),correctionButton=e.target.closest('[data-correct]');if(evidenceButton){const [t,...ids]=evidenceButton.dataset.evidence.split(':');evidence(t,ids.join(':'));}if(correctionButton){const [t,...ids]=correctionButton.dataset.correct.split(':');correct(t,ids.join(':'));}});
// A row menu closes once one of its actions runs or the click lands elsewhere
document.addEventListener('click',e=>{for(const m of document.querySelectorAll('.row-menu[open]'))if(!m.contains(e.target)||e.target.closest('.menu button'))m.open=false;});
$('closeEvidence').onclick=()=>$('evidenceDialog').close();$('closeCorrection').onclick=()=>$('correctionDialog').close();$('expandContext').onclick=()=>{const all=session.utterances||[];const indexes=new Set();all.forEach((u,i)=>{if(evidenceIds.includes(u.id))for(let j=Math.max(0,i-1);j<=Math.min(all.length-1,i+1);j++)indexes.add(j);});$('evidenceContent').innerHTML=all.filter((_,i)=>indexes.has(i)).map(u=>utteranceHTML(u)).join('');};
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
  $('importPreview').textContent=`${result.utterances.length} turns ready to import. Review speakers and text:\n\n`+result.utterances.map(u=>`${u.speaker}: ${u.text}`).join('\n\n');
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
$('recover').onclick=guard(async()=>{await writeChain;const all=await dbOp('chunks','getAll');const groups=new Map();for(const c of all){if(c.sessionId!==session.id||c.groupId===group?.id)continue;if(!groups.has(c.groupId))groups.set(c.groupId,[]);groups.get(c.groupId).push(c);}for(const chunks of groups.values())await pendingFromChunks(chunks);await uploadPending();});
$('retry').onclick=guard(async()=>{await api(`/api/sessions/${session.id}/retry`,{method:'POST'});await refresh();});$('downloadAudio').onclick=()=>{window.location.href=`/api/sessions/${session.id}/recording`;};$('export').onclick=()=>{window.location.href=`/api/sessions/${session.id}/export`;};
async function replay(mode){if(recording)throw Error('Pause recording before starting a separate replay.');if(!confirm('Create a new processing run? This may use API quota.'))return;const r=await api(`/api/sessions/${session.id}/replay`,{method:'POST',body:JSON.stringify({mode})});await load(r.id||r.session_id);}
$('replayTranscript').onclick=guard(()=>replay('transcript'));$('replayAudio').onclick=guard(()=>replay('audio'));
async function refresh(){if(!session)return;const id=session.id;const result=await api(`/api/sessions/${id}`);if(session?.id===id&&(JSON.stringify(session)!==JSON.stringify(result)||$('analysisStatus').textContent.startsWith('Connection interrupted'))){session=result;render();}}
window.addEventListener('beforeunload',e=>{if(recording){e.preventDefault();e.returnValue='';}});
document.addEventListener('visibilitychange',()=>{if(document.hidden&&recording)$('savedStatus').textContent='Keep this tab active while recording; background capture may be interrupted.';});
setInterval(()=>{if(session)refresh().catch(e=>{ $('analysisStatus').textContent=`Connection interrupted · ${e.message}`; });},2500);
guard(async()=>{await dbReady;const config=await api('/api/config');pipelineConfig=config.audio_pipelines||{};$('audioPipeline').value=config.default_audio_pipeline||'local_huit';showPipelineInfo();const pill=$('modePill');pill.dataset.mode=config.mode;pill.textContent='Demo mode';pill.hidden=config.mode==='live';$('modelInfo').textContent=config.mode==='live'?`Live: audio and text go to HUIT for transcription and analysis (${config.model||'model not set'}, prompt ${config.prompt_version}).`:'Demo mode: nothing leaves this laptop, and the analysis is placeholder text.';$('transcriptionNote').hidden=!!config.transcription_configured;if(config.mode!=='live'){const note=document.createElement('div');note.className='notice';note.textContent='Demo mode: interpretations are placeholders. Add HUIT settings to .env to turn on live transcription and analysis.';document.querySelector('main').prepend(note);}const previous=localStorage.getItem('common-ground-session');if(previous){try{await load(previous);}catch{localStorage.removeItem('common-ground-session');}}await devices();})();

/* ---------- Home link ---------- */
document.querySelector('.brand').addEventListener('click',e=>{e.preventDefault();if(session)startOver();});


/* ---------- Views ---------- */
const VIEWS=['ledger','map','analysis'];let view='ledger';try{const v=localStorage.getItem('common-ground-view');if(VIEWS.includes(v))view=v;}catch{}
const SVGNS='http://www.w3.org/2000/svg';
function setView(v){view=VIEWS.includes(v)?v:'ledger';try{localStorage.setItem('common-ground-view',view);}catch{}document.querySelectorAll('[data-view]').forEach(b=>{const on=b.dataset.view===view;b.classList.toggle('active',on);b.setAttribute('aria-selected',String(on));});$('ledgerView').hidden=view!=='ledger';$('mapView').hidden=view!=='map';$('analysisView').hidden=view!=='analysis';if(view==='ledger'){const list=$('utterances');list.scrollTop=list.scrollHeight;}renderAnalysis();}
document.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>setView(b.dataset.view)));

/* ---------- Measures ---------- */
const median=a=>{if(!a.length)return null;const x=[...a].sort((p,q)=>p-q),m=x.length>>1;return x.length%2?x[m]:(x[m-1]+x[m])/2;};
const num=x=>x==null?'–':Number.isInteger(x)?String(x):x.toFixed(1);
const pct=(a,b)=>b?Math.round(100*a/b):null;
const plural=(n,w)=>`${n} ${w}${n===1?'':'s'}`;
const shortName=s=>String(s).replace(/\s*\(.*\)\s*$/,'')||String(s);
const STATUS={unaddressed:'Unaddressed',partially_addressed:'Partially addressed',addressed:'Addressed'};
function analysisData(){
  const u=session.utterances||[],P=session.participants,n=u.length,idx=new Map(u.map((x,i)=>[x.id,i]));
  const at=ids=>(ids||[]).map(id=>idx.get(id)).filter(i=>i!=null).sort((a,b)=>a-b);
  const processed=session.processed_through&&idx.has(session.processed_through)?idx.get(session.processed_through)+1:0;
  const last=Math.max(0,(processed||n)-1);
  const sideOf=name=>name===P[1]?1:0;
  const pts=(session.points||[]).map(p=>{
    const ev=at(p.evidence_ids),rs=at(p.response_ids),origin=ev.length?ev[0]:0;
    const later=rs.filter(i=>i>origin),resp=later.length?later:rs;
    const side=sideOf(p.speaker);
    const answeredAt=resp.length?Math.max(origin,resp[0]):(p.status!=='unaddressed'?Math.max(origin,last):null);
    const addressedAt=p.status==='addressed'?Math.max(origin,resp.length?resp[resp.length-1]:last):null;
    const byOther=resp.filter(i=>sideOf(u[i].speaker)!==side);
    return {...p,ev,rs,origin,resp,side,answeredAt,addressedAt,lag:resp.length?Math.max(0,resp[0]-origin):null,otherLag:byOther.length?Math.max(0,byOther[0]-origin):null,answeredByOther:byOther.length>0,age:p.status==='addressed'?null:Math.max(0,n-1-origin)};
  });
  const ags=(session.agreements||[]).filter(a=>a.status!=='withdrawn').map(a=>{const ev=at(a.evidence_ids);return {...a,ev,origin:ev.length?ev[ev.length-1]:last};}).sort((a,b)=>a.origin-b.origin);
  const raised=[],answered=[],addressed=[];
  for(let i=0;i<n;i++){raised.push(pts.filter(p=>p.origin<=i).length);answered.push(pts.filter(p=>p.answeredAt!=null&&p.answeredAt<=i).length);addressed.push(pts.filter(p=>p.addressedAt!=null&&p.addressedAt<=i).length);}
  const backlog=raised.map((r,i)=>r-addressed[i]);
  let peak=0,peakAt=0;backlog.forEach((b,i)=>{if(b>peak){peak=b;peakAt=i;}});
  const talk=[0,0];u.forEach(x=>{talk[sideOf(x.speaker)]+=Math.max(1000,(x.end_ms||0)-(x.start_ms||0));});
  const sides=[0,1].map(s=>{const own=pts.filter(p=>p.side===s),other=pts.filter(p=>p.side!==s);const lags=other.filter(p=>p.otherLag!=null).map(p=>p.otherLag);return {name:P[s],short:shortName(P[s]),raised:own.length,addressed:own.filter(p=>p.status==='addressed').length,respondedTo:other.filter(p=>p.answeredByOther).length,otherTotal:other.length,lag:median(lags),talk:talk[s]};});
  return {u,P,n,idx,pts,ags,processed,raised,answered,addressed,backlog,peak,peakAt,talk,sides};
}
function renderAnalysis(){if(!session||view==='ledger')return;const d=analysisData();if(view==='map'){renderMap(d);return;}renderMetrics(d);renderBacklog(d);renderBalance(d);renderAgeTable(d);}

function renderSummary(d){
  const box=$('analysisSummary');
  if(!d.n){box.innerHTML='Nothing has been said yet. Once the first turns are transcribed and analyzed, this page tracks how many issues are open, how quickly each side responds, and where the conversation is converging.';return;}
  if(!d.pts.length){box.innerHTML=`${plural(d.n,'turn')} recorded, but the model has not identified any points yet${d.processed<d.n?`; ${d.n-d.processed} turn${d.n-d.processed===1?' is':'s are'} still waiting for analysis`:''}.`;return;}
  const [A,B]=d.sides,done=d.pts.filter(p=>p.status==='addressed').length,part=d.pts.filter(p=>p.status==='partially_addressed').length,silent=d.pts.filter(p=>p.answeredAt==null).length,open=d.backlog[d.n-1];
  const pa=`<span class="pa">${esc(A.short)}</span>`,pb=`<span class="pb">${esc(B.short)}</span>`;
  const out=[];
  out.push(`Across ${plural(d.n,'turn')}, the parties put <b>${plural(d.pts.length,'point')}</b> on the table: ${done} addressed${part?`, ${part} partly answered`:''}${silent?`, and ${silent} not yet answered at all`:''}.`);
  if(d.peak>0)out.push(`The open backlog peaked at <b>${d.peak}</b> around turn ${d.peakAt+1} (${time(d.u[d.peakAt].start_ms)})${open===0?' and has since cleared':open<d.peak?` and has narrowed to ${open}`:', and has not come down since'}.`);
  const ra=pct(A.respondedTo,A.otherTotal),rb=pct(B.respondedTo,B.otherTotal);
  if(ra!=null&&rb!=null){const gap=Math.abs(ra-rb);out.push(`${pa} responded to ${ra}% of ${pb}’s points; ${pb} responded to ${rb}% of ${pa}’s${gap>=25?`, a ${gap}-point gap in responsiveness`:''}.`);}
  out.push(d.ags.length?`${d.ags.length===1?'One agreement was':`${d.ags.length} agreements were`} recorded, ${d.ags.length===1?'at turn':'at turns'} ${d.ags.map(a=>a.origin+1).join(d.ags.length===2?' and ':', ')}.`:'No agreement has been accepted by both sides yet.');
  box.innerHTML=out.join(' ');
}
function renderMetrics(d){
  const done=d.pts.filter(p=>p.status==='addressed').length,lags=d.pts.map(p=>p.lag).filter(x=>x!=null),open=d.pts.filter(p=>p.status!=='addressed'),unans=d.pts.filter(p=>p.answeredAt==null).length;
  const lagMed=median(lags);
  // Four headline figures; peak backlog is annotated on the chart and speaking time is in Balance.
  const m=[
    ['Open now',open.length,open.length?`${unans} unanswered, ${open.length-unans} in discussion`:'Nothing outstanding'],
    ['Addressed',d.pts.length?`${pct(done,d.pts.length)}<small>%</small>`:'–',d.pts.length?`${done} of ${plural(d.pts.length,'point')}`:'No points yet'],
    ['Agreements',d.ags.length,d.ags.length?'accepted by both sides':'none recorded'],
    ['Median response lag',lagMed==null?'–':`${num(lagMed)}<small>${lagMed===1?'turn':'turns'}</small>`,lags.length?`over ${plural(lags.length,'answered point')}`:'No responses yet']];
  $('metrics').innerHTML=m.map(([k,v,note])=>`<div class="metric"><dt>${k}</dt><dd><span class="metric-value">${v}</span><span class="metric-note">${note}</span></dd></div>`).join('');
}

/* ---------- Figure 1: backlog ---------- */
function el(tag,attrs={},parent){const e=document.createElementNS(SVGNS,tag);for(const [k,v] of Object.entries(attrs))if(v!=null)e.setAttribute(k,v);parent?.appendChild(e);return e;}
let chartState=null;
function renderBacklog(d){
  const box=$('backlogChart');box.replaceChildren();chartState=null;
  const W=Math.max(320,box.clientWidth||900),H=W<600?240:300;
  const svg=el('svg',{viewBox:`0 0 ${W} ${H}`,width:W,height:H,role:'img','aria-label':'Cumulative points raised, answered and addressed by turn'},box);const defs=el('defs',{},svg),pat=el('pattern',{id:'hatch',width:6,height:6,patternUnits:'userSpaceOnUse',patternTransform:'rotate(45)'},defs);el('rect',{width:6,height:6,class:'c-hatch-bg'},pat);el('line',{x1:0,y1:0,x2:0,y2:6,class:'c-hatch-line'},pat);
  if(!d.n||!d.pts.length){const t=el('text',{x:0,y:40,class:'c-empty'},svg);t.textContent=d.n?'No points identified yet.':'No turns recorded yet.';svg.setAttribute('height',80);svg.setAttribute('viewBox',`0 0 ${W} 80`);return;}
  const m={l:36,r:W<600?96:104,t:18,b:44},iw=W-m.l-m.r,ih=H-m.t-m.b,n=d.n;
  const ymax=Math.max(2,d.raised[n-1]);const step=Math.max(1,Math.ceil(ymax/4));const ytop=Math.ceil(ymax/step)*step;
  const X=i=>m.l+(n===1?iw/2:iw*i/(n-1)),Y=v=>m.t+ih-ih*v/ytop;
  for(let v=0;v<=ytop;v+=step){el('line',{x1:m.l,x2:m.l+iw,y1:Y(v),y2:Y(v),class:v?'c-grid':'c-axis'},svg);const t=el('text',{x:m.l-10,y:Y(v)+4,'text-anchor':'end',class:'c-tick'},svg);t.textContent=v;}
  const every=Math.max(1,Math.ceil(n/(iw/56)));
  for(let i=0;i<n;i+=every){el('line',{x1:X(i),x2:X(i),y1:m.t+ih,y2:m.t+ih+5,class:'c-axis'},svg);const t=el('text',{x:X(i),y:m.t+ih+20,'text-anchor':'middle',class:'c-tick'},svg);t.textContent=i+1;}
  const xt=el('text',{x:m.l,y:H-4,class:'c-axis-title'},svg);xt.textContent=`Turn (${time(d.u[0].start_ms)} to ${time(d.u[n-1].end_ms||d.u[n-1].start_ms)})`;
  if(d.processed<n){const fx=d.processed?X(d.processed-1):m.l;el('rect',{x:fx,y:m.t,width:m.l+iw-fx,height:ih,class:'c-unanalyzed'},svg);const t=el('text',{x:m.l+iw-6,y:m.t+ih-8,'text-anchor':'end',class:'c-unanalyzed-label'},svg);t.textContent='Not yet analyzed';}
  const stepPath=arr=>arr.map((v,i)=>i?`H${X(i)}V${Y(v)}`:`M${X(0)},${Y(v)}`).join('');
  let back=`L${X(n-1)},${Y(d.addressed[n-1])}`;for(let i=n-1;i>=1;i--)back+=`V${Y(d.addressed[i-1])}H${X(i-1)}`;const area=stepPath(d.raised)+back+'Z';
  el('path',{d:area,class:'c-backlog'},svg);
  const lines=[['raised','Raised',d.raised],['answered','Answered',d.answered],['addressed','Addressed',d.addressed]];
  for(const [k,,arr] of lines){const p=el('path',{d:stepPath(arr),class:`c-line ${k}`},svg);const len=p.getTotalLength?.();if(len&&!matchMedia('(prefers-reduced-motion: reduce)').matches){p.style.strokeDasharray=k==='answered'?'':`${len}`;if(k!=='answered'){p.style.strokeDashoffset=len;p.getBoundingClientRect();p.style.transition='stroke-dashoffset .9s cubic-bezier(.2,.7,.2,1)';p.style.strokeDashoffset='0';}}}
  // direct end labels with collision nudging
  const ends=lines.map(([k,label,arr])=>({k,label:`${label} ${arr[n-1]}`,y:Y(arr[n-1])})).sort((a,b)=>a.y-b.y);
  for(let i=1;i<ends.length;i++)if(ends[i].y-ends[i-1].y<15)ends[i].y=ends[i-1].y+15;
  ends.forEach(e=>{const t=el('text',{x:m.l+iw+10,y:e.y+4,class:`c-end ${e.k}`},svg);t.textContent=e.label;});
  // peak annotation
  if(d.peak>0){const px=X(d.peakAt),py1=Y(d.raised[d.peakAt]),py2=Y(d.addressed[d.peakAt]);el('line',{x1:px,x2:px,y1:py1,y2:py2,class:'c-peak'},svg);el('line',{x1:px-4,x2:px+4,y1:py1,y2:py1,class:'c-peak'},svg);el('line',{x1:px-4,x2:px+4,y1:py2,y2:py2,class:'c-peak'},svg);const t=el('text',{x:px-8,y:py1-8,'text-anchor':'end',class:'c-peak-label'},svg);t.textContent=`Peak backlog ${d.peak}`;}
  // agreements on baseline
  let lastX=-1e9,lvl=0;d.ags.forEach((a,k)=>{const ax=X(a.origin),ay=m.t+ih,label=W<600?`A${k+1}`:`Agreement ${k+1}`,need=W<600?28:78;lvl=ax-lastX<need?lvl+1:0;lastX=ax;el('path',{d:`M${ax},${ay-7} l7,7 l-7,7 l-7,-7z`,class:'c-agree'},svg);if(lvl)el('line',{x1:ax,x2:ax,y1:ay-10,y2:ay-12-lvl*15,class:'c-grid'},svg);const t=el('text',{x:ax,y:ay-12-lvl*15,'text-anchor':'middle',class:'c-agree-label'},svg);t.textContent=label;});
  // hover layer
  const cross=el('line',{y1:m.t,y2:m.t+ih,class:'c-cross',visibility:'hidden'},svg);
  const dots=lines.map(([k])=>el('circle',{r:4,class:`c-dot ${k}`,visibility:'hidden'},svg));
  const hit=el('rect',{x:m.l,y:m.t,width:iw,height:ih,fill:'transparent',tabindex:0,'aria-label':'Explore turns; use left and right arrow keys'},svg);
  chartState={d,X,Y,cross,dots,lines,hit,m,iw,ih,i:null};
  const tip=$('chartTip'),fig=box.parentElement;
  const show=i=>{i=Math.max(0,Math.min(n-1,i));chartState.i=i;const x=X(i);cross.setAttribute('x1',x);cross.setAttribute('x2',x);cross.setAttribute('visibility','visible');lines.forEach(([,,arr],k)=>{dots[k].setAttribute('cx',x);dots[k].setAttribute('cy',Y(arr[i]));dots[k].setAttribute('visibility','visible');});
    const ut=d.u[i],side=ut.speaker===d.P[1]?'pb':'pa',raisedHere=d.pts.filter(p=>p.origin===i),ag=d.ags.filter(a=>a.origin===i);
    tip.innerHTML=`<div class="tip-turn">Turn ${i+1} at ${time(ut.start_ms)}</div><div class="tip-text"><span class="tip-who ${side}">${esc(shortName(ut.speaker))}:</span> ${esc(ut.text.length>160?ut.text.slice(0,157)+'…':ut.text)}</div>${raisedHere.length?`<div class="tip-event">Raised ${raisedHere.map(p=>p.id.toUpperCase()).join(', ')}</div>`:''}${ag.length?`<div class="tip-event">Agreement reached</div>`:''}<dl><dt>Raised</dt><dd>${d.raised[i]}</dd><dt>Answered</dt><dd>${d.answered[i]}</dd><dt>Addressed</dt><dd>${d.addressed[i]}</dd><dt>Open backlog</dt><dd>${d.backlog[i]}</dd></dl>`;
    tip.hidden=false;const br=box.getBoundingClientRect(),fr=fig.getBoundingClientRect();let left=br.left-fr.left+x+16;if(left+tip.offsetWidth>fr.width)left=br.left-fr.left+x-16-tip.offsetWidth;tip.style.left=Math.max(0,left)+'px';tip.style.top=(br.top-fr.top+m.t)+'px';};
  const hide=()=>{tip.hidden=true;cross.setAttribute('visibility','hidden');dots.forEach(c=>c.setAttribute('visibility','hidden'));};
  hit.addEventListener('mousemove',e=>{const r=svg.getBoundingClientRect(),x=(e.clientX-r.left)*W/r.width;show(n===1?0:Math.round((x-m.l)/iw*(n-1)));});
  hit.addEventListener('mouseleave',hide);hit.addEventListener('blur',hide);
  hit.addEventListener('focus',()=>show(chartState.i??n-1));
  hit.addEventListener('keydown',e=>{if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();show((chartState.i??n-1)+(e.key==='ArrowRight'?1:-1));}if(e.key==='Escape')hide();});
}

/* ---------- Figure 2: balance ---------- */
function renderBalance(d){
  const [A,B]=d.sides,t=A.talk+B.talk,tp=d.pts.length;
  const rows=[
    ['Share of points raised',pct(A.raised,tp),pct(B.raised,tp),`${A.raised}`,`${B.raised}`],
    ['Share of speaking time',t?Math.round(100*A.talk/t):null,t?100-Math.round(100*A.talk/t):null,time(A.talk),time(B.talk)],
    ['Responded to the other side’s points',pct(A.respondedTo,A.otherTotal),pct(B.respondedTo,B.otherTotal),`${A.respondedTo} of ${A.otherTotal}`,`${B.respondedTo} of ${B.otherTotal}`],
    ['Own points addressed',pct(A.addressed,A.raised),pct(B.addressed,B.raised),`${A.addressed} of ${A.raised}`,`${B.addressed} of ${B.raised}`]];
  const cell=(v,raw,side)=>v==null?`<div class="cell side-${side}"><span class="bar-value na">–</span></div>`:`<div class="cell side-${side}" title="${esc(raw)}">${side==='a'?`<span class="bar-value">${v}%</span>`:''}<span class="bar" style="--w:${v}"></span>${side==='b'?`<span class="bar-value">${v}%</span>`:''}</div>`;
  $('balanceChart').innerHTML=`<div class="balance-head pa">${esc(A.name)}</div><div class="balance-head mid"></div><div class="balance-head pb">${esc(B.name)}</div>`+rows.map(([label,a,b,ra,rb])=>`${cell(a,ra,'a')}<div class="cell label">${label}</div>${cell(b,rb,'b')}`).join('')+`<div class="cell side-a lag"><span class="bar-value">${A.lag==null?'–':`${num(A.lag)} turn${A.lag===1?'':'s'}`}</span></div><div class="cell label">Median lag when responding</div><div class="cell side-b lag"><span class="bar-value">${B.lag==null?'–':`${num(B.lag)} turn${B.lag===1?'':'s'}`}</span></div>`;
}

/* ---------- Table: open points by age ---------- */
function renderAgeTable(d){
  const open=d.pts.filter(p=>p.status!=='addressed').sort((a,b)=>b.age-a.age);
  $('ageTable').innerHTML=open.length?'<thead><tr><th scope="col">Point</th><th scope="col">Raised by</th><th scope="col" class="n">Turn</th><th scope="col" class="n">Age</th><th scope="col">Status</th></tr></thead><tbody>'+open.map(p=>`<tr class="clickable party-${p.side?'b':'a'}" data-evidence="point:${esc(p.id)}" tabindex="0"><td class="desc">${esc(p.description)}${p.needs_review?'<br><span class="review">Needs review</span>':''}</td><td class="who"><span class="swatch"></span>${esc(shortName(p.speaker))}</td><td class="n">${p.origin+1}</td><td class="n"><span class="age"><span class="age-bar" style="--w:${Math.min(100,Math.round(100*p.age/Math.max(1,d.n)))}%"></span>${p.age}</span></td><td><span class="status ${esc(p.status)}">${STATUS[p.status]||esc(p.status)}</span></td></tr>`).join('')+'</tbody>':'<tbody><tr><td class="table-empty">Every point raised so far has been addressed.</td></tr></tbody>';
}
$('ageTable').addEventListener('keydown',e=>{const t=e.target.closest?.('[data-evidence]');if(t&&(e.key==='Enter'||e.key===' ')){e.preventDefault();t.click();}});
{let w=0;new ResizeObserver(([entry])=>{const nw=Math.round(entry.contentRect.width);if(nw&&nw!==w){w=nw;renderAnalysis();}}).observe($('backlogChart'));}

/* ---------- Argument map ---------- */
function renderMap(d){
  const svg=$('argMap'),scroll=$('mapScroll');svg.replaceChildren();
  const n=d.u.length;
  if(!n){svg.setAttribute('viewBox','0 0 800 160');svg.style.width='100%';svg.style.height='160px';const t=el('text',{x:400,y:84,'text-anchor':'middle',class:'map-empty'},svg);t.textContent='The map fills in as the conversation is analyzed.';return;}
  const box=Math.max(scroll.clientWidth,600),padL=150,padR=84,step=Math.max(58,(box-padL-padR)/Math.max(n-1,1)),W=Math.max(box,Math.round(padL+padR+step*(n-1)));
  const X=i=>padL+i*step,row=24;
  const level=side=>{const rows=[];for(const p of d.pts.filter(p=>p.side===side).sort((a,b)=>a.origin-b.origin)){const end=p.status==='addressed'?p.origin+0.6:n+1;let lv=rows.findIndex(r=>r<=p.origin);if(lv<0){lv=rows.length;rows.push(0);}rows[lv]=end;p.level=lv;}return rows.length;};
  const LA=level(0),LB=level(1);
  const top=34,bandA=46+Math.max(1,LA)*row,laneA=top+bandA,mid=130,laneB=laneA+mid,bandB=46+Math.max(1,LB)*row,axisY=laneB+bandB+14,H=axisY+40;
  svg.setAttribute('viewBox',`0 0 ${W} ${H}`);svg.style.width=W+'px';svg.style.height=H+'px';
  const pointY=p=>p.side===0?laneA-42-p.level*row:laneB+42+p.level*row;
  const laneY=s=>s===0?laneA:laneB;
  const uSide=i=>d.u[i].speaker===d.P[1]?1:0;
  const g=el('g',{},svg),grid=el('g',{class:'m-grid'},g);
  const every=Math.max(1,Math.round(110/step));
  d.u.forEach((x,i)=>{el('line',{x1:X(i),x2:X(i),y1:top-10,y2:axisY,class:'m-gridline'},grid);const t=el('text',{x:X(i),y:axisY+16,'text-anchor':'middle',class:'m-axis'},grid);t.textContent=i+1;if(i%every===0||i===n-1){const tt=el('text',{x:X(i),y:axisY+31,'text-anchor':'middle',class:'m-axis-time'},grid);tt.textContent=time(x.start_ms);}});
  const ax=el('text',{x:padL-28,y:axisY+16,'text-anchor':'end',class:'m-axis-label'},grid);ax.textContent='Turn';
  const axt=el('text',{x:padL-28,y:axisY+31,'text-anchor':'end',class:'m-axis-label'},grid);axt.textContent='Time';
  if(d.processed<n){const fx=d.processed>0?X(d.processed-1)+step/2:padL-step/2;el('rect',{x:fx,y:top-10,width:W-fx,height:axisY-top+10,class:'m-unanalyzed'},g);el('line',{x1:fx,x2:fx,y1:top-10,y2:axisY,class:'m-frontier'},g);const ft=el('text',{x:fx+8,y:axisY-8,class:'m-frontier-label'},g);ft.textContent='Not yet analyzed';}
  [0,1].forEach(s=>{el('line',{x1:12,x2:W-padR+30,y1:laneY(s),y2:laneY(s),class:`m-lane party-${s?'b':'a'}`},g);const lab=el('text',{x:12,y:laneY(s)-8,class:`m-lane-label party-${s?'b':'a'}`},g);lab.textContent=d.P[s].length>20?d.P[s].slice(0,19)+'…':d.P[s];const full=el('title',{},lab);full.textContent=d.P[s];});
  const edges=el('g',{},g),nodes=el('g',{},g);
  const curve=(x1,y1,x2,y2)=>{const my=(y1+y2)/2;return `M${x1},${y1} C${x1},${my} ${x2},${my} ${x2},${y2}`;};
  for(const a of d.ags){const ax2=X(a.origin)+step*0.4,ay=(laneA+laneB)/2;for(const i of a.ev)el('path',{d:curve(X(i),laneY(uSide(i)),ax2,ay),class:'m-edge agree'},edges);const ag=el('g',{class:'m-node m-agree','data-evidence':`agreement:${a.id}`,'data-tip':`Agreement, turn ${a.origin+1}\n${a.terms}`,tabindex:0,role:'button','aria-label':`Agreement: ${a.terms}`,transform:`translate(${ax2},${ay})`},nodes);el('path',{d:'M0,-9 L9,0 L0,9 L-9,0 Z'},ag);const t=el('text',{x:14,y:4,class:'m-node-label'},ag);t.textContent=a.id.toUpperCase();}
  for(const p of d.pts){
    const px=X(p.origin),py=pointY(p),cls=`party-${p.side?'b':'a'}`;
    for(const i of p.ev)el('line',{x1:X(i),y1:laneY(uSide(i)),x2:px,y2:py,class:`m-stem ${cls}`},edges);
    for(const i of p.rs)el('path',{d:curve(px,py,X(i),laneY(uSide(i))),class:`m-edge ${p.status}`},edges);
    if(p.status!=='addressed'){const endX=X(n-1)+step*0.55;if(endX>px+14){el('line',{x1:px+12,y1:py,x2:endX,y2:py,class:`m-thread ${p.status}`},edges);el('path',{d:`M${endX},${py-4} L${endX+7},${py} L${endX},${py+4}`,class:'m-thread-head'},edges);}}
    const label=`${p.speaker}, turn ${p.origin+1}. ${STATUS[p.status]||p.status}${p.lag!=null?`, first response after ${p.lag} turn${p.lag===1?'':'s'}`:''}`;
    const ng=el('g',{class:`m-node m-point ${cls} ${p.status}`,'data-evidence':`point:${p.id}`,'data-tip':`${label}\n${p.description}`,tabindex:0,role:'button','aria-label':`${label}: ${p.description}`,transform:`translate(${px},${py})`},nodes);
    el('circle',{r:8.5,class:'m-ring'},ng);
    if(p.status==='partially_addressed')el('path',{d:'M0,-8.5 A8.5,8.5 0 0 1 0,8.5 Z',class:'m-fill'},ng);
    if(p.needs_review)el('circle',{cx:7.5,cy:-7.5,r:3.2,class:'m-review'},ng);
    const lt=el('text',{x:-14,y:4,'text-anchor':'end',class:'m-node-label'},ng);lt.textContent=p.id.toUpperCase();
  }
  d.u.forEach((x,i)=>{const s=uSide(i);const ug=el('g',{class:`m-node m-turn party-${s?'b':'a'}`,'data-tip':`${x.speaker}, turn ${i+1} at ${time(x.start_ms)}\n${x.text}`,transform:`translate(${X(i)},${laneY(s)})`},nodes);el('rect',{x:-4.5,y:-4.5,width:9,height:9},ug);});
}
(()=>{const tip=$('mapTip'),scroll=$('mapScroll'),sheet=scroll.parentElement,map=$('argMap');
const show=t=>{const node=t.closest?.('[data-tip]');if(!node){tip.hidden=true;return;}const [head,...rest]=node.dataset.tip.split('\n');tip.innerHTML=`<strong>${esc(head)}</strong>${rest.length?`<span>${esc(rest.join(' '))}</span>`:''}`;tip.hidden=false;const r=node.getBoundingClientRect(),sr=sheet.getBoundingClientRect();let x=r.left-sr.left+r.width/2-tip.offsetWidth/2;x=Math.max(8,Math.min(x,sr.width-tip.offsetWidth-8));let y=r.top-sr.top-tip.offsetHeight-10;if(y<8)y=r.bottom-sr.top+10;tip.style.left=x+'px';tip.style.top=y+'px';};
map.addEventListener('mouseover',e=>show(e.target));map.addEventListener('mouseleave',()=>{tip.hidden=true;});map.addEventListener('focusin',e=>show(e.target));map.addEventListener('focusout',()=>{tip.hidden=true;});scroll.addEventListener('scroll',()=>{tip.hidden=true;});
map.addEventListener('keydown',e=>{const t=e.target.closest?.('[data-evidence]');if(t&&(e.key==='Enter'||e.key===' ')){e.preventDefault();t.dispatchEvent(new MouseEvent('click',{bubbles:true}));}});
let w=0;new ResizeObserver(([entry])=>{const nw=Math.round(entry.contentRect.width);if(nw&&nw!==w){w=nw;renderAnalysis();}}).observe(scroll);})();
setView(view);

/* ---------- Entrance: check the microphone before recording ---------- */
let test=null;
async function testAudio(){if(test){stopTest();return;}const input=$('microphone').value;const stream=await navigator.mediaDevices.getUserMedia({audio:{...(input?{deviceId:{exact:input}}:{}),channelCount:1,echoCancellation:true,noiseSuppression:true}});const ctx=new AudioContext(),meter=ctx.createAnalyser(),buf=new Float32Array(1024);meter.fftSize=1024;ctx.createMediaStreamSource(stream).connect(meter);test={stream,ctx,heard:0,t0:performance.now()};$('testAudio').textContent='Stop test';await devices();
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

// ---------- End of session: a three-step recap ----------
// 1. What you agreed. 2. What is still on the table (copyable to send on). 3. The map and analysis, now unlocked.
// It re-renders with each refresh, so turns still being analyzed when recording ends appear as they land.
let recapStep=0;
const nameRole=s=>{const [,n,r]=String(s).match(/^(.*?)\s*(?:\((.*)\))?\s*$/);return [n||String(s),r||''];};
function recapData(){
  const order=new Map((session.utterances||[]).map((u,i)=>[u.id,i])),at=id=>order.get(id)??Infinity;
  const raised=p=>Math.min(...(p.evidence_ids||[]).map(at)),settled=a=>Math.max(-1,...(a.evidence_ids||[]).map(id=>order.get(id)??-1));
  const points=(session.points||[]).slice().sort((a,b)=>raised(a)-raised(b));
  const agreements=(session.agreements||[]).filter(a=>a.status!=='withdrawn').sort((a,b)=>settled(a)-settled(b));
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
  document.querySelectorAll('.recap-steps span').forEach((el,i)=>el.classList.toggle('on',i<=recapStep));
  const pending=(session.status&&session.status!=='idle')||(last&&session.processed_through!==last.id);
  const note=pending?'<p class="recap-note">Still analyzing the last few turns. This updates on its own.</p>':'';
  const next=(label,act='next')=>`<button type="button" class="recap-next" data-recap="${act}">${label}</button>`,back='<button type="button" class="link" data-recap="back">← Back</button>';
  let body,foot;
  if(recapStep===0){
    body=`<h2 id="recapHeading">${n?`You agreed on <span class="recap-n">${n}</span> ${n===1?'thing':'things'}`:'No agreements this time'}</h2>${note}`+
      (n?`<ol class="recap-list recap-agreed">${d.agreements.map((a,i)=>`<li style="--i:${i}"><span class="tick" aria-hidden="true">✓</span><span>${esc(a.terms)}</span></li>`).join('')}</ol>`:'<p class="recap-lede">Everything each of you raised is on the next page.</p>');
    foot=`<button type="button" class="link" data-recap="resume">Ended by mistake? Resume recording</button>${next('Still on the table <span aria-hidden="true">→</span>')}`;
  }else if(recapStep===1){
    const col=(items,i)=>{const [name,role]=nameRole(session.participants[i]);return `<section class="recap-side"><h3>${esc(name)}${role?` <span class="side-role">${esc(role)}</span>`:''}</h3>`+
      (items.length?`<ul class="recap-list">${items.map((p,j)=>{const c=d.contested.has(p.id);return `<li style="--i:${j}"${c?' class="is-contested"':''}><span class="mark" aria-hidden="true"></span><span>${esc(p.description)}${c?' <span class="status">Contested</span>':''}</span></li>`;}).join('')}</ul>`:'<p class="recap-none">Nothing open</p>')+'</section>';};
    body=`<h2 id="recapHeading">${o?`<span class="recap-n open">${o}</span> ${o===1?'point is':'points are'} still on the table`:'Nothing left on the table'}</h2>${note}`+
      (o?`<div class="recap-sides">${col(d.sides[0],0)}${col(d.sides[1],1)}</div>`:'<p class="recap-lede">Every point was either answered or agreed.</p>');
    foot=`${back}<div class="recap-actions"><button type="button" class="secondary" data-recap="copy">Copy summary</button>${next('Go deeper <span aria-hidden="true">→</span>')}</div>`;
  }else{
    body=`<h2 id="recapHeading">Go deeper</h2><p class="recap-lede">The argument map and analysis are now open for this session.</p><div class="recap-cards">`+
      `<button type="button" class="recap-card" data-recap="map" style="--i:0"><svg class="ico"><use href="#i-map"/></svg><strong>Argument map</strong><span>How each point was answered, countered or settled.</span></button>`+
      `<button type="button" class="recap-card" data-recap="analysis" style="--i:1"><svg class="ico"><use href="#i-chart"/></svg><strong>Analysis</strong><span>Which points stayed open longest, and how the two of you compare.</span></button></div>`;
    foot=`${back}${next('Back to the board','close')}`;
  }
  // Only redraw when something changed, so the entrance animation does not replay on every refresh
  if($('recapBody').dataset.html!==body+recapStep){$('recapBody').dataset.html=body+recapStep;$('recapBody').innerHTML=body;$('recapFoot').innerHTML=foot;}
}
function recapText(){
  const d=recapData(),out=[`Common Ground · ${session.participants.join(' & ')}`,'','Agreed',...(d.agreements.length?d.agreements.map(a=>`- ${a.terms}`):['- Nothing yet']),'','Still on the table'];
  [0,1].forEach(i=>{if(d.sides[i].length)out.push(nameRole(session.participants[i])[0],...d.sides[i].map(p=>`- ${p.description}${d.contested.has(p.id)?' (contested)':''}`));});
  if(!d.open.length)out.push('- Nothing');
  return out.join('\n');
}
function openRecap(step=0){if(!session)return;recapStep=step;$('recapBody').dataset.html='';renderRecap();if(!$('recap').open)$('recap').showModal();$('recapFoot').querySelector('.recap-next')?.focus();}
$('openRecap').onclick=()=>openRecap(0);
$('closeRecap').onclick=()=>$('recap').close();
$('recap').addEventListener('click',guard(async e=>{
  if(e.target===$('recap')){$('recap').close();return;}
  const b=e.target.closest('[data-recap]');if(!b)return;const act=b.dataset.recap;
  if(act==='next'||act==='back'){recapStep=Math.max(0,Math.min(2,recapStep+(act==='next'?1:-1)));renderRecap();$('recapFoot').querySelector('.recap-next')?.focus();}
  else if(act==='close')$('recap').close();
  else if(act==='map'||act==='analysis'){$('recap').close();setView(act);}
  else if(act==='copy'){await navigator.clipboard.writeText(recapText());b.textContent='Copied';setTimeout(()=>{b.textContent='Copy summary';},1800);}
  else if(act==='resume'){$('recap').close();await start();}
}));



/* Opening introductions are part of the same durable conversation recording. */
function showPipelineInfo(){const kind=$('audioPipeline').value;$('audioPipelineInfo').textContent=pipelineConfig[kind]?.problem||(kind==='manual'?'Select speakers during recording.':'Start with each person saying their name and role, then continue without speaker buttons.');}
$('audioPipeline').onchange=showPipelineInfo;
async function recordOpeningIntroductions(){
  const targetId=session.id,names=[...session.participants];
  for(let index=0;index<2;index++){
    for(let seconds=6;seconds>0;seconds--){
      if(!recording||session?.id!==targetId)throw Error('Recording changed during introductions. Audio is retained in this browser.');
      openingPrompt=`${names[index]}: say your name and role now (${seconds}s). The other person stays silent.`;
      $('voiceStatus').textContent=openingPrompt;
      await new Promise(resolve=>setTimeout(resolve,1000));
    }
    // Rotate the existing recorder, never stop it or create a separate recording.
    openingIndex=index===0?1:null;
    await rotate();
  }
  openingPrompt='Introductions recorded. Continue your conversation naturally.';
  $('voiceStatus').textContent=openingPrompt;
  void uploadPending();
}

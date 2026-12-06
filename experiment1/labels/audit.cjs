const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),crypto=require('node:crypto');
const base=__dirname;
const html=fs.readFileSync(path.join(base,'../annotation-casino/common-ground-annotation.html'),'utf8');
const source=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]).find(s=>s.includes('root.AnnotationLocal='));
const ctx=vm.createContext({});vm.runInContext(source,ctx);const api=ctx.AnnotationLocal;
const rows=[];
for(const name of fs.readdirSync(path.join(base,'originals')).sort()){
 const raw=fs.readFileSync(path.join(base,'originals',name)),d=JSON.parse(raw),w=d.workspace,errors=[];
 if(JSON.stringify(d.transcript)!==JSON.stringify(w.transcript))errors.push('Top-level and workspace transcript differ');
 const checkpoints=api.boundaries(d.transcript.length);
 if(JSON.stringify(checkpoints)!==JSON.stringify(w.checkpoints))errors.push('Checkpoint boundaries differ');
 for(let n=0;n<w.snapshots.length;n++){
  const s=w.snapshots[n];try{api.labels(s,w,checkpoints[n],true);}catch(e){errors.push('checkpoint '+(n+1)+': '+e.message);}
  if(s.through_utterance_id!==d.transcript[checkpoints[n]-1].id)errors.push('Wrong checkpoint boundary');
 }
 const projected=JSON.parse(JSON.stringify(api.gold(w.snapshots)));
 // The export adds nonempty conditions to scored terms; these exports have none.
 if(JSON.stringify(projected)!==JSON.stringify(d.gold))errors.push('Submitted gold projection differs');
 let draftValid=null;if(w.draft){try{api.labels(w.draft,w,checkpoints[w.snapshots.length],true);draftValid=true;}catch(e){draftValid=false;errors.push('draft: '+e.message);}}
 const snapshotCounts=d.gold.map(s=>({checkpoint:s.checkpoint_id,points:s.points.length,agreements:s.agreements.length}));
 rows.push({file:name,sha256:crypto.createHash('sha256').update(raw).digest('hex'),bytes:raw.length,annotator:d.annotator,conversation:d.conversation_id,exported_at:d.exported_at,complete:d.complete,submitted:w.snapshots.length,expected:checkpoints.length,snapshotCounts,pointEntries:d.gold.reduce((n,s)=>n+s.points.length,0),agreementEntries:d.gold.reduce((n,s)=>n+s.agreements.length,0),statuses:d.gold.flatMap(s=>s.points.map(p=>p.status)),draft:w.draft?{points:w.draft.points.length,agreements:w.draft.agreements.length,validUnderFixedValidator:draftValid}:null,errors});
}
const transcriptsIdentical=['350','878','580','599','814'].every(id=>{
 const a=JSON.parse(fs.readFileSync(path.join(base,'originals',`Georgia-casino-${id}-annotations.json`))),b=JSON.parse(fs.readFileSync(path.join(base,'originals',`Gloria-casino-${id}-annotations.json`)));
 return JSON.stringify(a.transcript)===JSON.stringify(b.transcript)&&a.source_metadata.source_revision===b.source_metadata.source_revision;
});
const totals={};for(const person of ['Georgia','Gloria']){const rs=rows.filter(r=>r.annotator===person);totals[person]={files:rs.length,submitted:rs.reduce((n,r)=>n+r.submitted,0),expected:15,points:rs.reduce((n,r)=>n+r.pointEntries,0),agreements:rs.reduce((n,r)=>n+r.agreementEntries,0),statusCounts:rs.flatMap(r=>r.statuses).reduce((a,s)=>(a[s]=(a[s]||0)+1,a),{}),drafts:rs.filter(r=>r.draft).length};}
const report={checked_at:new Date().toISOString(),validatorSHA256:crypto.createHash('sha256').update(source).digest('hex'),transcriptsIdentical,rows,totals,note:'Descriptive audit only. Repeated point/agreement entries across checkpoints are not unique items. Drafts remain unsubmitted; no originals or labels changed. Structural validity does not imply semantic correctness.'};
fs.writeFileSync(path.join(base,'audit.json'),JSON.stringify(report,null,2));console.log(JSON.stringify({totals,transcriptsIdentical,errors:rows.filter(r=>r.errors.length).map(r=>({file:r.file,errors:r.errors})),drafts:rows.filter(r=>r.draft).map(r=>({file:r.file,...r.draft}))},null,2));

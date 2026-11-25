const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const src=fs.readFileSync(path.join(__dirname,'../static/app.js'),'utf8');
const part=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b));
const viewCode=part('function ledgerView(','const personName=')+part('function issueLinks(','function renderIssues(');
function fixture(){return {participants:['Alex','Jordan'],utterances:[{id:'u1',speaker:'Alex'},{id:'u2',speaker:'Jordan'}],
  points:[{id:'p1',description:'Friday delivery',speaker:'Alex',status:'addressed',outcome:'accepted',evidence_ids:['u1'],response_ids:['u2'],contests:[]}],
  agreements:[{id:'a1',terms:'Friday delivery',status:'current',evidence_ids:['u1','u2'],point_ids:['p1']}],entry_controls:{}};}
function view(session){return vm.runInNewContext(viewCode+';ledgerView()',{session});}

test('moving an agreement to either side removes agreement closure and preserves original evidence',()=>{
  for(const [placement,speaker] of [['left','Alex'],['right','Jordan']]){
    const session=fixture();session.entry_controls['agreement:a1']={placement};
    const before=JSON.stringify(session),d=view(session);
    assert.equal(d.agreements.length,0);
    assert.equal(d.points.find(p=>p.id==='a1').speaker,speaker);
    assert.equal(d.points.find(p=>p.id==='a1').source_type,'agreement');
    assert.equal(d.points.find(p=>p.id==='p1').status,'unaddressed');
    assert.equal(JSON.stringify(session),before);
  }
});

test('deleted cards disappear, Undo restores them, completion can be reversed',()=>{
  const session=fixture();session.entry_controls['agreement:a1']={deleted:true};
  assert.equal(view(session).agreements.length,0);
  assert.equal(view(session).points[0].status,'unaddressed');
  session.entry_controls['agreement:a1']={deleted:false,completed:true};
  assert.equal(view(session).agreements[0].completed,true);
  session.entry_controls['agreement:a1'].completed=false;
  assert.equal(view(session).agreements[0].completed,false);
  session.entry_controls['point:p1']={deleted:true};
  assert.equal(view(session).points.length,0);
  assert.equal(view(session).agreements[0].point_ids.length,0);
});

test('a point can move to Agreed and back to its original side as an open point',()=>{
  const session=fixture();session.entry_controls['point:p1']={placement:'agreed'};
  assert.equal(view(session).points.length,0);
  assert.equal(view(session).agreements.find(a=>a.id==='p1').source_type,'point');
  session.entry_controls['point:p1']={placement:'left'};
  const d=view(session);assert.equal(d.points[0].status,'unaddressed');
  assert.equal(d.agreements[0].point_ids.length,0);
  session.entry_controls['point:p1'].completed=true;
  assert.equal(view(session).points[0].status,'addressed');
});

test('deleting one agreement preserves settlement supported by another',()=>{
  const session=fixture();session.agreements.push({...session.agreements[0],id:'a2'});
  session.entry_controls['agreement:a1']={deleted:true};
  assert.equal(view(session).points[0].status,'addressed');
});

test('Undo restores an agreement even after a model update withdrew its historical record',()=>{
  const session=fixture();session.agreements[0].status='withdrawn';
  session.entry_controls['agreement:a1']={placement:'agreed',deleted:true};
  assert.equal(view(session).agreements.length,0);
  session.entry_controls['agreement:a1'].deleted=false;
  const restored=view(session).agreements[0];
  assert.equal(restored.id,'a1');assert.equal(restored.status,'current');
  assert.equal(restored.manual_override,true);
});

test('menu actions keep the original target after moving and escape participant names',()=>{
  const session=fixture();session.participants[0]='<Alex>';
  session.entry_controls['agreement:a1']={placement:'right',completed:true};
  const rowMenu=vm.runInNewContext(part('function rowMenu(','function agreementHTML(')+';rowMenu',{
    session,findRecord:()=>session.agreements[0],esc:x=>String(x).replaceAll('<','&lt;').replaceAll('>','&gt;')});
  const html=rowMenu('agreement','a1');
  assert.match(html,/Move to &lt;Alex&gt;/);assert.match(html,/Move to Agreed/);
  assert.doesNotMatch(html,/Move to Jordan/);assert.match(html,/Mark as incomplete/);
  assert.match(html,/data-entry="agreement:a1"/);assert.match(html,/>Delete<\/button>/);
});

test('recap and analysis use the same moved, deleted and completed ledger',()=>{
  const session=fixture();session.entry_controls['agreement:a1']={placement:'right',completed:true};
  session.entry_controls['point:p1']={deleted:true};
  const code=viewCode+part('const median=','function renderAnalysis(')+part('const nameRole=','function renderRecap(')+part('function recapText(','function openRecap(');
  const d=vm.runInNewContext(code+';({recap:recapData(),analysis:analysisData(),text:recapText()})',{session});
  assert.equal(d.recap.agreements.length,0);assert.equal(d.recap.open.length,0);
  assert.equal(d.analysis.ags.length,0);assert.equal(d.analysis.pts.length,1);
  assert.equal(d.analysis.pts[0].closed,true);assert.match(d.text,/- Nothing yet/);
});

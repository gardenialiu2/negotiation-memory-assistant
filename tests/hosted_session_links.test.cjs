const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const src=fs.readFileSync(path.join(__dirname,'../static/app.js'),'utf8');

test('loading a shared session preserves its link and initializes manual-control notices',async()=>{
  const nodes=new Map(),historyCalls=[];
  const $=id=>{if(!nodes.has(id))nodes.set(id,{hidden:false,classList:{remove(){}}});return nodes.get(id);};
  const context=vm.createContext({$,recording:false,stopTest(){},session:null,selected:1,
    api:async()=>({id:'example-id',participants:['Alex','Jordan']}),
    localStorage:{setItem(){}},history:{replaceState:(...args)=>historyCalls.push(args)},
    esc:x=>x,resetTranscriptPreview(){},render(){},checkRecovery:async()=>{}});
  const code=src.slice(src.indexOf('async function load('),src.indexOf('function render('));
  await vm.runInContext(code+';load("example-id")',context);
  assert.equal(historyCalls[0][2],'/?session=example-id');
  assert.equal($('entryNotice').hidden,true);
  assert.equal(context.selected,0);
});

const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict');
const source=fs.readFileSync('/tmp/mosaic-history.js','utf8');
function extract(start,end){
  const a=source.indexOf(start), b=source.indexOf(end,a);
  assert(a>=0&&b>a, start);
  return source.slice(a,b);
}
// Run the actual shipped upload and restore functions with a fake cloud endpoint.
const code=extract('async function uploadSnapshot(', 'function mergeStates(')+'\n'+extract('async function restoreHistory(', 'function settings(){');
async function test(mode){
  const initial={notebooks:{},sections:{},pages:{p:{title:'Current'}},updatedAt:1};
  const historical={notebooks:{},sections:{},pages:{p:{title:'Old'}},updatedAt:2};
  let posts=0, persisted=0, closed=0, notices=[], sent;
  const button={disabled:false,isConnected:true};
  const cancel={disabled:false,isConnected:true};
  const ctx={state:structuredClone(initial),baseState:structuredClone(initial),config:{lastSeq:6000,namespace:'test',cloudName:'test',syncError:''},
    historyRestoring:false,syncing:false,syncController:null,view:{type:'home'},activePageId:null,saveTimer:null,syncTimer:null,
    navigator:{onLine:true},AbortController,FormData,Blob,PRESET:'test',clearTimeout,structuredClone,
    $:id=>id==='#historyConfirm'?button:cancel, showToast:x=>notices.push(x), updateSyncUI(){}, syncNow:async()=>{},
    same:(a,b)=>JSON.stringify(a)===JSON.stringify(b),clone:structuredClone,now:()=>123,
    findLatestSeq:async signal=>{assert(signal instanceof AbortSignal);return mode==='race'?6001:6000},
    encryptObj:async(s,key,aad)=>{sent={s,aad};return {encrypted:'mock'}},keyBytes:()=>new Uint8Array(32),
    snapshotId:n=>'snapshot/'+n,fetch:async(url,options)=>{posts++;assert.equal(options.method,'POST');assert.equal(options.body.get('public_id'),'snapshot/6001');return mode==='conflict'?{status:409,ok:false}:{status:200,ok:true,json:async()=>({})}},
    persist:async()=>{persisted++},closeModal:()=>{closed++},setView(v){ctx.view=v}};
  vm.createContext(ctx);vm.runInContext(code,ctx);
  await ctx.restoreHistory(5897,historical,6000);
  assert.equal(ctx.syncing,false);assert.equal(ctx.historyRestoring,false);assert.equal(ctx.syncController,null);
  if(mode==='ok'){
    assert.equal(posts,1);assert.equal(persisted,1);assert.equal(closed,1);assert.equal(ctx.config.lastSeq,6001);
    assert.equal(ctx.state.pages.p.title,'Old');assert.equal(ctx.baseState.pages.p.title,'Old');assert.equal(sent.aad,'mosaic-snapshot-v1:6001:test');assert.equal(historical.updatedAt,2);
  }else{
    assert.equal(posts,mode==='race'?0:1);assert.equal(persisted,0);assert.equal(ctx.config.lastSeq,6000);assert.equal(ctx.state.pages.p.title,'Current');assert.equal(button.disabled,false);
    assert(notices.some(x=>x.includes('Restore failed')));
  }
}
(async()=>{for(const mode of ['ok','race','conflict'])await test(mode);console.log('Restore success, remote race and upload conflict regression tests passed')})().catch(e=>{console.error(e);process.exit(1)});

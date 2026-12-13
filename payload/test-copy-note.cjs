const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('/tmp/mosaic-copy.js','utf8');
assert(source.includes('id="copyNoteTool"'));
assert(source.includes("$('#copyNoteTool').onclick=()=>copyNoteToClipboard(pid)"));
assert(source.includes("label:'Copy note',fn:()=>copyNoteToClipboard(id)"));
const start=source.indexOf('async function copyNoteToClipboard('),end=source.indexOf('async function copyText(',start);
assert(start>=0&&end>start);
async function test(){
  let sent,toast;
  const ctx={window:{AndroidBridge:{copyNote(...args){sent=args}}},AndroidBridge:null,noteClipboardPayload:()=>({title:'Test',plain:'Test\n\ncurrent unsaved content',rich:'<h2>Test</h2><b>current unsaved content</b>'}),showToast:m=>toast=m};
  ctx.AndroidBridge=ctx.window.AndroidBridge;
  vm.createContext(ctx);vm.runInContext(source.slice(start,end),ctx);
  await ctx.copyNoteToClipboard('id');
  assert.equal(sent[0],'Test');assert.equal(sent[1],'Test\n\ncurrent unsaved content');assert(sent[2].includes('<b>'));
  ctx.noteClipboardPayload=()=>({title:'Large',plain:'Large\n\ntext',rich:'x'.repeat(100000)});
  await ctx.copyNoteToClipboard('id');assert.equal(sent[2],'');
  ctx.AndroidBridge.copyNote=()=>{throw Error('clipboard unavailable')};
  await ctx.copyNoteToClipboard('id');assert(toast.includes('Could not copy'));
  console.log('Clipboard bridge, large-note fallback and failure handling passed');
}
test().catch(e=>{console.error(e);process.exit(1)});

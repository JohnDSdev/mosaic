from pathlib import Path
import re

root = Path('/tmp/mosaic-src/mosaic-notes')
p = root / 'app/src/main/assets/index.html'
s = p.read_text()
anchor = 'function settings(){'
if s.count(anchor)!=1: raise SystemExit('Settings anchor missing')
js = r'''
// History uses the existing vault encryption, immutable numbered snapshots and sync lock.
let historyRequest=0;
const historyCache=new Map();
function historySummary(s){
  const live=k=>Object.values(s[k]||{}).filter(x=>!x.deleted);
  const pages=live('pages'), notebooks=live('notebooks'), sections=live('sections');
  const date=Number(s.updatedAt);
  return {date:Number.isFinite(date)&&date>0?new Date(date).toLocaleString():'Date unavailable',
    notebooks,sections,pages};
}
function historyBusy(title){
  openModal('<h2>'+esc(title)+'</h2><p>Reading encrypted cloud snapshots…</p><div class="modalActions"><button class="btn ghost" id="historyCancel">Cancel</button></div>',()=>{
    $('#historyCancel').onclick=()=>{historyRequest++;settings()};
  });
}
async function showHistory(end=null){
  const request=++historyRequest;
  historyBusy('Version history');
  try{
    if(!navigator.onLine)throw new Error('Connect to the internet to view cloud history.');
    const latest=await findLatestSeq();
    if(request!==historyRequest||!$('#historyCancel'))return;
    const high=Math.min(end===null?latest:end,latest), low=Math.max(1,high-9);
    const seqs=Array.from({length:Math.max(0,high-low+1)},(_,i)=>high-i);
    const rows=await Promise.all(seqs.map(async seq=>{
      try{
        const snap=await fetchSnapshot(seq);
        if(!snap)return {seq,error:'Snapshot missing'};
        return {seq,summary:historySummary(snap)};
      }catch(e){return {seq,error:e.message||'Could not read snapshot'}}
    }));
    if(request!==historyRequest||!$('#historyCancel'))return;
    openModal('<h2>Version history</h2><p>Encrypted snapshots, newest first. Dates show the notes’ last recorded update, not necessarily the upload time.</p><div class="settingsList">'+
      (rows.length?rows.map(r=>'<div class="settingCard"><strong>Snapshot #'+r.seq+(r.seq===latest?' · Latest':'')+'</strong><div class="subtitle">'+(r.error?esc(r.error):esc(r.summary.date)+' · '+r.summary.pages.length+' pages')+'</div>'+(!r.error?'<button class="btn" style="margin-top:8px" data-history-seq="'+r.seq+'">Preview</button>':'')+'</div>').join(''):'<p>No cloud snapshots yet.</p>')+
      '</div><div class="row" style="margin-top:12px"><button class="btn" id="historyNewer" '+(high>=latest?'disabled':'')+'>Newer</button><button class="btn" id="historyOlder" '+(low<=1?'disabled':'')+'>Older</button></div><div class="modalActions"><button class="btn ghost" id="historyBack">Settings</button></div>',()=>{
      $('#historyBack').onclick=settings;
      $('#historyNewer').onclick=()=>showHistory(Math.min(latest,high+10));
      $('#historyOlder').onclick=()=>showHistory(low-1);
      modal.querySelectorAll('[data-history-seq]').forEach(b=>b.onclick=()=>previewHistory(Number(b.dataset.historySeq),high));
    });
  }catch(e){if(request===historyRequest&&$('#historyCancel'))openModal('<h2>Version history</h2><p>'+esc(e.message)+'</p><div class="modalActions"><button class="btn" id="historyBack">Back</button></div>',()=>$('#historyBack').onclick=settings)}
}
async function previewHistory(seq,end){
  const request=++historyRequest;
  historyBusy('Snapshot #'+seq);
  try{
    const snap=await fetchSnapshot(seq);
    if(request!==historyRequest||!$('#historyCancel'))return;
    if(!snap)throw new Error('Snapshot no longer exists.');
    const v=historySummary(snap);
    openModal('<h2>Snapshot #'+seq+'</h2><p>'+esc(v.date)+' · '+v.notebooks.length+' notebooks · '+v.sections.length+' sections · '+v.pages.length+' pages</p><div class="settingsList">'+
      (v.pages.length?v.pages.slice(0,100).map(p=>'<div class="settingCard"><strong>'+esc(p.title||'Untitled')+'</strong></div>').join(''):'<p>No pages in this snapshot.</p>')+
      (v.pages.length>100?'<p>Showing the first 100 page titles.</p>':'')+
      '</div><div class="modalActions"><button class="btn ghost" id="historyBack">Back</button><button class="btn" id="historyExport">Export backup</button><button class="btn danger" id="historyRestore">Restore</button></div>',()=>{
      $('#historyBack').onclick=()=>showHistory(end);
      $('#historyExport').onclick=()=>exportHistorySnapshot(seq,snap);
      $('#historyRestore').onclick=()=>openModal('<h2>Restore snapshot #'+seq+'?</h2><p>This replaces the current notes across synced devices. Current cloud history stays intact; local changes are synced first. Export a backup first if you want an extra copy. Other devices with unsynced edits may merge them back in.</p><div class="modalActions"><button class="btn ghost" id="historyBack">Cancel</button><button class="btn danger" id="historyConfirm">Restore as new version</button></div>',()=>{
        $('#historyBack').onclick=()=>previewHistory(seq,end);
        $('#historyConfirm').onclick=()=>restoreHistory(seq,snap,end);
      });
    });
  }catch(e){if(request===historyRequest&&$('#historyCancel')){showToast(e.message);showHistory(end)}}
}
function exportHistorySnapshot(seq,snap){
  const name='mosaic-snapshot-'+seq+'.json', text=JSON.stringify({format:'mosaic-notes-backup',version:1,exportedAt:new Date().toISOString(),cloudName:config.cloudName,state:snap},null,2);
  if(window.AndroidBridge?.saveFile){AndroidBridge.saveFile(name,text);return}
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:'application/json'}));a.download=name;document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove()},5000);
}
async function restoreHistory(seq,snap,end){
  if(syncing){showToast('Sync is already running. Try again when it finishes.');return}
  if(!navigator.onLine){showToast('Connect to the internet before restoring.');return}
  const button=$('#historyConfirm');button.disabled=true;
  clearTimeout(syncTimer);
  try{
    await syncNow();
    if(config.syncError)throw new Error('Could not back up current notes: '+config.syncError);
    if(syncing)throw new Error('Another sync is running.');
    syncing=true;
    clearTimeout(syncTimer);
    updateSyncUI();
    // Do not overwrite cloud history. Abort if another device publishes during restore.
    const latest=await findLatestSeq();
    if(latest!==(config.lastSeq||0))throw new Error('Another device synced during restore. Try again.');
    const restored=clone(snap);
    restored.updatedAt=now();
    const next=latest+1;
    const result=await uploadSnapshot(next,restored);
    if(result.conflict)throw new Error('Another device synced during restore. Try again.');
    // Leave the old editor before replacing state, so it cannot save stale content.
    clearTimeout(saveTimer);activePageId=null;view={type:'home'};
    state=restored;baseState=clone(restored);config.lastSeq=next;config.lastSync=now();config.syncError='';
    await persist();
    closeModal();setView({type:'home'});
    showToast('Restored snapshot #'+seq+' as #'+next,4200);
  }catch(e){showToast('Restore failed: '+e.message,5000);if(button.isConnected)button.disabled=false}
  finally{syncing=false;updateSyncUI()}
}
'''
# The existing HTML contains one inline script and a Settings Cloud card.
s=s.replace(anchor,js+'\n'+anchor,1)
old='<button class="btn" id="cloudHelp">Cloudinary setup</button>'
assert s.count(old)==1
s=s.replace(old,old+'<button class="btn" id="historyBtn">Version history</button>',1)
old="$('#cloudHelp').onclick=cloudHelp;"
assert s.count(old)==1
s=s.replace(old,old+"$('#historyBtn').onclick=()=>showHistory();",1)
p.write_text(s)
(root/'index.html').write_text(s)
m=re.search(r'<script>(.*?)</script>',s,re.S)
assert m
Path('/tmp/mosaic-history.js').write_text(m.group(1))

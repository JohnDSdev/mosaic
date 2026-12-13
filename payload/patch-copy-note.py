from pathlib import Path
import re
root=Path('/tmp/mosaic-src/mosaic-notes')
p=root/'app/src/main/assets/index.html'
s=p.read_text()
def once(old,new):
    global s
    assert s.count(old)==1, old
    s=s.replace(old,new,1)
once('<div class="toolbar">\n<button class="tool" data-cmd="bold"', '<div class="toolbar">\n<button class="tool" id="copyNoteTool" title="Copy note to clipboard" aria-label="Copy note to clipboard"><svg class="icon" viewBox="0 0 24 24"><rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h2"/></svg></button><button class="tool" data-cmd="bold"')
once("$('#todoTool').onclick=()=>insertTodo(ed);", "$('#copyNoteTool').onclick=()=>copyNoteToClipboard(pid);$('#todoTool').onclick=()=>insertTodo(ed);")
once("setMenu([{label:'Rename / color',fn:()=>editEntity(type,obj)},{label:'Delete',danger:true,fn:()=>deleteEntity(type,obj)}],x,y)", "setMenu([...(type==='page'?[{label:'Copy note',fn:()=>copyNoteToClipboard(id)}]:[]),{label:'Rename / color',fn:()=>editEntity(type,obj)},{label:'Delete',danger:true,fn:()=>deleteEntity(type,obj)}],x,y)")
js=r'''
function noteClipboardPayload(pid){
  const page=state?.pages?.[pid];
  if(!page||page.deleted)throw new Error('Note not found.');
  const live=view.type==='editor'&&activePageId===pid?$('#editor'):null;
  const title=(live?$('#pageTitle')?.value:page.title)?.trim()||'Untitled';
  const template=document.createElement('template');
  template.innerHTML=live?live.innerHTML:(page.content||'');
  const contents=template.content;
  contents.querySelectorAll('.html-embed-wrap,iframe,script,style,object,embed,form,link,meta,svg,video,audio').forEach(el=>el.remove());
  contents.querySelectorAll('.todo-item input[type="checkbox"]').forEach(el=>el.replaceWith(document.createTextNode(el.hasAttribute('checked')?'☑ ':'☐ ')));
  contents.querySelectorAll('input,button,textarea,select').forEach(el=>el.remove());
  contents.querySelectorAll('*').forEach(el=>{
    for(const attr of Array.from(el.attributes)){
      if(/^on/i.test(attr.name)||/^(srcdoc|contenteditable|srcset|autofocus)$/i.test(attr.name))el.removeAttribute(attr.name);
      if(/^(href|src|xlink:href)$/i.test(attr.name)&&/^\s*(javascript|vbscript):/i.test(attr.value))el.removeAttribute(attr.name);
    }
  });
  // Plain text keeps paragraph breaks and meaningful image labels; HTML preserves formatting where supported.
  const box=document.createElement('div');
  box.style.cssText='position:fixed;left:-100000px;top:0;width:800px;pointer-events:none;user-select:none';
  box.setAttribute('aria-hidden','true');
  box.append(contents.cloneNode(true));
  const rich='<h2>'+esc(title)+'</h2>'+box.innerHTML;
  box.querySelectorAll('img').forEach(el=>el.replaceWith(document.createTextNode(el.alt?'[Image: '+el.alt+']':'[Image]')));
  // Prevent remote resources from loading merely because a note was copied.
  box.querySelectorAll('[style]').forEach(el=>el.removeAttribute('style'));
  document.body.appendChild(box);
  let plain;
  try{plain=title+'\n\n'+(box.innerText||box.textContent||'').trim()}finally{box.remove()}
  return {title,plain,rich};
}
async function copyNoteToClipboard(pid){
  try{
    const {title,plain,rich}=noteClipboardPayload(pid);
    if(window.AndroidBridge?.copyNote){
      AndroidBridge.copyNote(title,plain,rich.length>90000?'':rich);
      return;
    }
    if(navigator.clipboard?.write&&typeof ClipboardItem!=='undefined'){
      try{
        await navigator.clipboard.write([new ClipboardItem({'text/plain':new Blob([plain],{type:'text/plain'}),'text/html':new Blob([rich],{type:'text/html'})})]);
        showToast('Note copied.');return;
      }catch{}
    }
    try{await navigator.clipboard.writeText(plain);showToast('Note copied.');return}catch{}
    const handler=e=>{if(!e.clipboardData)return;e.clipboardData.setData('text/plain',plain);e.clipboardData.setData('text/html',rich);e.preventDefault()};
    document.addEventListener('copy',handler);
    let copied=false;
    try{copied=document.execCommand('copy')}finally{document.removeEventListener('copy',handler)}
    if(!copied)throw new Error('Clipboard unavailable.');
    showToast('Note copied.');
  }catch(e){showToast('Could not copy note: '+e.message,4000)}
}
'''
once('async function copyText(t){',js+'\nasync function copyText(t){')
p.write_text(s)
(root/'index.html').write_text(s)
m=re.search(r'<script>(.*?)</script>',s,re.S)
assert m
Path('/tmp/mosaic-copy.js').write_text(m.group(1))
java=root/'app/src/main/java/com/mosaicnotes/app/MainActivity.java'
j=java.read_text()
anchor='    public class AndroidBridge {\n'
assert j.count(anchor)==1
j=j.replace(anchor,anchor+'''
        @JavascriptInterface
        public void copyNote(String title, String plain, String html) {
            runOnUiThread(() -> {
                try {
                    android.content.ClipboardManager clipboard =
                            (android.content.ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
                    if (clipboard == null) throw new IllegalStateException("Clipboard unavailable");
                    // Keep large image data out of the Android binder transaction.
                    boolean rich = html != null && !html.isEmpty() && (plain.length() + html.length()) < 160000;
                    if (rich) {
                        try {
                            clipboard.setPrimaryClip(android.content.ClipData.newHtmlText(title, plain, html));
                        } catch (RuntimeException e) {
                            rich = false;
                            clipboard.setPrimaryClip(android.content.ClipData.newPlainText(title, plain));
                        }
                    } else {
                        clipboard.setPrimaryClip(android.content.ClipData.newPlainText(title, plain));
                    }
                    Toast.makeText(MainActivity.this, rich ? "Note copied" : "Note copied as text", Toast.LENGTH_SHORT).show();
                } catch (Exception e) {
                    Toast.makeText(MainActivity.this, "Could not copy note to clipboard", Toast.LENGTH_LONG).show();
                }
            });
        }
''',1)
java.write_text(j)

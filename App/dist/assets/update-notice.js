"use strict";
/* 6.0.16/6.0.17 Portable Version: Hinweis auf eine neuere Version auf GitHub, auf Wunsch Download mit
   Prüfsumme und Umschalten beim Neustart. Im NAS-Betrieb wirkungslos (der Server meldet enabled:false).
   "Später" blendet den Hinweis für genau diese Version aus. */
(()=>{
 const en=window.SCBP_LANG==='en';
 const T=en?{avail:(l,c)=>`New version <b>${l}</b> is available (you have ${c}).`,get:'Download now',page:'Release page',later:'Later',
   loading:(v,p)=>`Downloading ${v}${p}…`,unpack:v=>`Checking and unpacking ${v}…`,ready:v=>`Version <b>${v}</b> is ready.`,restart:'Restart now',
   restarting:v=>`Switching to ${v} – the page reloads by itself…`,failed:'Update failed:',retry:'Try again',
   ok:(f,t)=>`Updated from ${f} to <b>${t}</b>.`,back:(t,r)=>`Version ${t} could not start. ${r}`,close:'OK',manual:'Download on GitHub'}
  :{avail:(l,c)=>`Neue Version <b>${l}</b> verfügbar (installiert: ${c}).`,get:'Jetzt herunterladen',page:'Release-Seite',later:'Später',
   loading:(v,p)=>`Lade ${v}${p} …`,unpack:v=>`Prüfe und entpacke ${v} …`,ready:v=>`Version <b>${v}</b> ist bereit.`,restart:'Neu starten',
   restarting:v=>`Wechsle zu ${v} – die Seite lädt gleich von selbst neu …`,failed:'Update fehlgeschlagen:',retry:'Erneut versuchen',
   ok:(f,t)=>`Aktualisiert von ${f} auf <b>${t}</b>.`,back:(t,r)=>`Version ${t} ließ sich nicht starten. ${r}`,close:'OK',manual:'Download auf GitHub'};
 const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const store={get(k){try{return localStorage.getItem(k)||'';}catch{return '';}},set(k,v){try{localStorage.setItem(k,v);}catch{}}};
 const api=async(path,body)=>{const r=await fetch(path,{cache:'no-store',method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-SC-Request':'dashboard'}:{},body:body?JSON.stringify(body):undefined});
  const v=await r.json().catch(()=>({}));if(!r.ok)throw new Error(v.error||('HTTP '+r.status));return v;};
 let bar=null,timer=0;
 /* 6.8.1: Flaggen und Übersetzungshinweis schweben oben rechts und lagen über den Knöpfen: sie rücken unter die Leiste */
 const platz=()=>document.documentElement.style.setProperty('--update-notice-h',(bar?bar.offsetHeight:0)+'px');
 const waechter=new ResizeObserver(platz);
 function render(html,buttons){
  if(!bar){
   const style=document.createElement('style');
   style.textContent='#updateNotice{position:sticky;top:0;z-index:1000;display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;justify-content:center;padding:10px 16px;background:#1d0d10;border-bottom:1px solid #e23b3b;color:#f3f3f3;font:14px/1.4 system-ui,sans-serif}#updateNotice a{color:#ff6b6b;font-weight:600}#updateNotice button{background:none;border:1px solid #555;border-radius:6px;color:#ddd;padding:4px 10px;cursor:pointer;font:inherit}#updateNotice button.primary{background:#e23b3b;border-color:#e23b3b;color:#fff;font-weight:600}#updateNotice button:hover{border-color:#e23b3b}.i18n-flags.floating{top:calc(var(--update-notice-h,0px) + 8px)}';
   document.head.appendChild(style);
   bar=document.createElement('div');bar.id='updateNotice';bar.setAttribute('role','status');bar.dataset.i18nSkip='';document.body.prepend(bar);waechter.observe(bar);
  }
  bar.innerHTML=`<span>${html}</span>`;
  for(const b of buttons||[]){
   const el=b.href?document.createElement('a'):document.createElement('button');
   if(b.href){el.href=b.href;el.target='_blank';el.rel='noopener';}else{el.type='button';el.onclick=b.click;if(b.primary)el.className='primary';}
   el.textContent=b.label;bar.appendChild(el);
  }
 }
 function close(){clearTimeout(timer);waechter.disconnect();bar?.remove();bar=null;platz();}
 const releaseUrl=info=>/^https:\/\/github\.com\//.test(info.url||'')?info.url:'https://github.com/Turbo-Tuerke/sc-blueprint-portable/releases/latest';
 function show(info){
  clearTimeout(timer);
  const job=info.job||{},url=releaseUrl(info),link={label:info.supported&&info.download?T.page:T.manual,href:url};
  if(job.state==='downloading'){
   const pct=job.total?` (${Math.min(99,Math.floor(100*job.done/job.total))} %)`:'';
   render(esc('')+T.loading(esc(job.version),pct),[]);timer=setTimeout(poll,1000);return;
  }
  if(job.state==='unpacking'){render(T.unpack(esc(job.version)),[]);timer=setTimeout(poll,1000);return;}
  if(job.state==='ready'&&info.newer){render(T.ready(esc(job.version)),[{label:T.restart,primary:true,click:()=>restart(job.version)},{label:T.later,click:close}]);return;}
  if(job.state==='error'){render(`${T.failed} ${esc(job.error)}`,[{label:T.retry,primary:true,click:download},link,{label:T.later,click:close}]);return;}
  if(!info.newer||store.get('scbp-update-dismissed')===info.latest)return close();
  const buttons=info.supported&&info.download?[{label:T.get,primary:true,click:download},link]:[link];
  buttons.push({label:T.later,click:()=>{store.set('scbp-update-dismissed',info.latest);close();}});
  render(T.avail(esc(info.latest),esc(info.current)),buttons);
 }
 async function poll(){try{show(await api('/api/update'));}catch{}}
 async function download(){render(T.loading(esc(''),''),[]);try{await api('/api/update/download',{});}catch(e){render(`${T.failed} ${esc(e.message)}`,[{label:T.later,click:close}]);return;}poll();}
 async function restart(version){
  try{await api('/api/update/restart',{version});}catch(e){render(`${T.failed} ${esc(e.message)}`,[{label:T.later,click:close}]);return;}
  render(T.restarting(esc(version)),[]);
  const start=Date.now();let wasDown=false;
  const wait=async()=>{let h=null;try{h=await api('/healthz');}catch{wasDown=true;}
   if(h&&(h.version===version||(wasDown&&Date.now()-start>5000)))return location.reload();
   if(Date.now()-start<180000)setTimeout(wait,1500);else location.reload();};
  setTimeout(wait,2000);
 }
 function result(info){
  const r=info.lastResult;if(!r||!r.at||store.get('scbp-update-result-seen')===r.at)return false;
  const seen=()=>{store.set('scbp-update-result-seen',r.at);close();show(info);};
  render(r.ok?T.ok(esc(r.from||'Grundversion'),esc(r.to)):T.back(esc(r.to),esc(r.reason||'')),[{label:T.close,click:seen}]);return true;
 }
 (async()=>{
  let info;try{info=await api('/api/update');}catch{return;}
  if(!info?.enabled)return;
  if(result(info))return;
  if(!info.checkedAt){setTimeout(poll,15000);return;}
  show(info);
 })();
})();

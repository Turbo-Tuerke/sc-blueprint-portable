"use strict";
/* Bild-Popup des Dossiers. Test 13.12.2026: Liegt für ein Item ein 3D-Modell im Dashboard (media/3d; Portable: lokal aus der eigenen Data.p4k gebaut, scbp/lokal3d.py),
   teilt sich das Fenster 40/60 – links alle 2D-Bilder untereinander, rechts das drehende Modell (/3d/, eigener Betrachter
   des Dashboards). Welche Items ein Modell haben, steht in /3d/katalog.json (Name wie im Dashboard → Klasse). */
let modelle3d=null,schwach3d=null;
/* Schwache Geräte (kein WebGL2, Software-Grafik, ≤4 GB Speicher, Touch-Gerät): das Modell startet nicht von selbst, sondern erst
   über „3D-Modell laden“. */
function geraetSchwach(){
  if(schwach3d!==null)return schwach3d;
  try{const c=document.createElement('canvas'),gl=c.getContext('webgl2');
    if(!gl)return schwach3d=true;
    const d=gl.getExtension('WEBGL_debug_renderer_info'),r=d?String(gl.getParameter(d.UNMASKED_RENDERER_WEBGL)):'';
    gl.getExtension('WEBGL_lose_context')?.loseContext();
    schwach3d=/swiftshader|llvmpipe|software|basic render/i.test(r)||(navigator.deviceMemory||8)<=4||matchMedia('(pointer:coarse)').matches;
  }catch(e){schwach3d=true;}
  return schwach3d;
}
function modell3dAdresse(name){
  modelle3d??=fetch('/3d/katalog.json',{cache:'no-store'}).then(r=>r.ok?r.json():[]).catch(()=>[])
    .then(liste=>new Map((Array.isArray(liste)?liste:[]).map(e=>[String(e.name||''),String(e.klasse||'')])));
  return modelle3d.then(karte=>{const klasse=karte.get(name);return klasse?`/3d/?klasse=${encodeURIComponent(klasse)}`:'';});
}
document.addEventListener('DOMContentLoaded',()=>{
  const dialog=document.createElement('dialog');dialog.id='imagePreview';dialog.setAttribute('aria-label','Bild in voller Qualität');
  dialog.innerHTML='<button type="button" autofocus>Schließen ×</button><img alt="Vergrößertes Bauplanbild"/>'+
    '<div class="preview-split" hidden><div class="preview-bilder"></div><div class="preview-3d"><iframe title="3D-Modell" allow="fullscreen"></iframe><button type="button" class="preview-3d-start" hidden>3D-Modell laden</button></div></div>';
  document.body.append(dialog);
  const img=dialog.querySelector(':scope>img'),split=dialog.querySelector('.preview-split'),bilder=split.querySelector('.preview-bilder'),frame=split.querySelector('iframe');
  const start3d=split.querySelector('.preview-3d-start');
  start3d.onclick=()=>{frame.src=start3d.dataset.adresse||'about:blank';start3d.hidden=true;};
  const zeige3d=(adresse,sofort)=>{if(sofort||!geraetSchwach()){frame.src=adresse;start3d.hidden=true;}
    else{frame.src='about:blank';start3d.dataset.adresse=adresse;start3d.hidden=false;}};
  const schliessen=()=>dialog.close();
  dialog.querySelector('button').onclick=schliessen;dialog.onclick=e=>{if(e.target===dialog)schliessen();};
  dialog.addEventListener('close',()=>{frame.src='about:blank';bilder.innerHTML='';});   /* WebGL beim Schließen beenden */
  /* Items ohne eigenes Bild: Liegt ein 3D-Modell vor, bekommt der Platzhalter einen Knopf, der nur das Modell zeigt. */
  const knopfSetzen=platz=>{
    if(platz.classList.contains('is-loading')||platz.querySelector('.gallery-3d-knopf'))return;
    const name=platz.dataset.item||'';if(!name)return;
    modell3dAdresse(name).then(adresse=>{
      if(!adresse||!platz.isConnected||platz.dataset.item!==name||platz.querySelector('.gallery-3d-knopf'))return;
      const k=document.createElement('button');k.type='button';k.className='gallery-3d-knopf';k.textContent='3D-Modell ansehen';
      k.dataset.adresse=adresse;platz.classList.add('hat-3d');platz.append(k);
    });
  };
  const galerie=document.getElementById('detailGallery');
  if(galerie){const pruefen=()=>galerie.querySelectorAll('.gallery-placeholder[data-item]').forEach(knopfSetzen);
    new MutationObserver(pruefen).observe(galerie,{childList:true,subtree:true,attributes:true,attributeFilter:['class']});pruefen();}
  document.addEventListener('click',event=>{
    const knopf=event.target.closest('.gallery-3d-knopf');
    if(knopf){event.preventDefault();
      dialog.classList.add('is-split','nur-3d');img.hidden=true;split.hidden=false;bilder.innerHTML='';
      zeige3d(knopf.dataset.adresse,true);dialog.showModal();return;}
    const link=event.target.closest('a.gallery-frame');if(!link)return;
    dialog.classList.remove('nur-3d');
    const url=new URL(link.href,location.href);if(url.origin!==location.origin||!url.pathname.startsWith('/media/'))return;
    event.preventDefault();
    const alt=link.querySelector('img')?.getAttribute('alt')||'',name=alt.replace(/\s[–-]\s[^–-]*\d+$/,'').trim();
    modell3dAdresse(name).then(adresse=>{
    dialog.classList.toggle('is-split',!!adresse);img.hidden=!!adresse;split.hidden=!adresse;
    if(adresse){
      const links=[...(link.parentElement?.querySelectorAll('a.gallery-frame')||[link])];
      bilder.innerHTML='';
      for(const a of links){const u=new URL(a.href,location.href);if(u.origin!==location.origin||!u.pathname.startsWith('/media/'))continue;
        const fig=document.createElement('figure'),b=document.createElement('img');b.src=u.href;b.alt=a.querySelector('img')?.alt||name;
        if(a===link)fig.className='ist-gewaehlt';fig.append(b);
        const quelle=a.dataset.quelle||'',ziel=a.dataset.quelleUrl||'';   /* Quellenangabe unten links, als Link wenn es eine Adresse gibt */
        if(quelle){const q=document.createElement(ziel?'a':'span');q.className='preview-quelle';q.textContent=quelle;
          if(ziel){q.href=ziel;q.target='_blank';q.rel='noopener noreferrer';}fig.append(q);}
        bilder.append(fig);}
      zeige3d(adresse,false);dialog.showModal();
      bilder.querySelector('.ist-gewaehlt')?.scrollIntoView({block:'nearest'});
      return;
    }
    img.src=url.href;dialog.showModal();
    });
  });
});

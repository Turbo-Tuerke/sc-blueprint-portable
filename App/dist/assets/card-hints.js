"use strict";
/* 6.0.18: Kurzinfo für die Symbolknöpfe der Karten (Sammelziel, Vergleichen, In OBS anzeigen, Favorit).
   Gilt für alle Designs: Die Knöpfe werden an data-action erkannt, die Kurzinfo schwebt als eigene Ebene
   über der Seite (kein Abschneiden durch Kartenränder) und bleibt im Fenster. Maus nach 250 ms, Tastatur sofort. */
(()=>{
 const en=()=>window.SCBP_LANG==='en';
 const TEXT={
  goal:b=>b.getAttribute('aria-pressed')==='true'
   ?(en()?['Remove collection goal','This blueprint is one of your collection goals.']:['Sammelziel entfernen','Dieser Bauplan ist ein Sammelziel.'])
   :(en()?['Add as collection goal','Shows up under “Collection goals” and comes first in the mission lists.']:['Als Sammelziel merken','Erscheint unter „Sammelziele“ und wird bei den Aufträgen zuerst gezeigt.']),
  compare:b=>b.getAttribute('aria-pressed')==='true'
   ?(en()?['Remove from comparison','This blueprint is in the comparison.']:['Aus dem Vergleich nehmen','Dieser Bauplan ist im Vergleich.'])
   :(en()?['Compare','View the stats of several blueprints side by side.']:['Vergleichen','Werte mehrerer Baupläne nebeneinander ansehen.']),
  obs:()=>en()?['Show in OBS','Shows this blueprint in the OBS browser source.']:['In OBS anzeigen','Zeigt diesen Bauplan in der OBS-Browserquelle.'],
  favorite:b=>b.getAttribute('aria-pressed')==='true'
   ?(en()?['Remove from favourites','']:['Aus den Favoriten nehmen',''])
   :(en()?['Add to favourites','']:['Als Favorit merken','']),
 };
 const SELECTOR=Object.keys(TEXT).map(a=>`button[data-action="${a}"]`).join(',');
 const style=document.createElement('style');
 style.textContent='#cardHint{position:fixed;z-index:3000;max-width:240px;padding:8px 11px;border-radius:8px;background:#0c0e12;border:1px solid #e23b3b;color:#f2f2f2;font:500 12.5px/1.4 Inter,system-ui,sans-serif;box-shadow:0 8px 24px rgba(0,0,0,.65);pointer-events:none;opacity:0;transform:translateY(4px);transition:opacity .12s,transform .12s}'
  +'#cardHint.is-visible{opacity:1;transform:none}#cardHint b{display:block;font-weight:650}#cardHint span{display:block;color:#c9c9c9;margin-top:2px}'
  +'#cardHint i{position:absolute;bottom:-7px;width:12px;height:12px;background:#0c0e12;border-right:1px solid #e23b3b;border-bottom:1px solid #e23b3b;transform:rotate(45deg)}'
  +'#cardHint.below i{bottom:auto;top:-7px;transform:rotate(225deg)}';
 document.head.appendChild(style);
 const hint=document.createElement('div');hint.id='cardHint';hint.setAttribute('role','tooltip');hint.dataset.i18nSkip='';
 let target=null,timer=0;
 const iconOnly=b=>!!b.querySelector('svg')&&!b.textContent.trim();
 function show(button){
  const [title,detail]=TEXT[button.dataset.action](button);
  hint.innerHTML='';const b=document.createElement('b');b.textContent=title;hint.appendChild(b);
  if(detail){const s=document.createElement('span');s.textContent=detail;hint.appendChild(s);}
  hint.appendChild(document.createElement('i'));
  if(!hint.isConnected)document.body.appendChild(hint);
  const r=button.getBoundingClientRect(),w=hint.offsetWidth,h=hint.offsetHeight,gap=10,edge=8;
  const below=r.top-h-gap<edge;
  const left=Math.max(edge,Math.min(innerWidth-w-edge,r.left+r.width/2-w/2));
  hint.style.left=left+'px';hint.style.top=(below?r.bottom+gap:r.top-h-gap)+'px';
  hint.classList.toggle('below',below);
  hint.querySelector('i').style.left=Math.max(10,Math.min(w-22,r.left+r.width/2-left-6))+'px';
  button.setAttribute('aria-describedby','cardHint');
  requestAnimationFrame(()=>hint.classList.add('is-visible'));
 }
 function hide(){clearTimeout(timer);hint.classList.remove('is-visible');target?.removeAttribute('aria-describedby');target=null;}
 function enter(event,delay){
  const button=event.target.closest?.(SELECTOR);
  if(!button||!iconOnly(button)||button===target)return;
  if(button.title){button.dataset.hintTitle=button.title;button.removeAttribute('title');}  // keine zweite Browser-Kurzinfo
  hide();target=button;timer=setTimeout(()=>target===button&&button.isConnected&&show(button),delay);
 }
 document.addEventListener('pointerover',e=>{if(e.pointerType!=='touch')enter(e,250);});
 document.addEventListener('pointerout',e=>{if(target&&!target.contains(e.relatedTarget))hide();});
 document.addEventListener('focusin',e=>{if(e.target.matches?.(':focus-visible'))enter(e,0);});
 document.addEventListener('focusout',hide);
 document.addEventListener('click',e=>{if(target&&target.contains(e.target))setTimeout(()=>target&&show(target),0);},true);  // Text folgt dem neuen Zustand
 addEventListener('scroll',hide,true);addEventListener('keydown',e=>{if(e.key==='Escape')hide();});
})();

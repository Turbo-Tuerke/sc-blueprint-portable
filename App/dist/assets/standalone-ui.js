"use strict";
/* 5.0 Einzelversion: NAS-spezifische Teile der Einstellungen ausblenden und Texte anpassen. Im NAS-Betrieb wirkungslos. */
(async()=>{
 let mode='nas',platform='windows';
 try{const h=await fetch('/api/config',{cache:'no-store'}).then(r=>r.json());mode=h.mode||'nas';platform=h.platform||'windows';}catch{return;}
 if(mode!=='standalone')return;
 const apply=()=>{
  document.documentElement.dataset.mode='standalone';
  const set=(sel,text)=>{const e=document.querySelector(sel);if(e)e.textContent=text;};
  const os=platform==='linux'?'Linux (Bazzite)':'Windows';
  set('#paths h2','Dieser PC');
  set('#paths .section-copy',`Einzelversion für ${os}: Das Dashboard läuft auf diesem PC und liest Game.log und LogBackups selbst. Kein NAS und kein zusätzlicher Helfer nötig.`+(platform==='linux'?' Pfade unter Linux als /home/… oder ~/… eintragen; Star Citizen liegt meist im Wine-Präfix, z. B. ~/Games/star-citizen/drive_c/Program Files/Roberts Space Industries/StarCitizen.':''));
  set('#sync .section-copy','Neue Bauplanmeldungen werden direkt aus dem Game.log auf diesem PC erkannt. Katalog und Übersetzungen lädt das Dashboard selbst aus dem Internet und hält sie aktuell.');
  document.querySelectorAll('#paths .settings-help').forEach(e=>{if(e.textContent.includes('NAS-Zielordner')||e.textContent.includes('NAS target folder'))e.textContent='Neue Pfade werden sofort auf diesem PC geprüft. Bei einem Fehler arbeitet der Log-Leser mit der letzten gültigen Konfiguration weiter.';});
  const req=document.getElementById('syncRequestStatus');if(req&&req.textContent.includes('Windows-PC'))req.textContent='Spielmeldungen, Katalog und Übersetzungen werden auf diesem PC verarbeitet, solange das Dashboard läuft.';
  const nav=document.querySelector('.settings-nav a[href="#paths"]');if(nav)nav.innerHTML='02 &nbsp; Dieser PC &amp; Pfade';
  document.querySelectorAll('#connection,.settings-nav a[href="#connection"]').forEach(e=>e.hidden=true);
  // 5.6.3: OBS-Seite – in der Einzelversion gibt es keinen Windows-Helfer, der Log-Leser ist eingebaut.
  document.querySelectorAll('.settings-help').forEach(e=>{if(['The first valid ownership is the baseline. Only new finds after that are announced. More than six finds at once appear in consecutive groups. Detection needs a running Windows helper.','Der erste gültige Besitzstand ist die Ausgangsbasis. Erst neue Funde danach werden gemeldet. Mehr als sechs gleichzeitige Funde erscheinen in aufeinanderfolgenden Gruppen. Die Erkennung setzt einen laufenden Windows-Helfer voraus.'].includes(e.textContent.trim()))e.textContent='Der erste gültige Besitzstand ist die Ausgangsbasis. Erst neue Funde danach werden gemeldet. Mehr als sechs gleichzeitige Funde erscheinen in aufeinanderfolgenden Gruppen. Die Erkennung läuft, solange das Programm auf diesem PC läuft; der Log-Leser ist eingebaut.';});
 };
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',apply);else apply();
 /* 6.1 (13.12.2026): 3D-Modelle lokal aus der eigenen Data.p4k (scbp/lokal3d.py). Nur in der Portable. */
 const bau3d=()=>{
  const quelle=document.getElementById('sources');if(!quelle||document.getElementById('lokal3d'))return;
  const box=document.createElement('div');box.id='lokal3d';
  box.innerHTML='<h3>3D-Modelle und Modenschau aus deiner Spielinstallation</h3><p class="settings-help">Das Dashboard liest dafür nur Modell-, Material- und Texturdateien aus deiner eigenen Data.p4k. Nichts wird hochgeladen oder weitergegeben. Das Einrichten dauert etwa eine Minute; jedes Modell wird erst beim ersten Öffnen gebaut. Nach einem Spiel-Patch richtet es sich von selbst neu ein.</p><div class="nas-catalog-status" id="lokal3dStatus" aria-live="polite">3D-Status wird geprüft …</div><div class="settings-actions"><button class="quiet-button" type="button" id="lokal3dStart">3D-Modelle einrichten</button><button class="quiet-button" type="button" id="lokal3dLeeren">3D-Daten löschen</button></div>';
  const vor=quelle.querySelector('details.advanced-settings');if(vor)quelle.insertBefore(box,vor);else quelle.append(box);
  const api=async(body)=>{const r=await fetch('/api/3d-lokal',{cache:'no-store',method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-SC-Request':'dashboard'}:{},body:body?JSON.stringify(body):undefined});const j=await r.json();if(!r.ok)throw new Error(j.fehler||j.error||('Fehler '+r.status));return j;};
  const status=box.querySelector('#lokal3dStatus'),start=box.querySelector('#lokal3dStart'),leeren=box.querySelector('#lokal3dLeeren');
  let timer=0;
  const zeige=s=>{
   let t;
   if(s.bereit)t=s.bereit;
   else if(!s.gefunden)t='Data.p4k nicht gefunden: '+s.p4k+'. Bitte den Spielordner unter „Dieser PC & Pfade“ prüfen.';
   else if(s.laeuft)t='Einrichtung läuft: '+s.phase+' …';
   else if(s.fehler)t='Einrichtung fehlgeschlagen: '+s.fehler;
   else if(s.modenschauFehler)t='Einrichtung fehlgeschlagen: Modenschau: '+s.modenschauFehler;
   else if(s.eingerichtet)t='Eingerichtet: '+s.items+' Items mit 3D-Modell · '+s.gebaut+' Modelle gebaut ('+s.mb+' MB)'+(s.veraltet?' · Spiel-Patch erkannt, wird beim nächsten Öffnen neu eingerichtet.':'');
   else t='Noch nicht eingerichtet.';
   status.textContent=t;
   start.textContent=s.eingerichtet?'Neu einrichten':'3D-Modelle einrichten';
   start.disabled=!!(s.laeuft||s.bereit||!s.gefunden);leeren.disabled=!!s.laeuft||!(s.eingerichtet||s.mb);
   clearTimeout(timer);timer=setTimeout(lade,s.laeuft?1500:15000);
  };
  const lade=()=>api().then(zeige).catch(e=>{status.textContent=e.message;});
  start.onclick=()=>{start.disabled=true;api({aktion:'einrichten'}).then(zeige).catch(e=>{status.textContent=e.message;start.disabled=false;});};
  leeren.onclick=()=>{if(!confirm('Alle lokal gebauten 3D-Daten löschen? Deine Data.p4k bleibt unberührt.'))return;api({aktion:'leeren'}).then(zeige).catch(e=>{status.textContent=e.message;});};
  lade();
 };
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',bau3d);else bau3d();
})();

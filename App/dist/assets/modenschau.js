"use strict";
/* Modenschau: Seite /modenschau.html. Daten aus media/modenschau (sc-3d-katalog/tools/modenschau.py), Figur in modenschau-figur.js,
 * Verdeckung in modenschau-zonen.js, eigene Charaktere in modenschau-charakter.js. Rüstung und Kleidung bleiben getrennt: jeder Bereich hat seine eigene Auswahl und eigene Outfits. */
(() => {
  const $ = id => document.getElementById(id), esc = SCUI.escape, BASIS = '/modenschau/', MERK = 'scbp-modenschau';
  const FELDTEXT = { helm: 'Helm', torso: 'Torso', arme: 'Arme', beine: 'Beine', unteranzug: 'Unteranzug', rucksack: 'Rucksack', kopf: 'Kopfbedeckung', brille: 'Brille', oberteil: 'Oberteil', jacke: 'Jacke', handschuhe: 'Handschuhe', hose: 'Hose', schuhe: 'Schuhe' };
  const FELDER = { ruestung: ['helm', 'torso', 'arme', 'beine', 'unteranzug', 'rucksack'], kleidung: ['kopf', 'brille', 'oberteil', 'jacke', 'handschuhe', 'hose', 'schuhe'] };
  const S = { bereich: 'ruestung', feld: { ruestung: 'torso', kleidung: 'jacke' }, an: { ruestung: {}, kleidung: {} }, fehlt: { ruestung: {}, kleidung: {} }, offen: null, outfits: [], charaktere: [], wer: '' };
  let PFAD = 'C:\\Program Files\\Roberts Space Industries\\StarCitizen\\LIVE\\user\\client\\0\\CustomCharacters';
  let B = null, eigene = new Map(); /* Bausteine der Charaktere, fertig gelesene Charaktere */
  let K = null, figur = null, lauf = 0, wahl = 0, nachKlasse = new Map();
  /* Mann und Frau haben eigene Kataloge; K, B und nachKlasse gehören immer zur gezeigten Figur. FRAU steht in S.wer für die weibliche Standardfigur. */
  const FRAU = 'frau', ANHANG = { mann: '', frau: '-frau' }, kataloge = {};

  function meldung(text, fehler) { const m = $('mdMeldung'); m.textContent = text || ''; m.classList.toggle('ist-fehler', !!fehler); clearTimeout(meldung.uhr); if (text && !fehler) meldung.uhr = setTimeout(() => { m.textContent = ''; }, 3500); }
  function merken() { try { localStorage.setItem(MERK, JSON.stringify({ bereich: S.bereich, feld: S.feld, an: S.an, fehlt: S.fehlt, wer: S.wer })); } catch { /* gesperrt */ } }
  async function erinnern() {
    let m = null; try { m = JSON.parse(localStorage.getItem(MERK) || 'null'); } catch { /* leer */ }
    if (!m) return;
    if (FELDER[m.bereich]) S.bereich = m.bereich;
    if (m.wer === FRAU ? K.figuren && K.figuren.includes('frau') : S.charaktere.some(c => c.id === m.wer)) try { await wechsle(geschlecht(m.wer)); S.wer = m.wer; } catch (e) { console.warn(e); }
    for (const b of Object.keys(FELDER)) { if (FELDER[b].includes(m.feld && m.feld[b])) S.feld[b] = m.feld[b]; kleide(b, { ...(m.fehlt && m.fehlt[b]), ...(m.an && m.an[b]) }); }
  }
  /* nur Teile, die es im Katalog an dieser Stelle gibt */
  function gueltig(bereich, teile) { const o = {}; for (const f of FELDER[bereich]) { const t = nachKlasse.get(teile && teile[f]); if (t && t.form.feld === f) o[f] = t.v.k; } return o; }
  /* zieht an, was es für diese Figur gibt; der Rest wartet in S.fehlt, bis wieder eine passende Figur gewählt ist */
  function kleide(bereich, teile) { S.an[bereich] = gueltig(bereich, teile); S.fehlt[bereich] = Object.fromEntries(Object.entries(teile || {}).filter(([f, k]) => FELDER[bereich].includes(f) && typeof k === 'string' && !S.an[bereich][f])); }

  /* ---------- Mann oder Frau ---------- */
  function geschlecht(wer) {
    if (wer === FRAU) return 'frau'; const e = S.charaktere.find(c => c.id === wer); if (!e) return 'mann';
    try { return ModenschauCharakter.lies(Uint8Array.from(atob(e.datei), z => z.charCodeAt(0))).geschlecht; } catch { return 'mann'; }
  }
  async function holeKatalog(g) {
    if (kataloge[g]) return kataloge[g];
    const r = await fetch(BASIS + 'katalog' + ANHANG[g] + '.json');
    if (r.status === 404) throw Object.assign(new Error(g === 'frau' ? 'Die weibliche Figur ist noch nicht eingerichtet.' : 'Die 3D-Teile für die Modenschau sind noch nicht eingerichtet.'), { fehlt: true });
    if (!r.ok) throw new Error('Der Katalog ließ sich nicht laden.');
    const k = { K: await r.json(), B: null, nachKlasse: new Map() };
    for (const form of k.K.formen) for (const v of form.v) for (const n of [v.k, ...(v.a || [])]) k.nachKlasse.set(n, { form, v });   /* a = gleiche Teile, die der andere Katalog unter eigenem Namen führt */
    /* ohne charakter.json (noch nicht gezogen) gibt es nur die Standardfigur */
    try { const c = await fetch(BASIS + 'charakter' + ANHANG[g] + '.json'); if (c.ok) k.B = await c.json(); } catch (e) { console.warn(e); }
    return kataloge[g] = k;
  }
  async function wechsle(g) { ({ K, B, nachKlasse } = await holeKatalog(g)); if (figur) figur.kleiner = g === 'frau' ? 0.05 : 0; }

  /* ---------- Figur ---------- */
  function lage(bereich) {
    const an = S.an[bereich], c = charakter(), grund = [{ id: 'koerper', port: 'body', regel: K.regeln[K.koerper], marken: [] }, { id: 'kopf', port: 'head_itemport', regel: null, marken: [] }, { id: 'augen', port: 'eyes_itemport', regel: null, marken: [] }];
    const teile = c ? c.stuecke.map(s => ({ id: s.id, port: s.port, regel: s.id === 'koerper' ? K.regeln[K.koerper] : null, marken: [] })) : grund;
    for (const [f, k] of Object.entries(an)) { const t = nachKlasse.get(k); teile.push({ id: 'teil:' + f, port: K.felder[f].anschluss, regel: K.regeln[t.v.r] || null, marken: t.v.t || [] }); }
    const sicht = ModenschauZonen.berechne(teile, FELDER[bereich].map(f => K.felder[f].anschluss));
    if (!sicht.has('kopf')) for (const id of [...sicht.keys()]) if (id === 'augen' || id.startsWith('kopfteil:')) sicht.delete(id);   /* alles am Kopf verschwindet mit ihm */
    return sicht;
  }
  /* gewählter eigener Charakter oder null (Standardfigur) */
  function charakter() {
    const e = B && S.charaktere.find(c => c.id === S.wer); if (!e) return null;
    if (!eigene.has(e.id)) {
      try { eigene.set(e.id, new ModenschauCharakter.Charakter(e.id, Uint8Array.from(atob(e.datei), z => z.charCodeAt(0)), B, figur)); }
      catch (x) { eigene.set(e.id, null); meldung(x.message, true); }
    }
    return eigene.get(e.id);
  }
  /* Haarfassung, die Hut oder Maske laut Spieldaten verlangt; unter einem Helm wird das Haar angelegt */
  function haarmarken(an) { return [...new Set([...Object.values(an).flatMap(k => B.hut[k] || []), ...(an.helm ? ['helm'] : [])])]; }
  async function anziehen() {
    const meiner = ++lauf, bereich = S.bereich, an = { ...S.an[bereich] }, aus = lage(bereich), plan = [], c = charakter();
    if (c) { const m = haarmarken(an); for (const s of c.stuecke) if (aus.has(s.id)) plan.push({ hole: () => c.modell(s, m), aus: aus.get(s.id) }); }
    else for (const f of K.figur) if (aus.has(f.teil)) plan.push({ key: f.m, aus: aus.get(f.teil), haut: f.teil === 'kopf' });
    const halter = [an.torso, an.unteranzug].map(k => k && nachKlasse.get(k).form.halt).find(Boolean) || K.halt;
    for (const [f, k] of Object.entries(an)) {
      if (!aus.has('teil:' + f)) continue;
      const t = nachKlasse.get(k); plan.push({ key: t.v.m, palette: t.v.p, aus: aus.get('teil:' + f), name: t.v.n, lage: t.form.auf && halter ? ModenschauFigur.lage(t.form.auf, halter) : null });
    }
    $('mdLade').hidden = false; const pannen = [];
    const szene = (await Promise.all(plan.map(async p => { try { return { ...p, modell: await (p.hole ? p.hole() : figur.lade(p.key)) }; } catch (e) { console.warn(e); pannen.push(p.name || 'Figur'); return null; } }))).filter(Boolean);
    if (meiner !== lauf) return;
    $('mdLade').hidden = true; figur.zeige(szene);
    if (pannen.length) meldung('Nicht geladen: ' + pannen.join(', '), true); else if ($('mdMeldung').classList.contains('ist-fehler')) meldung('');
  }

  /* ---------- Linke Spalte: Körperstellen ---------- */
  function farbpunkte(v) { return `<span class="md-farbe" style="--a:${esc(v.f[0])};--b:${esc(v.f[1] || v.f[0])}"></span>`; }
  /* ---------- Verkaufsorte im Verse (nur NAS): eine Zeile je angezogenem Teil, aufklappbar ---------- */
  const KAUF = { fertig: new Map(), auf: new Set(), alle: new Set(), aus: false, uhr: 0 };
  const zahl = n => n.toLocaleString(document.documentElement.lang === 'en' ? 'en-GB' : 'de-DE');
  const tag = d => new Date(d + 'T12:00:00').toLocaleDateString(document.documentElement.lang === 'en' ? 'en-GB' : 'de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });
  /* Bester Fundort laut Loot Verse. Eigennamen bleiben wie im Spiel, nur Sammelbegriffe sind übersetzt */
  const ORTSART = { 'Colonial outposts': 'Kolonialaußenposten', 'Caves': 'Höhlen', 'Derelict ships': 'Verlassene Schiffe', 'Derelict settlements': 'Verlassene Siedlungen', 'Derelict Outpost': 'Verlassener Außenposten', 'Campsite': 'Lagerplatz' };
  const prozent = x => { const en = document.documentElement.lang === 'en', v = x * 100; if (v > 99.5) return en ? '>99%' : '> 99 %'; const n = v >= 10 ? 0 : v >= 1 ? 1 : 2; return v < .01 ? (en ? '<0.01%' : '< 0,01 %') : v.toLocaleString(en ? 'en-GB' : 'de-DE', { minimumFractionDigits: n, maximumFractionDigits: n }) + (en ? '%' : ' %'); };
  function fundzeile(f) {
    if (!f) return '';
    if (!f.ort) return `<small>${f.npc ? 'Nur bei NPCs zu finden' : 'Kein fester Fundort bekannt'}</small>`;
    const name = f.ort[f.ort.length - 1], gegend = f.ort[f.ort.length - 2];
    return `<div class="md-fund"><small>Bester Fundort</small><b data-i18n-skip>${esc(document.documentElement.lang === 'en' ? name : ORTSART[name] || name)}${gegend ? ` (${esc(gegend)})` : ''}</b><small>${prozent(f.alle)} Chance, wenn du ${f.stellen === 1 ? 'die eine Stelle' : `alle ${zahl(f.stellen)} Stellen`} absuchst</small><small>Beste Kiste: ${prozent(f.kiste)}</small><small>${f.orte === 1 ? '1 Fundort' : zahl(f.orte) + ' Fundorte'}${f.npc ? ', auch bei NPCs' : ''}</small></div>`;
  }
  function kaufzeile(k) {
    const r = KAUF.fertig.get(k); if (!r) return '<small>Verkaufsorte werden geladen …</small>';
    if (r.zustand === 'keine') return `<small>Nicht im Laden erhältlich</small>${fundzeile(r.fund)}${r.fund && !r.fund.seite ? '' : `<a class="md-fundort" href="https://loot-verse.com/#item-${encodeURIComponent(k.toLowerCase())}" target="_blank" rel="noopener noreferrer">${r.fund ? 'Quelle: Loot Verse ↗' : 'Fundorte bei Loot Verse ansehen ↗'}</a>`}`;
    if (r.zustand === 'fehler') return '<small>Verkaufsorte gerade nicht abrufbar</small>';
    if (r.zustand !== 'laden') return '<small>Keine Angabe zu Verkaufsorten</small>';
    const o = r.orte, auf = KAUF.auf.has(k), viele = o.length > 5 && !KAUF.alle.has(k);
    return `<button type="button" class="md-kaufkopf" data-kauf="${esc(k)}" aria-expanded="${auf}"><span><em>${o.length > 1 && o[0].preis < o[o.length - 1].preis ? 'ab ' : ''}${zahl(o[0].preis)} aUEC</em><span data-i18n-skip>${esc(o[0].ort)}</span></span><span class="md-kaufzahl">${o.length === 1 ? '1 Ort' : o.length + ' Orte'}</span></button>${auf ? `<div class="md-orte">${(viele ? o.slice(0, 4) : o).map(x => `<div title="${esc(x.ganz)}"><span><b data-i18n-skip>${esc(x.laden)}</b><small data-i18n-skip>${esc(x.ort)}${x.gegend && x.gegend !== x.ort ? ` (${esc(x.gegend)})` : ''}</small>${x.stand ? `<small>Stand ${tag(x.stand)}</small>` : ''}</span><strong data-i18n-skip>${zahl(x.preis)} aUEC</strong></div>`).join('')}${viele ? `<button type="button" class="md-klein" data-kaufalle="${esc(k)}">${o.length - 4} weitere Orte</button>` : ''}<a href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">Quelle: Cornerstone ↗</a></div>` : ''}`;
  }
  function zeigeKauf(k) { for (const d of document.querySelectorAll('.md-kauf')) if (KAUF.aus) d.remove(); else if (d.dataset.teil === k) d.innerHTML = kaufzeile(k); }
  /* erst fragen, wenn die Auswahl kurz steht: beim Durchklicken der Varianten soll nicht jede abgefragt werden */
  function holeKauf() {
    clearTimeout(KAUF.uhr); if (KAUF.aus) return;
    KAUF.uhr = setTimeout(() => {
      for (const k of Object.values(S.an[S.bereich])) {
        const alt = KAUF.fertig.get(k); if (KAUF.fertig.has(k) && !(alt && alt.zustand === 'fehler' && Date.now() - alt.um > 60000)) continue;
        KAUF.fertig.set(k, null);
        fetch('/api/modenschau/verkauf?klasse=' + encodeURIComponent(k)).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).catch(() => ({ zustand: 'fehler' })).then(r => {
          KAUF.fertig.set(k, { ...r, um: Date.now() }); if (r.zustand === 'aus') KAUF.aus = true; zeigeKauf(k);
        });
      }
    }, 600);
  }
  function klickKauf(e) {
    const kopf = e.target.closest('[data-kauf]'), alle = e.target.closest('[data-kaufalle]'), k = kopf ? kopf.dataset.kauf : alle && alle.dataset.kaufalle; if (!k) return false;
    if (alle) KAUF.alle.add(k); else if (!KAUF.auf.delete(k)) KAUF.auf.add(k);
    zeigeKauf(k); const b = [...document.querySelectorAll('[data-kauf]')].find(x => x.dataset.kauf === k); if (b) b.focus({ preventScroll: true });
    return true;
  }

  function zeigeFelder() {
    const an = S.an[S.bereich], sicht = lage(S.bereich);
    $('mdFelder').innerHTML = FELDER[S.bereich].map(f => {
      const t = nachKlasse.get(an[f]), weg = t && !sicht.has('teil:' + f);
      return `<li class="${S.feld[S.bereich] === f ? 'ist-gewaehlt' : ''}"><button type="button" class="md-feld" data-feld="${f}" aria-pressed="${S.feld[S.bereich] === f}">${t ? farbpunkte(t.v) : '<span class="md-farbe ist-leer"></span>'}<span><small>${FELDTEXT[f]}</small>${t ? `<b data-i18n-skip>${esc(t.v.n)}</b>` : '<b class="md-nichts">Nichts angezogen</b>'}${weg ? '<em>Verdeckt</em>' : ''}</span></button>${t ? `<button type="button" class="md-weg" data-weg="${f}" aria-label="Ausziehen" title="Ausziehen">×</button>${KAUF.aus ? '' : `<div class="md-kauf" data-teil="${esc(an[f])}">${kaufzeile(an[f])}</div>`}` : ''}</li>`;
    }).join('');
    holeKauf();
    $('mdLeeren').disabled = !Object.keys(an).length; $('mdSpeichern').disabled = !Object.keys(an).length;
    for (const b of document.querySelectorAll('[data-bereich]')) b.setAttribute('aria-pressed', String(b.dataset.bereich === S.bereich));
  }

  /* ---------- Rechte Spalte: Auswahl ---------- */
  function zeigeAuswahl(oben) {
    const feld = S.feld[S.bereich], such = $('mdSuche').value.trim().toLowerCase().split(/\s+/).filter(Boolean), an = S.an[S.bereich][feld];
    const trifft = n => { const x = n.toLowerCase(); return such.every(w => x.includes(w)); };
    let zahl = 0; const teile = [];
    K.formen.forEach((f, i) => {
      if (f.feld !== feld) return;
      const v = such.length ? f.v.filter(x => trifft(x.n)) : f.v; if (!v.length) return; zahl += v.length;
      const drin = f.v.some(x => x.k === an), auf = S.offen === i;
      const kopf = v.length === 1 ? `<button type="button" class="md-form" data-klasse="${esc(v[0].k)}" aria-pressed="${v[0].k === an}">${farbpunkte(v[0])}<b data-i18n-skip>${esc(v[0].n)}</b></button>`
        : `<button type="button" class="md-form" data-form="${i}" aria-expanded="${auf}"><span class="md-reihe">${v.slice(0, 5).map(farbpunkte).join('')}</span><b data-i18n-skip>${esc(f.n)}</b><small>${v.length} Varianten</small></button>`;
      teile.push(`<li class="${drin ? 'ist-an' : ''}">${kopf}${auf && v.length > 1 ? `<div class="md-varianten">${v.map(x => `<button type="button" data-klasse="${esc(x.k)}" aria-pressed="${x.k === an}">${farbpunkte(x)}<span data-i18n-skip>${esc(x.n)}</span></button>`).join('')}</div>` : ''}</li>`);
    });
    $('mdTitel').textContent = FELDTEXT[feld]; $('mdZahl').textContent = zahl === 1 ? '1 Teil' : zahl.toLocaleString(document.documentElement.lang === 'en' ? 'en-GB' : 'de-DE') + ' Teile';
    $('mdListe').innerHTML = teile.join('') || '<li class="md-leer">Kein Teil mit diesem Namen.</li>';
    if (oben) $('mdListe').scrollTop = 0;
  }
  function trage(klasse) {
    const t = nachKlasse.get(klasse); if (!t) return;
    const an = S.an[S.bereich]; if (an[t.form.feld] === klasse) delete an[t.form.feld]; else an[t.form.feld] = klasse;
    geaendert();
  }
  function geaendert() { merken(); zeigeFelder(); zeigeAuswahl(); zeigeOutfits(); anziehen(); }
  function waehleFeld(f) {
    S.feld[S.bereich] = f; $('mdSuche').value = ''; const k = S.an[S.bereich][f]; S.offen = k ? K.formen.indexOf(nachKlasse.get(k).form) : null;
    merken(); zeigeFelder(); zeigeAuswahl(true); const li = $('mdListe').querySelector('.ist-an'); if (li) $('mdListe').scrollTop = li.offsetTop - 8;
  }

  /* ---------- Eigene Charaktere ---------- */
  function zeigeFiguren() {
    if (S.wer !== FRAU && !S.charaktere.some(c => c.id === S.wer)) S.wer = '';
    const zeile = (id, name, eigen) => `<li class="${S.wer === id ? 'ist-an' : ''}"><button type="button" data-figur="${esc(id)}" aria-pressed="${S.wer === id}"${eigen ? ' data-i18n-skip' : ''}>${esc(name)}</button>${eigen ? `<button type="button" class="md-weg" data-figurweg="${esc(id)}" aria-label="Charakter löschen" title="Charakter löschen">×</button>` : ''}</li>`;
    $('mdFiguren').innerHTML = zeile('', 'Standardfigur Mann') + (K.figuren && K.figuren.includes('frau') ? zeile(FRAU, 'Standardfigur Frau') : '') + S.charaktere.map(c => zeile(c.id, c.name, true)).join('');
  }
  async function waehleFigur(id) {
    const meine = ++wahl, vorher = K;
    try { const g = geschlecht(id); await holeKatalog(g); if (meine !== wahl) return; await wechsle(g); } catch (e) { return meldung(e.message, true); }
    S.wer = id;
    if (K !== vorher) {
      const hatte = Object.keys(S.fehlt[S.bereich]); for (const b of Object.keys(FELDER)) kleide(b, { ...S.fehlt[b], ...S.an[b] });
      const neu = Object.keys(S.fehlt[S.bereich]).filter(f => !hatte.includes(f)); S.offen = null; waehleFeld(S.feld[S.bereich]); zeigeOutfits();
      meldung(neu.length ? 'Für diese Figur nicht im Spiel: ' + neu.map(f => uebersetzt(FELDTEXT[f])).join(', ') + '.' : '');
    }
    merken(); zeigeFiguren(); zeigeFelder(); anziehen();
  }
  async function ladeDateien(dateien) {
    let letzte = null, schlecht = null;
    for (const d of [...dateien].slice(0, 20)) {
      try {
        const roh = new Uint8Array(d.size === 4096 ? await d.arrayBuffer() : 0); ModenschauCharakter.lies(roh);   /* erst prüfen, dann speichern */
        const r = await SCUI.api('/api/charaktere', { aktion: 'speichern', name: d.name.replace(/\.chf$/i, '').slice(0, 60).trim() || 'Charakter', datei: btoa(String.fromCharCode(...roh)) }); S.charaktere = r.charaktere; letzte = r.id;
      } catch (e) { schlecht = e; }
    }
    if (letzte) await waehleFigur(letzte); const c = letzte && charakter();
    if (schlecht) meldung(schlecht.message, true); else if (c && c.fehlt.length) meldung('Charakter geladen. Einzelne Teile sind neuer als die Spieldaten hier und fehlen.'); else if (letzte && !$('mdMeldung').textContent) meldung('Charakter geladen.');
  }
  function verbindeFiguren() {
    $('mdFigurbereich').hidden = false; $('mdLaden').onclick = () => $('mdDatei').click();
    $('mdDatei').onchange = async e => { const d = [...e.target.files]; e.target.value = ''; await ladeDateien(d); };
    $('mdFiguren').onclick = async e => {
      const w = e.target.closest('[data-figurweg]'), f = e.target.closest('[data-figur]');
      if (f) return waehleFigur(f.dataset.figur); if (!w || !confirm(uebersetzt('Diesen Charakter löschen? Die Datei im Spiel bleibt erhalten.'))) return;
      try { S.charaktere = (await SCUI.api('/api/charaktere', { aktion: 'loeschen', id: w.dataset.figurweg })).charaktere; zeigeFiguren(); await waehleFigur(S.wer); meldung('Charakter gelöscht.'); } catch (x) { meldung(x.message, true); }
    };
    const p = $('mdPfad'); try { p.value = localStorage.getItem(MERK + '-pfad') || PFAD; } catch { p.value = PFAD; }
    p.onchange = () => { try { localStorage.setItem(MERK + '-pfad', p.value.trim()); } catch { /* gesperrt */ } };
    $('mdKopieren').onclick = () => { p.focus(); p.select(); meldung(document.execCommand('copy') ? 'Pfad kopiert.' : 'Bitte mit Strg+C kopieren.'); };
    const seite = $('mdSeite'), spalte = document.querySelector('.md-spalte'), mitDatei = e => e.dataTransfer && [...e.dataTransfer.types].includes('Files');
    seite.addEventListener('dragover', e => { if (mitDatei(e)) { e.preventDefault(); spalte.classList.add('ist-ziel'); } }); seite.addEventListener('dragleave', () => spalte.classList.remove('ist-ziel'));
    seite.addEventListener('drop', e => { if (mitDatei(e)) { e.preventDefault(); spalte.classList.remove('ist-ziel'); void ladeDateien(e.dataTransfer.files); } });
    zeigeFiguren();
  }

  /* ---------- Outfits ---------- */
  const gleich = (a, b) => JSON.stringify(Object.entries(a).sort()) === JSON.stringify(Object.entries(b).sort());
  function zeigeOutfits() {
    const liste = S.outfits.filter(o => o.bereich === S.bereich);
    $('mdOutfits').innerHTML = liste.map(o => {
      const teile = gueltig(o.bereich, o.teile), n = Object.keys(teile).length, fehlt = Object.keys(o.teile).length - n;
      return `<li class="${n && gleich(teile, S.an[S.bereich]) ? 'ist-an' : ''}"><button type="button" data-outfit="${esc(o.id)}"><span class="md-reihe">${Object.values(teile).slice(0, 5).map(k => farbpunkte(nachKlasse.get(k).v)).join('')}</span><b data-i18n-skip>${esc(o.name)}</b>${fehlt ? `<small>${fehlt === 1 ? '1 Teil fehlt im Katalog' : fehlt + ' Teile fehlen im Katalog'}</small>` : ''}</button><button type="button" class="md-weg" data-loeschen="${esc(o.id)}" aria-label="Outfit löschen" title="Outfit löschen">×</button></li>`;
    }).join('') || '<li class="md-leer">Noch kein Outfit gespeichert.</li>';
  }
  async function outfitAktion(body, text) {
    try { S.outfits = (await SCUI.api('/api/outfits', body)).outfits; zeigeOutfits(); meldung(text); return true; } catch (e) { meldung(e.message, true); return false; }
  }
  async function speichern(e) {
    e.preventDefault(); const name = $('mdName').value.trim(); if (!name) { $('mdName').focus(); return meldung('Bitte gib dem Outfit einen Namen.', true); }
    const alt = S.outfits.find(o => o.bereich === S.bereich && o.name.toLowerCase() === name.toLowerCase());
    if (alt && !gleich(alt.teile, S.an[S.bereich]) && !confirm(uebersetzt('Ein Outfit mit diesem Namen gibt es schon. Überschreiben?'))) return;
    if (await outfitAktion({ aktion: 'speichern', bereich: S.bereich, name, teile: S.an[S.bereich] }, 'Outfit gespeichert.')) $('mdName').value = '';
  }
  const uebersetzt = t => document.documentElement.lang === 'en' && window.SCBP_I18N && window.SCBP_I18N[t] || t;

  /* ---------- Start ---------- */
  function hintergrund() {
    const f = document.createElement('canvas').getContext('2d'); f.fillStyle = getComputedStyle(document.documentElement).getPropertyValue('--bg-soft').trim() || '#0b1016'; f.fillRect(0, 0, 1, 1);
    figur.grund = [...f.getImageData(0, 0, 1, 1).data].slice(0, 3).map(x => x / 255); figur.bedarf = true;
  }
  function verbinde() {
    document.querySelector('.md-bereiche').onclick = e => { const b = e.target.closest('[data-bereich]'); if (!b || b.dataset.bereich === S.bereich) return; S.bereich = b.dataset.bereich; meldung(''); waehleFeld(S.feld[S.bereich]); zeigeOutfits(); anziehen(); };
    $('mdFelder').onclick = e => { if (klickKauf(e)) return; const w = e.target.closest('[data-weg]'), f = e.target.closest('[data-feld]'); if (w) { delete S.an[S.bereich][w.dataset.weg]; geaendert(); } else if (f) waehleFeld(f.dataset.feld); };
    $('mdListe').onclick = e => {
      const k = e.target.closest('[data-klasse]'), f = e.target.closest('[data-form]');
      if (k) { const i = K.formen.indexOf(nachKlasse.get(k.dataset.klasse).form); if (K.formen[i].v.length > 1) S.offen = i; const y = $('mdListe').scrollTop; trage(k.dataset.klasse); $('mdListe').scrollTop = y; }
      else if (f) { const i = +f.dataset.form, y = $('mdListe').scrollTop; if (S.offen === i) { S.offen = null; zeigeAuswahl(); } else { S.offen = i; const an = S.an[S.bereich][K.formen[i].feld]; if (!K.formen[i].v.some(v => v.k === an)) { const erste = $('mdSuche').value.trim() ? null : K.formen[i].v[0].k; if (erste) trage(erste); else zeigeAuswahl(); } else zeigeAuswahl(); } $('mdListe').scrollTop = y; }
    };
    let warte; $('mdSuche').oninput = () => { clearTimeout(warte); warte = setTimeout(() => { S.offen = null; zeigeAuswahl(true); }, 120); };
    $('mdLeeren').onclick = () => { kleide(S.bereich, {}); geaendert(); };
    $('mdForm').onsubmit = speichern;
    $('mdOutfits').onclick = e => {
      const l = e.target.closest('[data-loeschen]'), o = e.target.closest('[data-outfit]');
      if (l) { if (confirm(uebersetzt('Dieses Outfit löschen?'))) void outfitAktion({ aktion: 'loeschen', id: l.dataset.loeschen }, 'Outfit gelöscht.'); }
      else if (o) { const x = S.outfits.find(y => y.id === o.dataset.outfit); kleide(S.bereich, x.teile); geaendert(); waehleFeld(S.feld[S.bereich]); }
    };
    $('mdBlick').onclick = e => { const b = e.target.closest('[data-blick]'); if (b) figur.blick(b.dataset.blick); };
    const dreh = () => $('mdDrehen').setAttribute('aria-pressed', String(figur.drehen));
    $('mdDrehen').onclick = () => { figur.drehen = !figur.drehen; dreh(); }; figur.beiStopp = dreh; figur.neuLaden = anziehen;
    document.addEventListener('sc:appearance', hintergrund); document.addEventListener('visibilitychange', () => { if (document.hidden && figur.drehen) { figur.drehen = false; dreh(); } });
  }
  /* Portable: Kataloge aus der eigenen Data.p4k bauen lassen; true, wenn die Seite danach laden kann */
  async function einrichten(status) {
    const stand = $('mdEinrichtStand'), knopf = $('mdEinrichtStart'), balken = $('mdEinrichtBalken'), warte = ms => new Promise(f => setTimeout(f, ms));
    $('mdEinrichten').hidden = false; let geklickt = null; knopf.onclick = () => geklickt && geklickt();
    for (let s = status; ; s = await SCUI.api('/api/3d-lokal')) {
      if (!s.laeuft && s.modenschau && !s.modenschauFehler) { $('mdEinrichten').hidden = true; return; }
      const fehler = s.bereit || (!s.gefunden ? 'Data.p4k nicht gefunden: ' + s.p4k + '. Bitte den Spielordner unter „Dieser PC & Pfade“ prüfen.' : s.laeuft ? '' : s.fehler || s.modenschauFehler ? 'Einrichtung fehlgeschlagen: ' + (s.fehler || s.modenschauFehler) : '');
      stand.textContent = s.laeuft ? 'Einrichtung läuft: ' + s.phase + ' …' : fehler; stand.classList.toggle('ist-fehler', !!fehler);
      balken.hidden = !s.laeuft; balken.value = s.fortschritt; knopf.hidden = s.laeuft || !!s.bereit || !s.gefunden;
      if (s.laeuft || knopf.hidden) { await warte(s.laeuft ? 700 : 5000); continue; }
      await new Promise(f => { geklickt = f; }); geklickt = null; knopf.hidden = true; await SCUI.api('/api/3d-lokal', { aktion: 'einrichten' });
    }
  }
  async function start() {
    const c = await SCUI.api('/api/config').catch(() => null); if (c) SCUI.apply(c.settings.appearance);
    const eigen = c && c.mode === 'standalone', p = eigen && c.settings.paths || {};
    if (p.scRoot) PFAD = [p.scRoot.replace(/[\\/]+$/, ''), p.channel || 'LIVE', 'user', 'client', '0', 'CustomCharacters'].join(p.scRoot.includes('/') ? '/' : '\\');
    try { await wechsle('mann'); } catch (e) { if (!e.fehlt || !eigen) throw e; await einrichten(await SCUI.api('/api/3d-lokal')); await wechsle('mann'); }
    figur = new ModenschauFigur($('mdBuehne'), BASIS); figur.stand = '?v=' + K.stand + (B ? '-' + B.stand : ''); window.modenschauFigur = figur;   /* beide Kataloge entstehen im selben Lauf */
    const auswahl = !!B; if (B) try { S.charaktere = (await SCUI.api('/api/charaktere')).charaktere; } catch (e) { console.warn(e); }
    await erinnern(); hintergrund(); verbinde(); if (auswahl) verbindeFiguren(); $('mdSeite').hidden = false; waehleFeld(S.feld[S.bereich]); zeigeOutfits(); anziehen();
    try { S.outfits = (await SCUI.api('/api/outfits')).outfits; zeigeOutfits(); } catch (e) { meldung(e.message, true); }
  }
  document.addEventListener('DOMContentLoaded', () => start().catch(e => meldung(e.message, true)));
})();

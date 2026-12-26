"use strict";
/* Modenschau: eigener Charakter aus einer Charakterdatei des Spiels (…/CustomCharacters/*.chf).
 * Ablauf: Datei entpacken → DNA, Teile und Farben lesen → Gesicht verformen → Haut-, Augen- und Haarmaterial mit den Farben der Datei füllen.
 * Die Bausteine liegen in media/modenschau/charakter.json (sc-3d-katalog/tools/charaktere.py).
 * Dateiaufbau und Verformung nachgelesen bei StarBreaker (diogotr7, MIT-Lizenz, Copyright (c) 2026 Diogo Trindade), hier neu geschrieben. */
(root => {
  /* ---------- zstd entpacken (RFC 8878), klein gehalten: Browser können das noch nicht überall selbst ---------- */
  const LOG = x => 31 - Math.clz32(x);
  const LL = [[...Array(16).keys(), 16, 18, 20, 22, 24, 28, 32, 40, 48, 64, 128, 256, 512, 1024, 2048, 4096, 8192, 16384, 32768, 65536], [...Array(16).fill(0), 1, 1, 1, 1, 2, 2, 3, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]];
  const ML = [[...Array.from({ length: 32 }, (_, i) => i + 3), 35, 37, 39, 41, 43, 47, 51, 59, 67, 83, 99, 131, 259, 515, 1027, 2051, 4099, 8195, 16387, 32771, 65539], [...Array(32).fill(0), 1, 1, 1, 1, 2, 2, 3, 3, 4, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]];
  const VOR = [
    [6, [4, 3, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 1, 1, 1, 2, 2, 2, 2, 2, 2, 2, 2, 2, 3, 2, 1, 1, 1, 1, 1, -1, -1, -1, -1]],
    [5, [1, 1, 1, 1, 1, 1, 2, 2, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, -1, -1, -1, -1, -1]],
    [6, [1, 4, 3, 2, 2, 2, 2, 2, 2, ...Array(37).fill(1), -1, -1, -1, -1, -1, -1, -1]]];
  /* n Bits ab Bitstelle p (niedrigstes zuerst); vor dem Anfang und hinter dem Ende stehen Nullen */
  function bits(b, p, n) { let v = 0; for (let i = 0; i < n; i++, p++) if (p >= 0 && b[p >> 3] >> (p & 7) & 1) v += 2 ** i; return v; }
  const rueck = b => { if (!b.length || !b[b.length - 1]) throw new Error('zstd: Datenstrom'); return { b, p: b.length * 8 - 8 + LOG(b[b.length - 1]), nimm(n) { this.p -= n; return bits(b, this.p, n); } }; };
  function fseTafel(al, norm) {
    const gr = 1 << al, sym = new Uint8Array(gr), nb = new Uint8Array(gr), basis = new Uint16Array(gr), naechst = []; let hoch = gr, p = 0;
    norm.forEach((n, s) => { if (n === -1) { sym[--hoch] = s; naechst[s] = 1; } });
    norm.forEach((n, s) => { if (n <= 0) return; naechst[s] = n; for (let i = 0; i < n; i++) { sym[p] = s; do p = p + (gr >> 1) + (gr >> 3) + 3 & gr - 1; while (p >= hoch); } });
    for (let i = 0; i < gr; i++) { const x = naechst[sym[i]]++; nb[i] = al - LOG(x); basis[i] = (x << nb[i]) - gr; }
    return { al, sym, nb, basis };
  }
  function fseKopf(b, von, grenze) {
    let p = von * 8; const lies = n => { const v = bits(b, p, n); p += n; return v; }, al = lies(4) + 5, norm = []; let rest = 1 << al;
    if (al > grenze) throw new Error('zstd: Tafel');
    while (rest > 0) {
      const n = LOG(rest + 1) + 1, unten = (1 << n - 1) - 1, schwelle = (1 << n) - 2 - rest; let v = lies(n);
      if ((v & unten) < schwelle) { p--; v &= unten; } else if (v > unten) v -= schwelle;
      v--; rest -= Math.abs(v); norm.push(v);
      if (!v) { let w; do { w = lies(2); for (let i = 0; i < w; i++) norm.push(0); } while (w === 3); }
      if (norm.length > 256 || rest < 0) throw new Error('zstd: Tafel');
    }
    return [fseTafel(al, norm), p + 7 >> 3];
  }
  function baum(b, p) {
    const g = [], k = b[p++]; let ende;
    if (k >= 128) { ende = p + (k - 126 >> 1); for (let i = 0; i < k - 127; i++) g.push(i & 1 ? b[p + (i >> 1)] & 15 : b[p + (i >> 1)] >> 4); }
    else {
      ende = p + k; const [t, q] = fseKopf(b, p, 6), r = rueck(b.subarray(q, ende)); let x = r.nimm(t.al), y = r.nimm(t.al);
      for (;;) { g.push(t.sym[x]); x = t.basis[x] + r.nimm(t.nb[x]); if (r.p < 0) { g.push(t.sym[y]); break; } [x, y] = [y, x]; if (g.length > 255) throw new Error('zstd: Baum'); }
    }
    if (g.some(w => w > 11)) throw new Error('zstd: Baum');
    const summe = g.reduce((s, w) => s + (w ? 1 << w - 1 : 0), 0), max = LOG(summe) + 1; if (!summe || max > 11) throw new Error('zstd: Baum'); g.push(LOG((1 << max) - summe) + 1);
    const sym = new Uint8Array(1 << max), len = new Uint8Array(1 << max); let i = 0;
    for (let w = 1; w <= max; w++) g.forEach((x, s) => { if (x === w) { sym.fill(s, i, i + (1 << w - 1)); len.fill(max + 1 - w, i, i += 1 << w - 1); } });
    return [{ max, sym, len }, ende];
  }
  function entpacke(b, hoechstens = 1 << 20) {
    const u = (p, n) => bits(b, p * 8, n * 8); if (u(0, 4) !== 0xFD2FB528) throw new Error('zstd: Kennung');
    const d = b[4], eins = d >> 5 & 1; let p = 5 + (eins ? 0 : 1) + [0, 1, 2, 4][d & 3] + (d >> 6 ? 1 << (d >> 6) : eins), huf = null, letzter = 0;
    const aus = [], tafeln = [null, null, null], alt = [1, 4, 8];
    while (!letzter) {
      const k = u(p, 3), art = k >> 1 & 3, n = k >> 3; letzter = k & 1; p += 3;
      if (p > b.length || aus.length > hoechstens) throw new Error('zstd: Länge');
      if (art === 0) { for (let i = 0; i < n; i++) aus.push(b[p + i]); p += n; continue; }
      if (art === 1) { if (n > hoechstens) throw new Error('zstd: Länge'); for (let i = 0; i < n; i++) aus.push(b[p]); p++; continue; }
      if (art === 3) throw new Error('zstd: Block');
      const ende = p + n, la = b[p] & 3, lf = b[p] >> 2 & 3; let lit = [], q = p;
      if (la < 2) {
        const kl = [1, 2, 1, 3][lf], z = u(q, kl) >> (lf & 1 ? 4 : 3); q += kl; if (z > hoechstens) throw new Error('zstd: Länge');
        if (la) lit = Array(z).fill(b[q++]); else { lit = Array.from(b.subarray(q, q + z)); q += z; }
      } else {
        const kl = [3, 3, 4, 5][lf], w = [10, 10, 14, 18][lf], z = bits(b, q * 8 + 4, w), gepackt = bits(b, q * 8 + 4 + w, w), vier = lf > 0, le = q + kl + gepackt; q += kl;
        if (la === 2) [huf, q] = baum(b, q); if (!huf || z > hoechstens) throw new Error('zstd: Baum');
        const strom = (von, bis, anz) => { const r = rueck(b.subarray(von, bis)); for (let i = 0; i < anz; i++) { const x = bits(r.b, r.p - huf.max, huf.max); lit.push(huf.sym[x]); r.p -= huf.len[x]; } };
        if (!vier) strom(q, le, z);
        else { const s = [u(q, 2), u(q + 2, 2), u(q + 4, 2)], je = z + 3 >> 2; let o = q + 6; s.forEach(x => { strom(o, o + x, je); o += x; }); strom(o, le, z - 3 * je); }
        q = le;
      }
      let ns = b[q++], l = 0; if (ns > 127) ns = ns === 255 ? u((q += 2) - 2, 2) + 0x7F00 : (ns - 128 << 8) + b[q++];
      if (ns) {
        const arten = b[q++];
        for (let i = 0; i < 3; i++) {
          const a = arten >> 6 - 2 * i & 3;
          if (a === 0) tafeln[i] = fseTafel(...VOR[i]); else if (a === 1) tafeln[i] = { al: 0, sym: [b[q++]], nb: [0], basis: [0] }; else if (a === 2) [tafeln[i], q] = fseKopf(b, q, [9, 8, 9][i]);
          if (!tafeln[i]) throw new Error('zstd: Tafel');
        }
        const r = rueck(b.subarray(q, ende)), st = tafeln.map(t => r.nimm(t.al));
        for (let i = 0; i < ns; i++) {
          const [cl, co, cm] = tafeln.map((t, k) => t.sym[st[k]]), ow = 2 ** co + r.nimm(co), ml = ML[0][cm] + r.nimm(ML[1][cm]), ll = LL[0][cl] + r.nimm(LL[1][cl]); let ab;
          if (ow > 3) { ab = ow - 3; alt.unshift(ab); alt.pop(); }
          else { const k = ow - 1 + (ll ? 0 : 1); ab = k === 3 ? alt[0] - 1 : alt[k]; if (k) { alt.splice(k === 3 ? 2 : k, 1); alt.unshift(ab); } }
          for (let j = 0; j < ll; j++) aus.push(lit[l++]);
          if (!(ab > 0) || ab > aus.length || aus.length + ml > hoechstens) throw new Error('zstd: Verweis');
          for (let j = 0; j < ml; j++) aus.push(aus[aus.length - ab]);
          if (i < ns - 1) for (const k of [0, 2, 1]) st[k] = tafeln[k].basis[st[k]] + r.nimm(tafeln[k].nb[st[k]]);
        }
      }
      while (l < lit.length) aus.push(lit[l++]);
      p = ende;
    }
    return Uint8Array.from(aus);
  }

  /* ---------- Charakterdatei lesen ---------- */
  function crc32c(b) { let c = -1; for (const x of b) { c ^= x; for (let i = 0; i < 8; i++) c = c >>> 1 ^ (c & 1 ? 0x82F63B78 : 0); } return ~c >>> 0; }
  const NAMEN = 'FrecklesAmount FrecklesOpacity SunSpotsAmount SunSpotsOpacity TattooAge TattooHueRotation TattooMirror BaseMelanin BaseMelaninRedness BaseMelaninVariation DyeAmount DyeFadeout DyePigmentVariation DyeShift'.split(' ');
  for (const v of ['Tattoo', 'Makeup1', 'Makeup2', 'Makeup3']) for (const n of 'NumTilesU NumTilesV OffsetU OffsetV'.split(' ')) NAMEN.push(v + n);
  for (const v of ['Makeup1', 'Makeup2', 'Makeup3']) for (const n of 'OpacityR OpacityG OpacityB CavityWeight'.split(' ')) NAMEN.push(v + n);
  const text = s => Uint8Array.from(s, c => c.charCodeAt(0)), NAME = new Map(NAMEN.map(n => [crc32c(text(n)), n]));
  /* Farben und Materialplätze tragen im Spiel andere Prüfwerte */
  const FARBE = new Map([[0xbd530797, 'FinalSkinTone'], [0xb29b1d90, 'Makeup1DiffuseR'], [0xe3230e2f, 'Makeup1DiffuseG'], [0x2ec0e736, 'Makeup1DiffuseB'], [0x1a081a93, 'Makeup2DiffuseR'], [0x4bb0092c, 'Makeup2DiffuseG'], [0x8653e035, 'Makeup2DiffuseB'],
    [0x7d86e792, 'Makeup3DiffuseR'], [0x2c3ef42d, 'Makeup3DiffuseG'], [0xe1dd1d34, 'Makeup3DiffuseB'], [0x442a34ac, 'IrisColor'], [0x15e90814, 'DyeColor'], [0xa2c7c909, 'BaseTintColor']]);
  const PLATZ = new Map([[0xa98beb34, 'kopf'], [0x6c836947, 'haar'], [0x078ac8bd, 'braue'], [0xa047885e, 'augen'], [0x9b274d93, 'bart'], [0x27424d58, 'koerper'], [0xa8770416, 'stoppel'], [0x4bf04996, 'kopfhaut']]);
  /* Prüfwert des Gesichtsnamens (protos_human_male_face_t1_pu …), steht auch im Kopf der .dna des Spiels */
  const GESCHLECHT = { 0xdd6c67f6: 'mann', 0x9ef4eb54: 'frau' }, linear = c => { c /= 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
  const fehler = t => { const e = new Error(t); e.lesbar = true; return e; }, KAPUTT = 'Diese Datei ist kein lesbarer Charakter aus Star Citizen.';

  /* -> {geschlecht, dna:[je Gesichtsteil Map Kopf → Gewicht], teile:[GUID …], material:{platz:{haut, subs:[{bilder, werte}]}}} */
  function lies(datei) {
    if (datei.length !== 4096 || datei[0] !== 0x42 || datei[1] !== 0x42) throw fehler(KAPUTT);
    const k = new DataView(datei.buffer, datei.byteOffset, datei.length); if (crc32c(datei.subarray(16)) !== k.getUint32(4, true)) throw fehler(KAPUTT);
    try {
      const b = entpacke(datei.subarray(16, 16 + k.getUint32(8, true)), 1 << 18), d = new DataView(b.buffer); let p = 0;
      const u32 = () => { p += 4; return d.getUint32(p - 4, true); }, u16 = () => { p += 2; return d.getUint16(p - 2, true); }, f32 = () => { p += 4; return d.getFloat32(p - 4, true); };
      const lang = () => { const v = u32(); if (u32() || v > 4096) throw new Error('Anzahl'); return v; }, guid = () => { p += 16; if (p > b.length) throw new Error('Ende'); return Array.from(b.subarray(p - 16, p), x => x.toString(16).padStart(2, '0')).join(''); };
      p = 8 + 32; const nach = lang() + p; u32(); const geschlecht = GESCHLECHT[u32()]; if (!geschlecht) throw new Error('Gesicht');
      p += 8; const n = u16(); p += 6; if (n > 16) throw new Error('DNA'); const dna = Array.from({ length: n }, () => new Map());
      for (let i = 0; i < n * 4; i++) { const w = u16() / 65535, kopf = u16(), t = dna[i % n]; if (w) t.set(kopf, Math.min(1, (t.get(kopf) || 0) + w)); }
      for (const t of dna) { const s = [...t.values()].reduce((a, x) => a + x, 0); if (s) for (const [x, w] of t) t.set(x, w / s); }
      p = nach; const teile = []; lang(); const zweig = tiefe => { u32(); teile.push(guid()); const kinder = u32(); u32(); if (tiefe > 12 || kinder > 64) throw new Error('Baum'); for (let i = 0; i < kinder; i++) zweig(tiefe + 1); }; zweig(0);
      u32(); const material = {};
      while (p + 4 <= b.length && d.getUint32(p, true)) {
        const platz = PLATZ.get(u32()), haut = guid(); p += 20; const zahl = u32(), subs = []; u32();
        for (let i = 0; i < zahl; i++) {
          u32(); const s = { bilder: [], werte: {} };
          for (let j = u32(); j > 0; j--) { p += 5; s.bilder.push(guid()); }
          for (let j = lang(); j > 0; j--) { const nm = NAME.get(u32()), v = f32(); p += 4; if (nm && Number.isFinite(v)) s.werte[nm] = v; }
          for (let j = lang(); j > 0; j--) { const h = u32(), c = b.subarray(p, p += 4); p += 4; if (FARBE.has(h)) s.werte[FARBE.get(h)] = Array.from(c.subarray(0, 3), linear); else if (NAME.has(h)) s.werte[NAME.get(h)] = c[0] << 24 >> 24; }
          subs.push(s); if (p + 4 <= b.length && d.getUint32(p, true) === 5) p += 4;
        }
        if (platz) material[platz] = { haut, subs };
      }
      return { geschlecht, dna, teile, material };
    } catch (e) { throw e.lesbar ? e : fehler(KAPUTT); }
  }

  /* ---------- Gesicht ---------- */
  /* Verschiebung je Punkt (schon in Ansichtsrichtung: Y oben). g = {punkte, koepfe, teile} aus charakter.json */
  function verschiebung(buf, g, dna) {
    const lokal = g.teile.length, regler = lokal * g.koepfe, worte = regler + 31 >> 5, nv = g.punkte, aus = new Float32Array(nv * 3);
    const maske = new Uint32Array(buf, 0, nv * worte), ab = new Uint32Array(buf, nv * worte * 4, nv), o = (nv * worte + nv) * 4, tafel = new Float32Array(buf, o, regler * 8), code = new Uint8Array(buf, o + regler * 32 + 4);
    const g1 = new Float32Array(regler); g.teile.forEach((teil, l) => { for (const [kopf, w] of dna[teil] || []) if (kopf > 0 && kopf <= g.koepfe) g1[(kopf - 1) * lokal + l] = w; });
    for (let v = 0; v < nv; v++) {
      let z = ab[v] * 3, x = 0, y = 0, h = 0;
      for (let w = 0; w < worte; w++) for (let m = maske[v * worte + w]; m; m &= m - 1, z += 3) {
        const c = w * 32 + LOG(m & -m), k = g1[c]; if (!k) continue; const t = c * 8;
        x += k * (code[z] * tafel[t] + tafel[t + 4]); y += k * (code[z + 1] * tafel[t + 1] + tafel[t + 5]); h += k * (code[z + 2] * tafel[t + 2] + tafel[t + 6]);
      }
      aus[v * 3] = x; aus[v * 3 + 1] = h; aus[v * 3 + 2] = -y;
    }
    return aus;
  }
  /* Normalen nach der Verformung: Flächennormalen vorher und nachher vergleichen, Unterschied auf die Originalnormalen legen (Nähte bleiben zu) */
  function verforme(f, idx, n, delta) {
    const stelle = new Uint32Array(n), wer = new Map(), P = f.subarray(0, n * 3), N = f.subarray(n * 3, n * 6);
    for (let i = 0; i < n; i++) { const k = [0, 1, 2].map(a => Math.round(P[i * 3 + a] * 1e5)).join(); if (!wer.has(k)) wer.set(k, i); stelle[i] = wer.get(k); }
    const flaechen = () => {
      const g = new Float32Array(n * 3);
      for (let t = 0; t < idx.length; t += 3) {
        const a = idx[t] * 3, b = idx[t + 1] * 3, c = idx[t + 2] * 3, ux = P[b] - P[a], uy = P[b + 1] - P[a + 1], uz = P[b + 2] - P[a + 2], vx = P[c] - P[a], vy = P[c + 1] - P[a + 1], vz = P[c + 2] - P[a + 2];
        const x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx;
        for (const e of [a, b, c]) { const s = stelle[e / 3] * 3; g[s] += x; g[s + 1] += y; g[s + 2] += z; }
      }
      for (let i = 0; i < g.length; i += 3) { const l = Math.hypot(g[i], g[i + 1], g[i + 2]) || 1; g[i] /= l; g[i + 1] /= l; g[i + 2] /= l; }
      return g;
    };
    const vor = flaechen(); for (let i = 0; i < n * 3; i++) P[i] += delta[i]; const nach = flaechen();
    let seite = 0; for (let i = 0; i < n; i++) for (let a = 0; a < 3; a++) seite += N[i * 3 + a] * vor[stelle[i] * 3 + a]; seite = seite < 0 ? -1 : 1;   /* Umlaufsinn der Dreiecke */
    for (let i = 0; i < n; i++) { const s = stelle[i] * 3, x = [0, 1, 2].map(a => N[i * 3 + a] + seite * (nach[s + a] - vor[s + a])), l = Math.hypot(...x) || 1; for (let a = 0; a < 3; a++) N[i * 3 + a] = x[a] / l; }
  }
  /* Haare, Bart und Brauen folgen der Haut: gewichtetes Mittel der 16 nächsten Kopfpunkte, gerechnet auf einem 6-mm-Raster und dazwischen gemittelt.
   * D = Verschiebung je Kopfpunkt oder eine Funktion (Kopfpunkt, Ort) -> Verschiebung */
  function feld(P, D) {
    const was = typeof D === 'function' ? D : i => D.subarray(i * 3, i * 3 + 3);
    const R = 0.006, NAH = 16, n = P.length / 3, merk = new Map(), dd = new Float64Array(NAH + 1), wer = new Int32Array(NAH + 1);
    const knoten = (a, b, c) => {
      const k = (a + 512) * 1048576 + (b + 512) * 1024 + c + 512; let e = merk.get(k); if (e) return e;
      const x = a * R, y = b * R, z = c * R; dd.fill(Infinity);
      for (let i = 0, j = 0; i < n; i++, j += 3) { const u = P[j] - x, v = P[j + 1] - y, w = P[j + 2] - z, q = u * u + v * v + w * w; if (q >= dd[NAH]) continue; let s = NAH; while (s > 0 && dd[s - 1] > q) { dd[s] = dd[s - 1]; wer[s] = wer[s - 1]; s--; } dd[s] = q; wer[s] = i; }
      const weit = Math.sqrt(dd[NAH]); let s = 0; e = [0, 0, 0];
      for (let i = 0; i < NAH; i++) { const r = Math.max(1e-5, Math.sqrt(dd[i])), w = ((weit - r) / (weit * r)) ** 2; s += w; const d = was(wer[i], x, y, z); for (let t = 0; t < 3; t++) e[t] += w * d[t]; }
      e = s > 0 ? e.map(v => v / s) : [...was(wer[0], x, y, z)]; merk.set(k, e); return e;
    };
    return (f, m) => {
      for (let i = 0; i < m * 3; i += 3) {
        const q = [f[i] / R, f[i + 1] / R, f[i + 2] / R], g = q.map(Math.floor), t = q.map((v, a) => v - g[a]);
        if (g.some(v => v < -512 || v > 510)) continue;
        for (let e = 0; e < 8; e++) { const w = (e & 1 ? t[0] : 1 - t[0]) * (e & 2 ? t[1] : 1 - t[1]) * (e & 4 ? t[2] : 1 - t[2]); if (!w) continue; const v = knoten(g[0] + (e & 1), g[1] + (e >> 1 & 1), g[2] + (e >> 2)); f[i] += w * v[0]; f[i + 1] += w * v[1]; f[i + 2] += w * v[2]; }
      }
    };
  }

  /* Unter dem Helm liegt das Haar an: Der Abstand zur Kopfhaut wird oberhalb der Ohren auf höchstens HELM gestaucht, die Reihenfolge der Strähnen bleibt.
   * Die Spieldaten kennen für Helme keine eigene Haarfassung; die für Hüte ist oben kahl, was hinter einem Glasvisier zu sehen wäre. */
  const HELM = 0.007;
  function druck(P, N) {
    let ohr = -Infinity; for (let i = 1; i < P.length; i += 3) ohr = Math.max(ohr, P[i]); ohr -= 0.208;   /* Abstand vom Scheitel, die Frau ist kleiner */
    return feld(P, (i, x, y, z) => {
      const j = i * 3, ab = (x - P[j]) * N[j] + (y - P[j + 1]) * N[j + 1] + (z - P[j + 2]) * N[j + 2]; let h = Math.max(0, Math.min(1, (y - ohr) / 0.07)); h = h * h * (3 - 2 * h);
      const weg = ab > 0 ? -h * (ab - HELM * ab / (HELM + ab)) : 0; return [N[j] * weg, N[j + 1] * weg, N[j + 2] * weg];
    });
  }

  /* ---------- alles zusammen ---------- */
  const PORT = { haar: 'hair_itemport', bart: 'beard_itemport', stoppel: 'stubble_itemport', braue: 'eyebrow_itemport', wimper: 'eyelashes_itemport', kopfhaut: 'universal_scalp_itemport', schmuck: 'piercings_itemport' };
  class Charakter {
    constructor(id, bytes, bau, figur) { this.id = id; this.bau = bau; this.figur = figur; Object.assign(this, lies(bytes)); this.form = null; }
    /* Teile der Datei, die in den gezogenen Spieldaten fehlen (Datei neuer als die Bausteine); das erste ist der Körper */
    get fehlt() { const B = this.bau; return this.teile.slice(1).filter(g => !(g in B.teile || g in B.augen || B.koepfe.includes(g) || (B.leer || []).includes(g))); }
    /* Teile der Figur für die Zonenrechnung: [{id, port}] */
    get stuecke() {
      const da = this.teile.map(g => this.bau.teile[g]).filter(Boolean);
      return [{ id: 'koerper', port: 'body', m: this.bau.figur.koerper, art: 'koerper' }, { id: 'kopf', port: 'head_itemport', m: this.bau.figur.kopf, art: 'kopf' }, { id: 'augen', port: 'eyes_itemport', m: this.bau.figur.augen, art: 'augen' },
        ...da.map((t, i) => ({ id: 'kopfteil:' + i, port: PORT[t.art], m: t.m, art: t.art, unter: t.unter || {} }))];
    }
    /* marken = was Hut oder Maske verlangen (hathair, hathair_mask, maskfacialhair), dazu 'helm' */
    modell(st, marken) {
      let key = st.m; const frisur = this.teile.map(g => this.bau.teile[g]).find(t => t && t.art === 'haar');
      if (st.art === 'kopfhaut' && frisur) key = (frisur.marken || []).map(m => st.unter[m]).find(Boolean) || key;
      else if (marken.length && st.unter) key = marken.map(m => st.unter[m]).find(Boolean) || (marken.includes('hathair_mask') && st.unter.hathair) || key;
      const helm = st.art === 'haar' && key === st.m && marken.includes('helm');
      return this.figur.lade(key, 'c' + this.id + (helm ? 'h' : ''), (t, f, idx) => this.bearbeite(st.art, t, f, idx, helm));
    }
    async bearbeite(art, t, f, idx, helm) {
      t.materialien = this.farben(art, t.materialien);
      if (art === 'koerper') return;
      const g = this.bau.gesicht, hole = async x => verschiebung(await this.figur.hole('daten/' + x.datei, 'arrayBuffer'), x, this.dna);
      if (art === 'augen') return verforme(f, idx, t.punkte, await hole(g.augen));
      if (!this.form) this.form = (async () => { const d = await hole(g.kopf), k = await this.figur.form(this.bau.figur.kopf); const P = k.f.slice(0, k.n * 3); return { d, feld: feld(P, d), druck: druck(P, k.f.slice(k.n * 3, k.n * 6)) }; })().catch(e => { this.form = null; throw e; });
      const form = await this.form;
      if (art === 'kopf') verforme(f, idx, t.punkte, form.d); else { if (helm) form.druck(f, t.punkte); form.feld(f, t.punkte); }
    }
    farben(art, alt) {
      /* Die Bilder der aufgemalten Kopfhaut sind weiß oder grau, ohne eigene Farbe: Unter einer Frisur nimmt sie die Farbe des Haaransatzes an. */
      const frisur = art === 'kopfhaut' && this.material.haar && this.material.haar.subs[0];
      if (frisur && this.teile.some(g => (this.bau.teile[g] || {}).art === 'haar')) return Object.fromEntries(Object.entries(alt).map(([i, m]) => [i, m.form === 'kappe' ? { ...m, form: 'ansatz', werte: { ...m.werte, ...frisur.werte } } : m]));
      const wahl = this.material[art], neu = {}, ziel = art === 'kopfhaut' ? [1, 2] : art === 'koerper' ? [0, 1] : [0], haut = art === 'augen' ? this.teile.map(g => this.bau.augen[g]).find(Boolean) : wahl && this.bau.haut[wahl.haut];
      for (const [i, m] of Object.entries(alt)) {
        const j = ziel.indexOf(+i), s = wahl && j >= 0 && (wahl.subs[j] || (art === 'koerper' ? wahl.subs[0] : null)), grund = haut && haut[i] || m; neu[i] = grund; if (!s) continue;
        const bilder = {}; for (const g of s.bilder) { const b = this.bau.bilder[g]; if (b) bilder[b[0]] = b[1]; }
        /* Haare: ein Wert wirkt nur, wenn das Material die Einstellung überhaupt hat. Ältere Brauen haben keine Färbung;
         * dort steht in jeder Datei dasselbe Blau, das im Spiel nie zu sehen ist. */
        const werte = grund.art === 'haar' ? Object.fromEntries(Object.entries(s.werte).filter(([n]) => n in (grund.werte || {}))) : s.werte;
        neu[i] = { ...grund, werte: { ...grund.werte, ...werte }, bilder };
      }
      return neu;
    }
  }
  root.ModenschauCharakter = { Charakter, lies, entpacke, verschiebung, crc32c };
  if (typeof module !== 'undefined') module.exports = root.ModenschauCharakter;
})(typeof window !== 'undefined' ? window : globalThis);

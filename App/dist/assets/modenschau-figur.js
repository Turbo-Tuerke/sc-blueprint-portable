"use strict";
/* Modenschau: zeichnet die Figur mit ihren Teilen (reines WebGL 2, ohne Bibliothek). Materialrechnung und Geometrieformat SCK1
 * wie im Betrachter dist/3d/index.html, dazu: mehrere Modelle gleichzeitig, Ausblenden je Körperzone, Lage je Teil (Rucksack),
 * Stoffschimmer und Bodenschatten. Für eigene Charaktere kommen Haut, Augen und Haare als eigene Shader dazu (Farbrechnung nach
 * StarBreaker, MIT-Lizenz, Copyright (c) 2026 Diogo Trindade, hier neu geschrieben). Gezeichnet wird nur, wenn sich etwas ändert. */
class ModenschauFigur {
  constructor(canvas, basis) {
    this.cv = canvas; this.basis = basis; this.stand = '';
    this.gl = canvas.getContext('webgl2', { antialias: true, alpha: false, powerPreference: 'low-power' });
    if (!this.gl) throw new Error('Dieser Browser kann kein WebGL 2. Die Figur braucht das.');
    this.modelle = new Map(); this.tex = new Map(); this.szene = []; this.bedarf = true; this.uhr = 0; this.zuletzt = 0;
    this.kam = { gier: Math.PI + 0.35, nick: 0.06, abstand: 4.1, mitte: [0, 0.94, 0] }; this.drehen = false; this.kleiner = 0; this.grund = [0.05, 0.06, 0.08];
    this.bau(); this.bedienung();
    canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); this.verloren = true; });
    canvas.addEventListener('webglcontextrestored', () => { this.verloren = false; this.modelle.clear(); this.tex.clear(); this.bau(); if (this.neuLaden) this.neuLaden(); });
    new ResizeObserver(() => { this.bedarf = true; }).observe(canvas);
    requestAnimationFrame(t => this.bild(t));
  }
  bau() {
    const gl = this.gl;
    const prog = (vs, fs, namen) => {
      const p = gl.createProgram();
      for (const [typ, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
        const s = gl.createShader(typ); gl.shaderSource(s, src); gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
        gl.attachShader(p, s);
      }
      gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
      return { p, u: Object.fromEntries(namen.map(n => [n, gl.getUniformLocation(p, n)])) };
    };
    this.haupt = prog(ModenschauFigur.VS, ModenschauFigur.FS, ['uVP', 'uM', 'uCam', 'uLeucht', 'uLicht', 'uAlpha', 'uTint', 'uF0', 'uTile', 'uGloss', 'uHatD', 'uHatN', 'uDa', 'uHaut']);
    gl.useProgram(this.haupt.p);
    ['uNorm', 'uBlend', 'uHal', 'uD0', 'uD1', 'uD2', 'uD3', 'uN0', 'uN1', 'uN2', 'uN3'].forEach((n, i) => gl.uniform1i(gl.getUniformLocation(this.haupt.p, n), i));
    const eigen = (fs, bilder, zahlen) => { const x = prog(ModenschauFigur.VS, ModenschauFigur.KOPF + fs, ['uVP', 'uM', 'uCam', 'uLicht', ...zahlen]); gl.useProgram(x.p); bilder.forEach((n, i) => gl.uniform1i(gl.getUniformLocation(x.p, n), i)); return x; };
    this.haut = eigen(ModenschauFigur.FS_HAUT, ['uNorm', 'uDiff', 'uMaske', 'uSpec', 'uFleck', 'uFleckId', 'uTattoo', 'uS1', 'uS2', 'uS3', 'uIris'], ['uAuge', 'uFarbe', 'uQuelle', 'uTon', 'uDetail', 'uFlecken', 'uKachel', 'uTatX', 'uDeckung', 'uSchminke', 'uKerbe', 'uIrisfarbe', 'uGlanz']);
    this.haar = eigen(ModenschauFigur.FS_HAAR, ['uDeck', 'uId', 'uDiff'], ['uForm', 'uMelanin', 'uTon', 'uFaerbung', 'uFaerbfarbe', 'uGlanz', 'uSpiegel', 'uGamma', 'uWeich']);
    this.boden = prog(`#version 300 es
      uniform mat4 uVP; out vec2 q; void main(){ q=vec2(float(gl_VertexID%2),float(gl_VertexID/2))*2.0-1.0; gl_Position=uVP*vec4(q.x*0.75,0.0,q.y*0.6,1.0); }`,
      `#version 300 es
      precision mediump float; in vec2 q; out vec4 o; void main(){ float d=max(0.0,1.0-length(q)); o=vec4(0.0,0.0,0.0,d*d*0.55); }`, ['uVP']);
    this.leer = gl.createVertexArray();
    this.aniso = gl.getExtension('EXT_texture_filter_anisotropic');
    const eins = c => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(c)); return t; };
    this.flach = eins([128, 128, 255, 255]); this.weiss = eins([255, 255, 255, 255]); this.schwarz = eins([0, 0, 0, 255]); this.grau = eins([128, 128, 128, 255]);
  }

  /* ---------- Laden ---------- */
  textur(pfad, ersatz) {
    if (!pfad) return { t: ersatz };
    let e = this.tex.get(pfad); if (e) return e;
    const gl = this.gl; e = { t: ersatz, eigen: null }; this.tex.set(pfad, e);
    let mal = 3; const adresse = this.basis + 'daten/' + pfad + this.stand;
    e.fertig = new Promise(ok => {
      const im = new Image();
      im.onload = () => {
        if (this.tex.get(pfad) === e) {
          const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, im); gl.generateMipmap(gl.TEXTURE_2D);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
          if (this.aniso) gl.texParameterf(gl.TEXTURE_2D, this.aniso.TEXTURE_MAX_ANISOTROPY_EXT, 8);
          e.t = e.eigen = t; this.bedarf = true;
        }
        ok(true);
      };
      im.onerror = () => { if (mal-- > 0) return void setTimeout(() => { im.src = adresse + '&' + mal; }, 300); if (this.tex.get(pfad) === e) this.tex.delete(pfad); ok(false); };
      im.src = adresse;
    });
    return e;
  }
  /* Modell mit Geometrie und Texturen; ein zweiter Aufruf bekommt dieselbe Ladung.
   * Charaktere: bearbeite(teil, punkte, indizes) verformt und färbt vor dem Hochladen, fuer unterscheidet die Fassungen. */
  lade(datei, fuer, bearbeite) {
    const key = fuer ? datei + '|' + fuer : datei; let m = this.modelle.get(key);
    if (!m) {
      m = { key, datei, teile: [] }; this.modelle.set(key, m);
      m.fertig = this.holeModell(m, bearbeite).catch(e => { if (this.modelle.get(key) === m) this.modelle.delete(key); throw e; });
    }
    m.benutzt = ++this.uhr;
    return m.fertig.then(() => m);
  }
  /* bei einem kurzen Aussetzer (auch mitten im Empfang) bis zu dreimal neu versuchen */
  async hole(pfad, art, mal = 3) {
    let r; const ab = new AbortController(); try { r = await fetch(this.basis + pfad + this.stand, { signal: ab.signal }); if (r.ok) return art === 'arrayBuffer' ? await this.empfang(r, mal ? ab : null) : await r[art](); } catch (e) { if (!mal) throw e; await new Promise(ok => setTimeout(ok, 300)); return this.hole(pfad, art, mal - 1); }
    throw new Error('Modell nicht lesbar (' + r.status + ')');
  }
  /* Große Dateien bleiben unter Windows selten mitten im Empfang rund 19 s stehen, wenn der Browser gerade rechnet: nach 3 s ohne neue Daten abbrechen, hole() fragt neu */
  async empfang(r, ab) {
    const leser = r.body.getReader(), stuecke = []; let n = 0, still = 0;
    const uhr = ab && setInterval(() => { if (++still > 6) ab.abort(); }, 500);
    try { for (;;) { const { done, value } = await leser.read(); if (done) break; still = 0; stuecke.push(value); n += value.length; } } finally { clearInterval(uhr); }
    const aus = new Uint8Array(n); let o = 0; for (const s of stuecke) { aus.set(s, o); o += s.length; } return aus.buffer;
  }
  /* unverformte Punkte des ersten Teils: {f, n} */
  async form(datei) { const t = (await this.hole('modell/' + datei + '.json', 'json')).teile[0]; return { f: ModenschauFigur.auspacken(await this.hole('daten/' + t.datei, 'arrayBuffer'), t.punkte, t.indizes).f, n: t.punkte }; }
  async holeModell(m, bearbeite) {
    const d = await this.hole('modell/' + m.datei + '.json', 'json'), gl = this.gl, warten = [];
    m.teile = await Promise.all(d.teile.map(async t => {
      const { f, idx } = ModenschauFigur.auspacken(await this.hole('daten/' + t.datei, 'arrayBuffer'), t.punkte, t.indizes), n = t.punkte;
      const laenge = t.laenge ? new Uint8Array(await this.hole('daten/' + t.laenge, 'arrayBuffer')) : null; if (bearbeite) await bearbeite(t, f, idx);
      const vao = gl.createVertexArray(), puffer = []; gl.bindVertexArray(vao);
      const put = (von, bis, ort, je) => { const b = gl.createBuffer(); puffer.push(b); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, f.subarray(n * von, n * bis), gl.STATIC_DRAW); gl.enableVertexAttribArray(ort); gl.vertexAttribPointer(ort, je, gl.FLOAT, false, 0, 0); };
      put(0, 3, 0, 3); put(3, 6, 1, 3); put(6, 10, 2, 4); put(10, 12, 3, 2);
      if (laenge) { const b = gl.createBuffer(); puffer.push(b); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, laenge, gl.STATIC_DRAW); gl.enableVertexAttribArray(4); gl.vertexAttribPointer(4, 1, gl.UNSIGNED_BYTE, true, 0, 0); }
      const e = gl.createBuffer(); puffer.push(e); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, e); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, idx, gl.STATIC_DRAW); gl.bindVertexArray(null);
      const refs = new Set(JSON.stringify(t.materialien).match(/tex\/[^"]+/g) || []);
      for (const r of refs) warten.push(this.textur(r, this.weiss).fertig);
      return { ...t, vao, puffer, refs };
    }));
    await Promise.all(warten);
  }
  /* höchstens 36 Modelle im Speicher; was gerade zu sehen ist, bleibt immer */
  raeume() {
    const da = new Set(this.szene.map(s => s.modell)), alt = [...this.modelle.values()].filter(m => !da.has(m) && m.teile.length).sort((a, b) => a.benutzt - b.benutzt);
    while (this.modelle.size > 36 && alt.length) { const m = alt.shift(); this.modelle.delete(m.key); for (const t of m.teile) { this.gl.deleteVertexArray(t.vao); t.puffer.forEach(b => this.gl.deleteBuffer(b)); } }
    const offen = [...this.modelle.values()].some(m => !m.teile.length); if (offen) return;
    const braucht = new Set(); for (const m of this.modelle.values()) for (const t of m.teile) t.refs.forEach(r => braucht.add(r));
    for (const [p, e] of this.tex) if (!braucht.has(p)) { if (e.eigen) this.gl.deleteTexture(e.eigen); this.tex.delete(p); }
  }
  /* szene: [{modell, palette, aus:Set verdeckter Zonen, lage:16 Zahlen|null}] */
  zeige(szene) {
    for (const s of szene) { s.farben = new Map(); for (const t of s.modell.teile) for (const [k, mat] of Object.entries(t.materialien)) s.farben.set(mat, this.werte(mat, s.palette || {}, s.haut)); }
    this.szene = szene; this.bedarf = true; this.raeume();
  }
  static auspacken(buf, n, m) {
    const kopf = new Uint32Array(buf, 0, 5);
    if (kopf[0] !== 0x314B4353) return { f: new Float32Array(buf, 0, n * 12), idx: new Uint32Array(buf, n * 48, m) };
    const g = new Float32Array(buf, 20, 10), f = new Float32Array(n * 12), pad = x => (x + 3) & ~3; let o = 64;
    const p = new Uint16Array(buf, o, n * 3); o = pad(o + n * 6); const no = new Int16Array(buf, o, n * 3); o = pad(o + n * 6);
    const ta = new Int8Array(buf, o, n * 4); o = pad(o + n * 4); const uv = new Uint16Array(buf, o, n * 2); o = pad(o + n * 4);
    for (let i = 0; i < n * 3; i++) { const k = i % 3; f[i] = g[k] + p[i] / 65535 * (g[3 + k] - g[k]); f[n * 3 + i] = no[i] / 32767; }
    for (let i = 0; i < n * 4; i++) f[n * 6 + i] = Math.max(-1, ta[i] / 127);
    for (let i = 0; i < n * 2; i++) { const k = i % 2; f[n * 10 + i] = g[6 + k] + uv[i] / 65535 * (g[8 + k] - g[6 + k]); }
    return { f, idx: kopf[4] === 2 ? Uint32Array.from(new Uint16Array(buf, o, m)) : new Uint32Array(buf, o, m) };
  }
  /* feste Werte eines Materials für diese Palette */
  werte(mat, pal, haut) {
    if (mat.art === 'haut' || mat.art === 'auge') return this.werteHaut(mat);
    if (mat.art === 'haar') return this.werteHaar(mat);
    const u = { tint: new Float32Array(12), f0: new Float32Array(12), kachel: new Float32Array(4), glanz: new Float32Array(4), hatD: [0, 0, 0, 0], hatN: [0, 0, 0, 0], da: [0, 0, 0, 0], tex: new Array(11).fill(null), alpha: 1, leucht: [0, 0, 0], haut: haut && mat.shader !== 'Eye' ? 1 : 0 };
    const lin = c => Math.pow(c / 255, 2.2), T = (p, ers) => p ? this.textur(p, ers) : { t: ers };
    if (mat.art === 'schicht') {
      u.tex[0] = T(mat.ddn, this.flach); u.tex[1] = T(mat.blend, this.weiss); u.tex[2] = T(mat.hal, this.weiss);
      /* Maske: Rot = Schicht 1, Grün = Schicht 2, Blau = Schicht 3, der Rest ist Schicht 4 (an Hosen mit Farbe im Namen geprüft).
       * Platz 0 im Shader ist der Rest, danach Rot, Grün, Blau; ohne Maske gilt nur die erste Schicht. */
      const da = [0, 1, 2, 3].filter(i => mat.schichten[i]), rest = mat.blend ? da[da.length - 1] : da[0];
      [rest, 0, 1, 2].forEach((von, i) => {
        const L = mat.schichten[von]; if (!L || (i && von === rest)) return; u.da[i] = 1;
        const e = pal[['', 'A', 'B', 'C'][L.palette] || ''], pf = e ? e[0].map(lin) : [1, 1, 1], metall = L.faerbt === 2 || Math.max(...L.spiegel) > 0.2;
        for (let k = 0; k < 3; k++) { u.tint[i * 3 + k] = L.farbe[k] * (metall ? 1 : L.tint[k] * pf[k]); u.f0[i * 3 + k] = L.spiegel[k] * (metall ? L.tint[k] * pf[k] : 1); }
        u.kachel[i] = L.kachelung; u.glanz[i] = Math.min(0.95, L.glanz * L.glanzmal * (e ? e[1] / 255 : 1));
        u.hatD[i] = L.diff ? 1 : 0; u.hatN[i] = L.norm ? 1 : 0; u.tex[3 + i] = T(L.diff, this.weiss); u.tex[7 + i] = T(L.norm, this.flach);
      });
      if (!mat.blend) u.da[1] = u.da[2] = u.da[3] = 0;
    } else {
      const glas = mat.art === 'glas', f = mat.farbe || [1, 1, 1], s = mat.spiegel || [0.04, 0.04, 0.04];
      u.da[0] = 1; u.kachel[0] = 1; u.tex[0] = T(mat.norm, this.flach); u.tex[3] = T(mat.diff, this.weiss); u.hatD[0] = mat.diff && !glas ? 1 : 0;
      for (let k = 0; k < 3; k++) { u.tint[k] = glas ? f[k] * 0.05 : f[k]; u.f0[k] = glas ? 0.06 : Math.min(0.9, s[k]); }
      u.glanz[0] = glas ? 0.96 : Math.min(0.95, mat.glanz == null ? 0.5 : mat.glanz); if (glas) u.alpha = 0.16;
    }
    for (let i = 0; i < 11; i++) if (!u.tex[i]) u.tex[i] = { t: i === 0 || i >= 7 ? this.flach : this.weiss };
    if (mat.leuchtkraft > 0) { const l = mat.leuchten && Math.max(...mat.leuchten) > 0 ? mat.leuchten : [1, 1, 1]; u.leucht = l.map(x => x * Math.min(1, mat.leuchtkraft) * 6); }
    return u;
  }

  /* gang: 0 deckend, 1 aufgemalt (Kopfhaut, Flaum), 2 Haarsträhnen, 3 durchsichtig */
  werteHaut(mat) {
    const w = mat.werte || {}, b = mat.bilder || {}, T = (p, e) => this.textur(p, e), z = (n, v) => typeof w[n] === 'number' ? w[n] : v, f = (n, v) => Array.isArray(w[n]) ? w[n] : v, auge = mat.art === 'auge';
    const kachel = n => [z(n + 'NumTilesU', 8), z(n + 'NumTilesV', 8), z(n + 'OffsetU', 0), z(n + 'OffsetV', 0)], lagen = [1, 2, 3];
    return { prog: this.haut, gang: 0, alpha: 1,
      tex: [T(mat.norm, this.flach), T(mat.diff, this.weiss), T(mat.maske, this.schwarz), T(mat.spec, this.weiss), T(b.fleck, this.schwarz), T(b.fleckid, this.weiss), T(b.tattoo, this.weiss), ...lagen.map(i => T(b['schminke' + i], this.schwarz)), T(mat.iris, this.schwarz)],
      zahl: [['uAuge', '1f', auge ? 1 : 0], ['uFarbe', '3fv', mat.farbe || [1, 1, 1]], ['uQuelle', '3fv', f('SourceAverageColor', [1, 1, 1])], ['uTon', '3fv', f('FinalSkinTone', f('SourceAverageColor', [1, 1, 1]))], ['uDetail', '1f', mat.ton ? z('SourceDetail', 1) : -1],
        ['uFlecken', '4fv', b.fleck && b.fleckid ? [z('FrecklesAmount', 0), z('FrecklesOpacity', 0), z('SunSpotsAmount', 0), z('SunSpotsOpacity', 0)] : [0, 0, 0, 0]], ['uKachel', '4fv', [...kachel('Tattoo'), ...lagen.flatMap(i => kachel('Makeup' + i))]],
        ['uTatX', '4fv', [z('TattooHueRotation', 0), z('TattooAge', 0), z('TattooMirror', 0), b.tattoo ? 1 : 0]], ['uDeckung', '3fv', lagen.flatMap(i => ['R', 'G', 'B'].map(c => b['schminke' + i] ? z('Makeup' + i + 'Opacity' + c, 1) : 0))],
        ['uSchminke', '3fv', lagen.flatMap(i => ['R', 'G', 'B'].flatMap(c => f('Makeup' + i + 'Diffuse' + c, [0.5, 0.5, 0.5])))], ['uKerbe', '3fv', lagen.map(i => z('Makeup' + i + 'CavityWeight', 0))], ['uIrisfarbe', '3fv', f('IrisColor', [0.25, 0.25, 0.25])], ['uGlanz', '1f', mat.glanz == null ? 0.5 : mat.glanz]] };
  }
  werteHaar(mat) {
    const w = mat.werte || {}, z = (n, v) => typeof w[n] === 'number' ? w[n] : v, f = (n, v) => Array.isArray(w[n]) ? w[n] : v, form = { karte: 0, flaum: 1, kappe: 2, ansatz: 3 }[mat.form] || 0;
    return { prog: this.haar, gang: form ? 1 : 2, alpha: 1, tex: [this.textur(mat.deck, this.weiss), this.textur(mat.id, form === 1 ? this.schwarz : this.grau), this.textur(mat.diff, this.weiss)],
      zahl: [['uForm', '1f', form], ['uMelanin', '4fv', [z('BaseMelanin', 0.6), z('BaseMelaninRedness', 0), z('BaseMelaninVariation', 0), mat.id ? 1 : 0]], ['uTon', '3fv', f('BaseTintColor', [1, 1, 1])], ['uFaerbung', '4fv', [z('DyeAmount', 0), z('DyePigmentVariation', 0), z('DyeShift', 0), z('DyeFadeout', 0)]],
        ['uFaerbfarbe', '3fv', f('DyeColor', [1, 1, 1])], ['uGlanz', '1f', z('Smoothness', 0.6)], ['uSpiegel', '1f', z('SpecularMultiplier', 1)], ['uGamma', '1f', z('OpacityMapGamma', 1)], ['uWeich', '1f', /brow/i.test(mat.name) ? 0.55 : 1]] };
  }

  /* ---------- Bedienung ---------- */
  bedienung() {
    const cv = this.cv, k = this.kam, zeiger = new Map(); let schieb = false;
    const grenze = a => Math.max(0.6, Math.min(7, a)), wach = () => { this.bedarf = true; };
    const aus = () => { if (this.drehen) { this.drehen = false; if (this.beiStopp) this.beiStopp(); } };
    cv.addEventListener('pointerdown', e => { cv.setPointerCapture(e.pointerId); zeiger.set(e.pointerId, [e.clientX, e.clientY]); schieb = e.button === 2 || e.shiftKey; aus(); });
    for (const ev of ['pointerup', 'pointercancel']) cv.addEventListener(ev, e => zeiger.delete(e.pointerId));
    cv.addEventListener('pointermove', e => {
      const alt = zeiger.get(e.pointerId); if (!alt) return; const dx = e.clientX - alt[0], dy = e.clientY - alt[1];
      const weite = () => { const [a, b] = [...zeiger.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]); };
      if (zeiger.size === 2) { const vor = weite(); zeiger.set(e.pointerId, [e.clientX, e.clientY]); k.abstand = grenze(k.abstand * vor / Math.max(1, weite())); return wach(); }
      zeiger.set(e.pointerId, [e.clientX, e.clientY]);
      if (schieb) k.mitte[1] = Math.max(0, Math.min(1.9, k.mitte[1] + dy * k.abstand * 0.0009));
      else { k.gier -= dx * 0.008; k.nick = Math.max(-0.5, Math.min(1.3, k.nick + dy * 0.005)); }
      wach();
    });
    cv.addEventListener('wheel', e => { e.preventDefault(); k.abstand = grenze(k.abstand * Math.exp(e.deltaY * 0.001)); wach(); }, { passive: false });
    cv.addEventListener('contextmenu', e => e.preventDefault()); cv.addEventListener('dblclick', () => this.blick('ganz'));
    cv.addEventListener('keydown', e => {
      const t = { ArrowLeft: () => k.gier -= 0.15, ArrowRight: () => k.gier += 0.15, ArrowUp: () => k.abstand = grenze(k.abstand * 0.9), ArrowDown: () => k.abstand = grenze(k.abstand * 1.1) }[e.key];
      if (t) { e.preventDefault(); aus(); t(); wach(); }
    });
  }
  blick(art) {
    const k = this.kam, z = { ganz: [0.94, 4.1], kopf: [1.66 - this.kleiner, 1.15], torso: [1.28 - this.kleiner * 0.7, 1.9], beine: [0.6, 2.3], fuesse: [0.16, 1.3] }[art] || [0.94, 4.1];
    k.mitte = [0, z[0], 0]; k.abstand = z[1]; k.nick = 0.06; this.bedarf = true;
  }

  /* ---------- Zeichnen ---------- */
  static mal(a, b) { const o = new Float32Array(16); for (let s = 0; s < 4; s++) for (let z = 0; z < 4; z++) { let v = 0; for (let k = 0; k < 4; k++) v += a[k * 4 + z] * b[s * 4 + k]; o[s * 4 + z] = v; } return o; }
  kamera(w, h) {
    const k = this.kam, f = 1 / Math.tan(32 * Math.PI / 360) * Math.min(1, w / h * 1.25), nah = 0.1, fern = 20, cp = Math.cos(k.nick);
    const auge = [k.mitte[0] + Math.sin(k.gier) * cp * k.abstand, k.mitte[1] + Math.sin(k.nick) * k.abstand, k.mitte[2] + Math.cos(k.gier) * cp * k.abstand];
    const P = [f / (w / h), 0, 0, 0, 0, f, 0, 0, 0, 0, (fern + nah) / (nah - fern), -1, 0, 0, 2 * fern * nah / (nah - fern), 0];
    const n = a => { const l = Math.hypot(...a) || 1; return a.map(x => x / l); }, x3 = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], d = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    const z = n(auge.map((v, i) => v - k.mitte[i])), x = n(x3([0, 1, 0], z)), y = x3(z, x);
    return { auge, m: ModenschauFigur.mal(P, [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -d(x, auge), -d(y, auge), -d(z, auge), 1]) };
  }
  zeichne(gang) {
    const gl = this.gl, U = this.haupt.u; let jetzt = null;
    for (const s of this.szene) {
      let wo = null;
      for (const t of s.modell.teile) {
        gl.bindVertexArray(t.vao);
        for (const sn of t.teilnetze) {
          if (sn.zone !== undefined && s.aus.has(sn.zone)) continue;
          const mat = t.materialien[sn.material], u = mat && s.farben.get(mat); if (!u || (u.prog ? u.gang : u.alpha < 1 ? 3 : 0) !== gang) continue;
          const pr = u.prog || this.haupt; if (jetzt !== pr) { gl.useProgram(pr.p); jetzt = pr; wo = null; } if (wo !== pr) { gl.uniformMatrix4fv(pr.u.uM, false, s.lage || ModenschauFigur.EINS); wo = pr; }
          for (let i = 0; i < u.tex.length; i++) { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, u.tex[i].t); }
          if (u.prog) { for (const [n, art, v] of u.zahl) gl['uniform' + art](u.prog.u[n], v); gl.drawElements(gl.TRIANGLES, sn.anzahl, gl.UNSIGNED_INT, sn.erster * 4); continue; }
          gl.uniform3fv(U.uTint, u.tint); gl.uniform3fv(U.uF0, u.f0); gl.uniform1fv(U.uTile, u.kachel); gl.uniform1fv(U.uGloss, u.glanz);
          gl.uniform4fv(U.uHatD, u.hatD); gl.uniform4fv(U.uHatN, u.hatN); gl.uniform4fv(U.uDa, u.da); gl.uniform3fv(U.uLeucht, u.leucht); gl.uniform1f(U.uAlpha, u.alpha); gl.uniform1f(U.uHaut, u.haut);
          gl.drawElements(gl.TRIANGLES, sn.anzahl, gl.UNSIGNED_INT, sn.erster * 4);
        }
      }
    }
  }
  bild(t) {
    requestAnimationFrame(x => this.bild(x));
    if (this.verloren) return;
    const dpr = Math.min(1.5, window.devicePixelRatio || 1), w = Math.round(this.cv.clientWidth * dpr), h = Math.round(this.cv.clientHeight * dpr); if (!w || !h) return;
    if (this.cv.width !== w || this.cv.height !== h) { this.cv.width = w; this.cv.height = h; this.bedarf = true; }
    if (!this.bedarf && !(this.drehen && t - this.zuletzt >= 32)) return;
    if (this.drehen) this.kam.gier += Math.min(0.1, (t - this.zuletzt) / 1000) * 0.4;
    this.zuletzt = t; this.bedarf = false; this.male(w, h);
  }
  male(w, h) {
    const gl = this.gl, { m, auge } = this.kamera(w, h);
    gl.viewport(0, 0, w, h); gl.clearColor(...this.grund, 1); gl.depthMask(true); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.enable(gl.DEPTH_TEST); gl.disable(gl.CULL_FACE);
    gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    if (auge[1] > 0) { gl.useProgram(this.boden.p); gl.uniformMatrix4fv(this.boden.u.uVP, false, m); gl.bindVertexArray(this.leer); gl.depthMask(false); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); gl.depthMask(true); }
    for (const x of [this.haupt, this.haut, this.haar]) { gl.useProgram(x.p); gl.uniformMatrix4fv(x.u.uVP, false, m); gl.uniform3fv(x.u.uCam, auge); gl.uniform1f(x.u.uLicht, this.kam.gier + 0.6); }
    gl.vertexAttrib4f(4, 1, 0, 0, 1); gl.disable(gl.BLEND); this.zeichne(0);
    gl.enable(gl.BLEND); gl.depthMask(false); gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(-2, -2); this.zeichne(1); gl.disable(gl.POLYGON_OFFSET_FILL); gl.depthMask(true); gl.disable(gl.BLEND);
    gl.enable(gl.SAMPLE_ALPHA_TO_COVERAGE); this.zeichne(2); gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);
    gl.enable(gl.BLEND); gl.depthMask(false); this.zeichne(3); gl.depthMask(true); gl.disable(gl.BLEND); gl.bindVertexArray(null);
  }
  /* Rucksack: im Spiel steht die eigene Lage am Haltepunkt (auf) und die Lage des Haltepunkts am Brustpanzer (halt).
   * Ort = Rh · Raᵀ · (v − ta) + th, danach vom Spiel (Z oben) in die Ansicht (Y oben) gedreht. */
  static lage(auf, halt) {
    const [Ra, ta] = auf, [Rh, th] = halt, R = [0, 1, 2].map(z => [0, 1, 2].map(s => [0, 1, 2].reduce((v, k) => v + Rh[z * 3 + k] * Ra[s * 3 + k], 0)));
    const t = [0, 1, 2].map(z => th[z] - R[z].reduce((v, r, s) => v + r * ta[s], 0));
    const A = [[1, 0, 0], [0, 0, 1], [0, -1, 0]], mul = (X, Y) => X.map(r => [0, 1, 2].map(s => r[0] * Y[0][s] + r[1] * Y[1][s] + r[2] * Y[2][s])), At = [0, 1, 2].map(z => A.map(r => r[z]));
    const V = mul(mul(A, R), At), q = A.map(r => r[0] * t[0] + r[1] * t[1] + r[2] * t[2]);
    return new Float32Array([V[0][0], V[1][0], V[2][0], 0, V[0][1], V[1][1], V[2][1], 0, V[0][2], V[1][2], V[2][2], 0, q[0], q[1], q[2], 1]);
  }
}
ModenschauFigur.EINS = new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
ModenschauFigur.VS = `#version 300 es
layout(location=0) in vec3 aPos; layout(location=1) in vec3 aNor; layout(location=2) in vec4 aTan; layout(location=3) in vec2 aUV; layout(location=4) in float aLen;
uniform mat4 uVP,uM; out float vLen; out vec3 vPos; out vec3 vNor; out vec4 vTan; out vec2 vUV;
void main(){ vec4 p=uM*vec4(aPos,1.0); vPos=p.xyz; vNor=mat3(uM)*aNor; vTan=vec4(mat3(uM)*aTan.xyz,aTan.w); vUV=aUV; vLen=aLen; gl_Position=uVP*p; }`;
/* gemeinsamer Anfang aller Materialien: Licht, Umgebung, Tonwerte */
ModenschauFigur.KOPF = `#version 300 es
precision highp float;
in vec3 vPos; in vec3 vNor; in vec4 vTan; in vec2 vUV; in float vLen; out vec4 o;
uniform vec3 uCam; uniform float uLicht;
const float PI=3.14159265;
vec3 lin(vec3 c){ return pow(c,vec3(2.2)); }
vec3 himmel(vec3 r){
  vec3 c=mix(vec3(0.05,0.053,0.06),vec3(0.42,0.47,0.56),smoothstep(-0.25,0.7,r.y));
  return c+vec3(1.0,0.95,0.86)*pow(max(0.0,dot(r,normalize(vec3(sin(uLicht)*0.7,0.6,cos(uLicht)*0.7)))),24.0)*1.6; }
vec3 aces(vec3 x){ return clamp((x*(2.51*x+0.03))/(x*(2.43*x+0.59)+0.14),0.0,1.0); }
void lichter(out vec3 L[3], out vec3 C[3]){
  L[0]=normalize(vec3(sin(uLicht)*0.8,0.75,cos(uLicht)*0.8)); C[0]=vec3(1.0,0.96,0.9)*3.2;
  L[1]=normalize(vec3(sin(uLicht+2.3)*0.9,0.25,cos(uLicht+2.3)*0.9)); C[1]=vec3(0.55,0.68,0.95)*1.4;
  L[2]=normalize(vec3(sin(uLicht-1.5)*0.9,0.35,cos(uLicht-1.5)*0.9)); C[2]=vec3(1.0,0.92,0.84)*1.5;
}
vec3 beleuchte(vec3 alb, vec3 f0, float glanz, float ao, vec3 N, vec3 n, vec3 V, float haut, vec3 leucht, out vec3 spiegel){
  float rauh=clamp(1.0-glanz,0.08,1.0), a=rauh*rauh, a2=a*a, NdV=max(dot(n,V),0.001);
  float stoff=smoothstep(0.35,0.65,rauh)*(1.0-smoothstep(0.08,0.2,max(f0.r,max(f0.g,f0.b))))*(1.0-haut);   /* matte, nicht metallische Flächen */
  vec3 L[3], C[3]; lichter(L,C);
  vec3 farbe=vec3(0.0), glanzlicht=vec3(0.0);
  for (int i=0;i<3;i++){ float roh=dot(n,L[i]);
    farbe+=haut*alb*vec3(1.0,0.35,0.22)*max(0.0,(roh+0.35)/1.35)*0.10*C[i];   /* Haut: rötlicher Übergang in den Schatten */
    float NdL=max(roh,0.0); if (NdL<=0.0) continue; vec3 H=normalize(L[i]+V); float NdH=max(dot(n,H),0.0), VdH=max(dot(V,H),0.0);
    float D=a2/(PI*pow(NdH*NdH*(a2-1.0)+1.0,2.0)), k=(rauh+1.0)*(rauh+1.0)/8.0, G=(NdL/(NdL*(1.0-k)+k))*(NdV/(NdV*(1.0-k)+k));
    vec3 F=f0+(1.0-f0)*pow(1.0-VdH,5.0); farbe+=alb*(1.0-F)/PI*C[i]*NdL; glanzlicht+=D*G*F/(4.0*NdL*NdV+0.001)*C[i]*NdL; }
  vec3 um=mix(vec3(0.09,0.085,0.08),vec3(0.30,0.33,0.38),n.y*0.5+0.5);
  vec3 Fr=f0+(max(vec3(1.0-rauh),f0)-f0)*pow(1.0-NdV,5.0);
  spiegel=glanzlicht+himmel(reflect(-V,n))*Fr*mix(1.0,0.25,rauh)*ao;
  farbe+=alb*um*ao+alb*leucht;
  farbe+=stoff*(0.010+0.05*pow(1.0-NdV,2.5))*(um*2.0+C[0]*0.25*max(dot(n,L[0]),0.0))*ao;   /* feine Fasern fangen Licht: dunkler Stoff bleibt lesbar */
  return farbe;
}`;
ModenschauFigur.FS = ModenschauFigur.KOPF + `
uniform sampler2D uNorm,uBlend,uHal,uD0,uD1,uD2,uD3,uN0,uN1,uN2,uN3;
uniform vec3 uTint[4]; uniform vec3 uF0[4]; uniform float uTile[4]; uniform float uGloss[4];
uniform vec4 uHatD,uHatN,uDa; uniform vec3 uLeucht; uniform float uAlpha,uHaut;
void schicht(int i, sampler2D d, sampler2D n, float w, inout vec3 alb, inout vec3 f0, inout float gl, inout vec2 fein){
  vec2 q=vUV*uTile[i]; vec3 c=lin(texture(d,q).rgb); vec2 xy=texture(n,q).rg*2.0-1.0;   /* immer lesen: sonst fehlen an Schichtkanten die Mip-Stufen */
  alb+=w*mix(vec3(1.0),c,uHatD[i])*uTint[i]; f0+=w*uF0[i]; gl+=w*uGloss[i]; fein+=w*xy*uHatN[i];
}
void main(){
  vec4 bl=texture(uBlend,vUV), hal=texture(uHal,vUV);
  /* Platz 1–3 = Rot, Grün, Blau der Maske, Platz 0 = der Rest (Zuordnung siehe werte) */
  float w2=bl.r*uDa.y, w3=bl.g*uDa.z, w4=bl.b*uDa.w, s=w2+w3+w4; if (s>1.0){ w2/=s; w3/=s; w4/=s; s=1.0; }
  vec3 alb=vec3(0.0), f0=vec3(0.0); float glanz=0.0; vec2 fein=vec2(0.0);
  schicht(0,uD0,uN0,1.0-s,alb,f0,glanz,fein); schicht(1,uD1,uN1,w2,alb,f0,glanz,fein); schicht(2,uD2,uN2,w3,alb,f0,glanz,fein); schicht(3,uD3,uN3,w4,alb,f0,glanz,fein);
  float ao=hal.g; alb*=mix(0.72,1.0,hal.r);
  vec3 V=normalize(uCam-vPos), N=normalize(vNor); if (dot(N,V)<0.0) N=-N;
  vec3 T=normalize(vTan.xyz-N*dot(N,vTan.xyz)), B=cross(N,T)*vTan.w;
  vec2 nxy=texture(uNorm,vUV).rg*2.0-1.0+fein*0.55;
  vec3 n=normalize(T*nxy.x+B*nxy.y+N*sqrt(max(0.05,1.0-dot(nxy,nxy))));
  vec3 spiegel, farbe=beleuchte(alb,f0,glanz,ao,N,n,V,uHaut,uLeucht,spiegel);
  float al=uAlpha<1.0 ? clamp(uAlpha+max(max(spiegel.r,spiegel.g),spiegel.b)*0.8,0.0,1.0) : 1.0;
  o=vec4(pow(aces(farbe+spiegel),vec3(1.0/2.2)),al);
}`;
/* Haut und Auge. Haut: Hautton der Datei über das Hautbild legen (Maske Rot = wo, Grün = wie viel Eigenzeichnung), dann Flecken, Tätowierung, drei Lagen Schminke */
ModenschauFigur.FS_HAUT = `
uniform sampler2D uNorm,uDiff,uMaske,uSpec,uFleck,uFleckId,uTattoo,uS1,uS2,uS3,uIris;
uniform float uAuge,uDetail,uGlanz; uniform vec3 uFarbe,uQuelle,uTon,uIrisfarbe,uKerbe; uniform vec4 uFlecken,uTatX,uKachel[4]; uniform vec3 uDeckung[3],uSchminke[9];
float hell(vec3 c){ return dot(c,vec3(0.2126,0.7152,0.0722)); }
vec3 sat(vec3 c){ return clamp(c,0.0,1.0); } float sat(float c){ return clamp(c,0.0,1.0); }
vec3 srgb(vec3 c){ return mix(c/12.92,pow((c+0.055)/1.055,vec3(2.4)),step(0.04045,c)); }
vec3 hautton(vec3 a, vec2 m){
  vec3 d=abs(a-uQuelle); float d1=max(d.r,max(d.g,d.b)), d2=hell(uTon)-hell(uQuelle), e=mix(uDetail,min(uDetail,1.0),sat(d1*4.0));
  e*=(d2<0.0 ? 1.0+sat(-2.0*d2) : 1.0/(1.0+sat(d2)))*m.g;
  vec3 r=a/max(uQuelle,vec3(1e-6)); r.gb=mix(r.gb,vec2(r.g*0.7+r.b*0.3),sat(4.0*abs(uQuelle.g-uTon.g)));
  return mix(a,sat(pow(max(r,vec3(1e-5)),vec3(e))*uTon),m.r); }
vec3 fleck(vec3 a, float menge, float deck, float m, float id){
  float k=menge>=id ? m*deck : 0.0, dunkel=1.0-sat((hell(a)-0.004)/0.396);
  return mix(a,mix(vec3(0.53948,0.15896,0.06848),vec3(0.00439,0.00304,0.00182),min(1.0,dunkel+(1.0-id)*0.2)),k); }
vec2 kachel(vec4 k){ vec2 z=max(k.xy,vec2(1.0)), q=vUV-0.0625*vec2(8.0-z.x+mod(z.x,2.0),8.0-z.y-mod(z.y,2.0)); q+=0.125*vec2(-k.z,k.w); return q/(0.125*z); }
float drin(vec2 q){ return step(0.0,q.x)*step(q.x,0.9999)*step(0.0,q.y)*step(q.y,0.9999); }
vec3 dreheFarbe(vec3 c, float w){ float s=sin(w), k=cos(w), t=(1.0-k)/3.0, u=0.57735*s; vec3 r=sqrt(c);
  vec3 x=vec3(dot(vec3(k+t,t-u,t+u),r),dot(vec3(t+u,k+t,t-u),r),dot(vec3(t-u,t+u,k+t),r)); x=sat(x); return x*x; }
vec3 schminke(vec3 a, int i, vec2 q, vec3 m, float kerbe){
  vec3 k=m*uDeckung[i]*drin(q); k.g*=1.0-k.r; k.b*=max(0.0,1.0-k.r-k.g); k*=mix(1.0,kerbe,uKerbe[i]); vec3 r=a*(1.0-k.r-k.g-k.b);
  for (int j=0;j<3;j++){ vec3 c=uSchminke[i*3+j]; r+=c*sat(0.45/max(0.01,dot(c,vec3(0.1,0.7,0.2))))*k[j]; } return r; }
void main(){
  vec3 V=normalize(uCam-vPos), N=normalize(vNor); if (dot(N,V)<0.0) N=-N;
  vec3 T=normalize(vTan.xyz-N*dot(N,vTan.xyz)), B=cross(N,T)*vTan.w; vec2 nxy=texture(uNorm,vUV).rg*2.0-1.0;
  vec3 n=normalize(T*nxy.x+B*nxy.y+N*sqrt(max(0.05,1.0-dot(nxy,nxy)))), roh=srgb(texture(uDiff,vUV).rgb), a=roh*uFarbe, f0=vec3(0.03); float kerbe=1.0, iris=texture(uIris,vUV).r;
  vec4 fm=texture(uFleck,vUV), fi=texture(uFleckId,vUV); vec2 tq=kachel(uKachel[0]), q1=kachel(uKachel[1]), q2=kachel(uKachel[2]), q3=kachel(uKachel[3]);
  if (uTatX.z!=0.0){ tq.x=uTatX.z==2.0 ? tq.x : 1.0-tq.x; tq.x=uTatX.z==1.0 ? abs(tq.x*2.0-1.0) : tq.x*2.0-1.0; }
  vec3 tinte=srgb(texture(uTattoo,tq).rgb), m1=texture(uS1,q1).rgb, m2=texture(uS2,q2).rgb, m3=texture(uS3,q3).rgb, mk=texture(uMaske,vUV).rgb, sp=texture(uSpec,vUV).rgb;
  if (uAuge>0.5) a=mix(sat(2.0*uIrisfarbe*roh),roh,pow(1.0-iris,8.0)); else {
    if (uDetail>=0.0) a=hautton(a,mk.rg);
    a=fleck(a,uFlecken.x,uFlecken.y,fm.r,fi.r); a=fleck(a,uFlecken.z,uFlecken.w,fm.g,fi.g);
    if (uTatX.x!=0.0) tinte=dreheFarbe(tinte,uTatX.x*2.0*PI); tinte.rg=sat(vec3(tinte.rg+0.1*uTatX.y,0.0)).rg;
    a*=mix(vec3(1.0),tinte,sat(1.0-uTatX.y*0.3)*uTatX.w*drin(tq));
    kerbe=hell(srgb(sp)); a=schminke(a,0,q1,m1,kerbe); a=schminke(a,1,q2,m2,kerbe); a=schminke(a,2,q3,m3,kerbe); }
  vec3 spiegel, farbe=beleuchte(a,f0,uGlanz,mix(1.0,kerbe,0.6),N,n,V,1.0-uAuge,vec3(0.0),spiegel);
  o=vec4(pow(aces(farbe+spiegel*mix(0.35,1.0,kerbe)),vec3(1.0/2.2)),1.0);
}`;
/* Haare: Grundfarbe aus Melanin, darüber die Färbung (setzt entlang der Haarlänge ein), zwei Glanzstreifen quer zur Strähne.
 * Verlauf, Schatten, Sättigung (0.17) und Brauendeckung (uWeich) sind an Bildern aus dem Charakter-Editor des Spiels eingestellt.
 * uForm: 0 Strähnen, 1 Flaum, 2 Kopfhaut mit eigenem Bild, 3 Kopfhaut in der Farbe des Haaransatzes */
ModenschauFigur.FS_HAAR = `
uniform sampler2D uDeck,uId,uDiff; uniform float uForm,uGlanz,uSpiegel,uGamma,uWeich; uniform vec4 uMelanin,uFaerbung; uniform vec3 uTon,uFaerbfarbe;
vec3 sat(vec3 c){ return clamp(c,0.0,1.0); } float sat(float c){ return clamp(c,0.0,1.0); }
vec3 melanin(float m, float rot){
  float q=-log(max(1.0-m*m,1e-4)); vec3 s=q*(1.0-rot)*vec3(0.5028,0.8364,1.644)+q*rot*vec3(0.33900,0.94638,3.48253); return exp(-sqrt(s)*5.88841); }
float streif(vec3 t, vec3 h, float e){ float d=dot(t,h); return pow(sqrt(max(0.0,1.0-d*d)),e); }
void main(){
  float deck=texture(uDeck,vUV).r, id=texture(uId,vUV).r; vec3 bild=texture(uDiff,vUV).rgb, V=normalize(uCam-vPos), N=normalize(vNor), a; float al;
  if (uForm>1.5 && uForm<2.5){ a=lin(bild)*uTon; al=deck; }
  else {
    float m=uMelanin.w>0.5 ? uMelanin.x+(id-0.5)*uMelanin.z*0.5 : uMelanin.x+id*id*uMelanin.z; a=melanin(sat(m),uMelanin.y)*uTon;
    vec3 g=sat(sqrt(uFaerbfarbe)+(0.5-id)*0.75*uFaerbung.y); g*=g; float je=sqrt(sat((uFaerbung.x-id)*2.0));
    float ein=smoothstep(0.0,max(0.001,uFaerbung.w),sat(max(0.001,uForm>2.5 ? 0.04 : uForm>0.5 ? 0.015 : pow(vLen,2.6))-uFaerbung.z)); if (uFaerbung.x>0.0) a=mix(a,mix(a,g,mix(je,1.0,uFaerbung.x*uFaerbung.x)),ein);
    a+=0.17*(max(a.r,max(a.g,a.b))-a); if (uForm>2.5) a*=lin(bild);
    if (uForm>2.5) al=deck; else if (uForm>0.5) al=pow(deck,0.8/uGamma);
    else { vec2 g1=vUV*vec2(textureSize(uDeck,0)); float stufe=max(0.0,0.5*log2(max(dot(dFdx(g1),dFdx(g1)),dot(dFdy(g1),dFdy(g1))))); al=deck*(1.0+stufe*0.35); al=sat((al-0.25)/max(fwidth(al),0.02)+0.5); al*=uWeich; if (al<0.04) discard; }
  }
  if (uForm>0.5 && dot(N,V)<0.0) N=-N;
  vec3 T=normalize(vTan.xyz-N*dot(N,vTan.xyz)), S=normalize(cross(N,T)); float ao=uForm>0.5 ? 1.0 : mix(0.28,0.62,smoothstep(0.1,1.0,vLen))*mix(1.25,0.55,id);
  vec3 L[3], C[3]; lichter(L,C); vec3 farbe=a*mix(vec3(0.09,0.085,0.08),vec3(0.30,0.33,0.38),N.y*0.5+0.5)*ao; float e=mix(8.0,90.0,uGlanz*uGlanz);
  for (int i=0;i<3;i++){ float nl=sat((dot(N,L[i])+0.4)/1.4); vec3 H=normalize(L[i]+V);
    farbe+=a/PI*C[i]*nl*nl*ao; if (uForm<0.5) farbe+=C[i]*nl*ao*uSpiegel*(0.032*streif(normalize(S+N*0.08),H,e*2.0)+a*0.18*streif(normalize(S-N*0.12+N*(id-0.5)*0.15),H,e)); }
  o=vec4(pow(aces(farbe),vec3(1.0/2.2)),al);
}`;

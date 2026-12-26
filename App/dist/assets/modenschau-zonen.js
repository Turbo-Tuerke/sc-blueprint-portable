"use strict";
/* Modenschau: Welche Teile und Körperzonen sind zu sehen? Gleiche Regel wie im Spiel (SCItemClothingParams).
 * Jedes Teil beansprucht Zonen auf einer Ebene (Körper 0, Unterzeug 1, Oberteile 2, Helm 4). Je Zone gilt die oberste Ebene;
 * was darunter liegt, verschwindet, außer das obere Teil lässt die Ebene ausdrücklich durch. Verfahren nach StarBreaker (MIT),
 * crates/starbreaker-3d/src/character/clothing.rs und hidden.rs.
 * Ein Teil: {id, port, regel:{z:[[zone,ebene,[sichtbare Ebenen],bedingungen?]],v:[verdeckte Anschlüsse]}, marken:[]} */
(function (root) {
  /* Teile, die ein anderes getragenes Teil ganz verdeckt (Jacke über Hemd, Vollhelm über Kopf). Ein verdecktes Teil verdeckt selbst nichts. */
  function getragen(teile) {
    const verdeckt = (a, b) => a !== b && a.regel && a.regel.v.includes(b.port);
    const stand = new Map(teile.map(t => [t, null]));
    for (let neu = true; neu;) {
      neu = false;
      for (const t of teile) {
        if (stand.get(t) !== null) continue;
        const ueber = teile.filter(a => verdeckt(a, t) && stand.get(a) !== false);
        if (!ueber.length) { stand.set(t, true); neu = true; }
        else if (ueber.some(a => stand.get(a) === true)) { stand.set(t, false); neu = true; }
      }
    }
    return teile.filter(t => stand.get(t) !== false);
  }
  const passt = (soll, hat) => soll.length > 0 && soll.every(m => hat.has(m));
  function bedingung(v, welt) {
    const pruef = hat => [passt(v.aus, hat), passt(v.nicht, hat), passt(v.an, hat)];
    if (!v.o.length) return pruef(welt.alle);
    let e = [true, true, true];
    for (const p of v.o) {
      const m = welt.ports.get(p);
      const x = m ? pruef(m) : welt.felder.has(p) && !v.nicht.length ? [false, v.an.length > 0, !v.an.length] : [false, false, false];
      e = e.map((b, i) => b && x[i]);
    }
    return e;
  }
  function zoneSichtbar(bed, welt) {
    if (!bed || !bed.length) return true;
    for (const b of bed) {
      if (!b.length) return false;
      let aus = true, nicht = true, an = true;
      for (const v of b) { const [x, y, z] = bedingung(v, welt); aus = aus && x; nicht = nicht && y; an = an && z; }
      if (aus) return false;
      if (an && !nicht) return true;
    }
    return false;
  }
  /* -> Map id -> Set verdeckter Zonen; Teile, die gar nicht zu sehen sind, fehlen in der Map */
  function berechne(teile, felder) {
    const da = getragen(teile), aus = new Map(da.map(t => [t.id, new Set()]));
    const welt = { ports: new Map(da.map(t => [t.port, new Set(t.marken || [])])), felder: new Set(felder || []), alle: new Set(da.flatMap(t => t.marken || [])) };
    const zonen = new Map();
    for (const t of da) for (const z of t.regel ? t.regel.z : []) {
      if (!zonen.has(z[0])) zonen.set(z[0], new Map());
      const e = zonen.get(z[0]);
      if (!e.has(z[1])) e.set(z[1], []);
      e.get(z[1]).push([t, z]);
    }
    for (const [zone, ebenen] of zonen) {
      const durch = new Set(); let oben = true;
      for (const e of [...ebenen.keys()].sort((a, b) => b - a)) {
        const offen = oben || durch.has(e);
        for (const [t, z] of ebenen.get(e)) {
          if (offen && zoneSichtbar(z[3], welt)) z[2].forEach(x => durch.add(x));
          else aus.get(t.id).add(zone);
        }
        oben = false;
      }
    }
    return aus;
  }
  root.ModenschauZonen = { berechne };
  if (typeof module !== 'undefined') module.exports = root.ModenschauZonen;
})(typeof window !== 'undefined' ? window : globalThis);

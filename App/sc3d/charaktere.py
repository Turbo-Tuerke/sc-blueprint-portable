"""Bausteine für eigene Charaktere in der Modenschau (Spielstände …/CustomCharacters/*.chf).

  python tools/charaktere.py            fehlende Bausteine ziehen, charakter.json und charakter-frau.json schreiben     --neu  --material  --jobs 12

Die Charakterdatei selbst liest die Seite (dist/assets/modenschau-charakter.js). Hier entsteht einmalig alles, was eine Datei
auswählen kann: Köpfe (Hautmaterialien), Augen, Frisuren, Brauen, Bärte, Stoppeln, Wimpern, Kopfhaut, Schmuck, Schminke und
Tätowierungen, dazu die Gesichtsverformung des Spiels (protos_human_(male|female)_face_t1_pu_*.dna, Abschnitt 18: je Punkt und
Gesichtsteil eine Verschiebung für 60 Köpfe beim Mann, 48 bei der Frau).

Verfahren nachgelesen bei StarBreaker (diogotr7, MIT-Lizenz, Copyright (c) 2026 Diogo Trindade):
crates/starbreaker-dna, starbreaker-chf und starbreaker-3d/src/character. Nichts davon ist hier enthalten oder wird ausgeführt.

Die Dateien gehören Cloud Imperium Games: nur auf den eigenen PC und die eigene NAS. Nie in Git, nie ins Paket der Portable, nie hochladen.
"""
import argparse
import collections
import functools
import multiprocessing
import os
import re
import struct
import time
import uuid

import modenschau as MS                                    # setzt die Umgebung (Ausgabeordner, Archiv)
import numpy as np

import einstellungen
import modell3d as M

FORMAT = 1
ARTEN = {"Char_Head_Hair": "haar", "Char_Head_Beard": "bart", "Char_Head_Eyebrow": "braue", "Char_Head_Eyelash": "wimper", "Char_Head_Piercings": "schmuck",
         "Char_Hair_Color": "kopfhaut", "Char_Head_Stubble": "stoppel"}
KANTE = 1024


def roh_guid(text):
    """GUID als Hexfolge in der Reihenfolge, wie sie in der Charakterdatei steht"""
    return uuid.UUID(text).bytes_le.hex()


def zahlen(sm):
    """PublicParams eines Untermaterials als Zahlen: {Name: Zahl oder [r,g,b]}"""
    out = {}
    for p in sm.finde("PublicParams"):
        for k, v in p.attr.items():
            try:
                w = [round(float(x), 5) for x in v.split(",")]
            except ValueError:
                continue
            out[k] = w[0] if len(w) == 1 else w[:3]
    return out


class Ausgabe(MS.Ausgabe):
    """wie in der Modenschau, dazu die Materialien von Haut, Augen und Haaren mit ihren Einstellungen"""

    def kanal(self, pfad, k):
        """ein Kanal einer Textur als Graustufenbild (R = Deckung der Haare, A = Iris, Kopfhaut). Eigene Datei, weil Browser Farben unter Alpha 0 verlieren."""
        if not pfad:
            return None
        name = M.dateiname(pfad, f"_{k}_{self.kante}.webp".lower())
        ziel = M.DATEN / "tex" / name
        if ziel.exists() and not self.neu:
            return "tex/" + name
        im = self.a.bild(pfad, self.kante)
        if im is None:
            return None
        im = im.convert("RGBA").getchannel(k)
        if max(im.size) > self.kante:
            f = self.kante / max(im.size)
            im = im.resize((max(1, round(im.size[0] * f)), max(1, round(im.size[1] * f))))
        tmp = ziel.with_name(f"{name}.{os.getpid()}.tmp")
        im.convert("RGB").save(tmp, "WEBP", quality=90, method=3)
        M.ersetze(tmp, ziel)
        return "tex/" + name

    def hautbild(self, pfad):
        """Hautbilder aus der doppelten Auflösung und ohne weiteren Verlust: der Hautton verstärkt sonst die Kästchen der Spieltextur"""
        name = M.dateiname(pfad, f"_haut_{self.kante}.webp")
        ziel = M.DATEN / "tex" / name
        if self.neu or not ziel.exists():
            im = self.a.bild(pfad, self.kante * 2)
            if im is None:
                return None
            im = im.convert("RGB")
            if max(im.size) > self.kante:
                im = im.resize([max(1, x * self.kante // max(im.size)) for x in im.size], 4)      # 4 = Mittel über die Fläche
            tmp = ziel.with_name(f"{name}.{os.getpid()}.tmp")
            im.save(tmp, "WEBP", lossless=True, method=4)
            M.ersetze(tmp, ziel)
        return "tex/" + name

    def material(self, sm):
        sh, maske = sm.get("Shader") or "", sm.get("StringGenMask") or ""
        if sm.get("Name") in ("shader_eye2", "proxy"):
            return None
        if sh not in ("HumanSkin_V2", "Eye", "HairPBR"):
            return super().material(sm)
        alt, self.kante = self.kante, KANTE
        try:
            tx = {t.get("Map"): t.get("File") for t in sm.finde("Texture")}
            m = {"name": sm.get("Name"), "shader": sh, "farbe": M.f3(sm.get("Diffuse")), "leuchten": [0, 0, 0], "leuchtkraft": 0, "deckkraft": 1, "werte": zahlen(sm)}
            if sh == "HumanSkin_V2":
                self.kante = 512
                ruhig = {"spec": self.textur(tx.get("TexSlot4")), "maske": self.textur(tx.get("TexSlot7"), "maske")}
                self.kante = KANTE
                return {**m, "art": "haut", "ton": "%TONE_ADJUSTMENT" in maske, "diff": self.hautbild(tx.get("TexSlot1")), "norm": self.textur(tx.get("TexSlot2"), "normal"), **ruhig,
                        "glanz": round(float(sm.get("Shininess") or 255) / 255 * self.glanz(tx.get("TexSlot2")) * 0.8, 4)}
            if sh == "Eye":
                if "OVERLAY" in maske:                     # Schatten- und Glanzfolien über dem Auge haben keine eigene Farbe
                    return None
                self.kante = 512
                return {**m, "art": "auge", "diff": self.textur(tx.get("TexSlot1")), "iris": self.kanal(tx.get("TexSlot1"), "A"), "norm": self.textur(tx.get("TexSlot2"), "normal"), "glanz": 0.85}
            if "%HAIR_CAP" in maske:                       # gemalte Kopfhaut unter den Haaren
                return {**m, "art": "haar", "form": "kappe", "diff": self.textur(tx.get("TexSlot1")), "deck": self.kanal(tx.get("TexSlot1"), "A")}
            bild = next((f for f in (tx.get("TexSlot4"), tx.get("TexSlot6")) if f and "_id" in f.lower()), None) if "%CARD_ID_MAP" in maske or "%HAIR_COAT" in maske else None
            return {**m, "art": "haar", "form": "flaum" if "%HAIR_COAT" in maske else "karte", "deck": self.kanal(tx.get("TexSlot1"), "R"), "id": self.kanal(bild, "R")}
        finally:
            self.kante = alt

    def teil(self, geo_pfad, mtl=None, name="", lage=None):
        t = super().teil(geo_pfad, mtl, name, lage)
        if t is None:
            return None
        if not self.leicht and any(m["art"] == "haar" and m["form"] == "karte" for m in t["materialien"].values()):
            g = M.norm(geo_pfad)
            l = haarlaenge(self.a.lies(g + "m") or self.a.lies(g))
            if l is not None and len(l) == t["punkte"]:
                t["laenge"] = t["datei"][:-4] + ".len"
                tmp = M.DATEN / (t["laenge"] + f".{os.getpid()}.tmp")
                tmp.write_bytes(l.tobytes())
                M.ersetze(tmp, M.DATEN / t["laenge"])
        return t


def haarlaenge(netz):
    """Scheitelfarbe Rot: wie weit der Punkt auf dem Haar von der Wurzel entfernt ist (steuert die Färbung)"""
    o = M.abschnitte(netz)[M.MESH]
    _f, _u, nv, ni, ns = struct.unpack_from("<5I", netz, o)
    p = o + 0xA8 + ns * 48
    for k in range(0, 256, 4):
        if struct.unpack_from("<II", netz, p + k) in ((M.S_IDX, 2), (M.S_IDX, 4)):
            p += k
            break
    while p + 8 <= len(netz):
        t, b = struct.unpack_from("<II", netz, p)
        if not 0 < b <= 64 or t < 0x10000:
            return None
        if t in (M.S_VERT_F, M.S_VERT_Q) and b in (16, 20):
            return np.frombuffer(netz, "u1", nv * b, p + 8).reshape(nv, b)[:, 12 if b == 20 else 8].copy()
        p = (p + 8 + (ni if t == M.S_IDX else nv) * b + 7) // 8 * 8
    return None


# ---------- Gesicht ----------
def gesicht(arch, art, g):
    """Abschnitt 18 der .dna prüfen und unverändert ablegen -> Beschreibung für die Seite"""
    x = MS.GESCHLECHTER[g]
    d = arch.lies(x["kopf"] + art + ".dna")
    if d[:8] != b"DNA V1.6":
        raise ValueError("unbekannte .dna: " + repr(d[:8]))
    alle, lokal = d[0x28], d[0x29] or d[0x28]
    koepfe, nv = struct.unpack_from("<H", d, 0x2A)[0], struct.unpack_from("<H", d, 0x30)[0]   # dahinter zwei Byte ohne Bedeutung
    zeiger = struct.unpack_from("<32Q", d, 0x40)
    teile = list(struct.unpack_from(f"<{lokal}I", d, zeiger[12])) if lokal < alle else list(range(alle))
    regler = lokal * (koepfe - 1)
    worte, o = (regler + 31) // 32, zeiger[18]
    maske = np.frombuffer(d, "<u4", nv * worte, o)
    ab = np.frombuffer(d, "<u4", nv, o + nv * worte * 4)
    anz = np.bitwise_count(maske.reshape(nv, worte)).sum(1)
    if not (np.diff(ab.astype(np.int64)) == anz[:-1]).all():
        raise ValueError("Gesichtsdaten passen nicht zusammen")
    lang = (nv * worte + nv) * 4 + regler * 32 + 4 + (int(ab[-1]) + int(anz[-1])) * 3
    datei = f"geo/gesicht_{art}{x['anhang']}.dna18"
    (M.DATEN / datei).write_bytes(d[o:o + lang])
    print("Gesicht", g, art, nv, "Punkte,", koepfe - 1, "Köpfe, Teile", teile, "·", lang // 1024, "KB")
    return {"datei": datei, "punkte": nv, "koepfe": koepfe - 1, "teile": teile}


# ---------- Katalog ----------
def lies_teile(geschlecht):
    """-> (Teile {GUID: …}, Köpfe [GUIDs], Augen {GUID: Materialdatei}, Nachschlagetabelle des Spiels)"""
    import spieldaten as sk
    dc, marke = sk.Flach(), MS.GESCHLECHTER[geschlecht]["marke"].lower()
    SI = {dc.sname(i): i for i in range(len(dc.structs))}
    guid = {ri: bytes(g).hex() for g, ri in dc.guid_to_rec.items()}

    def inst(ptr, tiefe):
        nm, ii = ptr.rstrip("]").split("[")
        return dc.read_inst(SI[nm], dc.inst_start[SI[nm]] + int(ii) * dc.size(SI[nm]), tiefe, frozenset())

    def pfad(x):
        p = (x or {}).get("path") or ""
        return M.norm(p) if p else ""

    teile, koepfe, augen, tabelle = {}, [], {}, None
    for i in range(len(dc.records)):
        art = dc.sname(dc.records[i][3])
        if art == "SCharacterGenerationParams" and tabelle is None:
            t = dc.read_record(i, 6).get("materialLookupTable") or {}
            tabelle = t if t.get("materials") else None
        if art != "EntityClassDefinition":
            continue
        klasse = dc.rec_name(i).split(".", 1)[1]
        r = dc.read_record(i, 0)
        comp = {(c.get("_ptr") or "").split("[")[0]: c.get("_ptr") for c in (r.get("Components") or []) if isinstance(c, dict)}
        if "SAttachableComponentParams" not in comp or "SGeometryResourceParams" not in comp:
            continue
        a = inst(comp["SAttachableComponentParams"], 3).get("AttachDef") or {}
        if klasse == "PU_Protos_Head":
            koepfe.append(guid[i])
        if a.get("Type") == "Char_Head_Eyes":
            augen[guid[i]] = pfad(((inst(comp["SGeometryResourceParams"], 4).get("Material") or {}).get("Material")))   # „Eyes_White“ ist hell und wird eingefärbt
        if a.get("Type") not in ARTEN:
            continue
        g = inst(comp["SGeometryResourceParams"], 9)
        eigen = next((s for s in (g.get("Geometry") or {}).get("SubGeometry") or [] if s["Tags"].lower() == marke), None)
        geo = pfad(eigen["Geometry"]["Geometry"]) if eigen else ""
        if not geo:
            continue
        mat = g.get("Material") or {}
        grund = pfad(eigen["Geometry"]["Material"]) or pfad(mat.get("Material"))
        t = {"klasse": klasse, "art": ARTEN[a["Type"]], "form": (geo, grund), "unter": {}, "marken": sorted({m.lower() for m in re.findall(r"\$(\w+)\+", a.get("Tags") or "")})}
        for s in eigen.get("SubGeometry") or []:            # andere Frisur unter Hut oder Maske
            gg = pfad(s["Geometry"]["Geometry"])
            if gg and s["Tags"].lower() in ("hathair", "hathair_mask", "maskfacialhair"):
                t["unter"][s["Tags"].lower()] = (gg, pfad(s["Geometry"]["Material"]))
        if t["art"] == "kopfhaut":                         # die gemalte Kopfhaut kommt aus dem Material der Frisur
            for v in mat.get("materialVariants") or []:
                for w in (v.get("materialVariants") or []) if v["Tags"].lower() == marke else []:
                    if pfad(w["Material"]):
                        t["unter"][w["Tags"].lower()] = (geo, pfad(w["Material"]))
        teile[guid[i]] = t
    return teile, koepfe, augen, tabelle


# ---------- Ziehen ----------
_A = None


def _start(zonen, neu):
    global _A
    _A = Ausgabe(zonen, neu=neu)


def _arbeite(gruppe):
    aus = []
    for geo, mtl in gruppe:
        key = M.schluessel(geo, mtl)
        try:
            (M.DATEN / "modell" / (key + ".json")).unlink(missing_ok=True)
            _k, m = _A.modell(geo, mtl)
            leer = not any(t["teilnetze"] for t in m["teile"])
            if leer:                                       # sonst gälte es beim nächsten Lauf als vorhanden
                (M.DATEN / "modell" / (key + ".json")).unlink(missing_ok=True)
            aus.append((key, "nichts zu zeichnen" if leer else None))
        except Exception as ex:
            aus.append((key, f"{type(ex).__name__}: {ex}"[:200]))
    return aus


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--jobs", type=int, default=(os.cpu_count() or 4) // 2)
    p.add_argument("--neu", action="store_true")
    p.add_argument("--material", action="store_true", help="Modellbeschreibungen neu schreiben, Bilder und Formen behalten")
    a = p.parse_args()
    einstellungen.pruefe()
    t0 = time.time()
    roh = MS.lies_json(MS.datei("roh", "mann"))
    if not roh:
        raise SystemExit("Zuerst: python tools/modenschau.py katalog")
    arch = M.Archiv()
    gelesen = {g: lies_teile(g) for g in MS.GESCHLECHTER}
    for g, x in gelesen.items():
        print(g + ":", len(x[0]), "Teile", dict(collections.Counter(t["art"] for t in x[0].values())))
    soll = [x for g in gelesen for x in formen(gelesen[g][0], g)]
    gruppen = collections.defaultdict(list)                # je Form eine Gruppe: so schreiben nie zwei Prozesse dieselbe Geometrie
    for g, m in dict.fromkeys(soll):
        if a.neu or a.material or not (M.DATEN / "modell" / (M.schluessel(g, m) + ".json")).exists():
            gruppen[g].append((g, m))
    fehler = {}
    print("zu ziehen:", sum(map(len, gruppen.values())), "Modelle,", len(gruppen), "Formen", flush=True)
    if gruppen:
        with multiprocessing.Pool(max(1, a.jobs), initializer=_start, initargs=(roh["zonen"], a.neu)) as pool:
            for liste in pool.imap_unordered(_arbeite, gruppen.values()):
                fehler.update({k: f for k, f in liste if f})
    for k, f in fehler.items():
        print("  FEHLER", k, f)
    da = lambda x: M.schluessel(*x) if x and (M.DATEN / "modell" / (M.schluessel(*x) + ".json")).exists() and M.schluessel(*x) not in fehler else None
    haus, stand = Ausgabe(roh["zonen"], archiv=arch, neu=a.neu), int(time.time())
    for g in gelesen:
        fertig(arch, haus, gelesen[g], da, g, stand)
    print(round(time.time() - t0), "s")


def formen(teile, geschlecht):
    """alle Modelle, die ein Charakter brauchen kann: [(Form, Material)], zuerst Körper, Kopf und Augen"""
    x = MS.GESCHLECHTER[geschlecht]
    soll = [(x["koerper"] + ".skin", x["koerper"] + "_character_customizer.mtl"), (x["kopf"] + "head.skin", x["kopfmtl"]), (x["kopf"] + "eyes.skin", x["kopf"] + "eyes_material.mtl")]
    for t in teile.values():
        soll += [t["form"], *t["unter"].values()]
    return soll


def fertig(arch, haus, gelesen, da, geschlecht, stand):
    """charakter.json schreiben; da((Form, Material)) -> Schlüssel, wenn es das Modell gibt"""
    teile, koepfe, augen, tabelle = gelesen
    soll, fremd, ziel = formen({}, geschlecht), MS.GESCHLECHTER[geschlecht]["fremd"], MS.datei("charakter", geschlecht)
    haut, bilder, ohne = {}, {}, []
    for e in tabelle["materials"]:
        f = M.norm(e["filePath"])
        if fremd in f or f.rsplit("/", 1)[-1].startswith(fremd[1] + "_"):
            continue
        subs = haus.materialdatei(f)
        if not subs:
            ohne.append(f)
            continue
        haut[roh_guid(e["guid"])] = [haus.material(s) if s.get("Shader") == "HumanSkin_V2" else None for s in subs]
    augenfarben = {g: [haus.material(s) for s in haus.materialdatei(f) or []] for g, f in augen.items() if f}
    haus.kante = KANTE
    for e in tabelle["textures"]:
        b = haus.textur(e["filePath"], "maske" if "/blemish/" in e["filePath"].lower() else "farbe")
        n = e["filePath"].lower()
        if b:                                              # wofür das Bild da ist, steht im Namen: 1 Augen, 2 Wangen, 3 Lippen
            bilder[roh_guid(e["guid"])] = [next(a for w, a in (("blemish_mask", "fleck"), ("blemish_id", "fleckid"), ("makeup_eyes", "schminke1"), ("makeup_lips", "schminke3"), ("makeup", "schminke2"), ("", "tattoo")) if w in n), b]
        else:
            ohne.append(e["filePath"])
    kat, leer = {}, []
    for g, t in teile.items():
        k = da(t["form"])
        if k:
            kat[g] = {"k": t["klasse"], "art": t["art"], "m": k, **({"marken": t["marken"]} if t["marken"] else {}), **({"unter": u} if (u := {n: da(x) for n, x in t["unter"].items() if da(x)}) else {})}
        else:
            ohne.append(t["klasse"])
            leer.append(g)                                 # bekannt, aber ohne Form (z. B. Augenglanz): die Seite soll es nicht als neu melden
    hut = hutmarken()
    out = {"format": FORMAT, "stand": stand, "gesicht": {n: gesicht(arch, d, geschlecht) for n, d in (("kopf", "head"), ("augen", "eyes"))},
           "figur": {"koerper": da(soll[0]), "kopf": da(soll[1]), "augen": da(soll[2])}, "koepfe": koepfe, "augen": augenfarben, "haut": haut, "bilder": bilder, "teile": kat, "leer": leer, "hut": hut}
    MS.schreib_json(ziel, out)
    print(geschlecht, "ohne:", ohne[:20], "\n", len(haut), "Hautmaterialien,", len(bilder), "Bilder,", len(kat), "Teile,", len(hut), "Hüte ·", ziel.name, ziel.stat().st_size // 1024, "KB")


@functools.cache
def hutmarken():
    """Klasse der Kopfbedeckung -> Marken, die sie an die Haare weitergibt ($hatHair++)"""
    import spieldaten as sk
    dc = sk.Flach()
    SI = {dc.sname(i): i for i in range(len(dc.structs))}
    out = {}
    for i in range(len(dc.records)):
        if dc.sname(dc.records[i][3]) != "EntityClassDefinition":
            continue
        for c in dc.read_record(i, 0).get("Components") or []:
            ptr = (c.get("_ptr") or "") if isinstance(c, dict) else ""
            if ptr.startswith("SAttachableComponentParams["):
                nm, ii = ptr.rstrip("]").split("[")
                x = dc.read_inst(SI[nm], dc.inst_start[SI[nm]] + int(ii) * dc.size(SI[nm]), 3, frozenset()).get("AttachDef") or {}
                m = sorted({t.lower() for t in re.findall(r"\$(\w+)\+", x.get("Tags") or "")} & {"hathair", "hathair_mask", "maskfacialhair"})
                if m:
                    out[dc.rec_name(i).split(".", 1)[1]] = m
    return out


if __name__ == "__main__":
    main()

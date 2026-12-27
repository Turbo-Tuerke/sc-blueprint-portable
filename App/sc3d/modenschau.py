"""Daten für die Seite „Modenschau“ des SC Blueprint Dashboards: Rüstungs- und Kleidungsteile, die man einer Figur anzieht.

  python tools/modenschau.py katalog          Verzeichnis aller Teile lesen (roh.json)
  python tools/modenschau.py ziehen           fehlende Modelle ziehen          --suche testudo  --jobs 12  --neu  --frei 8
  python tools/modenschau.py fertig           katalog.json für die Seite schreiben (nur Teile mit gezogenem Modell)
  python tools/modenschau.py kennungen        kennungen.json schreiben: Klasse -> UUID des Gegenstands, damit das Dashboard Verkaufsorte nachschlagen kann
  python tools/modenschau.py alles            alle vier Schritte

Ziel ist MODENSCHAU_AUSGABE (Vorgabe pfad-fehlt). Das Dashboard liest daraus
media/modenschau/katalog.json (Mann), katalog-frau.json (Frau) und media/modenschau/daten/(modell|geo|tex)/… (gemeinsam)

Unterschiede zu sc3d.py:
  * Modelle entstehen gleich in der kleinen Fassung fürs Dashboard (Geometrie SCK1, Texturen 512/256 px).
  * Jedes Teilnetz kennt seine Körperzone (EMeshChunks des Spiels). Die Seite blendet damit verdeckte Zonen aus, nach derselben
    Regel wie das Spiel: Jedes Teil beansprucht Zonen auf einer Ebene (Körper 0, Unterzeug 1, Oberteile 2, Helm 4), die oberste gewinnt.
    Regeln stehen in SCItemClothingParams. Verfahren nachgelesen bei StarBreaker (MIT-Lizenz), crates/starbreaker-3d/src/character/clothing.rs.
  * Rucksäcke liegen im Spiel am Ursprung und hängen an einem Knochen des Brustpanzers. Beide Lagen stehen im Katalog („auf“ und „halt“).
  * Der Glanz einer Schicht wird mit dem Mittelwert ihrer Glanztextur (…_ddna, zweites Bild) malgenommen – sonst glänzt Stoff wie Lack.

Die Dateien gehören Cloud Imperium Games: nur auf den eigenen PC und die eigene NAS. Nie in Git, nie ins Paket der Portable, nie hochladen.
Die Portable bringt nur dieses Werkzeug mit und liest damit die Data.p4k dessen, der sie startet (modenschau_lokal.py).
"""
import argparse
import collections
import json
import multiprocessing
import os
import pathlib
import re
import shutil
import struct
import sys
import time
import uuid

os.environ["SC3D_AUSGABE"] = os.environ.get("MODENSCHAU_AUSGABE", "pfad-fehlt")
os.environ.setdefault("SC_P4K", "pfad-fehlt")
os.environ.setdefault("SC3D_ARBEIT", "pfad-fehlt")
os.environ["SC3D_SPRACHE"] = ""          # Namen wie im Dashboard: englisch
os.environ["SC3D_KANTE"] = "512"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")

import numpy as np  # noqa: E402

import einstellungen  # noqa: E402
import modell3d as M  # noqa: E402
from dashboard_3d import schreib_geo  # noqa: E402

AUS = einstellungen.AUSGABE
STAND = AUS / "stand.json"
FORMAT = 1
MUSTER_KANTE = 256
# Feld -> (Bereich, Anschluss des Spiels). Sortiert wird nach dem Typ: „Lynx Core“ etwa ist Rüstung, hängt im Spiel aber am Jacken-Anschluss.
FELDER = {"helm": ("ruestung", "Armor_Helmet"), "torso": ("ruestung", "Armor_Torso"), "arme": ("ruestung", "Armor_Arms"), "beine": ("ruestung", "Armor_Legs"),
          "unteranzug": ("ruestung", "Armor_Undersuit"), "rucksack": ("ruestung", "backpack"),
          "kopf": ("kleidung", "Hat_ItemPort"), "brille": ("kleidung", "Eye_Accessories_ItemPort"), "oberteil": ("kleidung", "Clothing_Torso_0"),
          "jacke": ("kleidung", "Clothing_Torso_1"), "handschuhe": ("kleidung", "Clothing_Hands"), "hose": ("kleidung", "Clothing_Legs"), "schuhe": ("kleidung", "Clothing_Feet")}
NACH_TYP = {"Char_Armor_Helmet": "helm", "Char_Armor_Torso": "torso", "Char_Armor_Arms": "arme", "Char_Armor_Legs": "beine", "Char_Armor_Undersuit": "unteranzug",
            "Char_Armor_Backpack": "rucksack", "Char_Clothing_Hat": "kopf", "Char_Accessory_Eyes": "brille", "Char_Clothing_Torso_0": "oberteil", "Char_Clothing_Torso_1": "jacke",
            "Char_Clothing_Torso_2": "jacke", "Char_Clothing_Hands": "handschuhe", "Char_Clothing_Legs": "hose", "Char_Clothing_Feet": "schuhe",
            "Char_Accessory_Head": "kopf", "Char_Clothing_Mask": "kopf", "Char_Clothing_Backpack": "rucksack"}
_K = "objects/characters/human/"
# Beide Figuren haben eigene Formen; „fremd“ steht im Pfad von Teilen, die nur der anderen passen, „anhang“ an den Dateinamen der Kataloge.
GESCHLECHTER = {
    "mann": {"marke": "Male", "fremd": "/female", "anhang": "", "kopf": _K + "heads/male/pu/protos_human_male_face_t1_pu/protos_human_male_face_t1_pu_", "koerper": _K + "male_v7/body/m_body",
             "kopfmtl": _K + "heads/male/npc/male02/male02_t2_head_material.mtl"},
    "frau": {"marke": "Female", "fremd": "/male", "anhang": "-frau", "kopf": _K + "heads/female/pu/protos_human_female_face_t1_pu/protos_human_female_face_t1_pu_", "koerper": _K + "female_v2/body/f_body",
             "kopfmtl": _K + "heads/female/npc/female02/female02_t2_head_material.mtl"}}


def figur(g):
    """Standardfigur: [(Teil, Form, Material)]"""
    x = GESCHLECHTER[g]
    return [("koerper", x["koerper"] + ".skin", "materials/bhvr/uee/default_grey.mtl"), ("kopf", x["kopf"] + "head.skin", ""), ("augen", x["kopf"] + "eyes.skin", "")]


def datei(name, g):
    return AUS / (name + GESCHLECHTER[g]["anhang"] + ".json")


def zonen_schluessel(name):
    """Prüfwert einer Zone, wie er im Netz steht: FNV-1a über den Namen in Großbuchstaben samt Nullbyte"""
    h = 0x811C9DC5
    for b in name.upper().encode() + b"\0":
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return h


def lies_json(p, sonst=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return sonst


def schreib_json(p, x):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    os.replace(tmp, p)


# ---------- 1. Katalog ----------
def katalog():
    for g in GESCHLECHTER:
        _katalog(g)


def _katalog(geschlecht):
    import katalog3d
    import spieldaten as sk
    marke, fremd = GESCHLECHTER[geschlecht]["marke"], GESCHLECHTER[geschlecht]["fremd"]
    dc, loc = sk.Flach(), sk.loc_table()
    SI = {dc.sname(i): i for i in range(len(dc.structs))}
    zonen = next([dc.t2(struct.unpack_from("<I", dc.m, dc.enumopt + 4 * (f + i))[0]) for i in range(c)] for n, c, f in dc.enums if dc.t2(n) == "EMeshChunks")
    znr = {z: i for i, z in enumerate(zonen)}

    def inst(ptr, tiefe):
        nm, ii = ptr.rstrip("]").split("[")
        return dc.read_inst(SI[nm], dc.inst_start[SI[nm]] + int(ii) * dc.size(SI[nm]), tiefe, frozenset())

    def marken(liste):
        return [t.get("_ref") for t in liste or [] if isinstance(t, dict) and t.get("_ref")]

    regeln, rnr, teile, koerper, weg = [], {}, [], None, collections.Counter()

    def regel(c):
        """SCItemClothingParams -> (Nummer der Regel, eigene Marken)"""
        if not c:
            return -1, []
        zeilen = []
        for ch in c.get("Chunks") or []:
            if ch.get("MeshChunk") not in znr:
                continue
            bed = [[{"o": [str(p).lower() for p in v.get("Ports") or []], "aus": marken(v.get("DisableTags")), "nicht": marken(v.get("SkipTags")), "an": marken(v.get("ActiveTags"))}
                    for v in b.get("PortVisibility") or []] for b in ch.get("VisibilityConditions") or []]
            zeilen.append([znr[ch["MeshChunk"]], ch.get("Layer") or 0, ch.get("VisibleLayers") or []] + ([bed] if bed else []))
        r = {"z": zeilen, "v": sorted({str(h.get("PortName")).lower() for h in c.get("HiddenParts") or []})}
        k = json.dumps(r, sort_keys=True)
        if k not in rnr:
            rnr[k] = len(regeln)
            regeln.append(r)
        return rnr[k], marken((c.get("OverlayTags") or {}).get("tags"))

    for i in range(len(dc.records)):
        if dc.sname(dc.records[i][3]) != "EntityClassDefinition":
            continue
        klasse = dc.rec_name(i).split(".", 1)[1]
        r = dc.read_record(i, 0)
        comp = {(c.get("_ptr") or "").split("[")[0]: c.get("_ptr") for c in (r.get("Components") or []) if isinstance(c, dict)}
        if klasse == "body_01":
            koerper = regel(inst(comp["SCItemClothingParams"], 7))[0]
        if "SAttachableComponentParams" not in comp or "SGeometryResourceParams" not in comp:
            continue
        a = inst(comp["SAttachableComponentParams"], 4).get("AttachDef") or {}
        typ = str(a.get("Type") or "")
        if typ not in NACH_TYP:
            continue
        key = str((a.get("Localization") or {}).get("Name") or "")
        name = "" if key.upper() in ("@LOC_EMPTY", "@LOC_UNINITIALIZED", "@LOC_PLACEHOLDER") else loc.get(key[1:].lower(), "").strip()
        if not name or "<=" in name or "PLACEHOLDER" in name.upper() or "TEST STRING" in name.upper() or re.match(r"PH( |$)", name) or klasse.startswith("mannequin_") or klasse.endswith("_hair_extension"):   # Haarbüschel eines Helms, kein eigenes Teil
            weg["ohne Namen"] += 1
            continue
        form = inst(comp["SGeometryResourceParams"], 8)
        if marke == "Female" and any(str(s.get("Tags") or "").lower() == "female" and not ((s.get("Geometry") or {}).get("Geometry") or {}).get("path")
                                     for s in (form.get("Geometry") or {}).get("SubGeometry") or []):
            weg["nicht für die Frau"] += 1                 # rund 30 Hüte
            continue
        geo, mtl, pal = katalog3d.geometrie(form, marke)
        g = M.norm(geo) if geo else ""
        if not g or "/storage/crate/" in g or "/creatures/" in g or "anatomy" in g or "superheavy" in g or fremd in g:   # BUL-H4 ist ein Laufgerüst mit eigenem Skelett
            weg["ohne getragene Form"] += 1
            continue
        feld = NACH_TYP[typ]
        rn, eigene = regel(inst(comp["SCItemClothingParams"], 7) if "SCItemClothingParams" in comp else None)
        her = ((a.get("Manufacturer") or {}).get("_ref") or "").split(".")[-1]
        teile.append({"klasse": klasse, "name": name, "typ": typ, "feld": feld, "geo": g, "mtl": M.norm(mtl) if mtl else "", "pal": pal, "regel": rn, "marken": marken(r.get("tags")) + eigene, "her": her})
    # einzelne Teile nennen kein Material; es liegt dann unter dem gekürzten Klassennamen neben der Form (Strata-Rucksäcke)
    arch = M.Archiv()
    haus = M.Ausgabe(arch)
    for t in teile:
        d = None if t["mtl"] else arch.lies(t["geo"])
        if d is None or haus.finde_material(t["geo"], d, "") is not None:
            continue
        w = t["klasse"].lower().split("_")
        t["mtl"] = next((k for n in range(len(w), 2, -1) for k in [t["geo"].rsplit("/", 1)[0] + "/" + "_".join(w[:n]) + ".mtl"] if arch.hat(k)), "")
    schreib_json(datei("roh", geschlecht), {"zonen": zonen, "regeln": regeln, "koerper": koerper, "teile": teile})
    print(geschlecht + ":", len(teile), "Teile,", len(regeln), "Regeln · weggelassen:", dict(weg), "\n", dict(collections.Counter(t["feld"] for t in teile)))


# ---------- 2. Modelle ziehen ----------
class Ausgabe(M.Ausgabe):
    def __init__(self, zonen, **kw):
        super().__init__(**kw)
        self.zonen = {zonen_schluessel(z): i for i, z in enumerate(zonen)}
        self._texturen, self._eigen = {}, None

    def textur(self, pfad, art="farbe", alpha_datei=False, mit_alpha=False):
        merk = (pfad, alpha_datei, mit_alpha)
        if merk in self._texturen:                         # auch bei --neu jede Textur je Prozess nur einmal schreiben
            return self._texturen[merk]
        alt = self.kante
        if pfad and "textures/layers/" in M.norm(pfad):   # kachelnde Muster dürfen klein sein
            self.kante = MUSTER_KANTE
        try:
            self._texturen[merk] = super().textur(pfad, art, alpha_datei, mit_alpha)
            return self._texturen[merk]
        finally:
            self.kante = alt

    def material(self, sm):
        if sm.get("Name") in ("shader_eye2", "proxy"):     # feuchter Film über dem Auge, Kollisionsnetz
            return None
        m = super().material(sm)
        if m and m["art"] == "einfach" and sm.get("Shader") == "Eye":
            m["glanz"] = 0.85
        return m

    def materialdatei(self, pfad):
        """Farbvarianten lassen manchmal die letzten Untermaterialien weg; die stehen dann in der Materialdatei der Form"""
        subs = super().materialdatei(pfad)
        if subs and M.norm(pfad).startswith("materials/bhvr/"):   # Einheitsgrau: gilt für alle Teilnetze
            return [subs[0]] * 64
        eigen = super().materialdatei(self._eigen) if subs and self._eigen and self._eigen != pfad else None
        return list(subs) + eigen[len(subs):] if eigen and len(eigen) > len(subs) else subs

    def teil(self, geo_pfad, mtl=None, name="", lage=None):
        self._eigen = self.finde_material(geo_pfad, self.a.lies(geo_pfad), "")
        t = super().teil(geo_pfad, mtl, name, lage)
        if t is None:
            return None
        g = M.norm(geo_pfad)
        if t["material"]:                                  # Rest ohne jedes Material (wenige Dreiecke im Inneren) nicht zeichnen
            leer = {k for k, m in t["materialien"].items() if m["name"] == "?" and not m.get("fehler")}
            t["teilnetze"] = [x for x in t["teilnetze"] if str(x["material"]) not in leer]
            t["materialien"] = {k: m for k, m in t["materialien"].items() if k not in leer}
        netz = self.a.lies(g + "m") or self.a.lies(g)
        self._zonen_eintragen(netz, t)
        return t

    def verpacke(self, datei, punkte, indizes):
        """Geometrie gleich kompakt ablegen (SCK1), so sieht nie jemand die Rohfassung"""
        roh = datei.read_bytes()
        f = np.frombuffer(roh, "<f4", punkte * 12)
        if not np.isfinite(f).all():                       # einzelne kaputte Texturkoordinaten würden sonst die ganze Form verziehen
            datei.write_bytes(np.nan_to_num(f, nan=0.0, posinf=0.0, neginf=0.0).tobytes() + roh[punkte * 48:])
        schreib_geo(datei, datei, {"punkte": punkte, "indizes": indizes})

    def _zonen_eintragen(self, netz, t):
        """Zone je Teilnetz: der Eintrag „node“ zeigt in eine Liste von Prüfwerten hinter der Teilnetz-Tabelle"""
        o = M.abschnitte(netz)[M.MESH]
        ns = struct.unpack_from("<5I", netz, o)[4]
        sub = np.frombuffer(netz, dtype=M.SUB, count=ns, offset=o + 0xA8)
        p, n = o + 0xA8 + ns * 48, 0
        while n < 256 and p + n * 4 + 8 <= len(netz) and struct.unpack_from("<II", netz, p + n * 4) not in ((M.S_IDX, 2), (M.S_IDX, 4)):
            n += 1
        if n in (0, 256):
            return
        liste = struct.unpack_from(f"<{n}I", netz, p)
        erster, je = 0, {}
        for s in sub:                                      # gleiche Reihenfolge und Zählung wie lies_netz
            anz = int(s["ni"]) // 3 * 3
            if anz:
                k = int(s["node"])
                je[erster] = (anz, self.zonen.get(liste[k], -1) if k < n else -1)
                erster += anz
        for x in t["teilnetze"]:
            anz, z = je.get(x["erster"], (0, -1))
            if anz == x["anzahl"] and z >= 0:
                x["zone"] = z


_A = None


def _start(zonen, neu):
    global _A
    _A = Ausgabe(zonen, neu=neu)


def _arbeite(x):
    key, geo, mtl = x
    try:
        (M.DATEN / "modell" / (key + ".json")).unlink(missing_ok=True)   # Beschreibung immer neu; Bilder und Formen nur mit neu=True
        _k, m = _A.modell(geo, mtl)
        return key, {"ok": True, "format": FORMAT, "zonen": sum("zone" in n for t in m["teile"] for n in t["teilnetze"])}
    except Exception as ex:                                # ein kaputtes Modell soll den Lauf nicht anhalten
        return key, {"ok": False, "format": FORMAT, "fehler": f"{type(ex).__name__}: {ex}"[:200]}


def ziehen(a):
    rohe, st = {g: lies_json(datei("roh", g)) for g in GESCHLECHTER}, lies_json(STAND, {})
    if not all(rohe.values()):
        raise SystemExit("Zuerst: python tools/modenschau.py katalog")
    arch = M.Archiv()
    soll = {}
    for g, m in [(g, m) for x in rohe for _n, g, m in figur(x)] + [(t["geo"], t["mtl"]) for roh in rohe.values() for t in roh["teile"] if (a.suche or "").lower() in (t["name"] + t["klasse"]).lower()]:
        k = M.schluessel(g, m)
        sig = [(arch.eintrag(g) or (0, 0, 0, 0))[3], (arch.eintrag(g + "m") or (0, 0, 0, 0))[3], FORMAT]
        if a.neu or a.material or st.get(k, {}).get("sig") != sig or (a.fehler and not st[k]["ok"]):
            soll[k] = (g, m, sig)
    # je Form zuerst ein Modell: so schreiben nie zwei Prozesse dieselbe Geometrie
    gesehen, erste, rest = set(), [], []
    for k, (g, m, _s) in soll.items():
        (rest if g in gesehen else erste).append((k, g, m))
        gesehen.add(g)
    print("zu ziehen:", len(soll), "Modelle,", len(erste), "Formen", flush=True)
    t0, n = time.time(), 0
    alt = not a.material and (a.neu or any(st.get(k) for k in soll))
    for gruppe in (erste, rest):
        if not gruppe:
            continue
        with multiprocessing.Pool(max(1, a.jobs), initializer=_start, initargs=(rohe["mann"]["zonen"], bool(alt) and gruppe is erste)) as pool:
            for k, e in pool.imap_unordered(_arbeite, gruppe):
                st[k] = {**e, "sig": soll[k][2]}
                n += 1
                if not e["ok"]:
                    print("  FEHLER", soll[k][0], e["fehler"])
                if n % 100 == 0 or n == len(soll):
                    schreib_json(STAND, st)
                    frei = shutil.disk_usage(AUS).free / 2**30
                    print(f"  {n}/{len(soll)} · {time.time() - t0:.0f} s · {frei:.0f} GB frei", flush=True)
                    if frei < a.frei:
                        raise SystemExit("Zu wenig Platz, abgebrochen.")
    schreib_json(STAND, st)


# ---------- 3. Katalog für die Seite ----------
def rund(lage):
    return None if lage is None else [[round(float(v), 4) for v in lage[0]], [round(float(v), 4) for v in lage[1]]]


_farben = {}


def mittel(ref):
    if ref not in _farben:
        from PIL import Image
        try:
            with Image.open(M.DATEN / ref) as im:
                _farben[ref] = (np.asarray(im.convert("RGB").resize((32, 32))).reshape(-1, 3).mean(0) / 255).tolist()
        except OSError:
            _farben[ref] = [1, 1, 1]
    return _farben[ref]


def grundfarben(modell, pal):
    """die zwei wichtigsten Farben eines Modells für die Farbknöpfe (nach Fläche gewichtet, gleiche Mischung wie im Betrachter)"""
    topf = collections.Counter()
    for t in modell["teile"]:
        for tn in t["teilnetze"]:
            m = t["materialien"][str(tn["material"])]
            if m["art"] == "glas":
                continue
            if m["art"] != "schicht":
                d = [x ** 2.2 for x in mittel(m["diff"])] if m.get("diff") else [1, 1, 1]
                topf[tuple(a * b for a, b in zip(m["farbe"], d))] += tn["anzahl"]
                continue
            b = mittel(m["blend"]) if m.get("blend") else [0, 0, 0]
            da = [i for i in range(4) if m["schichten"][i]]   # Rot = Schicht 1, Grün = 2, Blau = 3, Rest = Schicht 4 (wie im Betrachter)
            rest = da[-1] if m.get("blend") else da[0]
            g = [b[i] if i in da and i != rest and i < 3 else 0 for i in range(4)]
            g[rest] = max(0, 1 - sum(g))
            for s, w in zip(m["schichten"], g):
                if s and w > 0.02:
                    p = [(x / 255) ** 2.2 for x in ((pal or {}).get("_ABC"[s["palette"]] if 0 < s["palette"] < 4 else "") or {}).get("farbe", [255] * 3)]
                    metall = s["faerbt"] == 2 or max(s["spiegel"]) > 0.2
                    d = [x ** 2.2 for x in mittel(s["diff"])] if s.get("diff") and not metall else [1, 1, 1]
                    topf[tuple((s["spiegel"] if metall else s["farbe"])[k] * s["tint"][k] * p[k] * d[k] for k in range(3))] += tn["anzahl"] * w
    hexe = lambda c: "#" + "".join(f"{round(255 * min(1, max(0, x)) ** (1 / 2.2)):02x}" for x in c)
    liste = topf.most_common()
    if not liste:
        return ["#808080"]
    haupt, summe = liste[0][0], sum(topf.values())
    sehen = lambda c: [min(1, max(0, x)) ** 0.45 for x in c]

    def reiz(c, n):
        """zweite Farbe: soll sich abheben und darf kräftig sein, auch wenn sie nur ein Besatz ist"""
        a, h = sehen(c), sehen(haupt)
        abstand = sum(abs(x - y) for x, y in zip(a, h))
        return 0 if n < summe * 0.015 or abstand < 0.2 else (n / summe) ** 0.4 * abstand * (0.4 + 2 * (max(a) - min(a)))
    zwei = max(liste[1:], key=lambda x: reiz(*x), default=None)
    return [hexe(haupt)] + ([hexe(zwei[0])] if zwei and reiz(*zwei) > 0 else [])


def gemeinsam(namen):
    """gemeinsamer Anfang der Variantennamen in ganzen Wörtern"""
    if len(namen) == 1:
        return namen[0]
    w = [n.split() for n in namen]
    out = []
    for x in zip(*w):
        if len(set(x)) > 1:
            break
        out.append(x[0])
    s = " ".join(out).rstrip(" -–(\"“,")
    return s if len(s) > 3 else min(namen, key=len)


def fertig(_a=None, st=None, hole=None):
    """st, hole: Stand und Beschreibungen der Modelle, wenn sie nicht als Dateien vorliegen (modenschau_lokal.py)"""
    st, arch, stand = lies_json(STAND, {}) if st is None else st, M.Archiv(), int(time.time())
    hole = hole or (lambda key: lies_json(M.DATEN / "modell" / (key + ".json")))
    kat = {g: _fertig(g, st, hole, arch) for g in GESCHLECHTER}
    # Von gleichen Teilen bleibt je Katalog nur eines. Beim Wechsel der Figur muss die Seite auch das andere wiederfinden („a“).
    klassen = {g: {v["k"] for f in out["formen"] for v in f["v"]} for g, (out, _d) in kat.items()}
    for g, (out, doppelt) in kat.items():
        fremde = set().union(*(k for x, k in klassen.items() if x != g))
        for f in out["formen"]:
            for v in f["v"]:
                a = [k for k in doppelt.get(v["k"], ()) if k in fremde]
                if a:
                    v["a"] = a
        schreib_json(datei("katalog", g), {**out, "stand": stand, "figuren": list(kat)})
    gr = {u: sum(x.stat().st_size for x in os.scandir(M.DATEN / u)) / 1e6 for u in ("modell", "geo", "tex") if (M.DATEN / u).is_dir()}
    print("MB:", {k: round(v) for k, v in gr.items()})


def _fertig(geschlecht, st, hole, arch):
    """-> (Katalog, {Klasse: [weggelassene gleiche Klassen]})"""
    roh = lies_json(datei("roh", geschlecht))
    gebraucht = {m for r in roh["regeln"] for z in r["z"] if len(z) > 3 for b in z[3] for v in b for k in ("aus", "nicht", "an") for m in v[k]}
    mnr = {m: i for i, m in enumerate(sorted(gebraucht))}
    regeln = [{"z": [z[:3] + ([[[{"o": v["o"], "aus": [mnr[m] for m in v["aus"]], "nicht": [mnr[m] for m in v["nicht"]], "an": [mnr[m] for m in v["an"]]} for v in b] for b in z[3]]] if len(z) > 3 else []) for z in r["z"]], "v": r["v"]} for r in roh["regeln"]]
    je_form, je_feld = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    for t in roh["teile"]:
        if t["regel"] >= 0:
            je_form[t["geo"]][t["regel"]] += 1
            je_feld[t["feld"]][t["regel"]] += 1
    for t in roh["teile"]:                                 # rund 390 Teile (meist NPC-Fassungen) haben keine Regel: die der gleichen Form nehmen, sonst die übliche
        if t["regel"] < 0:
            t["regel"] = (je_form.get(t["geo"]) or je_feld[t["feld"]]).most_common(1)[0][0]
    lage, formen, gesehen, fehlt, ohne_halt, doppelt = {}, {}, {}, collections.Counter(), set(), {}
    for t in sorted(roh["teile"], key=lambda t: (t["name"].lower(), len(t["klasse"]), t["klasse"])):
        key = M.schluessel(t["geo"], t["mtl"])
        gleich = (t["feld"], t["name"], key, json.dumps(t["pal"], sort_keys=True))
        if gleich in gesehen:                              # Händler-, Beute- und Missionsfassung desselben Teils
            doppelt.setdefault(gesehen[gleich], []).append(t["klasse"])
            continue
        if not st.get(key, {}).get("ok"):
            fehlt[t["feld"]] += 1
            continue
        gesehen[gleich] = t["klasse"]
        g = t["geo"]
        if g not in lage:
            d = arch.lies(g)
            if d is None or d[:4] != b"#ivo":
                chr_ = arch.lies(g[:-4] + ".chr") if t["feld"] == "rucksack" and g.endswith(".cdf") else None   # beweglicher Rucksack: Knoten im Skelett
                lage[g] = rund(M.knochen(chr_, "backpack_attach_1_loc")) if chr_ else None
                if t["feld"] == "rucksack" and lage[g] is None:
                    ohne_halt.add(g)
            elif t["feld"] == "rucksack":
                lage[g] = rund(M.knoten(d, "backpack_attach_1_loc") if not g.endswith(".skin") else None)
                if lage[g] is None:
                    ohne_halt.add(g)
            else:
                lage[g] = rund(M.knochen(d, "backpack_attach_1_override")) if t["feld"] in ("torso", "unteranzug") else None
        modell = hole(key)
        v = {"k": t["klasse"], "n": t["name"], "m": key, "f": grundfarben(modell, t["pal"]), "r": t["regel"]}
        if t["pal"]:
            v["p"] = {a: [t["pal"][a]["farbe"], t["pal"][a]["glanz"]] for a in "ABC" if a in t["pal"]}
        ms = sorted({mnr[m] for m in t["marken"] if m in mnr})
        if ms:
            v["t"] = ms
        f = formen.setdefault((t["feld"], g), {"feld": t["feld"], "her": t["her"], "v": []})
        if lage[g]:
            f["auf" if t["feld"] == "rucksack" else "halt"] = lage[g]
        f["v"].append(v)
    liste = []
    for f in formen.values():
        f["n"] = gemeinsam(sorted({v["n"] for v in f["v"]}))
        f["v"].sort(key=lambda v: (v["n"] != f["n"], v["n"].lower()))
        liste.append(f)
    liste.sort(key=lambda f: f["n"].lower())
    halte = collections.Counter(json.dumps(f["halt"]) for f in liste if f.get("halt") and f["feld"] == "torso")
    out = {"format": FORMAT, "felder": {k: {"bereich": b, "anschluss": a.lower()} for k, (b, a) in FELDER.items()}, "zonen": roh["zonen"], "regeln": regeln,
           "koerper": roh["koerper"], "figur": [{"teil": n, "m": M.schluessel(g, m)} for n, g, m in figur(geschlecht)], "halt": json.loads(halte.most_common(1)[0][0]) if halte else None, "formen": liste}
    je = collections.Counter()
    for f in liste:
        je[f["feld"]] += len(f["v"])
    print(geschlecht + ":", len(liste), "Formen,", sum(je.values()), "Teile", dict(je), "· ohne Modell:", dict(fehlt))
    print("Haltepunkte:", halte.most_common(5), "\nRucksäcke ohne Knoten:", sorted(ohne_halt))
    return out, doppelt


def uuid_text(g):
    """Kennung, wie sie außerhalb des Spiels üblich ist (Wiki, Cornerstone). guid_str in dcb.py schreibt die beiden Hälften in der Reihenfolge der Datei."""
    b = uuid.UUID(g).bytes_le if isinstance(g, str) else bytes(g)
    return str(uuid.UUID(bytes=b[7::-1] + b[:7:-1]))


def kennungen(dc=None):
    import dcb
    gesucht = {k for g in GESCHLECHTER for f in (lies_json(datei("katalog", g)) or {}).get("formen", []) for v in f["v"] for k in [v["k"], *v.get("a", [])]}
    dc, aus = dc or dcb.DataCore(), {}
    for name, _f, _t, si, guid, _i, _o in dc.records:
        if dc.sname(si) == "EntityClassDefinition":
            k = dc.t2(name).split(".", 1)[-1]
            if k in gesucht:
                aus[k] = uuid_text(guid)
    schreib_json(AUS / "kennungen.json", dict(sorted(aus.items())))
    print("Kennungen:", len(aus), "von", len(gesucht))


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("befehl", choices=["katalog", "ziehen", "fertig", "kennungen", "alles"])
    p.add_argument("--suche")
    p.add_argument("--jobs", type=int, default=(os.cpu_count() or 4) // 2)
    p.add_argument("--neu", action="store_true")
    p.add_argument("--material", action="store_true", help="nur die Modellbeschreibungen neu schreiben, Bilder und Formen behalten")
    p.add_argument("--fehler", action="store_true")
    p.add_argument("--frei", type=float, default=8)
    a = p.parse_args()
    einstellungen.pruefe()
    for name, tun in (("katalog", lambda: katalog()), ("ziehen", lambda: ziehen(a)), ("fertig", lambda: fertig(a)), ("kennungen", kennungen)):
        if a.befehl in (name, "alles"):
            tun()


if __name__ == "__main__":
    main()

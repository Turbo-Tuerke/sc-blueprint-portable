"""Ein Modell aus den Spieldaten für den 3D-Betrachter ausgeben – allgemein für Rüstung, Waffen, Werkzeug, Munition, Schiffsmodule.

Wird von sc3d.py (alles ziehen) und von server.py (Ausgabe beim ersten Ansehen) benutzt. Als Bibliothek: siehe UEBERGABE.md.

Ablage unter web/daten/ – alles wird geteilt, damit Farbvarianten und gleiche Texturen nur einmal vorkommen:
  modell/<schlüssel>.json   Aufbau eines Modells (Teile, Teilnetze, Materialien) – Schlüssel aus Geometrie- und Materialpfad
  geo/<name>.bin            Punkte, Normalen, Tangenten, UV (je float32) + Indizes (uint32)
  tex/<name>.webp           Texturen (Kante höchstens KANTE)

Geometrie (#ivo-Format):
  .skin/.skinm   Punkte als Gleitkommazahlen, Normalen aus Tangenten-Quaternionen
  .cga/.cgf (+m) Punkte auf 16 Bit gestaucht, je Teilnetz ein Knoten mit eigener Lage; Normalen werden aus den Flächen berechnet
  .cdf           Liste aus Grundmodell und angehängten Teilen (nur CA_SKIN; Teile an Knochen fehlen noch)
Material: LayerBlend_V2 (Schichten), Illum/HardSurface (eine Farb- und Normalentextur), Glas, Leuchtflächen. NoDraw und Aufkleber-Netze werden ausgelassen.
"""
import hashlib
import json
import os
import pathlib
import re
import struct

import numpy as np

import cryxml
from sc_textur import Archiv, norm

import einstellungen  # noqa: E402  (tools/ muss im Suchpfad stehen – sc3d.py und server.py sorgen dafür)

DATEN = einstellungen.AUSGABE / "daten"
KANTE = einstellungen.KANTE
MESH, NODES, BONES, MTLNAME, KNOCHEN = 0xB8757777, 0x70697FDA, 0xC201973C, 0x83353333, 0xC2011111
S_IDX, S_VERT_F, S_VERT_Q, S_QTAN = 0xEECDC168, 0x91329AE9, 0xB3A70D5E, 0xB95E9A1B
WEG = re.compile(r"(^|_)dmg(_|$)|debris|damage|proxy|_phys|collision|shadow|(^|_)lod\d", re.I)
KOLLISION = re.compile(r"_?collision", re.I)
SUB = np.dtype([("mat", "<u2"), ("node", "<u2"), ("fi", "<u4"), ("ni", "<u4"), ("fv", "<u4"), ("x", "<u4"), ("nv", "<u4"), ("f", "<f4", (6,))])
KNOTEN = np.dtype([("z", "<f4", (8,)), ("m1", "<f4", (3, 4)), ("m2", "<f4", (3, 4)), ("pad", "<u4", (4,)), ("a", "<u2"), ("b", "<u2"), ("obj", "<u4"), ("bmin", "<f4", (3,)), ("bmax", "<f4", (3,)), ("rest", "<u4", (8,))])


def schluessel(*teile):
    return hashlib.sha1("|".join(norm(t or "") for t in teile).encode()).hexdigest()[:16]


def dateiname(pfad, anhang=""):
    p = norm(pfad).rsplit(".", 1)[0]
    p = re.sub(r"^(objects|textures|materials)/", "", p)
    return re.sub(r"[^a-z0-9_]+", "_", p)[-110:] + anhang


def f3(s, d=(1.0, 1.0, 1.0)):
    try:
        v = [float(x) for x in (s or "").split(",")]
        return v[:3] if len(v) >= 3 else list(d)
    except ValueError:
        return list(d)


def abschnitte(d):
    if d[:4] != b"#ivo":
        raise ValueError("kein #ivo-Format")
    _v, n, toff = struct.unpack_from("<III", d, 4)
    return {t: o for t, _x, o in (struct.unpack_from("<IIQ", d, toff + i * 16) for i in range(n))}


def material_im_netz(d):
    """Materialname/-pfad, der in der Geometriedatei selbst steht"""
    ch = abschnitte(d)
    if MTLNAME not in ch:
        return ""
    o = ch[MTLNAME]
    m = re.search(rb"[\x20-\x7e]{3,}", d[o:o + 300])
    return m.group().decode("latin1") if m else ""


def normalen_berechnen(P, I):
    """geglättete Flächennormalen; Punkte am selben Ort mit ähnlicher Richtung werden gemeinsam geglättet (Nähte der Textur)"""
    tri = I.reshape(-1, 3)
    fn = np.cross(P[tri[:, 1]] - P[tri[:, 0]], P[tri[:, 2]] - P[tri[:, 0]])
    N = np.zeros_like(P)
    for k in range(3):
        np.add.at(N, tri[:, k], fn)
    lae = np.linalg.norm(N, axis=1, keepdims=True)
    N = N / (lae + 1e-20)
    _, inv, anz = np.unique(np.round(P * 20000).astype(np.int64), axis=0, return_inverse=True, return_counts=True)
    inv = inv.reshape(-1)
    mehr = anz[inv] > 1
    if mehr.any():
        S = np.zeros((len(anz), 3), np.float32)
        np.add.at(S, inv, N * lae)                       # flächengewichtete Summe je Ort
        S /= np.linalg.norm(S, axis=1, keepdims=True) + 1e-20
        gleich = mehr & ((N * S[inv]).sum(1) > 0.82)      # nur wo die Richtung ähnlich ist (keine harte Kante)
        N[gleich] = S[inv][gleich]
    return (N / (np.linalg.norm(N, axis=1, keepdims=True) + 1e-20)).astype(np.float32)


def tangenten_berechnen(P, N, UV, I):
    tri = I.reshape(-1, 3)
    e1, e2 = P[tri[:, 1]] - P[tri[:, 0]], P[tri[:, 2]] - P[tri[:, 0]]
    d1, d2 = UV[tri[:, 1]] - UV[tri[:, 0]], UV[tri[:, 2]] - UV[tri[:, 0]]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    det = np.where(np.abs(det) < 1e-12, 1e-12, det)
    t = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / det[:, None]
    b = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) / det[:, None]
    T, B = np.zeros_like(P), np.zeros_like(P)
    for k in range(3):
        np.add.at(T, tri[:, k], t)
        np.add.at(B, tri[:, k], b)
    T = T - N * (T * N).sum(1, keepdims=True)
    lae = np.linalg.norm(T, axis=1, keepdims=True)
    ers = np.cross(N, np.where(np.abs(N[:, 2:3]) < 0.9, [[0, 0, 1.0]], [[1.0, 0, 0]]))
    T = np.where(lae > 1e-9, T / (lae + 1e-20), ers / (np.linalg.norm(ers, axis=1, keepdims=True) + 1e-20))
    hand = np.where((np.cross(N, T) * B).sum(1) < 0, -1.0, 1.0)
    return np.concatenate([T, hand[:, None]], 1).astype(np.float32)


def lies_netz(netz, grund=None, nur_teile=False):
    """netz = Bytes der …m-Datei, grund = Bytes der Datei ohne m (Knoten, Namen) oder None
    -> Orte, Normalen, Tangenten(+Händigkeit), UV, Indizes, Teilnetze [(material, erster, anzahl)]; mit nur_teile nur die Teilnetze"""
    ch = abschnitte(netz)
    if MESH not in ch:
        raise ValueError("kein Netz in der Datei")
    o = ch[MESH]
    _fl, _u, nv, ni, ns = struct.unpack_from("<5I", netz, o)
    qmin, qmax = np.frombuffer(netz, "<f4", 3, o + 0x30), np.frombuffer(netz, "<f4", 3, o + 0x3C)
    qc, qe = (qmin + qmax) / 2, np.maximum((qmax - qmin) / 2, 1.0)   # gestreckt wird nur, was über 1 m Halbmaß hat (an 27 Modellen geprüft)
    sub = np.frombuffer(netz, dtype=SUB, count=ns, offset=o + 0xA8)
    p = o + 0xA8 + ns * 48
    for k in range(0, 256, 4):                           # manche Dateien haben vor dem ersten Datenstrom noch 16 Byte Zusatz
        if p + k + 8 <= len(netz) and struct.unpack_from("<II", netz, p + k) in ((S_IDX, 2), (S_IDX, 4)):
            p += k
            break
    idx = P = UV = qt = None
    gestaucht = False
    while p + 8 <= len(netz):
        t, bpe = struct.unpack_from("<II", netz, p)
        if not 0 < bpe <= 64 or t < 0x10000:
            break
        cnt = ni if t == S_IDX else nv
        if t == S_IDX:
            idx = np.frombuffer(netz, "<u2" if bpe == 2 else "<u4", ni, p + 8).astype(np.int64)
        elif t == S_VERT_F and bpe == 20:
            v = np.frombuffer(netz, dtype=np.dtype([("p", "<f4", (3,)), ("c", "u1", (4,)), ("uv", "<f2", (2,))]), count=nv, offset=p + 8)
            P, UV = v["p"].astype(np.float32), v["uv"].astype(np.float32)
        elif t in (S_VERT_Q, S_VERT_F) and bpe == 16:
            v = np.frombuffer(netz, dtype=np.dtype([("p", "<i2", (3,)), ("w", "<i2"), ("c", "u1", (4,)), ("uv", "<f2", (2,))]), count=nv, offset=p + 8)
            P, UV, gestaucht = v["p"].astype(np.float32) / 32767.0 * qe + qc, v["uv"].astype(np.float32), True
        elif t == S_QTAN and bpe == 8:
            qt = np.frombuffer(netz, "<i2", nv * 4, p + 8).reshape(nv, 4).astype(np.float32) / 32767.0
        p = (p + 8 + cnt * bpe + 7) // 8 * 8
    if idx is None or P is None:
        raise ValueError("Punkte oder Indizes nicht gefunden")
    # Knoten (Lage je Teilnetz) und ihre Namen aus der Grunddatei
    rec, namen = [], []
    if grund is not None and grund[:4] == b"#ivo":
        ca = abschnitte(grund)
        if NODES in ca:
            h = struct.unpack_from("<8I", grund, ca[NODES])
            rec = np.frombuffer(grund, dtype=KNOTEN, count=h[1], offset=ca[NODES] + 32)
        if BONES in ca:
            ob = ca[BONES]
            nb, sts = struct.unpack_from("<II", grund, ob)
            so = ob + 48 + nb * 16
            namen = [x.decode("latin1") for x in grund[so:so + sts].split(b"\0")[:nb]]
    P = P.copy()
    teile, alle, sichtbar, reserve = [], [], [], []
    for s in sub:
        k, lo, hi = int(s["node"]), int(s["fv"]), int(s["fv"]) + int(s["nv"])
        nm = ""
        if gestaucht and k < len(rec):
            r = rec[k]
            nm = namen[int(r["a"])] if int(r["a"]) < len(namen) else ""
            P[lo:hi] = P[lo:hi] @ r["m1"][:, :3].T + r["m1"][:, 3]
        if int(s["ni"]) < 3:
            continue
        if WEG.search(nm):
            # manche Modelle heißen durchweg „…_collision“, sind aber das sichtbare Netz (Buccaneer-Gimbal)
            if KOLLISION.search(nm) and not WEG.search(KOLLISION.sub("", nm)):
                reserve.append(s)
            continue
        sichtbar.append(s)
    for s in sichtbar or reserve:                        # nur wenn sonst nichts bleibt, die „Kollisions“-Teile zeigen
        ii = idx[int(s["fi"]):int(s["fi"]) + int(s["ni"])] + int(s["x"])
        ii = ii[:len(ii) // 3 * 3]
        ii = ii.reshape(-1, 3)
        ii = ii[(ii < nv).all(1)].reshape(-1)
        if not len(ii):
            continue
        teile.append((int(s["mat"]), sum(len(a) for a in alle), len(ii)))
        alle.append(ii)
    if not alle:
        raise ValueError("keine sichtbaren Teilnetze")
    if nur_teile:
        return teile
    I = np.concatenate(alle).astype(np.uint32)
    N = T = None
    if qt is not None and not gestaucht:
        x, y, z, w = qt[:, 0], qt[:, 1], qt[:, 2], qt[:, 3]
        Tq = np.stack([1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)], 1)
        Bq = np.stack([2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)], 1)
        hand = np.where(w < 0, -1.0, 1.0).astype(np.float32)
        Nq = np.cross(Tq, Bq) * hand[:, None]
        G = normalen_berechnen(P, I)
        benutzt = np.unique(I)
        passt = float(((Nq[benutzt] * G[benutzt]).sum(1) > 0).mean())
        if passt < 0.5:
            Nq, passt = -Nq, 1 - passt
        if passt > 0.85:
            N = (Nq / (np.linalg.norm(Nq, axis=1, keepdims=True) + 1e-20)).astype(np.float32)
            Tq = Tq - N * (Tq * N).sum(1, keepdims=True)
            T = np.concatenate([Tq / (np.linalg.norm(Tq, axis=1, keepdims=True) + 1e-20), hand[:, None]], 1).astype(np.float32)
    if N is None:
        N = normalen_berechnen(P, I)
        T = tangenten_berechnen(P, N, UV, I)
    return P, N, T, UV, I, teile


def ersetze(tmp, ziel):
    """fertige Datei an ihren Platz schieben; schreibt ein anderer Prozess gerade dieselbe Datei, gilt dessen Fassung"""
    import time
    for versuch in range(6):
        try:
            os.replace(tmp, ziel)
            return
        except PermissionError:
            if versuch < 5:
                time.sleep(0.15)
                continue
            if not ziel.exists():
                raise
            try:
                os.remove(tmp)
            except OSError:
                pass


def knochen(d, name):
    """Lage eines Knochens aus einer .skin oder .chr -> (Drehung 3×3 als 9 Zahlen, Ort)"""
    ch = abschnitte(d)
    if KNOCHEN not in ch:
        return None
    o = ch[KNOCHEN]
    n = struct.unpack_from("<I", d, o)[0]
    namen = d[o + 4 + n * 68:o + 4 + n * 68 + n * 80].split(b"\0")[:n]
    if name.encode() not in [x.lower() for x in namen]:
        return None
    i = [x.lower() for x in namen].index(name.encode())
    x, y, z, w, tx, ty, tz = struct.unpack_from("<7f", d, o + 4 + i * 68 + 40)
    return [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w), 2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], [tx, ty, tz]


def knoten(d, name):
    """Lage eines Knotens aus einer .cga -> wie knochen()"""
    ch = abschnitte(d)
    if NODES not in ch or BONES not in ch:
        return None
    h = struct.unpack_from("<8I", d, ch[NODES])
    rec = np.frombuffer(d, dtype=KNOTEN, count=h[1], offset=ch[NODES] + 32)
    nb, sts = struct.unpack_from("<II", d, ch[BONES])
    so = ch[BONES] + 48 + nb * 16
    namen = [x.decode("latin1").lower() for x in d[so:so + sts].split(b"\0")[:nb]]
    for r in rec:
        if int(r["a"]) < len(namen) and namen[int(r["a"])] == name:
            return r["m1"][:, :3].reshape(-1).tolist(), r["m1"][:, 3].tolist()
    return None


def drehung(w, x, y, z):
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def anbaulage(at, knochenlage):
    """Lage eines Anbauteils (.cdf, CA_BONE) im Modell -> (Drehung 3×3, Ort) oder None, wenn der Knochen fehlt.
    Rotation/Position gelten im Modell, RelRotation/RelPosition am Knochen. Drehungen stehen als w,x,y,z."""
    def zahlen(k, ersatz):
        return [float(v) for v in (at.get(k) or ersatz).split(",")]
    if at.get("Position") or at.get("Rotation"):
        return drehung(*zahlen("Rotation", "1,0,0,0")), np.array(zahlen("Position", "0,0,0"))
    if knochenlage is None:
        return None
    R, t = np.array(knochenlage[0], float).reshape(3, 3), np.array(knochenlage[1], float)
    return R @ drehung(*zahlen("RelRotation", "1,0,0,0")), R @ np.array(zahlen("RelPosition", "0,0,0")) + t


def zu_ansicht(v):
    """Spiel: Z oben, Y nach vorn -> Betrachter: Y oben"""
    return np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1)


def stamm(mtl):
    """Materialpfad vergleichbar machen: klein, / statt \\, ohne Endung"""
    m = norm(mtl) if mtl else ""
    return m[:-4] if m.endswith(".mtl") else m


class Ausgabe:
    """hält das Archiv offen und merkt sich, was schon ausgegeben ist"""
    leicht = False                                       # True: nur beschreiben, nichts ablegen (modenschau_lokal.py)

    def __init__(self, archiv=None, kante=KANTE, neu=False):
        self.a = archiv or Archiv()
        self.kante, self.neu = kante, neu
        for u in ("modell", "geo", "tex"):
            (DATEN / u).mkdir(parents=True, exist_ok=True)
        self._schichten, self._mittel = {}, {}

    # ---------- Texturen ----------
    def textur(self, pfad, art="farbe", alpha_datei=False, mit_alpha=False):
        """-> Pfad relativ zu daten/ oder None"""
        if not pfad:
            return None
        name = dateiname(pfad, ("_a" if alpha_datei else "") + ("_rgba" if mit_alpha else "") + f"_{self.kante}.webp")
        ziel = DATEN / "tex" / name
        if ziel.exists() and not self.neu:
            return "tex/" + name if ziel.stat().st_size > 0 else None
        im = self.a.bild(pfad, self.kante, alpha_datei=alpha_datei)
        if im is None:
            ziel.write_bytes(b"")                        # merken: gibt es nicht / nicht lesbar
            return None
        im = im.convert("RGBA" if mit_alpha and im.mode in ("RGBA", "LA", "PA") else "RGB")
        if max(im.size) > self.kante:
            f = self.kante / max(im.size)
            im = im.resize((max(1, round(im.size[0] * f)), max(1, round(im.size[1] * f))))
        tmp = ziel.with_name(f"{name}.{os.getpid()}.tmp")
        if art == "maske":
            im.save(tmp, "WEBP", lossless=True, method=3)
        else:
            im.save(tmp, "WEBP", quality=94 if art == "normal" else 88, method=3)
        ersetze(tmp, ziel)
        return "tex/" + name

    def glanz(self, pfad):
        """mittlerer Glanz (0–1) aus dem zweiten Bild einer _ddna-Textur; ohne dieses Bild 1"""
        if not pfad:
            return 1.0
        if pfad not in self._mittel:
            im = self.a.bild(pfad, 64, alpha_datei=True)
            self._mittel[pfad] = float(np.asarray(im.convert("L")).mean()) / 255 if im is not None else 1.0
        return self._mittel[pfad]

    # ---------- Materialien ----------
    def schicht(self, pfad):
        key = norm(pfad)
        if key in self._schichten:
            return self._schichten[key]
        d = self.a.lies(pfad)
        if d is None:
            self._schichten[key] = None
            return None
        m = cryxml.lies(d)
        pp = next(iter(m.finde("PublicParams")), None)
        tx = {t.get("Map"): t.get("File") for t in m.finde("Texture")}
        s = {"farbe": f3(m.get("Diffuse")), "spiegel": f3(m.get("Specular"), (0.04, 0.04, 0.04)), "glanz": round(float(m.get("Shininess") or 255) / 255.0 * self.glanz(tx.get("TexSlot2")), 4),
             "kachel": float(pp.get("LayerTiling", "1") or 1) if pp else 1.0, "faerbt": int(float(pp.get("TintMode", "1") or 1)) if pp else 1,
             "diff": self.textur(tx.get("TexSlot1")), "norm": self.textur(tx.get("TexSlot2"), "normal")}
        self._schichten[key] = s
        return s

    def material(self, sm):
        """Teilmaterial aus der .mtl -> Beschreibung für den Betrachter (oder None = nicht zeichnen).
        UIPlane ist die leere Fläche, auf die das Spiel ein Hologramm zeichnet."""
        sh = sm.get("Shader")
        maske = sm.get("StringGenMask")
        tx = {t.get("Map"): t.get("File") for t in sm.finde("Texture")}
        grund = {"name": sm.get("Name"), "shader": sh, "leuchten": f3(sm.get("Emissive"), (0, 0, 0)), "leuchtkraft": float(sm.get("Glow") or 0), "deckkraft": float(sm.get("Opacity") or 1)}
        if sh in ("NoDraw", "MeshDecal", "UIPlane", "") or "%DECAL" in maske and sh == "Illum":
            return None
        if sh in ("GlassPBR", "ScopePBR", "Glass"):
            return {**grund, "art": "glas", "farbe": f3(sm.get("Diffuse")), "norm": self.textur(tx.get("TexSlot2") or tx.get("TexSlot3"), "normal")}
        if sh in ("DisplayScreen", "Monitor", "UIMesh"):
            return {**grund, "art": "einfach", "farbe": [0.01, 0.012, 0.016], "spiegel": [0.04, 0.04, 0.04], "glanz": 0.85, "diff": None, "norm": None, "leuchten": [0.02, 0.05, 0.08], "leuchtkraft": 1}
        lay = [l for l in sm.finde("Layer")]
        if sh.startswith("LayerBlend") or (lay and sh in ("HardSurface", "Layer")):
            sch = [None] * 4
            n = 0
            for l in lay:
                nm = l.get("Name")
                k = int(nm[-1]) - 1 if nm.startswith("BaseLayer") and nm[-1].isdigit() else (n if not nm.startswith("Wear") else -1)
                if not 0 <= k < 4 or sch[k] is not None:
                    continue
                s = self.schicht(l.get("Path"))
                if s is None:
                    continue
                sch[k] = {**s, "tint": f3(l.get("TintColor")), "palette": int(float(l.get("PaletteTint") or 0)), "kachelung": float(l.get("UVTiling") or 1) * s["kachel"], "glanzmal": float(l.get("GlossMult") or 1)}
                n += 1
            if not any(sch):
                sch[0] = {"farbe": f3(sm.get("Diffuse")), "spiegel": [0.04, 0.04, 0.04], "glanz": 0.5, "kachel": 1, "faerbt": 1, "diff": None, "norm": None, "tint": [1, 1, 1], "palette": 0, "kachelung": 1, "glanzmal": 1}
            return {**grund, "art": "schicht", "schichten": sch, "ddn": self.textur(tx.get("TexSlot3") or tx.get("TexSlot2"), "normal"),
                    "blend": self.textur(tx.get("TexSlot12"), "maske") if "BLEND_MAP" in maske else None, "hal": self.textur(tx.get("TexSlot13")), "wear": None}
        # Illum, HardSurface ohne Schichten und alles andere: eine Farb- und eine Normalentextur
        spec = f3(sm.get("Specular"), (0.04, 0.04, 0.04))
        return {**grund, "art": "einfach", "farbe": f3(sm.get("Diffuse")), "spiegel": spec, "glanz": round(float(sm.get("Shininess") or 128) / 255.0 * self.glanz(tx.get("TexSlot2")), 4),
                "diff": self.textur(tx.get("TexSlot1")), "norm": self.textur(tx.get("TexSlot2") or tx.get("TexSlot3"), "normal")}

    def materialdatei(self, pfad):
        d = self.a.lies(pfad) if pfad else None
        if d is None:
            return None
        m = cryxml.lies(d)
        subs = next(iter(m.finde("SubMaterials")), None)
        return subs.kinder if subs is not None else [m]

    def finde_material(self, geo_pfad, grund, mtl):
        """Materialdatei: aus dem Katalog, sonst der Name in der Geometrie, sonst gleichnamig neben der Geometrie"""
        kand = [mtl] if mtl else []
        if grund is not None and grund[:4] == b"#ivo":
            n = material_im_netz(grund)
            if n:
                n = n.replace("\\", "/")
                kand.append(n if "/" in n else norm(geo_pfad).rsplit("/", 1)[0] + "/" + n)
        kand.append(norm(geo_pfad).rsplit(".", 1)[0])
        for k in kand:
            k = norm(k)
            k = k if k.endswith(".mtl") else k + ".mtl"
            if self.a.hat(k):
                return k
        return None

    # ---------- Geometrie ----------
    def teil(self, geo_pfad, mtl=None, name="", lage=None):
        """eine Geometriedatei (.skin/.cga/.cgf) -> Teil-Beschreibung oder None; lage = (Drehung, Ort) für Teile an Knochen"""
        g = norm(geo_pfad)
        grund, netz = self.a.lies(g), self.a.lies(g + "m")
        if netz is None:
            netz, grund = grund, None                    # alte Dateien ohne getrenntes Netz
        if netz is None:
            return None
        P, N, T, UV, I, teile = lies_netz(netz, grund)
        anhang = ""
        if lage is not None and not (np.allclose(lage[0], np.eye(3), atol=1e-4) and np.allclose(lage[1], 0, atol=1e-5)):
            R, ort = (np.asarray(x, np.float32) for x in lage)
            P, N, T = P @ R.T + ort, N @ R.T, np.concatenate([T[:, :3] @ R.T, T[:, 3:]], 1)
            anhang = "_" + hashlib.sha1((np.round(np.append(R, ort), 4) + 0.0).tobytes()).hexdigest()[:8]   # je Lage eine eigene Datei
        P, N = zu_ansicht(P), zu_ansicht(N)
        T = np.concatenate([zu_ansicht(T[:, :3]), T[:, 3:]], 1)
        bn = dateiname(g, anhang + ".bin")
        ziel = DATEN / "geo" / bn
        if not ziel.exists() or self.neu:
            tmp = ziel.with_name(f"{bn}.{os.getpid()}.tmp")
            tmp.write_bytes(b"".join(x.astype("<f4").tobytes() for x in (P, N, T, UV)) + I.astype("<u4").tobytes())
            self.verpacke(tmp, len(P), len(I))
            ersetze(tmp, ziel)
        benutzt = np.unique(I)
        return {"name": name or pathlib.PurePosixPath(g).stem, "datei": "geo/" + bn, "punkte": int(len(P)), "indizes": int(len(I)), **self.materialien(g, grund, netz, mtl, teile),
                "quader": [P[benutzt].min(0).round(4).tolist(), P[benutzt].max(0).round(4).tolist()]}

    def verpacke(self, datei, punkte, indizes):
        """Haken: die fertige Rohgeometrie vor dem Ablegen umwandeln (Modenschau: SCK1)"""

    def materialien(self, g, grund, netz, mtl, teile):
        """Materialdatei suchen und die Teilnetze ihren Materialien zuordnen"""
        mp = self.finde_material(g, grund if grund is not None else netz, mtl)
        subs = self.materialdatei(mp) or []
        if mtl and subs and max((x[0] for x in teile), default=0) >= len(subs):   # Farbvarianten lassen manchmal die letzten Untermaterialien weg
            eigen = self.materialdatei(self.finde_material(g, grund if grund is not None else netz, None)) or []
            subs = list(subs) + list(eigen[len(subs):])
        mats = {}
        for mi, _e, _n in teile:
            if mi not in mats:
                try:
                    mats[mi] = self.material(subs[mi]) if mi < len(subs) else {"name": "?", "art": "einfach", "farbe": [0.5, 0.5, 0.5], "spiegel": [0.04] * 3, "glanz": 0.4, "diff": None, "norm": None, "leuchten": [0, 0, 0], "leuchtkraft": 0, "deckkraft": 1}
                except Exception as ex:  # ein kaputtes Material soll nicht das ganze Modell verhindern
                    mats[mi] = {"name": "?", "art": "einfach", "farbe": [0.5, 0.5, 0.5], "spiegel": [0.04] * 3, "glanz": 0.4, "diff": None, "norm": None, "leuchten": [0, 0, 0], "leuchtkraft": 0, "deckkraft": 1, "fehler": str(ex)[:120]}
        return {"material": mp or "",
                "teilnetze": [{"material": mi, "erster": e, "anzahl": n} for mi, e, n in teile if mats.get(mi) is not None],
                "materialien": {str(k): v for k, v in mats.items() if v is not None}}

    def grundmodell(self, cdf):
        """fehlende .cdf (z. B. „…_subscriber_01.cdf“) -> gleichnamiges Grundmodell im selben Ordner, Name von hinten gekürzt"""
        ordner, stamm = cdf.rsplit("/", 1)
        teile = stamm[:-4].split("_")
        for n in range(len(teile) - 1, 3, -1):           # mindestens vier Namensteile behalten, z. B. epst_fps_lbco_yubarev
            k = ordner + "/" + "_".join(teile[:n]) + ".cdf"
            if self.a.hat(k):
                return k
        return None

    def modell(self, geo_pfad, mtl=""):
        """-> (Schlüssel, Beschreibung). Schreibt modell/<schlüssel>.json."""
        key = schluessel(geo_pfad, mtl)
        ziel = DATEN / "modell" / (key + ".json")
        if ziel.exists() and not self.neu:
            return key, json.loads(ziel.read_text(encoding="utf-8"))
        g = norm(geo_pfad)
        teile, hinweise = [], []
        if g.endswith(".cdf"):
            d = self.a.lies(g)
            if d is None:
                ersatz = self.grundmodell(g)
                if ersatz is None:
                    raise FileNotFoundError(g)
                hinweise.append("Modelldatei fehlt im Spiel, Grundmodell genommen: " + ersatz.rsplit("/", 1)[1])
                d = self.a.lies(ersatz)
            x = cryxml.lies(d)
            grund = next(iter(x.finde("Model")), None)
            grundmat = stamm(grund.get("Material")) if grund is not None else ""

            def mat(at):
                """Material eines Teils; nennt es nur das Grundmaterial der Baugruppe, gilt das der Farbvariante"""
                eigen = at.get("Material")
                if not mtl or not eigen:
                    return eigen or mtl
                kurz = stamm(eigen).rsplit("/", 1)[-1].removesuffix("_mat")   # „…_custodian_mat“ ist das Grundmaterial zu „…_custodian_firerat_mat“
                gleich = stamm(eigen) == grundmat or (stamm(mtl).rsplit("/", 1)[-1] + "_").startswith(kurz + "_")
                return mtl if gleich else eigen          # Schaft, Patrone usw. behalten ihr eigenes Material

            liste, angehaengt = [], []
            if grund is not None and grund.get("File") and not grund.get("File").lower().endswith(".chr"):
                liste.append((grund.get("File"), mtl or grund.get("Material"), "Grundmodell", None))
            for at in x.finde("Attachment"):
                b = at.get("Binding")
                if at.get("Type") == "CA_SKIN" and b:
                    liste.append((b, mat(at), at.get("AName"), None))
                elif at.get("Type") == "CA_BONE" and b:
                    angehaengt.append((b, mat(at), at.get("AName"), at))
            skelett = norm(grund.get("File")) if angehaengt and grund is not None and grund.get("File") else ""
            sk = self.a.lies(skelett) if skelett else None
            for b, mt, nm, at in angehaengt:
                bn = at.get("BoneName").lower()
                lage = anbaulage(at, None if sk is None else knochen(sk, bn) if skelett.endswith(".chr") else knoten(sk, bn))
                if lage is None:
                    hinweise.append("Anbauteil an einem Knochen fehlt: " + nm)
                else:
                    liste.append((b, mt, nm, lage))
            for pf, mt, nm, lage in liste:
                try:
                    t = self.teil(pf, mt, nm, lage)
                    if t and (t["teilnetze"] or lage is None):
                        teile.append(t)
                    elif t is None and lage is not None:
                        hinweise.append("Anbauteil an einem Knochen fehlt: " + nm)
                except Exception as ex:
                    hinweise.append(f"{nm}: {ex}")
        else:
            t = self.teil(g, mtl)
            if t:
                teile.append(t)
        if not teile:
            raise ValueError("keine Geometrie lesbar" + (": " + "; ".join(hinweise) if hinweise else ""))
        out = {"schluessel": key, "geo": g, "mtl": norm(mtl) if mtl else "", "kante": self.kante, "teile": teile, "hinweise": hinweise}
        if not self.leicht:
            tmp = ziel.with_name(f"{key}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            ersetze(tmp, ziel)
        return key, out

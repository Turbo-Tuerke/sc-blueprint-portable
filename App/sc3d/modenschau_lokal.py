"""Modenschau in der Portable: alles aus der eigenen Data.p4k des Spielers, erst beim Ansehen gebaut.

  python modenschau_lokal.py einrichten     Kataloge schreiben (katalog*.json, charakter*.json, rezepte.json, kennungen.json), noch keine Modelle
  python modenschau_lokal.py dienst         Aufträge von der Standardeingabe: je Zeile {"modell": id} oder {"textur": name}, Antwort {"ok": true}

Aufgerufen von scbp/modenschau_lokal.py des Dashboards. SC_P4K, SC3D_ARBEIT und MODENSCHAU_AUSGABE müssen gesetzt sein; im
Arbeitsordner liegt das gefilterte Verzeichnis index.sqlite, beim Einrichten auch die Kopie der Spieldatenbank.
Das Einrichten beschreibt jedes Teil nur (Material, Größe der Teilnetze, mittlere Farbe aus der kleinsten Texturstufe). Daraus
entstehen dieselben Kataloge wie mit modenschau.py und charaktere.py, ohne die Modelle umzuwandeln.
"""
import concurrent.futures
import json
import multiprocessing
import os
import pathlib
import sqlite3
import sys
import threading
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))   # das eingebettete Python der Portable kennt den Ordner des Skripts nicht
if sys.stdout is None:                                     # Unterprozesse von pythonw.exe haben keine Ausgabe
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")
import modenschau as MS                                    # zuerst: setzt die Umgebung
import charaktere as CH
import modell3d as M
import numpy as np
import sc_textur

REZEPTE = MS.AUS / "rezepte.json"


class Archiv(sc_textur.Archiv):
    """liest nur Einträge aus dem gefilterten Verzeichnis des Dashboards"""

    def __init__(self):
        self.eintraege, self.sperre = None, threading.Lock()
        self.db = sqlite3.connect(sc_textur.DB, check_same_thread=False)
        self.f = open(sc_textur.p4k.P4K, "rb")


M.Archiv = Archiv


class Leicht(M.Ausgabe):
    """beschreibt Modelle, ohne Formen und Bilder abzulegen; merkt sich je Bild, wie man es später baut"""
    leicht = True

    def __init__(self, **kw):
        super().__init__(**{**kw, "neu": True})
        self.bilder, self.netze = {}, {}

    def merke(self, name, rezept, alpha=False):
        ref = "tex/" + name
        if ref not in self.bilder:
            im = self.a.bild(rezept[1], self.kante if "maske" in rezept else 32, alpha_datei=alpha)   # Mischkarten sind in den kleinen Stufen aufgehellt
            self.bilder[ref] = None if im is None else [rezept, (np.asarray(im.convert("RGB").resize((32, 32))).reshape(-1, 3).mean(0) / 255).round(4).tolist()]
        return ref if self.bilder[ref] else None

    def textur(self, pfad, art="farbe", alpha_datei=False, mit_alpha=False):
        if not pfad:
            return None
        return self.merke(M.dateiname(pfad, ("_a" if alpha_datei else "") + ("_rgba" if mit_alpha else "") + f"_{self.kante}.webp"), ["textur", pfad, self.kante, art, alpha_datei, mit_alpha], alpha_datei)

    def teil(self, geo_pfad, mtl=None, name="", lage=None):
        g = M.norm(geo_pfad)
        if g not in self.netze:                            # alle Farbvarianten einer Form kommen nacheinander
            grund, netz = self.a.lies(g), self.a.lies(g + "m")
            if netz is None:
                netz, grund = grund, None
            self.netze = {g: None if netz is None else (grund, netz, M.lies_netz(netz, grund, nur_teile=True))}
        if self.netze[g] is None:
            return None
        grund, netz, teile = self.netze[g]
        return {"name": name, "datei": "", **self.materialien(g, grund, netz, mtl, teile)}


class LeichtTeile(MS.Ausgabe, Leicht):
    def _zonen_eintragen(self, netz, t):
        pass


class LeichtCharakter(CH.Ausgabe, Leicht):
    def _zonen_eintragen(self, netz, t):
        pass

    def kanal(self, pfad, k):
        return self.merke(M.dateiname(pfad, f"_{k}_{self.kante}.webp".lower()), ["kanal", pfad, self.kante, k]) if pfad else None

    def hautbild(self, pfad):
        return self.merke(M.dateiname(pfad, f"_haut_{self.kante}.webp"), ["hautbild", pfad, self.kante]) if pfad else None


# ---------- Einrichten ----------
_A = {}


def folge_eltern():
    """endet das Einrichten vorzeitig, warten die Unterprozesse sonst für immer auf neue Aufträge"""
    multiprocessing.parent_process().join()
    os._exit(1)


def _start(zonen):
    threading.Thread(target=folge_eltern, daemon=True).start()
    _A.update(teile=LeichtTeile(zonen), charakter=LeichtCharakter(zonen))


def _beschreibe(auftrag):
    """alle Farbvarianten einer Form -> [(Schlüssel, Beschreibung oder None)], neue Bilder mit mittlerer Farbe"""
    art, geo, mtls = auftrag
    a, aus = _A[art], []
    vorher = set(a.bilder)
    for mtl in mtls:
        try:
            key, m = a.modell(geo, mtl)
            m = {"teile": [{k: t[k] for k in ("teilnetze", "materialien")} for t in m["teile"]]}
            aus.append((key, m if any(t["teilnetze"] for t in m["teile"]) or art == "teile" else None))
        except Exception:                                  # im Spiel unvollständige Teile bietet die Seite nicht an
            aus.append((M.schluessel(geo, mtl), None))
    a.netze = {}
    return art, aus, {k: v[1] for k, v in a.bilder.items() if v and k not in vorher}


def melde(**x):
    print(json.dumps(x), flush=True)


def folge_dashboard(eingabe):
    """endet das Dashboard, schließt sich die Eingabe: dann nicht allein weiterrechnen"""
    while os.read(eingabe, 1):
        pass
    os._exit(1)


def einrichten():
    # eigene Kopie der Eingabe: Unterprozesse von python.exe erben sonst die Leitung, an der hier gelesen wird, und hängen beim Start
    eingabe, leer = os.dup(0), os.open(os.devnull, os.O_RDONLY)
    os.dup2(leer, 0)
    os.close(leer)
    threading.Thread(target=folge_dashboard, args=(eingabe,), daemon=True).start()
    import spieldaten
    dc = spieldaten.Flach()
    spieldaten.Flach = lambda: dc                          # mehrere Durchgänge, eine Datenbank
    melde(anteil=0.02)
    MS.katalog()
    rohe = {g: MS.lies_json(MS.datei("roh", g)) for g in MS.GESCHLECHTER}
    zonen = rohe["mann"]["zonen"]
    melde(anteil=0.2)
    gelesen = {g: CH.lies_teile(g) for g in rohe}
    melde(anteil=0.3)
    gruppen, rezepte = {}, {}
    for art, liste in (("teile", [(g, m) for x in rohe for _n, g, m in MS.figur(x)] + [(t["geo"], t["mtl"]) for x in rohe.values() for t in x["teile"]]),
                       ("charakter", [x for g in rohe for x in CH.formen(gelesen[g][0], g)])):
        for g, m in dict.fromkeys(liste):
            gruppen.setdefault((art, g), []).append(m)
    modelle, n = {"teile": {}, "charakter": {}}, 0
    auftraege = sorted(((art, g, ms) for (art, g), ms in gruppen.items()), key=lambda x: -len(x[2]))   # große Gruppen zuerst
    # Executor statt Pool: stirbt ein Unterprozess, gibt es eine Fehlermeldung statt endloser Neustarts
    with concurrent.futures.ProcessPoolExecutor(max(1, min(8, (os.cpu_count() or 4) // 2)), initializer=_start, initargs=(zonen,)) as pool:
        for lauf in concurrent.futures.as_completed([pool.submit(_beschreibe, x) for x in auftraege]):
            art, liste, farben = lauf.result()
            modelle[art].update(liste)
            MS._farben.update(farben)
            n += 1
            if n % 50 == 0:
                melde(anteil=round(0.3 + 0.55 * n / len(auftraege), 3))
    for (art, g), ms in gruppen.items():
        rezepte.update({M.schluessel(g, m): [art, g, m] for m in ms if modelle[art].get(M.schluessel(g, m))})
    MS.fertig(st={k: {"ok": bool(m)} for k, m in modelle["teile"].items()}, hole=modelle["teile"].get)
    melde(anteil=0.9)
    haus, stand = LeichtCharakter(zonen), int(time.time())
    for g in rohe:
        CH.fertig(haus.a, haus, gelesen[g], lambda x: M.schluessel(*x) if x and modelle["charakter"].get(M.schluessel(*x)) else None, g, stand)
    MS.schreib_json(REZEPTE, {"modelle": rezepte, "bilder": {k[4:]: v[0] for k, v in haus.bilder.items() if v}})
    MS.kennungen(dc)                                       # für Verkaufsorte und Fundorte
    melde(anteil=1, fertig=True)


# ---------- Dienst ----------
def dienst():
    antwort, sys.stdout = sys.stdout, sys.stderr           # was die Werkzeuge ausgeben, darf die Antworten nicht stören
    rezepte, zonen, haus = MS.lies_json(REZEPTE), MS.lies_json(MS.datei("roh", "mann"))["zonen"], {}

    def baue(x):
        if not haus:
            haus["teile"] = MS.Ausgabe(zonen)
            haus["charakter"] = CH.Ausgabe(zonen, archiv=haus["teile"].a)
        if "modell" in x:
            art, geo, mtl = rezepte["modelle"][x["modell"]]
            haus[art].modell(geo, mtl)
            return True
        art, pfad, kante, *rest = rezepte["bilder"][x["textur"]]
        a = haus["charakter"]
        alt, a.kante = a.kante, kante
        try:
            return M.Ausgabe.textur(a, pfad, *rest) is not None if art == "textur" else getattr(a, art)(pfad, *rest) is not None
        finally:
            a.kante = alt

    for zeile in sys.stdin:
        try:
            r = {"ok": baue(json.loads(zeile))}
        except Exception as ex:
            r = {"ok": False, "fehler": f"{type(ex).__name__}: {ex}"[:200]}
        antwort.write(json.dumps(r) + "\n")
        antwort.flush()


if __name__ == "__main__":
    {"einrichten": einrichten, "dienst": dienst}[sys.argv[1]]()

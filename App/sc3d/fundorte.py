"""Fundorte von Loot Verse für die Modenschau: MEDIA/modenschau/fundorte.json, für die eigene NAS und in der Portable.

  py -3 tools/fundorte.py            einmal je Spiel-Patch: Seite laden, rechnen, fundorte.json schreiben
  py -3 tools/fundorte.py --seite X  statt des Abrufs eine schon geladene Seite benutzen
  py -3 tools/fundorte.py --nur 5.0.0  nur den Anfang der Seite lesen und aufhören, wenn dort noch eine andere Spielversion steht

Mit Zustimmung von Oshida (loot-verse.com) vom 27.12.2026, siehe sc-blueprint-dashboard/LIZENZEN.md. Gespeichert wird je Teil nur, was
angefragt war: bester Ort, beste Chance je Kiste, Zahl der Orte und ob NPCs es tragen. Ganz geladen wird die Seite einmal je Spiel-Patch.
Gerechnet wird wie dort in itemSources, placesForItem und placeOdds; ändert sich der Aufbau der Seite, bricht das Werkzeug ab.
"""
import argparse
import gzip
import json
import os
import pathlib
import re
import sys
import time
import urllib.request

SEITE = "https://loot-verse.com/"
AUS = pathlib.Path(os.environ.get("MODENSCHAU_AUSGABE", "pfad-fehlt"))


MARKE = "const PACK = "


def lade(nur=None):
    """Text der Seite; None, wenn sie noch nicht bei Spielversion <nur> ist (dann wird nur ihr Anfang gelesen)"""
    q = urllib.request.Request(SEITE, headers={"User-Agent": "Mozilla/5.0 (compatible; SCBlueprintArchive)", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(q, timeout=120) as r:
        strom, roh = gzip.GzipFile(fileobj=r) if r.headers.get("Content-Encoding") == "gzip" else r, b""
        while nur:
            stueck = strom.read(65536)
            roh += stueck
            m = re.search(MARKE.encode() + rb'.{0,2000}?"version":"([^"]*)"', roh, re.S)
            if m and m[1].decode() != nur:
                return None
            if m or not stueck:
                break
        return (roh + strom.read()).decode("utf-8")


def paket(text):
    if MARKE not in text:
        raise SystemExit("Loot Verse ist anders aufgebaut als erwartet: Datenblock nicht gefunden. Nichts geschrieben.")
    return json.JSONDecoder().raw_decode(text, text.index(MARKE) + len(MARKE))[0]


def stellen(n):
    """Zahl der Stellen wie auf der Seite: gerundet, aber nie 0, wenn es welche gibt"""
    return max(1, int(n + .5)) if n > 0 else 0


def rechne(P):
    """Klasse (klein) -> Fundort; dazu Version und Stand des ausgewerteten Spielstands (LIVE)"""
    kanal = next(c for c in P["channels"] if c["id"] == "LIVE")
    D, npc = kanal["data"], P["npcs"][kanal["npcs"]]
    pakete, nur_npc = D["socpaks"], {k for k, z in npc["drops"].items() if any(r[1] < 4 for r in z)}
    benutzt = {}                                                   # Verteilung -> [(Vorlage, Kistenart, Eintrag)]
    for pi, v in enumerate(D["presets"]):
        for ci, c in enumerate(v["c"]):
            for e in c["e"]:
                benutzt.setdefault(e[2], []).append((pi, ci, e))
    wo = {}                                                        # (Vorlage, Kistenart) -> [(Paket, Anzahl)]
    for si, s in enumerate(pakete):
        for pi, ci, n in s["s"]:
            wo.setdefault((pi, ci), []).append((si, n))
    anteil = [dict(zip(s["l"], s["w"])) if s.get("w") else {} for s in pakete]
    quellen = {}                                                   # Teil -> [(Kistenart, Chance, Gewicht)]
    for d, folge in enumerate(D["dists"]):
        for pos in range(0, len(folge), 2):
            for pi, ci, e in benutzt.get(d, ()):
                if not wo.get((pi, ci)):
                    continue
                kiste = D["fills"][e[6]][pos // 2] / 1e6 if e[1] == 2 and e[6] >= 0 else None
                if kiste == 0:
                    continue
                chance = e[3] if e[1] != 2 else folge[pos + 1] if kiste is None else kiste
                quellen.setdefault(folge[pos], []).append(((pi, ci), chance, e[3] * chance if e[1] == 2 else e[3]))
    teile = {}
    for i, zeile in enumerate(D["items"]):
        q, je = {}, {}
        for schl, _c, g in quellen.get(i, ()):
            q[schl] = min(1, q.get(schl, 0) + g)
        for schl, qq in q.items():
            for si, n0 in wo[schl]:
                for ort in pakete[si]["l"]:
                    n = n0 * anteil[si].get(ort, 1)
                    r = je.setdefault(ort, [0, 1, 0])
                    r[0] += n
                    r[1] *= (1 - qq) ** n
                    r[2] += n * qq
        eintrag = {"npc": 1} if zeile[1] in nur_npc else {}
        if je:
            ort = min(je, key=lambda o: (je[o][1], -je[o][2], D["locs"][o][-1].casefold()))
            eintrag.update(ort=ort, alle=round(1 - je[ort][1], 5), stellen=stellen(je[ort][0]), orte=sum(1 for r in je.values() if r[0] > 0))
        if quellen.get(i):
            eintrag["kiste"] = round(max(c for _s, c, _g in quellen[i]), 6)
        teile[zeile[1].lower()] = eintrag
    for k in nur_npc:
        teile.setdefault(k.lower(), {})["npc"] = 1
    # Teile ohne eigene Seite dort: im Dashboard ohne Link
    seiten = {z[1].lower() for z in D["items"]} | {k.lower() for k in P["shopItems"]} | {k.lower() for k in P["allItems"][kanal["allItems"]]}
    for art in ("npcs", "ships", "wild", "ores"):
        seiten |= {k.lower() for k in P[art][kanal[art]]["items"]}
    return kanal, D["locs"], teile, seiten


def schreibe(P, klassen):
    kanal, alle_orte, teile, seiten = rechne(P)
    nr, orte, aus = {}, [], {}
    for k in klassen:
        t = dict(teile.get(k.lower()) or {})
        if "ort" in t:
            o = t["ort"]
            if o not in nr:
                nr[o] = len(orte)
                orte.append(alle_orte[o])
            t["ort"] = nr[o]
        if k.lower() not in seiten:
            t["fremd"] = 1
        aus[k] = t
    return {"format": 1, "quelle": SEITE, "version": kanal["version"], "build": kanal["build"], "geladen": time.strftime("%Y-%m-%d"), "orte": orte, "teile": aus}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--seite")
    p.add_argument("--nur")
    a = p.parse_args()
    klassen = json.loads((AUS / "kennungen.json").read_text("utf-8"))
    text = pathlib.Path(a.seite).read_text("utf-8") if a.seite else lade(a.nur)
    if text is None:
        return print("Loot Verse ist noch nicht bei Spielversion", a.nur)
    d = schreibe(paket(text), klassen)
    mit = sum("ort" in t for t in d["teile"].values())
    if mit < len(klassen) / 3:
        raise SystemExit(f"Nur {mit} von {len(klassen)} Teilen mit Fundort: Aufbau der Seite vermutlich geändert. Nichts geschrieben.")
    ziel = AUS / "fundorte.json"
    tmp = ziel.with_suffix(".tmp")
    tmp.write_bytes(json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    tmp.replace(ziel)
    print(f"Fundorte {d['version']}: {mit} Teile mit Ort, {sum(t == {'npc': 1} for t in d['teile'].values())} nur bei NPCs, "
          f"{sum(not t for t in d['teile'].values())} ohne, {sum('fremd' in t for t in d['teile'].values())} dort unbekannt, {len(d['orte'])} beste Orte, {ziel.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()

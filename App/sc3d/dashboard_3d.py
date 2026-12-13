"""3D-Modelle für das SC Blueprint Dashboard aus dem Katalog der Zentrale abgleichen.

Das Dashboard zeigt im Bild-Popup ein drehendes Modell, wenn das Item in media/3d/katalog.json steht.
Dieses Werkzeug sucht für jedes Item des Dashboards (state/catalog/snapshot.json) das passende Modell im
Zentrale-Katalog (S:/sc-agenten-zentrale/data/3d) und kopiert nur das, was fehlt oder sich geändert hat:

  * Zuordnung: Bauplan-Tag BP_CRAFT_<klasse> → Klasse der Zentrale, sonst gleicher Name.
  * Kopiert werden die Modellbeschreibung (daten/modell/<id>.json) und alle Geometrie- und Texturdateien, auf die sie
    verweist. Gleiche Größe und gleiche Änderungszeit = schon da, wird übersprungen.
  * Texturen werden fürs Dashboard verkleinert (Stufe 1, 13.12.2026): Haupttexturen auf höchstens 512 px, die kachelnden
    Muster (tex/layers_*) auf 256 px, WebP mit Qualität 88. Der Dateiname bleibt gleich. Die Zentrale behält die volle
    Größe. Eine verkleinerte Textur trägt die Änderungszeit ihrer Quelle; ändern sich die Grenzen (TEXTUR), wird neu verkleinert.
  * katalog.json und daten/klassen.json schreibt es zuletzt neu (der Name ist der Name im Dashboard, damit das
    Popup ihn findet). So sieht das Dashboard nie einen Eintrag, dessen Dateien noch fehlen.
  * Stufe 2 (13.12.2026): Geometrie kompakt umgewandelt (schreib_geo, etwa 60 % kleiner), höchstens 16 Texturen je Modell
    (begrenze_texturen), und je Modell ein Budget von 2 MB: Liegt es darüber, bekommt dieses Modell die kleinere
    Texturstufe (Dateien mit -klein im Namen, 256/128 px; kein ~, das lässt server.py nicht durch). Die Modellbeschreibung im Dashboard ist deshalb eine
    angepasste Kopie, keine 1:1-Kopie mehr.
  * Dateien, die kein Modell mehr braucht, bleiben liegen. Erst mit --aufraeumen werden sie gelöscht.
  * _sync.json im Ziel hält den Stand fest. Haben sich beide Quellen seitdem nicht geändert, endet es sofort
    (--immer erzwingt den Abgleich).

Aufruf:  D:/Claude/sc3d-arbeit/venv/Scripts/python.exe tools/dashboard_3d.py [--probe] [--immer] [--aufraeumen]
         (braucht Pillow; mit py -3 gestartet, wechselt es von selbst in dieses venv)
Der Wächter (Video/video-auftraege/waechter.ps1) ruft es jede Minute auf, wenn sich eine der Quellen geändert hat,
und lauf.py nach jedem Zieh-Lauf.

Die Dateien gehören Cloud Imperium Games: nur auf die eigene NAS (Entscheidung des Nutzers 13.12.2026, im Heimnetz
über Port 8188 ohne Login). Nie in Git, nie in die Portable, nie hochladen. Der Code dieser Datei liegt dagegen in der
Portable (App/sc3d): scbp/lokal3d.py nutzt schreib_geo, begrenze_texturen und verkleinere für die Modelle aus der eigenen Data.p4k.
"""
import argparse
import json
import os
import pathlib
import re
import shutil
import sys
import time

ZENTRALE = pathlib.Path(os.environ.get('SC3D_NAS', r'S:\sc-agenten-zentrale\data\3d'))
DASHBOARD = pathlib.Path(os.environ.get('SC3D_DASHBOARD', r'S:\sc-blueprint-dashboard'))
ZIEL = DASHBOARD / 'media' / '3d'
SNAPSHOT = DASHBOARD / 'state' / 'catalog' / 'snapshot.json'
VERWEIS = re.compile(r'"((?:geo|tex)/[^"\\]+)"')
VENV = pathlib.Path(os.environ.get('SC3D_VENV_PYTHON', r'D:\Claude\sc3d-arbeit\venv\Scripts\python.exe'))
TEXTUR = {'haupt': 512, 'muster': 256, 'qualitaet': 88,    # Grenzen fürs Dashboard; eine Änderung verkleinert alles neu
          'klein_haupt': 256, 'klein_muster': 128, 'max_anzahl': 16, 'budget': 2_000_000}
AUSWAHL = 2      # Regel in begrenze_texturen; 2 = nur Muster-Normalen weglassen, Farben bleiben
GEO_FORMAT = 1   # SCK1, siehe schreib_geo; eine Änderung wandelt alle Geometrien neu um


def lies(pfad):
    with open(pfad, encoding='utf-8') as f:
        return json.load(f)


def schreib_json(pfad, daten):
    tmp = pfad.with_name(pfad.name + '.tmp')
    tmp.write_text(json.dumps(daten, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    tmp.replace(pfad)


def stempel(pfad):
    s = pfad.stat()
    return [s.st_size, int(s.st_mtime)]


def gleich(quelle, ziel):
    try:
        a, b = quelle.stat(), ziel.stat()
    except FileNotFoundError:
        return False
    return a.st_size == b.st_size and abs(a.st_mtime - b.st_mtime) < 2


def textur_gleich(quelle, ziel):
    try:
        return abs(quelle.stat().st_mtime - ziel.stat().st_mtime) < 2
    except FileNotFoundError:
        return False


def verkleinere(quelle, ziel, grenze):
    from PIL import Image
    with Image.open(quelle) as bild:
        if max(bild.size) <= grenze:
            shutil.copyfile(quelle, ziel)
            return
        bild.load()
        klein = bild.copy()
    klein.thumbnail((grenze, grenze), Image.LANCZOS)
    klein.save(ziel, 'WEBP', quality=TEXTUR['qualitaet'], alpha_quality=100, method=4)


def dashboard_items():
    """(Name, Klasse aus dem Bauplan-Tag) für jedes Item des Dashboards."""
    for item in lies(SNAPSHOT).get('items') or []:
        name = str(item.get('name') or '').strip()
        tag = str((item.get('blueprint') or {}).get('tag') or '')
        klasse = tag[len('BP_CRAFT_'):].lower() if tag.upper().startswith('BP_CRAFT_') else ''
        if name:
            yield name, klasse


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--probe', action='store_true', help='nur zählen, nichts kopieren oder schreiben')
    ap.add_argument('--immer', action='store_true', help='auch abgleichen, wenn sich keine Quelle geändert hat')
    ap.add_argument('--aufraeumen', action='store_true', help='Dateien löschen, die kein Modell mehr braucht')
    a = ap.parse_args()
    if not a.probe:
        try:
            import PIL  # noqa: F401
        except ImportError:
            if VENV.is_file() and pathlib.Path(sys.executable).resolve() != VENV.resolve():
                import subprocess
                return subprocess.call([str(VENV), __file__, *sys.argv[1:]])
            print('Pillow fehlt: bitte mit dem venv des 3D-Katalogs starten.')
            return 1

    quellen = {'snapshot': stempel(SNAPSHOT), 'katalog': stempel(ZENTRALE / 'katalog.json'),
               'klassen': stempel(ZENTRALE / 'daten' / 'klassen.json'), 'textur': TEXTUR, 'geo': GEO_FORMAT, 'auswahl': AUSWAHL}
    stand_pfad = ZIEL / '_sync.json'
    try:
        alt = lies(stand_pfad)
    except (OSError, ValueError):
        alt = {}
    if not (a.immer or a.probe or a.aufraeumen) and alt.get('quellen') == quellen:
        print('Nichts geändert.')
        return 0

    if a.probe:
        return abgleichen(a, quellen, stand_pfad, alt)
    sperre = ZIEL / '_sync.lock'
    ZIEL.mkdir(parents=True, exist_ok=True)
    if sperre.exists() and time.time() - sperre.stat().st_mtime > 2 * 3600:
        sperre.unlink(missing_ok=True)   # Überbleibsel eines abgebrochenen Laufs
    try:
        os.close(os.open(sperre, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        print('Es läuft schon ein Abgleich.')
        return 0
    try:
        return abgleichen(a, quellen, stand_pfad, alt)
    finally:
        sperre.unlink(missing_ok=True)


def textur_ref(ref, stufe):
    """Pfad der Textur in der gewünschten Stufe: 0 = Grundgröße unter dem Originalnamen, 1 = kleinere Fassung (-klein)."""
    if stufe == 0:
        return ref
    stamm, _, endung = ref.rpartition('.')
    return f'{stamm}-klein.{endung}'


def sorge_fuer(ref, quelle, erledigt, zaehler):
    """Datei im Dashboard bereitstellen (umwandeln oder kopieren), wenn sie fehlt oder veraltet ist. Gibt die Größe zurück."""
    ziel = ZIEL / 'daten' / ref
    if ref not in erledigt:
        if ref.startswith('geo/'):
            frisch = textur_gleich(quelle, ziel) and not erledigt.get('_neu_geo')
        elif ref.startswith('tex/'):
            frisch = textur_gleich(quelle, ziel) and not erledigt.get('_neu_tex')
        else:
            frisch = gleich(quelle, ziel)
        if not frisch:
            ziel.parent.mkdir(parents=True, exist_ok=True)
            tmp = ziel.with_name(ziel.name + '.tmp')
            if ref.startswith('geo/'):
                schreib_geo(quelle, tmp, erledigt['_teile'][ref])
            elif ref.startswith('tex/'):
                klein = ref.endswith('-klein.webp')
                muster = quelle.name.startswith('layers_')
                grenze = TEXTUR['klein_muster' if muster else 'klein_haupt'] if klein else TEXTUR['muster' if muster else 'haupt']
                verkleinere(quelle, tmp, grenze)
            else:
                shutil.copyfile(quelle, tmp)
            st = quelle.stat()
            os.utime(tmp, (st.st_atime, st.st_mtime))
            tmp.replace(ziel)
            zaehler['neu'] += 1
        erledigt[ref] = ziel.stat().st_size
    return erledigt[ref]


def schreib_geo(quelle, ziel, teil):
    """Geometrie kompakt (SCK1): Lage uint16 im Quader, Normale int16, Tangente int8, UV uint16, Indizes uint16 wenn möglich.
    Vorher 48 Byte je Punkt + 4 je Index, danach 20 Byte + 2 oder 4. Der Betrachter packt es beim Laden wieder aus."""
    import numpy as np
    n, m = teil['punkte'], teil['indizes']
    roh = quelle.read_bytes()
    if len(roh) != n * 48 + m * 4:
        shutil.copyfile(quelle, ziel)   # unbekannter Aufbau: unverändert lassen, der Betrachter kann beides
        return
    f = np.frombuffer(roh, dtype='<f4', count=n * 12)
    pos, nrm, tan, uv = f[:n * 3].reshape(n, 3), f[n * 3:n * 6].reshape(n, 3), f[n * 6:n * 10].reshape(n, 4), f[n * 10:].reshape(n, 2)
    idx = np.frombuffer(roh, dtype='<u4', offset=n * 48, count=m)
    pmin, pmax = pos.min(0) if n else np.zeros(3), pos.max(0) if n else np.zeros(3)
    umin, umax = uv.min(0) if n else np.zeros(2), uv.max(0) if n else np.zeros(2)
    q = lambda a, lo, hi: np.round((a - lo) / np.where(hi > lo, hi - lo, 1) * 65535).clip(0, 65535).astype('<u2')
    teile = [np.array([0x314B4353, 1, n, m, 2 if n <= 65536 else 4], dtype='<u4').tobytes(),
             np.concatenate([pmin, pmax, umin, umax]).astype('<f4').tobytes(), b'\0' * 4]
    for blk in (q(pos, pmin, pmax), np.round(np.clip(nrm, -1, 1) * 32767).astype('<i2'),
                np.round(np.clip(tan, -1, 1) * 127).astype('i1'), q(uv, umin, umax),
                idx.astype('<u2') if n <= 65536 else idx):
        b = blk.tobytes()
        teile.append(b + b'\0' * (-len(b) % 4))
    ziel.write_bytes(b''.join(teile))


def begrenze_texturen(modell):
    """Höchstens TEXTUR['max_anzahl'] verschiedene Texturen je Modell, soweit es ohne Farbverlust geht: es fallen nur
    selten genutzte Muster-Normalen weg (Feinstruktur). Muster-Farben bleiben immer, ohne sie färbt der Betrachter die
    Schicht flach ein und das Modell sieht falsch aus (Novikov wurde orange statt grau). Den Rest fängt das Budget ab."""
    plaetze = []
    for teil in modell.get('teile') or []:
        for mat in (teil.get('materialien') or {}).values():
            for L in mat.get('schichten') or []:
                if L:
                    for k in ('norm', 'diff'):
                        if L.get(k):
                            plaetze.append((L, k))
    alle = set(VERWEIS.findall(json.dumps(modell)))
    if len(alle) <= TEXTUR['max_anzahl']:
        return 0
    zahl = {}
    for L, k in plaetze:
        zahl[L[k]] = zahl.get(L[k], 0) + 1
    weg = 0
    for prio in ('norm',):
        for ref in sorted({L[k] for L, k in plaetze if k == prio and L.get(k)}, key=lambda r: zahl[r]):
            if len(alle) <= TEXTUR['max_anzahl']:
                return weg
            for L, k in plaetze:
                if L.get(k) == ref:
                    del L[k]
            alle = set(VERWEIS.findall(json.dumps(modell)))
            weg += 1
    return weg


def abgleichen(a, quellen, stand_pfad, alt):
    katalog = lies(ZENTRALE / 'katalog.json')
    klassen = lies(ZENTRALE / 'daten' / 'klassen.json')
    nach_klasse = {str(e.get('klasse', '')).lower(): e for e in katalog if e.get('klasse')}
    nach_name = {}
    for e in katalog:
        nach_name.setdefault(str(e.get('name', '')).strip().lower(), e)

    plan, ohne, gesehen = [], 0, set()
    for name, klasse in dashboard_items():
        e = nach_klasse.get(klasse) or nach_name.get(name.lower())
        modell = klassen.get(e['klasse']) if e else None
        if not modell or name in gesehen:
            ohne += not modell
            continue
        try:
            daten = lies(ZENTRALE / 'daten' / 'modell' / f'{modell}.json')
        except (OSError, ValueError):
            ohne += 1
            continue
        if any(not (ZENTRALE / 'daten' / v).is_file() for v in set(VERWEIS.findall(json.dumps(daten)))):
            ohne += 1   # unvollständiges Modell in der Zentrale: lieber kein Eintrag als ein kaputtes Popup
            continue
        gesehen.add(name)
        plan.append((name, e, modell, daten))
    print(f'Dashboard-Items mit Modell: {len(plan)} (ohne Modell: {ohne})')
    if a.probe:
        return 0

    alte = alt.get('quellen') or {}
    erledigt = {'_neu_tex': alte.get('textur') != TEXTUR, '_neu_geo': alte.get('geo') != GEO_FORMAT, '_teile': {}}
    zaehler = {'neu': 0}
    eintraege, neue_klassen, dateien, gespart, klein, ueber = [], {}, set(), 0, 0, []
    for nr, (name, e, modell, daten) in enumerate(plan, 1):
        if modell not in neue_klassen.values():
            for teil in daten.get('teile') or []:
                if teil.get('datei'):
                    erledigt['_teile'][teil['datei']] = teil
            gespart += begrenze_texturen(daten)
            refs = sorted(set(VERWEIS.findall(json.dumps(daten))))
            groesse = sum(sorge_fuer(r, ZENTRALE / 'daten' / r, erledigt, zaehler) for r in refs)
            if groesse > TEXTUR['budget']:   # zu groß: alle Texturen dieses Modells eine Stufe kleiner
                text = json.dumps(daten, ensure_ascii=False)
                for r in refs:
                    if r.startswith('tex/'):
                        sorge_fuer(textur_ref(r, 1), ZENTRALE / 'daten' / r, erledigt, zaehler)
                        text = text.replace(f'"{r}"', f'"{textur_ref(r, 1)}"')
                daten = json.loads(text)
                refs = sorted(set(VERWEIS.findall(text)))
                groesse = sum(erledigt[r] for r in refs)
                klein += 1
                if groesse > TEXTUR['budget']:
                    ueber.append((name, round(groesse / 1e6, 1)))
            dateien.update(refs)
            ziel = ZIEL / 'daten' / 'modell' / f'{modell}.json'
            inhalt = json.dumps(daten, ensure_ascii=False, separators=(',', ':'))
            try:
                gleich_ = ziel.read_text(encoding='utf-8') == inhalt
            except OSError:
                gleich_ = False
            if not gleich_:
                ziel.parent.mkdir(parents=True, exist_ok=True)
                tmp = ziel.with_name(ziel.name + '.tmp')
                tmp.write_text(inhalt, encoding='utf-8')
                tmp.replace(ziel)
        dateien.add(f'modell/{modell}.json')
        eintraege.append({**e, 'name': name})
        neue_klassen[e['klasse']] = modell
        if nr % 100 == 0:
            print(f'  {nr}/{len(plan)} Modelle, {zaehler["neu"]} Dateien neu')

    schreib_json(ZIEL / 'daten' / 'klassen.json', neue_klassen)
    schreib_json(ZIEL / 'katalog.json', sorted(eintraege, key=lambda e: e['name'].lower()))

    vorhanden = {p.relative_to(ZIEL / 'daten').as_posix() for p in (ZIEL / 'daten').rglob('*')
                 if p.is_file() and p.name != 'klassen.json' and not p.name.endswith('.tmp')}
    uebrig = sorted(vorhanden - dateien)
    geloescht = 0
    if a.aufraeumen:
        for d in uebrig:
            (ZIEL / 'daten' / d).unlink(missing_ok=True)
            geloescht += 1
    gesamt = sum(erledigt[d] for d in dateien if d in erledigt)
    schreib_json(stand_pfad, {'quellen': quellen, 'zeit': time.strftime('%Y-%m-%d %H:%M:%S'),
                              'modelle': len(eintraege), 'dateien': len(dateien), 'neu': zaehler['neu'],
                              'mb': round(gesamt / 1e6, 1), 'texturen_weg': gespart, 'kleiner': klein,
                              'ueber_budget': ueber, 'geloescht': geloescht, 'uebrig': len(uebrig) - geloescht})
    print(f'Fertig: {zaehler["neu"]} Dateien neu, zusammen {gesamt / 1e6:.1f} MB (ohne Modellbeschreibungen). '
          f'{gespart} Texturen weggelassen, {klein} Modelle mit kleineren Texturen, über dem Budget: {len(ueber)}. '
          f'Nicht mehr gebraucht: {len(uebrig)}, gelöscht: {geloescht}.')
    for n_, mb in ueber[:20]:
        print(f'  über dem Budget: {n_} ({mb} MB)')
    return 0


if __name__ == '__main__':
    sys.exit(main())

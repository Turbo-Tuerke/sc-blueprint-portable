"""Portable: 3D-Modelle lokal aus der Data.p4k des Spielers (Entscheidung des Nutzers 13.12.2026).

Nichts wird heruntergeladen oder weitergegeben. Die Portable liest nur die Spielinstallation dessen, der sie startet:

  1. Einrichten (Knopf in den Einstellungen, danach von selbst nach jedem Spiel-Patch):
     Inhaltsverzeichnis der Data.p4k lesen. Gemerkt werden nur Modell-, Material- und Texturdateien (ERLAUBT).
     Aus der Spieldatenbank (Game2.dcb) entsteht der Katalog: Klasse → Geometrie und Material. Die Kopie der
     Spieldatenbank wird danach wieder gelöscht.
  2. Zuordnung zu den Items des Dashboards (Bauplan-Tag BP_CRAFT_<klasse>, sonst gleicher Name): MEDIA/3d/katalog.json
     und daten/klassen.json. Das Popup zeigt den 3D-Knopf nur für diese Items.
  3. Ein Modell wird erst gebaut, wenn es jemand öffnet: nur dessen Dateien werden gelesen, umgewandelt (wie die
     NAS-Fassung: kompakte Geometrie SCK1, Texturen 512/256 px, Budget 2 MB) und unter MEDIA/3d/daten vorgehalten.
  4. Die Modenschau bekommt beim Einrichten ihre Kataloge und baut Teile ebenso erst beim Ansehen (modenschau_lokal.py).

Die Werkzeuge (p4k, dcb, katalog3d, modell3d, dashboard_3d …) stammen aus projekte/sc-3d-katalog/tools. Die Portable
bringt sie unter App/sc3d mit (build-portable.py). Braucht Python ≥ 3.14 (compression.zstd), numpy und Pillow.
"""
import json
import os
import pathlib
import re
import shutil
import sqlite3
import sys
import threading
import time

from .modenschau_lokal import ModenschauLokal

# Nur diese Dateien aus der Data.p4k werden je gelesen: Modelle, Materialien, Texturen (+ Teilstufen), die Gesichtsformen
# der Charaktererstellung, dazu einmalig
# Spieldatenbank und Namenstexte für den Katalog. Alles andere (Skripte, Audio, Spielwerte …) bleibt unberührt.
ERLAUBT = re.compile(r'(\.(skin|skinm|cgf|cgfm|cga|cgam|cdf|chr|mtl)|_pu_(head|eyes)\.dna|\.dds(\.\d{1,2})?a?|\.dds\.a)$')   # .dds.a: Kopf des Glanzbilds
KATALOG_DATEIEN = ('game2.dcb', 'localization/english/global.ini')
VERSION = 3      # Aufbau des lokalen Stands; eine Änderung richtet alles neu ein


def werkzeuge():
    """Ordner mit den Werkzeugen des 3D-Katalogs: Portable App/sc3d, sonst das Nachbarprojekt (Entwicklung)."""
    for p in (os.environ.get('SCBP_SC3D_TOOLS'), pathlib.Path(__file__).resolve().parent.parent / 'sc3d',
              pathlib.Path(__file__).resolve().parents[2] / 'sc-3d-katalog' / 'tools'):
        if p and (pathlib.Path(p) / 'modell3d.py').is_file():
            return pathlib.Path(p)
    return None


def bereit():
    """None, wenn alles da ist, sonst der Grund (für die Anzeige)."""
    if sys.version_info < (3, 14):
        return 'Dafür braucht die Portable Python 3.14 oder neuer.'
    try:
        import numpy  # noqa: F401
        import PIL  # noqa: F401
    except ImportError:
        return 'numpy oder Pillow fehlt in der Portable.'
    if not werkzeuge():
        return 'Die 3D-Werkzeuge fehlen in der Portable.'
    return None


def p4k_pfad(sc_root, channel):
    return pathlib.Path(sc_root or '') / (channel or 'LIVE') / 'Data.p4k'


def signatur(p4k):
    s = p4k.stat()
    return [s.st_size, int(s.st_mtime)]


def norm(pfad):
    p = pfad.replace('\\', '/').lower()
    return p[5:] if p.startswith('data/') else p


class Lokal3D:
    def __init__(self, media3d, arbeit, snapshot_fn, log=print):
        """media3d: MEDIA/3d (das liefert serve_3d aus), arbeit: Arbeitsordner (Index, Rohfassung der Modelle),
        snapshot_fn(): Items des Dashboards als Liste von dicts (name, blueprint.tag)."""
        self.ziel, self.arbeit, self.snapshot_fn, self.log = pathlib.Path(media3d), pathlib.Path(arbeit), snapshot_fn, log
        self.roh = self.arbeit / 'roh'
        self.modenschau = ModenschauLokal(self.ziel.parent / 'modenschau', self.arbeit, werkzeuge, log)
        self.stand_pfad = self.ziel / '_lokal.json'
        self.sperre, self.bau_sperre = threading.Lock(), threading.Lock()
        self.lauf = None                 # laufende Einrichtung (Thread)
        self.phase, self.fehler, self.fortschritt = '', '', 0.0
        self._mods, self._p4k, self._archiv, self._ausgabe = None, None, None, None

    # ---------- Stand ----------
    def stand(self):
        try:
            return json.loads(self.stand_pfad.read_text('utf-8'))
        except (OSError, ValueError):
            return {}

    def status(self, p4k):
        st = self.stand()
        gefunden = p4k.is_file()
        veraltet = bool(st) and gefunden and (st.get('sig') != signatur(p4k) or st.get('version') != VERSION)
        groesse = 0
        for d in (self.ziel / 'daten', self.modenschau.ziel):
            if d.is_dir():
                groesse += sum(f.stat().st_size for f in d.rglob('*') if f.is_file())
        return {'bereit': bereit(), 'p4k': str(p4k), 'gefunden': gefunden, 'eingerichtet': bool(st.get('zeit')),
                'veraltet': veraltet, 'laeuft': bool(self.lauf and self.lauf.is_alive()), 'phase': self.phase,
                'fortschritt': round(self.fortschritt, 3), 'fehler': self.fehler, 'zeit': st.get('zeit'),
                'items': st.get('items', 0), 'gebaut': len(list((self.ziel / 'daten' / 'modell').glob('*.json'))) if (self.ziel / 'daten' / 'modell').is_dir() else 0,
                'modenschau': self.modenschau.da(), 'modenschauFehler': self.modenschau.fehler,
                'mb': round(groesse / 1e6, 1)}

    # ---------- Werkzeuge laden ----------
    def _module(self, p4k):
        """Werkzeuge mit den Pfaden dieser Portable laden (sie lesen ihre Pfade beim Import aus Umgebungsvariablen)."""
        if self._mods is None:
            os.environ['SC_P4K'] = str(p4k)
            os.environ['SC3D_ARBEIT'] = str(self.arbeit)
            os.environ['SC3D_AUSGABE'] = str(self.roh)
            os.environ['SC3D_KANTE'] = '512'
            os.environ.setdefault('SC3D_SPRACHE', '')      # Namen englisch; zugeordnet wird über die Klasse
            w = str(werkzeuge())
            if w not in sys.path:
                sys.path.insert(0, w)
            import p4k as m_p4k
            import sc_textur
            import modell3d
            import dashboard_3d
            self._mods = {'p4k': m_p4k, 'sc_textur': sc_textur, 'modell3d': modell3d, 'dashboard_3d': dashboard_3d}
        m = self._mods
        if self._p4k != str(p4k):                         # anderer Spielordner: Archiv neu öffnen
            m['p4k'].P4K = str(p4k)
            self._p4k, self._archiv, self._ausgabe = str(p4k), None, None
        return m

    def _archiv_oeffnen(self, p4k):
        m = self._module(p4k)
        if self._archiv is None:
            db_pfad = self.arbeit / 'index.sqlite'
            basis = m['sc_textur'].Archiv

            class Archiv(basis):
                """liest nur Einträge aus dem gefilterten Verzeichnis – also nur, was ERLAUBT zulässt"""
                def __init__(self):
                    self.eintraege, self.sperre = None, threading.Lock()
                    self.db = sqlite3.connect(db_pfad, check_same_thread=False)
                    self.f = open(p4k, 'rb')

            self._archiv = Archiv()
        return self._archiv

    def _archiv_schliessen(self):
        if self._archiv is not None:                       # sonst lässt sich index.sqlite unter Windows nicht ersetzen
            self._archiv.db.close()
            self._archiv.f.close()
        self._archiv = self._ausgabe = None

    # ---------- Einrichten ----------
    def einrichten(self, p4k, still=False):
        """startet die Einrichtung im Hintergrund (Index, Katalog, Zuordnung). Gibt False zurück, wenn sie schon läuft."""
        with self.sperre:
            if self.lauf and self.lauf.is_alive():
                return False
            self.fehler, self.phase, self.fortschritt = '', 'Start', 0.0
            self.lauf = threading.Thread(target=self._einrichten, args=(pathlib.Path(p4k),), daemon=True, name='lokal3d')
            self.lauf.start()
            return True

    def _einrichten(self, p4k):
        t0 = time.time()
        try:
            grund = bereit()
            if grund:
                raise RuntimeError(grund)
            if not p4k.is_file():
                raise RuntimeError(f'Data.p4k nicht gefunden: {p4k}')
            self.arbeit.mkdir(parents=True, exist_ok=True)
            sig = signatur(p4k)
            m = self._module(p4k)
            with self.bau_sperre, self.modenschau.angehalten():
                self._archiv_schliessen()
                self.phase = 'Inhaltsverzeichnis der Data.p4k lesen'
                self._index(m, p4k)
                self.phase = 'Spieldatenbank lesen'
                self.fortschritt = 0.5
                neu = self.stand().get('sig') != sig or self.stand().get('version') != VERSION
                self._katalog(m, p4k, neu)
                if neu:
                    # neuer Spielstand: früher gebaute Modelle passen evtl. nicht mehr
                    for d in (self.ziel / 'daten', self.roh / 'daten'):
                        shutil.rmtree(d, ignore_errors=True)
                self.phase = 'Items zuordnen'
                self.fortschritt = 0.9
                n = self.zuordnen(p4k)
                self._schreib(self.stand_pfad, {'version': VERSION, 'sig': sig, 'p4k': str(p4k), 'items': n,
                                                'zeit': time.strftime('%Y-%m-%d %H:%M:%S'), 'dauer_s': round(time.time() - t0)})
            self.phase, self.fortschritt = 'Fertig', 1.0
            self.log(f'3D lokal: eingerichtet in {time.time() - t0:.0f} s, {n} Items mit Modell')
        except Exception as ex:  # Anzeige statt Absturz
            self.fehler, self.phase = f'{type(ex).__name__}: {ex}'[:300], 'Fehler'
            self.log(f'3D lokal: Einrichtung fehlgeschlagen: {self.fehler}')

    def _index(self, m, p4k):
        """gefiltertes Verzeichnis als SQLite (nur ERLAUBT + die Katalog-Dateien)"""
        db = self.arbeit / 'index.sqlite'
        tmp = db.with_suffix('.neu')
        tmp.unlink(missing_ok=True)
        c = sqlite3.connect(tmp)
        c.execute('CREATE TABLE e(name TEXT PRIMARY KEY, method INT, csize INT, lho INT, usize INT) WITHOUT ROWID')
        zeilen, n = [], 0
        for name, method, csize, usize, lho, crypt in m['p4k'].read_cd():
            n += 1
            if crypt:
                continue                                   # verschlüsselte Einträge werden nie gelesen
            k = norm(name)
            if k in KATALOG_DATEIEN or ERLAUBT.search(k):
                zeilen.append((k, method, csize, lho, usize))
        c.executemany('INSERT OR REPLACE INTO e VALUES(?,?,?,?,?)', zeilen)
        c.commit()
        c.close()
        os.replace(tmp, db)
        self.log(f'3D lokal: {len(zeilen)} von {n} Einträgen gemerkt')

    def _katalog(self, m, p4k, neu):
        """Spieldatenbank und englische Texte kurz auslagern, Katalog bauen, Kopien wieder löschen"""
        a = self._archiv_oeffnen(p4k)
        dcb_pfad, ini = self.arbeit / 'Game2.dcb', self.arbeit / 'global_en.ini'
        try:
            for ziel, quelle in ((dcb_pfad, 'game2.dcb'), (ini, 'localization/english/global.ini')):
                daten = a.lies(quelle)
                if not daten:
                    raise RuntimeError(f'{quelle} fehlt in der Data.p4k')
                ziel.write_bytes(daten)
                del daten
            import katalog3d
            katalog3d.main()
            self.phase, self.fortschritt = 'Modenschau vorbereiten', 0.6
            self.modenschau.einrichten(p4k, lambda x: setattr(self, 'fortschritt', 0.6 + 0.3 * x), neu)
        finally:
            import gc
            for mod in ('katalog3d', 'spieldaten', 'dcb'):
                sys.modules.pop(mod, None)                 # gibt das mmap der Spieldatenbank frei
            gc.collect()
            for f in (dcb_pfad, ini):
                try:
                    f.unlink(missing_ok=True)
                except OSError:
                    pass

    def zuordnen(self, p4k):
        """Dashboard-Items ↔ Katalog. Schreibt MEDIA/3d/katalog.json und daten/klassen.json; gibt die Zahl zurück."""
        schluessel = self._module(p4k)['modell3d'].schluessel
        katalog = json.loads((self.roh / 'katalog.json').read_text('utf-8'))
        nach_klasse = {str(e.get('klasse', '')).lower(): e for e in katalog if e.get('klasse') and e.get('geo')}
        nach_name = {}
        for e in katalog:
            if e.get('geo'):
                nach_name.setdefault(str(e.get('name', '')).strip().lower(), e)
        eintraege, klassen, gesehen = [], {}, set()
        for item in self.snapshot_fn() or []:
            name = str(item.get('name') or '').strip()
            tag = str((item.get('blueprint') or {}).get('tag') or '')
            klasse = tag[len('BP_CRAFT_'):].lower() if tag.upper().startswith('BP_CRAFT_') else ''
            e = nach_klasse.get(klasse) or nach_name.get(name.lower())
            if not name or not e or name in gesehen:
                continue
            gesehen.add(name)
            eintraege.append({**e, 'name': name})
            klassen[e['klasse']] = schluessel(e['geo'], e.get('mtl', ''))
        (self.ziel / 'daten').mkdir(parents=True, exist_ok=True)
        self._schreib(self.ziel / 'daten' / 'klassen.json', klassen)
        self._schreib(self.ziel / 'katalog.json', sorted(eintraege, key=lambda e: e['name'].lower()))
        return len(eintraege)

    # ---------- ein Modell bauen ----------
    def modell(self, p4k, key):
        """baut das Modell <key> (falls noch nicht da) und gibt den Pfad der Beschreibung zurück, sonst None"""
        ziel = self.ziel / 'daten' / 'modell' / f'{key}.json'
        if ziel.is_file():
            return ziel
        if bereit() or not p4k.is_file() or not (self.arbeit / 'index.sqlite').is_file():
            return None
        with self.bau_sperre:
            if ziel.is_file():
                return ziel
            klassen = json.loads((self.ziel / 'daten' / 'klassen.json').read_text('utf-8'))
            klasse = next((k for k, v in klassen.items() if v == key), None)
            eintrag = next((e for e in json.loads((self.ziel / 'katalog.json').read_text('utf-8')) if e.get('klasse') == klasse), None)
            if not eintrag:
                return None
            m = self._module(p4k)
            a = self._archiv_oeffnen(p4k)
            if self._ausgabe is None:
                self._ausgabe = m['modell3d'].Ausgabe(archiv=a, kante=512)
            t0 = time.time()
            _k, daten = self._ausgabe.modell(eintrag['geo'], eintrag.get('mtl', ''))
            self._umwandeln(m['dashboard_3d'], key, daten)
            self.log(f'3D lokal: {eintrag["name"]} gebaut in {time.time() - t0:.1f} s')
        return ziel if ziel.is_file() else None

    def _umwandeln(self, d3, key, daten):
        """wie dashboard_3d.abgleichen für ein Modell: höchstens 16 Texturen, SCK1-Geometrie, Texturgrenzen, 2-MB-Budget"""
        roh_daten, ziel_daten = self.roh / 'daten', self.ziel / 'daten'
        teile = {t['datei']: t for t in daten.get('teile') or [] if t.get('datei')}
        d3.begrenze_texturen(daten)
        refs = sorted(set(d3.VERWEIS.findall(json.dumps(daten))))

        def bereitstellen(ref, quelle_ref):
            z = ziel_daten / ref
            if not z.is_file():
                z.parent.mkdir(parents=True, exist_ok=True)
                tmp = z.with_name(z.name + '.tmp')
                q = roh_daten / quelle_ref
                if ref.startswith('geo/'):
                    d3.schreib_geo(q, tmp, teile[quelle_ref])
                else:
                    klein, muster = ref.endswith('-klein.webp'), q.name.startswith('layers_')
                    T = d3.TEXTUR
                    d3.verkleinere(q, tmp, T['klein_muster' if muster else 'klein_haupt'] if klein else T['muster' if muster else 'haupt'])
                tmp.replace(z)
            return z.stat().st_size

        groesse = sum(bereitstellen(r, r) for r in refs)
        if groesse > d3.TEXTUR['budget']:
            text = json.dumps(daten, ensure_ascii=False)
            for r in refs:
                if r.startswith('tex/'):
                    bereitstellen(d3.textur_ref(r, 1), r)
                    text = text.replace(f'"{r}"', f'"{d3.textur_ref(r, 1)}"')
            daten = json.loads(text)
        for r in refs:                                     # Rohgeometrie wird nicht mehr gebraucht
            if r.startswith('geo/'):
                (roh_daten / r).unlink(missing_ok=True)
        z = ziel_daten / 'modell' / f'{key}.json'
        z.parent.mkdir(parents=True, exist_ok=True)
        self._schreib(z, daten)

    # ---------- Aufräumen ----------
    def leeren(self):
        """alle lokal gebauten 3D-Daten löschen (die Data.p4k bleibt unberührt)"""
        with self.bau_sperre, self.modenschau.angehalten():
            self._archiv_schliessen()
            shutil.rmtree(self.ziel, ignore_errors=True)
            self.modenschau.leeren()
            shutil.rmtree(self.arbeit, ignore_errors=True)
            self.phase, self.fehler, self.fortschritt = '', '', 0.0

    @staticmethod
    def _schreib(pfad, daten):
        pfad.parent.mkdir(parents=True, exist_ok=True)
        tmp = pfad.with_name(pfad.name + '.tmp')
        tmp.write_text(json.dumps(daten, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        tmp.replace(pfad)

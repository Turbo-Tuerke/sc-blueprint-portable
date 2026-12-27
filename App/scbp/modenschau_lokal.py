"""Portable: Teile der Modenschau aus der eigenen Data.p4k des Spielers.

Gerechnet wird in eigenen Prozessen (sc-3d-katalog/tools/modenschau_lokal.py, in der Portable App/sc3d): einmal beim Einrichten,
danach baut ein kleiner Dienst jedes Teil und jedes Bild, wenn die Seite es zum ersten Mal anfordert. Nach zwei Minuten ohne
Auftrag beenden sich die Dienste, dann ist auch die Data.p4k wieder frei.
"""
import contextlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

RUHE = 120
TAG, PAUSE = 86400, 6 * 3600                             # Fundorte: nachsehen, ob Loot Verse den Patch schon hat; Abstand nach einem Fehler
ANZAHL = max(1, min(4, (os.cpu_count() or 4) // 3))


class Dienst:
    def __init__(self, befehl, env):
        self.p = subprocess.Popen(befehl + ['dienst'], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  text=True, encoding='utf-8', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

    def auftrag(self, x):
        self.p.stdin.write(json.dumps(x) + '\n')
        self.p.stdin.flush()
        zeile = self.p.stdout.readline()
        if not zeile:
            raise RuntimeError('Hilfsprozess beendet')
        return json.loads(zeile)

    def ende(self):
        try:
            self.p.kill()
            self.p.wait(5)
            self.p.stdin.close()
            self.p.stdout.close()
        except (OSError, subprocess.TimeoutExpired):
            pass


class ModenschauLokal:
    def __init__(self, ziel, arbeit, werkzeuge, log=print):
        self.ziel, self.arbeit, self.werkzeuge, self.log = ziel, arbeit, werkzeuge, log
        self.sperre, self.frei = threading.Lock(), threading.Event()
        self.frei.set()                                    # gelöscht, solange eingerichtet wird
        self.rezepte, self.schloesser, self.alle = None, {}, set()
        self.pool, self.plaetze, self.zuletzt, self.waechter = queue.LifoQueue(), threading.Semaphore(ANZAHL), 0, None
        self.fehler = ''

    def da(self):
        return (self.ziel / 'katalog.json').is_file() and (self.ziel / 'rezepte.json').is_file()

    def _start(self, p4k):
        env = {**os.environ, 'SC_P4K': str(p4k), 'SC3D_ARBEIT': str(self.arbeit), 'MODENSCHAU_AUSGABE': str(self.ziel)}
        return [sys.executable, str(self.werkzeuge() / 'modenschau_lokal.py')], env

    @contextlib.contextmanager
    def angehalten(self):
        """Löschen und Einrichten ersetzen Dateien, die ein Dienst offen hält: laufende Aufträge abwarten, alle Dienste beenden, neue erst danach"""
        self.frei.clear()
        plaetze = 0
        try:
            while plaetze < ANZAHL:
                if self.plaetze.acquire(timeout=30):
                    plaetze += 1
                else:                                      # hängt fest: Dienst beenden, der Auftrag gibt seinen Platz dann frei
                    for d in list(self.alle):
                        d.ende()
            self.beende()
            yield
        finally:
            for _ in range(plaetze):
                self.plaetze.release()
            self.frei.set()

    # ---------- Einrichten ----------
    def einrichten(self, p4k, melde, neu):
        """Kataloge bauen; neu: früher gebaute Teile gehören zu einem anderen Spielstand"""
        try:
            self.rezepte, self.fehler = None, ''
            if neu:
                shutil.rmtree(self.ziel, ignore_errors=True)
            self.ziel.mkdir(parents=True, exist_ok=True)
            befehl, env = self._start(p4k)
            with tempfile.TemporaryFile() as err:
                p = subprocess.Popen(befehl + ['einrichten'], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, text=True,
                                     encoding='utf-8', errors='replace', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                fertig = False
                for zeile in p.stdout:
                    if zeile.startswith('{"anteil"'):
                        x = json.loads(zeile)
                        fertig = bool(x.get('fertig'))
                        melde(x['anteil'])
                p.stdout.close()
                p.stdin.close()
                if p.wait() or not fertig:
                    err.seek(0)
                    text = err.read().decode('utf-8', 'replace').strip().splitlines()
                    raise RuntimeError((text or ['Hilfsprozess abgebrochen'])[-1])
        except Exception as ex:  # die 3D-Modelle der Baupläne sollen trotzdem gehen
            self.fehler = f'{type(ex).__name__}: {ex}'[:300]
            self.log('Modenschau lokal: ' + self.fehler)

    # ---------- Ein Teil oder Bild ----------
    def hole(self, p4k, rel):
        """sorgt dafür, dass modell/<id>.json oder daten/tex/<name> vorliegt; False, wenn es das nicht gibt"""
        art, datei = ('modell', self.ziel / 'daten' / rel) if rel.startswith('modell/') else ('textur', self.ziel / rel)
        if datei.is_file():
            return True
        if not self.frei.wait(120) or not self.da() or not p4k.is_file():
            return False
        with self.sperre:
            if self.rezepte is None:
                self.rezepte = json.loads((self.ziel / 'rezepte.json').read_text('utf-8'))
            name = datei.stem if art == 'modell' else datei.name
            r = self.rezepte['modelle' if art == 'modell' else 'bilder'].get(name)
            if not r:
                return False
            schloss = self.schloesser.setdefault(r[1], threading.Lock())   # je Form oder Bild baut nur einer
        with schloss:
            if datei.is_file():
                return True
            antwort = self._auftrag(p4k, {art: name})
        if not antwort.get('ok'):
            self.log(f'Modenschau lokal: {name} nicht gebaut: {antwort.get("fehler", "")}')
        return bool(antwort.get('ok')) and datei.is_file()

    def _auftrag(self, p4k, x):
        with self.plaetze:
            if not self.da():                              # inzwischen gelöscht
                return {'ok': False, 'fehler': 'nicht eingerichtet'}
            for versuch in range(2):                       # ein abgestürzter Dienst wird einmal ersetzt
                try:
                    d = self.pool.get_nowait()
                except queue.Empty:
                    d = Dienst(*self._start(p4k))
                    self.alle.add(d)
                try:
                    antwort = d.auftrag(x)
                except (OSError, RuntimeError, ValueError) as ex:
                    d.ende()
                    self.alle.discard(d)
                    antwort = {'ok': False, 'fehler': str(ex)}
                    continue
                self.zuletzt = time.monotonic()
                self.pool.put(d)
                self._bewache()
                return antwort
        return antwort

    def _bewache(self):
        with self.sperre:
            if self.waechter and self.waechter.is_alive():
                return
            self.waechter = threading.Thread(target=self._ruhe, daemon=True, name='modenschau-ruhe')
            self.waechter.start()

    def _ruhe(self):
        while time.monotonic() - self.zuletzt < RUHE:
            time.sleep(5)
        with self.sperre:
            self.waechter = None
        self.beende()

    def beende(self):
        while True:
            try:
                d = self.pool.get_nowait()
            except queue.Empty:
                return
            d.ende()
            self.alle.discard(d)

    def leeren(self):
        self.rezepte, self.fehler = None, ''
        shutil.rmtree(self.ziel, ignore_errors=True)


class FundorteLokal:
    """Fundorte von Loot Verse: einmal je Spiel-Patch lädt sie jede Portable selbst (sc-3d-katalog/tools/fundorte.py) und
    speichert sie nur hier. Das Einrichten nach einem Patch löscht die alte Datei. Ist Loot Verse dann noch beim alten Stand,
    wird einmal am Tag nur der Anfang der Seite gelesen, bis die Spielversion passt."""

    def __init__(self, ziel, werkzeuge, darf, spielversion, log=print):
        """darf(): Quelle eingeschaltet und nicht offline; spielversion(): z. B. „5.0.0“, leer = nicht vergleichen"""
        self.ziel, self.werkzeuge, self.darf, self.spielversion, self.log = ziel, werkzeuge, darf, spielversion, log
        self.sperre, self.lauf, self.pause = threading.Lock(), None, 0
        self.datei, self.kennungen = ziel / 'fundorte.json', ziel / 'kennungen.json'

    def faellig(self):
        """None = nichts zu tun, sonst die Zusatzangaben für das Werkzeug"""
        if time.time() < self.pause or not self.kennungen.is_file() or not self.werkzeuge() or not self.darf():
            return None
        try:
            alter = time.time() - self.datei.stat().st_mtime
        except OSError:
            return []
        if alter < TAG:
            return None
        soll = self.spielversion()
        try:
            hat = json.loads(self.datei.read_text('utf-8')).get('version')
        except (OSError, ValueError):
            return []
        return ['--nur', soll] if soll and hat != soll else None

    def anstossen(self):
        with self.sperre:
            if self.lauf and self.lauf.is_alive():
                return self.lauf
            extra = self.faellig()
            if extra is None:
                return None
            self.lauf = threading.Thread(target=self._lade, args=(extra,), daemon=True, name='fundorte')
            self.lauf.start()
            return self.lauf

    def warte(self, sekunden=25):
        """vor einer Antwort: beim ersten Mal kurz auf die Daten warten, sonst sofort weiter"""
        lauf = self.anstossen()
        if lauf and not self.datei.is_file():
            lauf.join(sekunden)

    def _lade(self, extra):
        try:
            stand = self.kennungen.stat().st_mtime_ns
            p = subprocess.run([sys.executable, str(self.werkzeuge() / 'fundorte.py'), *extra], env={**os.environ, 'MODENSCHAU_AUSGABE': str(self.ziel)},
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            text = (p.stdout.decode('utf-8', 'replace').strip().splitlines() or [''])[-1]
            if p.returncode:
                raise RuntimeError(text)
            if self.kennungen.stat().st_mtime_ns != stand:  # inzwischen neu eingerichtet: gehört zum alten Spielstand
                self.datei.unlink(missing_ok=True)
            elif self.datei.is_file():
                os.utime(self.datei)                        # Zeitpunkt der letzten Prüfung
            self.log(text)
        except Exception as ex:                             # ohne Fundorte bleibt der Link zu Loot Verse
            self.pause = time.time() + PAUSE
            self.log(f'Fundorte nicht geladen: {type(ex).__name__}: {ex}'[:300])

"""6.0.17: Neue Portable Version herunterladen, prüfen und neben der alten ablegen.

Aufbau des Programmordners (Wurzel):
    Start.cmd, Beenden.cmd, Daten/          gemeinsam für alle Versionen
    App/, Runtime/                          die von Hand entpackte Grundversion
    Versionen/<Version>/App, Runtime        automatisch geladene Versionen
    Versionen/aktuell.txt                   welche Version Start.cmd startet (fehlt = Grundversion)
    Installationsanleitung.pdf              liegt auch in App/; eine geladene Version tauscht sie nach dem Start (6.8.3)

Nichts wird im laufenden Betrieb überschrieben. Umgeschaltet wird erst beim Neustart durch
update_switch.py, das bei einem Fehlstart die vorige Version wieder einträgt und startet.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from .update_check import parse

KEEP_PARTS = ('App', 'Runtime')
REQUIRED = ('App/portable.py', 'App/server.py', 'Runtime/pythonw.exe')
MAX_BYTES = 200 * 1024 * 1024
GUIDE = 'Installationsanleitung.pdf'


def layout(app_dir):
    """(Wurzel, Ordnername der laufenden Version; '' = Grundversion) aus dem App-Ordner."""
    app_dir = Path(app_dir).resolve()
    if app_dir.parent.parent.name == 'Versionen':
        return app_dir.parent.parent.parent, app_dir.parent.name
    return app_dir.parent, ''


class Installer:
    def __init__(self, app_dir, current, fetch=None, spawn=None, exit_soon=None):
        self.root, self.running_label = layout(app_dir)
        self.app_dir = Path(app_dir).resolve()
        self.current = current
        self.versions = self.root / 'Versionen'
        self.fetch = fetch or self._fetch
        self.spawn = spawn or self._spawn
        self.exit_soon = exit_soon or self._exit_soon
        self.lock = threading.Lock()
        self.job = {'state': 'idle'}

    # ---------- Zustand ----------
    def supported(self):
        return os.name == 'nt' and (self.root / 'Daten').is_dir() and (self.root / 'Start.cmd').is_file()

    def installed(self):
        if not self.versions.is_dir():
            return []
        names = [p.name for p in self.versions.iterdir() if p.is_dir() and parse(p.name) and self._complete(p)]
        return sorted(names, key=parse)

    def _complete(self, folder):
        return all((folder / rel).is_file() for rel in REQUIRED)

    def result(self):
        try:
            return json.loads((self.root / 'Daten' / 'state' / 'update-result.json').read_text('utf-8'))
        except (OSError, ValueError):
            return None

    def status(self, latest):
        job = dict(self.job)
        if job.get('state') in (None, 'idle', 'ready') and latest and latest in self.installed() and latest != self.current:
            job = {'state': 'ready', 'version': latest}
        return {'supported': self.supported(), 'job': job, 'installed': self.installed(),
                'running': self.running_label or 'Grundversion', 'lastResult': self.result()}

    # ---------- Download ----------
    def _fetch(self, url, write, progress):
        req = urllib.request.Request(url, headers={'User-Agent': f'SC-Blueprint-Portable/{self.current}'})
        with urllib.request.urlopen(req, timeout=30) as response:
            total = int(response.headers.get('Content-Length') or 0)
            done = 0
            while True:
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                done += len(chunk)
                if done > MAX_BYTES:
                    raise ValueError('Download zu groß')
                write(chunk)
                progress(done, total)

    def start_download(self, release):
        dl = (release or {}).get('download') or {}
        version = (release or {}).get('version')
        if not self.supported():
            raise ValueError('Automatisches Update gibt es nur in der Portable Version für Windows.')
        if not (parse(version) and dl.get('url') and re.fullmatch(r'[0-9a-f]{64}', dl.get('sha256') or '')):
            raise ValueError('Für diese Version gibt es keinen geprüften Download.')
        if parse(version) <= parse(self.current):
            raise ValueError('Diese Version ist nicht neuer.')
        with self.lock:
            if self.job.get('state') == 'downloading':
                return dict(self.job)
            self.job = {'state': 'downloading', 'version': version, 'done': 0, 'total': dl.get('size') or 0}
        threading.Thread(target=self._download, args=(version, dl), daemon=True).start()
        return dict(self.job)

    def _download(self, version, dl):
        self.versions.mkdir(parents=True, exist_ok=True)
        archive = self.versions / f'{version}.download.zip'
        staging = self.versions / f'{version}.tmp'
        target = self.versions / version
        try:
            digest = hashlib.sha256()
            with open(archive, 'wb') as handle:
                def write(chunk):
                    handle.write(chunk); digest.update(chunk)

                def progress(done, total):
                    self.job.update(done=done, total=total or self.job.get('total') or 0)
                self.fetch(dl['url'], write, progress)
            if digest.hexdigest() != dl['sha256']:
                raise ValueError('Prüfsumme stimmt nicht – Download verworfen.')
            self.job['state'] = 'unpacking'
            shutil.rmtree(staging, ignore_errors=True)
            extract(archive, staging)
            if not self._complete(staging):
                raise ValueError('Paket unvollständig – Download verworfen.')
            shutil.rmtree(target, ignore_errors=True)
            staging.rename(target)
            self.job = {'state': 'ready', 'version': version}
        except Exception as exc:
            shutil.rmtree(staging, ignore_errors=True)
            self.job = {'state': 'error', 'version': version, 'error': str(exc) or type(exc).__name__}
        finally:
            try:
                archive.unlink()
            except OSError:
                pass

    # ---------- Umschalten ----------
    def switch(self, version, port):
        if version not in self.installed():
            raise ValueError('Diese Version ist noch nicht heruntergeladen.')
        script = self.app_dir / 'scbp' / 'update_switch.py'
        command = [sys.executable, str(script), '--root', str(self.root), '--to', version,
                   '--from', self.running_label, '--port', str(port), '--pid', str(os.getpid())]
        self.spawn(command)
        self.exit_soon()
        return {'ok': True, 'version': version}

    def _spawn(self, command):
        flags = 0x00000008 | 0x00000200 if os.name == 'nt' else 0  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(command, cwd=str(self.root), creationflags=flags, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _exit_soon(self):
        threading.Timer(1.0, lambda: os._exit(0)).start()

    # ---------- Aufräumen ----------
    def cleanup(self):
        """Behält laufende, eingetragene und die neueste andere Version; Reste abgebrochener Downloads weg."""
        if not self.versions.is_dir():
            return []
        try:
            active = (self.versions / 'aktuell.txt').read_text('utf-8').strip()
        except OSError:
            active = ''
        keep = {self.running_label, active}
        others = [v for v in self.installed() if v not in keep]
        if others:
            keep.add(others[-1])
        removed = []
        for path in self.versions.iterdir():
            leftover = path.name.endswith(('.tmp', '.download.zip'))
            old = path.is_dir() and parse(path.name) and path.name not in keep
            if leftover or old:
                (shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True))
                removed.append(path.name)
        return removed


    # ---------- Anleitung ----------
    def refresh_guide(self):
        """6.8.3: Der Download bringt nur App/ und Runtime/ mit. Eine so geladene Version legt ihre Anleitung deshalb selbst
        in den Hauptordner, einmal je Fassung: Wer die PDF danach löscht oder beschreibt, behält seinen Stand."""
        source, target = self.app_dir / GUIDE, self.root / GUIDE
        marker = self.root / 'Daten' / 'state' / 'anleitung.txt'
        if not self.running_label or not source.is_file():
            return False
        tmp = target.with_suffix('.tmp')
        try:
            data = source.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            if marker.is_file() and marker.read_text('utf-8').strip() == digest:
                return False
            changed = not target.is_file() or target.read_bytes() != data
            if changed:
                tmp.write_bytes(data)
                os.replace(tmp, target)
            marker.write_text(digest, 'utf-8')
            return changed
        except OSError:   # z. B. gerade im PDF-Leser geöffnet: beim nächsten Start erneut
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            return False


def extract(archive, target):
    """Nur App/ und Runtime/ aus dem Paket, ohne den obersten Ordner; keine Pfade nach außen."""
    target.mkdir(parents=True)
    root = target.resolve()
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            parts = PurePosixPath(info.filename).parts
            if len(parts) < 2 or parts[1] not in KEEP_PARTS:
                continue
            rel = PurePosixPath(*parts[1:])
            if rel.is_absolute() or '..' in rel.parts:
                raise ValueError('Ungültiger Pfad im Paket')
            dest = (root / rel).resolve()
            if root not in dest.parents and dest != root:
                raise ValueError('Ungültiger Pfad im Paket')
            if info.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(dest, 'wb') as out:
                shutil.copyfileobj(src, out)

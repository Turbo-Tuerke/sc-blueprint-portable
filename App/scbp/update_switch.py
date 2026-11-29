"""6.0.17: Schaltet die Portable Version beim Neustart um und fällt bei einem Fehlstart zurück.

Wird von der laufenden (alten) Version als eigener Prozess gestartet und braucht nur die
Standardbibliothek. Ablauf: warten, bis die alte Version beendet ist; Versionen/aktuell.txt
auf die neue Version setzen; neue Version starten; bis zu 90 Sekunden auf /healthz mit der
neuen Versionsnummer warten. Klappt das nicht, neue Version beenden, alten Eintrag
zurückschreiben und die alte Version starten. Ergebnis: Daten/state/update-result.json.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

WAIT_OLD = 30
WAIT_NEW = 90


def log(root, text):
    try:
        with open(Path(root) / 'Daten' / 'update.log', 'a', encoding='utf-8') as handle:
            handle.write(f'{datetime.now().isoformat(timespec="seconds")} {text}\n')
    except OSError:
        pass


def health(port):
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/healthz', timeout=2) as response:
            return json.load(response)
    except Exception:
        return None


def wait(test, seconds, step=0.5, clock=time.monotonic, sleep=time.sleep):
    end = clock() + seconds
    while clock() < end:
        if test():
            return True
        sleep(step)
    return test()


def folder(root, label):
    return Path(root) / 'Versionen' / label if label else Path(root)


def set_active(root, label):
    marker = Path(root) / 'Versionen' / 'aktuell.txt'
    if label:
        marker.parent.mkdir(parents=True, exist_ok=True)
        tmp = marker.with_suffix('.tmp')
        tmp.write_text(label, encoding='utf-8')
        os.replace(tmp, marker)
    else:
        try:
            marker.unlink()
        except FileNotFoundError:
            pass


def launch(root, label):
    base = folder(root, label)
    flags = 0x00000008 | 0x00000200 if os.name == 'nt' else 0
    return subprocess.Popen([str(base / 'Runtime' / 'pythonw.exe'), str(base / 'App' / 'portable.py')],
                            cwd=str(base / 'App'), creationflags=flags, close_fds=True,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def write_result(root, value):
    path = Path(root) / 'Daten' / 'state' / 'update-result.json'
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
    except OSError:
        pass


def run(root, new, old, port, launcher=launch, healthcheck=health, waiter=wait):
    stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
    log(root, f'Umschalten {old or "Grundversion"} -> {new}')
    if not waiter(lambda: healthcheck(port) is None, WAIT_OLD):
        log(root, 'Alte Version läuft noch – Abbruch ohne Änderung')
        write_result(root, {'ok': False, 'from': old, 'to': new, 'at': stamp, 'reason': 'Alte Version ließ sich nicht beenden.'})
        return False
    set_active(root, new)
    try:
        proc = launcher(root, new)
    except OSError as exc:
        proc, started = None, False
        log(root, f'Start fehlgeschlagen: {exc}')
    else:
        up = lambda: (healthcheck(port) or {}).get('version') == new
        crashed = lambda: getattr(proc, 'poll', lambda: None)() is not None  # beendet = Fehlstart, nicht 90 s warten
        waiter(lambda: up() or crashed(), WAIT_NEW)
        started = up()
    if started:
        log(root, f'{new} läuft')
        write_result(root, {'ok': True, 'from': old, 'to': new, 'at': stamp})
        return True
    log(root, f'{new} startet nicht – zurück zu {old or "Grundversion"}')
    if proc is not None:
        try:
            proc.kill()
        except OSError:
            pass
    waiter(lambda: healthcheck(port) is None, WAIT_OLD)
    set_active(root, old)
    try:
        launcher(root, old)
    except OSError as exc:
        log(root, f'Rückfall-Start fehlgeschlagen: {exc}')
    write_result(root, {'ok': False, 'from': old, 'to': new, 'at': stamp,
                        'reason': 'Neue Version startete nicht. Die vorige Version läuft wieder.'})
    return False


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', required=True)
    parser.add_argument('--to', required=True)
    parser.add_argument('--from', dest='old', default='')
    parser.add_argument('--port', type=int, default=8188)
    parser.add_argument('--pid', default='')
    args = parser.parse_args(argv)
    return 0 if run(args.root, args.to, args.old, args.port) else 1


if __name__ == '__main__':
    sys.exit(main())

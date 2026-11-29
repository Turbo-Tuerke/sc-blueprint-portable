"""6.0.16: Prüft in der Portable Version, ob auf GitHub ein neueres Release liegt.

Nur Einzelbetrieb, nie im Offline-Modus. Höchstens alle 6 Stunden eine Anfrage an die öffentliche
GitHub-API (ohne Anmeldung, ohne persönliche Angaben); das Ergebnis liegt in state/update-check.json.
Fehler (kein Internet, Ratenlimit) zeigen keinen Hinweis und werden beim nächsten Abstand erneut versucht.
"""
import json
import re
import threading
import time
import urllib.request
from datetime import datetime, timezone

REPO = 'Turbo-Tuerke/sc-blueprint-portable'
API = f'https://api.github.com/repos/{REPO}/releases/latest'
RELEASES = f'https://github.com/{REPO}/releases/latest'
INTERVAL = 6 * 3600
RETRY = 30 * 60
ASSET = re.compile(r'SC-Blueprint-Portable-\d+\.\d+\.\d+-Windows-x64\.zip')


def parse(version):
    """'v6.0.16' -> (6, 0, 16); unlesbare Angaben -> None."""
    match = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', str(version or '').strip())
    return tuple(int(x) for x in match.groups()) if match else None


def release_info(data):
    """Kurzform einer GitHub-Release-Antwort; 6.0.17: mit Windows-ZIP und deren SHA-256."""
    version = str(data.get('tag_name') or '').lstrip('v')
    asset = next((a for a in data.get('assets') or [] if ASSET.fullmatch(str(a.get('name') or ''))), None)
    sha = ''
    if asset and str(asset.get('digest') or '').startswith('sha256:'):
        sha = asset['digest'].split(':', 1)[1].lower()
    if not sha:  # Rückfall: Prüfsumme aus den Release-Notizen
        found = re.findall(r'(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])', str(data.get('body') or ''))
        sha = found[-1] if len(found) == 1 or (found and asset) else ''
    out = {'version': version, 'url': data.get('html_url') or RELEASES, 'publishedAt': data.get('published_at'),
           'name': data.get('name') or ''}
    if asset and re.fullmatch(r'[0-9a-f]{64}', sha) and str(asset.get('browser_download_url') or '').startswith('https://github.com/'):
        out['download'] = {'url': asset['browser_download_url'], 'name': asset['name'], 'size': int(asset.get('size') or 0), 'sha256': sha}
    return out


def newer(latest, current):
    a, b = parse(latest), parse(current)
    return bool(a and b and a > b)


class UpdateCheck:
    def __init__(self, path, current, enabled, fetch=None, clock=time.time):
        self.path, self.current, self.enabled = path, current, enabled
        self.fetch, self.clock = fetch or self._fetch, clock
        self.lock = threading.Lock()
        self.running = False

    def _fetch(self):
        req = urllib.request.Request(API, headers={'Accept': 'application/vnd.github+json',
                                                    'User-Agent': f'SC-Blueprint-Portable/{self.current}'})
        with urllib.request.urlopen(req, timeout=8) as response:
            data = json.load(response)
        return release_info(data)

    def _read(self):
        try:
            return json.loads(self.path.read_text('utf-8'))
        except (OSError, ValueError):
            return {}

    def _due(self, saved):
        wait = RETRY if saved.get('error') else INTERVAL
        return self.clock() - float(saved.get('checkedTs') or 0) >= wait

    def refresh(self):
        """Eine Prüfung (blockierend). Gibt den gespeicherten Stand zurück."""
        try:
            latest = self.fetch(); error = None
        except Exception as exc:  # Netzfehler, Ratenlimit, unlesbare Antwort
            latest, error = None, type(exc).__name__
        saved = self._read()
        result = {'checkedTs': self.clock(), 'checkedAt': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                  'error': error, 'latest': latest if latest and parse(latest.get('version')) else saved.get('latest')}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(result, ensure_ascii=False), 'utf-8')
        except OSError:
            pass
        return result

    def status(self, background=True):
        if not self.enabled():
            return {'enabled': False, 'current': self.current}
        saved = self._read()
        if self._due(saved):
            if background:
                with self.lock:
                    start = not self.running
                    self.running = True
                if start:
                    threading.Thread(target=self._run, daemon=True).start()
            else:
                saved = self.refresh()
        latest = saved.get('latest') or {}
        return {'enabled': True, 'current': self.current, 'latest': latest.get('version'),
                'newer': newer(latest.get('version'), self.current), 'url': latest.get('url') or RELEASES,
                'publishedAt': latest.get('publishedAt'), 'checkedAt': saved.get('checkedAt'),
                'download': latest.get('download')}

    def _run(self):
        try:
            self.refresh()
        finally:
            with self.lock:
                self.running = False

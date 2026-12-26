"""Texturen aus Star Citizens Data.p4k holen und als Bild öffnen.

Die Texturen liegen zerteilt im Archiv: name.dds (Kopf + kleinste Stufen) und name.dds.1 … name.dds.N (je eine größere
Auflösungsstufe, die größte Datei ist die volle Auflösung). Ein angehängtes „a“ (name.dds.Na) ist ein zweites Bild
(z. B. Glanz zur Normalenkarte). Hier wird aus Kopf + gewünschter Stufe eine normale DDS-Datei gebaut und mit Pillow gelesen.

  from sc_textur import Archiv
  a = Archiv(["objects/characters/human/male_v7/armor/qrt/"])      # nur diese Pfadanfänge merken (Index ist groß)
  bild = a.bild("objects/.../x_ddn.tif", max_kante=2048)           # -> PIL.Image oder None
"""
import io
import pathlib
import sqlite3
import struct
import sys
import threading

from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import p4k  # noqa: E402


def norm(pfad):
    p = pfad.replace("\\", "/").lower()
    return p[5:] if p.startswith("data/") else p


DB = p4k.INDEX.with_name("index.sqlite")


def baue_db():
    """Verzeichnis des Archivs als kleine Datenbank (einmalig, ~1 Min): so braucht nicht jeder Prozess die ganze Liste im Speicher."""
    tmp = DB.with_suffix(".neu")
    if tmp.exists():
        tmp.unlink()
    c = sqlite3.connect(tmp)
    c.execute("CREATE TABLE e(name TEXT PRIMARY KEY, method INT, csize INT, lho INT, usize INT) WITHOUT ROWID")
    c.executemany("INSERT OR REPLACE INTO e VALUES(?,?,?,?,?)", ((norm(n), m, cs, lho, us) for n, m, cs, us, lho, _cr in p4k.load_index()))
    c.commit()
    c.close()
    if DB.exists():
        DB.unlink()
    tmp.rename(DB)


class Archiv:
    def __init__(self, anfaenge=None, filter_fn=None):
        """Ohne Angaben: ganzes Archiv über die Datenbank index.sqlite (wird bei Bedarf gebaut).
        anfaenge: nur diese Pfadanfänge im Speicher merken (klein, mit /). filter_fn(name) alternativ."""
        self.eintraege, self.db, self.sperre = None, None, threading.Lock()
        anf = tuple(a.lower() for a in (anfaenge or []))
        if anf or filter_fn:
            self.eintraege = {}
            for name, method, csize, usize, lho, crypt in p4k.load_index():
                n = norm(name)
                if (anf and n.startswith(anf)) or (filter_fn and filter_fn(n)):
                    self.eintraege[n] = (method, csize, lho, usize)
        else:
            if not DB.exists() or DB.stat().st_mtime < p4k.INDEX.stat().st_mtime:
                baue_db()
            self.db = sqlite3.connect(DB, check_same_thread=False)
        self.f = open(p4k.P4K, "rb")

    def eintrag(self, n):
        if self.eintraege is not None:
            return self.eintraege.get(n)
        with self.sperre:
            return self.db.execute("SELECT method, csize, lho, usize FROM e WHERE name=?", (n,)).fetchone()

    def hat(self, pfad):
        return self.eintrag(norm(pfad)) is not None

    def lies(self, pfad):
        e = self.eintrag(norm(pfad))
        if not e:
            return None
        with self.sperre:
            return p4k.read_entry(self.f, e[0], e[1], e[2])

    def stufen(self, basis, anhang=""):
        """Teil-Dateien basis.N<anhang>, sortiert nach Größe (größte zuerst) -> [(name, groesse)]"""
        out = []
        for i in range(1, 16):
            n = f"{basis}.{i}{anhang}"
            e = self.eintrag(n)
            if e:
                out.append((n, e[3]))
        return sorted(out, key=lambda x: -x[1])

    def bild(self, pfad, max_kante=2048, alpha_datei=False):
        """Textur als PIL-Bild. pfad darf auf .tif/.png enden (so steht es in den Materialdateien) – gesucht wird .dds.
        alpha_datei=True liest das angehängte Zweitbild (…dds.Na), z. B. den Glanz einer _ddna-Karte."""
        b = norm(pfad)
        for ext in (".tif", ".png", ".tga", ".jpg"):
            if b.endswith(ext):
                b = b[:-len(ext)] + ".dds"
        if not b.endswith(".dds"):
            b += ".dds"
        kopfdatei = b + (".a" if alpha_datei and not self.hat(b + "a") else "a" if alpha_datei else "")   # Kopf des Zweitbilds: …dds.a
        kopf = self.lies(kopfdatei)
        if kopf is not None and alpha_datei and kopf[:4] == b"\x7c\0\0\0":   # Zweitbilder stehen oft ohne die Kennung „DDS “ da
            kopf = b"DDS " + kopf
        if kopf is None or kopf[:4] != b"DDS ":
            return None
        h, w = struct.unpack_from("<II", kopf, 12)
        mips = max(1, struct.unpack_from("<I", kopf, 28)[0])
        dx10 = kopf[84:88] == b"DX10"
        hl = 148 if dx10 else 128
        st = self.stufen(b, "a" if alpha_datei else "")
        # Stufe wählen: Stufe i hat Kante w>>i. st[0] ist Stufe 0 (volle Auflösung), st[1] Stufe 1 …
        stufe = 0
        while max(w, h) >> stufe > max_kante and stufe < len(st) - 1:
            stufe += 1
        if st:
            daten = self.lies(st[stufe][0])
            bw, bh = max(1, w >> stufe), max(1, h >> stufe)
        else:                                   # kleine Textur: alles steht in der Kopfdatei
            daten, bw, bh = kopf[hl:], w, h
        neu = bytearray(kopf[:hl])
        struct.pack_into("<II", neu, 12, bh, bw)
        struct.pack_into("<I", neu, 20, len(daten))          # Größe der obersten Stufe
        struct.pack_into("<I", neu, 28, 1)                   # nur eine Stufe
        flags = struct.unpack_from("<I", neu, 8)[0] & ~0x20000
        struct.pack_into("<I", neu, 8, flags)
        caps = struct.unpack_from("<I", neu, 108)[0] & ~0x400008
        struct.pack_into("<I", neu, 108, caps | 0x1000)
        try:
            im = Image.open(io.BytesIO(bytes(neu) + daten))
            im.load()
            return im
        except Exception as ex:  # unbekanntes Format
            fmt = struct.unpack_from("<I", kopf, 128)[0] if dx10 else kopf[84:88]
            print(f"  nicht lesbar: {b} ({w}x{h}, Format {fmt}, {mips} Stufen): {ex}")
            return None

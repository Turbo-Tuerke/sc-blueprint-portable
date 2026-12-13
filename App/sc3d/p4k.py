"""Minimaler Leser für Star Citizens Data.p4k (ZIP64, Zstandard). Braucht Python ≥ 3.14 (compression.zstd).

  python p4k.py index                      -> Index aller Dateien nach arbeit/index.tsv (einmalig, ~1 Min)
  python p4k.py suche <regex> [...]        -> Pfade aus dem Index, die passen
  python p4k.py hole <ziel> <regex> [...]  -> passende Dateien nach <ziel> entpacken (Ordnerstruktur bleibt)

Nur lesen, die p4k wird nie verändert.
"""
import os
import pathlib
import re
import struct
import sys
import zlib
from compression import zstd

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import einstellungen  # noqa: E402

P4K = str(einstellungen.P4K)                 # Pfad zur Data.p4k – siehe einstellungen.py
INDEX = einstellungen.ARBEIT / "index.tsv"


def read_cd():
    with open(P4K, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(size - 65536 - 22)
        tail = f.read()
        j = tail.rfind(b"PK\x06\x07")
        off64 = struct.unpack("<IIQI", tail[j:j + 20])[2]
        f.seek(off64)
        (_, _, _, _, _, _, _, ntot, cdsize, cdoff) = struct.unpack("<IQHHIIQQQQ", f.read(56))
        f.seek(cdoff)
        cd = f.read(cdsize)
    pos = 0
    for _ in range(ntot):
        (sig, _vm, _vn, flags, method, _t, _d, _crc, csize, usize, nlen, xlen, clen,
         _dn, _ia, _ea, lho) = struct.unpack_from("<IHHHHHHIIIHHHHHII", cd, pos)
        if sig != 0x02014B50:
            raise ValueError(f"kaputter Eintrag bei {pos}")
        name = cd[pos + 46:pos + 46 + nlen].decode("utf-8", "replace")
        extra = cd[pos + 46 + nlen:pos + 46 + nlen + xlen]
        # ZIP64-Zusatzfeld
        e = 0
        crypt = 0
        while e + 4 <= len(extra):
            hid, hlen = struct.unpack_from("<HH", extra, e)
            body = extra[e + 4:e + 4 + hlen]
            if hid == 0x0001:
                k = 0
                if usize == 0xFFFFFFFF:
                    usize = struct.unpack_from("<Q", body, k)[0]; k += 8
                if csize == 0xFFFFFFFF:
                    csize = struct.unpack_from("<Q", body, k)[0]; k += 8
                if lho == 0xFFFFFFFF:
                    lho = struct.unpack_from("<Q", body, k)[0]; k += 8
            elif hid == 0x5000 and len(body) > 4:
                crypt = body[4] if len(body) > 4 else 0  # CIG-Feld; >0 = verschlüsselt (laut unp4k)
            e += 4 + hlen
        yield name, method, csize, usize, lho, crypt
        pos += 46 + nlen + xlen + clen


def build_index():
    n = 0
    with open(INDEX, "w", encoding="utf-8") as out:
        for name, method, csize, usize, lho, crypt in read_cd():
            out.write(f"{name}\t{method}\t{csize}\t{usize}\t{lho}\t{crypt}\n")
            n += 1
    print(f"{n} Einträge -> {INDEX}")


def load_index():
    with open(INDEX, encoding="utf-8") as f:
        for line in f:
            name, method, csize, usize, lho, crypt = line.rstrip("\n").split("\t")
            yield name, int(method), int(csize), int(usize), int(lho), int(crypt)


def read_entry(f, method, csize, lho):
    f.seek(lho)
    hdr = f.read(30)
    nlen, xlen = struct.unpack_from("<HH", hdr, 26)
    f.seek(lho + 30 + nlen + xlen)
    data = f.read(csize)
    if method == 0:
        return data
    if method == 8:
        return zlib.decompress(data, -15)
    if method == 100:
        return zstd.decompress(data)
    raise ValueError(f"Kompression {method} unbekannt")


def main():
    if len(sys.argv) < 2:
        print(__doc__); return
    cmd = sys.argv[1]
    if cmd == "index":
        build_index()
    elif cmd == "suche":
        pats = [re.compile(p, re.I) for p in sys.argv[2:]]
        for name, method, csize, usize, *_ in load_index():
            if all(p.search(name) for p in pats):
                print(f"{usize:>12}  {name}")
    elif cmd == "hole":
        ziel = pathlib.Path(sys.argv[2])
        pats = [re.compile(p, re.I) for p in sys.argv[3:]]
        ok = fail = 0
        with open(P4K, "rb") as f:
            for name, method, csize, usize, lho, crypt in load_index():
                if not all(p.search(name) for p in pats) or name.endswith("/"):
                    continue
                dst = ziel / name.replace("\\", "/")
                try:
                    data = read_entry(f, method, csize, lho)
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(data)
                    ok += 1
                except Exception as ex:  # z. B. verschlüsselte Einträge
                    fail += 1
                    print(f"FEHLER {name}: {ex}", file=sys.stderr)
        print(f"{ok} Dateien entpackt, {fail} Fehler -> {ziel}")


if __name__ == "__main__":
    main()

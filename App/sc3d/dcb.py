"""Leser für Star Citizens DataCore (Game2.dcb, Version 6/8).

  python dcb.py records <regex>            -> Datensätze (Name / Datei) die passen
  python dcb.py dump <regex> [tiefe]       -> passende Datensätze als JSON (Referenzen bis <tiefe> aufgelöst)
  python dcb.py structs <regex>            -> Struct-Definitionen mit Feldern

Nur lesen. Format nach den öffentlich dokumentierten DataCore-Strukturen (unforge / StarBreaker).
"""
import json
import mmap
import re
import struct
import sys
import uuid

import pathlib  # noqa: E402

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import einstellungen  # noqa: E402

DCB = str(einstellungen.ARBEIT / "Game2.dcb")   # Kopie aus der Data.p4k, legt sc3d.py an

# Datentypen
BOOL, I8, I16, I32, I64, U8, U16, U32, U64 = 0x1, 0x2, 0x3, 0x4, 0x5, 0x6, 0x7, 0x8, 0x9
STR, F32, F64, LOC, GUID, ENUM, CLASS = 0xA, 0xB, 0xC, 0xD, 0xE, 0xF, 0x10
STRONG, WEAK, REF = 0x110, 0x210, 0x310
SIZE = {BOOL: 1, I8: 1, I16: 2, I32: 4, I64: 8, U8: 1, U16: 2, U32: 4, U64: 8, STR: 4, F32: 4, F64: 8,
        LOC: 4, GUID: 16, ENUM: 4, STRONG: 8, WEAK: 8, REF: 20}
FMT = {BOOL: "?", I8: "b", I16: "h", I32: "i", I64: "q", U8: "B", U16: "H", U32: "I", U64: "Q", F32: "f", F64: "d"}


def guid_str(b):
    # DataCore speichert GUIDs in vertauschter Reihenfolge (zwei 8-Byte-Hälften, little endian)
    return str(uuid.UUID(bytes_le=b[0:4] + b[4:6] + b[6:8] + b[8:16])) if any(b) else None


class DataCore:
    def __init__(self, path=DCB):
        f = open(path, "rb")
        self.m = mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        pos = 0

        def rd(fmt):
            nonlocal pos
            v = struct.unpack_from("<" + fmt, mm, pos)
            pos += struct.calcsize("<" + fmt)
            return v

        _, self.version = rd("ii")
        if self.version >= 6:
            rd("HHHH")
        (n_struct, n_prop, n_enum, n_map, n_rec, n_bool, n_i8, n_i16, n_i32, n_i64, n_u8, n_u16, n_u32, n_u64,
         n_f32, n_f64, n_guid, n_str, n_loc, n_enumv, n_strong, n_weak, n_ref, n_enumopt, text_len) = rd("25I")
        text2_len = rd("I")[0] if self.version >= 6 else 0

        self.structs = [rd("IIHHI") for _ in range(n_struct)]          # name, parent, nattr, firstattr, nodetype
        self.props = [rd("IHHHH") for _ in range(n_prop)]               # name, structidx, dtype, conv, pad
        self.enums = [rd("IHH") for _ in range(n_enum)]                 # name, count, first
        self.maps = [rd("II") for _ in range(n_map)]                    # count, structidx
        self.records = [rd("IIII16sHH") for _ in range(n_rec)]          # name, file, tag, struct, guid, instance, other (v8: 36 Byte)

        def arr(n, size):
            nonlocal pos
            start = pos
            pos += n * size
            return start

        self.v = {}
        self.v[I8] = arr(n_i8, 1); self.v[I16] = arr(n_i16, 2); self.v[I32] = arr(n_i32, 4); self.v[I64] = arr(n_i64, 8)
        self.v[U8] = arr(n_u8, 1); self.v[U16] = arr(n_u16, 2); self.v[U32] = arr(n_u32, 4); self.v[U64] = arr(n_u64, 8)
        self.v[BOOL] = arr(n_bool, 1); self.v[F32] = arr(n_f32, 4); self.v[F64] = arr(n_f64, 8); self.v[GUID] = arr(n_guid, 16)
        self.v[STR] = arr(n_str, 4); self.v[LOC] = arr(n_loc, 4); self.v[ENUM] = arr(n_enumv, 4)
        self.v[STRONG] = arr(n_strong, 8); self.v[WEAK] = arr(n_weak, 8); self.v[REF] = arr(n_ref, 20)
        self.enumopt = arr(n_enumopt, 4)
        self.text = pos; pos += text_len
        self.text2 = pos; pos += text2_len
        self.data = pos

        # Struct-Felder (mit Vererbung) und Größen
        self._fields = {}
        self._size = {}
        # Instanz-Start je Struct
        self.inst_start = {}
        p = self.data
        for count, si in self.maps:
            self.inst_start[si] = p
            p += count * self.size(si)
        self.end_ok = (p == len(mm))
        self.guid_to_rec = {}
        for i, r in enumerate(self.records):
            self.guid_to_rec[r[4]] = i

    # -------- Texte --------
    def t1(self, off):
        e = self.m.find(b"\0", self.text + off)
        return self.m[self.text + off:e].decode("utf-8", "replace")

    def t2(self, off):
        base = self.text2 if self.version >= 6 else self.text
        e = self.m.find(b"\0", base + off)
        return self.m[base + off:e].decode("utf-8", "replace")

    def sname(self, si):
        return self.t2(self.structs[si][0])

    def pname(self, pi):
        return self.t2(self.props[pi][0])

    def fields(self, si):
        if si in self._fields:
            return self._fields[si]
        name, parent, nattr, first, _ = self.structs[si]
        fl = (self.fields(parent) if parent != 0xFFFFFFFF else []) + list(range(first, first + nattr))
        self._fields[si] = fl
        return fl

    def size(self, si):
        if si in self._size:
            return self._size[si]
        s = 0
        for pi in self.fields(si):
            _, psi, dt, conv, _ = self.props[pi]
            if conv != 0:
                s += 8
            elif dt == CLASS:
                s += self.size(psi)
            else:
                s += SIZE[dt]
        self._size[si] = s
        return s

    # -------- Werte lesen --------
    def read_value(self, dt, psi, pos, depth, seen):
        m = self.m
        if dt in FMT:
            return struct.unpack_from("<" + FMT[dt], m, pos)[0]
        if dt in (STR, ENUM):
            return self.t1(struct.unpack_from("<I", m, pos)[0])
        if dt == LOC:
            return self.t1(struct.unpack_from("<I", m, pos)[0])
        if dt == GUID:
            return guid_str(m[pos:pos + 16])
        if dt == CLASS:
            return self.read_inst(psi, pos, depth, seen)
        if dt in (STRONG, WEAK):
            si, ii = struct.unpack_from("<II", m, pos)
            if si == 0xFFFFFFFF:
                return None
            if dt == WEAK or depth <= 0:
                return {"_ptr": f"{self.sname(si)}[{ii}]"}
            o = self.read_inst(si, self.inst_start[si] + ii * self.size(si), depth - 1, seen)
            o["_id"] = f"{self.sname(si)}[{ii}]"
            return o
        if dt == REF:
            g = m[pos + 4:pos + 20]
            if not any(g):
                return None
            ri = self.guid_to_rec.get(bytes(g))
            if ri is None:
                return {"_ref": guid_str(g)}
            rname = self.rec_name(ri)
            if depth <= 0 or ri in seen:
                return {"_ref": rname}
            return {"_ref": rname, **self.read_record(ri, depth - 1, seen | {ri})}
        raise ValueError(hex(dt))

    def read_inst(self, si, pos, depth, seen):
        out = {"_type": self.sname(si)}
        for pi in self.fields(si):
            _, psi, dt, conv, _ = self.props[pi]
            name = self.pname(pi)
            if conv == 0:
                sz = self.size(psi) if dt == CLASS else SIZE[dt]
                out[name] = self.read_value(dt, psi, pos, depth, seen)
                pos += sz
            else:
                cnt, first = struct.unpack_from("<II", self.m, pos)
                pos += 8
                items = []
                for k in range(first, first + cnt):
                    if dt == CLASS:
                        items.append(self.read_inst(psi, self.inst_start[psi] + k * self.size(psi), depth, seen))
                    else:
                        items.append(self.read_value(dt, psi, self.v[dt] + k * SIZE[dt], depth, seen))
                out[name] = items
        return out

    def rec_name(self, ri):
        return self.t2(self.records[ri][0])

    def rec_file(self, ri):
        return self.t1(self.records[ri][1])

    def read_record(self, ri, depth=1, seen=frozenset()):
        name, fn, _tag, si, g, inst, other = self.records[ri]
        return self.read_inst(si, self.inst_start[si] + inst * self.size(si), depth, seen | {ri})


def main():
    dc = DataCore()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "info"
    if cmd == "info":
        print("Version", dc.version, "Structs", len(dc.structs), "Records", len(dc.records), "Datenende passt:", dc.end_ok)
    elif cmd == "records":
        pat = re.compile(sys.argv[2], re.I)
        for i in range(len(dc.records)):
            n, f = dc.rec_name(i), dc.rec_file(i)
            if pat.search(n) or pat.search(f):
                print(f"{n}\t{f}\t{dc.sname(dc.records[i][3])}")
    elif cmd == "dump":
        pat = re.compile(sys.argv[2], re.I)
        depth = int(sys.argv[3]) if len(sys.argv) > 3 else 1
        res = {}
        for i in range(len(dc.records)):
            n, f = dc.rec_name(i), dc.rec_file(i)
            if pat.search(n) or pat.search(f):
                res[n] = dc.read_record(i, depth)
        json.dump(res, sys.stdout, ensure_ascii=False, indent=1, default=str)
    elif cmd == "structs":
        pat = re.compile(sys.argv[2], re.I)
        for si in range(len(dc.structs)):
            if pat.search(dc.sname(si)):
                print(dc.sname(si), "->", [f"{dc.pname(p)}:{hex(dc.props[p][2])}{'[]' if dc.props[p][3] else ''}" for p in dc.fields(si)])


if __name__ == "__main__":
    main()

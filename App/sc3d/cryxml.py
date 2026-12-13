"""Leser für CryXmlB (binäres XML von Star Citizen: .mtl, .cdf, .chrparams …).

  python cryxml.py <datei>        -> als lesbares XML ausgeben

Aufbau: Kennung "CryXmlB\\0", dann Kopf mit Lage und Anzahl von Knoten-, Attribut- und Kindertabelle sowie dem Textblock.
Knoten (28 Byte): Name, Inhalt (Versatz in den Textblock), Attributzahl u16, Kinderzahl u16, Elternknoten, erstes Attribut, erstes Kind.
Normales Text-XML wird ebenfalls angenommen.
"""
import struct
import sys
import xml.etree.ElementTree as ET


class Knoten:
    __slots__ = ("name", "text", "attr", "kinder")

    def __init__(self, name, text=""):
        self.name, self.text, self.attr, self.kinder = name, text, {}, []

    def finde(self, name):
        """alle Nachfahren mit diesem Namen"""
        for k in self.kinder:
            if k.name == name:
                yield k
            yield from k.finde(name)

    def get(self, key, default=""):
        return self.attr.get(key, default)

    def xml(self, tiefe=0):
        a = "".join(f' {k}="{v}"' for k, v in self.attr.items())
        ein = "  " * tiefe
        if not self.kinder and not self.text:
            return f"{ein}<{self.name}{a}/>\n"
        s = f"{ein}<{self.name}{a}>{self.text}\n"
        for k in self.kinder:
            s += k.xml(tiefe + 1)
        return s + f"{ein}</{self.name}>\n"


def _aus_et(e):
    k = Knoten(e.tag, (e.text or "").strip())
    k.attr = dict(e.attrib)
    k.kinder = [_aus_et(c) for c in e]
    return k


def lies(data):
    if not data.startswith(b"CryXmlB"):
        return _aus_et(ET.fromstring(data.decode("utf-8", "replace").lstrip("﻿")))
    (_, n_off, n_cnt, a_off, a_cnt, c_off, c_cnt, s_off, s_len) = struct.unpack_from("<9I", data, 8)
    text = data[s_off:s_off + s_len]

    def s(o):
        e = text.find(b"\0", o)
        return text[o:e].decode("utf-8", "replace")

    attrs = [struct.unpack_from("<2I", data, a_off + 8 * i) for i in range(a_cnt)]
    kinder = struct.unpack_from(f"<{c_cnt}I", data, c_off) if c_cnt else ()
    roh = [struct.unpack_from("<2I2H3I", data, n_off + 28 * i) for i in range(n_cnt)]
    knoten = [Knoten(s(r[0]), s(r[1])) for r in roh]
    for k, (_, _, an, kn, _eltern, a0, k0, *_r) in zip(knoten, roh):
        for a in attrs[a0:a0 + an]:
            k.attr[s(a[0])] = s(a[1])
        k.kinder = [knoten[i] for i in kinder[k0:k0 + kn]]
    return knoten[0]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(lies(open(sys.argv[1], "rb").read()).xml())

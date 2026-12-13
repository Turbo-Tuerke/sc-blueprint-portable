"""Zugriff auf die Spieldatenbank (Game2.dcb) und die Namenstexte (global.ini) für den Katalog."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import dcb  # noqa: E402
import einstellungen  # noqa: E402

EN_INI = einstellungen.ARBEIT / "global_en.ini"     # englische Texte, Kopie aus der Data.p4k (legt sc3d.py an)
SPRACHE_INI = einstellungen.SPRACHE_INI             # Sprachpaket im Spielordner (z. B. deutsch), darf fehlen


class Flach(dcb.DataCore):
    """Liest Datensätze, folgt aber Verweisen auf große fremde Bäume nicht (die bleiben als Name stehen) – sonst wird jeder Gegenstand riesig."""
    STOP = ("BuildingBlocks_", "SCItemManufacturer.", "EntityClassDefinition.", "Tag.", "AudioTrigger", "GlobalResource")

    def read_value(self, dt, psi, pos, depth, seen):
        if dt == dcb.REF:
            g = self.m[pos + 4:pos + 20]
            if any(g):
                ri = self.guid_to_rec.get(bytes(g))
                if ri is not None and self.rec_name(ri).startswith(self.STOP):
                    return {"_ref": self.rec_name(ri)}
        return super().read_value(dt, psi, pos, depth, seen)


def loc_table():
    """Textschlüssel (klein, ohne @) -> Text. Das Sprachpaket überschreibt die englischen Texte."""
    t = {}
    for ini in (EN_INI, SPRACHE_INI):
        if ini and ini.exists():
            for line in ini.read_text(encoding="utf-8-sig", errors="replace").splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    t[k.split(",", 1)[0].strip().lower()] = v.strip()
    return t

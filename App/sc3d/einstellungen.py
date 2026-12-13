"""Pfade und Einstellungen – die einzige Stelle, an der etwas rechnerabhängig ist.

Reihenfolge je Wert: Umgebungsvariable -> einstellungen.json im Hauptordner -> Vorgabe.

  p4k           SC_P4K          Pfad zur Data.p4k des Spiels (wird nur gelesen)
  arbeit        SC3D_ARBEIT     Arbeitsordner: Verzeichnis des Archivs, Kopie der Spieldatenbank (ca. 700 MB)   Vorgabe: ./arbeit
  ausgabe       SC3D_AUSGABE    Ausgabe: katalog.json und daten/ (Modelle, Geometrie, Texturen, ca. 7 GB)        Vorgabe: ./web
  sprache_ini   SC3D_SPRACHE    global.ini eines Sprachpakets; überschreibt die englischen Namen. "" = englisch.
                                Vorgabe: <Spielordner>/data/Localization/german_(germany)/global.ini, falls vorhanden
  textur_kante  SC3D_KANTE      größte Kante der ausgegebenen Texturen in Pixeln                                Vorgabe: 1024
"""
import json
import os
import pathlib

GRUND = pathlib.Path(__file__).resolve().parent.parent
_datei = GRUND / "einstellungen.json"
_cfg = json.loads(_datei.read_text(encoding="utf-8-sig")) if _datei.exists() else {}


def _wert(name, env, vorgabe):
    v = os.environ.get(env)
    if v is None:
        v = _cfg.get(name)
    return vorgabe if v is None else v


P4K = pathlib.Path(_wert("p4k", "SC_P4K", r"C:\Program Files\Roberts Space Industries\StarCitizen\LIVE\Data.p4k"))
ARBEIT = pathlib.Path(_wert("arbeit", "SC3D_ARBEIT", GRUND / "arbeit"))
AUSGABE = pathlib.Path(_wert("ausgabe", "SC3D_AUSGABE", GRUND / "web"))
_spr = _wert("sprache_ini", "SC3D_SPRACHE", P4K.parent / "data" / "Localization" / "german_(germany)" / "global.ini")
SPRACHE_INI = pathlib.Path(_spr) if str(_spr) else None
KANTE = int(_wert("textur_kante", "SC3D_KANTE", 1024))

ARBEIT.mkdir(parents=True, exist_ok=True)
AUSGABE.mkdir(parents=True, exist_ok=True)


def pruefe():
    """klare Meldung statt eines Stapelabzugs, wenn das Spielarchiv nicht gefunden wird"""
    if not P4K.exists():
        raise SystemExit(f"Data.p4k nicht gefunden: {P4K}\nPfad in einstellungen.json eintragen (Vorlage: einstellungen.beispiel.json) oder SC_P4K setzen.")

"""Katalog aller Gegenstände mit 3D-Modell aus Game2.dcb – Grundlage für den 3D-Betrachter (web/).

  python katalog3d.py        -> web/katalog.json  (Rüstung, Waffen, Anbauteile, Werkzeug, Munition, Schiffsmodule, Fahrzeuge)

Je Eintrag: Klassenname, deutscher Name, Art, Größe, Hersteller, Pfad von Geometrie und Material, Farbpalette (Einträge A/B/C).
Die Ausgabe eines Modells (Geometrie + Texturen) macht tools/modell3d.py erst beim Ziehen oder Ansehen.

Geometrie steht in SGeometryResourceParams. Bei Kleidung und Rüstung ist die Haupt-Geometrie nur die Lagerkiste;
das getragene Teil steht unter SubGeometry mit der Marke „Male“ (genommen) bzw. „Female“.
Farbvarianten von Waffen nennen in SCItemWeaponComponentParams.geometryTags eine Marke (z. B. „Tint03“); die SubGeometry mit
dieser Marke bringt Material und Palette der Variante mit, manchmal auch eine eigene Form.
"""
import collections
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")
import einstellungen  # noqa: E402
import spieldaten as sk  # noqa: E402

OUT = einstellungen.AUSGABE / "katalog.json"
RUEST = {"Char_Armor_Helmet": "Helm", "Char_Armor_Torso": "Torso", "Char_Armor_Arms": "Arme", "Char_Armor_Legs": "Beine", "Char_Armor_Undersuit": "Unteranzug", "Char_Armor_Backpack": "Rucksack"}
MODUL = {"PowerPlant": "Kraftwerk", "Cooler": "Kühler", "Shield": "Schildgenerator", "QuantumDrive": "Quantumantrieb", "JumpDrive": "Sprungmodul", "Radar": "Radar",
         "WeaponGun": "Schiffswaffe", "WeaponMining": "Bergbaulaser", "MissileLauncher": "Raketenträger", "BombLauncher": "Bombenträger", "Turret": "Geschützturm", "TurretBase": "Turmsockel",
         "MiningModifier": "Bergbaumodul", "SalvageHead": "Bergungskopf", "SalvageModifier": "Bergungsmodul", "TractorBeam": "Traktorstrahl", "TowingBeam": "Schleppstrahl",
         "QuantumInterdictionGenerator": "Quantum-Störsender", "EMP": "EMP", "LifeSupportGenerator": "Lebenserhaltung", "FuelIntake": "Treibstoffeinlass", "FuelTank": "Tank",
         "QuantumFuelTank": "Quantumtank", "MainThruster": "Haupttriebwerk", "ManneuverThruster": "Steuerdüse", "WeaponDefensive": "Täuschkörperwerfer", "Scanner": "Scanner",
         "Module": "Schiffsmodul", "Battery": "Batterie", "Armor": "Panzerung", "SelfDestruct": "Selbstzerstörung"}
MUNI = {"Missile": "Rakete", "Bomb": "Bombe", "Grenade": "Granate", "AmmoBox": "Munitionskiste"}
WERKZEUG_ART = {"Gadget", "Utility", "Medical", "Tool"}


def einordnen(typ, art, klasse):
    """-> (Kategorie, Unterart) oder None"""
    if typ in RUEST:
        return "Rüstung", RUEST[typ]
    if typ == "WeaponPersonal":
        if art in WERKZEUG_ART or any(x in klasse for x in ("multitool", "tractor", "salvage", "medgun", "cutter", "extinguisher", "repair")):
            return "Werkzeug", art or "Werkzeug"
        return "Waffen", {"Small": "Pistole", "Medium": "Gewehr", "Large": "Schwere Waffe", "Knife": "Messer", "Grenade": "Granate"}.get(art, art or "Waffe")
    if typ == "WeaponAttachment":
        if art == "Magazine":
            return "Munition", "Magazin"
        return "Anbauteile", {"IronSight": "Visier", "Barrel": "Mündung", "BottomAttachment": "Unterlauf", "Utility": "Zubehör"}.get(art, art or "Anbauteil")
    if typ in MUNI:
        return "Munition", MUNI[typ]
    if typ in ("Gadget", "FPS_Consumable"):
        return "Werkzeug", {"MedPack": "Medizin", "Hacking": "Hacking"}.get(art, "Gerät")
    if typ in MODUL:
        return "Schiffsmodule", MODUL[typ]
    return None


def farbe(x):
    x = x or {}
    return [x.get("r", 255), x.get("g", 255), x.get("b", 255)]


def palette(geo):
    root = ((geo.get("Palette") or {}).get("RootRecord") or {}).get("root") or {}
    if not root:
        return None
    p = {}
    for k in ("entryA", "entryB", "entryC"):
        e = root.get(k) or {}
        p[k[-1]] = {"farbe": farbe(e.get("tintColor")), "spiegel": farbe(e.get("specColor")) if e.get("specColor") else [59, 59, 59], "glanz": e.get("glossiness", 255)}
    p["glas"] = farbe(root.get("glassColor"))
    return p


def geometrie(inst, marke="Male"):
    """Geometrie-, Materialpfad und Palette: Unterform mit dieser Marke (getragenes Teil oder Farbvariante) vor der Haupt-Geometrie"""
    g = inst.get("Geometry") or {}
    wahl = None
    for sg in g.get("SubGeometry") or []:
        if isinstance(sg, dict) and str(sg.get("Tags") or "").lower() == marke.lower():
            wahl = sg.get("Geometry") or {}
            break
    haupt = g.get("Geometry") or {}
    geo = wahl or haupt
    form = ((haupt.get("Geometry") or {}).get("path") or "").strip()
    pfad = ((geo.get("Geometry") or {}).get("path") or "").strip()
    mtl = ((geo.get("Material") or {}).get("path") or "").strip()
    if marke != "Male":
        pfad = pfad or form
    if not mtl and (marke == "Male" or pfad.lower() == form.lower()):   # eine Variante mit eigener Form bringt ihr Material selbst mit
        mtl = ((haupt.get("Material") or {}).get("path") or "").strip()
    return pfad, mtl, palette(geo) or palette(haupt)


def main():
    dc = sk.Flach()
    SI = {dc.sname(i): i for i in range(len(dc.structs))}
    loc = sk.loc_table()

    def tr(key):
        k = str(key or "")
        if not k.startswith("@") or k.upper() in ("@LOC_EMPTY", "@LOC_UNINITIALIZED", "@LOC_PLACEHOLDER"):
            return ""
        return loc.get(k[1:].lower(), "")

    def inst(ptr, tiefe):
        nm, ii = ptr.rstrip("]").split("[")
        si = SI[nm]
        return dc.read_inst(si, dc.inst_start[si] + int(ii) * dc.size(si), tiefe, frozenset())

    out, n_typ, ohne = [], collections.Counter(), collections.Counter()
    for i in range(len(dc.records)):
        if dc.sname(dc.records[i][3]) != "EntityClassDefinition":
            continue
        klasse = dc.rec_name(i).split(".", 1)[1]
        r = dc.read_record(i, 0)
        comp = {(c.get("_ptr") or "").split("[")[0]: c.get("_ptr") for c in (r.get("Components") or []) if isinstance(c, dict)}
        fahrzeug = "VehicleComponentParams" in comp
        if "SGeometryResourceParams" not in comp and not fahrzeug:
            continue
        a = (inst(comp["SAttachableComponentParams"], 4).get("AttachDef") or {}) if "SAttachableComponentParams" in comp else {}
        typ, art = str(a.get("Type") or ""), str(a.get("SubType") or "")
        if art == "UNDEFINED":
            art = ""
        if fahrzeug:
            kat = ("Fahrzeuge", "Fahrzeug")
        else:
            kat = einordnen(typ, art, klasse.lower())
        if not kat:
            continue
        lo = a.get("Localization") or {}
        name, kurz = tr(lo.get("Name")), tr(lo.get("ShortName"))
        if fahrzeug:
            v = inst(comp["VehicleComponentParams"], 2)
            name = tr(v.get("vehicleName")) or name
            e = {"klasse": klasse, "name": name or klasse.replace("_", " "), "kat": "Fahrzeuge", "art": "Fahrzeug", "fahrzeug": True}
            if not name or "<=" in name:
                ohne["Fahrzeug ohne Namen"] += 1
                continue
            if "SGeometryResourceParams" in comp:
                pfad, mtl, pal = geometrie(inst(comp["SGeometryResourceParams"], 8))
                if pfad:
                    e["geo"], e["mtl"] = pfad, mtl
                    if pal:
                        e["pal"] = pal
            if not e.get("geo"):
                ohne["Fahrzeug ohne Geometrie"] += 1
                continue
            out.append(e)
            n_typ["Fahrzeuge"] += 1
            continue
        if not name and not kurz:
            ohne[kat[0] + " ohne Namen"] += 1
            continue
        marke = str(inst(comp["SCItemWeaponComponentParams"], 0).get("geometryTags") or "").strip() if "SCItemWeaponComponentParams" in comp else ""
        pfad, mtl, pal = geometrie(inst(comp["SGeometryResourceParams"], 8), marke or "Male")
        if not pfad:
            ohne[kat[0] + " ohne Geometrie"] += 1
            continue
        her = ((a.get("Manufacturer") or {}).get("_ref") or "").split(".")[-1]
        e = {"klasse": klasse, "name": name or kurz, "kat": kat[0], "art": kat[1], "geo": pfad, "mtl": mtl}
        if kurz and kurz != name:
            e["kurz"] = kurz
        if a.get("Size"):
            e["groesse"] = a.get("Size")
        if her:
            e["hersteller"] = her
        if pal:
            e["pal"] = pal
        out.append(e)
        n_typ[kat[0]] += 1
    out.sort(key=lambda e: (e["kat"], e["art"], e["name"].lower()))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(len(out), "Einträge ->", OUT, f"({OUT.stat().st_size // 1024} KB)")
    print("je Kategorie:", dict(n_typ))
    print("weggelassen:", dict(ohne))
    arten = collections.Counter((e["kat"], e["art"]) for e in out)
    print("Unterarten:", sorted(arten.items(), key=lambda x: (x[0][0], -x[1]))[:80])
    endung = collections.Counter(pathlib.PurePosixPath(e["geo"].replace("\\", "/").lower()).suffix for e in out if "geo" in e)
    print("Geometrie-Dateiarten:", dict(endung))
    geos = len({e["geo"].lower() for e in out if "geo" in e})
    print("verschiedene Geometrien:", geos)


if __name__ == "__main__":
    main()

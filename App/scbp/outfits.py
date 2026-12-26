"""Modenschau: gespeicherte Outfits. Liegen in STATE/outfits.json, Rüstung und Kleidung bleiben getrennt."""
import re
import secrets

FELDER={'ruestung':('helm','torso','arme','beine','unteranzug','rucksack'),'kleidung':('kopf','brille','oberteil','jacke','handschuhe','hose','schuhe')}
HOECHSTENS=200

def lese(wert):
 """Inhalt der Datei, auch wenn sie fehlt oder beschädigt ist."""
 liste=wert.get('outfits') if isinstance(wert,dict) else None
 return [o for o in liste if isinstance(o,dict) and o.get('id')] if isinstance(liste,list) else []

def aendere(outfits,body,jetzt):
 """Speichern (gleicher Name im selben Bereich wird ersetzt) oder löschen. Gibt die neue Liste zurück."""
 aktion=body.get('aktion')
 if aktion=='loeschen':
  neu=[o for o in outfits if o['id']!=body.get('id')]
  if len(neu)==len(outfits):raise ValueError('Dieses Outfit gibt es nicht mehr.')
  return neu
 if aktion!='speichern':raise ValueError('Unbekannte Aktion.')
 bereich=body.get('bereich');name=body.get('name');teile=body.get('teile')
 if bereich not in FELDER:raise ValueError('Unbekannter Bereich.')
 if not isinstance(name,str) or not 1<=len(name.strip())<=60:raise ValueError('Der Name braucht 1 bis 60 Zeichen.')
 if not isinstance(teile,dict) or not teile:raise ValueError('Das Outfit ist leer.')
 for feld,klasse in teile.items():
  if feld not in FELDER[bereich]:raise ValueError('Rüstung und Kleidung lassen sich nicht mischen.')
  if not isinstance(klasse,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,120}',klasse):raise ValueError('Ungültiges Teil im Outfit.')
 name=' '.join(name.split());gleich=lambda o:o.get('bereich')==bereich and str(o.get('name','')).lower()==name.lower()
 alt=next((o for o in outfits if gleich(o)),None)
 if alt is None and len(outfits)>=HOECHSTENS:raise ValueError(f'Mehr als {HOECHSTENS} Outfits gehen nicht. Bitte zuerst eines löschen.')
 eintrag={'id':alt['id'] if alt else secrets.token_hex(6),'name':name,'bereich':bereich,'teile':{f:teile[f] for f in FELDER[bereich] if f in teile},'geaendert':jetzt}
 return [eintrag if o is alt else o for o in outfits] if alt else outfits+[eintrag]

"""Modenschau: eigene Charaktere. Die Datei des Spiels (.chf, immer 4096 Byte) liegt unverändert als Base64 in STATE/charaktere.json;
gelesen wird sie erst im Browser (dist/assets/modenschau-charakter.js)."""
import base64
import binascii
import secrets

HOECHSTENS=40

def crc32c(daten):
 c=0xFFFFFFFF
 for b in daten:
  c^=b
  for _ in range(8):c=(c>>1)^(0x82F63B78 if c&1 else 0)
 return c^0xFFFFFFFF

def lese(wert):
 """Inhalt der Datei, auch wenn sie fehlt oder beschädigt ist."""
 liste=wert.get('charaktere') if isinstance(wert,dict) else None
 return [c for c in liste if isinstance(c,dict) and c.get('id') and c.get('datei')] if isinstance(liste,list) else []

def aendere(liste,body,jetzt):
 """Speichern (gleicher Name wird ersetzt) oder löschen. Gibt (neue Liste, id) zurück."""
 aktion=body.get('aktion')
 if aktion=='loeschen':
  neu=[c for c in liste if c['id']!=body.get('id')]
  if len(neu)==len(liste):raise ValueError('Diesen Charakter gibt es nicht mehr.')
  return neu,None
 if aktion!='speichern':raise ValueError('Unbekannte Aktion.')
 name=body.get('name');datei=body.get('datei');falsch='Diese Datei ist kein lesbarer Charakter aus Star Citizen.'
 if not isinstance(name,str) or not 1<=len(name.strip())<=60:raise ValueError('Der Name braucht 1 bis 60 Zeichen.')
 if not isinstance(datei,str) or len(datei)>6000:raise ValueError(falsch)
 try:roh=base64.b64decode(datei,validate=True)
 except (binascii.Error,ValueError):raise ValueError(falsch) from None
 if len(roh)!=4096 or roh[:2]!=b'BB' or crc32c(roh[16:])!=int.from_bytes(roh[4:8],'little'):raise ValueError(falsch)
 name=' '.join(name.split());alt=next((c for c in liste if str(c.get('name','')).lower()==name.lower()),None)
 if alt is None and len(liste)>=HOECHSTENS:raise ValueError(f'Mehr als {HOECHSTENS} Charaktere gehen nicht. Bitte zuerst einen löschen.')
 eintrag={'id':secrets.token_hex(6),'name':name,'datei':datei,'geaendert':jetzt}   # neue id auch beim Ersetzen: die Seite merkt sich fertige Gesichter je id
 return ([eintrag if c is alt else c for c in liste] if alt else liste+[eintrag]),eintrag['id']

"""Modenschau: Wo gibt es ein Teil im Verse zu kaufen? Orte und Preise von Cornerstone.

Der Katalog der Modenschau kennt nur Klassennamen. MEDIA/modenschau/kennungen.json (sc-3d-katalog/tools/modenschau.py kennungen,
in der Portable beim Einrichten) ordnet ihnen die UUID zu, unter der Cornerstone ein Teil führt. Ohne diese Datei bleibt die Anzeige aus.
Was kein Laden verkauft, bekommt den besten Fundort von Loot Verse dazu, wenn fundorte.json daneben liegt (sc-3d-katalog/tools/fundorte.py).
Die Portable lädt diese Datei selbst (FundorteLokal in modenschau_lokal.py).
"""
import re
import urllib.error

from .common import read_json

# Himmelskörper, hinter denen der eigentliche Ort steht: „Stanton - ArcCorp - Area18 - …“, „Pyro - PYR2-L4 - Checkmate - …“
KOERPER={'arccorp','crusader','hurston','microtech','monox','bloom','terminus','ignis','vatra','adir','fairo','fuego','vuur',
         'cellin','daymar','yela','arial','aberdeen','magda','ita','lyria','wala','calliope','clio','euterpe'}
ROEMISCH=re.compile(r'(?:pyro|stanton|nyx) [ivx]+|pyr\d-l\d',re.I)

def zerlege(text):
 """Ortsangabe von Cornerstone -> (Laden, Ort, Gegend)"""
 teile=[t.strip() for t in str(text).split(' - ') if t.strip()]
 if not teile:return '','',''
 if len(teile)==1:return teile[0],'',''
 gegend=teile[0].split(' > ')[0];mitte=teile[1:-1]
 while len(mitte)>1 and (mitte[0].lower() in KOERPER or ROEMISCH.fullmatch(mitte[0])):gegend=mitte.pop(0)
 laden='Terminal' if teile[-1]=='shop_terminal' else teile[-1]
 return laden,mitte[0] if mitte else gegend,gegend if mitte else ''

def orte(shops):
 """Angebote mit Preis, das günstigste zuerst. Cornerstone datiert in Spielzeit (2956 = 2026)."""
 aus=[]
 for s in shops:
  zahl=re.sub(r'[^\d]','',str(s.get('priceText') or ''))
  if not zahl:continue
  laden,ort,gegend=zerlege(s.get('location'));d=re.fullmatch(r'(\d{4})(-\d\d-\d\d)',str(s.get('updatedAt') or ''))
  aus.append({'preis':int(zahl),'laden':laden,'ort':ort,'gegend':gegend,'ganz':s.get('location') or '','stand':str(int(d[1])-930)+d[2] if d else ''})
 aus.sort(key=lambda o:o['stand'],reverse=True);aus.sort(key=lambda o:o['preis'])
 return aus

class Verkaufsorte:
 def __init__(self,datei,fetcher,settings,nachladen=None):self.nachladen=nachladen;self.datei=datei;self.fetcher=fetcher;self.settings=settings;self.geladen={}
 def lies(self,datei):
  """Datei im Speicher halten, bis sie sich ändert"""
  try:stand=datei.stat().st_mtime_ns
  except OSError:return {}
  if self.geladen.get(datei.name,(None,))[0]!=stand:self.geladen[datei.name]=(stand,read_json(datei,{}) or {})
  return self.geladen[datei.name][1]
 def kennung(self,klasse):return self.lies(self.datei).get(klasse)
 def fundort(self,klasse):
  """Kurzangabe von Loot Verse; None, wenn die Datei fehlt oder das Teil nicht kennt"""
  if self.nachladen:self.nachladen()
  d=self.lies(self.datei.with_name('fundorte.json'));t=d.get('teile',{}).get(klasse)
  if t is None or d.get('format')!=1:return None
  aus={'npc':bool(t.get('npc')),'seite':not t.get('fremd'),'version':d.get('version','')}
  if 'ort' in t:aus.update(ort=d['orte'][t['ort']],alle=t['alle'],stellen=t['stellen'],orte=t['orte'],kiste=t.get('kiste',0))
  return aus
 def suche(self,klasse):
  """zustand: aus (nicht eingerichtet oder Quelle abgeschaltet) · laden · keine (nicht zu kaufen) · unbekannt · fehler (Quelle nicht erreichbar)"""
  quellen=self.settings()['providers']
  if not self.datei.is_file() or quellen.get('offline') or not quellen.get('cornerstone'):return {'zustand':'aus'}
  uuid=self.kennung(klasse)
  if not uuid:return {'zustand':'unbekannt'}
  try:r=self.fetcher.cornerstone({'uuid':uuid})
  except urllib.error.HTTPError as e:return {'zustand':'unbekannt' if e.code==404 else 'fehler'}
  except ValueError:return {'zustand':'unbekannt'}   # Seite ohne dieses Teil
  except Exception:return {'zustand':'fehler'}
  liste=orte(r['shops'])
  return {'zustand':'laden','orte':liste,'url':r['url']} if liste else {'zustand':'keine','orte':[],'url':r['url'],'fund':self.fundort(klasse)}

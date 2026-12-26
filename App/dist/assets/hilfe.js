'use strict';
/* Hilfe: Seite /hilfe.html. Video-Anleitungen mit Kapiteln. Titel und Text stehen hier deutsch, englisch im Wörterbuch (i18n-dict.js);
   Länge und Kapitel hat jede Sprachfassung selbst, weil die Videos verschieden lang sind.
   Neues Video: Eintrag in TEILE ergänzen, Bild nach assets/hilfe/. „ab“ ist der Zeitpunkt der Veröffentlichung auf YouTube (UTC);
   bis dahin steht dort „Folgt in Kürze“, danach ist das Video ohne neue Fassung des Dashboards abspielbar.
   YouTube wird erst beim Abspielen geladen. Die Seiten senden keinen Referrer, YouTube verlangt ihn aber (Fehler 153);
   deshalb setzt nur der Videorahmen referrerPolicy. */
(() => {
  const TEILE = [
    { nr: 1, titel: 'Welcher Auftrag gibt welchen Bauplan?',
      text: 'Der Einstieg: herunterladen, starten und den passenden Auftrag für einen Bauplan finden.',
      de: { id: 'D-D9MQD9yn8', dauer: '5:03', kapitel: [
          ['0:00', 'Welcher Auftrag gibt welchen Bauplan'], ['0:11', 'Download und erster Start'], ['0:58', 'Blueprint Aufträge'],
          ['1:59', 'Ein Auftrag im Detail'], ['3:08', 'Aufträge filtern'], ['3:59', 'Alle Aufträge'],
          ['4:26', 'Wie es weitergeht']] },
      en: { id: 'yzOUlh28kwc', dauer: '4:37', ab: '2026-12-28T00:00Z', kapitel: [
          ['0:00', 'Which mission drops which blueprint'], ['0:10', 'Download and first start'], ['0:55', 'Blueprint missions'],
          ['1:49', 'One mission in detail'], ['2:49', 'Filtering missions'], ['3:32', 'All missions'], ['3:55', 'What\'s next']] } },
    { nr: 2, titel: 'Vom Item zum Bauplan',
      text: 'Ein Item suchen, die Bauplan-Details lesen und Sammelziele setzen.',
      de: { id: 'rp_xvvc8kUA', dauer: '7:47', kapitel: [
          ['0:00', 'Vom Item zum Bauplan'], ['0:10', 'Was das Dashboard ist'], ['1:18', 'Item suchen'], ['2:21', 'Filter setzen'],
          ['3:28', 'Bauplan-Details'], ['4:48', 'Welcher Auftrag gibt welchen Bauplan'], ['5:53', 'Sammelziele'],
          ['6:54', 'Tipps und Download']] },
      en: { id: 'RJlQ9h0JGes', dauer: '6:45', ab: '2026-12-29T00:00Z', kapitel: [
          ['0:00', 'From item to blueprint'], ['0:09', 'What the dashboard is'], ['1:11', 'Finding an item'],
          ['2:11', 'Setting filters'], ['3:07', 'Blueprint details'], ['4:13', 'Your own missions'], ['5:08', 'Collection goals'],
          ['5:57', 'Tips and download']] } },
    { nr: 3, titel: 'Funde automatisch erfassen',
      text: 'Den Logscanner einrichten, Live-Aufträge als Akte lesen und Funde im Stream zeigen.',
      de: { id: 'Fv8n-a2046w', dauer: '6:29', kapitel: [
          ['0:00', 'Funde automatisch erfassen'], ['0:11', 'Logscanner einrichten'], ['1:19', 'Die Logscanner-Seite'],
          ['2:31', 'Live-Aufträge als Akte'], ['3:56', 'Funde im Stream mit OBS'], ['5:27', 'Einblendung anpassen']] },
      en: { id: 'RgH-4xPN7Nw', dauer: '5:43', ab: '2026-12-30T00:00Z', kapitel: [
          ['0:00', 'Track your finds automatically'], ['0:08', 'Setting up the log scanner'], ['1:09', 'The log scanner page'],
          ['2:15', 'Live missions as files'], ['3:30', 'Finds on stream with OBS'], ['4:48', 'Adjusting the overlay']] } },
    { nr: 4, titel: '3D-Modelle aus deinem Spiel',
      text: '3D-Modelle aus deiner eigenen Spielinstallation einrichten, ansehen und wieder löschen.',
      de: { id: '2a43MecpNwI', dauer: '4:22', kapitel: [
          ['0:00', '3D-Modelle aus deinem Spiel'], ['0:12', 'Was neu ist'], ['0:47', '3D-Modelle einrichten'],
          ['1:45', 'Ein Modell ansehen'], ['2:38', 'Waffen, Rüstung, Bauteile'], ['3:25', 'Speicher und Spiel-Patch'],
          ['3:54', 'Download']] },
      en: { id: 'VFjn49K_8Ds', dauer: '3:19', ab: '2026-12-31T00:00Z', kapitel: [
          ['0:00', '3D models from your game'], ['0:07', 'Before you start'], ['0:36', 'Setting up the 3D models'],
          ['1:22', 'Viewing a model'], ['2:07', 'Weapons, armor, components'], ['2:31', 'Storage and game patches'],
          ['2:56', 'Download']] } },
    { nr: 5, titel: 'Die Modenschau in 3D',
      text: 'Rüstung und Kleidung an einer 3D-Figur anprobieren, Outfits speichern und den eigenen Charakter laden.',
      de: { id: 'O84W8wPbHzA', dauer: '4:44', ab: '2026-12-27T10:00Z', kapitel: [
          ['0:00', 'Willkommen zur Modenschau'], ['0:10', 'Der Laufsteg wird aufgebaut'], ['0:40', 'Look eins: Der Türsteher'],
          ['1:20', 'Look zwei: Die Farbberatung'], ['1:57', 'Look drei: Der feine Herr'], ['2:31', 'Look vier: Die Pilotin'],
          ['3:02', 'Look fünf: Der Fehlgriff'], ['3:37', 'Der Stargast'], ['4:11', 'Das Finale']] },
      en: { id: 'bpkep-BVvAA', dauer: '4:37', ab: '2027-01-01T00:00Z', kapitel: [
          ['0:00', 'Welcome to the Fashion Show'], ['0:10', 'Building the runway'], ['0:38', 'Look one: The Bouncer'],
          ['1:18', 'Look two: The Color Consultation'], ['1:55', 'Look three: The Fine Gentleman'],
          ['2:28', 'Look four: The Pilot'], ['2:58', 'Look five: The Mistake'], ['3:34', 'The Star Guest'],
          ['4:05', 'The Finale']] } }
  ];
  const sprache = document.documentElement.lang === 'en' ? 'en' : 'de';
  const sek = (zeit) => zeit.split(':').reduce((summe, x) => summe * 60 + Number(x), 0);
  const neu = (tag, klasse, text) => { const e = document.createElement(tag); if (klasse) e.className = klasse; if (text) e.textContent = text; return e; };
  let offen = null;   // es läuft immer nur ein Video

  function schliessen() {
    if (!offen) return;
    offen.buehne.replaceChildren(...offen.vorschau);
    offen.karte.querySelector('[aria-current]')?.removeAttribute('aria-current');
    offen = null;
  }

  function abspielen(karte, buehne, teil, start, knopf) {
    if (offen && offen.karte !== karte) schliessen();
    if (!offen) offen = { karte, buehne, vorschau: [...buehne.childNodes] };
    const rahmen = document.createElement('iframe');
    rahmen.title = teil.titel;
    rahmen.referrerPolicy = 'strict-origin-when-cross-origin';
    rahmen.allow = 'autoplay; encrypted-media; fullscreen; picture-in-picture';
    rahmen.allowFullscreen = true;
    rahmen.src = `https://www.youtube-nocookie.com/embed/${teil[sprache].id}?autoplay=1&rel=0&start=${start}&hl=${sprache}`;
    buehne.replaceChildren(rahmen);
    karte.querySelector('[aria-current]')?.removeAttribute('aria-current');
    knopf?.setAttribute('aria-current', 'true');
    const lage = buehne.getBoundingClientRect();
    if (lage.top < 0 || lage.bottom > innerHeight) buehne.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  }

  for (const teil of TEILE) {
    const fassung = teil[sprache];
    const id = !fassung.ab || Date.now() >= Date.parse(fassung.ab) ? fassung.id : null;
    const karte = neu('article', 'hf-karte' + (id ? '' : ' ist-offen'));
    karte.id = 'teil-' + teil.nr;
    const buehne = neu('div', 'hf-buehne');
    const bild = neu('img');
    Object.assign(bild, { src: `/assets/hilfe/teil-${teil.nr}.webp`, alt: '', width: 960, height: 540, loading: 'lazy' });
    buehne.append(bild);
    const inhalt = neu('div', 'hf-inhalt');
    const kopf = neu('header');
    kopf.append(neu('h2', '', teil.titel));
    const angaben = neu('p', 'hf-angaben');
    angaben.append(neu('span', '', 'Teil ' + teil.nr));
    if (id) angaben.append(neu('span', '', fassung.dauer + ' Min.'));
    kopf.append(angaben, neu('p', 'hf-text', teil.text));
    const liste = neu('ol', 'hf-kapitel');
    liste.setAttribute('aria-label', 'Kapitel');
    const knoepfe = fassung.kapitel.map(([zeit, titel]) => {
      const zeile = neu('li'), k = neu(id ? 'button' : 'div');
      if (id) k.append(neu('time', '', zeit));
      k.append(neu('span', '', titel));
      if (id) { k.type = 'button'; k.addEventListener('click', () => abspielen(karte, buehne, teil, sek(zeit), k)); }
      zeile.append(k); liste.append(zeile);
      return k;
    });
    if (id) {
      const start = neu('button', 'hf-start');
      start.type = 'button';
      start.setAttribute('aria-label', 'Video abspielen');
      start.addEventListener('click', () => abspielen(karte, buehne, teil, 0, knoepfe[0]));
      buehne.append(start);
      const link = neu('a', 'hf-link', 'Auf YouTube öffnen');
      Object.assign(link, { href: `https://www.youtube.com/watch?v=${id}`, target: '_blank', rel: 'noopener noreferrer' });
      inhalt.append(kopf, liste, link);
    } else {
      buehne.append(neu('p', 'hf-folgt', 'Folgt in Kürze'));
      inhalt.append(kopf, liste);
    }
    karte.append(buehne, inhalt);
    document.getElementById('hfListe').append(karte);
  }
  if (/^#teil-\d+$/.test(location.hash)) document.querySelector(location.hash)?.scrollIntoView();
})();

# SC Blueprint Dashboard – Portable Version

**Version 6.5.1** · Windows 10/11 (64 Bit) · Deutsch und Englisch

<p align="center">
  <a href="https://github.com/Turbo-Tuerke/sc-blueprint-portable/releases/latest"><img src="https://img.shields.io/github/v/release/Turbo-Tuerke/sc-blueprint-portable?label=Download&style=for-the-badge&logo=windows&color=2ea043" alt="Download: neueste Version / latest version"></a>
</p>

<p align="center"><b><a href="https://github.com/Turbo-Tuerke/sc-blueprint-portable/releases/latest">⬇ Jetzt herunterladen / Download now</a></b><br>
Auf der Release-Seite unten bei „Assets“ die Datei <code>SC-Blueprint-Portable-…-Windows-x64.zip</code> wählen.<br>
<i>On the release page, pick <code>SC-Blueprint-Portable-…-Windows-x64.zip</code> under “Assets”.</i></p>

Inoffizielles Fan-Werkzeug für Star Citizen. Es zeigt alle Baupläne (Blueprints), in welchen Aufträgen du sie bekommst, wo du die Materialien findest und welche Baupläne du schon hast. Neue Funde erkennt es automatisch aus dem `Game.log` des Spiels; für den Stream gibt es eine OBS-Einblendung.

*Unofficial Star Citizen fan tool: tracks your blueprints, the contracts that reward them and where to mine their materials. Reads your own `Game.log`, runs locally on Windows, German and English interface. English guide with screenshots: [Installation-Guide.pdf](Installation-Guide.pdf).*

▶ **Video:** [Vorstellung auf Deutsch](https://www.youtube.com/watch?v=4kmXBy3ishE) · [English walkthrough](https://www.youtube.com/watch?v=PpL1BjWtk18)

## Was es kann / Features

<p align="center">
  <img src=".github/images/01-start.jpg" width="49%" alt="Blueprint collection with dossier">
  <img src=".github/images/02-missions.jpg" width="49%" alt="Contract search with blueprint rewards">
</p>

| | Deutsch | English |
|---|---|---|
| 📘 | Alle Baupläne mit Größe, Klasse, Hersteller und Filtern | Every blueprint with size, class, manufacturer and filters |
| 🎯 | Welche Aufträge welchen Bauplan als Belohnung geben (mit Chance) | Which contracts reward which blueprint (with drop chance) |
| ⛏️ | Wo du die Materialien findest | Where to find the materials |
| ✅ | Besitz automatisch aus deinem `Game.log` (auch alte LogBackups) | Ownership detected automatically from your `Game.log` (incl. old LogBackups) |
| 👕 | Modenschau: Rüstung und Kleidung in 3D anprobieren, auch am eigenen Charakter (aus deiner Spielinstallation) | Fashion Show: try on armour and clothing in 3D, even on your own character (from your game installation) |
| 📺 | OBS-Einblendung, wenn du im Stream einen neuen Bauplan findest | OBS overlay that pops up when you find a new blueprint on stream |
| 🔄 | Aktualisiert sich auf Wunsch selbst über GitHub-Releases | Optional self-update from GitHub releases |
| 🔒 | Läuft nur lokal, ohne Konto, kostenlos | Runs locally only, no account, free |

<p align="center">
  <img src=".github/images/04-obs.jpg" width="70%" alt="OBS Studio overlay setup">
</p>

## Fertiges Programm

Die einfachste Variante ist das fertige ZIP-Paket (mit eingebautem Python):

1. ZIP von der [Release-Seite](https://github.com/Turbo-Tuerke/sc-blueprint-portable/releases/latest) herunterladen und in einen eigenen Ordner entpacken.
2. `Start.cmd` doppelt anklicken. Die Seite öffnet sich unter <http://127.0.0.1:8188/>.
3. Zum Beenden `Beenden.cmd` doppelt anklicken.

Ausführlich mit Bildern: [Installationsanleitung.pdf](Installationsanleitung.pdf). Kurzfassung: [LIES MICH.txt](LIES%20MICH.txt).

## Aus diesem Quellstand starten

Dieses Repository enthält das Programm ohne die Python-Laufzeit. Zwei Wege:

- **Mit installiertem Python 3.14 oder neuer:** im Repository-Ordner `python App\portable.py` ausführen. Für die 3D-Modelle zusätzlich `pip install numpy pillow`.
- **Wie im fertigen Paket:** das eingebettete Python 3.14 für Windows (x64) von python.org in einen Ordner `Runtime` neben `App` entpacken; danach funktioniert `Start.cmd`. Die 3D-Modelle brauchen zusätzlich numpy und Pillow; beides bringt nur das fertige Paket mit.

Es werden keine weiteren Pakete benötigt.

## Was das Programm tut und was nicht

- Läuft nur auf diesem PC (`127.0.0.1`), ohne Konto, ohne Server.
- Der Spielkatalog (Baupläne, Aufträge, Fundorte) wird beim ersten Start von [SCMDB](https://scmdb.net/) geladen, die deutschen Texte aus [StarCitizen-Deutsch-INI](https://github.com/rjcncpt/StarCitizen-Deutsch-INI). Höchstens einmal in 24 Stunden wird nachgefragt; alles wird lokal zwischengespeichert.
- Im Repository und im Paket sind **keine** Spiel-, Item- oder Übersetzungsdaten enthalten.
- Besitz entsteht aus deinem eigenen `Game.log` und den `LogBackups`; einzelne Items lassen sich im Dossier von Hand markieren.
- Alle persönlichen Daten liegen im Ordner `Daten` neben `App`.

## Vorschau / Preview

**Deutsch**

https://github.com/user-attachments/assets/4fac5d1a-7894-4d60-9ad3-5a6504fccf76

**English**

https://github.com/user-attachments/assets/95c19614-c791-4c1b-9478-d56e96fa4c06
## Mit KI-Unterstützung entwickelt / Built with AI assistance

Dieses Programm ist mit KI-Unterstützung (Claude) entstanden: Ein großer Teil des Codes und der Texte wurde mit der KI geschrieben. Idee, Gestaltung, Tests im Spiel und die Pflege übernimmt der Herausgeber selbst.

*Transparency note: built with AI assistance (Claude); much of the code and text was written with it. I designed it, tested it in-game and maintain it.*

## Lizenzen

- Programmcode: MIT-Lizenz, siehe [LICENSE](LICENSE).
- Spieldaten, Texte, Schriften und Bilder Dritter: siehe [LIZENZEN.md](LIZENZEN.md).

This is an unofficial Star Citizen fan site, not affiliated with the Cloud Imperium group of companies. All content on this site not authored by its host or users are property of their respective owners.

All game content and materials are copyright Cloud Imperium Rights LLC and Cloud Imperium Rights Ltd. Star Citizen®, Squadron 42®, Roberts Space Industries®, and Cloud Imperium® are registered trademarks of Cloud Imperium Rights LLC. All rights reserved.

Offizielle Seite / official site: [robertsspaceindustries.com](https://robertsspaceindustries.com/)

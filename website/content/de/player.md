---
title: Abspielen, Warteschlange, Zufall
description: Wie der Player denkt, und jeder Knopf daran.
also: wiedergabe, player, musik abspielen, steuerung, knöpfe
source: 68d75fd3b733
---
![Die Playerleiste und die Warteschlange neben einer Playlist](queue)

## Die Warteschlange {#queue}
::also als nächstes spielen, zur warteschlange hinzufügen, aus warteschlange entfernen, reihenfolge der songs, warteschlange leeren

Die Warteschlange hat zwei Teile:

1. **[[In der Warteschlange]]:** was du selbst hineingelegt hast. Es kommt immer zuerst und bleibt, wenn du eine andere Playlist startest.
2. **[[Weiter mit {name}]]:** der Rest der Playlist, des Albums oder was du sonst gestartet hast.

| Du möchtest | So geht es |
|---|---|
| Einen Song direkt nach diesem hören | Menü des Songs → [[Als Nächstes spielen]] |
| Einen Song ans Ende deines Teils legen | Menü → [[An Warteschlange anhängen]], oder am Handy den Song nach rechts wischen |
| Die Reihenfolge ändern | Am Griff ziehen |
| Sie leeren | [[Warteschlange leeren]] |

Nach dem letzten Song hört die Musik auf, wenn die Wiederholung aus ist.

## Zufallswiedergabe {#shuffle}
::also shuffle, zufall, bleibt an, zweimal derselbe künstler, warum immer dieselben songs

Die Zufallswiedergabe ist ein Schalter, der **an bleibt**, bis du ihn ausschaltest, auch für die nächste Playlist. [[Abspielen]] beginnt dann mit irgendeinem Song. Tippe auf einen bestimmten, um mit dem zu beginnen.

Sie ist besser als reiner Zufall: Was du in den letzten 14 Tagen gehört hast, kommt eher später, und ein Künstler folgt nicht auf sich selbst, wenn es sich vermeiden lässt. Was du selbst eingereiht hast, behält seine Reihenfolge.

## Smart Shuffle {#smart-shuffle}
::also vorschläge in playlist, zweimal auf zufall drücken, funkeln, empfohlene songs

Drücke in einer Playlist oder in deinen Lieblingssongs **zweimal** auf die Zufallswiedergabe. Alle paar Songs mischt Homejam einen aus deiner Bibliothek dazu, der zur Liste passt, mit einem Funkeln markiert. Ein Tipp nimmt ihn in die Playlist auf.

Wie oft, wählst du unter [[Einstellungen → Wiedergabe]]: nach jedem Song bis nach jedem zehnten. Dafür müssen Songs [analysiert](analyzer) sein; ohne Analyzer ändert sich nur die Reihenfolge. Bei Alben und Künstlern gibt es nur die normale Zufallswiedergabe.

## Wiederholung {#repeat}
::also endlosschleife, einen song wiederholen, alle wiederholen, repeat

Der Knopf kennt drei Zustände: aus, alle wiederholen und diesen Song wiederholen (mit einer kleinen 1). Songs, die du selbst eingereiht hast, werden nicht wiederholt.

## Überblenden und Lücken {#crossfade}
::also crossfade, gapless, pause zwischen songs, lücke, übergang, stille zwischen songs

Sollen sie sich überlappen, schalte [[Einstellungen → Wiedergabe → Titel überblenden]] ein und wähle 1 bis 12 Sekunden. Kurze Songs überlappen höchstens ein Drittel ihrer Länge.

Im Browser eines iPhones oder iPads und auf Chromecast, Sonos und DLNA hat das keine Wirkung.

## Zum nächsten Song springen {#preload}
::also vorladen, nächster song lädt schon, mobile daten, überspringen dauert

Sobald der laufende Song genug Puffer hat, lädt die App den Anfang des nächsten. So hörst du ihn beim Überspringen schneller. Die Handy-Apps laden etwa zehn Sekunden vor. Browser bestimmen die Menge selbst. Auf iPhone und iPad lädt die Web-App nichts vor, da kann eine kurze Pause entstehen.

## Lautstärke {#loudness}
::also lautstärke normalisieren, zu laut, unterschiedliche lautstärke, leise songs

[[Einstellungen → Wiedergabe → Lautstärke normalisieren]] regelt laute Songs herunter, damit alle gleich laut klingen. Die Lautstärke gehört zu jedem Gerät und wandert nicht mit der Musik. Ein iPhone kennt nur seine eigenen Tasten.

## Tasten am Rechner {#keyboard}
::also tastenkürzel, tastatur, hotkeys, leertaste, 10 sekunden springen, medientasten

| Taste | Was sie tut |
|---|---|
| [k:Leertaste] | Abspielen und pausieren |
| [k:←] [k:→] | 10 Sekunden zurück oder vor |
| [k:Umschalt+←] [k:Umschalt+→] | Voriger oder nächster Song |
| [k:/] | Suche öffnen |
| [k:Strg+V] | Den kopierten Link importieren |

## Gesten am Handy {#gestures}
::also wischen, touch gesten, nach links wischen, nach rechts wischen

| Geste | Was sie tut |
|---|---|
| Einen Song nach rechts wischen | Einreihen |
| Einen Song nach links wischen | Liken (Apps). Am iPhone je nach Ort auch entfernen oder behalten |
| Über das Cover oder den kleinen Player wischen | Nächster oder voriger Song |
| Den großen Player nach unten ziehen | Schließen |
| Den großen Player nach oben ziehen (Android) | Warteschlange öffnen |

## Wann gilt ein Song als gehört? {#counted}
::also wiedergaben zählen, verlauf, zuletzt gehört, scrobble, statistik

Nach 30 Sekunden, oder nach der Hälfte eines kürzeren Songs. Vorspulen zählt nicht als Hören. Ohne Verbindung warten die gehörten Songs auf dem Gerät und kommen später mit der richtigen Zeit an.

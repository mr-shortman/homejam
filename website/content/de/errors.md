---
title: Fehlermeldungen
description: Jede Meldung der App, die eine Erklärung braucht, mit dem, was hilft.
also: fehler, meldung, code, was bedeutet das
source: d49f2041556d
---
Die Überschriften sind die Meldungen genau so, wie die App sie zeigt.

## Downloads {#downloads}
::also download fehler, import fehler

::error bot_detected
YouTube hält den Server für einen Roboter. Ein Admin lädt eine [cookies.txt](admin#cookies) hoch. Wartende Downloads gehen dann von selbst weiter.
::error youtube_rate_limited
Zu viele Downloads in kurzer Zeit. Alle warten und gehen von selbst weiter, zuerst nach 15 Minuten. Erneutes Versuchen macht es länger. [Mehr](downloads#pace)
::error age_restricted
YouTube will ein erwachsenes Konto sehen. Eine [cookies.txt](admin#cookies) hilft, oder wähle für den Song [eine andere Quelle](edit-songs#source).
::error video_private
Wer es hochgeladen hat, hat es versteckt. Such ein anderes.
::error video_unavailable
Es ist weg oder war nie da. Such ein anderes und gib es dem Song unter [[Bearbeiten → Quelle]].
::error geo_blocked
Im Land deines Servers darf es nicht gezeigt werden. Such eine andere Version.
::error members_only
Nur zahlende Mitglieder des Kanals können es sehen.
::error drm_protected
Meist offizielle Songs auf SoundCloud. Such stattdessen auf YouTube Music.
::error live_stream
Warte, bis der Stream vorbei ist und als normales Video da steht.
::error network_error
Homejam versucht es von selbst noch einmal, dreimal. Bleibt es dabei, prüfe die Internetverbindung des Servers.
::error processing_failed
Der Ton kam an, ist aber beschädigt oder ungewöhnlich. Versuch es noch einmal, dann wähle eine andere Quelle.
::error unsupported_url
Sets und Profile von SoundCloud und Alben von Spotify gehen nicht. [Was geht](search#links)

## Suche und Quellen {#sources}
::also suche fehler, spotify fehler, youtube music fehler

::error ytmusic_rate_limited
Alle auf dem Server teilen sich eine Grenze. Warte ein paar Minuten. Solange geht vielleicht das normale YouTube.
::error ytmusic_unavailable
Meist bald vorbei. Bleibt es dabei, [aktualisiere den Server](updates).
::error spotify_playlist_not_found
Mach die Playlist in Spotify öffentlich, oder nimm eine [CSV-Datei](spotify#csv).
::error spotify_unavailable
Spotify hat etwas geändert. [Aktualisiere den Server](updates) und nimm bis dahin eine [CSV-Datei](spotify#csv).
::error invalid_csv
Die erste Zeile der Datei muss Spalten für Titel und Künstler nennen. Bei Dateien von Exportify ist das so.
::error soundcloud_unavailable
Meist bald vorbei. Bleibt es dabei, [aktualisiere den Server](updates).
::error sound_search_failed
Oft zu wenig Arbeitsspeicher auf dem Server. [Mehr](analyzer#server-memory)

## Dateien {#files}
::also upload fehler, datei fehler

::error storage_full
Wer den Server betreibt, muss [Platz schaffen](troubleshooting#disk-full).
::error too_large
Audiodateien dürfen 1 GB haben, Cover 5 MB.
::error invalid_audio
Die Datei ist beschädigt, kopiergeschützt oder gar kein Audio.
::error upload_incomplete
Die Verbindung ist abgerissen. Versuch es noch einmal. Passiert es bei jeder großen Datei, begrenzt vielleicht ein [Proxy](access#proxy) die Größe.
::error already_in_library
Nichts zu tun.
::error cd_read_failed
Wisch die CD von der Mitte nach außen ab und [versuch den Song noch einmal](own-files#cd).

## Geräte und Lautsprecher {#devices}
::also geräte fehler, lautsprecher fehler

::error device_asleep
Handys schlafen ein, wenn niemand hinsieht, und nichts kann sie wecken. [Mehr](devices#sleep)
::error device_offline
Das Gerät ist aus, hat kein Internet, oder Homejam ist dort geschlossen.
::error transfer_not_found
Öffne Homejam auf dem anderen Gerät und versuch es noch einmal.
::error speaker_in_use
Die App fragt, ob du ihn [übernehmen](speakers#take) möchtest.
::error speakers_not_groupable
Nur Lautsprecher von [Snapcast](snapcast#rooms) lassen sich zusammen anhaken.
::error volume_not_supported
Ein iPhone hört nur auf seine eigenen Tasten.
::error player_conflict
Jemand oder ein anderes Gerät war schneller. Mach es noch einmal.
::error invalid_bridge_token
Die Bridge wurde in der App gelöscht, oder `SESSION_SECRET` hat sich geändert. Starte `./setup.sh bridge` noch einmal.
::error unknown_model
[Aktualisiere](updates) den Server und den Analyzer.

## Konto {#account}
::also anmeldung fehler, einladung fehler

::error rate_limited
Fünf Versuche pro Minute. Warte einen Moment.
::error invite_invalid
Ein Link gilt 7 Tage und für ein Konto. Bitte um einen [neuen](accounts#invite).
::error bad_origin
Du hast Homejam unter einer anderen Adresse geöffnet als der, mit der es eingerichtet wurde. [Mehr](troubleshooting#wrong-address)
::error wrong_setup_code
`./setup.sh link` zeigt den richtigen Link.
::error offline
Ist das Internet da? Ist Tailscale an? Läuft der Server? [Mehr](troubleshooting#address)
::error offline_mode
Den hast du selbst eingeschaltet: [[Einstellungen → Offline → Offlinemodus]].
::error track_used_by_others
Ihn anderen wegzunehmen geht nicht. Einen Song, den du importiert hast, kannst du [löschen](library#delete).

## Party und Radio {#party}
::also party fehler, radio fehler

::error guest_limit
Warte, bis einer davon gelaufen ist.
::error no_party_speaker
Wähle in der Party unter [[Lautsprecher]] mindestens ein Gerät.
::error device_not_supported
Seine App oder die Bridge ist zu alt. Aktualisiere sie.
::error radio_in_party
Verlass die Party, um eins zu starten.
::error radio_private_file
Gib den Song frei, oder beginne mit einem anderen.
::error radio_no_moods
Stimmungen brauchen einen [Analyzer](analyzer).

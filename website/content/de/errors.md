---
title: Fehlermeldungen
description: Jede Meldung der App, die eine Erklärung braucht, mit dem, was hilft.
also: fehler, meldung, code, was bedeutet das
source: 4ae5a4093ee5
---
Die Überschriften sind die Meldungen genau so, wie die App sie zeigt.

## Downloads {#downloads}
::also download fehler, import fehler

::error bot_detected
YouTube hält den Server für einen Roboter. Ein Admin lädt eine [cookies.txt](admin#cookies) hoch. Wartende Downloads gehen dann von selbst weiter.
::error youtube_rate_limited
Dieser Anschluss pausiert. Ist kein anderer verfügbar, versucht es Homejam nach 15 Minuten automatisch wieder. [Downloadlimits](downloads#pace)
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
Warte ein paar Minuten oder wechsle in der Suche zum normalen YouTube.
::error ytmusic_unavailable
Meist bald vorbei. Bleibt es dabei, [aktualisiere den Server](updates).
::error ytmusic_not_found
Suche erneut oder wähle [eine andere Quelle](search#sources).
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
::error too_many_borrowed
[Behalte](radio#keep) deine Favoriten und leere die Warteschlange, bevor du weitere Songs hinzufügst.
::error invalid_bridge_token
Die Bridge wurde in der App gelöscht, oder `SESSION_SECRET` hat sich geändert. Starte `./setup.sh bridge` noch einmal.
::error unknown_model
[Aktualisiere](updates) den Server und den Analyzer.

## Nodes und Backups {#nodes}
::also fehler node, restic, backup-schlüssel verloren, leitung ausgelastet

::error node_not_found
Prüfe die Liste der [Nodes](nodes#setup). Eine entfernte Node braucht einen neuen Token.
::error restic_missing
[Aktualisiere](updates) das Server-Image. Ohne Docker installierst du restic auf dem Server.
::error backup_key_not_saved
Bewahre den [Backup-Schlüssel](backup#nodes) getrennt vom Server auf und bestätige das in der Verwaltung.
::error backup_key_missing
Gib unter [[Nodes und Backups]] den gesicherten Schlüssel ein. Nur er öffnet die bisherigen Backups.
::error wrong_backup_key
Verwende den Backup-Schlüssel des ursprünglichen Servers. Der Node-Token mit `bd_` am Anfang dient nur zum Verbinden.
::error line_busy
Versuche es später erneut. Ein Admin kann die [Upload-Grenze](nodes#delivery) prüfen.
::error node_has_only_copies
[Leere die Node](nodes#space) vor dem Entfernen. Lass sie online, bis die Songs zurück sind.

## Bibliotheken übertragen {#transfer}
::also übertragungsfehler, zusammenführen fehlgeschlagen, proxy

::error invalid_transfer_token
Hol dir auf dem empfangenden Server einen [neuen Code](merge-servers#steps).
::error transfer_unreachable
Prüfe, ob der Sender die öffentliche Adresse des Empfängers erreicht.
::error transfer_too_new
[Aktualisiere](updates) zuerst den empfangenden Server.
::error transfer_invalid
Prüfe das Protokoll und die Datenbank des Senders. Starte eine neue Übertragung mit einem frischen Abbild.
::error transfer_proxy
Prüfe Upload-Limit und Anmeldung am Proxy und [wiederhole die Übertragung](merge-servers#retry).
::error transfer_receiver_full
[Schaffe Platz](troubleshooting#disk-full) auf dem empfangenden Server. Der Sender macht von selbst weiter.
::error transfer_sender_storage
Prüfe, ob die Musikplatte des Senders eingebunden und lesbar ist. Der Sender versucht es weiter.
::error storage_failed
Prüfe Festplatte, Schreibrechte und Protokoll des Empfängers. Der Sender versucht es weiter.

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
Jeder Gast darf 5 Songs in der Warteschlange haben. Entferne einen Wunsch oder warte, bis einer spielt.
::error party_full
Die Party hat schon 100 Gäste. Warte, bis jemand geht.
::error party_queue_full
Bis zu 1000 Songs können warten. Entferne ein paar oder lass sie spielen.
::error party_library_only
Wähle einen gemeinsamen Song. Der Gastgeber kann [Online-Wünsche](party#guests) erlauben.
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

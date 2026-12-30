---
title: Error messages
description: Every message of the app that needs an explanation, with what helps.
also: error, message, code, what does it mean
---
The headings are the messages exactly as the app shows them.

## Downloads {#downloads}
::also download errors, import errors

::error bot_detected
YouTube takes the server for a robot. An admin uploads a [cookies.txt](admin#cookies). Downloads that wait go on by themselves then.
::error youtube_rate_limited
This connection pauses. If no other one is available, Homejam tries again automatically after 15 minutes. [Download limits](downloads#pace)
::error age_restricted
YouTube wants to see a grown-up account. A [cookies.txt](admin#cookies) helps, or choose [another source](edit-songs#source) for the song.
::error video_private
The uploader has hidden the video. Look for another one.
::error video_unavailable
It is gone, or never was there. Look for another one, and give it to the song under [[Edit → Source]].
::error geo_blocked
It may not be shown in the country of your server. Look for another version.
::error members_only
Only paying members of the channel can see it.
::error drm_protected
Mostly official songs on SoundCloud. Look on YouTube Music instead.
::error live_stream
Wait until the stream has ended and is there as a normal video.
::error network_error
Homejam tries it again by itself, three times. If it stays, check the internet connection of the server.
::error processing_failed
The audio arrived, but it is damaged or unusual. Try again, then choose another source.
::error unsupported_url
Sets and profiles of SoundCloud and albums of Spotify do not work. [What works](search#links)

## Search and sources {#sources}
::also search errors, spotify errors, youtube music errors

::error ytmusic_rate_limited
Wait a few minutes or switch to regular YouTube in the search.
::error ytmusic_unavailable
Usually over soon. If it stays, [update the server](updates).
::error ytmusic_not_found
Search again or choose [another source](search#sources).
::error spotify_playlist_not_found
Make the playlist public in Spotify, or take a [CSV file](spotify#csv).
::error spotify_unavailable
Spotify changed something. [Update the server](updates) and take a [CSV file](spotify#csv) until then.
::error invalid_csv
The first line of the file has to name columns for title and artist. Files of Exportify have that.
::error soundcloud_unavailable
Usually over soon. If it stays, [update the server](updates).
::error sound_search_failed
Often too little memory on the server. [More](analyzer#server-memory)

## Files {#files}
::also upload errors, file errors

::error storage_full
Whoever runs the server has to [make space](troubleshooting#disk-full).
::error too_large
Audio files may have 1 GB, covers 5 MB.
::error invalid_audio
The file is damaged, copy-protected, or no audio at all.
::error upload_incomplete
The connection broke. Try again. If that happens with every large file, a [proxy](access#proxy) may limit the size.
::error already_in_library
Nothing to do.
::error cd_read_failed
Wipe the disc from the middle outwards and [try the song again](own-files#cd).

## Devices and speakers {#devices}
::also device errors, speaker errors

::error device_asleep
Phones fall asleep when nobody looks at them, and nothing can wake them. [More](devices#sleep)
::error device_offline
The device is off, has no internet, or Homejam is closed there.
::error transfer_not_found
Open Homejam on the other device and try again.
::error speaker_in_use
The app asks whether you want to [take it over](speakers#take).
::error speakers_not_groupable
Only speakers of [Snapcast](snapcast#rooms) can be ticked together.
::error volume_not_supported
An iPhone only listens to its own buttons.
::error player_conflict
Somebody or another device was faster. Do it once more.
::error too_many_borrowed
[Keep](radio#keep) your favorites, then clear the queue before adding more.
::error invalid_bridge_token
The bridge was deleted in the app, or `SESSION_SECRET` changed. Run `./setup.sh bridge` again.
::error unknown_model
[Update](updates) the server and the analyzer.

## Nodes and backups {#nodes}
::also node error, restic, backup key lost, line busy

::error node_not_found
Check the list of [nodes](nodes#setup). A removed node needs a new token.
::error restic_missing
[Update](updates) the server image. Without Docker, install restic on the server.
::error backup_key_not_saved
Store the [backup key](backup#nodes) away from the server and confirm you have done so.
::error backup_key_missing
Enter your saved key under [[Nodes and backups]]. Only that key can open the existing backups.
::error wrong_backup_key
Use the original server’s backup key. The node token beginning with `bd_` only connects the node.
::error line_busy
Try again later. An admin can check the [upload limit](nodes#delivery).
::error node_has_only_copies
[Empty the node](nodes#space) before removing it. Leave it online until the songs are back.

## Library transfers {#transfer}
::also library transfer error, merge failed, proxy

::error invalid_transfer_token
Get a [new code](merge-servers#steps) from the receiving server.
::error transfer_unreachable
Check that the sender can reach the receiving server at its public address.
::error transfer_too_new
[Update](updates) the receiving server first.
::error transfer_invalid
Check the sending server’s log and database. Start a fresh transfer with a new snapshot.
::error transfer_proxy
Check the upload limit and login rules on the proxy, then [retry the transfer](merge-servers#retry).
::error transfer_receiver_full
[Free up space](troubleshooting#disk-full) on the receiving server. The sender will resume.
::error transfer_sender_storage
Check that the sender’s music disk is mounted and readable. The sender keeps trying.
::error storage_failed
Check the receiving server’s disk, write permissions and log. The sender keeps trying.

## Account {#account}
::also login errors, invite errors

::error rate_limited
Five tries per minute. Wait a moment.
::error invite_invalid
A link is valid for 7 days and for one account. Ask for a [new one](accounts#invite).
::error bad_origin
You opened Homejam at another address than the one it was set up with. [More](troubleshooting#wrong-address)
::error wrong_setup_code
`./setup.sh link` shows the right link.
::error offline
Is the internet there? Is Tailscale on? Does the server run? [More](troubleshooting#address)
::error offline_mode
You switched it on yourself: [[Settings → Offline → Offline mode]].
::error track_used_by_others
Taking it away from them is not possible. You can [delete](library#delete) a song that you imported.

## Party and radio {#party}
::also party errors, radio errors

::error guest_limit
Each guest can have 5 songs waiting. Remove a request or wait until one plays.
::error party_full
The party has reached 100 guests. Wait until someone leaves.
::error party_queue_full
Up to 1000 songs can be waiting. Remove a few or let them play.
::error party_library_only
Choose a shared song. The host can allow [online requests](party#guests).
::error no_party_speaker
Choose at least one device under [[Speakers]] in the party.
::error device_not_supported
Its app or the bridge is too old. Update it.
::error radio_in_party
Leave the party to start one.
::error radio_private_file
Share the song, or start from another one.
::error radio_no_moods
Moods need an [analyzer](analyzer).

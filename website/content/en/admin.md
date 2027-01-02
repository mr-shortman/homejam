---
title: The admin area
description: Everything under Settings → Admin.
also: administration, admin page, manage server, admin panel
---
[[Settings → Admin]] is only visible to admins, in the browser and in the desktop app. The phone apps lead there from their settings.

![The overview of the admin area](admin)

## The pages {#sections}
::also users, storage, all imports, last backup, yt-dlp version, overview

| Page | What it is for |
|---|---|
| [[Overview]] | What needs your attention, how everything is, and how much space is left |
| [[Users and invites]] | [Create and revoke links](accounts#invite), [roles and deleting](accounts#remove) |
| [[Music]] | [Put music folders into use](folders) and [merge two servers](merge-servers) |
| [[Downloads]] | When the last download worked, the version of yt-dlp, which reads YouTube, the [cookies](#cookies), and [[All imports]] of all users, without private ones |
| [[Nodes and backups]] | Connect [nodes](nodes), set the server’s upload and storage limits, save the [backup key](backup#nodes) and check progress |
| [[Sound analysis]] | [Analyzers](analyzer) and their progress |

The overview begins with [[Needs your attention]]: a node with a problem, a disk that is almost full, a music folder that cannot be read, a backup key that is not stored yet. Otherwise it says [[Everything is fine]].

While [[Storage]] says [[Calculating…]], the server is measuring its folders in the background. The figures appear automatically. A red dot on the settings and a warning on the home page tell admins about [node problems](backup#nodes).

## cookies.txt for YouTube {#cookies}
::also youtube bot check, sign in to confirm you're not a bot, age restricted, cookies upload, netscape format, cookie export

Some videos are only for logged-in people: those with an age limit, or everything when YouTube takes your server for a robot. The cookies of a YouTube account help.

:::warning Take an account you can do without
YouTube may lock an account that a server uses. Make a new Google account just for this.
:::

1. Open a **private window** in the browser and log in to YouTube with that account.
2. Export the cookies of youtube.com with an extension that writes the Netscape format, for example "Get cookies.txt LOCALLY".
3. Close the private window without logging out, otherwise the cookies become invalid.
4. [[Settings → Admin → Downloads → Upload cookies.txt]]

Waiting downloads go on right away. If the check comes back after some weeks, export new ones.

---
title: The admin area
description: Everything under Settings → Admin.
also: administration, admin page, manage server, admin panel
---
[[Settings → Admin]] is only visible to admins, in the browser and in the desktop app.

![The admin area with users, invites and storage](admin)

## The sections {#sections}
::also users, storage, all imports, last backup, yt-dlp version

| Section | What it is for |
|---|---|
| [[Users]] | [Roles and deleting](accounts#remove) |
| [[Invites]] | [Create and revoke links](accounts#invite) |
| [[Storage]] | How much audio, covers, database and backups need, and what is free |
| [[Nodes and backups]] | Connect [nodes](nodes), set the server’s upload and storage limits, save the [backup key](backup#nodes) and check progress |
| [[Music folders]] | [Put folders into use](folders) and look for changes |
| [[Library of another server]] | [Merge two servers](merge-servers) |
| [[Sound analysis]] | [Analyzers](analyzer) and their progress |
| **yt-dlp** | Version of the part that reads YouTube, and when the last download worked |
| [[Cookies]] | Below |
| [[All imports]] | The downloads of all users, without private ones |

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
4. [[Settings → Admin → Cookies → Upload cookies.txt]]

Waiting downloads go on right away. If the check comes back after some weeks, export new ones.

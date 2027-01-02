---
title: Accounts and invites
description: The first account, more people, passwords and logins.
also: user, users, family, friends, multi user
---
## The first account {#first}
::also setup code, setup link, admin account, create admin, lost link

It becomes the **admin**. `setup.sh` creates it for you, or shows a link with a code in it. The code keeps strangers from being faster on a server that is already on the internet. Lost the link?

```sh
./setup.sh link
```

## Invite somebody {#invite}
::also invite a friend, add somebody, invite link, add user, create account, register, invite expired, qr code

Nobody gets in without an invite. As an admin:

- In the app: [[Settings → Admin → Users and invites → Create invite]]. Send the link, or let the other person scan the QR code.
- On the server: `./setup.sh invite`

Each link creates **one** account and is valid for **7 days**. [[Revoke]] ends it earlier. With Tailscale the other person needs to be in your tailnet first.

A username has 3 to 32 characters: letters, digits, `_`, `.` and `-`. A password has at least 10.

## Who sees what {#sharing}
::also permissions, rights, can others see my music, shared library, privacy between users

| Shared by everybody | Only yours |
|---|---|
| The library: songs, albums, artists | Likes, favorite albums, history, queue, radios |
| Details, covers and cuts of shared songs. A change counts for all | Your playlists, until you [share](playlists#share) them |
| | [Private songs](private) |
| | Your settings and devices |

Everybody may correct a shared song. Only the person who imported it and admins may delete it.

## Change your password {#password}
::also new password, change password

[[Settings → Account → Password]]. Every other login of yours ends, so you log in again on your other devices.

## Forgot a password {#forgot}
::also reset password, lost password, locked out, admin password lost

There is no "forgot password" link, because the server cannot send mails. As long as you are logged in somewhere, your music is safe there, but changing the password needs the old one. The honest way out: an admin deletes the account and sends a new invite. Shared songs stay; playlists, likes, history and private songs of the account are lost.

For the only admin account there is no way back. Create a second admin while you can.

## See and end logins {#sessions}
::also active sessions, log out everywhere, lost phone, stolen, sign out device

[[Settings → Account → Active sessions]] lists every browser and app that is logged in. [[Sign out]] ends one, for example on a lost phone. A login ends by itself after 30 days without use, and after 90 days in any case.

## Remove somebody {#remove}
::also delete user, delete account, make admin, change role

[[Settings → Admin → Users and invites]]. There you also turn a user into an admin and back. When you delete an account, its playlists, likes, history and private songs go with it. Songs it brought into the shared library stay, and from then on only admins can delete them. There is always at least one admin.

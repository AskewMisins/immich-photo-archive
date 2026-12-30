# Photo archive for Immich

**Puts every photo in your own Immich into folders by year and month, with a name you can read: date, time, place and camera. It takes no extra space, because they are the same files.**

![Keep it at home. Home network or VPN only. Never open to the internet. Use it at your own risk, there is no guarantee.](docs/safety.svg)

![The same six photos twice. On the left the way Immich keeps them, with names made of random letters and numbers. On the right in folders by year and month, with names like 2025-10-03 14.22 Bergen - Anna's iPhone](docs/guide/before-after.jpg)

[Why I made it](#why-i-made-it) · [Set it up](#set-it-up) · [What the names mean](#what-the-names-mean) · [Is it safe for my photos?](#is-it-safe-for-my-photos) · [What isn't tested](#what-isnt-tested)

> [!WARNING]
> **Keep your Immich at home.** Use it on your home network, or from outside through a VPN like Tailscale or WireGuard. If you open it to the internet anyway, that's at your own risk, and nobody can promise that it's safe.

## Why I made it

[Immich](https://immich.app) is like Google Photos, but on your own server. I like it a lot. But look at the folder where it keeps the photos, and every name is random letters and numbers. That works for Immich. It doesn't work for me.

I wanted to open a folder and see it straight away: October 2025, the 3rd, in Bergen, taken with this phone. Also in ten years, and also without Immich.

- **Find a photo without any app.** Just folders, on any computer.
- **No extra space.** Each photo gets a second name, not a copy.
- **The whole family together.** A photo that two people have in Immich comes once.
- **It follows Immich.** Correct a date or a place there, and the name follows the next time.

Immich has something like this built in, the **Storage Template**. That one renames Immich's own files, for each account apart. This program leaves Immich's files as they are and puts one archive for everybody next to them.

## Set it up

You need **Immich**, and **Python 3** on the same computer (I use 3.12, and it has to be 3.9 or newer). Nothing else has to be installed. It takes about ten minutes.

### 1. Get the program

Download it: the green button **Code** above, then **Download ZIP**, and unpack it. Or in a terminal:

```bash
git clone https://github.com/AskewMisins/immich-photo-archive
cd immich-photo-archive
```

### 2. Make a key in Immich

![The settings of Immich with two numbered outlines](docs/guide/1-keys.jpg)

1. Click your picture, then **Account Settings**, and open **API Keys**.
2. Click **New API Key**.

![The window New API Key with four numbered outlines](docs/guide/2-key.jpg)

1. Give it a name, like "Photo archive".
2. Type `asset.read` in the search box.
3. Tick only **asset.read**. This key can look at your photo list, and it can't change or delete anything.
4. Click **Create**, and copy the long text. Immich only shows it once.

Do you want somebody else's photos in there too? Then they make a key in their own account.

### 3. Fill in the settings

Make a copy of `settings.example.ini`, call it `settings.ini`, and fill it in:

```ini
[immich]
address = http://192.168.1.20:2283

[people]
Anna = the long text from step 2
Tom = the long text from Tom's account

[folders]
photos = /srv/immich/library
archive = /srv/photo-archive

[names]
time_zone = Europe/Oslo
home_country = Norway
```

- **photos** is Immich's own folder. It's called `UPLOAD_LOCATION` in the `.env` file of your Immich.
- **archive** is a new, empty folder **on the same drive**, but not inside Immich's folder.
- **home_country**: photos from there only get the name of the town. All others get the country too.

### 4. Look first

```bash
sudo python3 archive_photos.py --look
```

This changes nothing. It counts your photos and shows a few of the names:

```text
14 photos and videos
  2023                2
  2024                3
  2025                7
  2026                2

14 are new. For example:
  2023/06 June/2023-06-24 21.40 Tromsø - Anna's iPhone.jpg
  2024/08 August/2024-08-11 18.05 Barcelona, Spain - Canon EOS R6.jpg
```

It needs `sudo` because Immich's files usually belong to the administrator. If yours belong to you, leave it out.

### 5. Make the archive

```bash
sudo python3 archive_photos.py
```

Run it again whenever you like. It only does what's new. If it gets stopped halfway, it goes on from there.

**Every night by itself:** the two files in [`examples`](examples) do that on Linux. How to use them is written at the top of `photo-archive.service`.

**Is everything there?** `sudo python3 archive_photos.py --check` compares the whole archive with Immich and changes nothing.

## What the names mean

| Name | What it tells you |
|---|---|
| `2025-10-03 14.22 Bergen - Canon EOS R6.jpg` | Date, time, place and camera |
| `2024-08-11 18.05 Barcelona, Spain - …` | Not in your home country, so the country is there too |
| `2025-10-03 14.22 Bergen - Anna's iPhone (2).jpg` | The second one in that minute |
| `2025-10-03 - WhatsApp.jpg` | Somebody sent it. The date comes from the file name, and there's no time in it |
| `2026-05-01 date unsure.jpg` | The file doesn't say when it was taken. This is the date Immich has |

- **Your own names for cameras.** Write `SM-S918B = Samsung S23 Ultra` under `[cameras]` in the settings.
- **RAW and JPG** of the same shot get the same number.
- **Screenshots** have a folder of their own in each month.
- **The place** comes from Immich. No place in the photo means no place in the name.

## Is it safe for my photos?

**It never deletes a photo from Immich and never changes one.** The key can only look, and the program only adds names.

A photo in the archive is a second name for the same file (a *hard link*). That has three consequences:

> [!IMPORTANT]
> **Don't edit photos inside the archive.** It's the same file, so Immich's photo changes too. Copy it somewhere else first. Do you share the folder on your network? Then make it read-only.

> [!CAUTION]
> **This is not a backup.** Both names are on the same drive. If that drive dies, both are gone. Keep a copy on another drive.

- **Deleted a photo in Immich?** The archive keeps it, in the folder **Deleted in Immich**. The space only comes free when you delete it there too.

It also stops, and changes nothing, when something looks wrong: the drive isn't there, the archive folder has other things in it, or many photos are suddenly gone.

The program talks to your Immich and to nothing else. Your address and key stay in `settings.ini` on your own computer. For an address on the internet it wants `https://`, because otherwise others could read your key on the way.

## It doesn't work?

| What it says | What to do |
|---|---|
| Immich doesn't answer | Open the address from `settings.ini` in the browser. Does it open there? |
| The key may not do this | Make a new key, and tick **asset.read** (step 2) |
| I can't find the photos | `photos` has to be the folder that's called `UPLOAD_LOCATION` in the `.env` of your Immich |
| The archive is on another drive | Choose a folder on the same drive. Or write `copy = yes` in the settings, and then it takes as much space again |
| Many photos are suddenly gone | Did you delete them? Then run it once with `--yes-they-are-gone` |
| Photos are left out | They're in an *external library*. Those already have your own folders and names |

## What isn't tested

- **Only Immich 3.4.** A newer or older one can answer differently.
- **Only Linux, with Immich in Docker.** Windows and Mac aren't tried.
- **This version ran on a test Immich with 15 made-up photos.** At home I use my own older version of it, with many thousands of photos. The rules for the names come from there, but this one asks Immich in a different way. So look first.
- **Live Photos:** the photo is there, the short film that belongs to it isn't.
- **The locked folder and the bin** are left out on purpose.

## What's coming

This project isn't abandoned. The version I use at home runs every day, and this is what I want next.

- **Your own order of the name,** for example the place first.
- **Names of the months in other languages.**
- **Albums as folders.**

What changed so far is in the [list of changes](CHANGELOG.md).

## Can I help?

**Ideas and bug reports: yes, please.** [Open an issue](https://github.com/AskewMisins/immich-photo-archive/issues) and write what it said. Take out names and places you don't want to share. Found a weak spot? [Tell me in private](SECURITY.md).

**Code: not for now.** This works with people's family photos. I don't want to answer for something a stranger hid in it, so I don't take code from others. That's no judgement about you.

**Want to do it your own way?** Go ahead. Make your own copy, change it and share it.

## For programmers

| Part | What it is |
|---|---|
| `archive_photos.py` | The command |
| `photo_archive/immich.py` | Asks Immich for the list of photos |
| `photo_archive/names.py` | Makes the folder and the name |
| `photo_archive/archive.py` | Puts the files in their place |
| `photo_archive/settings.py` | Reads the settings |

- **Test the rules:** `python3 -m unittest discover tests`
- **Test everything:** `tests/try_it.py`, with an **empty** Immich. The first lines of the file say how. Never use that on your own Immich.

## How it was made

I'm not a programmer. The idea is mine: which folders, what the names should look like, and that it may not take extra space. [Claude](https://claude.com/claude-code) wrote the code.

## Free to use

[MIT licence](LICENSE): use it, change it, share it.

This isn't an official Immich project. Immich belongs to the [people who make it](https://github.com/immich-app/immich).

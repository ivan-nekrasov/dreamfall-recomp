# Dreamfall: The Longest Journey for Mac

A native macOS port of *Dreamfall: The Longest Journey* (Funcom, 2006) for Apple silicon Macs, M1 and later, with Metal graphics. No Wine, no Rosetta, no emulator: the game's own code is translated into a Mac program, on your Mac, from your own copy.

| ![The Realm of the Guardian](docs/screenshots/guardians_realm.jpg) | ![Dark People's City](docs/screenshots/harbour.jpg) |
|---|---|
| ![An airship over the clouds](docs/screenshots/airship.jpg) | ![The reception at JIVA](docs/screenshots/jiva.jpg) |

## Play

1. **Download** `Dreamfall-….dmg` from [Releases](https://github.com/ivan-nekrasov/dreamfall-recomp/releases), open it and start Dreamfall. It offers to move itself to Applications.
2. **Drop your GOG installer** on the window: `setup_dreamfall_….exe`, with its `.bin` file beside it. A folder with the installed game works too. The window says what will happen before it starts, and shows every step.
3. **Play.** The game is unpacked, translated and built once, in a few minutes. Afterwards the installer can go.

You need a Mac with Apple silicon, macOS 13 or later, about 10 GB of free space, and the [GOG version](https://www.gog.com/en/game/dreamfall_the_longest_journey) of the game (1.0, 18470). Steam and disc versions are not supported yet.

> [!NOTE]
> **macOS will say it cannot check the app**, because it is not registered with Apple. Open it once, close the message, then choose *System Settings → Privacy & Security → Open Anyway*. The [source](#build-from-source) is all here if you would rather build it yourself.

The app contains no part of the game. It downloads nothing, sends nothing and works without the internet. Your installer is only read.

## What you get

- **Your display, used fully.** Native resolution up to 120 Hz, HDR where the screen has it, the whole panel around the notch, true proportions on 16:10 and ultrawide.
- **A cleaner picture.** Smooth leaves, hair and fences (per-sample alpha testing under 4× MSAA), no banding in fog and night skies (16-bit float targets), 16× anisotropic filtering, render scale from 0.5× to 2×.
- **The original, one switch away.** Press **F10** in the game. *Improved picture* off gives the exact look of 2006.
- **Controllers** just work: Xbox, DualSense, Switch Pro.

## Status

Early but playable. Played on an M4 Pro: the opening, Casablanca, combat in the Northlands forest, saving and loading, and visits to later places. **Nobody has finished the game on it yet.** Reports from other Macs are very welcome, and so are problems: [open an issue](https://github.com/ivan-nekrasov/dreamfall-recomp/issues) with your Mac model, macOS version and `last-run.log`.

Everything the app keeps is in `~/Library/Application Support/DreamfallRecomp`: `saves`, `prefs.dat`, `last-run.log`, the game's files (`game`) and its built code (`bin`). To see it, change the language, put in another copy of the game or remove it all, choose *Game Files…* in the app's menu (⌘I), or hold ⌥ while opening the app: it goes to the Trash, and your saves can stay. If the app is already gone, press ⇧⌘G in the Finder, enter that path and delete the folder.

- **Which languages?** Those of your copy; GOG's has English, German and Norwegian. The app takes your Mac's language if it is there, otherwise English, and asks before the first game.
- **Something failed while the game was being built?** *Copy Details* on that page puts a report on the clipboard.
- **Options are not kept?** Like the original, the game saves them only when you leave Options through *Exit* and answer *Yes*.
- **After an update** the app may build the game again by itself, from the files it already has.

## How it works

```
your dreamfall.exe ──► x86 decoded by address manifests ──► C ──► ARM64 library ─┐
your Miles and MSVC DLLs ──► relocated, the same way ────────────────────────────┤
                                                                                 ▼
          Dreamfall.app: Win32, Direct3D 9 → Metal, sound, video, input ◄── loads it
```

- **Static recompilation.** The 28,557 functions of the game and its nine libraries become C, then native code, before the game ever runs. `manifest/` holds function addresses and checksums, nothing of the game.
- **Everything needed is inside the app:** the translator, a C compiler ([Zig](https://ziglang.org)'s), an unpacker ([innoextract](https://constexpr.org/innoextract/)). No Xcode, Homebrew or Python to install. On an M4 Pro the code takes about 70 seconds to build.
- **One structure between the app and the game's code**, named by a hash of the translator, its inputs and that structure. The app never opens code made for another version of itself; it builds again.
- **98 Direct3D 9 shaders** in assembly, compiled to Metal, and MSVC 7.1 exceptions unwound across translated frames.

[NOTES.md](NOTES.md) has the engineering notes: the Shark 3D engine, shaders, exceptions, HDR and how things were verified.

## Build from source

```sh
git clone https://github.com/ivan-nekrasov/dreamfall-recomp.git
cd dreamfall-recomp
./build.sh --install ~/Downloads/setup_dreamfall_….exe
```

That builds the app and the game in the terminal and puts Dreamfall into Applications. Without `--install` you get only `dist/Dreamfall.app`, which asks for the installer in its window.

You need Xcode or its Command Line Tools and Python 3.11.4 or newer. [NOTES.md](NOTES.md) says how to run each step by itself.

## Credits and rights

An unofficial, non-commercial fan project, not affiliated with or endorsed by Funcom. *Dreamfall: The Longest Journey* and its content belong to their owners. Bring your own copy.

The code is under the [MIT License](LICENSE). It is built on [recomp-kit](https://github.com/veritr1x/recomp-kit), with work from [nfs-carbon-mac](https://github.com/vasist15-source/nfs-carbon-mac) (both MIT). It uses FFmpeg (LGPL 2.1+, as replaceable libraries) and SDL3 (zlib); the tools inside the app are listed in [kit/builder/NOTICES.md](kit/builder/NOTICES.md). See [docs/LEGAL.md](docs/LEGAL.md).

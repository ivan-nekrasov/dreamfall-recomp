# Dreamfall: The Longest Journey — Native macOS Port

[![Platform](https://img.shields.io/badge/macOS-Apple%20Silicon%20(ARM64)-black?logo=apple)](https://github.com)
[![Renderer](https://img.shields.io/badge/Graphics-Metal%20(D3D9%20%E2%86%92%20MSL)-blue)](https://developer.apple.com/metal/)
[![Game Version](https://img.shields.io/badge/Game-GOG%201.0%20(18470)-purple)](https://www.gog.com/en/game/dreamfall_the_longest_journey)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

A native Apple Silicon macOS port of ***Dreamfall: The Longest Journey*** (Funcom, 2006), built by **static recompilation** (`x86 → C → ARM64`) with a native **Metal** graphics backend.

**No emulator. No Wine. No Rosetta 2.**

> [!IMPORTANT]
> **Bring your own game.** This repository contains **no copyrighted game files** — no executable, DLLs, artwork, audio, video, or translated code. Everything is translated and compiled locally on your Mac from your own legally purchased **GOG 1.0 (18470)** copy of the game.

---

## Screenshots

Captured natively on Apple Silicon (Metal renderer, 4× MSAA, `RGBA16Float`, per-sample foliage AA, 16× anisotropic filtering):

| | |
|---|---|
| ![The Realm of the Guardian](docs/screenshots/guardians_realm.jpg)<br>*The Realm of the Guardian — `RGBA16Float` sky gradients & per-sample foliage AA* | ![Dark People's City Harbour](docs/screenshots/harbour.jpg)<br>*Dark People's City — water reflections & anti-aliased branches* |
| ![The Winter](docs/screenshots/winter.jpg)<br>*The Winter — native widescreen proportions & crisp shadows* | ![Casablanca](docs/screenshots/casablanca.jpg)<br>*Casablanca, 2219 — sunlit Stark skyline & native FFmpeg in-world video* |

---

## Features

- **Native ARM64 & Metal:** Direct3D 9 → Metal renderer covering Dreamfall's rendering path, with all 98 original D3D9 assembly shaders compiled directly to Metal and cached between launches for smooth level transitions.
- **Adaptive display support:** Automatically adapts to your display's physical resolution (MacBook Air, MacBook Pro with notch, iMac, Studio Display, external 16:9 / 21:9 monitors), refresh rate (60 Hz or 120 Hz ProMotion), and dynamic range (HDR or SDR). *(Tested on Apple M4 Pro; reports from M1/M2/M3 Macs welcome.)*
- **Live Graphics Enhancements (`F10` menu):**
  - **True proportions:** Fixes camera stretching on non-16:9 screens (including MacBook 16:10 / notched panels and ultrawides).
  - **Smooth leaves & grass:** Per-sample MSAA alpha testing for crisp foliage, branches, hair, and fences.
  - **Fine colour gradients (`RGBA16Float`):** Removes 8-bit banding in fog, night skies, and soft glows.
  - **Adaptive HDR:** Uses the engine's real >1.0 lighting values for fire, lamps, sunlight, and magic on HDR/EDR Mac displays while preserving exact original colours; automatically stays in SDR on standard displays.
  - **16× anisotropic filtering**, **Render scale** (0.5×–2×, downscaling for entry-level Macs or supersampling for extra sharpness), optional **MetalFX** movie upscaling, and **Exact sRGB** colour mode.
  - **Instant Original toggle:** Switching *Improved picture* off in `F10` reverts immediately to the unenhanced 2006 look.
- **Native Audio, Video & Controls:** The game's own Miles Sound System (recompiled locally), bundled FFmpeg Bink video decoding, lag-free hardware mouse with proper focus handling, and out-of-the-box Xbox / DualSense / Switch Pro controller support.
- **Fast, Ghidra-Free Build:** Includes clean, address-only function boundary manifests (`manifest/*.tsv` — hex address intervals only, zero game bytes), so `./setup.sh` disassembles your executable locally with Capstone in ~15 seconds. **No Ghidra or Java/JDK required.**

---

## Requirements

| Requirement | Details |
|---|---|
| **Mac** | Apple Silicon (ARM64) |
| **macOS** | macOS 13 (Ventura) or newer |
| **Build tools** | Xcode Command Line Tools (`xcode-select --install`), Python 3.11+ (`brew install python@3.11`), and internet access for the first build (downloads Python tools, FFmpeg 7.1.1, SDL3, and glslang) |
| **Game copy** | *Dreamfall: The Longest Journey* — **GOG 1.0 (18470)** Windows installation |

Expected `dreamfall.exe` SHA-256:
```text
ad646a5ce390553e52025a0745ef2df27badaedb5defd34b2a0241c07bd6d063
```
*(Steam and retail CD executables are not supported yet.)*

---

## Quick Start

### 1. Unpack your GOG copy on macOS *(skip if you already have the installed folder)*

GOG provides a Windows installer (`.exe` + `.bin` files). You can extract it directly on your Mac with [innoextract](https://constexpr.org/innoextract/):

```sh
brew install innoextract
innoextract -d "$HOME/Games/Dreamfall" "/path/to/setup_dreamfall_the_longest_journey_1.0_(18470).exe"
```

This unpacks the game into `~/Games/Dreamfall/app` (or you can copy an already-installed GOG folder from Windows / Heroic).

### 2. Build & install (one command)

```sh
git clone https://github.com/ivan-nekrasov/dreamfall-recomp.git
cd dreamfall-recomp
./setup.sh "$HOME/Games/Dreamfall/app"
```

### What `./setup.sh` does
1. Verifies your environment (Apple Silicon, Xcode CLT, Python) and checks the SHA-256 of your `dreamfall.exe`.
2. Creates a local `.venv` with `capstone`, `pefile`, `cmake`, and `ninja`.
3. Relocates the runtime DLLs locally (`tools/rebase_pe.py --verify`) and disassembles all 10 modules from `manifest/*.tsv` using Capstone (~15 seconds).
4. Translates `x86 → C → ARM64` and builds `DreamfallRecomp.app` (downloads and builds FFmpeg 7.1.1 as bundled `Contents/Frameworks` dylibs, plus static SDL3 & glslang).
5. Generates the app icon from your own game files and installs **`~/Applications/Dreamfall.app`**.

**Measured build time (Apple M4 Pro):** ~2 min 50 s for disassembly (15 s) + translation + ARM64 build + app install *(add ~2–3 min on the very first run while CMake downloads and builds FFmpeg 7.1.1, SDL3, and glslang)*.

> [!NOTE]
> **Keep this repository folder and your GOG game folder in place after installation.** `~/Applications/Dreamfall.app` reads your game assets from `original/` and the locally rebased runtime DLLs from `analysis/rebased/`. If you move either folder later, simply re-run `./setup.sh "/new/path/to/Dreamfall"`.

> **Tip:** If you already copied or symlinked your GOG game folder to `original/`, simply run `./setup.sh` with no arguments.

---

## Playing, Controls & `F10` Settings

- **Launch:** Open **`~/Applications/Dreamfall.app`** from Finder / Spotlight (or run `tools/run_app.sh 0` from the repository).
- **Port Settings Menu:** Press **`F10`** at any time in-game to change settings live:

| Setting | Default | Description |
|---|---|---|
| **Improved picture** | On | Master toggle — turn off to compare with the exact original look |
| **True proportions** | On | Matches camera aspect ratio to your display (requires in-game Aspect = Automatic) |
| **Smooth leaves and grass** | On | Per-sample MSAA for alpha-tested foliage, hair, and fences (requires in-game AA) |
| **Fine colour gradients** | On | 16-bit float render targets to eliminate banding (required for HDR) |
| **HDR & HDR brightness** | On / 50 | Highlights past SDR white on EDR/HDR displays (auto-disabled on SDR monitors) |
| **World filtering** | 16× | Anisotropic filtering on world textures |
| **Colours** | Display | Switch between native display gamut and exact sRGB |
| **Sharper movies** | Off | MetalFX spatial upscaling for Bink cutscenes |
| **Render scale** | 1× | Resolution scaling (`0.5×`, `0.75×`, `1×`, `1.25×`, `1.5×`, `2×`) — lower for higher FPS on entry-level Macs, higher for supersampling |

- **Saves, Settings & Logs:** Stored in `~/Library/Application Support/DreamfallRecomp` (`saves/`, `prefs.dat`, `shaders/`, `last-run.log`).
- **Controllers:** Xbox, DualSense, and Switch Pro controllers work natively via SDL3.
- **Note on in-game options:** Like the original Windows game, Dreamfall writes its own `prefs.dat` only when you leave Options via **Exit → Yes (save changes)**.

---

## How It Works

| Component | Implementation |
|---|---|
| `dreamfall.exe` | Statically translated `x86 → C → ARM64`, including MSVC 7.1 C++ EH / SEH frames |
| `msvcr71.dll`, `msvcp71.dll`, Miles (`mss32.dll`, `*.asi`, `*.flt`) | Relocated and translated locally from your own GOG installation |
| Direct3D 9 & 98 D3D9 assembly shaders | Native Metal renderer (`RGBA16Float`, 4× MSAA, EDR HDR, shader disk cache) |
| Bink videos (`.bik`) | Decoded natively by bundled FFmpeg 7.1.1 |
| Win32, DirectSound, DirectInput | Native macOS / SDL3 compatibility layer in `kit/` |

For deep technical notes (Shark 3D internals, shader translation, MSVC 7.1 exception handling, HDR math, and Metal verification), see [NOTES.md](NOTES.md).

---

## Status & Roadmap

- **Current status (`v0.1.0` — Early Playable Release):** Tested on Apple M4 Pro (`3024×1964`, up to 120 FPS). Opening videos, menus, subtitles, saving/loading with thumbnails, audio, gamepad, early Casablanca chapters, Northlands forest combat, and spot-checked scenes (The Winter, Guardian's Realm, Dark People's City, Marcuria) work natively.
- **Not yet verified:** A complete start-to-credits playthrough and testing across other Apple Silicon models (M1/M2/M3, MacBook Air, 60 Hz & external monitors). Reports from other Macs are very welcome!
- **Planned:** Steam executable support.

If you run into a crash or graphical issue, please open a GitHub Issue and attach the log (`~/Library/Application Support/DreamfallRecomp/last-run.log` for Finder launches, or `logs/run/app.log` for `tools/run_app.sh`) along with your Mac model and macOS version. *(Tip: logs may include local folder paths, so feel free to redact your username before uploading.)*

---

## Troubleshooting

- **"Unsupported dreamfall.exe" SHA-256 error:** Only the GOG 1.0 (18470) Windows release is supported right now. Verify you pointed `./setup.sh` at an unmodified GOG installation.
- **"Xcode Command Line Tools are required":** Run `xcode-select --install`, wait for it to finish, then re-run `./setup.sh`.
- **No HDR on MacBook Air / external monitor:** Expected — HDR activates automatically only when macOS reports EDR headroom (`> 1.05`). On SDR displays the game renders cleanly in SDR.
- **Updating after `git pull`:** Re-run `./setup.sh` (it reuses `.venv`, FFmpeg, and SDL3, so rebuilds are fast).

### For Developers: Regenerating `manifest/*.tsv`

End users never need Ghidra. Developers who re-run Ghidra 12.1.3 analysis can refresh the address manifests with:

```sh
.venv/bin/python tools/analyze.py --ghidra-home /path/to/ghidra_12.1.3_PUBLIC
.venv/bin/python tools/export_manifest.py
```

---

## Credits & Legal

This is an unofficial, non-commercial fan project and is not affiliated with or endorsed by Funcom. *Dreamfall: The Longest Journey* and all associated trademarks and assets belong to their respective owners.

- Repository code is licensed under the [MIT License](LICENSE).
- Built on [recomp-kit](https://github.com/veritr1x/recomp-kit) (MIT) with improvements from [nfs-carbon-mac](https://github.com/vasist15-source/nfs-carbon-mac) (MIT).
- Dynamically links FFmpeg 7.1.1 (LGPL 2.1+) and statically links SDL3 (zlib). See [docs/LEGAL.md](docs/LEGAL.md) for full notices.

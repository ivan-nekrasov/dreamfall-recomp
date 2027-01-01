# Rights and licences (not legal advice)

## The game
- GOG User Agreement as bundled with the owner's installer: section 2.1 licenses GOG content for personal use. Its
  item (b) on GOG content says that modifying, reverse engineering, decompiling or making derivative works "depends
  on what the GOG content rights holder allows you to do", and that GOG cannot grant such rights.
- No separate game EULA was seen among the installer's files, and a text search of readme.rtf and the two manuals
  found no such clause. That is not a permission.
- Not checked: the current agreement on GOG's site (it refuses automated access) and the terms of the 2006 disc.
- This repository contains **no game files, game assets, game binaries, or translated game code**. End users supply their own legally
  purchased copy of the game, and all translation/compilation runs locally on their machine.
- `manifest/*.tsv` contains only numeric function address intervals and expected executable SHA-256 checksums (no game
  bytes, opcodes, strings, or decompiled code).

## Toolkit
- recomp-kit: MIT, (c) 2026 veritr1x. Keep kit/LICENSE and kit/NOTICE.
- nfs-carbon-mac: MIT, (c) 2026 vasist15-source. Its kit changes, tools/analyze.py, kit/builder/rebase.py and
  globals.toml are used here with changes; licence in docs/LICENSE-nfs-carbon-mac.txt.
- FFmpeg 7.1.1: LGPL 2.1 or later, linked dynamically (bundled in `Contents/Frameworks`). SDL3: zlib, linked statically.
- The programs the app builds the game with: kit/builder/NOTICES.md.

## Third-party libraries of the game
- Miles and Bink (RAD) and MSVCR71/MSVCP71 (Microsoft) have their own rights holders; the terms for these versions
  were not checked. Miles and the Microsoft runtime are translated locally from the owner's copy. Bink is not: video
  is decoded by FFmpeg.

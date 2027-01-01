# Tools inside the app

The app builds the game on the player's Mac with these separate programs, in
`Contents/Resources/builder/tools`. The texts of their licences are beside this file.

| Tool | Version | Licence | Used for |
|---|---|---|---|
| [CPython](https://www.python.org), from [python-build-standalone](https://github.com/astral-sh/python-build-standalone) 20261215 | 3.13.18 | PSF-2.0 (`tools/python/lib/python3.13/LICENSE.txt`) | running the builder and the translator |
| Libraries inside that Python: OpenSSL 3.5, libffi, Expat, bzip2, SQLite, mpdecimal, zlib-ng, Zstandard, liblzma, libuuid, libedit | | `python-*.txt` | |
| [Capstone](https://www.capstone-engine.org) | 5.0.9 | BSD-3-Clause (in its package) | decoding x86 |
| [pefile](https://github.com/erocarrera/pefile) | 2024.8.26 | MIT (in its package) | reading Windows executables |
| [Zig](https://ziglang.org) | 0.16.0 | MIT (`tools/zig/LICENSE`) | compiling the translation, as `zig cc` |
| LLVM, Clang and LLD inside Zig | | Apache-2.0 with the LLVM exception | |
| Apple's open-source headers inside Zig | | APSL-2.0 | |
| [innoextract](https://constexpr.org/innoextract/) | 1.10-dev, commit 6e9e34e | zlib (`innoextract.txt`) | unpacking the GOG installer |
| [Boost](https://www.boost.org) 1.93 and [liblzma](https://tukaani.org/xz/) 5.8.5, linked into innoextract | | BSL-1.0, 0BSD | |

Changes: innoextract carries upstream pull request 199 (building with current
Boost). Python goes without tkinter, tests, IDLE, pip and other parts the
builder does not use; Zig without its files for other systems. Everything is
fetched and checked by `kit/builder/toolchain.py` in the source repository,
which names every address and SHA-256.

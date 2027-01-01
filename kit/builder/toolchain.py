#!/usr/bin/env python3
"""Gather what the app needs to build a game on a Mac that has no developer tools.

    toolchain.py <out>       # about 100 MB of downloads, kept in <out>/../toolchain-downloads

  <out>/python       python-build-standalone, with capstone and pefile
  <out>/zig          the Zig compiler as a C compiler, without the systems it can also target
  <out>/innoextract  linked statically, for macOS 13

Everything is pinned by SHA-256. Runs where the app is built (a developer's
Mac or CI), never on a player's."""

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile

MACOS = "13.0"
GITHUB = "https://github.com/"
DOWNLOADS = {
    "python.tar.gz": (GITHUB + "astral-sh/python-build-standalone/releases/download/20261215/"
                      "cpython-3.13.18%2B20261215-aarch64-apple-darwin-install_only_stripped.tar.gz",
                      "d48c41b0e03bb060c3a87e18b00e4b1947671fb0286fa6c9066e1637f40c82c8"),
    # 0.16 is the last to run on macOS 13 and 14; its C compiler is all that is used.
    "zig.tar.xz": ("https://ziglang.org/download/0.16.0/zig-aarch64-macos-0.16.0.tar.xz",
                   "b23d70deaa879b5c2d486ed3316f7eaa53e84acf6fc9cc747de152450d401489"),
    # The development version: it reads the Inno Setup 6 installers that 1.9 of 2020 does not.
    "innoextract.tar.gz": (GITHUB + "dscharrer/innoextract/archive/6e9e34ed0876014fdb46e684103ef8c3605e382e.tar.gz",
                           "4d885b27e452dcb137a9d97736b19478447f172bcfed1aa98d80138e9a4c08ae"),
    "innoextract.patch": (GITHUB + "dscharrer/innoextract/commit/882796e0e9b134b02deeaae4bbfe92920adb6fe2.patch"
                          "?full_index=1",  # for current Boost, as Homebrew applies it
                          "d5af3e86eb2b74bff559885440d330678e5dbb028ce165bb836ddb14224af201"),
    "boost.tar.xz": (GITHUB + "boostorg/boost/releases/download/boost-1.93.0/boost-1.93.0-cmake.tar.xz",
                     "86e28244650fe9204838a7e74fd08e3a31ba4913cafe9cd9e4da30fa192646e5"),
    "xz.tar.xz": (GITHUB + "tukaani-project/xz/releases/download/v5.8.5/xz-5.8.5.tar.xz",
                  "753b33d20371fc0765e202763ef7771000b255fcb0b73951cf8c2baa86be47d2"),
    "capstone.whl": ("https://files.pythonhosted.org/packages/42/9a/4eecfbc94961cda70301fd13de69042be1943bee456e37bc1369840601b1/"
                     "capstone-5.0.9-py3-none-macosx_11_0_arm64.whl",
                     "fc269c5082e17d7f9f265cd6980e2fdc6ab572df913951d76db0357e06b8001d"),
    "pefile.whl": ("https://files.pythonhosted.org/packages/54/16/12b82f791c7f50ddec566873d5bdd245baa1491bac11d15ffb98aecc8f8b/"
                   "pefile-2024.8.26-py3-none-any.whl",
                   "76f8b485dcd3b1bb8166f1128d395fa3d87af26360c2358fb75b80019b957c6f"),
}
# What `zig cc -target aarch64-macos` reads of Zig's lib folder.
ZIG_LIB = ("compiler", "compiler_rt", "include", "std", "libc/darwin", "libc/include/any-darwin-any")
# Parts of Python the builder never imports.
PYTHON_CUT = ("include", "share", "lib/pkgconfig", "lib/itcl*", "lib/tcl*", "lib/tk*", "lib/libtcl*", "lib/libtk*",
              "lib/thread*", "lib/libpython*", "lib/python3.13/ensurepip", "lib/python3.13/idlelib", "lib/python3.13/tkinter",
              "lib/python3.13/turtle*", "lib/python3.13/test", "lib/python3.13/pydoc_data", "lib/python3.13/lib2to3",
              "lib/python3.13/config-3.13-darwin", "lib/python3.13/lib-dynload/_tkinter*", "lib/python3.13/lib-dynload/_curses*",
              "lib/python3.13/lib-dynload/_codecs_*", "lib/python3.13/lib-dynload/_test*",
              "lib/python3.13/site-packages/pip*")


def fetch(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, (url, sha256) in DOWNLOADS.items():
        path = folder / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != sha256:
            print("Downloading", name, flush=True)
            with urllib.request.urlopen(url) as reply, path.open("wb") as out:
                shutil.copyfileobj(reply, out)
            if hashlib.sha256(path.read_bytes()).hexdigest() != sha256:
                path.unlink()
                raise SystemExit("%s is not the pinned file: %s" % (name, url))


def unpack(archive, out):
    """Unpack an archive without its single top folder."""
    whole = out.with_name(out.name + ".unpacked")
    shutil.rmtree(whole, ignore_errors=True)
    with tarfile.open(archive) as tar:
        tar.extractall(whole, filter="tar")
    top, = whole.iterdir()
    top.rename(out)
    whole.rmdir()


def run(*command, **options):
    subprocess.run([str(c) for c in command], check=True, **options)


def python(downloads, out):
    unpack(downloads / "python.tar.gz", out)
    packages = out / "lib/python3.13/site-packages"
    for wheel in downloads.glob("*.whl"):
        with zipfile.ZipFile(wheel) as archive:
            archive.extractall(packages)
    shutil.rmtree(packages / "capstone/include", ignore_errors=True)
    for static in (packages / "capstone").rglob("*.a"):
        static.unlink()
    for pattern in PYTHON_CUT:
        for path in out.glob(pattern):
            shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink()
    for script in (out / "bin").iterdir():  # one interpreter, no scripts with this folder's path in them
        if script.name != "python3.13":
            script.unlink()
    (out / "bin/python3.13").rename(out / "bin/python3")
    # Compiled now: the finished app is sealed and cannot be written to.
    run(out / "bin/python3", "-m", "compileall", "-q", "-j", "0", "--invalidation-mode", "unchecked-hash",
        "-s", out, out / "lib/python3.13")


def zig(downloads, out):
    whole = out.with_name("zig-whole")
    unpack(downloads / "zig.tar.xz", whole)
    (out / "lib/libc/include").mkdir(parents=True)
    shutil.copy(whole / "zig", out / "zig")
    shutil.copy(whole / "LICENSE", out / "LICENSE")
    for name in ZIG_LIB:
        if (whole / "lib" / name).is_dir():  # versions differ in how they divide it
            shutil.copytree(whole / "lib" / name, out / "lib" / name)
    for source in (whole / "lib").glob("*.zig"):
        shutil.copy(source, out / "lib")
    shutil.rmtree(whole)


def innoextract(downloads, out):
    work = out.with_name("innoextract-build")
    work.mkdir()
    for name in ("xz", "boost", "innoextract"):
        unpack(next(downloads.glob(name + ".tar.*")), work / name)
    run("patch", "-p1", "--quiet", "-i", downloads / "innoextract.patch", cwd=work / "innoextract")
    prefix = work / "prefix"
    common = ["-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_OSX_DEPLOYMENT_TARGET=" + MACOS,
              "-DCMAKE_PREFIX_PATH=%s" % prefix, "-DCMAKE_INSTALL_PREFIX=%s" % prefix, "-DBUILD_SHARED_LIBS=OFF",
              "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/usr/local"]

    def build(name, *options, install=True):
        run("cmake", "-S", work / name, "-B", work / name / "b", *common, *options, stdout=subprocess.DEVNULL)
        run("cmake", "--build", work / name / "b", *(["--target", "install"] if install else []),
            stdout=subprocess.DEVNULL)

    build("xz", "-DXZ_NLS=OFF", "-DBUILD_TESTING=OFF", "-DXZ_TOOL_XZ=OFF", "-DXZ_TOOL_XZDEC=OFF",
          "-DXZ_TOOL_LZMADEC=OFF", "-DXZ_TOOL_LZMAINFO=OFF", "-DXZ_TOOL_SCRIPTS=OFF", "-DXZ_DOC=OFF")
    build("boost", "-DBOOST_INCLUDE_LIBRARIES=iostreams;filesystem;date_time;program_options;foreach;format;"
          "integer;lexical_cast;ptr_container;range;smart_ptr;static_assert;typeof;unordered;utility",
          "-DBOOST_IOSTREAMS_ENABLE_ZLIB=ON", "-DBOOST_IOSTREAMS_ENABLE_BZIP2=ON", "-DBOOST_IOSTREAMS_ENABLE_LZMA=OFF",
          "-DBOOST_IOSTREAMS_ENABLE_ZSTD=OFF")
    build("innoextract", "-DUSE_STATIC_LIBS=OFF", "-DBoost_USE_STATIC_LIBS=ON", "-DLZMA_USE_STATIC_LIBS=ON",
          install=False)
    shutil.copy(work / "innoextract/b/innoextract", out)
    shutil.copy(work / "innoextract/LICENSE", out.with_name("innoextract-LICENSE"))
    run("strip", out)
    shutil.rmtree(work)


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    out = Path(sys.argv[1]).absolute()
    stamp = out / "stamp"
    wanted = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if stamp.is_file() and stamp.read_text() == wanted:
        print("Toolchain ready in %s" % out)
        return
    downloads = out.with_name(out.name + "-downloads")
    fetch(downloads)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for part in (python, zig, innoextract):
        print("Preparing", part.__name__, flush=True)
        part(downloads, out / part.__name__)
    stamp.write_text(wanted)
    print("Toolchain ready in %s" % out)


if __name__ == "__main__":
    main()

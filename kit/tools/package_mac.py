#!/usr/bin/env python3
"""Make the app a player downloads: the engine, the builder and its tools, in a disk image.

    kit/tools/package_mac.py --game-dir <game> --toolchain <build/toolchain> --out <dist>

Run after tools/build.py --target app. Nothing of the game goes in: the
builder makes it from the player's copy (builder/build_game.py).

Signed ad hoc, or with $CODESIGN_IDENTITY for a Developer ID; with
$NOTARY_PROFILE (xcrun notarytool store-credentials) the image is notarized."""

import argparse
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys

KIT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(KIT / "tools"), str(KIT / "tools/recomp")]
import build_id  # noqa: E402
import game_config  # noqa: E402

BUILDER = ("builder/build_game.py", "builder/compiler.py", "builder/listings.py", "builder/rebase.py",
           "tools/game_config.py", "tools/recomp/build_id.py")
# The parts of kit/third_party that are linked into the app.
LINKED = ("lua", "minimp3", "miniz", "stb", "tsf", "volk", "opensans")
# The app loads a library that was signed on the player's Mac.
ENTITLEMENTS = {"com.apple.security.cs.disable-library-validation": True}


def run(*command):
    subprocess.run([str(c) for c in command], check=True)


def copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    # -c: clones, where the volume can.
    run("cp", "-cR", source, target)


def add_builder(game_dir, cfg, toolchain, app):
    builder = app / "Contents/Resources/builder"
    for name in sorted({*BUILDER, *build_id.TRANSLATOR, *build_id.ABI}):
        copy(KIT / name, builder / "kit" / name)
    copy(game_dir / "game.toml", builder / "game/game.toml")
    for path in build_id.game_files(game_dir, cfg):
        copy(path, builder / "game" / path.relative_to(game_dir))
    for name in ("python", "zig", "innoextract"):
        copy(toolchain / name, builder / "tools" / name)
    # The library is accepted only under the id the app was compiled with.
    ids = [subprocess.run([sys.executable, str(root / "tools/recomp/build_id.py"), "--game-dir", str(game)],
                          check=True, capture_output=True, text=True).stdout.strip()
           for root, game in ((KIT, game_dir), (builder / "kit", builder / "game"))]
    if ids[0] != ids[1]:
        raise SystemExit("The packaged builder has another build id: %s, not %s" % (ids[1], ids[0]))
    for cache in builder.glob("kit/**/__pycache__"):
        shutil.rmtree(cache)
    return ids[0]


def add_licences(game_dir, app):
    """Every text that has to come with what is inside, in one place."""
    out = app / "Contents/Resources/Licences"
    copy(KIT / "builder/NOTICES.md", out / "Tools.md")
    copy(KIT / "NOTICE", out / "recomp-kit-NOTICE.txt")
    copy(KIT / "LICENSE", out / "recomp-kit.txt")
    copy(game_dir / "LICENSE", out / (app.stem + ".txt"))
    for path in sorted((game_dir / "docs").glob("LICENSE-*")):
        copy(path, out / path.name.removeprefix("LICENSE-"))
    for path in sorted((KIT / "builder/licences").glob("*.txt")):
        copy(path, out / path.name)
    for path in sorted((KIT / "third_party").rglob("LICENSE*")):
        name = path.parent.name
        if name in LINKED:
            copy(path, out / (name + ".txt"))
    copy(next((game_dir / "build/cmake").glob("*/_deps/sdl3-src/LICENSE.txt")), out / "SDL3.txt")


def is_program(path):
    if path.is_symlink() or not path.is_file():
        return False
    with path.open("rb") as fh:
        return fh.read(4) in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")


def sign(app, identity):
    """Inside out: the seal of the app covers signatures that are already there."""
    options = ["--force", "--sign", identity] + (["--options", "runtime", "--timestamp"] if identity != "-" else [])
    inner = [p for p in (app / "Contents").rglob("*") if p.parent != app / "Contents/MacOS" and is_program(p)]
    run("codesign", *options, *inner)
    run("codesign", "--verify", "--strict", *inner)  # the app's own check does not look into Resources
    entitlements = app.with_suffix(".entitlements")
    entitlements.write_bytes(plistlib.dumps(ENTITLEMENTS))
    run("codesign", *options, "--entitlements", entitlements, app)
    entitlements.unlink()
    run("codesign", "--verify", "--deep", "--strict", app)


def notarize(upload, target):
    run("xcrun", "notarytool", "submit", upload, "--keychain-profile", os.environ["NOTARY_PROFILE"], "--wait")
    run("xcrun", "stapler", "staple", target)


def disk_image(app, version, out):
    folder = out / "image"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    copy(app, folder / app.name)
    (folder / "Applications").symlink_to("/Applications")
    image = out / ("%s-%s-arm64.dmg" % (app.stem, version))
    run("hdiutil", "create", "-quiet", "-ov", "-fs", "APFS", "-format", "ULMO", "-volname", app.stem,
        "-srcfolder", folder, image)
    shutil.rmtree(folder)
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--game-dir", type=Path, required=True)
    parser.add_argument("--toolchain", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--no-image", action="store_true", help="stop at the app")
    args = parser.parse_args()
    game_dir, out = args.game_dir.resolve(), args.out.resolve()
    cfg = game_config.load(game_dir)
    out.mkdir(parents=True, exist_ok=True)
    app = out / (cfg["game"]["short_name"] + ".app")
    shutil.rmtree(app, ignore_errors=True)
    copy(game_dir / "build" / (cfg["game"]["app_name"] + ".app"), app)
    identity = add_builder(game_dir, cfg, args.toolchain, app)
    if identity.encode() not in (app / "Contents/MacOS" / cfg["game"]["app_name"]).read_bytes():
        raise SystemExit("The app was built for another state of the source: run tools/build.py --target app")
    add_licences(game_dir, app)
    sign(app, os.environ.get("CODESIGN_IDENTITY") or "-")
    version = plistlib.loads((app / "Contents/Info.plist").read_bytes())["CFBundleShortVersionString"]
    print("%s, version %s, builds the game as %s" % (app, version, identity))
    if args.no_image:
        return
    if os.environ.get("NOTARY_PROFILE"):  # the app has to stand by itself once it is out of the image
        archive = out / "notarize.zip"
        run("ditto", "-c", "-k", "--keepParent", app, archive)
        notarize(archive, app)
        archive.unlink()
    image = disk_image(app, version, out)
    if os.environ.get("CODESIGN_IDENTITY"):
        run("codesign", "--sign", os.environ["CODESIGN_IDENTITY"], "--timestamp", image)
    if os.environ.get("NOTARY_PROFILE"):
        notarize(image, image)
    print("%s, %d MB" % (image, image.stat().st_size >> 20))


if __name__ == "__main__":
    main()

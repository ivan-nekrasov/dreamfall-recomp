#!/usr/bin/env python3
"""Turn a player's own copy of the game into what the app plays.

    build_game.py --game-dir <game.toml's folder> --data <the app's data folder> [--source <installer or folder>]

Two steps, each finished by one rename, so that a stop at any moment leaves
either the old state or the new one:

  1. <data>/game: the game's files, unpacked from a GOG installer or cloned
     from a folder. Skipped without --source: an update builds from the copy
     that is already there.
  2. <data>/bin/<build id>: the translated game, compiled, with its relocated
     DLLs. Skipped when it is there.

The app runs this with the Python, the compiler and the unpacker it carries;
a developer runs the same script with whatever is at hand. With --json every
line is an object: {"steps"} once, {"step", "progress", "detail"}, {"languages", "language"}, {"log"}, {"error",
"detail"} or {"done"}. The process stops when its standard input closes, so
it cannot outlive the app that started it."""

import argparse
import errno
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

KIT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(KIT / "builder"), str(KIT / "tools"), str(KIT / "tools/recomp")]
import build_id  # noqa: E402
import compiler  # noqa: E402
import game_config  # noqa: E402
import listings  # noqa: E402
import rebase  # noqa: E402

WORK_BYTES = 1500 << 20  # generated C, objects and the compiler's cache
# How the progress bar is shared out, in seconds of a typical build.
WEIGHTS = {"unpack": 120, "check": 2, "translate": 22, "compile": 65, "finish": 3}


ABOUT = """{name} for Mac keeps everything it needs here.

game             the game's files, copied from your own installer or folder
bin              the same game's code, built on this Mac for Apple silicon
saves            your saved games
prefs.dat, mod-settings.json   your settings
shaders          compiled graphics programs; they are made again when missing
last-run.log     what the app reported the last time it ran

To remove the game: delete this folder and the app. The app does both for you:
choose "Game Files..." in its menu, or hold the Option key while opening it.
To keep your progress, copy "saves" somewhere first.
"""


class Stop(Exception):
    """A failure the player can be told about. `code` is what the app's messages are keyed by."""

    def __init__(self, code, detail=""):
        super().__init__(detail or code)
        self.code, self.detail = code, detail


class Report:
    def __init__(self, as_json, steps):
        self.json, self.steps, self.step, self.shown = as_json, steps, None, -1.0
        self.total = sum(WEIGHTS[s] for s in steps)
        self.started = {}
        if as_json and steps:
            self.emit(steps=steps)

    def emit(self, **line):
        print(json.dumps(line, ensure_ascii=False), flush=True)

    def at(self, step, fraction=0.0, detail=""):
        before = sum(WEIGHTS[s] for s in self.steps[:self.steps.index(step)])
        progress = round((before + WEIGHTS[step] * min(fraction, 1.0)) / self.total, 3)
        if step == self.step and progress - self.shown < 0.002:
            return
        new, self.step, self.shown = step != self.step, step, progress
        self.started.setdefault(step, time.monotonic())
        if self.json:
            self.emit(step=step, progress=progress, detail=detail)
        elif new or detail:
            print("%3d%%  %s  %s" % (progress * 100, step, detail), flush=True)

    def languages(self, there, chosen):
        if self.json:
            self.emit(languages=there, language=chosen)
        else:
            self.log("Languages in this copy: %s; the game speaks %s" % (", ".join(there), chosen))

    def failed(self, code, detail):
        if self.json:
            self.emit(error=code, detail=detail)
        else:
            print("Failed: %s. %s" % (code.replace("_", " "), detail), flush=True)

    def log(self, text):
        self.emit(log=text) if self.json else print("      " + text, flush=True)


def free_bytes(path):
    return shutil.disk_usage(path).free


def tree_bytes(path):
    total = 0
    for folder, _, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(folder, name)).st_size
            except FileNotFoundError:  # unpacked files are renamed under us
                pass
    return total


def replace_folder(new, place):
    """Put `new` where `place` is; the old one is gone only after the new one is there."""
    old = place.with_name(".%s.old" % place.name)
    if place.exists():
        shutil.rmtree(old, ignore_errors=True)
        place.rename(old)
    new.rename(place)
    shutil.rmtree(old, ignore_errors=True)


def recover(place):
    """Finish what replace_folder was stopped in."""
    old = place.with_name(".%s.old" % place.name)
    if old.exists() and not place.exists():
        old.rename(place)
    shutil.rmtree(old, ignore_errors=True)


# ---------------------------------------------------------------- the game's files

def folders(place):
    try:
        return [entry for entry in os.scandir(place) if entry.is_dir(follow_symlinks=False)]
    except OSError:  # not a folder, or not ours to read
        return []


def game_root(folder, executable):
    """The folder holding the executable: `folder`, or up to two levels below it."""
    level = [Path(folder)]
    for _ in range(3):
        for place in level:
            try:
                if rebase.find(place, executable):
                    return place
            except OSError:
                pass
        level = [Path(entry.path) for place in level for entry in folders(place)]
    return None


def find_path(root, relative):
    """A path below `root` by its names, without case; None when there is none."""
    for name in relative.split("/"):
        root = rebase.find(root, name) if root and root.is_dir() else None
    return root


def is_folder(path):
    return bool(path and path.is_dir())


def has_content(path):
    return bool(path and path.is_file() and path.stat().st_size)


def check_version(root, cfg):
    exe = rebase.find(root, cfg["game"]["executable"])
    if hashlib.sha256(exe.read_bytes()).hexdigest() != cfg["game"]["sha256"]:
        raise Stop("wrong_version", exe.name)
    return exe


def check_game(root, cfg):
    exe = check_version(root, cfg)
    missing = [m["name"] for m in cfg["aux_modules"] if not rebase.find(root, m["name"])]
    missing += [d for d in cfg["setup"]["required_dirs"] if not is_folder(find_path(root, d))]
    missing += [f for f in cfg["setup"]["required_files"] if not has_content(find_path(root, f))]
    if missing:
        raise Stop("incomplete", ", ".join(missing))
    # Validate before replacing a working copy, even when the library is cached.
    try:
        rebase.rebase_modules(cfg, root)
    except ValueError as error:
        raise Stop("wrong_version", str(error))
    if exe.name != cfg["game"]["executable"]:  # the app asks for this spelling
        exe.rename(exe.with_name(cfg["game"]["executable"]))


def need_space(data, wanted):
    free = free_bytes(data)
    if free < wanted:
        raise Stop("no_space", "%.1f" % ((wanted - free) / 1e9))


def unreadable(text):
    """Whether innoextract complains about a part that is not there, or that macOS keeps from us."""
    return any(sign in text.lower() for sign in (".bin", "not permitted", "permission denied"))


def unpack(installer, out, cfg, innoextract, report):
    """A GOG installer: the .exe, with its .bin files beside it."""
    def ask(*options):
        return subprocess.run([innoextract, *options, str(installer)], stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, errors="replace")

    listed = ask("--list-sizes", "--silent", "--exclude-temp")
    if listed.returncode:
        text = listed.stdout + listed.stderr
        raise Stop("missing_part" if unreadable(text) else "not_an_installer", text.strip()[-300:])
    # A few megabytes tell whether it is the right game before gigabytes are unpacked.
    probe = subprocess.run([innoextract, "--silent", "--output-dir", str(out), "--include", cfg["game"]["executable"],
                            str(installer)], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace")
    root = game_root(out, cfg["game"]["executable"]) if out.is_dir() else None
    if root:
        check_version(root, cfg)
    elif not probe.returncode:
        raise Stop("no_game_there", installer.name)
    sizes = [int(m) for m in re.findall(r"(?m)^(\d+) ", listed.stdout)]
    total = sum(sizes)
    need_space(out.parent, total + WORK_BYTES)
    process = subprocess.Popen([innoextract, "--exclude-temp", "--silent", "--output-dir", str(out), str(installer)],
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               errors="replace")
    while True:
        try:
            text = process.communicate(timeout=0.5)[0]
            break
        except subprocess.TimeoutExpired:
            report.at("unpack", tree_bytes(out) / max(total, 1))
    if process.returncode:
        raise Stop("missing_part" if unreadable(text) else "damaged_installer", text.strip()[-300:])


def clone(root, out, report):
    """Clones where the volume can (no space, no time), copies elsewhere."""
    same_volume = os.stat(root).st_dev == os.stat(out.parent).st_dev
    total = tree_bytes(root)
    need_space(out.parent, WORK_BYTES + (0 if same_volume else total))
    # Clones where it can and copies elsewhere, between volumes and on HFS+ and exFAT too.
    process = subprocess.Popen(["/bin/cp", "-cR", str(root) + "/", str(out)], stderr=subprocess.PIPE, text=True)
    while True:
        try:
            error = process.communicate(timeout=0.5)[1]
            break
        except subprocess.TimeoutExpired:
            report.at("unpack", tree_bytes(out) / max(total, 1))
    if process.returncode:
        raise Stop("copy_failed", error.strip()[-300:])
    subprocess.run(["/bin/chmod", "-R", "u+w", str(out)], check=True)  # a disc's files are read-only


def take_game(source, data, cfg, innoextract, report):
    source = Path(source)
    report.at("unpack")
    if not source.exists():
        raise Stop("not_found", str(source))
    if source.is_file() and source.name.lower() == cfg["game"]["executable"].lower():
        source = source.parent
    if source.is_file() and source.suffix.lower() == ".bin":
        # Half of the installer was handed over: the other half is beside it.
        whole = re.sub(r"-\d+$", "", source.stem) + ".exe"
        try:
            source = rebase.find(source.parent, whole) or source
        except PermissionError as error:
            raise Stop("missing_part", str(error))
    stage = data / ".game.new"
    try:
        if source.is_dir():
            root = game_root(source, cfg["game"]["executable"])
            if root is None:
                raise Stop("no_game_there", source.name)
            report.log("Copying %s" % root)
            clone(root, stage, report)
        else:
            if not innoextract:
                raise Stop("no_unpacker")
            report.log("Unpacking %s" % source.name)
            unpack(source, stage, cfg, innoextract, report)
        root = game_root(stage, cfg["game"]["executable"])
        if root is None:
            raise Stop("no_game_there", source.name)
        report.at("check")
        check_game(root, cfg)
        replace_folder(root, data / "game")
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def write_new(path, content):
    """A whole file or none, and never over one that is there."""
    handle, temporary = tempfile.mkstemp(prefix=".new-", dir=path.parent)
    with os.fdopen(handle, "wb") as out:
        out.write(content)
    try:
        os.link(temporary, path)
    except FileExistsError:
        pass
    finally:
        os.unlink(temporary)


def replace_file(path, content):
    if path.read_bytes() != content:
        temporary = path.with_name(".new-" + path.name)
        temporary.write_bytes(content)
        temporary.replace(path)


def first_run(data, cfg, screen):
    """Settings a new player starts with (game.toml [first_run]); an existing profile is left alone."""
    write_new(data / "What is this folder.txt", ABOUT.format(name=cfg["game"]["short_name"]).encode())
    wanted = cfg.get("first_run", {})
    settings, prefs = data / "mod-settings.json", wanted.get("prefs", {})
    if wanted.get("settings") and not settings.exists():
        write_new(settings, (json.dumps(wanted["settings"], indent=1) + "\n").encode())
    if not prefs or not screen or (data / prefs["file"]).exists():
        return
    original = rebase.find(data / "game", prefs["file"])
    if original is None:
        return  # the game makes its own
    width, height = screen.split("x")
    text = original.read_bytes().decode("latin-1")
    for key, value in prefs["set"].items():
        value = str(value).format(width=width, height=height)
        text = re.sub(r"(?m)^(%s) .*?(\r?)$" % re.escape(key), r"\g<1> %s\g<2>" % value, text)
    write_new(data / prefs["file"], text.encode("latin-1"))


def languages(game, wanted):
    """The codes of the languages this copy of the game has (game.toml [language])."""
    folder, pattern = wanted["packs"].rsplit("/", 1)
    place, found = find_path(game, folder), set()
    for path in place.iterdir() if is_folder(place) else ():
        match = re.fullmatch(re.escape(pattern).replace(r"\?\?", "([a-z]{2})"), path.name.lower())
        if match:
            found.add(match.group(1))
    source = find_path(game, wanted["default"]["file"])
    match = re.search(wanted["default"]["pattern"].encode(), source.read_bytes()) if has_content(source) else None
    return found | ({match.group(1).decode()} if match else set())


def mac_languages():
    """What the player reads, the favourite first."""
    shown = subprocess.run(["/usr/bin/defaults", "read", "-g", "AppleLanguages"], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, errors="replace").stdout
    return [code.lower() for code in re.findall(r'"?([a-zA-Z]{2})(?:[-_][\w-]+)?"?,?\s*\n', shown)]


def settle_language(data, cfg):
    """Keep the player's choice while this copy has it; else the Mac's language, else English.

    Returns (the codes there are, the one the game will speak), or ([], "") when the game keeps none."""
    wanted = cfg.get("language")
    profile = data / wanted["file"] if wanted else None
    there = sorted(languages(data / "game", wanted)) if wanted else []
    if not there or not profile.is_file():
        return [], ""
    best = next((code for code in [*mac_languages(), "en", *there] if code in there))
    text, chosen = profile.read_bytes().decode("latin-1"), ""
    for key in reversed(wanted["keys"]):  # the first is the one the player reads, and is asked for last
        match = re.search(r'(?m)^%s "(\w*)"' % re.escape(key), text)
        if not match:
            continue
        chosen = match.group(1) if match.group(1) in there else best
        text = text[:match.start(1)] + chosen + text[match.end(1):]
    replace_file(profile, text.encode("latin-1"))
    (data / "languages.json").write_text(json.dumps(there) + "\n")  # for the app's page about the game's files
    return there, chosen


# ---------------------------------------------------------------- the game's code

def translate(work, out, module, name):
    command = [sys.executable, "-I", str(KIT / "tools/recomp/translate.py"), "--game", str(work), "--out", str(out),
               "--quiet"] + (["--module", module] if module else [])
    start = time.monotonic()
    result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, errors="replace")
    if result.returncode:
        raise Stop("translate_failed", "%s: %s" % (name, result.stdout.strip()[-1500:]))
    return "%s translated in %.0f s" % (name, time.monotonic() - start)


def build_code(game_dir, data, cfg, identity, cc, jobs, report):
    game, name = data / "game", cfg["game"]["library"]
    # Outside the data folder: macOS clears it by itself if everything else fails.
    work = Path(tempfile.mkdtemp(prefix=cfg["game"]["id"] + "-build-"))
    try:
        # The translator reads a game directory: this one has the player's files in the developer's places.
        for item in [game_dir / "game.toml", *build_id.game_files(game_dir, cfg)]:
            (work / item.relative_to(game_dir)).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(item, work / item.relative_to(game_dir))
        exe = work / cfg["game"]["developer_exe"]
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.symlink_to(game / cfg["game"]["executable"])
        local = game_config.load(work)
        report.at("check")
        modules = local["aux_modules"]
        rebased = modules[0]["path"].parent if modules else work
        try:
            rebase.rebase_modules(local, game, rebased)
            report.at("translate")
            listings.write_listings(
                [(cfg["game"]["executable"], exe, local["listings_path"], cfg["game"]["sha256"])]
                + [(m["name"], m["path"], m["listings_path"], m["sha256"]) for m in modules],
                game_dir / "manifest", jobs)
        except ValueError as error:
            raise Stop("wrong_version", str(error))
        generated = work / "gen"
        tasks = [(generated, None, cfg["game"]["executable"])]
        tasks += [(generated / ("aux-" + m["key"]), m["key"], m["name"]) for m in modules]
        report.at("translate", 0.08)
        for out, _, _ in tasks:
            out.mkdir(parents=True)
        pool = ThreadPoolExecutor(jobs)
        try:
            running = [pool.submit(translate, work, *task) for task in tasks]
            while not all(task.done() for task in running):
                time.sleep(0.25)
                # The executable takes nearly all of the time and says nothing; its last word is worth 10 %.
                elapsed = time.monotonic() - report.started["translate"]
                report.at("translate", min(0.9, 0.08 + elapsed / WEIGHTS["translate"] * 0.8))
            for task in running:
                report.log(task.result())
        finally:
            pool.shutdown(cancel_futures=True)
        stage = Path(tempfile.mkdtemp(prefix=".new-", dir=data / "bin"))
        try:
            env = {"PATH": "/usr/bin:/bin", "HOME": str(work), "TMPDIR": str(work),
                   "ZIG_GLOBAL_CACHE_DIR": str(work / "cache"), "ZIG_LOCAL_CACHE_DIR": str(work / "cache")}
            report.at("compile")
            compiler.build_library(
                cc, env, cfg, KIT, generated, work / "objects",
                stage / name, identity, jobs,
                lambda done, total: report.at("compile", done / total, "%d of %d files" % (done, total)))
            report.at("finish")
            shutil.copy(generated / "symbols.json", stage / "symbols.json")
            (stage / "modules").mkdir()
            for module in modules:
                shutil.copy(module["path"], stage / "modules" / module["name"])
            stage.chmod(0o755)
            replace_folder(stage, data / "bin" / identity)
        except compiler.CompileError as error:
            raise Stop("compile_failed", str(error))
        finally:
            shutil.rmtree(stage, ignore_errors=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    # Builds of other versions of the app are of no use to this one, and it will not be asked for them.
    # Only what this builder made: the folder may hold something of the player's.
    for other in (data / "bin").iterdir():
        if re.fullmatch("[0-9a-f]{16}", other.name) and other.name != identity and (other / name).is_file():
            shutil.rmtree(other, ignore_errors=True)


# ---------------------------------------------------------------- running

def stop_with_parent(watch_stdin):
    """End the builder and its children on SIGTERM or when the app goes away."""
    if os.getpgrp() != os.getpid():
        if os.isatty(0):
            return  # a terminal's Ctrl-C reaches everything by itself, and the group may hold others
        os.setpgid(0, 0)

    def hunt():
        while True:  # a worker may be starting another program at this very moment
            os.killpg(0, signal.SIGTERM)
            time.sleep(0.2)

    def stop(*_):
        # Caught, not ignored: what is ignored here would be ignored by every program started from here.
        signal.signal(signal.SIGTERM, lambda *_: None)
        threading.Thread(target=hunt, daemon=True).start()
        raise SystemExit(130)

    signal.signal(signal.SIGTERM, stop)

    def watch():
        while os.read(0, 4096):
            pass
        os.kill(os.getpid(), signal.SIGTERM)

    if watch_stdin:
        threading.Thread(target=watch, daemon=True).start()


def default_jobs():
    """One compiler per core while memory lasts: each takes up to 750 MB, and 3 GB stay for everything else."""
    memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    return max(1, min(os.cpu_count() or 2, (memory - (3 << 30)) // (750 << 20)))


def run(args, report_factory):
    game_dir, data = args.game_dir.resolve(), args.data.absolute()
    cfg = game_config.load(game_dir)
    identity = build_id.build_id(game_dir)
    if args.build_id and args.build_id != identity:
        raise Stop("damaged_app", "%s, not %s" % (identity, args.build_id))
    (data / "bin").mkdir(parents=True, exist_ok=True)
    lock = open(data / ".build.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise Stop("already_running")
    recover(data / "game")
    shutil.rmtree(data / ".game.new", ignore_errors=True)
    recover(data / "bin" / identity)
    # What a killed builder left: here, its work in the temporary folder, and the app's copy of the tools.
    for leftover in (data / "bin").glob(".new-*"):
        shutil.rmtree(leftover, ignore_errors=True)
    temporary = Path(tempfile.gettempdir()).resolve()
    for kind in ("build", "tools"):
        for leftover in temporary.glob("%s-%s-*" % (cfg["game"]["id"], kind)):
            # Another copy of the app may be unpacking its tools right now, only to find this one at work.
            if leftover not in KIT.parents and leftover.stat().st_mtime < time.time() - 600:
                shutil.rmtree(leftover, ignore_errors=True)
    code = data / "bin" / identity
    wanted = args.force or not (code / cfg["game"]["library"]).is_file()
    report = report_factory((["unpack", "check"] if args.source else ["check"] if wanted else [])
                            + (["translate", "compile", "finish"] if wanted else []))
    if args.source:
        take_game(args.source, data, cfg, args.innoextract, report)
    if wanted:
        if not (data / "game" / cfg["game"]["executable"]).is_file():
            raise Stop("no_game")
        need_space(data, WORK_BYTES)
        build_code(game_dir, data, cfg, identity, args.cc, args.jobs, report)
    first_run(data, cfg, args.screen)
    there, chosen = settle_language(data, cfg)
    if there:
        report.languages(there, chosen)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--game-dir", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--build-id", help="what the app was built for; anything else is a damaged app")
    parser.add_argument("--screen", metavar="WxH", help="the display's pixels, for a new player's settings")
    parser.add_argument("--force", action="store_true", help="build the code even when it is there")
    parser.add_argument("--cc", nargs="+", default=["clang"], help="the C compiler (default: clang)")
    parser.add_argument("--innoextract", default=shutil.which("innoextract"))
    parser.add_argument("--jobs", type=int, default=default_jobs())
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    stop_with_parent(args.json)
    current = Report(args.json, [])

    def make(steps):
        nonlocal current
        current = Report(args.json, steps)
        return current

    try:
        run(args, make)
    except Stop as error:
        current.failed(error.code, error.detail)
        return 1
    except OSError as error:
        code = "disk_full" if error.errno == errno.ENOSPC else "failed"
        current.failed(code, str(error))
        return 1
    if args.json:
        current.emit(done=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Exercise the app's builder with two small PE32 images and a local installer double."""

from contextlib import contextmanager
import errno
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "builder"))
import build_game as builder  # noqa: E402

CLANG = shutil.which("clang")
requires_clang = unittest.skipUnless(CLANG, "clang is required to build the game library")
EXE = "Tiny.exe"
DLL = "Helper.dll"
BASE = 0x400000
DLL_BASE = 0x800000


def pe32(base, dll=False):
    """Two sections with 512-byte file alignment and 4 KiB virtual alignment."""
    image = bytearray(0x600)
    image[:2] = b"MZ"
    struct.pack_into("<I", image, 0x3c, 0x80)
    struct.pack_into("<4sHHIIIHH", image, 0x80, b"PE", 0x14c, 2, 0, 0, 0, 224,
                     0x2102 if dll else 0x102)
    opt = 0x98
    struct.pack_into("<HBB9I", image, opt, 0x10b, 1, 0, 512, 512, 0, 0x1000,
                     0x1000, 0x2000, base, 4096, 512)
    struct.pack_into("<6H4IHH6I", image, opt + 40, 5, 1, 0, 0, 5, 1, 0, 0x3000,
                     512, 0, 3, 0, 0x100000, 4096, 0x100000, 4096, 0, 16)
    struct.pack_into("<II", image, opt + 96 + 5 * 8, 0x2000, 12)  # relocation directory
    for i, (name, flags) in enumerate(((b".text", 0x60000020), (b".reloc", 0x42000040)), 1):
        struct.pack_into("<8sIIII12xI", image, opt + 224 + (i - 1) * 40,
                         name, 512, i * 4096, 512, i * 512, flags)

    image[0x200:0x206] = bytes.fromhex("e8 0b 00 00 00 c3")  # call second; ret
    image[0x210:0x216] = bytes.fromhex("b8 2a 00 00 00 c3")  # mov eax, 42; ret
    struct.pack_into("<BIB", image, 0x220, 0xb8, base + 0x1010, 0xc3)  # return &second
    struct.pack_into("<IIHH", image, 0x400, 0x1000, 12, 0x3021, 0)  # HIGHLOW + padding
    return bytes(image)


def manifest(folder, name, base, image):
    sha = hashlib.sha256(image).hexdigest()
    rows = [f"# sha256 {sha}", "entry\tranges"]
    for offset in (0x1000, 0x1010, 0x1020):
        addr = base + offset
        rows.append(f"{addr:08x}\t{addr:08x}:{addr + 6:08x}")
    (folder / (name + ".tsv")).write_text("\n".join(rows) + "\n")
    return sha


def script(path, body):
    path.write_text("#!/bin/sh\nset -eu\n" + body)
    path.chmod(0o755)
    return path


INNO = r"""
cd "${0%/*}"
action=extract
while [ "$#" -gt 1 ]; do
    case "$1" in
        --list-sizes) action=list ;;
        --include) shift; test "$1" = Tiny.exe; action=probe ;;
        --output-dir) shift; out="$1/app/Tiny" ;;
        --silent|--exclude-temp) ;;
        *) exit 2 ;;
    esac
    shift
done
echo "$action" >> calls
test "$1" = "$PWD/setup tiny.exe"
case "$action" in
    list)
        grep -q installer "$1" || { echo 'bad signature' >&2; exit 1; }
        test -f 'setup tiny-1.bin' || { echo 'missing setup tiny-1.bin' >&2; exit 1; }
        printf '1536 app/Tiny/Tiny.exe\n1536 app/Tiny/Helper.dll\n'
        ;;
    probe)
        mkdir -p "$out"
        cp "My Game/Tiny.exe" "$out/"
        ;;
    extract)
        if test -p block.h; then exec cat block.h; fi
        test ! -f damaged || { echo 'CRC error' >&2; exit 1; }
        mkdir -p "$out"
        cp -R "My Game/." "$out/"
        ;;
esac
"""


class BuilderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="Tiny Игра ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.work = self.root / "temp"
        self.work.mkdir()
        self.data = self.root / "Player Data"
        self.game = self.data / "game"
        self.source = self.root / "My Game"
        self.source.mkdir()
        (self.source / EXE).write_bytes(pe32(BASE))
        (self.source / DLL).write_bytes(pe32(0x10000000, dll=True))
        (self.source / "prefs.ini").write_bytes(b"Name Ren\xe9\r\nSize 640 480\r\n")
        self.project = self.root / "project"
        manifests = self.project / "manifest"
        manifests.mkdir(parents=True)
        self.sha = manifest(manifests, EXE, BASE, pe32(BASE))
        # Independently construct the expected image at the new base.
        dll_sha = manifest(manifests, DLL, DLL_BASE, pe32(DLL_BASE, dll=True))
        (self.project / "globals.toml").write_text("[globals.counter]\naddr = 0x401100\nsize = 4\n")
        (self.project / "game.toml").write_text(f"""
[game]
id = "tiny"
name = "Tiny"
app_name = "Tiny"
bundle_id = "dev.test.tiny"
library = "tiny.dylib"
guest_root = 'C:\\Tiny'
executable = "{EXE}"
developer_exe = "original/{EXE}"
sha256 = "{self.sha}"
image_base = {BASE}
entry_point = 0x401000

[translate]
animation_counter = 0x401100
listings = "analysis/{EXE}"

[modules.aux.helper]
name = "{DLL}"
path = "rebased/{DLL}"
sha256 = "{dll_sha}"
base = {DLL_BASE}
size = 0x3000

[first_run.settings]
volume = 7

[first_run.prefs]
file = "prefs.ini"
set = {{ Size = "{{width}} {{height}}" }}
""")
        self.set_build_paths()
        self.inno = script(self.root / "innoextract", INNO)
        self.installer = self.root / "setup tiny.exe"
        self.installer.write_text("installer\n")
        self.part = self.root / "setup tiny-1.bin"
        self.part.touch()

    def set_build_paths(self):
        self.identity = builder.build_id.build_id(self.project)
        self.build = self.data / "bin" / self.identity
        self.library = self.build / "tiny.dylib"

    def add_native_source(self, text):
        (self.project / "native.c").write_text(text)
        with (self.project / "game.toml").open("a") as config:
            config.write('\n[translate.native]\nsources = ["native.c"]\n')
        self.set_build_paths()

    @contextmanager
    def running(self, *args, as_json=True):
        # Keep stdin open until we deliberately cancel. Files avoid pipe backpressure.
        command = [sys.executable, builder.__file__, "--game-dir", self.project, "--data", self.data,
                   "--innoextract", self.inno, "--jobs", "2", "--cc", CLANG or "clang",
                   *(["--json"] if as_json else []), *args]
        with tempfile.TemporaryFile("w+") as out, tempfile.TemporaryFile("w+") as err:
            proc = subprocess.Popen(command, env=dict(os.environ, TMPDIR=str(self.work)), stdin=subprocess.PIPE,
                                    stdout=out, stderr=err, start_new_session=not as_json)
            try:
                yield proc, out, err
            except BaseException:
                # A failing test must not leak a blocked tool into the next one.
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
                proc.kill()
                proc.wait(timeout=5)
                raise
            finally:
                proc.stdin.close()

    def invoke(self, *args, error=None):
        with self.running(*args) as (proc, out, err):
            proc.wait(timeout=20)
            out.seek(0)
            err.seek(0)
            stdout, stderr = out.read(), err.read()
        self.assertEqual(proc.returncode, int(bool(error)), stdout + stderr)
        lines = [json.loads(line) for line in stdout.splitlines()]
        last = lines.pop()
        if error:
            self.assertEqual(set(last), {"error", "detail"})
            self.assertEqual(last["error"], error, stdout)
            self.assertIsInstance(last["detail"], str)
        else:
            self.assertEqual(last, {"done": True})
        progress = 0
        steps = []
        promised = lines.pop(0)["steps"] if lines and "steps" in lines[0] else []
        for line in lines:
            if "log" in line:
                self.assertEqual(set(line), {"log"})
                self.assertIsInstance(line["log"], str)
                continue
            if "languages" in line:
                self.assertEqual(set(line), {"languages", "language"})
                continue
            self.assertEqual(set(line), {"step", "progress", "detail"})
            self.assertIsInstance(line["detail"], str)
            self.assertLessEqual(progress, line["progress"])
            progress = line["progress"]
            self.assertLessEqual(progress, 1)
            if not steps or steps[-1] != line["step"]:
                steps.append(line["step"])
        # The window lists what is to come: all of it after a success, no surprises after a failure.
        self.assertEqual(list(dict.fromkeys(steps)), promised[:len(set(steps))] if error else promised)
        return steps

    def cache(self):
        self.build.mkdir(parents=True)
        self.library.write_bytes(b"previous build")

    def seed_previous(self):
        self.cache()
        shutil.copytree(self.source, self.game)
        (self.game / "saved").write_bytes(b"player save")
        (self.data / "mod-settings.json").write_text('{"volume": 0}')
        (self.data / "prefs.ini").write_bytes(b"Size 800 600\r\n")
        (self.data / ".build.lock").touch()
        (self.data / "What is this folder.txt").write_text(builder.ABOUT.format(name="Tiny"))

    def state(self):
        """Include empty directories so leftover staging areas also fail the test."""
        return {p.relative_to(self.root): p.read_bytes() if p.is_file() else None
                for folder in (self.data, self.work) for p in folder.rglob("*")}

    def calls(self):
        return (self.root / "calls").read_text().splitlines()

    @requires_clang
    def test_build_from_folder(self):
        old, theirs = self.build.parent / ("0" * 16), self.build.parent / "theirs"
        for folder in (old, theirs):
            folder.mkdir(parents=True)
            (folder / self.library.name).touch()
        steps = self.invoke("--source", self.source, "--build-id", self.identity)
        self.assertEqual(steps, ["unpack", "check", "translate", "compile", "finish"])
        self.assertEqual((self.game / DLL).read_bytes(), pe32(0x10000000, dll=True))
        self.assertEqual((self.build / "modules" / DLL).read_bytes(), pe32(DLL_BASE, dll=True))
        self.assertEqual(set(self.build.parent.iterdir()), {self.build, theirs})
        self.assertIn(self.identity.encode(), self.library.read_bytes())
        symbols = json.loads((self.build / "symbols.json").read_text())
        self.assertEqual(symbols["exe_sha256"], self.sha)
        self.assertTrue({"00401000", "00401010", "00401020"} <= {f["addr"] for f in symbols["functions"]})
        self.assertEqual(list(self.work.iterdir()), [])

    def test_installer_and_dropped_bin(self):
        self.cache()
        for source in (self.installer, self.part):
            with self.subTest(source=source):
                self.assertEqual(self.invoke("--source", source), ["unpack", "check"])
                self.assertEqual(self.calls(), ["list", "probe", "extract"])
                (self.root / "calls").unlink()
                self.assertEqual((self.game / EXE).read_bytes(), pe32(BASE))
                self.assertTrue((self.game / DLL).is_file())
                self.assertFalse((self.data / ".game.new").exists())

    def test_wrong_exe_refused_at_probe(self):
        self.seed_previous()
        before = self.state()
        (self.source / EXE).write_bytes(b"another version")
        self.invoke("--source", self.installer, error="wrong_version")
        self.assertEqual(self.calls(), ["list", "probe"])
        self.assertEqual(self.state(), before)

    def test_missing_dll_keeps_previous_game(self):
        self.seed_previous()
        before = self.state()
        (self.source / DLL).unlink()
        self.invoke("--source", self.source, error="incomplete")
        self.assertEqual(self.state(), before)

    def test_wrong_dll_keeps_previous_game(self):
        self.seed_previous()
        before = self.state()
        for dll in (pe32(0x10000000, dll=True) + b"other version", b"MZ"):
            with self.subTest(size=len(dll)):
                (self.source / DLL).write_bytes(dll)
                self.invoke("--source", self.source, error="wrong_version")
                self.assertEqual(self.state(), before)

    def test_not_an_installer(self):
        self.installer.write_text("other program")
        self.invoke("--source", self.installer, error="not_an_installer")
        self.assertEqual(self.calls(), ["list"])

    def test_missing_part(self):
        self.part.unlink()
        self.invoke("--source", self.installer, error="missing_part")
        self.assertEqual(self.calls(), ["list"])

    def test_failed_extraction(self):
        self.seed_previous()
        before = self.state()
        (self.root / "damaged").touch()
        self.invoke("--source", self.installer, error="damaged_installer")
        self.assertEqual(self.calls(), ["list", "probe", "extract"])
        self.assertEqual(self.state(), before)

    def test_listed_sizes_count_towards_required_space(self):
        self.seed_previous()
        before = self.state()
        cfg = builder.game_config.load(self.project)
        report = builder.Report(False, ["unpack", "check"])
        with patch.object(builder, "free_bytes", return_value=builder.WORK_BYTES + 3071):
            with self.assertRaises(builder.Stop) as caught:
                builder.take_game(self.installer, self.data, cfg, self.inno, report)
        self.assertEqual(caught.exception.code, "no_space")
        self.assertEqual(self.calls(), ["list", "probe"])
        self.assertEqual(self.state(), before)

    def test_mismatched_build_id_precedes_install(self):
        self.invoke("--source", self.installer, "--build-id", "different", error="damaged_app")
        self.assertFalse(self.data.exists())
        self.assertFalse((self.root / "calls").exists())

    def test_first_run_then_existing_profile(self):
        self.cache()
        exe = (self.source / EXE).rename(self.source / "TINY.EXE")
        self.invoke("--source", exe, "--screen", "1920x1080")
        self.assertIn(EXE, [p.name for p in self.game.iterdir()])
        self.assertIn("TINY.EXE", [p.name for p in self.source.iterdir()])
        settings = self.data / "mod-settings.json"
        prefs = self.data / "prefs.ini"
        self.assertEqual(json.loads(settings.read_text()), {"volume": 7})
        self.assertEqual(prefs.read_bytes(), b"Name Ren\xe9\r\nSize 1920 1080\r\n")
        self.assertEqual((self.game / "prefs.ini").read_bytes(), (self.source / "prefs.ini").read_bytes())
        settings.write_text('{"volume": 1}')
        prefs.write_bytes(b"Size 1280 720\r\n")
        before = self.state()
        self.assertEqual(self.invoke("--screen", "2560x1440"), [])
        self.assertEqual(self.state(), before)

    def interrupt_replace(self, place, stage, published):
        rename = Path.rename

        def interrupted(src, dest):
            if src != stage:
                return rename(src, dest)
            if published:
                rename(src, dest)
            raise InterruptedError

        shutil.copytree(place, stage)
        # Mark the copy recovery should discard, whichever rename completed.
        ((place if published else stage) / "discard").touch()
        with patch.object(Path, "rename", interrupted), self.assertRaises(InterruptedError):
            builder.replace_folder(stage, place)

    def test_recover_before_and_after_new_folder_rename(self):
        self.seed_previous()
        for published in (False, True):
            with self.subTest(published=published):
                before = self.state()
                self.interrupt_replace(self.game, self.data / ".game.new" / "app", published)
                self.interrupt_replace(self.build, self.build.parent / ".new-interrupted", published)
                self.assertEqual(self.invoke(), [])
                self.assertEqual(self.state(), before)

    def test_a_hollow_copy_does_not_replace_a_whole_one(self):
        with (self.project / "game.toml").open("a") as config:
            config.write('\n[setup]\nrequired_dirs = ["bin"]\nrequired_files = ["bin/res/Start.pak"]\n')
        self.set_build_paths()
        self.seed_previous()
        before = self.state()
        (self.source / "bin").touch()  # a file by the folder's name
        self.invoke("--source", self.source, error="incomplete")
        (self.source / "bin").unlink()
        (self.source / "BIN/res").mkdir(parents=True)
        (self.source / "BIN/res/start.PAK").touch()  # empty
        self.invoke("--source", self.source, error="incomplete")
        self.assertEqual(self.state(), before)
        (self.source / "BIN/res/start.PAK").write_bytes(b"x")
        self.invoke("--source", self.source)

    def test_language_is_one_the_copy_has(self):
        packs, profile = self.data / "game/bin/res", self.data / "p.dat"
        packs.mkdir(parents=True)
        for code in ("de", "en", "no"):
            (packs / ("VOX_%s_00.pak" % code)).touch()
        (packs / "init.pak").write_bytes(b"..language\0 \x02\0de\0..")
        cfg = {"language": {"file": "p.dat", "keys": ["text", "audio"], "packs": "bin/res/vox_??_00.pak",
                            "default": {"file": "bin/res/init.pak", "pattern": r"language\x00 \x02\x00([a-z]{2})\x00"}}}

        def settled(text, audio, mac):
            profile.write_bytes(b'size 1\r\ntext "%s"\r\naudio "%s"\r\nname "\xe9"\r\n' % (text, audio))
            with mock.patch.object(builder, "mac_languages", return_value=mac):
                there, chosen = builder.settle_language(self.data, cfg)
            self.assertEqual(there, ["de", "en", "no"])
            content = profile.read_bytes()
            self.assertTrue(content.startswith(b"size 1\r\n") and content.endswith(b'name "\xe9"\r\n'))
            return chosen, re.findall(rb'^(?:text|audio) "(\w+)"', content, re.M)

        # Russian settings from another copy, which this one answers in German: the owner's case.
        self.assertEqual(settled(b"ru", b"ru", ["ru", "en"]), ("en", [b"en", b"en"]))
        self.assertEqual(settled(b"ru", b"ru", ["ru", "de"]), ("de", [b"de", b"de"]))
        self.assertEqual(settled(b"ru", b"no", ["ja"]), ("en", [b"en", b"no"]))
        self.assertEqual(settled(b"no", b"en", ["de"]), ("no", [b"no", b"en"]))  # a choice that works stays

    def test_manifest_and_listing(self):
        manifest_file = self.project / "manifest" / (EXE + ".tsv")
        with self.assertRaisesRegex(ValueError, "another file"):
            builder.listings.read_manifest(manifest_file, "wrong")
        rows = builder.listings.read_manifest(manifest_file, self.sha)
        index = builder.listings.decode(self.source / EXE, self.work, rows)
        self.assertEqual(len(index), 3)
        self.assertEqual((self.work / "00401010.asm").read_text().splitlines(),
                         ["00401010  MOV EAX,0x2a", "00401015  RET"])
        with self.assertRaisesRegex(ValueError, "no instruction"):
            builder.listings.decode(self.source / EXE, self.work, [(0x401000, [(0x401000, 0x401002)])])

    def test_relocation_and_unsupported_type(self):
        dll = bytearray((self.source / DLL).read_bytes())
        self.assertEqual(builder.rebase.rebase(dll, DLL_BASE),
                         (pe32(DLL_BASE, dll=True), 0x10000000, 0x3000, 1))
        struct.pack_into("<H", dll, 0x408, 0x7021)
        with self.assertRaisesRegex(ValueError, "unsupported relocation type 7"):
            builder.rebase.rebase(dll, DLL_BASE)

    @requires_clang
    def test_compile_error_preserves_previous_build(self):
        self.add_native_source("#error intentional failure\n")
        self.seed_previous()
        before = self.state()
        self.invoke("--force", error="compile_failed")
        self.assertEqual(self.state(), before)

    def wait_for_reader(self, proc, out, err):
        # Opening a FIFO for writing succeeds only once innoextract or clang is
        # reading it. Keep it open without writing, so the tool cannot finish.
        deadline = time.monotonic() + 10
        while proc.poll() is None and time.monotonic() < deadline:
            try:
                return os.fdopen(os.open(self.root / "block.h", os.O_WRONLY | os.O_NONBLOCK), "wb")
            except OSError as error:
                if error.errno != errno.ENXIO:
                    raise
                time.sleep(0.02)
        out.seek(0)
        err.seek(0)
        self.fail(f"Tool did not open the FIFO: {out.read()}{err.read()}")

    def check_stop(self, stage, stop):
        args = ["--source", self.installer] if stage == "unpack" else ["--force"]
        before = self.state()
        with self.running(*args, as_json=(stop != "term")) as (proc, out, err):
            with self.wait_for_reader(proc, out, err):
                self.assertEqual(os.getpgid(proc.pid), proc.pid)
                if stage == "unpack":
                    self.invoke(error="already_running")
                if stop == "eof":
                    proc.stdin.close()
                else:
                    proc.terminate()
                self.assertEqual(proc.wait(timeout=5), 130)
                self.assert_group_gone(proc.pid)
            self.assertEqual(self.state(), before)

    def assert_group_gone(self, group):
        # Include grandchildren and allow init to reap them.
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            try:
                os.killpg(group, 0)
            except ProcessLookupError:
                return
            except PermissionError:  # macOS's answer for a group of zombies nobody has reaped yet
                pass
            time.sleep(0.02)
        self.fail(f"child left running in group {group}")

    def test_stop_unpack_and_exclusive_lock(self):
        self.seed_previous()
        os.mkfifo(self.root / "block.h")
        for stop in ("json-term", "eof", "term"):
            with self.subTest(stop=stop):
                self.check_stop("unpack", stop)

    @requires_clang
    def test_stop_compile(self):
        self.add_native_source('#include "../block.h"\n')
        self.seed_previous()
        os.mkfifo(self.root / "block.h")
        for stop in ("json-term", "eof", "term"):
            with self.subTest(stop=stop):
                self.check_stop("compile", stop)


if __name__ == "__main__":
    unittest.main()

"""Compile a translation into the library an app loads (runtime/game_module.h).

The flags are part of the build id (tools/recomp/build_id.py): the same C with
other flags is another game."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import subprocess

TARGET = "aarch64-macos.13.0"
FLAGS = ("-std=c11", "-O2", "-fPIC", "-w",
         "-fvisibility=hidden",           # the library exports its description only
         "-ffp-contract=off",             # x86 rounds a product before it is added to
         "-fno-strict-aliasing", "-fwrapv",
         "-fno-sanitize=all")             # zig cc turns some checks on by itself
LINK_FLAGS = ("-shared", "-Wl,-undefined,dynamic_lookup")  # the runtime is the app that loads it


def defines(game):
    """The guest's memory layout, as CMakeLists.txt gives it to the runtime."""
    return ["-DGUEST_IMAGE_BASE=%#xu" % game["image_base"], "-DGUEST_HEAP_BASE=%#xu" % game["heap_base"],
            "-DGUEST_SIZE=%#xu" % game["guest_size"], "-DGUEST_HEAP_EXTRA_BASE=%#xu" % game["heap_extra_base"],
            "-DGUEST_HEAP_EXTRA_SIZE=%#xu" % game["heap_extra_size"]]


class CompileError(Exception):
    pass


def run(command, env):
    result = subprocess.run(command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors="replace")
    if result.returncode:
        raise CompileError("%s\n%s" % (Path(command[-1]).name, result.stdout[-4000:]))


def build_library(cc, env, cfg, kit, generated, objects, output, build_id, jobs, progress):
    """`cc`: the compiler's command. `progress(done, total)` after every file."""
    generated, objects = Path(generated), Path(objects)
    game, translate = cfg["game"], cfg["translate"]
    common = [*cc, "-target", TARGET, *FLAGS, *defines(game), "-I", str(generated), "-I", str(kit / "runtime")]
    overrides = cfg.get("overrides_header")
    native = translate.get("native", {})
    if native.get("header"):
        overrides = Path(cfg["dir"]) / native["header"]
    if overrides:
        common += ["-DRECOMP_OVERRIDE_HEADER=\"%s\"" % overrides, "-I", str(Path(overrides).parent)]
    sources = [(p, ["-I", str(p.parent)]) for p in generated.rglob("*.c")]
    sources += [(Path(cfg["dir"]) / s, []) for s in native.get("sources", ())]
    # The longest first, so that no single file is left running at the end.
    sources.sort(key=lambda s: -s[0].stat().st_size)
    sources.append((kit / "runtime/game_image.c", ["-DRECOMP_GAME_BUILD_ID=\"%s\"" % build_id]))
    objects.mkdir(parents=True, exist_ok=True)
    results = [objects / ("%04d.o" % i) for i in range(len(sources))]
    pool = ThreadPoolExecutor(jobs)
    try:
        # A file's own folder goes first: a module has its own funcs.h beside its sources.
        tasks = [pool.submit(run, [common[0], *common[1:len(cc)], *extra, *common[len(cc):], "-c", "-o", str(o), str(src)], env)
                 for (src, extra), o in zip(sources, results)]
        for done, task in enumerate(as_completed(tasks), 1):
            task.result()
            progress(done, len(tasks))
    finally:
        pool.shutdown(cancel_futures=True)
    run([*cc, "-target", TARGET, *LINK_FLAGS, "-install_name", "@rpath/" + Path(output).name, "-o", str(output),
         *map(str, results)], env)

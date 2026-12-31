#!/usr/bin/env python3
"""Visit levels without playing to them: level_shot.py <a save made in Zoe's room> <level> [level...]

Each level gets a copy of the save with the level's id put in place of the room's, loaded by a scripted run in a
profile of its own under build/levels/<level>. The rest of the save does not fit the new level, so what a run shows
is the place and its rendering, not the story. Frames: build/levels/<level>/*.ppm, log: logs/run/level-<level>.log.
LIVE=1 opens one level in the real window instead (tools/visit.sh <level>)."""
import os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
pak = open('original/bin/res/init.pak', 'rb').read(); at = pak.index(b'data/generated/locations/nortlands_forest') - 99; ids = {}
for m in re.finditer(rb'data/generated/locations/([a-z_0-9]+)\.cdr\0', pak[at:at + 9000]):
    b = pak[at + m.start() - 14:at + m.start()]; ids[m[1].decode()] = b[-9:-4] if b[-4] >= 0x80 else b[-8:-3]
def patched(level):
    save = open(sys.argv[1], 'rb').read(); old = b'level\0\x01' + ids['castillo_home']
    if save.count(old) != 1: sys.exit('this save was not made in the room (castillo_home)')
    return save.replace(old, b'level\0\x01' + ids[level])
def live(level):
    """The real window with the owner's settings, in a profile of its own: skips the logos, presses Continue."""
    d = os.path.abspath(f'build/levels/{level}/live'); shutil.rmtree(d, ignore_errors=True); os.makedirs(d + '/saves')
    for f in ('prefs.dat', 'mod-settings.json'): shutil.copy('build/profile-app/' + f, d)
    open(d + '/saves/dreamfall_01.sav', 'wb').write(patched(level))
    open(d + '/script.txt', 'w').write(''.join(f'{t} key Escape\n' for t in range(2000, 11000, 2000)) + '12500 key Space\n15000 click 756 393\n')
    subprocess.run(['tools/run_app.sh', '0', 'live-' + level], env=dict(os.environ, RECOMP_PROFILE_DIR=d, RECOMP_APP_SCRIPT=d + '/script.txt', RECOMP_TRACE_FOG='1'))
def visit(level):
    d = f'build/levels/{level}'; shutil.rmtree(d, ignore_errors=True); os.makedirs(d + '/profile/saves')
    open(d + '/profile/saves/dreamfall_01.sav', 'wb').write(patched(level))
    shutil.copy('build/prefs-hw.dat', d + '/profile/prefs.dat')
    env = dict(os.environ, RECOMP_PROFILE_DIR=os.path.abspath(d + '/profile'), RECOMP_HOST_DUMP_DIR=os.path.abspath(d), RECOMP_SMOKE_SECONDS='58', RECOMP_TRACE_FOG='1')
    with open(f'logs/run/level-{level}.log', 'wb') as log:
        try: r = subprocess.run(['build/recomp/pop_smoke', '--script', 'tools/scripts/level.txt', 'original/dreamfall.exe'], env=env, stdout=log, stderr=subprocess.STDOUT, timeout=75).returncode
        except subprocess.TimeoutExpired: r = 'timeout'
    return level, r, sorted(f for f in os.listdir(d) if f.endswith('.ppm'))
if __name__ == '__main__':
    if len(sys.argv) < 3 or any(l not in ids for l in sys.argv[2:]): sys.exit(__doc__ + '\n\n' + ' '.join(ids))
    if os.environ.get('LIVE'): live(sys.argv[2]); sys.exit()
    with ThreadPoolExecutor(3) as ex:
        for r in ex.map(visit, sys.argv[2:]): print(*r)

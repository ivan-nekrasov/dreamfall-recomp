# Notes

## Executable
- dreamfall.exe: 4059136 bytes, PE32 x86, built 2007-08-17, base 0x400000, has .reloc, .text 3029978 bytes.
  sha256 ad646a5ce390553e52025a0745ef2df27badaedb5defd34b2a0241c07bd6d063
- The exe, binkw32, mss32, msvcr71 and msvcp71 are identical to the files in the GOG installer.
- No sign of copy protection: .text entropy 6.49, ordinary section names, no StarForce/SecuROM/SafeDisc strings.
- Engine: Shark 3D 4.10 (Spinor), D3D9, d3dx9_27, dinput8, Bink, Miles.
- Dinput.dll, Dinput8.dll, XInput1_3.dll and XInputPlus.ini in the source folder are a gamepad wrapper: not used.

## Translation
- Ghidra 12.1.3: 2 min 24 s. translate.py: 39 s, 27876 of 27876 functions, 30122 entry points, nothing withdrawn.
- 20 functions reached only through vtables are named in game.toml entry_points.
- Kit bug fixed: capstone writes FCOMPI/FUCOMPI where Ghidra writes FCOMIP/FUCOMIP, so every recovered function
  holding one was refused without a reason. The entry_points warning now says why a body was refused.
- 19 "listing gap" notes in translate-report.json: look there first after an odd failure.
- Library modules sit at 0x10000000..0x1030cfff (game.toml); rebased copies are in analysis/rebased. The rebased
  msvcr71 and msvcp71 are byte-identical to the Carbon port's, so their Ghidra listings were copied from it.
- Translator fixes: POP of a segment register, and FEMMS as a trap (CPUID never advertises 3DNow!).
- msseax.flt is left out: hardware EAX only, and six of its functions have jump tables that do not decode.

## Shaders
- Stored in the .pak files as D3D9 assembly text (vs/ps 1.1, 2.0, 3.0), with #define and `;` or `//` comments.
  No HLSL was found in uncompressed data. D3DXAssembleShader is called from 005e7310, D3DXCompileShader from
  005ed3a0 and D3DXCompileShaderFromFileA from 005ed8e0; the last two are stubs that log.
- kit/dx/d3d9_asm.cpp is our assembler. All 98 distinct shaders found pass the assembler, the decoder, the Metal
  generator and Apple's compiler (`tools/metal_check.mm`). That does NOT prove the picture is right.
- texbem, texm3x3pad, texm3x3tex and texm3x3vspec are Metal only; the CPU renderer lacks them. Signed bump-map
  texture formats are unchecked.

## Data
- .pak header `tlj_pack0001`; the data seen is not compressed. `tools/pak_census.py` counts signatures.
- 10885 DDS images: DXT1, DXT5, A8R8G8B8, one 8-bit format, 85 cube maps. No PNG or JPEG in the paks; the exe
  carries one 32x32 PNG (loaded by 005d17a1).
- Sound: PCM WAVE, mono, 11025-44100 Hz, and MP3.

## Runtime
- ReadFile ignored its OVERLAPPED argument and so the file offset; it now honours it and completes at once.
- Still stubs: waveIn/waveOut and console calls declared by the kit, and HLSL compilation.
- The game creates and binds its own shader objects; the kit only knew shaders bound by D3DX effects, so
  Create/Set/GetVertexShader and PixelShader were added, with FVF codes, private data, materials and GetTransform.
- Draws without shaders (videos, fades, shadow darkening) use the fixed-function pipeline: d3d9_ffp.cpp writes shader
  assembly for them. No light sources and no generated texture coordinates. RECOMP_TRACE_FFP=1 logs the first 40.
- Transforms must start as identity matrices: the game never sets them for its full-screen quads.
- The black full-screen quad drawn each frame is stencil shadow darkening, not a fade.
- Kit bug fixed: CVTTSS2SI read its float source as a double (29 uses here); the visible symptom was a Bink volume of 0.
- Miles needs DirectSoundEnumerateA; without it the game decides there is no sound card and mutes everything.
- tools/find_missed.py lists code that relocations name and the translation lacks. It found 125 Miles routines (the
  whole MSSMIXER section and the "Miles Stream" thread among them), now in game.toml entry_points. What it still lists
  in the exe and the Microsoft DLLs is nearly all C++ catch blocks (see the known problem with C++ exceptions), and
  deleting destructors in msvcp71.
- Kit bugs fixed on the way: recovered LOCK instructions lost their operands, and a configured entry in a section
  after the last listed function got an end before its start.

## Known problems & test status (2026-12-31)
- Not implemented and called by the game: SetSoftwareVertexProcessing (no effect here), and a DirectInput GetObjectInfo that returns 0x80070002.
- Not systematically A/B-compared with Windows XP yet: lighting, shadows, water, reflections, 3D sound, video timing.
- Playthrough status: opening videos, menus, saving/loading with thumbnails, early Casablanca scenes, Northlands forest combat (`nortlands_forest`), and spot-checked levels (`guardians_realm`, `dark_peoples_city_harbour`, `the_winter`, `south_gate_day`) run cleanly on Apple M4 Pro. A full start-to-credits playthrough and testing on M1/M2/M3 Macs are still pending.
- The turquoise panel in Zoe's room is her television (zoe_tvscreen.bik has that background). It froze because
  BinkNextFrame ran past the last frame; binkw32 goes back to frame 1 there, and now so do we.
- Frame rate at 3024x1964 on M4 Pro: ~110-120 fps in normal play (up to 175-285 fps uncapped in `dark_peoples_city_harbour` depending on picture enhancements).
- COM leak check: 2808 live COM objects across 4 level transitions (no monotonic growth observed).

## C++ exceptions
- MSVC 7.1 frames: every function that publishes a registration (4112 of them), and every caller of _EH_prolog and
  __SEH_prolog, takes a host checkpoint. msvcr71's own code finds the handler, runs the catch block and leaves through
  _JumpToContinuation, where the runtime goes back to that checkpoint (kit/runtime/seh.cpp). The runtime puts the
  dispatcher's own registration on the chain while a handler runs, because the CRT relinks it.
- All 339 catch blocks of the exe are catch (...). All but two (00540bf9, 00653acc) throw again, so an engine error
  normally ends the game on Windows too.
- RECOMP_TEST_THROW=53ed00,53f140,<part of a file, import or method name> makes the game raise its own error there.

## Gamepad
- 00402700 maps buttons by the DirectInput product name; it knows Xbox 360, Xbox, Logitech, Saitek, Thrustmaster and
  others. The virtual pad reports "Controller (XBOX 360 For Windows)" with that driver's order ([controls.native]).
- Verified with a real controller. The game imports no XInput, so there is no rumble to pass on.

## Display modes and languages
- The game keeps an index into the adapter's mode list. With one mode offered, 1024x768 was not in it and the video
  menu showed what lay outside the list ("1 x 21"). The list now follows the screen, up to its own size.
- 2560x1600 renders the menu in 16:10 without stretching (aspect "auto"), and so does 3024x1964, the whole panel of a
  14" MacBook Pro. In-game widescreen is still to be looked at.
- [settings] under_notch in game.toml: a macOS full-screen space keeps the strip beside the camera housing black, so
  full screen is SDL's borderless window over the whole panel instead.
- Settings are written to prefs.dat only on leaving the options through Exit and answering Yes to "save changes"
  (004fefe0 sets a three-frame countdown, 004328c0 writes). Apply alone does not save; that is the game's design.
  tools/scripts/save-settings.txt plays that path.
- Closing the window ends with exit code 3: on WM_QUIT the engine calls raise(SIGINT). Quitting from the menu gives 0.
- 0040f5e0 collects voice languages from `bin/res/vox_??_*.pak`. The options menu has a voice switch (audio_prev,
  audio_next, audio_apply), built only when there is more than one. For a second language copy its files in under
  that name, for example vox_en_00.pak to vox_en_04.pak.

- Pace: with no frame limit (F10) and the game's vertical sync on, frames follow the display's refresh slots, and that is
  what a new player gets. On a 120 Hz panel: 120.0 fps, none dropped. With both off, 400 of 2400 frames were shown in
  5 s (80 fps) for twice the cycles. A fixed limit of 120 would draw frames in vain on a 60 Hz display.

## Pointer lag
- By default the game draws its own cursor, so the pointer is as late as the picture: about three frames (the overlay
  showed 52 ms at 60 fps). Its "hardware mouse" option uses SetCursorProperties/ShowCursor, now a real system cursor that capture no
  longer hides; verified on screen without lag.

- The game acquires the mouse with DISCL_EXCLUSIVE, which on Windows lowers user32's ShowCursor count by one. 0041bf60
  relies on it: in menus it calls ShowCursor(TRUE) until that returns 0, in play ShowCursor(FALSE) once. The kit ignored
  the flag, so the count ran away upwards and the hardware cursor never hid. tools/scripts/pointer.txt plays it.
- While the mouse is held exclusively and no pointer is shown, DirectInput gets the mouse's own movement (SDL relative
  mode), which has no screen edges; before, the camera stopped when the hidden pointer reached one.
- The game places the pointer on menu items itself (SetCursorPos from 0043de40). The host maps that through the layout,
  not through its idea of the display mode, which stays 640x480 for a Direct3D 9 game.
- Every menu does that on opening, whatever device was used last: the pointer jumps to the default item by the game's
  design (004f6082, 004fabb8) and kept as-is for authenticity.
- Full screen on a single display sets no confinement: macOS kept applying the one given while the window was small.
- RECOMP_APP_SCRIPT=<file> plays keys and clicks in the real window and reports the pointer (kit/host/sdl/main.cpp).

## Visiting levels
- A save names its level by an id that init.pak lists beside data/generated/locations/<level>.cdr. tools/level_shot.py
  puts another level's id into a copy of a save made in Zoe's room: tools/visit.sh <level> opens it in the window,
  level_shot.py <save> <level>... takes frames. The rest of the save does not match, so the story may misbehave there.
- Fog in the six outdoor levels tried is table fog, exponential, from w (RECOMP_TRACE_FOG=1). None of them set a clip
  plane.

## Checks against Metal
- MTL_DEBUG_LAYER=1 MTL_DEBUG_LAYER_ERROR_MODE=nslog before any tool logs every misuse of Metal and goes on. The game is
  clean in the levels tried; what host_tests prints comes from the kit's compositor (an array declared longer than bound).
- The game clears depth to -1024 at times; Direct3D 9 depth buffers hold 0..1, so Clear clamps it.
- 00785d54 is the control mode (0 gamepad, 1 keyboard and mouse), written in five places. 00434090 only switches it back to
  the mouse; it is no dead zone, so slow camera movement is not lost at 120 fps.
- RtlUnwind that collides with its own target steps past it on Windows too (Wine and ReactOS sources): kept so.
- Texture quality below the top setting skips levels through D3DX_SKIP_DDS_MIP_LEVELS (005c60d0); setting 3 skips none.
- The materials with parallax and detail maps ask for pixel shader 3.0, which the port reports, so they are in use.

## Picture settings
- mods/core/picture/mod.toml lists them, F10 shows them, d3d9_metal.mm reads them once a frame (read_picture). They are
  on by default; "Improved picture: Off" gives the game's own picture. RECOMP_CORE_MODS_DIR=mods/core for pop_smoke.
- Leaves: alpha-tested draws (GREATER 128, no blending, alpha not written) test alpha for each of the four samples and
  shade once (pixel_source, soft). Shading every sample looked the same and halved the speed of the harbour.
- Fine colours: 8-bit targets become RGBA16Float, rounded with a fixed half-step noise at the end (finish_fs).
- HDR: 0.5-5% of the picture is computed past white, up to four times and more; 8 bits cut it off. Only the frame itself
  keeps it. The glow's inputs stay clamped, or its halo swallows a flame.
- HDR keeps the colours of the 8-bit picture, clipped to white where that is, and only multiplies them (finish_fs).
  Compressing the unclipped light by its largest channel turned white into red: the other channels fell below white.
  The share of the picture that is past white holds the brightness back (measure_past_white), or fog glares.
- An HDR frame has no 8-bit copy; read_presented divides the brightness out again for the pictures of saves.
- GPU time in the harbour, unlimited: 285 fps as the game draws it, 198 with the leaves, 175 with HDR as well.
- RECOMP_HDR_DUMP=<dir> with RECOMP_D3D9_STATS=1 writes the HDR picture as half floats.
- True proportions: 00434150 answers 16:10 on a 3024x1964 panel (~4% off). Present writes the real ratio over the
  two constants it returns (game.toml wide_ratios); 0041cee0 tells a wide screen by the same first constant.
- Render scale 1.5 runs at about 80 fps in dark_peoples_city_harbour, so 1x is the default. The size of the glow does not
  change with it. All targets of the game are as large as the screen; the glow uses a quarter of one.
- Movies: MetalFX makes edges a little crisper and compression blocks too; off by default.
- RECOMP_HDR_FORCE=<headroom> with RECOMP_D3D9_STATS=1 reports how much is past white in a run without a display.

## The application
- ./build.sh makes dist/Dreamfall.app: the engine (kit/tools/build.py), the tools it carries (kit/builder/toolchain.py)
  and the package (kit/tools/package_mac.py). None of it needs the game. kit/tools/check_package.py proves it.
- kit/builder/build_game.py turns the player's copy into <data>/game and <data>/bin/<build id>. The app runs it from
  its first window (kit/host/setup/setup_mac.mm). By hand, for a run from this folder:
  `.venv/bin/python kit/builder/build_game.py --game-dir . --data build/data --source original`
- The data folder is ~/Library/Application Support/DreamfallRecomp, build/data for an app inside this folder, or
  RECOMP_DATA_DIR. RECOMP_SETUP_SOURCE=<installer> starts the first window as if the file had been dropped on it.
- The build id is a hash of the translator, the manifests, the parts of game.toml that shape the code, the runtime
  headers the generated C includes and the compiler's flags (kit/tools/recomp/build_id.py). A library exports one
  structure (kit/runtime/game_image.h) and takes the runtime from the app that loads it.
- Times on an M4 Pro: unpacking 2 min, listings 2 s, translation 15 s, 196 files compiled in 55 s. zig cc takes up to
  750 MB per file.
- Quarantine follows every copy of a downloaded file on macOS 27 (cp -X and ditto --noqtn too) and stops a nested
  program until it is approved by itself, so the app runs its tools from a copy it has cleared of the mark.
- Contraction of a*b+c is off (-ffp-contract=off): x86 rounds the product first. v0.1.0 had 200 fused instructions.
- app/game_icon.mm draws the Dock icon from startup.pak into <data>/icon.icns; the app's own icon has no game art.
- Shaders seen once are kept in the profile (shaders/) and compiled at the start: 2.9 s of hitches in the first visit of
  a level, 0.07 s in the second. build/warm holds those of a dozen levels for a new profile; they come from the game, so
  they stay out of git.

## Left in the files by the developers
- init.pak still maps the debug keys (F1 help, F2 god, F3 frame rate, F5 info, F7 IK, F8 collision wire, F9 GUI,
  F10 geometry, F11 field of view, Scroll Lock console, F and C for the god position). The release build answers none of
  them: 004231a1 sends godcontroller, cameracreator, inputconsole, multiinput_god, debugrenderingtoggler and
  debuglinedrawer to one empty module. State 3 of 00785d98, once the debug menu, is the main menu.
- Levels in the list without a pak: dreamworld, secondplace, arnleifstest, jarls_dojo, test_scene_audio,
  jarls_combat_test. Videos nothing names: ma_friendware (a French publisher's logo), wati_screenfx_* corners, *_low.

## Saves
- The picture of a save is GetFrontBufferData, read at screen size and shrunk by the game (005c7320). Saves made before
  2026-12-30 22:14 hold a black picture. tools/scripts/save-game.txt plays saving.
- The date is shown through the C library's localtime, so GetTimeZoneInformation now describes the host's zone, clock
  changes included; it used to answer UTC.

## Simplifications to replace when they matter
- Overlapped reads complete at once instead of in the background.
- The fixed-function path has no light sources and no generated texture coordinates.
- HLSL compilation is a stub (Dreamfall uses D3D9 assembly shaders, not HLSL). RegisterHotKey, ChangeDisplaySettingsEx
  and keyboard-layout calls report success. msseax.flt (hardware EAX) is left out.

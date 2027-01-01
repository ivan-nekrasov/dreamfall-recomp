// layout.h - where this executable's resources and the player's profile live:
// a macOS bundle's Contents/Resources, a resources/ directory beside the
// executable (the Windows and Linux archives), or a developer checkout found
// above the executable. Computed once from os_exe_path(), except that
// RECOMP_RESOURCES_DIR (like RECOMP_PROFILE_DIR for the profile) wins over
// the computed resources directory whenever it is set: the Android host
// names its app data folder there, having no executable path to go by.
#pragma once
#include <string>

struct HostLayout {
    std::string resources_dir; // "" when nothing was found
    std::string profile_dir;   // settings, saves, game-path.txt
    std::string checkout_root; // "" outside a checkout
    // What builder/build_game.py made of the player's copy: game/ (its files)
    // and bin/<build id>/ (its code). RECOMP_DATA_DIR, else the per-user data
    // directory, or <checkout>/build/data in a developer run.
    std::string data_dir;
    // A developer run's outputs: the executable's own recomp/ directory when
    // it runs from one (a second build root, such as a cross build's), else
    // <checkout>/build/recomp.
    std::string build_dir;
    bool developer = false; // checkout_root is set
};
const HostLayout &host_layout();
// resources_dir + "/" + rel, with the developer mapping for the names
// "mods/core", "texture-pack", "classic-modes.json", "general-midi.sf2",
// "symbols.json" and "controls" (the game's on-screen controls layouts: a
// game repository's layouts/); "" when unknown.
std::string host_resource(const char *rel);
// A path game.toml's directory is the base of (the RECOMP_DEVELOPER_*_REL
// macros), in a developer run; "" elsewhere. Binaries carry only the relative
// spelling, so nothing of the machine that built them reaches a player.
std::string host_developer_path(const char *relative);
// The folder of the loaded game library (runtime/game_module.cpp), which also
// holds its symbols.json and modules/; "" when the host links the translation in.
void host_set_translation_dir(const char *dir);
const std::string &host_translation_dir();
// A file the host writes during a run (the emulated registry, the run
// record): <build_dir>/<name> in developer mode, else
// <profile_dir>/<name>.
std::string host_state_file(const char *name);
// Test seam: recompute from this executable path and the current environment
// (nullptr restores the real path). Not thread-safe; tests only.
void host_layout_set_exe_path_for_test(const char *exe_path);

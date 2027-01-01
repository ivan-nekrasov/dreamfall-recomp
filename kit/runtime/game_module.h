// game_module.h - loads the translated game from a library, for hosts that ship without it.
//
// The library lives in a directory named after its build id, so a library made
// by another translator or for another runtime ABI is never opened.
#pragma once
#include <string>

enum class GameModuleState {
    Ready,
    Missing,  // nothing has been built yet
    Outdated, // only builds for another version of this app: build again
    Broken,   // the right build is there and does not load
};

// The id this host was built for.
const char *game_module_build_id();
// Where its library belongs: <data_dir>/bin/<id>.
std::string game_module_dir();
// Whether a library for this build is present, without opening it.
GameModuleState game_module_state();
// Loads it and makes it the image in use. `error` says why not, for a person.
GameModuleState game_module_load(std::string &error);

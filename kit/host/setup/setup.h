// setup.h - the window a player meets before the game is on their Mac (macOS).
//
// The app ships without the game. This window takes the player's own copy,
// hands it to builder/build_game.py inside the bundle and shows how far it is.
// After an update that needs the game built again it does the same by itself.
#pragma once
#include <string>

struct SetupNeeds {
    bool game = false;  // there are no game files: ask the player for them
    bool build = false; // there are, but no game library this app can load
    bool files = false; // nothing: the player asks where the files are (the app's menu > Game Files…)
    bool again = false; // there is one, and it does not load
    std::string error;  // it was built a moment ago and still does not load: say so instead of trying forever
    std::string source; // game files found elsewhere, to be offered to the player (v0.1 played them in place)
};

// Runs the window until the game is ready or the player gives up. When the
// game is ready the app has been started again and this process should exit;
// the return value is its exit code.
int setup_run(const SetupNeeds &needs);

// Starts the app again on a page that says what is wrong and offers to build the game again or to
// take its files anew. For damage that shows only when the game is loaded.
void setup_repair(const std::string &error);

// In the running game: the app menu's item that opens the page about its files. The same page opens
// when Option is held while the app starts.
void setup_add_menu();
bool setup_wants_files();

// This copy of the app runs from a disk image, or from where macOS puts a download that was never
// moved: it would be gone after a restart. The window offers to move it.
bool setup_must_move();

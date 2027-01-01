// game_icon.h - the Dock icon, drawn from the player's own game files (macOS).
//
// The app is sealed by its signature and holds nothing of the game, so the
// picture is made once, kept in the data folder and shown while the app runs.
// A game provides game_icon_write in its repository's app/; without one the
// app keeps the icon it came with.
#pragma once
#include <string>

bool game_icon_write(const std::string &game_dir, const std::string &out_icns, std::string *error);

// Shows <data_dir>/icon.icns in the Dock, drawing it first when it is not there.
void game_icon_show();

#!/bin/zsh
# Open the game in the real window at a level: visit.sh <level>; without one, the list. Uses a copy of the owner's
# settings and a save made in Zoe's room (build/room.sav); the owner's own saves are not touched.
cd "$(dirname "$0")/.."; [[ -n $1 ]] && export LIVE=1; .venv/bin/python tools/level_shot.py build/room.sav $1

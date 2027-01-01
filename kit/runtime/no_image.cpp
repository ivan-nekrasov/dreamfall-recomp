// no_image.cpp - what a host without a translation has in its place (runtime/game_image.h).
#include "game_image.h"

#include <stdio.h>

namespace {

void missing(X86 *, uint32_t target) {
    fprintf(stderr, "[game] %08x was called, and no translated game is loaded\n", target);
}
const uint32_t g_zero = 0;
const RecompGameImage g_none = {
    .build_id = "",
    .func_count = &g_zero,
    .call = missing,
    .jump = missing,
    .index_of = [](uint32_t) -> int32_t { return -1; },
    .is_call_return = [](uint32_t) { return 0; },
    .thunk_target_kind = [](uint32_t) { return 0; },
    .override_count = []() -> uint32_t { return 0; },
    .override_hash = []() -> uint64_t { return 0; },
    .operand_redirect_count = &g_zero,
    .data_seed_count = &g_zero,
    .module_count = &g_zero,
};

} // namespace

extern "C" {
const RecompGameImage *recomp_no_image(void) {
    return &g_none;
}
// Replaced by the translation's own, or by the loaded library's (game_module.cpp).
__attribute__((weak)) const RecompGameImage *recomp_image(void) {
    return &g_none;
}
// Replaced by a host that runs the game's animations at the display's rate (mods/animation_timing.cpp).
__attribute__((weak)) uint32_t recomp_visual_animation_tick(uint32_t original_tick) {
    return original_tick;
}
}

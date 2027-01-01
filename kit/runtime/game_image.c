/* game_image.c - compiled with the translation: describes its generated tables. */
#include "game_image.h"
#include "thunks.h"

#include <setjmp.h>

extern const uint32_t recomp_operand_redirect_pairs[], recomp_operand_redirect_count;
extern const uint32_t recomp_data_seed_pairs[], recomp_data_seed_count;

#ifdef RECOMP_GAME_BUILD_ID /* a library of its own (builder/build_game.py) */

#if defined(__APPLE__) && defined(__aarch64__)
/* A guest exception longjmps between the library and the runtime, which another compiler built. */
_Static_assert(sizeof(jmp_buf) == 192, "jmp_buf differs from the macOS SDK's");
#endif

/* The modules' constructors run while the library is being opened, before anyone has seen its build id.
 * They land here, and the host takes the list once it has accepted the library. */
static const RecompModule *g_modules[64];
static uint32_t g_module_count;
void recomp_module_register(const RecompModule *m) {
    if (g_module_count < sizeof g_modules / sizeof *g_modules)
        g_modules[g_module_count++] = m;
}

#else
#define RECOMP_GAME_BUILD_ID ""
static const RecompModule *const g_modules[1];
static const uint32_t g_module_count = 0;
#endif

extern const RecompGameImage recomp_game_image;
__attribute__((visibility("default"), used)) const RecompGameImage recomp_game_image = {
    RECOMP_GAME_BUILD_ID,
    &recomp_func_count,
    recomp_func_addrs,
    recomp_base_ptrs,
    recomp_hook_ptrs,
    recomp_hooked,
    recomp_call,
    recomp_jump,
    recomp_index_of,
    recomp_is_call_return,
    recomp_thunk_target_kind,
    recomp_override_count,
    recomp_override_hash,
    recomp_operand_redirect_pairs,
    &recomp_operand_redirect_count,
    recomp_data_seed_pairs,
    &recomp_data_seed_count,
    g_modules,
    &g_module_count,
};

/* For a host that links the translation in; a library keeps this one to itself. */
const RecompGameImage *recomp_image(void) {
    return &recomp_game_image;
}

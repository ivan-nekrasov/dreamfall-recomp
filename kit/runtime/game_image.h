/* game_image.h - the one door between the engine and the translated game.
 *
 * The translation's tables and entry points (generated table.c) are described
 * by a single constant structure. A host that links the translation reaches it
 * directly; one that ships without game code ([game] library in game.toml)
 * loads it from a library built on the player's Mac (runtime/game_module.h).
 *
 * This header, game_image.c and the runtime headers the generated code
 * includes are the ABI. tools/recomp/build_id.py hashes them, together with
 * the translator and its inputs, into the build id both sides carry. */
#ifndef RECOMP_GAME_IMAGE_H
#define RECOMP_GAME_IMAGE_H

#include "x86.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct RecompGameImage {
    const char *build_id;
    const uint32_t *func_count;
    const uint32_t *func_addrs;
    void (*const *base_ptrs)(X86 *c);
    RecompHookFn *hook_ptrs;
    uint8_t *hooked;
    void (*call)(X86 *c, uint32_t target);
    void (*jump)(X86 *c, uint32_t target);
    int32_t (*index_of)(uint32_t addr);
    int (*is_call_return)(uint32_t target);
    int (*thunk_target_kind)(uint32_t target);
    uint32_t (*override_count)(void);
    uint64_t (*override_hash)(void);
    /* {from, to} and {address, value} pairs the loader applies to a fresh image. */
    const uint32_t *operand_redirects, *operand_redirect_count;
    const uint32_t *data_seeds, *data_seed_count;
    /* The auxiliary modules of a library; a host that links them in registers them itself. */
    const RecompModule *const *modules;
    const uint32_t *module_count;
} RecompGameImage;

/* The only symbol a game library exports. */
#define RECOMP_GAME_IMAGE_SYMBOL "recomp_game_image"

/* The image in use: an empty one in a host without a translation, or before its library is loaded. */
const RecompGameImage *recomp_image(void);
const RecompGameImage *recomp_no_image(void);

#ifdef __cplusplus
}
#endif
#endif

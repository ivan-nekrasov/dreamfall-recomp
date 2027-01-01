/* A game library with one function and one module, for game_module_tests.cpp:
 * the real game_image.c over the smallest table.c there can be. */
#include "game_image.h"
#include "thunks.h"

static void fn(X86 *c) {
    (void)c;
}
const uint32_t recomp_func_addrs[1] = {0x401000u};
const uint32_t recomp_func_count = 1;
void (*const recomp_base_ptrs[1])(X86 *) = {fn};
RecompHookFn recomp_hook_ptrs[1];
uint8_t recomp_hooked[1];
const uint32_t recomp_operand_redirect_pairs[2], recomp_operand_redirect_count = 0;
const uint32_t recomp_data_seed_pairs[2], recomp_data_seed_count = 0;

void recomp_call(X86 *c, uint32_t target) {
    (void)target;
    fn(c);
}
void recomp_jump(X86 *c, uint32_t target) {
    recomp_call(c, target);
}
int32_t recomp_index_of(uint32_t addr) {
    return addr == 0x401000u ? 0 : -1;
}
int recomp_is_call_return(uint32_t target) {
    return target == 0;
}
int recomp_thunk_target_kind(uint32_t target) {
    return target == 0x401000u;
}
uint32_t recomp_override_count(void) {
    return 0;
}
uint64_t recomp_override_hash(void) {
    return 0;
}

static const RecompModule module = {.name = "fixture.dll"};
__attribute__((constructor)) static void register_module(void) {
    recomp_module_register(&module);
}

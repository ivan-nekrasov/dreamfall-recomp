#include "game_module.h"
#include "game_config.h"
#include "game_image.h"
#include "layout.h"
#include "thunks.h"

#include "../platform/os.h"

#include <stdio.h>
#include <string.h>

#ifndef RECOMP_GAME_BUILD_ID
#error "game_module.cpp needs RECOMP_GAME_BUILD_ID (cmake/Translate.cmake)"
#endif

namespace {

const RecompGameImage *g_image = recomp_no_image();

std::string builds_dir() {
    return host_layout().data_dir + "/bin";
}

std::string library_in(const std::string &dir) {
    return dir + "/" RECOMP_GAME_LIBRARY;
}

bool is_file(const std::string &path) {
    OsStat st;
    return os_stat(path.c_str(), &st) == 0 && st.is_regular;
}

} // namespace

const char *game_module_build_id() {
    return RECOMP_GAME_BUILD_ID;
}

std::string game_module_dir() {
    return builds_dir() + "/" RECOMP_GAME_BUILD_ID;
}

GameModuleState game_module_state() {
    if (is_file(library_in(game_module_dir())))
        return GameModuleState::Ready;
    struct Search {
        std::string root;
        bool other = false;
    } search{builds_dir()};
    os_listdir(
        search.root.c_str(),
        [](const char *name, void *user) {
            auto *s = static_cast<Search *>(user);
            s->other = s->other || (name[0] != '.' && is_file(library_in(s->root + "/" + name)));
            return s->other ? 1 : 0; // nonzero stops the walk
        },
        &search);
    return search.other ? GameModuleState::Outdated : GameModuleState::Missing;
}

GameModuleState game_module_load(std::string &error) {
    const GameModuleState state = game_module_state();
    if (state != GameModuleState::Ready) {
        error =
            state == GameModuleState::Outdated
                ? "The game was built for another version of this app and has to be built again."
                : "The game has not been built on this Mac yet.";
        return state;
    }
    const std::string dir = game_module_dir();
    void *library = os_dlopen(library_in(dir).c_str());
    if (!library) {
        error = std::string("The built game could not be loaded: ") + os_dlerror();
        return GameModuleState::Broken;
    }
    auto *image = static_cast<const RecompGameImage *>(os_dlsym(library, RECOMP_GAME_IMAGE_SYMBOL));
    if (!image || strcmp(image->build_id, RECOMP_GAME_BUILD_ID) != 0) {
        error = "The built game is damaged and has to be built again.";
        os_dlclose(library);
        return GameModuleState::Broken;
    }
    g_image = image;
    for (uint32_t i = 0; i < *image->module_count; ++i)
        recomp_module_register(image->modules[i]);
    host_set_translation_dir(dir.c_str());
    return GameModuleState::Ready;
}

// What the generated table.c defines in a host that links the translation.
extern "C" {
const RecompGameImage *recomp_image(void) {
    return g_image;
}
void recomp_call(X86 *c, uint32_t target) {
    g_image->call(c, target);
}
void recomp_jump(X86 *c, uint32_t target) {
    g_image->jump(c, target);
}
int32_t recomp_index_of(uint32_t addr) {
    return g_image->index_of(addr);
}
int recomp_is_call_return(uint32_t target) {
    return g_image->is_call_return(target);
}
int recomp_thunk_target_kind(uint32_t target) {
    return g_image->thunk_target_kind(target);
}
uint32_t recomp_override_count(void) {
    return g_image->override_count();
}
uint64_t recomp_override_hash(void) {
    return g_image->override_hash();
}
}

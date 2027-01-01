// The game library's life in an installed app: absent, made for another
// version, damaged, wrongly labelled, loaded.
#include "../game_image.h"
#include "../game_module.h"
#include "../layout.h"
#include "game_config.h"

#include "../../platform/os.h"

#include <stdio.h>
#include <string>

static int g_failures = 0;
static int g_registered = 0;
// The runtime's registry (cpu.cpp), counting: a refused library must leave nothing in it.
extern "C" void recomp_module_register(const RecompModule *) {
    ++g_registered;
}
#define CHECK(c)                                                                                   \
    do {                                                                                           \
        if (!(c)) {                                                                                \
            fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #c);                                \
            ++g_failures;                                                                          \
        }                                                                                          \
    } while (0)

static bool copy_file(const char *from, const std::string &to) {
    FILE *in = fopen(from, "rb"), *out = fopen(to.c_str(), "wb");
    char buf[65536];
    size_t n = 0;
    while (in && out && (n = fread(buf, 1, sizeof buf, in)) > 0)
        fwrite(buf, 1, n, out);
    const bool ok = in && out;
    if (in)
        fclose(in);
    if (out)
        fclose(out);
    return ok;
}

// argv: a library with this build's id, one with another id.
int main(int argc, char **argv) {
    if (argc != 3)
        return 2;
    char dir[512];
    snprintf(dir, sizeof dir, "%s/game-module-XXXXXX", os_temp_dir());
    CHECK(os_mkdtemp(dir) == 0);
    const std::string root = dir;
    os_setenv("RECOMP_DATA_DIR", dir);
    host_layout_set_exe_path_for_test((root + "/App.app/Contents/MacOS/App").c_str());
    CHECK(!host_layout().developer);
    CHECK(game_module_dir() == root + "/bin/" + game_module_build_id());

    std::string error;
    CHECK(*recomp_image()->func_count == 0); // an image is always there to ask
    CHECK(recomp_index_of(0x401000) == -1);
    CHECK(game_module_load(error) == GameModuleState::Missing);

    os_mkdir((root + "/bin").c_str());
    os_mkdir((root + "/bin/another").c_str());
    CHECK(copy_file(argv[1], root + "/bin/another/" RECOMP_GAME_LIBRARY));
    CHECK(game_module_load(error) == GameModuleState::Outdated);
    CHECK(!error.empty());

    const std::string library = game_module_dir() + "/" RECOMP_GAME_LIBRARY;
    os_mkdir(game_module_dir().c_str());
    FILE *f = fopen(library.c_str(), "wb");
    fputs("not a library", f);
    fclose(f);
    CHECK(game_module_load(error) == GameModuleState::Broken);

    // Each file is a new one: the loader may remember a path it has mapped.
    os_unlink(library.c_str());
    CHECK(copy_file(argv[2], library));
    CHECK(game_module_load(error) == GameModuleState::Broken);
    CHECK(*recomp_image()->func_count == 0);

    CHECK(g_registered == 0);

    os_unlink(library.c_str());
    CHECK(copy_file(argv[1], library));
    CHECK(game_module_load(error) == GameModuleState::Ready);
    CHECK(*recomp_image()->func_count == 1);
    CHECK(recomp_index_of(0x401000) == 0);
    CHECK(g_registered == 1);
    CHECK(host_resource("symbols.json") == game_module_dir() + "/symbols.json");

    printf("game_module_tests: %s\n", g_failures ? "FAILED" : "passed");
    return g_failures ? 1 : 0;
}

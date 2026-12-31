// d3d9_asm_tests.cpp - the shader assembler against documented token streams, its error
// messages, and (given files) every program through the decoder and the Metal generator.
#include "../d3d9_asm.h"
#include "../d3d9_ffp.h"
#include "../d3d9_msl.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <sstream>

static int failures = 0;
using Tokens = std::vector<uint32_t>;

static void same(const char *what, const std::string &text, const Tokens &want, const d9asm::Options &o = {}) {
    Tokens got;
    std::string e;
    const bool ok = d9asm::assemble(text, o, got, e);
    if (ok && got == want)
        return;
    ++failures;
    printf("FAIL %s: %s\n  got ", what, e.c_str());
    for (uint32_t t : got)
        printf("%08x ", t);
    printf("\n  want ");
    for (uint32_t t : want)
        printf("%08x ", t);
    printf("\n");
}
static void refuses(const std::string &text, const std::string &part) {
    Tokens got;
    std::string e;
    if (d9asm::assemble(text, {}, got, e) || e.find(part) == std::string::npos) {
        ++failures;
        printf("FAIL expected an error with '%s', got '%s'\n", part.c_str(), e.c_str());
    }
}

// The program as Metal source; an empty string and a failure when it does not translate.
static std::string metal(const char *what, const std::string &text, const d9msl::PixelVariant &v = {}, bool soft = false) {
    Tokens t;
    std::string e, msl;
    if (d9asm::assemble(text, {}, t, e)) {
        std::vector<uint8_t> code(t.size() * 4);
        memcpy(code.data(), t.data(), code.size());
        const d9sh::Program &p = d9sh::program_for(code);
        if (p.ok && (p.pixel ? d9msl::pixel_source(p, v, &msl, &e, soft) : d9msl::vertex_source(p, &msl, &e))) {
            if (const char *dir = getenv("MSL_DIR")) // for tools/metal_check.mm
                std::ofstream(std::string(dir) + "/" + what + ".metal") << msl;
            return msl;
        }
        e += p.why;
    }
    ++failures;
    printf("FAIL %s: %s\n%s\n", what, e.c_str(), text.c_str());
    return "";
}
static void has(const char *what, const std::string &text, const std::string &part) {
    if (text.empty() || text.find(part) != std::string::npos)
        return;
    ++failures;
    printf("FAIL %s: no '%s' in\n%s\n", what, part.c_str(), text.c_str());
}
static void fixed_function() {
    using namespace d9ffp;
    Stage off[8] = {};
    for (Stage &s : off)
        s.color_op = s.alpha_op = 1; // D3DTOP_DISABLE
    // Every operation the pipeline knows, over a texture, the vertex colour and the factor.
    for (uint32_t op = 2; op <= 24; ++op) {
        if (op == 22 || op == 23)
            continue; // the bump maps are texbem, not an operation on colours
        Stage s[8];
        std::copy(off, off + 8, s);
        s[0] = {op, 2, 0, 2, 2, 0, 0, 0, true, false};
        s[1] = {op, 1, 3, op, 1, 3, 1, 0, false, false};
        metal(("ffp-op-" + std::to_string(op)).c_str(), pixel_program(s));
    }
    Stage s[8];
    std::copy(off, off + 8, s);
    s[0] = {4, 2, 0, 4, 2, 0, 0, 0, true, true};
    d9msl::PixelVariant cube;
    cube.cube_mask = 1;
    has("ffp cube", metal("ffp-cube", pixel_program(s), cube), "texturecube");
    // Transformed vertices: a zero rhw must not become a division by zero.
    for (bool transformed : {false, true}) {
        std::vector<Element> e = {{transformed ? 9u : 0u, 0}, {10, 0}};
        for (uint32_t i = 0; i < 8; ++i)
            e.push_back({5, i});
        const std::string text = vertex_program(e, s);
        metal(transformed ? "ffp-vs-transformed" : "ffp-vs", text);
        for (uint32_t i = 0; i < 8; ++i) // a game's own pixel shader reads any of them
            has("ffp coordinates", text, "oT" + std::to_string(i));
    }
}

int main(int argc, char **argv) {
    fixed_function();
    has("dcl_cube", metal("dcl-cube", "ps_2_0\ndcl t0.xyz\ndcl_cube s0\ntexld r0, t0, s0\nmov oC0, r0"), "texturecube");
    has("texldp", metal("texldp", "ps_2_0\ndcl t0\ndcl_2d s0\ntexldp r0, t0, s0\nmov oC0, r0"), ".w");
    has("fog of no depth", metal("fog-ps", "ps_1_1\nmov r0, v0"), "P.fog_end == P.fog_start");
    has("alpha test by sample", metal("soft-ps1", "ps_1_1\ntex t0\ntex t1\nmul r0.rgb, t0, v0\n+mov r0.a, t0.a\nadd r0.rgb, r0, t1", {}, true),
        "[[sample_mask]]");
    metal("soft-ps3", "ps_3_0\ndcl_texcoord0 v0.xyz\ndcl_2d s0\ndcl_cube s1\ntexld r0, v0, s0\ntexld r1, v0, s1\nmul oC0, r0, r1", {}, true);
    if (metal("soft-kill", "ps_1_1\ntexkill t0\nmov r0, v0", {}, true).find("[[sample_mask]]") != std::string::npos)
        ++failures, printf("FAIL a program that kills pixels is left as it is\n");
    has("fog factor", metal("fog-vs", "vs_1_1\ndcl_position v0\nmov oPos, v0\nmov oFog, v0.x"), "saturate");
    same("vs_1_1", "vs.1.1\ndcl_position v0\nmov oPos, v0\n",
         {0xfffe0101, 0x0000001f, 0x80000000, 0x900f0000, 0x00000001, 0xc00f0000, 0x90e40000, 0x0000ffff});
    same("vs_1_1 relative and mask", "vs_1_1\r\ndp4 oPos.x, v0, c[a0.x + 3]\r\nmov oT1.xy, -c4.yxzw",
         {0xfffe0101, 0x00000009, 0xc0010000, 0x90e40000, 0xa0e42003, 0x00000001, 0xe0030001, 0xa1e10004,
          0x0000ffff});
    same("vs_2_0 relative has its own token", "vs_2_0\nmova a0.w, r1\nmov r0, c90[a0.w]",
         {0xfffe0200, 0x0200002e, 0xb0080000, 0x80e40001, 0x03000001, 0x800f0000, 0xa0e4205a, 0xb0ff0000,
          0x0000ffff});
    same("ps_2_0", "ps_2_0\ndef c0, 1, 0, 0, -0.5f\ndcl t0.xy\ndcl_2d s0\ntexld r0, t0, s0\nmul_sat r0, r0, c0.x\nmov oC0, r0",
         {0xffff0200, 0x05000051, 0xa00f0000, 0x3f800000, 0, 0, 0xbf000000, 0x0200001f, 0x80000000, 0xb0030000,
          0x0200001f, 0x90000000, 0xa00f0800, 0x03000042, 0x800f0000, 0xb0e40000, 0xa0e40800, 0x03000005,
          0x801f0000, 0x80e40000, 0xa0000000, 0x02000001, 0x800f0800, 0x80e40000, 0x0000ffff});
    same("ps_1_1 co-issue and modifiers", "ps.1.1\ntex t0\ndp3_sat r0.rgb, t0_bx2, v0_bx2\n+mov_x2 r0.a, 1-t0.a",
         {0xffff0101, 0x00000042, 0xb00f0000, 0x00000008, 0x80170000, 0xb4e40000, 0x94e40000, 0x40000001,
          0x81080000, 0xb6ff0000, 0x0000ffff});
    d9asm::Options o;
    o.defines = {{"BASE", "4"}};
    o.include = [](const std::string &name, bool system, std::string &out) {
        out = "#ifndef X\n#define X\n#define inPos v0 ; comment\n#endif\n";
        return name == "a/b.scr" && system;
    };
    same("preprocessor", "vs.1.1\n#include <a/b.scr>\n#include <a/b.scr>\n/* x\ny */ mov oPos, inPos // z\n#ifdef NO\nbad\n#else\nmov oFog, c[BASE].x\n#endif", 
         {0xfffe0101, 0x00000001, 0xc00f0000, 0x90e40000, 0x00000001, 0xc00f0001, 0xa0000004, 0x0000ffff}, o);
    refuses("mov r0, r1", "line 1: expected a shader version");
    refuses("vs.1.1\n\nfoo r0, r1", "line 3: unknown instruction foo");
    refuses("vs.1.1\nmov r0, c[a0.y]", "a0.x only");
    refuses("ps.1.1\nadd r0, r1", "takes 3 operands");
    refuses("ps.1.1\n#include <none>", "line 2: cannot open include file none");
    refuses("ps.1.1\nmov r0, r1.q", "empty swizzle");
    refuses("vs.1.1\n#ifdef A", "#if without #endif");

    {
        // A co-issued pair reads its registers before either half writes; ps_1_x constants hold -1..1.
        Tokens t;
        std::string e, msl;
        const bool ok = d9asm::assemble("ps_1_1\ntex t0\nmul r0.rgb, t0, c0\n+mov r0.a, r0.a\nmov r1.rgb, t0\n+add r1.a, t0.a, r1.a", {}, t, e);
        std::vector<uint8_t> code(t.size() * 4);
        memcpy(code.data(), t.data(), code.size());
        const d9sh::Program &p = d9sh::program_for(code);
        if (!ok || !p.ok || !d9msl::pixel_source(p, {}, &msl, &e) || msl.find("float4 pair_ = r[0];") == std::string::npos ||
            msl.find("pair_.wwww") == std::string::npos || msl.find("clamp(c[0]") == std::string::npos) {
            ++failures;
            printf("FAIL co-issue: %s\n%s\n", e.c_str(), msl.substr(msl.size() > 1500 ? msl.size() - 1500 : 0).c_str());
        }
    }
    int files = 0;
    for (int i = 1; i < argc; ++i) {
        std::ifstream f(argv[i], std::ios::binary);
        std::stringstream b;
        b << f.rdbuf();
        std::string e, msl;
        Tokens t;
        bool ok = d9asm::assemble(b.str(), {}, t, e);
        if (ok) {
            std::vector<uint8_t> code(t.size() * 4);
            memcpy(code.data(), t.data(), code.size());
            const d9sh::Program &p = d9sh::program_for(code);
            ok = p.ok;
            e = p.why;
            if (ok)
                ok = p.pixel ? d9msl::pixel_source(p, {}, &msl, &e) : d9msl::vertex_source(p, &msl, &e);
        }
        if (!ok) {
            ++failures;
            printf("FAIL %s: %s\n", argv[i], e.c_str());
            continue;
        }
        std::ofstream(std::string(argv[i]) + ".metal") << msl;
        ++files;
    }
    printf("%d failures, %d files\n", failures, files);
    return failures != 0;
}

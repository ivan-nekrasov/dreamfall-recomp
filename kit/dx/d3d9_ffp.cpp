// d3d9_ffp.cpp - see d3d9_ffp.h
#include "d3d9_ffp.h"

namespace d9ffp {
namespace {
std::string n(uint32_t v) {
    return std::to_string(v);
}
// D3DTA_*: what an argument names, with its complement and alpha-replicate modifiers.
std::string argument(uint32_t arg, uint32_t stage, bool alpha, std::string &text, const char *scratch) {
    static const char *names[] = {"v0", "r0", "", "c0", "v1", "r1"};
    const uint32_t what = arg & 0xf;
    std::string r = what == 2 ? "r2" : what < 6 ? names[what] : "r0";
    (void)stage;
    if (alpha || (arg & 0x20))
        r += ".a";
    if (arg & 0x10) {
        text += std::string("sub ") + scratch + ", c1.x, " + r + "\n";
        r = std::string(scratch) + (alpha || (arg & 0x20) ? ".a" : "");
    }
    return r;
}
std::string whole(const std::string &r) { // an argument without its component
    return r.substr(0, r.find('.'));
}
void operation(uint32_t op, const std::string &a, const std::string &b, const std::string &to, std::string &t) {
    switch (op) {
    case 2: t += "mov " + to + ", " + a + "\n"; break;
    case 3: t += "mov " + to + ", " + b + "\n"; break;
    case 5: t += "mul " + to + ", " + a + ", " + b + "\nadd_sat " + to + ", r5, r5\n"; break;
    case 6: t += "mul " + to + ", " + a + ", " + b + "\nmul_sat " + to + ", r5, c1.z\n"; break;
    case 7: t += "add_sat " + to + ", " + a + ", " + b + "\n"; break;
    case 8: t += "add " + to + ", " + a + ", " + b + "\nadd_sat " + to + ", r5, -c1.y\n"; break;
    case 9: t += "add " + to + ", " + a + ", " + b + "\nadd " + to + ", r5, -c1.y\nadd_sat " + to + ", r5, r5\n"; break;
    case 10: t += "sub_sat " + to + ", " + a + ", " + b + "\n"; break;
    case 11: t += "mul r6, " + a + ", " + b + "\nadd " + to + ", " + a + ", " + b + "\nsub_sat " + to + ", r5, r6\n"; break;
    case 12: t += "lrp " + to + ", v0.a, " + a + ", " + b + "\n"; break;
    case 13: t += "lrp " + to + ", r2.a, " + a + ", " + b + "\n"; break;
    case 14: t += "lrp " + to + ", c0.a, " + a + ", " + b + "\n"; break;
    case 16: t += "lrp " + to + ", r0.a, " + a + ", " + b + "\n"; break;
    case 15: t += "sub r6, c1.x, r2.a\nmad_sat " + to + ", " + b + ", r6, " + a + "\n"; break;
    case 18: t += "mad_sat " + to + ", " + whole(a) + ".a, " + b + ", " + a + "\n"; break;
    case 19: t += "mad_sat " + to + ", " + a + ", " + b + ", " + whole(a) + ".a\n"; break;
    case 20: t += "sub r6, c1.x, " + whole(a) + ".a\nmad_sat " + to + ", r6, " + b + ", " + a + "\n"; break;
    case 21: t += "sub r6, c1.x, " + a + "\nmad_sat " + to + ", r6, " + b + ", " + whole(a) + ".a\n"; break;
    case 24: t += "sub r6, " + a + ", c1.y\nsub r7, " + b + ", c1.y\ndp3 r6, r6, r7\nmul_sat " + to + ", r6, c1.z\n"; break;
    default: t += "mul " + to + ", " + a + ", " + b + "\n"; break; // 4, modulate
    }
}
} // namespace

std::string vertex_program(const std::vector<Element> &elements, const Stage stages[8], bool lit) {
    std::string t = "vs_2_0\ndef c7, 0, 1, 0, 0\n";
    int position = -1, color[2] = {-1, -1}, coordinate[8] = {-1, -1, -1, -1, -1, -1, -1, -1};
    bool transformed = false;
    int reg = 0;
    for (const Element &e : elements) {
        const char *name = e.usage == 0 ? "position" : e.usage == 9 ? "positiont" : e.usage == 10 ? "color" : e.usage == 5 ? "texcoord" : nullptr;
        if (!name || (e.usage == 10 && e.index > 1) || (e.usage == 5 && e.index > 7) || (e.usage != 10 && e.usage != 5 && e.index))
            continue;
        t += std::string("dcl_") + name + n(e.index) + " v" + n((uint32_t)reg) + "\n";
        if (e.usage == 10)
            color[e.index] = reg;
        else if (e.usage == 5)
            coordinate[e.index] = reg;
        else {
            position = reg;
            transformed = e.usage == 9;
        }
        ++reg;
    }
    if (position < 0)
        return "";
    const std::string p = "v" + n((uint32_t)position);
    if (transformed) // pixels to clip space, keeping 1/rhw as w for perspective
        t += "mov r0, " + p + "\nmad r0.xy, r0, c0, c0.zwzw\nmov r1, c7.y\n"
             // a reciprocal w of zero counts as one
             "mul r3.x, " + p + ".w, " + p + ".w\nslt r3.x, c7.x, r3.x\nadd r3.y, c7.y, -r3.x\nadd r3.z, " + p +
             ".w, r3.y\nrcp r1.w, r3.z\nmul r0.xyz, r0, r1.w\nmov r0.w, r1.w\nmov oPos, r0\n";
    else
        t += "mov r0, " + p + "\nmov r0.w, c7.y\ndp4 oPos.x, r0, c0\ndp4 oPos.y, r0, c1\ndp4 oPos.z, r0, c2\ndp4 oPos.w, r0, c3\n";
    t += lit ? std::string("mov oD0, c5\n") : color[0] >= 0 ? "mov oD0, v" + n((uint32_t)color[0]) + "\n" : "mov oD0, c7.y\n";
    t += color[1] >= 0 ? "mov oD1, v" + n((uint32_t)color[1]) + "\n" : "mov oD1, c7.x\n";
    if (color[1] >= 0) // the vertex fog factor of the fixed pipeline
        t += "mov oFog, v" + n((uint32_t)color[1]) + ".w\n";
    // Every set of coordinates, whatever the stages do: a pixel shader may be bound behind this program.
    for (uint32_t s = 0; s < 8; ++s) {
        const uint32_t from = stages[s].coordinate & 7;
        const std::string to = "oT" + n(s);
        if (coordinate[from] < 0) {
            t += "mov " + to + ", c7.xxxy\n";
            continue;
        }
        const std::string v = "v" + n((uint32_t)coordinate[from]);
        if (stages[s].transform & 0xff) { // two coordinates take 1 as their third
            const uint32_t c = 8 + 4 * s;
            t += "mov r2, c7.xxyx\nmov r2.xy, " + v + "\n";
            for (uint32_t k = 0; k < 4; ++k)
                t += "dp4 " + to + "." + "xyzw"[k] + ", r2, c" + n(c + k) + "\n";
        } else {
            t += "mov " + to + ", " + v + "\n";
        }
    }
    return t;
}

std::string pixel_program(const Stage stages[8]) {
    std::string t = "ps_2_0\ndef c1, 1, 0.5, 4, 0\ndcl v0\ndcl v1\n", body = "mov r0, v0\nmov r1, c1.w\n";
    for (uint32_t s = 0; s < 8 && stages[s].color_op > 1; ++s) {
        const Stage &g = stages[s];
        // Only the arguments an operation reads: SELECTARG1 is 2, SELECTARG2 is 3.
        auto reads_texture = [](uint32_t op, uint32_t arg1, uint32_t arg2) {
            return op == 13 || op == 15 || (op > 1 && ((op != 3 && (arg1 & 0xf) == 2) || (op != 2 && (arg2 & 0xf) == 2)));
        };
        const bool uses = reads_texture(g.color_op, g.color1, g.color2) || reads_texture(g.alpha_op, g.alpha1, g.alpha2);
        if (uses && !g.texture)
            break; // an unbound texture ends the cascade
        if (g.texture) {
            t += "dcl t" + n(s) + (g.cube ? "\ndcl_cube s" : "\ndcl_2d s") + n(s) + "\n";
            body += std::string(g.transform & 0x100 ? "texldp" : "texld") + " r2, t" + n(s) + ", s" + n(s) + "\n";
        }
        const std::string a = argument(g.color1, s, false, body, "r3"), b = argument(g.color2, s, false, body, "r4");
        operation(g.color_op, a, b, "r5", body);
        if (g.alpha_op > 1) {
            body += "mov r7, r5\n";
            const std::string c = argument(g.alpha1, s, true, body, "r3"), d = argument(g.alpha2, s, true, body, "r4");
            operation(g.alpha_op, c, d, "r5", body);
            body += "mov r7.a, r5.a\nmov r0, r7\n";
        } else {
            body += "mov r0.rgb, r5\n";
        }
    }
    return t + body + "mov oC0, r0\n";
}
} // namespace d9ffp

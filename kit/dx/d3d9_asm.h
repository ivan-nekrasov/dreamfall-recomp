// d3d9_asm.h - Direct3D 9 shader assembly text to bytecode (what D3DXAssembleShader does).
//
// Written from Microsoft's public documentation of the vs_1_1 .. ps_3_0 instruction
// sets and of the token format (d3d9types.h). No guest or host-API types here, so the
// unit tests build it alone.
#pragma once
#include <cstdint>
#include <functional>
#include <string>
#include <utility>
#include <vector>

namespace d9asm {
struct Options {
    std::vector<std::pair<std::string, std::string>> defines;
    // #include: fill `out`, return false when there is no such file.
    std::function<bool(const std::string &name, bool system, std::string &out)> include;
};
// True and the token stream (version .. END), or false and "line N: why".
bool assemble(const std::string &text, const Options &options, std::vector<uint32_t> &tokens,
              std::string &error);
} // namespace d9asm

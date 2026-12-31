// d3d9_ffp.h - the fixed-function pipeline as ordinary shaders: assembly text for what a draw without
// a vertex or a pixel shader asks for. Transforms, vertex colour, texture coordinates and the texture
// stages; no lighting, no generated texture coordinates. SDL-free and COM-free, so tests can build it.
#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace d9ffp {
struct Element { // of the bound vertex declaration
    uint32_t usage, index;
};
struct Stage {
    uint32_t color_op, color1, color2, alpha_op, alpha1, alpha2, coordinate, transform;
    bool texture, cube;
};
// Constants the vertex program reads: c0-c3 world*view*projection by columns (or the viewport scale and
// offset in c0 for transformed positions), c8+4n..: texture matrix n by columns.
// With `lit`, c5 is the vertex colour (material and ambient; no light sources).
std::string vertex_program(const std::vector<Element> &elements, const Stage stages[8], bool lit = false);
// c0 is the texture factor.
std::string pixel_program(const Stage stages[8]);
} // namespace d9ffp

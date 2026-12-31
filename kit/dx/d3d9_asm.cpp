// d3d9_asm.cpp - see d3d9_asm.h
#include "d3d9_asm.h"

#include <algorithm>
#include <cctype>
#include <cstdlib>
#include <cstring>
#include <map>

namespace d9asm {
namespace {

struct Fail {
    std::string why;
};
[[noreturn]] void fail(const std::string &why) {
    throw Fail{why};
}

bool ident_start(char c) {
    return isalpha((unsigned char)c) || c == '_';
}
bool ident_char(char c) {
    return isalnum((unsigned char)c) || c == '_';
}
std::string trim(const std::string &s) {
    size_t a = 0, b = s.size();
    while (a < b && isspace((unsigned char)s[a]))
        ++a;
    while (b > a && isspace((unsigned char)s[b - 1]))
        --b;
    return s.substr(a, b - a);
}
std::string lower(std::string s) {
    for (char &c : s)
        c = (char)tolower((unsigned char)c);
    return s;
}

// ------------------------------------------------------------ preprocessor --

struct Line {
    int number;
    std::string text;
};

class Preprocessor {
  public:
    explicit Preprocessor(const Options &o) : options(o) {
        for (const auto &d : o.defines)
            macros[d.first] = d.second;
    }
    void run(const std::string &text, std::vector<Line> &out, int depth = 0) {
        if (depth > 16)
            fail("#include nested too deeply");
        int number = 0;
        bool block = false; // inside /* */
        const size_t conditions = live.size();
        size_t at = 0;
        while (at < text.size()) {
            size_t end = text.find_first_of("\r\n", at);
            if (end == std::string::npos)
                end = text.size();
            std::string raw = text.substr(at, end - at);
            at = end < text.size() && text[end] == '\r' && end + 1 < text.size() && text[end + 1] == '\n'
                     ? end + 2
                     : end + 1;
            ++number;
            current = number;
            std::string s;
            for (size_t i = 0; i < raw.size(); ++i) {
                if (block) {
                    if (raw.compare(i, 2, "*/") == 0) {
                        block = false;
                        ++i;
                    }
                } else if (raw.compare(i, 2, "/*") == 0) {
                    block = true;
                    ++i;
                } else if (raw[i] == ';' || raw.compare(i, 2, "//") == 0) {
                    break;
                } else {
                    s += raw[i];
                }
            }
            s = trim(s);
            if (s.empty())
                continue;
            if (s[0] == '#') {
                directive(trim(s.substr(1)), out, depth);
                continue;
            }
            if (active())
                out.push_back({number, expand(s, 0)});
        }
        if (live.size() != conditions)
            fail("#if without #endif");
    }
    int current = 0;

  private:
    const Options &options;
    std::map<std::string, std::string> macros;
    std::vector<std::pair<bool, bool>> live; // this branch is on, the enclosing code is on

    bool active() const {
        return live.empty() || (live.back().first && live.back().second);
    }
    std::string expand(const std::string &s, int depth) {
        if (depth > 32)
            fail("macro expands into itself");
        std::string r;
        for (size_t i = 0; i < s.size();) {
            // A digit starts a number: the "f" of 1.0f is no identifier.
            if (isdigit((unsigned char)s[i])) {
                while (i < s.size() && (ident_char(s[i]) || s[i] == '.'))
                    r += s[i++];
            } else if (ident_start(s[i])) {
                size_t j = i;
                while (j < s.size() && ident_char(s[j]))
                    ++j;
                const std::string name = s.substr(i, j - i);
                auto m = macros.find(name);
                r += m == macros.end() ? name : expand(m->second, depth + 1);
                i = j;
            } else {
                r += s[i++];
            }
        }
        return r;
    }
    void directive(const std::string &s, std::vector<Line> &out, int depth) {
        size_t n = 0;
        while (n < s.size() && ident_char(s[n]))
            ++n;
        const std::string name = s.substr(0, n), rest = trim(s.substr(n));
        size_t m = 0;
        while (m < rest.size() && ident_char(rest[m]))
            ++m;
        const std::string word = rest.substr(0, m);
        if (name == "ifdef" || name == "ifndef") {
            live.push_back({(macros.count(word) != 0) == (name == "ifdef"), active()});
        } else if (name == "else") {
            if (live.empty())
                fail("#else without #if");
            live.back().first = !live.back().first;
        } else if (name == "endif") {
            if (live.empty())
                fail("#endif without #if");
            live.pop_back();
        } else if (!active()) {
            return;
        } else if (name == "define") {
            if (word.empty())
                fail("#define without a name");
            if (m < rest.size() && rest[m] == '(')
                fail("macros with parameters are not supported");
            macros[word] = trim(rest.substr(m));
        } else if (name == "undef") {
            macros.erase(word);
        } else if (name == "include") {
            const char close = rest.empty() ? 0 : rest[0] == '<' ? '>' : rest[0] == '"' ? '"' : 0;
            const size_t e = close ? rest.find(close, 1) : std::string::npos;
            if (e == std::string::npos)
                fail("malformed #include");
            std::string body, file = rest.substr(1, e - 1);
            if (!options.include || !options.include(file, close == '>', body))
                fail("cannot open include file " + file);
            const int back = current;
            run(body, out, depth + 1);
            current = back;
        } else {
            fail("unsupported directive #" + name);
        }
    }
};

// ----------------------------------------------------------------- tables --

struct OpInfo {
    const char *name;
    uint32_t op;
    int operands; // -1: any
    bool dst;
    uint32_t ctrl;
};
const OpInfo kOps[] = {
    {"nop", 0, 0, false, 0},        {"mov", 1, 2, true, 0},          {"add", 2, 3, true, 0},
    {"sub", 3, 3, true, 0},         {"mad", 4, 4, true, 0},          {"mul", 5, 3, true, 0},
    {"rcp", 6, 2, true, 0},         {"rsq", 7, 2, true, 0},          {"dp3", 8, 3, true, 0},
    {"dp4", 9, 3, true, 0},         {"min", 10, 3, true, 0},         {"max", 11, 3, true, 0},
    {"slt", 12, 3, true, 0},        {"sge", 13, 3, true, 0},         {"exp", 14, 2, true, 0},
    {"log", 15, 2, true, 0},        {"lit", 16, 2, true, 0},         {"dst", 17, 3, true, 0},
    {"lrp", 18, 4, true, 0},        {"frc", 19, 2, true, 0},         {"m4x4", 20, 3, true, 0},
    {"m4x3", 21, 3, true, 0},       {"m3x4", 22, 3, true, 0},        {"m3x3", 23, 3, true, 0},
    {"m3x2", 24, 3, true, 0},       {"loop", 27, 2, false, 0},       {"endloop", 29, 0, false, 0},
    {"pow", 32, 3, true, 0},        {"crs", 33, 3, true, 0},         {"sgn", 34, 4, true, 0},
    {"abs", 35, 2, true, 0},        {"nrm", 36, 2, true, 0},         {"sincos", 37, -1, true, 0},
    {"rep", 38, 1, false, 0},       {"endrep", 39, 0, false, 0},     {"if", 40, 1, false, 0},
    {"if_gt", 41, 2, false, 1},     {"if_eq", 41, 2, false, 2},      {"if_ge", 41, 2, false, 3},
    {"if_lt", 41, 2, false, 4},     {"if_ne", 41, 2, false, 5},      {"if_le", 41, 2, false, 6},
    {"else", 42, 0, false, 0},      {"endif", 43, 0, false, 0},      {"break", 44, 0, false, 0},
    {"break_gt", 45, 2, false, 1},  {"break_eq", 45, 2, false, 2},   {"break_ge", 45, 2, false, 3},
    {"break_lt", 45, 2, false, 4},  {"break_ne", 45, 2, false, 5},   {"break_le", 45, 2, false, 6},
    {"mova", 46, 2, true, 0},       {"texcoord", 64, 1, true, 0},    {"texcrd", 64, 2, true, 0},
    {"texkill", 65, 1, true, 0},    {"tex", 66, 1, true, 0},         {"texld", 66, -1, true, 0},
    {"texldp", 66, 3, true, 1},     {"texldb", 66, 3, true, 2},      {"texbem", 67, 2, true, 0},
    {"texbeml", 68, 2, true, 0},    {"texreg2ar", 69, 2, true, 0},   {"texreg2gb", 70, 2, true, 0},
    {"texm3x2pad", 71, 2, true, 0}, {"texm3x2tex", 72, 2, true, 0},  {"texm3x3pad", 73, 2, true, 0},
    {"texm3x3tex", 74, 2, true, 0}, {"texm3x3spec", 76, 3, true, 0}, {"texm3x3vspec", 77, 2, true, 0},
    {"expp", 78, 2, true, 0},       {"logp", 79, 2, true, 0},        {"cnd", 80, 4, true, 0},
    {"texreg2rgb", 82, 2, true, 0}, {"texdp3tex", 83, 2, true, 0},   {"texdp3", 85, 2, true, 0},
    {"texm3x3", 86, 2, true, 0},    {"cmp", 88, 4, true, 0},         {"bem", 89, 3, true, 0},
    {"dp2add", 90, 4, true, 0},     {"dsx", 91, 2, true, 0},         {"dsy", 92, 2, true, 0},
    {"texldd", 93, 5, true, 0},     {"texldl", 95, 3, true, 0},
};
const OpInfo *find_op(const std::string &name) {
    for (const OpInfo &o : kOps)
        if (name == o.name)
            return &o;
    return nullptr;
}
const std::pair<const char *, uint32_t> kUsages[] = {
    {"position", 0}, {"blendweight", 1}, {"blendindices", 2}, {"normal", 3},     {"psize", 4},
    {"texcoord", 5}, {"tangent", 6},     {"binormal", 7},     {"tessfactor", 8}, {"positiont", 9},
    {"color", 10},   {"fog", 11},        {"depth", 12},       {"sample", 13},
};

enum { TEMP = 0, INPUT, CONST, ADDR, RASTOUT, ATTROUT, TEXOUT, CONSTINT, COLOROUT, DEPTHOUT, SAMPLER,
       CONSTBOOL = 14, LOOP = 15, MISC = 17 };

uint32_t reg_token(uint32_t type, uint32_t index) {
    return 0x80000000u | (type & 7) << 28 | (type & 0x18) << 8 | (index & 0x7ff);
}

// ----------------------------------------------------------------- parser --

class Assembler {
  public:
    std::vector<uint32_t> out;

    void line(const std::string &source) {
        std::string s = source;
        bool coissue = false;
        if (s[0] == '+') {
            coissue = true;
            s = trim(s.substr(1));
        }
        size_t n = 0;
        while (n < s.size() && (ident_char(s[n]) || (s[n] == '.' && !versioned)))
            ++n;
        std::string name = lower(s.substr(0, n));
        const std::string rest = trim(s.substr(n));
        if (!versioned) {
            version(name, rest);
            return;
        }
        std::vector<std::string> args;
        if (!rest.empty()) {
            size_t from = 0;
            for (size_t i = 0; i <= rest.size(); ++i)
                if (i == rest.size() || rest[i] == ',') {
                    args.push_back(trim(rest.substr(from, i - from)));
                    if (args.back().empty())
                        fail("empty operand");
                    from = i + 1;
                }
        }
        if (name == "phase" && pixel && major == 1 && minor == 4 && args.empty()) {
            out.push_back(0xfffd);
        } else if (name == "def" || name == "defi" || name == "defb") {
            define(name, args);
        } else if (name.compare(0, 3, "dcl") == 0) {
            declare(name, args);
        } else {
            instruction(name, args, coissue);
        }
    }
    void finish() {
        if (!versioned)
            fail("no shader version");
        out.push_back(0x0000ffff);
    }

  private:
    bool versioned = false, pixel = false;
    int major = 0, minor = 0;

    void version(const std::string &name, const std::string &rest) {
        // vs.1.1, vs_1_1, ps_2_x, ps_2_a, vs_3_0
        if (name.size() != 6 || (name[0] != 'v' && name[0] != 'p') || name[1] != 's' ||
            (name[2] != '.' && name[2] != '_') || !isdigit((unsigned char)name[3]) ||
            (name[4] != '.' && name[4] != '_') || !rest.empty())
            fail("expected a shader version, found '" + name + "'");
        pixel = name[0] == 'p';
        major = name[3] - '0';
        minor = isdigit((unsigned char)name[5]) ? name[5] - '0' : 1; // 2_x and its profiles
        const bool ok = pixel ? (major == 1 && minor >= 1 && minor <= 4) || major == 2 || major == 3
                              : (major == 1 && minor <= 1) || major == 2 || major == 3;
        if (!ok)
            fail("unsupported shader version " + name);
        versioned = true;
        out.push_back((pixel ? 0xffff0000u : 0xfffe0000u) | (uint32_t)major << 8 | (uint32_t)minor);
    }

    void emit(uint32_t op, uint32_t ctrl, bool coissue, const std::vector<uint32_t> &operands) {
        uint32_t t = op | ctrl << 16;
        if (major >= 2)
            t |= (uint32_t)operands.size() << 24;
        if (coissue)
            t |= 0x40000000u;
        out.push_back(t);
        out.insert(out.end(), operands.begin(), operands.end());
    }

    // A register name at s[i]: its type and number. `c`, `v` and `o` may be
    // followed by [..], which the caller reads.
    void reg(const std::string &s, size_t &i, uint32_t &type, uint32_t &index, bool &numbered) {
        size_t j = i;
        while (j < s.size() && isalpha((unsigned char)s[j]))
            ++j;
        const std::string name = lower(s.substr(i, j - i));
        size_t k = j;
        while (k < s.size() && isdigit((unsigned char)s[k]))
            ++k;
        numbered = k > j;
        if (k - j > 5)
            fail("register number out of range in '" + s + "'");
        index = numbered ? (uint32_t)atoi(s.substr(j, k - j).c_str()) : 0;
        i = k;
        bool plain = false; // a name that takes no number
        if (name == "r")
            type = TEMP;
        else if (name == "v")
            type = INPUT;
        else if (name == "c")
            type = CONST;
        else if (name == "a" && !pixel)
            type = ADDR;
        else if (name == "t" && pixel)
            type = ADDR; // D3DSPR_TEXTURE shares the number
        else if (name == "opos" && !pixel)
            type = RASTOUT, index = 0, plain = true;
        else if (name == "ofog" && !pixel)
            type = RASTOUT, index = 1, plain = true;
        else if (name == "opts" && !pixel)
            type = RASTOUT, index = 2, plain = true;
        else if (name == "od" && !pixel)
            type = ATTROUT;
        else if ((name == "ot" || (name == "o" && major >= 3)) && !pixel)
            type = TEXOUT;
        else if (name == "i")
            type = CONSTINT;
        else if (name == "oc" && pixel)
            type = COLOROUT;
        else if (name == "odepth" && pixel)
            type = DEPTHOUT, plain = true;
        else if (name == "s")
            type = SAMPLER;
        else if (name == "b")
            type = CONSTBOOL;
        else if (name == "al")
            type = LOOP, plain = true;
        else if (name == "vpos" && pixel)
            type = MISC, index = 0, plain = true;
        else if (name == "vface" && pixel)
            type = MISC, index = 1, plain = true;
        else
            fail("unknown register '" + s + "'");
        if (plain && numbered)
            fail("unknown register '" + s + "'");
        numbered = numbered || plain;
        const uint32_t most = type == CONST ? (pixel ? 224 : 2048) : type == TEMP ? 32 : 32;
        if (index >= most)
            fail("register number out of range in '" + s + "'");
    }

    static int component(char ch) {
        switch (tolower((unsigned char)ch)) {
        case 'x': case 'r': return 0;
        case 'y': case 'g': return 1;
        case 'z': case 'b': return 2;
        case 'w': case 'a': return 3;
        }
        return -1;
    }
    static void skip(const std::string &s, size_t &i) {
        while (i < s.size() && isspace((unsigned char)s[i]))
            ++i;
    }

    uint32_t destination(const std::string &s, uint32_t modifiers) {
        size_t i = 0;
        uint32_t type, index;
        bool numbered;
        reg(s, i, type, index, numbered);
        if (!numbered)
            fail("register needs a number: '" + s + "'");
        uint32_t mask = 0;
        if (i < s.size() && s[i] == '.') {
            int last = -1;
            for (++i; i < s.size() && component(s[i]) >= 0; ++i) {
                const int k = component(s[i]);
                if (k <= last)
                    fail("write mask out of order: '" + s + "'");
                last = k;
                mask |= 1u << k;
            }
            if (!mask)
                fail("empty write mask: '" + s + "'");
        } else {
            mask = 0xf;
        }
        if (i != s.size())
            fail("unexpected text in destination '" + s + "'");
        return reg_token(type, index) | mask << 16 | modifiers;
    }

    void source(std::string s, std::vector<uint32_t> &to) {
        const std::string whole = s;
        bool negate = false, complement = false;
        size_t i = 0;
        if (s[0] == '-') {
            negate = true;
            ++i;
        } else if (s[0] == '!') {
            s = trim(s.substr(1));
            if (s.empty())
                fail("empty operand");
            std::vector<uint32_t> inner;
            source(s, inner);
            inner[0] |= 13u << 24;
            to.insert(to.end(), inner.begin(), inner.end());
            return;
        } else if (s[0] == '1') {
            size_t j = 1;
            skip(s, j);
            if (j < s.size() && s[j] == '-') {
                complement = true;
                i = j + 1;
            }
        }
        skip(s, i);
        uint32_t type, index;
        bool numbered;
        reg(s, i, type, index, numbered);
        bool relative = false;
        uint32_t address = 0;
        skip(s, i);
        if (i < s.size() && s[i] == '[') {
            const size_t close = s.find(']', i);
            if (close == std::string::npos)
                fail("missing ] in '" + whole + "'");
            // Terms: numbers and one address register, joined by +.
            const std::string inside = s.substr(i + 1, close - i - 1);
            size_t from = 0;
            for (size_t k = 0; k <= inside.size(); ++k) {
                if (k < inside.size() && inside[k] != '+')
                    continue;
                const std::string term = trim(inside.substr(from, k - from));
                from = k + 1;
                if (term.empty())
                    fail("empty index in '" + whole + "'");
                if (std::all_of(term.begin(), term.end(), [](char ch) { return isdigit((unsigned char)ch); }) &&
                    term.size() < 6) {
                    index += (uint32_t)atoi(term.c_str());
                    continue;
                }
                size_t a = 0;
                uint32_t rt, ri;
                bool rn;
                reg(term, a, rt, ri, rn);
                if (relative || !rn || (rt != ADDR && rt != LOOP) || pixel)
                    fail("bad index in '" + whole + "'");
                uint32_t swizzle = rt == LOOP ? 0xe4 : 0x00;
                if (a < term.size()) {
                    const int comp = a + 2 == term.size() && term[a] == '.' ? component(term[a + 1]) : -1;
                    if (comp < 0)
                        fail("bad index in '" + whole + "'");
                    swizzle = (uint32_t)comp * 0x55;
                }
                if (major < 2 && swizzle)
                    fail("vs_1_1 indexes with a0.x only: '" + whole + "'");
                relative = true;
                address = reg_token(rt, ri) | swizzle << 16;
            }
            numbered = true;
            i = close + 1;
        }
        if (!numbered)
            fail("register needs a number: '" + whole + "'");
        if (type == CONST && index >= 2048)
            fail("register number out of range in '" + whole + "'");
        // _bias, _bx2, _x2, _dz, _dw, _abs come before the swizzle.
        std::string mod;
        if (i < s.size() && s[i] == '_') {
            size_t j = ++i;
            while (j < s.size() && isalnum((unsigned char)s[j]))
                ++j;
            mod = lower(s.substr(i, j - i));
            i = j;
        }
        uint32_t swizzle = 0xe4;
        if (i < s.size() && s[i] == '.') {
            int count = 0, last = 0;
            swizzle = 0;
            for (++i; i < s.size() && component(s[i]) >= 0 && count < 4; ++i) {
                last = component(s[i]);
                swizzle |= (uint32_t)last << (2 * count++);
            }
            if (!count)
                fail("empty swizzle in '" + whole + "'");
            for (; count < 4; ++count) // the last component repeats
                swizzle |= (uint32_t)last << (2 * count);
        }
        skip(s, i);
        if (i != s.size())
            fail("unexpected text in operand '" + whole + "'");
        uint32_t m = 0;
        if (complement) {
            if (!mod.empty())
                fail("bad modifier in '" + whole + "'");
            m = 6;
        } else if (mod.empty())
            m = negate ? 1 : 0;
        else if (mod == "bias")
            m = negate ? 3 : 2;
        else if (mod == "bx2")
            m = negate ? 5 : 4;
        else if (mod == "x2")
            m = negate ? 8 : 7;
        else if ((mod == "dz" || mod == "db") && !negate)
            m = 9;
        else if ((mod == "dw" || mod == "da") && !negate)
            m = 10;
        else if (mod == "abs")
            m = negate ? 12 : 11;
        else
            fail("unknown modifier _" + mod + " in '" + whole + "'");
        to.push_back(reg_token(type, index) | swizzle << 16 | m << 24 | (relative ? 0x2000u : 0));
        if (relative && major >= 2)
            to.push_back(address);
    }

    static float number(const std::string &s) {
        char *end = nullptr;
        const float v = strtof(s.c_str(), &end);
        if (end == s.c_str() || (*end && !((*end == 'f' || *end == 'F') && !end[1])))
            fail("not a number: '" + s + "'");
        return v;
    }
    void define(const std::string &name, const std::vector<std::string> &args) {
        const bool boolean = name == "defb";
        if (args.size() != (boolean ? 2u : 5u))
            fail(name + " takes " + (boolean ? "one value" : "four values"));
        std::vector<uint32_t> t{destination(args[0], 0)};
        if (boolean) {
            const std::string v = lower(args[1]);
            if (v != "true" && v != "false")
                fail("defb takes true or false");
            t.push_back(v == "true");
        } else {
            for (int k = 1; k <= 4; ++k) {
                uint32_t bits;
                if (name == "def") {
                    const float f = number(args[k]);
                    memcpy(&bits, &f, 4);
                } else {
                    bits = (uint32_t)(int32_t)strtol(args[k].c_str(), nullptr, 0);
                }
                t.push_back(bits);
            }
        }
        emit(name == "def" ? 81 : name == "defi" ? 48 : 47, 0, false, t);
    }

    void declare(std::string name, const std::vector<std::string> &args) {
        if (args.size() != 1)
            fail("dcl takes one register");
        uint32_t modifiers = 0;
        auto drop = [&](const char *suffix, uint32_t bit) {
            const size_t n = strlen(suffix);
            if (name.size() > n && name.compare(name.size() - n, n, suffix) == 0) {
                name.resize(name.size() - n);
                modifiers |= bit;
            }
        };
        drop("_pp", 2u << 20);
        drop("_centroid", 4u << 20);
        uint32_t decl = 0x80000000u;
        const uint32_t dst = destination(args[0], modifiers);
        if (name.size() > 3) {
            if (name[3] != '_')
                fail("unknown instruction " + name);
            const std::string what = name.substr(4);
            if (what == "2d" || what == "cube" || what == "volume") {
                decl |= (what == "2d" ? 2u : what == "cube" ? 3u : 4u) << 27;
            } else {
                size_t n = what.size();
                while (n && isdigit((unsigned char)what[n - 1]))
                    --n;
                const std::string usage = what.substr(0, n);
                const uint32_t index = n < what.size() ? (uint32_t)atoi(what.c_str() + n) : 0;
                bool found = false;
                for (const auto &u : kUsages)
                    if (usage == u.first) {
                        decl |= u.second;
                        found = true;
                    }
                if (!found || index > 15)
                    fail("unknown declaration " + name);
                decl |= index << 16;
            }
        }
        emit(31, 0, false, {decl, dst});
    }

    void instruction(std::string name, const std::vector<std::string> &args, bool coissue) {
        const std::string whole = name;
        uint32_t modifiers = 0;
        const OpInfo *op = find_op(name);
        while (!op) { // strip _sat, _pp, _x2 ... from the right
            const size_t u = name.rfind('_');
            if (u == std::string::npos)
                fail("unknown instruction " + whole);
            const std::string m = name.substr(u + 1);
            name.resize(u);
            static const std::pair<const char *, uint32_t> kMods[] = {
                {"sat", 1u << 20}, {"pp", 2u << 20}, {"centroid", 4u << 20}, {"x2", 1u << 24},
                {"x4", 2u << 24},  {"x8", 3u << 24}, {"d2", 15u << 24},      {"d4", 14u << 24},
                {"d8", 13u << 24}};
            bool found = false;
            for (const auto &k : kMods)
                if (m == k.first) {
                    modifiers |= k.second;
                    found = true;
                }
            if (!found)
                fail("unknown instruction " + whole);
            op = find_op(name);
        }
        if (op->operands >= 0 && (int)args.size() != op->operands)
            fail(whole + " takes " + std::to_string(op->operands) + " operands, not " +
                 std::to_string(args.size()));
        if (op->op == 66 && !strcmp(op->name, "texld") &&
            args.size() != (major == 1 ? 2u : 3u))
            fail("texld takes " + std::to_string(major == 1 ? 2 : 3) + " operands here");
        if (op->op == 37 && args.size() != 2 && args.size() != 4)
            fail("sincos takes 2 or 4 operands");
        if (modifiers && !op->dst)
            fail(whole + ": this instruction takes no modifier");
        std::vector<uint32_t> t;
        for (size_t k = 0; k < args.size(); ++k) {
            if (k == 0 && op->dst)
                t.push_back(destination(args[0], modifiers));
            else
                source(args[k], t);
        }
        emit(op->op, op->ctrl, coissue, t);
    }
};

} // namespace

bool assemble(const std::string &text, const Options &options, std::vector<uint32_t> &tokens,
              std::string &error) {
    tokens.clear();
    error.clear();
    int number = 0;
    Preprocessor pre(options);
    std::vector<Line> lines;
    // A caller may count the terminating NUL in the length.
    const std::string source = text.substr(0, text.find('\0'));
    try {
        pre.run(source, lines);
    } catch (const Fail &f) {
        error = "line " + std::to_string(pre.current) + ": " + f.why;
        return false;
    }
    try {
        Assembler a;
        for (const Line &l : lines) {
            number = l.number;
            const std::string s = trim(l.text);
            if (!s.empty())
                a.line(s);
        }
        a.finish();
        tokens = std::move(a.out);
        return true;
    } catch (const Fail &f) {
        error = "line " + std::to_string(number) + ": " + f.why;
        return false;
    }
}

} // namespace d9asm

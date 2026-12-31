// png_small.h - a minimal PNG reader: 8-bit grey, RGB, palette and RGBA, not interlaced. For the few
// images a program carries in its own executable (a cursor), written from RFC 1950/1951/2083.
#pragma once
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace png_small {
class Inflate {
  public:
    Inflate(const uint8_t *d, size_t n) : p(d), size(n) {}
    bool run(std::vector<uint8_t> &out, size_t limit) {
        for (;;) {
            const uint32_t last = bits(1), type = bits(2);
            if (type == 0) {
                have = 0;
                hold = 0;
                if (at + 4 > size)
                    return false;
                const uint32_t n = p[at] | p[at + 1] << 8;
                at += 4;
                if (at + n > size || out.size() + n > limit)
                    return false;
                out.insert(out.end(), p + at, p + at + n);
                at += n;
            } else if (type == 3 || !tables(type) || !codes(out, limit)) {
                return false;
            }
            if (bad)
                return false;
            if (last)
                return true;
        }
    }

  private:
    struct Tree {
        uint16_t count[16], symbol[288];
        void build(const uint8_t *len, int n) {
            memset(count, 0, sizeof count);
            for (int i = 0; i < n; ++i)
                ++count[len[i]];
            count[0] = 0;
            uint16_t offs[16] = {};
            for (int i = 1; i < 15; ++i)
                offs[i + 1] = uint16_t(offs[i] + count[i]);
            for (int i = 0; i < n; ++i)
                if (len[i])
                    symbol[offs[len[i]]++] = uint16_t(i);
        }
    };
    const uint8_t *p;
    size_t size, at = 0;
    uint32_t hold = 0;
    int have = 0;
    bool bad = false;
    Tree lit, dist;

    uint32_t bits(int n) {
        while (have < n) {
            if (at >= size) {
                bad = true;
                return 0;
            }
            hold |= uint32_t(p[at++]) << have;
            have += 8;
        }
        const uint32_t v = hold & ((1u << n) - 1);
        hold >>= n;
        have -= n;
        return v;
    }
    int decode(const Tree &t) {
        int code = 0, first = 0, index = 0;
        for (int len = 1; len < 16 && !bad; ++len) {
            code |= int(bits(1));
            const int n = t.count[len];
            if (code - n < first)
                return t.symbol[index + code - first];
            index += n;
            first = (first + n) << 1;
            code <<= 1;
        }
        bad = true;
        return 0;
    }
    bool tables(uint32_t type) {
        uint8_t len[320] = {};
        if (type == 1) {
            for (int i = 0; i < 288; ++i)
                len[i] = i < 144 ? 8 : i < 256 ? 9 : i < 280 ? 7 : 8;
            lit.build(len, 288);
            memset(len, 5, 30);
            dist.build(len, 30);
            return true;
        }
        const int nl = int(bits(5)) + 257, nd = int(bits(5)) + 1, nc = int(bits(4)) + 4;
        static const uint8_t order[19] = {16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15};
        if (nl > 286 || nd > 30)
            return false;
        for (int i = 0; i < nc; ++i)
            len[order[i]] = uint8_t(bits(3));
        lit.build(len, 19);
        memset(len, 0, sizeof len);
        for (int i = 0; i < nl + nd && !bad;) {
            const int s = decode(lit);
            if (s < 16) {
                len[i++] = uint8_t(s);
                continue;
            }
            if (s == 16 && !i)
                return false;
            const uint8_t v = s == 16 ? len[i - 1] : 0;
            int n = s == 16 ? 3 + int(bits(2)) : s == 17 ? 3 + int(bits(3)) : 11 + int(bits(7));
            if (i + n > nl + nd)
                return false;
            while (n--)
                len[i++] = v;
        }
        lit.build(len, nl);
        dist.build(len + nl, nd);
        return !bad;
    }
    bool codes(std::vector<uint8_t> &out, size_t limit) {
        static const uint16_t lb[] = {3,  4,  5,  6,  7,  8,  9,  10, 11,  13,  15,  17,  19,  23, 27,
                                      31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258};
        static const uint8_t lx[] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0};
        static const uint16_t db[] = {1,   2,   3,   4,   5,   7,    9,    13,   17,   25,   33,   49,   65,    97,    129,
                                      193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577};
        static const uint8_t dx[] = {0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13};
        while (!bad) {
            int s = decode(lit);
            if (bad || s == 256)
                return !bad;
            if (s < 256) {
                if (out.size() >= limit)
                    return false;
                out.push_back(uint8_t(s));
                continue;
            }
            s -= 257;
            if (s >= 29)
                return false;
            const size_t n = lb[s] + bits(lx[s]);
            const int d = decode(dist);
            if (d >= 30)
                return false;
            const size_t back = db[d] + bits(dx[d]);
            if (back > out.size() || out.size() + n > limit)
                return false;
            for (size_t i = 0; i < n; ++i)
                out.push_back(out[out.size() - back]);
        }
        return false;
    }
};

inline bool read(const uint8_t *p, size_t n, uint32_t &w, uint32_t &h, std::vector<uint8_t> &rgba) {
    static const uint8_t sig[8] = {0x89, 'P', 'N', 'G', 13, 10, 26, 10};
    if (n < 33 || memcmp(p, sig, 8))
        return false;
    auto be = [&](size_t i) { return uint32_t(p[i]) << 24 | p[i + 1] << 16 | p[i + 2] << 8 | p[i + 3]; };
    w = be(16);
    h = be(20);
    const int depth = p[24], type = p[25], ch = type == 0 || type == 3 ? 1 : type == 2 ? 3 : type == 4 ? 2 : type == 6 ? 4 : 0;
    if (!w || !h || w > 4096 || h > 4096 || depth != 8 || !ch || p[28])
        return false;
    std::vector<uint8_t> z, raw, pal, trans;
    for (size_t at = 8; at + 12 <= n;) {
        const size_t len = be(at);
        if (len > n - at - 12)
            return false;
        const uint8_t *d = p + at + 8;
        if (!memcmp(p + at + 4, "IDAT", 4))
            z.insert(z.end(), d, d + len);
        else if (!memcmp(p + at + 4, "PLTE", 4))
            pal.assign(d, d + len);
        else if (!memcmp(p + at + 4, "tRNS", 4))
            trans.assign(d, d + len);
        at += 12 + len;
    }
    const size_t row = size_t(w) * ch, want = (row + 1) * h;
    if (z.size() < 6 || !Inflate(z.data() + 2, z.size() - 2).run(raw, want) || raw.size() != want)
        return false;
    rgba.assign(size_t(w) * h * 4, 255);
    std::vector<uint8_t> prev(row), cur(row);
    for (uint32_t y = 0; y < h; ++y) {
        const uint8_t *s = &raw[y * (row + 1)];
        const int f = *s++;
        for (size_t x = 0; x < row; ++x) {
            const int a = x >= size_t(ch) ? cur[x - ch] : 0, b = prev[x], c = x >= size_t(ch) ? prev[x - ch] : 0;
            const int e = a + b - c, pa = abs(e - a), pb = abs(e - b), pc = abs(e - c);
            const int v = f == 1 ? a : f == 2 ? b : f == 3 ? (a + b) / 2 : f == 4 ? (pa <= pb && pa <= pc ? a : pb <= pc ? b : c) : 0;
            cur[x] = uint8_t(s[x] + v);
        }
        for (uint32_t x = 0; x < w; ++x) {
            uint8_t *o = &rgba[(size_t(y) * w + x) * 4];
            const uint8_t *q = &cur[size_t(x) * ch];
            if (type == 3) {
                if (size_t(q[0]) * 3 + 2 < pal.size())
                    memcpy(o, &pal[q[0] * 3], 3);
                o[3] = q[0] < trans.size() ? trans[q[0]] : 255;
            } else {
                o[0] = q[0];
                o[1] = q[ch >= 3 ? 1 : 0];
                o[2] = q[ch >= 3 ? 2 : 0];
                if (ch == 2 || ch == 4)
                    o[3] = q[ch - 1];
            }
        }
        prev.swap(cur);
    }
    return true;
}
} // namespace png_small

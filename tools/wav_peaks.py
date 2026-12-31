#!/usr/bin/env python3
"""Peak level per second of the app's captured sound (build/app-audio.wav)."""
import array, struct, sys
b = open(sys.argv[1] if len(sys.argv) > 1 else 'build/app-audio.wav', 'rb').read()
fmt, ch, rate, _, _, bits = struct.unpack_from('<HHIIHH', b, b.index(b'fmt ') + 8); d = b[b.index(b'data') + 8:]
a = array.array('h' if bits == 16 else 'f', d[:len(d) // (bits // 8 * ch) * (bits // 8 * ch)]); n = rate * ch; k = 32768 if bits == 16 else 1
print(fmt, ch, rate, bits, [round(max(map(abs, a[i:i + n:5]), default=0) / k, 2) for i in range(0, len(a), n)])

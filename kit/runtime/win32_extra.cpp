// win32_extra.cpp - small Win32 calls with a fixed or simple answer.
#include "imports.h"
#include "kernel32_internal.h"
#include "memory.h"
#include "win32.h"

#include <algorithm>
#include <cstring>
#include <iterator>
#include <string>

namespace {
void ret0(X86 *c) {
    set_eax(c, 0);
}
void ret1(X86 *c) {
    set_eax(c, 1);
}
// Writes `s`, NUL included, when it fits; the length without the NUL, else the size needed.
uint32_t put(uint32_t buf, uint32_t cap, const std::string &s) {
    if (s.size() + 1 > cap || !buf || !gm_valid(buf, (uint32_t)s.size() + 1))
        return (uint32_t)s.size() + 1;
    memcpy(g_mem + buf, s.c_str(), s.size() + 1);
    return (uint32_t)s.size();
}
void GetTempPathA(X86 *c) {
    set_eax(c, put(arg(c, 1), arg(c, 0), "C:\\TEMP\\"));
}
void GetWindowsDirectoryA(X86 *c) {
    set_eax(c, put(arg(c, 0), arg(c, 1), "C:\\WINDOWS"));
}
// (app, key, default, out, size): win.ini holds nothing, so every key has its default.
void GetProfileStringA(X86 *c) {
    std::string s = arg(c, 2) ? gm_str(arg(c, 2)) : "";
    const uint32_t cap = arg(c, 4);
    if (!cap) {
        set_eax(c, 0);
        return;
    }
    s.resize(std::min<size_t>(s.size(), cap - 1));
    set_eax(c, put(arg(c, 3), cap, s));
}
void OpenFile(X86 *c) {
    LOGW("OpenFile(\"%s\") is not implemented: HFILE_ERROR", gm_str(arg(c, 0)).c_str());
    set_last_error(2);
    set_eax(c, 0xffffffffu);
}
// (flags, source, id, language, out, size, args): the system's texts are not here, the code is.
void FormatMessageA(X86 *c) {
    const uint32_t flags = arg(c, 0), out = arg(c, 4);
    char text[48];
    snprintf(text, sizeof text, "Windows error 0x%08x.\r\n", arg(c, 2));
    const uint32_t n = (uint32_t)strlen(text);
    if (flags & 0x100) { // FORMAT_MESSAGE_ALLOCATE_BUFFER
        const uint32_t p = heap_alloc(std::max(n + 1, arg(c, 5)), true, 16);
        if (p && out) {
            memcpy(g_mem + p, text, n + 1);
            wr32(out, p);
        }
        set_eax(c, p ? n : 0);
    } else {
        set_eax(c, put(out, arg(c, 5), text) == n ? n : 0);
    }
}
void LoadLibraryExA(X86 *c) {
    set_eax(c, guest_call(c, imports_resolve("KERNEL32.dll", "LoadLibraryA"), arg(c, 0)));
}
// (from, to, flags): MOVEFILE_REPLACE_EXISTING is 1; without it an existing target refuses.
void MoveFileExA(X86 *c) {
    const uint32_t from = arg(c, 0), to = arg(c, 1), flags = arg(c, 2);
    if (!to) { // delete at the next boot
        set_eax(c, 1);
        return;
    }
    const uint32_t there = guest_call(c, imports_resolve("KERNEL32.dll", "GetFileAttributesA"), to);
    if (there != 0xffffffffu && !(flags & 1)) {
        set_last_error(183); // ERROR_ALREADY_EXISTS
        set_eax(c, 0);
        return;
    }
    set_eax(c, guest_call(c, imports_resolve("KERNEL32.dll", "MoveFileA"), from, to));
}
void RegEnumKeyExA(X86 *c) {
    set_eax(c, 259); // ERROR_NO_MORE_ITEMS
}
void LoadKeyboardLayoutA(X86 *c) {
    set_eax(c, 0x04090409);
}
void MapVirtualKeyExW(X86 *c) {
    set_eax(c, guest_call(c, imports_resolve("USER32.dll", "MapVirtualKeyW"), arg(c, 0), arg(c, 1)));
}
void OffsetRect(X86 *c) {
    const uint32_t r = arg(c, 0);
    if (!r || !gm_valid(r, 16)) {
        set_eax(c, 0);
        return;
    }
    for (uint32_t i = 0; i < 4; ++i)
        wr32(r + 4 * i, rd32(r + 4 * i) + arg(c, 1 + (i & 1)));
    set_eax(c, 1);
}
void CreateDCA(X86 *c) {
    set_eax(c, guest_call(c, imports_resolve("GDI32.dll", "CreateCompatibleDC"), 0));
}
void GetDCOrgEx(X86 *c) {
    if (arg(c, 1)) {
        wr32(arg(c, 1), 0);
        wr32(arg(c, 1) + 4, 0);
    }
    set_eax(c, 1);
}

const ImportShim g_shims[] = {
    {"KERNEL32.dll", "GetTempPathA", 2, GetTempPathA},
    {"KERNEL32.dll", "GetWindowsDirectoryA", 2, GetWindowsDirectoryA},
    {"KERNEL32.dll", "GetProfileStringA", 5, GetProfileStringA},
    {"KERNEL32.dll", "OpenFile", 3, OpenFile},
    {"KERNEL32.dll", "FormatMessageA", 7, FormatMessageA},
    {"KERNEL32.dll", "LoadLibraryExA", 3, LoadLibraryExA},
    {"KERNEL32.dll", "MoveFileExA", 3, MoveFileExA},
    {"ADVAPI32.dll", "RegEnumKeyExA", 8, RegEnumKeyExA},
    {"USER32.dll", "ChangeDisplaySettingsExA", 5, ret0}, // DISP_CHANGE_SUCCESSFUL
    {"USER32.dll", "LoadKeyboardLayoutA", 2, LoadKeyboardLayoutA},
    {"USER32.dll", "UnloadKeyboardLayout", 1, ret1},
    {"USER32.dll", "MapVirtualKeyExW", 3, MapVirtualKeyExW},
    {"USER32.dll", "OffsetRect", 3, OffsetRect},
    {"USER32.dll", "RegisterHotKey", 4, ret1},
    {"USER32.dll", "UnregisterHotKey", 2, ret1},
    {"GDI32.dll", "CreateDCA", 4, CreateDCA},
    {"GDI32.dll", "ChoosePixelFormat", 2, ret1},
    {"GDI32.dll", "SetPixelFormat", 3, ret1},
    {"GDI32.dll", "GetDCOrgEx", 2, GetDCOrgEx},
    {"IMM32.dll", "ImmGetCompositionStringW", 4, ret0},
    {"dbghelp.dll", "MiniDumpWriteDump", 7, ret0},
};
} // namespace

void win32_extra_register() {
    imports_register(g_shims, std::size(g_shims));
}

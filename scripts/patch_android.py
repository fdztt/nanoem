#!/usr/bin/env python3
import glob

# 1. Patch sapp/main.cc: dladdr + /sdcard/NanoEM + Multi-Touch Isolated Virtual Mouse + Direct Foreground CFG Hit-Test
with open("sapp/main.cc", "r") as f:
    content = f.read()

content = content.replace(
    '#include "whereami.h"',
    '#include "whereami.h"\n#include <dlfcn.h>\n#include <cstring>\n#include <cmath>\n#include <csignal>\n#include <sys/stat.h>\nextern "C" {\n  extern int g_nanoemTouchMode, g_nanoemDragButton, g_nanoemGearOpen;\n  extern float g_nanoemCursorX, g_nanoemCursorY, g_nanoemGearX, g_nanoemGearY, g_nanoemSensitivity, g_nanoemOpacity;\n  extern int g_nanoemBtnVis[7];\n  extern int g_nanoemModShift, g_nanoemModCtrl;\n  extern int g_nanoemHold, g_nanoemHudHidden, g_nanoemAction;\n  void nanoem_save_layout_json(void);\n  void nanoem_load_layout_json(void);\n  void nanoem_log_line(const char *tag, const char *msg);\n}'
)

old_exact = (
    "    int executableDirPathSize;\n"
    "    wai_getExecutablePath(executablePathBuffer, sizeof(executablePathBuffer), &executableDirPathSize);\n"
    "    MutableString executableDirPath(executablePathBuffer, executablePathBuffer + executableDirPathSize);\n"
    "    executableDirPath.push_back(0);\n"
    "    FileUtils::canonicalizePathSeparator(executableDirPath);\n"
    "    String pluginDirPath(executableDirPath.data());\n"
    "    pluginDirPath.append(\"/plugins\");"
)

new_exact = (
    "    int executableDirPathSize = 0;\n"
    "#if defined(__ANDROID__)\n"
    "    Dl_info dlInfo = {};\n"
    "    static int s_dladdrAnchor = 0;\n"
    "    if (dladdr(&s_dladdrAnchor, &dlInfo) && dlInfo.dli_fname) {\n"
    "        std::strncpy(executablePathBuffer, dlInfo.dli_fname, sizeof(executablePathBuffer) - 1);\n"
    "        const char *lastSlash = std::strrchr(executablePathBuffer, '/');\n"
    "        if (lastSlash) {\n"
    "            executableDirPathSize = static_cast<int>(lastSlash - executablePathBuffer);\n"
    "        }\n"
    "    }\n"
    "    MutableString executableDirPath(executablePathBuffer, executablePathBuffer + executableDirPathSize);\n"
    "    executableDirPath.push_back(0);\n"
    "    FileUtils::canonicalizePathSeparator(executableDirPath);\n"
    "    String pluginDirPath(executableDirPath.data());\n"
    "    mkdir(\"/sdcard/NanoEM\", 0775);\n"
    "    static auto crashHandler = [](int sig) {\n        const char *name = (sig == SIGSEGV) ? \"SIGSEGV\" : (sig == SIGABRT) ? \"SIGABRT\" : \"SIGNAL\";\n        nanoem_log_line(\"CRASH\", name);\n        ::_Exit(128 + sig);\n    };\n    std::signal(SIGSEGV, crashHandler);\n    std::signal(SIGABRT, crashHandler);\n    nanoem_log_line(\"BOOT\", \"NanoEM Android started\");\n"
    "    nanoem_load_layout_json();\n"
    "#else\n"
    "    wai_getExecutablePath(executablePathBuffer, sizeof(executablePathBuffer), &executableDirPathSize);\n"
    "    if (executableDirPathSize < 0) executableDirPathSize = 0;\n"
    "    MutableString executableDirPath(executablePathBuffer, executablePathBuffer + executableDirPathSize);\n"
    "    executableDirPath.push_back(0);\n"
    "    FileUtils::canonicalizePathSeparator(executableDirPath);\n"
    "    String pluginDirPath(executableDirPath.data());\n"
    "    pluginDirPath.append(\"/plugins\");\n"
    "#endif"
)

assert old_exact in content, "Target patch di sapp/main.cc tidak ditemukan!"
content = content.replace(old_exact, new_exact, 1)

touch_helper = r"""
namespace {
enum BtnId {
    BTN_LMB = 0,
    BTN_RMB = 1,
    BTN_MMB = 2,
    BTN_SCROLL_UP = 3,
    BTN_SCROLL_DOWN = 4,
    BTN_SHIFT = 5,
    BTN_CTRL = 6,
    BTN_HOLD = 7,
    BTN_HIDE = 8,
    BTN_UNDO = 9,
    BTN_ESC = 17
};
struct BtnRect { float x, y, w, h; };
static const int kBtnCount = 18;
static const BtnRect kOrbitRects[kBtnCount] = {
    {0.4520f, 0.775f, 0.056f, 0.100f},
    {0.5125f, 0.775f, 0.056f, 0.100f},
    {0.5730f, 0.775f, 0.056f, 0.100f},
    {0.6940f, 0.775f, 0.056f, 0.100f},
    {0.7545f, 0.775f, 0.056f, 0.100f},
    {0.8150f, 0.775f, 0.056f, 0.100f},
    {0.8755f, 0.775f, 0.056f, 0.100f},
    {0.6335f, 0.775f, 0.056f, 0.100f},
    {0.9360f, 0.775f, 0.056f, 0.100f},
    {0.4520f, 0.885f, 0.056f, 0.100f},
    {0.5125f, 0.885f, 0.056f, 0.100f},
    {0.5730f, 0.885f, 0.056f, 0.100f},
    {0.6335f, 0.885f, 0.056f, 0.100f},
    {0.6940f, 0.885f, 0.056f, 0.100f},
    {0.7545f, 0.885f, 0.056f, 0.100f},
    {0.8150f, 0.885f, 0.056f, 0.100f},
    {0.8755f, 0.885f, 0.056f, 0.100f},
    {0.9360f, 0.885f, 0.056f, 0.100f}
};

struct IsolatedVM {
    uint32_t viewportId = 0;
    bool viewportActive = false;
    bool viewportMoved = false;
    float lastX = 0.0f, lastY = 0.0f, startX = 0.0f, startY = 0.0f;
    uint32_t gearId = 0;
    bool gearDragging = false;
    float gearStartX = 0.0f, gearStartY = 0.0f, gearTravel = 0.0f;
    int btnOwner[kBtnCount] = {-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1};
    bool btnHeld[kBtnCount] = {};
    uint32_t secondId = 0;
    bool gesture = false, longDone = false;
    float ax = 0, ay = 0, bx = 0, by = 0, midX = 0, midY = 0, dist = 0;
    int frame = 0, startFrame = 0, tapFrame = -1000, releaseIn = 0;
    bool cursorDragActive = false;
    sapp_mousebutton heldMouse = SAPP_MOUSEBUTTON_INVALID;
};
static IsolatedVM g_vm;

static inline uint32_t currentMods() {
    uint32_t m = 0;
    if (g_nanoemModShift) m |= SAPP_MODIFIER_SHIFT;
    if (g_nanoemModCtrl)  m |= SAPP_MODIFIER_CTRL;
    return m;
}

static inline Vector2SI32 vmLogical(float x, float y) {
    return Vector2SI32(Vector2(x, y) * inverseDevicePixelRatio());
}

static inline Vector2SI32 vmCursorPos() {
    return vmLogical(g_nanoemCursorX * sapp_width(), g_nanoemCursorY * sapp_height());
}

static int hitButton(float fx, float fy) {
    for (int i = 0; i < kBtnCount; i++) {
        if (g_nanoemHudHidden && i != BTN_HIDE) continue;
        if (i < 7 && !g_nanoemBtnVis[i]) continue;
        const BtnRect &r = kOrbitRects[i];
        if (fx >= r.x && fx <= r.x + r.w && fy >= r.y && fy <= r.y + r.h) return i;
    }
    return -1;
}

static bool hitGear(float fx, float fy, float aspect) {
    const float gx = g_nanoemGearX, gy = g_nanoemGearY;
    const float dx = (fx - gx) * aspect, dy = (fy - gy);
    return (dx * dx + dy * dy) <= (0.085f * 0.085f);
}

static bool handleCfgPanelTouch(float fx, float fy) {
    // Koordinat panel CFG (harus sinkron dengan gambar di ForegroundDrawList)
    const float px = 0.56f, py = 0.08f, pw = 0.31f, ph = 0.68f;
    if (fx < px || fx > px + pw || fy < py || fy > py + ph) return false;

    const float rx = (fx - px) / pw;
    const float ry = (fy - py) / ph;

    // Tombol Tutup [X] di kanan atas panel
    if (rx >= 0.84f && ry <= 0.11f) {
        g_nanoemGearOpen = 0;
        nanoem_log_line("CFG", "Panel CFG ditutup (X)");
        return true;
    }
    // Baris 1: Toggle Mode Kursor / Touch
    if (ry >= 0.13f && ry <= 0.24f) {
        g_nanoemTouchMode = g_nanoemTouchMode == 1 ? 0 : 1;
        nanoem_log_line("CFG", g_nanoemTouchMode == 1 ? "Mode Kursor AKTIF" : "Mode Touch AKTIF");
        return true;
    }
    // Baris 2: Sensitivitas (- / +)
    if (ry >= 0.26f && ry <= 0.37f) {
        if (rx >= 0.55f && rx < 0.77f) {
            g_nanoemSensitivity = std::fmax(0.4f, g_nanoemSensitivity - 0.1f);
        } else if (rx >= 0.77f) {
            g_nanoemSensitivity = std::fmin(2.5f, g_nanoemSensitivity + 0.1f);
        }
        return true;
    }
    // Baris 3: Opasitas HUD (- / +)
    if (ry >= 0.39f && ry <= 0.50f) {
        if (rx >= 0.55f && rx < 0.77f) {
            g_nanoemOpacity = std::fmax(0.25f, g_nanoemOpacity - 0.05f);
        } else if (rx >= 0.77f) {
            g_nanoemOpacity = std::fmin(1.0f, g_nanoemOpacity + 0.05f);
        }
        return true;
    }
    // Baris 4: Toggle LMB, RMB, MMB, UP
    if (ry >= 0.53f && ry <= 0.65f) {
        int col = (int)(rx * 4.0f);
        if (col >= 0 && col < 4) g_nanoemBtnVis[col] = g_nanoemBtnVis[col] ? 0 : 1;
        return true;
    }
    // Baris 5: Toggle DN, SHF, CTL
    if (ry >= 0.67f && ry <= 0.79f) {
        int col = (int)(rx * 3.0f);
        if (col >= 0 && col < 3) {
            int idx = 4 + col;
            g_nanoemBtnVis[idx] = g_nanoemBtnVis[idx] ? 0 : 1;
        }
        return true;
    }
    // Baris 6: Simpan JSON & Reset Orbit
    if (ry >= 0.82f && ry <= 0.96f) {
        if (rx < 0.50f) {
            nanoem_save_layout_json();
        } else {
            g_nanoemTouchMode = 1;
            g_nanoemSensitivity = 1.2f;
            g_nanoemOpacity = 0.85f;
            int defVis[7] = {1,1,1,1,1,0,0};
            for (int i = 0; i < 7; i++) g_nanoemBtnVis[i] = defVis[i];
            nanoem_log_line("CFG", "Reset Orbit ke default");
        }
        return true;
    }
    return true;
}

static void releaseHeldMouse(sapp::MainWindow *window) {
    if (g_vm.heldMouse != SAPP_MOUSEBUTTON_INVALID) {
        const Vector2SI32 pos = (g_nanoemTouchMode == 1) ? vmCursorPos() : vmLogical(g_vm.lastX, g_vm.lastY);
        window->handleMouseMove(pos, currentMods());
        window->handleMouseUp(pos, g_vm.heldMouse, currentMods());
        g_vm.heldMouse = SAPP_MOUSEBUTTON_INVALID;
    }
    g_vm.cursorDragActive = false;
    g_vm.releaseIn = 0;
    g_nanoemHold = 0;
}

static void pressHeldMouse(sapp::MainWindow *window, const Vector2SI32 &pos, sapp_mousebutton btn) {
    releaseHeldMouse(window);
    window->handleMouseMove(pos, currentMods());
    window->handleMouseDown(pos, btn, currentMods());
    g_vm.heldMouse = btn;
}

static void vmFrame(sapp::MainWindow *window) {
    g_vm.frame++;
    if (g_vm.releaseIn > 0 && --g_vm.releaseIn == 0) {
        releaseHeldMouse(window);
    }
    if (g_nanoemTouchMode == 1 && g_vm.viewportActive && !g_vm.gesture && !g_vm.longDone && !g_vm.viewportMoved &&
        g_vm.heldMouse == SAPP_MOUSEBUTTON_INVALID && g_vm.frame - g_vm.startFrame >= 35) {
        pressHeldMouse(window, vmCursorPos(), SAPP_MOUSEBUTTON_RIGHT);
        g_vm.releaseIn = 5;
        g_vm.longDone = true;
    }
    if (g_vm.btnHeld[BTN_SCROLL_UP])   window->handleMouseScroll( 0.4f, currentMods());
    if (g_vm.btnHeld[BTN_SCROLL_DOWN]) window->handleMouseScroll(-0.4f, currentMods());
}

static void onButtonDown(sapp::MainWindow *window, int btn, int pid) {
    g_vm.btnOwner[btn] = pid;
    g_vm.btnHeld[btn] = true;
    const Vector2SI32 pos = (g_nanoemTouchMode == 1) ? vmCursorPos() : vmLogical(g_vm.lastX, g_vm.lastY);
    if (btn == BTN_HIDE) { g_nanoemHudHidden = !g_nanoemHudHidden; return; }
    if (btn == BTN_HOLD) {
        if (g_nanoemHold) { releaseHeldMouse(window); }
        else { pressHeldMouse(window, pos, SAPP_MOUSEBUTTON_LEFT); g_nanoemHold = 1; }
        return;
    }
    if (btn == BTN_ESC) { window->handleKeyDown(SAPP_KEYCODE_ESCAPE); return; }
    if (btn >= BTN_UNDO) { g_nanoemAction = btn; return; }
    if (btn == BTN_SHIFT) { g_nanoemModShift = 1; return; }
    if (btn == BTN_CTRL)  { g_nanoemModCtrl  = 1; return; }
    if (btn == BTN_SCROLL_UP)   { window->handleMouseScroll( 1.2f, currentMods()); return; }
    if (btn == BTN_SCROLL_DOWN) { window->handleMouseScroll(-1.2f, currentMods()); return; }
    sapp_mousebutton mb = (btn == BTN_RMB) ? SAPP_MOUSEBUTTON_RIGHT : (btn == BTN_MMB) ? SAPP_MOUSEBUTTON_MIDDLE : SAPP_MOUSEBUTTON_LEFT;
    pressHeldMouse(window, pos, mb);
}

static void onButtonUp(sapp::MainWindow *window, int btn, int pid) {
    if (g_vm.btnOwner[btn] != pid) return;
    g_vm.btnOwner[btn] = -1;
    g_vm.btnHeld[btn] = false;
    if (btn == BTN_ESC) { window->handleKeyUp(SAPP_KEYCODE_ESCAPE); return; }
    if (btn == BTN_SHIFT) { g_nanoemModShift = (g_vm.btnHeld[BTN_SHIFT] ? 1 : 0); return; }
    if (btn == BTN_CTRL)  { g_nanoemModCtrl  = (g_vm.btnHeld[BTN_CTRL]  ? 1 : 0); return; }
    if (btn == BTN_LMB || btn == BTN_RMB || btn == BTN_MMB) {
        releaseHeldMouse(window);
    }
}

static void gestureMetrics(float &mx, float &my, float &d) {
    mx = (g_vm.ax + g_vm.bx) * 0.5f;
    my = (g_vm.ay + g_vm.by) * 0.5f;
    d = std::hypot(g_vm.ax - g_vm.bx, g_vm.ay - g_vm.by);
}

static void vmTouch(sapp::MainWindow *window, const sapp_event *event) {
    const float fw = (float)event->framebuffer_width, fh = (float)event->framebuffer_height;
    const float aspect = fh > 0.0f ? (fw / fh) : 1.77f;
    const bool cursorMode = (g_nanoemTouchMode == 1);

    if (g_vm.gesture && event->type == SAPP_EVENTTYPE_TOUCHES_MOVED) {
        for (int i = 0; i < event->num_touches; i++) {
            const sapp_touchpoint &tp = event->touches[i];
            if (tp.identifier == g_vm.viewportId) { g_vm.ax = tp.pos_x; g_vm.ay = tp.pos_y; }
            else if (tp.identifier == g_vm.secondId) { g_vm.bx = tp.pos_x; g_vm.by = tp.pos_y; }
        }
        float mx, my, d;
        gestureMetrics(mx, my, d);
        window->handleMouseMove(vmLogical(mx, my), currentMods());
        if (std::fabs(d - g_vm.dist) > 4.0f) {
            window->handleMouseScroll((d - g_vm.dist) / fh * 12.0f, currentMods());
            g_vm.dist = d;
        }
        g_vm.midX = mx;
        g_vm.midY = my;
    }

    for (int i = 0; i < event->num_touches; i++) {
        const sapp_touchpoint &tp = event->touches[i];
        if (!tp.changed) continue;
        const int pid = (int)(tp.identifier & 0x7fffffff);
        const float fx = tp.pos_x / fw, fy = tp.pos_y / fh;

        if (event->type == SAPP_EVENTTYPE_TOUCHES_BEGAN) {
            if (hitGear(fx, fy, aspect)) {
                g_vm.gearId = tp.identifier;
                g_vm.gearDragging = true;
                g_vm.gearStartX = tp.pos_x;
                g_vm.gearStartY = tp.pos_y;
                g_vm.gearTravel = 0.0f;
                continue;
            }
            if (g_nanoemGearOpen && handleCfgPanelTouch(fx, fy)) {
                continue;
            }
            int b = hitButton(fx, fy);
            if (b >= 0) {
                onButtonDown(window, b, pid);
                continue;
            }
            if (!g_vm.viewportActive) {
                g_vm.viewportId = tp.identifier;
                g_vm.viewportActive = true;
                g_vm.viewportMoved = false;
                g_vm.startX = g_vm.lastX = tp.pos_x;
                g_vm.startY = g_vm.lastY = tp.pos_y;
                g_vm.startFrame = g_vm.frame;
                g_vm.longDone = false;
                if (!cursorMode && g_vm.heldMouse == SAPP_MOUSEBUTTON_INVALID) {
                    sapp_mousebutton mb = g_nanoemDragButton == 1 ? SAPP_MOUSEBUTTON_RIGHT : g_nanoemDragButton == 2 ? SAPP_MOUSEBUTTON_MIDDLE : SAPP_MOUSEBUTTON_LEFT;
                    pressHeldMouse(window, vmLogical(tp.pos_x, tp.pos_y), mb);
                } else if (cursorMode && (g_vm.frame - g_vm.tapFrame) < 30) {
                    sapp_mousebutton mb = g_nanoemDragButton == 1 ? SAPP_MOUSEBUTTON_RIGHT : g_nanoemDragButton == 2 ? SAPP_MOUSEBUTTON_MIDDLE : SAPP_MOUSEBUTTON_LEFT;
                    pressHeldMouse(window, vmCursorPos(), mb);
                    g_vm.cursorDragActive = true;
                }
            } else if (!g_vm.gesture && !g_nanoemHold) {
                releaseHeldMouse(window);
                g_vm.gesture = true;
                g_vm.secondId = tp.identifier;
                g_vm.ax = g_vm.lastX; g_vm.ay = g_vm.lastY;
                g_vm.bx = tp.pos_x; g_vm.by = tp.pos_y;
                gestureMetrics(g_vm.midX, g_vm.midY, g_vm.dist);
                pressHeldMouse(window, vmLogical(g_vm.midX, g_vm.midY), SAPP_MOUSEBUTTON_MIDDLE);
            }
        } else if (event->type == SAPP_EVENTTYPE_TOUCHES_MOVED) {
            if (g_vm.gearDragging && tp.identifier == g_vm.gearId) {
                const float dx = tp.pos_x - g_vm.gearStartX, dy = tp.pos_y - g_vm.gearStartY;
                g_vm.gearTravel += std::fabs(dx) + std::fabs(dy);
                g_nanoemGearX = std::fmin(std::fmax(tp.pos_x / fw, 0.05f), 0.95f);
                g_nanoemGearY = std::fmin(std::fmax(tp.pos_y / fh, 0.06f), 0.94f);
                continue;
            }
            if (g_vm.viewportActive && !g_vm.gesture && tp.identifier == g_vm.viewportId) {
                const float dx = tp.pos_x - g_vm.lastX;
                const float dy = tp.pos_y - g_vm.lastY;
                g_vm.lastX = tp.pos_x;
                g_vm.lastY = tp.pos_y;
                if (std::hypot(tp.pos_x - g_vm.startX, tp.pos_y - g_vm.startY) > 24.0f) g_vm.viewportMoved = true;
                if (cursorMode) {
                    g_nanoemCursorX = std::fmin(std::fmax(g_nanoemCursorX + (dx * g_nanoemSensitivity) / fw, 0.0f), 0.999f);
                    g_nanoemCursorY = std::fmin(std::fmax(g_nanoemCursorY + (dy * g_nanoemSensitivity) / fh, 0.0f), 0.999f);
                    window->handleMouseMove(vmCursorPos(), currentMods());
                } else {
                    window->handleMouseMove(vmLogical(tp.pos_x, tp.pos_y), currentMods());
                }
            }
        } else if (event->type == SAPP_EVENTTYPE_TOUCHES_ENDED || event->type == SAPP_EVENTTYPE_TOUCHES_CANCELLED) {
            if (g_vm.gearDragging && tp.identifier == g_vm.gearId) {
                g_vm.gearDragging = false;
                if (g_vm.gearTravel < 42.0f && event->type == SAPP_EVENTTYPE_TOUCHES_ENDED) {
                    g_nanoemGearOpen = 1 - g_nanoemGearOpen;
                    nanoem_log_line("CFG", g_nanoemGearOpen ? "Panel CFG dibuka" : "Panel CFG ditutup");
                }
                continue;
            }
            if (g_vm.gesture && (tp.identifier == g_vm.viewportId || tp.identifier == g_vm.secondId)) {
                window->handleMouseUp(vmLogical(g_vm.midX, g_vm.midY), SAPP_MOUSEBUTTON_MIDDLE, currentMods());
                g_vm.heldMouse = SAPP_MOUSEBUTTON_INVALID;
                g_vm.gesture = false;
                g_vm.viewportActive = false;
                continue;
            }
            for (int b = 0; b < kBtnCount; b++) {
                if (g_vm.btnOwner[b] == pid) onButtonUp(window, b, pid);
            }
            if (g_vm.viewportActive && tp.identifier == g_vm.viewportId) {
                g_vm.viewportActive = false;
                const bool isTap = event->type == SAPP_EVENTTYPE_TOUCHES_ENDED && !g_vm.viewportMoved && (g_vm.frame - g_vm.startFrame) < 30;
                if (cursorMode && isTap && !g_vm.cursorDragActive && g_vm.heldMouse == SAPP_MOUSEBUTTON_INVALID) {
                    pressHeldMouse(window, vmCursorPos(), SAPP_MOUSEBUTTON_LEFT);
                    g_vm.releaseIn = 5;
                    g_vm.tapFrame = g_vm.frame;
                } else if (!g_nanoemHold && (g_vm.cursorDragActive || (!cursorMode && g_vm.heldMouse != SAPP_MOUSEBUTTON_INVALID))) {
                    const bool anyBtn = g_vm.btnHeld[BTN_LMB] || g_vm.btnHeld[BTN_RMB] || g_vm.btnHeld[BTN_MMB];
                    if (!anyBtn) g_vm.releaseIn = 5;
                }
            }
        }
    }
}
} // namespace
"""

assert "sapp_desc\nsokol_main(" in content, "Posisi sokol_main tidak ditemukan!"
content = content.replace("sapp_desc\nsokol_main(", touch_helper + "\nsapp_desc\nsokol_main(", 1)

old_switch_default = "        default:\n            break;"
new_switch_default = (
    "        case SAPP_EVENTTYPE_TOUCHES_BEGAN:\n"
    "        case SAPP_EVENTTYPE_TOUCHES_MOVED:\n"
    "        case SAPP_EVENTTYPE_TOUCHES_ENDED:\n"
    "        case SAPP_EVENTTYPE_TOUCHES_CANCELLED:\n"
    "            vmTouch(window, event);\n"
    "            break;\n"
    "        default:\n"
    "            break;"
)
assert "window->draw();" in content, "window->draw() tidak ditemukan!"
content = content.replace("window->draw();", "window->draw();\n        vmFrame(window);", 1)
assert old_switch_default in content, "Target default switch di sapp/main.cc tidak ditemukan!"
content = content.replace(old_switch_default, new_switch_default, 1)
content = content.replace("desc.high_dpi = true;", "desc.high_dpi = true;\n    desc.fullscreen = true;")
with open("sapp/main.cc", "w") as f:
    f.write(content)

# 2. Patch sapp/src/ApplicationService.cc
with open("sapp/src/ApplicationService.cc", "r") as f:
    svc = f.read()
old_svc = (
    '            if (void *handle = bx::dlopen("libGL.so")) {\n'
    '                using PFN_glXGetProcAddress = internal::OpenGLComputeShaderSkinDeformerFactory::PFN_GetProcAddress;\n'
    '                auto func = reinterpret_cast<PFN_glXGetProcAddress>(bx::dlsym(handle, "glXGetProcAddress"));\n'
    '                if (!func) {\n'
    '                    func = reinterpret_cast<PFN_glXGetProcAddress>(bx::dlsym(handle, "glXGetProcAddressARB"));\n'
    '                }\n'
    '                if (func("glDispatchCompute")) {'
)
new_svc = (
    '            if (void *handle = bx::dlopen("libEGL.so")) {\n'
    '                using PFN_glXGetProcAddress = internal::OpenGLComputeShaderSkinDeformerFactory::PFN_GetProcAddress;\n'
    '                auto func = reinterpret_cast<PFN_glXGetProcAddress>(bx::dlsym(handle, "eglGetProcAddress"));\n'
    '                // Force CPU skin deformer on Android GLES3 (disable compute shader skinning)\n'
    '                if (false && func && func("glDispatchCompute")) {'
)
assert old_svc in svc
svc = svc.replace(old_svc, new_svc, 1)
with open("sapp/src/ApplicationService.cc", "w") as f:
    f.write(svc)

# 3. Patch emapp/bundle/sokol/gl3w.c
with open("emapp/bundle/sokol/gl3w.c", "r") as f:
    gl3w = f.read()
gl3w = gl3w.replace('dlopen("libGL.so"', 'dlopen("libGLESv3.so"')
with open("emapp/bundle/sokol/gl3w.c", "w") as f:
    f.write(gl3w)

# 4. Patch sapp/src/MainWindow.cc
with open("sapp/src/MainWindow.cc", "r") as f:
    mw = f.read()
old_mw = (
    '#elif defined(__APPLE__)\n'
    '    sokolPath.append("/sokol_metal_macos." BX_DL_EXT);\n'
    '    const sg_pixel_format colorFormat = SG_PIXELFORMAT_BGRA8;\n'
    '#else\n'
    '    sokolPath.append("/sokol_glcore33." BX_DL_EXT);\n'
    '    const sg_pixel_format colorFormat = SG_PIXELFORMAT_RGBA8;\n'
    '#endif'
)
new_mw = (
    '#elif defined(__APPLE__)\n'
    '    sokolPath.append("/sokol_metal_macos." BX_DL_EXT);\n'
    '    const sg_pixel_format colorFormat = SG_PIXELFORMAT_BGRA8;\n'
    '#elif defined(__ANDROID__)\n'
    '    sokolPath.append("/sokol_gles3." BX_DL_EXT);\n'
    '    const sg_pixel_format colorFormat = SG_PIXELFORMAT_RGBA8;\n'
    '#else\n'
    '    sokolPath.append("/sokol_glcore33." BX_DL_EXT);\n'
    '    const sg_pixel_format colorFormat = SG_PIXELFORMAT_RGBA8;\n'
    '#endif'
)
assert old_mw in mw
mw = mw.replace(old_mw, new_mw, 1)
with open("sapp/src/MainWindow.cc", "w") as f:
    f.write(mw)

# 5. ImGui Gear Menu + Orbit Layout buttons + Cursor + Panel CFG langsung di ForegroundDrawList
targets = [p for p in glob.glob("emapp/src/**/*.cc", recursive=True) if "ImGui::NewFrame();" in open(p).read() and "ImGui::Render();" in open(p).read()]
assert targets, "File ImGui::Render() tidak ditemukan!"
path = targets[0]
with open(path, "r") as f:
    ui = f.read()

overlay = r"""{
    const ImVec2 size = ImGui::GetIO().DisplaySize;
    ImDrawList *list = ImGui::GetForegroundDrawList();
    const ImU32 alpha = (ImU32)(g_nanoemOpacity * 255.0f);
    struct HudBtn { const char *label; float x, y; };
    const HudBtn hud[18] = {
        {"LMB", 0.4520f, 0.775f},
        {"RMB", 0.5125f, 0.775f},
        {"MMB", 0.5730f, 0.775f},
        {"UP", 0.6940f, 0.775f},
        {"DN", 0.7545f, 0.775f},
        {"SHF", 0.8150f, 0.775f},
        {"CTL", 0.8755f, 0.775f},
        {"HOLD", 0.6335f, 0.775f},
        {"HIDE", 0.9360f, 0.775f},
        {"UNDO", 0.4520f, 0.885f},
        {"REDO", 0.5125f, 0.885f},
        {"COPY", 0.5730f, 0.885f},
        {"PASTE", 0.6335f, 0.885f},
        {"|<", 0.6940f, 0.885f},
        {"PREV", 0.7545f, 0.885f},
        {"PLAY", 0.8150f, 0.885f},
        {"NEXT", 0.8755f, 0.885f},
        {"ESC", 0.9360f, 0.885f}
    };
    for (int i = 0; i < 18; i++) {
        if (g_nanoemHudHidden && i != 8) continue;
        if (i < 7 && !g_nanoemBtnVis[i]) continue;
        const char *label = (i == 8 && g_nanoemHudHidden) ? "SHOW" : hud[i].label;
        const bool active = (i == 5 && g_nanoemModShift) || (i == 6 && g_nanoemModCtrl) || (i == 7 && g_nanoemHold);
        const ImVec2 p0(size.x * hud[i].x, size.y * hud[i].y);
        const ImVec2 p1(size.x * (hud[i].x + 0.056f), size.y * (hud[i].y + 0.100f));
        const ImVec2 ts = ImGui::CalcTextSize(label);
        list->AddRectFilled(p0, p1, active ? IM_COL32(60, 140, 255, alpha) : IM_COL32(18, 22, 30, (ImU32)(alpha * 0.85f)), 8.0f);
        list->AddRect(p0, p1, IM_COL32(255, 255, 255, alpha), 8.0f, 0, 1.5f);
        list->AddText(ImVec2((p0.x + p1.x - ts.x) * 0.5f, (p0.y + p1.y - ts.y) * 0.5f), IM_COL32(255, 255, 255, 255), label);
    }
    const ImVec2 gc(size.x * g_nanoemGearX, size.y * g_nanoemGearY);
    list->AddCircleFilled(gc, 26.0f, IM_COL32(24, 28, 36, 230));
    list->AddCircle(gc, 26.0f, IM_COL32(255, 210, 70, 255), 0, 2.0f);
    const ImVec2 gs = ImGui::CalcTextSize("CFG");
    list->AddText(ImVec2(gc.x - gs.x * 0.5f, gc.y - gs.y * 0.5f), IM_COL32(255, 230, 130, 255), "CFG");
    if (g_nanoemGearOpen) {
        const float px = size.x * 0.56f, py = size.y * 0.08f, pw = size.x * 0.31f, ph = size.y * 0.68f;
        const ImVec2 wp0(px, py), wp1(px + pw, py + ph);
        list->AddRectFilled(wp0, wp1, IM_COL32(20, 24, 34, 245), 10.0f);
        list->AddRect(wp0, wp1, IM_COL32(255, 210, 70, 255), 10.0f, 0, 2.0f);

        auto drawBtn = [&](float rx0, float ry0, float rx1, float ry1, const char *txt, ImU32 bg) {
            const ImVec2 b0(px + pw * rx0, py + ph * ry0);
            const ImVec2 b1(px + pw * rx1, py + ph * ry1);
            list->AddRectFilled(b0, b1, bg, 6.0f);
            list->AddRect(b0, b1, IM_COL32(210, 220, 235, 220), 6.0f, 0, 1.0f);
            const ImVec2 ts = ImGui::CalcTextSize(txt);
            list->AddText(ImVec2((b0.x + b1.x - ts.x) * 0.5f, (b0.y + b1.y - ts.y) * 0.5f), IM_COL32(255, 255, 255, 255), txt);
        };

        // Header & tombol tutup
        list->AddText(ImVec2(px + pw * 0.05f, py + ph * 0.03f), IM_COL32(255, 230, 130, 255), "Winlator Input Layout");
        drawBtn(0.84f, 0.02f, 0.96f, 0.11f, "X", IM_COL32(160, 50, 50, 255));

        // Baris 1: Mode Kursor / Touch
        drawBtn(0.04f, 0.13f, 0.96f, 0.24f,
                g_nanoemTouchMode == 1 ? "Mode: KURSOR VIRTUAL (tap ganti)" : "Mode: TOUCH LANGSUNG (tap ganti)",
                g_nanoemTouchMode == 1 ? IM_COL32(45, 110, 200, 255) : IM_COL32(60, 70, 90, 255));

        // Baris 2: Sensitivitas
        char buf[64];
        std::snprintf(buf, sizeof(buf), "Sensitivitas: %.2f", g_nanoemSensitivity);
        list->AddText(ImVec2(px + pw * 0.05f, py + ph * 0.295f), IM_COL32(240, 240, 240, 255), buf);
        drawBtn(0.56f, 0.26f, 0.75f, 0.37f, "-", IM_COL32(55, 65, 85, 255));
        drawBtn(0.77f, 0.26f, 0.96f, 0.37f, "+", IM_COL32(55, 65, 85, 255));

        // Baris 3: Opasitas HUD
        std::snprintf(buf, sizeof(buf), "Opasitas HUD: %.0f%%", g_nanoemOpacity * 100.0f);
        list->AddText(ImVec2(px + pw * 0.05f, py + ph * 0.425f), IM_COL32(240, 240, 240, 255), buf);
        drawBtn(0.56f, 0.39f, 0.75f, 0.50f, "-", IM_COL32(55, 65, 85, 255));
        drawBtn(0.77f, 0.39f, 0.96f, 0.50f, "+", IM_COL32(55, 65, 85, 255));

        // Baris 4: Toggle LMB, RMB, MMB, UP
        const char *r4[4] = {"LMB", "RMB", "MMB", "UP"};
        for (int i = 0; i < 4; i++) {
            const float x0 = 0.04f + i * 0.23f;
            drawBtn(x0, 0.53f, x0 + 0.21f, 0.65f, r4[i],
                    g_nanoemBtnVis[i] ? IM_COL32(45, 130, 75, 255) : IM_COL32(48, 52, 64, 255));
        }

        // Baris 5: Toggle DN, SHF, CTL
        const char *r5[3] = {"DN", "SHF", "CTL"};
        for (int i = 0; i < 3; i++) {
            const float x0 = 0.04f + i * 0.31f;
            drawBtn(x0, 0.67f, x0 + 0.29f, 0.79f, r5[i],
                    g_nanoemBtnVis[4 + i] ? IM_COL32(45, 130, 75, 255) : IM_COL32(48, 52, 64, 255));
        }

        // Baris 6: Simpan JSON & Reset Orbit
        drawBtn(0.04f, 0.82f, 0.48f, 0.95f, "Simpan JSON", IM_COL32(45, 110, 200, 255));
        drawBtn(0.52f, 0.82f, 0.96f, 0.95f, "Reset Orbit", IM_COL32(140, 85, 35, 255));
    }
    if (g_nanoemTouchMode == 1) {
        const ImVec2 c(size.x * g_nanoemCursorX, size.y * g_nanoemCursorY);
        const ImVec2 a(c.x, c.y + 30.0f), b(c.x + 21.0f, c.y + 21.0f);
        list->AddTriangleFilled(c, a, b, IM_COL32(255, 255, 255, 255));
        list->AddTriangle(c, a, b, IM_COL32(0, 0, 0, 255), 2.0f);
    }
}
"""
ui = ui.replace("ImGui::NewFrame();", "ImGui::GetStyle().TouchExtraPadding = ImVec2(6.0f, 6.0f);\n        ImGui::NewFrame();", 1)
ui = ui.replace("ImGui::Render();", overlay + "ImGui::Render();", 1)

globals_ = r"""
#include <sys/stat.h>
#include <unistd.h>
#include <cstdarg>
#include <android/log.h>
extern "C" {
  int g_nanoemTouchMode = 1;
  int g_nanoemDragButton = 0;
  int g_nanoemGearOpen = 0;
  float g_nanoemCursorX = 0.5f;
  float g_nanoemCursorY = 0.5f;
  float g_nanoemGearX = 0.93f;
  float g_nanoemGearY = 0.16f;
  float g_nanoemSensitivity = 1.2f;
  float g_nanoemOpacity = 0.85f;
  int g_nanoemBtnVis[7] = {1, 1, 1, 1, 1, 0, 0};
  int g_nanoemModShift = 0;
  int g_nanoemModCtrl = 0;
  int g_nanoemHold = 0;
  int g_nanoemHudHidden = 0;
  int g_nanoemAction = -1;
  const char* nanoem_dir(void) {
      static char dir[256] = "/sdcard/NanoEM";
      static int ready = 0;
      if (!ready) {
          mkdir("/sdcard/NanoEM", 0775);
          if (access("/sdcard/NanoEM", W_OK) == 0) {
              std::snprintf(dir, sizeof(dir), "/sdcard/NanoEM");
          } else {
              mkdir("./NanoEM_data", 0775);
              std::snprintf(dir, sizeof(dir), "./NanoEM_data");
          }
          ready = 1;
      }
      return dir;
  }
  static void nanoem_write_log_file(const char *path, const char *tag, const char *msg) {
      if (FILE *fp = std::fopen(path, "a")) {
          std::fprintf(fp, "[%s] %s\n", tag, msg);
          std::fflush(fp);
          std::fclose(fp);
      }
  }
  void nanoem_log_line(const char *tag, const char *msg) {
      __android_log_print(ANDROID_LOG_WARN, "NanoEM", "[%s] %s", tag, msg);
      mkdir("/sdcard/NanoEM", 0775);
      nanoem_write_log_file("/sdcard/NanoEM/nanoem_debug.log", tag, msg);
      char localPath[512];
      std::snprintf(localPath, sizeof(localPath), "%s/nanoem_debug.log", nanoem_dir());
      if (std::strcmp(localPath, "/sdcard/NanoEM/nanoem_debug.log") != 0) {
          nanoem_write_log_file(localPath, tag, msg);
      }
  }
  void nanoem_save_layout_json(void) {
      char path[512];
      std::snprintf(path, sizeof(path), "%s/input_layout.json", nanoem_dir());
      FILE *fp = std::fopen(path, "w");
      if (!fp) {
          nanoem_log_line("SAVE", "Gagal membuka input_layout.json");
          return;
      }
      std::fprintf(fp, "{\n  \"target\": \"NanoEM Android (ImGui Overlay)\",\n  \"multiTouchIsolation\": true,\n  \"inputMode\": \"%s\",\n  \"preset\": \"orbit\",\n  \"opacity\": %.2f,\n  \"cursorSensitivity\": %.2f,\n  \"buttonsVisible\": [%d,%d,%d,%d,%d,%d,%d]\n}\n",
          g_nanoemTouchMode == 1 ? "cursor" : "touch", g_nanoemOpacity, g_nanoemSensitivity,
          g_nanoemBtnVis[0],g_nanoemBtnVis[1],g_nanoemBtnVis[2],g_nanoemBtnVis[3],g_nanoemBtnVis[4],g_nanoemBtnVis[5],g_nanoemBtnVis[6]);
      std::fflush(fp);
      std::fclose(fp);
      nanoem_log_line("SAVE", path);
  }
  void nanoem_load_layout_json(void) {
      char path[512];
      std::snprintf(path, sizeof(path), "%s/input_layout.json", nanoem_dir());
      FILE *fp = std::fopen(path, "r");
      if (!fp) fp = std::fopen("/sdcard/NanoEM/input_layout.json", "r");
      if (!fp) {
          nanoem_log_line("LOAD", "Tidak ada input_layout.json");
          return;
      }
      char buf[1024] = {0};
      size_t n = std::fread(buf, 1, sizeof(buf) - 1, fp);
      std::fclose(fp);
      if (n == 0) return;
      if (std::strstr(buf, "\"inputMode\": \"touch\"")) g_nanoemTouchMode = 0;
      float sens = 0.0f, op = 0.0f;
      if (const char *p = std::strstr(buf, "\"cursorSensitivity\":")) {
          if (std::sscanf(p, "\"cursorSensitivity\": %f", &sens) == 1 && sens >= 0.2f && sens <= 5.0f) g_nanoemSensitivity = sens;
      }
      if (const char *p = std::strstr(buf, "\"opacity\":")) {
          if (std::sscanf(p, "\"opacity\": %f", &op) == 1 && op >= 0.1f && op <= 1.0f) g_nanoemOpacity = op;
      }
      if (const char *p = std::strstr(buf, "\"buttonsVisible\":")) {
          int v[7];
          if (std::sscanf(p, "\"buttonsVisible\": [%d,%d,%d,%d,%d,%d,%d]", &v[0],&v[1],&v[2],&v[3],&v[4],&v[5],&v[6]) == 7) {
              for (int i = 0; i < 7; i++) g_nanoemBtnVis[i] = v[i] ? 1 : 0;
          }
      }
      nanoem_log_line("LOAD", path);
  }
}
"""
pos = ui.index("\nnamespace ")
ui = ui[:pos] + globals_ + ui[pos:]

# 6. File browser /sdcard/NanoEM
browser = r"""    if (g_nanoemDialogType >= 0) {
        static std::string cwd("/sdcard/NanoEM");
        const ImVec2 size = ImGui::GetIO().DisplaySize;
        ImGui::SetNextWindowPos(ImVec2(size.x * 0.2f, size.y * 0.08f), ImGuiCond_Appearing);
        ImGui::SetNextWindowSize(ImVec2(size.x * 0.6f, size.y * 0.7f), ImGuiCond_Appearing);
        ImGui::SetNextWindowFocus();
        bool open = true;
        if (ImGui::Begin("Pilih file##android", &open, ImGuiWindowFlags_NoCollapse | ImGuiWindowFlags_NoSavedSettings)) {
            ImGui::TextUnformatted(cwd.c_str());
            const ImVec2 row(0, 44.0f);
            if (cwd != "/sdcard" && ImGui::Selectable("[..] Naik", false, 0, row)) {
                cwd.erase(cwd.find_last_of('/'));
            }
            std::vector<std::pair<bool, std::string> > entries;
            if (DIR *dir = ::opendir(cwd.c_str())) {
                const std::string allowed = std::string(";") + g_nanoemDialogExt + ";";
                while (struct dirent *ent = ::readdir(dir)) {
                    if (ent->d_name[0] == '.') continue;
                    const bool isDir = ent->d_type == DT_DIR;
                    bool match = isDir;
                    if (const char *dot = std::strrchr(ent->d_name, '.')) {
                        std::string ext = std::string(";") + (dot + 1) + ";";
                        for (size_t i = 0; i < ext.size(); i++) ext[i] = static_cast<char>(::tolower(static_cast<unsigned char>(ext[i])));
                        match = match || allowed.find(ext) != std::string::npos;
                    }
                    if (match) entries.push_back(std::make_pair(!isDir, std::string(ent->d_name)));
                }
                ::closedir(dir);
            } else {
                ImGui::TextUnformatted("Folder tidak bisa dibuka. Cek izin akses semua file.");
            }
            std::sort(entries.begin(), entries.end());
            for (size_t i = 0; i < entries.size(); i++) {
                const std::string label = (entries[i].first ? "" : "[folder] ") + entries[i].second;
                if (ImGui::Selectable(label.c_str(), false, 0, row)) {
                    if (entries[i].first) {
                        pickedPath = cwd + "/" + entries[i].second;
                        pickedType = g_nanoemDialogType;
                        g_nanoemDialogType = -1;
                    } else {
                        cwd += "/" + entries[i].second;
                    }
                }
            }
        }
        ImGui::End();
        if (!open) g_nanoemDialogType = -1;
    }
"""
loader = r"""
        if (pickedType >= 0 && project) {
            nanoem_log_line("MODEL", pickedPath.c_str());
            Error error;
            const URI fileURI(URI::createFromFilePath(pickedPath.c_str()));
            const bool loadedOk = project->fileManager()->loadFromFileWithModalDialog(
                fileURI, static_cast<IFileManager::DialogType>(pickedType), project, error);
            if (loadedOk) {
                nanoem_log_line("LOAD_OK", pickedPath.c_str());
            } else {
                nanoem_log_line("LOAD_ERR", pickedPath.c_str());
            }
            error.notify(project->eventPublisher());
        }"""
ui = ui.replace("ImGui::NewFrame();", "ImGui::NewFrame();\n        std::string pickedPath;\n        int pickedType = -1;", 1)
i = ui.index("ImGui::Render();", ui.index("pickedType = -1;"))
ui = ui[:i] + "{\n" + browser + "}\n        " + ui[i:]
end = "m_applicationPtr->endDefaultPass();"
i = ui.index(end, i + len(browser)) + len(end)
ui = ui[:i] + loader + ui[i:]
includes = "#include <algorithm>\n#include <cctype>\n#include <cstdio>\n#include <cstring>\n#include <string>\n#include <vector>\n#include <dirent.h>\n"
i = ui.index("#include ")
ui = ui[:i] + includes + ui[i:]
i = ui.index("\nnamespace ")
ui = ui[:i] + "\nextern \"C\" { int g_nanoemDialogType = -1; char g_nanoemDialogExt[512]; }\n" + ui[i:]
with open(path, "w") as f:
    f.write(ui)

# 7. Hook dialog file di BaseApplicationService.cc
with open("emapp/src/BaseApplicationService.cc", "r") as f:
    app = f.read()
for name in ["publishQueryOpenSingleFileDialogEvent", "publishQueryOpenMultipleFilesDialogEvent"]:
    head = "BaseApplicationService::EventPublisher::" + name + "("
    brace = app.index("\n{\n", app.index(head)) + 3
    hook = r"""#if defined(__ANDROID__)
    {
        size_t length = 0;
        g_nanoemDialogExt[0] = 0;
        for (StringList::const_iterator it = allowedExtensions.begin(); it != allowedExtensions.end(); ++it) {
            const int n = snprintf(g_nanoemDialogExt + length, sizeof(g_nanoemDialogExt) - length, "%s;", it->c_str());
            if (n < 0 || length + n >= sizeof(g_nanoemDialogExt)) break;
            length += n;
        }
        g_nanoemDialogType = static_cast<int>(value);
        return;
    }
#endif
"""
    app = app[:brace] + hook + app[brace:]
i = app.index("\nnamespace ")
app = app[:i] + "\n#include <cstdio>\nextern \"C\" { extern int g_nanoemDialogType; extern char g_nanoemDialogExt[512]; }\n" + app[i:]
with open("emapp/src/BaseApplicationService.cc", "w") as f:
    f.write(app)

# 8. Fallback resolusi tekstur case-insensitive + backslash -> slash + log TEX_OK/TEX_MISS pada FileUtils.cc
fu_paths = glob.glob("emapp/src/**/FileUtils.cc", recursive=True) + glob.glob("sapp/**/FileUtils.cc", recursive=True)
for fp in fu_paths[:1]:
    with open(fp, "r") as f:
        fu = f.read()
    if "fopen(" in fu and "nanoem_resolve_ci" not in fu:
        helper = r"""
#if defined(__ANDROID__)
#include <cstdio>
extern "C" void nanoem_log_line(const char *tag, const char *msg);
static std::string nanoem_resolve_ci(const char *rawPath) {
    if (!rawPath || !*rawPath) return std::string();
    std::string p(rawPath);
    for (char &c : p) if (c == '\\') c = '/';
    if (::access(p.c_str(), R_OK) == 0) return p;
    size_t slash = p.find_last_of('/');
    if (slash == std::string::npos) {
        nanoem_log_line("TEX_MISS", p.c_str());
        return p;
    }
    std::string dirPath = p.substr(0, slash);
    std::string base = p.substr(slash + 1);
    std::string baseLow = base;
    for (char &c : baseLow) c = (char)::tolower((unsigned char)c);
    if (DIR *d = ::opendir(dirPath.c_str())) {
        while (struct dirent *ent = ::readdir(d)) {
            std::string eLow(ent->d_name);
            for (char &c : eLow) c = (char)::tolower((unsigned char)c);
            if (eLow == baseLow) {
                ::closedir(d);
                return dirPath + "/" + ent->d_name;
            }
        }
        ::closedir(d);
    }
    nanoem_log_line("TEX_MISS", p.c_str());
    return p;
}
static FILE* nanoem_fopen_ci(const char *path, const char *mode) {
    std::string resolved = nanoem_resolve_ci(path);
    FILE *fp = std::fopen(resolved.c_str(), mode);
    if (fp) {
        nanoem_log_line("TEX_OK", resolved.c_str());
    } else {
        nanoem_log_line("TEX_MISS", resolved.c_str());
    }
    return fp;
}
#endif
"""
        fu = "#include <unistd.h>\n#include <dirent.h>\n#include <cctype>\n#include <string>\n" + helper + fu
        fu = fu.replace("std::fopen(", "nanoem_fopen_ci(").replace("fopen(", "nanoem_fopen_ci(")
        fu = fu.replace("FILE *fp = nanoem_fopen_ci(resolved.c_str(), mode);", "FILE *fp = std::fopen(resolved.c_str(), mode);")
        with open(fp, "w") as f:
            f.write(fu)

# 8b. Tambah log TEX_OPEN / fopen di file *Texture*.cc, *Image*.cc, *Model*.cc
tex_targets = (
    glob.glob("emapp/src/**/*Texture*.cc", recursive=True)
    + glob.glob("emapp/src/**/*Image*.cc", recursive=True)
    + glob.glob("emapp/src/**/*Model*.cc", recursive=True)
)
patched_tex = 0
for tp in sorted(set(tex_targets)):
    with open(tp, "r") as f:
        tsrc = f.read()
    if "nanoem_fopen_tex_log" in tsrc:
        continue
    if "fopen(" not in tsrc and "stbi_load" not in tsrc:
        continue
    theader = r"""
#if defined(__ANDROID__)
#include <cstdio>
extern "C" void nanoem_log_line(const char *tag, const char *msg);
static FILE* nanoem_fopen_tex_log(const char *path, const char *mode) {
    FILE *fp = std::fopen(path, mode);
    nanoem_log_line(fp ? "TEX_OK" : "TEX_MISS", path ? path : "(null)");
    return fp;
}
#endif
"""
    tsrc = theader + tsrc
    tsrc = tsrc.replace("std::fopen(", "nanoem_fopen_tex_log(").replace("fopen(", "nanoem_fopen_tex_log(")
    tsrc = tsrc.replace("FILE *fp = nanoem_fopen_tex_log(path, mode);", "FILE *fp = std::fopen(path, mode);")
    with open(tp, "w") as f:
        f.write(tsrc)
    patched_tex += 1
print(f"OK: hook TEX_OK/TEX_MISS terpasang di {patched_tex} file Model/Texture/Image")

# 9. Log diagnostik tekstur, material, dan shader ke logcat + nanoem_debug.log (dengan flush & fallback)
log_targets = (
    glob.glob("emapp/src/**/*Texture*.cc", recursive=True)
    + glob.glob("emapp/src/**/*Material*.cc", recursive=True)
    + glob.glob("emapp/src/**/*Shader*.cc", recursive=True)
    + glob.glob("emapp/src/**/*Image*.cc", recursive=True)
)
patched_logs = 0
for lp in sorted(set(log_targets))[:8]:
    with open(lp, "r") as f:
        src = f.read()
    if "nanoem_log_err" in src:
        continue
    header = r"""
#if defined(__ANDROID__)
#include <cstdarg>
#include <cstdio>
extern "C" void nanoem_log_line(const char *tag, const char *msg);
static void nanoem_log_err(const char *tag, const char *fmt, ...) {
    char buf[512];
    va_list args;
    va_start(args, fmt);
    std::vsnprintf(buf, sizeof(buf), fmt, args);
    va_end(args);
    nanoem_log_line(tag, buf);
}
#endif
"""
    src = header + src
    src = src.replace(
        "sg_make_shader(",
        '#if defined(__ANDROID__)\n    nanoem_log_err("SHADER", "sg_make_shader called");\n#endif\n    sg_make_shader('
    )
    src = src.replace(
        "sg_make_image(",
        '#if defined(__ANDROID__)\n    nanoem_log_err("IMAGE", "sg_make_image called");\n#endif\n    sg_make_image('
    )
    with open(lp, "w") as f:
        f.write(src)
    patched_logs += 1
print(f"OK: semua patch selesai (log terpasang di {patched_logs} file)")


# 10. Patch emapp/src/ImageLoader.cc: log TEX_OK/TEX_MISS/TEX_DEC_ERR + resolve backslash/case-insensitive
with open("emapp/src/ImageLoader.cc", "r") as f:
    il = f.read()

il_target = """    if (lastChr != '/' && FileUtils::exists(fileURI)) {
        FileReaderScope scope(nullptr);
        if (scope.open(fileURI, error)) {
            ByteArray bytes;
            FileUtils::read(scope, bytes, error);
            if (!error.hasReason()) {
                if (!m_project->isMipmapEnabled()) {
                    flags &= ~ImageLoader::kFlagsEnableMipmap;
                }
                const ImmutableImageContainer container(
                    filename, bytes, Vector2UI16(), wrap, m_project->maxAnisotropyValue(), flags);
                imageView = decodeImageContainer(container, drawable, error);
            }
        }
    }"""

il_replacement = """#if defined(__ANDROID__)
    URI resolvedURI = fileURI;
    {
        std::string p(fileURI.absolutePath().c_str());
        for (size_t i = 0; i < p.size(); i++) if (p[i] == '\\\\') p[i] = '/';
        if (!FileUtils::exists(URI::createFromFilePath(p.c_str()))) {
            size_t slash = p.find_last_of('/');
            if (slash != std::string::npos) {
                std::string dirPath = p.substr(0, slash);
                std::string baseLow = p.substr(slash + 1);
                for (size_t i = 0; i < baseLow.size(); i++) baseLow[i] = static_cast<char>(::tolower(static_cast<unsigned char>(baseLow[i])));
                if (DIR *d = ::opendir(dirPath.c_str())) {
                    while (struct dirent *ent = ::readdir(d)) {
                        std::string eLow(ent->d_name);
                        for (size_t i = 0; i < eLow.size(); i++) eLow[i] = static_cast<char>(::tolower(static_cast<unsigned char>(eLow[i])));
                        if (eLow == baseLow) {
                            p = dirPath + "/" + ent->d_name;
                            break;
                        }
                    }
                    ::closedir(d);
                }
            }
        }
        resolvedURI = URI::createFromFilePath(p.c_str());
    }
    if (lastChr != '/' && FileUtils::exists(resolvedURI)) {
        FileReaderScope scope(nullptr);
        if (scope.open(resolvedURI, error)) {
            ByteArray bytes;
            FileUtils::read(scope, bytes, error);
            if (!error.hasReason()) {
                if (!m_project->isMipmapEnabled()) {
                    flags &= ~ImageLoader::kFlagsEnableMipmap;
                }
                const ImmutableImageContainer container(
                    filename, bytes, Vector2UI16(), wrap, m_project->maxAnisotropyValue(), flags);
                imageView = decodeImageContainer(container, drawable, error);
                if (imageView) {
                    nanoem_log_line("TEX_OK", resolvedURI.absolutePath().c_str());
                } else {
                    nanoem_log_line("TEX_DEC_ERR", resolvedURI.absolutePath().c_str());
                }
            } else {
                nanoem_log_line("TEX_READ_ERR", resolvedURI.absolutePath().c_str());
            }
        } else {
            nanoem_log_line("TEX_OPEN_ERR", resolvedURI.absolutePath().c_str());
        }
    } else if (lastChr != '/') {
        nanoem_log_line("TEX_MISS", resolvedURI.absolutePath().c_str());
    }
#else
    if (lastChr != '/' && FileUtils::exists(fileURI)) {
        FileReaderScope scope(nullptr);
        if (scope.open(fileURI, error)) {
            ByteArray bytes;
            FileUtils::read(scope, bytes, error);
            if (!error.hasReason()) {
                if (!m_project->isMipmapEnabled()) {
                    flags &= ~ImageLoader::kFlagsEnableMipmap;
                }
                const ImmutableImageContainer container(
                    filename, bytes, Vector2UI16(), wrap, m_project->maxAnisotropyValue(), flags);
                imageView = decodeImageContainer(container, drawable, error);
            }
        }
    }
#endif"""

assert il_target in il, "Target ImageLoader::load tidak ditemukan!"
il_inc = "#if defined(__ANDROID__)\n#include <cctype>\n#include <dirent.h>\n#include <string>\nextern \"C\" void nanoem_log_line(const char *tag, const char *msg);\n#endif\n"
il = il_inc + il.replace(il_target, il_replacement, 1)
with open("emapp/src/ImageLoader.cc", "w") as f:
    f.write(il)
print("OK: ImageLoader::load di-patch untuk Android (TEX_OK/TEX_MISS/TEX_DEC_ERR + case-insensitive)")


# 11. Patch emapp/src/StringUtils.cc: Konversi UTF-16LE / UTF-8 di Android tanpa ICU
with open("emapp/src/StringUtils.cc", "r") as f:
    su = f.read()

old_get_utf8 = """void
StringUtils::getUtf8String(const char *value, nanoem_rsize_t length, nanoem_codec_type_t codec,
    nanoem_unicode_string_factory_t *factory, String &result)
{
    nanoem_status_t status = NANOEM_STATUS_SUCCESS;
    nanoem_unicode_string_t *s = nanoemUnicodeStringFactoryCreateStringWithEncoding(
        factory, reinterpret_cast<const nanoem_u8_t *>(value), length, codec, &status);
    if (status == NANOEM_STATUS_SUCCESS) {
        getUtf8String(s, factory, result);
        nanoemUnicodeStringFactoryDestroyString(factory, s);
    }
}"""

new_get_utf8 = """#if defined(__ANDROID__)
static void
nanoem_utf16le_to_utf8(const char *value, nanoem_rsize_t length, String &result)
{
    MutableString mut;
    mut.reserve(length + 1);
    const unsigned char *p = reinterpret_cast<const unsigned char *>(value);
    nanoem_rsize_t i = 0;
    while (i + 1 < length) {
        uint32_t cp = uint32_t(p[i]) | (uint32_t(p[i + 1]) << 8);
        i += 2;
        if (cp == 0) break;
        if (cp >= 0xD800 && cp <= 0xDBFF && i + 1 < length) {
            uint32_t lo = uint32_t(p[i]) | (uint32_t(p[i + 1]) << 8);
            if (lo >= 0xDC00 && lo <= 0xDFFF) {
                cp = 0x10000 + (((cp - 0xD800) << 10) | (lo - 0xDC00));
                i += 2;
            }
        }
        if (cp < 0x80) {
            mut.push_back(static_cast<char>(cp));
        } else if (cp < 0x800) {
            mut.push_back(static_cast<char>(0xC0 | (cp >> 6)));
            mut.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else if (cp < 0x10000) {
            mut.push_back(static_cast<char>(0xE0 | (cp >> 12)));
            mut.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            mut.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else {
            mut.push_back(static_cast<char>(0xF0 | (cp >> 18)));
            mut.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
            mut.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            mut.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        }
    }
    result = String(mut.data(), mut.size());
}
#endif

void
StringUtils::getUtf8String(const char *value, nanoem_rsize_t length, nanoem_codec_type_t codec,
    nanoem_unicode_string_factory_t *factory, String &result)
{
#if defined(__ANDROID__)
    if (!value || length == 0) {
        result = String();
        return;
    }
    if (codec == NANOEM_CODEC_TYPE_UTF16) {
        nanoem_utf16le_to_utf8(value, length, result);
        return;
    }
    if (codec == NANOEM_CODEC_TYPE_UTF8) {
        result = String(value, length);
        return;
    }
#endif
    nanoem_status_t status = NANOEM_STATUS_SUCCESS;
    nanoem_unicode_string_t *s = nanoemUnicodeStringFactoryCreateStringWithEncoding(
        factory, reinterpret_cast<const nanoem_u8_t *>(value), length, codec, &status);
    if (status == NANOEM_STATUS_SUCCESS) {
        getUtf8String(s, factory, result);
        nanoemUnicodeStringFactoryDestroyString(factory, s);
    }
}"""

assert old_get_utf8 in su, "Target getUtf8String di StringUtils.cc tidak ditemukan!"
su = su.replace(old_get_utf8, new_get_utf8, 1)
with open("emapp/src/StringUtils.cc", "w") as f:
    f.write(su)
print("OK: StringUtils::getUtf8String di-patch untuk konversi UTF-16LE -> UTF-8 di Android")


# 12. Factory Unicode asli untuk Android (tanpa ICU): semua string internal jadi UTF-8.
#     Factory bawaan hanya menyalin byte mentah, jadi UTF-16LE (PMX) terpotong di huruf pertama
#     dan Shift-JIS (PMD/VMD) tidak pernah dikonversi.
def _cp932_tables():
    dec = []
    for code in list(range(0xA1, 0xE0)) + list(range(0x8140, 0xFCFD)):
        try:
            ch = code.to_bytes(1 if code < 0x100 else 2, "big").decode("cp932")
        except UnicodeDecodeError:
            continue
        if len(ch) == 1:
            dec.append((code, ord(ch)))
    enc = {}
    for _, u in dec:
        enc[u] = int.from_bytes(chr(u).encode("cp932"), "big")
    def emit(name, rows):
        body = ",".join("{0x%04X,0x%04X}" % r for r in rows)
        return "static const unsigned short %s[][2] = {%s};\n" % (name, body)
    return emit("kCp932Decode", dec) + emit("kCp932Encode", sorted(enc.items()))

codec_header = r"""
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <string>

namespace nanoem_android_codec {
__TABLES__
static uint32_t lookup(const unsigned short (*t)[2], size_t n, uint32_t key) {
    size_t lo = 0, hi = n;
    while (lo < hi) {
        const size_t mid = (lo + hi) / 2;
        if (t[mid][0] < key) lo = mid + 1; else hi = mid;
    }
    return (lo < n && t[lo][0] == key) ? t[lo][1] : 0;
}
static void putUtf8(std::string &s, uint32_t c) {
    if (c < 0x80) {
        s += char(c);
    } else if (c < 0x800) {
        s += char(0xC0 | (c >> 6)); s += char(0x80 | (c & 0x3F));
    } else if (c < 0x10000) {
        s += char(0xE0 | (c >> 12)); s += char(0x80 | ((c >> 6) & 0x3F)); s += char(0x80 | (c & 0x3F));
    } else {
        s += char(0xF0 | (c >> 18)); s += char(0x80 | ((c >> 12) & 0x3F));
        s += char(0x80 | ((c >> 6) & 0x3F)); s += char(0x80 | (c & 0x3F));
    }
}
static uint32_t nextUtf8(const unsigned char *&p) {
    uint32_t c = *p++;
    int n = 0;
    if (c >= 0xF0) { c &= 0x07; n = 3; }
    else if (c >= 0xE0) { c &= 0x0F; n = 2; }
    else if (c >= 0xC0) { c &= 0x1F; n = 1; }
    while (n-- > 0 && (*p & 0xC0) == 0x80) c = (c << 6) | (*p++ & 0x3F);
    return c;
}
static void *dup(const std::string &s, nanoem_status_t *status) {
    char *d = static_cast<char *>(std::calloc(s.size() + 1, 1));
    if (d) std::memcpy(d, s.data(), s.size());
    if (status) *status = d ? NANOEM_STATUS_SUCCESS : NANOEM_STATUS_ERROR_MALLOC_FAILED;
    return d;
}
static nanoem_unicode_string_t *fromUtf8(void *, const nanoem_u8_t *in, nanoem_rsize_t len, nanoem_status_t *status) {
    const char *s = reinterpret_cast<const char *>(in);
    return static_cast<nanoem_unicode_string_t *>(dup(std::string(s, strnlen(s, len)), status));
}
static nanoem_unicode_string_t *fromUtf16(void *, const nanoem_u8_t *in, nanoem_rsize_t len, nanoem_status_t *status) {
    std::string out;
    for (nanoem_rsize_t i = 0; i + 1 < len; i += 2) {
        uint32_t c = in[i] | (uint32_t(in[i + 1]) << 8);
        if (c == 0) break;
        if (c >= 0xD800 && c <= 0xDBFF && i + 3 < len) {
            const uint32_t low = in[i + 2] | (uint32_t(in[i + 3]) << 8);
            if (low >= 0xDC00 && low <= 0xDFFF) {
                c = 0x10000 + ((c - 0xD800) << 10) + (low - 0xDC00);
                i += 2;
            }
        }
        putUtf8(out, c);
    }
    return static_cast<nanoem_unicode_string_t *>(dup(out, status));
}
static nanoem_unicode_string_t *fromCp932(void *, const nanoem_u8_t *in, nanoem_rsize_t len, nanoem_status_t *status) {
    std::string out;
    const size_t n = sizeof(kCp932Decode) / sizeof(kCp932Decode[0]);
    for (nanoem_rsize_t i = 0; i < len && in[i]; i++) {
        uint32_t code = in[i];
        if (code < 0x80) { out += char(code); continue; }
        if ((code >= 0x81 && code <= 0x9F) || (code >= 0xE0 && code <= 0xFC)) {
            if (i + 1 >= len || !in[i + 1]) break; /* nama PMD/VMD bisa terpotong di tengah karakter */
            code = (code << 8) | in[++i];
        }
        const uint32_t u = lookup(kCp932Decode, n, code);
        putUtf8(out, u ? u : '?');
    }
    return static_cast<nanoem_unicode_string_t *>(dup(out, status));
}
static nanoem_u8_t *toUtf8(void *, const nanoem_unicode_string_t *string, nanoem_rsize_t *length, nanoem_status_t *status) {
    const std::string out(string ? reinterpret_cast<const char *>(string) : "");
    *length = out.size();
    return static_cast<nanoem_u8_t *>(dup(out, status));
}
static nanoem_u8_t *toUtf16(void *, const nanoem_unicode_string_t *string, nanoem_rsize_t *length, nanoem_status_t *status) {
    const unsigned char *p = reinterpret_cast<const unsigned char *>(string ? reinterpret_cast<const char *>(string) : "");
    std::string out;
    auto put = [&out](uint32_t v) { out += char(v & 0xFF); out += char(v >> 8); };
    while (*p) {
        uint32_t c = nextUtf8(p);
        if (c >= 0x10000) { c -= 0x10000; put(0xD800 | (c >> 10)); put(0xDC00 | (c & 0x3FF)); }
        else put(c);
    }
    *length = out.size();
    out += '\0'; /* terminator UTF-16 dua byte */
    return static_cast<nanoem_u8_t *>(dup(out, status));
}
static nanoem_u8_t *toCp932(void *, const nanoem_unicode_string_t *string, nanoem_rsize_t *length, nanoem_status_t *status) {
    const unsigned char *p = reinterpret_cast<const unsigned char *>(string ? reinterpret_cast<const char *>(string) : "");
    std::string out;
    const size_t n = sizeof(kCp932Encode) / sizeof(kCp932Encode[0]);
    while (*p) {
        const uint32_t c = nextUtf8(p);
        if (c < 0x80) { out += char(c); continue; }
        const uint32_t code = c < 0x10000 ? lookup(kCp932Encode, n, c) : 0;
        if (code > 0xFF) { out += char(code >> 8); out += char(code & 0xFF); }
        else out += char(code ? code : '?');
    }
    *length = out.size();
    return static_cast<nanoem_u8_t *>(dup(out, status));
}
/* nama bisa NULL, mis. induk dari tulang akar saat PMD diubah ke PMX */
static nanoem_i32_t hashName(void *, const nanoem_unicode_string_t *string) {
    uint32_t h = 2166136261u;
    for (const char *p = reinterpret_cast<const char *>(string); p && *p; p++) h = (h ^ uint8_t(*p)) * 16777619u;
    return static_cast<nanoem_i32_t>(h);
}
static int compareName(void *, const nanoem_unicode_string_t *l, const nanoem_unicode_string_t *r) {
    if (!l || !r) return l == r ? 0 : (l ? 1 : -1);
    return std::strcmp(reinterpret_cast<const char *>(l), reinterpret_cast<const char *>(r));
}
static void destroyString(void *, nanoem_unicode_string_t *s) { std::free(s); }
static void destroyBytes(void *, nanoem_u8_t *s) { std::free(s); }
static void install(nanoem_unicode_string_factory_t *f) {
    if (!f) return;
    nanoemUnicodeStringFactorySetConvertFromUtf8Callback(f, fromUtf8);
    nanoemUnicodeStringFactorySetConvertFromUtf16Callback(f, fromUtf16);
    nanoemUnicodeStringFactorySetConvertFromCp932Callback(f, fromCp932);
    nanoemUnicodeStringFactorySetConvertToUtf8Callback(f, toUtf8);
    nanoemUnicodeStringFactorySetConvertToUtf16Callback(f, toUtf16);
    nanoemUnicodeStringFactorySetConvertToCp932Callback(f, toCp932);
    nanoemUnicodeStringFactorySetHashCallback(f, hashName);
    nanoemUnicodeStringFactorySetCompareCallback(f, compareName);
    nanoemUnicodeStringFactorySetDestroyStringCallback(f, destroyString);
    nanoemUnicodeStringFactorySetDestroyByteArrayCallback(f, destroyBytes);
}
} // namespace nanoem_android_codec
"""
with open("emapp/src/nanoem_android_codec.h", "w") as f:
    f.write(codec_header.replace("__TABLES__", _cp932_tables()))

with open("emapp/src/CommonInclude.cc", "r") as f:
    ci = f.read()
ci_old = "    return nanoemUnicodeStringFactoryCreate(status);\n}"
ci_new = """#if defined(__ANDROID__)
    nanoem_unicode_string_factory_t *factory = nanoemUnicodeStringFactoryCreate(status);
    nanoem_android_codec::install(factory);
    return factory;
#else
    return nanoemUnicodeStringFactoryCreate(status);
#endif
}"""
assert ci_old in ci, "Target CreateEXT di CommonInclude.cc tidak ditemukan!"
ci = ci.replace(ci_old, ci_new, 1)
ci_marker = 'extern "C" {\n'
assert ci_marker in ci
ci = ci.replace(ci_marker, '#if defined(__ANDROID__)\n#include "nanoem_android_codec.h"\n#endif\n\n' + ci_marker, 1)
with open("emapp/src/CommonInclude.cc", "w") as f:
    f.write(ci)
print("OK: factory Unicode UTF-8 / UTF-16LE / CP932 terpasang")


# 13. Dialog Simpan untuk Android: tanpa keyboard, nama file otomatis di /sdcard/NanoEM/Simpan
with open("emapp/src/BaseApplicationService.cc", "r") as f:
    app = f.read()
head = "BaseApplicationService::EventPublisher::publishQuerySaveFileDialogEvent("
brace = app.index("\n{\n", app.index(head)) + 3
save_hook = r"""#if defined(__ANDROID__)
    {
        g_nanoemSaveExt[0] = 0;
        for (StringList::const_iterator it = allowedExtensions.begin(); it != allowedExtensions.end(); ++it) {
            if (g_nanoemSaveExt[0] == 0 || strcmp(it->c_str(), "nmm") == 0) {
                snprintf(g_nanoemSaveExt, sizeof(g_nanoemSaveExt), "%s", it->c_str());
            }
        }
        g_nanoemSaveType = static_cast<int>(value);
        return;
    }
#endif
"""
app = app[:brace] + save_hook + app[brace:]
i = app.index("\nnamespace ")
app = app[:i] + '\n#include <cstring>\nextern "C" { extern int g_nanoemSaveType; extern char g_nanoemSaveExt[32]; }\n' + app[i:]
with open("emapp/src/BaseApplicationService.cc", "w") as f:
    f.write(app)

with open(path, "r") as f:
    ui = f.read()
saver = r"""
        if (g_nanoemSaveType >= 0 && project) {
            const int saveType = g_nanoemSaveType;
            g_nanoemSaveType = -1;
            ::mkdir("/sdcard/NanoEM/Simpan", 0775);
            char savePath[256];
            const time_t now = ::time(nullptr);
            struct tm local;
            ::localtime_r(&now, &local);
            std::snprintf(savePath, sizeof(savePath), "/sdcard/NanoEM/Simpan/nanoem_%04d%02d%02d_%02d%02d%02d.%s",
                local.tm_year + 1900, local.tm_mon + 1, local.tm_mday, local.tm_hour, local.tm_min, local.tm_sec,
                g_nanoemSaveExt);
            Error error;
            const URI saveURI(URI::createFromFilePath(savePath));
            const bool saved = project->fileManager()->saveAsFile(
                saveURI, static_cast<IFileManager::DialogType>(saveType), project, error);
            nanoem_log_line(saved ? "SAVE_OK" : "SAVE_ERR", savePath);
            error.notify(project->eventPublisher());
        }"""
actions = r"""
        if (g_nanoemAction >= 0 && project) {
            const int action = g_nanoemAction;
            g_nanoemAction = -1;
            const nanoem_frame_index_t frame = project->currentLocalFrameIndex();
            Error error;
            switch (action) {
            case 9: if (project->canUndo()) project->handleUndoAction(); break;
            case 10: if (project->canRedo()) project->handleRedoAction(); break;
            case 11: project->handleCopyAction(error); break;
            case 12: project->handlePasteAction(error); break;
            case 13: project->seek(0, true); break;
            case 14: if (frame > 0) project->seek(frame - 1, true); break;
            case 15: project->togglePlaying(); break;
            case 16: project->seek(frame + 1, true); break;
            default: break;
            }
            error.notify(project->eventPublisher());
        }"""
anchor = loader
assert anchor in ui, "Target penyimpanan tidak ditemukan!"
ui = ui.replace(anchor, anchor + saver + actions, 1)
i = ui.index("\nnamespace ")
ui = ui[:i] + '\n#include <ctime>\nextern "C" { int g_nanoemSaveType = -1; char g_nanoemSaveExt[32]; }\n' + ui[i:]
with open(path, "w") as f:
    f.write(ui)
print("OK: dialog Simpan Android terpasang")

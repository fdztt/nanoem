#!/usr/bin/env python3
import glob
import os

hud_decl = r"""extern "C" {
  extern int g_nanoemTouchMode, g_nanoemDragButton, g_nanoemGearOpen, g_nanoemFormOpen;
  extern float g_nanoemCursorX, g_nanoemCursorY, g_nanoemGearX, g_nanoemGearY, g_nanoemSensitivity, g_nanoemOpacity;
  extern float g_nanoemSize, g_nanoemGearSize, g_nanoemHoldDelay, g_nanoemScrollSpeed, g_nanoemGearRX, g_nanoemGearRY;
  extern float g_nanoemBtnX[19], g_nanoemBtnY[19], g_nanoemBtnScale[19], g_nanoemBtnRect[19][4], g_nanoemHit[48][4];
  extern int g_nanoemBtnVis[19], g_nanoemBtnDown[19], g_nanoemBtnFlash[19], g_nanoemHitId[48], g_nanoemHitCount;
  extern int g_nanoemModShift, g_nanoemModCtrl, g_nanoemHold, g_nanoemHudHidden, g_nanoemAction;
  extern int g_nanoemTapDrag, g_nanoemTab, g_nanoemEdit, g_nanoemSelected, g_nanoemPressed;
  void nanoem_save_layout_json(void);
  void nanoem_load_layout_json(void);
  void nanoem_reset_layout(void);
  void nanoem_log_line(const char *tag, const char *msg);
  extern int g_nanoemVibrate, g_nanoemBuzz, g_nanoemKbRequest, g_nanoemTextReady;
  extern char g_nanoemText[512];
}
/* id widget panel CFG: digambar di overlay, ditangani di input */
enum {
  HUD_PANEL = 1, HUD_CLOSE, HUD_TAB_GENERAL, HUD_TAB_BUTTONS, HUD_MODE, HUD_TAPDRAG,
  HUD_EDIT, HUD_SAVE, HUD_RESET, HUD_EDIT_DONE, HUD_EDIT_VIS,
  HUD_SLIDER_SENS = 20, HUD_SLIDER_OPACITY, HUD_SLIDER_SIZE, HUD_SLIDER_GEAR, HUD_SLIDER_DELAY, HUD_SLIDER_SCROLL, HUD_SLIDER_ONE,
  HUD_TOGGLE = 40, /* + nomor tombol */
  HUD_VIBRATE = 70, HUD_KEYBOARD = 71
};
"""

# 1. Patch sapp/main.cc: dladdr + /sdcard/NanoEM + Multi-Touch Isolated Virtual Mouse + Direct Foreground CFG Hit-Test
with open("sapp/main.cc", "r") as f:
    content = f.read()

content = content.replace(
    '#include "whereami.h"',
    '#include "whereami.h"\n#include <dlfcn.h>\n#include <chrono>\n#include <cstring>\n#include <cmath>\n#include <csignal>\n#include <sys/stat.h>\n' + hud_decl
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
    BTN_LMB = 0, BTN_RMB, BTN_MMB, BTN_SCROLL_UP, BTN_SCROLL_DOWN, BTN_SHIFT, BTN_CTRL, BTN_HOLD, BTN_HIDE,
    BTN_UNDO, BTN_ESC = 17, BTN_KB = 18, BTN_COUNT = 19
};
/* sumber yang sedang menahan sebuah tombol mouse; mouse baru dilepas kalau semua sumber lepas */
enum { SRC_VIEW = 1, SRC_BUTTON = 2, SRC_HOLD = 4 };

struct IsolatedVM {
    uint32_t viewportId = 0, secondId = 0, gearId = 0, sliderId = 0, editId = 0;
    bool viewportActive = false, viewportMoved = false, gesture = false, longDone = false, dragArmed = false;
    bool gearDragging = false, editDragging = false;
    int slider = 0;
    float lastX = 0, lastY = 0, startX = 0, startY = 0, gearStartX = 0, gearStartY = 0, gearTravel = 0;
    float editDX = 0, editDY = 0, tapX = 0, tapY = 0;
    float ax = 0, ay = 0, bx = 0, by = 0, midX = 0, midY = 0, dist = 0;
    double startTime = 0, tapTime = -10;
    int btnOwner[BTN_COUNT] = {-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1};
    int src[3] = {0, 0, 0};
    int releaseIn = 0;
    double frameTime = 0;
    float scrollAcc = 0;
};
static IsolatedVM g_vm;
static const sapp_mousebutton kMouse[3] = { SAPP_MOUSEBUTTON_LEFT, SAPP_MOUSEBUTTON_RIGHT, SAPP_MOUSEBUTTON_MIDDLE };

static void buzz() { if (g_nanoemVibrate) __atomic_store_n(&g_nanoemBuzz, 1, __ATOMIC_RELEASE); }

/* detik sungguhan, supaya waktu tahan/ketuk sama di layar 60 Hz maupun 120 Hz */
static double vmNow() {
    return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
}
static inline float vmClamp(float v, float lo, float hi) { return std::fmin(std::fmax(v, lo), hi); }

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
static inline Vector2SI32 vmPointerPos() {
    return g_nanoemTouchMode == 1 ? vmCursorPos() : vmLogical(g_vm.lastX, g_vm.lastY);
}
static inline int dragIndex() {
    return (g_nanoemDragButton == 1) ? 1 : (g_nanoemDragButton == 2) ? 2 : 0;
}

static void mousePress(sapp::MainWindow *window, int b, int source, const Vector2SI32 &pos) {
    const bool wasUp = g_vm.src[b] == 0;
    g_vm.src[b] |= source;
    if (wasUp) {
        window->handleMouseMove(pos, currentMods());
        window->handleMouseDown(pos, kMouse[b], currentMods());
    }
}
static void mouseRelease(sapp::MainWindow *window, int b, int source, const Vector2SI32 &pos) {
    if (!(g_vm.src[b] & source)) return;
    g_vm.src[b] &= ~source;
    if (g_vm.src[b] == 0) {
        window->handleMouseMove(pos, currentMods());
        window->handleMouseUp(pos, kMouse[b], currentMods());
    }
}
static void releaseView(sapp::MainWindow *window) {
    for (int b = 0; b < 3; b++) mouseRelease(window, b, SRC_VIEW, vmPointerPos());
    g_vm.releaseIn = 0;
}
/* klik singkat: ditahan beberapa frame supaya terbaca oleh editor */
static void vmClick(sapp::MainWindow *window, int b) {
    buzz();
    releaseView(window);
    mousePress(window, b, SRC_VIEW, vmCursorPos());
    g_vm.releaseIn = 5;
}
static void releaseEverything(sapp::MainWindow *window) {
    for (int b = 0; b < 3; b++) mouseRelease(window, b, SRC_VIEW | SRC_BUTTON | SRC_HOLD, vmPointerPos());
    for (int i = 0; i < BTN_COUNT; i++) { g_vm.btnOwner[i] = -1; g_nanoemBtnDown[i] = 0; }
    g_vm.releaseIn = 0;
    g_vm.viewportActive = g_vm.gesture = g_vm.dragArmed = false;
    g_nanoemHold = g_nanoemModShift = g_nanoemModCtrl = 0;
}

/* scroll dikirim sebagai langkah berukuran tetap; kecepatan mengatur seberapa sering */
static const float kScrollStep = 1.0f;

static void vmFrame(sapp::MainWindow *window) {
    const double now = vmNow();
    const float dt = vmClamp((float) (now - g_vm.frameTime), 0.0f, 0.1f);
    g_vm.frameTime = now;
    if (!g_nanoemFormOpen && __atomic_load_n(&g_nanoemTextReady, __ATOMIC_ACQUIRE)) {
        for (const unsigned char *s = (const unsigned char *) g_nanoemText; *s; ) {
            int extra = *s >= 0xF0 ? 3 : *s >= 0xE0 ? 2 : *s >= 0xC0 ? 1 : 0;
            uint32_t cp = extra ? (*s & (0x3F >> extra)) : *s;
            for (++s; extra && (*s & 0xC0) == 0x80; --extra, ++s) cp = (cp << 6) | (*s & 0x3F);
            if (cp == 8 || cp == 10) {
                const sapp_keycode key = cp == 8 ? SAPP_KEYCODE_BACKSPACE : SAPP_KEYCODE_ENTER;
                window->handleKeyDown(key);
                window->handleKeyUp(key);
            }
            else {
                window->handleChar(cp);
            }
        }
        __atomic_store_n(&g_nanoemTextReady, 0, __ATOMIC_RELEASE);
    }
    const int dir = (g_nanoemBtnDown[BTN_SCROLL_UP] ? 1 : 0) - (g_nanoemBtnDown[BTN_SCROLL_DOWN] ? 1 : 0);
    if (dir) {
        g_vm.scrollAcc += dt * 12.0f * g_nanoemScrollSpeed;
        for (; g_vm.scrollAcc >= 1.0f; g_vm.scrollAcc -= 1.0f) window->handleMouseScroll(dir * kScrollStep, currentMods());
    }
    else {
        g_vm.scrollAcc = 0;
    }
    if (g_vm.releaseIn > 0 && --g_vm.releaseIn == 0) releaseView(window);
    for (int i = 0; i < BTN_COUNT; i++) if (g_nanoemBtnFlash[i] > 0) g_nanoemBtnFlash[i]--;
}

static int hitButton(float fx, float fy) {
    for (int i = BTN_COUNT - 1; i >= 0; i--) {
        if (!g_nanoemEdit) {
            if (g_nanoemHudHidden && i != BTN_HIDE) continue;
            if (!g_nanoemBtnVis[i] && i != BTN_HIDE) continue;
        }
        const float *r = g_nanoemBtnRect[i];
        if (fx >= r[0] && fx <= r[2] && fy >= r[1] && fy <= r[3]) return i;
    }
    return -1;
}
static int hitWidget(float fx, float fy) {
    /* yang digambar belakangan ada di atas */
    for (int i = g_nanoemHitCount - 1; i >= 0; i--) {
        const float *r = g_nanoemHit[i];
        if (fx >= r[0] && fx <= r[2] && fy >= r[1] && fy <= r[3]) return i;
    }
    return -1;
}
static bool hitGear(float fx, float fy) {
    if (g_nanoemGearRX <= 0 || g_nanoemGearRY <= 0) return false;
    const float dx = (fx - g_nanoemGearX) / g_nanoemGearRX, dy = (fy - g_nanoemGearY) / g_nanoemGearRY;
    return dx * dx + dy * dy <= 1.44f;
}

static void setSlider(int id, float fx) {
    for (int i = 0; i < g_nanoemHitCount; i++) {
        if (g_nanoemHitId[i] != id) continue;
        const float *r = g_nanoemHit[i];
        const float t = vmClamp((fx - r[0]) / (r[2] - r[0]), 0.0f, 1.0f);
        switch (id) {
        case HUD_SLIDER_SENS:    g_nanoemSensitivity = 0.2f + t * 2.8f; break;
        case HUD_SLIDER_OPACITY: g_nanoemOpacity = t; break;
        case HUD_SLIDER_SIZE:    g_nanoemSize = 0.5f + t * 1.5f; break;
        case HUD_SLIDER_GEAR:    g_nanoemGearSize = 0.5f + t * 1.5f; break;
        case HUD_SLIDER_DELAY:   g_nanoemHoldDelay = 0.2f + t * 1.0f; break;
        case HUD_SLIDER_SCROLL:  g_nanoemScrollSpeed = 0.05f + t * 4.95f; break;
        case HUD_SLIDER_ONE:
            if (g_nanoemSelected >= 0) g_nanoemBtnScale[g_nanoemSelected] = 0.5f + t * 1.5f;
            break;
        }
        break;
    }
}

static void onWidget(sapp::MainWindow *window, int id, float fx, uint32_t touchId) {
    g_nanoemPressed = id;
    if (id >= HUD_CLOSE) buzz();
    if (id >= HUD_SLIDER_SENS && id <= HUD_SLIDER_ONE) {
        g_vm.slider = id;
        g_vm.sliderId = touchId;
        setSlider(id, fx);
        return;
    }
    if (id >= HUD_TOGGLE && id < HUD_TOGGLE + BTN_COUNT) {
        const int b = id - HUD_TOGGLE;
        if (b != BTN_HIDE) g_nanoemBtnVis[b] = !g_nanoemBtnVis[b];
        return;
    }
    switch (id) {
    case HUD_CLOSE:       g_nanoemGearOpen = 0; nanoem_save_layout_json(); break;
    case HUD_TAB_GENERAL: g_nanoemTab = 0; break;
    case HUD_TAB_BUTTONS: g_nanoemTab = 1; break;
    case HUD_MODE:        releaseEverything(window); g_nanoemTouchMode = g_nanoemTouchMode == 1 ? 0 : 1; break;
    case HUD_VIBRATE:     g_nanoemVibrate = !g_nanoemVibrate; buzz(); nanoem_save_layout_json(); break;
    case HUD_KEYBOARD:    g_nanoemKbRequest = 1; break;
    case HUD_TAPDRAG:     g_nanoemTapDrag = !g_nanoemTapDrag; break;
    case HUD_EDIT:
        releaseEverything(window);
        g_nanoemGearOpen = 0;
        g_nanoemHudHidden = 0;
        g_nanoemEdit = 1;
        g_nanoemSelected = -1;
        break;
    case HUD_EDIT_DONE:   g_nanoemEdit = 0; g_nanoemSelected = -1; g_vm.editDragging = false; nanoem_save_layout_json(); break;
    case HUD_EDIT_VIS:
        if (g_nanoemSelected >= 0 && g_nanoemSelected != BTN_HIDE)
            g_nanoemBtnVis[g_nanoemSelected] = !g_nanoemBtnVis[g_nanoemSelected];
        break;
    case HUD_SAVE:        nanoem_save_layout_json(); break;
    case HUD_RESET:       releaseEverything(window); nanoem_reset_layout(); break;
    default: break;
    }
}

static void onButtonDown(sapp::MainWindow *window, int btn, int pid) {
    g_vm.btnOwner[btn] = pid;
    buzz();
    g_nanoemBtnDown[btn] = 1;
    g_nanoemBtnFlash[btn] = 10;
    const Vector2SI32 pos = vmPointerPos();
    switch (btn) {
    case BTN_LMB: mousePress(window, 0, SRC_BUTTON, pos); break;
    case BTN_RMB: mousePress(window, 1, SRC_BUTTON, pos); break;
    case BTN_MMB: mousePress(window, 2, SRC_BUTTON, pos); break;
    case BTN_SCROLL_UP:
    case BTN_SCROLL_DOWN: {
        const int steps = (int) std::fmax(1.0f, g_nanoemScrollSpeed + 0.5f);
        for (int i = 0; i < steps; i++)
            window->handleMouseScroll(btn == BTN_SCROLL_UP ? kScrollStep : -kScrollStep, currentMods());
        break;
    }
    case BTN_SHIFT: g_nanoemModShift = 1; break;
    case BTN_CTRL:  g_nanoemModCtrl = 1; break;
    case BTN_HOLD:
        if (g_nanoemHold) { g_nanoemHold = 0; mouseRelease(window, 0, SRC_HOLD, pos); }
        else { g_nanoemHold = 1; mousePress(window, 0, SRC_HOLD, pos); }
        break;
    case BTN_HIDE: g_nanoemHudHidden = !g_nanoemHudHidden; break;
    case BTN_ESC:  window->handleKeyDown(SAPP_KEYCODE_ESCAPE); break;
    case BTN_KB:    g_nanoemKbRequest = 2; break;
    default: if (!g_nanoemFormOpen) g_nanoemAction = btn; break; /* aksi project ditahan selama form terbuka */
    }
}

static void onButtonUp(sapp::MainWindow *window, int btn) {
    g_vm.btnOwner[btn] = -1;
    g_nanoemBtnDown[btn] = 0;
    switch (btn) {
    case BTN_LMB: mouseRelease(window, 0, SRC_BUTTON, vmPointerPos()); break;
    case BTN_RMB: mouseRelease(window, 1, SRC_BUTTON, vmPointerPos()); break;
    case BTN_MMB: mouseRelease(window, 2, SRC_BUTTON, vmPointerPos()); break;
    case BTN_SHIFT: g_nanoemModShift = 0; break;
    case BTN_CTRL:  g_nanoemModCtrl = 0; break;
    case BTN_ESC:   window->handleKeyUp(SAPP_KEYCODE_ESCAPE); break;
    default: break;
    }
}

static void gestureMetrics(float &mx, float &my, float &d) {
    mx = (g_vm.ax + g_vm.bx) * 0.5f;
    my = (g_vm.ay + g_vm.by) * 0.5f;
    d = std::hypot(g_vm.ax - g_vm.bx, g_vm.ay - g_vm.by);
}

static void viewportDown(sapp::MainWindow *window, const sapp_touchpoint &tp) {
    g_vm.viewportId = tp.identifier;
    g_vm.viewportActive = true;
    g_vm.viewportMoved = g_vm.longDone = false;
    g_vm.startX = g_vm.lastX = tp.pos_x;
    g_vm.startY = g_vm.lastY = tp.pos_y;
    g_vm.startTime = vmNow();
    if (g_nanoemTouchMode != 1) {
        g_vm.dragArmed = false;
        mousePress(window, dragIndex(), SRC_VIEW, vmLogical(tp.pos_x, tp.pos_y));
    }
}

static void viewportMove(sapp::MainWindow *window, const sapp_touchpoint &tp, float fw, float fh) {
    float dx = tp.pos_x - g_vm.lastX, dy = tp.pos_y - g_vm.lastY;
    const bool far = std::hypot(tp.pos_x - g_vm.startX, tp.pos_y - g_vm.startY) > 24.0f;
    if (far) g_vm.viewportMoved = true;
    if (g_nanoemTouchMode != 1) {
        g_vm.lastX = tp.pos_x;
        g_vm.lastY = tp.pos_y;
        window->handleMouseMove(vmLogical(tp.pos_x, tp.pos_y), currentMods());
        return;
    }
    g_vm.lastX = tp.pos_x;
    g_vm.lastY = tp.pos_y;
    g_nanoemCursorX = vmClamp(g_nanoemCursorX + (dx * g_nanoemSensitivity) / fw, 0.0f, 0.999f);
    g_nanoemCursorY = vmClamp(g_nanoemCursorY + (dy * g_nanoemSensitivity) / fh, 0.0f, 0.999f);
    window->handleMouseMove(vmCursorPos(), currentMods());
}

static void viewportUp(sapp::MainWindow *window, const sapp_touchpoint &tp, bool ended) {
    g_vm.viewportActive = false;
    g_vm.dragArmed = false;
    /* mode kursor: sentuhan bebas hanya menggeser kursor, tidak pernah mengklik */
    if (g_nanoemTouchMode != 1) g_vm.releaseIn = 5;
}

static void vmTouch(sapp::MainWindow *window, const sapp_event *event) {
    const float fw = (float) event->framebuffer_width, fh = (float) event->framebuffer_height;
    if (fw <= 0 || fh <= 0) return;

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
            static float pinch = 0; pinch += (d - g_vm.dist) / fh * 12.0f;
            const int whole = (int) pinch; pinch -= whole;
            if (whole) window->handleMouseScroll((float) whole, currentMods());
            g_vm.dist = d;
        }
        g_vm.midX = mx;
        g_vm.midY = my;
    }

    for (int i = 0; i < event->num_touches; i++) {
        const sapp_touchpoint &tp = event->touches[i];
        if (!tp.changed) continue;
        const int pid = (int) (tp.identifier & 0x7fffffff);
        const float fx = tp.pos_x / fw, fy = tp.pos_y / fh;

        if (event->type == SAPP_EVENTTYPE_TOUCHES_BEGAN) {
            if (g_nanoemEdit) {
                const int b = hitButton(fx, fy);
                if (b >= 0) {
                    g_nanoemSelected = b;
                    g_vm.editDragging = true;
                    g_vm.editId = tp.identifier;
                    g_vm.editDX = g_nanoemBtnX[b] - fx;
                    g_vm.editDY = g_nanoemBtnY[b] - fy;
                }
                else {
                    const int w = hitWidget(fx, fy);
                    if (w >= 0) onWidget(window, g_nanoemHitId[w], fx, tp.identifier);
                }
                continue;
            }
            if (hitGear(fx, fy)) {
                g_vm.gearId = tp.identifier;
                g_vm.gearDragging = true;
                g_vm.gearStartX = tp.pos_x;
                g_vm.gearStartY = tp.pos_y;
                g_vm.gearTravel = 0.0f;
                continue;
            }
            if (g_nanoemGearOpen) {
                const int w = hitWidget(fx, fy);
                if (w >= 0) { onWidget(window, g_nanoemHitId[w], fx, tp.identifier); continue; }
            }
            const int b = hitButton(fx, fy);
            if (b >= 0) {
                onButtonDown(window, b, pid);
                continue;
            }
            if (!g_vm.viewportActive) {
                viewportDown(window, tp);
            }
            else if (!g_vm.gesture && !g_nanoemHold && g_nanoemTouchMode != 1) {
                releaseView(window);
                g_vm.gesture = true;
                g_vm.dragArmed = false;
                g_vm.secondId = tp.identifier;
                g_vm.ax = g_vm.lastX; g_vm.ay = g_vm.lastY;
                g_vm.bx = tp.pos_x; g_vm.by = tp.pos_y;
                gestureMetrics(g_vm.midX, g_vm.midY, g_vm.dist);
                mousePress(window, 2, SRC_VIEW, vmLogical(g_vm.midX, g_vm.midY));
            }
        }
        else if (event->type == SAPP_EVENTTYPE_TOUCHES_MOVED) {
            if (g_vm.slider && tp.identifier == g_vm.sliderId) {
                setSlider(g_vm.slider, fx);
            }
            else if (g_vm.editDragging && tp.identifier == g_vm.editId && g_nanoemSelected >= 0) {
                g_nanoemBtnX[g_nanoemSelected] = vmClamp(fx + g_vm.editDX, 0.0f, 1.0f);
                g_nanoemBtnY[g_nanoemSelected] = vmClamp(fy + g_vm.editDY, 0.0f, 1.0f);
            }
            else if (g_vm.gearDragging && tp.identifier == g_vm.gearId) {
                g_vm.gearTravel = std::hypot(tp.pos_x - g_vm.gearStartX, tp.pos_y - g_vm.gearStartY);
                if (g_vm.gearTravel > 24.0f) {
                    g_nanoemGearX = vmClamp(fx, 0.03f, 0.97f);
                    g_nanoemGearY = vmClamp(fy, 0.04f, 0.96f);
                }
            }
            else if (g_vm.viewportActive && !g_vm.gesture && tp.identifier == g_vm.viewportId) {
                viewportMove(window, tp, fw, fh);
            }
        }
        else if (event->type == SAPP_EVENTTYPE_TOUCHES_ENDED || event->type == SAPP_EVENTTYPE_TOUCHES_CANCELLED) {
            const bool ended = event->type == SAPP_EVENTTYPE_TOUCHES_ENDED;
            g_nanoemPressed = 0;
            if (g_vm.slider && tp.identifier == g_vm.sliderId) { g_vm.slider = 0; continue; }
            if (g_vm.editDragging && tp.identifier == g_vm.editId) { g_vm.editDragging = false; continue; }
            if (g_vm.gearDragging && tp.identifier == g_vm.gearId) {
                g_vm.gearDragging = false;
                if (g_vm.gearTravel <= 24.0f && ended) {
                    g_nanoemGearOpen = !g_nanoemGearOpen;
                    if (!g_nanoemGearOpen) nanoem_save_layout_json();
                }
                continue;
            }
            if (g_vm.gesture && (tp.identifier == g_vm.viewportId || tp.identifier == g_vm.secondId)) {
                mouseRelease(window, 2, SRC_VIEW, vmLogical(g_vm.midX, g_vm.midY));
                g_vm.gesture = false;
                g_vm.viewportActive = false;
                continue;
            }
            for (int b = 0; b < BTN_COUNT; b++) {
                if (g_vm.btnOwner[b] == pid) onButtonUp(window, b);
            }
            if (g_vm.viewportActive && tp.identifier == g_vm.viewportId) viewportUp(window, tp, ended);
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
    static const char *const kLabels[19] = { "LMB", "RMB", "MMB", "UP", "DN", "SHF", "CTL", "HOLD", "HIDE", "UNDO",
        "REDO", "COPY", "PASTE", "|<", "PREV", "PLAY", "NEXT", "ESC", "KB" };
    const float opacity = g_nanoemOpacity;
    auto rgba = [](int r, int g, int b, float a) { return IM_COL32(r, g, b, (int) (a * 255.0f)); };
    auto textCenter = [&](const ImVec2 &p0, const ImVec2 &p1, const char *txt, ImU32 col) {
        const ImVec2 ts = ImGui::CalcTextSize(txt);
        list->AddText(ImVec2((p0.x + p1.x - ts.x) * 0.5f, (p0.y + p1.y - ts.y) * 0.5f), col, txt);
    };
    g_nanoemHitCount = 0;

    for (int i = 0; i < 19; i++) {
        const float s = g_nanoemSize * g_nanoemBtnScale[i];
        const float w = 0.056f * s, h = 0.100f * s;
        const float x0 = std::fmin(std::fmax(g_nanoemBtnX[i] - w * 0.5f, 0.0f), 1.0f - w);
        const float y0 = std::fmin(std::fmax(g_nanoemBtnY[i] - h * 0.5f, 0.0f), 1.0f - h);
        g_nanoemBtnRect[i][0] = x0; g_nanoemBtnRect[i][1] = y0;
        g_nanoemBtnRect[i][2] = x0 + w; g_nanoemBtnRect[i][3] = y0 + h;
        const bool visible = i == 8 || g_nanoemBtnVis[i];
        if (!g_nanoemEdit && (!visible || (g_nanoemHudHidden && i != 8))) continue;
        const bool active = g_nanoemBtnDown[i] || g_nanoemBtnFlash[i] > 0 || (i == 5 && g_nanoemModShift) ||
            (i == 6 && g_nanoemModCtrl) || (i == 7 && g_nanoemHold);
        const bool selected = g_nanoemEdit && g_nanoemSelected == i;
        const float a = g_nanoemEdit ? (visible ? 0.9f : 0.35f) : opacity;
        const ImVec2 p0(size.x * x0, size.y * y0), p1(size.x * (x0 + w), size.y * (y0 + h));
        list->AddRectFilled(p0, p1, active ? rgba(60, 140, 255, a) : rgba(18, 22, 30, a * 0.85f), 8.0f);
        list->AddRect(p0, p1, selected ? IM_COL32(255, 210, 70, 255) : rgba(255, 255, 255, a), 8.0f, 0,
            selected ? 4.0f : (active ? 3.0f : 1.5f));
        textCenter(p0, p1, (i == 8 && g_nanoemHudHidden) ? "SHOW" : kLabels[i], rgba(255, 255, 255, a));
    }

    /* widget panel: digambar sekaligus didaftarkan sebagai area sentuh */
    float px = 0, py = 0, pw = 0, ph = 0;
    auto addHit = [&](int id, float x0, float y0, float x1, float y1) {
        if (g_nanoemHitCount >= 48) return;
        float *r = g_nanoemHit[g_nanoemHitCount];
        r[0] = (px + pw * x0) / size.x; r[1] = (py + ph * y0) / size.y;
        r[2] = (px + pw * x1) / size.x; r[3] = (py + ph * y1) / size.y;
        g_nanoemHitId[g_nanoemHitCount++] = id;
    };
    auto button = [&](int id, float x0, float y0, float x1, float y1, const char *txt, ImU32 bg) {
        const ImVec2 b0(px + pw * x0, py + ph * y0), b1(px + pw * x1, py + ph * y1);
        const bool pressed = g_nanoemPressed == id;
        list->AddRectFilled(b0, b1, pressed ? IM_COL32(60, 140, 255, 255) : bg, 6.0f);
        list->AddRect(b0, b1, IM_COL32(210, 220, 235, 220), 6.0f, 0, pressed ? 3.0f : 1.0f);
        textCenter(b0, b1, txt, IM_COL32(255, 255, 255, 255));
        addHit(id, x0, y0, x1, y1);
    };
    auto slider = [&](int id, float y0, float y1, const char *name, float t) {
        char buf[64];
        t = std::fmin(std::fmax(t, 0.0f), 1.0f);
        std::snprintf(buf, sizeof(buf), "%s: %.0f%%", name, t * 100.0f);
        textCenter(ImVec2(px + pw * 0.04f, py + ph * y0), ImVec2(px + pw * 0.40f, py + ph * y1), buf,
            IM_COL32(240, 240, 240, 255));
        const ImVec2 b0(px + pw * 0.43f, py + ph * y0), b1(px + pw * 0.95f, py + ph * y1);
        const float mid = (b0.y + b1.y) * 0.5f, knob = b0.x + (b1.x - b0.x) * t;
        list->AddRectFilled(ImVec2(b0.x, mid - 4), ImVec2(b1.x, mid + 4), IM_COL32(55, 65, 85, 255), 4.0f);
        list->AddRectFilled(ImVec2(b0.x, mid - 4), ImVec2(knob, mid + 4), IM_COL32(60, 140, 255, 255), 4.0f);
        list->AddCircleFilled(ImVec2(knob, mid), g_nanoemPressed == id ? 16.0f : 11.0f, IM_COL32(255, 255, 255, 255));
        addHit(id, 0.43f, y0, 0.95f, y1);
    };
    auto panel = [&](float x0, float y0, float x1, float y1) {
        px = size.x * x0; py = size.y * y0; pw = size.x * (x1 - x0); ph = size.y * (y1 - y0);
        list->AddRectFilled(ImVec2(px, py), ImVec2(px + pw, py + ph), IM_COL32(20, 24, 34, 245), 10.0f);
        list->AddRect(ImVec2(px, py), ImVec2(px + pw, py + ph), IM_COL32(255, 210, 70, 255), 10.0f, 0, 2.0f);
        addHit(HUD_PANEL, 0.0f, 0.0f, 1.0f, 1.0f);
    };

    if (g_nanoemEdit) {
        panel(0.22f, 0.02f, 0.78f, 0.27f);
        textCenter(ImVec2(px, py + ph * 0.04f), ImVec2(px + pw, py + ph * 0.26f),
            g_nanoemSelected >= 0 ? kLabels[g_nanoemSelected] : "Geser tombol untuk memindahkan",
            IM_COL32(255, 230, 130, 255));
        if (g_nanoemSelected >= 0) {
            slider(HUD_SLIDER_ONE, 0.32f, 0.60f, "Ukuran", (g_nanoemBtnScale[g_nanoemSelected] - 0.5f) / 1.5f);
            if (g_nanoemSelected != 8) {
                button(HUD_EDIT_VIS, 0.04f, 0.67f, 0.48f, 0.94f,
                    g_nanoemBtnVis[g_nanoemSelected] ? "Sembunyikan" : "Tampilkan", IM_COL32(60, 70, 90, 255));
            }
        }
        button(HUD_EDIT_DONE, 0.52f, 0.67f, 0.96f, 0.94f, "Selesai & Simpan", IM_COL32(45, 130, 75, 255));
    }
    else {
        const float gr = 26.0f * g_nanoemGearSize;
        g_nanoemGearRX = gr / size.x;
        g_nanoemGearRY = gr / size.y;
        /* tombol CFG tidak pernah hilang total, supaya menu tetap bisa dibuka */
        const float ga = g_nanoemGearOpen ? 1.0f : std::fmax(opacity, 0.15f);
        const ImVec2 gc(size.x * g_nanoemGearX, size.y * g_nanoemGearY);
        list->AddCircleFilled(gc, gr, g_nanoemGearOpen ? rgba(60, 140, 255, ga) : rgba(24, 28, 36, ga));
        list->AddCircle(gc, gr, rgba(255, 210, 70, ga), 0, 2.0f);
        textCenter(gc, gc, "CFG", rgba(255, 230, 130, ga));
        if (g_nanoemGearOpen) {
            panel(0.20f, 0.04f, 0.80f, 0.96f);
            const ImU32 on = IM_COL32(45, 110, 200, 255), off = IM_COL32(48, 52, 64, 255);
            button(HUD_TAB_GENERAL, 0.03f, 0.02f, 0.40f, 0.11f, "Umum", g_nanoemTab == 0 ? on : off);
            button(HUD_TAB_BUTTONS, 0.42f, 0.02f, 0.80f, 0.11f, "Tombol", g_nanoemTab == 1 ? on : off);
            button(HUD_CLOSE, 0.86f, 0.02f, 0.97f, 0.11f, "X", IM_COL32(160, 50, 50, 255));
            if (g_nanoemTab == 0) {
                button(HUD_MODE, 0.04f, 0.14f, 0.34f, 0.23f,
                    g_nanoemTouchMode == 1 ? "Mode: Kursor" : "Mode: Sentuh langsung", on);
                button(HUD_VIBRATE, 0.66f, 0.14f, 0.96f, 0.23f,
                    g_nanoemVibrate ? "Getar: ON" : "Getar: OFF", g_nanoemVibrate ? on : off);
                slider(HUD_SLIDER_SENS, 0.25f, 0.33f, "Sensitivitas", (g_nanoemSensitivity - 0.2f) / 2.8f);
                slider(HUD_SLIDER_SCROLL, 0.35f, 0.43f, "Scroll UP/DN", (g_nanoemScrollSpeed - 0.05f) / 4.95f);
                slider(HUD_SLIDER_OPACITY, 0.45f, 0.53f, "Opasitas", opacity);
                slider(HUD_SLIDER_SIZE, 0.55f, 0.63f, "Ukuran tombol", (g_nanoemSize - 0.5f) / 1.5f);
                slider(HUD_SLIDER_GEAR, 0.65f, 0.73f, "Ukuran CFG", (g_nanoemGearSize - 0.5f) / 1.5f);
            }
            else {
                for (int i = 0; i < 19; i++) {
                    const float x0 = 0.04f + (i % 7) * 0.133f, y0 = 0.17f + (i / 7) * 0.22f;
                    button(HUD_TOGGLE + i, x0, y0, x0 + 0.12f, y0 + 0.19f, kLabels[i],
                        (i == 8 || g_nanoemBtnVis[i]) ? IM_COL32(45, 130, 75, 255) : off);
                }
            }
            button(HUD_KEYBOARD, 0.74f, 0.86f, 0.96f, 0.97f, "Keyboard", on);
            button(HUD_EDIT, 0.04f, 0.86f, 0.27f, 0.97f, "Atur Posisi", IM_COL32(120, 80, 170, 255));
            button(HUD_SAVE, 0.28f, 0.86f, 0.50f, 0.97f, "Simpan", on);
            button(HUD_RESET, 0.51f, 0.86f, 0.73f, 0.97f, "Reset", IM_COL32(140, 85, 35, 255));
        }
    }
    if (g_nanoemTouchMode == 1 && !g_nanoemEdit) {
        const ImVec2 c(size.x * g_nanoemCursorX, size.y * g_nanoemCursorY);
        const ImVec2 a(c.x, c.y + 30.0f), b(c.x + 21.0f, c.y + 21.0f);
        list->AddTriangleFilled(c, a, b, IM_COL32(255, 255, 255, 255));
        list->AddTriangle(c, a, b, IM_COL32(0, 0, 0, 255), 2.0f);
    }
}
"""
ui = ui.replace("ImGui::NewFrame();", "ImGui::GetStyle().TouchExtraPadding = ImVec2(6.0f, 6.0f);\n        ImGui::NewFrame();", 1)
ui = ui.replace("ImGui::Render();", overlay + "\n        ImGui::Render();", 1)

globals_ = r"""
extern "C" {
  extern int g_nanoemFormOpen;
  extern int g_nanoemTouchMode, g_nanoemDragButton, g_nanoemGearOpen;
  extern float g_nanoemCursorX, g_nanoemCursorY, g_nanoemGearX, g_nanoemGearY, g_nanoemSensitivity, g_nanoemOpacity;
  extern float g_nanoemSize, g_nanoemGearSize, g_nanoemHoldDelay, g_nanoemScrollSpeed, g_nanoemGearRX, g_nanoemGearRY;
  extern float g_nanoemBtnX[19], g_nanoemBtnY[19], g_nanoemBtnScale[19], g_nanoemBtnRect[19][4], g_nanoemHit[48][4];
  extern int g_nanoemBtnVis[19], g_nanoemBtnDown[19], g_nanoemBtnFlash[19], g_nanoemHitId[48], g_nanoemHitCount;
  extern int g_nanoemModShift, g_nanoemModCtrl, g_nanoemHold, g_nanoemHudHidden, g_nanoemAction;
  extern int g_nanoemTapDrag, g_nanoemTab, g_nanoemEdit, g_nanoemSelected, g_nanoemPressed;
  void nanoem_save_layout_json(void);
  void nanoem_load_layout_json(void);
  void nanoem_reset_layout(void);
  void nanoem_log_line(const char *tag, const char *msg);
  extern int g_nanoemVibrate, g_nanoemBuzz, g_nanoemKbRequest, g_nanoemTextReady;
  extern char g_nanoemText[512];
}
/* id widget panel CFG: digambar di overlay, ditangani di input */
enum {
  HUD_PANEL = 1, HUD_CLOSE, HUD_TAB_GENERAL, HUD_TAB_BUTTONS, HUD_MODE, HUD_TAPDRAG,
  HUD_EDIT, HUD_SAVE, HUD_RESET, HUD_EDIT_DONE, HUD_EDIT_VIS,
  HUD_SLIDER_SENS = 20, HUD_SLIDER_OPACITY, HUD_SLIDER_SIZE, HUD_SLIDER_GEAR, HUD_SLIDER_DELAY, HUD_SLIDER_SCROLL, HUD_SLIDER_ONE,
  HUD_TOGGLE = 40, /* + nomor tombol */
  HUD_VIBRATE = 70, HUD_KEYBOARD = 71
};

#include <sys/stat.h>
#include <unistd.h>
#include <cmath>
#include <cstdarg>
#include <cstdlib>
#include <android/log.h>
extern "C" {
  int g_nanoemTouchMode = 1, g_nanoemDragButton = 0, g_nanoemGearOpen = 0, g_nanoemFormOpen = 0;
  float g_nanoemCursorX = 0.5f, g_nanoemCursorY = 0.5f, g_nanoemGearX = 0.93f, g_nanoemGearY = 0.16f;
  float g_nanoemSensitivity = 1.2f, g_nanoemOpacity = 0.85f;
  float g_nanoemSize = 1.0f, g_nanoemGearSize = 1.0f, g_nanoemHoldDelay = 0.5f, g_nanoemScrollSpeed = 1.0f, g_nanoemGearRX = 0, g_nanoemGearRY = 0;
  float g_nanoemBtnX[19], g_nanoemBtnY[19], g_nanoemBtnScale[19], g_nanoemBtnRect[19][4], g_nanoemHit[48][4];
  int g_nanoemBtnVis[19], g_nanoemBtnDown[19], g_nanoemBtnFlash[19], g_nanoemHitId[48], g_nanoemHitCount = 0;
  int g_nanoemModShift = 0, g_nanoemModCtrl = 0, g_nanoemHold = 0, g_nanoemHudHidden = 0, g_nanoemAction = -1;
  int g_nanoemVibrate = 1, g_nanoemBuzz = 0, g_nanoemKbRequest = 0, g_nanoemTextReady = 0;
  char g_nanoemText[512] = {0};
  int g_nanoemTapDrag = 1, g_nanoemTab = 0, g_nanoemEdit = 0, g_nanoemSelected = -1, g_nanoemPressed = 0;

  void nanoem_reset_layout(void) {
      static const float x[19] = {0.480f, 0.5405f, 0.601f, 0.722f, 0.7825f, 0.843f, 0.9035f, 0.6615f, 0.964f,
                                  0.480f, 0.5405f, 0.601f, 0.6615f, 0.722f, 0.7825f, 0.843f, 0.9035f, 0.964f, 0.964f};
      for (int i = 0; i < 19; i++) {
          g_nanoemBtnX[i] = x[i];
          g_nanoemBtnY[i] = i == 18 ? 0.70f : i < 9 ? 0.825f : 0.935f;
          g_nanoemBtnScale[i] = 1.0f;
          g_nanoemBtnVis[i] = (i == 5 || i == 6) ? 0 : 1;
      }
      g_nanoemTouchMode = 1; g_nanoemTapDrag = 1;
      g_nanoemSensitivity = 1.2f; g_nanoemOpacity = 0.85f;
      g_nanoemSize = 1.0f; g_nanoemGearSize = 1.0f; g_nanoemHoldDelay = 0.5f; g_nanoemScrollSpeed = 1.0f;
      g_nanoemGearX = 0.93f; g_nanoemGearY = 0.16f;
  }

  const char* nanoem_dir(void) {
      static char dir[256] = "/sdcard/NanoEM";
      static int ready = 0;
      if (!ready) {
          mkdir("/sdcard/NanoEM", 0775);
          if (access("/sdcard/NanoEM", W_OK) != 0) {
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

  static void nanoem_write_array(FILE *fp, const char *key, const float *v) {
      std::fprintf(fp, ",\n  \"%s\": [", key);
      for (int i = 0; i < 19; i++) std::fprintf(fp, "%s%.4f", i ? "," : "", v[i]);
      std::fprintf(fp, "]");
  }
  void nanoem_save_layout_json(void) {
      char path[512];
      std::snprintf(path, sizeof(path), "%s/input_layout.json", nanoem_dir());
      FILE *fp = std::fopen(path, "w");
      if (!fp) {
          nanoem_log_line("SAVE", "Gagal membuka input_layout.json");
          return;
      }
      std::fprintf(fp, "{\n  \"inputMode\": \"%s\",\n  \"opacity\": %.3f,\n  \"cursorSensitivity\": %.3f,\n"
          "  \"buttonSize\": %.3f,\n  \"gearSize\": %.3f,\n  \"holdDelay\": %.3f,\n  \"tapDrag\": %d,\n  \"scrollSpeed\": %.3f,\n"
          "  \"gearX\": %.4f,\n  \"gearY\": %.4f",
          g_nanoemTouchMode == 1 ? "cursor" : "touch", g_nanoemOpacity, g_nanoemSensitivity, g_nanoemSize,
          g_nanoemGearSize, g_nanoemHoldDelay, g_nanoemTapDrag, g_nanoemScrollSpeed, g_nanoemGearX, g_nanoemGearY);
      float vis[19];
      for (int i = 0; i < 19; i++) vis[i] = g_nanoemBtnVis[i] ? 1.0f : 0.0f;
      std::fprintf(fp, ",\n  \"vibrate\": %d", g_nanoemVibrate);
      nanoem_write_array(fp, "buttonX", g_nanoemBtnX);
      nanoem_write_array(fp, "buttonY", g_nanoemBtnY);
      nanoem_write_array(fp, "buttonScale", g_nanoemBtnScale);
      nanoem_write_array(fp, "buttonsVisible", vis);
      std::fprintf(fp, "\n}\n");
      std::fclose(fp);
      nanoem_log_line("SAVE", path);
  }

  /* baca sampai count angka setelah "key":, nilai di luar rentang diabaikan */
  static void nanoem_read(const char *json, const char *key, float *out, int count, float lo, float hi) {
      char name[48];
      std::snprintf(name, sizeof(name), "\"%s\":", key);
      const char *p = std::strstr(json, name);
      if (!p) return;
      p += std::strlen(name);
      while (*p == ' ' || *p == '[') p++;
      for (int i = 0; i < count; i++) {
          char *end = nullptr;
          const float v = std::strtof(p, &end);
          if (end == p) return;
          if (v >= lo && v <= hi) out[i] = v;
          p = end;
          while (*p == ' ') p++;
          if (*p != ',') return;
          p++;
      }
  }
  void nanoem_load_layout_json(void) {
      nanoem_reset_layout();
      char path[512];
      std::snprintf(path, sizeof(path), "%s/input_layout.json", nanoem_dir());
      FILE *fp = std::fopen(path, "r");
      if (!fp) {
          nanoem_log_line("LOAD", "Tidak ada input_layout.json");
          return;
      }
      static char buf[8192];
      const size_t n = std::fread(buf, 1, sizeof(buf) - 1, fp);
      std::fclose(fp);
      buf[n] = 0;
      if (std::strstr(buf, "\"inputMode\": \"touch\"")) g_nanoemTouchMode = 0;
      float tapDrag = 1.0f, vis[19];
      for (int i = 0; i < 19; i++) vis[i] = g_nanoemBtnVis[i] ? 1.0f : 0.0f;
      nanoem_read(buf, "opacity", &g_nanoemOpacity, 1, 0.0f, 1.0f);
      nanoem_read(buf, "cursorSensitivity", &g_nanoemSensitivity, 1, 0.2f, 3.0f);
      nanoem_read(buf, "buttonSize", &g_nanoemSize, 1, 0.5f, 2.0f);
      nanoem_read(buf, "gearSize", &g_nanoemGearSize, 1, 0.5f, 2.0f);
      nanoem_read(buf, "holdDelay", &g_nanoemHoldDelay, 1, 0.2f, 1.2f);
      nanoem_read(buf, "tapDrag", &tapDrag, 1, 0.0f, 1.0f);
      nanoem_read(buf, "scrollSpeed", &g_nanoemScrollSpeed, 1, 0.05f, 5.0f);
      nanoem_read(buf, "gearX", &g_nanoemGearX, 1, 0.0f, 1.0f);
      nanoem_read(buf, "gearY", &g_nanoemGearY, 1, 0.0f, 1.0f);
      nanoem_read(buf, "buttonX", g_nanoemBtnX, 19, 0.0f, 1.0f);
      nanoem_read(buf, "buttonY", g_nanoemBtnY, 19, 0.0f, 1.0f);
      nanoem_read(buf, "buttonScale", g_nanoemBtnScale, 19, 0.5f, 2.0f);
      nanoem_read(buf, "buttonsVisible", vis, 19, 0.0f, 1.0f);
      g_nanoemTapDrag = tapDrag > 0.5f;
      float vibrate = g_nanoemVibrate;
      nanoem_read(buf, "vibrate", &vibrate, 1, 0.0f, 1.0f);
      g_nanoemVibrate = vibrate > 0.5f;
      for (int i = 0; i < 19; i++) g_nanoemBtnVis[i] = vis[i] > 0.5f;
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
        if (pickedType == static_cast<int>(IFileManager::kDialogTypeOpenProject) && project) {
            /* Open Project wajib lewat BaseApplicationService::loadFromFile (pesan LOAD_FILE):
               di sana dibuat Project baru dan project lama dihapus. Memuat langsung ke project
               yang aktif membuat asset lama dan baru tercampur. */
            nanoem_log_line("OPEN_PROJECT", pickedPath.c_str());
            if (BaseApplicationClient *client = m_applicationPtr->menubarApplicationClient()) {
                client->sendLoadFileMessage(URI::createFromFilePath(pickedPath.c_str()),
                    static_cast<nanoem_u32_t>(pickedType));
            }
        }
        else if (pickedType >= 0 && project) {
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
includes = "#include \"emapp/BaseApplicationClient.h\"\n#include <algorithm>\n#include <cctype>\n#include <cstdio>\n#include <cstring>\n#include <string>\n#include <vector>\n#include <dirent.h>\n"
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


# 13. Dialog Simpan untuk Android: form judul + keyboard layar, hasil di subfolder /sdcard/NanoEM
with open("emapp/src/BaseApplicationService.cc", "r") as f:
    app = f.read()
head = "BaseApplicationService::EventPublisher::publishQuerySaveFileDialogEvent("
brace = app.index("\n{\n", app.index(head)) + 3
save_hook = r"""#if defined(__ANDROID__)
    {
        g_nanoemSaveExts[0] = 0;
        for (StringList::const_iterator it = allowedExtensions.begin(); it != allowedExtensions.end(); ++it) {
            const size_t used = strlen(g_nanoemSaveExts);
            snprintf(g_nanoemSaveExts + used, sizeof(g_nanoemSaveExts) - used, "%s,", it->c_str());
        }
        g_nanoemSaveType = static_cast<int>(value);
        return;
    }
#endif
"""
app = app[:brace] + save_hook + app[brace:]
i = app.index("\nnamespace ")
app = app[:i] + '\n#include <cstring>\nextern "C" { extern int g_nanoemSaveType; extern char g_nanoemSaveExts[128]; }\n' + app[i:]
with open("emapp/src/BaseApplicationService.cc", "w") as f:
    f.write(app)

with open(path, "r") as f:
    ui = f.read()
form = r"""
        /* form judul (ekspor/simpan) dan form New Project, dengan keyboard di layar */
        {
            static int kind = 0; /* 0 tutup, 1 project baru, 2 simpan/ekspor */
            static std::string field[3], projectName, author;
            static int active = 0, saveType = -1, extIndex = 0, fpsIndex = 1, sizeIndex = 0, shift = 1, symbols = 0;
            static bool fresh = false, overwriteAsked = false;
            static std::vector<std::string> exts;
            static const char *folder = "Project", *label = "Project";
            static const int kSize[][2] = { {1280, 720}, {1920, 1080}, {720, 1280}, {1080, 1920}, {640, 360} };

            const auto stamp = []() {
                char text[32];
                const time_t now = ::time(nullptr);
                struct tm local;
                ::localtime_r(&now, &local);
                std::snprintf(text, sizeof(text), "%04d%02d%02d_%02d%02d%02d", local.tm_year + 1900,
                    local.tm_mon + 1, local.tm_mday, local.tm_hour, local.tm_min, local.tm_sec);
                return std::string(text);
            };
            const auto clean = [](std::string name) {
                for (char &c : name) if (std::strchr("/\\:*?\"<>|", c)) c = '_';
                while (!name.empty() && (name.front() == ' ' || name.front() == '.')) name.erase(0, 1);
                while (!name.empty() && name.back() == ' ') name.pop_back();
                return name;
            };

            if (g_nanoemNewForm) {
                g_nanoemNewForm = 0;
                kind = 1; active = 0; shift = 1; symbols = 0; fresh = true;
                field[0] = "Project_" + stamp(); field[1].clear(); field[2] = author;
            }
            if (g_nanoemSaveType >= 0 && project) {
                saveType = g_nanoemSaveType;
                g_nanoemSaveType = -1;
                kind = 2; active = 0; shift = 1; symbols = 0; fresh = true; overwriteAsked = false;
                exts.clear();
                for (const char *p = g_nanoemSaveExts; *p; ) {
                    const char *q = std::strchr(p, ',');
                    if (!q) break;
                    if (q > p) exts.push_back(std::string(p, q - p));
                    p = q + 1;
                }
                const auto has = [&](const char *e) {
                    for (size_t i = 0; i < exts.size(); i++) if (exts[i] == e) return (int) i;
                    return -1;
                };
                const char *preferred = "";
                switch (static_cast<int>(saveType)) {
                case IFileManager::kDialogTypeSaveProjectFile:
                    folder = "Project"; label = "Project"; preferred = "nmm"; break;
                case IFileManager::kDialogTypeSaveModelFile:
                    folder = "Model"; label = "Model"; preferred = "pmx"; break;
                case IFileManager::kDialogTypeSaveCameraMotionFile:
                    folder = "Motion Kamera"; label = "Kamera"; preferred = "vmd"; break;
                case IFileManager::kDialogTypeSaveLightMotionFile:
                    folder = "Motion Cahaya"; label = "Cahaya"; preferred = "vmd"; break;
                case IFileManager::kDialogTypeSaveModelMotionFile:
                    if (has("vpd") >= 0) { folder = "Pose"; label = "Pose"; preferred = "vpd"; }
                    else { folder = "Motion Model"; label = "Motion"; preferred = "vmd"; }
                    break;
                default:
                    if (has("mp4") >= 0 || has("avi") >= 0) { folder = "Video"; label = "Video"; preferred = "mp4"; }
                    else { folder = "Gambar"; label = "Gambar"; preferred = "png"; }
                    break;
                }
                if (exts.empty()) exts.push_back(preferred);
                extIndex = has(preferred) >= 0 ? has(preferred) : 0;
                std::string current(project->fileURI().absolutePathConstString());
                if (!current.empty()) {
                    current = current.substr(current.find_last_of('/') + 1);
                    current = current.substr(0, current.find_last_of('.'));
                }
                else {
                    current = projectName;
                }
                if (saveType == IFileManager::kDialogTypeSaveProjectFile) {
                    field[0] = current.empty() ? "Project_" + stamp() : current;
                }
                else {
                    field[0] = (current.empty() ? std::string() : current + "_") + label + "_" + stamp();
                }
            }

            g_nanoemFormOpen = kind != 0;
            if (kind != 0) {
                const ImVec2 size = ImGui::GetIO().DisplaySize;
                const float row = size.y * 0.072f;
                ImGui::SetNextWindowPos(ImVec2(size.x * 0.08f, size.y * 0.02f), ImGuiCond_Always);
                ImGui::SetNextWindowSize(ImVec2(size.x * 0.84f, size.y * 0.96f), ImGuiCond_Always);
                ImGui::SetNextWindowFocus();
                bool accept = false, cancel = false;
                if (ImGui::Begin("##nanoemForm", nullptr,
                        ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoSavedSettings)) {
                    const float width = ImGui::GetContentRegionAvail().x, gap = ImGui::GetStyle().ItemSpacing.x;
                    if (ImGui::Button("Batal", ImVec2(width * 0.2f, row))) cancel = true;
                    ImGui::SameLine();
                    if (ImGui::Button(overwriteAsked ? "Timpa file lama" : (kind == 1 ? "Buat Project" : "Simpan"),
                            ImVec2(width * 0.3f, row))) accept = true;
                    ImGui::SameLine();
                    if (kind == 1) ImGui::TextUnformatted("Project Baru");
                    else ImGui::Text("NanoEM/%s%s", folder, overwriteAsked ? " - nama sudah ada" : "");

                    static const char *const kNames[] = { "Nama", "Deskripsi", "Pembuat" };
                    for (int i = 0; i < (kind == 1 ? 3 : 1); i++) {
                        const std::string text = std::string(kind == 1 ? kNames[i] : "Judul") + ": " + field[i] +
                            (active == i ? "_" : "") + "###field" + std::to_string(i);
                        if (ImGui::Selectable(text.c_str(), active == i, 0, ImVec2(width, row * 0.8f))) {
                            active = i; fresh = false; shift = field[i].empty() ? 1 : 0;
                        }
                    }
                    if (kind == 1) {
                        ImGui::TextUnformatted("FPS:");
                        for (int i = 0; i < 2; i++) {
                            ImGui::SameLine();
                            if (ImGui::RadioButton(i ? "60" : "30", fpsIndex == i)) fpsIndex = i;
                        }
                        ImGui::TextUnformatted("Video:");
                        for (int i = 0; i < 5; i++) {
                            char text[32];
                            std::snprintf(text, sizeof(text), "%dx%d", kSize[i][0], kSize[i][1]);
                            ImGui::SameLine();
                            if (ImGui::RadioButton(text, sizeIndex == i)) sizeIndex = i;
                        }
                    }
                    else {
                        ImGui::TextUnformatted("Format:");
                        for (int i = 0; i < (int) exts.size(); i++) {
                            ImGui::SameLine();
                            if (ImGui::RadioButton(exts[i].c_str(), extIndex == i)) { extIndex = i; overwriteAsked = false; }
                        }
                    }

                    if (__atomic_load_n(&g_nanoemTextReady, __ATOMIC_ACQUIRE)) {
                        std::string &value = field[active];
                        for (const char *s = g_nanoemText; *s; s++) {
                            if (*s == '\n') continue;
                            if (*s == '\b') { /* hapus satu karakter UTF-8 utuh */
                                while (!value.empty() && (value.back() & 0xC0) == 0x80) value.pop_back();
                                if (!value.empty()) value.pop_back();
                            }
                            else {
                                if (fresh) value.clear(); /* ketikan pertama mengganti nama bawaan */
                                if (value.size() < 200 || (*s & 0xC0) == 0x80) value.push_back(*s);
                            }
                            fresh = false;
                        }
                        overwriteAsked = false;
                        __atomic_store_n(&g_nanoemTextReady, 0, __ATOMIC_RELEASE);
                    }
                }
                ImGui::End();

                if (cancel) {
                    if (kind == 2 && saveType == IFileManager::kDialogTypeUserCallback && project) {
                        project->fileManager()->resetTransientQueryFileDialogCallback();
                    }
                    g_nanoemNewAfterSave = 0;
                    kind = 0;
                }
                else if (accept) {
                    ::mkdir("/sdcard/NanoEM", 0775);
                    std::string name = clean(field[0]);
                    if (name.empty()) name = std::string(kind == 1 ? "Project" : label) + "_" + stamp();
                    if (kind == 1) {
                        projectName = name;
                        author = field[2];
                        ::mkdir("/sdcard/NanoEM/Project", 0775);
                        const std::string info = "/sdcard/NanoEM/Project/" + name + ".txt";
                        if (FILE *fp = std::fopen(info.c_str(), "w")) {
                            std::fprintf(fp, "Nama: %s\nDeskripsi: %s\nPembuat: %s\nFPS: %d\nVideo: %dx%d\nDibuat: %s\n",
                                name.c_str(), field[1].c_str(), field[2].c_str(), fpsIndex ? 60 : 30,
                                kSize[sizeIndex][0], kSize[sizeIndex][1], stamp().c_str());
                            std::fclose(fp);
                        }
                        g_nanoemNewFps = fpsIndex ? 60 : 30;
                        g_nanoemNewW = kSize[sizeIndex][0];
                        g_nanoemNewH = kSize[sizeIndex][1];
                        g_nanoemNewApply = 1;
                        kind = 0;
                        s_formNew = true;
                    }
                    else if (project) {
                        const std::string directory = std::string("/sdcard/NanoEM/") + folder;
                        ::mkdir(directory.c_str(), 0775);
                        const std::string target = directory + "/" + name + "." + exts[extIndex];
                        const char *savePath = target.c_str();
                        if (::access(savePath, F_OK) == 0 && !overwriteAsked) {
                            overwriteAsked = true;
                        }
                        else {
                            s_formSavePath = savePath;
                            s_formSaveType = saveType;
                            if (saveType == IFileManager::kDialogTypeSaveProjectFile) projectName = name;
                            kind = 0;
                        }
                    }
                }
            }
        }
"""
saver = r"""
        if (s_formSaveType >= 0 && project) {
            const int saveType = s_formSaveType;
            s_formSaveType = -1;
            const char *savePath = s_formSavePath.c_str();
            Error error;
            const URI saveURI(URI::createFromFilePath(savePath));
            const bool saved = project->fileManager()->saveAsFile(
                saveURI, static_cast<IFileManager::DialogType>(saveType), project, error);
            nanoem_log_line(saved ? "SAVE_OK" : "SAVE_ERR", savePath);
            error.notify(project->eventPublisher());
            if (saveType == IFileManager::kDialogTypeSaveProjectFile && g_nanoemNewAfterSave) {
                g_nanoemNewAfterSave = 0;
                if (saved) g_nanoemNewForm = 1; /* lanjut ke form project baru */
            }
        }"""
newproject = r"""
        if (s_formNew) { /* paling akhir: project lama boleh diganti setelah ini */
            s_formNew = false;
            nanoem_send_new_project();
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
ui = ui.replace(anchor, anchor + saver + actions + newproject, 1)
# form harus digambar DI DALAM frame ImGui (antara NewFrame dan Render)
i = ui.index("ImGui::Render();", ui.index("pickedType = -1;"))
ui = ui[:i] + "{\n" + form + "}\n        " + ui[i:]
i = ui.index("\nnamespace ")
ui = ui[:i] + '\n#include <ctime>\n#include <string>\n#include <vector>\nextern "C" { int g_nanoemSaveType = -1; char g_nanoemSaveExts[128];\n  extern int g_nanoemNewForm, g_nanoemNewAfterSave, g_nanoemNewApply, g_nanoemNewFps, g_nanoemNewW, g_nanoemNewH;\n  void nanoem_send_new_project(void);\n  extern int g_nanoemKbRequest, g_nanoemTextReady; extern char g_nanoemText[512]; }\nstatic std::string s_formSavePath; static int s_formSaveType = -1; static bool s_formNew = false;\n' + ui[i:]
with open(path, "w") as f:
    f.write(ui)
print("OK: dialog Simpan Android terpasang")


# 13b. New Project: tampilkan form dulu, project baru dibuat setelah tombol "Buat Project"
menu = "emapp/src/internal/ImGuiApplicationMenuBuilder.cc"
with open(menu, "r") as f:
    mb = f.read()
import re
mb, found = re.subn(r"\n( +)(self->m_client|client)->sendNewProjectMessage\(\);\n",
    lambda m: "\n#if defined(__ANDROID__)\n%snanoem_request_new_project(%s);\n#else\n%s%s->sendNewProjectMessage();\n#endif\n"
        % (m.group(1), m.group(2), m.group(1), m.group(2)), mb)
# handleCompleteSavingFile ikut diganti: total 3 pemanggil
assert found == 3, "Jumlah sendNewProjectMessage tidak sesuai: %d" % found
listener = "        self->m_client->addCompleteSavingFileEventListener(handleCompleteSavingFile, self, true);\n"
assert listener in mb, "Target listener simpan tidak ditemukan!"
mb = mb.replace(listener, "#if defined(__ANDROID__)\n        nanoem_new_after_save(self->m_client);\n#else\n" + listener + "#endif\n", 1)
assert "namespace internal {\n" in mb
mb = mb.replace("namespace internal {\n", r"""namespace internal {

#if defined(__ANDROID__)
static BaseApplicationClient *g_nanoemClient = nullptr;
extern "C" {
int g_nanoemNewForm = 0, g_nanoemNewAfterSave = 0, g_nanoemNewApply = 0;
int g_nanoemNewFps = 60, g_nanoemNewW = 1280, g_nanoemNewH = 720;
void nanoem_send_new_project(void) { if (g_nanoemClient) g_nanoemClient->sendNewProjectMessage(); }
}
static void nanoem_request_new_project(BaseApplicationClient *client) { g_nanoemClient = client; g_nanoemNewForm = 1; }
static void nanoem_new_after_save(BaseApplicationClient *client) { g_nanoemClient = client; g_nanoemNewAfterSave = 1; }
#endif
""", 1)
with open(menu, "w") as f:
    f.write(mb)

with open("emapp/src/BaseApplicationService.cc", "r") as f:
    app = f.read()
old = "    if (Project *project = m_stateController->currentProject()) {\n        int language = project->castLanguage();\n"
assert old in app, "Target handleNewProject tidak ditemukan!"
app = app.replace(old, old + r"""#if defined(__ANDROID__)
        if (g_nanoemNewApply) {
            g_nanoemNewApply = 0;
            project->setPreferredMotionFPS(static_cast<nanoem_u32_t>(g_nanoemNewFps), false);
            project->setViewportImageSize(Vector2UI16(g_nanoemNewW, g_nanoemNewH));
        }
#endif
""", 1)
i = app.index("\nnamespace ")
app = app[:i] + '\nextern "C" { extern int g_nanoemNewApply, g_nanoemNewFps, g_nanoemNewW, g_nanoemNewH; }\n' + app[i:]
with open("emapp/src/BaseApplicationService.cc", "w") as f:
    f.write(app)
print("OK: form New Project terpasang")


# 14. Ekspor video MP4 di Android
# 14a. sokol GLES3: tanda tangan sgx_read_pass/sgx_read_image harus sama dengan pemanggilnya
#      (pass, buffer, data, size). Versi lama tanpa "buffer" membuat glReadPixels menulis ke alamat salah -> crash.
def _replace_once(path, old, new):
    with open(path, "r") as f:
        src = f.read()
    assert old in src, "Target patch tidak ditemukan di " + path + ": " + old[:60]
    with open(path, "w") as f:
        f.write(src.replace(old, new, 1))

gles = "emapp/bundle/sokol/sokol_gles3.c"
_replace_once(gles, "sgx_read_pass(sg_pass pass, void *data, size_t size)\n{\n",
    "sgx_read_pass(sg_pass pass, sg_buffer buffer, void *data, size_t size)\n{\n    SOKOL_UNUSED(buffer);\n")
_replace_once(gles, "sgx_read_image(sg_image image, void *data, size_t size)\n{\n",
    "sgx_read_image(sg_image image, sg_buffer buffer, void *data, size_t size)\n{\n    SOKOL_UNUSED(buffer);\n")

# 14b. Dialog ekspor: default 720p tanpa MSAA, dan encoder MP4 langsung terpilih
cap = "emapp/src/internal/CapturingPassState.cc"
_replace_once(cap, """    , m_resolutionSizeComboIndex(-1)
{
}""", """    , m_resolutionSizeComboIndex(-1)
{
#if defined(__ANDROID__)
    m_sampleType = ApplicationMenuBuilder::kMenuItemTypeProjectDisableMSAA;
    m_resolutionSizeComboIndex = 2; /* 720p */
#endif
}""")
_replace_once(cap, """        ImGui::TextUnformatted("Plugins");
""", """        ImGui::TextUnformatted("Plugins");
#if defined(__ANDROID__)
        for (IFileManager::EncoderPluginList::const_iterator it = plugins.begin(), end = plugins.end();
             !m_plugin && it != end; ++it) {
            if (strstr((*it)->name().c_str(), "plugin_mp4")) {
                m_plugin = *it;
                m_reloadLayout = true;
            }
        }
#endif
""")

# 14c. Plugin encoder MP4 (MediaCodec + MediaMuxer)
os.makedirs("emapp/plugins/mp4", exist_ok=True)
with open("emapp/plugins/mp4/mp4.cc", "w") as f:
    f.write(r"""// Encoder MP4 (H.264 + AAC) untuk Android, memakai MediaCodec/MediaMuxer bawaan sistem.
#include "emapp/sdk/Encoder.h"

#include <media/NdkMediaCodec.h>
#include <media/NdkMediaFormat.h>
#include <media/NdkMediaMuxer.h>

#include <android/log.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include <string>
#include <vector>

#define MP4_LOG(...) __android_log_print(ANDROID_LOG_WARN, "NanoEM", __VA_ARGS__)

namespace {

const int32_t kColorNV12 = 21; // COLOR_FormatYUV420SemiPlanar
const uint32_t kFlagCodecConfig = 2;
const uint32_t kFlagEndOfStream = 4;

struct Sample {
    bool video;
    AMediaCodecBufferInfo info;
    std::vector<uint8_t> data;
};

struct Encoder {
    // opsi dari aplikasi
    uint32_t fps = 60, width = 0, height = 0, yflip = 0, rate = 0, channels = 0, bits = 0;
    // keadaan ekspor
    AMediaCodec *video = nullptr, *audio = nullptr;
    AMediaMuxer *muxer = nullptr;
    int fd = -1;
    ssize_t videoTrack = -1, audioTrack = -1;
    bool started = false, videoDone = false, audioDone = false, failed = false;
    int encodeWidth = 0, encodeHeight = 0, stride = 0, slice = 0;
    int64_t lastVideoTime = -1, audioFrames = 0;
    uint32_t videoSamples = 0;
    std::vector<uint8_t> pcm;
    std::vector<Sample> pending;
    std::string path, reason;

    bool fail(const char *message)
    {
        if (!failed) {
            failed = true;
            reason = message;
            MP4_LOG("[MP4] %s", message);
        }
        return false;
    }

    void deleteCodec(AMediaCodec *&codec)
    {
        if (codec) {
            AMediaCodec_stop(codec);
            AMediaCodec_delete(codec);
            codec = nullptr;
        }
    }

    void release()
    {
        deleteCodec(video);
        deleteCodec(audio);
        if (muxer) {
            AMediaMuxer_delete(muxer);
            muxer = nullptr;
        }
        if (fd >= 0) {
            ::close(fd);
            fd = -1;
        }
        pcm.clear();
        pending.clear();
    }

    static AMediaCodec *createCodec(const char *mime, AMediaFormat *format)
    {
        AMediaCodec *codec = AMediaCodec_createEncoderByType(mime);
        if (codec &&
            (AMediaCodec_configure(codec, format, nullptr, nullptr, AMEDIACODEC_CONFIGURE_FLAG_ENCODE) != AMEDIA_OK ||
                AMediaCodec_start(codec) != AMEDIA_OK)) {
            AMediaCodec_delete(codec);
            codec = nullptr;
        }
        AMediaFormat_delete(format);
        return codec;
    }

    bool open(const char *filePath)
    {
        release();
        failed = started = videoDone = audioDone = false;
        videoTrack = audioTrack = -1;
        lastVideoTime = -1;
        audioFrames = 0;
        videoSamples = 0;
        reason.clear();
        path = filePath;
        // kelipatan 16 supaya cocok dengan encoder hardware; sisanya dipotong dari tepi
        encodeWidth = static_cast<int>(width & ~15u);
        encodeHeight = static_cast<int>(height & ~15u);
        if (encodeWidth < 16 || encodeHeight < 16 || fps == 0) {
            return fail("Ukuran video tidak valid");
        }
        int64_t bitrate = int64_t(encodeWidth) * encodeHeight * fps * 12 / 100;
        bitrate = bitrate < 2000000 ? 2000000 : (bitrate > 30000000 ? 30000000 : bitrate);
        AMediaFormat *format = AMediaFormat_new();
        AMediaFormat_setString(format, "mime", "video/avc");
        AMediaFormat_setInt32(format, "width", encodeWidth);
        AMediaFormat_setInt32(format, "height", encodeHeight);
        AMediaFormat_setInt32(format, "color-format", kColorNV12);
        AMediaFormat_setInt32(format, "bitrate", static_cast<int32_t>(bitrate));
        AMediaFormat_setInt32(format, "frame-rate", static_cast<int32_t>(fps));
        AMediaFormat_setInt32(format, "i-frame-interval", 1);
        AMediaFormat_setInt32(format, "color-standard", 4); // BT.601
        AMediaFormat_setInt32(format, "color-range", 2);    // limited
        video = createCodec("video/avc", format);
        if (!video) {
            return fail("Encoder H.264 menolak ukuran ini, pilih 720p");
        }
        stride = encodeWidth;
        slice = encodeHeight;
        // getInputFormat baru ada di Android 9 (API 28)
        typedef AMediaFormat *(*GetInputFormat)(AMediaCodec *);
        if (GetInputFormat getInputFormat =
                reinterpret_cast<GetInputFormat>(dlsym(RTLD_DEFAULT, "AMediaCodec_getInputFormat"))) {
            if (AMediaFormat *input = getInputFormat(video)) {
                int32_t value = 0;
                if (AMediaFormat_getInt32(input, "stride", &value) && value >= encodeWidth) {
                    stride = value;
                }
                if (AMediaFormat_getInt32(input, "slice-height", &value) && value >= encodeHeight) {
                    slice = value;
                }
                AMediaFormat_delete(input);
            }
        }
        if (rate > 0 && (channels == 1 || channels == 2) && (bits == 8 || bits == 16 || bits == 24)) {
            AMediaFormat *audioFormat = AMediaFormat_new();
            AMediaFormat_setString(audioFormat, "mime", "audio/mp4a-latm");
            AMediaFormat_setInt32(audioFormat, "sample-rate", static_cast<int32_t>(rate));
            AMediaFormat_setInt32(audioFormat, "channel-count", static_cast<int32_t>(channels));
            AMediaFormat_setInt32(audioFormat, "bitrate", channels == 2 ? 192000 : 96000);
            AMediaFormat_setInt32(audioFormat, "aac-profile", 2); // AAC LC
            AMediaFormat_setInt32(audioFormat, "max-input-size", 16384);
            audio = createCodec("audio/mp4a-latm", audioFormat);
            if (!audio) {
                MP4_LOG("[MP4] format audio tidak didukung, video dibuat tanpa suara");
            }
        }
        fd = ::open(filePath, O_CREAT | O_TRUNC | O_RDWR, 0664);
        if (fd < 0) {
            return fail("File tidak bisa dibuat, cek izin penyimpanan");
        }
        muxer = AMediaMuxer_new(fd, AMEDIAMUXER_OUTPUT_FORMAT_MPEG_4);
        if (!muxer) {
            return fail("MediaMuxer gagal dibuat");
        }
        MP4_LOG("[MP4] mulai %dx%d %u fps (stride %d, slice %d) audio=%d", encodeWidth, encodeHeight, fps, stride,
            slice, audio ? 1 : 0);
        return true;
    }

    void write(bool isVideo, const uint8_t *data, const AMediaCodecBufferInfo &info)
    {
        if (AMediaMuxer_writeSampleData(muxer, isVideo ? videoTrack : audioTrack, data, &info) != AMEDIA_OK) {
            fail("Gagal menulis MP4 (penyimpanan penuh?)");
        }
        else if (isVideo) {
            videoSamples++;
        }
    }

    // muxer baru boleh dimulai setelah semua track diketahui
    void startMuxer()
    {
        if (started || videoTrack < 0 || (audio && audioTrack < 0)) {
            return;
        }
        if (AMediaMuxer_start(muxer) != AMEDIA_OK) {
            fail("MediaMuxer gagal dimulai");
            return;
        }
        started = true;
        for (size_t i = 0; i < pending.size(); i++) {
            const Sample &s = pending[i];
            if (s.video || audioTrack >= 0) {
                write(s.video, s.data.data(), s.info);
            }
        }
        pending.clear();
    }

    void dropAudio()
    {
        MP4_LOG("[MP4] tidak ada data audio, video dibuat tanpa suara");
        deleteCodec(audio);
        startMuxer();
    }

    void drain(bool isVideo, int64_t timeoutUs)
    {
        AMediaCodec *codec = isVideo ? video : audio;
        bool &done = isVideo ? videoDone : audioDone;
        while (codec && !done) {
            AMediaCodecBufferInfo info;
            const ssize_t index = AMediaCodec_dequeueOutputBuffer(codec, &info, timeoutUs);
            if (index == AMEDIACODEC_INFO_OUTPUT_FORMAT_CHANGED) {
                if (!started) {
                    AMediaFormat *format = AMediaCodec_getOutputFormat(codec);
                    ssize_t &track = isVideo ? videoTrack : audioTrack;
                    track = AMediaMuxer_addTrack(muxer, format);
                    AMediaFormat_delete(format);
                    if (track < 0) {
                        fail("Track MP4 gagal ditambahkan");
                        break;
                    }
                    startMuxer();
                }
            }
            else if (index == AMEDIACODEC_INFO_OUTPUT_BUFFERS_CHANGED) {
                continue;
            }
            else if (index >= 0) {
                size_t capacity = 0;
                const uint8_t *buffer = AMediaCodec_getOutputBuffer(codec, index, &capacity);
                if (buffer && info.size > 0 && !(info.flags & kFlagCodecConfig)) {
                    if (started) {
                        write(isVideo, buffer + info.offset, info);
                    }
                    else {
                        Sample sample;
                        sample.video = isVideo;
                        sample.info = info;
                        sample.info.offset = 0;
                        sample.data.assign(buffer + info.offset, buffer + info.offset + info.size);
                        pending.push_back(sample);
                    }
                }
                done = (info.flags & kFlagEndOfStream) != 0;
                AMediaCodec_releaseOutputBuffer(codec, index, false);
            }
            else {
                break; // belum ada keluaran
            }
        }
    }

    // tunggu buffer masukan sambil terus mengosongkan keluaran
    ssize_t acquireInput(AMediaCodec *codec)
    {
        for (int i = 0; i < 500 && !failed; i++) {
            const ssize_t index = AMediaCodec_dequeueInputBuffer(codec, 10000);
            if (index >= 0) {
                return index;
            }
            drain(true, 0);
            drain(false, 0);
        }
        fail("Encoder tidak merespons");
        return -1;
    }

    static uint8_t clamp(int v)
    {
        return static_cast<uint8_t>(v < 0 ? 0 : (v > 255 ? 255 : v));
    }

    // sumber RGBA dari GLES (baris bawah lebih dulu), tujuan NV12
    void convert(const uint8_t *source, uint8_t *dest) const
    {
        const size_t sourceStride = size_t(width) * 4;
        const int cropX = (static_cast<int>(width) - encodeWidth) / 2;
        const int cropY = (static_cast<int>(height) - encodeHeight) / 2;
        uint8_t *uvPlane = dest + size_t(stride) * slice;
        for (int y = 0; y < encodeHeight; y += 2) {
            const int y0 = y + cropY, y1 = y0 + 1;
            const uint8_t *rows[2] = { source + sourceStride * (yflip ? y0 : height - 1 - y0) + cropX * 4,
                source + sourceStride * (yflip ? y1 : height - 1 - y1) + cropX * 4 };
            uint8_t *uv = uvPlane + size_t(stride) * (y / 2);
            for (int x = 0; x < encodeWidth; x += 2) {
                int sr = 0, sg = 0, sb = 0;
                for (int j = 0; j < 2; j++) {
                    for (int i = 0; i < 2; i++) {
                        const uint8_t *p = rows[j] + (x + i) * 4;
                        const int r = p[0], g = p[1], b = p[2];
                        dest[size_t(stride) * (y + j) + x + i] = clamp(((66 * r + 129 * g + 25 * b + 128) >> 8) + 16);
                        sr += r;
                        sg += g;
                        sb += b;
                    }
                }
                sr /= 4;
                sg /= 4;
                sb /= 4;
                uv[x] = clamp(((-38 * sr - 74 * sg + 112 * sb + 128) >> 8) + 128);
                uv[x + 1] = clamp(((112 * sr - 94 * sg - 18 * sb + 128) >> 8) + 128);
            }
        }
    }

    bool encodeVideo(uint32_t frameIndex, const uint8_t *data, size_t size)
    {
        if (failed || !video || !muxer) {
            return fail("Encoder belum dibuka");
        }
        if (size < size_t(width) * height * 4) {
            return fail("Data frame tidak lengkap");
        }
        const ssize_t index = acquireInput(video);
        if (index < 0) {
            return false;
        }
        size_t capacity = 0;
        uint8_t *buffer = AMediaCodec_getInputBuffer(video, index, &capacity);
        const size_t length = size_t(stride) * slice + size_t(stride) * (encodeHeight / 2);
        if (!buffer || capacity < length) {
            return fail("Buffer encoder terlalu kecil, pilih 720p");
        }
        convert(data, buffer);
        lastVideoTime = int64_t(frameIndex) * 1000000 / fps;
        if (AMediaCodec_queueInputBuffer(video, index, 0, length, lastVideoTime, 0) != AMEDIA_OK) {
            return fail("Gagal mengirim frame ke encoder");
        }
        drain(true, 0);
        drain(false, 0);
        // pengaman bila audio dimuat tetapi sampelnya kosong
        if (audio && audioTrack < 0 && audioFrames == 0 && pcm.empty() && pending.size() > 90) {
            dropAudio();
        }
        return !failed;
    }

    void feedAudio()
    {
        const size_t block = channels * 2;
        size_t offset = 0;
        while (!failed && audio && pcm.size() - offset >= block) {
            const ssize_t index = acquireInput(audio);
            if (index < 0) {
                break;
            }
            size_t capacity = 0;
            uint8_t *buffer = AMediaCodec_getInputBuffer(audio, index, &capacity);
            size_t length = pcm.size() - offset;
            length = length > capacity ? capacity : length;
            length = length > 16384 ? 16384 : length;
            length -= length % block;
            if (!buffer || length == 0) {
                fail("Buffer audio tidak valid");
                break;
            }
            memcpy(buffer, pcm.data() + offset, length);
            AMediaCodec_queueInputBuffer(audio, index, 0, length, audioFrames * 1000000 / rate, 0);
            audioFrames += length / block;
            offset += length;
            drain(false, 0);
        }
        pcm.erase(pcm.begin(), pcm.begin() + offset);
    }

    bool encodeAudio(const uint8_t *data, size_t size)
    {
        if (!failed && audio) {
            if (bits == 16) {
                pcm.insert(pcm.end(), data, data + size);
            }
            else if (bits == 24) {
                for (size_t i = 0; i + 2 < size; i += 3) {
                    pcm.push_back(data[i + 1]);
                    pcm.push_back(data[i + 2]);
                }
            }
            else {
                for (size_t i = 0; i < size; i++) {
                    pcm.push_back(0);
                    pcm.push_back(static_cast<uint8_t>(data[i] - 128));
                }
            }
            feedAudio();
        }
        return !failed;
    }

    void signalEnd(AMediaCodec *codec, int64_t time)
    {
        const ssize_t index = codec ? acquireInput(codec) : -1;
        if (index >= 0) {
            AMediaCodec_queueInputBuffer(codec, index, 0, 0, time, kFlagEndOfStream);
        }
    }

    bool close()
    {
        if (!muxer) {
            release();
            return !failed;
        }
        if (audio && audioFrames == 0 && pcm.empty()) {
            dropAudio();
        }
        if (audio) {
            feedAudio();
            signalEnd(audio, rate ? audioFrames * 1000000 / rate : 0);
        }
        signalEnd(video, lastVideoTime + 1000000 / fps);
        for (int i = 0; i < 500 && !failed && (!videoDone || (audio && !audioDone)); i++) {
            drain(true, 5000);
            drain(false, 5000);
        }
        if (!started && audio && audioTrack < 0) {
            dropAudio();
        }
        if (started && AMediaMuxer_stop(muxer) != AMEDIA_OK) {
            fail("MP4 gagal difinalisasi");
        }
        if (videoSamples == 0) {
            fail("Tidak ada frame yang berhasil direkam");
            ::unlink(path.c_str());
        }
        MP4_LOG("[MP4] selesai, %u frame: %s", videoSamples, path.c_str());
        release();
        rate = channels = bits = 0;
        return !failed;
    }
};

Encoder *cast(nanoem_application_plugin_encoder_t *p)
{
    return reinterpret_cast<Encoder *>(p);
}

void report(nanoem_i32_t *status, bool succeeded)
{
    if (status) {
        *status = succeeded ? NANOEM_APPLICATION_PLUGIN_STATUS_SUCCESS
                            : NANOEM_APPLICATION_PLUGIN_STATUS_ERROR_REFER_REASON;
    }
}

} // namespace

#define MP4_API extern "C" __attribute__((visibility("default")))

MP4_API nanoem_u32_t nanoemApplicationPluginEncoderGetABIVersion(void)
{
    return NANOEM_APPLICATION_PLUGIN_ENCODER_ABI_VERSION;
}

MP4_API void nanoemApplicationPluginEncoderInitialize(void)
{
}

MP4_API nanoem_application_plugin_encoder_t *nanoemApplicationPluginEncoderCreate()
{
    return reinterpret_cast<nanoem_application_plugin_encoder_t *>(new Encoder());
}

MP4_API int nanoemApplicationPluginEncoderOpen(
    nanoem_application_plugin_encoder_t *encoder, const char *filePath, nanoem_i32_t *status)
{
    const bool succeeded = encoder && filePath && cast(encoder)->open(filePath);
    if (!succeeded && encoder) {
        cast(encoder)->release();
    }
    report(status, succeeded);
    return succeeded;
}

MP4_API void nanoemApplicationPluginEncoderSetOption(nanoem_application_plugin_encoder_t *encoder, nanoem_u32_t key,
    const void *value, nanoem_u32_t size, nanoem_i32_t *status)
{
    if (encoder && value && size == sizeof(nanoem_u32_t)) {
        Encoder *self = cast(encoder);
        const nanoem_u32_t v = *static_cast<const nanoem_u32_t *>(value);
        switch (key) {
        case NANOEM_APPLICATION_PLUGIN_ENCODER_OPTION_FPS:
            self->fps = v;
            break;
        case NANOEM_APPLICATION_PLUGIN_ENCODER_OPTION_AUDIO_NUM_FREQUENCY:
            self->rate = v;
            break;
        case NANOEM_APPLICATION_PLUGIN_ENCODER_OPTION_AUDIO_NUM_CHANNELS:
            self->channels = v;
            break;
        case NANOEM_APPLICATION_PLUGIN_ENCODER_OPTION_AUDIO_NUM_BITS:
            self->bits = v;
            break;
        case NANOEM_APPLICATION_PLUGIN_ENCODER_OPTION_VIDEO_WIDTH:
            self->width = v;
            break;
        case NANOEM_APPLICATION_PLUGIN_ENCODER_OPTION_VIDEO_HEIGHT:
            self->height = v;
            break;
        case NANOEM_APPLICATION_PLUGIN_ENCODER_OPTION_VIDEO_YFLIP:
            self->yflip = v;
            break;
        default:
            break;
        }
    }
    report(status, true);
}

MP4_API void nanoemApplicationPluginEncoderEncodeAudioFrame(nanoem_application_plugin_encoder_t *encoder,
    nanoem_frame_index_t, const nanoem_u8_t *data, nanoem_u32_t size, nanoem_i32_t *status)
{
    report(status, encoder && data && cast(encoder)->encodeAudio(data, size));
}

MP4_API void nanoemApplicationPluginEncoderEncodeVideoFrame(nanoem_application_plugin_encoder_t *encoder,
    nanoem_frame_index_t frameIndex, const nanoem_u8_t *data, nanoem_u32_t size, nanoem_i32_t *status)
{
    report(status, encoder && data && cast(encoder)->encodeVideo(frameIndex, data, size));
}

MP4_API void nanoemApplicationPluginEncoderInterrupt(nanoem_application_plugin_encoder_t *encoder, nanoem_i32_t *status)
{
    if (encoder) {
        cast(encoder)->close();
    }
    report(status, true);
}

MP4_API const char *const *nanoemApplicationPluginEncoderGetAllAvailableVideoFormatExtensions(
    const nanoem_application_plugin_encoder_t *, nanoem_u32_t *length)
{
    static const char *const kExtensions[] = { "mp4" };
    *length = 1;
    return kExtensions;
}

MP4_API const char *nanoemApplicationPluginEncoderGetFailureReason(const nanoem_application_plugin_encoder_t *encoder)
{
    return encoder ? reinterpret_cast<const Encoder *>(encoder)->reason.c_str() : "";
}

MP4_API const char *nanoemApplicationPluginEncoderGetRecoverySuggestion(const nanoem_application_plugin_encoder_t *)
{
    return "Coba resolusi 720p dan lihat /sdcard/NanoEM/nanoem_debug.log";
}

MP4_API int nanoemApplicationPluginEncoderClose(nanoem_application_plugin_encoder_t *encoder, nanoem_i32_t *status)
{
    const bool succeeded = encoder && cast(encoder)->close();
    report(status, succeeded);
    return succeeded;
}

MP4_API void nanoemApplicationPluginEncoderDestroy(nanoem_application_plugin_encoder_t *encoder)
{
    if (encoder) {
        cast(encoder)->release();
        delete cast(encoder);
    }
}

MP4_API void nanoemApplicationPluginEncoderTerminate(void)
{
}
""")
with open("emapp/plugins/mp4/CMakeLists.txt", "w") as f:
    f.write("""add_library(plugin_mp4 SHARED mp4.cc)
target_include_directories(plugin_mp4 PRIVATE ${PROJECT_SOURCE_DIR} ${PROJECT_SOURCE_DIR}/emapp/include)
target_link_libraries(plugin_mp4 mediandk log dl)
set_target_properties(plugin_mp4 PROPERTIES OUTPUT_NAME plugin_mp4 PREFIX "" DEFINE_SYMBOL "")
""")
with open("emapp/plugins/CMakeLists.txt", "a") as f:
    f.write("\nif(ANDROID)\n  add_subdirectory(mp4)\nendif()\n")
print("OK: ekspor video MP4 Android terpasang")
# nama file hasil ekspor dicatat sebagai permintaan, bukan SAVE_ERR (saveAsFile selalu false untuk callback ekspor)
_replace_once(path, 'nanoem_log_line(saved ? "SAVE_OK" : "SAVE_ERR", savePath);',
    'nanoem_log_line(saveType == IFileManager::kDialogTypeUserCallback ? "EXPORT" : (saved ? "SAVE_OK" : "SAVE_ERR"), savePath);')


# 15. Ekspor video: perbaiki gambar gepeng/melebar dan physics terlalu cepat/patah-patah
# 15a. Saat capture, ukuran layout tidak boleh berubah, jadi gambar tetap dirender seukuran video.
#      Opsi "viewport aspect ratio" lalu menarik gambar itu mengikuti rasio layar HP -> distorsi.
_replace_once(cap, "        if (m_viewportAspectRatioEnabled) {\n            const Vector4 layout(",
    "#if defined(__ANDROID__)\n        m_viewportAspectRatioEnabled = false;\n#endif\n"
    "        if (m_viewportAspectRatioEnabled) {\n            const Vector4 layout(")

# 15b. Video 60 fps = setengah frame motion (30 fps) per gambar. Kode asli melompatkan physics
#      1/15 detik tiap dua gambar (2x terlalu cepat). Saat capture, maju 1/60 detik tiap gambar.
_replace_once("emapp/src/Project.cc",
    "            const nanoem_f32_t delta =\n"
    "                frameIndex > seekFrom ? (frameIndex - seekFrom) * fpsRate * physicsSimulationTimeStep() : 0;\n",
    "            nanoem_f32_t delta =\n"
    "                frameIndex > seekFrom ? (frameIndex - seekFrom) * fpsRate * physicsSimulationTimeStep() : 0;\n"
    "#if defined(__ANDROID__)\n"
    "            if (isViewportCaptured()) {\n"
    "                const bool advanced = frameIndex > seekFrom || (frameIndex == seekFrom && amount > 0);\n"
    "                delta = advanced ? physicsSimulationTimeStep() / fpsRate : 0;\n"
    "            }\n"
    "#endif\n")
print("OK: rasio video dan timing physics ekspor diperbaiki")


# 16. UI Scale: tab baru di Application Preference, berlaku setelah aplikasi dibuka ulang
def _sub(path, old, new, count=1):
    with open(path, "r") as f:
        src = f.read()
    assert src.count(old) == count, "Target UI Scale tidak cocok di " + path + ": " + old
    with open(path, "w") as f:
        f.write(src.replace(old, new))

def _prepend(path, text):
    with open(path, "r") as f:
        src = f.read()
    with open(path, "w") as f:
        f.write(text + src)

decl = 'extern "C" float nanoem_ui_scale(void);\n'
_sub("sapp/main.cc", "1.0f / glm::max(sapp_dpi_scale(), 1.0f)", "1.0f / glm::max(sapp_dpi_scale() * nanoem_ui_scale(), 1.0f)")
_prepend("sapp/main.cc", decl)
mwp = "sapp/src/MainWindow.cc"
_sub(mwp, "Vector2(sapp_width(), sapp_height()) / Vector2(sapp_dpi_scale())",
     "Vector2(sapp_width(), sapp_height()) / Vector2(sapp_dpi_scale() * nanoem_ui_scale())")
_sub(mwp, "colorFormat, sapp_dpi_scale(), sokolPath", "colorFormat, sapp_dpi_scale() * nanoem_ui_scale(), sokolPath")
_prepend(mwp, decl)

pref = "emapp/src/internal/imgui/PreferenceDialog.cc"
tab = r"""        if (ImGui::BeginTabItem("UI Scale")) {
            static float selected = nanoem_read_ui_scale();
            const float values[] = { 1.0f, 1.15f, 1.3f, 1.5f };
            const char *const labels[] = { "100%", "115%", "130%", "150%" };
            ImGui::TextUnformatted("Ukuran tampilan editor");
            for (int i = 0; i < 4; i++) {
                if (ImGui::RadioButton(labels[i], selected > values[i] - 0.01f && selected < values[i] + 0.01f)) {
                    selected = values[i];
                    if (FILE *fp = std::fopen("/sdcard/NanoEM/ui_scale.txt", "w")) {
                        std::fprintf(fp, "%.2f\n", selected);
                        std::fclose(fp);
                    }
                }
            }
            ImGui::TextWrapped("Tutup lalu buka lagi aplikasi untuk menerapkan.");
            ImGui::EndTabItem();
        }
"""
_sub(pref, "        ImGui::EndTabBar();", tab + "        ImGui::EndTabBar();")
_prepend(pref, r"""#include <cstdio>
static float nanoem_read_ui_scale()
{
    float value = 1.0f;
    if (FILE *fp = std::fopen("/sdcard/NanoEM/ui_scale.txt", "r")) {
        if (std::fscanf(fp, "%f", &value) != 1 || !(value >= 1.0f && value <= 1.5f)) value = 1.0f;
        std::fclose(fp);
    }
    return value;
}
extern "C" float nanoem_ui_scale(void)
{
    static const float applied = nanoem_read_ui_scale();
    return applied;
}
""")
print("OK: tab UI Scale terpasang")


# 17. Viewport gepeng: ukuran gambar hanya dicocokkan ke lebar area viewport. Kalau area lebih lebar
#     daripada rasio gambar, tingginya melebihi area lalu dipangkas -> gambar tertekan vertikal.
#     Sekarang gambar dibuat muat di lebar DAN tinggi, rasio tetap.
_sub("emapp/src/Project.cc",
    "    return viewportImageSizeF * viewportLayoutBaseRatio;\n",
    "#if defined(__ANDROID__)\n"
    "    (void) viewportLayoutBaseRatio;\n"
    "    return Vector2(viewportLayoutSize);\n"
    "#else\n"
    "    return viewportImageSizeF * viewportLayoutBaseRatio;\n"
    "#endif\n")
print("OK: rasio viewport editor diperbaiki")


# 18. Jembatan Java (NanoActivity): keyboard bawaan Android dan getar
with open("sapp/main.cc", "a") as f:
    f.write(r"""
#include <jni.h>
extern "C" JNIEXPORT jint JNICALL Java_com_nanoem_app_NanoActivity_nativePoll(JNIEnv *, jclass)
{
    int flags = 0;
    const int request = __atomic_exchange_n(&g_nanoemKbRequest, 0, __ATOMIC_ACQ_REL);
    if (request == 1) flags |= 1;
    if (request == 2) flags |= 4;
    if (__atomic_exchange_n(&g_nanoemBuzz, 0, __ATOMIC_ACQ_REL)) flags |= 2;
    return flags;
}
extern "C" JNIEXPORT jboolean JNICALL Java_com_nanoem_app_NanoActivity_nativeText(JNIEnv *env, jclass, jbyteArray data)
{
    if (__atomic_load_n(&g_nanoemTextReady, __ATOMIC_ACQUIRE)) return JNI_FALSE;
    jsize size = env->GetArrayLength(data);
    if (size > 511) size = 511;
    env->GetByteArrayRegion(data, 0, size, reinterpret_cast<jbyte *>(g_nanoemText));
    g_nanoemText[size] = 0;
    __atomic_store_n(&g_nanoemTextReady, 1, __ATOMIC_RELEASE);
    return JNI_TRUE;
}
""")
print("OK: keyboard Android dan getar terpasang")


# 19. Bayangan lantai: nama uniform di kode (_42/_37) tidak cocok dengan shader GLES3 (_30/_21),
#     sehingga matriks dan warna bayangan tidak pernah terkirim ke GPU.
for _bundle, _kind in (("Model", "model"), ("Accessory", "accessory")):
    _path = "emapp/src/%sProgramBundle.cc" % _bundle
    with open(_path, "r") as f:
        _src = f.read()
    _head = ('g_nanoem_%s_ground_shadow_vs_glsl_es3_data);\n'
             '            }\n'
             '            setupShader(') % _kind
    _old = _head + '"_42", "_37", sd);'
    assert _src.count(_old) == 1, "Target patch bayangan tidak cocok di " + _path
    with open(_path, "w") as f:
        f.write(_src.replace(_old, _head + '"_30", "_21", sd);'))
print("OK: uniform shader bayangan lantai diperbaiki")


# 20. Ekspor gambar/video gepeng: rasio kamera ikut area layar HP (gambar dipotong seukuran layout),
#     bukan resolusi yang dipilih. Saat capture, pakai rasio gambar output.
_replace_once("emapp/src/PerspectiveCamera.cc",
    "    const Vector4 viewport(glm::max(m_project->logicalScaleUniformedViewportImageRect(), Vector4(1)));\n",
    "#if defined(__ANDROID__)\n"
    "    if (m_project->isViewportCaptured()) {\n"
    "        const Vector2 size(glm::max(Vector2(m_project->logicalScaleUniformedViewportImageSize()), Vector2(1)));\n"
    "        return size.x / size.y;\n"
    "    }\n"
    "#endif\n"
    "    const Vector4 viewport(glm::max(m_project->logicalScaleUniformedViewportImageRect(), Vector4(1)));\n")
# matriks kamera dihitung ulang setelah ukuran output berlaku (frame berikutnya)
_replace_once(cap,
    "    else if (state >= kConfigured && state < kReady && project->isViewportCaptured()) {\n",
    "    else if (state >= kConfigured && state < kReady && project->isViewportCaptured()) {\n"
    "#if defined(__ANDROID__)\n"
    "        project->activeCamera()->update();\n"
    "#endif\n")
_replace_once(cap, '#include "emapp/IAudioPlayer.h"\n',
    '#include "emapp/IAudioPlayer.h"\n#include "emapp/ICamera.h"\n')
# pilihan format ekspor gambar: format standar Android saja
_replace_once(cap,
    '    availableExtensions.push_back("png");\n'
    '    availableExtensions.push_back("bmp");\n'
    '    availableExtensions.push_back("jpg");\n'
    '    availableExtensions.push_back("tga");\n',
    '    availableExtensions.push_back("png");\n'
    '    availableExtensions.push_back("jpg");\n'
    '#if !defined(__ANDROID__)\n'
    '    availableExtensions.push_back("bmp");\n'
    '    availableExtensions.push_back("tga");\n'
    '#endif\n')
print("OK: rasio ekspor dan format gambar diperbaiki")


# 21. Sinkronisasi audio: seek/pause memindahkan posisi suara, animasi menunggu audio benar-benar
#     berbunyi, dan selisih dikoreksi sedikit demi sedikit (tanpa lompat).
ap = "sapp/src/ApplicationService.cc"
with open(ap) as f:
    src = f.read()

def _between(src, start, end, new):
    i = src.index(start)
    j = src.index(end, i)
    return src[:i] + new + src[j:]

src = _between(src, "    void\n    update() NANOEM_DECL_OVERRIDE\n", "    void\n    internalSetVolumeGain(", '''    void
    update() NANOEM_DECL_OVERRIDE
    {
        const nanoem_u32_t rate = m_currentRational.m_denominator;
        nanoem_u64_t next = static_cast<nanoem_u64_t>(position() * rate + 0.5);
        if (m_running && next < m_currentRational.m_numerator) {
            next = m_currentRational.m_numerator;
        }
        m_lastRational = m_currentRational;
        m_currentRational.m_numerator = next;
    }
    void
    seek(const Rational &value) NANOEM_DECL_OVERRIDE
    {
        halt();
        m_base = value.m_denominator > 0 ? value.m_numerator / static_cast<double>(value.m_denominator) : 0;
        m_offset = byteOffset(m_base);
        m_finished = false;
    }
''')

src = _between(src, "    void\n    internalTransitStateStarted(", "    void\n    startAudioPlayer()\n", '''    void
    internalTransitStateStarted(Error & /* error */) NANOEM_DECL_OVERRIDE
    {
        begin();
    }
    void
    internalTransitStatePaused(Error & /* error */) NANOEM_DECL_OVERRIDE
    {
        if (m_running) {
            m_base = position();
            halt();
        }
    }
    void
    internalTransitStateResumed(Error & /* error */) NANOEM_DECL_OVERRIDE
    {
        begin();
    }
    void
    internalTransitStateStopped(Error & /* error */) NANOEM_DECL_OVERRIDE
    {
        halt();
        m_base = 0;
        m_offset = 0;
    }

    static double
    now()
    {
        return stm_sec(stm_now());
    }
    uint64_t
    byteOffset(double seconds) const
    {
        const Format &format = m_description.m_formatData;
        const uint64_t packet = format.m_bytesPerPacket;
        return packet > 0 ? static_cast<uint64_t>(seconds * format.m_sampleRate) * packet : 0;
    }
    void
    begin()
    {
        halt();
        m_offset = byteOffset(m_base);
        m_callbackTicks = 0;
        m_anchor = 0;
        startAudioPlayer();
        m_startTime = now();
        m_running = true;
    }
    void
    halt()
    {
        if (m_running) {
            saudio_shutdown();
            m_running = false;
        }
    }
    double
    position()
    {
        if (!m_running) {
            return m_base;
        }
        const double current = now();
        const uint64_t ticks = m_callbackTicks;
        if (m_linearPCMSamples.empty() || !saudio_isvalid()) {
            return m_base + (current - m_startTime);
        }
        const Format &format = m_description.m_formatData;
        const double latency = saudio_buffer_frames() / static_cast<double>(format.m_sampleRate);
        if (ticks == 0) {
            /* tunggu audio mulai; kalau tidak pernah mulai, pakai jam biasa */
            return current - m_startTime < 0.5 ? m_base : m_base + (current - m_startTime - 0.5);
        }
        if (m_anchor == 0) {
            m_anchor = stm_sec(ticks) + latency;
        }
        const double result = m_base + glm::max(current - m_anchor, 0.0);
        const double heard =
            m_callbackBytes / static_cast<double>(format.m_bytesPerSecond) + (current - stm_sec(ticks)) - latency;
        const double drift = heard - result;
        if (current > m_anchor && glm::abs(drift) > 0.02) {
            m_anchor -= drift * 0.05;
        }
        return result;
    }

''')

old = "                if (offset + numBytes <= self->m_linearPCMSamples.size()) {\n"
assert src.count(old) == 1
src = src.replace(old, "                memset(buffer, 0, sizeof(*buffer) * numSamples);\n" + old +
    "                    self->m_callbackBytes = offset;\n                    self->m_callbackTicks = stm_now();\n")
old = "    Clock m_clock;\n    std::atomic<uint64_t> m_offset;\n"
assert src.count(old) == 1
src = src.replace(old, '''    double m_base = 0, m_anchor = 0, m_startTime = 0;
    bool m_running = false;
    std::atomic<uint64_t> m_callbackBytes{ 0 }, m_callbackTicks{ 0 };
    std::atomic<uint64_t> m_offset;
''')
old = "        m_offset = 0;\n        return !error.hasReason();\n"
assert src.count(old) == 1
src = src.replace(old, "        m_offset = 0;\n        m_base = 0;\n        return !error.hasReason();\n")
with open(ap, "w") as f:
    f.write(src)
print("OK: sinkronisasi audio diperbaiki")

# 22. Kolom From/To panel Play: angka ketikan/geseran disimpan sementara sampai kolom dilepas,
#     supaya tidak kembali ke nilai lama saat klik di luar atau Tab.
_iw = "emapp/src/internal/ImGuiWindow.cc"
for _id, _field in (("start", "m_from"), ("end", "m_to")):
    _head = '    if (handleDragScalarN("##play.%s.value", kFrameIndexDataType, &segment.%s,' % (_id, _field)
    with open(_iw) as f:
        _src = f.read()
    assert _src.count(_head) == 1, "Target kolom From/To tidak cocok: " + _id
    _i = _src.index(_head)
    _tail = "        ImGui::IsItemDeactivatedAfterEdit()) {\n        project->setPlayingSegment(segment);\n    }\n"
    _j = _src.index(_tail, _i) + len(_tail)
    _call = _src[_i:_j - len(_tail)].rstrip()
    assert _call.endswith("&&"), "Format kolom From/To berubah"
    _call = _call[:-2].rstrip().replace("    if (", "", 1)
    _new = (
        "    static nanoem_frame_index_t s_%(id)sValue = 0;\n"
        "    static bool s_%(id)sEdited = false;\n"
        "    if (s_%(id)sEdited) {\n"
        "        segment.%(field)s = s_%(id)sValue;\n"
        "    }\n"
        "    if (%(call)s) {\n"
        "        s_%(id)sValue = segment.%(field)s;\n"
        "        s_%(id)sEdited = true;\n"
        "    }\n"
        "    if (s_%(id)sEdited && !ImGui::IsItemActive()) {\n"
        "        segment.%(flag)s = true;\n"
        "        project->setPlayingSegment(segment);\n"
        "        s_%(id)sEdited = false;\n"
        "    }\n"
    ) % {"id": _id, "field": _field, "call": _call,
         "flag": "m_enableFrom" if _id == "start" else "m_enableTo"}
    with open(_iw, "w") as f:
        f.write(_src[:_i] + _new + _src[_j:])
print("OK: kolom From/To diperbaiki")


# ===== 23-28: jejak crash, FPS physics, teks keyboard, kolom angka, UI bolong, Exit =====
import re

def _rd(p):
    with open(p, encoding="utf-8", errors="surrogateescape") as f:
        return f.read()

def _wr(p, s):
    with open(p, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(s)

def _one(p, old, new):
    s = _rd(p)
    assert s.count(old) == 1, "Target tidak cocok di " + p + ": " + old
    _wr(p, s.replace(old, new))

_main = "sapp/main.cc"

# 23. Log: jejak crash (backtrace) + klik terakhir
_one(_main, "std::signal(SIGABRT, crashHandler);\n", "std::signal(SIGABRT, crashHandler);\n    nanoem_install_crash_trace();\n")
_decl = 'extern "C" void nanoem_install_crash_trace(void);\nextern "C" void nanoem_clear_screen(void);\n'
_wr(_main, _decl + _rd(_main) + r'''
#include <unwind.h>
#include <dlfcn.h>
#include <signal.h>
#include <unistd.h>
#include <cstdio>
#include <exception>
static char g_lastClick[160] = "(belum ada)";
extern "C" void nanoem_note_click(const char *label)
{
    std::snprintf(g_lastClick, sizeof(g_lastClick), "%s", label ? label : "?");
    nanoem_log_line("CLICK", g_lastClick);
}
struct NanoemTrace { int depth; };
static _Unwind_Reason_Code nanoem_trace_frame(struct _Unwind_Context *context, void *arg)
{
    NanoemTrace *t = static_cast<NanoemTrace *>(arg);
    const uintptr_t pc = _Unwind_GetIP(context);
    if (!pc) return _URC_NO_REASON;
    Dl_info info = {};
    char line[512];
    if (dladdr(reinterpret_cast<void *>(pc), &info) && info.dli_fname) {
        std::snprintf(line, sizeof(line), "#%02d %s +0x%zx %s", t->depth, info.dli_fname,
            static_cast<size_t>(pc - reinterpret_cast<uintptr_t>(info.dli_fbase)), info.dli_sname ? info.dli_sname : "");
    }
    else {
        std::snprintf(line, sizeof(line), "#%02d pc=%p", t->depth, reinterpret_cast<void *>(pc));
    }
    nanoem_log_line("TRACE", line);
    return ++t->depth < 40 ? _URC_NO_REASON : _URC_END_OF_STACK;
}
static void nanoem_crash_trace(int sig, siginfo_t *si, void *)
{
    char line[256];
    std::snprintf(line, sizeof(line), "signal=%d addr=%p klik_terakhir=%s", sig, si ? si->si_addr : nullptr, g_lastClick);
    nanoem_log_line("CRASH", line);
    NanoemTrace t = { 0 };
    _Unwind_Backtrace(nanoem_trace_frame, &t);
    _exit(128 + sig);
}
extern "C" void nanoem_install_crash_trace(void)
{
    static char stack[65536];
    stack_t ss = {};
    ss.ss_sp = stack;
    ss.ss_size = sizeof(stack);
    sigaltstack(&ss, nullptr);
    struct sigaction sa = {};
    sa.sa_sigaction = nanoem_crash_trace;
    sa.sa_flags = SA_SIGINFO | SA_ONSTACK;
    const int signals[] = { SIGSEGV, SIGABRT, SIGBUS, SIGFPE, SIGILL };
    for (int s : signals) sigaction(s, &sa, nullptr);
    std::set_terminate([]() {
        try {
            if (std::exception_ptr e = std::current_exception()) std::rethrow_exception(e);
        }
        catch (const std::exception &e) { nanoem_log_line("EXCEPTION", e.what()); }
        catch (...) { nanoem_log_line("EXCEPTION", "tidak dikenal"); }
        abort();
    });
}

/* 27. bersihkan layar tiap frame agar area yang tidak digambar UI tidak jadi "glitch" */
extern "C" void nanoem_clear_screen(void)
{
    typedef void (*Bind)(unsigned, unsigned);
    typedef void (*Color)(float, float, float, float);
    typedef void (*Clear)(unsigned);
    typedef void (*Toggle)(unsigned);
    typedef unsigned char (*IsOn)(unsigned);
    static void *lib = dlopen("libGLESv3.so", RTLD_NOW);
    if (!lib) return;
    static Bind bind = reinterpret_cast<Bind>(dlsym(lib, "glBindFramebuffer"));
    static Color color = reinterpret_cast<Color>(dlsym(lib, "glClearColor"));
    static Clear clear = reinterpret_cast<Clear>(dlsym(lib, "glClear"));
    static Toggle enable = reinterpret_cast<Toggle>(dlsym(lib, "glEnable"));
    static Toggle disable = reinterpret_cast<Toggle>(dlsym(lib, "glDisable"));
    static IsOn isOn = reinterpret_cast<IsOn>(dlsym(lib, "glIsEnabled"));
    if (!bind || !color || !clear || !enable || !disable || !isOn) return;
    const bool scissor = isOn(0x0C11) != 0;
    bind(0x8D40, 0);
    disable(0x0C11);
    color(0.14f, 0.14f, 0.14f, 1.0f);
    clear(0x4000);
    if (scissor) enable(0x0C11);
}
''')
_one(_main, "window->draw();\n        vmFrame(window);", "nanoem_clear_screen();\n        window->draw();\n        vmFrame(window);")

# klik tombol/menu/kolom dicatat, dan 26. kolom angka tidak balik ke nilai lama
_guard = r'''
extern "C" void nanoem_note_click(const char *label) __attribute__((weak));
namespace {
struct NanoemClick {
    const char *label;
    ~NanoemClick() { if (nanoem_note_click && ImGui::IsItemDeactivated()) nanoem_note_click(label); }
};
/* nilai yang sedang diedit disimpan sampai kolom dilepas, walau pemilik nilai menimpanya tiap frame */
struct NanoemKeep {
    ImGuiID id;
    void *data;
    size_t size;
    static ImGuiID s_id;
    static unsigned char s_value[8];
    NanoemKeep(const char *label, ImGuiDataType type, void *p)
        : id(0), data(p), size(ImGui::DataTypeGetInfo(type)->Size)
    {
        ImGuiContext &g = *GImGui;
        id = g.CurrentWindow->GetID(label);
        if (s_id == id && size <= sizeof(s_value) && (g.ActiveId == id || g.ActiveIdPreviousFrame == id))
            memcpy(data, s_value, size);
    }
    ~NanoemKeep()
    {
        ImGuiContext &g = *GImGui;
        if (g.ActiveId == id && g.ActiveIdHasBeenEditedBefore && size <= sizeof(s_value)) {
            s_id = id;
            memcpy(s_value, data, size);
        }
        else if (s_id == id && g.ActiveId != id) {
            s_id = 0;
        }
    }
};
ImGuiID NanoemKeep::s_id = 0;
unsigned char NanoemKeep::s_value[8];
}
'''
_widgets = glob.glob("**/imgui_widgets.cpp", recursive=True)
assert _widgets, "imgui_widgets.cpp tidak ditemukan"
for _p in _widgets:
    _s = _rd(_p)
    _i = _s.index("\nbool ImGui::ButtonEx(")
    # sisipkan sebelum fungsi widget pertama yang memakai guard
    _s = _s[:_i] + _guard + _s[_i:]
    for _name in ("ButtonEx", "Checkbox", "Selectable", "BeginCombo", "DragScalar", "SliderScalar"):
        _m = re.search(r"\nbool ImGui::%s\(const char\* label[^\n]*\)\n\{\n" % _name, _s)
        assert _m, "Fungsi ImGui::%s tidak ditemukan" % _name
        _add = "    NanoemClick nanoemClick = { label };\n"
        if _name.endswith("Scalar"):
            _add += "    NanoemKeep nanoemKeep(label, data_type, p_data);\n"
        _s = _s[:_m.end()] + _add + _s[_m.end():]
    _wr(_p, _s)
print("OK: jejak crash, catatan klik, dan kolom angka")

# 24. FPS physics: maju sesuai waktu asli dan dibatasi, supaya frame lambat tidak memicu makin banyak substep
_one("emapp/src/Project.cc", "                delta = advanced ? physicsSimulationTimeStep() / fpsRate : 0;\n            }\n",
     "                delta = advanced ? physicsSimulationTimeStep() / fpsRate : 0;\n            }\n"
     "            else {\n"
     "                delta = glm::min(delta / fpsRate, 1.0f / 15.0f);\n"
     "            }\n")
print("OK: FPS physics")

# 25. (13)(13b): kotak teks Android asli berisi teks kolom, jadi salin/tempel/geser kursor berfungsi
_form = [p for p in glob.glob("emapp/src/**/*.cc", recursive=True) if "std::string &value = field[active];" in _rd(p)]
assert len(_form) == 1, "Form Simpan tidak ditemukan"
_f = _form[0]
_one(_f, "std::string &value = field[active];\n",
     "std::string &value = field[active];\n"
     "                        if (g_nanoemText[0] == 1) {\n"
     "                            value.clear();\n"
     "                            for (const char *s = g_nanoemText + 1; *s; s++) if (*s != '\\n') value.push_back(*s);\n"
     "                            fresh = false;\n"
     "                            g_nanoemText[0] = 0;\n"
     "                        }\n")
_one(_f, "                    if (__atomic_load_n(&g_nanoemTextReady, __ATOMIC_ACQUIRE)) {\n                        std::string &value",
     "                    {\n"
     "                        static int lastFrame = -2, lastActive = -1;\n"
     "                        const int now = ImGui::GetFrameCount();\n"
     "                        if (now != lastFrame + 1 || lastActive != (int) active) g_nanoemFieldSeq++;\n"
     "                        lastFrame = now;\n"
     "                        lastActive = (int) active;\n"
     "                        std::snprintf(g_nanoemFieldText, sizeof(g_nanoemFieldText), \"%s\", field[active].c_str());\n"
     "                    }\n"
     "                    if (__atomic_load_n(&g_nanoemTextReady, __ATOMIC_ACQUIRE)) {\n                        std::string &value")
_s = _rd(_f)
_i = _s.index('extern "C" { int g_nanoemSaveType')
_wr(_f, _s[:_i] + '#include <cstdio>\nextern "C" { extern int g_nanoemFieldSeq; extern char g_nanoemFieldText[512]; }\n' + _s[_i:])
_one(_main, "    if (!g_nanoemFormOpen && __atomic_load_n(&g_nanoemTextReady, __ATOMIC_ACQUIRE)) {\n",
     "    if (!g_nanoemFormOpen && g_nanoemText[0] == 1) __atomic_store_n(&g_nanoemTextReady, 0, __ATOMIC_RELEASE);\n"
     "    if (!g_nanoemFormOpen && __atomic_load_n(&g_nanoemTextReady, __ATOMIC_ACQUIRE)) {\n")
_wr(_main, _rd(_main) + r'''
extern "C" { int g_nanoemFieldSeq = 0; char g_nanoemFieldText[512] = { 0 }; int g_nanoemExit = 0; }
extern "C" JNIEXPORT jint JNICALL Java_com_nanoem_app_NanoActivity_nativeFieldSeq(JNIEnv *, jclass)
{
    return g_nanoemFormOpen ? g_nanoemFieldSeq : -1;
}
extern "C" JNIEXPORT jbyteArray JNICALL Java_com_nanoem_app_NanoActivity_nativeField(JNIEnv *env, jclass)
{
    const jsize size = static_cast<jsize>(strnlen(g_nanoemFieldText, sizeof(g_nanoemFieldText) - 1));
    jbyteArray data = env->NewByteArray(size);
    env->SetByteArrayRegion(data, 0, size, reinterpret_cast<const jbyte *>(g_nanoemFieldText));
    return data;
}
''')

# 28. Menu File > Exit: simpan pengaturan (bukan project) lalu tutup aplikasi
_one(_main, "const int request = __atomic_exchange_n(&g_nanoemKbRequest",
     "if (__atomic_exchange_n(&g_nanoemExit, 0, __ATOMIC_ACQ_REL)) {\n"
     "        nanoem_save_layout_json();\n"
     "        nanoem_log_line(\"EXIT\", \"keluar dari menu\");\n"
     "        flags |= 8;\n"
     "    }\n"
     "    const int request = __atomic_exchange_n(&g_nanoemKbRequest")
_s = _rd(_main)
_wr(_main, 'extern "C" int g_nanoemExit;\n' + _s)
# Exit dipicu HANYA saat ImGui::MenuItem "Exit" benar-benar diklik (return true).
# Cara lama menyisipkan panggilan ke semua "case ...FileExit:", termasuk yang jalan saat menu baru dibuka.
_exit_hook = r"""    static bool nanoemInside = false;
    if (!nanoemInside) {
        nanoemInside = true;
        const bool clicked = MenuItem(label, shortcut, selected, enabled);
        nanoemInside = false;
        if (clicked && label && (strcmp(label, "Exit") == 0 || strncmp(label, "Exit##", 6) == 0
                || strncmp(label, "\xE7\xB5\x82\xE4\xBA\x86", 6) == 0) && nanoem_request_exit)
            nanoem_request_exit();
        return clicked;
    }
"""
_hits = 0
for _p in _widgets:
    _s = _rd(_p)
    _m = re.search(r"\nbool ImGui::MenuItem\(const char\* label, const char\* shortcut, bool selected, bool enabled\)\s*\{\n", _s)
    if _m:
        _s = (_s[:_m.start()] + '\nextern "C" void nanoem_request_exit(void) __attribute__((weak));'
              + _s[_m.start():_m.end()] + _exit_hook + _s[_m.end():])
        _wr(_p, _s)
        _hits += 1
        print("OK: menu Exit di " + _p)
assert _hits, "ImGui::MenuItem tidak ditemukan, Exit tidak bisa dipasang"
_wr(_main, _rd(_main) + 'extern "C" void nanoem_request_exit(void) { __atomic_store_n(&g_nanoemExit, 1, __ATOMIC_RELEASE); }\n')

# 29. Ekspor video memakai From/To dari panel Play (sebelumnya selalu dari 0 sampai durasi project)
_one("emapp/src/internal/CapturingPassState.cc",
     "    m_exportFrameIndexRange.second = parent->stateController()->currentProject()->duration();\n",
     "    const Project *current = parent->stateController()->currentProject();\n"
     "    const TimelineSegment segment(current->playingSegment());\n"
     "    m_exportFrameIndexRange.second = glm::min(segment.frameIndexTo(current->duration()), current->duration());\n"
     "    m_exportFrameIndexRange.first =\n"
     "        glm::min(segment.frameIndexFrom(), nanoem_frame_index_t(m_exportFrameIndexRange.second));\n")
print("OK: ekspor video mengikuti From/To")

# 30. Tombol/gestur Kembali Android diabaikan; keluar hanya lewat menu File > Exit
_one("dependencies/sokol/sokol_app.h",
     "        */\n        _sapp_android_shutdown();\n        return true;\n",
     "        */\n        return true;\n")
print("OK: tombol Kembali dimatikan")

# 31. Timeline: garis hijau bisa digeser (klik-tahan), scroll mouse mengatur skala frame
_tl = "emapp/src/internal/ImGuiWindow.cc"
_one(_tl, "ImGuiWindow::handleRhombusButton(const char *buffer, nanoem_f32_t extent, bool enableDraggingRect) NANOEM_DECL_NOEXCEPT\n{\n",
     "ImGuiWindow::handleRhombusButton(const char *buffer, nanoem_f32_t extent, bool enableDraggingRect) NANOEM_DECL_NOEXCEPT\n{\n"
     "    const nanoem_f32_t cellWidth = s_nanoemCellWidth > 0 ? s_nanoemCellWidth : extent;\n")
_one(_tl, "    if (ImGui::InvisibleButton(buffer, ImVec2(extent, extent))) {\n        type = kRhombusReactionClicked;",
     "    if (ImGui::InvisibleButton(buffer, ImVec2(cellWidth, extent))) {\n        type = kRhombusReactionClicked;")
_s = _rd(_tl)
_i = _s.index("ImGuiWindow::handleRhombusButton(const char *buffer")
_i = _s.rindex("\n\n", 0, _i) + 2
_wr(_tl, _s[:_i] + r"""static float s_nanoemZoom = 1.0f;       /* skala horizontal timeline */
static float s_nanoemCellWidth = 0.0f;  /* lebar satu frame (piksel) */
static bool s_nanoemScrub = false;
static nanoem_u32_t s_nanoemScrubStart = 0, s_nanoemScrubLast = 0;

static void
nanoemTimelineWheel()
{
    float wheel = ImGui::GetIO().MouseWheel;
    if (wheel != 0.0f) {
        wheel = wheel > 3.0f ? 3.0f : (wheel < -3.0f ? -3.0f : wheel);
        s_nanoemZoom *= powf(1.15f, wheel);
        s_nanoemZoom = s_nanoemZoom > 4.0f ? 4.0f : (s_nanoemZoom < 0.3f ? 0.3f : s_nanoemZoom);
    }
}

""" + _s[_i:])

# jumlah frame yang terlihat mengikuti skala
_one(_tl, "        (ImGui::GetTextLineHeight());\n    numVisibleMarkers = nanoem_u32_t(numVisibleMarkersWidth) - 1;\n",
     "        (ImGui::GetTextLineHeight() * s_nanoemZoom);\n    numVisibleMarkers = glm::max(nanoem_u32_t(numVisibleMarkersWidth), nanoem_u32_t(3)) - 1;\n")
_one(_tl, "        ImVec2(ImGui::GetContentRegionAvail().x, histogramHeight));\n}\n",
     "        ImVec2(ImGui::GetContentRegionAvail().x, histogramHeight));\n"
     "    if (ImGui::IsItemHovered()) {\n        nanoemTimelineWheel();\n    }\n}\n")
_one(_tl, 'ImGui::BeginChild("timeline", ImVec2(timelineWidth, viewportHeight), true);',
     'ImGui::BeginChild("timeline", ImVec2(timelineWidth, viewportHeight), true, ImGuiWindowFlags_NoScrollWithMouse);')
_one(_tl, '    ImGui::BeginChild("markers", panelSize, true);\n',
     '    ImGui::BeginChild("markers", panelSize, true, ImGuiWindowFlags_NoScrollWithMouse);\n'
     '    if (ImGui::IsWindowHovered()) {\n        nanoemTimelineWheel();\n    }\n')
_one(_tl, "    const nanoem_f32_t lineWidth = 1.0f * deviceScaleRatio;\n    for (nanoem_u32_t i = startFrameIndex;",
     "    const nanoem_f32_t lineWidth = 1.0f * deviceScaleRatio;\n"
     "    s_nanoemCellWidth = extent * s_nanoemZoom;\n"
     "    const nanoem_f32_t step = s_nanoemCellWidth + deviceScaleRatio;\n"
     "    const nanoem_f32_t originX = ImGui::GetCursorScreenPos().x + s_nanoemCellWidth * 0.5f;\n"
     "    if (s_nanoemScrub) {\n"
     "        startFrameIndex = s_nanoemScrubStart;\n"
     "        endFrameIndex = startFrameIndex + numVisibleMarkers;\n"
     "    }\n"
     "    for (nanoem_u32_t i = startFrameIndex;")
_one(_tl, "        from.x += radius + (extent + deviceScaleRatio) * (i - startFrameIndex);\n",
     "        from.x += s_nanoemCellWidth * 0.5f + step * (i - startFrameIndex);\n")

# geser garis hijau (dicek setelah semua baris digambar, supaya keyframe tetap bisa diklik)
_one(_tl, "    ImGui::PopStyleVar(4);\n    if (ImGui::IsWindowFocused()) {\n        m_draggingMarkerPanelRect",
     """    ImGui::PopStyleVar(4);
    const bool wasScrubbing = s_nanoemScrub;
    const nanoem_f32_t mouseX = ImGui::GetIO().MousePos.x;
    if (s_nanoemScrub && !ImGui::IsMouseDown(ImGuiMouseButton_Left)) {
        s_nanoemScrub = false;
    }
    else if (!s_nanoemScrub && !project->isPlaying() && !m_draggingTimelineScrollBar && ImGui::IsWindowHovered() &&
        ImGui::IsMouseClicked(ImGuiMouseButton_Left) && !ImGui::IsAnyItemHovered()) {
        const nanoem_f32_t lineX = originX + step * (frameIndex - startFrameIndex);
        if (mouseX >= lineX - extent && mouseX <= lineX + extent) {
            s_nanoemScrub = true;
            s_nanoemScrubStart = startFrameIndex;
            s_nanoemScrubLast = frameIndex;
        }
    }
    if (s_nanoemScrub && ImGui::IsMouseDragging(ImGuiMouseButton_Left)) {
        const nanoem_f32_t position = s_nanoemScrubStart + (mouseX - originX) / step + 0.5f;
        const nanoem_u32_t target = position > 0 ? static_cast<nanoem_u32_t>(position) : 0;
        if (target != s_nanoemScrubLast) {
            s_nanoemScrubLast = target;
            addLazyExecutionCommand(nanoem_new(LazySetFrameIndexCommand(target)));
        }
        /* geser tampilan kalau jari/mouse sampai di tepi */
        const nanoem_f32_t left = ImGui::GetWindowPos().x;
        if (mouseX > left + ImGui::GetWindowWidth() - step) {
            s_nanoemScrubStart++;
        }
        else if (mouseX < left + step && s_nanoemScrubStart > 0) {
            s_nanoemScrubStart--;
        }
    }
    const bool scrubbing = wasScrubbing || s_nanoemScrub;
    if (ImGui::IsWindowFocused()) {
        m_draggingMarkerPanelRect""")
_one(_tl, "ImGui::GetMouseDragDelta().x / extent, f;", "ImGui::GetMouseDragDelta().x / step, f;")
_one(_tl, "        else if (!m_draggingTimelineScrollBar && ImGui::IsMouseDragging(ImGuiMouseButton_Left)) {\n            const ImVec2 delta",
     "        else if (!scrubbing && !m_draggingTimelineScrollBar && ImGui::IsMouseDragging(ImGuiMouseButton_Left)) {\n            const ImVec2 delta")
_one(_tl, "    if ((isMarkerWindowHovered && ImGui::IsMouseReleased(ImGuiMouseButton_Left)) || haveAnySelection) {",
     "    if ((!scrubbing && isMarkerWindowHovered && ImGui::IsMouseReleased(ImGuiMouseButton_Left)) || haveAnySelection) {")
_one(_tl, "    const ImVec2 dummyRhombusSize(extent, 0);\n", "    const ImVec2 dummyRhombusSize(s_nanoemCellWidth, 0);\n")
_one(_tl, "    offsetFrom.x += radius;\n    offsetFrom.y += radius;\n    RhombusReactionType reaction = kRhombusReactionNone;\n",
     "    offsetFrom.x += s_nanoemCellWidth * 0.5f;\n    offsetFrom.y += radius;\n"
     "    radius = glm::min(radius, s_nanoemCellWidth * 0.5f);\n    RhombusReactionType reaction = kRhombusReactionNone;\n")
print("OK: timeline bisa digeser dan diskalakan")

# 32. Ekspor gambar: pose/kamera yang belum di-Register tetap dipakai (hasil = yang terlihat di layar).
#     Aslinya ekspor ditolak, karena proses capture memuat ulang motion dan pose itu hilang.
def _swap(path, old, new, count=1):
    with open(path) as f:
        src = f.read()
    assert src.count(old) == count, "Target ekspor gambar tidak cocok di %s: %r" % (path, old)
    with open(path, "w") as f:
        f.write(src.replace(old, new))

_cap = "emapp/src/internal/CapturingPassState.cc"
_swap(_cap, "    project->seek(m_startFrameIndex, true);\n    project->restart(m_startFrameIndex);\n",
      "    if (!keepsPose()) {\n        project->seek(m_startFrameIndex, true);\n        project->restart(m_startFrameIndex);\n    }\n")
# ganti mode physics juga memuat ulang motion, jadi dilewati
_swap(_cap, "    project->setPhysicsSimulationMode(\n        project->physicsEngine()",
      "    if (!keepsPose()) project->setPhysicsSimulationMode(\n        project->physicsEngine()")
_swap(_cap, "project->restoreState(m_saveState, true);", "project->restoreState(m_saveState, !keepsPose());")
_swap(_cap, "        project->restart(project->currentLocalFrameIndex());\n",
      "        if (!keepsPose()) {\n            project->restart(project->currentLocalFrameIndex());\n        }\n")
_swap("emapp/src/BaseApplicationService.cc",
      "            if (!dirty) {\n                internal::CapturingPassAsImageState *state =",
      "#if defined(__ANDROID__)\n            dirty = false;\n#endif\n"
      "            if (!dirty) {\n                internal::CapturingPassAsImageState *state =")
_hdr = "emapp/include/emapp/internal/CapturingPassState.h"
_swap(_hdr, "    virtual void restore(Project *project);\n",
      "    virtual void restore(Project *project);\n    virtual bool keepsPose() const { return false; }\n")
_swap(_hdr, "    void addExportImageDialog(Project *project);\n",
      "    void addExportImageDialog(Project *project);\n"
      "#if defined(__ANDROID__)\n    bool keepsPose() const NANOEM_DECL_OVERRIDE { return true; }\n#endif\n")
print("OK: ekspor gambar memakai pose yang terlihat")

# 33. Timeline Audio ala Mine-imator: penggaris frame/detik, marker, seleksi A-B, gelombang suara,
#     geser/potong/pangkas/hapus klip, 4 track, dan warna keyframe per jenis lajur.
_tlcpp = r'''/* ---- Timeline Audio ala Mine-imator (Android) ---- */
namespace {
struct TlSource { std::vector<int16_t> pcm; std::vector<int16_t> peaks; }; /* interleaved; puncak tiap 512 frame */
struct TlClip { int32_t source, track; double start, in, length; };
struct TlState {
    std::vector<TlSource> sources; std::vector<TlClip> clips; std::vector<uint32_t> markers;
    float volume[4] = { 1, 1, 1, 1 };
    uint32_t rate = 48000, channels = 2;
    uint64_t installed = 0, key = 0;
    bool append = false;
    int selected = -1, drag = 0; /* 1=geser garis, 2=geser klip, 3=pangkas kiri, 4=pangkas kanan */
    double dragOffset = 0, viewStart = 0;
    float zoom = 60; /* piksel per detik */
    int a = -1, b = -1;
    URI uri;
} s_tl;

static uint64_t tlHash(const uint8_t *p, size_t n)
{
    uint64_t h = 1469598103934665603ULL ^ n;
    const size_t step = n / 4096 + 1;
    for (size_t i = 0; i < n; i += step) { h = (h ^ p[i]) * 1099511628211ULL; }
    return n ? h : 0;
}
static double tlSeconds(const TlSource &s) { return double(s.pcm.size() / s_tl.channels) / s_tl.rate; }
static void tlPeaks(TlSource &s)
{
    s.peaks.clear();
    const size_t block = 512 * s_tl.channels;
    for (size_t i = 0; i < s.pcm.size(); i += block) {
        int peak = 0;
        for (size_t j = i; j < s.pcm.size() && j < i + block; j++) { peak = std::max(peak, std::abs(int(s.pcm[j]))); }
        s.peaks.push_back(int16_t(std::min(peak, 32767)));
    }
}
/* ubah PCM 8/16/24/32-bit ke 16-bit dengan rate dan channel dasar */
static TlSource tlConvert(const uint8_t *p, size_t n, uint32_t bits, uint32_t channels, uint32_t rate)
{
    TlSource out;
    const size_t bytes = bits / 8;
    if (!bytes || !channels || !rate) { return out; }
    const size_t frames = n / (bytes * channels), count = size_t(double(frames) * s_tl.rate / rate);
    out.pcm.resize(count * s_tl.channels);
    for (size_t i = 0; i < count; i++) {
        const size_t f = std::min(size_t(double(i) * rate / s_tl.rate), frames - 1);
        for (uint32_t c = 0; c < s_tl.channels; c++) {
            const uint8_t *q = p + (f * channels + std::min(c, channels - 1)) * bytes;
            out.pcm[i * s_tl.channels + c] =
                bytes == 1 ? int16_t((int(q[0]) - 128) * 256) : int16_t(q[bytes - 2] | (q[bytes - 1] << 8));
        }
    }
    tlPeaks(out);
    return out;
}
static std::string tlPath()
{
    char path[128];
    snprintf(path, sizeof(path), "/sdcard/NanoEM/timeline/%016llx.tla", static_cast<unsigned long long>(s_tl.key));
    return path;
}
template <typename T> static bool tlIO(FILE *f, T *p, size_t n, bool write)
{
    return (write ? fwrite(p, sizeof(T), n, f) : fread(p, sizeof(T), n, f)) == n;
}
template <typename T> static bool tlVector(FILE *f, std::vector<T> &v, bool write)
{
    uint32_t n = uint32_t(v.size());
    if (!tlIO(f, &n, 1, write) || n > 100000000u) { return false; }
    v.resize(n);
    return n == 0 || tlIO(f, v.data(), n, write);
}
static bool tlStore(bool write)
{
    if (write) { mkdir("/sdcard/NanoEM", 0775); mkdir("/sdcard/NanoEM/timeline", 0775); }
    FILE *f = fopen(tlPath().c_str(), write ? "wb" : "rb");
    if (!f) { return false; }
    uint32_t n = uint32_t(s_tl.sources.size());
    bool ok = tlIO(f, &s_tl.rate, 1, write) && tlIO(f, &s_tl.channels, 1, write) && tlIO(f, s_tl.volume, 4, write) &&
        tlVector(f, s_tl.clips, write) && tlVector(f, s_tl.markers, write) && tlIO(f, &n, 1, write) && n < 64;
    if (ok) { s_tl.sources.resize(n); }
    for (uint32_t i = 0; ok && i < n; i++) {
        ok = tlVector(f, s_tl.sources[i].pcm, write);
        if (ok && !write) { tlPeaks(s_tl.sources[i]); }
    }
    for (const TlClip &c : s_tl.clips) {
        ok = ok && c.source >= 0 && c.source < int(n) && c.track >= 0 && c.track < 4;
    }
    fclose(f);
    return ok;
}
/* campur semua klip jadi satu suara, lalu pasang ke pemutar (dipakai Play dan ekspor video) */
static void tlApply(Project *project, bool save)
{
    IAudioPlayer *player = project->audioPlayer();
    double end = 0.1;
    for (const TlClip &c : s_tl.clips) { end = std::max(end, c.start + c.length); }
    const size_t total = size_t(end * s_tl.rate) * s_tl.channels;
    ByteArray bytes(total * 2);
    memset(bytes.data(), 0, total * 2);
    int16_t *out = reinterpret_cast<int16_t *>(bytes.data());
    for (const TlClip &c : s_tl.clips) {
        const std::vector<int16_t> &pcm = s_tl.sources[c.source].pcm;
        const size_t from = size_t(c.in * s_tl.rate) * s_tl.channels, to = size_t(c.start * s_tl.rate) * s_tl.channels,
                     count = size_t(c.length * s_tl.rate) * s_tl.channels;
        for (size_t i = 0; i < count && from + i < pcm.size() && to + i < total; i++) {
            const int v = out[to + i] + int(pcm[from + i] * s_tl.volume[c.track]);
            out[to + i] = int16_t(std::max(-32768, std::min(32767, v)));
        }
    }
    IAudioPlayer::WAVDescription desc;
    BaseAudioPlayer::initializeDescription(16, s_tl.channels, s_tl.rate, bytes.size(), desc);
    Error error;
    if (player->load(bytes, desc, error)) {
        player->setFileURI(s_tl.uri);
        project->setBaseDuration(player);
        s_tl.installed = tlHash(player->linearPCMSamples()->data(), player->linearPCMSamples()->size());
        if (save) { tlStore(true); }
    }
}
/* deteksi audio yang baru dimuat lewat menu / tombol + Audio */
static void tlSync(Project *project)
{
    IAudioPlayer *player = project->audioPlayer();
    const ByteArray *samples = player->linearPCMSamples();
    const uint64_t hash = samples && player->isLoaded() ? tlHash(samples->data(), samples->size()) : 0;
    if (hash == s_tl.installed) { return; }
    s_tl.installed = hash;
    s_tl.selected = -1;
    s_tl.drag = 0;
    if (!hash) { s_tl.sources.clear(); s_tl.clips.clear(); s_tl.markers.clear(); s_tl.append = false; return; }
    if (s_tl.append && !s_tl.sources.empty()) {
        s_tl.append = false;
        s_tl.sources.push_back(tlConvert(samples->data(), samples->size(), player->bitsPerSample(),
            player->numChannels(), player->sampleRate()));
        int track = 0;
        for (const TlClip &c : s_tl.clips) { track = std::max(track, std::min(c.track + 1, 3)); }
        s_tl.clips.push_back({ int32_t(s_tl.sources.size() - 1), track, project->currentLocalFrameIndex() / 30.0, 0,
            tlSeconds(s_tl.sources.back()) });
        tlApply(project, true);
        return;
    }
    s_tl.append = false;
    s_tl.key = hash;
    s_tl.uri = player->fileURI();
    s_tl.sources.clear(); s_tl.clips.clear(); s_tl.markers.clear();
    for (float &v : s_tl.volume) { v = 1; }
    if (tlStore(false)) { tlApply(project, false); return; }
    s_tl.clips.clear(); s_tl.markers.clear(); s_tl.sources.clear();
    s_tl.rate = player->sampleRate();
    s_tl.channels = player->numChannels();
    s_tl.sources.push_back(tlConvert(samples->data(), samples->size(), player->bitsPerSample(), s_tl.channels, s_tl.rate));
    s_tl.clips.push_back({ 0, 0, 0, 0, tlSeconds(s_tl.sources[0]) });
}
static void tlCut(double at)
{
    const size_t n = s_tl.clips.size();
    for (size_t i = 0; i < n; i++) {
        TlClip c = s_tl.clips[i];
        if ((s_tl.selected >= 0 && int(i) != s_tl.selected) || at <= c.start + 0.02 || at >= c.start + c.length - 0.02) {
            continue;
        }
        const double left = at - c.start;
        s_tl.clips[i].length = left;
        c.start = at; c.in += left; c.length -= left;
        s_tl.clips.push_back(c);
    }
}
/* mengembalikan nomor frame tujuan kalau garis hijau digeser, selain itu -1 */
static int64_t tlDraw(Project *project)
{
    const bool playing = project->isPlaying();
    if (!playing) { tlSync(project); }
    int64_t seekTo = -1;
    const ImGuiIO &io = ImGui::GetIO();
    ImGui::SetNextWindowPos(ImVec2(8, io.DisplaySize.y * 0.4f), ImGuiCond_FirstUseEver);
    ImGui::SetNextWindowSize(ImVec2(io.DisplaySize.x * 0.75f, io.DisplaySize.y * 0.5f), ImGuiCond_FirstUseEver);
    ImGui::SetNextWindowCollapsed(true, ImGuiCond_FirstUseEver);
    if (!ImGui::Begin("Timeline Audio", nullptr, ImGuiWindowFlags_NoScrollWithMouse)) {
        ImGui::End();
        return seekTo;
    }
    const uint32_t frame = project->currentLocalFrameIndex();
    const double head = frame / 30.0;
    bool changed = false;
    if (ImGui::Button("Marker")) {
        auto it = std::find(s_tl.markers.begin(), s_tl.markers.end(), frame);
        if (it == s_tl.markers.end()) { s_tl.markers.push_back(frame); } else { s_tl.markers.erase(it); }
        if (!s_tl.sources.empty()) { tlStore(true); }
    }
    ImGui::SameLine(); if (ImGui::Button("A")) { s_tl.a = int(frame); }
    ImGui::SameLine(); if (ImGui::Button("B")) { s_tl.b = int(frame); }
    ImGui::SameLine();
    if (ImGui::Button("A-B ke From/To") && s_tl.a >= 0 && s_tl.b >= 0 && s_tl.a != s_tl.b) {
        TimelineSegment segment(project->playingSegment());
        segment.m_from = std::min(s_tl.a, s_tl.b);
        segment.m_to = std::max(s_tl.a, s_tl.b);
        project->setPlayingSegment(segment);
    }
    ImGui::SameLine(); if (ImGui::Button("Potong") && !playing) { tlCut(head); changed = true; }
    ImGui::SameLine();
    if (ImGui::Button("Hapus") && !playing && s_tl.selected >= 0 && s_tl.selected < int(s_tl.clips.size())) {
        s_tl.clips.erase(s_tl.clips.begin() + s_tl.selected);
        s_tl.selected = -1;
        changed = true;
    }
    ImGui::SameLine();
    if (ImGui::Button(s_tl.append ? "Batal tambah" : "+ Audio") && !playing) {
        s_tl.append = !s_tl.append;
        if (s_tl.append) {
            project->eventPublisher()->publishQueryOpenSingleFileDialogEvent(
                IFileManager::kDialogTypeOpenAudioFile, BaseAudioPlayer::loadableExtensions());
        }
    }
    if (s_tl.a >= 0 && s_tl.b >= 0) {
        const int n = std::abs(s_tl.b - s_tl.a);
        ImGui::Text("Frame %u (%.2f dtk) | A-B: %d frame (%.2f dtk)", frame, head, n, n / 30.0);
    }
    else {
        ImGui::Text("Frame %u (%.2f dtk)", frame, head);
    }
    ImGui::PushItemWidth(ImGui::GetContentRegionAvail().x * 0.4f);
    ImGui::SliderFloat("Zoom", &s_tl.zoom, 8, 400, "%.0f");
    ImGui::SameLine();
    double end = 10;
    for (const TlClip &c : s_tl.clips) { end = std::max(end, c.start + c.length); }
    float view = float(s_tl.viewStart);
    if (ImGui::SliderFloat("Geser", &view, 0, float(end), "%.1f dtk")) { s_tl.viewStart = view; }
    for (int t = 0; t < 4; t++) {
        char label[8];
        snprintf(label, sizeof(label), "V%d", t + 1);
        ImGui::PushItemWidth(ImGui::GetContentRegionAvail().x / (4 - t) - 40);
        if (t) { ImGui::SameLine(); }
        ImGui::SliderFloat(label, &s_tl.volume[t], 0, 1.5f, "%.2f");
        if (ImGui::IsItemDeactivatedAfterEdit() && !playing) { changed = true; }
        ImGui::PopItemWidth();
    }
    ImGui::PopItemWidth();

    const ImVec2 origin = ImGui::GetCursorScreenPos(), avail = ImGui::GetContentRegionAvail();
    const float width = std::max(avail.x, 100.0f), height = std::max(avail.y, 120.0f);
    const float ruler = ImGui::GetTextLineHeight() * 2.2f, lane = (height - ruler) / 4;
    ImGui::InvisibleButton("##tlcanvas", ImVec2(width, height));
    const bool activated = ImGui::IsItemActivated(), active = ImGui::IsItemActive();
    if (playing && (head < s_tl.viewStart || head > s_tl.viewStart + width / s_tl.zoom * 0.9)) { s_tl.viewStart = head; }
    auto x = [&](double sec) { return origin.x + float((sec - s_tl.viewStart) * s_tl.zoom); };
    const double mouse = s_tl.viewStart + (io.MousePos.x - origin.x) / s_tl.zoom;
    const int mouseTrack = std::max(0, std::min(3, int((io.MousePos.y - origin.y - ruler) / lane)));
    if (activated && !playing) {
        s_tl.drag = 1;
        if (io.MousePos.y > origin.y + ruler) {
            s_tl.selected = -1;
            s_tl.drag = 0;
            for (int i = int(s_tl.clips.size()) - 1; i >= 0; i--) {
                const TlClip &c = s_tl.clips[i];
                if (c.track == mouseTrack && io.MousePos.x >= x(c.start) && io.MousePos.x <= x(c.start + c.length)) {
                    const float edge = std::min(24.0f, float(c.length * s_tl.zoom) / 4);
                    s_tl.selected = i;
                    s_tl.drag = io.MousePos.x < x(c.start) + edge ? 3 : io.MousePos.x > x(c.start + c.length) - edge ? 4 : 2;
                    s_tl.dragOffset = mouse - (s_tl.drag == 4 ? c.start + c.length : c.start);
                    break;
                }
            }
        }
    }
    if (active && s_tl.drag == 1) {
        const uint32_t target = uint32_t(std::max(0.0, mouse * 30 + 0.5));
        if (target != frame) { seekTo = target; }
    }
    else if (active && s_tl.drag > 1 && s_tl.selected >= 0 && s_tl.selected < int(s_tl.clips.size()) &&
        ImGui::IsMouseDragging(ImGuiMouseButton_Left)) {
        TlClip &c = s_tl.clips[s_tl.selected];
        double at = mouse - s_tl.dragOffset;
        /* menempel ke marker dan garis hijau */
        if (std::abs(at - head) * s_tl.zoom < 10) { at = head; }
        for (uint32_t m : s_tl.markers) {
            if (std::abs(at - m / 30.0) * s_tl.zoom < 10) { at = m / 30.0; }
        }
        const double total = tlSeconds(s_tl.sources[c.source]);
        if (s_tl.drag == 2) {
            c.start = std::max(0.0, at);
            c.track = mouseTrack;
        }
        else if (s_tl.drag == 3) {
            const double d = std::max(std::max(-c.in, -c.start), std::min(at - c.start, c.length - 0.05));
            c.start += d; c.in += d; c.length -= d;
        }
        else {
            c.length = std::max(0.05, std::min(at - c.start, total - c.in));
        }
    }
    if (ImGui::IsItemDeactivated()) {
        if (s_tl.drag > 1 && !playing) { changed = true; }
        s_tl.drag = 0;
    }

    ImDrawList *list = ImGui::GetWindowDrawList();
    const ImVec2 corner(origin.x + width, origin.y + height);
    list->PushClipRect(origin, corner, true);
    list->AddRectFilled(origin, corner, IM_COL32(30, 32, 38, 255));
    for (int t = 0; t < 4; t += 2) {
        list->AddRectFilled(ImVec2(origin.x, origin.y + ruler + t * lane),
            ImVec2(corner.x, origin.y + ruler + (t + 1) * lane), IM_COL32(40, 43, 50, 255));
    }
    if (s_tl.a >= 0 && s_tl.b >= 0) {
        list->AddRectFilled(ImVec2(x(std::min(s_tl.a, s_tl.b) / 30.0), origin.y),
            ImVec2(x(std::max(s_tl.a, s_tl.b) / 30.0), corner.y), IM_COL32(80, 140, 255, 50));
    }
    const int step = std::max(1, int(ImGui::CalcTextSize("0000000").x / s_tl.zoom + 1));
    for (int sec = int(s_tl.viewStart); x(sec) < corner.x; sec += 1) {
        const bool major = sec % step == 0;
        list->AddLine(ImVec2(x(sec), origin.y + (major ? 0 : ruler * 0.7f)), ImVec2(x(sec), origin.y + ruler),
            IM_COL32(120, 125, 135, 255));
        if (major) {
            char label[32];
            snprintf(label, sizeof(label), "%d\n%ds", sec * 30, sec);
            list->AddText(ImVec2(x(sec) + 3, origin.y), IM_COL32(220, 220, 225, 255), label);
        }
    }
    static const ImU32 colors[4] = { IM_COL32(60, 150, 110, 255), IM_COL32(70, 120, 200, 255),
        IM_COL32(180, 110, 60, 255), IM_COL32(140, 90, 180, 255) };
    for (int i = 0; i < int(s_tl.clips.size()); i++) {
        const TlClip &c = s_tl.clips[i];
        const float top = origin.y + ruler + c.track * lane + 2, bottom = top + lane - 4, mid = (top + bottom) / 2;
        const float left = x(c.start), right = x(c.start + c.length);
        list->AddRectFilled(ImVec2(left, top), ImVec2(right, bottom), colors[c.track], 4);
        const std::vector<int16_t> &peaks = s_tl.sources[c.source].peaks;
        for (float px = std::max(left, origin.x); px < std::min(right, corner.x); px += 2) {
            const size_t p = size_t(std::max(0.0, (c.in + (px - left) / s_tl.zoom) * s_tl.rate / 512));
            if (p < peaks.size()) {
                const float h = peaks[p] / 32768.0f * (bottom - top) * 0.5f;
                list->AddLine(ImVec2(px, mid - h), ImVec2(px, mid + h + 1), IM_COL32(255, 255, 255, 210));
            }
        }
        if (i == s_tl.selected) {
            list->AddRect(ImVec2(left, top), ImVec2(right, bottom), IM_COL32(255, 220, 60, 255), 4, 0, 3);
        }
    }
    for (uint32_t m : s_tl.markers) {
        list->AddLine(ImVec2(x(m / 30.0), origin.y), ImVec2(x(m / 30.0), corner.y), IM_COL32(255, 190, 40, 255), 2);
    }
    list->AddLine(ImVec2(x(head), origin.y), ImVec2(x(head), corner.y), IM_COL32(60, 255, 90, 255), 3);
    list->PopClipRect();
    if (changed && !playing && !s_tl.sources.empty()) {
        tlApply(project, true);
        seekTo = frame;
    }
    ImGui::End();
    return seekTo;
}
} /* namespace anonymous */

'''
_win = "emapp/src/internal/ImGuiWindow.cc"
with open(_win) as f:
    _src = f.read()
_sig = "void\nImGuiWindow::drawAllNonModalWindows(Project *project)\n{\n"
assert _src.count(_sig) == 1, "drawAllNonModalWindows tidak ditemukan"
_src = _src.replace(_sig, _tlcpp + _sig +
    "    const int64_t audioSeek = tlDraw(project);\n"
    "    if (audioSeek >= 0) {\n"
    "        addLazyExecutionCommand(nanoem_new(LazySetFrameIndexCommand(static_cast<nanoem_u32_t>(audioSeek))));\n"
    "    }\n")
_inc = '#include "emapp/IAudioPlayer.h"\n'
_src = _src.replace(_inc, _inc + '#include "emapp/BaseAudioPlayer.h"\n#include <sys/stat.h>\n', 1)
# warna keyframe per jenis lajur
_i = _src.index("ImGuiWindow::drawMarkerRhombus(nanoem_frame_index_t frameIndex, ITrack *track")
_i = _src.index("\n{\n", _i) + 3
_src = (_src[:_i] +
    "    static const ImU32 kLaneColors[] = { IM_COL32(120, 200, 255, 255), IM_COL32(255, 205, 90, 255),\n"
    "        IM_COL32(140, 225, 140, 255), IM_COL32(255, 140, 170, 255), IM_COL32(190, 160, 255, 255) };\n"
    "    const ImU32 kColorRhombusDefault = kLaneColors[static_cast<unsigned>(track->type()) % 5];\n" + _src[_i:])
with open(_win, "w") as f:
    f.write(_src)
print("OK: Timeline Audio ditambahkan")


# 34. From/To tidak kembali ke durasi project saat pindah frame, dan ekspor video punya pilihan From/To + FPS
_pj = "emapp/src/Project.cc"
# penyebab: setiap seek memanggil setBaseDuration(), yang menimpa To dengan durasi project
_swap(_pj, "    m_playingSegment.m_to = glm::max(m_playingSegment.m_to, newDuration);\n",
      "    if (!m_playingSegment.m_enableTo) {\n"
      "        m_playingSegment.m_to = glm::max(m_playingSegment.m_to, newDuration);\n"
      "    }\n")
_swap(_pj, "    m_playingSegment.m_to = m_selectionSegment.m_to = m_baseDuration = kMinimumBaseDuration;\n",
      "    m_selectionSegment.m_to = m_baseDuration = kMinimumBaseDuration;\n"
      "    if (!m_playingSegment.m_enableTo) {\n"
      "        m_playingSegment.m_to = kMinimumBaseDuration;\n"
      "    }\n")
_swap("emapp/src/internal/ImGuiWindow.cc", "        segment.m_to = std::max(s_tl.a, s_tl.b);\n",
      "        segment.m_to = std::max(s_tl.a, s_tl.b);\n        segment.m_enableFrom = segment.m_enableTo = true;\n")

_cap = "emapp/src/internal/CapturingPassState.cc"
_swap(_cap, "CapturingPassState::ImageBlitter::ImageBlitter(",
      "static int s_nanoemVideoFps = 60; /* FPS video hasil: 30 atau 60 */\n\nCapturingPassState::ImageBlitter::ImageBlitter(")
_swap(_cap, "const nanoem_u32_t fps = 60;", "const nanoem_u32_t fps = s_nanoemVideoFps;", 2)

# kolom rentang di kanan atas dipindah ke samping centang, ditambah pilihan FPS
with open(_cap) as f:
    _src = f.read()
_i = _src.index("    ImGui::Columns(3);\n    ImGui::PushItemWidth(-1);\n    if (drawResolutionCombo(project) && m_plugin) {")
_j = _src.index("    if (applicationPtr->hasVideoRecorder()) {", _i)
_block = _src[_i:_j].replace("ImGui::Columns(3);", "ImGui::Columns(2);", 1)
_a = _block.index("    ImGui::NextColumn();\n    ImGui::PushItemWidth(-1);\n    ImGui::TextUnformatted(translator->translate(\"nanoem.window.dialog.export.video.range\"));")
_b = _block.index("    ImGui::Columns(1);\n", _a)
_block = _block[:_a] + _block[_b:]
_a = _block.index("    ImGui::Columns(1);\n") + len("    ImGui::Columns(1);\n")
_block = _block[:_a] + "    ImGui::Columns(2);\n" + _block[_a:] + r'''    ImGui::NextColumn();
    {
        const int last = static_cast<int>(project->duration());
        const float half = ImGui::GetContentRegionAvail().x * 0.5f - ImGui::GetStyle().ItemSpacing.x;
        ImGui::PushItemWidth(half);
        bool changed = ImGui::DragInt("##export.from", &m_exportFrameIndexRange.first, 1.0f, 0,
            m_exportFrameIndexRange.second, "From: %d", ImGuiSliderFlags_AlwaysClamp);
        ImGui::SameLine();
        changed |= ImGui::DragInt("##export.to", &m_exportFrameIndexRange.second, 1.0f,
            m_exportFrameIndexRange.first, last, "To: %d", ImGuiSliderFlags_AlwaysClamp);
        ImGui::PopItemWidth();
        if (changed && m_plugin) {
            const nanoem_frame_index_t duration = m_exportFrameIndexRange.second - m_exportFrameIndexRange.first;
            Error error;
            m_plugin->setOption(NANOEM_APPLICATION_PLUGIN_ENCODER_OPTION_DURATION, duration, error);
            m_reloadLayout = true;
        }
        ImGui::TextUnformatted("FPS video:");
        ImGui::SameLine();
        ImGui::RadioButton("30 FPS", &s_nanoemVideoFps, 30);
        ImGui::SameLine();
        ImGui::RadioButton("60 FPS", &s_nanoemVideoFps, 60);
    }
    ImGui::Columns(1);
'''
_src = _src[:_i] + _block + _src[_j:]
with open(_cap, "w") as f:
    f.write(_src)

# 30 FPS: simulasi tetap 60 langkah/detik, yang disimpan setiap gambar kedua beserta audio 1/30 detik
_swap(_cap, "        const Project *project = stateController()->currentProject();\n        const IAudioPlayer *audioPlayer = project->audioPlayer();\n",
      "        const nanoem_frame_index_t divisor = 60 / s_nanoemVideoFps;\n"
      "        if (videoPTS % divisor != 0) {\n"
      "            setLastVideoPTS(videoPTS);\n"
      "            return true;\n"
      "        }\n"
      "        const Project *project = stateController()->currentProject();\n        const IAudioPlayer *audioPlayer = project->audioPlayer();\n")
_swap(_cap, "            ByteArray slice(bufferSize);\n            memcpy(slice.data(), samplesPtr->data() + offset, glm::min(rest, bufferSize));\n",
      "            ByteArray slice(bufferSize * divisor);\n            memcpy(slice.data(), samplesPtr->data() + offset, glm::min(rest, slice.size()));\n")
_swap(_cap, "encodeAudioFrame(nanoem_frame_index_t(videoPTS), slice", "encodeAudioFrame(nanoem_frame_index_t(videoPTS / divisor), slice")
_swap(_cap, "encodeVideoFrame(videoPTS, frameData.data()", "encodeVideoFrame(videoPTS / divisor, frameData.data()")
print("OK: From/To menetap; dialog ekspor punya From/To dan FPS")


# 35. Kurva tulang dan kamera: hitung halus (bukan titik terdekat) dan tiap jenis gerak memakai kurvanya sendiri
_bz = "emapp/src/BezierCurve.cc"
with open(_bz) as f:
    _src = f.read()
_i = _src.index("BezierCurve::value(nanoem_f32_t value) const NANOEM_DECL_NOEXCEPT\n{\n")
_j = _src.index("nanoem_frame_index_t\nBezierCurve::length()", _i)
_src = _src[:_i] + r'''BezierCurve::value(nanoem_f32_t value) const NANOEM_DECL_NOEXCEPT
{
    /* cari t yang posisi x-nya sama dengan value (x selalu naik), lalu kembalikan y */
    const Vector2 c0(m_c0), c1(m_c1);
    const nanoem_f32_t x = glm::clamp(value, 0.0f, 1.0f) * kP1.x;
    nanoem_f32_t low = 0.0f, high = 1.0f;
    for (int i = 0; i < 24; i++) {
        const nanoem_f32_t t = (low + high) * 0.5f, it = 1.0f - t;
        if (3.0f * it * it * t * c0.x + 3.0f * it * t * t * c1.x + t * t * t * kP1.x < x) {
            low = t;
        }
        else {
            high = t;
        }
    }
    const nanoem_f32_t t = (low + high) * 0.5f, it = 1.0f - t;
    return (3.0f * it * it * t * c0.y + 3.0f * it * t * t * c1.y + t * t * t * kP1.y) / kP1.y;
}

''' + _src[_j:]
with open(_bz, "w") as f:
    f.write(_src)

# cache lama hanya berkunci keyframe, jadi kurva pertama (mis. posisi X) dipakai juga oleh Y, Z, dan putaran.
# Sekarang hanya cache berdasarkan bentuk kurva + jarak frame yang dipakai.
for _p in ("emapp/src/Motion.cc", "emapp/src/PerspectiveCamera.cc"):
    _swap(_p, "    if (it != m_keyframeBezierCurves.end()) {\n", "    if (false && it != m_keyframeBezierCurves.end()) {\n")
    with open(_p) as f:
        _src = f.read()
    _line = "m_keyframeBezierCurves.insert(tinystl::make_pair(next, curve));\n"
    assert _src.count(_line) == 2, "Target cache kurva tidak cocok di " + _p
    with open(_p, "w") as f:
        f.write(_src.replace(_line, "/* tidak disimpan per keyframe */\n"))
print("OK: kurva tulang dan kamera diperbaiki")


# 36. Timeline ala Mine-imator (tahap 1): penggaris frame, baris objek berwarna, posisi panel tetap
_w = "emapp/src/internal/ImGuiWindow.cc"
_swap(_w, "static float s_nanoemZoom = 1.0f;", r'''/* geometri grid dari frame sebelumnya, dipakai penggaris */
static float s_mtOriginX = 0, s_mtStep = 0;
static unsigned s_mtStart = 0;

static ImU32
nanoemRowColor(int type)
{
    static const ImU32 colors[] = { IM_COL32(120, 200, 255, 255), IM_COL32(255, 205, 90, 255),
        IM_COL32(140, 225, 140, 255), IM_COL32(255, 140, 170, 255), IM_COL32(190, 160, 255, 255) };
    return colors[static_cast<unsigned>(type) % 5];
}

/* latar satu baris; tinggi dan warnanya sama di kolom nama dan di grid */
static void
nanoemRowBackground(int index, bool selected, float extent, float gap)
{
    const float top = ImGui::GetCursorScreenPos().y - gap * 0.5f, left = ImGui::GetWindowPos().x,
                right = left + ImGui::GetWindowWidth(), bottom = top + extent + gap;
    ImDrawList *draw = ImGui::GetWindowDrawList();
    draw->AddRectFilled(ImVec2(left, top), ImVec2(right, bottom),
        selected ? IM_COL32(70, 110, 190, 110) : (index % 2 ? IM_COL32(255, 255, 255, 14) : IM_COL32(0, 0, 0, 40)));
    draw->AddLine(ImVec2(left, bottom), ImVec2(right, bottom), IM_COL32(0, 0, 0, 160));
}

static float s_nanoemZoom = 1.0f;''')

# penggaris: ketuk atau geser untuk pindah frame
_swap(_w, "        const nanoem_f32_t tracksHeight = ImGui::GetContentRegionAvail().y - ImGui::GetFrameHeightWithSpacing() * 4;\n", r'''        {
            const float height = ImGui::GetTextLineHeight() * 1.6f, width = ImGui::GetContentRegionAvail().x;
            const ImVec2 pos = ImGui::GetCursorScreenPos(), end(pos.x + width, pos.y + height);
            ImGui::InvisibleButton("##timeline.ruler", ImVec2(width, height));
            ImDrawList *draw = ImGui::GetWindowDrawList();
            draw->AddRectFilled(pos, end, IM_COL32(24, 26, 32, 255));
            draw->AddText(ImVec2(pos.x + 6, pos.y + height * 0.2f), IM_COL32(170, 180, 200, 255), "Objek");
            const float left = pos.x + tracksWidth;
            if (s_mtStep > 0) {
                draw->PushClipRect(ImVec2(left, pos.y), end, true);
                unsigned every = 5;
                while (every * s_mtStep < ImGui::CalcTextSize("00000").x) {
                    every *= 2;
                }
                for (unsigned f = s_mtStart; s_mtOriginX + s_mtStep * (f - s_mtStart) < end.x; f++) {
                    const float x = s_mtOriginX + s_mtStep * (f - s_mtStart);
                    const bool major = f % every == 0;
                    draw->AddLine(ImVec2(x, end.y - height * (major ? 0.45f : 0.2f)), ImVec2(x, end.y),
                        IM_COL32(150, 150, 160, 255));
                    if (major) {
                        char label[16];
                        StringUtils::format(label, sizeof(label), "%u", f);
                        draw->AddText(ImVec2(x + 3, pos.y), IM_COL32(210, 210, 220, 255), label);
                    }
                }
                if (frameIndex >= s_mtStart) {
                    const float x = s_mtOriginX + s_mtStep * (frameIndex - s_mtStart), half = height * 0.28f;
                    draw->AddTriangleFilled(ImVec2(x - half, end.y - half * 1.4f), ImVec2(x + half, end.y - half * 1.4f),
                        ImVec2(x, end.y), IM_COL32(0, 255, 0, 255));
                }
                draw->PopClipRect();
                if (ImGui::IsItemActivated() && !project->isPlaying()) {
                    /* tampilan dikunci selama ditekan; geseran selanjutnya ditangani oleh grid */
                    s_nanoemScrub = true;
                    s_nanoemScrubStart = s_mtStart;
                    const float value = s_mtStart + (ImGui::GetIO().MousePos.x - s_mtOriginX) / s_mtStep + 0.5f;
                    const nanoem_frame_index_t target = value > 0 ? static_cast<nanoem_frame_index_t>(value) : 0;
                    s_nanoemScrubLast = target;
                    if (target != frameIndex) {
                        frameIndex = target;
                        frameIndexChanged = true;
                    }
                }
            }
        }
        const nanoem_f32_t tracksHeight = ImGui::GetContentRegionAvail().y - ImGui::GetFrameHeightWithSpacing() * 4;
''')

# kolom nama: jarak baris diperbesar, latar, indentasi, panah, label warna
_swap(_w, "    const Project::TrackList *allTracks = project->allTracks();\n    for (Project::TrackList::const_iterator it = allTracks->begin(), end = allTracks->end(); it != end; ++it) {\n        ITrack *track = *it;\n        tracks.push_back(track);\n",
      "    const float rowGap = ImGui::GetTextLineHeight() * 0.6f;\n"
      "    ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing, ImVec2(ImGui::GetStyle().ItemSpacing.x, rowGap));\n"
      "    const Project::TrackList *allTracks = project->allTracks();\n    for (Project::TrackList::const_iterator it = allTracks->begin(), end = allTracks->end(); it != end; ++it) {\n        ITrack *track = *it;\n        tracks.push_back(track);\n")
_swap(_w, "            drawTrack(track, i, activeModel, selectedTracks);\n",
      "            nanoemRowBackground(i, track->isSelected(), ImGui::GetTextLineHeight(), rowGap);\n"
      "            {\n"
      "                const ImVec2 pos = ImGui::GetCursorScreenPos();\n"
      "                const float indent = track->parent() ? ImGui::GetTextLineHeight() : 0.0f;\n"
      "                ImGui::GetWindowDrawList()->AddRectFilled(ImVec2(pos.x + indent, pos.y),\n"
      "                    ImVec2(pos.x + indent + 5, pos.y + ImGui::GetTextLineHeight()),\n"
      "                    nanoemRowColor(static_cast<int>(track->type())));\n"
      "                ImGui::SetCursorScreenPos(ImVec2(pos.x + indent + 10, pos.y));\n"
      "            }\n"
      "            drawTrack(track, i, activeModel, selectedTracks);\n")
_swap(_w, "        }\n    }\n    if (!selectedTracks.empty()) {\n", "        }\n    }\n    ImGui::PopStyleVar();\n    if (!selectedTracks.empty()) {\n")
_swap(_w, "        ImGui::TextUnformatted(icon);\n        ImGui::SameLine();\n",
      "        {\n"
      "            const float size = ImGui::GetTextLineHeight();\n"
      "            const ImU32 color = IM_COL32(220, 220, 230, 255);\n"
      "            if (track->isExpanded()) {\n"
      "                ImGui::GetWindowDrawList()->AddTriangleFilled(ImVec2(pos.x, pos.y + size * 0.3f),\n"
      "                    ImVec2(pos.x + size * 0.7f, pos.y + size * 0.3f), ImVec2(pos.x + size * 0.35f, pos.y + size * 0.75f), color);\n"
      "            }\n"
      "            else {\n"
      "                ImGui::GetWindowDrawList()->AddTriangleFilled(ImVec2(pos.x + size * 0.15f, pos.y + size * 0.15f),\n"
      "                    ImVec2(pos.x + size * 0.15f, pos.y + size * 0.85f), ImVec2(pos.x + size * 0.6f, pos.y + size * 0.5f), color);\n"
      "            }\n"
      "        }\n"
      "        ImGui::Dummy(ImVec2(iconWidth, ImGui::GetTextLineHeight()));\n"
      "        ImGui::SameLine();\n")
_swap(_w, "        ImGui::TextUnformatted(reinterpret_cast<const char *>(kFACircle));\n        ImGui::SameLine();\n", "")

# grid: baris yang sama tinggi, garis lebih bersih
_swap(_w, "    ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing, ImVec2(deviceScaleRatio, style.ItemSpacing.y));\n",
      "    const float rowGap = ImGui::GetTextLineHeight() * 0.6f;\n"
      "    ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing, ImVec2(deviceScaleRatio, rowGap));\n")
_swap(_w, "        else if (i % 5 == 0) {\n            color = IM_COL32(0x7f, 0x7f, 0x7f, 0xff);\n        }\n        else {\n            color = IM_COL32(0x4f, 0x4f, 0x4f, 0xff);\n        }\n",
      "        else if (i % 30 == 0) {\n            color = IM_COL32(0x70, 0x70, 0x80, 0xff);\n        }\n        else if (i % 5 == 0) {\n            color = IM_COL32(0x45, 0x45, 0x4f, 0xff);\n        }\n")
_swap(_w, "            ImVec2 offsetFrom = ImGui::GetCursorScreenPos(), offsetTo(offsetFrom);\n            offsetFrom.x = 0;\n            offsetTo.x = 0xffff;\n            draw->AddLine(offsetFrom, offsetTo, IM_COL32(0x4f, 0x4f, 0x4f, 0xff), lineWidth);\n            ImGui::SetCursorPosY(ImGui::GetCursorPosY() + margin);\n",
      "            ImGui::SetCursorPosY(ImGui::GetCursorPosY() + margin);\n"
      "            nanoemRowBackground(i, track->isSelected(), extent, rowGap);\n")
_swap(_w, "    ImGui::PopStyleVar(4);\n    const bool wasScrubbing = s_nanoemScrub;\n",
      "    ImGui::PopStyleVar(4);\n    s_mtOriginX = originX;\n    s_mtStep = step;\n    s_mtStart = startFrameIndex;\n    const bool wasScrubbing = s_nanoemScrub;\n")
print("OK: timeline tahap 1")


# 37. Timeline tahap 2: ketuk dua kali = keyframe baru, klik kanan = menu salin/potong/tempel/hapus
_w = "emapp/src/internal/ImGuiWindow.cc"
_swap(_w, "static float s_nanoemZoom = 1.0f;", r'''/* keyframe yang menunggu dibuat setelah pindah frame */
static int s_kfType = -1, s_kfWait = 0;
static const void *s_kfOpaque = nullptr;
static unsigned s_kfFrame = 0, s_menuFrame = 0;

static float s_nanoemZoom = 1.0f;''')

_swap(_w, "            ITrack *track = tracks[i];\n            ImGui::SetCursorPosY(ImGui::GetCursorPosY() + margin);\n            nanoemRowBackground(i, track->isSelected(), extent, rowGap);\n",
      "            ITrack *track = tracks[i];\n            ImGui::SetCursorPosY(ImGui::GetCursorPosY() + margin);\n"
      "            {\n"
      "                const float top = ImGui::GetCursorScreenPos().y - rowGap * 0.5f, y = ImGui::GetIO().MousePos.y;\n"
      "                if (y >= top && y < top + extent + rowGap) {\n"
      "                    touchedTrack = track;\n"
      "                }\n"
      "            }\n"
      "            nanoemRowBackground(i, track->isSelected(), extent, rowGap);\n")
_swap(_w, "    bool haveAnySelection = false, movingSelection = false;\n    ImGui::SetCursorPosY(ImGui::GetCursorPosY() - margin);\n",
      "    bool haveAnySelection = false, movingSelection = false;\n    ITrack *touchedTrack = nullptr;\n    ImGui::SetCursorPosY(ImGui::GetCursorPosY() - margin);\n")

_swap(_w, "    if ((!scrubbing && isMarkerWindowHovered && ImGui::IsMouseReleased(ImGuiMouseButton_Left)) || haveAnySelection) {\n", r'''    {
        const ImGuiIO &io = ImGui::GetIO();
        const float slop = extent * 0.6f;
        const bool released = ImGui::IsWindowHovered() && ImGui::IsMouseReleased(ImGuiMouseButton_Left) &&
            !m_draggingTimelineScrollBar && io.MouseDragMaxDistanceSqr[0] < slop * slop;
        const float position = (io.MousePos.x - originX) / step + startFrameIndex + 0.5f;
        const unsigned touchedFrame = position > 0 ? static_cast<unsigned>(position) : 0;
        static double lastTap = -1;
        static ImVec2 lastPos;
        if (released && !project->isPlaying()) {
            {
                const float dx = io.MousePos.x - lastPos.x, dy = io.MousePos.y - lastPos.y;
                if (ImGui::GetTime() - lastTap < 0.45 && dx * dx + dy * dy < extent * extent * 4 && touchedTrack &&
                    !haveAnySelection) {
                    const ITrack *constTrack = touchedTrack;
                    s_kfType = static_cast<int>(constTrack->type());
                    s_kfOpaque = constTrack->opaque();
                    s_kfFrame = touchedFrame;
                    s_kfWait = 60;
                    addLazyExecutionCommand(nanoem_new(LazySetFrameIndexCommand(touchedFrame)));
                    lastTap = -1;
                }
                else {
                    lastTap = ImGui::GetTime();
                    lastPos = io.MousePos;
                }
            }
        }
        /* klik kanan: buka menu di posisi kursor */
        if (ImGui::IsWindowHovered() && ImGui::IsMouseReleased(ImGuiMouseButton_Right) && !project->isPlaying()) {
            s_menuFrame = touchedFrame;
            ImGui::OpenPopup("##mt.menu");
        }
        /* buat keyframe setelah frame tujuan benar-benar aktif, dari pose di frame itu */
        if (s_kfType >= 0 && !project->isPlaying() && project->currentLocalFrameIndex() == s_kfFrame) {
            for (Project::TrackList::const_iterator it = tracks.begin(), end = tracks.end(); it != end; ++it) {
                ITrack *track = *it;
                const ITrack *constTrack = track;
                if (static_cast<int>(constTrack->type()) != s_kfType || constTrack->opaque() != s_kfOpaque) {
                    continue;
                }
                CommandRegistrator registrator(project);
                Model *model = project->activeModel();
                Motion::BoneFrameIndexSetMap bones;
                Motion::MorphFrameIndexSetMap morphs;
                Project::TrackList items;
                if (constTrack->type() == ITrack::kTypeModelLabel) {
                    items = track->children();
                }
                else {
                    items.push_back(track);
                }
                for (Project::TrackList::const_iterator it2 = items.begin(), end2 = items.end(); it2 != end2; ++it2) {
                    const ITrack *item = *it2;
                    if (item->type() == ITrack::kTypeModelBone) {
                        bones[static_cast<const nanoem_model_bone_t *>(item->opaque())].insert(s_kfFrame);
                    }
                    else if (item->type() == ITrack::kTypeModelMorph) {
                        morphs[static_cast<const nanoem_model_morph_t *>(item->opaque())].insert(s_kfFrame);
                    }
                }
                if (model && !bones.empty()) {
                    registrator.registerAddBoneKeyframesCommand(bones, model, project->resolveMotion(model));
                }
                if (model && !morphs.empty()) {
                    registrator.registerAddMorphKeyframesCommand(morphs, model, project->resolveMotion(model));
                }
                switch (constTrack->type()) {
                case ITrack::kTypeCamera:
                    registrator.registerAddCameraKeyframesCommandByCurrentLocalFrameIndex();
                    break;
                case ITrack::kTypeLight:
                    registrator.registerAddLightKeyframesCommandByCurrentLocalFrameIndex();
                    break;
                case ITrack::kTypeSelfShadow:
                    registrator.registerAddSelfShadowKeyframesCommandByCurrentLocalFrameIndex();
                    break;
                case ITrack::kTypeAccessory:
                    registrator.registerAddAccessoryKeyframesCommandByCurrentLocalFrameIndex(
                        static_cast<Accessory *>(track->opaque()));
                    break;
                case ITrack::kTypeModelRoot:
                    registrator.registerAddModelKeyframesCommandByCurrentLocalFrameIndex(
                        static_cast<Model *>(track->opaque()));
                    break;
                default:
                    break;
                }
                break;
            }
            s_kfType = -1;
        }
        else if (s_kfType >= 0 && --s_kfWait <= 0) {
            s_kfType = -1;
        }
        ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing, ImVec2(8, ImGui::GetTextLineHeight() * 0.8f));
        ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(16, 12));
        if (ImGui::BeginPopup("##mt.menu")) {
            const bool hasPicked = !project->isPlaying() && project->hasKeyframeSelection();
            Error error;
            ImGui::TextDisabled("Frame %u", s_menuFrame);
            if (ImGui::MenuItem("Salin          ", nullptr, false, hasPicked)) {
                project->copyAllSelectedKeyframes(error);
            }
            if (ImGui::MenuItem("Potong", nullptr, false, hasPicked)) {
                project->copyAllSelectedKeyframes(error);
                CommandRegistrator registrator(project);
                registrator.registerRemoveAllSelectedKeyframesCommand();
            }
            if (ImGui::MenuItem("Tempel", nullptr, false,
                    !project->isPlaying() && !project->isMotionClipboardEmpty())) {
                project->pasteAllSelectedKeyframes(s_menuFrame, error);
            }
            if (ImGui::MenuItem("Hapus", nullptr, false, hasPicked)) {
                CommandRegistrator registrator(project);
                registrator.registerRemoveAllSelectedKeyframesCommand();
            }
            error.notify(project->eventPublisher());
            ImGui::EndPopup();
        }
        ImGui::PopStyleVar(2);
    }
    if ((!scrubbing && isMarkerWindowHovered && ImGui::IsMouseReleased(ImGuiMouseButton_Left)) || haveAnySelection) {
''')
# klik kanan pada wajik memilih wajik itu dulu; klik kanan di area kosong mempertahankan seleksi
_swap(_w, "    else if (ImGui::IsItemActive() && ImGui::IsMouseDragging(ImGuiMouseButton_Left)) {\n        type = kRhombusReactionMoving;\n",
      "    else if (ImGui::IsItemHovered() && ImGui::IsMouseReleased(ImGuiMouseButton_Right)) {\n"
      "        type = kRhombusReactionClicked;\n"
      "    }\n"
      "    else if (ImGui::IsItemActive() && ImGui::IsMouseDragging(ImGuiMouseButton_Left)) {\n        type = kRhombusReactionMoving;\n")
print("OK: timeline tahap 2")


# 38. Timeline tahap 3: Timeline Audio jadi satu dengan timeline, di bawah baris objek dan sejajar dengan frame
_w = "emapp/src/internal/ImGuiWindow.cc"
_swap(_w, "static float s_mtOriginX = 0, s_mtStep = 0;\nstatic unsigned s_mtStart = 0;\n",
      "static float s_mtOriginX = 0, s_mtStep = 0;\nstatic unsigned s_mtStart = 0;\n"
      "namespace {\n"
      "static float tlPanelHeight();\n"
      "static int64_t tlDraw(Project *project, float labelWidth);\n"
      "} /* namespace anonymous */\n")
# zoom bisa diperkecil supaya audio terlihat lebih panjang; wajik tetap kelihatan
_swap(_w, "(s_nanoemZoom < 0.3f ? 0.3f : s_nanoemZoom)", "(s_nanoemZoom < 0.15f ? 0.15f : s_nanoemZoom)")
_swap(_w, "    radius = glm::min(radius, s_nanoemCellWidth * 0.5f);\n",
      "    radius = glm::max(glm::min(radius, s_nanoemCellWidth * 0.5f), 4.0f);\n")

# sisakan tempat di bawah baris objek, lalu gambar audio di sana
_swap(_w, "        const nanoem_f32_t tracksHeight = ImGui::GetContentRegionAvail().y - ImGui::GetFrameHeightWithSpacing() * 4;\n",
      "        const nanoem_f32_t tracksHeight = glm::max(\n"
      "            ImGui::GetContentRegionAvail().y - ImGui::GetFrameHeightWithSpacing() * 4 - tlPanelHeight(),\n"
      "            ImGui::GetFrameHeightWithSpacing() * 3);\n")
_swap(_w, "        drawAllMarkersPanel(ImVec2(ImGui::GetContentRegionAvail().x, tracksHeight), tracks, numVisibleMarkers, project);\n",
      "        drawAllMarkersPanel(ImVec2(ImGui::GetContentRegionAvail().x, tracksHeight), tracks, numVisibleMarkers, project);\n"
      "        const int64_t audioSeek = tlDraw(project, tracksWidth);\n"
      "        if (audioSeek >= 0) {\n"
      "            frameIndex = static_cast<nanoem_frame_index_t>(audioSeek);\n"
      "            frameIndexChanged = true;\n"
      "        }\n")
_swap(_w, "    const int64_t audioSeek = tlDraw(project);\n    if (audioSeek >= 0) {\n        addLazyExecutionCommand(nanoem_new(LazySetFrameIndexCommand(static_cast<nanoem_u32_t>(audioSeek))));\n    }\n", "")

with open(_w) as f:
    _src = f.read()
_i = _src.index("static int64_t tlDraw(Project *project)\n{\n")
_j = _src.index("} /* namespace anonymous */", _i)
_src = _src[:_i] + r'''static bool s_tlOpen = true;

static int tlLanes()
{
    int lanes = 2; /* selalu ada satu jalur kosong untuk tujuan geser */
    for (const TlClip &c : s_tl.clips) { lanes = std::max(lanes, c.track + 2); }
    return std::min(lanes, 4);
}

static float tlPanelHeight()
{
    const float row = ImGui::GetFrameHeightWithSpacing();
    return s_tlOpen ? row * 2 + tlLanes() * ImGui::GetFrameHeight() + ImGui::GetStyle().ItemSpacing.y : row;
}

static int64_t tlDraw(Project *project, float labelWidth)
{
    const bool playing = project->isPlaying();
    if (!playing) { tlSync(project); }
    int64_t seekTo = -1;
    const ImGuiIO &io = ImGui::GetIO();
    const uint32_t frame = project->currentLocalFrameIndex();
    const double head = frame / 30.0;
    bool changed = false;
    if (ImGui::Button(s_tlOpen ? "Audio [-]###tl.open" : "Audio [+]###tl.open")) { s_tlOpen = !s_tlOpen; }
    ImGui::SameLine();
    if (ImGui::Button("Zoom -")) { s_nanoemZoom = std::max(0.15f, s_nanoemZoom / 1.4f); }
    ImGui::SameLine();
    if (ImGui::Button("Zoom +")) { s_nanoemZoom = std::min(4.0f, s_nanoemZoom * 1.4f); }
    ImGui::SameLine();
    if (s_tl.a >= 0 && s_tl.b >= 0) {
        const int n = std::abs(s_tl.b - s_tl.a);
        ImGui::Text("A-B: %d frame (%.2f dtk)", n, n / 30.0);
    }
    else {
        ImGui::Text("%.2f dtk", head);
    }
    if (!s_tlOpen) { return seekTo; }

    if (ImGui::SmallButton("Marker")) {
        auto it = std::find(s_tl.markers.begin(), s_tl.markers.end(), frame);
        if (it == s_tl.markers.end()) { s_tl.markers.push_back(frame); } else { s_tl.markers.erase(it); }
        if (!s_tl.sources.empty()) { tlStore(true); }
    }
    ImGui::SameLine(); if (ImGui::SmallButton("A")) { s_tl.a = int(frame); }
    ImGui::SameLine(); if (ImGui::SmallButton("B")) { s_tl.b = int(frame); }
    ImGui::SameLine();
    if (ImGui::SmallButton("A-B>From/To") && s_tl.a >= 0 && s_tl.b >= 0 && s_tl.a != s_tl.b) {
        TimelineSegment segment(project->playingSegment());
        segment.m_from = std::min(s_tl.a, s_tl.b);
        segment.m_to = std::max(s_tl.a, s_tl.b);
        segment.m_enableFrom = segment.m_enableTo = true;
        project->setPlayingSegment(segment);
    }
    ImGui::SameLine(); if (ImGui::SmallButton("Potong") && !playing) { tlCut(head); changed = true; }
    ImGui::SameLine();
    if (ImGui::SmallButton("Hapus") && !playing && s_tl.selected >= 0 && s_tl.selected < int(s_tl.clips.size())) {
        s_tl.clips.erase(s_tl.clips.begin() + s_tl.selected);
        s_tl.selected = -1;
        changed = true;
    }
    ImGui::SameLine();
    if (ImGui::SmallButton(s_tl.append ? "Batal###tl.add" : "+Audio###tl.add") && !playing) {
        s_tl.append = !s_tl.append;
        if (s_tl.append) {
            project->eventPublisher()->publishQueryOpenSingleFileDialogEvent(
                IFileManager::kDialogTypeOpenAudioFile, BaseAudioPlayer::loadableExtensions());
        }
    }

    const int lanes = tlLanes();
    const float lane = ImGui::GetFrameHeight(), height = lane * lanes;
    const ImVec2 start = ImGui::GetCursorScreenPos();
    const float full = ImGui::GetContentRegionAvail().x, width = std::max(full - labelWidth, 50.0f);
    /* kolom kiri: nama jalur sekaligus volume */
    for (int t = 0; t < lanes; t++) {
        char id[16], format[16];
        snprintf(id, sizeof(id), "##tlv%d", t);
        snprintf(format, sizeof(format), "V%d  %%.2f", t + 1);
        ImGui::SetCursorScreenPos(ImVec2(start.x, start.y + t * lane));
        ImGui::PushItemWidth(labelWidth - 4);
        ImGui::DragFloat(id, &s_tl.volume[t], 0.01f, 0.0f, 1.5f, format);
        if (ImGui::IsItemDeactivatedAfterEdit() && !playing) { changed = true; }
        ImGui::PopItemWidth();
    }
    /* jalur audio memakai skala dan posisi frame yang sama dengan grid keyframe di atasnya */
    const ImVec2 origin(start.x + labelWidth, start.y), corner(origin.x + width, origin.y + height);
    ImGui::SetCursorScreenPos(origin);
    ImGui::InvisibleButton("##tlcanvas", ImVec2(width, height));
    const bool activated = ImGui::IsItemActivated(), active = ImGui::IsItemActive();
    if (ImGui::IsItemHovered()) { nanoemTimelineWheel(); }
    const double zoom = s_mtStep > 0 ? s_mtStep * 30.0 : 60.0, view = s_mtStart / 30.0;
    auto x = [&](double sec) { return s_mtOriginX + float((sec - view) * zoom); };
    const double mouse = view + (io.MousePos.x - s_mtOriginX) / zoom;
    const int mouseTrack = std::max(0, std::min(lanes - 1, int((io.MousePos.y - origin.y) / lane)));
    if (activated && !playing) {
        s_tl.selected = -1;
        s_tl.drag = 0;
        for (int i = int(s_tl.clips.size()) - 1; i >= 0; i--) {
            const TlClip &c = s_tl.clips[i];
            if (c.track == mouseTrack && io.MousePos.x >= x(c.start) && io.MousePos.x <= x(c.start + c.length)) {
                const float edge = std::min(24.0f, float(c.length * zoom) / 4);
                s_tl.selected = i;
                s_tl.drag = io.MousePos.x < x(c.start) + edge ? 3 : io.MousePos.x > x(c.start + c.length) - edge ? 4 : 2;
                s_tl.dragOffset = mouse - (s_tl.drag == 4 ? c.start + c.length : c.start);
                break;
            }
        }
        if (s_tl.selected < 0) {
            /* area kosong: pindah frame; tampilan dikunci dan geseran dilanjutkan oleh grid */
            const uint32_t target = uint32_t(std::max(0.0, mouse * 30 + 0.5));
            s_nanoemScrub = true;
            s_nanoemScrubStart = s_mtStart;
            s_nanoemScrubLast = target;
            if (target != frame) { seekTo = target; }
        }
    }
    else if (active && s_tl.drag > 1 && s_tl.selected >= 0 && s_tl.selected < int(s_tl.clips.size()) &&
        ImGui::IsMouseDragging(ImGuiMouseButton_Left)) {
        TlClip &c = s_tl.clips[s_tl.selected];
        double at = mouse - s_tl.dragOffset;
        /* menempel ke marker dan garis hijau */
        if (std::abs(at - head) * zoom < 10) { at = head; }
        for (uint32_t m : s_tl.markers) {
            if (std::abs(at - m / 30.0) * zoom < 10) { at = m / 30.0; }
        }
        const double total = tlSeconds(s_tl.sources[c.source]);
        if (s_tl.drag == 2) {
            c.start = std::max(0.0, at);
            c.track = mouseTrack;
        }
        else if (s_tl.drag == 3) {
            const double d = std::max(std::max(-c.in, -c.start), std::min(at - c.start, c.length - 0.05));
            c.start += d; c.in += d; c.length -= d;
        }
        else {
            c.length = std::max(0.05, std::min(at - c.start, total - c.in));
        }
    }
    if (ImGui::IsItemDeactivated()) {
        if (s_tl.drag > 1 && !playing) { changed = true; }
        s_tl.drag = 0;
    }

    ImDrawList *list = ImGui::GetWindowDrawList();
    list->PushClipRect(origin, corner, true);
    for (int t = 0; t < lanes; t++) {
        list->AddRectFilled(ImVec2(origin.x, origin.y + t * lane), ImVec2(corner.x, origin.y + (t + 1) * lane),
            t % 2 ? IM_COL32(40, 43, 50, 255) : IM_COL32(30, 32, 38, 255));
    }
    if (s_tl.a >= 0 && s_tl.b >= 0) {
        list->AddRectFilled(ImVec2(x(std::min(s_tl.a, s_tl.b) / 30.0), origin.y),
            ImVec2(x(std::max(s_tl.a, s_tl.b) / 30.0), corner.y), IM_COL32(80, 140, 255, 50));
    }
    static const ImU32 colors[4] = { IM_COL32(60, 150, 110, 255), IM_COL32(70, 120, 200, 255),
        IM_COL32(180, 110, 60, 255), IM_COL32(140, 90, 180, 255) };
    for (int i = 0; i < int(s_tl.clips.size()); i++) {
        const TlClip &c = s_tl.clips[i];
        const float top = origin.y + c.track * lane + 2, bottom = top + lane - 4, mid = (top + bottom) / 2;
        const float left = x(c.start), right = x(c.start + c.length);
        list->AddRectFilled(ImVec2(left, top), ImVec2(right, bottom), colors[c.track], 4);
        const std::vector<int16_t> &peaks = s_tl.sources[c.source].peaks;
        for (float px = std::max(left, origin.x); px < std::min(right, corner.x); px += 2) {
            const size_t p = size_t(std::max(0.0, (c.in + (px - left) / zoom) * s_tl.rate / 512));
            if (p < peaks.size()) {
                const float h = peaks[p] / 32768.0f * (bottom - top) * 0.5f;
                list->AddLine(ImVec2(px, mid - h), ImVec2(px, mid + h + 1), IM_COL32(255, 255, 255, 210));
            }
        }
        if (i == s_tl.selected) {
            list->AddRect(ImVec2(left, top), ImVec2(right, bottom), IM_COL32(255, 220, 60, 255), 4, 0, 3);
        }
    }
    for (uint32_t m : s_tl.markers) {
        list->AddLine(ImVec2(x(m / 30.0), origin.y), ImVec2(x(m / 30.0), corner.y), IM_COL32(255, 190, 40, 255), 2);
    }
    list->AddLine(ImVec2(x(head), origin.y), ImVec2(x(head), corner.y), IM_COL32(0, 255, 0, 255), 2);
    list->PopClipRect();
    ImGui::SetCursorScreenPos(ImVec2(start.x, corner.y + ImGui::GetStyle().ItemSpacing.y));
    if (changed && !playing && !s_tl.sources.empty()) {
        tlApply(project, true);
        seekTo = frame;
    }
    return seekTo;
}
''' + _src[_j:]
with open(_w, "w") as f:
    f.write(_src)
print("OK: timeline tahap 3")


# 39. Menu audio jadi satu baris yang bisa digeser; nilai ketikan (rotasi, posisi, dll.) tidak balik lagi
import re
_w = "emapp/src/internal/ImGuiWindow.cc"
with open(_w) as f:
    _src = f.read()

# penyebab nilai balik: perubahan PERTAMA hanya membuat "state" tanpa menerapkan angkanya.
# Saat digeser, frame berikutnya menutupinya; saat diketik hanya ada satu perubahan, jadi hilang.
_count = 0
_pos = 0
while True:
    _m = re.compile(r"\n([ \t]+)(m_\w+State) = nanoem_new\([^\n]*\);\n").search(_src, _pos)
    if not _m:
        break
    _pos = _m.end()
    _indent, _name = _m.group(1), _m.group(2)
    _start = _src.rfind("\nImGuiWindow::", 0, _m.start())
    _prev = re.findall(re.escape(_name) + r"->(setValue|deform)\((.*)\);\n", _src[_start:_m.start()])
    if _prev:
        _call = "%s%s->%s(%s);\n" % (_indent, _name, _prev[-1][0], _prev[-1][1])
        _src = _src[:_m.end()] + _call + _src[_m.end():]
        _pos += len(_call)
        _count += 1
assert _count >= 8, "Target nilai ketikan tidak cocok: %d" % _count

# satu baris menu
_i = _src.index("    const float row = ImGui::GetFrameHeightWithSpacing();\n    return s_tlOpen ?")
_j = _src.index("}\n", _i)
_src = _src[:_i] + ("    const float bar = ImGui::GetFrameHeightWithSpacing() + 10;\n"
    "    return s_tlOpen ? bar + tlLanes() * ImGui::GetFrameHeight() + ImGui::GetStyle().ItemSpacing.y : bar;\n") + _src[_j:]
_i = _src.index('    if (ImGui::Button(s_tlOpen ? "Audio [-]###tl.open"')
_j = _src.index("    const int lanes = tlLanes();\n    const float lane", _i)
_src = _src[:_i] + r'''    /* geser ke samping (atau scroll) untuk melihat tombol lain; geseran tidak dianggap ketukan */
    ImGui::PushStyleVar(ImGuiStyleVar_ScrollbarSize, 8.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(0, 0));
    ImGui::BeginChild("##tl.bar", ImVec2(0, ImGui::GetFrameHeight() + 10), false,
        ImGuiWindowFlags_HorizontalScrollbar | ImGuiWindowFlags_NoScrollWithMouse);
    {
        static bool dragging = false;
        const float slop = ImGui::GetFrameHeight() * 0.35f;
        if (ImGui::IsMouseClicked(ImGuiMouseButton_Left)) {
            dragging = ImGui::IsWindowHovered(ImGuiHoveredFlags_AllowWhenBlockedByActiveItem);
        }
        const bool moved = dragging && io.MouseDragMaxDistanceSqr[0] > slop * slop;
        if (moved && ImGui::IsMouseDown(ImGuiMouseButton_Left)) {
            ImGui::SetScrollX(ImGui::GetScrollX() - io.MouseDelta.x);
        }
        if (ImGui::IsWindowHovered(ImGuiHoveredFlags_AllowWhenBlockedByActiveItem) && io.MouseWheel != 0) {
            ImGui::SetScrollX(ImGui::GetScrollX() - io.MouseWheel * ImGui::GetFrameHeight() * 2);
        }
        auto button = [&](const char *label) {
            const bool pressed = ImGui::Button(label);
            ImGui::SameLine();
            return pressed && !moved;
        };
        if (button(s_tlOpen ? "Audio [-]###tl.open" : "Audio [+]###tl.open")) { s_tlOpen = !s_tlOpen; }
        if (button(s_tl.append ? "Batal###tl.add" : "+Audio###tl.add") && !playing) {
            s_tl.append = !s_tl.append;
            if (s_tl.append) {
                project->eventPublisher()->publishQueryOpenSingleFileDialogEvent(
                    IFileManager::kDialogTypeOpenAudioFile, BaseAudioPlayer::loadableExtensions());
            }
        }
        if (button("Potong") && !playing) { tlCut(head); changed = true; }
        if (button("Hapus") && !playing && s_tl.selected >= 0 && s_tl.selected < int(s_tl.clips.size())) {
            s_tl.clips.erase(s_tl.clips.begin() + s_tl.selected);
            s_tl.selected = -1;
            changed = true;
        }
        if (button("Marker")) {
            auto it = std::find(s_tl.markers.begin(), s_tl.markers.end(), frame);
            if (it == s_tl.markers.end()) { s_tl.markers.push_back(frame); } else { s_tl.markers.erase(it); }
            if (!s_tl.sources.empty()) { tlStore(true); }
        }
        if (button("A")) { s_tl.a = int(frame); }
        if (button("B")) { s_tl.b = int(frame); }
        if (button("A-B>From/To") && s_tl.a >= 0 && s_tl.b >= 0 && s_tl.a != s_tl.b) {
            TimelineSegment segment(project->playingSegment());
            segment.m_from = std::min(s_tl.a, s_tl.b);
            segment.m_to = std::max(s_tl.a, s_tl.b);
            segment.m_enableFrom = segment.m_enableTo = true;
            project->setPlayingSegment(segment);
        }
        if (button("Zoom -")) { s_nanoemZoom = std::max(0.15f, s_nanoemZoom / 1.4f); }
        if (button("Zoom +")) { s_nanoemZoom = std::min(4.0f, s_nanoemZoom * 1.4f); }
        if (s_tl.a >= 0 && s_tl.b >= 0) {
            const int n = std::abs(s_tl.b - s_tl.a);
            ImGui::Text("A-B: %d frame (%.2f dtk)", n, n / 30.0);
        }
        else {
            ImGui::Text("%.2f dtk", head);
        }
    }
    ImGui::EndChild();
    ImGui::PopStyleVar(2);
    if (!s_tlOpen) { return seekTo; }

''' + _src[_j:]
with open(_w, "w") as f:
    f.write(_src)
print("OK: menu audio satu baris; %d kolom nilai diperbaiki" % _count)


# 40. Menu keyframe (Copy/Paste/Cut ... Select/Scale) jadi satu baris yang bisa digeser; baris timeline lebih tinggi
_w = "emapp/src/internal/ImGuiWindow.cc"
_swap(_w, "bool\nImGuiWindow::handleButton(const char *label, nanoem_f32_t width, bool enabled)\n{\n",
      "static bool s_barDrag = false, s_barSwipe = false; /* menu geser: geseran tidak dianggap ketukan */\n\n"
      "bool\nImGuiWindow::handleButton(const char *label, nanoem_f32_t width, bool enabled)\n{\n")
_swap(_w, "        pressed = ImGui::Button(label, size);\n    }\n    else {\n        ImGui::PushStyleColor(ImGuiCol_Text, kColorTextDisabled);\n",
      "        pressed = ImGui::Button(label, size) && !s_barSwipe;\n    }\n    else {\n        ImGui::PushStyleColor(ImGuiCol_Text, kColorTextDisabled);\n")

with open(_w) as f:
    _src = f.read()

# susun ulang: semua bersebelahan, lebar otomatis
_i = _src.index('    if (handleButton(tr("nanoem.gui.keyframe.copy"), (ImGui::GetContentRegionAvail().x - padding) / 3.0f,')
_j = _src.index("ImGuiWindow::drawKeyframeSelectionPanel(Project *project, nanoem_f32_t padding)\n{", _i)
_k = _src.rindex("}\n\nvoid\n", _i, _j)
_body = _src[_i:_k]
_body = re.sub(r"\(ImGui::GetContentRegionAvail\(\)\.x - padding\) / [23]\.0f|ImGui::GetContentRegionAvail\(\)\.x - padding", "0", _body)
_a = _body.find("    if (padding > 0) {\n")
while _a >= 0:
    _b = _body.index("\n    }\n", _a) + len("\n    }\n")
    _body = _body[:_a] + ("    ImGui::SameLine();\n" if "Dummy(ImVec2(padding, 0));\n        ImGui::Dummy" in _body[_a:_b] else "") + _body[_b:]
    _a = _body.find("    if (padding > 0) {\n")
_src = _src[:_i] + _body + "    ImGui::SameLine();\n" + _src[_k:]

_i = _src.index("ImGuiWindow::drawKeyframeSelectionPanel(Project *project, nanoem_f32_t padding)\n{")
_j = _src.index("ImGuiWindow::drawViewport(Project *project", _i)
_sel = _src[_i:_j]
_a = _sel.index("    if (padding > 0) {\n")
_b = _sel.index("    if (Model *activeModel", _a)
_sel = _sel[:_a] + "    ImGui::PushItemWidth(ImGui::GetFrameHeight() * 6);\n" + _sel[_b:]
_sel = _sel.replace("    ImGui::PushItemWidth(-1);\n", "    ImGui::PushItemWidth(ImGui::GetFrameHeight() * 4);\n", 1)
_sel = _sel.replace("    ImGui::PushItemWidth((ImGui::GetContentRegionAvail().x - padding) / 2.0f);\n",
                    "    ImGui::PushItemWidth(ImGui::GetFrameHeight() * 4);\n", 1)
_sel = _sel.replace("    ImGui::PushItemWidth(ImGui::GetContentRegionAvail().x - padding);\n",
                    "    if (ImGui::IsItemActivated()) {\n        s_barDrag = false;\n    }\n"
                    "    ImGui::PushItemWidth(ImGui::GetFrameHeight() * 4);\n", 1)
_sel = _sel.replace("    ImGui::PopItemWidth();\n    ImGui::PopItemWidth();\n",
                    "    if (ImGui::IsItemActivated()) {\n        s_barDrag = false;\n    }\n"
                    "    ImGui::PopItemWidth();\n    ImGui::PopItemWidth();\n", 1)
_a = _sel.index("    if (padding > 0) {\n")
_b = _sel.index("    bool buttonEnabled", _a)
_sel = _sel[:_a] + "    ImGui::SameLine();\n" + _sel[_b:]
_sel = re.sub(r"\(ImGui::GetContentRegionAvail\(\)\.x - padding\) / 2\.0f|\(ImGui::GetContentRegionAvail\(\)\.x - padding\)", "0", _sel)
_a = _sel.index("    if (padding > 0) {\n")
_b = _sel.index("\n    }\n", _a) + len("\n    }\n")
_sel = _sel[:_a] + _sel[_b:]
_src = _src[:_i] + _sel + _src[_j:]
with open(_w, "w") as f:
    f.write(_src)

_swap(_w, "ImGui::GetContentRegionAvail().y - ImGui::GetFrameHeightWithSpacing() * 4 - tlPanelHeight(),\n",
      "ImGui::GetContentRegionAvail().y - ImGui::GetFrameHeightWithSpacing() - 12 - tlPanelHeight(),\n")
with open(_w) as f:
    _src = f.read()
_i = _src.index("        const nanoem_f32_t keyframeActionPanelWidth = kTimelineKeyframeActionPanelWidth * devicePixelRatio;\n")
_j = _src.index("        drawKeyframeSelectionPanel(project, padding);\n", _i) + len("        drawKeyframeSelectionPanel(project, padding);\n")
_src = _src[:_i] + r'''        ImGui::PushStyleVar(ImGuiStyleVar_ScrollbarSize, 8.0f);
        ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(0, 0));
        ImGui::BeginChild("##keyframe.bar", ImVec2(0, ImGui::GetFrameHeight() + 10), false,
            ImGuiWindowFlags_HorizontalScrollbar | ImGuiWindowFlags_NoScrollWithMouse);
        {
            const ImGuiIO &io = ImGui::GetIO();
            const float slop = ImGui::GetFrameHeight() * 0.35f;
            const bool hovered = ImGui::IsWindowHovered(ImGuiHoveredFlags_AllowWhenBlockedByActiveItem);
            if (ImGui::IsMouseClicked(ImGuiMouseButton_Left)) {
                s_barDrag = hovered;
            }
            s_barSwipe = s_barDrag && io.MouseDragMaxDistanceSqr[0] > slop * slop;
            if (s_barSwipe && ImGui::IsMouseDown(ImGuiMouseButton_Left)) {
                ImGui::SetScrollX(ImGui::GetScrollX() - io.MouseDelta.x);
            }
            if (hovered && io.MouseWheel != 0) {
                ImGui::SetScrollX(ImGui::GetScrollX() - io.MouseWheel * ImGui::GetFrameHeight() * 2);
            }
            drawKeyframeActionPanel(project, 0);
            drawKeyframeSelectionPanel(project, 0);
            s_barSwipe = false;
        }
        ImGui::EndChild();
        ImGui::PopStyleVar(2);
''' + _src[_j:]
with open(_w, "w") as f:
    f.write(_src)
# From/To seleksi: terapkan saat dilepas setelah digeser (sebelumnya nilai geseran hilang)
for _n in ("from", "to"):
    with open(_w) as f:
        _src = f.read()
    _a = _src.index('    if (handleDragScalarN("##timeline.select.range.%s"' % _n)
    _b = _src.index("        project->setSelectionSegment(segment);\n", _a)
    _part = _src[_a:_b].replace('    if (handleDragScalarN(', '    handleDragScalarN(', 1).replace(
        '"%u" , ', '"%u", ').replace(" &&\n        ImGui::IsItemDeactivatedAfterEdit()) {\n",
        ";\n    if (ImGui::IsItemDeactivatedAfterEdit()) {\n")
    with open(_w, "w") as f:
        f.write(_src[:_a] + _part + _src[_b:])
print("OK: menu keyframe satu baris")


# 41. Import audio: MP3/M4A/AAC, dan WAV besar (24/32-bit, float, >48 kHz) diubah dulu ke WAV 16-bit.
#     Konversi dialirkan per potongan ke /sdcard/NanoEM/audio, jadi hampir tidak memakai RAM.
_decoder = r'''
/* ---- konversi audio ke WAV 16-bit (dipakai dialog "buka audio") ---- */
#include <media/NdkMediaExtractor.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <cstdio>
#include <cstring>
#include <cstdint>
#include <vector>

namespace nanoem_audio {
static const uint64_t kMaxBytes = 256ULL * 1024 * 1024; /* kira-kira 23 menit stereo 48 kHz */

struct Writer {
    FILE *f = nullptr;
    uint32_t channels = 0, rate = 0, outChannels = 0, step = 1;
    uint64_t bytes = 0, frame = 0;
    std::vector<int16_t> buf;
    bool setup(uint32_t c, uint32_t r)
    {
        if (!c || !r) { return false; }
        channels = c;
        outChannels = c > 2 ? 2 : c;
        step = r >= 176400 ? 4 : r >= 88200 ? 2 : 1;
        rate = r / step;
        return true;
    }
    /* bits: 8, 16, 24, 32 (integer) atau float 32 */
    bool push(const uint8_t *p, size_t size, uint32_t bits, bool isFloat)
    {
        const size_t width = bits / 8, align = width * channels;
        if (!align) { return false; }
        buf.clear();
        for (size_t at = 0; at + align <= size; at += align, frame++) {
            if (frame % step) { continue; }
            for (uint32_t c = 0; c < outChannels; c++) {
                const uint8_t *q = p + at + c * width;
                int v;
                if (isFloat) {
                    float s;
                    memcpy(&s, q, 4);
                    v = s >= 1.0f ? 32767 : s <= -1.0f ? -32768 : s == s ? int(s * 32767.0f) : 0;
                }
                else if (width == 1) { v = (int(q[0]) - 128) * 256; }
                else { v = int16_t(q[width - 2] | (q[width - 1] << 8)); }
                buf.push_back(int16_t(v));
            }
        }
        bytes += buf.size() * 2;
        return bytes <= kMaxBytes && fwrite(buf.data(), 2, buf.size(), f) == buf.size();
    }
    bool finish()
    {
        uint8_t h[44];
        auto put = [&h](int at, uint32_t v, int n) { for (int i = 0; i < n; i++) { h[at + i] = uint8_t(v >> (8 * i)); } };
        memcpy(h, "RIFF", 4); put(4, uint32_t(36 + bytes), 4); memcpy(h + 8, "WAVEfmt ", 8);
        put(16, 16, 4); put(20, 1, 2); put(22, outChannels, 2); put(24, rate, 4);
        put(28, rate * outChannels * 2, 4); put(32, outChannels * 2, 2); put(34, 16, 2);
        memcpy(h + 36, "data", 4); put(40, uint32_t(bytes), 4);
        return bytes > 0 && fseek(f, 0, SEEK_SET) == 0 && fwrite(h, 1, 44, f) == 44;
    }
};

static uint32_t le(const uint8_t *p, int n)
{
    uint32_t v = 0;
    for (int i = 0; i < n; i++) { v |= uint32_t(p[i]) << (8 * i); }
    return v;
}

static bool fromWav(FILE *in, Writer &out)
{
    uint8_t h[12], c[8], fmt[40] = {};
    if (fread(h, 1, 12, in) != 12 || memcmp(h, "RIFF", 4) || memcmp(h + 8, "WAVE", 4)) { return false; }
    uint32_t format = 0, bits = 0;
    while (fread(c, 1, 8, in) == 8) {
        uint32_t size = le(c + 4, 4);
        if (!memcmp(c, "fmt ", 4)) {
            const uint32_t n = size < sizeof(fmt) ? size : sizeof(fmt);
            if (size < 16 || fread(fmt, 1, n, in) != n) { return false; }
            format = le(fmt, 2);
            if (format == 0xFFFE && n >= 26) { format = le(fmt + 24, 2); }
            bits = le(fmt + 14, 2);
            if (!out.setup(le(fmt + 2, 2), le(fmt + 4, 4))) { return false; }
            fseek(in, long(size - n + (size & 1)), SEEK_CUR);
        }
        else if (!memcmp(c, "data", 4)) {
            const bool isFloat = format == 3 && bits == 32;
            if (!isFloat && (format != 1 || (bits != 8 && bits != 16 && bits != 24 && bits != 32))) { return false; }
            const size_t align = size_t(bits / 8) * out.channels;
            if (!align || align > 65536) { return false; }
            std::vector<uint8_t> chunk(align * 4096);
            while (size > 0) {
                const size_t want = size < chunk.size() ? size : chunk.size();
                const size_t got = fread(chunk.data(), 1, want, in);
                if (got == 0) { break; }
                if (!out.push(chunk.data(), got, bits, isFloat)) { return false; }
                size -= uint32_t(got);
            }
            return true;
        }
        else {
            fseek(in, long(size + (size & 1)), SEEK_CUR);
        }
    }
    return false;
}

static bool fromCompressed(const char *path, Writer &out)
{
    const int fd = open(path, O_RDONLY);
    if (fd < 0) { return false; }
    struct stat st;
    AMediaExtractor *ex = AMediaExtractor_new();
    AMediaCodec *codec = nullptr;
    bool ok = false;
    if (fstat(fd, &st) == 0 && AMediaExtractor_setDataSourceFd(ex, fd, 0, st.st_size) == AMEDIA_OK) {
        for (size_t i = 0; i < AMediaExtractor_getTrackCount(ex) && !codec; i++) {
            AMediaFormat *format = AMediaExtractor_getTrackFormat(ex, i);
            const char *mime = nullptr;
            if (AMediaFormat_getString(format, "mime", &mime) && !strncmp(mime, "audio/", 6)) {
                codec = AMediaCodec_createDecoderByType(mime);
                if (codec && (AMediaCodec_configure(codec, format, nullptr, nullptr, 0) != AMEDIA_OK ||
                        AMediaCodec_start(codec) != AMEDIA_OK)) {
                    AMediaCodec_delete(codec);
                    codec = nullptr;
                }
                if (codec) { AMediaExtractor_selectTrack(ex, i); }
            }
            AMediaFormat_delete(format);
        }
    }
    if (codec) {
        bool inputDone = false, failed = false, done = false;
        int32_t encoding = 2; /* 2 = 16-bit, 4 = float */
        for (int idle = 0; !done && !failed && idle < 500;) {
            if (!inputDone) {
                const ssize_t in = AMediaCodec_dequeueInputBuffer(codec, 5000);
                if (in >= 0) {
                    size_t capacity = 0;
                    uint8_t *data = AMediaCodec_getInputBuffer(codec, in, &capacity);
                    const ssize_t n = AMediaExtractor_readSampleData(ex, data, capacity);
                    inputDone = n < 0;
                    AMediaCodec_queueInputBuffer(codec, in, 0, inputDone ? 0 : n,
                        inputDone ? 0 : AMediaExtractor_getSampleTime(ex),
                        inputDone ? AMEDIACODEC_BUFFER_FLAG_END_OF_STREAM : 0);
                    if (!inputDone) { AMediaExtractor_advance(ex); }
                }
            }
            AMediaCodecBufferInfo info;
            const ssize_t o = AMediaCodec_dequeueOutputBuffer(codec, &info, 10000);
            if (o >= 0) {
                idle = 0;
                if (info.size > 0) {
                    if (!out.channels) {
                        AMediaFormat *format = AMediaCodec_getOutputFormat(codec);
                        int32_t c = 0, r = 0;
                        AMediaFormat_getInt32(format, "channel-count", &c);
                        AMediaFormat_getInt32(format, "sample-rate", &r);
                        AMediaFormat_getInt32(format, "pcm-encoding", &encoding);
                        AMediaFormat_delete(format);
                        failed = !out.setup(uint32_t(c), uint32_t(r));
                    }
                    size_t capacity = 0;
                    const uint8_t *data = AMediaCodec_getOutputBuffer(codec, o, &capacity);
                    if (!failed) {
                        failed = !out.push(data + info.offset, info.size, encoding == 4 ? 32 : 16, encoding == 4);
                    }
                }
                done = (info.flags & AMEDIACODEC_BUFFER_FLAG_END_OF_STREAM) != 0;
                AMediaCodec_releaseOutputBuffer(codec, o, false);
            }
            else {
                idle++;
            }
        }
        ok = done && !failed;
        AMediaCodec_stop(codec);
        AMediaCodec_delete(codec);
    }
    AMediaExtractor_delete(ex);
    close(fd);
    return ok;
}
} /* namespace nanoem_audio */

extern "C" __attribute__((visibility("default"))) int nanoemAudioToWav(const char *source, const char *dest)
{
    using namespace nanoem_audio;
    FILE *in = fopen(source, "rb");
    if (!in) { return 0; }
    uint8_t head[4] = {};
    const bool isWav = fread(head, 1, 4, in) == 4 && !memcmp(head, "RIFF", 4);
    rewind(in);
    Writer out;
    out.f = fopen(dest, "wb");
    bool ok = false;
    if (out.f) {
        const uint8_t zero[44] = {};
        ok = fwrite(zero, 1, 44, out.f) == 44 && (isWav ? fromWav(in, out) : fromCompressed(source, out)) && out.finish();
        ok = fclose(out.f) == 0 && ok;
        if (!ok) { remove(dest); }
    }
    fclose(in);
    return ok ? 1 : 0;
}
'''
with open("emapp/plugins/mp4/mp4.cc", "a") as f:
    f.write(_decoder)

_found = [p for p in glob.glob("emapp/src/**/*.cc", recursive=True) if 'nanoem_log_line("MODEL", pickedPath.c_str());' in _rd(p)]
assert len(_found) == 1, "Dialog file Android tidak ditemukan"
_fb = _found[0]
_one(_fb, 'const std::string allowed = std::string(";") + g_nanoemDialogExt + ";";',
    'std::string allowed = std::string(";") + g_nanoemDialogExt + ";";\n'
    '                if (g_nanoemDialogType == static_cast<int>(IFileManager::kDialogTypeOpenAudioFile)) {\n'
    '                    allowed += "mp3;m4a;aac;";\n'
    '                }')
_one(_fb, 'const URI fileURI(URI::createFromFilePath(pickedPath.c_str()));', r'''if (pickedType == static_cast<int>(IFileManager::kDialogTypeOpenAudioFile)) {
                void *lib = dlopen("libplugin_mp4.so", RTLD_NOW);
                if (!lib) { lib = dlopen("plugin_mp4.so", RTLD_NOW); }
                typedef int (*Convert)(const char *, const char *);
                const Convert convert = lib ? reinterpret_cast<Convert>(dlsym(lib, "nanoemAudioToWav")) : nullptr;
                const size_t slash = pickedPath.find_last_of('/');
                std::string name = pickedPath.substr(slash + 1);
                const size_t dot = name.find_last_of('.');
                std::string ext = dot == std::string::npos ? "" : name.substr(dot + 1);
                for (size_t i = 0; i < ext.size(); i++) { ext[i] = static_cast<char>(::tolower(static_cast<unsigned char>(ext[i]))); }
                bool needed = ext != "wav";
                if (!needed) {
                    /* WAV PCM 16-bit mono/stereo sampai 48 kHz dipakai langsung */
                    unsigned char h[36] = {};
                    if (FILE *f = fopen(pickedPath.c_str(), "rb")) {
                        const size_t n = fread(h, 1, sizeof(h), f);
                        fclose(f);
                        needed = n == sizeof(h) && !memcmp(h + 12, "fmt ", 4) &&
                            (h[20] != 1 || h[34] != 16 || h[22] > 2 || (h[24] | (h[25] << 8) | (h[26] << 16)) > 48000);
                    }
                }
                if (needed && convert) {
                    ::mkdir("/sdcard/NanoEM/audio", 0775);
                    const std::string cached = "/sdcard/NanoEM/audio/" + name.substr(0, dot) + "_" + ext + "_16bit.wav";
                    nanoem_log_line("AUDIO_CONVERT", pickedPath.c_str());
                    if (convert(pickedPath.c_str(), cached.c_str())) { pickedPath = cached; }
                    else { nanoem_log_line("AUDIO_CONVERT_ERR", pickedPath.c_str()); }
                }
                else if (needed) {
                    nanoem_log_line("AUDIO_CONVERT_ERR", "konverter tidak bisa dimuat");
                }
            }
            const URI fileURI(URI::createFromFilePath(pickedPath.c_str()));''')
_wr(_fb, '#include <dlfcn.h>\n#include <sys/stat.h>\n' + _rd(_fb))
print("OK: import MP3/M4A/AAC dan WAV besar terpasang")


# 42. Physics lebih teliti: langkah internal maksimal 1/120 detik dan iterasi solver minimal 20,
#     supaya rok/jubah tidak mudah ditembus kaki/tangan (beban physics jadi lebih berat).
import re

def _split_args(text):
    args, depth, last = [], 0, 0
    for i, ch in enumerate(text):
        depth += (ch in "([{") - (ch in ")]}")
        if ch == "," and depth == 0:
            args.append(text[last:i].strip())
            last = i + 1
    args.append(text[last:].strip())
    return args

def _finer(m):
    indent, obj, op, args = m.group(1), m.group(2), m.group(3), _split_args(m.group(4))
    fixed = args[2] if len(args) > 2 else "btScalar(1.0 / 60.0)"
    return ("%s%s%sgetSolverInfo().m_numIterations = btMax(%s%sgetSolverInfo().m_numIterations, 20);\n"
            "%s%s%sstepSimulation(%s, 16, btMin(btScalar(%s), btScalar(1.0 / 120.0)));"
            % (indent, obj, op, obj, op, indent, obj, op, args[0], fixed))

_call = re.compile(r"^([ \t]*)([\w>.\-]+?)(->|\.)stepSimulation\(([^;]*)\);", re.M)
_patched = []
for _p in glob.glob("**/*.c*", recursive=True):
    if "bullet" in os.path.dirname(_p).lower() or not _p.endswith((".cc", ".cpp")):
        continue
    _s = _rd(_p)
    # hanya file yang memakai Bullet langsung; Model.cc/Project.cc memanggil pembungkus PhysicsEngine
    if "btBulletDynamicsCommon" not in _s and "btDiscreteDynamicsWorld" not in _s:
        continue
    _new, _n = _call.subn(_finer, _s)
    if _n:
        _wr(_p, _new)
        _patched.append("%s (%d)" % (_p, _n))
print("OK: physics lebih teliti di " + ", ".join(_patched) if _patched
      else "PERINGATAN: stepSimulation tidak ditemukan, physics TIDAK diubah")

# Anti tembus: rigid body yang mengikuti tulang (badan, kaki, tangan) ditebalkan 10%,
# supaya rok/jubah terdorong lebih jauh dari permukaan badan. Ubah 1.10f untuk menyetel.
_pb = "nanoem/ext/physics_bullet.cc"
_s = _rd(_pb)
_old = "        const btVector3 size(toVector3(nanoemModelRigidBodyGetShapeSize(value)));\n"
_thick = ("        btVector3 size(toVector3(nanoemModelRigidBodyGetShapeSize(value)));\n"
          "        if (nanoemModelRigidBodyGetTransformType(value) == NANOEM_MODEL_RIGID_BODY_TRANSFORM_TYPE_FROM_BONE_TO_SIMULATION) {\n"
          "            size.setX(size.x() * 1.10f);\n"
          "            size.setZ(size.z() * 1.10f);\n"
          "        }\n")
if _s.count(_old) == 1:
    _wr(_pb, _s.replace(_old, _thick))
    print("OK: badan ditebalkan 10% untuk anti tembus")
else:
    print("PERINGATAN: createShape tidak cocok, badan TIDAK ditebalkan")



# Perbaikan crash SIGSEGV saat memuat WAV: data disalin 12 byte melewati ujung buffer.
# Panjang hasil tetap sama (kunci timeline lama tidak berubah), kekurangannya diisi nol.
_bap = "emapp/src/BaseAudioPlayer.cc"
_old = "            succeeded = loadAllLinearPCMSamples(sampleDataPtr, sampleDataSize + sizeof(WAVHeader), error);\n"
_new = """            ByteArray samples(sampleDataSize + sizeof(WAVHeader));
            memset(samples.data(), 0, samples.size());
            const nanoem_rsize_t available = bytes.data() + bytes.size() - sampleDataPtr;
            memcpy(samples.data(), sampleDataPtr, glm::min(available, nanoem_rsize_t(samples.size())));
            succeeded = loadAllLinearPCMSamples(samples.data(), samples.size(), error);
"""
with open(_bap) as f:
    _s = f.read()
assert _s.count(_old) == 1, "Target perbaikan crash audio tidak cocok"
with open(_bap, "w") as f:
    f.write(_s.replace(_old, _new))
print("OK: crash saat memuat WAV diperbaiki")


# Perbaikan From/To: angka ketikan yang di luar batas dijepit, tidak lagi lolos atau tertukar.
_w = "emapp/src/internal/ImGuiWindow.cc"
_swap(_w, "        segment.m_enableFrom = true;\n        project->setPlayingSegment(segment);\n        s_startEdited = false;\n",
      "        segment.m_enableFrom = true;\n"
      "        const nanoem_frame_index_t length = project->duration();\n"
      "        segment.m_from = glm::min(segment.m_from, segment.m_enableTo ? glm::min(segment.m_to, length) : length);\n"
      "        segment.m_to = glm::max(segment.m_to, segment.m_from);\n"
      "        project->setPlayingSegment(segment);\n        s_startEdited = false;\n")
_swap(_w, "        segment.m_enableTo = true;\n        project->setPlayingSegment(segment);\n        s_endEdited = false;\n",
      "        segment.m_enableTo = true;\n"
      "        segment.m_to = glm::min(glm::max(segment.m_to, segment.m_enableFrom ? segment.m_from : 0), project->duration());\n"
      "        segment.m_from = glm::min(segment.m_from, segment.m_to);\n"
      "        project->setPlayingSegment(segment);\n        s_endEdited = false;\n")
print("OK: From/To dijepit ke batas")

# Area From/To ala Mine-imator: tahan klik kanan di penggaris "Objek" lalu geser.
# Klik kanan tanpa geser di penggaris menghapus area.
_swap(_w, "static bool s_nanoemScrub = false;\n",
      "static bool s_nanoemScrub = false;\n"
      "static bool s_rangeDrag = false, s_rangeMoved = false, s_rangeBlockMenu = false;\n"
      "static nanoem_u32_t s_rangeAnchor = 0;\n")

# logika dan gambar di penggaris
_swap(_w, '                draw->PushClipRect(ImVec2(left, pos.y), end, true);\n', r'''                draw->PushClipRect(ImVec2(left, pos.y), end, true);
                {
                    const ImGuiIO &io = ImGui::GetIO();
                    const float value = s_mtStart + (io.MousePos.x - s_mtOriginX) / s_mtStep + 0.5f;
                    const nanoem_frame_index_t length = project->duration();
                    const nanoem_frame_index_t under =
                        value > 0 ? glm::min(static_cast<nanoem_frame_index_t>(value), length) : 0;
                    s_rangeBlockMenu = false;
                    if (!s_rangeDrag && !project->isPlaying() && ImGui::IsItemHovered() && io.MousePos.x >= left &&
                        ImGui::IsMouseClicked(ImGuiMouseButton_Right)) {
                        s_rangeDrag = true;
                        s_rangeMoved = false;
                        s_rangeAnchor = under;
                        s_nanoemScrubStart = s_mtStart;
                    }
                    if (s_rangeDrag) {
                        s_rangeBlockMenu = true;
                        s_rangeMoved = s_rangeMoved || under != s_rangeAnchor;
                        TimelineSegment range(project->playingSegment());
                        if (s_rangeMoved) {
                            range.m_from = glm::min(under, s_rangeAnchor);
                            range.m_to = glm::max(under, s_rangeAnchor);
                            range.m_enableFrom = range.m_enableTo = true;
                            project->setPlayingSegment(range);
                        }
                        /* tampilan ikut bergeser kalau kursor sampai di tepi, mentok di akhir project */
                        if (io.MousePos.x > end.x - s_mtStep * 2 && under < length) {
                            s_nanoemScrubStart++;
                        }
                        else if (io.MousePos.x < left + s_mtStep * 2 && s_nanoemScrubStart > 0) {
                            s_nanoemScrubStart--;
                        }
                        if (!ImGui::IsMouseDown(ImGuiMouseButton_Right) || project->isPlaying()) {
                            /* tanpa geser, atau panjangnya nol: hapus area */
                            if (!s_rangeMoved || under == s_rangeAnchor) {
                                range.m_from = 0;
                                range.m_to = length;
                                range.m_enableFrom = range.m_enableTo = false;
                                project->setPlayingSegment(range);
                            }
                            s_rangeDrag = false;
                        }
                    }
                    const TimelineSegment shown(project->playingSegment());
                    if (shown.m_enableFrom || shown.m_enableTo) {
                        const float a = s_mtOriginX + s_mtStep * (float(shown.frameIndexFrom()) - s_mtStart),
                                    b = s_mtOriginX + s_mtStep * (float(shown.frameIndexTo(length)) - s_mtStart);
                        draw->AddRectFilled(ImVec2(a, pos.y), ImVec2(b, end.y), IM_COL32(80, 140, 255, 110));
                        draw->AddLine(ImVec2(a, pos.y), ImVec2(a, end.y), IM_COL32(140, 190, 255, 255), 3);
                        draw->AddLine(ImVec2(b, pos.y), ImVec2(b, end.y), IM_COL32(140, 190, 255, 255), 3);
                    }
                }
''')

# tampilan grid dikunci selama area digeser
_swap(_w, "    if (s_nanoemScrub) {\n        startFrameIndex = s_nanoemScrubStart;\n",
      "    if (s_nanoemScrub || s_rangeDrag) {\n        startFrameIndex = s_nanoemScrubStart;\n")
# area juga terlihat di baris keyframe
_swap(_w, "    s_mtStart = startFrameIndex;\n    const bool wasScrubbing = s_nanoemScrub;\n", r'''    s_mtStart = startFrameIndex;
    {
        const TimelineSegment shown(project->playingSegment());
        if (shown.m_enableFrom || shown.m_enableTo) {
            const float a = originX + step * (float(shown.frameIndexFrom()) - startFrameIndex),
                        b = originX + step * (float(shown.frameIndexTo(project->duration())) - startFrameIndex),
                        top = ImGui::GetWindowPos().y, bottom = top + ImGui::GetWindowHeight();
            ImDrawList *area = ImGui::GetWindowDrawList();
            area->AddRectFilled(ImVec2(a, top), ImVec2(b, bottom), IM_COL32(80, 140, 255, 40));
            area->AddLine(ImVec2(a, top), ImVec2(a, bottom), IM_COL32(140, 190, 255, 200), 2);
            area->AddLine(ImVec2(b, top), ImVec2(b, bottom), IM_COL32(140, 190, 255, 200), 2);
        }
    }
    const bool wasScrubbing = s_nanoemScrub;
''')
# menu keyframe tidak ikut terbuka saat geseran area dilepas di atas grid
_swap(_w, "        if (ImGui::IsWindowHovered() && ImGui::IsMouseReleased(ImGuiMouseButton_Right) && !project->isPlaying()) {\n",
      "        if (ImGui::IsWindowHovered() && ImGui::IsMouseReleased(ImGuiMouseButton_Right) && !project->isPlaying() &&\n"
      "            !s_rangeBlockMenu) {\n")
print("OK: area From/To di penggaris timeline")

#!/usr/bin/env python3
import glob

# 1. Patch sapp/main.cc: dladdr + /sdcard/NanoEM + Multi-Touch Isolated Virtual Mouse + Gear Menu
with open("sapp/main.cc", "r") as f:
    content = f.read()

content = content.replace(
    '#include "whereami.h"',
    '#include "whereami.h"\n#include <dlfcn.h>\n#include <cstring>\n#include <cmath>\n#include <sys/stat.h>\nextern "C" {\n  extern int g_nanoemTouchMode, g_nanoemDragButton, g_nanoemGearOpen;\n  extern float g_nanoemCursorX, g_nanoemCursorY, g_nanoemGearX, g_nanoemGearY, g_nanoemSensitivity, g_nanoemOpacity;\n  extern int g_nanoemBtnVis[7];\n  extern int g_nanoemModShift, g_nanoemModCtrl;\n  void nanoem_save_layout_json(void);\n  void nanoem_load_layout_json(void);\n}'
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
    BTN_CTRL = 6
};
struct BtnRect { float x, y, w, h; };
static const BtnRect kOrbitRects[7] = {
    {0.03f, 0.56f, 0.10f, 0.15f},
    {0.14f, 0.56f, 0.10f, 0.15f},
    {0.03f, 0.73f, 0.21f, 0.13f},
    {0.90f, 0.34f, 0.075f, 0.12f},
    {0.90f, 0.48f, 0.075f, 0.12f},
    {0.03f, 0.41f, 0.10f, 0.12f},
    {0.14f, 0.41f, 0.10f, 0.12f}
};

struct IsolatedVM {
    uint32_t viewportId = 0;
    bool viewportActive = false;
    bool viewportMoved = false;
    float lastX = 0.0f, lastY = 0.0f, startX = 0.0f, startY = 0.0f;
    uint32_t gearId = 0;
    bool gearDragging = false;
    float gearStartX = 0.0f, gearStartY = 0.0f, gearTravel = 0.0f;
    int btnOwner[7] = {-1,-1,-1,-1,-1,-1,-1};
    bool btnHeld[7] = {false,false,false,false,false,false,false};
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
    for (int i = 0; i < 7; i++) {
        if (!g_nanoemBtnVis[i]) continue;
        const BtnRect &r = kOrbitRects[i];
        if (fx >= r.x && fx <= r.x + r.w && fy >= r.y && fy <= r.y + r.h) return i;
    }
    return -1;
}

static bool hitGear(float fx, float fy, float aspect) {
    const float gx = g_nanoemGearX, gy = g_nanoemGearY;
    const float dx = (fx - gx) * aspect, dy = (fy - gy);
    return (dx * dx + dy * dy) <= (0.042f * 0.042f);
}

static void releaseHeldMouse(sapp::MainWindow *window) {
    if (g_vm.heldMouse != SAPP_MOUSEBUTTON_INVALID) {
        const Vector2SI32 pos = (g_nanoemTouchMode == 1) ? vmCursorPos() : vmLogical(g_vm.lastX, g_vm.lastY);
        window->handleMouseUp(pos, g_vm.heldMouse, currentMods());
        g_vm.heldMouse = SAPP_MOUSEBUTTON_INVALID;
    }
    g_vm.cursorDragActive = false;
    g_vm.releaseIn = 0;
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
    if (g_vm.btnHeld[BTN_SCROLL_UP])   window->handleMouseScroll( 0.4f, currentMods());
    if (g_vm.btnHeld[BTN_SCROLL_DOWN]) window->handleMouseScroll(-0.4f, currentMods());
}

static void onButtonDown(sapp::MainWindow *window, int btn, int pid) {
    g_vm.btnOwner[btn] = pid;
    g_vm.btnHeld[btn] = true;
    const Vector2SI32 pos = (g_nanoemTouchMode == 1) ? vmCursorPos() : vmLogical(g_vm.lastX, g_vm.lastY);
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
    if (btn == BTN_SHIFT) { g_nanoemModShift = (g_vm.btnHeld[BTN_SHIFT] ? 1 : 0); return; }
    if (btn == BTN_CTRL)  { g_nanoemModCtrl  = (g_vm.btnHeld[BTN_CTRL]  ? 1 : 0); return; }
    if (btn == BTN_LMB || btn == BTN_RMB || btn == BTN_MMB) {
        releaseHeldMouse(window);
    }
}

static void vmTouch(sapp::MainWindow *window, const sapp_event *event) {
    const float fw = (float)event->framebuffer_width, fh = (float)event->framebuffer_height;
    const float aspect = fh > 0.0f ? (fw / fh) : 1.77f;
    const bool cursorMode = (g_nanoemTouchMode == 1);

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
            if (g_nanoemGearOpen && fx > 0.66f && fy < 0.72f) {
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
                if (!cursorMode && g_vm.heldMouse == SAPP_MOUSEBUTTON_INVALID) {
                    sapp_mousebutton mb = g_nanoemDragButton == 1 ? SAPP_MOUSEBUTTON_RIGHT : g_nanoemDragButton == 2 ? SAPP_MOUSEBUTTON_MIDDLE : SAPP_MOUSEBUTTON_LEFT;
                    pressHeldMouse(window, vmLogical(tp.pos_x, tp.pos_y), mb);
                } else if (cursorMode && (g_vm.frame - g_vm.tapFrame) < 20) {
                    sapp_mousebutton mb = g_nanoemDragButton == 1 ? SAPP_MOUSEBUTTON_RIGHT : g_nanoemDragButton == 2 ? SAPP_MOUSEBUTTON_MIDDLE : SAPP_MOUSEBUTTON_LEFT;
                    pressHeldMouse(window, vmCursorPos(), mb);
                    g_vm.cursorDragActive = true;
                }
            }
        } else if (event->type == SAPP_EVENTTYPE_TOUCHES_MOVED) {
            if (g_vm.gearDragging && tp.identifier == g_vm.gearId) {
                const float dx = tp.pos_x - g_vm.gearStartX, dy = tp.pos_y - g_vm.gearStartY;
                g_vm.gearTravel += std::fabs(dx) + std::fabs(dy);
                g_nanoemGearX = std::fmin(std::fmax(tp.pos_x / fw, 0.05f), 0.95f);
                g_nanoemGearY = std::fmin(std::fmax(tp.pos_y / fh, 0.06f), 0.94f);
                continue;
            }
            if (g_vm.viewportActive && tp.identifier == g_vm.viewportId) {
                const float dx = tp.pos_x - g_vm.lastX;
                const float dy = tp.pos_y - g_vm.lastY;
                g_vm.lastX = tp.pos_x;
                g_vm.lastY = tp.pos_y;
                if (std::hypot(tp.pos_x - g_vm.startX, tp.pos_y - g_vm.startY) > 10.0f) g_vm.viewportMoved = true;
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
                if (g_vm.gearTravel < 18.0f && event->type == SAPP_EVENTTYPE_TOUCHES_ENDED) {
                    g_nanoemGearOpen = 1 - g_nanoemGearOpen;
                }
                continue;
            }
            for (int b = 0; b < 7; b++) {
                if (g_vm.btnOwner[b] == pid) onButtonUp(window, b, pid);
            }
            if (g_vm.viewportActive && tp.identifier == g_vm.viewportId) {
                g_vm.viewportActive = false;
                const bool isTap = event->type == SAPP_EVENTTYPE_TOUCHES_ENDED && !g_vm.viewportMoved && (g_vm.frame - g_vm.startFrame) < 20;
                if (cursorMode && isTap && !g_vm.cursorDragActive && g_vm.heldMouse == SAPP_MOUSEBUTTON_INVALID) {
                    pressHeldMouse(window, vmCursorPos(), SAPP_MOUSEBUTTON_LEFT);
                    g_vm.releaseIn = 3;
                    g_vm.tapFrame = g_vm.frame;
                } else if (g_vm.cursorDragActive || (!cursorMode && g_vm.heldMouse != SAPP_MOUSEBUTTON_INVALID)) {
                    const bool anyBtn = g_vm.btnHeld[BTN_LMB] || g_vm.btnHeld[BTN_RMB] || g_vm.btnHeld[BTN_MMB];
                    if (!anyBtn) g_vm.releaseIn = 3;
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
    '                if (func && func("glDispatchCompute")) {'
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

# 5. ImGui Gear Menu + Orbit Layout buttons + Cursor + Save/Load JSON
targets = [p for p in glob.glob("emapp/src/**/*.cc", recursive=True) if "ImGui::NewFrame();" in open(p).read() and "ImGui::Render();" in open(p).read()]
assert targets, "File ImGui::Render() tidak ditemukan!"
path = targets[0]
with open(path, "r") as f:
    ui = f.read()

overlay = r"""{
    const ImVec2 size = ImGui::GetIO().DisplaySize;
    ImDrawList *list = ImGui::GetForegroundDrawList();
    const ImU32 alpha = (ImU32)(g_nanoemOpacity * 255.0f);
    struct HudBtn { const char *label; float x, y, w, h; int idx; };
    const HudBtn hud[7] = {
        {"LMB", 0.03f, 0.56f, 0.10f, 0.15f, 0},
        {"RMB", 0.14f, 0.56f, 0.10f, 0.15f, 1},
        {"MMB", 0.03f, 0.73f, 0.21f, 0.13f, 2},
        {"UP",  0.90f, 0.34f, 0.075f, 0.12f, 3},
        {"DN",  0.90f, 0.48f, 0.075f, 0.12f, 4},
        {"SHF", 0.03f, 0.41f, 0.10f, 0.12f, 5},
        {"CTL", 0.14f, 0.41f, 0.10f, 0.12f, 6}
    };
    for (int i = 0; i < 7; i++) {
        if (!g_nanoemBtnVis[i]) continue;
        const bool active = (i == 5 && g_nanoemModShift) || (i == 6 && g_nanoemModCtrl);
        const ImVec2 p0(size.x * hud[i].x, size.y * hud[i].y);
        const ImVec2 p1(size.x * (hud[i].x + hud[i].w), size.y * (hud[i].y + hud[i].h));
        const ImVec2 ts = ImGui::CalcTextSize(hud[i].label);
        list->AddRectFilled(p0, p1, active ? IM_COL32(60, 140, 255, alpha) : IM_COL32(18, 22, 30, (ImU32)(alpha * 0.85f)), 8.0f);
        list->AddRect(p0, p1, IM_COL32(255, 255, 255, alpha), 8.0f, 0, 1.5f);
        list->AddText(ImVec2((p0.x + p1.x - ts.x) * 0.5f, (p0.y + p1.y - ts.y) * 0.5f), IM_COL32(255, 255, 255, 255), hud[i].label);
    }
    const ImVec2 gc(size.x * g_nanoemGearX, size.y * g_nanoemGearY);
    list->AddCircleFilled(gc, 26.0f, IM_COL32(24, 28, 36, 230));
    list->AddCircle(gc, 26.0f, IM_COL32(255, 210, 70, 255), 0, 2.0f);
    const ImVec2 gs = ImGui::CalcTextSize("CFG");
    list->AddText(ImVec2(gc.x - gs.x * 0.5f, gc.y - gs.y * 0.5f), IM_COL32(255, 230, 130, 255), "CFG");
    if (g_nanoemGearOpen) {
        ImGui::SetNextWindowPos(ImVec2(size.x * 0.67f, size.y * 0.08f), ImGuiCond_Always);
        ImGui::SetNextWindowSize(ImVec2(size.x * 0.30f, size.y * 0.60f), ImGuiCond_Always);
        if (ImGui::Begin("Winlator Input Layout", nullptr, ImGuiWindowFlags_NoCollapse | ImGuiWindowFlags_NoResize | ImGuiWindowFlags_NoSavedSettings)) {
            bool cur = (g_nanoemTouchMode == 1);
            if (ImGui::Checkbox("Mode Kursor (Virtual)", &cur)) g_nanoemTouchMode = cur ? 1 : 0;
            ImGui::SliderFloat("Sensitivitas", &g_nanoemSensitivity, 0.4f, 2.5f);
            ImGui::SliderFloat("Opasitas HUD", &g_nanoemOpacity, 0.25f, 1.0f);
            const char *names[7] = {"LMB", "RMB", "MMB", "Scroll Up", "Scroll Down", "Shift", "Ctrl"};
            for (int i = 0; i < 7; i++) {
                bool v = g_nanoemBtnVis[i] != 0;
                if (ImGui::Checkbox(names[i], &v)) g_nanoemBtnVis[i] = v ? 1 : 0;
            }
            if (ImGui::Button("Simpan JSON")) nanoem_save_layout_json();
            ImGui::SameLine();
            if (ImGui::Button("Reset Orbit")) {
                g_nanoemTouchMode = 1; g_nanoemSensitivity = 1.2f; g_nanoemOpacity = 0.85f;
                int defVis[7] = {1,1,1,1,1,0,0};
                for (int i = 0; i < 7; i++) g_nanoemBtnVis[i] = defVis[i];
            }
        }
        ImGui::End();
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
  int g_n

#!/usr/bin/env python3
# Tambahan untuk patch_android.py: perbaikan crash audio, batas From/To, area From/To,
# dan preset kurva kamera ala Mine-imator.
# Jalankan dari folder root source nanoem, SETELAH patch_android.py.
# Kalau ada satu target yang tidak cocok, tidak ada file yang diubah.
import sys

_files = {}


def _read(path):
    if path not in _files:
        with open(path, encoding="utf-8", errors="surrogateescape") as f:
            _files[path] = f.read()
    return _files[path]


def _swap(path, old, new):
    src = _read(path)
    if new in src:
        return  # sudah terpasang
    if src.count(old) != 1:
        sys.exit("GAGAL: target tidak cocok di %s, tidak ada file yang diubah:\n%s" % (path, old))
    _files[path] = src.replace(old, new)


# Perbaikan crash SIGSEGV saat memuat WAV: data disalin 12 byte melewati ujung buffer.
_bap = "emapp/src/BaseAudioPlayer.cc"
_old = "            succeeded = loadAllLinearPCMSamples(sampleDataPtr, sampleDataSize + sizeof(WAVHeader), error);\n"
_new = """            ByteArray samples(sampleDataSize + sizeof(WAVHeader));
            memset(samples.data(), 0, samples.size());
            const nanoem_rsize_t available = bytes.data() + bytes.size() - sampleDataPtr;
            memcpy(samples.data(), sampleDataPtr, glm::min(available, nanoem_rsize_t(samples.size())));
            succeeded = loadAllLinearPCMSamples(samples.data(), samples.size(), error);
"""
_swap(_bap, _old, _new)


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


# Preset kurva kamera ala Mine-imator di dialog Interpolation Curve.
# Rumus disalin dari Mine-imator (scripts/ease/ease.gml). Kurva VMD cuma satu bezier, jadi preset
# diterapkan sebagai keyframe kamera per frame di antara dua keyframe (satu langkah Undo).
_cd = "emapp/src/internal/imgui/CameraKeyframeInterpolationCurveGraphDialog.cc"

_swap(_cd, '#include "emapp/ICamera.h"\n', r'''#include "emapp/ICamera.h"
#include "emapp/Project.h"
#include "emapp/StringUtils.h"
#include "emapp/command/BaseCameraKeyframeCommand.h"

#include "../../CommandMessage.inl"

#include <math.h>
''')

_swap(_cd, 'const char *const CameraKeyframeInterpolationCurveGraphDialog::kIdentifier = "dialog.interpolation.camera";\n',
r'''namespace {

/* 0..2 = tambahan di luar rumus ease; 3 + jenis * 10 + rumus = ease in / out / in-out */
enum { kPresetNone = -1, kPresetLinear, kPresetInstant, kPresetFlicker, kPresetEase, kPresetMax = kPresetEase + 30 };
static int s_preset = kPresetNone; /* kPresetNone = bezier manual seperti aslinya */
static int s_flickerFrames = 5;

static double
bounceOut(double x)
{
    if (x < (1 / 2.75)) {
        return 7.5625 * x * x;
    }
    else if (x < (2 / 2.75)) {
        return 7.5625 * (x - (1.5 / 2.75)) * (x - (1.5 / 2.75)) + 0.75;
    }
    else if (x < (2.5 / 2.75)) {
        return 7.5625 * (x - (2.25 / 2.75)) * (x - (2.25 / 2.75)) + 0.9375;
    }
    return 7.5625 * (x - (2.625 / 2.75)) * (x - (2.625 / 2.75)) + 0.984375;
}

static double
presetValue(int preset, double x)
{
    const double pi = 3.14159265358979323846;
    if (x <= 0) {
        return 0;
    }
    if (x >= 1) {
        return 1;
    }
    if (preset == kPresetLinear) {
        return x;
    }
    if (preset == kPresetInstant || preset == kPresetFlicker) {
        return 0;
    }
    const int mode = (preset - kPresetEase) / 10, function = (preset - kPresetEase) % 10;
    const double x2 = x * 2, m = x - 1;
    switch (function) {
    case 0: /* quad */
        if (mode == 0) { return x * x; }
        if (mode == 1) { return -x * (x - 2); }
        if (x2 < 1) { return 0.5 * x2 * x2; }
        return -0.5 * ((x2 - 1) * (x2 - 3) - 1);
    case 1: /* cubic */
        if (mode == 0) { return x * x * x; }
        if (mode == 1) { return m * m * m + 1; }
        if (x2 < 1) { return 0.5 * x2 * x2 * x2; }
        return 0.5 * ((x2 - 2) * (x2 - 2) * (x2 - 2) + 2);
    case 2: /* quart */
        if (mode == 0) { return x * x * x * x; }
        if (mode == 1) { return -(m * m * m * m - 1); }
        if (x2 < 1) { return 0.5 * x2 * x2 * x2 * x2; }
        return -0.5 * ((x2 - 2) * (x2 - 2) * (x2 - 2) * (x2 - 2) - 2);
    case 3: /* quint */
        if (mode == 0) { return x * x * x * x * x; }
        if (mode == 1) { return m * m * m * m * m + 1; }
        if (x2 < 1) { return 0.5 * x2 * x2 * x2 * x2 * x2; }
        return 0.5 * ((x2 - 2) * (x2 - 2) * (x2 - 2) * (x2 - 2) * (x2 - 2) + 2);
    case 4: /* sine */
        if (mode == 0) { return -cos(x * (pi / 2)) + 1; }
        if (mode == 1) { return sin(x * (pi / 2)); }
        return -0.5 * (cos(pi * x) - 1);
    case 5: /* expo */
        if (mode == 0) { return pow(2.0, 10 * (x - 1)); }
        if (mode == 1) { return -pow(2.0, -10 * x) + 1; }
        if (x2 < 1) { return 0.5 * pow(2.0, 10 * (x2 - 1)); }
        return 0.5 * (-pow(2.0, -10 * (x2 - 1)) + 2);
    case 6: /* circ */
        if (mode == 0) { return -(sqrt(1 - x * x) - 1); }
        if (mode == 1) { return sqrt(1 - m * m); }
        if (x2 < 1) { return -0.5 * (sqrt(1 - x2 * x2) - 1); }
        return 0.5 * (sqrt(glm::max(0.0, 1 - (x2 - 2) * (x2 - 2))) + 1);
    case 7: { /* elastic */
        const double p = mode == 2 ? 0.3 * 1.5 : 0.3, s = p / (2 * pi) * asin(1.0);
        if (mode == 0) { return -(pow(2.0, 10 * (x - 1)) * sin(((x - 1) - s) * (2 * pi) / p)); }
        if (mode == 1) { return pow(2.0, -10 * x) * sin((x - s) * (2 * pi) / p) + 1; }
        if (x2 < 1) { return -0.5 * (pow(2.0, 10 * (x2 - 1)) * sin(((x2 - 1) - s) * (2 * pi) / p)); }
        return pow(2.0, -10 * (x2 - 1)) * sin(((x2 - 1) - s) * (2 * pi) / p) * 0.5 + 1;
    }
    case 8: { /* back */
        const double s = 1.70158, io = s * 1.525;
        if (mode == 0) { return x * x * ((s + 1) * x - s); }
        if (mode == 1) { return m * m * ((s + 1) * m + s) + 1; }
        if (x2 < 1) { return 0.5 * (x2 * x2 * ((io + 1) * x2 - io)); }
        return 0.5 * ((x2 - 2) * (x2 - 2) * ((io + 1) * (x2 - 2) + io) + 2);
    }
    default: /* bounce */
        if (mode == 0) { return 1 - bounceOut(1 - x); }
        if (mode == 1) { return bounceOut(x); }
        if (x < 0.5) { return (1 - bounceOut(1 - x * 2)) * 0.5; }
        return bounceOut(x * 2 - 1) * 0.5 + 0.5;
    }
}

/* nilai preset pada frame ke-`offset` dari keyframe awal, panjang segmen `length` frame */
static double
presetAt(int preset, nanoem_frame_index_t offset, nanoem_frame_index_t length)
{
    if (offset >= length) {
        return 1;
    }
    if (preset == kPresetFlicker) {
        return (offset / glm::max(s_flickerFrames, 1)) % 2 ? 1 : 0;
    }
    return presetValue(preset, offset / double(length));
}

static const char *
presetName(int preset)
{
    static const char *const kFunctions[] = { "Quad", "Cubic", "Quart", "Quint", "Sine", "Expo", "Circ", "Elastic",
        "Back", "Bounce" };
    static const char *const kModes[] = { "Ease in", "Ease out", "Ease in & out" };
    static char name[64];
    switch (preset) {
    case kPresetNone:
        return "Bezier (manual)";
    case kPresetLinear:
        return "Linear";
    case kPresetInstant:
        return "Instant";
    case kPresetFlicker:
        return "Flicker (tambahan)";
    default:
        StringUtils::format(name, sizeof(name), "%s: %s", kModes[(preset - kPresetEase) / 10],
            kFunctions[(preset - kPresetEase) % 10]);
        return name;
    }
}

struct Segment {
    const nanoem_motion_camera_keyframe_t *from = nullptr, *to = nullptr;
    nanoem_frame_index_t start = 0, end = 0;
};

static bool
followsModel(const nanoem_motion_camera_keyframe_t *keyframe, Project *project)
{
    String name;
    if (const nanoem_motion_outside_parent_t *parent = nanoemMotionCameraKeyframeGetOutsideParent(keyframe)) {
        StringUtils::getUtf8String(
            nanoemMotionOutsideParentGetTargetObjectName(parent), project->unicodeStringFactory(), name);
    }
    return !name.empty();
}

/* keyframe awal = terakhir yang <= frame sekarang, akhir = pertama yang > frame sekarang.
   Mengembalikan nullptr kalau preset bisa diterapkan, selain itu alasannya. */
static const char *
findSegment(Project *project, Segment &segment)
{
    const nanoem_frame_index_t current = project->currentLocalFrameIndex();
    nanoem_rsize_t count = 0;
    nanoem_motion_camera_keyframe_t *const *keyframes =
        nanoemMotionGetAllCameraKeyframeObjects(project->cameraMotion()->data(), &count);
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_frame_index_t index = nanoemMotionKeyframeObjectGetFrameIndex(
            nanoemMotionCameraKeyframeGetKeyframeObject(keyframes[i]));
        if (index <= current && (!segment.from || index > segment.start)) {
            segment.from = keyframes[i];
            segment.start = index;
        }
        else if (index > current && (!segment.to || index < segment.end)) {
            segment.to = keyframes[i];
            segment.end = index;
        }
    }
    if (project->isPlaying()) {
        return "Hentikan Play dulu";
    }
    if (!segment.from || !segment.to) {
        return "Taruh garis hijau di antara dua keyframe kamera";
    }
    if (segment.end - segment.start < 2) {
        return "Keyframe terlalu rapat (sudah diterapkan? Undo dulu)";
    }
    if (followsModel(segment.from, project) || followsModel(segment.to, project)) {
        return "Kamera menempel ke model: preset belum didukung";
    }
    return nullptr;
}

class BakeCameraKeyframeCommand : public command::BaseCameraKeyframeCommand {
public:
    static undo_command_t *
    create(Project *project, const Segment &segment, int preset)
    {
        CameraKeyframeList keyframes;
        const nanoem_frame_index_t length = segment.end - segment.start;
        const bool smooth = preset != kPresetInstant && preset != kPresetFlicker;
        /* kurva yang praktis linear tetapi tidak dibuang saat disimpan; penanda "interpolasi antar frame" */
        const Vector4U8 marker(20, 21, 107, 107);
        if (smooth) {
            CameraKeyframe last(segment.end);
            last.m_updated = true;
            assignBlend(last.m_state.second, segment.to, segment.to, 0);
            last.m_state.first = last.m_state.second;
            last.m_state.first.m_parameter.m_value[NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_LOOKAT_X] = marker;
            keyframes.push_back(last);
        }
        for (nanoem_frame_index_t offset = preset == kPresetInstant ? length - 1 : 1; offset < length; offset++) {
            CameraKeyframe keyframe(segment.start + offset);
            assignBlend(keyframe.m_state.first, segment.from, segment.to, presetAt(preset, offset, length));
            if (smooth) {
                keyframe.m_state.first
                    .m_parameter.m_value[NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_LOOKAT_X] = marker;
            }
            keyframes.push_back(keyframe);
        }
        BakeCameraKeyframeCommand *command = nanoem_new(
            BakeCameraKeyframeCommand(keyframes, project->globalCamera(), project->cameraMotion()));
        return command->createCommand();
    }

    void undo(Error &error) NANOEM_DECL_OVERRIDE { removeKeyframe(error); }
    void redo(Error &error) NANOEM_DECL_OVERRIDE { addKeyframe(error); }
    const char *name() const NANOEM_DECL_NOEXCEPT NANOEM_DECL_OVERRIDE { return "BakeCameraKeyframeCommand"; }

private:
    BakeCameraKeyframeCommand(const CameraKeyframeList &keyframes, const ICamera *camera, Motion *motion)
        : BaseCameraKeyframeCommand(keyframes, camera, motion)
    {
    }

    /* State disimpan dalam satuan kamera: jarak bertanda kebalikan dari isi keyframe, fov dalam radian */
    static void
    assignBlend(CameraKeyframe::State &state, const nanoem_motion_camera_keyframe_t *a,
        const nanoem_motion_camera_keyframe_t *b, double t)
    {
        const nanoem_f32_t w = nanoem_f32_t(t);
        const Vector4 lookAtA(glm::make_vec4(nanoemMotionCameraKeyframeGetLookAt(a))),
            lookAtB(glm::make_vec4(nanoemMotionCameraKeyframeGetLookAt(b))),
            angleA(glm::make_vec4(nanoemMotionCameraKeyframeGetAngle(a))),
            angleB(glm::make_vec4(nanoemMotionCameraKeyframeGetAngle(b)));
        const nanoem_f32_t distanceA = nanoemMotionCameraKeyframeGetDistance(a),
                           distanceB = nanoemMotionCameraKeyframeGetDistance(b),
                           fovA = nanoem_f32_t(nanoemMotionCameraKeyframeGetFov(a)),
                           fovB = nanoem_f32_t(nanoemMotionCameraKeyframeGetFov(b));
        state.m_lookAt = lookAtA + (lookAtB - lookAtA) * w;
        state.m_angle = angleA + (angleB - angleA) * w;
        state.m_distance = -(distanceA + (distanceB - distanceA) * w);
        state.m_fov = glm::radians(glm::clamp(fovA + (fovB - fovA) * w, 1.0f, 179.0f));
        state.m_perspective = nanoemMotionCameraKeyframeIsPerspectiveView(a) != 0;
        for (int i = 0; i < int(BX_COUNTOF(state.m_parameter.m_value)); i++) {
            state.m_parameter.m_value[i] = Vector4U8(20, 20, 107, 107);
        }
    }

    void
    read(const void *messagePtr) NANOEM_DECL_OVERRIDE
    {
        readMessage(static_cast<const Nanoem__Application__Command *>(messagePtr)->redo_add_camera_keyframe, false);
    }
    void
    write(void *messagePtr) NANOEM_DECL_OVERRIDE
    {
        writeMessage(messagePtr, NANOEM__APPLICATION__COMMAND__TYPE_REDO_ADD_CAMERA_KEYFRAME);
    }
    void
    release(void *messagePtr) NANOEM_DECL_OVERRIDE
    {
        releaseMessage(static_cast<Nanoem__Application__Command *>(messagePtr)->redo_add_camera_keyframe);
    }
};

/* kurva kecil: nilai -0.35 .. 1.35 supaya lonjakan Back/Elastic kelihatan */
static void
drawPresetCurve(ImDrawList *list, int preset, const ImVec2 &from, const ImVec2 &size, float low, float high,
    nanoem_frame_index_t length, float thickness, ImU32 color)
{
    ImVec2 points[129];
    for (int i = 0; i <= 128; i++) {
        double x = i / 128.0, y;
        if (preset == kPresetNone) { /* ikon bezier */
            const double u = 1 - x;
            x = 3 * u * u * x * 1.0 + x * x * x;
            const double t = i / 128.0;
            y = 3 * (1 - t) * t * t + t * t * t;
        }
        else if (preset == kPresetFlicker) {
            y = presetAt(preset, nanoem_frame_index_t(x * length), length);
        }
        else if (preset == kPresetInstant) {
            y = i < 128 ? 0 : 1;
        }
        else {
            y = presetValue(preset, x);
        }
        points[i] = ImVec2(from.x + float(x) * size.x, from.y + size.y - (float(y) - low) / (high - low) * size.y);
    }
    list->AddPolyline(points, 129, color, 0, thickness);
}

static void
presetButton(int preset, float cell)
{
    ImGui::PushID(preset + 1);
    const ImVec2 from(ImGui::GetCursorScreenPos());
    if (ImGui::InvisibleButton("##preset", ImVec2(cell, cell))) {
        s_preset = preset;
    }
    ImDrawList *list = ImGui::GetWindowDrawList();
    const ImVec2 to(from.x + cell, from.y + cell), pad(cell * 0.1f, cell * 0.1f);
    const bool active = s_preset == preset;
    list->AddRectFilled(from, to, active ? IM_COL32(80, 140, 255, 255) : IM_COL32(45, 48, 56, 255), cell * 0.12f);
    drawPresetCurve(list, preset, ImVec2(from.x + pad.x, from.y + pad.y), ImVec2(cell - pad.x * 2, cell - pad.y * 2),
        -0.35f, 1.35f, 24, glm::max(cell * 0.04f, 1.0f),
        active ? IM_COL32(255, 255, 255, 255) : IM_COL32(255, 160, 60, 255));
    ImGui::PopID();
}

static void
presetList(float cell, float gap)
{
    static const char *const kModes[] = { "Ease in", "Ease out", "Ease in & out" };
    ImGui::BeginGroup();
    ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing, ImVec2(gap, gap));
    ImGui::TextUnformatted("Bezier, Linear, Instant, Flicker");
    for (int preset = kPresetNone; preset < kPresetEase; preset++) {
        if (preset != kPresetNone) {
            ImGui::SameLine();
        }
        presetButton(preset, cell);
    }
    for (int mode = 0; mode < 3; mode++) {
        ImGui::TextUnformatted(kModes[mode]);
        for (int function = 0; function < 10; function++) {
            if (function) {
                ImGui::SameLine();
            }
            presetButton(kPresetEase + mode * 10 + function, cell);
        }
    }
    ImGui::PopStyleVar();
    ImGui::EndGroup();
}

} /* namespace anonymous */

const char *const CameraKeyframeInterpolationCurveGraphDialog::kIdentifier = "dialog.interpolation.camera";
''')

_swap(_cd, "    , m_controlPoint(project->globalCamera()->bezierControlPoints(m_type))\n{\n",
      "    , m_controlPoint(project->globalCamera()->bezierControlPoints(m_type))\n{\n"
      "    s_preset = kPresetNone;\n")

_swap(_cd, '''    if (open(tr("nanoem.gui.window.interpolation.title"), kIdentifier, &visible,
            256 * m_devicePixelRatio + ImGui::GetFrameHeightWithSpacing())) {
''', '''    const float graph = 256 * m_devicePixelRatio, cell = graph / 8, gap = glm::max(graph / 128, 2.0f),
                minWidth = graph + cell * 10 + gap * 9 + ImGui::GetStyle().WindowPadding.x * 2 +
        ImGui::GetStyle().ItemSpacing.x,
                minHeight = glm::max(graph, cell * 4 + gap * 8 + ImGui::GetTextLineHeight() * 4) +
        ImGui::GetFrameHeightWithSpacing() * 4 + ImGui::GetStyle().WindowPadding.y * 2;
    if (open(tr("nanoem.gui.window.interpolation.title"), kIdentifier, &visible, ImVec2(minWidth, minHeight))) {
''')

_swap(_cd, '''        nanoem_f32_t coef = Motion::coefficient(prev, next, frameIndex);
        drawSingleKeyframeGraph(interval * 1.0f, coef, controlPoint);
#endif
''', '''        nanoem_f32_t coef = Motion::coefficient(prev, next, frameIndex);
        Segment segment;
        const char *reason = findSegment(project, segment);
        const nanoem_frame_index_t length = segment.from && segment.to ? segment.end - segment.start : 60;
        ImGui::BeginGroup();
        if (s_preset == kPresetNone) {
            drawSingleKeyframeGraph(interval * 1.0f, coef, controlPoint);
        }
        else {
            const ImVec2 from(ImGui::GetCursorScreenPos()), size(graph, graph), to(from.x + graph, from.y + graph);
            ImDrawList *list = ImGui::GetWindowDrawList();
            list->PushClipRect(from, to);
            list->AddRectFilled(from, to, IM_COL32(45, 48, 56, 255));
            const float low = -0.4f, high = 1.4f, zero = to.y + low / (high - low) * graph,
                        one = to.y - (1 - low) / (high - low) * graph;
            list->AddLine(ImVec2(from.x, zero), ImVec2(to.x, zero), IM_COL32(150, 150, 160, 255));
            list->AddLine(ImVec2(from.x, one), ImVec2(to.x, one), IM_COL32(150, 150, 160, 255));
            drawPresetCurve(list, s_preset, from, size, low, high, length, 2 * m_devicePixelRatio,
                IM_COL32(255, 127, 0, 255));
            list->PopClipRect();
            ImGui::Dummy(size);
        }
        ImGui::EndGroup();
        ImGui::SameLine();
        presetList(cell, gap);
        ImGui::TextUnformatted(presetName(s_preset));
        if (s_preset != kPresetNone) {
            if (reason) {
                ImGui::TextColored(ImVec4(1.0f, 0.6f, 0.3f, 1.0f), "%s", reason);
            }
            else {
                ImGui::Text("Frame %u - %u, tekan OK untuk menerapkan", segment.start, segment.end);
            }
        }
        if (s_preset == kPresetFlicker) {
            ImGui::PushItemWidth(graph);
            ImGui::SliderInt("##preset.flicker", &s_flickerFrames, 1, 15, "Ganti tiap %d frame");
            ImGui::PopItemWidth();
        }
#endif
''')

_swap(_cd, '''        case kResponseTypeOK:
        default:
            if (!project->isPlaying()) {''', '''        case kResponseTypeOK: {
            if (s_preset != kPresetNone) {
                if (!reason) {
                    const nanoem_frame_index_t current = project->currentLocalFrameIndex();
                    project->pushUndo(BakeCameraKeyframeCommand::create(project, segment, s_preset));
                    project->seek(current, true);
                }
                break;
            }
        }
        /* fall through */
        default:
            if (!project->isPlaying()) {''')

# keyframe hasil preset berjarak 1 frame: tetap diinterpolasi supaya ekspor 60 FPS tidak patah-patah
_swap("emapp/src/Project.cc",
      "    if (amount > 0 && !m_cameraMotionPtr->findCameraKeyframe(frameIndex + 1)) {\n",
      '''    bool blend = amount > 0;
    if (const nanoem_motion_camera_keyframe_t *following = m_cameraMotionPtr->findCameraKeyframe(frameIndex + 1)) {
        const nanoem_u8_t *p = nanoemMotionCameraKeyframeGetInterpolation(
            following, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_LOOKAT_X);
        blend = blend && p[0] == 20 && p[1] == 21 && p[2] == 107 && p[3] == 107;
    }
    if (blend) {
''')

for path, src in _files.items():
    with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(src)
print("OK: patch tambahan terpasang")

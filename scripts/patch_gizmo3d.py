#!/usr/bin/env python3
# Gizmo bone 3D (gaya Mine-imator), klik kanan hanya kamera, perbaikan sentuhan panel.
#     Urutan: patch_android.py -> patch_bone_panel.py -> patch_gizmo3d.py

def read(p):
    with open(p, encoding="utf-8", errors="surrogateescape") as f:
        return f.read()

def write(p, s):
    with open(p, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(s)

def patch(p, old, new):
    s = read(p)
    assert s.count(old) == 1, "Target tidak cocok di " + p + ": " + old[:80]
    write(p, s.replace(old, new))

def between(p, start, end, new):
    s = read(p)
    assert s.count(start) == 1 and s.count(end) >= 1, "Batas tidak cocok di " + p + ": " + start[:80]
    i = s.index(start)
    j = s.index(end, i)
    write(p, s[:i] + new + s[j:])

SC = "emapp/src/StateController.cc"
UI = "emapp/src/internal/ImGuiWindow.cc"
DC = "emapp/src/internal/DraggingBoneState.cc"
DH = "emapp/include/emapp/internal/DraggingBoneState.h"
GH = "emapp/include/emapp/internal/Gizmo3D.h"

# --- geometri gizmo: dipakai bersama oleh gambar, sentuhan, dan drag ---
write(GH, r'''#pragma once
#include "emapp/ICamera.h"
#include "emapp/Model.h"
#include "emapp/Project.h"
#include "emapp/model/Bone.h"

namespace nanoem {
namespace internal {
namespace gizmo {

static const int kSegments = 48;

struct Frame {
    Vector3 center;
    Vector3 axis[3]; /* arah sumbu di ruang dunia */
    nanoem_f32_t size;
    int count; /* 1 untuk bone dengan fixed axis */
};

inline Vector2
screen(const Project *project, const Vector3 &v, bool inWindow)
{
    const ICamera *camera = project->activeCamera();
    return Vector2(inWindow ? camera->toDeviceScreenCoordinateInWindow(v) : camera->toDeviceScreenCoordinateInViewport(v));
}

inline bool
frame(const Project *project, bool rotate, Frame &f)
{
    const Model *model = project->activeModel();
    const nanoem_model_bone_t *bonePtr = model ? model->activeBone() : nullptr;
    const model::Bone *bone = model::Bone::cast(bonePtr);
    if (!bone) {
        return false;
    }
    f.center = bone->worldTransformOrigin();
    const Matrix3x3 world(bone->worldTransform());
    const bool fixed = nanoemModelBoneHasFixedAxis(bonePtr) != 0;
    const bool global = model->transformCoordinateType() == Model::kTransformCoordinateTypeGlobal;
    const Matrix3x3 local(model::Bone::localAxes(bonePtr));
    f.count = fixed ? 1 : 3;
    for (int i = 0; i < 3; i++) {
        Vector3 unit(0);
        unit[i] = 1;
        if (fixed) {
            f.axis[i] = glm::normalize(world * glm::make_vec3(nanoemModelBoneGetFixedAxis(bonePtr)));
        }
        else {
            f.axis[i] = global ? unit : glm::normalize(world * local[i]);
        }
    }
    /* ukuran dunia dipilih supaya besar gizmo di layar tetap sama saat zoom */
    nanoem_f32_t longest = 0;
    const Vector2 origin(screen(project, f.center, false));
    for (int i = 0; i < 3; i++) {
        Vector3 unit(0);
        unit[i] = 4;
        longest = glm::max(longest, glm::distance(origin, screen(project, f.center + unit, false)) / 4);
    }
    const nanoem_f32_t pixels = project->deviceScaleCircleRadius() * (rotate ? 7.5f : 10.0f);
    f.size = longest > 0.001f ? pixels / longest : 1.0f;
    return true;
}

inline Vector3
ringPoint(const Frame &f, int axis, nanoem_f32_t t)
{
    const Vector3 a(f.axis[axis]);
    const Vector3 u(glm::normalize(glm::cross(a, glm::abs(a.y) < 0.9f ? Vector3(0, 1, 0) : Vector3(1, 0, 0))));
    const Vector3 v(glm::cross(a, u));
    return f.center + (u * glm::cos(t) + v * glm::sin(t)) * f.size;
}

inline nanoem_f32_t
segmentDistance(const Vector2 &p, const Vector2 &a, const Vector2 &b)
{
    const Vector2 d(b - a);
    const nanoem_f32_t length = glm::dot(d, d);
    const nanoem_f32_t t = length > 0 ? glm::clamp(glm::dot(p - a, d) / length, 0.0f, 1.0f) : 0.0f;
    return glm::distance(p, a + d * t);
}

/* cursor: koordinat device di window */
inline Model::AxisType
hit(const Project *project, const Vector2 &cursor, bool rotate)
{
    Frame f;
    Model::AxisType result = Model::kAxisTypeMaxEnum;
    if (!frame(project, rotate, f)) {
        return result;
    }
    const nanoem_f32_t radius = project->deviceScaleCircleRadius();
    if (!rotate && glm::distance(cursor, screen(project, f.center, true)) <= radius * 1.2f) {
        return Model::kAxisTypeCenter;
    }
    nanoem_f32_t best = radius * 1.5f;
    for (int i = 0; i < f.count; i++) {
        const int segments = rotate ? kSegments : 1;
        for (int j = 0; j < segments; j++) {
            const nanoem_f32_t step = 6.2831853f / kSegments;
            const Vector3 a(rotate ? ringPoint(f, i, j * step) : f.center),
                b(rotate ? ringPoint(f, i, (j + 1) * step) : f.center + f.axis[i] * f.size);
            const nanoem_f32_t d = segmentDistance(cursor, screen(project, a, true), screen(project, b, true));
            if (d < best) {
                best = d;
                result = static_cast<Model::AxisType>(Model::kAxisTypeX + i);
            }
        }
    }
    return result;
}

} /* namespace gizmo */
} /* namespace internal */
} /* namespace nanoem */
''')

# --- gambar: ring dan panah 3D, tidak menghadap kamera ---
between(UI, "void\nDrawUtils::drawBoneMoveHandle(", "void\nDrawUtils::drawActiveBonePoint(", r'''void
DrawUtils::drawBoneMoveHandle(IPrimitive2D *primitive, const Model *activeModel, bool isGrabbingHandle)
{
    namespace gz = nanoem::internal::gizmo;
    const Project *project = activeModel->project();
    const int type = activeModel->transformAxisType() - Model::kAxisTypeX;
    const nanoem_f32_t thickness = project->logicalScaleCircleRadius();
    gz::Frame f;
    if (!gz::frame(project, false, f)) {
        return;
    }
    const Vector2 center(gz::screen(project, f.center, false));
    for (int i = 0; i < f.count; i++) {
        const Vector4 color(i == 0 ? kColorRed : i == 1 ? kColorGreen : kColorBlue,
            !isGrabbingHandle || type == i ? 1.0f : 0.25f);
        const Vector2 tip(gz::screen(project, f.center + f.axis[i] * f.size, false));
        primitive->strokeLine(center, tip, color, thickness);
        if (glm::distance(center, tip) > 1.0f) {
            const Vector2 d(glm::normalize(tip - center)), n(-d.y, d.x);
            const nanoem_f32_t head = project->deviceScaleCircleRadius() * 1.5f;
            primitive->strokeLine(tip, tip - d * head + n * head * 0.6f, color, thickness);
            primitive->strokeLine(tip, tip - d * head - n * head * 0.6f, color, thickness);
        }
    }
}

void
DrawUtils::drawBoneRotateHandle(IPrimitive2D *primitive, const Model *activeModel, bool isGrabbingHandle)
{
    namespace gz = nanoem::internal::gizmo;
    const Project *project = activeModel->project();
    const int type = activeModel->transformAxisType() - Model::kAxisTypeX;
    const nanoem_f32_t thickness = project->logicalScaleCircleRadius();
    gz::Frame f;
    if (!gz::frame(project, true, f)) {
        return;
    }
    const nanoem_f32_t step = 6.2831853f / gz::kSegments;
    for (int i = 0; i < f.count; i++) {
        const Vector4 color(i == 0 ? kColorRed : i == 1 ? kColorGreen : kColorBlue,
            !isGrabbingHandle || type == i ? 1.0f : 0.25f);
        for (int j = 0; j < gz::kSegments; j++) {
            primitive->strokeLine(gz::screen(project, gz::ringPoint(f, i, j * step), false),
                gz::screen(project, gz::ringPoint(f, i, (j + 1) * step), false), color, thickness);
        }
    }
}

''')
patch(UI, '#include "emapp/internal/DraggingMorphState.h"\n',
      '#include "emapp/internal/DraggingMorphState.h"\n#include "emapp/internal/Gizmo3D.h"\n')

# --- panel: sentuhan pertama tidak dihitung sebagai geseran ---
patch(UI, "if (ImGui::IsItemActive()) {\n                    dockRatio",
      "if (ImGui::IsItemActive() && !ImGui::IsMouseClicked(ImGuiMouseButton_Left)) {\n                    dockRatio")
patch(UI, "if (swiping && ImGui::IsMouseDown(ImGuiMouseButton_Left)) {",
      "if (swiping && ImGui::IsMouseDown(ImGuiMouseButton_Left) && !ImGui::IsMouseClicked(ImGuiMouseButton_Left)) {")

# --- sentuhan pada gizmo ---
patch(SC, '#include "emapp/internal/DraggingCameraState.h"\n',
      '#include "emapp/internal/DraggingCameraState.h"\n#include "emapp/internal/Gizmo3D.h"\n')
between(SC, "Model::AxisType\nDraggingBoneState::selectTranslationAxisType(", "class DraggingCameraState", r'''Model::AxisType
DraggingBoneState::selectTranslationAxisType(
    const Vector2SI32 &deviceScaleCursorPosition, const Project *project) NANOEM_DECL_NOEXCEPT
{
    return nanoem::internal::gizmo::hit(project, Vector2(deviceScaleCursorPosition), false);
}

Model::AxisType
DraggingBoneState::selectOrientationAxisType(
    const Vector2SI32 &deviceScaleCursorPosition, const Project *project) NANOEM_DECL_NOEXCEPT
{
    return nanoem::internal::gizmo::hit(project, Vector2(deviceScaleCursorPosition), true);
}

''')
# bug asli: setTransformAxisType(MaxEnum) menjadi None, sehingga sentuhan di mana saja ikut menggeser bone
patch(SC, "                if (model->transformAxisType() != Model::kAxisTypeMaxEnum) {\n",
"""                if (editingMode == Project::kEditingModeMove || editingMode == Project::kEditingModeRotate) {
                    const nanoem_model_bone_t *unused = nullptr;
                    nanoem_rsize_t unusedIndex = 0;
                    Model::AxisType pressedAxis;
                    handlePointerIntersects(logicalScaleCursorPosition, project, unused, unusedIndex, pressedAxis);
                    model->setTransformAxisType(pressedAxis);
                }
                if (model->transformAxisType() >= Model::kAxisTypeCenter &&
                    model->transformAxisType() < Model::kAxisTypeMaxEnum) {
""")
# klik 2x: tap yang meleset membatalkan hitungan
patch(SC, """                    selection->toggleSelectAndActiveBone(bone, project->isMultipleBoneSelectionEnabled());
                }
            }
""", """                    selection->toggleSelectAndActiveBone(bone, project->isMultipleBoneSelectionEnabled());
                }
            }
            else {
                armed = false;
            }
""")
# klik kanan: hanya orientasi kamera
patch(SC, """            if (!project->isPrimaryCursorTypeLeft()) {
                setPrimaryDraggingState(project, logicalScaleCursorPosition);
            }
            else {
                setSecondaryDraggingState(project, logicalScaleCursorPosition);
            }
""", """            if (!project->isPrimaryCursorTypeLeft()) {
                setPrimaryDraggingState(project, logicalScaleCursorPosition);
            }
            else if (intersectsViewportLayoutRect(project, logicalScaleCursorPosition)) {
                setCurrentState(nanoem_new(DraggingCameraState(this, m_applicationPtr, true)));
            }
""")

# --- drag mengikuti sumbu 3D ---
patch(DH, '#include "emapp/model/Bone.h"\n', '#include "emapp/model/Bone.h"\n#include "emapp/internal/Gizmo3D.h"\n')
patch(DH, "    Vector3 m_baseLocalTranslation;\n};",
      "    Vector3 m_baseLocalTranslation;\n    gizmo::Frame m_frame;\n    Matrix3x3 m_toParent;\n    bool m_valid;\n};")
patch(DH, "    nanoem_f32_t angleCursorFromBone(const Vector2SI32 &value) const;\n",
      "    gizmo::Frame m_frame;\n    Matrix3x3 m_toLocal;\n    Vector2 m_tangent[3];\n    bool m_valid;\n")

patch(DC, """    , m_baseLocalTranslation(0)
{
""", """    , m_baseLocalTranslation(0)
    , m_toParent(1)
    , m_valid(gizmo::frame(project, false, m_frame))
{
    if (const model::Bone *parent = model::Bone::cast(nanoemModelBoneGetParentBoneObject(model->activeBone()))) {
        m_toParent = glm::inverse(Matrix3x3(parent->worldTransform()));
    }
""")
between(DC, "    const glm::bvec2 areAxisTypeSelected(", "    const nanoem_model_bone_t *activeBonePtr = model->activeBone();\n    const model::Bone::Set *boneSet",
r'''    Vector3 localTranslation(m_baseLocalTranslation);
    const int index = axis - Model::kAxisTypeX;
    if (m_valid && index >= 0 && index < m_frame.count) {
        /* geseran jari diproyeksikan ke arah sumbu di layar */
        const Vector2 origin(gizmo::screen(m_project, m_frame.center, true)),
            tip(gizmo::screen(m_project, m_frame.center + m_frame.axis[index] * m_frame.size, true)),
            along(tip - origin),
            moved(Vector2(logicalCursorPosition - pressedLogicalCursorPosition()) * m_project->windowDevicePixelRatio());
        const nanoem_f32_t length = glm::dot(along, along);
        if (length > 64.0f) { /* sumbu yang hampir lurus ke kamera diabaikan */
            const nanoem_f32_t amount = glm::dot(moved, along) / length * m_frame.size;
            localTranslation += m_toParent * (m_frame.axis[index] * amount);
        }
    }
    else if (axis == Model::kAxisTypeCenter) {
        localTranslation += cursorMoveDelta(logicalCursorPosition);
    }
''')
between(DC, "OrientateActiveBoneState::OrientateActiveBoneState(", "    const model::Bone::Set *boneSet = model->selection()->allBoneSet();\n    if (!boneSet->empty()) {\n        const model::Bone::List bones(ListUtils::toListFromSet<const nanoem_model_bone_t *>(*boneSet));\n        performOrientationTransform(",
r'''OrientateActiveBoneState::OrientateActiveBoneState(Project *project, Model *model,
    const Vector2SI32 &pressedLogicalCursorPosition, const Vector2SI32 &activeBoneLogicalCursorPosition)
    : DraggingBoneState(project, model, pressedLogicalCursorPosition, activeBoneLogicalCursorPosition)
    , m_toLocal(1)
    , m_valid(gizmo::frame(project, true, m_frame))
{
    if (!m_valid) {
        return;
    }
    m_toLocal = glm::inverse(Matrix3x3(model::Bone::cast(model->activeBone())->worldTransform()));
    const Vector2 pressed(Vector2(pressedLogicalCursorPosition) * project->windowDevicePixelRatio());
    const nanoem_f32_t step = 6.2831853f / gizmo::kSegments;
    for (int i = 0; i < m_frame.count; i++) {
        /* arah garis singgung ring di titik yang disentuh */
        int nearest = 0;
        nanoem_f32_t best = 1e9f;
        for (int j = 0; j < gizmo::kSegments; j++) {
            const nanoem_f32_t d =
                glm::distance(pressed, gizmo::screen(project, gizmo::ringPoint(m_frame, i, j * step), true));
            if (d < best) {
                best = d;
                nearest = j;
            }
        }
        m_tangent[i] = (gizmo::screen(project, gizmo::ringPoint(m_frame, i, (nearest + 1) * step), true) -
                           gizmo::screen(project, gizmo::ringPoint(m_frame, i, (nearest - 1) * step), true)) /
            (2 * step);
    }
}

void
OrientateActiveBoneState::transform(const Vector2SI32 &logicalCursorPosition)
{
    const Model *model = activeModel();
    const nanoem_model_bone_t *activeBonePtr = model->activeBone();
    Quaternion orientation(Constants::kZeroQ);
    const int index = model->transformAxisType() - Model::kAxisTypeX;
    if (m_valid && index >= 0 && index < m_frame.count) {
        const Vector2 moved(Vector2(logicalCursorPosition - pressedLogicalCursorPosition()) *
            m_project->windowDevicePixelRatio());
        const nanoem_f32_t length = glm::dot(m_tangent[index], m_tangent[index]);
        if (length > 1.0f) {
            orientation = glm::angleAxis(
                glm::dot(moved, m_tangent[index]) / length, glm::normalize(m_toLocal * m_frame.axis[index]));
        }
    }
''')
# fungsi sudut lama tidak dipakai lagi
between(DC, "nanoem_f32_t\nOrientateActiveBoneState::angleCursorFromBone(", "AxisAlignedTranslateActiveBoneState::AxisAlignedTranslateActiveBoneState(", "")
# m_project bersifat private di kelas induk
s = read(DH)
s = s.replace("    Vector2SI32 activeBoneLogicalCursorPosition() const NANOEM_DECL_NOEXCEPT;\n",
              "    Vector2SI32 activeBoneLogicalCursorPosition() const NANOEM_DECL_NOEXCEPT;\n    const Project *currentProject() const NANOEM_DECL_NOEXCEPT { return m_project; }\n", 1)
s = s.replace("class DraggingBoneState : public IDraggingState, private NonCopyable {\npublic:", "class DraggingBoneState : public IDraggingState, private NonCopyable {\npublic:", 1)
write(DH, s)
s = read(DC)
i = s.index("TranslateActiveBoneState::transform(")
j = s.index("AxisAlignedTranslateActiveBoneState::AxisAlignedTranslateActiveBoneState(")
write(DC, s[:i] + s[i:j].replace("m_project", "currentProject()") + s[j:])
s = read(DC)
if '#include "glm/gtc/type_ptr.hpp"' not in read(GH):
    write(GH, read(GH).replace('#pragma once\n', '#pragma once\n#include "glm/gtc/type_ptr.hpp"\n', 1))

print("OK: gizmo 3D, klik kanan kamera, dan perbaikan sentuhan terpasang")

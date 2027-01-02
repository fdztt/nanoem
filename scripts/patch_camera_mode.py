#!/usr/bin/env python3
# Mode Kamera gaya Mine-imator: kamera shot sebagai objek dengan gizmo + jendela pratinjau terpisah.
# Urutan: patch_android.py -> patch_bone_panel.py -> patch_gizmo3d.py -> patch_tambahan.py -> patch_camera_mode.py

files = {}

def load(p):
    if p not in files:
        with open(p, encoding="utf-8", errors="surrogateescape") as f:
            files[p] = f.read()
    return files[p]

def patch(p, old, new):
    s = load(p)
    if s.count(old) != 1:
        raise SystemExit("GAGAL: target tidak cocok di %s, tidak ada file yang diubah:\n%s" % (p, old))
    files[p] = s.replace(old, new)

PH = "emapp/include/emapp/Project.h"
PC = "emapp/src/Project.cc"
WH = "emapp/include/emapp/internal/ImGuiWindow.h"
WC = "emapp/src/internal/ImGuiWindow.cc"

if "isCameraModeEnabled" in load(PH):
    raise SystemExit("Patch mode kamera sudah terpasang.")

# --- Project ---
patch(PH, "    void drawViewport();\n", """    void drawViewport();
    bool isCameraModeEnabled() const NANOEM_DECL_NOEXCEPT { return m_cameraMode; }
    void setCameraModeEnabled(bool value);
    sg_image cameraViewImage() const NANOEM_DECL_NOEXCEPT { return m_cameraViewPass.m_colorImage; }
""")
patch(PH, "    PerspectiveCamera *m_camera;\n", """    PerspectiveCamera *m_camera;
    PerspectiveCamera *m_workCamera = nullptr; /* sudut pandang editor, tidak disimpan */
    bool m_cameraMode = false;
    bool m_renderingShot = false;
""")
patch(PH, "    Pass m_viewportSecondaryPass;\n", """    Pass m_viewportSecondaryPass;
    Pass m_cameraViewPass;
""")
patch(PC, "    , m_viewportSecondaryPass(this, kViewportSecondaryName)\n",
      """    , m_viewportSecondaryPass(this, kViewportSecondaryName)
    , m_cameraViewPass(this, "@nanoem/Viewport/CameraView")
""")
patch(PC, "    m_viewportSecondaryPass.destroy();\n", """    m_viewportSecondaryPass.destroy();
    m_cameraViewPass.destroy();
    nanoem_delete_safe(m_workCamera);
""")
patch(PC, "            m_viewportSecondaryPass.update(imageSize);\n", """            m_viewportSecondaryPass.update(imageSize);
            m_cameraViewPass.update(imageSize);
""")

# activeCamera() = kamera kerja saat mode aktif (kecuali saat render shot / ekspor)
for sig in ("const ICamera *\nProject::activeCamera() const NANOEM_DECL_NOEXCEPT\n{\n",
            "ICamera *\nProject::activeCamera() NANOEM_DECL_NOEXCEPT\n{\n"):
    marker = "\n" + sig
    patch(PC, marker, marker + """    if (m_cameraMode && m_workCamera && !isViewportCaptured()) {
        return m_renderingShot ? m_camera : m_workCamera;
    }
""")

patch(PC, "void\nProject::drawViewport()\n{\n", """void
Project::setCameraModeEnabled(bool value)
{
    if (value && !m_cameraMode) {
        if (!m_workCamera) {
            m_workCamera = nanoem_new(PerspectiveCamera(this));
        }
        /* mulai agak mundur dan menyamping supaya objek kamera terlihat */
        m_workCamera->setAngle(m_camera->angle() + Vector3(0, 0.6f, 0));
        m_workCamera->setLookAt(m_camera->lookAt());
        m_workCamera->setDistance(m_camera->distance() * 1.8f);
        m_workCamera->setFovRadians(m_camera->fovRadians());
        m_workCamera->update();
    }
    m_cameraMode = value;
    m_camera->update();
}

void
Project::drawViewport()
{
    if (m_cameraMode && !m_renderingShot && !isViewportCaptured() &&
        sg::is_valid(m_viewportPrimaryPass.m_handle) && sg::is_valid(m_cameraViewPass.m_handle)) {
        const nanoem_u32_t elapsed = m_localFrameIndex.second;
        m_renderingShot = true;
        m_camera->update();
        drawViewport();
        blitRenderPass(sharedBatchDrawQueue(), m_cameraViewPass.m_handle, m_viewportPrimaryPass.m_handle,
            m_viewportPassBlitter);
        m_renderingShot = false;
        m_localFrameIndex.second = elapsed;
    }
""")

# --- UI ---
patch(WH, "    void drawPrimitive2D(Project *project, IState *state, nanoem_u32_t flags);\n",
      """    void drawPrimitive2D(Project *project, IState *state, nanoem_u32_t flags);
    bool drawCameraMode(Project *project, const ImVec2 &offset, const ImVec2 &size);
    int m_cameraHandle = -1; /* 0..2 geser XYZ, 3..5 putar pitch/yaw/roll */
    Vector3 m_cameraHoldAngle, m_cameraHoldLookAt;
""")

patch(WC, "    // ImGui::Dummy(ImVec2(ImGui::GetContentRegionAvail().x, ImGui::GetFrameHeightWithSpacing()));\n",
      """    ImGui::SameLine();
    if (ImGui::SmallButton(project->isCameraModeEnabled() ? "Tutup Mode Kamera" : "Mode Kamera")) {
        project->setCameraModeEnabled(!project->isCameraModeEnabled());
        m_cameraHandle = -1;
    }
""")
patch(WC, "        drawTransformHandleSet(project, state, offset);\n",
      """        drawTransformHandleSet(project, state, offset);
        if (project->isCameraModeEnabled()) {
            hovered &= drawCameraMode(project, offset, size);
        }
""")

UI_CODE = r'''static void
moveShotCamera(ICamera *shot, const Vector3 &delta)
{
    shot->setLookAt(shot->lookAt() + delta * Vector3(Constants::kTranslateDirection));
    shot->update();
}

static void
turnShotCamera(ICamera *shot, const Vector3 &angle)
{
    /* kamera berputar di tempat: titik lihat dihitung ulang dari posisi */
    const Vector3 position(shot->position()), scaled(angle * Vector3(-1, 1, 1)), translate(Constants::kTranslateDirection);
    const Matrix3x3 rotation(glm::mat3_cast(glm::angleAxis(scaled.z, Vector3(Constants::kUnitZ)) *
        glm::angleAxis(scaled.x, Vector3(Constants::kUnitX)) * glm::angleAxis(scaled.y, Vector3(Constants::kUnitY))));
    Matrix4x4 oldView, unused;
    shot->getViewTransform(oldView, unused);
    /* selisih akibat parent bone (外部親) tetap dipertahankan */
    const Vector3 oldTarget(position + glm::transpose(Matrix3x3(oldView)) * Vector3(0, 0, shot->distance()));
    const Vector3 parent(oldTarget - shot->lookAt() * translate);
    const Vector3 target(position + glm::transpose(rotation) * Vector3(0, 0, shot->distance()));
    shot->setAngle(angle);
    shot->setLookAt((target - parent) * translate);
    shot->update();
}

bool
ImGuiWindow::drawCameraMode(Project *project, const ImVec2 &offset, const ImVec2 &size)
{
    ICamera *shot = project->globalCamera(), *work = project->activeCamera();
    if (work == shot) {
        return true;
    }
    bool freeArea = true;
    const ImGuiIO &io = ImGui::GetIO();
    const nanoem_f32_t radius = project->deviceScaleCircleRadius(), thickness = project->logicalScaleCircleRadius();
    const Vector2 mouse(io.MousePos.x - offset.x, io.MousePos.y - offset.y);
    const Vector3 position(shot->position()), forward(glm::normalize(shot->direction()));
    Matrix4x4 view, projection;
    shot->getViewTransform(view, projection);
    const Vector3 right(view[0][0], view[1][0], view[2][0]), up(view[0][1], view[1][1], view[2][1]);
    auto visible = [&](const Vector3 &v) { return glm::dot(v - work->position(), work->direction()) > 0.5f; };
    auto screen = [&](const Vector3 &v) { return Vector2(work->toDeviceScreenCoordinateInViewport(v)); };
    auto line = [&](const Vector3 &a, const Vector3 &b, const Vector4 &color) {
        if (visible(a) && visible(b)) {
            m_primitive2D.strokeLine(screen(a), screen(b), color, thickness);
        }
    };
    m_primitive2D.setBaseOffset(offset);
    const nanoem_f32_t unit = glm::max(glm::distance(work->position(), position) * 0.035f, 0.5f);
    /* model objek kamera: badan kotak + corong lensa */
    const Vector4 white(1, 1, 1, 1), yellow(1, 0.85f, 0.2f, 1);
    Vector3 body[8], lens[4];
    for (int i = 0; i < 8; i++) {
        body[i] = position + right * ((i & 1 ? unit : -unit) * 0.6f) + up * ((i & 2 ? unit : -unit) * 0.6f) -
            forward * (i & 4 ? unit * 1.8f : 0.0f);
    }
    for (int i = 0; i < 8; i++) {
        for (int bit = 1; bit <= 4; bit <<= 1) {
            if (!(i & bit)) {
                line(body[i], body[i | bit], white);
            }
        }
    }
    for (int i = 0; i < 4; i++) {
        lens[i] = position + forward * (unit * 1.4f) + right * ((i == 1 || i == 2 ? unit : -unit) * 1.1f) +
            up * ((i >= 2 ? unit : -unit) * 0.7f);
        line(position, lens[i], yellow);
    }
    for (int i = 0; i < 4; i++) {
        line(lens[i], lens[(i + 1) % 4], yellow);
    }
    /* gizmo: panah geser dan cincin putar */
    gizmo::Frame frame;
    frame.center = position;
    frame.axis[0] = Vector3(1, 0, 0);
    frame.axis[1] = Vector3(0, 1, 0);
    frame.axis[2] = Vector3(0, 0, 1);
    frame.size = unit * 5;
    frame.count = 3;
    gizmo::Frame rings(frame);
    rings.axis[0] = right; /* pitch */
    rings.axis[2] = forward; /* roll */
    rings.size = unit * 3.5f;
    const Vector4 colors[] = { Vector4(1, 0.2f, 0.2f, 1), Vector4(0.2f, 1, 0.2f, 1), Vector4(0.3f, 0.5f, 1, 1) };
    int hover = -1;
    nanoem_f32_t best = radius * 2;
    auto test = [&](const Vector3 &a, const Vector3 &b, int handle) {
        if (visible(a) && visible(b)) {
            const nanoem_f32_t d = gizmo::segmentDistance(mouse, screen(a), screen(b));
            if (d < best) {
                best = d;
                hover = handle;
            }
        }
    };
    for (int i = 0; i < 3; i++) {
        const Vector3 tip(position + frame.axis[i] * frame.size);
        line(position, tip, colors[i]);
        test(position, tip, i);
        if (visible(tip)) {
            m_primitive2D.strokeLine(screen(tip) - Vector2(radius, 0), screen(tip) + Vector2(radius, 0), colors[i], thickness * 2);
        }
        for (int j = 0; j < gizmo::kSegments; j++) {
            const nanoem_f32_t step = 6.2831853f / gizmo::kSegments;
            const Vector3 a(gizmo::ringPoint(rings, i, j * step)), b(gizmo::ringPoint(rings, i, (j + 1) * step));
            line(a, b, colors[i]);
            test(a, b, i + 3);
        }
    }
    const bool inside = mouse.x >= 0 && mouse.y >= 0 && mouse.x < size.x && mouse.y < size.y;
    if (inside && ImGui::IsWindowHovered() && ImGui::IsMouseClicked(ImGuiMouseButton_Left) && hover >= 0) {
        m_cameraHandle = hover;
        m_cameraHoldAngle = work->angle();
        m_cameraHoldLookAt = work->lookAt();
    }
    if (!ImGui::IsMouseDown(ImGuiMouseButton_Left)) {
        m_cameraHandle = -1;
    }
    if (m_cameraHandle >= 0) {
        const Vector2 moved(io.MouseDelta.x, io.MouseDelta.y);
        if (m_cameraHandle < 3) {
            const Vector3 axis(frame.axis[m_cameraHandle]);
            const Vector2 along(screen(position + axis * frame.size) - screen(position));
            const nanoem_f32_t length = glm::dot(along, along);
            if (length > 64.0f) {
                moveShotCamera(shot, axis * (glm::dot(moved, along) / length * frame.size));
            }
        }
        else {
            const int index = m_cameraHandle - 3;
            Vector3 angle(shot->angle());
            angle[index] += (index == 0 ? moved.y : moved.x) * 0.007f;
            turnShotCamera(shot, angle);
        }
        /* tahan kamera kerja supaya tidak ikut berputar saat gizmo ditarik */
        work->setAngle(m_cameraHoldAngle);
        work->setLookAt(m_cameraHoldLookAt);
        work->update();
    }
    freeArea = m_cameraHandle < 0 && !(inside && hover >= 0);
    /* lapisan terpisah: pandangan kamera shot */
    const nanoem_f32_t width = size.x * 0.4f;
    ImGui::SetNextWindowPos(ImVec2(offset.x + size.x - width, offset.y), ImGuiCond_FirstUseEver);
    ImGui::SetNextWindowSize(ImVec2(width, width * 1.4f), ImGuiCond_FirstUseEver);
    if (ImGui::Begin("Pandangan Kamera")) {
        const float w = ImGui::GetContentRegionAvail().x, h = w * size.y / glm::max(size.x, 1.0f);
        const bool topLeft = sg::query_features().origin_top_left;
        ImGui::Image(reinterpret_cast<ImTextureID>(project->cameraViewImage().id), ImVec2(w, h),
            ImVec2(0, topLeft ? 0 : 1), ImVec2(1, topLeft ? 1 : 0));
        Vector3 p(shot->position()), degrees(glm::degrees(shot->angle()));
        float fov = glm::degrees(shot->fovRadians());
        const Vector3 before(p);
        if (ImGui::DragFloat3("Posisi", &p.x, 0.1f)) {
            moveShotCamera(shot, p - before);
        }
        if (ImGui::DragFloat3("Rotasi", &degrees.x, 0.5f)) {
            turnShotCamera(shot, glm::radians(degrees));
        }
        if (ImGui::DragFloat("FOV", &fov, 0.25f, 1.0f, 135.0f)) {
            shot->setFovRadians(glm::radians(fov));
            shot->update();
        }
        if (ImGui::Button("Simpan keyframe kamera")) {
            CommandRegistrator registrator(project);
            registrator.registerAddCameraKeyframesCommandByCurrentLocalFrameIndex();
        }
    }
    ImGui::End();
    return freeArea;
}

void
ImGuiWindow::drawViewportParameterBox('''
patch(WC, "void\nImGuiWindow::drawViewportParameterBox(", UI_CODE)
patch(WC, '#include "emapp/internal/DraggingMorphState.h"\n', '''#include "emapp/internal/DraggingMorphState.h"
#include "emapp/CommandRegistrator.h"
''')

for p, s in files.items():
    with open(p, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(s)
print("OK: mode kamera terpasang")

#!/usr/bin/env python3
# Pandangan Kamera jadi panel di KIRI viewport (tidak menimpa). Jalankan SETELAH patch_camera_fix.py
H = "emapp/include/emapp/internal/ImGuiWindow.h"
C = "emapp/src/internal/ImGuiWindow.cc"

def read(p):
    with open(p, encoding="utf-8", errors="surrogateescape") as f:
        return f.read()

files = {H: read(H), C: read(C)}

def patch(p, old, new):
    if files[p].count(old) != 1:
        raise SystemExit("GAGAL: target tidak cocok di %s, tidak ada file yang diubah:\n%s" % (p, old))
    files[p] = files[p].replace(old, new)

patch(H, "    bool drawCameraMode(Project *project, const ImVec2 &offset, const ImVec2 &size);\n",
      "    bool drawCameraMode(Project *project, const ImVec2 &offset, const ImVec2 &size);\n"
      "    void drawShotViewPanel(Project *project, const ImVec2 &size);\n")

patch(C, "const ImVec2 offset(ImGui::GetCursorScreenPos());\n    ImVec2 size(ImGui::GetContentRegionAvail()), innerOffset(offset), basePos;",
      "ImVec2 offset(ImGui::GetCursorScreenPos());\n    ImVec2 size(ImGui::GetContentRegionAvail()), innerOffset(offset), basePos;")

patch(C, """    if (!isModelEditingEnabled) {
        size.y -= ImGui::GetFrameHeightWithSpacing();
    }
""", """    if (!isModelEditingEnabled) {
        size.y -= ImGui::GetFrameHeightWithSpacing();
    }
    if (project->isCameraModeEnabled()) {
        /* bagi layar: panel kamera di kiri, viewport utama di sisanya */
        const float panelWidth = size.x * 0.34f;
        drawShotViewPanel(project, ImVec2(panelWidth, size.y));
        offset.x += panelWidth;
        innerOffset.x += panelWidth;
        size.x -= panelWidth;
        ImGui::SetCursorScreenPos(offset);
    }
""")

# buang jendela melayang yang lama
s = files[C]
start = "    /* lapisan terpisah: pandangan kamera shot */\n"
end = "    ImGui::End();\n    return freeArea;\n"
if s.count(start) != 1 or s.count(end) != 1:
    raise SystemExit("GAGAL: jendela lama tidak ditemukan, tidak ada file yang diubah")
files[C] = s[:s.index(start)] + "    return freeArea;\n" + s[s.index(end) + len(end):]

patch(C, "void\nImGuiWindow::drawViewportParameterBox(", r'''void
ImGuiWindow::drawShotViewPanel(Project *project, const ImVec2 &size)
{
    ICamera *shot = project->globalCamera();
    ImGui::BeginChild("camera-view-panel", size, true);
    ImGui::TextUnformatted("Pandangan Kamera");
    const Vector2 image(project->viewportImageSize());
    const float w = ImGui::GetContentRegionAvail().x, h = w * image.y / glm::max(image.x, 1.0f);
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
    ImGui::EndChild();
}

void
ImGuiWindow::drawViewportParameterBox(''')

for p, s in files.items():
    with open(p, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(s)
print("OK: panel kamera terpisah dari viewport")

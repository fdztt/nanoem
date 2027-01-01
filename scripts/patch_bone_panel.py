#!/usr/bin/env python3
# 29. Panel Bone + Morph: klik 1x menandai bone, klik 2x membuka panel di kanan viewport.
#     Jalankan SETELAH patch_android.py.

def patch(path, old, new):
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        src = f.read()
    assert src.count(old) == 1, "Target Panel Bone tidak cocok di " + path + ": " + old[:70]
    with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(src.replace(old, new))

SC = "emapp/src/StateController.cc"
UI = "emapp/src/internal/ImGuiWindow.cc"

# --- deteksi klik 2x pada titik bone ---
with open(SC, encoding="utf-8", errors="surrogateescape") as f:
    src = f.read()
i = src.index("\nnamespace nanoem {")  # deklarasi di luar semua namespace
with open(SC, "w", encoding="utf-8", errors="surrogateescape") as f:
    f.write(src[:i] + '\n#include <chrono>\nextern "C" { int g_nanoemBonePanel = 0; }\n' + src[i:])

patch(SC, """            nanoem_rsize_t boneIndex = m_stateControllerPtr->boneIndex();
            if (handlePointerIntersects(logicalScaleCursorPosition, project, bone, boneIndex, axisType)) {""",
"""            nanoem_rsize_t boneIndex = m_stateControllerPtr->boneIndex();
            /* klik kedua di tempat yang sama: buka panel, jangan ganti atau lepas pilihan bone */
            static std::chrono::steady_clock::time_point lastTime;
            static int lastX = 0, lastY = 0;
            static bool armed = false;
            const auto now = std::chrono::steady_clock::now();
            const int dx = logicalScaleCursorPosition.x - lastX, dy = logicalScaleCursorPosition.y - lastY;
            const float radius = project->logicalScaleCircleRadius() * 2.0f;
            if (armed && model->activeBone() && dx * dx + dy * dy <= radius * radius &&
                now - lastTime < std::chrono::milliseconds(500)) {
                armed = false;
                g_nanoemBonePanel = 1;
            }
            else if (handlePointerIntersects(logicalScaleCursorPosition, project, bone, boneIndex, axisType)) {
                armed = true;
                lastTime = now;
                lastX = logicalScaleCursorPosition.x;
                lastY = logicalScaleCursorPosition.y;""")

# --- panel menempel di kanan viewport (bagian dari jendela utama) ---
OLD = """            ImGui::BeginChild("viewport", ImVec2(ImGui::GetContentRegionAvail().x, viewportHeight), false);
            drawViewport(project, state, flags);
            ImGui::EndChild();
"""
NEW = r"""            static float dockRatio = 0.24f; /* lebar panel relatif terhadap layar */
            Model *dockModel = g_nanoemBonePanel ? project->activeModel() : nullptr;
            const float available = ImGui::GetContentRegionAvail().x;
            const float dockWidth = dockModel ? glm::min(deviceScaleWindowSize.x * dockRatio, available * 0.5f) : 0.0f;
            const float dockSpacing = dockModel ? ImGui::GetStyle().ItemSpacing.x : 0.0f;
            ImGui::BeginChild("viewport", ImVec2(available - dockWidth - dockSpacing, viewportHeight), false);
            drawViewport(project, state, flags);
            ImGui::EndChild();
            if (dockModel) {
                static bool swiping = false;
                ImGui::SameLine();
                ImGui::BeginChild("##nanoem.boneDock", ImVec2(dockWidth, viewportHeight), true,
                    ImGuiWindowFlags_NoScrollbar | ImGuiWindowFlags_NoScrollWithMouse);
                const float row = ImGui::GetFrameHeightWithSpacing(), bar = ImGui::GetFrameHeight();
                /* bar kecil di sisi kiri: tahan lalu geser untuk melebarkan atau menyempitkan panel */
                ImGui::Button("##nanoem.boneDock.grip", ImVec2(bar * 0.5f, ImGui::GetContentRegionAvail().y));
                if (ImGui::IsItemActive()) {
                    dockRatio = glm::clamp(
                        dockRatio - ImGui::GetIO().MouseDelta.x / deviceScaleWindowSize.x, 0.18f, 0.40f);
                }
                ImGui::SameLine();
                ImGui::BeginGroup();
                ImGui::AlignTextToFramePadding();
                ImGui::TextUnformatted(model::Bone::nameConstString(dockModel->activeBone(), "-"));
                ImGui::SameLine(ImGui::GetWindowContentRegionMax().x - bar * 1.5f);
                if (ImGui::Button("X###nanoem.boneDock.close", ImVec2(bar * 1.5f, bar))) {
                    g_nanoemBonePanel = 0;
                }
                ImGui::Separator();
                ImGui::PushStyleVar(ImGuiStyleVar_ScrollbarSize, 18.0f * deviceScaleRatio);
                ImGui::BeginChild("##nanoem.boneDock.body", ImVec2(0, 0), false,
                    ImGuiWindowFlags_AlwaysVerticalScrollbar);
                {
                    const nanoem_model_bone_t *bonePtr = dockModel->activeBone();
                    const model::Bone *bone = model::Bone::cast(bonePtr);
                    const float inner = ImGui::GetContentRegionAvail().x;
                    ImGui::TextUnformatted("Posisi");
                    ImGui::PushItemWidth(-1);
                    Vector3 translation(bone ? bone->localUserTranslation() : Constants::kZeroV3);
                    if (handleDragFloat3("##nanoem.boneDock.translation", glm::value_ptr(translation),
                            model::Bone::isMovable(bonePtr), kTranslationStepFactor, 0, 0, "%.2f",
                            ImGuiSliderFlags_None)) {
                        setModelBoneTranslation(translation, bonePtr, dockModel, project);
                    }
                    if (handleVectorValueState(m_boneTranslationValueState)) {
                        nanoem_delete_safe(m_boneTranslationValueState);
                    }
                    ImGui::TextUnformatted("Rotasi");
                    Vector3 orientation(
                        bone ? glm::degrees(glm::eulerAngles(bone->localUserOrientation())) : Constants::kZeroV3);
                    if (handleDragFloat3("##nanoem.boneDock.orientation", glm::value_ptr(orientation),
                            model::Bone::isRotateable(bonePtr), kOrientationStepFactor, -180, 180, "%.1f",
                            ImGuiSliderFlags_None)) {
                        setModelBoneOrientation(glm::radians(orientation), bonePtr, dockModel, project);
                    }
                    if (handleVectorValueState(m_boneOrientationValueState)) {
                        nanoem_delete_safe(m_boneOrientationValueState);
                    }
                    ImGui::PopItemWidth();
                    /* panel Bone dan Morph asli dipakai ulang, jadi fungsinya sama persis */
                    drawBonePanel(ImVec2(inner / 1.3f, row * 9.0f), dockModel, project);
                    drawMorphPanel(ImVec2(inner / 1.7f, row * 9.0f), dockModel, project);
                    /* geser di area kosong untuk scroll vertikal */
                    if (ImGui::IsMouseClicked(ImGuiMouseButton_Left)) {
                        swiping = ImGui::IsWindowHovered(ImGuiHoveredFlags_ChildWindows |
                                      ImGuiHoveredFlags_AllowWhenBlockedByActiveItem) &&
                            !ImGui::IsAnyItemHovered();
                    }
                    if (swiping && ImGui::IsMouseDown(ImGuiMouseButton_Left)) {
                        ImGui::SetScrollY(ImGui::GetScrollY() - ImGui::GetIO().MouseDelta.y);
                    }
                }
                ImGui::EndChild();
                ImGui::PopStyleVar();
                ImGui::EndGroup();
                ImGui::EndChild();
            }
"""
patch(UI, OLD, NEW)

# deklarasi flag, sebelum namespace pertama di ImGuiWindow.cc
with open(UI, encoding="utf-8", errors="surrogateescape") as f:
    src = f.read()
i = src.index("\nnamespace ")
with open(UI, "w", encoding="utf-8", errors="surrogateescape") as f:
    f.write(src[:i] + '\n#include <string>\nextern "C" { extern int g_nanoemBonePanel; }\n' + src[i:])

print("OK: panel Bone + Morph (klik 2x pada bone) terpasang")

#!/usr/bin/env python3
# 29. Panel Bone + Morph: klik 1x menandai bone, klik 2x membuka panel melayang.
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

# --- panel melayang ---
PANEL = r"""
        if (g_nanoemBonePanel && project && project->activeModel()) {
            Model *model = project->activeModel();
            static float posX = 0.70f, posY = 0.10f; /* posisi relatif layar */
            static bool collapsed = false, swiping = false;
            const ImVec2 display = ImGui::GetIO().DisplaySize;
            const ImGuiStyle &style = ImGui::GetStyle();
            const float row = ImGui::GetFrameHeightWithSpacing(), bar = ImGui::GetFrameHeight() * 1.2f;
            const float width = display.x * 0.27f;
            const float height = collapsed ? bar + style.WindowPadding.y * 2 : display.y * 0.62f;
            ImGui::SetNextWindowPos(ImVec2(display.x * posX, display.y * posY), ImGuiCond_Always);
            ImGui::SetNextWindowSize(ImVec2(width, height), ImGuiCond_Always);
            if (ImGui::Begin("##nanoem.bonePanel", nullptr,
                    ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoSavedSettings)) {
                /* bar kecil: tahan lalu geser untuk memindahkan panel */
                const float full = ImGui::GetContentRegionAvail().x;
                const std::string title = std::string("= ") +
                    model::Bone::nameConstString(model->activeBone(), "-") + "###nanoem.bonePanel.bar";
                ImGui::Button(title.c_str(), ImVec2(full - (bar + style.ItemSpacing.x) * 2, bar));
                if (ImGui::IsItemActive()) {
                    const ImVec2 delta = ImGui::GetIO().MouseDelta;
                    posX = glm::clamp(posX + delta.x / display.x, 0.0f, 1.0f - width / display.x);
                    posY = glm::clamp(posY + delta.y / display.y, 0.0f, 0.90f);
                }
                ImGui::SameLine();
                if (ImGui::Button(collapsed ? "+###nanoem.bonePanel.fold" : "-###nanoem.bonePanel.fold", ImVec2(bar, bar))) {
                    collapsed = !collapsed;
                }
                ImGui::SameLine();
                if (ImGui::Button("X###nanoem.bonePanel.close", ImVec2(bar, bar))) {
                    g_nanoemBonePanel = 0;
                }
                if (!collapsed) {
                    ImGui::PushStyleVar(ImGuiStyleVar_ScrollbarSize, 24.0f);
                    ImGui::BeginChild("##nanoem.bonePanel.body", ImVec2(0, 0), false,
                        ImGuiWindowFlags_AlwaysVerticalScrollbar);
                    {
                        const nanoem_model_bone_t *bonePtr = model->activeBone();
                        const model::Bone *bone = model::Bone::cast(bonePtr);
                        const float inner = ImGui::GetContentRegionAvail().x;
                        ImGui::TextUnformatted("Posisi");
                        ImGui::PushItemWidth(-1);
                        Vector3 translation(bone ? bone->localUserTranslation() : Constants::kZeroV3);
                        if (handleDragFloat3("##nanoem.bonePanel.translation", glm::value_ptr(translation),
                                model::Bone::isMovable(bonePtr), kTranslationStepFactor, 0, 0, "%.2f",
                                ImGuiSliderFlags_None)) {
                            setModelBoneTranslation(translation, bonePtr, model, project);
                        }
                        if (handleVectorValueState(m_boneTranslationValueState)) {
                            nanoem_delete_safe(m_boneTranslationValueState);
                        }
                        ImGui::TextUnformatted("Rotasi");
                        Vector3 orientation(
                            bone ? glm::degrees(glm::eulerAngles(bone->localUserOrientation())) : Constants::kZeroV3);
                        if (handleDragFloat3("##nanoem.bonePanel.orientation", glm::value_ptr(orientation),
                                model::Bone::isRotateable(bonePtr), kOrientationStepFactor, -180, 180, "%.1f",
                                ImGuiSliderFlags_None)) {
                            setModelBoneOrientation(glm::radians(orientation), bonePtr, model, project);
                        }
                        if (handleVectorValueState(m_boneOrientationValueState)) {
                            nanoem_delete_safe(m_boneOrientationValueState);
                        }
                        ImGui::PopItemWidth();
                        /* panel Bone dan Morph asli dipakai ulang, jadi fungsinya sama persis */
                        drawBonePanel(ImVec2(inner / 1.3f, row * 10.0f), model, project);
                        drawMorphPanel(ImVec2(inner / 1.7f, row * 9.0f), model, project);
                        /* geser di area kosong untuk scroll vertikal */
                        const ImGuiIO &io = ImGui::GetIO();
                        if (ImGui::IsMouseClicked(ImGuiMouseButton_Left)) {
                            swiping = ImGui::IsWindowHovered(ImGuiHoveredFlags_ChildWindows |
                                          ImGuiHoveredFlags_AllowWhenBlockedByActiveItem) &&
                                !ImGui::IsAnyItemHovered();
                        }
                        if (swiping && ImGui::IsMouseDown(ImGuiMouseButton_Left)) {
                            ImGui::SetScrollY(ImGui::GetScrollY() - io.MouseDelta.y);
                        }
                    }
                    ImGui::EndChild();
                    ImGui::PopStyleVar();
                }
            }
            ImGui::End();
        }
"""
CALL = "        drawMainWindow(deviceScaleWindowSize, project, state, flags, seekable);\n"
patch(UI, CALL, CALL + PANEL)

# deklarasi flag, sebelum namespace pertama di ImGuiWindow.cc
with open(UI, encoding="utf-8", errors="surrogateescape") as f:
    src = f.read()
i = src.index("\nnamespace ")
with open(UI, "w", encoding="utf-8", errors="surrogateescape") as f:
    f.write(src[:i] + '\n#include <string>\nextern "C" { extern int g_nanoemBonePanel; }\n' + src[i:])

print("OK: panel Bone + Morph (klik 2x pada bone) terpasang")

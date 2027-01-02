#!/usr/bin/env python3
# Perbaikan tampilan Mode Kamera. Jalankan SETELAH patch_camera_mode.py
P = "emapp/src/internal/ImGuiWindow.cc"
with open(P, encoding="utf-8", errors="surrogateescape") as f:
    s = f.read()

def patch(old, new):
    global s
    if s.count(old) != 1:
        raise SystemExit("GAGAL: target tidak cocok, tidak ada file yang diubah:\n" + old)
    s = s.replace(old, new)

# badan kamera putih tidak terlihat di latar putih
patch("const Vector4 white(1, 1, 1, 1), yellow(1, 0.85f, 0.2f, 1);",
      "const Vector4 white(0.15f, 0.15f, 0.15f, 1), yellow(1, 0.55f, 0, 1);")
# gizmo diperkecil supaya objek kameranya tidak tertutup
patch("frame.size = unit * 5;", "frame.size = unit * 4;")
patch("rings.size = unit * 3.5f;", "rings.size = unit * 2.6f;")
# jendela pratinjau pindah ke kiri bawah, jauh dari tombol sentuh di kanan
patch("const nanoem_f32_t width = size.x * 0.4f;",
      "const nanoem_f32_t width = size.x * 0.34f,\n"
      "        height = width * size.y / glm::max(size.x, 1.0f) + ImGui::GetFrameHeightWithSpacing() * 6;")
patch("ImVec2(offset.x + size.x - width, offset.y), ImGuiCond_FirstUseEver",
      "ImVec2(offset.x, offset.y + glm::max(size.y - height, 0.0f)), ImGuiCond_FirstUseEver")
patch("ImVec2(width, width * 1.4f)", "ImVec2(width, height)")
patch('ImGui::Begin("Pandangan Kamera")', 'ImGui::Begin("Pandangan Kamera##v2")')

with open(P, "w", encoding="utf-8", errors="surrogateescape") as f:
    f.write(s)
print("OK: tampilan mode kamera diperbaiki")

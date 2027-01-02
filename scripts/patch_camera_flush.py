#!/usr/bin/env python3
# Pratinjau Mode Kamera tidak lagi tercampur view editor. Jalankan SETELAH patch_camera_split.py
P = "emapp/src/Project.cc"
with open(P, encoding="utf-8", errors="surrogateescape") as f:
    s = f.read()

old = """            m_viewportPassBlitter);
        m_renderingShot = false;
"""
new = """            m_viewportPassBlitter);
        /* antrean digabung per render pass: jalankan dulu render shot beserta salinannya,
           baru view editor digambar ke pass yang sama */
        flushAllCommandBuffers();
        m_renderingShot = false;
"""
if s.count(old) != 1:
    raise SystemExit("GAGAL: target tidak cocok, tidak ada file yang diubah")

with open(P, "w", encoding="utf-8", errors="surrogateescape") as f:
    f.write(s.replace(old, new))
print("OK: pratinjau kamera dipisah dari view editor")

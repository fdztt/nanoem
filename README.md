# NanoEM Android

Port Android tidak resmi dari [nanoem](https://github.com/hkrn/nanoem) karya hkrn, aplikasi animasi model MMD.

Port ini dikerjakan dengan izin pembuat nanoem. Ini bukan rilis resmi, jadi **laporkan bug port Android di repository ini**, bukan ke proyek nanoem asli.

Info terkini per **2 Januari 2027**.

## Mode Kamera (baru)

Gaya Mine-imator. Ketuk **Mode Kamera** di atas viewport.

- Sudut pandang editor terpisah dari kamera animasi.
- Kamera tampil sebagai objek 3D dengan gizmo geser dan putar.
- Panel **Pandangan Kamera** di kiri viewport berisi pratinjau, posisi, rotasi, dan FOV.
- Ketuk **Simpan keyframe kamera** sebelum pindah frame, supaya perubahan tidak hilang.
- Scene dirender dua kali saat mode aktif, jadi FPS bisa turun.

## Perubahan terbaru

**Animasi dan timeline**

- Kurva interpolasi **tulang model** dan **kamera** dihitung halus, dan tiap jenis gerak memakai kurvanya sendiri. Ini memperbaiki gerakan patah-patah.
- Nilai **From/To** tidak lagi balik saat pindah frame.
- Panel **Timeline Audio**: marker, seleksi A-B, geser, potong, dan pangkas klip hingga 4 track.
- Garis hijau timeline bisa digeser, dan skala frame bisa diatur dengan scroll.

**Ekspor**

- Dialog ekspor video punya pilihan **From/To** dan **FPS 30/60**.
- Ekspor gambar memakai pose dan kamera yang terlihat di layar, walau belum di-Register.

**Aplikasi**

- Kolom angka mempertahankan nilai yang sedang diedit.
- Form simpan dan New Project memakai kotak teks Android, jadi bisa salin, tempel, dan geser kursor.
- Perbaikan FPS turun saat physics aktif dan area UI yang tampak glitch.
- Log crash kini mencatat jejak kode dan klik terakhir.
- **File > Exit** menutup aplikasi dan menyimpan pengaturan (bukan project).
- Tombol atau gestur **Kembali** diabaikan.
- Di mode kursor, sentuhan di area bebas hanya menggeser kursor.

> Perubahan di atas sudah ada di `scripts/patch_android.py`, tetapi belum semuanya diuji di HP. Kotak teks Android juga membutuhkan `android.yml` terbaru.

## Kebutuhan perangkat

- Android 8.0 ke atas
- Prosesor 64-bit (arm64-v8a)
- OpenGL ES 3.0
- Izin **Akses semua file** untuk NanoEM (aktifkan di Pengaturan HP)

## Folder

| Lokasi | Isi |
|---|---|
| `/sdcard/NanoEM/` | Folder kerja aplikasi |
| `/sdcard/NanoEM/Project/` | Project dan info project |
| `/sdcard/NanoEM/nanoem_debug.log` | Catatan error |
| `input_layout.json` | Tata letak tombol dan pengaturan sentuh |

## Kontrol sentuh

Ketuk ikon **CFG** untuk membuka pengaturan. Ikon itu bisa digeser.

| Mode | Sentuhan di area bebas |
|---|---|
| Kursor (mouse virtual) | 1 jari hanya menggeser kursor. Klik memakai tombol di layar. |
| Sentuh langsung | 1 jari klik dan geser. 2 jari untuk geser dan cubit. |

Tombol di layar: LMB, RMB, MMB, UP, DN, SHF, CTL, HOLD, HIDE, UNDO, REDO, COPY, PASTE, `|<`, PREV, PLAY, NEXT, ESC, KB.

Di panel CFG, Anda bisa mengatur sensitivitas, kecepatan scroll, opasitas, ukuran tombol, getar, serta posisi dan tampil/tidaknya tombol.

## Ekspor video

1. Atur **From** dan **To** di panel Play.
2. Buka menu ekspor video.
3. Periksa From/To, FPS (bawaan 60), dan resolusi (bawaan 720p), lalu tekan **OK**.

Video diekspor sebagai MP4 30 atau 60 fps. Jangan pindah aplikasi atau mengubah ukuran layar selama ekspor. Jika gagal, coba 720p dan periksa `nanoem_debug.log`.

## Build APK

1. Di repository GitHub, isi secret `KEYSTORE_BASE64` dan `KEYSTORE_PASSWORD` (alias kunci: `nanoem`).
2. Buka **Actions > Build NanoEM Android > Run workflow**.
3. Unduh `nanoem-arm64.apk` dari **Releases**.

## Lisensi

Mengikuti lisensi nanoem asli. Lihat `LICENSE.md`.

## Build

APK dibuat lewat GitHub Actions (`.github/workflows/android.yml`). Patch dijalankan berurutan:

1. `scripts/patch_android.py`
2. `scripts/patch_bone_panel.py`
3. `scripts/patch_gizmo3d.py`
4. `scripts/patch_tambahan.py`
5. `scripts/patch_camera_mode.py`
6. `scripts/patch_camera_fix.py`
7. `scripts/patch_camera_split.py`
8. `scripts/patch_camera_flush.py`

Patch baru ditambahkan di urutan paling bawah.

## Melaporkan bug

Buat Issue berisi tipe HP, versi Android, langkah memunculkan bug, screenshot, dan `nanoem_debug.log`. Hapus log lama sebelum mengulang bug. Log memuat nama file dan folder di HP Anda, jadi periksa dulu sebelum diunggah.

## Kredit dan lisensi

- [nanoem](https://github.com/hkrn/nanoem) karya **hkrn**.
- Komponen `nanoem` berlisensi [MIT](LICENSE.MIT).
- Komponen `emapp`, `sapp`, `glfw`, `win32`, dan `macos` berlisensi [MPL](LICENSE.MPL).

Model, motion, dan audio mengikuti aturan pembuatnya masing-masing dan bukan bagian dari lisensi di atas.

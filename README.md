# NanoEM Android (Beta)

Port [nanoem](https://github.com/hkrn/nanoem), editor motion yang kompatibel dengan MikuMikuDance (MMD), ke Android.

> Status: **beta**. Sebagian fitur masih perlu dites di HP.

## Kebutuhan

- Android 8.0 (API 26) atau lebih baru
- Perangkat arm64-v8a dengan OpenGL ES 3.0
- Izin **Akses semua file** (aktifkan di pengaturan aplikasi Android)

## Build (GitHub Actions)

1. Isi secret repo: `KEYSTORE_BASE64` dan `KEYSTORE_PASSWORD` (alias key: `nanoem`).
2. Buka tab **Actions** > **Build NanoEM Android** > **Run workflow**.
3. Unduh `nanoem-arm64.apk` dari **Releases** (`build-<nomor>`).

File utama:

- `.github/workflows/android.yml`: proses build dan `NanoActivity.java`
- `scripts/patch_android.py`: semua penyesuaian Android

## Kontrol (mode Kursor)

| Gerakan | Fungsi |
|---|---|
| Geser 1 jari | Gerakkan kursor |
| Ketuk | Klik kiri |
| Tahan | Klik kanan |
| Ketuk lalu geser | Drag |
| Geser 2 jari | Drag klik tengah |
| Cubit | Scroll / zoom |

Tombol **CFG** membuka pengaturan: mode sentuh, getar, sensitivitas, kecepatan scroll, opasitas, ukuran, dan posisi tombol.

## Fitur

Nomor = bagian di `patch_android.py`.

| Kelompok | Fitur |
|---|---|
| Kontrol dan tampilan | Kontrol Sentuh (1), Menu Gear (5), UI Scale (16), Viewport (17), Keyboard & Getar (18), From/To (22), Kotak Teks (25), Kolom Angka (26), UI Bolong (27), Exit (28) |
| File | File Browser (6, 7), Form Simpan (13), New Project (13b) |
| Model dan grafis | Tekstur (8, 10), Teks Jepang (11, 12), Bayangan Lantai (19) |
| Video, audio, physics | Export MP4 (14), Fix Export (15, 20), Sync Audio (21), FPS Physics (24) |
| Sistem | Dasar Android (2-4), Log (8b, 9), Jejak Crash (23) |

## Folder

Semua ada di `/sdcard/NanoEM/`:

- `Project`, `Model`, `Motion Model`, `Pose`
- `Motion Kamera`, `Motion Cahaya`
- `Video` (MP4), `Gambar` (PNG/JPG)
- `nanoem_debug.log`: log error dan crash
- `input_layout.json`: pengaturan tombol
- `ui_scale.txt`: ukuran tampilan

## Catatan

- **Exit** tidak menyimpan project. Simpan dulu sebelum keluar.
- Kotak teks di form dibatasi 60 karakter.
- Ekspor video disarankan 720p.
- **UI Scale** berlaku setelah aplikasi dibuka ulang.

## Lapor Bug

Sebut nama fitur dan masalahnya, lalu lampirkan `nanoem_debug.log`.

## Kredit

Berdasarkan [nanoem](https://github.com/hkrn/nanoem) oleh hkrn. Lisensi mengikuti berkas lisensi proyek asli.

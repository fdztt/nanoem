# NanoEM Android

Port Android tidak resmi dari [nanoem](https://github.com/hkrn/nanoem) karya hkrn, aplikasi animasi model MMD.

Info terkini per **31 Desember 2026**.

## Perubahan terbaru

- Tombol atau gestur **Kembali** diabaikan, jadi aplikasi tidak tertutup tanpa sengaja. Keluar lewat **File > Exit**.
- Di mode kursor, sentuhan di area bebas hanya menggeser kursor. Ketuk, tahan, ketuk lalu geser, geser 2 jari, dan cubit dimatikan.
- Ekspor video mengikuti **From/To** dari panel Play.
- Mengubah angka From/To otomatis mengaktifkan kotak centangnya.

> Perubahan di atas sudah diterapkan di `scripts/patch_android.py`, tetapi belum diuji di HP.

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
3. Periksa rentang dan resolusi (bawaan 720p), lalu lanjutkan.

Video diekspor sebagai MP4 60 fps. Jika gagal, coba 720p dan periksa `nanoem_debug.log`.

## Build APK

1. Di repository GitHub, isi secret `KEYSTORE_BASE64` dan `KEYSTORE_PASSWORD` (alias kunci: `nanoem`).
2. Buka **Actions > Build NanoEM Android > Run workflow**.
3. Unduh `nanoem-arm64.apk` dari **Releases**.

## Lisensi

Mengikuti lisensi nanoem asli. Lihat `LICENSE.md`.

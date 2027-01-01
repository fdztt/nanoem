# NanoEM Android

Port Android tidak resmi dari [nanoem](https://github.com/hkrn/nanoem) karya hkrn, aplikasi animasi model MMD.

Info terkini per **1 Januari 2027**.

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

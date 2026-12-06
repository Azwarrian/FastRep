# Fast Rep

Fast Rep adalah aplikasi sederhana untuk melaporkan kerusakan fasilitas. Backend memakai Django untuk menyediakan halaman dan API. Data pengguna serta laporan disimpan di file JSON, bukan database SQL.

## Menjalankan aplikasi

Pastikan Python 3.10 atau lebih baru tersedia. Jalankan perintah berikut dari folder `fastrep`:

```bash
python -m venv .venv
```

Aktifkan lingkungan virtual, lalu pasang kebutuhan dan jalankan aplikasi:

```bash
pip install -r requirements.txt
python manage.py runserver 127.0.0.1:8000
```

Di Windows, jalankan `run_local.bat`. Tidak perlu menjalankan perintah migrasi.
Buka `http://127.0.0.1:8000/`.

Untuk masuk sebagai admin, buat akun sendiri dari terminal:

```bash
python manage.py create_fastrep_admin
```

Masukkan username, nama lengkap, dan password saat diminta. Password tidak ditampilkan dan disimpan dalam bentuk hash. Tidak ada akun admin atau password bawaan.

## Penyimpanan data

File data dibuat di `data/fastrep.json` saat data pertama kali ditulis. Lokasinya dapat diganti dengan variabel lingkungan `FASTREP_DATA_FILE`. Foto laporan disimpan di `media/reports/`.

Penyimpanan JSON ini cocok untuk demo dan pengembangan lokal, bukan layanan produksi atau pemakaian banyak server. Jalankan hanya satu proses aplikasi untuk mencegah penulisan bersamaan, dan buat salinan cadangan file JSON serta foto secara berkala. Untuk penggunaan nyata dengan banyak pengguna, pindahkan penyimpanan ke database.

Token login berlaku selama 24 jam dan dihapus dari sesi browser saat keluar. Jika `DJANGO_SECRET_KEY` tidak diatur, aplikasi membuat kunci sementara setiap kali dijalankan; setelah restart, pengguna perlu masuk kembali. Untuk server yang dipakai bersama, atur `DJANGO_SECRET_KEY` sebagai variabel lingkungan dan gunakan HTTPS.

## API utama

Semua endpoint API berada di `/api/`. Login mengembalikan token; kirim token tersebut pada header `Authorization: Bearer <token>` untuk endpoint yang memerlukan login.

| Method | Endpoint | Keterangan |
|---|---|---|
| `GET` | `/api/health/` | Memeriksa server |
| `GET` | `/api/categories/` | Melihat kategori laporan |
| `GET` | `/api/facilities/` | Melihat fasilitas |
| `POST` | `/api/auth/register/` | Membuat akun pengguna |
| `POST` | `/api/auth/login/` | Masuk dan menerima token |
| `POST` | `/api/auth/logout/` | Keluar dan membatalkan token |
| `GET` | `/api/auth/me/` | Melihat akun yang sedang masuk |
| `GET` | `/api/dashboard/stats/` | Melihat ringkasan laporan |
| `GET` / `POST` | `/api/reports/` | Melihat atau membuat laporan |
| `GET` / `PATCH` / `DELETE` | `/api/reports/<id>/` | Melihat, memperbarui status sebagai admin, atau menghapus laporan |
| `PATCH` | `/api/reports/<id>/status/` | Memperbarui status sebagai admin |

Pengguna hanya dapat melihat laporan miliknya sendiri. Admin yang dibuat melalui perintah di atas dapat melihat semua laporan dan memperbarui status. API menerima foto sebagai data URL base64 atau unggahan multipart.

## Tes

Jalankan tes API dengan:

```bash
python manage.py test
```

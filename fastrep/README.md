# Fast Rep — Layanan Pelaporan Fasilitas Rusak (Fullstack Django + PostgreSQL / SQLite)

Aplikasi web pelaporan kerusakan fasilitas lengkap dengan **Frontend**, **Backend Django**, **REST API**, dan **Database** (mendukung **SQLite** siap jalan langsung di local maupun **PostgreSQL** sesuai `database/schema.sql`).

---

## Cara Deploy & Jalankan di Local (Paling Cepat — SQLite)

Pastikan Python 3.10+ sudah terpasang, lalu jalankan di folder proyek:

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Atau di Windows cukup double-click / jalankan `run_local.bat`.

Buka browser ke: **http://127.0.0.1:8000/**

> **Akun Demo Admin bawaan:** `admin` / `admin123` (sudah otomatis dibuat saat migrasi/database siap pakai).

---

## Cara Deploy Local dengan PostgreSQL (`database/schema.sql`)

### Opsi A: Menggunakan PostgreSQL Local
1. Buat database PostgreSQL bernama `fastrep` dan jalankan skema asli Anda:
   ```bash
   createdb fastrep
   psql -d fastrep -f database/schema.sql
   ```
2. Install driver PostgreSQL & salin `.env`:
   ```bash
   pip install -r requirements.txt "psycopg[binary]>=3.2"
   cp .env.example .env
   ```
3. Ubah `DB_ENGINE=postgresql` di `.env` dan sesuaikan `POSTGRES_*`.
4. Sinkronkan tabel Django admin/session tanpa menimpa tabel `schema.sql`:
   ```bash
   python manage.py migrate --fake reports 0002
   python manage.py migrate
   python manage.py runserver 127.0.0.1:8000
   ```

### Opsi B: Menggunakan Docker Compose (PostgreSQL 16 + Django)
```bash
docker compose up --build
```

---

## Dokumentasi REST API (`/api/`)

Semua endpoint mendukung **Session Cookie** (dipakai otomatis oleh frontend `index.html`) maupun **Bearer Token** (`Authorization: Bearer <token>`).

| Method | Endpoint | Keterangan | Akses |
|---|---|---|---|
| `GET` | `/api/health/` | Health check server | Publik |
| `POST` | `/api/auth/register/` | Daftar akun pengguna baru (`full`, `name`, `password`) | Publik |
| `POST` | `/api/auth/login/` | Login (`name`, `password`, opsional `role`) -> mengembalikan `user` & `token` | Publik |
| `POST` | `/api/auth/logout/` | Keluar dari sesi | Publik |
| `GET` | `/api/auth/me/` | Profil pengguna yang sedang login | Login |
| `GET` | `/api/categories/` | Daftar kategori barang (`report_categories`) | Publik |
| `GET` | `/api/damage-categories/` | Daftar jenis kerusakan (`damage_categories`) | Publik |
| `GET`/`POST` | `/api/facilities/` | Daftar / tambah master fasilitas (`facilities`) | Publik GET / Admin POST |
| `GET` | `/api/dashboard/stats/` | Ringkasan statistik & laporan terbaru/perlu ditangani | Login |
| `GET`/`POST` | `/api/reports/` | Daftar laporan (filter `?status=`, `?q=`, `?urgensi=`) / Buat laporan baru (JSON base64 atau `multipart/form-data`) | Login |
| `GET`/`PATCH`/`DELETE` | `/api/reports/<id>/` | Detail laporan lengkap, ubah status (Admin), atau hapus laporan | Pemilik / Admin |
| `PATCH` | `/api/reports/<id>/status/` | Update `status` & `note` + otomatis membuat riwayat status & notifikasi | Admin |
| `GET`/`POST` | `/api/reports/<id>/verifications/` | Riwayat & tambah verifikasi laporan (`report_verifications`) | Pemilik / Admin |
| `GET`/`POST` | `/api/reports/<id>/tasks/` | Daftar & buat tugas perbaikan teknisi (`repair_tasks`) | Pemilik / Admin |
| `PATCH` | `/api/tasks/<task_id>/` | Update progres & tindakan tugas perbaikan | Admin |
| `GET`/`POST` | `/api/reports/<id>/ai-analyses/` | Hasil analisis & deteksi AI (`ai_analyses`, `ai_detections`) | Pemilik / Admin |
| `GET` | `/api/notifications/` | Daftar notifikasi pelapor (`notifications`) | Login |
| `POST` | `/api/notifications/<id>/read/` | Tandai notifikasi sudah dibaca | Login |

---

## Menjalankan Unit & Integration Test

```bash
python manage.py test
```

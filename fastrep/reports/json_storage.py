"""Small, single-process JSON storage for the Fast Rep demo backend."""
import base64
import binascii
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from django.conf import settings
from PIL import Image, UnidentifiedImageError


class StorageError(Exception):
    """Raised when the JSON data file cannot be read or safely written."""


DEFAULT_CATEGORIES = [
    {"id": 1, "nama": "Listrik", "ikon": "💡", "urutan": 1},
    {"id": 2, "nama": "AC & pendingin", "ikon": "❄️", "urutan": 2},
    {"id": 3, "nama": "Furnitur", "ikon": "🪑", "urutan": 3},
    {"id": 4, "nama": "Komputer & elektronik", "ikon": "💻", "urutan": 4},
    {"id": 5, "nama": "Air & sanitasi", "ikon": "🚰", "urutan": 5},
    {"id": 6, "nama": "Bangunan", "ikon": "🧱", "urutan": 6},
    {"id": 7, "nama": "Lainnya", "ikon": "🔧", "urutan": 7},
]

_lock = threading.RLock()


def data_file() -> Path:
    configured = getattr(settings, "FASTREP_DATA_FILE", "")
    return Path(configured) if configured else Path(settings.BASE_DIR) / "data" / "fastrep.json"


def _empty_data():
    return {
        "next_user_id": 1,
        "next_report_id": 1,
        "users": [],
        "reports": [],
        "categories": DEFAULT_CATEGORIES,
        "facilities": [],
    }


def _read_file(path: Path):
    if not path.exists():
        return _empty_data()
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise StorageError("File data JSON tidak dapat dibaca. Periksa format dan izin file.") from exc
    required = {"next_user_id", "next_report_id", "users", "reports", "categories", "facilities"}
    if (
        not isinstance(value, dict)
        or not required.issubset(value)
        or not isinstance(value["users"], list)
        or not isinstance(value["reports"], list)
        or not isinstance(value["categories"], list)
        or not isinstance(value["facilities"], list)
        or not isinstance(value["next_user_id"], int)
        or not isinstance(value["next_report_id"], int)
    ):
        raise StorageError("Struktur file data JSON tidak sesuai.")
    return value


def read_data():
    with _lock:
        return _read_file(data_file())


def update_data(update):
    """Apply one update and atomically replace the data file."""
    with _lock:
        path = data_file()
        data = _read_file(path)
        result = update(data)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        try:
            temp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temp_path, path)
        except OSError as exc:
            try:
                temp_path.unlink()
            except FileNotFoundError:
                pass
            raise StorageError("File data JSON tidak dapat disimpan. Periksa izin dan ruang penyimpanan.") from exc
        return result


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def now_millis():
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def save_report_image(data_url: str):
    if not isinstance(data_url, str) or not data_url.startswith("data:image/") or ";base64," not in data_url:
        raise ValueError("Format foto harus berupa gambar yang valid.")
    header, encoded = data_url.split(";base64,", 1)
    if len(encoded) > 21 * 1024 * 1024:
        raise ValueError("Ukuran foto maksimal 15 MB.")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Data foto tidak valid.") from exc
    return _save_image_bytes(raw)


def save_uploaded_image(uploaded_file):
    if uploaded_file.size > 15 * 1024 * 1024:
        raise ValueError("Ukuran foto maksimal 15 MB.")
    return _save_image_bytes(uploaded_file.read())


def _save_image_bytes(raw):
    if not raw or len(raw) > 15 * 1024 * 1024:
        raise ValueError("Ukuran foto maksimal 15 MB.")
    try:
        with Image.open(BytesIO(raw)) as image:
            if image.width * image.height > 25_000_000:
                raise ValueError("Resolusi foto terlalu besar.")
            image.load()
            image = image.convert("RGB")
            image.thumbnail((800, 800), Image.Resampling.LANCZOS)
            output = BytesIO()
            image.save(output, format="JPEG", quality=80, optimize=True)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise ValueError("File foto tidak valid atau rusak.") from exc

    media_dir = Path(settings.MEDIA_ROOT) / "reports"
    filename = f"{uuid.uuid4().hex}.jpg"
    try:
        media_dir.mkdir(parents=True, exist_ok=True)
        (media_dir / filename).write_bytes(output.getvalue())
    except OSError as exc:
        raise StorageError("Foto tidak dapat disimpan. Periksa izin dan ruang penyimpanan.") from exc
    return f"{settings.MEDIA_URL.rstrip('/')}/reports/{filename}"


def delete_report_image(url):
    prefix = f"{settings.MEDIA_URL.rstrip('/')}/reports/"
    if not isinstance(url, str) or not url.startswith(prefix):
        return
    filename = url[len(prefix):]
    if not filename or Path(filename).name != filename:
        return
    target = Path(settings.MEDIA_ROOT) / "reports" / filename
    try:
        target.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise StorageError("Laporan sudah dihapus, tetapi file fotonya tidak dapat dihapus.") from exc

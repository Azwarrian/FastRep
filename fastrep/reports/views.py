"""JSON-backed REST API views and the Fast Rep web app entry point."""
import datetime as dt
import json
import re
from functools import wraps

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from .auth import (
    api_admin_required,
    api_login_required,
    create_access_token,
    get_request_user,
    hash_password,
    is_admin_role,
    verify_password,
)
from .json_storage import (
    StorageError,
    delete_report_image,
    now_iso,
    now_millis,
    read_data,
    save_report_image,
    save_uploaded_image,
    update_data,
)

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.]{3,20}$")
STATUSES = ("Menunggu", "Diproses", "Selesai")
URGENCIES = ("Rendah", "Sedang", "Tinggi")


class BadInput(Exception):
    """Raised when an API request body is malformed."""


def _error(message, status=400):
    return JsonResponse({"detail": message}, status=status)


def _api_errors(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        try:
            return view_func(request, *args, **kwargs)
        except BadInput as exc:
            return _error(str(exc))
        except StorageError as exc:
            return _error(str(exc), status=500)

    return wrapper


def _json_body(request):
    if not request.body:
        return {}
    try:
        value = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BadInput("Isi permintaan JSON tidak valid.") from exc
    if not isinstance(value, dict):
        raise BadInput("Isi permintaan harus berupa objek JSON.")
    return value


def _public_user(user, report_count=0):
    return {
        "id": user["id"],
        "name": user["name"],
        "full": user["full"],
        "role": user["role"],
        "nomor_identitas": user.get("nomor_identitas"),
        "is_active": user.get("is_active", True),
        "at": user["at"],
        "created_at": user["created_at"],
        "report_count": report_count,
    }


def _report_for_client(report):
    return {key: value for key, value in report.items() if key != "user_id"}


def _visible_reports(data, user):
    reports = data["reports"]
    if not is_admin_role(user):
        reports = [report for report in reports if report["user_id"] == user["id"]]
    return reports


def _get_report(data, report_id):
    return next((item for item in data["reports"] if item["id"] == report_id), None)


def _count_user_reports(data, user):
    return len(_visible_reports(data, user))


@require_http_methods(["GET"])
def index_view(request):
    """Serve the Fast Rep single-page app."""
    return render(request, "index.html")


@_api_errors
@require_http_methods(["GET"])
def health_view(request):
    return JsonResponse({"status": "ok", "service": "fastrep-api"})


@_api_errors
@require_http_methods(["POST"])
def auth_register_view(request):
    data = _json_body(request)
    full = str(data.get("full") or data.get("nama_lengkap") or "").strip()
    username = str(data.get("name") or data.get("username") or "").strip()
    password = str(data.get("password") or "")
    if len(full) < 3 or len(full) > 100:
        return _error("Nama lengkap harus terdiri dari 3 sampai 100 karakter.")
    if not USERNAME_RE.fullmatch(username):
        return _error("Username harus terdiri dari 3–20 huruf, angka, titik, atau garis bawah.")
    if len(password) < 6 or len(password) > 128:
        return _error("Password harus terdiri dari 6 sampai 128 karakter.")

    created = {}

    def add_user(state):
        if any(user["name"].casefold() == username.casefold() for user in state["users"]):
            return False
        user_id = state["next_user_id"]
        created.update({
            "id": user_id,
            "name": username,
            "full": full,
            "password_hash": hash_password(password),
            "role": "user",
            "token_version": 0,
            "nomor_identitas": str(data.get("nomor_identitas") or "").strip() or None,
            "is_active": True,
            "at": now_millis(),
            "created_at": now_iso(),
        })
        state["next_user_id"] += 1
        state["users"].append(created.copy())
        return True

    if not update_data(add_user):
        return _error("Username sudah dipakai. Pilih username lain.", status=409)
    user = _public_user(created)
    return JsonResponse({"user": user, "token": create_access_token(created)}, status=201)


@_api_errors
@require_http_methods(["POST"])
def auth_login_view(request):
    data = _json_body(request)
    username = str(data.get("name") or data.get("username") or "").strip()
    password = str(data.get("password") or "")
    requested_role = str(data.get("role") or "").strip()
    if not username or not password:
        return _error("Isi username dan password.")

    user = next(
        (item for item in read_data()["users"] if item["name"].casefold() == username.casefold()),
        None,
    )
    if not user or not user.get("is_active", True) or not verify_password(password, user.get("password_hash", "")):
        return _error("Username, password, atau peran tidak sesuai.", status=401)
    if requested_role == "user" and user["role"] != "user":
        return _error("Username, password, atau peran tidak sesuai.", status=401)
    if requested_role == "admin" and not is_admin_role(user):
        return _error("Username, password, atau peran tidak sesuai.", status=401)
    if requested_role and requested_role not in ("user", "admin"):
        return _error("Peran akun tidak valid.")

    state = read_data()
    report_count = _count_user_reports(state, user)
    return JsonResponse({"user": _public_user(user, report_count), "token": create_access_token(user)})


@_api_errors
@api_login_required
@require_http_methods(["POST"])
def auth_logout_view(request):
    user_id = request.api_user["id"]

    def revoke_tokens(data):
        user = next((item for item in data["users"] if item["id"] == user_id), None)
        if user:
            user["token_version"] = user.get("token_version", 0) + 1

    update_data(revoke_tokens)
    return JsonResponse({"detail": "Berhasil keluar."})


@_api_errors
@require_http_methods(["GET"])
def auth_me_view(request):
    user = get_request_user(request)
    if not user:
        return JsonResponse({"user": None})
    return JsonResponse({"user": _public_user(user, _count_user_reports(read_data(), user))})


@_api_errors
@require_http_methods(["GET"])
def categories_list_view(request):
    data = read_data()
    categories = sorted(data["categories"], key=lambda item: (item["urutan"], item["id"]))
    return JsonResponse({"results": categories})


@_api_errors
@require_http_methods(["GET"])
def facilities_view(request):
    facilities = [item for item in read_data()["facilities"] if item.get("is_active", True)]
    return JsonResponse({"results": sorted(facilities, key=lambda item: item["kode"])})


@_api_errors
@api_login_required
@require_http_methods(["GET"])
def dashboard_stats_view(request):
    user = request.api_user
    reports = _visible_reports(read_data(), user)
    counts = {status: sum(report["status"] == status for report in reports) for status in STATUSES}
    if is_admin_role(user):
        urgency_order = {"Tinggi": 0, "Sedang": 1, "Rendah": 2}
        recent = sorted(
            (report for report in reports if report["status"] != "Selesai"),
            key=lambda report: (urgency_order.get(report["urg"], 1), report["at"]),
        )[:5]
    else:
        recent = sorted(reports, key=lambda report: report["at"], reverse=True)[:5]
    return JsonResponse({
        "total": len(reports),
        "menunggu": counts["Menunggu"],
        "diproses": counts["Diproses"],
        "selesai": counts["Selesai"],
        "recent": [_report_for_client(report) for report in recent],
    })


@_api_errors
@api_login_required
@require_http_methods(["GET", "POST"])
def reports_list_create_view(request):
    user = request.api_user
    if request.method == "GET":
        data = read_data()
        reports = _visible_reports(data, user)
        status_filter = request.GET.get("status", "").strip()
        urgency_filter = request.GET.get("urgensi", "").strip()
        search = request.GET.get("q", "").strip().casefold()
        if status_filter and status_filter != "Semua":
            if status_filter not in STATUSES:
                return _error("Filter status tidak valid.")
            reports = [report for report in reports if report["status"] == status_filter]
        if urgency_filter:
            reports = [report for report in reports if report["urg"] == urgency_filter]
        if search:
            reports = [
                report for report in reports
                if search in " ".join(str(report.get(key, "")) for key in ("nama", "lokasi", "no", "kat", "user", "desk")).casefold()
            ]
        reports.sort(key=lambda report: report["at"], reverse=True)
        return JsonResponse({"results": [_report_for_client(report) for report in reports]})

    if request.content_type and request.content_type.startswith("multipart/form-data"):
        data = request.POST
        uploaded_file = request.FILES.get("foto") or request.FILES.get("image")
        photo_data = ""
    else:
        data = _json_body(request)
        uploaded_file = None
        photo_data = data.get("foto", "")

    name = str(data.get("nama") or data.get("nama_barang") or "").strip()
    category_input = data.get("kat") or data.get("kategori") or data.get("id_kategori")
    location = str(data.get("lokasi") or data.get("lokasi_barang") or "").strip()
    date_text = str(data.get("tgl") or data.get("tanggal_kerusakan") or "").strip()
    urgency = str(data.get("urg") or data.get("tingkat_urgensi") or "Sedang").strip()
    description = str(data.get("desk") or data.get("deskripsi_kerusakan") or "").strip()
    if not name or len(name) > 80:
        return _error("Nama barang wajib diisi dan maksimal 80 karakter.")
    if not location or len(location) > 80:
        return _error("Lokasi wajib diisi dan maksimal 80 karakter.")
    if len(description) > 300:
        return _error("Deskripsi kerusakan maksimal 300 karakter.")
    if urgency not in URGENCIES:
        return _error("Tingkat urgensi harus Rendah, Sedang, atau Tinggi.")

    data_snapshot = read_data()
    category = None
    for item in data_snapshot["categories"]:
        if str(item["id"]) == str(category_input) or item["nama"].casefold() == str(category_input or "").strip().casefold():
            category = item
            break
    if not category:
        return _error("Kategori barang tidak valid atau wajib dipilih.")
    try:
        damage_date = dt.date.fromisoformat(date_text) if date_text else dt.date.today()
    except ValueError:
        return _error("Format tanggal kerusakan harus YYYY-MM-DD.")
    if damage_date > dt.date.today():
        return _error("Tanggal kerusakan tidak boleh di masa depan.")
    if not uploaded_file and not photo_data:
        return _error("Unggah foto kerusakan terlebih dahulu.")
    try:
        photo_url = save_uploaded_image(uploaded_file) if uploaded_file else save_report_image(photo_data)
    except ValueError as exc:
        return _error(str(exc))

    created = {}

    def add_report(state):
        report_id = state["next_report_id"]
        created.update({
            "id": report_id,
            "no": f"FR-{report_id:04d}" if report_id < 10000 else f"FR-{report_id}",
            "user_id": user["id"],
            "user": user["name"],
            "user_full": user["full"],
            "nama": name,
            "kat": category["nama"],
            "kat_id": category["id"],
            "kat_ikon": category.get("ikon") or "🔧",
            "fasilitas_id": None,
            "lokasi": location,
            "tgl": damage_date.isoformat(),
            "urg": urgency,
            "desk": description,
            "foto": photo_url,
            "status": "Menunggu",
            "at": now_millis(),
            "waktu_dibuat": now_iso(),
            "updated_at": now_iso(),
            "log": [{
                "id": 1,
                "s": "Menunggu",
                "status_sebelum": None,
                "status_sesudah": "Menunggu",
                "at": now_millis(),
                "diubah_pada": now_iso(),
                "by": user["name"],
                "note": "Laporan dibuat",
            }],
        })
        state["next_report_id"] += 1
        state["reports"].append(created.copy())

    try:
        update_data(add_report)
    except StorageError:
        delete_report_image(photo_url)
        raise
    return JsonResponse(_report_for_client(created), status=201)


@_api_errors
@api_login_required
@require_http_methods(["GET", "PATCH", "DELETE"])
def report_detail_view(request, report_id):
    state = read_data()
    report = _get_report(state, report_id)
    if not report:
        return _error("Laporan tidak ditemukan.", status=404)
    user = request.api_user
    if not is_admin_role(user) and report["user_id"] != user["id"]:
        return _error("Anda tidak memiliki akses ke laporan ini.", status=403)
    if request.method == "GET":
        return JsonResponse(_report_for_client(report))
    if request.method == "PATCH":
        if not is_admin_role(user):
            return _error("Hanya admin yang dapat memperbarui status laporan.", status=403)
        return _apply_status_update(request, report_id, user)
    if not is_admin_role(user) and report["status"] != "Menunggu":
        return _error("Laporan yang sudah diproses atau selesai tidak dapat dihapus.", status=403)
    image = report.get("foto")
    def remove_report(current):
        stored_report = _get_report(current, report_id)
        if not stored_report:
            return False
        current["reports"].remove(stored_report)
        return True

    if not update_data(remove_report):
        return _error("Laporan tidak ditemukan.", status=404)
    delete_report_image(image)
    return JsonResponse({"detail": "Laporan dihapus."})


@_api_errors
@api_admin_required
@require_http_methods(["PATCH", "POST"])
def report_status_update_view(request, report_id):
    return _apply_status_update(request, report_id, request.api_user)


def _apply_status_update(request, report_id, admin_user):
    data = _json_body(request)
    new_status = str(data.get("status") or data.get("status_laporan") or "").strip()
    note = str(data.get("note") or data.get("catatan") or "").strip()
    if new_status not in STATUSES:
        return _error("Status harus Menunggu, Diproses, atau Selesai.")
    if len(note) > 200:
        return _error("Catatan untuk pelapor maksimal 200 karakter.")

    updated = {}

    def change_report(state):
        report = _get_report(state, report_id)
        if not report:
            return False
        if new_status == report["status"] and not note:
            return None
        timestamp = now_iso()
        previous_status = report["status"]
        report["status"] = new_status
        report["updated_at"] = timestamp
        report["log"].append({
            "id": len(report["log"]) + 1,
            "s": new_status,
            "status_sebelum": previous_status,
            "status_sesudah": new_status,
            "at": now_millis(),
            "diubah_pada": timestamp,
            "by": admin_user["name"],
            "note": note,
        })
        updated.update(report)
        return True

    result = update_data(change_report)
    if result is False:
        return _error("Laporan tidak ditemukan.", status=404)
    if result is None:
        return _error("Belum ada perubahan.")
    return JsonResponse(_report_for_client(updated))

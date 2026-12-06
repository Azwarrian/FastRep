"""Password and signed-token helpers for JSON-backed Fast Rep accounts."""
from functools import wraps

from django.contrib.auth.hashers import check_password, make_password
from django.core import signing
from django.http import JsonResponse

from .json_storage import read_data

TOKEN_SALT = "fastrep.api.token.v1"
TOKEN_MAX_AGE_SECONDS = 60 * 60 * 24
PRIVILEGED_ROLES = {"admin", "petugas", "kaprodi"}


def hash_password(raw_password):
    return make_password(raw_password)


def verify_password(raw_password, stored_hash):
    return bool(stored_hash and check_password(raw_password, stored_hash))


def create_access_token(user):
    return signing.dumps(
        {"uid": user["id"], "version": user.get("token_version", 0)},
        salt=TOKEN_SALT,
        compress=True,
    )


def get_request_user(request):
    auth_header = request.headers.get("Authorization", "").strip()
    parts = auth_header.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    try:
        payload = signing.loads(parts[1], salt=TOKEN_SALT, max_age=TOKEN_MAX_AGE_SECONDS)
    except signing.BadSignature:
        return None
    user_id = payload.get("uid")
    if not isinstance(user_id, int):
        return None
    user = next((item for item in read_data()["users"] if item["id"] == user_id), None)
    if not user or not user.get("is_active", True):
        return None
    return user if payload.get("version", 0) == user.get("token_version", 0) else None


def is_admin_role(user):
    return bool(user and user.get("role") in PRIVILEGED_ROLES)


def api_login_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        user = get_request_user(request)
        if not user:
            return JsonResponse({"detail": "Autentikasi diperlukan. Silakan masuk terlebih dahulu."}, status=401)
        request.api_user = user
        return view_func(request, *args, **kwargs)

    return wrapper


def api_admin_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        user = get_request_user(request)
        if not user:
            return JsonResponse({"detail": "Autentikasi diperlukan. Silakan masuk terlebih dahulu."}, status=401)
        if not is_admin_role(user):
            return JsonResponse({"detail": "Akses ditolak. Hanya admin yang diizinkan."}, status=403)
        request.api_user = user
        return view_func(request, *args, **kwargs)

    return wrapper

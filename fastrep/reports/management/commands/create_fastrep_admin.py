"""Create a JSON-backed administrator without a built-in password."""
import getpass

from django.core.management.base import BaseCommand, CommandError

from reports.auth import hash_password
from reports.json_storage import now_iso, now_millis, update_data
from reports.views import USERNAME_RE


class Command(BaseCommand):
    help = "Create an administrator account for the JSON-backed Fast Rep API."

    def handle(self, *args, **options):
        username = input("Username admin: ").strip()
        full_name = input("Nama lengkap: ").strip()
        password = getpass.getpass("Password: ")
        repeated = getpass.getpass("Ulangi password: ")

        if not USERNAME_RE.fullmatch(username):
            raise CommandError("Username harus terdiri dari 3–20 huruf, angka, titik, atau garis bawah.")
        if len(full_name) < 3 or len(full_name) > 100:
            raise CommandError("Nama lengkap harus terdiri dari 3 sampai 100 karakter.")
        if len(password) < 6 or len(password) > 128:
            raise CommandError("Password harus terdiri dari 6 sampai 128 karakter.")
        if password != repeated:
            raise CommandError("Password tidak sama.")

        admin = {
            "id": None,
            "name": username,
            "full": full_name,
            "password_hash": hash_password(password),
            "role": "admin",
            "token_version": 0,
            "nomor_identitas": None,
            "is_active": True,
            "at": now_millis(),
            "created_at": now_iso(),
        }

        def add_admin(data):
            if any(user["name"].casefold() == username.casefold() for user in data["users"]):
                raise CommandError("Username sudah dipakai.")
            admin["id"] = data["next_user_id"]
            data["next_user_id"] += 1
            data["users"].append(admin.copy())

        update_data(add_admin)
        self.stdout.write(self.style.SUCCESS(f"Akun admin {username} berhasil dibuat."))

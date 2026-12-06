import base64
import datetime as dt
import io
import json
import os
import tempfile
from io import BytesIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import Client, SimpleTestCase, override_settings
from PIL import Image

from .auth import hash_password
from .json_storage import read_data, update_data


def _photo_data_url():
    buffer = BytesIO()
    Image.new("RGB", (40, 30), (30, 120, 200)).save(buffer, format="JPEG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


class FastRepAPITests(SimpleTestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        override = override_settings(
            FASTREP_DATA_FILE=os.path.join(temp_dir.name, "fastrep.json"),
            MEDIA_ROOT=os.path.join(temp_dir.name, "media"),
        )
        override.enable()
        self.addCleanup(override.disable)
        self.client = Client()

    def _register(self, name="sari"):
        return self.client.post(
            "/api/auth/register/",
            data=json.dumps({
                "full": "Sari Wulandari",
                "name": name,
                "password": "rahasia123",
                "role": "admin",
            }),
            content_type="application/json",
        )

    def _login_admin(self):
        admin = {
            "id": 2,
            "name": "admin_baru",
            "full": "Admin Baru",
            "password_hash": hash_password("password-admin"),
            "role": "admin",
            "token_version": 0,
            "is_active": True,
            "at": 1,
            "created_at": "2026-01-01T00:00:00+00:00",
        }

        def add_admin(data):
            data["users"].append(admin)
            data["next_user_id"] = 3

        update_data(add_admin)
        response = self.client.post(
            "/api/auth/login/",
            data=json.dumps({"name": "admin_baru", "password": "password-admin", "role": "admin"}),
            content_type="application/json",
        )
        return response.json()["token"]

    def test_user_report_admin_status_and_logout(self):
        registered = self._register()
        self.assertEqual(registered.status_code, 201)
        user_token = registered.json()["token"]
        stored_user = read_data()["users"][0]
        self.assertNotEqual(stored_user["password_hash"], "rahasia123")
        self.assertTrue(stored_user["password_hash"].startswith("pbkdf2_sha256$"))
        self.assertEqual(registered.json()["user"]["role"], "user")

        created = self.client.post(
            "/api/reports/",
            data=json.dumps({
                "nama": "Lampu kelas",
                "kat": "Listrik",
                "lokasi": "Ruang 2.1",
                "tgl": dt.date.today().isoformat(),
                "urg": "Tinggi",
                "desk": "Lampu mati",
                "foto": _photo_data_url(),
            }),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {user_token}",
        )
        self.assertEqual(created.status_code, 201)
        report = created.json()
        self.assertEqual(report["no"], "FR-0001")
        self.assertEqual(report["status"], "Menunggu")
        self.assertTrue(report["foto"].startswith("/media/reports/"))

        forbidden = self.client.patch(
            f"/api/reports/{report['id']}/status/",
            data=json.dumps({"status": "Diproses"}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {user_token}",
        )
        self.assertEqual(forbidden.status_code, 403)

        admin_token = self._login_admin()
        updated = self.client.patch(
            f"/api/reports/{report['id']}/status/",
            data=json.dumps({"status": "Diproses", "note": "Teknisi dijadwalkan."}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {admin_token}",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["log"][-1]["note"], "Teknisi dijadwalkan.")

        logout = self.client.post("/api/auth/logout/", HTTP_AUTHORIZATION=f"Bearer {user_token}")
        self.assertEqual(logout.status_code, 200)
        self.assertIsNone(self.client.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {user_token}").json()["user"])

    def test_validation_duplicate_names_and_private_reports(self):
        invalid = self.client.post("/api/auth/register/", data="{bad", content_type="application/json")
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(self._register().status_code, 201)
        duplicate = self._register(name="SARI")
        self.assertEqual(duplicate.status_code, 409)

        second_user = self._register(name="budi")
        hidden = self.client.get("/api/reports/", HTTP_AUTHORIZATION=f"Bearer {second_user.json()['token']}")
        self.assertEqual(hidden.status_code, 200)
        self.assertEqual(hidden.json()["results"], [])

        no_token = self.client.get("/api/reports/")
        self.assertEqual(no_token.status_code, 401)

    def test_admin_creation_and_frontend_setup(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, "Akun demo admin")
        categories = self.client.get("/api/categories/")
        self.assertEqual(len(categories.json()["results"]), 7)

        with patch("builtins.input", side_effect=["admin_kampus", "Admin Kampus"]), patch(
            "getpass.getpass", side_effect=["rahasia-admin", "rahasia-admin"]
        ):
            call_command("create_fastrep_admin", stdout=io.StringIO())

        created_admin = read_data()["users"][0]
        self.assertEqual(created_admin["role"], "admin")
        self.assertNotEqual(created_admin["password_hash"], "rahasia-admin")
        login = self.client.post(
            "/api/auth/login/",
            data=json.dumps({"name": "admin_kampus", "password": "rahasia-admin", "role": "admin"}),
            content_type="application/json",
        )
        self.assertEqual(login.status_code, 200)

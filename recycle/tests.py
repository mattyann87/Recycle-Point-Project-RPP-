from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import PointRule, Profile, RecycleSession, RecycleTransaction


class RecycleMvpTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="testuser", password="testpass")

    def test_profile_is_created_with_user(self):
        self.assertTrue(Profile.objects.filter(user=self.user).exists())

    def test_transaction_updates_profile_points(self):
        RecycleTransaction.objects.create(
            user=self.user,
            material=RecycleTransaction.Material.PET,
            quantity=3,
            points=30,
        )
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.points, 30)

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse("recycle:dashboard"))
        self.assertEqual(response.status_code, 302)

    def test_logged_in_dashboard_and_qr(self):
        self.client.login(username="testuser", password="testpass")
        dashboard = self.client.get(reverse("recycle:dashboard"))
        qr = self.client.get(reverse("recycle:qr"))
        self.assertContains(dashboard, "リサイクルポイント")
        self.assertContains(qr, "マイQRコード")

    def test_dashboard_contains_live_qr_scanner(self):
        self.client.login(username="testuser", password="testpass")
        response = self.client.get(reverse("recycle:dashboard"))
        self.assertContains(response, "回収端末のQRを読み取る")
        self.assertContains(response, 'id="reader"')
        self.assertContains(response, "qrReader.start")

    def test_dashboard_contains_manual_qr_camera_start(self):
        self.client.login(username="testuser", password="testpass")
        response = self.client.get(reverse("recycle:dashboard"))
        self.assertContains(response, "カメラを起動する")
        self.assertContains(response, 'id="start-camera"')

    def test_staff_can_add_points_by_qr_scan(self):
        staff = User.objects.create_user(username="staff", password="staffpass", is_staff=True)
        self.client.login(username="staff", password="staffpass")
        response = self.client.post(reverse("recycle:scan", args=[self.user.pk]), {
            "material": RecycleTransaction.Material.PET,
            "quantity": 3,
        })
        self.assertContains(response, "30ポイントを付与")
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.points, 30)

    def test_staff_terminal_login(self):
        staff = User.objects.create_user(username="terminal", password="terminalpass", is_staff=True)
        response = self.client.post(reverse("recycle:staff_login"), {
            "username": "terminal",
            "password": "terminalpass",
        })
        self.assertRedirects(response, reverse("recycle:staff_terminal"))

    def test_normal_user_cannot_open_staff_terminal(self):
        response = self.client.login(username="testuser", password="testpass")
        self.assertTrue(response)
        terminal = self.client.get(reverse("recycle:staff_terminal"))
        self.assertRedirects(terminal, reverse("recycle:staff_login"))

    def test_terminal_creates_pet_qr_session(self):
        response = self.client.post(reverse("recycle:recycle_terminal"), {
            "material": RecycleSession.Material.PET,
            "quantity": 2,
        })
        session = RecycleSession.objects.get()
        self.assertContains(response, "ペットボトルを認識しました")
        self.assertEqual(session.points, 20)

    def test_user_claims_terminal_session_once(self):
        session = RecycleSession.objects.create(
            material=RecycleSession.Material.CAN,
            quantity=3,
            points=15,
            expires_at=timezone.now() + timedelta(minutes=5),
        )
        self.client.login(username="testuser", password="testpass")
        url = reverse("recycle:claim_session", args=[session.token])
        response = self.client.post(url)
        self.assertContains(response, "15ポイントを獲得しました")
        session.refresh_from_db()
        self.user.profile.refresh_from_db()
        self.assertEqual(session.claimed_by, self.user)
        self.assertEqual(self.user.profile.points, 15)

        second = self.client.post(url)
        self.assertContains(second, "すでに使用されています")

    def test_terminal_has_camera_recognition_and_manual_buttons(self):
        response = self.client.get(reverse("recycle:recycle_terminal"))
        self.assertContains(response, "カメラ認識を開始")
        self.assertContains(response, "ペットボトル")
        self.assertContains(response, "缶")
        self.assertContains(response, "mobilenet.load")

    def test_terminal_qr_screen_has_close_and_countdown(self):
        response = self.client.post(reverse("recycle:recycle_terminal"), {
            "material": RecycleSession.Material.PET,
            "quantity": 1,
        })
        self.assertContains(response, "閉じる")
        self.assertContains(response, "10")
        self.assertContains(response, "window.location.href = \"/terminal/\"")

    def test_certificate_download_is_available(self):
        response = self.client.get(reverse("recycle:install_certificate"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "application/x-x509-ca-cert")

    def test_login_links_certificate_download(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, "スマートフォン用証明書をダウンロード")

    def test_qr_scanner_library_is_available(self):
        response = self.client.get(reverse("recycle:qr_scanner_library"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "application/javascript")

    def test_point_rule_change_updates_terminal_points(self):
        PointRule.objects.update_or_create(
            material=PointRule.Material.PET,
            defaults={"points_per_item": 25},
        )
        response = self.client.post(reverse("recycle:recycle_terminal"), {
            "material": RecycleSession.Material.PET,
            "quantity": 2,
        })
        session = RecycleSession.objects.get()
        self.assertContains(response, "ペットボトルを認識しました")
        self.assertEqual(session.points, 50)

    def test_staff_spends_user_points_one_unit_at_a_time(self):
        staff = User.objects.create_user(username="sales", password="salespass", is_staff=True)
        self.user.profile.points = 100
        self.user.profile.save()
        self.client.login(username="sales", password="salespass")

        response = self.client.post(reverse("recycle:spend_points", args=[self.user.pk]), {"amount": 7})
        self.assertContains(response, "7ポイントを利用しました")
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.points, 93)

    def test_staff_cannot_spend_more_than_balance(self):
        staff = User.objects.create_user(username="sales2", password="salespass", is_staff=True)
        self.user.profile.points = 3
        self.user.profile.save()
        self.client.login(username="sales2", password="salespass")

        response = self.client.post(reverse("recycle:spend_points", args=[self.user.pk]), {"amount": 4})
        self.assertContains(response, "残高が不足しています")
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.points, 3)

    def test_pwa_and_sales_terminal_are_available(self):
        response = self.client.get(reverse("recycle:pwa_manifest"))
        self.assertEqual(response.status_code, 200)
        response = self.client.get(reverse("recycle:sales_login"))
        self.assertContains(response, "営業ポイント端末")

    def test_dashboard_formats_positive_and_negative_transactions(self):
        RecycleTransaction.objects.create(
            user=self.user,
            material=RecycleTransaction.Material.PET,
            quantity=1,
            points=10,
        )
        RecycleTransaction.objects.create(
            user=self.user,
            material=RecycleTransaction.Material.OTHER,
            quantity=3,
            points=-3,
        )
        self.client.login(username="testuser", password="testpass")
        response = self.client.get(reverse("recycle:dashboard"))
        self.assertContains(response, "+10")
        self.assertContains(response, "-3")
        self.assertNotContains(response, "+-3")

    def test_admin_can_create_more_than_three_users(self):
        admin_user = User.objects.create_superuser(
            username="siteadmin",
            email="admin@example.com",
            password="adminpass123",
        )
        self.client.force_login(admin_user)
        add_url = reverse("admin:auth_user_add")

        for index in range(4):
            username = f"member{index}"
            response = self.client.post(
                add_url,
                {
                    "username": username,
                    "password1": "MemberPass123!",
                    "password2": "MemberPass123!",
                    "_save": "Save",
                },
                follow=True,
            )
            self.assertEqual(response.status_code, 200)
            self.assertTrue(User.objects.filter(username=username).exists())
            self.assertTrue(Profile.objects.filter(user__username=username).exists())

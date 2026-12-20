import base64
from io import BytesIO
import uuid
from datetime import timedelta

import qrcode
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.conf import settings
from django.http import FileResponse

from .models import PointRule, Profile, RecycleSession, RecycleTransaction


DEFAULT_MATERIAL_POINTS = {
    RecycleTransaction.Material.PET: 10,
    RecycleTransaction.Material.CAN: 5,
    RecycleTransaction.Material.GLASS: 10,
    RecycleTransaction.Material.PAPER: 5,
    RecycleTransaction.Material.OTHER: 5,
}


def get_points_per_item(material):
    rule_material = str(material)
    rule = PointRule.objects.filter(material=rule_material).first()
    if rule:
        return rule.points_per_item
    try:
        return DEFAULT_MATERIAL_POINTS[RecycleTransaction.Material(rule_material)]
    except KeyError:
        return 0


@login_required
def dashboard(request):
    profile = request.user.profile
    transactions = RecycleTransaction.objects.filter(user=request.user)[:20]
    return render(request, "recycle/dashboard.html", {
        "profile": profile,
        "transactions": transactions,
    })


@login_required
def user_qr(request):
    target_url = request.build_absolute_uri(f"/scan/{request.user.pk}/")
    image = qrcode.make(target_url)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    encoded_qr = base64.b64encode(buffer.getvalue()).decode("ascii")
    return render(request, "recycle/qr.html", {
        "encoded_qr": encoded_qr,
        "target_url": target_url,
    })


@user_passes_test(lambda user: user.is_staff, login_url="/login/")
def scan(request, user_id):
    user_model = get_user_model()
    target_user = get_object_or_404(user_model, pk=user_id)

    if request.method == "POST":
        material = request.POST.get("material")
        try:
            quantity = int(request.POST.get("quantity", "0"))
        except (TypeError, ValueError):
            quantity = 0

        valid_materials = {choice.value for choice in RecycleTransaction.Material}
        if material not in valid_materials:
            error = "回収品を選択してください。"
        elif quantity < 1:
            error = "数量は1以上で入力してください。"
        else:
            points = get_points_per_item(material) * quantity
            with transaction.atomic():
                RecycleTransaction.objects.create(
                    user=target_user,
                    material=material,
                    quantity=quantity,
                    points=points,
                )
            success = f"{target_user.username}さんに{points}ポイントを付与しました。"
            return render(request, "recycle/scan.html", {
                "target_user": target_user,
                "materials": RecycleTransaction.Material.choices,
                "success": success,
            })
    else:
        error = None

    return render(request, "recycle/scan.html", {
        "target_user": target_user,
        "materials": RecycleTransaction.Material.choices,
        "error": locals().get("error"),
    })


def staff_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect("recycle:staff_terminal")

    error = None
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is not None and user.is_staff:
            login(request, user)
            return redirect("recycle:staff_terminal")
        error = "スタッフIDまたはパスワードが正しくありません。"

    return render(request, "recycle/staff_login.html", {"error": error})


@login_required
def staff_logout(request):
    if request.method == "POST":
        logout(request)
    return redirect("recycle:staff_login")


@login_required
def staff_terminal(request):
    if not request.user.is_staff:
        return redirect("recycle:staff_login")
    return render(request, "recycle/staff_terminal.html")


def recycle_terminal(request):
    session = None
    if request.method == "POST":
        material = request.POST.get("material")
        try:
            quantity = int(request.POST.get("quantity", "1"))
        except (TypeError, ValueError):
            quantity = 1

        if material in (RecycleSession.Material.PET, RecycleSession.Material.CAN) and quantity >= 1:
            points = get_points_per_item(
                material
            ) * quantity
            session = RecycleSession.objects.create(
                material=material,
                quantity=quantity,
                points=points,
                expires_at=timezone.now() + timedelta(minutes=5),
            )

    encoded_qr = None
    claim_url = None
    if session:
        claim_url = request.build_absolute_uri(reverse("recycle:claim_session", args=[session.token]))
        image = qrcode.make(claim_url)
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        encoded_qr = base64.b64encode(buffer.getvalue()).decode("ascii")

    return render(request, "recycle/terminal.html", {
        "session": session,
        "encoded_qr": encoded_qr,
        "claim_url": claim_url,
    })


@login_required
def claim_session(request, token):
    session = get_object_or_404(RecycleSession, token=token)

    if session.is_expired():
        return render(request, "recycle/claim.html", {"error": "このQRコードは有効期限が切れています。"})

    if session.is_claimed():
        return render(request, "recycle/claim.html", {"error": "このQRコードはすでに使用されています。"})

    if request.method == "POST":
        with transaction.atomic():
            session = RecycleSession.objects.select_for_update().get(pk=session.pk)
            if session.is_expired():
                return render(request, "recycle/claim.html", {"error": "このQRコードは有効期限が切れています。"})
            if session.is_claimed():
                return render(request, "recycle/claim.html", {"error": "このQRコードはすでに使用されています。"})

            RecycleTransaction.objects.create(
                user=request.user,
                material=(RecycleTransaction.Material.PET if session.material == RecycleSession.Material.PET else RecycleTransaction.Material.CAN),
                quantity=session.quantity,
                points=session.points,
            )
            session.claimed_by = request.user
            session.claimed_at = timezone.now()
            session.save(update_fields=["claimed_by", "claimed_at"])

        return render(request, "recycle/claim.html", {
            "success": f"{session.points}ポイントを獲得しました。",
        })

    return render(request, "recycle/claim.html", {"session": session})


def download_cert(request):
    file_path = settings.TRUSTED_CA_CERT_PATH
    response = FileResponse(open(file_path, 'rb'))
    response['Content-Type'] = 'application/x-x509-ca-cert'
    response['Content-Disposition'] = f'attachment; filename="{uuid.uuid4()}.crt"'
    return response


def install_certificate(request):
    certificate_path = settings.BASE_DIR / "recycle-root-ca.pem"
    return FileResponse(
        certificate_path.open("rb"),
        as_attachment=True,
        filename="recycle-lan-root-ca.pem",
        content_type="application/x-x509-ca-cert",
    )


def qr_scanner_library(request):
    library_path = settings.BASE_DIR / "recycle" / "static" / "recycle" / "html5-qrcode.min.js"
    return FileResponse(library_path.open("rb"), content_type="application/javascript")


def sales_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect("recycle:sales_terminal")

    error = None
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is not None and user.is_staff:
            login(request, user)
            return redirect("recycle:sales_terminal")
        error = "スタッフIDまたはパスワードが正しくありません。"

    return render(request, "recycle/sales_login.html", {"error": error})


@login_required
def sales_terminal(request):
    if not request.user.is_staff:
        return redirect("recycle:sales_login")
    return render(request, "recycle/sales_terminal.html")


@login_required
def spend_points(request, user_id):
    if not request.user.is_staff:
        return redirect("recycle:sales_login")

    target_user = get_object_or_404(get_user_model(), pk=user_id)
    profile = target_user.profile
    error = None
    success = None

    if request.method == "POST":
        try:
            amount = int(request.POST.get("amount", "0"))
        except (TypeError, ValueError):
            amount = 0

        if amount < 1:
            error = "1ポイント以上の整数で入力してください。"
        else:
            with transaction.atomic():
                locked_profile = Profile.objects.select_for_update().get(pk=profile.pk)
                if amount > locked_profile.points:
                    error = f"残高が不足しています。（現在 {locked_profile.points}ポイント）"
                else:
                    RecycleTransaction.objects.create(
                        user=target_user,
                        material=RecycleTransaction.Material.OTHER,
                        quantity=amount,
                        points=-amount,
                    )
                    locked_profile.refresh_from_db()
                    success = f"{amount}ポイントを利用しました。残高は{locked_profile.points}ポイントです。"

    return render(request, "recycle/spend.html", {
        "target_user": target_user,
        "profile": profile,
        "error": error,
        "success": success,
    })


def pwa_manifest(request):
    manifest_path = settings.BASE_DIR / "recycle" / "static" / "recycle" / "manifest.json"
    return FileResponse(manifest_path.open("rb"), content_type="application/manifest+json")


def pwa_service_worker(request):
    worker_path = settings.BASE_DIR / "recycle" / "static" / "recycle" / "sw.js"
    return FileResponse(worker_path.open("rb"), content_type="application/javascript")


def pwa_icon(request):
    icon_path = settings.BASE_DIR / "recycle" / "static" / "recycle" / "icon.svg"
    return FileResponse(icon_path.open("rb"), content_type="image/svg+xml")

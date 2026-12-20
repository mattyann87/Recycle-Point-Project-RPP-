from django.urls import path

from . import views

app_name = "recycle"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("qr/", views.user_qr, name="qr"),
    path("scan/<int:user_id>/", views.scan, name="scan"),
    path("staff/login/", views.staff_login, name="staff_login"),
    path("staff/", views.staff_terminal, name="staff_terminal"),
    path("staff/logout/", views.staff_logout, name="staff_logout"),
    path("terminal/", views.recycle_terminal, name="recycle_terminal"),
    path("claim/<uuid:token>/", views.claim_session, name="claim_session"),
    path("certificate/", views.install_certificate, name="install_certificate"),
    path("static/recycle/html5-qrcode.min.js", views.qr_scanner_library, name="qr_scanner_library"),
    path("static/recycle/icon.svg", views.pwa_icon, name="pwa_icon"),
    path("sales/login/", views.sales_login, name="sales_login"),
    path("sales/", views.sales_terminal, name="sales_terminal"),
    path("sales/spend/<int:user_id>/", views.spend_points, name="spend_points"),
    path("manifest.json", views.pwa_manifest, name="pwa_manifest"),
    path("sw.js", views.pwa_service_worker, name="pwa_service_worker"),
]

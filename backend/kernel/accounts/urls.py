from django.urls import path

from kernel.accounts import views

urlpatterns = [
    path("auth/login/", views.PasswordLogin.as_view(), name="password-login"),
    path("auth/otp/request/", views.SmsRequest.as_view(), name="otp-request"),
    path("auth/otp/verify/", views.SmsVerify.as_view(), name="otp-verify"),
    path("auth/totp/login/", views.TotpLogin.as_view(), name="totp-login"),
    path("auth/totp/enroll/", views.TotpEnroll.as_view(), name="totp-enroll"),
    path("auth/totp/setup/", views.TotpSetup.as_view(), name="totp-setup"),
    path("auth/totp/confirm/", views.TotpConfirm.as_view(), name="totp-confirm"),
    path("auth/totp/disable/", views.TotpDisable.as_view(), name="totp-disable"),
    path("auth/refresh/", views.Refresh.as_view(), name="token-refresh"),
    path(
        "auth/password-reset/request/", views.ResetRequest.as_view(), name="password-reset-request"
    ),
    path(
        "auth/password-reset/confirm/", views.ResetConfirm.as_view(), name="password-reset-confirm"
    ),
    path("auth/sessions/", views.SessionList.as_view(), name="sessions"),
    path("auth/sessions/<uuid:session_id>/", views.SessionDetail.as_view(), name="session-detail"),
    path("me/", views.Me.as_view(), name="me"),
    path("users/", views.MemberList.as_view(), name="members"),
    path("users/<uuid:member_id>/", views.MemberDetail.as_view(), name="member-detail"),
]

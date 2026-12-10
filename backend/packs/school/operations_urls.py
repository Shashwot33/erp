from django.urls import path

from packs.school.attendance import views as attendance
from packs.school.fees import views as fees

urlpatterns = [
    path("attendance/scopes/", attendance.Scopes.as_view(), name="school-attendance-scopes"),
    path("attendance/roster/", attendance.Roster.as_view(), name="school-attendance-roster"),
    path("attendance/mark/", attendance.Mark.as_view(), name="school-attendance-mark"),
    path(
        "attendance/device/", attendance.DeviceEventPush.as_view(), name="school-attendance-device"
    ),
    path("attendance/leave/", attendance.Leave.as_view(), name="school-attendance-leave"),
    path("attendance/monthly/", attendance.Monthly.as_view(), name="school-attendance-monthly"),
    path("fees/assign/", fees.Assign.as_view(), name="school-fee-assignment"),
    path("fees/structures/", fees.ConfigureStructure.as_view(), name="school-fee-structure"),
    path("fees/generate/", fees.Generate.as_view(), name="school-fee-generate"),
    path(
        "fees/monthly-billing/settings/",
        fees.MonthlyBillingSettings.as_view(),
        name="school-monthly-billing-settings",
    ),
    path(
        "fees/monthly-billing/",
        fees.MonthlyBilling.as_view(),
        name="school-monthly-billing",
    ),
    path(
        "fees/monthly-billing/<uuid:run_id>/",
        fees.MonthlyBillingDetail.as_view(),
        name="school-monthly-billing-detail",
    ),
    path("fees/bills/", fees.Bills.as_view(), name="school-fee-bills"),
    path(
        "fees/credit-bills/", fees.CreditCollectionBills.as_view(), name="school-credit-fee-bills"
    ),
    path(
        "fees/bills/<uuid:bill_id>/checkout/", fees.Checkout.as_view(), name="school-fee-checkout"
    ),
    path("fees/methods/", fees.Methods.as_view(), name="school-fee-methods"),
    path("fees/collections/", fees.Collections.as_view(), name="school-fee-collections"),
]

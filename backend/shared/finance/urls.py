from django.urls import path

from shared.finance import views

urlpatterns = [
    path("accounts/", views.Accounts.as_view(), name="finance-accounts"),
    path("charges/", views.Charges.as_view(), name="finance-charges"),
    path(
        "discounts/<uuid:rule_id>/request-approval/",
        views.DiscountApproval.as_view(),
        name="finance-discount-approval",
    ),
    path("fiscal-years/", views.FiscalYears.as_view(), name="finance-fiscal-years"),
    path("fiscal-lock/", views.FiscalLock.as_view(), name="finance-fiscal-lock"),
    path(
        "emi-reminder-settings/",
        views.EmiReminderSettings.as_view(),
        name="finance-emi-reminder-settings",
    ),
    path("emi-plans/", views.EmiPlans.as_view(), name="finance-emi-plans"),
    path(
        "invoices/<uuid:invoice_id>/emi-plan/",
        views.CreateEmiPlan.as_view(),
        name="finance-emi-plan",
    ),
    path("invoices/", views.Invoices.as_view(), name="finance-invoices"),
    path("invoices/<uuid:invoice_id>/", views.InvoiceDetail.as_view(), name="finance-invoice"),
    path("invoices/<uuid:invoice_id>/issue/", views.IssueInvoice.as_view(), name="finance-issue"),
    path("invoices/<uuid:invoice_id>/void/", views.VoidInvoice.as_view(), name="finance-void"),
    path("invoices/<uuid:record_id>/pdf/", views.FinancePdf.as_view(), name="finance-invoice-pdf"),
    path("payments/", views.Payments.as_view(), name="finance-payments"),
    path(
        "payments/<uuid:payment_id>/allocate/",
        views.AllocateCredit.as_view(),
        name="finance-allocate",
    ),
    path("payments/<uuid:payment_id>/refund/", views.RefundCredit.as_view(), name="finance-refund"),
    path(
        "payments/<uuid:record_id>/pdf/",
        views.FinancePdf.as_view(kind="receipt"),
        name="finance-receipt-pdf",
    ),
    path(
        "reports/day-book/",
        views.FinanceReports.as_view(report="day_book"),
        name="finance-day-book",
    ),
    path("reports/ledger/", views.LedgerReport.as_view(report="ledger"), name="finance-ledger"),
    path(
        "reports/trial-balance/", views.AgeingReport.as_view(report="trial"), name="finance-trial"
    ),
    path("reports/ageing/", views.AgeingReport.as_view(report="ageing"), name="finance-ageing"),
    path(
        "reports/collections/",
        views.FinanceReports.as_view(report="collections"),
        name="finance-collections",
    ),
    path("reports/tally-export/", views.TallyExport.as_view(), name="finance-tally-export"),
]

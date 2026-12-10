from django.urls import path

from packs.school.portal import views
from packs.school.wallet.views import GuardianWalletCreditLimit, GuardianWalletDailyLimit

urlpatterns = [
    path(
        "homework/reviews/notifications/<uuid:notification_id>/",
        views.NotifiedHomeworkReview.as_view(),
        name="portal-notified-homework-review",
    ),
    path(
        "teacher/homework/<uuid:homework_id>/paper/",
        views.TeacherPaperSubmission.as_view(),
        name="portal-teacher-homework-paper",
    ),
    path(
        "teacher/homework/<uuid:homework_id>/submissions/<uuid:submission_id>/review/",
        views.TeacherSubmissionReview.as_view(),
        name="portal-teacher-homework-review",
    ),
    path(
        "teacher/homework/<uuid:homework_id>/submissions/<uuid:submission_id>/attachment/",
        views.TeacherSubmissionAttachment.as_view(),
        name="portal-teacher-submission-attachment",
    ),
    path(
        "children/<uuid:student_id>/wallet/credit-invoices/<uuid:invoice_id>/checkout/",
        views.WalletCreditInvoiceCheckout.as_view(),
        name="portal-wallet-credit-checkout",
    ),
    path(
        "wallet/credit-checkouts/<uuid:checkout_id>/confirm/",
        views.WalletCreditConfirm.as_view(),
        name="portal-wallet-credit-confirm",
    ),
    path(
        "children/<uuid:student_id>/wallet/credit-limit/",
        GuardianWalletCreditLimit.as_view(),
        name="portal-wallet-credit-limit",
    ),
    path(
        "children/<uuid:student_id>/wallet/daily-limit/",
        GuardianWalletDailyLimit.as_view(),
        name="portal-wallet-daily-limit",
    ),
    path(
        "notification-preferences/",
        views.DeliveryPreferences.as_view(),
        name="portal-delivery-preferences",
    ),
    path("children/", views.Children.as_view(), name="portal-children"),
    path(
        "children/<uuid:student_id>/biometric-consent/",
        views.FamilyConsent.as_view(),
        name="portal-biometric-consent",
    ),
    path("children/<uuid:student_id>/bus/", views.FamilyBus.as_view(), name="portal-bus"),
    path("children/<uuid:student_id>/wallet/", views.FamilyWallet.as_view(), name="portal-wallet"),
    path(
        "children/<uuid:student_id>/wallet/credit-invoices/",
        views.WalletCreditInvoices.as_view(),
        name="portal-wallet-credit-invoices",
    ),
    path(
        "children/<uuid:student_id>/wallet/statement/",
        views.WalletStatementView.as_view(),
        name="portal-wallet-statement",
    ),
    path(
        "children/<uuid:student_id>/wallet/statement/export/",
        views.WalletStatementCsv.as_view(),
        name="portal-wallet-statement-export",
    ),
    path(
        "children/<uuid:student_id>/dashboard/", views.Dashboard.as_view(), name="portal-dashboard"
    ),
    path(
        "children/<uuid:student_id>/bills/", views.ChildBills.as_view(), name="portal-child-bills"
    ),
    path(
        "children/<uuid:student_id>/bills/<uuid:bill_id>/checkout/",
        views.ChildCheckout.as_view(),
        name="portal-checkout",
    ),
    path(
        "children/<uuid:student_id>/payments/",
        views.ChildPayments.as_view(),
        name="portal-payments",
    ),
    path(
        "children/<uuid:student_id>/payments/<uuid:payment_id>/receipt/",
        views.Receipt.as_view(),
        name="portal-receipt",
    ),
    path(
        "children/<uuid:student_id>/results/", views.ChildResults.as_view(), name="portal-results"
    ),
    path(
        "children/<uuid:student_id>/results/<uuid:result_id>/pdf/",
        views.ReportCard.as_view(),
        name="portal-report-pdf",
    ),
    path(
        "children/<uuid:student_id>/notices/", views.ChildNotices.as_view(), name="portal-notices"
    ),
    path(
        "children/<uuid:student_id>/homework/",
        views.ChildHomework.as_view(),
        name="portal-homework",
    ),
    path(
        "children/<uuid:student_id>/homework/<uuid:homework_id>/file/",
        views.HomeworkAttachment.as_view(),
        name="portal-homework-attachment",
    ),
    path(
        "children/<uuid:student_id>/homework/<uuid:homework_id>/submission/",
        views.SubmitHomework.as_view(),
        name="portal-submit-homework",
    ),
    path("children/<uuid:student_id>/leave/", views.ApplyLeave.as_view(), name="portal-leave"),
    path("children/<uuid:student_id>/teachers/", views.Teachers.as_view(), name="portal-teachers"),
    path("threads/", views.Threads.as_view(), name="portal-threads"),
    path(
        "threads/<uuid:thread_id>/messages/", views.ThreadMessages.as_view(), name="portal-messages"
    ),
    path("push/", views.Push.as_view(), name="portal-push"),
    path("teacher/timetable/", views.TeacherTimetable.as_view(), name="portal-timetable"),
    path("teacher/notices/", views.PublishNotice.as_view(), name="portal-post-notice"),
    path("teacher/homework/", views.PostHomework.as_view(), name="portal-post-homework"),
    path(
        "teacher/homework/<uuid:homework_id>/submissions/",
        views.TeacherSubmissions.as_view(),
        name="portal-teacher-submissions",
    ),
]

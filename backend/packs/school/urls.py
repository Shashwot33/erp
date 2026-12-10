from django.urls import path

from packs.school.academics import views as academics
from packs.school.admissions import views as admissions
from packs.school.cctv import views as cctv
from packs.school.exams import question_views
from packs.school.gate import views as gate
from packs.school.identity import views as identity
from packs.school.identity import workspace_views
from packs.school.shop import views as shop
from packs.school.students import directory_views
from packs.school.students import views as students
from packs.school.transport import views as transport
from packs.school.wallet.views import (
    BlockCard,
    CashTopup,
    IssueCard,
    WalletCreditLimit,
    WalletDailyLimit,
)

urlpatterns = [
    path(
        "students/<uuid:student_id>/wallet/credit-limit/",
        WalletCreditLimit.as_view(),
        name="school-wallet-credit-limit",
    ),
    path(
        "students/<uuid:student_id>/wallet/daily-limit/",
        WalletDailyLimit.as_view(),
        name="school-wallet-daily-limit",
    ),
    path(
        "workspace/preview/",
        workspace_views.WorkspacePreview.as_view(),
        name="school-workspace-preview",
    ),
    path("questions/", question_views.QuestionBank.as_view(), name="school-question-bank"),
    path(
        "questions/<uuid:question_id>/approve/",
        question_views.QuestionApprove.as_view(),
        name="school-question-approve",
    ),
    path("questions/paper/", question_views.PaperExport.as_view(), name="school-question-paper"),
    path(
        "students/<uuid:student_id>/progress/",
        students.StudentProgress.as_view(),
        name="school-student-progress",
    ),
    path("gate/scans/", gate.RecordGateScan.as_view(), name="school-gate-scan"),
    path("cctv/cameras/", cctv.CameraRegistry.as_view(), name="school-cctv-registry"),
    path("cctv/cameras/register/", cctv.CameraRegister.as_view(), name="school-cctv-register"),
    path("transport/buses/", transport.BusRegister.as_view(), name="school-transport-bus"),
    path(
        "transport/buses/<uuid:bus_id>/riders/",
        transport.RiderAssign.as_view(),
        name="school-transport-rider",
    ),
    path(
        "transport/buses/<uuid:bus_id>/trips/",
        transport.TripStart.as_view(),
        name="school-transport-start",
    ),
    path(
        "transport/trips/<uuid:trip_id>/finish/",
        transport.TripFinish.as_view(),
        name="school-transport-finish",
    ),
    path(
        "transport/trips/<uuid:trip_id>/position/",
        transport.PositionReport.as_view(),
        name="school-transport-position",
    ),
    path("students/id-cards/", students.StudentIdCards.as_view(), name="school-student-id-cards"),
    path("pos/shops/<uuid:shop_id>/checkout/", shop.Checkout.as_view(), name="school-pos-checkout"),
    path(
        "students/<uuid:student_id>/wallet/cards/",
        IssueCard.as_view(),
        name="school-wallet-issue-card",
    ),
    path(
        "students/<uuid:student_id>/wallet/cards/<uuid:card_id>/block/",
        BlockCard.as_view(),
        name="school-wallet-block-card",
    ),
    path("pos/shops/", shop.ShopRead.as_view(), name="school-pos-shops"),
    path("pos/shops/create/", shop.ShopCreate.as_view(), name="school-pos-shop-create"),
    path(
        "pos/shops/<uuid:shop_id>/products/", shop.ProductRead.as_view(), name="school-pos-products"
    ),
    path(
        "pos/shops/<uuid:shop_id>/products/create/",
        shop.ProductCreate.as_view(),
        name="school-pos-product-create",
    ),
    path(
        "students/<uuid:student_id>/wallet/cash-topups/",
        CashTopup.as_view(),
        name="school-wallet-cash-topup",
    ),
    path(
        "records/staff/<uuid:person_id>/account/",
        directory_views.StaffAccount.as_view(),
        name="school-staff-account",
    ),
    path(
        "records/staff/<uuid:person_id>/qualifications/",
        directory_views.StaffQualifications.as_view(),
        name="school-staff-qualifications",
    ),
    path(
        "records/staff/<uuid:person_id>/qualifications/<uuid:qualification_id>/",
        directory_views.StaffQualificationDetail.as_view(),
        name="school-staff-qualification",
    ),
    path(
        "records/<slug:kind>/links/",
        directory_views.LinkDirectory.as_view(),
        name="school-directory-link",
    ),
    path(
        "records/<slug:kind>/links/<uuid:link_id>/",
        directory_views.UnlinkDirectory.as_view(),
        name="school-directory-unlink",
    ),
    path(
        "records/duplicate-signals/",
        directory_views.DuplicateSignals.as_view(),
        name="school-record-duplicates",
    ),
    path(
        "records/document-expiry/",
        students.DocumentWatch.as_view(),
        name="school-record-document-expiry",
    ),
    path(
        "records/<slug:kind>/",
        directory_views.DirectoryList.as_view(),
        name="school-record-directory",
    ),
    path(
        "records/<slug:kind>/export/",
        directory_views.DirectoryExport.as_view(),
        name="school-record-export",
    ),
    path(
        "records/<slug:kind>/<uuid:person_id>/",
        directory_views.DirectoryRecord.as_view(),
        name="school-record-detail",
    ),
    path(
        "students/<uuid:student_id>/record/",
        students.StudentRecord.as_view(),
        name="school-student-record",
    ),
    path(
        "identity/queue/<uuid:mailbox_id>/action/",
        identity.AccountAction.as_view(),
        name="school-identity-action",
    ),
    path("identity/domain/", identity.Domain.as_view(), name="school-identity-domain"),
    path("identity/queue/", identity.Queue.as_view(), name="school-identity-queue"),
    path(
        "identity/queue/<uuid:mailbox_id>/retry/",
        identity.Retry.as_view(),
        name="school-identity-retry",
    ),
    path(
        "identity/queue/<uuid:mailbox_id>/claim/",
        identity.Claim.as_view(),
        name="school-identity-claim",
    ),
    path("academic-years/", academics.Years.as_view(), name="school-years"),
    path("sections/", academics.Sections.as_view(), name="school-sections"),
    path("subjects/", academics.Subjects.as_view(), name="school-subjects"),
    path("teacher-assignments/", academics.Assignments.as_view(), name="school-assignments"),
    path("timetable-slots/", academics.TimetableSlots.as_view(), name="school-timetable-slots"),
    path("inquiries/", admissions.Inquiries.as_view(), name="school-inquiries"),
    path("application-forms/", admissions.Forms.as_view(), name="school-application-forms"),
    path("applications/", admissions.Applications.as_view(), name="school-applications"),
    path(
        "applications/<uuid:application_id>/decision/",
        admissions.AdmissionDecide.as_view(),
        name="school-admission-decision",
    ),
    path(
        "applications/<uuid:application_id>/admit/", admissions.Admit.as_view(), name="school-admit"
    ),
    path("students/", students.StudentList.as_view(), name="school-students"),
    path(
        "students/<uuid:student_id>/",
        students.StudentDetail.as_view(),
        name="school-student-detail",
    ),
    path(
        "students/<uuid:student_id>/guardians/",
        students.Guardians.as_view(),
        name="school-guardians",
    ),
    path(
        "students/<uuid:student_id>/documents/",
        students.Documents.as_view(),
        name="school-documents",
    ),
    path(
        "students/<uuid:student_id>/transfer/",
        students.TransferPdf.as_view(),
        name="school-transfer",
    ),
    path(
        "students/<uuid:student_id>/departure/",
        students.StudentDeparture.as_view(),
        name="school-student-departure",
    ),
    path("students/import/", students.StudentImport.as_view(), name="school-student-import"),
    path("promotions/", students.Promotion.as_view(), name="school-promotions"),
    path(
        "promotions/<uuid:batch_id>/rollback/",
        students.RollbackPromotion.as_view(),
        name="school-promotion-rollback",
    ),
]

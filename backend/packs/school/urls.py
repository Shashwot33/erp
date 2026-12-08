from django.urls import path

from packs.school.academics import views as academics
from packs.school.admissions import views as admissions
from packs.school.students import views as students

urlpatterns = [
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
    path("students/import/", students.StudentImport.as_view(), name="school-student-import"),
    path("promotions/", students.Promotion.as_view(), name="school-promotions"),
    path(
        "promotions/<uuid:batch_id>/rollback/",
        students.RollbackPromotion.as_view(),
        name="school-promotion-rollback",
    ),
]

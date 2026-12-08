from django.urls import path

from packs.school.exams import views

urlpatterns = [
    path("policies/", views.NewPolicy.as_view(), name="exam-policy"),
    path("", views.Exams.as_view(), name="exams"),
    path("<uuid:exam_id>/routine/", views.Routine.as_view(), name="exam-routine"),
    path("components/<uuid:component_id>/marks/", views.MarkGrid.as_view(), name="exam-marks"),
    path("components/<uuid:component_id>/excel/", views.MarkExcel.as_view(), name="exam-excel"),
    path("<uuid:exam_id>/lock/", views.Lock.as_view(), name="exam-lock"),
    path(
        "<uuid:exam_id>/request-unlock/", views.UnlockApproval.as_view(), name="exam-request-unlock"
    ),
    path("<uuid:exam_id>/unlock/", views.Unlock.as_view(), name="exam-unlock"),
    path("<uuid:exam_id>/compute/", views.Compute.as_view(), name="exam-compute"),
    path("<uuid:exam_id>/publish/", views.Publish.as_view(), name="exam-publish"),
    path("<uuid:exam_id>/analysis/", views.ExamAnalysis.as_view(), name="exam-analysis"),
    path("<uuid:exam_id>/pdf/", views.BulkResultPdf.as_view(), name="exam-bulk-pdf"),
    path("results/", views.PublishedResults.as_view(), name="exam-results"),
    path("templates/", views.Layouts.as_view(), name="exam-templates"),
    path(
        "templates/<uuid:template_id>/", views.LayoutDetail.as_view(), name="exam-template-detail"
    ),
    path("results/<uuid:result_id>/pdf/", views.ResultPdf.as_view(), name="exam-result-pdf"),
]

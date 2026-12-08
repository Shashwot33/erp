from django.urls import path

from shared.hr.views import GeneratePayslip, RequestLeave
from shared.notify.views import Credit, InAppInbox, SendMessage
from shared.reports.views import ReportRun, SavedReports
from shared.workflow.views import Decide, DefineWorkflow, Inbox

urlpatterns = [
    path("workflow/definitions/", DefineWorkflow.as_view(), name="workflow-definition"),
    path("workflow/inbox/", Inbox.as_view(), name="workflow-inbox"),
    path("workflow/inbox/<uuid:task_id>/decision/", Decide.as_view(), name="workflow-decision"),
    path("notify/messages/", SendMessage.as_view(), name="notify-send"),
    path("notify/credit/", Credit.as_view(), name="notify-credit"),
    path("notify/inbox/", InAppInbox.as_view(), name="notify-inbox"),
    path("hr/payroll/", GeneratePayslip.as_view(), name="hr-payroll"),
    path("hr/leave/", RequestLeave.as_view(), name="hr-leave"),
    path("reports/saved/", SavedReports.as_view(), name="reports-saved"),
    path("reports/<slug:code>/run/", ReportRun.as_view(), name="reports-run"),
]

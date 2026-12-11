from django.urls import path

from shared.hr.views import (
    ApprovePayslip,
    BankDetails,
    BankExport,
    GeneratePayslip,
    LockPayslip,
    PayrollPdf,
    PayrollRules,
    RequestLeave,
)
from shared.notify.views import (
    Credit,
    InAppInbox,
    InboxArchiveState,
    InboxBulkState,
    InboxBulkUndo,
    InboxMarkUnread,
    InboxPreferences,
    InboxRead,
    InboxReadAll,
    InboxUnreadCount,
    SendMessage,
)
from shared.reports.views import ReportRun, SavedReports
from shared.workflow.views import Decide, DefineWorkflow, Inbox

urlpatterns = [
    path("workflow/definitions/", DefineWorkflow.as_view(), name="workflow-definition"),
    path("workflow/inbox/", Inbox.as_view(), name="workflow-inbox"),
    path("workflow/inbox/<uuid:task_id>/decision/", Decide.as_view(), name="workflow-decision"),
    path("notify/messages/", SendMessage.as_view(), name="notify-send"),
    path("notify/credit/", Credit.as_view(), name="notify-credit"),
    path("notify/inbox/", InAppInbox.as_view(), name="notify-inbox"),
    path("notify/inbox/preferences/", InboxPreferences.as_view(), name="notify-inbox-preferences"),
    path("notify/inbox/unread-count/", InboxUnreadCount.as_view(), name="notify-unread-count"),
    path("notify/inbox/read-all/", InboxReadAll.as_view(), name="notify-inbox-read-all"),
    path(
        "notify/inbox/bulk-read/",
        InboxBulkState.as_view(field="read_at"),
        name="notify-inbox-bulk-read",
    ),
    path(
        "notify/inbox/bulk-unread/",
        InboxBulkState.as_view(field="read_at", enabled=False),
        name="notify-inbox-bulk-unread",
    ),
    path(
        "notify/inbox/bulk-archive/",
        InboxBulkState.as_view(),
        name="notify-inbox-bulk-archive",
    ),
    path(
        "notify/inbox/bulk-restore/",
        InboxBulkState.as_view(enabled=False),
        name="notify-inbox-bulk-restore",
    ),
    path("notify/inbox/bulk-undo/", InboxBulkUndo.as_view(), name="notify-inbox-bulk-undo"),
    path(
        "notify/inbox/<uuid:message_id>/archive/",
        InboxArchiveState.as_view(),
        name="notify-inbox-archive",
    ),
    path(
        "notify/inbox/<uuid:message_id>/restore/",
        InboxArchiveState.as_view(archived=False),
        name="notify-inbox-restore",
    ),
    path("notify/inbox/<uuid:message_id>/read/", InboxRead.as_view(), name="notify-inbox-read"),
    path(
        "notify/inbox/<uuid:message_id>/unread/",
        InboxMarkUnread.as_view(),
        name="notify-inbox-mark-unread",
    ),
    path("hr/payroll/", GeneratePayslip.as_view(), name="hr-payroll"),
    path("hr/payroll/rules/", PayrollRules.as_view(), name="hr-payroll-rules"),
    path(
        "hr/payroll/<uuid:payslip_id>/approve/", ApprovePayslip.as_view(), name="hr-payroll-approve"
    ),
    path("hr/payroll/<uuid:payslip_id>/lock/", LockPayslip.as_view(), name="hr-payroll-lock"),
    path("hr/payroll/<uuid:payslip_id>/pdf/", PayrollPdf.as_view(), name="hr-payroll-pdf"),
    path(
        "hr/employees/<uuid:employee_id>/bank-details/",
        BankDetails.as_view(),
        name="hr-bank-details",
    ),
    path("hr/payroll/bank-export/", BankExport.as_view(), name="hr-bank-export"),
    path("hr/leave/", RequestLeave.as_view(), name="hr-leave"),
    path("reports/saved/", SavedReports.as_view(), name="reports-saved"),
    path("reports/<slug:code>/run/", ReportRun.as_view(), name="reports-run"),
]

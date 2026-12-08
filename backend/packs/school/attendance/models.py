from django.db import models
from django.utils.translation import gettext_lazy as _
from kernel.tenancy.models import BaseModel
from shared.workflow.models import WorkflowInstance

from packs.school.students.models import Enrollment


class AttendanceRecord(BaseModel):
    class Status(models.TextChoices):
        PRESENT = "present", _("Present")
        ABSENT = "absent", _("Absent")
        LATE = "late", _("Late")
        LEAVE = "leave", _("Leave")

    enrollment = models.ForeignKey(Enrollment, on_delete=models.PROTECT, related_name="attendance")
    day = models.DateField(db_index=True)
    period = models.SlugField(max_length=40, blank=True)
    status = models.CharField(max_length=8, choices=Status)
    source = models.CharField(max_length=10, default="manual")

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["enrollment", "day", "period"],
                condition=models.Q(is_void=False),
                name="school_active_attendance_slot",
            )
        ]


class StudentLeave(BaseModel):
    enrollment = models.ForeignKey(Enrollment, on_delete=models.PROTECT)
    starts_on = models.DateField()
    ends_on = models.DateField()
    reason = models.CharField(max_length=300)
    approval = models.OneToOneField(WorkflowInstance, on_delete=models.PROTECT, null=True)


class DeviceEvent(BaseModel):
    event_id = models.CharField(max_length=100)
    record = models.ForeignKey(AttendanceRecord, on_delete=models.PROTECT)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "event_id"], name="school_device_event_key")
        ]

from django.conf import settings
from django.db import models
from kernel.tenancy.models import BaseModel

from packs.school.students.models import StudentProfile


class PushSubscription(BaseModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    endpoint = models.URLField(max_length=1500)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    endpoint_hash = models.CharField(max_length=64)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "user", "endpoint_hash"], name="school_push_endpoint_unique"
            ),
        ]


class Thread(BaseModel):
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT)
    guardian = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    subject = models.CharField(max_length=150)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["student", "guardian", "teacher", "subject"],
                condition=models.Q(is_void=False),
                name="school_active_message_thread",
            ),
        ]


class ThreadMessage(BaseModel):
    thread = models.ForeignKey(Thread, on_delete=models.PROTECT, related_name="messages")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    body = models.TextField()

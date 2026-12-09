from django.db.models.signals import post_save
from django.dispatch import receiver
from shared.hr.models import Employee

from packs.school.identity.services import enqueue, request_suspension
from packs.school.students.models import StudentProfile


@receiver(post_save, sender=StudentProfile, dispatch_uid="school_identity.student")
def student_status(
    sender: type[StudentProfile], instance: StudentProfile, raw: bool, **kwargs: object
) -> None:
    if raw:
        return
    if instance.is_void or instance.status != StudentProfile.Status.ACTIVE:
        request_suspension(instance.person_id)
    else:
        enqueue(instance.person)


@receiver(post_save, sender=Employee, dispatch_uid="school_identity.staff")
def staff_status(sender: type[Employee], instance: Employee, raw: bool, **kwargs: object) -> None:
    if raw:
        return
    if instance.is_void:
        request_suspension(instance.person_id)
    else:
        enqueue(instance.person)

from django.db import models
from kernel.accounts.models import Membership
from kernel.tenancy.models import BaseModel

from packs.school.students.models import StudentProfile


class Bus(BaseModel):
    code = models.SlugField(max_length=50)
    name = models.CharField(max_length=100)
    operator = models.ForeignKey(Membership, on_delete=models.PROTECT)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="school_transport_bus_code")
        ]


class Rider(BaseModel):
    student = models.OneToOneField(StudentProfile, on_delete=models.PROTECT)
    bus = models.ForeignKey(Bus, on_delete=models.PROTECT)
    stop = models.CharField(max_length=120)


class RiderProposal(BaseModel):
    student = models.OneToOneField(StudentProfile, on_delete=models.PROTECT)
    bus = models.ForeignKey(Bus, on_delete=models.PROTECT)
    stop = models.CharField(max_length=120)


class Trip(BaseModel):
    bus = models.ForeignKey(Bus, on_delete=models.PROTECT)
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True)
    seen_at = models.DateTimeField(null=True)
    latitude = models.DecimalField(max_digits=8, decimal_places=6, null=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["bus"],
                condition=models.Q(ended_at__isnull=True, is_void=False),
                name="school_transport_one_active_trip",
            ),
            models.CheckConstraint(
                condition=models.Q(latitude__range=(-90, 90), longitude__range=(-180, 180))
                | models.Q(latitude__isnull=True, longitude__isnull=True),
                name="school_transport_coordinates",
            ),
        ]

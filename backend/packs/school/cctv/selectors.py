from django.db.models import QuerySet
from kernel.tenancy.models import FeatureFlag

from packs.school.cctv.models import Camera


def enabled() -> bool:
    return FeatureFlag.objects.filter(code="school-cctv", enabled=True, is_void=False).exists()


def cameras() -> QuerySet[Camera]:
    return Camera.objects.filter(is_void=False).defer("credential_envelope").order_by("name", "pk")

from django.db import models
from kernel.tenancy.models import BaseModel


class Camera(BaseModel):
    code = models.SlugField(max_length=50)
    name = models.CharField(max_length=120)
    location = models.CharField(max_length=120)
    credential_envelope = models.TextField(editable=False)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="school_cctv_camera_code")
        ]

from base64 import urlsafe_b64encode
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils.crypto import salted_hmac
from django.utils.translation import gettext as _
from kernel.tenancy.context import tenant_id

from packs.school.cctv.models import Camera


@transaction.atomic
def register_camera(code: str, name: str, location: str, stream_url: str) -> Camera:
    error = _("Enter a valid RTSP or RTSPS camera URL.")
    try:
        parsed = urlsplit(stream_url)
        if (
            parsed.scheme not in ("rtsp", "rtsps")
            or not parsed.hostname
            or parsed.fragment
            or parsed.port == 0
            or any(character.isspace() or ord(character) < 32 for character in stream_url)
        ):
            raise ValidationError(error)
    except ValueError as exc:
        raise ValidationError(error) from exc
    school = tenant_id()
    if school is None:
        raise ValidationError(_("Choose an active school."))
    key = salted_hmac("sansar.school.cctv", str(school), algorithm="sha256").digest()
    envelope = Fernet(urlsafe_b64encode(key)).encrypt(stream_url.encode()).decode()
    try:
        with transaction.atomic():
            return Camera.objects.create(
                code=code, name=name, location=location, credential_envelope=envelope
            )
    except IntegrityError as exc:
        raise ValidationError(_("This camera code already exists.")) from exc

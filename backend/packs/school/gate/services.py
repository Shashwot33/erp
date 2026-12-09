from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from kernel.accounts.models import User
from kernel.events.catalogue import EventKind
from kernel.events.services import publish

from packs.school.gate.models import BiometricConsent, GateScan
from packs.school.gate.selectors import primary_guardians
from packs.school.students.models import StudentProfile
from packs.school.wallet.models import WalletCard


@transaction.atomic
def set_consent(actor: User, student_id: UUID, granted: bool) -> BiometricConsent:
    student = StudentProfile.objects.select_for_update().get(pk=student_id, is_void=False)
    if not primary_guardians(actor, student_id).select_for_update(of=("self",)).exists():
        raise PermissionDenied()
    consent, created = BiometricConsent.objects.get_or_create(
        student=student, defaults={"guardian": actor, "granted": granted}
    )
    if consent.is_void:
        raise ValidationError(_("This consent record is closed."))
    if not created and (consent.granted != granted or consent.guardian_id != actor.pk):
        consent.granted = granted
        consent.guardian = actor
        consent.save()
    return consent


def verify_replay(scan: GateScan, card_id: UUID, direction: str) -> GateScan:
    if scan.card_id != card_id or scan.direction != direction:
        raise ValidationError(_("This request key was already used for a different scan."))
    return scan


@transaction.atomic
def scan_card(card_id: UUID, direction: str, request_id: UUID) -> GateScan:
    prior = GateScan.objects.filter(request_id=request_id).first()
    if prior is not None:
        return verify_replay(prior, card_id, direction)
    card = WalletCard.objects.select_for_update(of=("self",)).get(
        pk=card_id,
        blocked=False,
        is_void=False,
        wallet__is_void=False,
        wallet__student__status=StudentProfile.Status.ACTIVE,
        wallet__student__is_void=False,
    )
    scan, created = GateScan.objects.get_or_create(
        request_id=request_id,
        defaults={
            "card": card,
            "student_id": card.wallet.student_id,
            "direction": direction,
        },
    )
    if created:
        publish(EventKind.GATE_SCANNED, scan.pk)
    return verify_replay(scan, card_id, direction)

from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from kernel.people.services import AddressDetails, add_address, create_person

from packs.school.academics.models import AcademicYear, Section
from packs.school.admissions.models import (
    Admission,
    AdmissionDecision,
    Application,
    ApplicationForm,
    Inquiry,
)
from packs.school.students.accounts import GuardianDetails, attach_guardian, attach_student
from packs.school.students.services import enrol_person


@transaction.atomic
def new_inquiry(first_name: str, last_name: str, contact: str, notes: str = "") -> Inquiry:
    return Inquiry.objects.create(
        first_name=first_name, last_name=last_name, contact=contact, notes=notes
    )


@transaction.atomic
def submit_application(
    inquiry_id: UUID, form_id: UUID, year_id: UUID, section_id: UUID, fields: dict[str, object]
) -> Application:
    inquiry = Inquiry.objects.select_for_update().get(pk=inquiry_id, is_void=False)
    if inquiry.stage != "new":
        raise ValidationError(_("This inquiry already has a submitted application."))
    form = ApplicationForm.objects.get(pk=form_id, is_void=False)
    try:
        Draft202012Validator.check_schema(form.schema)
    except SchemaError as exc:
        raise ValidationError(_("The application form configuration is invalid.")) from exc

    # Remote references are excluded. Tenant schemas validate local data only.
    def contains_reference(node: object) -> bool:
        if isinstance(node, dict):
            return any(
                key in {"$ref", "$dynamicRef"} or contains_reference(value)
                for key, value in node.items()
            )
        if isinstance(node, list):
            return any(contains_reference(value) for value in node)
        return False

    if contains_reference(form.schema):
        raise ValidationError(_("Application forms cannot use schema references."))
    if not Draft202012Validator(form.schema).is_valid(fields):
        raise ValidationError(_("Application fields do not match the configured form."))
    year = AcademicYear.objects.get(pk=year_id, is_void=False)
    section = Section.objects.get(pk=section_id, is_void=False)
    application = Application.objects.create(
        inquiry=inquiry,
        form=form,
        year=year,
        section=section,
        fields=fields,
    )
    inquiry.stage = "applied"
    inquiry.save()
    return application


@transaction.atomic
def decide_admission(application_id: UUID, accepted: bool, reason: str) -> AdmissionDecision:
    application = Application.objects.select_for_update().get(pk=application_id, is_void=False)
    inquiry = Inquiry.objects.select_for_update().get(pk=application.inquiry_id, is_void=False)
    if inquiry.stage != "applied":
        raise ValidationError(_("Only a submitted application can be decided."))
    decision = AdmissionDecision.objects.create(
        application=application, accepted=accepted, reason=reason
    )
    inquiry.stage = "accepted" if accepted else "declined"
    inquiry.save()
    return decision


@transaction.atomic
def admit(
    application_id: UUID,
    guardian: GuardianDetails | None = None,
    address: AddressDetails | None = None,
) -> Admission:
    application = (
        Application.objects.select_for_update()
        .select_related("year", "section")
        .get(pk=application_id, is_void=False)
    )
    previous = Admission.objects.filter(application=application, is_void=False).first()
    if previous:
        return previous
    inquiry = Inquiry.objects.select_for_update().get(pk=application.inquiry_id, is_void=False)
    if inquiry.stage != "accepted":
        raise ValidationError(_("An accepted decision is required before admission."))
    person = create_person({"first_name": inquiry.first_name, "last_name": inquiry.last_name})
    if address is not None:
        add_address(person.pk, address)
    student = enrol_person(person, application.year, application.section)
    attach_student(student)
    if guardian:
        attach_guardian(student, guardian)
    admission = Admission.objects.create(
        application=application, student=student, date=timezone.localdate()
    )
    inquiry.stage = "admitted"
    inquiry.save()
    return admission

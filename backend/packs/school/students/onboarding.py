from kernel.events.catalogue import EventMessage
from kernel.tenancy.models import FeatureFlag
from shared.notify.services import enqueue_in_app

from packs.school.fees.services import assign_admission_structure
from packs.school.identity.services import enqueue_for_person
from packs.school.students.selectors import active_guardian_accounts, admission_context
from packs.school.transport.services import propose_admission_rider
from packs.school.wallet.services import prepare_admission_card

FEATURE = "school-student-onboarding"


def project_admitted_student(event: EventMessage) -> None:
    if not FeatureFlag.objects.filter(code=FEATURE, enabled=True, is_void=False).exists():
        return
    context = admission_context(event.aggregate_id)
    if context is None:
        return
    student_id, person_id, year_id, classroom_id = context
    enqueue_for_person(person_id)
    prepare_admission_card(student_id)
    assign_admission_structure(student_id, year_id, classroom_id)
    propose_admission_rider(student_id, person_id)
    for guardian_id in active_guardian_accounts(student_id):
        enqueue_in_app(
            "guardian-welcome", key=f"{event.id}:{guardian_id}", user_id=guardian_id, values={}
        )

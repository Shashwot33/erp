from datetime import time

import pytest
from django.core.exceptions import ValidationError
from django.core.files.storage import storages
from django.test import override_settings
from kernel.audit.models import AuditEvent
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from packs.school.academics.services import configure_subject
from packs.school.exams.exports import render_result_pdf
from packs.school.exams.models import ExamComponent, MarksheetTemplate, Result
from packs.school.exams.services import (
    Mark,
    compute_results,
    enter_marks,
    lock_marks,
    request_unlock,
    unlock_marks,
)
from packs.school.exams.setup import configure_exam, configure_policy
from packs.school.students.models import Enrollment
from packs.school.students.services import register_student
from shared.workflow.models import TaskInbox, WorkflowDefinition
from shared.workflow.services import decide
from test_kernel import add_member
from test_people import MEMORY_STORAGE
from test_school_sis import setup_school

pytestmark = pytest.mark.django_db


@override_settings(STORAGES=MEMORY_STORAGE)
def test_result_grace_absence_rank_pdf_and_audited_unlock() -> None:
    tenant = Tenant.objects.create(slug="exam-test", name="Exams")
    staff = add_member(tenant, "exam-admin@example.test", role="admin")
    owner = add_member(tenant, "exam-owner@example.test", role="owner")
    with tenant_scope(tenant.pk):
        current, _, section, _ = setup_school()
        subject = configure_subject(section.classroom_id, "Math", "math")
        policy = configure_policy(
            code="sample",
            name="Sample",
            score_mode="percentage",
            rank_method="competition",
            required_subjects=["math"],
            grace_basis_points=100,
            grace_subject_limit=1,
            require_component_pass=True,
            bands=[
                {"minimum": 0, "maximum": 3999, "grade": "F", "points": 0},
                {"minimum": 4000, "maximum": 10000, "grade": "P", "points": 200},
            ],
        )
        exam = configure_exam(
            year_id=current.pk,
            section_id=section.pk,
            policy_id=policy.pk,
            name="First term",
            term="First",
            starts_on=current.starts_on,
            ends_on=current.ends_on,
            supplementary_id=None,
            subjects=[
                {
                    "subject_id": subject.pk,
                    "exam_date": current.starts_on,
                    "starts_at": time(8),
                    "pass_basis_points": 4000,
                    "components": [
                        {
                            "name": "Theory",
                            "code": "theory",
                            "full_marks": 100,
                            "pass_marks": 30,
                            "weight": 10000,
                        }
                    ],
                }
            ],
        )
        component = ExamComponent.objects.get(exam_subject__exam=exam)
        input_marks = []
        for index, (points, absent) in enumerate(
            [(40, False), (40, False), (39, False), (0, True)]
        ):
            student = register_student(
                {"first_name": f"Student {index}", "last_name": "Test"},
                year_id=current.pk,
                section_id=section.pk,
            )
            enrollment = Enrollment.objects.get(student=student)
            input_marks.append(Mark(enrollment.pk, points, absent))
        assert enter_marks(staff.user, component.pk, input_marks) == 4
        preview = compute_results(exam.pk, dry_run=True)
        assert not Result.objects.exists()
        assert sorted(row["rank"] for row in preview if row["rank"] is not None) == [1, 1, 1]
        assert sum(row["passed"] for row in preview) == 3
        assert any(row["details"][0]["grace"] == 100 for row in preview)
        assert lock_marks(exam.pk) == 4
        with pytest.raises(ValidationError):
            enter_marks(staff.user, component.pk, input_marks[:1])
        compute_results(exam.pk, dry_run=False)
        compute_results(exam.pk, dry_run=False)
        assert Result.objects.filter(exam=exam).count() == 4
        result = Result.objects.get(exam=exam, enrollment_id=input_marks[0].enrollment_id)
        template = MarksheetTemplate.objects.create(
            name="Report",
            layout={"header": "Report", "columns": ["subject", "grade"]},
        )
        pdf = render_result_pdf(owner.user, result, template, "marksheet")
        with storages["default"].open(pdf.key) as file:
            assert file.read(5) == b"%PDF-"
        WorkflowDefinition.objects.create(
            code="marks-unlock",
            label="Unlock",
            steps=[{"role": "owner", "sla_hours": 24}],
        )
        approval = request_unlock(staff.user, exam.pk)
        task = TaskInbox.objects.get(recipient=owner.user)
        decide(owner.user, task.pk, approve=True)
        assert unlock_marks(staff.user, exam.pk, approval.pk) == 4
        assert AuditEvent.objects.filter(action="marks_unlocked", object_id=exam.pk).exists()

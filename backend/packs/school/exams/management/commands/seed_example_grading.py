from typing import Any

from django.core.management.base import BaseCommand
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant

from packs.school.exams.models import GradeBand, GradeScheme


class Command(BaseCommand):
    help = "Load clearly labelled, unofficial example grading schemes."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("tenant")

    def handle(self, *args: Any, **options: Any) -> None:
        tenant = Tenant.objects.get(slug=options["tenant"])
        with tenant_scope(tenant.pk):
            for code, label, bands in (
                (
                    "example-percentage",
                    "EXAMPLE percentage",
                    [
                        (0, 3999, "F", 0),
                        (4000, 5999, "C", 200),
                        (6000, 7999, "B", 300),
                        (8000, 10000, "A", 400),
                    ],
                ),
                (
                    "example-gpa",
                    "EXAMPLE GPA bands",
                    [
                        (0, 3999, "NG", 0),
                        (4000, 5499, "C", 200),
                        (5500, 6999, "B", 280),
                        (7000, 8499, "B+", 320),
                        (8500, 10000, "A", 400),
                    ],
                ),
            ):
                scheme, created = GradeScheme.objects.get_or_create(
                    code=code,
                    defaults={"name": label, "is_example": True},
                )
                if created:
                    for minimum, maximum, grade, points in bands:
                        GradeBand.objects.create(
                            scheme=scheme,
                            minimum=minimum,
                            maximum=maximum,
                            grade=grade,
                            points=points,
                            remark="Illustrative example",
                        )

from typing import Any, cast
from uuid import UUID

from django.core.files.storage import storages
from django.db import transaction
from django.db.models import QuerySet
from django.http import HttpResponse, HttpResponseBase
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.audit.services import record
from kernel.files.models import FileAsset
from kernel.rbac.permissions import RequiresPermission
from kernel.rbac.services import has_permission
from kernel.tenancy.context import tenant_id
from rest_framework import generics, serializers
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from packs.school.academics.models import TeacherAssignment
from packs.school.academics.views import IdOutput
from packs.school.attendance.views import CountOutput
from packs.school.exams import exports, services, setup, tasks
from packs.school.exams.models import Exam, ExamComponent, MarkEntry, MarksheetTemplate, Result
from packs.school.students.selectors import visible_students


class GradeBandInput(InputSerializer):
    minimum = serializers.IntegerField(min_value=0, max_value=10000)
    maximum = serializers.IntegerField(min_value=0, max_value=10000)
    grade = serializers.CharField(max_length=10)
    points = serializers.IntegerField(min_value=0, max_value=1000)
    remark = serializers.CharField(max_length=150, default="", allow_blank=True)


class PolicyInput(InputSerializer):
    code = serializers.SlugField(max_length=60)
    name = serializers.CharField(max_length=120)
    bands = GradeBandInput(many=True, min_length=1, max_length=30)  # type: ignore[call-arg]
    score_mode = serializers.ChoiceField(choices=["percentage", "gpa"])
    rank_method = serializers.ChoiceField(choices=["dense", "competition"])
    required_subjects = serializers.ListField(
        child=serializers.SlugField(max_length=50), default=list
    )
    grace_basis_points = serializers.IntegerField(min_value=0, max_value=10000, default=0)
    grace_subject_limit = serializers.IntegerField(min_value=0, max_value=100, default=0)
    require_component_pass = serializers.BooleanField(default=True)


class NewPolicy(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.exams.manage"

    @extend_schema(request=PolicyInput, responses={201: IdOutput})
    def post(self, request: Request) -> Response:
        item = setup.configure_policy(**data_for(PolicyInput, request))
        return Response({"id": item.pk}, status=201)


class AssessmentInput(InputSerializer):
    code = serializers.SlugField(max_length=40)
    name = serializers.CharField(max_length=100)
    full_marks = serializers.IntegerField(min_value=1, max_value=10000)
    pass_marks = serializers.IntegerField(min_value=0, max_value=10000)
    weight = serializers.IntegerField(min_value=1, max_value=10000)


class ExamSubjectInput(InputSerializer):
    subject_id = serializers.UUIDField()
    exam_date = serializers.DateField()
    starts_at = serializers.TimeField()
    pass_basis_points = serializers.IntegerField(min_value=0, max_value=10000)
    components = AssessmentInput(many=True, min_length=1, max_length=20)  # type: ignore[call-arg]


class ScheduleInput(InputSerializer):
    year_id = serializers.UUIDField()
    section_id = serializers.UUIDField()
    policy_id = serializers.UUIDField()
    name = serializers.CharField(max_length=120)
    term = serializers.CharField(max_length=120)
    starts_on = serializers.DateField()
    ends_on = serializers.DateField()
    subjects = ExamSubjectInput(many=True, min_length=1, max_length=40)  # type: ignore[call-arg]
    supplementary_id = serializers.UUIDField(default=None, allow_null=True)


class ExamOutput(serializers.ModelSerializer[Exam]):
    academic_year = serializers.CharField(source="term.academic_year.name")
    section = serializers.CharField(source="section.name")

    class Meta:
        model = Exam
        fields = ("id", "name", "academic_year", "section", "published_on", "results_ready")


class Exams(generics.ListCreateAPIView[Exam]):
    permission_classes = [RequiresPermission]
    serializer_class = ExamOutput

    @property
    def permission_code(self) -> str:
        return "school.exams.manage" if self.request.method == "POST" else "school.exams.mark"

    def get_queryset(self) -> QuerySet[Exam]:
        query = (
            Exam.objects.filter(is_void=False)
            .select_related("term__academic_year", "section")
            .order_by("-term__starts_on", "id")
        )
        if getattr(self, "swagger_fake_view", False):
            return query.none()
        user = cast(User, self.request.user)
        if has_permission(user, "school.exams.manage"):
            return query
        from django.db.models import Exists, OuterRef

        assignments = TeacherAssignment.objects.filter(
            teacher=user,
            section_id=OuterRef("section_id"),
            academic_year_id=OuterRef("term__academic_year_id"),
            is_void=False,
        )
        return query.filter(Exists(assignments))

    @extend_schema(request=ScheduleInput, responses={201: ExamOutput})
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        exam = setup.configure_exam(**data_for(ScheduleInput, request))
        return Response(ExamOutput(exam).data, status=201)


class ComponentOutput(serializers.ModelSerializer[ExamComponent]):
    subject = serializers.CharField(source="exam_subject.subject.name")
    assessment = serializers.CharField(source="assessment_type.name")
    day = serializers.DateField(source="exam_subject.exam_date")
    starts_at = serializers.TimeField(source="exam_subject.starts_at")

    class Meta:
        model = ExamComponent
        fields = ("id", "subject", "assessment", "day", "starts_at", "full_marks", "pass_marks")


class Routine(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.exams.mark"

    @extend_schema(responses=ComponentOutput(many=True))
    def get(self, request: Request, exam_id: UUID) -> Response:
        exam = Exams()
        exam.request = request
        exam.get_queryset().get(pk=exam_id)
        components = ExamComponent.objects.filter(exam_subject__exam_id=exam_id, is_void=False)
        return Response(
            ComponentOutput(
                components.select_related("exam_subject__subject", "assessment_type").order_by(
                    "exam_subject__exam_date", "id"
                ),
                many=True,
            ).data
        )


class MarkRow(InputSerializer):
    enrollment_id = serializers.UUIDField()
    marks = serializers.IntegerField(min_value=0, max_value=10000)
    absent = serializers.BooleanField(default=False)


class MarkListInput(InputSerializer):
    marks = MarkRow(many=True, max_length=1000)  # type: ignore[call-arg]


class GridRow(MarkRow):
    name = serializers.CharField()
    locked = serializers.BooleanField()
    marks = serializers.IntegerField(allow_null=True)


class MarkGrid(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.exams.mark"

    @extend_schema(responses=GridRow(many=True))
    def get(self, request: Request, component_id: UUID) -> Response:
        component = ExamComponent.objects.select_related("exam_subject__exam__term").get(
            pk=component_id, is_void=False
        )
        services.authorize_component(cast(User, request.user), component)
        entries = {
            row.enrollment_id: row
            for row in MarkEntry.objects.filter(
                component=component,
                is_void=False,
            )
        }
        payload = []
        for row in services.exam_enrollments(component.exam_subject.exam):
            person = row.student.person
            prior = entries.get(row.pk)
            payload.append(
                {
                    "enrollment_id": row.pk,
                    "name": f"{person.first_name} {person.last_name}",
                    "marks": prior.marks if prior else None,
                    "absent": prior.absent if prior else False,
                    "locked": prior.locked if prior else False,
                }
            )
        record("read_sensitive", "school_exams.markentry", component_id)
        return Response(payload)

    @extend_schema(request=MarkListInput, responses=CountOutput)
    def post(self, request: Request, component_id: UUID) -> Response:
        marks = [services.Mark(**mark) for mark in data_for(MarkListInput, request)["marks"]]
        return Response(
            {"count": services.enter_marks(cast(User, request.user), component_id, marks)}
        )


class MarkUpload(InputSerializer):
    file = serializers.FileField()


class MarkExcel(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.exams.mark"
    parser_classes = [MultiPartParser]

    @extend_schema(responses={200: {"type": "string", "format": "binary"}})
    def get(self, request: Request, component_id: UUID) -> HttpResponseBase:
        content = exports.mark_template(cast(User, request.user), component_id)
        response = HttpResponse(
            content,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="marks.xlsx"'
        return response

    @extend_schema(request={"multipart/form-data": MarkUpload}, responses=CountOutput)
    def post(self, request: Request, component_id: UUID) -> Response:
        file = data_for(MarkUpload, request)["file"]
        return Response(
            {"count": exports.mark_import(cast(User, request.user), component_id, file)}
        )


class Lock(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.exams.manage"

    @extend_schema(request=None, responses=CountOutput)
    def post(self, request: Request, exam_id: UUID) -> Response:
        return Response({"count": services.lock_marks(exam_id)})


class UnlockApproval(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.exams.manage"

    @extend_schema(request=None, responses={202: IdOutput})
    def post(self, request: Request, exam_id: UUID) -> Response:
        instance = services.request_unlock(cast(User, request.user), exam_id)
        return Response({"id": instance.pk}, status=202)


class UnlockInput(InputSerializer):
    approval_id = serializers.UUIDField()


class Unlock(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.exams.manage"

    @extend_schema(request=UnlockInput, responses=CountOutput)
    def post(self, request: Request, exam_id: UUID) -> Response:
        return Response(
            {
                "count": services.unlock_marks(
                    cast(User, request.user),
                    exam_id,
                    data_for(UnlockInput, request)["approval_id"],
                )
            }
        )


class ComputeInput(InputSerializer):
    dry_run = serializers.BooleanField(default=True)


class ComputeOutput(InputSerializer):
    results = serializers.ListField(child=serializers.DictField())


class Compute(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.exams.manage"

    @extend_schema(request=ComputeInput, responses={200: ComputeOutput, 202: None})
    def post(self, request: Request, exam_id: UUID) -> Response:
        if data_for(ComputeInput, request)["dry_run"]:
            return Response({"results": services.compute_results(exam_id, dry_run=True)})
        Exam.objects.get(pk=exam_id, is_void=False)
        tenant = tenant_id()
        transaction.on_commit(lambda: tasks.calculate_exam.delay(str(tenant), str(exam_id)))
        return Response(status=202)


class PublishInput(InputSerializer):
    on = serializers.DateField()


class Publish(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.exams.manage"

    @extend_schema(request=PublishInput, responses=ExamOutput)
    def post(self, request: Request, exam_id: UUID) -> Response:
        exam = services.publish_results(exam_id, data_for(PublishInput, request)["on"])
        return Response(ExamOutput(exam).data)


class ResultOutput(serializers.ModelSerializer[Result]):
    exam_name = serializers.CharField(source="exam.name")
    student_id = serializers.UUIDField(source="enrollment.student_id")
    position = serializers.IntegerField(source="rank.position", allow_null=True)

    class Meta:
        model = Result
        fields = (
            "id",
            "exam_id",
            "exam_name",
            "student_id",
            "score",
            "grade_points",
            "passed",
            "position",
            "details",
        )


class PublishedResults(generics.ListAPIView[Result]):
    permission_classes = [RequiresPermission]
    permission_code = "school.students.read"
    serializer_class = ResultOutput

    def get_queryset(self) -> QuerySet[Result]:
        if getattr(self, "swagger_fake_view", False):
            return Result.objects.none()
        students = visible_students(cast(User, self.request.user))
        return (
            Result.objects.filter(
                enrollment__student_id__in=students.values("pk"),
                is_void=False,
                enrollment__is_void=False,
                exam__is_void=False,
                exam__published_on__lte=timezone.localdate(),
            )
            .select_related("rank", "exam", "enrollment")
            .order_by("-exam__published_on", "id")
        )


class LayoutInput(InputSerializer):
    name = serializers.CharField(max_length=150)
    header = serializers.CharField(max_length=150)
    columns = serializers.ListField(
        child=serializers.ChoiceField(choices=exports.COLUMNS), min_length=1
    )
    remarks = serializers.CharField(max_length=300, default="", allow_blank=True)
    signatures = serializers.ListField(
        child=serializers.CharField(max_length=100), default=list, max_length=6
    )
    logo = serializers.UUIDField(required=False, allow_null=True)


class Layouts(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.exams.manage"

    @extend_schema(request=LayoutInput, responses={201: IdOutput})
    def post(self, request: Request) -> Response:
        data = data_for(LayoutInput, request)
        name = data.pop("name")
        if data.get("logo"):
            data["logo"] = str(data["logo"])
        template = MarksheetTemplate.objects.create(name=name, layout=data)
        return Response({"id": template.pk}, status=201)


class LayoutDetail(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.exams.manage"

    @extend_schema(request=LayoutInput, responses=IdOutput)
    def put(self, request: Request, template_id: UUID) -> Response:
        data = data_for(LayoutInput, request)
        name = data.pop("name")
        if data.get("logo"):
            data["logo"] = str(data["logo"])
        with transaction.atomic():
            layout = MarksheetTemplate.objects.select_for_update().get(
                pk=template_id, is_void=False
            )
            layout.name = name
            layout.layout = data
            layout.save()
        return Response({"id": layout.pk})


class ResultDocumentInput(InputSerializer):
    template_id = serializers.UUIDField()
    kind = serializers.ChoiceField(
        choices=["marksheet", "report-card", "character"], default="marksheet"
    )


class DocumentLink(InputSerializer):
    url = serializers.URLField()


class ResultPdf(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.exams.manage"

    @extend_schema(request=ResultDocumentInput, responses={200: DocumentLink, 202: None})
    def post(self, request: Request, result_id: UUID) -> Response:
        result = Result.objects.get(pk=result_id, is_void=False)
        data = data_for(ResultDocumentInput, request)
        template = MarksheetTemplate.objects.get(pk=data["template_id"], is_void=False)
        kind = data["kind"]
        file = FileAsset.objects.filter(
            key=exports.result_asset_key(result, template, kind)
        ).first()
        if file:
            record("read_sensitive", "files.fileasset", file.pk)
            return Response({"url": storages["downloads"].url(file.key)})
        actor = cast(User, request.user)
        tenant = tenant_id()
        transaction.on_commit(
            lambda: tasks.generate_marksheet.delay(
                str(tenant),
                str(actor.pk),
                str(result.pk),
                str(template.pk),
                kind,
            )
        )
        return Response(status=202)


class ExamAnalysisOutput(InputSerializer):
    count = serializers.IntegerField()
    passed = serializers.IntegerField()
    subjects = serializers.ListField(child=serializers.DictField())


class ExamAnalysis(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.exams.manage"

    @extend_schema(responses=ExamAnalysisOutput)
    def get(self, request: Request, exam_id: UUID) -> Response:
        Exam.objects.get(pk=exam_id, results_ready=True, is_void=False)
        results = Result.objects.filter(exam_id=exam_id, is_void=False, enrollment__is_void=False)
        subjects: dict[str, dict[str, Any]] = {}
        passed = 0
        for result in results:
            passed += int(result.passed)
            for item in result.details:
                subject = subjects.setdefault(
                    item["code"],
                    {
                        "subject": item["subject"],
                        "count": 0,
                        "passed": 0,
                        "total_basis_points": 0,
                    },
                )
                subject["count"] += 1
                subject["passed"] += int(item["pass"])
                subject["total_basis_points"] += item["score"]
        return Response(
            {"count": len(results), "passed": passed, "subjects": list(subjects.values())}
        )


class BulkResultPdf(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.exams.manage"

    @extend_schema(request=ResultDocumentInput, responses={202: CountOutput})
    def post(self, request: Request, exam_id: UUID) -> Response:
        exam = Exam.objects.get(pk=exam_id, is_void=False, results_ready=True)
        data = data_for(ResultDocumentInput, request)
        template = MarksheetTemplate.objects.get(pk=data["template_id"], is_void=False)
        rows = list(
            Result.objects.filter(exam=exam, is_void=False, enrollment__is_void=False).values_list(
                "pk", flat=True
            )
        )
        user = cast(User, request.user)
        tenant = tenant_id()

        def queue() -> None:
            for key in rows:
                tasks.generate_marksheet.delay(
                    str(tenant), str(user.pk), str(key), str(template.pk), data["kind"]
                )

        transaction.on_commit(queue)
        return Response({"count": len(rows)}, status=202)

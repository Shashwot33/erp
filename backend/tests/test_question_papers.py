import pytest
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
def test_drafts_are_private_and_paper_requires_approval_and_exact_marks() -> None:
    school = Tenant.objects.create(slug="question-school", name="School")
    other = Tenant.objects.create(slug="question-other", name="Other")
    emails = {
        "teacher": "question-teacher@example.test",
        "peer": "question-peer@example.test",
        "admin": "question-admin@example.test",
        "student": "question-student@example.test",
    }
    for key, email in emails.items():
        add_member(school, email, role="teacher" if key == "peer" else key)
    outsider = "question-other@example.test"
    add_member(other, outsider, role="admin")
    teacher, peer, admin, student = [tenant_client(school) for _ in emails]
    for client, email in zip((teacher, peer, admin, student), emails.values(), strict=True):
        authenticate(client, email)
    root = "/api/v1/school/questions/"
    query = {"subject": "Mathematics", "chapter": "Decimals", "language": "en", "marks": 5}
    assert teacher.post(root, query, format="json").status_code == 404
    for tenant in (school, other):
        with tenant_scope(tenant.pk):
            FeatureFlag.objects.create(code="school-question-drafts", enabled=True)
    generated = teacher.post(root, query, format="json")
    assert generated.status_code == 200, generated.content
    row = generated.json()
    assert row["approved"] is False and "Decimals" in row["prompt"]
    assert teacher.post(root, query, format="json").json()["id"] == row["id"]
    assert peer.get(root).json()["questions"] == []
    assert student.get(root).status_code == 403

    selected = {"question_ids": [row["id"]], "expected_marks": 5, "title": "Example paper"}
    review = f"{root}{row['id']}/approve/"
    paper = f"{root}paper/"
    assert teacher.post(paper, selected, format="json").status_code == 400
    assert teacher.post(review).status_code == 403
    other_admin = tenant_client(other)
    authenticate(other_admin, outsider)
    assert other_admin.post(review).status_code == 404
    assert admin.post(review).json()["approved"] is True
    assert peer.get(root).json()["questions"][0]["approved"]
    assert teacher.post(paper, {**selected, "expected_marks": 7}, format="json").status_code == 400
    repeated = {**selected, "question_ids": [row["id"], row["id"]], "expected_marks": 10}
    assert teacher.post(paper, repeated, format="json").status_code == 400
    response = teacher.post(paper, selected, format="json")
    assert response.status_code == 200 and response.content.startswith(b"%PDF")
    assert other_admin.post(paper, selected, format="json").status_code == 400

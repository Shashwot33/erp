from hashlib import sha256
from typing import Protocol
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils.translation import gettext as _
from kernel.accounts.models import User
from kernel.files.pdf import render_pdf
from kernel.tenancy.models import FeatureFlag

from packs.school.exams.models import QuestionDraft


def enabled() -> bool:
    return FeatureFlag.objects.filter(
        code="school-question-drafts", enabled=True, is_void=False
    ).exists()


def visible_questions(user: User, can_review: bool) -> QuerySet[QuestionDraft]:
    rows = QuestionDraft.objects.filter(is_void=False).order_by("-created_at", "pk")
    if can_review:
        return rows
    return rows.filter(Q(author=user) | Q(reviewed_by__isnull=False))


class QuestionProvider(Protocol):
    def draft(self, chapter: str, language: str) -> str: ...


class FakeQuestionProvider:
    def draft(self, chapter: str, language: str) -> str:
        if language == "ne":
            return f"{chapter} का दुई प्रमुख अवधारणा उदाहरणसहित व्याख्या गर्नुहोस्।"
        return f"Explain two key concepts from {chapter}, with an example for each."


provider: QuestionProvider = FakeQuestionProvider()


@transaction.atomic
def generate_draft(
    author: User, *, subject: str, chapter: str, language: str, marks: int
) -> QuestionDraft:
    prompt = provider.draft(chapter, language)
    normalized = " ".join(prompt.casefold().split())
    fingerprint = sha256(f"{subject.casefold()}:{language}:{normalized}".encode()).hexdigest()
    row, _created = QuestionDraft.objects.get_or_create(
        fingerprint=fingerprint,
        defaults={
            "author": author,
            "subject": subject,
            "chapter": chapter,
            "language": language,
            "prompt": prompt,
            "marks": marks,
        },
    )
    if row.is_void or row.marks != marks:
        raise ValidationError(_("This question already exists with a different state or marks."))
    if row.author_id != author.pk and row.reviewed_by_id is None:
        raise ValidationError(_("This draft is already awaiting review."))
    return row


@transaction.atomic
def approve_question(reviewer: User, question_id: UUID) -> QuestionDraft:
    row = QuestionDraft.objects.select_for_update().get(pk=question_id, is_void=False)
    if row.reviewed_by_id is not None:
        return row
    if row.author_id == reviewer.pk:
        raise ValidationError(_("The author needs a different reviewer."))
    row.reviewed_by = reviewer
    row.save()
    return row


def paper(question_ids: list[UUID], expected_marks: int, title: str) -> bytes:
    if len(set(question_ids)) != len(question_ids):
        raise ValidationError(_("Choose each question once."))
    rows = QuestionDraft.objects.filter(
        pk__in=question_ids, is_void=False, reviewed_by__isnull=False
    ).in_bulk()
    if len(rows) != len(question_ids):
        raise ValidationError(_("Choose approved questions from this school."))
    questions = [rows[key] for key in question_ids]
    if sum(row.marks for row in questions) != expected_marks:
        raise ValidationError(_("The selected questions do not match the paper marks."))
    return render_pdf(
        "exams/question_paper.html",
        {"questions": questions, "title": title, "marks": expected_marks},
    )

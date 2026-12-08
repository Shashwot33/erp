from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from math import log1p
from unicodedata import category, normalize
from uuid import UUID

from kernel.accounts.models import User
from kernel.audit.services import record
from kernel.rbac.services import has_permission
from kernel.tenancy.models import FeatureFlag
from rest_framework.exceptions import NotFound, PermissionDenied

from packs.school.assistant.catalog import FAMILY, WORKSPACE, Topic
from packs.school.portal import selectors


def tokens(text: str) -> set[str]:
    normalized = normalize("NFKC", text).casefold()
    return set("".join(char if category(char)[0] in "LMN" else " " for char in normalized).split())


def match(question: str, topics: Iterable[Topic]) -> Topic | None:
    candidates = [(topic, tokens(topic.vocabulary)) for topic in topics]
    words = tokens(question)
    frequency = Counter(word for _, vocabulary in candidates for word in vocabulary)
    ranked = sorted(
        (
            (
                sum(
                    log1p(len(candidates) / frequency[word]) for word in sorted(words & vocabulary)
                ),
                topic,
            )
            for topic, vocabulary in candidates
        ),
        key=lambda item: item[0],
        reverse=True,
    )
    if not ranked or ranked[0][0] == 0:
        return None
    if len(ranked) > 1 and ranked[1][0] >= ranked[0][0] * 0.85:
        return None
    return ranked[0][1]


@dataclass(frozen=True, slots=True)
class Answer:
    topic: str
    destination: str = ""
    balance_paisa: str | None = None
    attendance: dict[str, int] | None = None


def ask(user: User, *, question: str, surface: str, student_id: UUID | None) -> Answer:
    disabled = set(
        FeatureFlag.objects.filter(is_void=False, enabled=False).values_list("code", flat=True)
    )
    if surface == "family" and (
        "portal" in disabled or not has_permission(user, "school.portal.read")
    ):
        record(
            "assistant_query", "school_assistant", after={"surface": surface, "outcome": "denied"}
        )
        raise PermissionDenied()
    candidates = FAMILY if surface == "family" else WORKSPACE
    grants = {
        code for code in {topic.permission for topic in candidates} if has_permission(user, code)
    }
    topic = match(
        question,
        (
            topic
            for topic in candidates
            if topic.permission in grants and topic.module not in disabled
        ),
    )
    if topic is None:
        record(
            "assistant_query",
            "school_assistant",
            after={"surface": surface, "outcome": "unresolved"},
        )
        return Answer("unresolved")

    balance: str | None = None
    attendance: dict[str, int] | None = None
    if student_id and surface == "family" and topic.code in {"balance", "attendance_overview"}:
        student = selectors.children(user).filter(pk=student_id).first()
        if student is None:
            record(
                "assistant_query",
                "school_assistant",
                after={"surface": surface, "outcome": "denied"},
            )
            raise NotFound()
        if topic.code == "balance":
            balance = str(selectors.outstanding_balance(student))
        else:
            attendance = selectors.month_attendance(selectors.current_enrollment(student))
        record("read_sensitive", "school_assistant", student.pk, after={"tool": topic.code})

    record("assistant_query", "school_assistant", after={"surface": surface, "topic": topic.code})
    return Answer(topic.code, topic.destination, balance, attendance)

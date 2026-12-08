from itertools import islice
from typing import Any

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from kernel.accounts.models import User
from kernel.audit.services import record
from kernel.rbac.services import has_permission

from shared.reports.models import SavedReport
from shared.reports.registry import Dataset, get_dataset


def authorized_dataset(user: User, code: str, filters: dict[str, str]) -> Dataset:
    dataset = get_dataset(code)
    if not has_permission(user, dataset.permission):
        raise PermissionDenied
    if filters.keys() - dataset.filters:
        raise ValidationError(_("The dataset does not support one or more filters."))
    return dataset


def run_report(
    user: User, code: str, filters: dict[str, str]
) -> tuple[Dataset, list[dict[str, Any]]]:
    dataset = authorized_dataset(user, code, filters)
    rows = list(islice(dataset.rows(filters), 10001))
    if len(rows) > 10000:
        raise ValidationError(_("Add a narrower filter to export at most 10,000 rows."))
    record("read_sensitive", "reports.dataset", after={"dataset": code})
    return dataset, rows


@transaction.atomic
def save_report(user: User, *, name: str, dataset: str, filters: dict[str, str]) -> SavedReport:
    authorized_dataset(user, dataset, filters)
    saved, created = SavedReport.objects.select_for_update().get_or_create(
        owner=user, name=name, defaults={"dataset": dataset, "filters": filters}
    )
    if not created:
        saved.dataset = dataset
        saved.filters = filters
        saved.save()
    return saved

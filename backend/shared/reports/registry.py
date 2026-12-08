from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from rest_framework.exceptions import NotFound


@dataclass(frozen=True)
class Dataset:
    permission: str
    columns: tuple[str, ...]
    filters: frozenset[str]
    rows: Callable[[dict[str, str]], Iterable[dict[str, Any]]]


datasets: dict[str, Dataset] = {}


def register(code: str, dataset: Dataset) -> None:
    if code in datasets and datasets[code] != dataset:
        raise ValueError("Report dataset already registered.")
    datasets[code] = dataset


def get_dataset(code: str) -> Dataset:
    try:
        return datasets[code]
    except KeyError as exc:
        raise NotFound() from exc

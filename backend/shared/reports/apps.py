from django.apps import AppConfig


class ReportsConfig(AppConfig):
    name = "shared.reports"

    def ready(self) -> None:
        from shared.reports.datasets import collections, trial
        from shared.reports.registry import Dataset, register

        register(
            "finance-collections",
            Dataset(
                "finance.read",
                ("date", "method__kind", "total"),
                frozenset({"start", "end"}),
                collections,
            ),
        )
        register(
            "finance-trial-balance",
            Dataset(
                "finance.read",
                ("account__code", "account__name", "debit_total", "credit_total"),
                frozenset({"as_of"}),
                trial,
            ),
        )

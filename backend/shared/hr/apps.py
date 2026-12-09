from django.apps import AppConfig


class HrConfig(AppConfig):
    name = "shared.hr"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions("hr.leave", default_roles=("owner", "admin"))
        register_permissions("hr.leave", default_roles=("principal", "coordinator"))
        register_permissions("hr.payroll", default_roles=("owner", "accountant"))
        register_permissions("hr.payroll.approve", default_roles=("owner", "principal"))
        register_permissions("hr.payroll.configure", default_roles=("owner",))
        register_permissions("hr.staff_summary", default_roles=("owner", "admin"))
        register_permissions("hr.payroll.bank", default_roles=("owner", "accountant"))

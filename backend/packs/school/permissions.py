def register_school_permissions() -> None:
    from kernel.rbac.registry import register_permissions

    register_permissions(
        "school.academics.manage",
        "school.students.manage",
        "school.admissions.manage",
        default_roles=("owner", "admin"),
    )
    register_permissions(
        "school.students.read", default_roles=("owner", "admin", "teacher", "parent", "student")
    )

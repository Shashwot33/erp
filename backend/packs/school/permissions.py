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
    register_permissions(
        "school.attendance.manage", "school.fees.manage", default_roles=("owner", "admin")
    )
    register_permissions("school.attendance.mark", default_roles=("owner", "admin", "teacher"))
    register_permissions(
        "school.fees.pay",
        "school.fees.read",
        default_roles=("owner", "admin", "parent", "student", "accountant"),
    )
    register_permissions("school.fees.collect", default_roles=("owner", "admin", "accountant"))
    register_permissions("school.exams.manage", default_roles=("owner", "admin"))
    register_permissions("school.exams.mark", default_roles=("owner", "admin", "teacher"))
    register_permissions("school.portal.read", default_roles=("parent", "student"))
    register_permissions("school.portal.messages", default_roles=("parent", "teacher"))
    register_permissions("school.teacher.tools", default_roles=("owner", "admin", "teacher"))
    register_permissions(
        "school.students.read",
        "school.students.manage",
        "school.academics.manage",
        "school.admissions.manage",
        "school.attendance.manage",
        "school.attendance.mark",
        "school.exams.manage",
        "school.exams.mark",
        "school.teacher.tools",
        default_roles=("principal", "coordinator"),
    )
    register_permissions("school.fees.read", default_roles=("principal",))

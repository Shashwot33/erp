from django.db import migrations

from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0002_initial"),
        ("audit", "0001_initial"),
        ("rbac", "0001_initial"),
        ("tenancy", "0001_initial"),
    ]

    operations = [
        enable("tenancy_branch"),
        enable("tenancy_tenantsetting"),
        enable("tenancy_featureflag"),
        enable("accounts_membership"),
        enable("accounts_devicesession"),
        enable("accounts_challenge"),
        enable("accounts_ratelimit"),
        enable("rbac_role"),
        enable("rbac_userrole"),
        enable("audit_auditevent", append_only=True),
    ]

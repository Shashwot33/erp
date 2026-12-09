import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0002_initial"),
        ("hr", "0007_staff_qualification_rls"),
    ]

    operations = [
        migrations.AddField(
            model_name="employee",
            name="membership",
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                to="accounts.membership",
            ),
        ),
    ]

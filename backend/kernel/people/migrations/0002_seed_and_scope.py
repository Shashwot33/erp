from django.db import migrations
from django.db.backends.base.schema import BaseDatabaseSchemaEditor
from django.db.migrations.state import StateApps

from kernel.people.geography import DISTRICTS
from kernel.tenancy.rls import enable


def seed(apps: StateApps, editor: BaseDatabaseSchemaEditor) -> None:
    province = apps.get_model("people", "Province")
    district = apps.get_model("people", "District")
    for code, (name, districts) in enumerate(DISTRICTS, start=1):
        province.objects.create(code=code, name=name)
        district.objects.bulk_create([district(name=item, province_id=code) for item in districts])


def unseed(apps: StateApps, editor: BaseDatabaseSchemaEditor) -> None:
    apps.get_model("people", "District").objects.filter(
        name__in=[name for _, districts in DISTRICTS for name in districts]
    ).delete()
    apps.get_model("people", "Province").objects.filter(
        name__in=[province for province, _ in DISTRICTS]
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("people", "0001_initial"),
        ("files", "0001_initial"),
        ("tenancy", "0002_row_security"),
    ]
    operations = [
        migrations.RunPython(seed, unseed),
        enable("files_fileasset"),
        enable("people_person"),
        enable("people_personcontact"),
        enable("people_personaddress"),
        enable("people_persondocument"),
        enable("people_personrelation"),
        enable("people_personrole"),
        enable("people_idcounter"),
    ]

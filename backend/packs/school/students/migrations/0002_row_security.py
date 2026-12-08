from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [
        ("school_students", "0001_initial"),
    ]
    operations = [
        enable("school_students_studentprofile"),
        enable("school_students_enrollment"),
        enable("school_students_guardianlink"),
        enable("school_students_studentdocument"),
        enable("school_students_promotionbatch"),
        enable("school_students_promotionentry"),
        enable("school_students_transfercertificate"),
    ]

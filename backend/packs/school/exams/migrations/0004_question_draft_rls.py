from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_exams", "0003_question_draft")]
    operations = [enable("school_exams_questiondraft")]

from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [
        ("school_exams", "0001_initial"),
    ]
    operations = [
        enable("school_exams_assessmenttype"),
        enable("school_exams_exam"),
        enable("school_exams_examsubject"),
        enable("school_exams_examcomponent"),
        enable("school_exams_examterm"),
        enable("school_exams_gradescheme"),
        enable("school_exams_gradeband"),
        enable("school_exams_markentry"),
        enable("school_exams_marksheettemplate"),
        enable("school_exams_result"),
        enable("school_exams_rank"),
        enable("school_exams_resultpolicy"),
    ]

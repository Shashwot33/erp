from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [
        ("school_academics", "0001_initial"),
    ]
    operations = [
        enable("school_academics_academicyear"),
        enable("school_academics_program"),
        enable("school_academics_class"),
        enable("school_academics_section"),
        enable("school_academics_subject"),
        enable("school_academics_classsubject"),
        enable("school_academics_house"),
        enable("school_academics_teacherassignment"),
    ]

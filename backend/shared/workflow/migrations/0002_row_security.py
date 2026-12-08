from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("workflow", "0001_initial")]
    operations = [
        enable("workflow_workflowdefinition"),
        enable("workflow_workflowinstance"),
        enable("workflow_approvalstep"),
        enable("workflow_taskinbox"),
    ]

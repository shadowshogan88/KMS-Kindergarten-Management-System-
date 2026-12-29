from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("myApp", "0002_remove_subject_uniq_subject_name_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="syllabus",
            name="subject",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="syllabi",
                to="myApp.subject",
            ),
        ),
    ]

from django.conf import settings
import django.core.validators
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("MissingChildApp", "0001_initial"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="missing",
            options={"ordering": ["-id"]},
        ),
        migrations.AddField(
            model_name="missing",
            name="match_score",
            field=models.FloatField(
                blank=True,
                null=True,
                validators=[
                    django.core.validators.MinValueValidator(-1),
                    django.core.validators.MaxValueValidator(1),
                ],
            ),
        ),
        migrations.AddField(
            model_name="missing",
            name="match_result",
            field=models.CharField(
                choices=[
                    ("possible_match", "Possible match found"),
                    ("no_reliable_match", "No reliable match found"),
                    ("no_face", "No face detected"),
                    ("unavailable", "Matching unavailable"),
                ],
                default="unavailable",
                max_length=24,
            ),
        ),
        migrations.CreateModel(
            name="MissingChild",
            fields=[
                ("id", models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("child_name", models.CharField(max_length=100)),
                ("age", models.PositiveSmallIntegerField(validators=[django.core.validators.MinValueValidator(0), django.core.validators.MaxValueValidator(17)])),
                ("gender", models.CharField(choices=[("female", "Female"), ("male", "Male"), ("other", "Another identity"), ("unspecified", "Not specified")], default="unspecified", max_length=12)),
                ("last_seen_location", models.CharField(max_length=240)),
                ("missing_since", models.DateField()),
                ("guardian_name", models.CharField(max_length=100)),
                ("guardian_contact", models.CharField(max_length=30)),
                ("photo", models.ImageField(upload_to="missing_children/%Y/%m/")),
                ("identifying_details", models.TextField(blank=True)),
                ("status", models.CharField(choices=[("missing", "Missing"), ("found", "Found"), ("closed", "Closed")], default="missing", max_length=12)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("registered_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="registered_missing_children", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddField(
            model_name="missing",
            name="possible_match",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="public_reports", to="MissingChildApp.missingchild"),
        ),
    ]
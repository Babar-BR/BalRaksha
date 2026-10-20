from django.db import migrations


def repair_match_score_column(apps, schema_editor):
    Missing = apps.get_model("MissingChildApp", "Missing")
    table_name = schema_editor.quote_name(Missing._meta.db_table)
    with schema_editor.connection.cursor() as cursor:
        columns = {
            column.name
            for column in schema_editor.connection.introspection.get_table_description(
                cursor, Missing._meta.db_table
            )
        }

    has_score = "match_score" in columns
    has_distance = "match_distance" in columns
    if has_score and not has_distance:
        return
    if has_score and has_distance:
        raise RuntimeError(
            "Both match_score and match_distance exist; refusing an ambiguous migration."
        )
    if not has_distance:
        raise RuntimeError(
            "Neither match_score nor match_distance exists; refusing to alter the reports table."
        )

    quote_name = schema_editor.quote_name
    schema_editor.execute(
        "ALTER TABLE {table} RENAME COLUMN {old} TO {new}".format(
            table=table_name,
            old=quote_name("match_distance"),
            new=quote_name("match_score"),
        )
    )


class Migration(migrations.Migration):

    dependencies = [
        ("MissingChildApp", "0002_missingchild_registration_and_matching"),
    ]

    operations = [
        migrations.RunPython(repair_match_score_column, migrations.RunPython.noop),
    ]
from django.db import migrations


def umbenennen(apps, schema_editor):
    Reiter = apps.get_model("konfiguration", "Reiter")
    Reiter.objects.filter(name="Kontakthistorie").update(name="Aktivitäten")


class Migration(migrations.Migration):
    dependencies = [("konfiguration", "0002_rolle_darf_serienmails_versenden_alter_reiter_typ")]
    operations = [migrations.RunPython(umbenennen, migrations.RunPython.noop)]

"""Entfernt die festen Merkmale aus der Unternehmenserfassung (Wunsch Version 2.6).

Ausbildungsbetrieb, exportorientiert, Flächenbedarf, Interesse an Förderthemen und
interne Einschätzung sollen später flexibler zurückkommen. Tags bleiben.
"""

from django.db import migrations

MERKMALE = ["ausbildungsbetrieb", "exportorientiert", "flaechenbedarf_m2", "foerderthemen", "interne_einschaetzung"]


def entfernen(apps, schema_editor):
    FeldDefinition = apps.get_model("konfiguration", "FeldDefinition")
    Unternehmen = apps.get_model("adressen", "Unternehmen")
    FeldDefinition.objects.filter(objekt="unternehmen", schluessel__in=MERKMALE).delete()
    for u in Unternehmen.objects.exclude(zusatzfelder={}):
        werte = {k: v for k, v in (u.zusatzfelder or {}).items() if k not in MERKMALE}
        if werte != u.zusatzfelder:
            u.zusatzfelder = werte
            u.save(update_fields=["zusatzfelder"])


class Migration(migrations.Migration):
    dependencies = [
        ("adressen", "0002_listen_ansicht"),
        ("konfiguration", "0003_reiter_aktivitaeten"),
    ]

    operations = [migrations.RunPython(entfernen, migrations.RunPython.noop)]

"""Lädt den Branchenkatalog (WZ 2025) aus einer Tab-getrennten Datei.

Format pro Zeile: Code <TAB> Bezeichnung <TAB> Ebene <TAB> übergeordneter Code
Ebenen: abschnitt, abteilung, gruppe, klasse, unterklasse.

Mitgeliefert wird ein Auszug für die Demo (adressen/daten/wz2025_auszug.tsv).
Für den Echtbetrieb die vollständige Gliederung des Statistischen Bundesamts
in dieses Format bringen und mit --datei laden.
"""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from adressen.models import WZKlasse

STANDARD = Path(__file__).resolve().parents[2] / "daten" / "wz2025_auszug.tsv"


class Command(BaseCommand):
    help = "Lädt den WZ-2025-Katalog (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument("--datei", default=str(STANDARD))
        parser.add_argument("--fassung", default="WZ 2025")

    @transaction.atomic
    def handle(self, *args, datei, fassung, **options):
        version = fassung
        pfad = Path(datei)
        if not pfad.exists():
            raise CommandError(f"Datei nicht gefunden: {pfad}")
        angelegt = 0
        for nr, zeile in enumerate(pfad.read_text(encoding="utf-8").splitlines(), start=1):
            if not zeile.strip() or zeile.startswith("code\t"):
                continue
            teile = zeile.split("\t")
            if len(teile) < 3:
                raise CommandError(f"Zeile {nr}: erwartet mindestens 3 Spalten")
            code, bezeichnung, ebene = (t.strip() for t in teile[:3])
            eltern_code = teile[3].strip() if len(teile) > 3 else ""
            eltern = WZKlasse.objects.filter(version=version, code=eltern_code).first() if eltern_code else None
            if eltern_code and not eltern:
                raise CommandError(f"Zeile {nr}: übergeordneter Code {eltern_code} fehlt (Reihenfolge prüfen)")
            pfad_wert = f"{eltern.pfad}/{code}" if eltern else code
            _, neu = WZKlasse.objects.update_or_create(
                version=version,
                code=code,
                defaults={"bezeichnung": bezeichnung, "ebene": ebene, "uebergeordnet": eltern, "pfad": pfad_wert},
            )
            angelegt += neu
        gesamt = WZKlasse.objects.filter(version=version).count()
        self.stdout.write(self.style.SUCCESS(f"{version}: {gesamt} Einträge ({angelegt} neu)."))

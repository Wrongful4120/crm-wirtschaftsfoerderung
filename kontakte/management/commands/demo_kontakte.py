"""Erzeugt fiktive Kontakte (Telefonate, Besuche, Mails) und Serienmail-Entwürfe.

Läuft nur, wenn es noch keine Kontakte gibt. So bekommen auch Datenbanken aus
Stufe 1 beim ersten Start von Stufe 2 Beispielkontakte.
"""

import random
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from adressen.models import Unternehmen, Verteiler
from kontakte.models import Kontakt, Thema
from serienmails.models import Serienmail

THEMEN = [
    "Fördermittel",
    "Fachkräfte",
    "Flächensuche / Erweiterung",
    "Ansiedlung",
    "Unternehmensnachfolge",
    "Digitalisierung",
    "Energie und Klima",
    "Genehmigungen / Verwaltung",
    "Netzwerk / Veranstaltungen",
    "Sonstiges",
]

TEXTE = {
    "Fördermittel": [
        ("Rückfrage Investitionsförderung", "Unternehmen plant Investition in neue Fertigungslinie. Fragen zu Förderquote und Antragsweg.", "Infoblatt Förderprogramme zusenden, Kontakt zur Förderbank herstellen."),
        ("Beratung Innovationsförderung", "Entwicklung eines neuen Produkts geplant, Interesse an Zuschüssen für F&E.", "Termin mit Innovationsberatung vereinbaren."),
    ],
    "Fachkräfte": [
        ("Fachkräftebedarf Produktion", "Mehrere offene Stellen seit Monaten unbesetzt, vor allem Elektroniker und Zerspanungsmechaniker.", "Hinweis auf Ausbildungsmesse und regionale Jobbörse geben."),
        ("Ausbildungsplätze 2027", "Betrieb möchte erstmals ausbilden, Fragen zu Voraussetzungen.", "Kontakt zur Kammer vermitteln."),
    ],
    "Flächensuche / Erweiterung": [
        ("Erweiterungsfläche gesucht", "Bedarf an zusätzlicher Halle mit ca. 2.000 m², Nähe Autobahn bevorzugt.", "Passende Flächen im Gewerbegebiet Nord prüfen und Exposés schicken."),
        ("Anfrage Büroflächen", "Wachsendes Team, sucht 300 bis 400 m² Bürofläche in der Innenstadt.", "Leerstandsliste abgleichen."),
    ],
    "Ansiedlung": [
        ("Erstgespräch Ansiedlung", "Unternehmen prüft neuen Standort in der Region, Entscheidung bis Quartalsende.", "Standortpräsentation vorbereiten, Besichtigung anbieten."),
    ],
    "Unternehmensnachfolge": [
        ("Nachfolge ungeklärt", "Inhaber geht in drei Jahren in Ruhestand, bisher keine Nachfolge in Sicht.", "Auf Nachfolgebörse und Beratungsangebote hinweisen."),
    ],
    "Digitalisierung": [
        ("Digitalisierung Auftragsabwicklung", "Interesse an Beratung zur Einführung eines ERP-Systems.", "Infos zum Förderprogramm Digitalisierung schicken."),
    ],
    "Energie und Klima": [
        ("Energiekosten und PV-Anlage", "Hohe Energiekosten, PV-Anlage auf dem Hallendach geplant.", "Kontakt zur Energieagentur herstellen."),
    ],
    "Genehmigungen / Verwaltung": [
        ("Bauantrag Hallenerweiterung", "Bauantrag liegt seit acht Wochen beim Bauamt, Unternehmen bittet um Unterstützung.", "Beim Bauamt nach Stand fragen und zurückmelden."),
    ],
    "Netzwerk / Veranstaltungen": [
        ("Einladung Netzwerktreffen", "Interesse am nächsten Treffen des Industrienetzwerks.", "Auf Einladungsverteiler setzen."),
    ],
    "Sonstiges": [
        ("Allgemeiner Austausch", "Kurzes Gespräch zur aktuellen Lage, Auftragslage stabil.", ""),
    ],
}

ARTEN = [
    (Kontakt.TELEFONAT, 45),
    (Kontakt.BESUCH, 20),
    (Kontakt.TERMIN, 8),
    (Kontakt.MAIL_AUS, 12),
    (Kontakt.MAIL_EIN, 10),
    (Kontakt.NOTIZ, 5),
]


class Command(BaseCommand):
    help = "Erzeugt fiktive Kontakte und Serienmail-Entwürfe (nur wenn noch keine Kontakte existieren)."

    def add_arguments(self, parser):
        parser.add_argument("--anzahl", type=int, default=700)
        parser.add_argument("--seed", type=int, default=2027)

    @transaction.atomic
    def handle(self, *args, anzahl, seed, **options):
        for i, name in enumerate(THEMEN):
            Thema.objects.get_or_create(name=name, defaults={"reihenfolge": i * 10})
        if Kontakt.objects.exists():
            self.stdout.write("Es gibt schon Kontakte; nichts erzeugt.")
            return
        unternehmen = list(Unternehmen.objects.prefetch_related("personen"))
        if not unternehmen:
            self.stdout.write("Keine Unternehmen vorhanden; erst demo_daten ausführen.")
            return

        rng = random.Random(seed)
        User = get_user_model()
        mitarbeitende = list(User.objects.filter(username__in=["admin", "bestandspflege", "assistenz"]))
        gewichte = [3, 5, 1][: len(mitarbeitende)]
        themen = {t.name: t for t in Thema.objects.all()}
        jetzt = timezone.now()
        heute = timezone.localdate()
        # Ein Teil der Unternehmen wird nie kontaktiert, damit der Filter "ohne Kontakt" etwas zeigt.
        betreut = rng.sample(unternehmen, k=int(len(unternehmen) * 0.7))

        for _ in range(anzahl):
            u = rng.choice(betreut)
            art = rng.choices([a for a, _ in ARTEN], weights=[g for _, g in ARTEN])[0]
            thema_name = rng.choice(THEMEN)
            betreff, notiz, ergebnis = rng.choice(TEXTE[thema_name])
            zeitpunkt = (jetzt - timedelta(days=rng.randint(0, 540))).replace(
                hour=rng.randint(8, 17), minute=rng.choice([0, 15, 30, 45]), second=0, microsecond=0
            )
            wer = rng.choices(mitarbeitende, weights=gewichte)[0]
            k = Kontakt.objects.create(
                art=art,
                zeitpunkt=zeitpunkt,
                dauer_minuten=rng.choice([10, 15, 20, 30, 45]) if art == Kontakt.TELEFONAT else rng.choice([60, 90, 120]) if art in (Kontakt.BESUCH, Kontakt.TERMIN) else None,
                unternehmen=u,
                betreff=betreff,
                notiz=notiz,
                ergebnis=ergebnis,
                ort=(u.hauptstandort.einzeilig if u.hauptstandort else "") if art == Kontakt.BESUCH else "",
                erfasst_von=wer,
            )
            k.themen.add(themen[thema_name])
            personen = list(u.personen.all())
            if personen and art != Kontakt.NOTIZ:
                k.personen.add(personen[0])
            if art in (Kontakt.BESUCH, Kontakt.TERMIN) and rng.random() < 0.2:
                # Termin mit mehreren Firmen, z. B. Nachbarn im Gewerbegebiet
                andere = rng.choice(betreut)
                if andere != u:
                    k.firmen.add(andere)
                    weitere = list(andere.personen.all()[:1])
                    if weitere:
                        k.personen.add(*weitere)
            if art == Kontakt.BESUCH and rng.random() < 0.4:
                k.beteiligte.add(rng.choice(mitarbeitende))

        # Offene Wiedervorlagen: einige überfällig, einige in den nächsten Tagen
        for k in Kontakt.objects.filter(zeitpunkt__gte=jetzt - timedelta(days=60)).exclude(ergebnis="").order_by("?")[:18]:
            k.wiedervorlage = heute + timedelta(days=rng.randint(-5, 14))
            k.save(update_fields=["wiedervorlage"])

        self._serienmails(mitarbeitende)
        self.stdout.write(self.style.SUCCESS(f"Demo-Kontakte: {Kontakt.objects.count()} Kontakte, {Thema.objects.count()} Themen."))

    def _serienmails(self, mitarbeitende):
        kmu = Verteiler.objects.filter(name__startswith="Newsletter Fördermittel").first()
        netzwerk = Verteiler.objects.filter(name__startswith="Netzwerk Industrie").first()
        autor = mitarbeitende[0] if mitarbeitende else None
        if kmu:
            Serienmail.objects.create(
                titel="Newsletter Fördermittel Januar 2027",
                zielgruppe={"bausteine": [{"modus": "plus", "typ": "verteiler", "wert": kmu.pk, "text": kmu.name}]},
                adressat="hauptkontakt_sonst_unternehmen",
                betreff="Neue Förderprogramme für {{unternehmen}}",
                text=(
                    "{{briefanrede}},\n\n"
                    "zum Jahresbeginn starten mehrere Förderprogramme für kleine und mittlere Unternehmen, "
                    "unter anderem für Investitionen, Digitalisierung und Energieeffizienz.\n\n"
                    "Gern beraten wir Sie persönlich, welche Programme für {{unternehmen}} in Frage kommen. "
                    "Rufen Sie uns einfach an oder antworten Sie auf diese Mail.\n\n"
                    "Mit freundlichen Grüßen\nIhre Wirtschaftsförderung"
                ),
                erstellt_von=autor,
            )
        if netzwerk:
            Serienmail.objects.create(
                titel="Einladung Netzwerktreffen Industrie 4.0",
                zielgruppe={"bausteine": [{"modus": "plus", "typ": "verteiler", "wert": netzwerk.pk, "text": netzwerk.name}]},
                adressat="alle",
                betreff="Einladung: Netzwerktreffen Industrie 4.0 am 18. Februar",
                text=(
                    "{{briefanrede}},\n\n"
                    "wir laden Sie herzlich zum nächsten Treffen des Netzwerks Industrie 4.0 ein. "
                    "Thema: KI in der Produktion, mit Praxisbeispielen aus der Region.\n\n"
                    "Bitte melden Sie sich bis 4. Februar per Antwort auf diese Mail an.\n\n"
                    "Mit freundlichen Grüßen\nIhre Wirtschaftsförderung"
                ),
                erstellt_von=autor,
            )

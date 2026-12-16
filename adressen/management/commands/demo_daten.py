"""Erzeugt fiktive Demo-Daten für den Prototyp.

Alle Namen, Orte und Adressen sind erfunden. Postleitzahlen beginnen mit "00"
(in Deutschland nicht vergeben) und alle Mailadressen enden auf ".example",
eine Domain, die nie zugestellt wird. So kann nichts an echte Menschen gehen.
"""

import random
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.http import QueryDict
from faker import Faker

from adressen.models import (
    GespeicherterFilter,
    Person,
    Standort,
    Tag,
    TagGruppe,
    Unternehmen,
    Verteiler,
    WZKlasse,
    Zuordnung,
)
from konfiguration.models import FeldDefinition, FeldRecht, Reiter, Rolle

# Demo-Zugänge. Nur für den lokalen Prototyp; vor echtem Einsatz ändern.
DEMO_BENUTZER = [
    ("admin", "Andrea", "Albers", "Administration", "demo-admin-2026"),
    ("bestandspflege", "Bernd", "Brückner", "Bestandspflege", "demo-bp-2026"),
    ("assistenz", "Clara", "Conradi", "Assistenz", "demo-assistenz-2026"),
]

ORTE = [
    ("Musterstadt", "00101", 50.012, 8.014, ["Innenstadt", "Gewerbegebiet Nord", "Technologiepark West"]),
    ("Beispielhausen", "00112", 50.061, 8.102, ["Ortskern", "Industriepark Am Kanal"]),
    ("Probstedt", "00125", 49.968, 7.941, ["Gewerbegebiet Probstedt-Süd"]),
    ("Erfundingen", "00137", 50.104, 7.988, ["Gewerbepark Erfundingen", "Ortskern"]),
    ("Testheim", "00149", 49.935, 8.071, ["Gewerbegebiet Testheim-Ost"]),
]

BRANCHEN = {
    "10.1": ["Fleischwaren", "Landmetzgerei"],
    "10.7": ["Backwaren", "Bäckerei"],
    "22.2": ["Kunststofftechnik", "Kunststoffverarbeitung"],
    "25.1": ["Stahlbau", "Metallbau"],
    "25.6": ["Präzisionsmechanik", "Oberflächentechnik"],
    "27": ["Elektrotechnik", "Schaltanlagenbau"],
    "28": ["Maschinenbau", "Anlagenbau", "Sondermaschinen"],
    "29": ["Fahrzeugteile", "Automotive Komponenten"],
    "31": ["Möbelwerkstätten", "Objekteinrichtung"],
    "41": ["Bauunternehmung", "Hochbau"],
    "43.2": ["Elektroinstallation", "Haustechnik"],
    "46": ["Großhandel", "Handelshaus"],
    "47": ["Fachhandel", "Einzelhandel"],
    "49": ["Spedition", "Transporte"],
    "52": ["Logistik", "Lagerlogistik"],
    "55": ["Hotel", "Landgasthof"],
    "56": ["Gastronomie", "Catering"],
    "62.1": ["Software", "Digitalagentur"],
    "62.2": ["IT-Beratung", "IT-Systemhaus"],
    "63": ["Rechenzentrum", "Datenservice"],
    "69": ["Steuerberatung", "Kanzlei"],
    "70": ["Unternehmensberatung", "Consulting"],
    "71": ["Ingenieurbüro", "Planungsbüro"],
    "72": ["Forschungslabor", "Entwicklungszentrum"],
    "73": ["Werbeagentur", "Kommunikationsagentur"],
    "86": ["Praxisverbund", "Gesundheitszentrum"],
}
RECHTSFORM_ENDUNG = {
    "gmbh": "GmbH",
    "gmbh_co_kg": "GmbH & Co. KG",
    "ag": "AG",
    "kg": "KG",
    "ug": "UG (haftungsbeschränkt)",
    "einzelunternehmen": "e.K.",
}

TAGS = {
    "Netzwerke": [("Netzwerk Industrie 4.0", "primary"), ("Logistiknetzwerk", "info"), ("Gründungsnetzwerk", "success")],
    "Themen": [
        ("Fachkräftesicherung", "warning"),
        ("Fördermittel", "success"),
        ("Digitalisierung", "primary"),
        ("Nachfolge", "danger"),
        ("Erweiterung geplant", "dark"),
    ],
    "Status Wirtschaftsförderung": [("Neuansiedlung 2026", "info"), ("Bestandspflege-Besuch fällig", "secondary")],
}

ZUSATZFELDER = [
    ("ausbildungsbetrieb", "Ausbildungsbetrieb", FeldDefinition.JANEIN, "", "kennzahlen"),
    ("umsatzklasse", "Umsatzklasse", FeldDefinition.AUSWAHL, "unter 2 Mio. €\n2 bis 10 Mio. €\n10 bis 50 Mio. €\nüber 50 Mio. €", "kennzahlen"),
    ("exportorientiert", "Exportorientiert", FeldDefinition.JANEIN, "", "weitere"),
    ("flaechenbedarf_m2", "Flächenbedarf (m²)", FeldDefinition.ZAHL, "", "weitere"),
    ("foerderthemen", "Interesse an Förderthemen", FeldDefinition.MEHRFACH, "Innovation\nDigitalisierung\nEnergie und Klima\nFachkräfte\nInvestition", "weitere"),
    ("interne_einschaetzung", "Interne Einschätzung", FeldDefinition.LANGTEXT, "", "weitere"),
]

FUNKTIONEN = ["Geschäftsführung", "Geschäftsführung", "Inhaber/in", "Personalleitung", "Vertriebsleitung", "Assistenz der Geschäftsführung", "Technische Leitung", "Kaufmännische Leitung"]


def _slug(text):
    ersatz = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", " ": "-", "&": "und", ".": "", "(": "", ")": ""}
    text = text.lower()
    for a, b in ersatz.items():
        text = text.replace(a, b)
    return "".join(c for c in text if c.isalnum() or c == "-").strip("-")[:40]


def _beschaeftigte(rng):
    stufe = rng.random()
    if stufe < 0.45:
        return rng.randint(1, 9)
    if stufe < 0.80:
        return rng.randint(10, 49)
    if stufe < 0.95:
        return rng.randint(50, 249)
    return rng.randint(250, 1800)


class Command(BaseCommand):
    help = "Erzeugt fiktive Demo-Daten (Benutzer, Tags, Zusatzfelder, Unternehmen, Personen, Verteiler)."

    def add_arguments(self, parser):
        parser.add_argument("--anzahl", type=int, default=300)
        parser.add_argument("--neu", action="store_true", help="Vorhandene Unternehmen und Personen vorher löschen")
        parser.add_argument("--seed", type=int, default=2026)

    @transaction.atomic
    def handle(self, *args, anzahl, neu, seed, **options):
        call_command("init_konfiguration", stdout=self.stdout)
        call_command("lade_wz", stdout=self.stdout)

        if Unternehmen.objects.exists() and not neu:
            self.stdout.write("Es gibt schon Unternehmen; nichts erzeugt. Mit --neu neu aufsetzen.")
            return
        if neu:
            Verteiler.objects.all().delete()
            GespeicherterFilter.objects.all().delete()
            Person.objects.all().delete()
            Unternehmen.objects.all().delete()

        rng = random.Random(seed)
        fake = Faker("de_DE")
        Faker.seed(seed)

        benutzer = self._benutzer()
        self._rechte_beispiel()
        tags = self._tags()
        self._zusatzfelder()

        wz = {w.code: w for w in WZKlasse.objects.all()}
        codes = [c for c in BRANCHEN if c in wz]
        bearbeiter = [benutzer["admin"], benutzer["bestandspflege"]]

        unternehmen_liste = []
        for _ in range(anzahl):
            code = rng.choice(codes)
            rechtsform = rng.choices(list(RECHTSFORM_ENDUNG), weights=[50, 15, 3, 8, 6, 18])[0]
            kern = f"{fake.last_name()} {rng.choice(BRANCHEN[code])}"
            name = f"{kern} {RECHTSFORM_ENDUNG[rechtsform]}"
            domain = f"{_slug(kern)}.example"
            ma = _beschaeftigte(rng)
            ort, plz, lat, lon, ortsteile = rng.choice(ORTE)
            u = Unternehmen.objects.create(
                name=name,
                rechtsform=rechtsform,
                handelsregister_nr=f"HRB {rng.randint(1000, 99999)}" if rechtsform in ("gmbh", "gmbh_co_kg", "ag", "ug") else "",
                website=f"https://www.{domain}",
                email=f"info@{domain}",
                telefon=fake.phone_number(),
                gruendungsjahr=rng.randint(1890, 2024),
                beschaeftigte=ma,
                beschaeftigte_stand=date(2025, 12, 31) - timedelta(days=rng.randint(0, 700)),
                status=rng.choices(["aktiv", "inaktiv", "aufgeloest"], weights=[92, 6, 2])[0],
                betreuer=rng.choice(bearbeiter) if rng.random() < 0.7 else None,
                beschreibung=fake.catch_phrase() if rng.random() < 0.6 else "",
                datenquelle="Demo-Daten",
                wz_haupt=wz[code],
                oeffentlich_sichtbar=rng.random() < 0.3,
                zusatzfelder=self._zusatzwerte(rng, ma),
            )
            if rng.random() < 0.15:
                u.wz_neben.add(wz[rng.choice(codes)])
            u.tags.add(*rng.sample(tags, k=rng.choices([0, 1, 2, 3], weights=[35, 35, 20, 10])[0]))
            Standort.objects.create(
                unternehmen=u,
                art="hauptsitz",
                strasse=fake.street_name(),
                hausnummer=str(rng.randint(1, 180)),
                plz=plz,
                ort=ort,
                ortsteil=rng.choice(ortsteile),
                breitengrad=round(lat + rng.uniform(-0.03, 0.03), 6),
                laengengrad=round(lon + rng.uniform(-0.04, 0.04), 6),
            )
            if ma > 100 and rng.random() < 0.4:
                ort2, plz2, lat2, lon2, ortsteile2 = rng.choice(ORTE)
                Standort.objects.create(
                    unternehmen=u,
                    art=rng.choice(["niederlassung", "werk", "lager"]),
                    strasse=fake.street_name(),
                    hausnummer=str(rng.randint(1, 180)),
                    plz=plz2,
                    ort=ort2,
                    ortsteil=rng.choice(ortsteile2),
                    breitengrad=round(lat2 + rng.uniform(-0.03, 0.03), 6),
                    laengengrad=round(lon2 + rng.uniform(-0.04, 0.04), 6),
                )
            self._personen(u, domain, ma, rng, fake)
            unternehmen_liste.append(u)

        # Einige Personen, die für mehrere Unternehmen tätig sind (z. B. Beraterinnen)
        for person in Person.objects.order_by("?")[:8]:
            anderes = rng.choice(unternehmen_liste)
            Zuordnung.objects.get_or_create(person=person, unternehmen=anderes, defaults={"funktion": "Beirat"})

        self._verteiler(benutzer, tags)
        self.stdout.write(
            self.style.SUCCESS(
                f"Demo-Daten: {Unternehmen.objects.count()} Unternehmen, {Person.objects.count()} Personen, "
                f"{Verteiler.objects.count()} Verteiler."
            )
        )

    # ------------------------------------------------------------------ Teile

    def _benutzer(self):
        User = get_user_model()
        ergebnis = {}
        for username, vorname, nachname, rolle_name, passwort in DEMO_BENUTZER:
            user, angelegt = User.objects.get_or_create(
                username=username,
                defaults={"first_name": vorname, "last_name": nachname, "email": f"{username}@wirtschaftsfoerderung.example"},
            )
            if angelegt:
                user.set_password(passwort)
                user.save()
            Rolle.objects.get(name=rolle_name).benutzer.add(user)
            ergebnis[username] = user
        return ergebnis

    def _rechte_beispiel(self):
        """Beispiel: Die Assistenz sieht weniger als die Bestandspflege."""
        assistenz = Rolle.objects.get(name="Assistenz")
        weitere = Reiter.objects.get(objekt="unternehmen", schluessel="weitere")
        verlauf = Reiter.objects.get(objekt="unternehmen", schluessel="verlauf")
        bestandspflege = Rolle.objects.get(name="Bestandspflege")
        administration = Rolle.objects.get(name="Administration")
        # "Weitere Angaben" und den Verlauf sehen nur Bestandspflege und Administration
        weitere.sichtbar_fuer.set([bestandspflege, administration])
        verlauf.sichtbar_fuer.set([bestandspflege, administration])
        for schluessel, zugriff in [
            ("beschaeftigte", FeldRecht.LESEN),
            ("beschaeftigte_stand", FeldRecht.LESEN),
            ("betreuer", FeldRecht.LESEN),
            ("beschreibung", FeldRecht.AUS),
            ("handelsregister_nr", FeldRecht.LESEN),
        ]:
            feld = FeldDefinition.objects.get(objekt="unternehmen", schluessel=schluessel)
            FeldRecht.objects.update_or_create(feld=feld, rolle=assistenz, defaults={"zugriff": zugriff})

    def _tags(self):
        alle = []
        for i, (gruppe_name, eintraege) in enumerate(TAGS.items()):
            gruppe, _ = TagGruppe.objects.get_or_create(name=gruppe_name, defaults={"reihenfolge": i * 10})
            for name, farbe in eintraege:
                tag, _ = Tag.objects.get_or_create(name=name, gruppe=gruppe, defaults={"farbe": farbe})
                alle.append(tag)
        return alle

    def _zusatzfelder(self):
        for i, (schluessel, bezeichnung, typ, werte, reiter_key) in enumerate(ZUSATZFELDER):
            reiter = Reiter.objects.get(objekt="unternehmen", schluessel=reiter_key)
            feld, _ = FeldDefinition.objects.get_or_create(
                objekt="unternehmen",
                schluessel=schluessel,
                defaults={
                    "bezeichnung": bezeichnung,
                    "art": FeldDefinition.ART_ZUSATZ,
                    "feldtyp": typ,
                    "auswahlwerte": werte,
                    "reiter": reiter,
                    "reihenfolge": 500 + i * 10,
                    "filterbar": typ != FeldDefinition.LANGTEXT,
                },
            )

    def _zusatzwerte(self, rng, ma):
        werte = {}
        if rng.random() < 0.8:
            werte["ausbildungsbetrieb"] = ma >= 10 and rng.random() < 0.6
        if rng.random() < 0.7:
            stufe = 0 if ma < 20 else 1 if ma < 100 else 2 if ma < 400 else 3
            werte["umsatzklasse"] = ["unter 2 Mio. €", "2 bis 10 Mio. €", "10 bis 50 Mio. €", "über 50 Mio. €"][stufe]
        if rng.random() < 0.6:
            werte["exportorientiert"] = rng.random() < 0.35
        if rng.random() < 0.12:
            werte["flaechenbedarf_m2"] = rng.choice([500, 1000, 1500, 2500, 5000, 10000])
        if rng.random() < 0.4:
            werte["foerderthemen"] = rng.sample(["Innovation", "Digitalisierung", "Energie und Klima", "Fachkräfte", "Investition"], k=rng.randint(1, 3))
        if rng.random() < 0.15:
            werte["interne_einschaetzung"] = rng.choice(
                ["Expansionspläne am Standort, Flächensuche läuft.", "Nachfolge ungeklärt, Gespräch anbieten.", "Fachkräftemangel in der Produktion."]
            )
        return werte

    def _personen(self, u, domain, ma, rng, fake):
        anzahl = 1 if ma < 10 else rng.choice([1, 2, 2, 3]) if ma < 250 else rng.choice([2, 3, 4])
        if rng.random() < 0.05:
            anzahl = 0
        for i in range(anzahl):
            frau = rng.random() < 0.45
            vorname = fake.first_name_female() if frau else fake.first_name_male()
            nachname = fake.last_name()
            person = Person.objects.create(
                anrede="frau" if frau else "herr",
                titel="Dr." if rng.random() < 0.08 else "",
                vorname=vorname,
                nachname=nachname,
                email=f"{_slug(vorname)}.{_slug(nachname)}@{domain}" if rng.random() < 0.92 else "",
                telefon=fake.phone_number(),
                mobil=fake.phone_number() if rng.random() < 0.3 else "",
                serienmail_abgemeldet=rng.random() < 0.04,
            )
            Zuordnung.objects.create(
                person=person,
                unternehmen=u,
                funktion=FUNKTIONEN[0] if i == 0 else rng.choice(FUNKTIONEN[2:]),
                hauptkontakt=i == 0,
            )

    def _verteiler(self, benutzer, tags):
        admin = benutzer["admin"]
        kmu = GespeicherterFilter.objects.create(
            name="Alle aktiven KMU",
            besitzer=admin,
            fuer_alle=True,
            parameter="status=aktiv&groesse=kleinst&groesse=klein&groesse=mittel",
        )
        industrie_tag = next(t for t in tags if t.name == "Netzwerk Industrie 4.0")
        netzwerk = GespeicherterFilter.objects.create(
            name="Netzwerk Industrie 4.0", besitzer=admin, fuer_alle=True, parameter=f"tag={industrie_tag.pk}"
        )
        produktion = QueryDict(mutable=True)
        produktion.update({"wz": "C", "ma_min": "20", "status": "aktiv"})
        GespeicherterFilter.objects.create(
            name="Produzierendes Gewerbe ab 20 Beschäftigte", besitzer=admin, fuer_alle=True, parameter=produktion.urlencode()
        )
        Verteiler.objects.create(
            name="Newsletter Fördermittel KMU",
            zweck="Monatliche Informationen zu Förderprogrammen für kleine und mittlere Unternehmen.",
            art=Verteiler.ART_DYNAMISCH,
            verantwortlich=benutzer["bestandspflege"],
            filter=kmu,
            empfaenger="hauptkontakte",
        )
        Verteiler.objects.create(
            name="Netzwerk Industrie 4.0: Geschäftsführungen",
            zweck="Einladungen zu den Netzwerktreffen.",
            art=Verteiler.ART_DYNAMISCH,
            verantwortlich=admin,
            filter=netzwerk,
            empfaenger="alle",
            funktion_enthaelt="Geschäftsführung",
        )
        gaeste = Verteiler.objects.create(
            name="Neujahrsempfang 2027: Gästeliste",
            zweck="Handverlesene Gäste für den Neujahrsempfang.",
            art=Verteiler.ART_FEST,
            verantwortlich=benutzer["assistenz"],
        )
        gaeste.personen.add(*Person.objects.filter(zuordnungen__hauptkontakt=True).order_by("?")[:25])

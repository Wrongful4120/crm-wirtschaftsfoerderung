"""Version 2.6: Serienmail-Assistent mit Zielgruppe aus Bausteinen."""

from django.core import mail as postfach
from django.test import override_settings

from adressen.models import Person, Tag, Unternehmen, Zuordnung
from kontakte.models import Kontakt
from serienmails import zielgruppe
from serienmails.models import Empfang, Serienmail

from .test_crm import Basis


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AssistentTests(Basis):
    def setUp(self):
        self.tag = Tag.objects.create(name="Testtag 26")
        self.a = Unternehmen.objects.create(name="Alpha Test GmbH", email="info@alpha.example")
        self.b = Unternehmen.objects.create(name="Beta Test GmbH", email="info@beta.example")
        self.c = Unternehmen.objects.create(name="Gamma Test GmbH")  # ohne allgemeine Adresse
        for u in (self.a, self.b, self.c):
            u.tags.add(self.tag)
        self.anna = Person.objects.create(vorname="Anna", nachname="Alpha", anrede="frau", email="anna@alpha.example")
        self.axel = Person.objects.create(vorname="Axel", nachname="Alpha", anrede="herr", email="axel@alpha.example")
        Zuordnung.objects.create(person=self.anna, unternehmen=self.a, hauptkontakt=True, funktion="Geschäftsführung")
        Zuordnung.objects.create(person=self.axel, unternehmen=self.a, funktion="Vertrieb")
        self.mail = Serienmail.objects.create(titel="T", betreff="Hallo {{unternehmen}}", text="{{briefanrede}}", erstellt_von=self.admin)
        self.client_admin = self.client_fuer(self.admin)

    def baustein(self, typ, wert, modus="plus"):
        return self.client_admin.post(f"/serienmails/{self.mail.pk}/zielgruppe/", {"typ": typ, f"wert_{typ}": wert, "modus": modus})

    def adressen(self):
        self.mail.refresh_from_db()
        aktiv, _, _ = zielgruppe.berechnen(self.mail, self.admin)
        return sorted(e.email for e in aktiv)

    def test_baustein_tag_und_adressaten(self):
        self.baustein("tag", self.tag.pk)
        # Standard: Hauptkontakt, sonst allgemeine Adresse; Gamma hat beides nicht
        self.assertEqual(self.adressen(), ["anna@alpha.example", "info@beta.example"])
        for adressat, erwartet in [
            ("unternehmen", ["info@alpha.example", "info@beta.example"]),
            ("alle", ["anna@alpha.example", "axel@alpha.example"]),
            ("hauptkontakt", ["anna@alpha.example"]),
        ]:
            self.client_admin.post(f"/serienmails/{self.mail.pk}/empfaenger/", {"adressat": adressat})
            self.assertEqual(self.adressen(), erwartet, adressat)

    def test_ausschliessen_und_einzelne_person(self):
        self.baustein("tag", self.tag.pk)
        self.baustein("unternehmen", f"Beta Test GmbH #{self.b.pk}", modus="minus")
        self.assertEqual(self.adressen(), ["anna@alpha.example"])
        extra = Person.objects.create(nachname="Extra", email="extra@solo.example")
        self.baustein("person", f"Extra #{extra.pk}")
        self.assertEqual(self.adressen(), ["anna@alpha.example", "extra@solo.example"])
        # Ausschluss wieder entfernen: Beta ist wieder dabei
        self.client_admin.post(f"/serienmails/{self.mail.pk}/zielgruppe/", {"entfernen": "1"})
        self.assertEqual(self.adressen(), ["anna@alpha.example", "extra@solo.example", "info@beta.example"])

    def test_funktion_filter(self):
        self.baustein("unternehmen", self.a.pk)
        self.client_admin.post(f"/serienmails/{self.mail.pk}/empfaenger/", {"adressat": "alle", "funktion_enthaelt": "vertrieb"})
        self.assertEqual(self.adressen(), ["axel@alpha.example"])

    def test_versand_an_allgemeine_adresse_und_abmelden(self):
        self.baustein("unternehmen", self.b.pk)
        self.client_admin.post(f"/serienmails/{self.mail.pk}/versenden/")
        self.assertEqual(len(postfach.outbox), 1)
        self.assertIn("Sehr geehrte Damen und Herren", postfach.outbox[0].body)
        self.assertIn("Hallo Beta Test GmbH", postfach.outbox[0].subject)
        # als Breitenaktion beim Unternehmen vermerkt, einmal je Unternehmen
        k = Kontakt.objects.get(serienmail=self.mail)
        self.assertTrue(k.ist_breitenaktion)
        self.assertEqual(list(k.firmen.all()), [self.b])
        # Abmelden über den Link sperrt die allgemeine Adresse
        empfang = Empfang.objects.get(serienmail=self.mail)
        self.client_fuer(self.admin).post(f"/newsletter/abmelden/{empfang.abmelde_token}/")
        self.b.refresh_from_db()
        self.assertTrue(self.b.serienmail_abgemeldet)

    def test_eine_aktivitaet_je_unternehmen(self):
        self.baustein("unternehmen", self.a.pk)
        self.client_admin.post(f"/serienmails/{self.mail.pk}/empfaenger/", {"adressat": "alle"})
        self.client_admin.post(f"/serienmails/{self.mail.pk}/versenden/")
        self.assertEqual(len(postfach.outbox), 2)
        k = Kontakt.objects.get(serienmail=self.mail)
        self.assertEqual(set(k.personen.all()), {self.anna, self.axel})

    def test_ohne_inhalt_kein_versand(self):
        self.baustein("unternehmen", self.b.pk)
        self.mail.text = ""
        self.mail.save()
        self.client_admin.post(f"/serienmails/{self.mail.pk}/versenden/")
        self.assertEqual(len(postfach.outbox), 0)

    def test_seiten_des_assistenten(self):
        self.baustein("tag", self.tag.pk)
        for schritt in ("zielgruppe", "empfaenger", "inhalt"):
            antwort = self.client_admin.get(f"/serienmails/{self.mail.pk}/{schritt}/")
            self.assertContains(antwort, "Prüfen und senden")
        self.assertContains(self.client_admin.get(self.mail.get_absolute_url()), "Testtag 26")

"""Serienmail (Version 2.7): Inhalt mit Editor/HTML, einfache Zielgruppe, Vorschau."""

from django.core import mail as postfach
from django.test import override_settings

from adressen.models import Person, Tag, Unternehmen, Verteiler, Zuordnung
from kontakte.models import Kontakt
from serienmails import zielgruppe
from serienmails.models import Empfang, Serienmail

from .test_crm import Basis


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class SerienmailTests27(Basis):
    def setUp(self):
        self.tag = Tag.objects.create(name="Testtag 27")
        self.nur_b = Tag.objects.create(name="Nur Beta")
        self.a = Unternehmen.objects.create(name="Alpha Test GmbH", email="info@alpha.example")
        self.b = Unternehmen.objects.create(name="Beta Test GmbH", email="info@beta.example")
        self.c = Unternehmen.objects.create(name="Gamma Test GmbH")  # ohne allgemeine Adresse
        for u in (self.a, self.b, self.c):
            u.tags.add(self.tag)
        self.b.tags.add(self.nur_b)
        self.anna = Person.objects.create(vorname="Anna", nachname="Alpha", anrede="frau", email="anna@alpha.example")
        self.axel = Person.objects.create(vorname="Axel", nachname="Alpha", anrede="herr", email="axel@alpha.example")
        Zuordnung.objects.create(person=self.anna, unternehmen=self.a, hauptkontakt=True, funktion="Geschäftsführung")
        Zuordnung.objects.create(person=self.axel, unternehmen=self.a, funktion="Vertrieb")
        self.c_admin = self.client_fuer(self.admin)
        self.c_admin.get("/serienmails/neu/")
        self.mail = Serienmail.objects.latest("pk")

    def zielgruppe_setzen(self, **daten):
        return self.c_admin.post(f"/serienmails/{self.mail.pk}/zielgruppe/", daten)

    def inhalt_setzen(self, html, betreff="Hallo {{unternehmen}}"):
        return self.c_admin.post(f"/serienmails/{self.mail.pk}/inhalt/", {
            "titel": "Test", "betreff": betreff, "absender_name": "WiFö",
            "absender_email": "info@wirtschaftsfoerderung.example", "inhalt_html": html, "editor_modus": "editor",
        })

    def adressen(self):
        self.mail.refresh_from_db()
        aktiv, _, _ = zielgruppe.berechnen(self.mail, self.admin)
        return sorted(e.email for e in aktiv)

    def test_neu_beginnt_mit_inhalt_und_ohne_zielgruppe(self):
        self.assertEqual(self.adressen(), [])
        self.assertContains(self.c_admin.get(f"/serienmails/{self.mail.pk}/inhalt/"), "Arbeitstitel")

    def test_kontakte_und_unternehmen_anschreiben(self):
        # Kontakte in Unternehmen mit Tag; Anna und Axel bei Alpha, Beta/Gamma ohne Kontakte
        self.zielgruppe_setzen(tag=self.tag.pk, modus="kontakte")
        self.assertEqual(self.adressen(), ["anna@alpha.example", "axel@alpha.example"])
        self.zielgruppe_setzen(tag=self.tag.pk, modus="kontakte", hauptkontakt="1")
        self.assertEqual(self.adressen(), ["anna@alpha.example"])
        # Unternehmen mit Tag: Gamma hat keine allgemeine Adresse
        self.zielgruppe_setzen(tag=self.tag.pk, modus="unternehmen")
        self.assertEqual(self.adressen(), ["info@alpha.example", "info@beta.example"])

    def test_unternehmen_mit_passendem_kontakt(self):
        # „Alle Unternehmen, die einen Kontakt mit Funktion Vertrieb haben“
        self.zielgruppe_setzen(tag=self.tag.pk, modus="unternehmen", funktion="vertrieb")
        self.assertEqual(self.adressen(), ["info@alpha.example"])

    def test_ort_beschaeftigte_und_funktion(self):
        self.a.beschaeftigte = 50
        self.a.save()
        self.zielgruppe_setzen(tag=self.tag.pk, ma_min=40, modus="kontakte", funktion="vertrieb")
        self.assertEqual(self.adressen(), ["axel@alpha.example"])

    def test_ersatzadresse(self):
        ohne = Person.objects.create(vorname="Olga", nachname="Ohnemail")
        Zuordnung.objects.create(person=ohne, unternehmen=self.b, hauptkontakt=True)
        self.zielgruppe_setzen(tag=self.nur_b.pk, modus="kontakte")
        self.assertEqual(self.adressen(), [])
        self.zielgruppe_setzen(tag=self.nur_b.pk, modus="kontakte", ersatz="1")
        self.assertEqual(self.adressen(), ["info@beta.example"])
        # Unternehmen ohne allgemeine Adresse: Ersatz über den Hauptkontakt
        gamma_chef = Person.objects.create(vorname="Gerd", nachname="Gamma", email="gerd@gamma.example")
        Zuordnung.objects.create(person=gamma_chef, unternehmen=self.c, hauptkontakt=True)
        self.zielgruppe_setzen(tag=self.tag.pk, modus="unternehmen", ersatz="1")
        self.assertEqual(self.adressen(), ["gerd@gamma.example", "info@alpha.example", "info@beta.example"])

    def test_nicht_erreichbare_ausblenden(self):
        self.zielgruppe_setzen(tag=self.tag.pk, modus="unternehmen")
        url = f"/serienmails/{self.mail.pk}/zielgruppe/"
        self.assertNotContains(self.c_admin.get(url), "Gamma Test GmbH")
        antwort = self.c_admin.get(url + "?alle=1")
        self.assertContains(antwort, "Gamma Test GmbH")
        self.assertContains(antwort, "nicht erreichbar: keine allgemeine E-Mail")

    def test_verteiler_schreibt_kontakte_an(self):
        v = Verteiler.objects.create(name="Test-Verteiler 27", art=Verteiler.ART_FEST)
        v.personen.add(self.axel)
        self.zielgruppe_setzen(verteiler=v.pk, modus="kontakte")
        self.assertEqual(self.adressen(), ["axel@alpha.example"])
        # zusammen mit einem Unternehmenskriterium: nur Kontakte dieser Unternehmen
        self.zielgruppe_setzen(verteiler=v.pk, tag=self.nur_b.pk, modus="kontakte")
        self.assertEqual(self.adressen(), [])
        # Unternehmen, die einen Kontakt in diesem Verteiler haben
        self.zielgruppe_setzen(verteiler=v.pk, modus="unternehmen")
        self.assertEqual(self.adressen(), ["info@alpha.example"])

    def test_html_inhalt_personalisiert_und_versendet(self):
        self.inhalt_setzen("<p><b>{{briefanrede}}</b>, Text für {{unternehmen}}.</p>")
        self.zielgruppe_setzen(tag=self.nur_b.pk, modus="unternehmen")
        self.c_admin.post(f"/serienmails/{self.mail.pk}/versenden/")
        self.assertEqual(len(postfach.outbox), 1)
        nachricht = postfach.outbox[0]
        self.assertEqual(nachricht.subject, "Hallo Beta Test GmbH")
        self.assertIn("<b>Sehr geehrte Damen und Herren</b>", nachricht.alternatives[0][0])
        self.assertIn("Sehr geehrte Damen und Herren, Text für Beta Test GmbH.", nachricht.body)
        k = Kontakt.objects.get(serienmail=self.mail)
        self.assertTrue(k.ist_breitenaktion)
        self.assertEqual(list(k.firmen.all()), [self.b])
        empfang = Empfang.objects.get(serienmail=self.mail)
        self.client_fuer(self.admin).post(f"/newsletter/abmelden/{empfang.abmelde_token}/")
        self.b.refresh_from_db()
        self.assertTrue(self.b.serienmail_abgemeldet)

    def test_platzhalter_werte_werden_maskiert(self):
        self.b.name = "Beta <b>& Co</b>"
        self.b.save()
        self.inhalt_setzen("<p>{{unternehmen}}</p>")
        self.zielgruppe_setzen(tag=self.nur_b.pk, modus="unternehmen")
        self.c_admin.post(f"/serienmails/{self.mail.pk}/versenden/")
        self.assertIn("Beta &lt;b&gt;&amp; Co&lt;/b&gt;", postfach.outbox[0].alternatives[0][0])

    def test_vorschau_mit_beispieldaten_ohne_zielgruppe(self):
        self.inhalt_setzen("<p>{{briefanrede}}</p>")
        antwort = self.c_admin.get(self.mail.get_absolute_url())
        self.assertContains(antwort, "Beispieldaten")
        self.assertContains(antwort, "Sehr geehrte Frau Musterfrau")

    def test_vorschau_blaettern(self):
        self.inhalt_setzen("<p>{{vorname}}</p>")
        self.zielgruppe_setzen(tag=self.tag.pk, modus="kontakte")
        antwort = self.c_admin.get(self.mail.get_absolute_url() + "?nr=2")
        self.assertContains(antwort, "2 von 2")
        self.assertContains(antwort, "axel@alpha.example")

    def test_ohne_inhalt_kein_versand(self):
        self.zielgruppe_setzen(tag=self.nur_b.pk, modus="unternehmen")
        self.c_admin.post(f"/serienmails/{self.mail.pk}/versenden/")
        self.assertEqual(len(postfach.outbox), 0)

    def test_eine_aktivitaet_je_unternehmen(self):
        self.inhalt_setzen("<p>Hallo</p>")
        self.zielgruppe_setzen(tag=self.tag.pk, modus="kontakte")
        self.c_admin.post(f"/serienmails/{self.mail.pk}/versenden/")
        self.assertEqual(len(postfach.outbox), 2)
        k = Kontakt.objects.get(serienmail=self.mail)
        self.assertEqual(set(k.personen.all()), {self.anna, self.axel})

    def test_reiter_laden(self):
        for url in ("inhalt", "zielgruppe"):
            self.assertContains(self.c_admin.get(f"/serienmails/{self.mail.pk}/{url}/"), "Vorschau und Versand")
        self.assertContains(self.c_admin.get(self.mail.get_absolute_url()), "Vorschau und Versand")

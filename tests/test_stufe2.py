"""Tests für Stufe 2: Kontakthistorie und Serienmails."""

from datetime import timedelta

from django.core import mail
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from adressen.models import Person, Unternehmen, Verteiler
from konfiguration.models import Rolle
from kontakte.models import Kontakt, Thema
from serienmails.models import Empfang, Serienmail

from .test_crm import Basis, BytesIO_text


class KontaktTests(Basis):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        call_command("demo_kontakte", anzahl=60, stdout=BytesIO_text())

    def test_telefonat_dokumentieren(self):
        u = Unternehmen.objects.filter(zuordnungen__isnull=False).first()
        person = u.personen.first()
        thema = Thema.objects.first()
        c = self.client_fuer(self.bp)
        antwort = c.post(
            f"/kontakte/neu/?unternehmen={u.pk}",
            {
                "art": "telefonat",
                "zeitpunkt": "2026-12-16T10:30",
                "betreff": "Rückruf wegen Halle",
                "personen": [person.pk],
                "themen": [thema.pk],
                "notiz": "Braucht 1.500 m².",
                "wiedervorlage": "2026-12-20",
            },
        )
        self.assertRedirects(antwort, f"{u.get_absolute_url()}?reiter=kontakte")
        k = Kontakt.objects.get(betreff="Rückruf wegen Halle")
        self.assertEqual(k.unternehmen, u)
        self.assertEqual(k.erfasst_von, self.bp)
        self.assertIn(person, k.personen.all())
        zeitstrahl = c.get(f"/kontakte/zeitstrahl/?unternehmen={u.pk}")
        self.assertContains(zeitstrahl, "Braucht 1.500")

    def test_mehrere_firmen_und_teilnehmende(self):
        u1, u2 = Unternehmen.objects.filter(zuordnungen__isnull=False).distinct()[:2]
        p1 = u1.zuordnungen.first().person
        p2 = u2.zuordnungen.first().person
        c = self.client_fuer(self.bp)
        c.post("/kontakte/neu/", {
            "art": "termin", "zeitpunkt": "2026-12-01T10:00", "betreff": "Runder Tisch Gewerbegebiet",
            "beteiligt_formular": "1", "unternehmen": [u1.pk, u2.pk], "personen": [p1.pk, p2.pk],
        })
        k = Kontakt.objects.get(betreff="Runder Tisch Gewerbegebiet")
        self.assertEqual(k.unternehmen, u1)
        self.assertEqual(set(k.firmen.all()), {u1, u2})
        self.assertEqual(set(k.personen.all()), {p1, p2})
        # erscheint bei beiden Unternehmen
        for u in (u1, u2):
            self.assertContains(c.get(f"/kontakte/zeitstrahl/?unternehmen={u.pk}"), "Runder Tisch Gewerbegebiet")

    def test_kein_vertraulich_mehr(self):
        antwort = self.client_fuer(self.bp).get("/kontakte/neu/")
        self.assertNotContains(antwort, "ertraulich")
        self.assertContains(antwort, "Titel *")

    def test_nur_erfasser_darf_bearbeiten(self):
        k = Kontakt.objects.filter(erfasst_von=self.bp).first()
        self.assertEqual(self.client_fuer(self.assistenz).get(f"/kontakte/{k.pk}/bearbeiten/").status_code, 403)
        self.assertEqual(self.client_fuer(self.bp).get(f"/kontakte/{k.pk}/bearbeiten/").status_code, 200)

    def test_filter_ohne_kontakt(self):
        alt = Unternehmen.objects.create(name="Lange nicht gesprochen GmbH")
        Kontakt.objects.create(art="telefonat", zeitpunkt=timezone.now() - timedelta(days=400), unternehmen=alt, betreff="alt")
        neu = Unternehmen.objects.create(name="Gerade gesprochen GmbH")
        Kontakt.objects.create(art="telefonat", zeitpunkt=timezone.now(), unternehmen=neu, betreff="neu")
        nur_serienmail = Unternehmen.objects.create(name="Nur Serienmail GmbH")
        Kontakt.objects.create(art="serienmail", zeitpunkt=timezone.now(), unternehmen=nur_serienmail, betreff="SM")
        namen = [z["u"].name for z in self.client_fuer(self.admin).get("/unternehmen/?ohne_kontakt=12&q=GmbH").context["zeilen"]]
        antwort = self.client_fuer(self.admin).get("/unternehmen/?ohne_kontakt=12")
        alle = [u.pk for u in antwort.context["seite"].paginator.object_list]
        self.assertIn(alt.pk, alle)
        self.assertIn(nur_serienmail.pk, alle)
        self.assertNotIn(neu.pk, alle)
        self.assertTrue(namen)

    def test_wiedervorlage_in_liste(self):
        k = Kontakt.objects.create(
            art="telefonat", zeitpunkt=timezone.now(), betreff="Bitte nachfassen",
            erfasst_von=self.bp, wiedervorlage=timezone.localdate(),
        )
        antwort = self.client_fuer(self.bp).get("/kontakte/")
        self.assertContains(antwort, "Bitte nachfassen")
        self.client_fuer(self.bp).post(f"/kontakte/{k.pk}/erledigt/")
        k.refresh_from_db()
        self.assertTrue(k.wiedervorlage_erledigt)

    def test_seiten_laden(self):
        u = Unternehmen.objects.first()
        p = Person.objects.first()
        for user in (self.admin, self.bp, self.assistenz):
            c = self.client_fuer(user)
            for url in ["/kontakte/", f"/kontakte/neu/?unternehmen={u.pk}", f"/kontakte/neu/?person={p.pk}",
                        f"/kontakte/zeitstrahl/?unternehmen={u.pk}", f"/kontakte/zeitstrahl/?person={p.pk}",
                        f"/kontakte/{Kontakt.objects.first().pk}/", "/unternehmen/?sort=-kontakt"]:
                self.assertEqual(c.get(url).status_code, 200, f"{user} {url}")


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class SerienmailTests(Basis):
    def neue_mail(self):
        return Serienmail.objects.create(
            titel="Test",
            verteiler=Verteiler.objects.get(name="Newsletter Fördermittel KMU"),
            betreff="Hallo {{unternehmen}}",
            text="{{briefanrede}},\nTest.",
            erstellt_von=self.admin,
        )

    def test_versand_personalisiert_protokolliert_und_nur_einmal(self):
        m = self.neue_mail()
        c = self.client_fuer(self.bp)
        self.assertEqual(c.get(m.get_absolute_url()).status_code, 200)
        c.post(f"/serienmails/{m.pk}/versenden/")
        m.refresh_from_db()
        self.assertEqual(m.status, Serienmail.VERSENDET)
        gesendet = m.empfaenge.filter(status=Empfang.GESENDET)
        self.assertEqual(len(mail.outbox), gesendet.count())
        self.assertTrue(gesendet.exists())
        erste = mail.outbox[0]
        self.assertNotIn("{{", erste.subject + erste.body)
        self.assertIn("Sehr geehrte", erste.body)
        self.assertIn("/newsletter/abmelden/", erste.body)
        self.assertIn("List-Unsubscribe", erste.extra_headers)
        self.assertEqual(Kontakt.objects.filter(serienmail=m).count(), gesendet.count())
        # zweiter Versand wird verweigert
        c.post(f"/serienmails/{m.pk}/versenden/")
        self.assertEqual(len(mail.outbox), gesendet.count())

    def test_nur_example_adressen(self):
        m = self.neue_mail()
        person = Person.objects.filter(
            zuordnungen__hauptkontakt=True, zuordnungen__unternehmen__groessenklasse="kleinst",
            zuordnungen__unternehmen__status="aktiv", serienmail_abgemeldet=False,
        ).exclude(email="").first()
        person.email = "echte.person@beispiel.de"
        person.save()
        self.client_fuer(self.admin).post(f"/serienmails/{m.pk}/versenden/")
        self.assertFalse(any("beispiel.de" in a for msg in mail.outbox for a in msg.to))
        self.assertEqual(m.empfaenge.get(person=person).status, Empfang.UEBERSPRUNGEN)

    def test_testmail_nur_an_example(self):
        m = self.neue_mail()
        c = self.client_fuer(self.admin)
        c.post(f"/serienmails/{m.pk}/testmail/", {"an": "ich@firma.de"})
        self.assertEqual(len(mail.outbox), 0)
        c.post(f"/serienmails/{m.pk}/testmail/", {"an": "ich@test.example"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(mail.outbox[0].subject.startswith("[TEST]"))

    def test_abmeldung_ueber_link(self):
        m = self.neue_mail()
        self.client_fuer(self.admin).post(f"/serienmails/{m.pk}/versenden/")
        empfang = m.empfaenge.filter(status=Empfang.GESENDET).first()
        from django.test import Client

        anonym = Client(HTTP_HOST="localhost")
        url = f"/newsletter/abmelden/{empfang.abmelde_token}/"
        self.assertEqual(anonym.get(url).status_code, 200)
        anonym.post(url)
        empfang.person.refresh_from_db()
        self.assertTrue(empfang.person.serienmail_abgemeldet)
        m2 = self.neue_mail()
        self.client_fuer(self.admin).post(f"/serienmails/{m2.pk}/versenden/")
        self.assertFalse(m2.empfaenge.filter(person=empfang.person).exists())

    def test_rolle_ohne_versandrecht(self):
        Rolle.objects.filter(name="Assistenz").update(darf_serienmails_versenden=False)
        m = self.neue_mail()
        self.assertEqual(self.client_fuer(self.assistenz).post(f"/serienmails/{m.pk}/versenden/").status_code, 403)
        m.refresh_from_db()
        self.assertTrue(m.ist_entwurf)

    def test_seiten_laden(self):
        m = self.neue_mail()
        c = self.client_fuer(self.admin)
        for url in ["/serienmails/", f"/serienmails/{m.pk}/", f"/serienmails/{m.pk}/zielgruppe/",
                    f"/serienmails/{m.pk}/empfaenger/", f"/serienmails/{m.pk}/inhalt/"]:
            self.assertEqual(c.get(url).status_code, 200, url)
        # „Neue Serienmail“ startet den Assistenten mit einem Entwurf
        antwort = c.get("/serienmails/neu/")
        neu = Serienmail.objects.latest("pk")
        self.assertRedirects(antwort, f"/serienmails/{neu.pk}/zielgruppe/")


class KontaktUebersichtTests(Basis):
    """Feedback Tillmann: Kontakte schnell erfassen und getrennt überblicken."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.u = Unternehmen.objects.create(name="Übersicht Test GmbH")
        jetzt = timezone.now()
        Kontakt.objects.create(
            art="besuch", zeitpunkt=jetzt - timedelta(days=400), unternehmen=cls.u,
            betreff="Werksbesichtigung", notiz="Hallenbedarf besprochen", erfasst_von=cls.bp,
        )
        Kontakt.objects.create(
            art="serienmail", zeitpunkt=jetzt - timedelta(days=3), unternehmen=cls.u,
            betreff="Newsletter Dezember", erfasst_von=cls.admin,
        )

    def test_uebersicht_auf_unternehmensseite(self):
        antwort = self.client_fuer(self.bp).get(self.u.get_absolute_url())
        self.assertContains(antwort, "Letzte direkte Aktivität")
        self.assertContains(antwort, "vor über einem Jahr")
        self.assertContains(antwort, "data-panel-titel=\"Aktivität für")
        self.assertContains(antwort, "Letzte Serienmail")

    def test_zeitstrahl_getrennt(self):
        c = self.client_fuer(self.bp)
        persoenlich = c.get(f"/kontakte/zeitstrahl/?unternehmen={self.u.pk}")
        self.assertContains(persoenlich, "Hallenbedarf besprochen")
        self.assertNotContains(persoenlich, "Newsletter Dezember")
        masse = c.get(f"/kontakte/zeitstrahl/?unternehmen={self.u.pk}&bereich=masse")
        self.assertContains(masse, "Newsletter Dezember")
        self.assertNotContains(masse, "Hallenbedarf besprochen")

    def test_schnellerfassung_vorausgewaehlt(self):
        # Seitenpanel: nur das Formular, ohne Seitenrahmen, Art und Unternehmen vorausgewählt
        antwort = self.client_fuer(self.bp).get(f"/kontakte/neu/?unternehmen={self.u.pk}&art=besuch&panel=1")
        self.assertContains(antwort, "Titel *")
        self.assertNotContains(antwort, "seitenleiste")
        self.assertEqual(antwort.context["form"].initial["art"], "besuch")
        self.assertEqual(antwort.context["beteiligt"]["firmen"], [self.u])
        # Firmenseite mit ?erfassen= öffnet das Panel automatisch
        seite = self.client_fuer(self.bp).get(f"{self.u.get_absolute_url()}?erfassen=besuch")
        self.assertContains(seite, "panelOeffnen(")

    def test_liste_zeigt_letzte_kontakte(self):
        antwort = self.client_fuer(self.bp).get("/unternehmen/?q=Übersicht")
        self.assertContains(antwort, "Letzte Aktivität")
        self.assertContains(antwort, "Letzte Serienmail")
        self.assertContains(antwort, "filterbereich")

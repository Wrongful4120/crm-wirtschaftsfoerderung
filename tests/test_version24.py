"""Tests für Version 2.4: Aufgaben, Mail-Import, eigene Felder je Aktivitätsart."""

from email.message import EmailMessage

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from adressen.models import Person, Unternehmen, Zuordnung
from kontakte.models import AktivitaetsFeld, Aktivitaetsart, Aufgabe, Kontakt

from .test_crm import Basis

MAIL = {"EMAIL_BACKEND": "django.core.mail.backends.locmem.EmailBackend"}


def eml(von, an, betreff="Anfrage Gewerbefläche", text="Wir suchen 2.000 m² Halle."):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = von, an, betreff
    m["Date"] = "Wed, 16 Dec 2026 09:30:00 +0100"
    m.set_content(text)
    return SimpleUploadedFile("anfrage.eml", m.as_bytes(), content_type="message/rfc822")


def daten(**extra):
    d = {"art": "telefonat", "zeitpunkt": "2026-12-17T10:00", "betreff": "Anruf", "notiz": "Inhalt"}
    d.update(extra)
    return d


@override_settings(**MAIL)
class AufgabenTests(Basis):
    def test_aufgabe_aus_aktivitaet_mit_mail(self):
        u = Unternehmen.objects.first()
        c = self.client_fuer(self.bp)
        c.post(f"/kontakte/neu/?unternehmen={u.pk}", daten(
            betreff="Förderanfrage", ergebnis="Programm raussuchen",
            aufgabe_an=self.assistenz.pk, aufgabe_titel="Förderprogramm schicken", aufgabe_faellig="2026-12-20",
        ))
        a = Aufgabe.objects.get(titel="Förderprogramm schicken")
        self.assertEqual(a.zugewiesen_an, self.assistenz)
        self.assertEqual(a.unternehmen, u)
        self.assertEqual(a.kontakt.betreff, "Förderanfrage")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Förderprogramm schicken", mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].to, [self.assistenz.email])
        # Assistenz sieht sie in „Meine Aufgaben“ und im Menü-Zähler
        seite = self.client_fuer(self.assistenz).get("/kontakte/aufgaben/")
        self.assertContains(seite, "Förderprogramm schicken")
        self.assertEqual(seite.context["offene_aufgaben"], 1)

    def test_aufgabe_ohne_titel_wird_abgelehnt(self):
        u = Unternehmen.objects.first()
        self.client_fuer(self.bp).post(f"/kontakte/neu/?unternehmen={u.pk}", daten(betreff="X", aufgabe_an=self.assistenz.pk))
        self.assertFalse(Kontakt.objects.filter(betreff="X").exists())

    def test_keine_mail_an_echte_adressen(self):
        self.assistenz.email = "jemand@firma.de"
        self.assistenz.save()
        self.client_fuer(self.bp).post("/kontakte/aufgaben/neu/", {"titel": "T", "zugewiesen_an": self.assistenz.pk})
        self.assertTrue(Aufgabe.objects.filter(titel="T").exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_erledigen_nur_beteiligte(self):
        a = Aufgabe.objects.create(titel="A", zugewiesen_an=self.assistenz, erstellt_von=self.admin)
        self.assertEqual(self.client_fuer(self.bp).post(f"/kontakte/aufgaben/{a.pk}/erledigt/").status_code, 403)
        self.client_fuer(self.assistenz).post(f"/kontakte/aufgaben/{a.pk}/erledigt/")
        a.refresh_from_db()
        self.assertTrue(a.erledigt)

    def test_offene_aufgabe_auf_firmenseite(self):
        u = Unternehmen.objects.first()
        Aufgabe.objects.create(titel="Rückruf Geschäftsführung", zugewiesen_an=self.bp, unternehmen=u)
        self.assertContains(self.client_fuer(self.bp).get(u.get_absolute_url()), "Rückruf Geschäftsführung")


class MailImportTests(Basis):
    def setUp(self):
        self.u = Unternehmen.objects.create(name="Hallenbau Muster GmbH", email="info@hallenbau-muster.example")
        self.p = Person.objects.create(vorname="Hanna", nachname="Huber", email="h.huber@hallenbau-muster.example")
        Zuordnung.objects.create(person=self.p, unternehmen=self.u)

    def test_eingehende_mail_bekannte_person(self):
        antwort = self.client_fuer(self.bp).post("/kontakte/mail-import/", {
            "datei": eml("Hanna Huber <h.huber@hallenbau-muster.example>", "bestandspflege@wirtschaftsfoerderung.example"),
        })
        self.assertContains(antwort, "Erkannt")
        form = antwort.context["form"]
        self.assertEqual(form.initial["art"], "mail_ein")
        self.assertEqual(form.initial["betreff"], "Anfrage Gewerbefläche")
        self.assertIn("2.000 m²", form.initial["notiz"])
        self.assertEqual(antwort.context["beteiligt"]["firmen"], [self.u])
        self.assertEqual(antwort.context["beteiligt"]["personen"], [self.p])

    def test_ausgehende_mail_unbekannte_adresse_domain(self):
        antwort = self.client_fuer(self.bp).post("/kontakte/mail-import/", {
            "datei": eml("bestandspflege@wirtschaftsfoerderung.example", "neu@hallenbau-muster.example"),
        })
        self.assertEqual(antwort.context["form"].initial["art"], "mail_aus")
        self.assertEqual(antwort.context["beteiligt"]["firmen"], [self.u])  # über die Domain erkannt
        self.assertContains(antwort, "als Person anlegen")
        self.assertContains(antwort, "email=neu%40hallenbau-muster.example")

    def test_falsches_format(self):
        antwort = self.client_fuer(self.bp).post("/kontakte/mail-import/", {
            "datei": SimpleUploadedFile("brief.pdf", b"%PDF", content_type="application/pdf"),
        })
        self.assertContains(antwort, ".eml- oder .msg-Datei")

    def test_speichern_nach_import(self):
        c = self.client_fuer(self.bp)
        c.post("/kontakte/neu/", daten(art="mail_ein", betreff="Anfrage Gewerbefläche", unternehmen=self.u.pk, personen=[self.p.pk]))
        k = Kontakt.objects.get(betreff="Anfrage Gewerbefläche")
        self.assertEqual(k.unternehmen, self.u)


class EigeneFelderTests(Basis):
    def setUp(self):
        self.art = Aktivitaetsart.objects.create(schluessel="messe", name="Messegespräch", symbol="🎪")
        AktivitaetsFeld.objects.create(art=self.art, bezeichnung="Messe", schluessel="messe", pflicht=True)
        AktivitaetsFeld.objects.create(art=self.art, bezeichnung="Besucher", schluessel="besucher", feldtyp="zahl")
        AktivitaetsFeld.objects.create(
            art=self.art, bezeichnung="Interesse", schluessel="interesse", feldtyp="auswahl", auswahl="hoch\nmittel\ngering"
        )
        self.u = Unternehmen.objects.first()

    def test_felder_speichern_und_anzeigen(self):
        c = self.client_fuer(self.bp)
        c.post(f"/kontakte/neu/?unternehmen={self.u.pk}", daten(
            art="messe", betreff="Hannover Messe", zf_messe_messe="Hannover Messe 2026",
            zf_messe_besucher="3", zf_messe_interesse="hoch",
        ))
        k = Kontakt.objects.get(betreff="Hannover Messe")
        self.assertEqual(k.zusatzfelder, {"messe": "Hannover Messe 2026", "besucher": 3.0, "interesse": "hoch"})
        self.assertIn(("Interesse", "hoch"), k.zusatzwerte())
        self.assertContains(c.get(f"/kontakte/{k.pk}/"), "Hannover Messe 2026")

    def test_pflichtfeld(self):
        self.client_fuer(self.bp).post(f"/kontakte/neu/?unternehmen={self.u.pk}", daten(art="messe", betreff="Ohne Messe"))
        self.assertFalse(Kontakt.objects.filter(betreff="Ohne Messe").exists())

    def test_felder_anderer_art_werden_nicht_gespeichert(self):
        self.client_fuer(self.bp).post(f"/kontakte/neu/?unternehmen={self.u.pk}", daten(
            art="telefonat", betreff="Nur Telefon", zf_messe_messe="soll weg",
        ))
        self.assertEqual(Kontakt.objects.get(betreff="Nur Telefon").zusatzfelder, {})

    def test_bearbeiten_zeigt_werte(self):
        k = Kontakt.objects.create(art="messe", zeitpunkt="2026-12-17T10:00Z", unternehmen=self.u, betreff="M",
                                   zusatzfelder={"messe": "IAA"}, erfasst_von=self.bp)
        self.assertContains(self.client_fuer(self.bp).get(f"/kontakte/{k.pk}/bearbeiten/"), 'value="IAA"')

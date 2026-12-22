"""Tests zum Feedback vom 17.12. (Runde 3): Aktivitäten flexibel erfassen."""

from django.utils import timezone

from adressen.models import Person, Unternehmen, Zuordnung
from kontakte.models import Aktivitaetsart, Kontakt, Thema

from .test_crm import Basis


class AktivitaetTests(Basis):
    def daten(self, **extra):
        d = {"art": "telefonat", "zeitpunkt": "2026-12-17T10:00", "betreff": "Anruf", "notiz": "Inhalt"}
        d.update(extra)
        return d

    def test_ohne_zuordnung_speichern_und_finden(self):
        c = self.client_fuer(self.bp)
        antwort = c.post("/kontakte/neu/", self.daten(unternehmen="", betreff="Spontaner Anruf"))
        self.assertRedirects(antwort, "/kontakte/?zuordnung=ohne")
        k = Kontakt.objects.get(betreff="Spontaner Anruf")
        self.assertIsNone(k.unternehmen)
        liste = c.get("/kontakte/?zuordnung=ohne")
        self.assertContains(liste, "Spontaner Anruf")
        self.assertContains(liste, "noch zuordnen")

    def test_spaeter_zuordnen(self):
        c = self.client_fuer(self.bp)
        c.post("/kontakte/neu/", self.daten(unternehmen="", betreff="Später"))
        k = Kontakt.objects.get(betreff="Später")
        u = Unternehmen.objects.filter(zuordnungen__isnull=False).first()
        p = u.personen.first()
        c.post(f"/kontakte/{k.pk}/bearbeiten/", self.daten(unternehmen=u.pk, personen=[p.pk], betreff="Später"))
        k.refresh_from_db()
        self.assertEqual(k.unternehmen, u)
        self.assertIn(p, k.personen.all())

    def test_person_ohne_firma_zuordnen(self):
        p = Person.objects.create(vorname="Gina", nachname="Gründerin", email="gina@test.example")
        c = self.client_fuer(self.bp)
        antwort = c.post("/kontakte/neu/", self.daten(unternehmen="", personen=[p.pk], betreff="Gründungsberatung"))
        self.assertRedirects(antwort, f"{p.get_absolute_url()}?reiter=kontakte")

    def test_schnellformular_behaelt_unternehmen(self):
        u = Unternehmen.objects.first()
        self.client_fuer(self.bp).post(f"/kontakte/neu/?unternehmen={u.pk}", self.daten(betreff="Schnell"))
        self.assertEqual(Kontakt.objects.get(betreff="Schnell").unternehmen, u)

    def test_neues_thema_direkt_anlegen(self):
        u = Unternehmen.objects.first()
        self.client_fuer(self.bp).post(
            f"/kontakte/neu/?unternehmen={u.pk}", self.daten(betreff="Thema neu", neue_themen="Wasserstoff, Breitband")
        )
        k = Kontakt.objects.get(betreff="Thema neu")
        self.assertEqual(sorted(t.name for t in k.themen.all()), ["Breitband", "Wasserstoff"])
        self.assertTrue(Thema.objects.filter(name="Wasserstoff").exists())

    def test_eigene_aktivitaetsart(self):
        Aktivitaetsart.objects.create(schluessel="messe", name="Messegespräch", symbol="🎪", mit_ort=True)
        c = self.client_fuer(self.bp)
        self.assertContains(c.get("/kontakte/neu/"), "Messegespräch")
        u = Unternehmen.objects.first()
        c.post(f"/kontakte/neu/?unternehmen={u.pk}", self.daten(art="messe", betreff="Auf der Messe"))
        k = Kontakt.objects.get(betreff="Auf der Messe")
        self.assertEqual(k.get_art_display(), "Messegespräch")
        self.assertEqual(k.symbol, "🎪")

    def test_inaktive_art_nicht_waehlbar_serienmail_nie(self):
        Aktivitaetsart.objects.filter(schluessel="termin").update(aktiv=False)
        from django.core.cache import cache
        cache.clear()
        antwort = self.client_fuer(self.bp).get("/kontakte/neu/")
        self.assertNotContains(antwort, "Termin / Gespräch im Haus")
        self.assertNotContains(antwort, 'value="serienmail"')

    def test_vorschlaege(self):
        u = Unternehmen.objects.create(name="Bauer Metallbau GmbH")
        p = Person.objects.create(vorname="Bernd", nachname="Bauerfeind", email="b@x.example")
        Zuordnung.objects.create(person=p, unternehmen=u)
        c = self.client_fuer(self.assistenz)
        antwort = c.get("/unternehmen/vorschlaege/", {"q": "Bauer"})
        self.assertContains(antwort, "Bauer Metallbau GmbH")
        self.assertContains(antwort, "Bauerfeind")
        self.assertContains(antwort, u.get_absolute_url())
        zuordnung = c.get("/unternehmen/vorschlaege/", {"q": "Bauer", "ziel": "zuordnung"})
        self.assertContains(zuordnung, f"beteiligtWaehlen({u.pk}")

    def test_personen_auswahl(self):
        u = Unternehmen.objects.filter(zuordnungen__isnull=False).first()
        antwort = self.client_fuer(self.bp).get("/kontakte/personen-auswahl/", {"unternehmen": u.pk})
        self.assertContains(antwort, str(u.personen.first()))

    def test_version_sichtbar(self):
        self.assertContains(self.client_fuer(self.bp).get("/unternehmen/"), "Version 2.")

    def test_umbenennung(self):
        antwort = self.client_fuer(self.bp).get("/unternehmen/")
        self.assertContains(antwort, "<span>Aktivitäten</span>")
        self.assertNotContains(antwort, "Kontakt erfassen")

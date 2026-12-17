"""Tests zum Feedback vom 17.12.: Filterbereich, Spaltenauswahl, Serienmail aus der Liste."""

from django.db.models import Q

from adressen.models import ListenAnsicht, Unternehmen, Verteiler
from serienmails.models import Serienmail

from .test_crm import Basis


def C():
    return Q(wz_haupt__pfad="C") | Q(wz_haupt__pfad__startswith="C/")


def G():
    return Q(wz_haupt__pfad="G") | Q(wz_haupt__pfad__startswith="G/")


class ErweiterterFilterTests(Basis):
    def liste(self, query):
        return self.client_fuer(self.admin).get("/unternehmen/?" + query).context["anzahl"]

    def test_mehrere_branchen_oder(self):
        erwartet = Unternehmen.objects.filter(C() | G()).count()
        self.assertGreater(erwartet, 0)
        self.assertEqual(self.liste("wz=C&wz=G"), erwartet)

    def test_branche_ausschliessen(self):
        erwartet = Unternehmen.objects.exclude(C()).count()
        self.assertEqual(self.liste("wz_nicht=C"), erwartet)

    def test_und_gegen_oder(self):
        und = Unternehmen.objects.filter(C() & Q(beschaeftigte__gte=250)).count()
        oder = Unternehmen.objects.filter(C() | Q(beschaeftigte__gte=250)).count()
        self.assertEqual(self.liste("wz=C&ma_min=250"), und)
        self.assertEqual(self.liste("wz=C&ma_min=250&verknuepfung=oder"), oder)
        self.assertGreater(oder, und)

    def test_ausschluss_gilt_auch_bei_oder(self):
        erwartet = Unternehmen.objects.filter(C() | Q(beschaeftigte__gte=250)).exclude(G()).count()
        self.assertEqual(self.liste("wz=C&ma_min=250&verknuepfung=oder&wz_nicht=G"), erwartet)


class SpaltenTests(Basis):
    def test_eigene_spalten(self):
        c = self.client_fuer(self.bp)
        c.post("/unternehmen/spalten/", {"spalte": ["_ort", "status"]})
        antwort = c.get("/unternehmen/")
        self.assertEqual([s["schluessel"] for s in antwort.context["spalten"]], ["_ort", "status"])
        # andere sehen weiter den Standard
        andere = self.client_fuer(self.assistenz).get("/unternehmen/")
        self.assertIn("_kontakt", [s["schluessel"] for s in andere.context["spalten"]])

    def test_admin_setzt_standard(self):
        self.client_fuer(self.admin).post("/unternehmen/spalten/", {"spalte": ["_ort", "_kontakt"], "fuer_alle": "1"})
        self.assertEqual(ListenAnsicht.objects.get(user__isnull=True).spalten, ["_ort", "_kontakt"])
        antwort = self.client_fuer(self.assistenz).get("/unternehmen/")
        self.assertEqual([s["schluessel"] for s in antwort.context["spalten"]], ["_ort", "_kontakt"])

    def test_nicht_admin_kann_keinen_standard_setzen(self):
        self.client_fuer(self.bp).post("/unternehmen/spalten/", {"spalte": ["_ort"], "fuer_alle": "1"})
        self.assertFalse(ListenAnsicht.objects.filter(user__isnull=True).exists())


class SerienmailAusListeTests(Basis):
    def test_serienmail_aus_gefilterter_liste(self):
        c = self.client_fuer(self.admin)
        antwort = c.post(
            "/unternehmen/serienmail/",
            {"name": "Industrie-Einladung", "empfaenger": "hauptkontakte", "parameter": "wz=C"},
        )
        v = Verteiler.objects.get(name="Industrie-Einladung")
        self.assertEqual(v.art, Verteiler.ART_DYNAMISCH)
        self.assertEqual(v.filter.parameter, "wz=C")
        self.assertRedirects(antwort, f"/serienmails/neu/?verteiler={v.pk}")
        # Entwurf anlegen und Empfänger prüfen
        c.post(f"/serienmails/neu/?verteiler={v.pk}", {
            "titel": "Einladung", "verteiler": v.pk, "absender_name": "WiFö",
            "absender_email": "info@wirtschaftsfoerderung.example", "betreff": "Hallo", "text": "Text",
        })
        mail = Serienmail.objects.get(titel="Einladung")
        self.assertEqual(mail.verteiler, v)

    def test_name_doppelt(self):
        c = self.client_fuer(self.admin)
        for _ in range(2):
            c.post("/unternehmen/serienmail/", {"name": "Gleich", "empfaenger": "alle", "parameter": ""})
        self.assertTrue(Verteiler.objects.filter(name="Gleich (2)").exists())


class KontaktErfassenTests(Basis):
    def test_unternehmen_waehlen(self):
        c = self.client_fuer(self.bp)
        u = Unternehmen.objects.first()
        antwort = c.get("/kontakte/neu/", {"q": u.name})
        self.assertContains(antwort, "Mit welchem Unternehmen")
        self.assertContains(antwort, f"{u.get_absolute_url()}?reiter=kontakte&erfassen=telefonat")

    def test_liste_hat_erfassen_knopf_und_kein_personen_menue(self):
        antwort = self.client_fuer(self.bp).get("/unternehmen/")
        self.assertContains(antwort, "☎ erfassen")
        self.assertContains(antwort, "☎ Kontakt erfassen")
        self.assertNotContains(antwort, ">Personen</a>")

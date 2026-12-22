"""Grundlegende Tests: Rechte, Filter, Formulare, Verteiler, Import."""

from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase
from openpyxl import Workbook

from adressen.dienste import IMPORT_SPALTEN, verteiler_empfaenger
from adressen.models import Person, Standort, Tag, Unternehmen, Verteiler, WZKlasse, Zuordnung
from konfiguration.models import FeldDefinition, FeldRecht, Reiter, Rolle
from konfiguration.rechte import Rechte


class Basis(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("demo_daten", anzahl=40, verbosity=0, stdout=BytesIO_text())
        User = get_user_model()
        cls.admin = User.objects.get(username="admin")
        cls.bp = User.objects.get(username="bestandspflege")
        cls.assistenz = User.objects.get(username="assistenz")

    def client_fuer(self, user):
        c = Client(HTTP_HOST="localhost")
        c.force_login(user)
        return c


class BytesIO_text:
    def write(self, *_):
        pass

    def flush(self):
        pass


class RechteTests(Basis):
    def test_admin_sieht_alles(self):
        r = Rechte(self.admin, "unternehmen")
        self.assertIn("umsatzklasse", r.lesbare_schluessel())
        self.assertIn("verlauf", [x.reiter.schluessel for x in r.reiter()])

    def test_assistenz_sieht_weniger(self):
        r = Rechte(self.assistenz, "unternehmen")
        reiter = [x.reiter.schluessel for x in r.reiter()]
        self.assertNotIn("weitere", reiter)
        self.assertNotIn("verlauf", reiter)
        self.assertNotIn("beschreibung", r.lesbare_schluessel())
        beschaeftigte = next(f for f in r.felder() if f.feld.schluessel == "beschaeftigte")
        self.assertFalse(beschaeftigte.bearbeitbar)

    def test_grosszuegigstes_recht_bei_mehreren_rollen(self):
        Rolle.objects.get(name="Bestandspflege").benutzer.add(self.assistenz)
        r = Rechte(self.assistenz, "unternehmen")
        self.assertIn("beschreibung", r.lesbare_schluessel())

    def test_assistenz_kann_ausgeblendetes_feld_nicht_speichern(self):
        u = Unternehmen.objects.first()
        u.beschreibung = "geheim"
        u.save()
        c = self.client_fuer(self.assistenz)
        antwort = c.get(f"/unternehmen/{u.pk}/")
        self.assertNotContains(antwort, "geheim")
        self.assertEqual(c.get(f"/unternehmen/{u.pk}/reiter/weitere/").status_code, 403)

    def test_einstellungen_nur_fuer_admins(self):
        self.assertEqual(self.client_fuer(self.bp).get("/einstellungen/").status_code, 403)
        self.assertEqual(self.client_fuer(self.admin).get("/einstellungen/").status_code, 200)

    def test_sichtbarkeitsmatrix_speichert(self):
        c = self.client_fuer(self.admin)
        assistenz = Rolle.objects.get(name="Assistenz")
        feld = FeldDefinition.objects.get(objekt="unternehmen", schluessel="website")
        daten = {}
        for r in Reiter.objects.filter(objekt="unternehmen"):
            for rolle in Rolle.objects.filter(ist_admin=False):
                daten[f"reiter_{r.pk}_{rolle.pk}"] = "1"
        daten[f"feld_{feld.pk}_{assistenz.pk}"] = FeldRecht.AUS
        c.post("/einstellungen/sichtbarkeit/unternehmen/", daten)
        self.assertEqual(FeldRecht.objects.get(feld=feld, rolle=assistenz).zugriff, FeldRecht.AUS)
        self.assertFalse(Reiter.objects.get(objekt="unternehmen", schluessel="weitere").sichtbar_fuer.exists())


class FilterTests(Basis):
    def liste(self, query, user=None):
        return self.client_fuer(user or self.admin).get("/unternehmen/?" + query).context["anzahl"]

    def test_groessenklasse_wird_berechnet(self):
        u = Unternehmen.objects.create(name="Test GmbH", beschaeftigte=60)
        self.assertEqual(u.groessenklasse, "mittel")

    def test_filter_beschaeftigte_und_wz_abschnitt(self):
        erwartet = Unternehmen.objects.filter(beschaeftigte__gte=10, wz_haupt__pfad__startswith="C/").count()
        self.assertEqual(self.liste("ma_min=10&wz=C"), erwartet)

    def _testfeld(self, schluessel, typ):
        """Eigenes Merkmal im Reiter „Weitere Angaben“ (für die Assistenz unsichtbar)."""
        FeldDefinition.objects.create(
            objekt="unternehmen", schluessel=schluessel, bezeichnung=schluessel, feldtyp=typ,
            reiter=Reiter.objects.get(objekt="unternehmen", schluessel="weitere"), filterbar=True,
        )
        for i, u in enumerate(Unternehmen.objects.order_by("pk")[:12]):
            u.zusatzfelder = {**u.zusatzfelder, schluessel: (i % 3 == 0) if typ == FeldDefinition.JANEIN else i * 200}
            u.save()

    def test_filter_zusatzfeld_ja_nein(self):
        self._testfeld("testfeld_jn", FeldDefinition.JANEIN)
        self.assertEqual(self.liste("zf_testfeld_jn=ja"), 4)

    def test_filter_zusatzfeld_zahl(self):
        self._testfeld("testfeld_zahl", FeldDefinition.ZAHL)
        self.assertEqual(self.liste("zf_testfeld_zahl_min=1000"), 7)

    def test_feste_merkmale_entfernt(self):
        schluessel = set(FeldDefinition.objects.filter(objekt="unternehmen").values_list("schluessel", flat=True))
        self.assertFalse(schluessel & {"ausbildungsbetrieb", "exportorientiert", "flaechenbedarf_m2", "foerderthemen", "interne_einschaetzung"})

    def test_filter_tags_alle(self):
        t1, t2 = Tag.objects.all()[:2]
        u = Unternehmen.objects.create(name="Doppelt getaggt GmbH")
        u.tags.add(t1, t2)
        self.assertGreaterEqual(self.liste(f"tag={t1.pk}&tag={t2.pk}&tag_modus=alle"), 1)
        self.assertGreaterEqual(
            self.liste(f"tag={t1.pk}&tag={t2.pk}"), self.liste(f"tag={t1.pk}&tag={t2.pk}&tag_modus=alle")
        )

    def test_assistenz_kann_nicht_nach_verborgenem_zusatzfeld_filtern(self):
        self._testfeld("testfeld_jn", FeldDefinition.JANEIN)
        alle = Unternehmen.objects.count()
        self.assertEqual(self.liste("zf_testfeld_jn=ja", self.assistenz), alle)

    def test_export(self):
        antwort = self.client_fuer(self.admin).get("/unternehmen/export/?wz=C")
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("spreadsheetml", antwort["Content-Type"])


class ErfassungTests(Basis):
    def test_neues_unternehmen_mit_zusatzfeld_und_dublettenwarnung(self):
        c = self.client_fuer(self.admin)
        daten = {
            "name": "Neue Testfirma GmbH",
            "status": "aktiv",
            "beschaeftigte": "12",
            "zf__umsatzklasse": "2 bis 10 Mio. €",
            "neue_tags": "Wasserstoff, Digitalisierung",
            "adresse-plz": "00101",
            "adresse-ort": "Musterstadt",
        }
        antwort = c.post("/unternehmen/neu/", daten)
        u = Unternehmen.objects.get(name="Neue Testfirma GmbH")
        self.assertRedirects(antwort, u.get_absolute_url())
        self.assertEqual(u.zusatzfelder["umsatzklasse"], "2 bis 10 Mio. €")
        # Neuer Tag wird angelegt, bestehender wiederverwendet
        self.assertEqual(sorted(t.name for t in u.tags.all()), ["Digitalisierung", "Wasserstoff"])
        self.assertEqual(Tag.objects.filter(name="Digitalisierung").count(), 1)
        self.assertEqual(u.groessenklasse, "klein")
        self.assertEqual(u.standorte.get().ort, "Musterstadt")

        daten["name"] = "Neue Testfirma"
        antwort = c.post("/unternehmen/neu/", daten)
        self.assertContains(antwort, "Mögliche Dubletten")
        daten["trotzdem"] = "1"
        c.post("/unternehmen/neu/", daten)
        self.assertEqual(Unternehmen.objects.filter(name__startswith="Neue Testfirma").count(), 2)

    def test_ansprechpartner_anlegen(self):
        u = Unternehmen.objects.first()
        c = self.client_fuer(self.bp)
        c.post(
            f"/unternehmen/{u.pk}/ansprechpartner/neu/",
            {"nachname": "Beispiel", "vorname": "Bea", "email": "bea@test.example", "z-funktion": "Vertrieb"},
        )
        self.assertTrue(Zuordnung.objects.filter(unternehmen=u, person__nachname="Beispiel", funktion="Vertrieb").exists())


class VerteilerTests(Basis):
    def test_dynamischer_verteiler_schliesst_abgemeldete_aus(self):
        v = Verteiler.objects.get(name="Newsletter Fördermittel KMU")
        aktiv, ausgeschlossen = verteiler_empfaenger(v, self.admin)
        self.assertTrue(aktiv)
        self.assertTrue(all(p.email and not p.serienmail_abgemeldet for p, _, _ in aktiv))
        abgemeldet = aktiv[0][0]
        abgemeldet.serienmail_abgemeldet = True
        abgemeldet.save()
        aktiv2, ausgeschlossen2 = verteiler_empfaenger(v, self.admin)
        self.assertNotIn(abgemeldet, [p for p, _, _ in aktiv2])
        self.assertIn(abgemeldet, [p for p, _, _, _ in ausgeschlossen2])

    def test_ergebnis_in_festen_verteiler(self):
        v = Verteiler.objects.create(name="Test fest", art=Verteiler.ART_FEST)
        self.client_fuer(self.admin).post(
            "/unternehmen/filter/in-verteiler/",
            {"verteiler": v.pk, "empfaenger": "hauptkontakte", "parameter": "wz=C"},
        )
        erwartet = Person.objects.filter(
            zuordnungen__hauptkontakt=True, zuordnungen__unternehmen__wz_haupt__pfad__startswith="C/"
        ).distinct().count()
        self.assertEqual(v.personen.count(), erwartet)


class ImportTests(Basis):
    def test_excel_import(self):
        wb = Workbook()
        ws = wb.active
        ws.append(IMPORT_SPALTEN)
        zeile = dict.fromkeys(IMPORT_SPALTEN, "")
        zeile.update({"Unternehmen": "Import AG", "WZ-Code": "28", "Beschäftigte": 300, "PLZ": "00199", "Ort": "Neuort", "Tags": "Neu; Fördermittel", "Nachname": "Import", "Vorname": "Ina"})
        ws.append([zeile[s] for s in IMPORT_SPALTEN])
        ws.append([zeile[s] for s in IMPORT_SPALTEN])  # doppelt: darf nicht zweimal angelegt werden
        puffer = BytesIO()
        wb.save(puffer)
        puffer.seek(0)
        puffer.name = "import.xlsx"
        antwort = self.client_fuer(self.admin).post("/unternehmen/import/", {"datei": puffer})
        self.assertEqual(antwort.status_code, 200)
        u = Unternehmen.objects.get(name="Import AG")
        self.assertEqual(u.wz_haupt, WZKlasse.objects.get(code="28"))
        self.assertEqual(u.groessenklasse, "gross")
        self.assertEqual(u.personen.count(), 1)
        self.assertEqual(Standort.objects.filter(unternehmen=u).count(), 1)
        self.assertEqual(set(u.tags.values_list("name", flat=True)), {"Neu", "Fördermittel"})


class SeitenTests(Basis):
    def test_alle_hauptseiten_laden(self):
        u = Unternehmen.objects.first()
        p = Person.objects.first()
        for user in (self.admin, self.bp, self.assistenz):
            c = self.client_fuer(user)
            for url in ["/unternehmen/", f"/unternehmen/{u.pk}/", "/unternehmen/personen/", f"/unternehmen/personen/{p.pk}/", "/unternehmen/verteiler/", "/unternehmen/neu/"]:
                self.assertEqual(c.get(url).status_code, 200, f"{user} {url}")

    def test_anmeldung_erforderlich(self):
        antwort = Client(HTTP_HOST="localhost").get("/unternehmen/")
        self.assertEqual(antwort.status_code, 302)
        self.assertTrue(antwort["Location"].startswith("/anmelden/"))

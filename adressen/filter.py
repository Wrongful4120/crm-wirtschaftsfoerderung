"""Filter für die Unternehmensliste.

Alle Bedingungen kommen als URL-Parameter, damit sich ein Filter als Link
teilen, speichern und als Grundlage für dynamische Verteiler nutzen lässt.
Filter auf Felder, die die angemeldete Person nicht sehen darf, werden ignoriert.
"""

from dataclasses import dataclass
from datetime import timedelta

from django.apps import apps
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone

from konfiguration.models import FeldDefinition
from konfiguration.rechte import Rechte

from .models import Tag, Unternehmen, WZKlasse


@dataclass
class AktiverFilter:
    bezeichnung: str
    wert: str
    parameter: str


def _int(wert):
    try:
        return int(str(wert).strip())
    except (TypeError, ValueError):
        return None


def _float(wert):
    try:
        return float(str(wert).replace(",", ".").strip())
    except (TypeError, ValueError):
        return None


class UnternehmensFilter:
    def __init__(self, params, user):
        self.params = params
        self.user = user
        self.rechte = Rechte(user, "unternehmen")
        self.lesbar = self.rechte.lesbare_schluessel()
        self.aktiv = []

    def darf(self, schluessel):
        return schluessel in self.lesbar

    def zusatzfelder(self):
        return [
            f.feld
            for f in self.rechte.felder()
            if f.feld.ist_zusatz and f.feld.filterbar
        ]

    # ------------------------------------------------------------------ Hilfen

    def _wz_bedingung(self, codes, neben):
        """Q für eine Liste von WZ-Codes inkl. Unterklassen (ODER-verknüpft)."""
        klassen = list(WZKlasse.objects.filter(code__in=codes))
        q = Q()
        for k in klassen:
            unter = k.pfad + "/"
            q |= Q(wz_haupt__pfad=k.pfad) | Q(wz_haupt__pfad__startswith=unter)
            if neben:
                q |= Q(wz_neben__pfad=k.pfad) | Q(wz_neben__pfad__startswith=unter)
        return klassen, q

    @staticmethod
    def _ids(q):
        """Bedingungen über mehrwertige Beziehungen als Unterabfrage, damit UND/ODER sauber bleibt."""
        return Q(pk__in=Unternehmen.objects.filter(q).values("pk"))

    def queryset(self, qs=None):
        """Wendet alle Filter an.

        Positive Bedingungen werden je nach ``verknuepfung`` mit UND (alle müssen
        zutreffen, Standard) oder ODER (mindestens eine trifft zu) verbunden.
        Ausschlüsse („nicht …“) und die Suche gelten immer zusätzlich.
        """
        p = self.params
        qs = qs if qs is not None else Unternehmen.objects.all()
        bedingungen, ausschluesse = [], []
        self.oder = p.get("verknuepfung") == "oder"

        q = p.get("q", "").strip()
        if q:
            qs = qs.filter(
                self._ids(
                    Q(name__icontains=q)
                    | Q(standorte__ort__icontains=q)
                    | Q(personen__nachname__icontains=q)
                    | Q(personen__vorname__icontains=q)
                )
            )
            self.aktiv.append(AktiverFilter("Suche", q, "q"))

        status = p.get("status", "")
        if status and self.darf("status"):
            bedingungen.append(Q(status=status))
            self.aktiv.append(
                AktiverFilter("Status", dict(Unternehmen.STATUS).get(status, status), "status")
            )

        groessen = [g for g in p.getlist("groesse") if g]
        if groessen and self.darf("groessenklasse"):
            bedingungen.append(Q(groessenklasse__in=groessen))
            namen = dict(Unternehmen.GROESSENKLASSEN)
            self.aktiv.append(
                AktiverFilter("Größe", ", ".join(namen.get(g, g).split(" (")[0] for g in groessen), "groesse")
            )

        if self.darf("beschaeftigte"):
            mn, mx = _int(p.get("ma_min")), _int(p.get("ma_max"))
            if mn is not None and mx is not None:
                bedingungen.append(Q(beschaeftigte__gte=mn, beschaeftigte__lte=mx))
                self.aktiv.append(AktiverFilter("Beschäftigte", f"{mn} bis {mx}", "ma_min"))
            elif mn is not None:
                bedingungen.append(Q(beschaeftigte__gte=mn))
                self.aktiv.append(AktiverFilter("Beschäftigte ab", str(mn), "ma_min"))
            elif mx is not None:
                bedingungen.append(Q(beschaeftigte__lte=mx))
                self.aktiv.append(AktiverFilter("Beschäftigte bis", str(mx), "ma_max"))

        if self.darf("wz_haupt"):
            codes = [c.strip() for c in p.getlist("wz") if c.strip()]
            if codes:
                klassen, bedingung = self._wz_bedingung(codes, p.get("wz_neben") == "1")
                if klassen:
                    bedingungen.append(self._ids(bedingung))
                    self.aktiv.append(
                        AktiverFilter("Branche", " oder ".join(k.code for k in klassen), "wz")
                    )
            codes = [c.strip() for c in p.getlist("wz_nicht") if c.strip()]
            if codes:
                klassen, bedingung = self._wz_bedingung(codes, p.get("wz_neben") == "1")
                if klassen:
                    ausschluesse.append(self._ids(bedingung))
                    self.aktiv.append(
                        AktiverFilter("Branche nicht", ", ".join(k.code for k in klassen), "wz_nicht")
                    )

        if self.darf("tags"):
            tag_ids = [t for t in (_int(x) for x in p.getlist("tag")) if t]
            if tag_ids:
                if p.get("tag_modus") == "alle":
                    bedingung = Q()
                    for tid in tag_ids:
                        bedingung &= self._ids(Q(tags__id=tid))
                else:
                    bedingung = self._ids(Q(tags__id__in=tag_ids))
                bedingungen.append(bedingung)
                namen = ", ".join(t.name for t in Tag.objects.filter(id__in=tag_ids))
                modus = "alle von" if p.get("tag_modus") == "alle" else "eines von"
                self.aktiv.append(AktiverFilter(f"Tags ({modus})", namen, "tag"))
            tag_nicht = [t for t in (_int(x) for x in p.getlist("tag_nicht")) if t]
            if tag_nicht:
                ausschluesse.append(self._ids(Q(tags__id__in=tag_nicht)))
                namen = ", ".join(t.name for t in Tag.objects.filter(id__in=tag_nicht))
                self.aktiv.append(AktiverFilter("Tag nicht", namen, "tag_nicht"))

        for feld, param, text in (
            ("ort", "ort", "Ort"),
            ("ortsteil", "ortsteil", "Ortsteil/Gewerbegebiet"),
        ):
            wert = p.get(param, "").strip()
            if wert:
                bedingungen.append(self._ids(Q(**{f"standorte__{feld}__icontains": wert})))
                self.aktiv.append(AktiverFilter(text, wert, param))
        ort_nicht = p.get("ort_nicht", "").strip()
        if ort_nicht:
            ausschluesse.append(
                self._ids(Q(standorte__ort__icontains=ort_nicht) | Q(standorte__ortsteil__icontains=ort_nicht))
            )
            self.aktiv.append(AktiverFilter("Ort/Ortsteil nicht", ort_nicht, "ort_nicht"))
        plz = p.get("plz", "").strip()
        if plz:
            bedingungen.append(self._ids(Q(standorte__plz__startswith=plz)))
            self.aktiv.append(AktiverFilter("PLZ beginnt mit", plz, "plz"))

        betreuer = _int(p.get("betreuer"))
        if betreuer and self.darf("betreuer"):
            bedingungen.append(Q(betreuer_id=betreuer))
            person = get_user_model().objects.filter(pk=betreuer).first()
            name = (person.get_full_name() or person.username) if person else str(betreuer)
            self.aktiv.append(AktiverFilter("Betreuer/in", name, "betreuer"))

        monate = _int(p.get("ohne_kontakt"))
        if monate:
            Kontakt = apps.get_model("kontakte", "Kontakt")
            persoenlich = Kontakt.objects.exclude(art="serienmail")
            if monate >= 999:
                bedingungen.append(~Q(pk__in=persoenlich.exclude(unternehmen=None).values("unternehmen_id")))
                text = "noch nie"
            else:
                grenze = timezone.now() - timedelta(days=round(monate * 30.4))
                kuerzlich = persoenlich.filter(zeitpunkt__gte=grenze).exclude(unternehmen=None)
                bedingungen.append(~Q(pk__in=kuerzlich.values("unternehmen_id")))
                text = f"seit {monate} Monaten"
            self.aktiv.append(AktiverFilter("Keine persönliche Aktivität", text, "ohne_kontakt"))

        for feld in self.zusatzfelder():
            bedingungen.extend(self._zusatzfeld_filter(feld))

        if bedingungen:
            gesamt = bedingungen[0]
            for b in bedingungen[1:]:
                gesamt = (gesamt | b) if self.oder else (gesamt & b)
            qs = qs.filter(gesamt)
        for a in ausschluesse:
            qs = qs.exclude(a)
        self.anzahl_bedingungen = len(bedingungen)
        return qs.distinct()

    def _zusatzfeld_filter(self, feld):
        p = self.params
        key = f"zf_{feld.schluessel}"
        pfad = f"zusatzfelder__{feld.schluessel}"
        ergebnis = []
        if feld.feldtyp == FeldDefinition.ZAHL:
            mn, mx = _float(p.get(f"{key}_min")), _float(p.get(f"{key}_max"))
            if mn is not None:
                ergebnis.append(Q(**{f"{pfad}__gte": mn}))
                self.aktiv.append(AktiverFilter(f"{feld.bezeichnung} ab", f"{mn:g}", f"{key}_min"))
            if mx is not None:
                ergebnis.append(Q(**{f"{pfad}__lte": mx}))
                self.aktiv.append(AktiverFilter(f"{feld.bezeichnung} bis", f"{mx:g}", f"{key}_max"))
            if len(ergebnis) == 2:
                ergebnis = [ergebnis[0] & ergebnis[1]]
            return ergebnis
        wert = p.get(key, "").strip()
        if not wert:
            return ergebnis
        if feld.feldtyp == FeldDefinition.JANEIN:
            ergebnis.append(Q(**{pfad: wert == "ja"}))
            self.aktiv.append(AktiverFilter(feld.bezeichnung, "ja" if wert == "ja" else "nein", key))
        elif feld.feldtyp == FeldDefinition.AUSWAHL:
            ergebnis.append(Q(**{pfad: wert}))
            self.aktiv.append(AktiverFilter(feld.bezeichnung, wert, key))
        else:
            ergebnis.append(Q(**{f"{pfad}__icontains": wert}))
            self.aktiv.append(AktiverFilter(feld.bezeichnung, wert, key))
        return ergebnis

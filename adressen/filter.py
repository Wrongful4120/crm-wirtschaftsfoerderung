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

    def queryset(self, qs=None):
        p = self.params
        qs = qs if qs is not None else Unternehmen.objects.all()

        q = p.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(name__icontains=q)
                | Q(standorte__ort__icontains=q)
                | Q(personen__nachname__icontains=q)
            )
            self.aktiv.append(AktiverFilter("Suche", q, "q"))

        status = p.get("status", "")
        if status and self.darf("status"):
            qs = qs.filter(status=status)
            self.aktiv.append(
                AktiverFilter("Status", dict(Unternehmen.STATUS).get(status, status), "status")
            )

        groessen = [g for g in p.getlist("groesse") if g]
        if groessen and self.darf("groessenklasse"):
            qs = qs.filter(groessenklasse__in=groessen)
            namen = dict(Unternehmen.GROESSENKLASSEN)
            self.aktiv.append(
                AktiverFilter("Größe", ", ".join(namen.get(g, g).split(" (")[0] for g in groessen), "groesse")
            )

        if self.darf("beschaeftigte"):
            mn, mx = _int(p.get("ma_min")), _int(p.get("ma_max"))
            if mn is not None:
                qs = qs.filter(beschaeftigte__gte=mn)
                self.aktiv.append(AktiverFilter("Beschäftigte ab", str(mn), "ma_min"))
            if mx is not None:
                qs = qs.filter(beschaeftigte__lte=mx)
                self.aktiv.append(AktiverFilter("Beschäftigte bis", str(mx), "ma_max"))

        wz = p.get("wz", "").strip()
        if wz and self.darf("wz_haupt"):
            klasse = WZKlasse.objects.filter(code=wz).first()
            if klasse:
                unter = klasse.pfad + "/"
                bedingung = Q(wz_haupt__pfad=klasse.pfad) | Q(wz_haupt__pfad__startswith=unter)
                if p.get("wz_neben") == "1":
                    bedingung |= Q(wz_neben__pfad=klasse.pfad) | Q(wz_neben__pfad__startswith=unter)
                qs = qs.filter(bedingung)
                self.aktiv.append(AktiverFilter("Branche", str(klasse), "wz"))

        tag_ids = [t for t in (_int(x) for x in p.getlist("tag")) if t]
        if tag_ids and self.darf("tags"):
            if p.get("tag_modus") == "alle":
                for tid in tag_ids:
                    qs = qs.filter(tags__id=tid)
            else:
                qs = qs.filter(tags__id__in=tag_ids)
            namen = ", ".join(t.name for t in Tag.objects.filter(id__in=tag_ids))
            modus = "alle von" if p.get("tag_modus") == "alle" else "eines von"
            self.aktiv.append(AktiverFilter(f"Tags ({modus})", namen, "tag"))

        for feld, param in (("ort", "ort"), ("ortsteil", "ortsteil")):
            wert = p.get(param, "").strip()
            if wert:
                qs = qs.filter(**{f"standorte__{feld}__icontains": wert})
                self.aktiv.append(
                    AktiverFilter("Ort" if feld == "ort" else "Ortsteil/Gewerbegebiet", wert, param)
                )
        plz = p.get("plz", "").strip()
        if plz:
            qs = qs.filter(standorte__plz__startswith=plz)
            self.aktiv.append(AktiverFilter("PLZ beginnt mit", plz, "plz"))

        betreuer = _int(p.get("betreuer"))
        if betreuer and self.darf("betreuer"):
            qs = qs.filter(betreuer_id=betreuer)
            person = get_user_model().objects.filter(pk=betreuer).first()
            name = (person.get_full_name() or person.username) if person else str(betreuer)
            self.aktiv.append(AktiverFilter("Betreuer/in", name, "betreuer"))

        monate = _int(p.get("ohne_kontakt"))
        if monate:
            Kontakt = apps.get_model("kontakte", "Kontakt")
            grenze = timezone.now() - timedelta(days=round(monate * 30.4))
            kuerzlich = Kontakt.objects.filter(zeitpunkt__gte=grenze).exclude(art="serienmail")
            qs = qs.exclude(pk__in=kuerzlich.values("unternehmen_id"))
            text = "noch nie" if monate >= 999 else f"seit {monate} Monaten"
            if monate >= 999:
                qs = qs.exclude(pk__in=Kontakt.objects.exclude(art="serienmail").values("unternehmen_id"))
            self.aktiv.append(AktiverFilter("Kein persönlicher Kontakt", text, "ohne_kontakt"))

        for feld in self.zusatzfelder():
            qs = self._zusatzfeld_filter(qs, feld)

        return qs.distinct()

    def _zusatzfeld_filter(self, qs, feld):
        p = self.params
        key = f"zf_{feld.schluessel}"
        pfad = f"zusatzfelder__{feld.schluessel}"
        if feld.feldtyp == FeldDefinition.ZAHL:
            mn, mx = _float(p.get(f"{key}_min")), _float(p.get(f"{key}_max"))
            if mn is not None:
                qs = qs.filter(**{f"{pfad}__gte": mn})
                self.aktiv.append(AktiverFilter(f"{feld.bezeichnung} ab", f"{mn:g}", f"{key}_min"))
            if mx is not None:
                qs = qs.filter(**{f"{pfad}__lte": mx})
                self.aktiv.append(AktiverFilter(f"{feld.bezeichnung} bis", f"{mx:g}", f"{key}_max"))
            return qs
        wert = p.get(key, "").strip()
        if not wert:
            return qs
        if feld.feldtyp == FeldDefinition.JANEIN:
            qs = qs.filter(**{pfad: wert == "ja"})
            self.aktiv.append(AktiverFilter(feld.bezeichnung, "ja" if wert == "ja" else "nein", key))
        elif feld.feldtyp == FeldDefinition.AUSWAHL:
            qs = qs.filter(**{pfad: wert})
            self.aktiv.append(AktiverFilter(feld.bezeichnung, wert, key))
        else:
            qs = qs.filter(**{f"{pfad}__icontains": wert})
            self.aktiv.append(AktiverFilter(feld.bezeichnung, wert, key))
        return qs

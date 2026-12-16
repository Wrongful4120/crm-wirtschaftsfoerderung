"""Hilfsfunktionen: Werte anzeigen, Verteiler auflösen, Excel-Export und -Import."""

import datetime
from io import BytesIO

from django.http import QueryDict
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

from konfiguration.models import FeldDefinition

from .models import Person, Standort, Tag, Unternehmen, Verteiler, WZKlasse, Zuordnung


# --------------------------------------------------------------------------- Anzeige


def anzeige_wert(obj, feld: FeldDefinition):
    """Liefert den Wert eines Feldes als Text (oder Liste bei Tags)."""
    if feld.ist_zusatz:
        wert = (obj.zusatzfelder or {}).get(feld.schluessel)
        if wert is None or wert == "":
            return ""
        if feld.feldtyp == FeldDefinition.JANEIN:
            return "Ja" if wert else "Nein"
        if feld.feldtyp == FeldDefinition.DATUM:
            try:
                return datetime.date.fromisoformat(wert).strftime("%d.%m.%Y")
            except ValueError:
                return wert
        if feld.feldtyp == FeldDefinition.ZAHL:
            return f"{wert:,}".replace(",", ".") if isinstance(wert, int) else str(wert).replace(".", ",")
        if isinstance(wert, list):
            return ", ".join(wert)
        return str(wert)

    name = feld.schluessel
    if not hasattr(obj, name):
        return ""
    modellfeld = obj._meta.get_field(name)
    if modellfeld.many_to_many:
        return list(getattr(obj, name).all())
    if getattr(modellfeld, "choices", None):
        return getattr(obj, f"get_{name}_display")()
    wert = getattr(obj, name)
    if wert is None or wert == "":
        return ""
    if isinstance(wert, bool):
        return "Ja" if wert else "Nein"
    if isinstance(wert, datetime.date):
        return wert.strftime("%d.%m.%Y")
    if name == "betreuer":
        return wert.get_full_name() or wert.username
    if name == "beschaeftigte":
        return f"{wert:,}".replace(",", ".")
    return str(wert)


# --------------------------------------------------------------------------- Verteiler


def verteiler_empfaenger(verteiler: Verteiler, user):
    """Gibt (Person, Unternehmen oder None, Funktion) zurück, ohne Abgemeldete und ohne Mail."""
    from .filter import UnternehmensFilter

    if verteiler.art == Verteiler.ART_FEST:
        zeilen = []
        for person in verteiler.personen.prefetch_related("zuordnungen__unternehmen"):
            zuordnung = next(iter(person.zuordnungen.all()), None)
            zeilen.append(
                (person, zuordnung.unternehmen if zuordnung else None, zuordnung.funktion if zuordnung else "")
            )
    else:
        if not verteiler.filter:
            return [], []
        params = QueryDict(verteiler.filter.parameter)
        unternehmen = UnternehmensFilter(params, user).queryset()
        zuordnungen = Zuordnung.objects.filter(unternehmen__in=unternehmen).select_related(
            "person", "unternehmen"
        )
        if verteiler.empfaenger == "hauptkontakte":
            zuordnungen = zuordnungen.filter(hauptkontakt=True)
        if verteiler.funktion_enthaelt:
            zuordnungen = zuordnungen.filter(funktion__icontains=verteiler.funktion_enthaelt)
        zeilen = [(z.person, z.unternehmen, z.funktion) for z in zuordnungen]

    gesehen, aktiv, ausgeschlossen = set(), [], []
    for person, unternehmen, funktion in zeilen:
        if person.pk in gesehen:
            continue
        gesehen.add(person.pk)
        if person.serienmail_abgemeldet:
            ausgeschlossen.append((person, unternehmen, funktion, "abgemeldet"))
        elif not person.email:
            ausgeschlossen.append((person, unternehmen, funktion, "keine E-Mail"))
        else:
            aktiv.append((person, unternehmen, funktion))
    aktiv.sort(key=lambda z: (z[0].nachname, z[0].vorname))
    return aktiv, ausgeschlossen


# --------------------------------------------------------------------------- Excel


def _arbeitsmappe(titel, kopf, zeilen):
    wb = Workbook()
    ws = wb.active
    ws.title = titel[:31]
    ws.append(kopf)
    for zelle in ws[1]:
        zelle.font = Font(bold=True)
    for zeile in zeilen:
        ws.append(zeile)
    for spalte in ws.columns:
        breite = max(len(str(c.value or "")) for c in spalte[:200])
        ws.column_dimensions[spalte[0].column_letter].width = min(max(10, breite + 2), 60)
    ws.freeze_panes = "A2"
    puffer = BytesIO()
    wb.save(puffer)
    return puffer.getvalue()


def _als_text(wert):
    if isinstance(wert, list):
        return ", ".join(t.name if isinstance(t, Tag) else str(t) for t in wert)
    return wert


def unternehmen_export(queryset, felder):
    kopf = [f.bezeichnung for f in felder] + ["Straße", "Hausnr.", "PLZ", "Ort", "Ortsteil / Gewerbegebiet"]
    zeilen = []
    for u in queryset.prefetch_related("standorte", "tags", "wz_neben").select_related("wz_haupt", "betreuer"):
        s = u.hauptstandort
        zeilen.append(
            [_als_text(anzeige_wert(u, f)) for f in felder]
            + ([s.strasse, s.hausnummer, s.plz, s.ort, s.ortsteil] if s else ["", "", "", "", ""])
        )
    return _arbeitsmappe("Unternehmen", kopf, zeilen)


def verteiler_export(aktiv):
    kopf = ["Anrede", "Titel", "Vorname", "Nachname", "E-Mail", "Unternehmen", "Funktion", "Briefanrede"]
    zeilen = [
        [p.get_anrede_display(), p.titel, p.vorname, p.nachname, p.email, str(u or ""), f, p.briefanrede]
        for p, u, f in aktiv
    ]
    return _arbeitsmappe("Empfänger", kopf, zeilen)


IMPORT_SPALTEN = [
    "Unternehmen",
    "Rechtsform",
    "WZ-Code",
    "Beschäftigte",
    "Website",
    "E-Mail",
    "Telefon",
    "Straße",
    "Hausnr.",
    "PLZ",
    "Ort",
    "Ortsteil / Gewerbegebiet",
    "Tags",
    "Anrede",
    "Vorname",
    "Nachname",
    "Funktion",
    "E-Mail Person",
    "Telefon Person",
]


def import_vorlage():
    beispiel = [
        "Musterfirma Beispiel GmbH",
        "GmbH",
        "28",
        42,
        "https://www.beispiel.example",
        "info@beispiel.example",
        "01234 5678-0",
        "Industriestraße",
        "12",
        "12345",
        "Musterstadt",
        "Gewerbegebiet Nord",
        "Netzwerk Industrie; Ausbildungsbetrieb",
        "Frau",
        "Erika",
        "Musterfrau",
        "Geschäftsführung",
        "e.musterfrau@beispiel.example",
        "01234 5678-10",
    ]
    return _arbeitsmappe("Import", IMPORT_SPALTEN, [beispiel])


def importiere_excel(datei, nur_pruefen=False):
    """Liest eine Excel-Datei im Format der Vorlage ein.

    Ein Unternehmen gilt als vorhanden, wenn Name und PLZ übereinstimmen; dann
    werden nur fehlende Ansprechpartner ergänzt. Gibt eine Zusammenfassung zurück.
    """
    wb = load_workbook(datei, read_only=True, data_only=True)
    ws = wb.active
    zeilen = ws.iter_rows(values_only=True)
    kopf = [str(k or "").strip() for k in next(zeilen, [])]
    fehlend = [s for s in ("Unternehmen",) if s not in kopf]
    if fehlend:
        return {"fehler": [f"Spalte fehlt: {s}" for s in fehlend], "neu": 0, "vorhanden": 0, "personen": 0}

    rechtsformen = {label.lower(): key for key, label in Unternehmen.RECHTSFORMEN if key}
    anreden = {"frau": "frau", "herr": "herr"}
    ergebnis = {"fehler": [], "neu": 0, "vorhanden": 0, "personen": 0}

    for nr, werte in enumerate(zeilen, start=2):
        z = {k: (str(v).strip() if v is not None else "") for k, v in zip(kopf, werte)}
        name = z.get("Unternehmen", "")
        if not name:
            continue
        plz = z.get("PLZ", "")
        u = Unternehmen.objects.filter(name__iexact=name, standorte__plz=plz).first() if plz else None
        if u:
            ergebnis["vorhanden"] += 1
        else:
            ergebnis["neu"] += 1
            if nur_pruefen:
                continue
            ma = z.get("Beschäftigte", "").replace(".", "")
            u = Unternehmen(
                name=name,
                rechtsform=rechtsformen.get(z.get("Rechtsform", "").lower(), ""),
                website=z.get("Website", ""),
                email=z.get("E-Mail", ""),
                telefon=z.get("Telefon", ""),
                beschaeftigte=int(float(ma)) if ma.replace(",", "").isdigit() else None,
                datenquelle="Excel-Import",
            )
            code = z.get("WZ-Code", "")
            if code:
                u.wz_haupt = WZKlasse.objects.filter(code=code).first()
                if not u.wz_haupt:
                    ergebnis["fehler"].append(f"Zeile {nr}: WZ-Code {code} unbekannt, übersprungen")
            u.save()
            Standort.objects.create(
                unternehmen=u,
                strasse=z.get("Straße", ""),
                hausnummer=z.get("Hausnr.", ""),
                plz=plz,
                ort=z.get("Ort", ""),
                ortsteil=z.get("Ortsteil / Gewerbegebiet", ""),
            )
            for tagname in [t.strip() for t in z.get("Tags", "").replace(",", ";").split(";") if t.strip()]:
                tag = Tag.objects.filter(name__iexact=tagname).first() or Tag.objects.create(name=tagname)
                u.tags.add(tag)
        nachname = z.get("Nachname", "")
        if nachname and not nur_pruefen:
            email = z.get("E-Mail Person", "")
            vorhanden = u.personen.filter(nachname__iexact=nachname, vorname__iexact=z.get("Vorname", ""))
            if not vorhanden.exists():
                person = Person.objects.create(
                    anrede=anreden.get(z.get("Anrede", "").lower(), ""),
                    vorname=z.get("Vorname", ""),
                    nachname=nachname,
                    email=email,
                    telefon=z.get("Telefon Person", ""),
                )
                Zuordnung.objects.create(
                    person=person,
                    unternehmen=u,
                    funktion=z.get("Funktion", ""),
                    hauptkontakt=not u.zuordnungen.filter(hauptkontakt=True).exists(),
                )
                ergebnis["personen"] += 1
    return ergebnis


# --------------------------------------------------------------------------- Änderungsverlauf


def verlauf_eintraege(history_qs, anzahl=30):
    """Macht aus den Verlaufsdatensätzen lesbare Zeilen: wer hat wann welche Felder geändert."""
    eintraege = []
    for h in history_qs.select_related("history_user")[:anzahl]:
        if h.history_type == "+":
            text = "angelegt"
        elif h.history_type == "-":
            text = "gelöscht"
        else:
            text = "geändert"
            vorher = h.prev_record
            if vorher is not None:
                namen = []
                for feld in h.diff_against(vorher).changed_fields:
                    if feld == "zusatzfelder":
                        namen.append("Zusatzfelder")
                        continue
                    try:
                        namen.append(str(h.instance._meta.get_field(feld).verbose_name))
                    except Exception:  # noqa: BLE001
                        namen.append(feld)
                if namen:
                    text = "geändert: " + ", ".join(namen)
        eintraege.append({"datum": h.history_date, "benutzer": h.history_user, "text": text})
    return eintraege

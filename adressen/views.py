from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, Max, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from konfiguration.rechte import Rechte, ist_admin

from . import dienste
from .filter import UnternehmensFilter
from .forms import (
    ErstStandortFormular,
    FilterSpeichernFormular,
    ImportFormular,
    InVerteilerFormular,
    PersonVerknuepfenFormular,
    SerienmailAuswahlFormular,
    StandortFormular,
    VerteilerFormular,
    ZuordnungFormular,
    baue_formular_klasse,
)
from .models import (
    GespeicherterFilter,
    ListenAnsicht,
    Person,
    Standort,
    Tag,
    TagGruppe,
    Unternehmen,
    Verteiler,
    WZKlasse,
    Zuordnung,
)

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _datei(inhalt, name):
    antwort = HttpResponse(inhalt, content_type=XLSX)
    antwort["Content-Disposition"] = f'attachment; filename="{name}"'
    return antwort


def _nur_admin(request):
    if not ist_admin(request.user):
        raise PermissionDenied("Nur für die Administration.")


def _darf_bearbeiten(rechte):
    return any(r.bearbeitbar for r in rechte.reiter())


# =========================================================================== Unternehmen

SORTIERUNG = {
    "name": "name",
    "-name": "-name",
    "ma": "beschaeftigte",
    "-ma": "-beschaeftigte",
    "neu": "-erstellt_am",
    "kontakt": F("letzter_kontakt").asc(nulls_first=True),
    "-kontakt": F("letzter_kontakt").desc(nulls_last=True),
}

LISTEN_SPALTEN = ["_ort", "wz_haupt", "beschaeftigte", "groessenklasse", "tags", "_kontakt", "_serienmail"]
# Spalten, die nicht direkt aus einem Feld kommen
SONDER_SPALTEN = {
    "_ort": "Ort",
    "_kontakt": "Letzte Aktivität",
    "_serienmail": "Letzte Serienmail",
}


def _verfuegbare_spalten(rechte):
    """Alle Spalten, die die Person sehen darf: (schluessel, bezeichnung, Feld oder None)."""
    spalten = [("_ort", SONDER_SPALTEN["_ort"], None)]
    for fz in rechte.felder():
        if fz.feld.schluessel != "name":
            spalten.append((fz.feld.schluessel, fz.feld.bezeichnung, fz.feld))
    spalten += [("_kontakt", SONDER_SPALTEN["_kontakt"], None), ("_serienmail", SONDER_SPALTEN["_serienmail"], None)]
    return spalten


def _gewaehlte_spalten(user):
    eigene = ListenAnsicht.objects.filter(user=user).first()
    if eigene and eigene.spalten:
        return eigene.spalten, True
    standard = ListenAnsicht.objects.filter(user__isnull=True).first()
    if standard and standard.spalten:
        return standard.spalten, False
    return LISTEN_SPALTEN, False


def _kurz(wert, feld):
    """Kürzere Darstellung für die Tabellenansicht."""
    if isinstance(wert, str):
        if feld.schluessel == "groessenklasse":
            return wert.split(" (")[0].replace(" Unternehmen", "").replace("unternehmen", "")
        if len(wert) > 48:
            return wert[:46] + "…"
    return wert



def unternehmen_liste(request):
    flt = UnternehmensFilter(request.GET, request.user)
    qs = (
        flt.queryset()
        .select_related("wz_haupt")
        .prefetch_related("standorte", "tags")
        .annotate(
            letzter_kontakt=Max("kontakte__zeitpunkt", filter=~Q(kontakte__art="serienmail")),
            letzte_serienmail=Max("kontakte__zeitpunkt", filter=Q(kontakte__art="serienmail")),
        )
    )
    sortierung = request.GET.get("sort", "name")
    qs = qs.order_by(SORTIERUNG.get(sortierung, "name"), "name")

    seite = Paginator(qs, 50).get_page(request.GET.get("seite"))
    verfuegbar = _verfuegbare_spalten(flt.rechte)
    gewaehlt, eigene_spalten = _gewaehlte_spalten(request.user)
    nach_schluessel = {k: (k, b, f) for k, b, f in verfuegbar}
    spalten = [nach_schluessel[k] for k in gewaehlt if k in nach_schluessel]
    zeilen = []
    for u in seite.object_list:
        zellen = []
        for k, _, f in spalten:
            if f is None:
                zellen.append({"art": k[1:], "wert": None})
            else:
                zellen.append({"art": "feld", "wert": _kurz(dienste.anzeige_wert(u, f), f)})
        zeilen.append({"u": u, "zellen": zellen})

    parameter_ohne_seite = request.GET.copy()
    parameter_ohne_seite.pop("seite", None)
    parameter_ohne_sort = parameter_ohne_seite.copy()
    parameter_ohne_sort.pop("sort", None)

    aktive = []
    for a in flt.aktiv:
        rest = parameter_ohne_seite.copy()
        rest.pop(a.parameter, None)
        if a.parameter == "tag":
            rest.pop("tag_modus", None)
        if a.parameter == "ma_min":
            rest.pop("ma_max", None)
        aktive.append({"filter": a, "entfernen": rest.urlencode()})

    kontext = {
        "seite": seite,
        "zeilen": zeilen,
        "spalten": [{"schluessel": k, "bezeichnung": b} for k, b, _ in spalten],
        "verfuegbare_spalten": [{"schluessel": k, "bezeichnung": b, "an": k in gewaehlt} for k, b, _ in verfuegbar],
        "eigene_spalten": eigene_spalten,
        "anzahl": seite.paginator.count,
        "oder": request.GET.get("verknuepfung") == "oder",
        "gewaehlte_wz": request.GET.getlist("wz"),
        "gewaehlte_wz_nicht": request.GET.getlist("wz_nicht"),
        "gewaehlte_tag_nicht": request.GET.getlist("tag_nicht"),
        "aktive": aktive,
        "parameter": parameter_ohne_seite.urlencode(),
        "parameter_ohne_sort": parameter_ohne_sort.urlencode(),
        "sort": sortierung,
        "flt": flt,
        "p": request.GET,
        "groessen": Unternehmen.GROESSENKLASSEN,
        "status_liste": Unternehmen.STATUS,
        "tag_gruppen": TagGruppe.objects.prefetch_related("tags"),
        "tags_ohne_gruppe": Tag.objects.filter(gruppe__isnull=True),
        "gewaehlte_tags": request.GET.getlist("tag"),
        "gewaehlte_groessen": request.GET.getlist("groesse"),
        "wz_liste": WZKlasse.objects.filter(ebene__in=["abschnitt", "abteilung", "gruppe"]).order_by("pfad"),
        "serienmail_formular": SerienmailAuswahlFormular(),
        "betreuer_liste": get_user_model().objects.filter(betreute_unternehmen__isnull=False).distinct(),
        "zusatzfelder": flt.zusatzfelder(),
        "gespeicherte_filter": GespeicherterFilter.objects.filter(
            Q(besitzer=request.user) | Q(fuer_alle=True)
        ),
        "filter_formular": FilterSpeichernFormular(),
        "verteiler_formular": InVerteilerFormular(),
        "darf_anlegen": _darf_bearbeiten(flt.rechte),
        "kontakt_optionen": [("6", "seit 6 Monaten"), ("12", "seit 12 Monaten"), ("24", "seit 2 Jahren"), ("999", "noch nie")],
    }
    return render(request, "adressen/unternehmen_liste.html", kontext)


def vorschlaege(request):
    """Suchvorschläge beim Tippen: passende Unternehmen und Personen aus dem Bestand."""
    q = request.GET.get("q", "").strip()
    unternehmen, personen = [], []
    if len(q) >= 2:
        unternehmen = list(
            Unternehmen.objects.filter(name__icontains=q).prefetch_related("standorte").order_by("name")[:8]
        )
        treffer = (
            Person.objects.filter(
                Q(nachname__icontains=q) | Q(vorname__icontains=q) | (Q(email__icontains=q) if "@" in q else Q(pk=None))
            )
            .prefetch_related("zuordnungen__unternehmen")
            .order_by("nachname", "vorname")[:8]
        )
        for p in treffer:
            z = next(iter(p.zuordnungen.all()), None)
            personen.append({"person": p, "firma": z.unternehmen if z else None})
    return render(
        request,
        "adressen/_vorschlaege.html",
        {"q": q, "unternehmen": unternehmen, "personen": personen, "ziel": request.GET.get("ziel", "navigation")},
    )


def unternehmen_export(request):
    flt = UnternehmensFilter(request.GET, request.user)
    felder = [f.feld for f in flt.rechte.felder()]
    return _datei(dienste.unternehmen_export(flt.queryset().order_by("name"), felder), "unternehmen.xlsx")


def _kontakt_uebersicht(rechte, kontakte, unternehmen=None):
    """Kennzahlen zu den Aktivitäten, nur wenn der Reiter für die Rolle sichtbar ist."""
    if not rechte.reiter_typ_sichtbar("kontakte"):
        return None
    from kontakte.dienste import uebersicht

    ergebnis = uebersicht(kontakte)
    if unternehmen is not None:
        ergebnis["offene_aufgaben"] = unternehmen.aufgaben.filter(erledigt=False).select_related("zugewiesen_an")
        ergebnis["unternehmen"] = unternehmen
    return ergebnis


def _reiter_mit_werten(obj, rechte):
    ergebnis = []
    for rz in rechte.reiter():
        ergebnis.append(
            {
                "rz": rz,
                "felder": [
                    {"feld": f.feld, "wert": dienste.anzeige_wert(obj, f.feld), "bearbeitbar": f.bearbeitbar}
                    for f in rz.felder
                ],
            }
        )
    return ergebnis


def unternehmen_detail(request, pk):
    u = get_object_or_404(
        Unternehmen.objects.select_related("wz_haupt", "betreuer").prefetch_related("tags", "wz_neben"),
        pk=pk,
    )
    rechte = Rechte(request.user, "unternehmen")
    reiter = _reiter_mit_werten(u, rechte)
    if not reiter:
        raise PermissionDenied
    aktiv = request.GET.get("reiter") or reiter[0]["rz"].reiter.schluessel
    kontext = {
        "u": u,
        "ku": _kontakt_uebersicht(rechte, u.kontakte.all(), u),
        "reiter": reiter,
        "aktiv": aktiv,
        "standorte": u.standorte.all(),
        "zuordnungen": u.zuordnungen.select_related("person"),
        "verlauf": dienste.verlauf_eintraege(u.history.all()),
        "darf_bearbeiten": _darf_bearbeiten(rechte),
        "ist_admin_user": rechte.admin,
    }
    return render(request, "adressen/unternehmen_detail.html", kontext)


def _aehnliche(name, plz):
    kern = name.lower()
    for endung in (" gmbh & co. kg", " gmbh", " ag", " kg", " e.k.", " ug (haftungsbeschränkt)", " ohg", " eg"):
        if kern.endswith(endung):
            kern = kern[: -len(endung)]
    kern = kern.strip()
    if len(kern) < 3:
        return Unternehmen.objects.none()
    bedingung = Q(name__icontains=kern)
    if plz:
        bedingung |= Q(name__icontains=kern.split()[0], standorte__plz=plz)
    return Unternehmen.objects.filter(bedingung).distinct()[:10]


def unternehmen_neu(request):
    rechte = Rechte(request.user, "unternehmen")
    if not _darf_bearbeiten(rechte):
        raise PermissionDenied
    Formular = baue_formular_klasse(Unternehmen, rechte.felder())
    form = Formular(request.POST or None)
    adresse = ErstStandortFormular(request.POST or None, prefix="adresse")
    dubletten = None
    if request.method == "POST" and form.is_valid() and adresse.is_valid():
        if not request.POST.get("trotzdem"):
            dubletten = _aehnliche(form.cleaned_data.get("name", ""), adresse.cleaned_data.get("plz", ""))
        if not dubletten:
            with transaction.atomic():
                u = form.save()
                standort = adresse.save(commit=False)
                standort.unternehmen = u
                if any([standort.strasse, standort.plz, standort.ort]):
                    standort.save()
            messages.success(request, f"„{u.name}“ wurde angelegt.")
            return redirect(u)
    return render(
        request,
        "adressen/unternehmen_neu.html",
        {"form": form, "adresse": adresse, "dubletten": dubletten},
    )


def unternehmen_reiter_bearbeiten(request, pk, schluessel):
    u = get_object_or_404(Unternehmen, pk=pk)
    rechte = Rechte(request.user, "unternehmen")
    rz = next((r for r in rechte.reiter() if r.reiter.schluessel == schluessel), None)
    if rz is None or not rz.bearbeitbar:
        raise PermissionDenied
    Formular = baue_formular_klasse(Unternehmen, rz.felder)
    form = Formular(request.POST or None, instance=u)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"{rz.reiter.name} gespeichert.")
        return redirect(f"{u.get_absolute_url()}?reiter={schluessel}")
    return render(
        request,
        "adressen/formular.html",
        {"form": form, "titel": f"{u.name}: {rz.reiter.name} bearbeiten", "zurueck": f"{u.get_absolute_url()}?reiter={schluessel}"},
    )


def unternehmen_loeschen(request, pk):
    _nur_admin(request)
    u = get_object_or_404(Unternehmen, pk=pk)
    if request.method == "POST":
        name = u.name
        u.delete()
        messages.success(request, f"„{name}“ wurde gelöscht.")
        return redirect("adressen:unternehmen_liste")
    return render(request, "adressen/loeschen.html", {"objekt": u, "zurueck": u.get_absolute_url()})


# =========================================================================== Standorte


def standort_bearbeiten(request, pk, standort_pk=None):
    u = get_object_or_404(Unternehmen, pk=pk)
    if not _darf_bearbeiten(Rechte(request.user, "unternehmen")):
        raise PermissionDenied
    standort = get_object_or_404(Standort, pk=standort_pk, unternehmen=u) if standort_pk else Standort(unternehmen=u)
    form = StandortFormular(request.POST or None, instance=standort)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Standort gespeichert.")
        return redirect(f"{u.get_absolute_url()}?reiter=standorte")
    return render(
        request,
        "adressen/formular.html",
        {"form": form, "titel": f"{u.name}: Standort", "zurueck": f"{u.get_absolute_url()}?reiter=standorte"},
    )


@require_POST
def standort_loeschen(request, pk, standort_pk):
    if not _darf_bearbeiten(Rechte(request.user, "unternehmen")):
        raise PermissionDenied
    standort = get_object_or_404(Standort, pk=standort_pk, unternehmen_id=pk)
    standort.delete()
    messages.success(request, "Standort entfernt.")
    return redirect(f"{reverse('adressen:unternehmen_detail', args=[pk])}?reiter=standorte")


# =========================================================================== Ansprechpartner


def ansprechpartner_neu(request, pk):
    u = get_object_or_404(Unternehmen, pk=pk)
    rechte = Rechte(request.user, "person")
    if not _darf_bearbeiten(rechte):
        raise PermissionDenied
    Formular = baue_formular_klasse(Person, rechte.felder())
    form = Formular(request.POST or None)
    zuordnung = ZuordnungFormular(request.POST or None, prefix="z")
    verknuepfen = PersonVerknuepfenFormular(prefix="v")
    if request.method == "POST" and form.is_valid() and zuordnung.is_valid():
        with transaction.atomic():
            person = form.save()
            z = zuordnung.save(commit=False)
            z.person, z.unternehmen = person, u
            z.save()
        messages.success(request, f"{person} wurde angelegt.")
        return redirect(f"{u.get_absolute_url()}?reiter=ansprechpartner")
    return render(
        request,
        "adressen/ansprechpartner_neu.html",
        {"u": u, "form": form, "zuordnung": zuordnung, "verknuepfen": verknuepfen},
    )


@require_POST
def ansprechpartner_verknuepfen(request, pk):
    u = get_object_or_404(Unternehmen, pk=pk)
    if not _darf_bearbeiten(Rechte(request.user, "person")):
        raise PermissionDenied
    form = PersonVerknuepfenFormular(request.POST, prefix="v")
    zuordnung = ZuordnungFormular(request.POST, prefix="z")
    if form.is_valid() and zuordnung.is_valid():
        z = zuordnung.save(commit=False)
        z.person, z.unternehmen = form.cleaned_data["person"], u
        z.save()
        messages.success(request, f"{z.person} wurde zugeordnet.")
    else:
        messages.error(request, "Bitte eine Person auswählen.")
    return redirect(f"{u.get_absolute_url()}?reiter=ansprechpartner")


def zuordnung_bearbeiten(request, zuordnung_pk):
    z = get_object_or_404(Zuordnung.objects.select_related("person", "unternehmen"), pk=zuordnung_pk)
    if not _darf_bearbeiten(Rechte(request.user, "person")):
        raise PermissionDenied
    form = ZuordnungFormular(request.POST or None, instance=z)
    zurueck = f"{z.unternehmen.get_absolute_url()}?reiter=ansprechpartner"
    if request.method == "POST":
        if request.POST.get("loeschen"):
            z.delete()
            messages.success(request, "Zuordnung entfernt. Die Person bleibt erhalten.")
            return redirect(zurueck)
        if form.is_valid():
            form.save()
            messages.success(request, "Zuordnung gespeichert.")
            return redirect(zurueck)
    return render(
        request,
        "adressen/formular.html",
        {
            "form": form,
            "titel": f"{z.person} bei {z.unternehmen}",
            "zurueck": zurueck,
            "loeschen_knopf": "Zuordnung entfernen",
        },
    )


# =========================================================================== Personen


def person_liste(request):
    qs = Person.objects.prefetch_related("zuordnungen__unternehmen")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(
            Q(nachname__icontains=q) | Q(vorname__icontains=q) | Q(email__icontains=q)
            | Q(zuordnungen__unternehmen__name__icontains=q)
        ).distinct()
    seite = Paginator(qs, 50).get_page(request.GET.get("seite"))
    return render(request, "adressen/person_liste.html", {"seite": seite, "q": q})


def person_detail(request, pk):
    person = get_object_or_404(Person.objects.prefetch_related("tags"), pk=pk)
    rechte = Rechte(request.user, "person")
    reiter = _reiter_mit_werten(person, rechte)
    if not reiter:
        raise PermissionDenied
    aktiv = request.GET.get("reiter") or reiter[0]["rz"].reiter.schluessel
    return render(
        request,
        "adressen/person_detail.html",
        {
            "person": person,
            "ku": _kontakt_uebersicht(rechte, person.kontakte.all()),
            "reiter": reiter,
            "aktiv": aktiv,
            "zuordnungen": person.zuordnungen.select_related("unternehmen"),
            "verteiler": person.verteiler.all(),
            "feste_verteiler": Verteiler.objects.filter(art=Verteiler.ART_FEST).exclude(personen=person),
            "verlauf": dienste.verlauf_eintraege(person.history.all()),
            "darf_bearbeiten": _darf_bearbeiten(rechte),
        },
    )


def person_reiter_bearbeiten(request, pk, schluessel):
    person = get_object_or_404(Person, pk=pk)
    rechte = Rechte(request.user, "person")
    rz = next((r for r in rechte.reiter() if r.reiter.schluessel == schluessel), None)
    if rz is None or not rz.bearbeitbar:
        raise PermissionDenied
    Formular = baue_formular_klasse(Person, rz.felder)
    form = Formular(request.POST or None, instance=person)
    zurueck = f"{person.get_absolute_url()}?reiter={schluessel}"
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Gespeichert.")
        return redirect(zurueck)
    return render(
        request,
        "adressen/formular.html",
        {"form": form, "titel": f"{person}: {rz.reiter.name} bearbeiten", "zurueck": zurueck},
    )


def person_neu(request):
    rechte = Rechte(request.user, "person")
    if not _darf_bearbeiten(rechte):
        raise PermissionDenied
    Formular = baue_formular_klasse(Person, rechte.felder())
    vorgabe = {k: request.GET[k] for k in ("email", "vorname", "nachname") if request.GET.get(k)}
    form = Formular(request.POST or None, initial=vorgabe)
    if request.method == "POST" and form.is_valid():
        person = form.save()
        messages.success(request, f"{person} wurde angelegt.")
        if request.GET.get("weiter", "").startswith("/"):
            return redirect(request.GET["weiter"])
        return redirect(person)
    return render(
        request,
        "adressen/formular.html",
        {"form": form, "titel": "Neue Person", "zurueck": reverse("adressen:person_liste")},
    )


@require_POST
def person_zu_verteiler(request, pk):
    person = get_object_or_404(Person, pk=pk)
    verteiler = get_object_or_404(Verteiler, pk=request.POST.get("verteiler"), art=Verteiler.ART_FEST)
    verteiler.personen.add(person)
    messages.success(request, f"{person} ist jetzt im Verteiler „{verteiler}“.")
    return redirect(f"{person.get_absolute_url()}?reiter=verteiler")


# =========================================================================== Filter


@require_POST
def filter_speichern(request):
    form = FilterSpeichernFormular(request.POST)
    if form.is_valid():
        f = form.save(commit=False)
        f.besitzer = request.user
        f.parameter = request.POST.get("parameter", "")
        f.save()
        messages.success(request, f"Filter „{f.name}“ gespeichert.")
        return redirect(f.get_absolute_url())
    messages.error(request, "Bitte einen Namen angeben.")
    return redirect(reverse("adressen:unternehmen_liste") + "?" + request.POST.get("parameter", ""))


@require_POST
def spalten_speichern(request):
    """Speichert die Spaltenauswahl: für sich selbst oder (Admin) als Standard für alle."""
    rechte = Rechte(request.user, "unternehmen")
    erlaubt = [k for k, _, _ in _verfuegbare_spalten(rechte)]
    gewaehlt = [k for k in request.POST.getlist("spalte") if k in erlaubt]
    zurueck = reverse("adressen:unternehmen_liste") + "?" + request.POST.get("parameter", "")
    if request.POST.get("zuruecksetzen"):
        ListenAnsicht.objects.filter(user=request.user).delete()
        messages.success(request, "Spalten auf den Standard zurückgesetzt.")
        return redirect(zurueck)
    if request.POST.get("fuer_alle") and ist_admin(request.user):
        ansicht = ListenAnsicht.objects.filter(user__isnull=True).first() or ListenAnsicht(user=None)
        ansicht.spalten = gewaehlt
        ansicht.save()
        ListenAnsicht.objects.filter(user=request.user).delete()
        messages.success(request, "Spalten als Standard für alle gespeichert.")
    else:
        ListenAnsicht.objects.update_or_create(user=request.user, defaults={"spalten": gewaehlt})
        messages.success(request, "Deine Spaltenauswahl ist gespeichert.")
    return redirect(zurueck)


@require_POST
def serienmail_aus_auswahl(request):
    """Startet eine Serienmail an die gerade gefilterten Unternehmen.

    Legt dafür im Hintergrund einen gespeicherten Filter und einen dynamischen
    Verteiler an und öffnet dann den Serienmail-Entwurf.
    """
    from django.utils import timezone

    form = SerienmailAuswahlFormular(request.POST)
    parameter = request.POST.get("parameter", "")
    if not form.is_valid():
        messages.error(request, "Bitte einen Namen angeben.")
        return redirect(reverse("adressen:unternehmen_liste") + "?" + parameter)
    name = form.cleaned_data["name"].strip()
    basis, nr = name, 2
    while Verteiler.objects.filter(name=name).exists():
        name = f"{basis} ({nr})"
        nr += 1
    with transaction.atomic():
        gespeichert = GespeicherterFilter.objects.create(
            name=name, besitzer=request.user, fuer_alle=False, parameter=parameter
        )
        verteiler = Verteiler.objects.create(
            name=name,
            zweck=f"Angelegt aus der Unternehmensliste am {timezone.localtime():%d.%m.%Y %H:%M}",
            art=Verteiler.ART_DYNAMISCH,
            verantwortlich=request.user,
            filter=gespeichert,
            empfaenger=form.cleaned_data["empfaenger"],
        )
    messages.success(request, f"Verteiler „{verteiler}“ angelegt. Jetzt Betreff und Text schreiben.")
    return redirect(reverse("serienmails:neu") + f"?verteiler={verteiler.pk}")


@require_POST
def filter_loeschen(request, pk):
    f = get_object_or_404(GespeicherterFilter, pk=pk)
    if f.besitzer != request.user and not ist_admin(request.user):
        raise PermissionDenied
    f.delete()
    messages.success(request, "Filter gelöscht.")
    return redirect("adressen:unternehmen_liste")


@require_POST
def ergebnis_in_verteiler(request):
    """Übernimmt die Ansprechpartner der gefilterten Unternehmen in einen festen Verteiler."""
    from django.http import QueryDict

    form = InVerteilerFormular(request.POST)
    parameter = request.POST.get("parameter", "")
    if not form.is_valid():
        messages.error(request, "Bitte einen festen Verteiler wählen.")
        return redirect(reverse("adressen:unternehmen_liste") + "?" + parameter)
    unternehmen = UnternehmensFilter(QueryDict(parameter), request.user).queryset()
    zuordnungen = Zuordnung.objects.filter(unternehmen__in=unternehmen)
    if form.cleaned_data["empfaenger"] == "hauptkontakte":
        zuordnungen = zuordnungen.filter(hauptkontakt=True)
    personen = Person.objects.filter(zuordnungen__in=zuordnungen).distinct()
    verteiler = form.cleaned_data["verteiler"]
    vorher = verteiler.personen.count()
    verteiler.personen.add(*personen)
    neu = verteiler.personen.count() - vorher
    messages.success(request, f"{neu} Personen zum Verteiler „{verteiler}“ hinzugefügt.")
    return redirect(verteiler)


# =========================================================================== Verteiler


def verteiler_liste(request):
    liste = Verteiler.objects.select_related("verantwortlich", "filter").annotate(
        anzahl_personen=Count("personen")
    )
    return render(request, "adressen/verteiler_liste.html", {"liste": liste})


def verteiler_detail(request, pk):
    verteiler = get_object_or_404(Verteiler, pk=pk)
    aktiv, ausgeschlossen = dienste.verteiler_empfaenger(verteiler, request.user)
    if request.GET.get("export"):
        return _datei(dienste.verteiler_export(aktiv), f"verteiler-{verteiler.pk}.xlsx")
    return render(
        request,
        "adressen/verteiler_detail.html",
        {"v": verteiler, "aktiv": aktiv, "ausgeschlossen": ausgeschlossen},
    )


def verteiler_bearbeiten(request, pk=None):
    verteiler = get_object_or_404(Verteiler, pk=pk) if pk else Verteiler(verantwortlich=request.user)
    form = VerteilerFormular(request.POST or None, instance=verteiler, user=request.user)
    if request.method == "POST" and form.is_valid():
        v = form.save()
        messages.success(request, f"Verteiler „{v}“ gespeichert.")
        return redirect(v)
    return render(
        request,
        "adressen/formular.html",
        {
            "form": form,
            "titel": "Verteiler bearbeiten" if pk else "Neuer Verteiler",
            "zurueck": verteiler.get_absolute_url() if pk else reverse("adressen:verteiler_liste"),
        },
    )


@require_POST
def verteiler_person_entfernen(request, pk, person_pk):
    verteiler = get_object_or_404(Verteiler, pk=pk, art=Verteiler.ART_FEST)
    verteiler.personen.remove(person_pk)
    messages.success(request, "Person aus dem Verteiler entfernt.")
    return redirect(verteiler)


# =========================================================================== Import


def excel_import(request):
    _nur_admin(request)
    if request.GET.get("vorlage"):
        return _datei(dienste.import_vorlage(), "import-vorlage.xlsx")
    form = ImportFormular(request.POST or None, request.FILES or None)
    ergebnis = None
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                ergebnis = dienste.importiere_excel(form.cleaned_data["datei"])
        except Exception as fehler:  # noqa: BLE001 - Fehler dem Menschen zeigen
            messages.error(request, f"Die Datei konnte nicht gelesen werden: {fehler}")
    return render(
        request,
        "adressen/import.html",
        {"form": form, "ergebnis": ergebnis, "spalten": dienste.IMPORT_SPALTEN},
    )


def startseite(request):
    return redirect("adressen:unternehmen_liste")


from datetime import timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from adressen.models import Person, Unternehmen
from konfiguration.rechte import Rechte, ist_admin

from .forms import KontaktFilterFormular, KontaktFormular
from .models import Kontakt, arten_dict


def _sichtbar(kontakte, user):
    """Markiert vertrauliche Kontakte, deren Inhalt die Person nicht sehen darf."""
    admin = ist_admin(user)
    for k in kontakte:
        k.inhalt_sichtbar = k.darf_inhalt_sehen(user, admin)
    return kontakte


def _darf_bearbeiten(kontakt, user):
    return ist_admin(user) or kontakt.erfasst_von_id == user.pk


def zeitstrahl(request):
    """Aktivitäten eines Unternehmens oder einer Person (wird per htmx in den Reiter geladen).

    Getrennt in persönliche 1:1-Kontakte und Serienmails.
    Oben steht ein Formular zur schnellen Erfassung.
    """
    unternehmen = person = None
    qs = Kontakt.objects.select_related("erfasst_von", "unternehmen", "serienmail").prefetch_related(
        "personen", "themen", "beteiligte"
    )
    if request.GET.get("unternehmen"):
        unternehmen = get_object_or_404(Unternehmen, pk=request.GET["unternehmen"])
        if not Rechte(request.user, "unternehmen").reiter_typ_sichtbar("kontakte"):
            raise PermissionDenied
        qs = qs.filter(unternehmen=unternehmen)
        ziel = f"unternehmen={unternehmen.pk}"
    elif request.GET.get("person"):
        person = get_object_or_404(Person, pk=request.GET["person"])
        if not Rechte(request.user, "person").reiter_typ_sichtbar("kontakte"):
            raise PermissionDenied
        qs = qs.filter(personen=person)
        ziel = f"person={person.pk}"
    else:
        raise PermissionDenied

    bereich = "masse" if request.GET.get("bereich") == "masse" else "persoenlich"
    persoenlich = qs.exclude(art=Kontakt.SERIENMAIL)
    masse = qs.filter(art=Kontakt.SERIENMAIL)
    kontakte = _sichtbar(list((masse if bereich == "masse" else persoenlich)[:200]), request.user)

    erfassen = request.GET.get("erfassen", "")
    arten = {k: a for k, a in arten_dict().items() if not a.ist_system and a.aktiv}
    form_unternehmen = unternehmen
    if form_unternehmen is None and person is not None:
        zuordnung = person.zuordnungen.select_related("unternehmen").first()
        form_unternehmen = zuordnung.unternehmen if zuordnung else None
    initial = {
        "zeitpunkt": timezone.localtime().replace(second=0, microsecond=0),
        "art": erfassen if erfassen in arten else Kontakt.TELEFONAT,
    }
    if person:
        initial["personen"] = [person]
    form = KontaktFormular(initial=initial, unternehmen=form_unternehmen)
    return render(
        request,
        "kontakte/_zeitstrahl.html",
        {
            "kontakte": kontakte,
            "unternehmen": unternehmen,
            "person": person,
            "ziel": ziel,
            "bereich": bereich,
            "anzahl_persoenlich": persoenlich.count(),
            "anzahl_masse": masse.count(),
            "form": form,
            "erfassen": erfassen in arten,
        },
    )


def liste(request):
    form = KontaktFilterFormular(request.GET or None)
    qs = Kontakt.objects.select_related("erfasst_von", "unternehmen").prefetch_related("personen", "themen")
    if not request.GET.get("art"):
        qs = qs.exclude(art=Kontakt.SERIENMAIL)
    if form.is_valid():
        d = form.cleaned_data
        if d["art"]:
            qs = qs.filter(art=d["art"])
        if d["thema"]:
            qs = qs.filter(themen=d["thema"])
        if d["von"]:
            qs = qs.filter(zeitpunkt__date__gte=d["von"])
        if d["bis"]:
            qs = qs.filter(zeitpunkt__date__lte=d["bis"])
        if d["zuordnung"] == "ohne":
            qs = qs.filter(unternehmen__isnull=True, personen__isnull=True)
        if d["wer"] == "ich":
            qs = qs.filter(Q(erfasst_von=request.user) | Q(beteiligte=request.user))
        if d["q"]:
            qs = qs.filter(
                Q(betreff__icontains=d["q"]) | Q(unternehmen__name__icontains=d["q"]) | Q(personen__nachname__icontains=d["q"])
            )
    seite = Paginator(qs.distinct(), 40).get_page(request.GET.get("seite"))
    _sichtbar(seite.object_list, request.user)
    heute = timezone.localdate()
    wiedervorlagen = (
        Kontakt.objects.filter(wiedervorlage__isnull=False, wiedervorlage_erledigt=False, wiedervorlage__lte=heute + timedelta(days=7))
        .filter(Q(erfasst_von=request.user) | Q(beteiligte=request.user))
        .select_related("unternehmen")
        .distinct()
        .order_by("wiedervorlage")
    )
    parameter = request.GET.copy()
    parameter.pop("seite", None)
    ohne_zuordnung = Kontakt.objects.filter(
        erfasst_von=request.user, unternehmen__isnull=True, personen__isnull=True
    ).exclude(art=Kontakt.SERIENMAIL).count()
    return render(
        request,
        "kontakte/liste.html",
        {"form": form, "seite": seite, "wiedervorlagen": wiedervorlagen, "heute": heute,
         "parameter": parameter.urlencode(), "ohne_zuordnung": ohne_zuordnung},
    )


def _zuordnung_aus_post(request):
    """Unternehmen aus dem Zuordnungsbereich des Formulars (oder None)."""
    pk = request.POST.get("unternehmen", "").strip()
    return Unternehmen.objects.filter(pk=pk).first() if pk.isdigit() else None


def _ziel_nach_speichern(kontakt):
    if kontakt.unternehmen:
        return f"{kontakt.unternehmen.get_absolute_url()}?reiter=kontakte"
    person = kontakt.personen.first()
    if person:
        return f"{person.get_absolute_url()}?reiter=kontakte"
    return reverse("kontakte:liste") + "?zuordnung=ohne"


def neu(request):
    """Aktivität erfassen: links sofort losschreiben, rechts (jetzt oder später) zuordnen."""
    unternehmen = Unternehmen.objects.filter(pk=request.GET.get("unternehmen") or 0).first()
    person = Person.objects.filter(pk=request.GET.get("person") or 0).first()
    if unternehmen is None and person is not None:
        zuordnung = person.zuordnungen.select_related("unternehmen").first()
        unternehmen = zuordnung.unternehmen if zuordnung else None
    art = request.GET.get("art", Kontakt.TELEFONAT)
    initial = {"zeitpunkt": timezone.localtime().replace(second=0, microsecond=0), "art": art}
    form = KontaktFormular(request.POST or None, initial=initial, frei=True)
    if request.method == "POST":
        if "unternehmen" in request.POST:  # ausführliches Formular mit Zuordnungsbereich
            unternehmen = _zuordnung_aus_post(request)
        if form.is_valid():
            kontakt = form.save(commit=False)
            kontakt.unternehmen = unternehmen
            kontakt.erfasst_von = request.user
            kontakt.save()
            form.save_m2m()
            if kontakt.ist_zugeordnet:
                messages.success(request, f"{kontakt.get_art_display()} gespeichert.")
            else:
                messages.warning(
                    request,
                    f"{kontakt.get_art_display()} gespeichert, aber noch keinem Unternehmen zugeordnet. "
                    "Du findest sie hier unter „nur ohne Zuordnung“.",
                )
            return redirect(_ziel_nach_speichern(kontakt))
    gewaehlt = [int(x) for x in request.POST.getlist("personen") if x.isdigit()] or ([person.pk] if person else [])
    return render(
        request,
        "kontakte/formular.html",
        {
            "form": form,
            "unternehmen": unternehmen,
            "gewaehlte_personen": gewaehlt,
            "zusatz_personen": _zusatz_personen(unternehmen, gewaehlt),
            "zurueck": request.META.get("HTTP_REFERER") or reverse("kontakte:liste"),
        },
    )


def _zusatz_personen(unternehmen, gewaehlt):
    """Gewählte Personen, die nicht beim zugeordneten Unternehmen arbeiten."""
    qs = Person.objects.filter(pk__in=gewaehlt)
    if unternehmen:
        qs = qs.exclude(zuordnungen__unternehmen=unternehmen)
    return list(qs)


def personen_auswahl(request):
    """htmx: Ansprechpartner eines Unternehmens als Ankreuzliste für den Zuordnungsbereich."""
    unternehmen = Unternehmen.objects.filter(pk=request.GET.get("unternehmen") or 0).first()
    gewaehlt = [int(x) for x in request.GET.getlist("personen") if x.isdigit()]
    personen = (
        Person.objects.filter(zuordnungen__unternehmen=unternehmen).distinct().order_by("nachname")
        if unternehmen
        else Person.objects.none()
    )
    return render(
        request,
        "kontakte/_personen_auswahl.html",
        {"unternehmen": unternehmen, "personen": personen, "gewaehlt": gewaehlt,
         "zusatz_personen": _zusatz_personen(unternehmen, gewaehlt)},
    )


def detail(request, pk):
    kontakt = get_object_or_404(Kontakt.objects.select_related("unternehmen", "erfasst_von", "serienmail"), pk=pk)
    _sichtbar([kontakt], request.user)
    return render(request, "kontakte/detail.html", {"k": kontakt, "darf_bearbeiten": _darf_bearbeiten(kontakt, request.user)})


def bearbeiten(request, pk):
    kontakt = get_object_or_404(Kontakt, pk=pk)
    if not _darf_bearbeiten(kontakt, request.user) or kontakt.art == Kontakt.SERIENMAIL:
        raise PermissionDenied("Nur die erfassende Person oder die Administration darf ändern.")
    form = KontaktFormular(request.POST or None, instance=kontakt, frei=True)
    unternehmen = kontakt.unternehmen
    if request.method == "POST":
        if request.POST.get("loeschen"):
            ziel = kontakt.unternehmen.get_absolute_url() + "?reiter=kontakte" if kontakt.unternehmen else reverse("kontakte:liste")
            kontakt.delete()
            messages.success(request, "Aktivität gelöscht.")
            return redirect(ziel)
        unternehmen = _zuordnung_aus_post(request)
        if form.is_valid():
            kontakt = form.save(commit=False)
            kontakt.unternehmen = unternehmen
            kontakt.save()
            form.save_m2m()
            messages.success(request, "Gespeichert.")
            return redirect(kontakt)
        gewaehlt = [int(x) for x in request.POST.getlist("personen") if x.isdigit()]
    else:
        gewaehlt = list(kontakt.personen.values_list("pk", flat=True))
    return render(
        request,
        "kontakte/formular.html",
        {
            "form": form,
            "unternehmen": unternehmen,
            "gewaehlte_personen": gewaehlt,
            "zusatz_personen": _zusatz_personen(unternehmen, gewaehlt),
            "zurueck": kontakt.get_absolute_url(),
            "bearbeiten": True,
        },
    )


@require_POST
def wiedervorlage_erledigt(request, pk):
    kontakt = get_object_or_404(Kontakt, pk=pk)
    kontakt.wiedervorlage_erledigt = True
    kontakt.save(update_fields=["wiedervorlage_erledigt"])
    messages.success(request, "Wiedervorlage erledigt.")
    return redirect(request.POST.get("weiter") or "kontakte:liste")

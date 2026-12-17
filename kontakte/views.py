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
from .models import Kontakt


def _sichtbar(kontakte, user):
    """Markiert vertrauliche Kontakte, deren Inhalt die Person nicht sehen darf."""
    admin = ist_admin(user)
    for k in kontakte:
        k.inhalt_sichtbar = k.darf_inhalt_sehen(user, admin)
    return kontakte


def _darf_bearbeiten(kontakt, user):
    return ist_admin(user) or kontakt.erfasst_von_id == user.pk


def zeitstrahl(request):
    """Kontakthistorie eines Unternehmens oder einer Person (wird per htmx in den Reiter geladen).

    Getrennt in persönliche 1:1-Kontakte und Massenkontakte (Serienmails).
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
    arten = {k: v for k, v in Kontakt.ARTEN if k != Kontakt.SERIENMAIL}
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
    return render(
        request,
        "kontakte/liste.html",
        {"form": form, "seite": seite, "wiedervorlagen": wiedervorlagen, "heute": heute, "parameter": parameter.urlencode()},
    )


def neu(request):
    if not request.GET.get("unternehmen") and not request.GET.get("person"):
        return _unternehmen_waehlen(request)
    unternehmen = get_object_or_404(Unternehmen, pk=request.GET["unternehmen"]) if request.GET.get("unternehmen") else None
    person = get_object_or_404(Person, pk=request.GET["person"]) if request.GET.get("person") else None
    if unternehmen is None and person is not None:
        zuordnung = person.zuordnungen.select_related("unternehmen").first()
        unternehmen = zuordnung.unternehmen if zuordnung else None
    initial = {"zeitpunkt": timezone.localtime().replace(second=0, microsecond=0), "art": request.GET.get("art", Kontakt.TELEFONAT)}
    if person:
        initial["personen"] = [person]
    form = KontaktFormular(request.POST or None, initial=initial, unternehmen=unternehmen)
    if request.method == "POST" and form.is_valid():
        kontakt = form.save(commit=False)
        kontakt.unternehmen = unternehmen
        kontakt.erfasst_von = request.user
        kontakt.save()
        form.save_m2m()
        messages.success(request, f"{kontakt.get_art_display()} gespeichert.")
        if unternehmen:
            return redirect(f"{unternehmen.get_absolute_url()}?reiter=kontakte")
        if person:
            return redirect(f"{person.get_absolute_url()}?reiter=kontakte")
        return redirect("kontakte:liste")
    zurueck = (
        f"{unternehmen.get_absolute_url()}?reiter=kontakte" if unternehmen
        else f"{person.get_absolute_url()}?reiter=kontakte" if person
        else reverse("kontakte:liste")
    )
    return render(request, "kontakte/formular.html", {"form": form, "unternehmen": unternehmen, "person": person, "zurueck": zurueck})


def _unternehmen_waehlen(request):
    """Erster Schritt beim Erfassen über das Menü: Für welches Unternehmen?"""
    q = request.GET.get("q", "").strip()
    treffer = []
    if q:
        treffer = (
            Unternehmen.objects.filter(
                Q(name__icontains=q) | Q(personen__nachname__icontains=q) | Q(personen__vorname__icontains=q)
            )
            .distinct()
            .order_by("name")[:25]
        )
    art = request.GET.get("art", Kontakt.TELEFONAT)
    return render(request, "kontakte/unternehmen_waehlen.html", {"q": q, "treffer": treffer, "art": art})


def detail(request, pk):
    kontakt = get_object_or_404(Kontakt.objects.select_related("unternehmen", "erfasst_von", "serienmail"), pk=pk)
    _sichtbar([kontakt], request.user)
    return render(request, "kontakte/detail.html", {"k": kontakt, "darf_bearbeiten": _darf_bearbeiten(kontakt, request.user)})


def bearbeiten(request, pk):
    kontakt = get_object_or_404(Kontakt, pk=pk)
    if not _darf_bearbeiten(kontakt, request.user) or kontakt.art == Kontakt.SERIENMAIL:
        raise PermissionDenied("Nur die erfassende Person oder die Administration darf ändern.")
    form = KontaktFormular(request.POST or None, instance=kontakt, unternehmen=kontakt.unternehmen)
    if request.method == "POST":
        if request.POST.get("loeschen"):
            ziel = kontakt.unternehmen.get_absolute_url() + "?reiter=kontakte" if kontakt.unternehmen else reverse("kontakte:liste")
            kontakt.delete()
            messages.success(request, "Kontakt gelöscht.")
            return redirect(ziel)
        if form.is_valid():
            form.save()
            messages.success(request, "Gespeichert.")
            return redirect(kontakt)
    return render(
        request,
        "kontakte/formular.html",
        {"form": form, "unternehmen": kontakt.unternehmen, "zurueck": kontakt.get_absolute_url(), "bearbeiten": True},
    )


@require_POST
def wiedervorlage_erledigt(request, pk):
    kontakt = get_object_or_404(Kontakt, pk=pk)
    kontakt.wiedervorlage_erledigt = True
    kontakt.save(update_fields=["wiedervorlage_erledigt"])
    messages.success(request, "Wiedervorlage erledigt.")
    return redirect(request.POST.get("weiter") or "kontakte:liste")

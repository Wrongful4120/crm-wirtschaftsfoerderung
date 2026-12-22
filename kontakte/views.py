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

from . import mailimport
from .aufgaben import benachrichtigen
from .forms import AufgabeFormular, KontaktFilterFormular, KontaktFormular
from .models import Aufgabe, Kontakt


def _darf_bearbeiten(kontakt, user):
    return ist_admin(user) or kontakt.erfasst_von_id == user.pk


def zeitstrahl(request):
    """Aktivitäten eines Unternehmens oder einer Person (wird per htmx in den Reiter geladen).

    Getrennt in direkte Aktivitäten mit dem Unternehmen und Breitenaktionen (z. B. Serienmails an viele).
    Erfasst wird über das Seitenpanel (kontakte:neu?panel=1).
    """
    unternehmen = person = None
    qs = Kontakt.objects.select_related("erfasst_von", "unternehmen", "serienmail").prefetch_related(
        "personen", "themen", "beteiligte", "firmen"
    )
    if request.GET.get("unternehmen"):
        unternehmen = get_object_or_404(Unternehmen, pk=request.GET["unternehmen"])
        if not Rechte(request.user, "unternehmen").reiter_typ_sichtbar("kontakte"):
            raise PermissionDenied
        qs = qs.filter(firmen=unternehmen)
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
    persoenlich = qs.exclude(art__in=Kontakt.BREITENAKTIONEN)
    masse = qs.filter(art__in=Kontakt.BREITENAKTIONEN)
    kontakte = list((masse if bereich == "masse" else persoenlich)[:200])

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
        },
    )


def liste(request):
    form = KontaktFilterFormular(request.GET or None)
    qs = Kontakt.objects.select_related("erfasst_von", "unternehmen").prefetch_related("personen", "themen", "firmen")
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
            qs = qs.filter(firmen__isnull=True, personen__isnull=True)
        if d["wer"] == "ich":
            qs = qs.filter(Q(erfasst_von=request.user) | Q(beteiligte=request.user))
        if d["q"]:
            qs = qs.filter(
                Q(betreff__icontains=d["q"]) | Q(firmen__name__icontains=d["q"]) | Q(personen__nachname__icontains=d["q"])
            )
    seite = Paginator(qs.distinct(), 40).get_page(request.GET.get("seite"))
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
        erfasst_von=request.user, firmen__isnull=True, personen__isnull=True
    ).exclude(art=Kontakt.SERIENMAIL).count()
    return render(
        request,
        "kontakte/liste.html",
        {"form": form, "seite": seite, "wiedervorlagen": wiedervorlagen, "heute": heute,
         "parameter": parameter.urlencode(), "ohne_zuordnung": ohne_zuordnung},
    )


def _beteiligt_aus_post(request):
    """Beteiligte Unternehmen aus dem Formular, in der gewählten Reihenfolge."""
    ids = [int(x) for x in request.POST.getlist("unternehmen") if x.isdigit()]
    nach_pk = Unternehmen.objects.in_bulk(ids)
    return [nach_pk[i] for i in dict.fromkeys(ids) if i in nach_pk]


def _vorschlaege(firmen, personen_ids):
    """Ansprechpartner der beteiligten Unternehmen, die noch nicht eingetragen sind."""
    ergebnis = []
    for u in firmen:
        rest = [p for p in Person.objects.filter(zuordnungen__unternehmen=u).distinct().order_by("nachname") if p.pk not in personen_ids]
        if rest:
            ergebnis.append({"firma": u, "personen": rest[:12]})
    return ergebnis


def _beteiligt(firmen, personen_ids):
    personen_ids = [int(x) for x in personen_ids]
    nach_pk = Person.objects.in_bulk(personen_ids)
    return {
        "firmen": firmen,
        "personen": [nach_pk[i] for i in dict.fromkeys(personen_ids) if i in nach_pk],
        "vorschlaege": _vorschlaege(firmen, personen_ids),
    }


def _ziel_nach_speichern(kontakt):
    if kontakt.unternehmen:
        return f"{kontakt.unternehmen.get_absolute_url()}?reiter=kontakte"
    person = kontakt.personen.first()
    if person:
        return f"{person.get_absolute_url()}?reiter=kontakte"
    return reverse("kontakte:liste") + "?zuordnung=ohne"


def _speichern(request, form, firmen, neu):
    kontakt = form.save(commit=False)
    if neu:
        kontakt.erfasst_von = request.user
    kontakt.unternehmen = firmen[0] if firmen else None
    kontakt.save()
    form.save_m2m()
    kontakt.firmen.set(firmen)
    _aufgabe_aus_formular(request, form, kontakt)
    return kontakt


def neu(request):
    """Aktivität erfassen: links sofort losschreiben, rechts (jetzt oder später) Beteiligte eintragen."""
    unternehmen = Unternehmen.objects.filter(pk=request.GET.get("unternehmen") or 0).first()
    person = Person.objects.filter(pk=request.GET.get("person") or 0).first()
    if unternehmen is None and person is not None:
        zuordnung = person.zuordnungen.select_related("unternehmen").first()
        unternehmen = zuordnung.unternehmen if zuordnung else None
    firmen = [unternehmen] if unternehmen else []
    art = request.GET.get("art", Kontakt.TELEFONAT)
    initial = {"zeitpunkt": timezone.localtime().replace(second=0, microsecond=0), "art": art}
    form = KontaktFormular(request.POST or None, initial=initial)
    if request.method == "POST":
        if "beteiligt_formular" in request.POST or "unternehmen" in request.POST:
            firmen = _beteiligt_aus_post(request)
        if form.is_valid():
            kontakt = _speichern(request, form, firmen, neu=True)
            if kontakt.ist_zugeordnet:
                messages.success(request, f"{kontakt.get_art_display()} gespeichert.")
            else:
                messages.warning(
                    request,
                    f"{kontakt.get_art_display()} gespeichert, aber noch niemandem zugeordnet. "
                    "Du findest sie hier unter „nur ohne Zuordnung“.",
                )
            return redirect(_ziel_nach_speichern(kontakt))
        personen_ids = [x for x in request.POST.getlist("personen") if x.isdigit()]
    else:
        personen_ids = [person.pk] if person else []
    panel = request.GET.get("panel") == "1" and request.method == "GET"
    return render(
        request,
        "kontakte/_formular_inhalt.html" if panel else "kontakte/formular.html",
        {
            "form": form,
            "beteiligt": _beteiligt(firmen, personen_ids),
            "zurueck": request.META.get("HTTP_REFERER") or reverse("kontakte:liste"),
            "panel": panel,
            # Nach dem Speichern aus dem Panel zurück auf die Seite, von der aus es geöffnet wurde
            "aktion": reverse("kontakte:neu") + (f"?unternehmen={unternehmen.pk}" if unternehmen else ""),
        },
    )


def _aufgabe_aus_formular(request, form, kontakt):
    aufgabe = form.aufgabe_anlegen(kontakt, request.user)
    if aufgabe:
        _aufgabe_melden(request, aufgabe)


def _aufgabe_melden(request, aufgabe):
    name = aufgabe.zugewiesen_an.get_full_name() or aufgabe.zugewiesen_an.username
    if benachrichtigen(aufgabe):
        messages.info(request, f"Aufgabe an {name} vergeben, Benachrichtigung ist im Testpostfach.")
    else:
        messages.info(request, f"Aufgabe an {name} vergeben.")


def personen_auswahl(request):
    """htmx: Ansprechpartner der beteiligten Unternehmen als Schnell-Auswahl."""
    ids = [int(x) for x in request.GET.getlist("unternehmen") if x.isdigit()]
    nach_pk = Unternehmen.objects.in_bulk(ids)
    firmen = [nach_pk[i] for i in dict.fromkeys(ids) if i in nach_pk]
    personen_ids = [int(x) for x in request.GET.getlist("personen") if x.isdigit()]
    return render(request, "kontakte/_personen_auswahl.html", {"vorschlaege": _vorschlaege(firmen, personen_ids)})


def detail(request, pk):
    kontakt = get_object_or_404(Kontakt.objects.select_related("unternehmen", "erfasst_von", "serienmail"), pk=pk)
    return render(request, "kontakte/detail.html", {"k": kontakt, "darf_bearbeiten": _darf_bearbeiten(kontakt, request.user)})


def bearbeiten(request, pk):
    kontakt = get_object_or_404(Kontakt, pk=pk)
    if not _darf_bearbeiten(kontakt, request.user) or kontakt.ist_breitenaktion:
        raise PermissionDenied("Nur die erfassende Person oder die Administration darf ändern.")
    form = KontaktFormular(request.POST or None, instance=kontakt)
    firmen = list(kontakt.firmen.all())
    if kontakt.unternehmen and kontakt.unternehmen in firmen:
        firmen.remove(kontakt.unternehmen)
        firmen.insert(0, kontakt.unternehmen)
    if request.method == "POST":
        if request.POST.get("loeschen"):
            ziel = kontakt.unternehmen.get_absolute_url() + "?reiter=kontakte" if kontakt.unternehmen else reverse("kontakte:liste")
            kontakt.delete()
            messages.success(request, "Aktivität gelöscht.")
            return redirect(ziel)
        firmen = _beteiligt_aus_post(request)
        if form.is_valid():
            kontakt = _speichern(request, form, firmen, neu=False)
            messages.success(request, "Gespeichert.")
            return redirect(kontakt)
        personen_ids = [x for x in request.POST.getlist("personen") if x.isdigit()]
    else:
        personen_ids = list(kontakt.personen.values_list("pk", flat=True))
    return render(
        request,
        "kontakte/formular.html",
        {
            "form": form,
            "beteiligt": _beteiligt(firmen, personen_ids),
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


# =========================================================================== Aufgaben


def aufgaben(request):
    """Meine Aufgaben und die, die ich anderen gegeben habe."""
    zeige_erledigte = request.GET.get("erledigt") == "1"
    basis = Aufgabe.objects.select_related("zugewiesen_an", "erstellt_von", "unternehmen", "kontakt")
    meine = basis.filter(zugewiesen_an=request.user)
    vergeben = basis.filter(erstellt_von=request.user).exclude(zugewiesen_an=request.user)
    if not zeige_erledigte:
        meine, vergeben = meine.filter(erledigt=False), vergeben.filter(erledigt=False)
    unternehmen = Unternehmen.objects.filter(pk=request.GET.get("unternehmen") or 0).first()
    form = AufgabeFormular(initial={"zugewiesen_an": request.user, "unternehmen": unternehmen})
    return render(
        request,
        "kontakte/aufgaben.html",
        {"meine": meine, "vergeben": vergeben, "form": form, "zeige_erledigte": zeige_erledigte,
         "heute": timezone.localdate(), "neu_fuer": unternehmen},
    )


@require_POST
def aufgabe_neu(request):
    form = AufgabeFormular(request.POST)
    if form.is_valid():
        aufgabe = form.save(commit=False)
        aufgabe.erstellt_von = request.user
        aufgabe.save()
        _aufgabe_melden(request, aufgabe)
        if aufgabe.unternehmen and request.POST.get("zurueck") == "unternehmen":
            return redirect(aufgabe.unternehmen)
    else:
        messages.error(request, "Bitte „Was ist zu tun?“ und „Für wen?“ ausfüllen.")
    return redirect("kontakte:aufgaben")


@require_POST
def aufgabe_erledigt(request, pk):
    aufgabe = get_object_or_404(Aufgabe, pk=pk)
    if request.user not in (aufgabe.zugewiesen_an, aufgabe.erstellt_von) and not ist_admin(request.user):
        raise PermissionDenied
    aufgabe.erledigt = not aufgabe.erledigt
    aufgabe.erledigt_am = timezone.now() if aufgabe.erledigt else None
    aufgabe.save()
    messages.success(request, "Aufgabe erledigt. 👍" if aufgabe.erledigt else "Aufgabe wieder geöffnet.")
    return redirect(request.POST.get("weiter") or "kontakte:aufgaben")


# =========================================================================== Mail-Import


def mail_import(request):
    """Mail-Datei hineinziehen: auslesen, abgleichen, als Aktivität vorbereiten."""
    if request.method != "POST" or not request.FILES.get("datei"):
        return render(request, "kontakte/mail_import.html")
    try:
        mail = mailimport.lies_mail(request.FILES["datei"])
    except mailimport.MailFehler as fehler:
        messages.error(request, str(fehler))
        return render(request, "kontakte/mail_import.html")
    treffer = mailimport.abgleich(mail)
    unternehmen = treffer["unternehmen"]
    absender = mail.absender[0] or mail.absender[1]
    notiz = f"Von: {absender}\nAn: {', '.join(n or a for n, a in mail.empfaenger)}\n\n{mail.text}"
    initial = {
        "art": treffer["art"],
        "betreff": (mail.betreff or "(ohne Betreff)")[:200],
        "zeitpunkt": mailimport.zeitpunkt(mail),
        "notiz": notiz[:20000],
    }
    form = KontaktFormular(initial=initial)
    gewaehlt = [p.pk for p in treffer["personen"]]
    firmen = [unternehmen] if unternehmen else []
    return render(
        request,
        "kontakte/formular.html",
        {
            "form": form,
            "beteiligt": _beteiligt(firmen, gewaehlt),
            "zurueck": reverse("kontakte:mail_import"),
            "aktion": reverse("kontakte:neu"),
            "mailimport": {
                "dateiname": request.FILES["datei"].name,
                "personen": treffer["personen"],
                "unbekannt": treffer["unbekannt"],
                "unternehmen": unternehmen,
            },
        },
    )

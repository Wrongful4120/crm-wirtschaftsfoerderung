from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from konfiguration.rechte import darf_serienmails_versenden

from adressen.filter import UnternehmensFilter
from adressen.models import GespeicherterFilter, Person, Tag, Unternehmen, Verteiler, WZKlasse

from . import versand, zielgruppe
from .forms import AdressatFormular, SerienmailFormular, TestmailFormular
from .models import PLATZHALTER, Empfang, Serienmail


def liste(request):
    mails = Serienmail.objects.select_related("verteiler", "erstellt_von").annotate(
        gesendet=Count("empfaenge", filter=Q(empfaenge__status=Empfang.GESENDET)),
        abmeldungen=Count("empfaenge", filter=Q(empfaenge__abgemeldet_am__isnull=False)),
    )
    return render(request, "serienmails/liste.html", {"mails": mails})


SCHRITTE = [
    ("zielgruppe", "Zielgruppe"),
    ("empfaenger", "Wer bekommt die Mail?"),
    ("inhalt", "Inhalt"),
    ("pruefen", "Prüfen und senden"),
]


def _entwurf(pk):
    mail = get_object_or_404(Serienmail, pk=pk)
    if not mail.ist_entwurf:
        return mail, redirect(mail)
    return mail, None


def _kontext(mail, schritt, user, **extra):
    aktiv, ausgeschlossen, kennzahlen = versand.empfaenger(mail, user)
    return {
        "mail": mail,
        "schritt": schritt,
        "schritte": SCHRITTE,
        "bausteine": zielgruppe.bausteine(mail),
        "hat_minus": any(b.get("modus") == "minus" for b in zielgruppe.bausteine(mail)),
        "aktiv": aktiv,
        "ausgeschlossen": ausgeschlossen,
        "kennzahlen": kennzahlen,
        **extra,
    }


def neu(request):
    """Startet den Assistenten: legt einen Entwurf an (optional mit Verteiler als erstem Baustein)."""
    mail = Serienmail.objects.create(
        titel=f"Serienmail vom {timezone.localtime():%d.%m.%Y %H:%M}", erstellt_von=request.user
    )
    verteiler = Verteiler.objects.filter(pk=request.GET.get("verteiler") or 0).first()
    if verteiler:
        mail.zielgruppe = {"bausteine": [{"modus": "plus", "typ": "verteiler", "wert": verteiler.pk, "text": verteiler.name}]}
        mail.save(update_fields=["zielgruppe"])
    return redirect("serienmails:zielgruppe", pk=mail.pk)


def _baustein_aus_post(post):
    typ = post.get("typ")
    wert = (post.get(f"wert_{typ}") or "").strip()
    if typ in ("unternehmen", "person") and "#" in wert:
        wert = wert.rsplit("#", 1)[1].strip()  # Eingabe aus der Vorschlagsliste: „Name #123“
    if not typ or not wert:
        return None
    if typ in ("gespeichert", "verteiler", "tag", "unternehmen", "person") and not wert.isdigit():
        return None
    if typ == "wz" and " " in wert:
        wert = wert.split(" ", 1)[0]
    wert = int(wert) if wert.isdigit() and typ != "wz" else wert
    return {"modus": "minus" if post.get("modus") == "minus" else "plus", "typ": typ, "wert": wert,
            "text": zielgruppe.beschreibung(typ, wert)}


def schritt_zielgruppe(request, pk):
    """Schritt 1: Zielgruppe aus Bausteinen zusammenstellen (hinzufügen und ausschließen)."""
    mail, umleitung = _entwurf(pk)
    if umleitung:
        return umleitung
    if request.method == "POST" and request.POST.get("weiter"):
        return redirect("serienmails:empfaenger", pk=mail.pk)
    if request.method == "POST":
        liste = list((mail.zielgruppe or {}).get("bausteine", [])) or [
            {k: v for k, v in b.items() if k in ("modus", "typ", "wert", "text")} for b in zielgruppe.bausteine(mail)
        ]
        if "entfernen" in request.POST:
            nr = int(request.POST["entfernen"])
            if 0 <= nr < len(liste):
                liste.pop(nr)
        else:
            baustein = _baustein_aus_post(request.POST)
            if baustein is None:
                messages.error(request, "Bitte eine Art wählen und einen Wert eintragen.")
            else:
                liste.append(baustein)
        mail.zielgruppe = {"bausteine": liste}
        mail.verteiler = None
        mail.save(update_fields=["zielgruppe", "verteiler"])
        return redirect("serienmails:zielgruppe", pk=mail.pk)
    rechte_filter = UnternehmensFilter({}, request.user)
    return render(
        request,
        "serienmails/schritt_zielgruppe.html",
        _kontext(
            mail, "zielgruppe", request.user,
            typen=[t for t in zielgruppe.TYPEN if t[0] != "filter"],
            gespeicherte=GespeicherterFilter.objects.filter(Q(besitzer=request.user) | Q(fuer_alle=True)),
            verteiler=Verteiler.objects.all(),
            tags=Tag.objects.select_related("gruppe"),
            wz=WZKlasse.objects.filter(ebene__in=["abschnitt", "abteilung"]).order_by("pfad"),
            firmen=Unternehmen.objects.order_by("name").values_list("pk", "name"),
            personen=Person.objects.order_by("nachname", "vorname")[:2000],
            darf_wz=rechte_filter.darf("wz_haupt"),
        ),
    )


def schritt_empfaenger(request, pk):
    """Schritt 2: Wer bekommt bei jedem Unternehmen die Mail?"""
    mail, umleitung = _entwurf(pk)
    if umleitung:
        return umleitung
    form = AdressatFormular(request.POST or None, instance=mail)
    if request.method == "POST" and form.is_valid():
        form.save()
        if request.POST.get("weiter"):
            return redirect("serienmails:inhalt", pk=mail.pk)
        return redirect("serienmails:empfaenger", pk=mail.pk)
    return render(
        request,
        "serienmails/schritt_empfaenger.html",
        _kontext(mail, "empfaenger", request.user, form=form, adressaten=zielgruppe.ADRESSATEN),
    )


def schritt_inhalt(request, pk):
    """Schritt 3: Betreff und Text."""
    mail, umleitung = _entwurf(pk)
    if umleitung:
        return umleitung
    form = SerienmailFormular(request.POST or None, instance=mail)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Entwurf gespeichert. Jetzt prüfen und eine Testmail schicken.")
        return redirect(mail)
    return render(
        request, "serienmails/schritt_inhalt.html", _kontext(mail, "inhalt", request.user, form=form, platzhalter=PLATZHALTER)
    )


def bearbeiten(request, pk):
    """Alte Adresse „Bearbeiten“: führt in den Assistenten."""
    return redirect("serienmails:zielgruppe", pk=pk)


def detail(request, pk):
    mail = get_object_or_404(Serienmail.objects.select_related("verteiler", "erstellt_von", "versendet_von"), pk=pk)
    kontext = {"mail": mail, "bausteine": zielgruppe.bausteine(mail), "darf_versenden": darf_serienmails_versenden(request.user), "mailpit_url": settings.MAILPIT_URL}
    if mail.ist_entwurf:
        kontext.update(_kontext(mail, "pruefen", request.user))
        aktiv = kontext["aktiv"]
        vorschau = []
        for e in aktiv[:3]:
            vorschau.append(
                {
                    "an": f"{e.name} <{e.email}>",
                    "betreff": versand.personalisieren(mail.betreff, e.person, e.unternehmen, e.funktion),
                    "text": versand.personalisieren(mail.text, e.person, e.unternehmen, e.funktion),
                }
            )
        kontext.update(
            {
                "anzahl": len(aktiv),
                "nicht_erlaubt": [e for e in aktiv if not versand.adresse_erlaubt(e.email)],
                "vorschau": vorschau,
                "inhalt_fehlt": not (mail.betreff and mail.text),
                "testmail_formular": TestmailFormular(initial={"an": "test@wirtschaftsfoerderung.example"}),
            }
        )
    else:
        empfaenge = mail.empfaenge.select_related("person", "unternehmen")
        kontext.update(
            {
                "empfaenge": empfaenge,
                "zaehler": {
                    s: empfaenge.filter(status=s).count() for s in (Empfang.GESENDET, Empfang.UEBERSPRUNGEN, Empfang.FEHLER)
                },
                "abmeldungen": empfaenge.filter(abgemeldet_am__isnull=False).count(),
            }
        )
    return render(request, "serienmails/detail.html", kontext)


@require_POST
def testmail(request, pk):
    mail = get_object_or_404(Serienmail, pk=pk)
    form = TestmailFormular(request.POST)
    if form.is_valid():
        try:
            versand.testmail(mail, request.user, form.cleaned_data["an"])
            messages.success(request, f"Testmail an {form.cleaned_data['an']} verschickt. Sie liegt im Testpostfach.")
        except versand.VersandFehler as fehler:
            messages.error(request, str(fehler))
        except Exception as fehler:  # noqa: BLE001
            messages.error(request, f"Testmail fehlgeschlagen: {fehler}")
    else:
        messages.error(request, "Bitte eine gültige Adresse angeben.")
    return redirect(mail)


@require_POST
def versenden(request, pk):
    mail = get_object_or_404(Serienmail, pk=pk)
    if not darf_serienmails_versenden(request.user):
        raise PermissionDenied("Deine Rolle darf keine Serienmails versenden.")
    if not (mail.betreff and mail.text):
        messages.error(request, "Bitte zuerst Betreff und Text schreiben.")
        return redirect("serienmails:inhalt", pk=mail.pk)
    try:
        ergebnis = versand.versenden(mail, request.user)
    except versand.VersandFehler as fehler:
        messages.error(request, str(fehler))
        return redirect(mail)
    teile = [f"{ergebnis['gesendet']} Mails versendet"]
    if ergebnis["uebersprungen"]:
        teile.append(f"{ergebnis['uebersprungen']} übersprungen")
    if ergebnis["fehler"]:
        teile.append(f"{ergebnis['fehler']} mit Fehler")
    messages.success(request, ", ".join(teile) + ". Alle Mails liegen im Testpostfach.")
    return redirect(mail)


@require_POST
def kopieren(request, pk):
    alt = get_object_or_404(Serienmail, pk=pk)
    neu = Serienmail.objects.create(
        titel=f"{alt.titel} (Kopie)",
        verteiler=alt.verteiler,
        zielgruppe=alt.zielgruppe,
        adressat=alt.adressat,
        funktion_enthaelt=alt.funktion_enthaelt,
        absender_name=alt.absender_name,
        absender_email=alt.absender_email,
        betreff=alt.betreff,
        text=alt.text,
        erstellt_von=request.user,
    )
    messages.success(request, "Kopie als Entwurf angelegt.")
    return redirect("serienmails:zielgruppe", pk=neu.pk)


@require_POST
def loeschen(request, pk):
    mail = get_object_or_404(Serienmail, pk=pk, status=Serienmail.ENTWURF)
    mail.delete()
    messages.success(request, "Entwurf gelöscht.")
    return redirect("serienmails:liste")


def abmelden(request, token):
    """Öffentliche Seite (ohne Anmeldung): Abmeldung über den Link in der Serienmail."""
    empfang = Empfang.objects.select_related("person", "serienmail").filter(abmelde_token=token).first()
    if empfang is None:
        return render(request, "serienmails/abmelden.html", {"ungueltig": True}, status=404)
    if request.method == "POST" and (empfang.person or empfang.unternehmen):
        if empfang.person:
            empfang.person.serienmail_abgemeldet = True
            empfang.person.save()
        else:
            empfang.unternehmen.serienmail_abgemeldet = True
            empfang.unternehmen.save()
        if not empfang.abgemeldet_am:
            empfang.abgemeldet_am = timezone.now()
            empfang.save(update_fields=["abgemeldet_am"])
        return render(request, "serienmails/abmelden.html", {"erledigt": True, "empfang": empfang})
    return render(request, "serienmails/abmelden.html", {"empfang": empfang})

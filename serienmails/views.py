from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from konfiguration.rechte import darf_serienmails_versenden

from . import versand
from .forms import SerienmailFormular, TestmailFormular
from .models import PLATZHALTER, Empfang, Serienmail


def liste(request):
    mails = Serienmail.objects.select_related("verteiler", "erstellt_von").annotate(
        gesendet=Count("empfaenge", filter=Q(empfaenge__status=Empfang.GESENDET)),
        abmeldungen=Count("empfaenge", filter=Q(empfaenge__abgemeldet_am__isnull=False)),
    )
    return render(request, "serienmails/liste.html", {"mails": mails})


def bearbeiten(request, pk=None):
    mail = get_object_or_404(Serienmail, pk=pk) if pk else Serienmail(erstellt_von=request.user)
    if not mail.ist_entwurf:
        messages.info(request, "Versendete Serienmails lassen sich nicht mehr ändern. Lege eine Kopie an.")
        return redirect(mail)
    initial = {}
    if not pk and request.GET.get("verteiler"):
        initial["verteiler"] = request.GET["verteiler"]
    form = SerienmailFormular(request.POST or None, instance=mail, initial=initial)
    if request.method == "POST" and form.is_valid():
        mail = form.save()
        messages.success(request, "Entwurf gespeichert.")
        return redirect(mail)
    return render(request, "serienmails/formular.html", {"form": form, "mail": mail, "platzhalter": PLATZHALTER})


def detail(request, pk):
    mail = get_object_or_404(Serienmail.objects.select_related("verteiler", "erstellt_von", "versendet_von"), pk=pk)
    kontext = {"mail": mail, "darf_versenden": darf_serienmails_versenden(request.user), "mailpit_url": settings.MAILPIT_URL}
    if mail.ist_entwurf:
        aktiv, ausgeschlossen = versand.empfaenger(mail, request.user)
        vorschau = []
        for person, unternehmen, funktion in aktiv[:3]:
            vorschau.append(
                {
                    "an": person.email,
                    "betreff": versand.personalisieren(mail.betreff, person, unternehmen, funktion),
                    "text": versand.personalisieren(mail.text, person, unternehmen, funktion),
                }
            )
        kontext.update(
            {
                "anzahl": len(aktiv),
                "ausgeschlossen": ausgeschlossen,
                "nicht_erlaubt": [p for p, _, _ in aktiv if not versand.adresse_erlaubt(p.email)],
                "vorschau": vorschau,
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
        absender_name=alt.absender_name,
        absender_email=alt.absender_email,
        betreff=alt.betreff,
        text=alt.text,
        erstellt_von=request.user,
    )
    messages.success(request, "Kopie als Entwurf angelegt.")
    return redirect("serienmails:bearbeiten", pk=neu.pk)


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
    if request.method == "POST" and empfang.person:
        empfang.person.serienmail_abgemeldet = True
        empfang.person.save()
        if not empfang.abgemeldet_am:
            empfang.abgemeldet_am = timezone.now()
            empfang.save(update_fields=["abgemeldet_am"])
        return render(request, "serienmails/abmelden.html", {"erledigt": True, "empfang": empfang})
    return render(request, "serienmails/abmelden.html", {"empfang": empfang})

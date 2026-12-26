from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.urls import reverse
from django.views.decorators.http import require_POST

from konfiguration.rechte import darf_serienmails_versenden

from django.http import QueryDict
from django.utils.html import escape, linebreaks

from adressen.models import Tag, TagGruppe, Verteiler, WZKlasse

from . import versand, zielgruppe
from .forms import InhaltFormular, TestmailFormular
from .models import PLATZHALTER, Empfang, Serienmail
from .vorlagen import VORLAGEN


def liste(request):
    mails = Serienmail.objects.select_related("verteiler", "erstellt_von").annotate(
        gesendet=Count("empfaenge", filter=Q(empfaenge__status=Empfang.GESENDET)),
        abmeldungen=Count("empfaenge", filter=Q(empfaenge__abgemeldet_am__isnull=False)),
    )
    return render(request, "serienmails/liste.html", {"mails": mails})


REITER = [
    ("inhalt", "Inhalt"),
    ("zielgruppe", "Zielgruppe"),
    ("pruefen", "Vorschau und Versand"),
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
        "reiter": REITER,
        "fertig": {"inhalt": mail.hat_inhalt, "zielgruppe": bool(aktiv)},
        "zielgruppe_text": zielgruppe.filter_text(mail) if "filter" in (mail.zielgruppe or {}) or "liste" in (mail.zielgruppe or {})
        else [("ohne " if b.get("modus") == "minus" else "") + b["text"] for b in zielgruppe.bausteine(mail)],
        "modus_text": ("Unternehmen anschreiben" if zielgruppe.einstellungen(mail)[0] == zielgruppe.MODUS_UNTERNEHMEN
                       else "Kontakte anschreiben") if zielgruppe.ist_filter_zielgruppe(mail) else mail.get_adressat_display(),
        "aktiv": aktiv,
        "ausgeschlossen": ausgeschlossen,
        "kennzahlen": kennzahlen,
        **extra,
    }


def neu(request):
    """Neue Serienmail: legt einen Entwurf an und öffnet den Inhalt (Reihenfolge ist frei)."""
    mail = Serienmail.objects.create(
        titel=f"Serienmail vom {timezone.localtime():%d.%m.%Y}", erstellt_von=request.user,
        zielgruppe={"filter": "", "modus": zielgruppe.MODUS_KONTAKTE, "ersatz": True}
    )
    verteiler = Verteiler.objects.filter(pk=request.GET.get("verteiler") or 0).first()
    if verteiler:
        mail.zielgruppe = {"filter": f"verteiler={verteiler.pk}", "modus": zielgruppe.MODUS_KONTAKTE, "ersatz": False}
        mail.save(update_fields=["zielgruppe"])
    return redirect("serienmails:inhalt", pk=mail.pk)


def schritt_inhalt(request, pk):
    """Reiter „Inhalt“: Arbeitstitel, Betreff, formatierter Text oder HTML."""
    mail, umleitung = _entwurf(pk)
    if umleitung:
        return umleitung
    if request.method == "GET" and not mail.inhalt_html and mail.text:
        mail.inhalt_html = linebreaks(escape(mail.text))  # ältere Entwürfe mit reinem Text
    form = InhaltFormular(request.POST or None, instance=mail)
    if request.method == "POST" and form.is_valid():
        mail = form.save(commit=False)
        mail.text = versand.html_zu_text(mail.inhalt_html)
        mail.save()
        messages.success(request, "Gespeichert.")
        ziel = request.POST.get("weiter") or "inhalt"
        return redirect(mail) if ziel == "pruefen" else redirect(f"serienmails:{ziel}", pk=mail.pk)
    return render(
        request,
        "serienmails/schritt_inhalt.html",
        _kontext(mail, "inhalt", request.user, form=form, platzhalter=PLATZHALTER, vorlagen=VORLAGEN),
    )


def schritt_zielgruppe(request, pk):
    """Reiter „Zielgruppe“: wenige Filter plus Auswahl, wer angeschrieben wird."""
    mail, umleitung = _entwurf(pk)
    if umleitung:
        return umleitung
    z = dict(mail.zielgruppe or {})
    if "filter" not in z and "liste" not in z and (z.get("bausteine") or mail.verteiler_id):
        z = {}  # ältere Bausteine werden durch die einfache Zielgruppe ersetzt
    if request.method == "POST":
        werte = QueryDict(mutable=True)
        for feld in zielgruppe.FILTER_FELDER:
            for w in request.POST.getlist(feld):
                if w.strip():
                    werte.appendlist(feld, w.strip())
        z["filter"] = werte.urlencode()
        if request.POST.get("liste_entfernen"):
            z.pop("liste", None)
            z.pop("liste_text", None)
        z["modus"] = zielgruppe.MODUS_UNTERNEHMEN if request.POST.get("modus") == "unternehmen" else zielgruppe.MODUS_KONTAKTE
        z["ersatz"] = bool(request.POST.get("ersatz"))
        mail.zielgruppe = z
        mail.verteiler = None
        mail.adressat = zielgruppe.UNTERNEHMEN if z["modus"] == zielgruppe.MODUS_UNTERNEHMEN else zielgruppe.ALLE
        mail.funktion_enthaelt = ""
        mail.save()
        ziel = request.POST.get("weiter")
        if ziel == "pruefen":
            return redirect(mail)
        ansicht = "?alle=1" if request.POST.get("alle") else ""
        return redirect(reverse("serienmails:zielgruppe", args=[mail.pk]) + ansicht)
    mail.zielgruppe = z
    p = zielgruppe._kontakt_params(mail)
    modus, ersatz = zielgruppe.einstellungen(mail)
    alle_treffer = zielgruppe.treffer(mail, request.user)
    zeige_alle = request.GET.get("alle") == "1"
    nicht_erreichbar = sum(1 for t in alle_treffer if not t.erreichbar)
    return render(
        request,
        "serienmails/schritt_zielgruppe.html",
        _kontext(
            mail, "zielgruppe", request.user,
            p=p,
            modus=modus,
            ersatz=ersatz,
            treffer=[t for t in alle_treffer if zeige_alle or t.erreichbar][:300],
            anzahl_treffer=len(alle_treffer),
            nicht_erreichbar=nicht_erreichbar,
            zeige_alle=zeige_alle,
            gewaehlt_wz=p.getlist("wz"),
            gewaehlt_tags=p.getlist("tag"),
            gewaehlt_verteiler=p.getlist("verteiler"),
            wz_liste=WZKlasse.objects.filter(ebene__in=["abschnitt", "abteilung"]).order_by("pfad"),
            tag_gruppen=TagGruppe.objects.prefetch_related("tags"),
            tags_ohne_gruppe=Tag.objects.filter(gruppe=None),
            verteiler=Verteiler.objects.all(),
        ),
    )


def schritt_empfaenger(request, pk):
    """Frühere Adresse; „Wer bekommt die Mail?“ ist jetzt Teil der Zielgruppe."""
    return redirect("serienmails:zielgruppe", pk=pk)


def bearbeiten(request, pk):
    """Alte Adresse „Bearbeiten“: führt zum Inhalt."""
    return redirect("serienmails:inhalt", pk=pk)


def detail(request, pk):
    mail = get_object_or_404(Serienmail.objects.select_related("verteiler", "erstellt_von", "versendet_von"), pk=pk)
    kontext = {"mail": mail, "bausteine": zielgruppe.bausteine(mail), "darf_versenden": darf_serienmails_versenden(request.user), "mailpit_url": settings.MAILPIT_URL}
    if mail.ist_entwurf:
        kontext.update(_kontext(mail, "pruefen", request.user))
        aktiv = kontext["aktiv"]
        beispiel = not aktiv
        liste = aktiv or [versand.beispiel_empfaenger()]
        try:
            nr = min(max(int(request.GET.get("nr", 1)), 1), len(liste))
        except ValueError:
            nr = 1
        e = liste[nr - 1]
        nachricht = versand.baue_nachricht(mail, e.person, e.unternehmen, e.funktion, e.email)
        kontext.update(
            {
                "anzahl": len(aktiv),
                "nicht_erlaubt": [x for x in aktiv if not versand.adresse_erlaubt(x.email)],
                "vorschau": {
                    "an": f"{e.name} <{e.email}>",
                    "betreff": nachricht.subject,
                    "html": nachricht.alternatives[0][0],
                    "nr": nr,
                    "gesamt": len(liste),
                    "beispiel": beispiel,
                },
                "inhalt_fehlt": not mail.hat_inhalt,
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
    if not mail.hat_inhalt:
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
        inhalt_html=alt.inhalt_html,
        editor_modus=alt.editor_modus,
        erstellt_von=request.user,
    )
    messages.success(request, "Kopie als Entwurf angelegt.")
    return redirect("serienmails:inhalt", pk=neu.pk)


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

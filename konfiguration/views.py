from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render

from .models import OBJEKTE, FeldDefinition, FeldRecht, Reiter, Rolle
from .rechte import ist_admin


def _nur_admin(request):
    if not ist_admin(request.user):
        raise PermissionDenied("Nur für die Administration.")


def uebersicht(request):
    _nur_admin(request)
    return render(
        request,
        "konfiguration/uebersicht.html",
        {
            "objekte": OBJEKTE,
            "anzahl_zusatzfelder": FeldDefinition.objects.filter(art=FeldDefinition.ART_ZUSATZ).count(),
            "rollen": Rolle.objects.prefetch_related("benutzer"),
        },
    )


def sichtbarkeit(request, objekt):
    """Eine Seite für alles: welche Rolle sieht welchen Reiter und welches Feld."""
    _nur_admin(request)
    if objekt not in dict(OBJEKTE):
        raise Http404
    rollen = list(Rolle.objects.filter(ist_admin=False))
    reiter = list(
        Reiter.objects.filter(objekt=objekt).prefetch_related("sichtbar_fuer", "felder__rechte")
    )

    if request.method == "POST":
        with transaction.atomic():
            for r in reiter:
                gewaehlt = [rolle for rolle in rollen if request.POST.get(f"reiter_{r.pk}_{rolle.pk}")]
                # Alle Rollen angehakt = für alle sichtbar (leere Liste)
                r.sichtbar_fuer.set([] if len(gewaehlt) == len(rollen) else gewaehlt)
                for feld in r.felder.all():
                    for rolle in rollen:
                        wert = request.POST.get(f"feld_{feld.pk}_{rolle.pk}", FeldRecht.BEARBEITEN)
                        if wert == FeldRecht.BEARBEITEN:
                            FeldRecht.objects.filter(feld=feld, rolle=rolle).delete()
                        else:
                            FeldRecht.objects.update_or_create(
                                feld=feld, rolle=rolle, defaults={"zugriff": wert}
                            )
        messages.success(request, "Sichtbarkeit gespeichert.")
        return redirect("konfiguration:sichtbarkeit", objekt=objekt)

    zeilen = []
    for r in reiter:
        erlaubt = {x.pk for x in r.sichtbar_fuer.all()}
        zeilen.append(
            {
                "reiter": r,
                "sichtbar": [(rolle, not erlaubt or rolle.pk in erlaubt) for rolle in rollen],
                "felder": [
                    {
                        "feld": f,
                        "rechte": [
                            (rolle, {x.rolle_id: x.zugriff for x in f.rechte.all()}.get(rolle.pk, FeldRecht.BEARBEITEN))
                            for rolle in rollen
                        ],
                    }
                    for f in sorted(r.felder.all(), key=lambda f: (f.reihenfolge, f.bezeichnung))
                ],
            }
        )
    return render(
        request,
        "konfiguration/sichtbarkeit.html",
        {
            "objekt": objekt,
            "objekt_name": dict(OBJEKTE)[objekt],
            "rollen": rollen,
            "zeilen": zeilen,
            "stufen": FeldRecht.STUFEN,
        },
    )

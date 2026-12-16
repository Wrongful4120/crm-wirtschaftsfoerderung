"""Berechnet, was eine angemeldete Person sehen und bearbeiten darf.

Regeln:
- Admins (Superuser oder Rolle mit "Administration") sehen und bearbeiten alles.
- Ein Reiter ist sichtbar, wenn er keiner Rolle zugeordnet ist (= für alle)
  oder einer der Rollen der Person.
- Ein Feld ist sichtbar, wenn sein Reiter sichtbar ist und es nicht für
  alle Rollen der Person ausgeblendet ist. Bei mehreren Rollen gilt das
  großzügigste Recht. Ohne Eintrag gilt "Bearbeiten".
"""

from dataclasses import dataclass, field

from .models import FeldDefinition, FeldRecht, Reiter


def ist_admin(user):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return user.rollen.filter(ist_admin=True).exists()


@dataclass
class FeldZugriff:
    feld: FeldDefinition
    zugriff: str

    @property
    def lesbar(self):
        return self.zugriff in (FeldRecht.LESEN, FeldRecht.BEARBEITEN)

    @property
    def bearbeitbar(self):
        return self.zugriff == FeldRecht.BEARBEITEN


@dataclass
class ReiterZugriff:
    reiter: Reiter
    felder: list = field(default_factory=list)

    @property
    def bearbeitbar(self):
        return any(f.bearbeitbar for f in self.felder)


class Rechte:
    """Rechte einer Person für ein Objekt (Unternehmen oder Person)."""

    def __init__(self, user, objekt):
        self.user = user
        self.objekt = objekt
        self.admin = ist_admin(user)
        self.rollen_ids = set() if self.admin else set(user.rollen.values_list("id", flat=True))
        self._reiter = None

    def _reiter_sichtbar(self, reiter):
        if self.admin:
            return True
        erlaubt = {r.id for r in reiter.sichtbar_fuer.all()}
        return not erlaubt or bool(erlaubt & self.rollen_ids)

    def _feld_zugriff(self, feld):
        if self.admin:
            return FeldRecht.BEARBEITEN
        if not self.rollen_ids:
            return FeldRecht.LESEN
        stufen = {r.rolle_id: r.zugriff for r in feld.rechte.all()}
        beste = FeldRecht.AUS
        for rolle_id in self.rollen_ids:
            stufe = stufen.get(rolle_id, FeldRecht.BEARBEITEN)
            if FeldRecht.RANG[stufe] > FeldRecht.RANG[beste]:
                beste = stufe
        return beste

    def reiter(self):
        """Sichtbare Reiter mit ihren sichtbaren Feldern, in Anzeigereihenfolge."""
        if self._reiter is not None:
            return self._reiter
        alle = (
            Reiter.objects.filter(objekt=self.objekt)
            .prefetch_related("sichtbar_fuer", "felder__rechte")
            .order_by("reihenfolge", "name")
        )
        ergebnis = []
        for reiter in alle:
            if not self._reiter_sichtbar(reiter):
                continue
            rz = ReiterZugriff(reiter=reiter)
            if reiter.typ == Reiter.TYP_FELDER:
                for feld in sorted(reiter.felder.all(), key=lambda f: (f.reihenfolge, f.bezeichnung)):
                    if not feld.aktiv:
                        continue
                    zugriff = self._feld_zugriff(feld)
                    if zugriff != FeldRecht.AUS:
                        rz.felder.append(FeldZugriff(feld=feld, zugriff=zugriff))
                if not rz.felder:
                    continue
            ergebnis.append(rz)
        self._reiter = ergebnis
        return ergebnis

    def felder(self):
        return [f for r in self.reiter() for f in r.felder]

    def lesbare_schluessel(self):
        return {f.feld.schluessel for f in self.felder()}

    def darf_lesen(self, schluessel):
        return schluessel in self.lesbare_schluessel()

    def reiter_typ_sichtbar(self, typ):
        return any(r.reiter.typ == typ for r in self.reiter())


def darf_serienmails_versenden(user):
    if ist_admin(user):
        return True
    return user.is_authenticated and user.rollen.filter(darf_serienmails_versenden=True).exists()

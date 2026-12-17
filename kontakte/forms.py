from django import forms
from django.contrib.auth import get_user_model

from adressen.forms import _bootstrap
from adressen.models import Person

from .models import AktivitaetsFeld, Aktivitaetsart, Aufgabe, Kontakt, Thema


def _name(u):
    return u.get_full_name() or u.username


def art_auswahl(mit_system=False, aktuell=None):
    qs = Aktivitaetsart.objects.all()
    if not mit_system:
        qs = qs.filter(ist_system=False)
    return [(a.schluessel, a.name) for a in qs if a.aktiv or a.schluessel == aktuell or mit_system]


def _feld_fuer(f):
    """Formularfeld für ein eigenes Feld einer Aktivitätsart."""
    attrs = {"class": "form-control"}
    if f.feldtyp == AktivitaetsFeld.LANGTEXT:
        return forms.CharField(label=f.bezeichnung, required=False, widget=forms.Textarea(attrs={**attrs, "rows": 2}))
    if f.feldtyp == AktivitaetsFeld.ZAHL:
        return forms.DecimalField(label=f.bezeichnung, required=False, widget=forms.NumberInput(attrs=attrs))
    if f.feldtyp == AktivitaetsFeld.DATUM:
        return forms.DateField(label=f.bezeichnung, required=False, widget=forms.DateInput(attrs={**attrs, "type": "date"}))
    if f.feldtyp == AktivitaetsFeld.JANEIN:
        return forms.BooleanField(label=f.bezeichnung, required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))
    if f.feldtyp == AktivitaetsFeld.AUSWAHL:
        return forms.ChoiceField(
            label=f.bezeichnung, required=False, choices=[("", "–")] + [(w, w) for w in f.auswahl_liste],
            widget=forms.Select(attrs={"class": "form-select"}),
        )
    return forms.CharField(label=f.bezeichnung, required=False, widget=forms.TextInput(attrs=attrs))


def _benutzer():
    return get_user_model().objects.filter(is_active=True).order_by("first_name", "last_name")


class KontaktFormular(forms.ModelForm):
    aufgabe_an = forms.ModelChoiceField(
        queryset=get_user_model().objects.none(), required=False, label="Aufgabe für", empty_label="– keine Aufgabe –"
    )
    aufgabe_titel = forms.CharField(
        required=False, max_length=200, label="Was ist zu tun?",
        widget=forms.TextInput(attrs={"placeholder": "z. B. Förderprogramm heraussuchen und zuschicken"}),
    )
    aufgabe_faellig = forms.DateField(
        required=False, label="Bis wann?", widget=forms.DateInput(attrs={"type": "date"})
    )
    neue_themen = forms.CharField(
        required=False,
        label="Neues Thema",
        widget=forms.TextInput(attrs={"placeholder": "+ neues Thema eintippen (mehrere mit Komma trennen)"}),
    )

    class Meta:
        model = Kontakt
        fields = [
            "art",
            "zeitpunkt",
            "dauer_minuten",
            "betreff",
            "personen",
            "notiz",
            "ergebnis",
            "themen",
            "ort",
            "beteiligte",
            "wiedervorlage",
            "vertraulich",
        ]
        widgets = {
            "zeitpunkt": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "wiedervorlage": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "notiz": forms.Textarea(attrs={"rows": 5}),
            "ergebnis": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, unternehmen=None, frei=False, **kwargs):
        super().__init__(*args, **kwargs)
        aktuell = self.instance.art if self.instance.pk else None
        self.fields["art"] = forms.ChoiceField(choices=art_auswahl(aktuell=aktuell), label="Art")
        arten = {a.schluessel: a for a in Aktivitaetsart.objects.all()}
        self.art_optionen = [
            {"wert": k, "name": n, "symbol": arten[k].symbol, "dauer": arten[k].mit_dauer, "ort": arten[k].mit_ort}
            for k, n in self.fields["art"].choices
        ]
        self.frei = frei
        self.fields["notiz"].label = "Was wurde besprochen?"
        self.fields["notiz"].widget.attrs["placeholder"] = (
            "z. B. Anliegen des Unternehmens, Pläne, Probleme, was wir zugesagt haben …"
        )
        self.fields["ergebnis"].widget.attrs["placeholder"] = "z. B. Infos zu Förderprogramm schicken, Termin vereinbaren …"
        self.fields["betreff"].widget.attrs["placeholder"] = "Kurz: worum ging es?"
        if frei:
            # Zuordnung erfolgt im Seitenbereich „Zuordnung“; jede Person ist erlaubt.
            self.fields["personen"].queryset = Person.objects.all()
        elif unternehmen is not None:
            self.fields["personen"].queryset = Person.objects.filter(zuordnungen__unternehmen=unternehmen).distinct()
            self.fields["personen"].help_text = "Ansprechpartner dieses Unternehmens"
        else:
            self.fields["personen"].widget.attrs["size"] = 8
        if not frei:
            self.fields["personen"].widget = forms.CheckboxSelectMultiple(choices=self.fields["personen"].choices)
        self.fields["themen"].queryset = Thema.objects.filter(aktiv=True)
        self.fields["themen"].widget = forms.CheckboxSelectMultiple(choices=self.fields["themen"].choices)
        self.fields["beteiligte"].queryset = get_user_model().objects.filter(is_active=True)
        self.fields["beteiligte"].label_from_instance = _name
        self.fields["beteiligte"].widget = forms.CheckboxSelectMultiple(choices=self.fields["beteiligte"].choices)
        self.fields["aufgabe_an"].queryset = _benutzer()
        self.fields["aufgabe_an"].label_from_instance = _name
        _bootstrap(self)
        # Eigene Felder je Aktivitätsart (werden je nach gewählter Art ein- und ausgeblendet)
        self.zusatz_gruppen = []
        werte = self.instance.zusatzfelder if self.instance.pk else {}
        for art in Aktivitaetsart.objects.filter(ist_system=False).prefetch_related("felder"):
            namen = []
            for f in art.felder.all():
                name = f"zf_{art.schluessel}_{f.schluessel}"
                self.fields[name] = _feld_fuer(f)
                self.fields[name].pflicht = f.pflicht
                if self.instance.pk and self.instance.art == art.schluessel and f.schluessel in werte:
                    self.initial[name] = werte[f.schluessel]
                namen.append(name)
            if namen:
                self.zusatz_gruppen.append({"art": art.schluessel, "felder": [self[n] for n in namen]})

    def clean(self):
        daten = super().clean()
        art = daten.get("art")
        for f in AktivitaetsFeld.objects.filter(art__schluessel=art, pflicht=True):
            name = f"zf_{art}_{f.schluessel}"
            if daten.get(name) in (None, ""):
                self.add_error(name, "Bitte ausfüllen.")
        if daten.get("aufgabe_an") and not daten.get("aufgabe_titel"):
            self.add_error("aufgabe_titel", "Bitte kurz beschreiben, was zu tun ist.")
        return daten

    def _zusatzwerte(self):
        art = self.cleaned_data.get("art")
        werte = {}
        for f in AktivitaetsFeld.objects.filter(art__schluessel=art):
            wert = self.cleaned_data.get(f"zf_{art}_{f.schluessel}")
            if wert in (None, ""):
                continue
            if hasattr(wert, "isoformat"):
                wert = wert.isoformat()
            elif f.feldtyp == AktivitaetsFeld.ZAHL:
                wert = float(wert)
            werte[f.schluessel] = wert
        return werte

    def aufgabe_anlegen(self, kontakt, user):
        """Legt die optionale Aufgabe aus dem Formular an; gibt sie zurück (oder None)."""
        an = self.cleaned_data.get("aufgabe_an")
        if not an:
            return None
        if kontakt.vertraulich:
            kontakt.beteiligte.add(an)  # damit die Person den Inhalt sehen darf
        return Aufgabe.objects.create(
            titel=self.cleaned_data["aufgabe_titel"],
            faellig_am=self.cleaned_data.get("aufgabe_faellig"),
            zugewiesen_an=an,
            erstellt_von=user,
            kontakt=kontakt,
            unternehmen=kontakt.unternehmen,
            beschreibung=kontakt.ergebnis,
        )

    def save(self, commit=True):
        self.instance.zusatzfelder = self._zusatzwerte()
        kontakt = super().save(commit=commit)
        if commit:
            self.themen_anlegen(kontakt)
        else:
            original = self.save_m2m

            def save_m2m():
                original()
                self.themen_anlegen(self.instance)

            self.save_m2m = save_m2m
        return kontakt

    def themen_anlegen(self, kontakt):
        """Neue Themen direkt bei der Erfassung anlegen und zuordnen."""
        for name in (self.cleaned_data.get("neue_themen") or "").split(","):
            name = " ".join(name.split())[:100]
            if name:
                thema = Thema.objects.filter(name__iexact=name).first() or Thema.objects.create(name=name)
                if not thema.aktiv:
                    thema.aktiv = True
                    thema.save()
                kontakt.themen.add(thema)


class KontaktFilterFormular(forms.Form):
    art = forms.ChoiceField(required=False)
    zuordnung = forms.ChoiceField(
        required=False, choices=[("", "zugeordnet und nicht zugeordnet"), ("ohne", "nur ohne Zuordnung")]
    )
    thema = forms.ModelChoiceField(required=False, queryset=Thema.objects.all(), empty_label="alle Themen")
    von = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    bis = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    wer = forms.ChoiceField(required=False, choices=[("", "alle Kolleginnen und Kollegen"), ("ich", "nur meine")])
    q = forms.CharField(required=False, label="Suche")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["art"].choices = [("", "alle Arten")] + art_auswahl(mit_system=True)
        _bootstrap(self)
        for f in self.fields.values():
            f.widget.attrs["class"] = f.widget.attrs.get("class", "") + " form-control-sm form-select-sm"


class AufgabeFormular(forms.ModelForm):
    class Meta:
        model = Aufgabe
        fields = ["titel", "zugewiesen_an", "faellig_am", "unternehmen", "beschreibung"]
        widgets = {
            "faellig_am": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "beschreibung": forms.Textarea(attrs={"rows": 3}),
        }
        labels = {"unternehmen": "Unternehmen (optional)", "beschreibung": "Details"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["zugewiesen_an"].queryset = _benutzer()
        self.fields["zugewiesen_an"].label_from_instance = _name
        self.fields["unternehmen"].widget = forms.HiddenInput()
        _bootstrap(self)

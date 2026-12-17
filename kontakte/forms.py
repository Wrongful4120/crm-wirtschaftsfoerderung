from django import forms
from django.contrib.auth import get_user_model

from adressen.forms import _bootstrap
from adressen.models import Person

from .models import Aktivitaetsart, Kontakt, Thema


def _name(u):
    return u.get_full_name() or u.username


def art_auswahl(mit_system=False, aktuell=None):
    qs = Aktivitaetsart.objects.all()
    if not mit_system:
        qs = qs.filter(ist_system=False)
    return [(a.schluessel, a.name) for a in qs if a.aktiv or a.schluessel == aktuell or mit_system]


class KontaktFormular(forms.ModelForm):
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
        _bootstrap(self)

    def save(self, commit=True):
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

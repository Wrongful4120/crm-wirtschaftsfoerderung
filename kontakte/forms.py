from django import forms
from django.contrib.auth import get_user_model

from adressen.forms import _bootstrap
from adressen.models import Person

from .models import Kontakt, Thema


def _name(u):
    return u.get_full_name() or u.username


class KontaktFormular(forms.ModelForm):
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

    def __init__(self, *args, unternehmen=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["art"].choices = [c for c in Kontakt.ARTEN if c[0] != Kontakt.SERIENMAIL]
        self.fields["notiz"].label = "Was wurde besprochen?"
        self.fields["notiz"].widget.attrs["placeholder"] = (
            "z. B. Anliegen des Unternehmens, Pläne, Probleme, was wir zugesagt haben …"
        )
        self.fields["ergebnis"].widget.attrs["placeholder"] = "z. B. Infos zu Förderprogramm schicken, Termin vereinbaren …"
        self.fields["betreff"].widget.attrs["placeholder"] = "Kurz: worum ging es?"
        if unternehmen is not None:
            self.fields["personen"].queryset = Person.objects.filter(zuordnungen__unternehmen=unternehmen).distinct()
            self.fields["personen"].help_text = "Ansprechpartner dieses Unternehmens"
        else:
            self.fields["personen"].widget.attrs["size"] = 8
        self.fields["personen"].widget = forms.CheckboxSelectMultiple(choices=self.fields["personen"].choices)
        self.fields["themen"].queryset = Thema.objects.filter(aktiv=True)
        self.fields["themen"].widget = forms.CheckboxSelectMultiple(choices=self.fields["themen"].choices)
        self.fields["beteiligte"].queryset = get_user_model().objects.filter(is_active=True)
        self.fields["beteiligte"].label_from_instance = _name
        self.fields["beteiligte"].widget = forms.CheckboxSelectMultiple(choices=self.fields["beteiligte"].choices)
        _bootstrap(self)


class KontaktFilterFormular(forms.Form):
    art = forms.ChoiceField(required=False, choices=[("", "alle Arten")] + Kontakt.ARTEN)
    thema = forms.ModelChoiceField(required=False, queryset=Thema.objects.all(), empty_label="alle Themen")
    von = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    bis = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    wer = forms.ChoiceField(required=False, choices=[("", "alle Kolleginnen und Kollegen"), ("ich", "nur meine")])
    q = forms.CharField(required=False, label="Suche")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap(self)
        for f in self.fields.values():
            f.widget.attrs["class"] = f.widget.attrs.get("class", "") + " form-control-sm form-select-sm"

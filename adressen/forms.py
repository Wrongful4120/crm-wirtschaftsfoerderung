"""Formulare. Die Erfassungsmasken werden aus den Feld-Definitionen und den
Rechten der angemeldeten Person zusammengebaut: Wer ein Feld nicht bearbeiten
darf, bekommt es auch nicht ins Formular."""

from django import forms
from django.contrib.auth import get_user_model

from konfiguration.models import FeldDefinition

from .models import (
    GespeicherterFilter,
    Person,
    Standort,
    Tag,
    Verteiler,
    WZKlasse,
    Zuordnung,
)

ZUSATZ_PREFIX = "zf__"


def _bootstrap(form):
    for name, field in form.fields.items():
        widget = field.widget
        if isinstance(widget, forms.CheckboxInput):
            widget.attrs.setdefault("class", "form-check-input")
        elif isinstance(widget, (forms.CheckboxSelectMultiple, forms.RadioSelect)):
            continue
        elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
            widget.attrs.setdefault("class", "form-select")
        else:
            widget.attrs.setdefault("class", "form-control")


def zusatz_formularfeld(feld: FeldDefinition):
    gemeinsam = {"label": feld.bezeichnung, "required": feld.pflicht, "help_text": feld.hilfetext}
    if feld.feldtyp == FeldDefinition.ZAHL:
        return forms.DecimalField(**gemeinsam)
    if feld.feldtyp == FeldDefinition.DATUM:
        return forms.DateField(widget=forms.DateInput(attrs={"type": "date"}), **gemeinsam)
    if feld.feldtyp == FeldDefinition.JANEIN:
        return forms.NullBooleanField(
            widget=forms.NullBooleanSelect,
            **{**gemeinsam, "required": False},
        )
    if feld.feldtyp == FeldDefinition.AUSWAHL:
        auswahl = [("", "–")] + [(w, w) for w in feld.auswahl_liste()]
        return forms.ChoiceField(choices=auswahl, **gemeinsam)
    if feld.feldtyp == FeldDefinition.MEHRFACH:
        return forms.MultipleChoiceField(
            choices=[(w, w) for w in feld.auswahl_liste()],
            widget=forms.CheckboxSelectMultiple,
            **gemeinsam,
        )
    if feld.feldtyp == FeldDefinition.LANGTEXT:
        return forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), **gemeinsam)
    return forms.CharField(max_length=500, **gemeinsam)


def zusatz_wert_fuer_json(feld, wert):
    if wert in (None, "", []):
        return None
    if feld.feldtyp == FeldDefinition.ZAHL:
        zahl = float(wert)
        return int(zahl) if zahl.is_integer() else zahl
    if feld.feldtyp == FeldDefinition.DATUM:
        return wert.isoformat()
    return wert


class DynamischesFormular(forms.ModelForm):
    """ModelForm mit zusätzlichen Feldern aus den Zusatzfeld-Definitionen."""

    zusatz_definitionen: list = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        werte = (self.instance.zusatzfelder or {}) if self.instance else {}
        for feld in self.zusatz_definitionen:
            name = ZUSATZ_PREFIX + feld.schluessel
            self.fields[name] = zusatz_formularfeld(feld)
            if feld.schluessel in werte:
                self.initial[name] = werte[feld.schluessel]
        if "wz_haupt" in self.fields:
            self.fields["wz_haupt"].queryset = WZKlasse.objects.order_by("pfad")
        if "wz_neben" in self.fields:
            self.fields["wz_neben"].queryset = WZKlasse.objects.order_by("pfad")
            self.fields["wz_neben"].widget.attrs["size"] = 6
        if "tags" in self.fields:
            self.fields["tags"].queryset = Tag.objects.select_related("gruppe")
            self.fields["tags"].widget = forms.CheckboxSelectMultiple(
                choices=self.fields["tags"].choices
            )
            # Neue Tags direkt beim Erfassen anlegen, gleich hinter der Tag-Auswahl
            neu = forms.CharField(
                required=False,
                label="Neuer Tag",
                widget=forms.TextInput(attrs={"placeholder": "+ neuen Tag eintippen (mehrere mit Komma trennen)"}),
            )
            felder = {}
            for name, feld in self.fields.items():
                felder[name] = feld
                if name == "tags":
                    felder["neue_tags"] = neu
            self.fields = felder
        if "betreuer" in self.fields:
            self.fields["betreuer"].queryset = get_user_model().objects.filter(is_active=True)
            self.fields["betreuer"].label_from_instance = lambda u: u.get_full_name() or u.username
        _bootstrap(self)

    def save(self, commit=True):
        obj = super().save(commit=False)
        werte = dict(obj.zusatzfelder or {})
        for feld in self.zusatz_definitionen:
            wert = zusatz_wert_fuer_json(feld, self.cleaned_data.get(ZUSATZ_PREFIX + feld.schluessel))
            if wert is None:
                werte.pop(feld.schluessel, None)
            else:
                werte[feld.schluessel] = wert
        obj.zusatzfelder = werte
        original = self.save_m2m

        def save_m2m():
            original()
            self.tags_anlegen(obj)

        self.save_m2m = save_m2m
        if commit:
            obj.save()
            self.save_m2m()
        return obj

    def tags_anlegen(self, obj):
        """Neue Tags aus dem Feld „Neuer Tag“ anlegen und zuordnen."""
        if "neue_tags" not in self.fields:
            return
        for name in (self.cleaned_data.get("neue_tags") or "").split(","):
            name = " ".join(name.split())[:100]
            if name:
                tag = Tag.objects.filter(name__iexact=name).first() or Tag.objects.create(name=name)
                obj.tags.add(tag)


def baue_formular_klasse(model, feld_zugriffe):
    """Erzeugt eine Formularklasse nur mit den bearbeitbaren Feldern."""
    bearbeitbar = [f.feld for f in feld_zugriffe if f.bearbeitbar]
    modellfelder = {f.name for f in model._meta.get_fields() if getattr(f, "editable", False)}
    system = [f.schluessel for f in bearbeitbar if not f.ist_zusatz and f.schluessel in modellfelder]
    zusatz = [f for f in bearbeitbar if f.ist_zusatz]
    meta = type("Meta", (), {"model": model, "fields": system})
    return type(
        f"{model.__name__}Formular",
        (DynamischesFormular,),
        {"Meta": meta, "zusatz_definitionen": zusatz},
    )


class StandortFormular(forms.ModelForm):
    class Meta:
        model = Standort
        fields = [
            "art",
            "bezeichnung",
            "strasse",
            "hausnummer",
            "plz",
            "ort",
            "ortsteil",
            "land",
            "breitengrad",
            "laengengrad",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "breitengrad" in self.fields:
            self.fields["breitengrad"].help_text = "Optional; wird später für die Karte genutzt."
        _bootstrap(self)


class ErstStandortFormular(StandortFormular):
    """Adresse beim Anlegen eines neuen Unternehmens."""

    class Meta(StandortFormular.Meta):
        fields = ["strasse", "hausnummer", "plz", "ort", "ortsteil"]


class ZuordnungFormular(forms.ModelForm):
    class Meta:
        model = Zuordnung
        fields = ["funktion", "abteilung", "hauptkontakt", "von", "bis"]
        widgets = {
            "von": forms.DateInput(attrs={"type": "date"}),
            "bis": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap(self)


class PersonVerknuepfenFormular(forms.Form):
    person = forms.ModelChoiceField(
        queryset=Person.objects.all(), label="Vorhandene Person", required=True
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap(self)


class FilterSpeichernFormular(forms.ModelForm):
    class Meta:
        model = GespeicherterFilter
        fields = ["name", "fuer_alle"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap(self)


class VerteilerFormular(forms.ModelForm):
    class Meta:
        model = Verteiler
        fields = ["name", "zweck", "art", "verantwortlich", "filter", "empfaenger", "funktion_enthaelt"]
        widgets = {"zweck": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            from django.db.models import Q

            self.fields["filter"].queryset = GespeicherterFilter.objects.filter(
                Q(besitzer=user) | Q(fuer_alle=True)
            )
        self.fields["verantwortlich"].label_from_instance = lambda u: u.get_full_name() or u.username
        _bootstrap(self)


class InVerteilerFormular(forms.Form):
    verteiler = forms.ModelChoiceField(
        queryset=Verteiler.objects.filter(art=Verteiler.ART_FEST), label="Fester Verteiler"
    )
    empfaenger = forms.ChoiceField(choices=Verteiler.EMPFAENGER, label="Wen übernehmen?")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap(self)


class SerienmailAuswahlFormular(forms.Form):
    name = forms.CharField(
        max_length=100, label="Name für diese Empfängerliste",
        widget=forms.TextInput(attrs={"placeholder": "z. B. Einladung Netzwerktreffen Industrie"}),
    )
    empfaenger = forms.ChoiceField(choices=Verteiler.EMPFAENGER, label="Wen anschreiben?")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap(self)


class ImportFormular(forms.Form):
    datei = forms.FileField(label="Excel-Datei (.xlsx)")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap(self)


__all__ = [
    "baue_formular_klasse",
    "StandortFormular",
    "ErstStandortFormular",
    "ZuordnungFormular",
    "PersonVerknuepfenFormular",
    "FilterSpeichernFormular",
    "VerteilerFormular",
    "InVerteilerFormular",
    "ImportFormular",
]

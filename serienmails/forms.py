from django import forms

from adressen.forms import _bootstrap

from .models import Serienmail


class SerienmailFormular(forms.ModelForm):
    """Schritt 3: Inhalt der Mail."""

    class Meta:
        model = Serienmail
        fields = ["betreff", "text", "absender_name", "absender_email", "titel"]
        widgets = {"text": forms.Textarea(attrs={"rows": 14})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["betreff"].required = True
        self.fields["text"].required = True
        self.fields["betreff"].widget.attrs["placeholder"] = "z. B. Neue Förderprogramme für {{unternehmen}}"
        _bootstrap(self)


class AdressatFormular(forms.ModelForm):
    """Schritt 2: Wer bekommt bei jedem Unternehmen die Mail?"""

    class Meta:
        model = Serienmail
        fields = ["adressat", "funktion_enthaelt"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap(self)


class TestmailFormular(forms.Form):
    an = forms.EmailField(label="Testmail an")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap(self)

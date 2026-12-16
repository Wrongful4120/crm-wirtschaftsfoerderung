from django import forms

from adressen.forms import _bootstrap

from .models import Serienmail


class SerienmailFormular(forms.ModelForm):
    class Meta:
        model = Serienmail
        fields = ["titel", "verteiler", "absender_name", "absender_email", "betreff", "text"]
        widgets = {"text": forms.Textarea(attrs={"rows": 14})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap(self)


class TestmailFormular(forms.Form):
    an = forms.EmailField(label="Testmail an")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap(self)

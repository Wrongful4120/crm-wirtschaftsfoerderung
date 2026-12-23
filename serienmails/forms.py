from django import forms

from adressen.forms import _bootstrap

from .models import Serienmail


class InhaltFormular(forms.ModelForm):
    """Reiter „Inhalt“: Arbeitstitel, Betreff, Absender und der formatierte Text (oder HTML)."""

    class Meta:
        model = Serienmail
        fields = ["titel", "betreff", "absender_name", "absender_email", "inhalt_html", "editor_modus"]
        widgets = {"inhalt_html": forms.Textarea(attrs={"rows": 18, "spellcheck": "false"}), "editor_modus": forms.HiddenInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["betreff"].required = False  # Entwurf darf unvollständig sein; geprüft wird vor dem Versand
        self.fields["betreff"].widget.attrs["placeholder"] = "z. B. Neue Förderprogramme für {{unternehmen}}"
        self.fields["titel"].widget.attrs["placeholder"] = "nur intern, z. B. Newsletter Januar"
        _bootstrap(self)


class TestmailFormular(forms.Form):
    an = forms.EmailField(label="Testmail an")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap(self)

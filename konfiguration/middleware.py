from urllib.parse import urlencode

from django.shortcuts import redirect

OFFEN = ("/anmelden/", "/static/", "/newsletter/abmelden/")


class AnmeldungErforderlichMiddleware:
    """Alle Seiten außer der Anmeldung erfordern eine Anmeldung."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated and not request.path.startswith(OFFEN):
            return redirect("/anmelden/?" + urlencode({"next": request.get_full_path()}))
        return self.get_response(request)

from django import template

register = template.Library()


@register.filter
def ist_liste(wert):
    return isinstance(wert, (list, tuple))


@register.filter
def farbe(obj):
    return getattr(obj, "farbe", "secondary")


@register.filter
def zf_param(params, name):
    """Liest einen Zusatzfeld-Parameter aus request.GET, z. B. zf_ausbildung."""
    return params.get(name, "")


@register.simple_tag
def concat(*teile):
    return "".join(str(t) for t in teile)


@register.filter
def benutzername(user):
    if not user:
        return "System"
    return user.get_full_name() or user.username

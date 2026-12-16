from django.db.models.signals import m2m_changed
from django.dispatch import receiver

from .models import Rolle


@receiver(m2m_changed, sender=Rolle.benutzer.through)
def admin_rechte_abgleichen(sender, instance, action, pk_set, **kwargs):
    """Wer eine Rolle mit 'Administration' bekommt, darf auch in die Einstellungen."""
    if action != "post_add":
        return
    from django.contrib.auth import get_user_model

    User = get_user_model()
    if isinstance(instance, Rolle):
        if instance.ist_admin:
            User.objects.filter(pk__in=pk_set).update(is_staff=True, is_superuser=True)
    elif Rolle.objects.filter(pk__in=pk_set, ist_admin=True).exists():
        User.objects.filter(pk=instance.pk).update(is_staff=True, is_superuser=True)

"""Einfache Design-Vorlagen für Serienmails.

Mailprogramme verstehen nur einfaches HTML mit Inline-Styles und Tabellen,
deshalb sind die Vorlagen bewusst schlicht. Eine Vorlage wird beim Auswählen
in den Editor übernommen und kann dort frei geändert werden.
"""

_RAHMEN = (
    '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f5f7;padding:24px 0">'
    '<tr><td align="center">'
    '<table role="presentation" width="600" cellpadding="0" cellspacing="0" '
    'style="max-width:600px;width:100%;background:#ffffff;border-radius:10px;font-family:Arial,Helvetica,sans-serif;'
    'font-size:15px;line-height:1.55;color:#1d1d1f">{inhalt}</table></td></tr></table>'
)

VORLAGEN = [
    (
        "schlicht",
        "Schlicht",
        "Nur Text, wirkt wie eine persönliche Mail.",
        "<p>{{briefanrede}},</p><p>hier steht Ihr Text.</p><p>Mit freundlichen Grüßen<br>Ihre Wirtschaftsförderung</p>",
    ),
    (
        "newsletter",
        "Newsletter",
        "Farbige Kopfzeile, Überschrift, Text und Fußzeile.",
        _RAHMEN.format(
            inhalt=(
                '<tr><td style="background:#0a66d8;color:#ffffff;padding:20px 28px;border-radius:10px 10px 0 0;'
                'font-size:13px;letter-spacing:.04em;text-transform:uppercase">Wirtschaftsförderung · Newsletter</td></tr>'
                '<tr><td style="padding:28px">'
                '<h2 style="margin:0 0 12px;font-size:22px">Überschrift des Newsletters</h2>'
                "<p>{{briefanrede}},</p>"
                "<p>hier steht der erste Abschnitt. Schreiben Sie kurz, worum es geht.</p>"
                '<h3 style="margin:20px 0 6px;font-size:17px">Thema 1</h3><p>Text zum ersten Thema.</p>'
                '<h3 style="margin:20px 0 6px;font-size:17px">Thema 2</h3><p>Text zum zweiten Thema.</p>'
                "<p>Mit freundlichen Grüßen<br>Ihre Wirtschaftsförderung</p></td></tr>"
                '<tr><td style="padding:16px 28px;border-top:1px solid #e4e4e9;font-size:12px;color:#6e6e73">'
                "Wirtschaftsförderung · Musterstraße 1 · 00100 Musterstadt</td></tr>"
            )
        ),
    ),
    (
        "einladung",
        "Einladung",
        "Termin-Kasten und auffälliger Knopf zur Anmeldung.",
        _RAHMEN.format(
            inhalt=(
                '<tr><td style="padding:28px">'
                '<p style="margin:0 0 6px;font-size:13px;color:#0a66d8;text-transform:uppercase;letter-spacing:.04em">Einladung</p>'
                '<h2 style="margin:0 0 16px;font-size:24px">Name der Veranstaltung</h2>'
                "<p>{{briefanrede}},</p>"
                "<p>wir laden Sie und {{unternehmen}} herzlich ein.</p>"
                '<table role="presentation" cellpadding="0" cellspacing="0" style="background:#f4f5f7;border-radius:8px;margin:16px 0;width:100%">'
                '<tr><td style="padding:14px 18px"><strong>Wann:</strong> Datum, Uhrzeit<br><strong>Wo:</strong> Ort, Adresse</td></tr></table>'
                '<p style="margin:22px 0"><a href="https://wirtschaftsfoerderung.example/anmeldung" '
                'style="background:#0a66d8;color:#ffffff;text-decoration:none;padding:12px 22px;border-radius:8px;display:inline-block">'
                "Jetzt anmelden</a></p>"
                "<p>Mit freundlichen Grüßen<br>Ihre Wirtschaftsförderung</p></td></tr>"
            )
        ),
    ),
]

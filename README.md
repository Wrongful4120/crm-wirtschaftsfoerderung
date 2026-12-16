# CRM für die Wirtschaftsförderung (Prototyp)

Ein CRM, das Schritt für Schritt für die Arbeit von Wirtschaftsförderungen entsteht.
**Stufe 1** ist die Adressverwaltung: Unternehmen, Standorte, Ansprechpartner,
Branchen nach WZ 2025, Tags, frei definierbare Zusatzfelder, Filter, Verteiler und
Rollen mit einstellbarer Sichtbarkeit.

> **Nur Demo-Daten.** Alle Unternehmen, Personen und Adressen sind erfunden.
> Postleitzahlen beginnen mit `00` (in Deutschland nicht vergeben), alle
> Mailadressen enden auf `.example`. Mails gehen ausschließlich an ein lokales
> Testpostfach (Mailpit); nichts verlässt den Rechner.

## Starten unter Windows

### Einmalig: Docker Desktop installieren

1. [Docker Desktop für Windows](https://docs.docker.com/desktop/setup/install/windows-install/) herunterladen und installieren.
   Bei der Installation die Voreinstellung „WSL 2“ beibehalten. Danach ggf. neu starten.
2. Docker Desktop öffnen und warten, bis unten links „Engine running“ steht.

### Einmalig: Code herunterladen

1. Auf GitHub im Repository oben auf den grünen Knopf **Code** klicken, dann **Download ZIP**.
2. Die ZIP-Datei entpacken, z. B. nach `Dokumente\crm-wirtschaftsfoerderung`.

### Jedes Mal: starten und stoppen

- **Starten:** im entpackten Ordner doppelt auf `start.bat` klicken.
  Beim ersten Mal lädt Docker einige Minuten lang alles herunter. Danach öffnet sich
  der Browser mit <http://localhost:8000>. Falls die Seite noch nicht lädt, kurz warten und neu laden.
- **Stoppen:** das schwarze Fenster schließen oder `stopp.bat` doppelklicken.
  Die Daten bleiben erhalten.
- **Alles zurücksetzen** (frische Demo-Daten): in einer Eingabeaufforderung im Ordner
  `docker compose down -v` ausführen und dann wieder `start.bat`.

### Demo-Zugänge

| Benutzer | Passwort | Rolle | Sieht |
| --- | --- | --- | --- |
| `admin` | `demo-admin-2026` | Administration | alles, inkl. Einstellungen |
| `bestandspflege` | `demo-bp-2026` | Bestandspflege | alle Reiter, keine Einstellungen |
| `assistenz` | `demo-assistenz-2026` | Assistenz | keine „Weiteren Angaben“, keinen Verlauf; einige Felder nur lesend |

Die Passwörter sind nur für den lokalen Prototyp gedacht und müssen vor jedem
echten Einsatz geändert werden.

### Was läuft wo?

| Adresse | Was |
| --- | --- |
| <http://localhost:8000> | das CRM |
| <http://localhost:8025> | Testpostfach (Mailpit), fängt alle Mails ab |

## Was Stufe 1 kann

- **Unternehmen** mit Stammdaten, Branche (WZ 2025, Haupt- und Nebencodes), Beschäftigten,
  automatisch berechneter Größenklasse (EU-Definition), Status, Betreuer/in.
- **Standorte** (Hauptsitz, Niederlassung, Werk …) mit Ortsteil/Gewerbegebiet und Koordinaten für die spätere Karte.
- **Personen** einmal erfassen und mehreren Unternehmen zuordnen (Funktion, Hauptkontakt, Zeitraum).
- **Tags** in Gruppen (z. B. Netzwerke, Themen) und **Zusatzfelder** (Text, Zahl, Datum,
  Ja/Nein, Auswahl, Mehrfachauswahl), die die Administration ohne Programmierung anlegt.
- **Filter** auf alle Felder inkl. Zusatzfeldern und Tags (und/oder), als Link teilbar,
  speicherbar, als Excel exportierbar.
- **Verteiler**: fest (handverlesen) oder dynamisch (aus gespeichertem Filter, aktualisiert sich selbst).
  Abgemeldete Personen und Personen ohne Mail werden automatisch ausgeschlossen.
- **Rollen und Sichtbarkeit**: pro Rolle Reiter ein- und ausblenden, pro Feld
  „ausgeblendet“, „nur lesen“ oder „bearbeiten“ (Einstellungen → Wer sieht was?).
- **Dublettenprüfung** beim Anlegen, **Änderungsprotokoll** für Unternehmen und Personen.
- **Excel-Import** mit Vorlage (Einstellungen → Daten).

## Branchenkatalog WZ 2025

Mitgeliefert ist ein **Auszug** (Abschnitte, wichtige Abteilungen und einige Gruppen)
in `adressen/daten/wz2025_auszug.tsv`. Für den Echtbetrieb die vollständige
Gliederung des Statistischen Bundesamts in dasselbe Format bringen
(Code, Bezeichnung, Ebene, übergeordneter Code; Tab-getrennt) und laden:

```
docker compose exec web python manage.py lade_wz --datei /pfad/zur/datei.tsv
```

## Für Entwickler

- Python 3.13, Django 5.2 LTS, PostgreSQL 17, Bootstrap 5, htmx.
- Ohne Docker: `pip install -r requirements.txt`, dann
  `python manage.py migrate && python manage.py demo_daten && python manage.py runserver`
  (nutzt SQLite, wenn `DATABASE_URL` nicht gesetzt ist).
- Tests: `python manage.py test tests`
- Aufbau:
  - `konfiguration/`: Rollen, Reiter, Feld-Definitionen, Feldrechte (`rechte.py` berechnet, wer was sieht)
  - `adressen/`: Unternehmen, Standorte, Personen, Tags, WZ, Filter, Verteiler, Import/Export
  - Zusatzfelder liegen als JSON am Datensatz (`zusatzfelder`), ihre Definition in `FeldDefinition`.

## Nächste Stufen

1. Kontakthistorie (Telefonate, Vor-Ort-Besuche, Notizen) und Serienmails
2. Aufgaben, Administration, Mail- und Kalenderanbindung (SMTP/IMAP, optional Microsoft 365)
3. Veranstaltungen
4. Workflows, Flächenmanagement, Karte mit öffentlichem Link

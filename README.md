# CRM für die Wirtschaftsförderung (Prototyp)

Ein CRM, das Schritt für Schritt für die Arbeit von Wirtschaftsförderungen entsteht.

- **Stufe 1, Adressverwaltung:** Unternehmen, Standorte, Ansprechpartner,
  Branchen nach WZ 2025, Tags, frei definierbare Zusatzfelder, Filter, Verteiler und
  Rollen mit einstellbarer Sichtbarkeit.
- **Stufe 2, Aktivitäten und Serienmails:** Telefonate, Vor-Ort-Besuche, Termine,
  Mails und Notizen dokumentieren, Wiedervorlagen, Serienmails an Verteiler mit
  Vorschau, Testmail, Abmeldelink und Versandprotokoll.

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

## Neue Version einspielen (Schritt für Schritt)

1. Im Fenster der alten Version `stopp.bat` doppelklicken (oder das schwarze Fenster schließen).
2. Die neue Version als ZIP herunterladen (Link bekommst du von Claude, er zeigt direkt auf den richtigen Zweig).
3. ZIP entpacken, im entpackten Ordner `start.bat` doppelklicken. Das Skript stoppt eine eventuell
   noch laufende alte Version selbst und baut die neue.
4. Prüfen: unten auf jeder Seite (und auf der Anmeldeseite) steht „Version: …“ mit Datum.

## Kurzanleitung: die häufigsten Aufgaben

1. **Telefonat, Besuch oder Notiz festhalten:** oben rechts „+ Aktivität“ (oder auf der Firmenseite);
   das Formular gleitet von rechts herein.
   Links sofort losschreiben (Art, Titel, Inhalt). Rechts unter „Beteiligt“ ein paar Buchstaben
   tippen und Firmen oder Personen anklicken, gern mehrere, auch aus verschiedenen Firmen.
   Ohne Zuordnung Gespeichertes steht unter „Aktivitäten“ → „nur ohne Zuordnung“.
2. **Firma oder Person finden:** oben im Menü ins Suchfeld tippen, Vorschläge erscheinen sofort.
3. **Unternehmen filtern:** Unternehmensliste → „⚙ Filter“ (mehrere Branchen, UND/ODER, rote Ausschlüsse).
4. **Serienmail:** Menü „Serienmails“ → „+ Neue Serienmail“. Drei Reiter in beliebiger Reihenfolge:
   **Inhalt** (Arbeitstitel, Betreff, Editor mit Fett/Kursiv/Größe, Platzhalter, Design-Vorlagen oder
   eigenes HTML), **Zielgruppe** (oben „Kontakte“ oder „Unternehmen“ anschreiben; links
   Unternehmenskriterien wie Branche, Beschäftigte, Ort, Tags, rechts Kontaktkriterien wie Hauptkontakt,
   Funktion, Verteiler; beide gelten zusammen; Schalter für Ersatzadresse; nicht erreichbare ein-/ausblenden) und **Vorschau und Versand** (Vorschau je Empfänger, ohne Zielgruppe mit Beispieldaten,
   Testmail, Versand). Alternativ in der Unternehmensliste filtern und „Serienmail an …“ klicken.
5. **Aufgabe an Kolleg:innen geben:** beim Erfassen einer Aktivität im blauen Kasten „📌 Aufgabe …“
   Person, Text und Datum wählen. Oder Menü „Aufgaben“ → „+ Neue Aufgabe“. Die Person bekommt eine Mail
   (im Prototyp nur ins Testpostfach) und sieht die Zahl offener Aufgaben gelb im Menü. Abhaken mit ✓.
6. **Mail aus Outlook übernehmen:** Mail aus Outlook auf den Desktop ziehen (es entsteht eine .msg-Datei),
   dann „Aktivitäten“ → „📥 Mail importieren“ und die Datei ins Feld ziehen. Das CRM erkennt bekannte
   Personen und Firmen über die Mailadresse; Unbekannte kann man direkt als Person anlegen.
7. **Eigene Aktivitätsarten, Felder und Themen:** Einstellungen → „Aktivitätsarten“ (Name, Symbol, ob Dauer/Ort
   abgefragt werden). In einer Art unten „Eigene Felder“ ergänzen, z. B. „Messe“ oder „Teilnehmerzahl“;
   sie erscheinen nur bei dieser Art. Neue Themen kann jede Person direkt beim Erfassen eintippen.

Spalten der Liste stellt jede Person über „▦ Spalten“ selbst ein; die Administration kann dort
den Standard für alle festlegen.

## Versionen

Die laufende Version steht unten auf jeder Seite und auf der Anmeldeseite.

- **2.8** (26.12.2026): Zielgruppe mit getrennten Unternehmens- und Kontaktkriterien, die zusammenwirken,
  Wahl „Kontakte“ oder „Unternehmen“ anschreiben, Ersatzadresse, Trefferliste mit Erreichbarkeit.
- **2.7** (23.12.2026): Serienmail überarbeitet: Reiter Inhalt, Zielgruppe, Vorschau in freier Reihenfolge,
  Editor mit Formatierung und HTML-Modus, drei Design-Vorlagen, Vorschau mit Beispieldaten,
  einfache Zielgruppe (Branche, Beschäftigte, Ort, Tags, Verteiler).
- **2.6** (22.12.2026): Feste Merkmale (Ausbildungsbetrieb, exportorientiert, Flächenbedarf, Förderthemen,
  interne Einschätzung) entfernt, neue Tags direkt beim Erfassen anlegen. Aktivität mit Titel und Inhalt,
  ohne „vertraulich“, mit mehreren Beteiligten aus verschiedenen Firmen. Firmenseite trennt direkte Aktivitäten
  von Breitenaktionen. Serienmail-Assistent in vier Schritten mit Zielgruppe aus Bausteinen.
- **2.5** (17.12.2026): Neue Oberfläche: Seitenleiste links, ruhiges helles Design, Aktivität erfassen
  und Filter als Seitenpanel von rechts, Kennzahl-Kacheln auf der Firmenseite.
- **2.4** (17.12.2026): Aufgaben an Kolleg:innen mit Mail-Benachrichtigung, Mail-Import per Drag & Drop
  (.msg und .eml) mit Abgleich über die Mailadresse, eigene Felder je Aktivitätsart.
- **2.3** (17.12.2026): „Aktivität“ statt „Kontakt“, erst schreiben und später zuordnen,
  Suchvorschläge beim Tippen, Aktivitätsarten konfigurierbar, neue Themen beim Erfassen.
- **2.2** (17.12.2026): Filterbereich mit UND/ODER und Ausschlüssen, Spaltenauswahl, Serienmail aus der Liste.
- **2.1** (16.12.2026): Übersicht oben auf der Firmenseite, Liste mit letzter Aktivität.
- **2.0** (16.12.2026): Stufe 2, Aktivitäten und Serienmails.
- **1.0** (16.12.2026): Stufe 1, Adressverwaltung.

## Was Stufe 2 kann

- **So erfassen Sie ein Telefonat oder einen Besuch:** Unternehmen öffnen, oben auf
  „☎ Telefonat erfassen“ oder „🏭 Besuch erfassen“ klicken, Betreff und unter
  „Was wurde besprochen?“ den Inhalt eintragen, „Aktivität speichern“.
- **Übersicht oben auf jeder Unternehmens- und Personenseite**: letzter persönlicher Kontakt
  (rot, wenn noch nie oder lange her), letzte Serienmail, Anzahl der Kontakte, offene Wiedervorlagen.
- **Getrennte Historie**: „Direkt mit diesem Unternehmen“ und „Breitenaktionen“ (Serienmails).
- **Unternehmensliste** mit Spalten „Letzte Aktivität“ und „Letzte Serienmail“;
  die Filterleiste lässt sich mit „☰ Filter“ ein- und ausklappen.
- **Aktivitäten** als eigener Reiter bei jedem Unternehmen und jeder Person:
  Telefonat, Vor-Ort-Besuch, Termin, Mail gesendet/erhalten, Notiz; mit Gesprächspartnern,
  Themen (z. B. Fördermittel, Flächensuche), Notiz, nächsten Schritten, beteiligten Kollegen.
- **Vertrauliche Kontakte**: Inhalt sehen nur die erfassende Person, Beteiligte und die Administration.
- **Wiedervorlagen**: Erinnerungsdatum am Kontakt; die Seite „Kontakte“ zeigt die eigenen fälligen.
- **Seite „Kontakte“**: alle Kontakte filterbar nach Art, Thema, Zeitraum, Person.
- **Unternehmensliste**: Spalte „Letzter Kontakt“ und Filter „kein persönlicher Kontakt seit 6/12/24 Monaten / noch nie“.
- **Serienmails** an feste oder dynamische Verteiler: Platzhalter ({{briefanrede}}, {{unternehmen}} …),
  Vorschau, Testmail, Versand mit Bestätigung, Versandprotokoll, Abmeldelink (ohne Anmeldung nutzbar),
  automatischer Eintrag in der Aktivitäten. Abgemeldete Personen werden künftig ausgeschlossen.
- **Versandrecht pro Rolle**: Entwürfe dürfen alle anlegen, versenden nur Rollen mit Haken
  „Darf Serienmails versenden“ (Einstellungen → Rollen).
- **Sicherheitsgurt im Prototyp**: Mails gehen nur an das Testpostfach und nur an Adressen auf `.example`
  (abschaltbar über `SERIENMAIL_NUR_EXAMPLE=0`, erst im Echtbetrieb).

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
  - `kontakte/`: Aktivitäten, Themen, Wiedervorlagen
  - `serienmails/`: Serienmails, Versand (`versand.py`), Empfänge und Abmeldungen
  - Zusatzfelder liegen als JSON am Datensatz (`zusatzfelder`), ihre Definition in `FeldDefinition`.

## Nächste Stufen

1. Stufe 3: Aufgaben, Administration, Mail- und Kalenderanbindung (SMTP/IMAP, optional Microsoft 365)
2. Stufe 4: Veranstaltungen
3. Stufe 5: Workflows, Flächenmanagement, Karte mit öffentlichem Link

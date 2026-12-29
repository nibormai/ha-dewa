<img src="https://raw.githubusercontent.com/nibormai/ha-dewa/main/custom_components/dewa/brand/icon.png" alt="Wassertropfen mit Blitz" width="96">

# DEWA für Home Assistant (inoffiziell)

[English instructions](https://github.com/nibormai/ha-dewa/blob/main/README.md)

Holt einmal täglich den Strom- und Wasserverbrauch von der DEWA-Website (Dubai) in Home Assistant.
Dieses Projekt gehört nicht zu DEWA und wird von DEWA nicht unterstützt.

> **Datenschutz:** Alles läuft lokal in deinem eigenen Home Assistant. Benutzername und Passwort gehen nur zur
> Anmeldung an `www.dewa.gov.ae`. Der Entwickler erhält keine Daten.

Die Integration selbst ist auf Englisch. Die Namen der Knöpfe stehen hier so, wie sie in der englischen Oberfläche
heißen.

## Voraussetzungen

- Home Assistant ab 2026.10 (getestet mit 2026.10.4)
- DEWA-Smart-Meter
- Anmeldung bei DEWA mit **Benutzername und Passwort**. UAE PASS wird nicht unterstützt.

## Installation über den Marketplace (früher HACS)

1. Marketplace öffnen, „DEWA (unofficial)“ suchen und herunterladen.
2. Home Assistant neu starten.
3. **Settings → Devices & services → Add integration → DEWA (unofficial)** öffnen.
4. Benutzername und Passwort eingeben. Bei mehreren Konten eines auswählen.

Falls die Suche nichts findet, zuerst das Repository hinzufügen: oben rechts im Drei-Punkte-Menü **Custom repositories**
wählen, `https://github.com/nibormai/ha-dewa` eintragen, Typ **Integration** wählen und hinzufügen. Danach mit Schritt 1
beginnen.

## Installation von Hand

Den Ordner `custom_components/dewa` nach `/config/custom_components/dewa` kopieren, Home Assistant neu starten und oben
bei Schritt 3 weitermachen.

## Energie-Dashboard einrichten

Home Assistant bietet sowohl die Statistiken als auch die Sensoren dieser Integration an. Wähle die **Statistiken**.
Ihr Name endet mit deiner Kontonummer:

| Energie-Dashboard | Das auswählen | Nicht auswählen |
|---|---|---|
| Strom | **DEWA electricity** *(Kontonummer)* | DEWA Electricity total |
| Wasser | **DEWA water** *(Kontonummer)* | DEWA Water total |

1. **Energy** öffnen und oben rechts auf den Stift klicken.
2. Reiter **Electricity**: unter „Electricity grid“ auf **Add grid connection** klicken. Im Feld „Energy imported from
   grid“ **DEWA electricity …** wählen und speichern. „Energy exported to grid“ bleibt leer.
3. Reiter **Water**: unter „Water consumption“ auf **Add water source** klicken, **DEWA water …** wählen und speichern.

Gut zu wissen:

- Home Assistant schlägt eventuell „DEWA Electricity total“ oder „DEWA Water total“ als fehlende Zähler vor. Dort auf
  **Dismiss** klicken. Sonst wird der Verbrauch doppelt und am falschen Tag gezählt.
- **Der aktuelle Tag zeigt immer 0 an.** Sein Verbrauch wird am Folgetag nach dem Abruf am Morgen ergänzt. Das ist kein
  Fehler: DEWA liefert die Daten nicht früher. Geh einen Tag zurück oder wähle „This month“, um Werte zu sehen.
- Ein ganzer Tag erscheint als ein Balken um 0 Uhr, weil nur Tageswerte abgerufen werden.

## Sensoren

Für eigene Dashboards und Automationen.

| Sensor | Bedeutung |
|---|---|
| Electricity / Water yesterday | Verbrauch des Vortags, in kWh und m³ |
| Electricity / Water this month | Summe des Kalendermonats, in dem „gestern“ liegt |
| Electricity / Water last month | Summe des Kalendermonats davor |
| Electricity / Water total | Summe aller gespeicherten Tage seit dem Einzug |
| Data up to | Neuester Tag, für den Strom und Wasser vorliegen |
| Status | Aktuell, wartet auf DEWA oder letzter Abruf fehlgeschlagen |
| Fetch missing data (Knopf) | Holt fehlende Werte sofort, siehe unten |

- Am Monatsersten zeigt „this month“ noch den vollen alten Monat, weil „gestern“ dazugehört.
- DEWA rechnet nicht nach Kalendermonat ab. Die Monatswerte weichen deshalb von der Rechnung ab.

## Wann wird abgerufen?

- Täglich zwischen 6:00 und 6:29 Uhr Dubai-Zeit. Die Minute ist je Installation fest.
- DEWA veröffentlicht das Wasser manchmal später als den Strom. Was schon da ist, wird sofort angezeigt. Solange etwas
  fehlt oder DEWA nicht erreichbar ist, folgt alle 2 Stunden ein neuer Versuch.
- Wer nicht warten will, drückt den Knopf **Fetch missing data**. Er meldet sich nur bei DEWA an, wenn Werte von
  gestern fehlen und der letzte Abruf mindestens 15 Minuten her ist. Sonst sagt er, warum er nichts tut. Kein Wert
  wird doppelt gezählt.
- Ein Neustart von Home Assistant löst keine neue Anmeldung aus, wenn der Vortag schon vorliegt.
- Lehnt DEWA das Passwort ab, stoppt der Abruf, bis du ein neues eingibst.

## Wenn etwas nicht mehr geht

Home Assistant zeigt eine Meldung unter **Settings → System → Repairs**:

- **Passwort abgelehnt:** Du wirst gebeten, dich neu anzumelden. Die gespeicherten Werte bleiben.
- **„DEWA: website cannot be read“:** Der Abruf klappt seit mindestens zwei Tagen nicht, zum Beispiel weil DEWA die
  Website geändert hat.
- **„DEWA has not published new data for days“:** Die Anmeldung klappt, aber DEWA hat seit fünf Tagen nichts Neues
  veröffentlicht.

Die letzten beiden Meldungen verschwinden von selbst. Ist DEWA nur ein bis zwei Tage im Rückstand, gibt es keine Meldung:
Der Sensor **Status** zeigt dann „Waiting for new data from DEWA“, und die fehlenden Tage werden nachgetragen, sobald sie
da sind.

## Datenschutz

- Es gibt keinen Server und kein Tracking. Die Integration spricht nur mit `www.dewa.gov.ae`.
- Home Assistant speichert Benutzername und Passwort unverschlüsselt in seinem Konfigurationsordner. Backups
  entsprechend schützen.
- DEWA liefert Werte pro Adresse, auch die früherer Mieter. Werte von vor dem Einzugsdatum werden verworfen.

## Einschränkungen

- DEWA bietet dafür keine offizielle Schnittstelle an. Ändert DEWA die Website, kann der Abruf ausfallen.
- Bitte vor der Nutzung die Nutzungsbedingungen von DEWA prüfen.

# DEWA für Home Assistant (inoffiziell)

Holt einmal täglich den Strom- und Wasserverbrauch von der DEWA-Website (Dubai) in Home Assistant.
Dieses Projekt gehört nicht zu DEWA und wird von DEWA nicht unterstützt.

## Voraussetzungen

- Home Assistant ab 2026.10 (getestet mit 2026.10.4)
- DEWA-Smart-Meter
- Anmeldung bei DEWA mit **Benutzername und Passwort**. UAE PASS wird nicht unterstützt.

## Installation über den Marktplatz (früher HACS)

1. Marktplatz öffnen, oben rechts im Drei-Punkte-Menü **Benutzerdefinierte Repositories** wählen.
2. `https://github.com/nibormai/ha-dewa` eintragen, Typ **Integration**, hinzufügen.
3. „DEWA (unofficial)“ suchen, herunterladen und Home Assistant neu starten.
4. **Einstellungen → Geräte & Dienste → Integration hinzufügen → DEWA (unofficial)**
5. Benutzername und Passwort eingeben. Bei mehreren Konten eines auswählen.

## Installation von Hand

1. Den Ordner `custom_components/dewa` nach `/config/custom_components/dewa` in Home Assistant kopieren,
   zum Beispiel mit „Samba share“ oder „File editor“.
2. Home Assistant neu starten.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen → DEWA (unofficial)**
4. Benutzername und Passwort eingeben. Bei mehreren Konten eines auswählen.

## Sensoren

| Sensor | Bedeutung |
|---|---|
| Strom / Wasser gestern | Verbrauch des Vortags, in kWh und m³ |
| Strom / Wasser Monat | Summe des Kalendermonats, in dem „gestern“ liegt |
| Strom / Wasser Vormonat | Summe des Kalendermonats davor |
| Strom / Wasser gesamt | Summe aller gespeicherten Tage seit dem Einzug |
| Daten bis | Neuester Tag, den DEWA veröffentlicht hat |

- Am Monatsersten zeigt „Monat“ noch den vollen alten Monat, weil „gestern“ dazugehört.
- DEWA rechnet nicht nach Kalendermonat ab. Die Monatswerte weichen deshalb von der Rechnung ab.

## Energie-Dashboard

Im Energie-Dashboard die Statistiken **„DEWA electricity …“** und **„DEWA water …“** auswählen, nicht die Sensoren.
Nur die Statistiken buchen den Verbrauch auf den Tag, an dem er entstanden ist.
Ein ganzer Tag steht dabei in der Stunde ab 0 Uhr, weil nur Tageswerte abgerufen werden.

## Wann wird abgerufen?

- Täglich zwischen 6:00 und 6:29 Uhr Dubai-Zeit. Die Minute ist je Installation fest.
- Fehlt der Vortag noch oder ist DEWA nicht erreichbar, folgt alle 2 Stunden ein neuer Versuch.
- Ein Neustart von Home Assistant löst keine neue Anmeldung aus, wenn der Vortag schon vorliegt.
- Lehnt DEWA das Passwort ab, stoppt der Abruf, bis du ein neues Passwort eingibst.

## Datenschutz

- Alles läuft lokal. Zugangsdaten gehen nur an `www.dewa.gov.ae`.
- Home Assistant speichert Zugangsdaten unverschlüsselt in seinem Konfigurationsordner. Backups entsprechend schützen.
- DEWA liefert Werte pro Adresse, auch die früherer Mieter. Werte von vor dem Einzugsdatum werden verworfen.

## Einschränkungen

- DEWA bietet dafür keine offizielle Schnittstelle an. Ändert DEWA die Website, kann der Abruf ausfallen.
- Bitte vor der Nutzung die Nutzungsbedingungen von DEWA prüfen.

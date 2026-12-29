<img src="https://raw.githubusercontent.com/nibormai/ha-dewa/main/custom_components/dewa/brand/icon.png" alt="Water drop with a lightning bolt" width="96">

# DEWA for Home Assistant (unofficial)

[Deutsche Anleitung](https://github.com/nibormai/ha-dewa/blob/main/README.de.md)

Reads your daily electricity and water consumption from the DEWA website (Dubai) into Home Assistant, once a day.
This project is not affiliated with or supported by DEWA.

> **Privacy:** everything runs locally, in your own Home Assistant. Your username and password are sent only to
> `www.dewa.gov.ae` to sign in. The developer does not receive any data.

## Requirements

- Home Assistant 2026.10 or newer (tested with 2026.10.4)
- A DEWA smart meter
- A DEWA login with **username and password**. UAE PASS is not supported.

## Installation through the Marketplace (formerly HACS)

1. Open the Marketplace, search for "DEWA (unofficial)" and download it.
2. Restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration → DEWA (unofficial)**.
4. Enter your username and password. If you have several accounts, choose one.

If the search finds nothing, add the repository first: choose **Custom repositories** in the three-dot menu at the top
right, enter `https://github.com/nibormai/ha-dewa`, choose the type **Integration** and add it. Then start with step 1.

## Manual installation

Copy the folder `custom_components/dewa` to `/config/custom_components/dewa`, restart Home Assistant and continue with
step 3 above.

## Setting up the energy dashboard

Home Assistant offers both the statistics and the sensors of this integration. Choose the **statistics**. Their names
end with your account number:

| Energy dashboard | Choose this | Do not choose |
|---|---|---|
| Electricity | **DEWA electricity** *(account number)* | DEWA Electricity total |
| Water | **DEWA water** *(account number)* | DEWA Water total |

1. Open **Energy** and click the pencil at the top right.
2. **Electricity** tab: under "Electricity grid" click **Add grid connection**. In the field "Energy imported from grid"
   choose **DEWA electricity …** and save. Leave "Energy exported to grid" empty.
3. **Water** tab: under "Water consumption" click **Add water source**, choose **DEWA water …** and save.

Good to know:

- Home Assistant may suggest "DEWA Electricity total" or "DEWA Water total" as meters that are not in the dashboard yet.
  Click **Dismiss**. Adding them as well would count your consumption twice, and on the wrong day.
- **The current day always shows 0.** Its consumption is added the next day, after the morning update. This is not an
  error: DEWA does not provide the data any earlier. Go back one day or choose "This month" to see your values.
- A whole day is shown as one bar at midnight, because only daily values are read.

## Sensors

Use these on your own dashboards and in automations.

| Sensor | Meaning |
|---|---|
| Electricity / Water yesterday | Consumption of the previous day, in kWh and m³ |
| Electricity / Water this month | Sum of the calendar month that contains "yesterday" |
| Electricity / Water last month | Sum of the calendar month before that |
| Electricity / Water total | Sum of all stored days since you moved in |
| Data up to | Newest day for which both electricity and water are available |
| Status | Up to date, waiting for DEWA, or last fetch failed |
| Fetch missing data (button) | Reads missing values right away, see below |

- On the first day of a month, "this month" still shows the full previous month, because "yesterday" belongs to it.
- DEWA does not bill by calendar month, so the monthly values differ from your bill.

## When is data read?

- Every day between 6:00 and 6:29 Dubai time. The minute is fixed for each installation.
- DEWA sometimes publishes water later than electricity. Whatever is available is shown right away. As long as
  something is missing, or DEWA cannot be reached, the integration tries again every 2 hours.
- If you do not want to wait, press the button **Fetch missing data**. It only signs in to DEWA when yesterday's values
  are missing and the last fetch was at least 15 minutes ago. Otherwise it tells you why it does nothing. No value is
  ever counted twice.
- Restarting Home Assistant does not cause a new login if the previous day is already stored.
- If DEWA rejects the password, reading stops until you enter a new one.

## When something stops working

Home Assistant shows a message under **Settings → System → Repairs**:

- **Password rejected:** you are asked to sign in again. Your stored values are kept.
- **"DEWA: website cannot be read":** reading has failed for two days or more, for example because DEWA changed its
  website.
- **"DEWA has not published new data for days":** signing in works, but DEWA has published nothing new for five days.

The last two messages disappear by themselves. If DEWA is only a day or two late, there is no message: the sensor
**Status** then shows "Waiting for new data from DEWA", and the missing days are added as soon as they are available.

## Privacy

- There is no server and no tracking. The integration talks only to `www.dewa.gov.ae`.
- Home Assistant stores the username and password unencrypted in its configuration folder. Protect your backups.
- DEWA returns values per address, including those of earlier tenants. Values from before your move-in date are discarded.

## Limitations

- DEWA offers no official interface for this. If DEWA changes its website, reading may stop working.
- Please check the DEWA terms of use before you use this integration.

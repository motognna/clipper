# 🎬 Ghid Rapid: Configurare YouTube Upload Automat (YouTube Data API v3)

Acest ghid explică pas cu pas cum obții gratuit fișierul `client_secret.json` de la Google Cloud, necesar pentru încărcarea automată a Shorts-urilor direct pe canalul tău de YouTube.

---

## 1. 🔑 Obținerea `client_secret.json` (o singură dată, durează ~3 minute)

1. **Intră pe Google Cloud Console**:
   - Deschide în browser: [https://console.cloud.google.com](https://console.cloud.google.com)
   - Conectează-te cu contul Google care deține sau administrează canalul de YouTube.

2. **Creează un Proiect Nou**:
   - În bara de sus, dă click pe meniul de proiecte și apasă **New Project** (sau alege un proiect existent).
   - Pune-i un nume (ex: `Shorts Automation`) și apasă **Create**.

3. **Activează YouTube Data API v3**:
   - În meniul din stânga (sau bara de căutare), mergi la **APIs & Services** -> **Enabled APIs & Services** -> **+ ENABLE APIS AND SERVICES**.
   - Caută **YouTube Data API v3**, dă click pe el și apasă butonul **Enable**.

4. **Configurează Ecranul de Consimțământ (OAuth Consent Screen)**:
   - Din meniul din stânga, mergi la **APIs & Services** -> **OAuth consent screen**.
   - Alege tipul **External** și apasă **Create**.
   - Completează:
     - **App name**: `Shorts Uploader`
     - **User support email**: adresa ta de Gmail.
     - **Developer contact email**: adresa ta de Gmail.
     - Apasă **Save and Continue**.
   - La pasul **Scopes**, apasă direct **Save and Continue**.
   - La pasul **Test users** (**IMPORTANT!**):
     - Apasă **+ ADD USERS**.
     - Introdu adresa ta de Gmail (cea cu care ești logat pe YouTube).
     - Apasă **Save and Continue**.

5. **Creează Credențialele (OAuth Client ID)**:
   - Mergi la **APIs & Services** -> **Credentials**.
   - Apasă **+ CREATE CREDENTIALS** -> alege **OAuth client ID**.
   - La **Application type**, selectează **Desktop app**.
   - La **Name**, pune `Shorts Desktop Client`.
   - Apasă **Create**.

6. **Descarcă și Plasează Fișierul**:
   - În fereastra care apare, apasă pe butonul **Download JSON** (sau din tabel, iconița de descărcare ⬇️ din dreapta clientului creat).
   - Redenumește fișierul descărcat în: `client_secret.json`.
   - Mută fișierul în folderul rădăcină al aplicației:
     ```bash
     /home/motogna/Cristi/clips/client_secret.json
     ```

---

## 2. 🚀 Cum funcționează încărcarea automată

### A. Din Interfața Grafică (GUI)
1. Pornești aplicația:
   ```bash
   python auto_shorts.py
   ```
2. În interfață ai noua secțiune **YouTube**:
   - Butonul **▶ Urcă pe YouTube**: scanează folderul curent de output și încarcă automat clipurile neîncărcate.
   - Bifa **Auto-upload la final**: dacă o lași bifată, imediat ce clipurile s-au generat, se declanșează automat încărcarea lor pe YouTube!
   - Selectorul **Vizibilitate**: `Privat (recomandat)`, `Nelistat` sau `Public`.
   - Butonul **Simulare (Dry-Run)**: testează dacă metadatele și textele sunt extrase corect din fișierele `.txt` fără să consume din cota zilnică.

### B. Din Linia de Comandă (Terminal)
- **Simulare**:
  ```bash
  venv/bin/python upload_youtube.py --dir output_shorts --dry-run
  ```
- **Încărcare manuală a unui folder**:
  ```bash
  venv/bin/python upload_youtube.py --dir output_shorts --privacy private
  ```
- **Programare automată** (ex: primul clip la ora 18:00, apoi câte unul la fiecare 8 ore):
  ```bash
  venv/bin/python upload_youtube.py --dir output_shorts --schedule-start "2026-11-23 18:00" --every-hours 8
  ```
- **Modul continuu (Daemon/Watch)**:
  ```bash
  venv/bin/python upload_youtube.py --watch --dir output_shorts
  ```
  *(Rulează în fundal și încarcă automat orice clip nou imediat ce este randat)*.

---

## 3. 📝 Cum sunt preluate descrierile din fișierele `.txt`
Fiecare clip generat primește automat un fișier text (ex: `short_1.txt`) care conține:
- **Linia 1**: Titlul optimizat pentru YouTube (cu `#Shorts` inclus).
- **Linia 3**: Rezumatul și descrierea scenei.
- **Linia 5**: Hashtag-urile tematice extrase din gameplay.

Uploaderul citește direct acest fișier `.txt`:
- Folosește conținutul fișierului ca **descriere completă** a videoclipului pe YouTube.
- Poți edita manual fișierul `.txt` înainte de upload dacă vrei să adaugi linkuri personale, rețele sociale etc., iar modificările tale vor apărea garantat în descrierea de pe YouTube!
- Dacă fișierul `.txt` lipsește pentru clipuri mai vechi, sistemul face fallback automat pe metadatele din `meta_N.json`.

---

## 4. 📌 Reguli & Recomandări YouTube
- **Cota zilnică gratuită**: Proiectele Google Cloud gratuite au 10.000 de unități/zi. Un upload consumă ~1.600 unități, permițând **până la 6 clipuri/zi** (setat ca limită de siguranță în script).
- **Politica YouTube privind conținutul neauditat**: Proiectele API noi încarcă inițial clipurile ca `private` pentru siguranță. Le poți programa sau le poți trece în `public` direct din YouTube Studio.
- Registrul `cache/youtube_uploaded.json` ține evidența ID-urilor de pe YouTube pentru a preveni orice încărcare duplicată.

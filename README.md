# 🎬 Clipper – AI Automated YouTube Shorts Generator

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![GUI](https://img.shields.io/badge/UI-PySide6%20(Qt)-green.svg)](https://wiki.qt.io/Qt_for_Python)
[![AI Engine](https://img.shields.io/badge/Video%20AI-Google%20Gemini-orange.svg)](https://ai.google.dev/)
[![TTS](https://img.shields.io/badge/TTS-Kokoro%20ONNX%20(Local)-purple.svg)](https://github.com/thewh1teagle/kokoro-onnx)
[![Audio Alignment](https://img.shields.io/badge/Subtitles-Faster--Whisper-yellow.svg)](https://github.com/SYSTRAN/faster-whisper)
[![Video Engine](https://img.shields.io/badge/Processing-FFmpeg-red.svg)](https://ffmpeg.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Un pipeline inteligent, complet automatizat, care transformă gameplay-uri lungi (10–60+ minute) sau clipuri video brute în **YouTube Shorts / TikToks (9:16 vertical)** virale, optimizate pentru retenție și conforme cu politicile de monetizare YouTube.

---

## ✨ Funcționalități Principale

- 🧠 **Detecție Inteligentă a Momentelor Virale**: Analiză video multimodală bazată pe **Google Gemini (3.8 Flash)** pentru identificarea acțiunilor de vârf, tensiunii și climaxului.
- 🗣️ **Voiceover Local & Gratuit (Kokoro TTS ONNX)**:
  - Sinteză de voce ultra-rapidă direct pe CPU (fără costuri de API).
  - Pacing dinamic: hook agresiv la început, energie pe propozițiile cheie și Call-to-Action automat.
- 🎨 **Subtitrări Animate Tip Karaoke (Faster-Whisper & ASS)**:
  - Aliniere la nivel de cuvânt cu timing precis.
  - Stiluri vizuale dinamice (MrBeast, Neon Cyber, Minimalist etc.) care mențin retenția spectatorilor.
- 📐 **Reîncadrare Verticală (9:16)**:
  - Conversie automată din 16:9 în 1080x1920 (60 FPS).
  - Bară de progres dinamică și sincronizată cu climaxul clipului.
  - Mixaj audio avansat: ducking automat al muzicii de fundal sub voce și efecte sonore (whoosh/impact).
- 🖥️ **Interfață Grafică Modernă (PySide6)**:
  - Dark Mode intuitiv, suport pentru teme personalizate, selector de voci, durată clip și batch rendering non-blocant.
- 🚀 **Încărcare Automată pe YouTube (YouTube Data API v3)**:
  - Modul integrat de upload cu suport pentru titluri automate, tag-uri din fișiere `.txt`, programare cronologică, testare `dry-run` și registru anti-duplicat (`youtube_uploaded.json`).

---

## 📂 Structura Proiectului & Semnificația Fișierelor

```
clips/
├── auto_shorts.py         # Punctul principal de pornire (lansează GUI-ul)
├── gui.py                 # Interfața grafică PySide6 (Dark theme, multi-threaded)
├── upload_youtube.py      # Modul CLI & fundal pentru upload automat pe YouTube
├── journey.md             # 📖 Jurnalul tehnic complet de inginerie & arhitectură
├── ROADMAP.md             # 🗺️ Planul de dezvoltare, backlog și task-uri de calitate
├── YOUTUBE_SETUP.md       # 🔑 Ghid pas cu pas pentru configurarea Google Cloud & OAuth
├── requirements.txt       # Dependențele Python
├── .env.example           # Șablon pentru variabilele de mediu (cheie Gemini)
├── .gitignore             # Reguli stricte de excludere a cheilor, cache-ului și video-urilor
├── models/                # Modele locale ONNX (Kokoro TTS)
│   └── README.md          # Instrucțiuni pentru descărcarea modelelor
├── music/                 # Muzică de fundal royalty-free (safe pentru monetizare)
│   └── README.md          # Reguli privind licențele muzicale
├── output_shorts/         # Folderul implicit unde sunt salvate clipurile generate
├── cache/                 # Proxy-uri video temporare și token-uri locale (ignorat în git)
└── shorts/                # Nucleul modular al aplicației
    ├── __init__.py
    ├── config.py          # Constante, căi de sistem și configurare globală
    ├── analyze.py         # Interfața cu Gemini (selecție momente & scenarii)
    ├── media.py           # Utilitare FFmpeg/ffprobe, generare proxy, chunking
    ├── timeline.py        # Calculul matematic al duratei, beat-snapping și climax
    ├── tts.py             # Sinteză vocală Kokoro ONNX și manipulare audio
    ├── subs.py            # Transcriere Whisper & generare subtitrări ASS animate
    ├── styles.py          # Palete de culori și fonturi pentru subtitrări
    ├── sfx.py             # Efecte sonore sincronizate (tranziții whoosh)
    ├── render.py          # Rădăcina randării finale FFmpeg (video, audio, filtre)
    └── pipeline.py        # Orchestratorul care leagă toate modulele de la cap la coadă
```

### 📑 Documentație Tehnică Detaliată

- 📘 **[`journey.md`](journey.md)**: Este **jurnalul tehnic și de inginerie** al proiectului. Conține istoricul arhitectural complet: cum s-a trecut de la un script monolit la o arhitectură modulară, deciziile legate de politicile de monetizare YouTube (evitarea flag-ului de „Repetitious/Inauthentic Content”), optimizările de debit pentru Gemini (evitarea limitelor 429), benchmark-uri și explicații amănunțite despre comportamentul fiecărui modul.
- 🗺️ **[`ROADMAP.md`](ROADMAP.md)**: Lista granulară de verificare tehnică (task-uri bifabile) împărțite pe faze: Calitate Video/Audio (Faza 1), Robustețe & UX (Faza 2), Teste Automate (Faza 3) și YouTube Automation (Faza 4).
- 🎬 **[`YOUTUBE_SETUP.md`](YOUTUBE_SETUP.md)**: Ghid vizual și pas cu pas pentru obținerea gratuită a credențialelor OAuth (`client_secret.json`) din Google Cloud Console pentru a permite aplicației să posteze Shorts direct pe canalul tău.

---

## 🛠️ Cerințe de Sistem & Instalare

### 1. Prerechizite
- **Python 3.10+** (recomandat Python 3.12)
- **FFmpeg & FFprobe**: Trebuie să fie instalate și accesibile în `PATH`.
  - *Ubuntu/Debian*: `sudo apt update && sudo apt install -y ffmpeg`
  - *Fedora*: `sudo dnf install -y ffmpeg`
  - *Windows*: Descărcați de pe [ffmpeg.org](https://ffmpeg.org/download.html) sau `winget install Gyan.FFmpeg`
  - *macOS*: `brew install ffmpeg`

### 2. Clonare & Mediu Virtual

```bash
git clone https://github.com/your-username/clipper.git
cd clipper

# Creare mediu virtual
python3 -m venv venv

# Activare mediu virtual:
# Linux/macOS:
source venv/bin/activate
# Windows:
# venv\Scripts\activate

# Instalare dependențe
pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Configurare Cheie API (Gemini)

Copiază fișierul `.env.example` ca `.env`:

```bash
cp .env.example .env
```

Editează `.env` și adaugă cheia ta gratuită de la [Google AI Studio](https://aistudio.google.com/):

```env
GEMINI_API_KEY=AIzaSy...
```

### 4. Descărcare Modele Locale TTS (Kokoro)

Voiceover-ul rulează 100% local. Descarcă fișierele de model în folderul `models/`:

```bash
# Pe Linux/macOS:
curl -L -o models/kokoro-v1.0.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
curl -L -o models/voices-v1.0.bin https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
```
*(Pentru detalii suplimentare, vezi [models/README.md](models/README.md)).*

---

## 🚀 Utilizare

### Lansare Interfață Grafică (GUI)

Cea mai simplă modalitate de a folosi aplicația:

```bash
python auto_shorts.py
```

Din interfața grafică poți:
1. Selecta videoclipul sursă (MP4, MKV, WebM etc.).
2. Alege jocul/tema specifică (sau lăsa liber pentru detecție generală).
3. Selecta vocea naratorului (`af_bella`, `af_sarah`, `af_nicole` etc.).
4. Alege stilul subtitrărilor și numărul de clipuri dorite.
5. Porni procesul de generare și urmări progresul în timp real.
6. Urca clipurile direct pe YouTube printr-un singur click.

---

### Încărcare pe YouTube din Linie de Comandă (`upload_youtube.py`)

Dacă dorești să rulezi modulul de upload separat sau programat:

```bash
# Testare simulată (fără încărcare efectivă sau consum de quota)
python upload_youtube.py --dir output_shorts --dry-run

# Încărcare efectivă a tuturor clipurilor dintr-un folder
python upload_youtube.py --dir output_shorts

# Încărcare cu programare (e.g. pornind de la o oră, la interval de 8 ore)
python upload_youtube.py --dir output_shorts --schedule-start "2026-12-01 18:00" --every-hours 8
```

*(Vezi [YOUTUBE_SETUP.md](YOUTUBE_SETUP.md) pentru prima conectare).*

---

## 🔒 Confidențialitate & Securitate

Fișierul `.gitignore` este configurat strict pentru a garanta că **niciun secret personal nu ajunge pe GitHub**:
- ❌ `.env` și toate cheile API sunt ignorate.
- ❌ Fișierele OAuth (`client_secret.json`, `cache/youtube_token.json`) sunt ignorate.
- ❌ Fișierele mari (video-uri, render-uri, modele ONNX, cache-uri) sunt ignorate.
- ✅ Rămâne public doar codul sursă curat, șablonul `.env.example` și documentația.

---

## 📜 Licență

Acest proiect este licențiat sub licența **MIT** - consultați fișierul [LICENSE](LICENSE) pentru detalii.

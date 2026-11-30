# ROADMAP – Finalizare proiect "clips" (YouTube Shorts automat)

> Pentru Gemini 3.8 Flash (sau orice agent): citește DOAR acest fișier + `journey.md` §11-12. Execută task-urile **în ordine**, bifează `[x]` când e gata și verificat. Nu rescrie ce e bifat. Economie de tokens: citește doar fișierele numite în task; nu reciti tot proiectul. Mediu: `venv/bin/python` (Python 3.12), `ffmpeg` în PATH. Teste rapide: `venv/bin/python -m py_compile gui.py shorts/*.py upload_youtube.py`.

## Stare verificată (2026-11-20, analiză statică + compilare OK)
- [x] Arhitectură modulară `shorts/` (analyze, pipeline, render, subs, tts, sfx, timeline, media, styles, config) + GUI PySide6.
- [x] A. `timeline.py` unificat (climax mapat, fit_segments protejează climaxul) – folosit de pipeline/render.
- [x] B. Bara de progres: acum `color` + `overlay x='-w+w*(t/D)'` (render.py ~L153). **De verificat empiric** (T-B).
- [x] C. Izolare erori per clip, scriere meta în task, `finally: rmtree(_work)`, `kill_active_renders()`.
- [x] Fallback modele Gemini (`MODELS` reordonat: 3.8-flash primul; înainte era flash-lite primul = calitate mică).
- [x] Emoji scoase din `TEASER_BADGES` (libass nu are glyph).
- [x] `upload_youtube.py` creat (OAuth, registry anti-duplicat, programare, quota, dry-run testat OK).
- [x] requirements.txt completat (google-api-python-client, google-auth-oauthlib, pytest).

## Faza 1 – Calitate Short (prioritate maximă: "să iasă shorts bune")
- [ ] **T-B Verificare progress bar + climax sync**: randează un clip scurt, extrage cadre la t=0.5, D/2, D-0.5 (`ffmpeg -ss X -i out.mp4 -frames:v 1 f.png`), confirmă că bara roșie crește. Dacă nu: `overlay` cu `eval=frame` e ok; alternativ `drawbox=w='iw*t/D'` fără `t=fill` (folosește `t=16`).
- [ ] **T-D1 `response_schema`** în `analyze._generate`: `GenerateContentConfig(response_mime_type="application/json", response_schema=<list[Moment] pydantic/TypedDict>)` – elimină JSON invalid. Păstrează `_extract_json` ca rezervă.
- [ ] **T-D2 Timecode**: `media.parse_seconds` să accepte `HH:MM:SS.mmm`, `MM:SS`, `SS`. Test unitar.
- [ ] **T-D3 `snap_to_beat` pe ambele capete**: acum `analyze.find_moments` snap-uiește doar start-ul. Aplică și la `end` (fereastră 0.4s, prag 1.8×mediană; dacă nu e peak, lasă neschimbat). Atenție: nu scurta segmentul sub 2s.
- [ ] **T-E MIN_CLIP_SEC**: `_validate` (analyze.py) trebuie să respingă/extindă momente cu total < `config.MIN_CLIP_SEC` (15s). Tăierea surplusului peste `MAX_CLIP_SEC` să fie distribuită pe toate segmentele (proporțional), nu doar pe ultimul. În prompt: scoate "(PS5 footage)" hardcodat → folosește `{game}` + "gameplay".
- [ ] **T-F Anti-halucinație (a doua trecere)**: după alegerea momentelor, taie segmentul (proxy 720p, `media.make_proxy` variantă 720p fără timecode), trimite la Gemini cu promptul: "Scrie voiceover DOAR pe ce se vede în acest clip de X secunde, N cuvinte (~2.8 cuv/s)". Costă 1 apel/clip; fă-l opțional (`config.SECOND_PASS=True`) ca să economisești cota. Dacă nu există budget: măcar adaugă în prompt-ul 1 "voiceover must reference only visible events with evidence".
- [ ] **T-G Subtitrări fidele**: în `subs.build_ass` folosește textul din `voiceover_script` (după `tts.synthesize` → `spoken`) și Whisper doar pentru timestamp-uri: aliniază cu `difflib.SequenceMatcher` pe cuvinte normalizate; cuvintele nealiniate primesc timp interpolat. Elimină greșelile de transcriere Whisper din subtitrări.
- [ ] **T-H Fonturi**: pune `Montserrat-Black.ttf` (OFL) în `fonts/`, adaugă `:fontsdir='fonts'` la filtrul `ass=` din render.py (`_esc_path`). Verifică în log că nu apare "Glyph not found".
- [ ] **T-I FPS**: `OUT_FPS = min(info['fps'], 60)` calculat per video în `render_short` (nu constantă globală). Rotunjește 59.94→60 / 29.97→30 doar dacă ffmpeg cere.
- [ ] **T-J Audio**: `loudnorm` în 2 treceri: (1) render audio-only cu `loudnorm=print_format=json`, (2) re-render cu `measured_I/LRA/TP/thresh` + `linear=true`. Alternativ rămâi pe o trecere dacă timpul crește >25%. În `tts.py` verifică că `tanh` nu clipează (peak < 0.95).
- [ ] **T-Q Calitate vizuală finală**: generează 3 clipuri din `surse_video/gameplay.mp4`, vizionează-le (cadre la 0.5s, 3s, mijloc, final). Checklist: hook în <1.5s, voce sincronă cu imaginea, fără liniște la final, subtitrări lizibile, fără text tăiat de UI Shorts (zona de jos ~15% și dreapta), zero pocnete audio.

## Faza 2 – Robustețe & UX
- [x] **T-C2 GUI**: `closeEvent` în `gui.py` – setează stop, `render.kill_active_renders()`, `wait(1500)`. Buton "Oprește" apelează același lucru și pentru generare și pentru upload.
- [ ] **T-C3 Pre-flight**: la start verifică `ffmpeg`/`ffprobe`, `models/kokoro-v1.0.onnx`, `models/voices-v1.0.bin`, cheie API; mesaj clar în GUI dacă lipsește ceva.
- [x] **T-U GUI upload**: buton "Urcă pe YouTube" integrat în GUI (rulează `UploadWorker` non-blocant, folosește direct fișierele `.txt` pentru descrieri, are selector de vizibilitate, opțiune de auto-upload la finalizarea generării și buton de simulare Dry-Run).
- [ ] **T-K Curățenie**: `.gitignore` conține deja `*.mp4`, `.env`, `cache/`; adaugă `client_secret.json`, `cache/youtube_token.json`. Șterge `output_shorts/test_batch`, `v2_clips` (gunoi de test), `__pycache__`. Cheia API NU se comite niciodată.

## Faza 3 – Teste automate (`tests/`)
- [ ] `tests/test_timeline.py`: `fit_segments` nu elimină segmentul cu climax; durata = voce + 0.5; `build_timeline` whooshes corecte.
- [ ] `tests/test_media.py`: `parse_seconds` (formate), `fmt_mmss`.
- [ ] `tests/test_render_smoke.py`: video sintetic `ffmpeg -f lavfi -i testsrc2=s=1920x1080:r=60:d=20 -f lavfi -i sine=d=20 ...`, voce sintetică (sine wav), ASS minim → `render_short` → `ffprobe` confirmă 1080x1920, durată ≈ D, are audio; bara crește (compară pixeli). Rulează cu `venv/bin/python -m pytest -q`.
- [ ] `tests/test_upload_meta.py`: `upload_youtube.build_metadata` (titlu ≤100, conține #Shorts) și `find_clips`.

## Faza 4 – YouTube upload (`upload_youtube.py`, deja scris)
Setup manual (utilizator, o singură dată):
1. console.cloud.google.com → proiect nou → *APIs & Services* → activează **YouTube Data API v3**.
2. *OAuth consent screen* → External → adaugă contul tău la **Test users**.
3. *Credentials* → Create → OAuth client ID → **Desktop app** → descarcă JSON → `clips/client_secret.json`.
4. Prima rulare: `venv/bin/python upload_youtube.py --dir output_shorts/<batch> --dry-run`, apoi fără `--dry-run` (se deschide browserul pentru consimțământ; token în `cache/youtube_token.json`).

Reguli importante:
- [ ] **Quota**: ~1600 unități/upload, 10.000/zi ⇒ max ~6 clipuri/zi (scriptul are `--limit 6`). Cerere de creștere: formularul YouTube API Quota Extension.
- [ ] **Audit API**: proiectele API *neauditate* (create după 2020) forțează videoclipurile încărcate în **private**. Pentru public automat: fie treci auditul YouTube API Services, fie încarci `--privacy private` și le publici manual din Studio (sau folosești `--schedule-start`, dar tot necesită proiect auditat). Documentat aici ca să nu pară bug.
- [ ] Prima urcare: testează cu UN clip `--privacy private`, verifică titlu/descriere/tag-uri în YouTube Studio, apoi restul.
- [ ] Declarații: `selfDeclaredMadeForKids=False` e setat. În Studio, dacă e cazul, marchează "altered/synthetic content" doar dacă politica o cere (gameplay + voce TTS editorial – verifică politica curentă).
- [ ] Opțional: `cron` zilnic: `0 18 * * * cd /home/motogna/Cristi/clips && venv/bin/python upload_youtube.py --dir output_shorts/<batch> --limit 2`.

## Faza 5 – Strategia de postare (ca să nu fii "repetitive/inauthentic")
- Max 2-3 Shorts/zi, la ore diferite; titluri variate (nu același șablon); stiluri vizuale și arhetipuri rotite (deja în `styles.py`).
- Varietate de muzică în `music/` (doar fără copyright: YouTube Audio Library / CC0). Fără muzică = mai sigur decât muzică cu claim.
- Adaugă valoare reală: `context` (note personale) în GUI pentru comentarii autentice.
- Verifică în Studio → Analytics retenția la 3s/ final; ajustează hook-ul (`styles.HOOK_POPS`, prompt) după date, nu presupuneri.

## Definition of Done
1. `venv/bin/python -m pytest -q` verde. 2. 3 clipuri test trec T-Q. 3. `py_compile` OK. 4. Un clip urcat `private` cu succes prin `upload_youtube.py`. 5. `journey.md` actualizat cu ce s-a făcut (scurt) și ROADMAP bifat.

## Actualizare 2026-11-20 (sesiunea 2): calitate hook/voiceover/selecție
Făcut în cod (compilat + testat unitar doar `_build_prompt` și `_trim_to_budget`; **NEPROBAT end-to-end**):
- [x] `analyze._build_prompt` rescris: criterii de selecție (surpriză vizuală în primele 2s, arc setup→escaladare→payoff), 5 tipuri de hook, structură voiceover (hook ≤8 cuvinte / corp / payoff), buget de cuvinte, anti-clișee, titlu ≤60 caractere, `evidence` obligatoriu.
- [x] `analyze.polish_scripts`: a doua trecere DOAR TEXT (1 apel/lot, ieftin) care rescrie hook + script; `_trim_to_budget` scoate propoziții din mijloc dacă scriptul depășește bugetul. Fallback pe scriptul original la eroare.
- [x] `_validate` păstrează acum `evidence`; `_generate` acceptă `video_file=None` (apel text-only).
- [x] `tts.py`: payoff mai lent (0.97) cu pauză dramatică înainte, pauză după punchline înainte de CTA, fraze scurte/întrebări cu viteză mai relaxată.

### BLOCAJ ÎNTÂLNIT (prioritar): limită debit Gemini (429 tokens/min)
Testul end-to-end pe `surse_video/gameplay.mp4` (25.5 min, deja urcat în cache Gemini) a primit doar 429 (`tokens/min`) de la `gemini-3.8-flash`, apoi eșec; chiar și un apel text mic a rămas agățat (SDK reîncearcă intern). Cauze probabile: tier gratuit + video lung (~25 min ≈ sute de mii de tokeni per apel; fiecare apel retrimite tot video-ul).
TODO în ordine:
- [ ] Verifică cota cheii în Google AI Studio (tier, RPM/TPM/RPD); dacă e free tier, activează billing sau așteaptă resetarea zilnică.
- [ ] Reduce tokenii/apel: `types.VideoMetadata(fps=1)` sau `media_resolution=LOW` (deja) + împarte video-ul în bucăți de ~8 min (proxy separat per bucată) și analizează bucățile succesiv; **un singur apel de selecție per bucată**, nu per clip.
- [ ] Setează `http_options=types.HttpOptions(timeout=120000, retry_options=types.HttpRetryOptions(attempts=1))` ca SDK să nu se agațe; păstrează retry-ul propriu din `_generate`.
- [ ] Rulează apoi testul: `PYTHONUNBUFFERED=1 venv/bin/python -c "from shorts import config,pipeline; config.set_output_dir(config.OUTPUT_ROOT+'/test_q'); print(pipeline.run('surse_video/gameplay.mp4',2))" > /tmp/t.log 2>&1` și evaluează meta_*.json (hook, script, buget cuvinte) + vizionează clipurile (T-Q).

## Actualizare 2026-11-22: fix blocare la fișiere .webm mari (4K / zeci de minute)
Cauză: sursele din `surse_video/B1/*.webm` sunt VP9 4K60 de 20–60 min (6–20 GB). Aplicația crea un proxy din TOT fișierul (decodare 4K, ~10–30 min fără niciun mesaj → GUI părea blocat) și trimitea tot video-ul la Gemini (>1M tokeni → 429/eșec).
Rezolvat:
- [x] Analiză pe bucăți de 7 min (`media.chunk_ranges`, `media.make_proxy_chunk` cu seek rapid + timecode ABSOLUT prin `%{pts:hms:offset}`); se procesează doar bucățile necesare, în ordine aleatoare (`analyze.find_moments`). 60s de 4K ≈ 15s de procesare.
- [x] `media.probe` robust (fps invalid, durată lipsă pe webm live).
- [x] Fallback rapid între modele la 504/timeout (`gemini-3.8-flash` dă adesea 504 – cade pe `3.5-flash`); timeout SDK 240s video / 60s text.
- [x] Test end-to-end reușit pe webm 4K: short 1080x1920, 24.6s, bara de progres crește, script rafinat aplicat.
Rămâne: randarea direct din 4K VP9 e mai lentă (opțional: transcodare bucată la 1080p înainte de randare).

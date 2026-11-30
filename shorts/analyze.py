"""Analiza video cu Gemini: alege momentele + scrie scripturile. Video-ul (proxy 480p) se încarcă o singură dată."""
import json
import os
import re
import time

from google import genai
from google.genai import types

from . import config, media, styles

MIN_SCORE = 7.0      # poarta de calitate: sub acest scor un moment nu se transformă în clip (doar momente virale de top)

MODELS = [          # ordonate după stabilitate observată (3.8-flash/3.5-flash-lite dau des 503/504 la cerere mare)
    "gemini-3.5-flash",
    "gemini-3-flash-preview",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
]
_UPLOAD_CACHE = os.path.join(config.CACHE_DIR, "uploads.json")


def _load_cache() -> dict:
    try:
        with open(_UPLOAD_CACHE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_cache(c: dict):
    with open(_UPLOAD_CACHE, "w", encoding="utf-8") as f:
        json.dump(c, f, indent=2)


def _upload(client, video_path: str, log, stop, start: float = 0.0, length: float = None):
    """Încarcă (cu cache) proxy-ul unei BUCĂȚI din video."""
    length = length or media.probe(video_path)["duration"]
    key = f"{media.video_key(video_path)}_{int(start)}"
    cache = _load_cache()
    if key in cache:
        try:
            f = client.files.get(name=cache[key])
            if f.state.name == "ACTIVE":
                log("Bucata e deja încărcată în Gemini – refolosită.")
                return f
        except Exception:
            pass
    log(f"Se creează proxy-ul 480p pentru {media.fmt_mmss(start)}–{media.fmt_mmss(start + length)}...")
    proxy = media.make_proxy_chunk(video_path, start, length, log, stop)
    log(f"Se încarcă proxy-ul ({os.path.getsize(proxy) / 1e6:.0f} MB) în Gemini...")
    f = client.files.upload(file=proxy)
    while f.state.name == "PROCESSING":
        if stop():
            raise InterruptedError("Oprit de utilizator.")
        log("Procesare pe serverele Google...")
        time.sleep(6)
        f = client.files.get(name=f.name)
    if f.state.name != "ACTIVE":
        raise RuntimeError(f"Fișierul a ajuns în starea {f.state.name}")
    cache[key] = f.name
    _save_cache(cache)
    return f


def _pick_model(client, log=None) -> str:
    """Returnează modelul primar activ fără apeluri 'dummy' care ar consuma cota zilnică."""
    return MODELS[0]


def _get_retry_delay(error_msg: str, default: int = 35) -> int:
    m = re.search(r"retry(?:Delay)?['\"]?:\s*['\"]?(\d+)", error_msg)
    if m:
        return min(int(m.group(1)) + 2, 75)
    m = re.search(r"retry in (\d+(?:\.\d+)?)s", error_msg)
    if m:
        return min(int(float(m.group(1))) + 2, 75)
    return default


def _generate(client, model, video_file, prompt, log, stop):
    models_to_try = [model] + [m for m in MODELS if m != model]
    last_err = None

    for current_model in models_to_try:
        for attempt in range(4):
            if stop():
                raise InterruptedError("Oprit de utilizator.")
            try:
                return client.models.generate_content(
                    model=current_model,
                    contents=([video_file, prompt] if video_file is not None else [prompt]),
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.5,
                        http_options=(types.HttpOptions(timeout=60000) if video_file is None else None),
                        media_resolution=types.MediaResolution.MEDIA_RESOLUTION_LOW,
                    ),
                )
            except Exception as e:
                last_err = e
                msg = str(e)

                # 1. Model retras sau inexistent (404)
                if "404" in msg or "NOT_FOUND" in msg:
                    log(f"Modelul {current_model} nu mai este disponibil (404). Trec la următorul...")
                    break

                # 2. Cota zilnică a fost depășită (reîncercarea nu are sens în aceeași zi)
                if "PerDay" in msg or "per day" in msg or "requests per day" in msg:
                    log(f"Cota zilnică pentru {current_model} este epuizată. Trec la următorul model...")
                    break

                # 2b. Model supraîncărcat / timeout (504): nu pierde timp, treci direct la următorul model
                if any(c in msg for c in ("504", "503", "DEADLINE", "UNAVAILABLE")) or "timed out" in msg.lower():
                    log(f"Modelul {current_model} nu răspunde (503/504/timeout). Trec la următorul model...")
                    break

                # 3. Limită temporară de debit (tokens/minut pe Free Tier) sau 503 încărcare server
                if any(c in msg for c in ("429", "503", "RESOURCE_EXHAUSTED", "UNAVAILABLE")) and attempt < 2:
                    wait_sec = _get_retry_delay(msg, default=25 * (attempt + 1))
                    log(f"Gemini ({current_model}) limită temporară de debit (tokens/min). Aștept {wait_sec}s...")
                    for _ in range(wait_sec):
                        if stop():
                            raise InterruptedError("Oprit de utilizator.")
                        time.sleep(1)
                    continue

                log(f"Modelul {current_model} a eșuat. Trec la următorul model...")
                break

    if last_err:
        raise last_err


def _extract_json(text: str):
    text = text.strip()
    text = re.sub(r"^```(?:json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    return json.loads(text)


def _validate(moment: dict, video_dur: float):
    """Normalizează un moment; întoarce None dacă e inutilizabil."""
    try:
        segs = []
        for s in moment.get("segments", []):
            a, b = media.parse_seconds(s["start"]), media.parse_seconds(s["end"])
            a, b = max(0.0, a), min(video_dur, b)
            if b - a >= 2.0:
                segs.append((a, b))
        if not segs and "start_time" in moment:
            a, b = media.parse_seconds(moment["start_time"]), min(video_dur, media.parse_seconds(moment["end_time"]))
            if b - a >= 2.0:
                segs.append((a, b))
        if not segs:
            return None
        total = sum(b - a for a, b in segs)
        if total > config.MAX_CLIP_SEC:  # taie surplusul din ultimul segment
            extra = total - config.MAX_CLIP_SEC
            a, b = segs[-1]
            segs[-1] = (a, max(a + 2.0, b - extra))
        script = str(moment.get("voiceover_script", "")).strip()
        if len(script.split()) < 8:
            return None
        tags = moment.get("tags", [])
        if isinstance(tags, str):
            tags = re.findall(r"#?(\w+)", tags)

        climax_t = None
        if "climax_time" in moment:
            try:
                ct = media.parse_seconds(str(moment["climax_time"]))
                if ct > 0:
                    climax_t = round(ct, 2)
            except Exception:
                pass

        return {
            "title": str(moment.get("title", "Insane moment")).strip()[:95],
            "hook_text": str(moment.get("hook_text", "WAIT FOR IT")).strip()[:40],
            "description": str(moment.get("description", "")).strip(),
            "tags": [t.lstrip("#") for t in tags][:12],
            "segments": [[round(a, 2), round(b, 2)] for a, b in segs],
            "voiceover_script": script,
            "pop_text": re.sub(r"[^A-Za-z0-9!?' ]", "", str(moment.get("pop_text", ""))).strip()[:14].upper(),
            "mid_pop": re.sub(r"[^A-Za-z0-9!?' ]", "", str(moment.get("mid_pop", ""))).strip()[:18].upper(),
            "climax_pop": re.sub(r"[^A-Za-z0-9!?' ]", "", str(moment.get("climax_pop", ""))).strip()[:14].upper(),
            "climax_time": climax_t,
            "archetype": str(moment.get("archetype", "")).strip()[:40],
            "evidence": str(moment.get("evidence", "")).strip(),
            "score": float(moment.get("score", 10) or 0),
        }
    except Exception:
        return None


def _build_prompt(n: int, game: str, requirements: str, used: list, context: str = "") -> str:
    extra = ""
    if requirements:
        extra += (f"\nREQUESTED THEME: \"{requirements}\". Only select moments where this theme is CLEARLY and visibly "
                  f"present in the chosen segments. Do NOT stretch the theme or substitute something loosely related. "
                  f"If the footage contains fewer than {n} such moments, return FEWER objects; if it contains none, "
                  f"return an empty array []. Set \"matches_request\" to true only if the theme is really on screen.")
    if used:
        extra += ("\nThese time ranges were ALREADY used – do NOT pick moments overlapping them: "
                  + ", ".join(used))
    if context:
        extra += (f"\nCREATOR NOTES (the channel owner's own knowledge/opinion – weave it genuinely into the commentary "
                  f"of the relevant moments, in first person when natural, never invent facts beyond it): {context}")
    count = f"up to {n}" if requirements else f"exactly {n}"
    styles_list = "\n".join(f"  * {a}" for a in styles.ARCHETYPES)
    return f"""
You are an elite YouTube Shorts editor and scriptwriter (think top gaming creators: 10M+ views per short).
Watch this {game} gameplay video and select the {n} BEST moments for viral vertical shorts.{extra}

WHAT MAKES A MOMENT WORTH PICKING (rank ruthlessly, score honestly):
- Something VISUALLY surprising happens within 2 seconds of the start: a crash, explosion, absurd physics, near-miss,
  stunt, glitch, funny NPC reaction, jaw-dropping view or sudden escalation. A viewer who sees only the first 2 seconds
  must already want to see the rest.
- A clear setup -> escalation -> payoff arc that is understandable WITHOUT sound. One idea per short.
- Reject: menus, maps, loading, walking/driving with nothing happening, repeated similar moments, anything needing prior context.

FRAME-PERFECT TIMECODES:
- A running timecode [HH:MM:SS.mmm] is burned into the TOP-LEFT of every frame. Read start/end ONLY from those numbers.
- Segment 1 starts on the exact action trigger (not before). Use jump-cuts to skip dead time. Total length of all segments
  of one moment: {config.MIN_CLIP_SEC}-{config.MAX_CLIP_SEC} s (ideal 20-35 s). The last segment ends ~0.5 s after the outcome resolves.
- "climax_time": timecode (MM:SS.s) of the single most explosive instant (used for a 1.2 s teaser at second 0).

THE VOICEOVER (read by a TTS voice; the words must carry ALL the energy):
1. HOOK (first sentence, max 8 words, rooted in what the viewer sees in the first seconds). Use ONE of these devices and vary it:
   a) Pattern interrupt: "WAIT! He did NOT just do that!"  b) Curiosity gap: "This is the dumbest way to die in {game}."
   c) Stakes/promise: "Watch what this bus does in three seconds."  d) Bold claim: "This is the most illegal thing I have ever done."
   e) Direct challenge: "Bet you can't guess what happens next."
   Never open with "In this video", "Hey guys", "So", "Today" or a description of the scene like "A car is driving".
2. BODY: short punchy sentences (3-9 words), mixed with 1-2 rhetorical questions. Present tense, concrete visible details
   (colors, vehicles, objects, who does what), a mini-escalation with a ticking-clock feel ("Three. Two. One."), ALL CAPS on at most
   2 key words per script. Make a specific, funny or surprising observation – no filler like "this is crazy" or "so intense" repeated.
3. PAYOFF (last sentence before the automatic call-to-action): the punchline that lands exactly on the climax.
   Land the punchline, then stop. A 2-4 word button is welcome ("Worth it.", "Zero regrets.").
4. LENGTH: about {config.WORDS_PER_SEC:.1f} words per second of the total segment length MINUS 9 words (the CTA is appended
   automatically). A 30 s edit = ~75 words. Never leave silence at the end, never run past the footage.
5. Describe ONLY what truly happens on screen in the chosen segments. Never invent events, people, dialogue or outcomes.
6. Plain spoken text: no emojis, hashtags, stage directions, parentheses, quotes or call-to-action words (follow/like/subscribe).
7. Avoid clichés: "buckle up", "hold onto your seats", "you won't believe", "insane" (max once), "chaos ensues".

NARRATIVE VARIETY – a batch must not feel templated. Give every moment a DIFFERENT style from this list (never the same
style twice in a row) and different wording/structure each time:
{styles_list}

ON-SCREEN TEXT & POPS:
- "hook_text": 2-4 CAPS words, a curiosity gap or promise (e.g. "HE ACTUALLY DID IT", "WATCH THE BUS", "WORST PARKING EVER") – never a generic "THIS IS INSANE".
- "pop_text" (1-2 words, second 0), "mid_pop" (2-3 words, mid tension), "climax_pop" (1-2 words, at the peak) – CAPS, relevant to the specific moment.

METADATA: "title" max 60 chars, curiosity-driven and TRUE to the footage (no lying clickbait), no hashtags in the title;
"description" 1-2 sentences with real context; "tags": 8-12 relevant lowercase keywords (game name, vehicle/activity, "shorts", "gaming").

SCORING: "score" 1-10 for how likely this is to hold viewers to the end (10 = unmissable). Sub-7 moments are rejected, so prefer fewer, better moments.

Return ONLY a JSON array with {count} objects:
[{{"title": "...",
   "hook_text": "2-4 WORD CAPS HOOK",
   "pop_text": "WAIT!",
   "mid_pop": "WATCH THIS!",
   "climax_pop": "BOOM!",
   "climax_time": "MM:SS.s",
   "archetype": "the NARRATIVE STYLE name you used",
   "score": 8,
   "description": "...",
   "tags": ["..."],
   "matches_request": true,
   "evidence": "one concrete sentence: what is visible on screen at the key moments (also used to fact-check the script)",
   "segments": [{{"start": "MM:SS.s", "end": "MM:SS.s"}}],
   "voiceover_script": "..."}}]
"""


def _word_budget(moment: dict) -> int:
    total = sum(b - a for a, b in moment["segments"])
    return max(25, int(config.WORDS_PER_SEC * total) - 9)


def _trim_to_budget(script: str, budget: int) -> str:
    """Dacă scriptul depășește bugetul de cuvinte, elimină propoziții din mijloc (păstrează hook-ul și payoff-ul)."""
    sents = [x for x in re.split(r"(?<=[.!?])\s+", script.strip()) if x]
    count = lambda ss: sum(len(x.split()) for x in ss)
    while count(sents) > budget * 1.15 and len(sents) > 3:
        sents.pop(len(sents) // 2)
    return " ".join(sents)


def polish_scripts(client, model, moments: list, game: str, context: str, log, stop) -> list:
    """A doua trecere (doar text, ieftină – un singur apel pentru tot lotul): rescrie hook-ul și voiceover-ul
    pentru impact maxim, păstrând strict faptele din 'evidence'. La orice eroare păstrează scriptul original."""
    if not moments:
        return moments
    items = [{"id": i, "title": m["title"], "archetype": m.get("archetype", ""), "what_is_on_screen": m.get("evidence", "")
              or m.get("description", ""), "seconds": round(sum(b - a for a, b in m["segments"]), 1),
              "word_budget": _word_budget(m), "draft_hook_text": m["hook_text"], "draft_script": m["voiceover_script"]}
             for i, m in enumerate(moments)]
    prompt = f"""
You are a ruthless script doctor for viral {game} YouTube Shorts voiceovers (read by a TTS voice).
Rewrite each draft so it is dramatically stronger, using ONLY the facts in "what_is_on_screen" and the draft
(never invent events). Rules:
- Sentence 1 = a scroll-stopping hook of max 8 words (pattern interrupt, curiosity gap, stakes or bold claim). Never start with
  "In this", "So", "Hey", "Today", "Watch as" or a flat scene description.
- Then short punchy sentences (3-9 words), concrete visible details, escalating tension, 1-2 rhetorical questions, ALL CAPS on max 2 words.
- Last sentence = the punchline that lands on the climax (optionally a 2-4 word button after it). No call-to-action, no emojis, no hashtags.
- Keep the narrative style named in "archetype". Different wording and structure for every item.
- Stay within the word_budget (+-10%). Remove filler ("crazy", "insane", "buckle up", "you won't believe").
- "hook_text": 2-4 CAPS words (curiosity gap or promise), different from the first spoken words.
{('- Creator notes to respect (first person where natural): ' + context) if context else ''}
Input JSON:
{json.dumps(items, ensure_ascii=False)}
Return ONLY a JSON array: [{{"id": 0, "voiceover_script": "...", "hook_text": "..."}}]
"""
    try:
        resp = _generate(client, model, None, prompt, log, stop)
        out = _extract_json(resp.text)
    except InterruptedError:
        raise
    except Exception as e:
        log(f"Atenție: rafinarea scripturilor a eșuat ({e}); folosesc scripturile originale.")
        return moments
    done = 0
    for o in out if isinstance(out, list) else []:
        try:
            m = moments[int(o["id"])]
            script = str(o.get("voiceover_script", "")).strip()
            if len(script.split()) < 12:
                continue
            m["voiceover_script"] = _trim_to_budget(script, _word_budget(m))
            ht = re.sub(r"[^A-Za-z0-9!?' ]", "", str(o.get("hook_text", ""))).strip().upper()[:40]
            if 2 <= len(ht.split()) <= 5:
                m["hook_text"] = ht
            done += 1
        except Exception:
            continue
    log(f"Scripturi rafinate: {done}/{len(moments)}.")
    return moments


def check_theme_material(client, model, video_file, requirements: str, game: str, log, stop) -> tuple:
    """Verificare strictă dacă există footage real pentru cerința specială cerută."""
    log(f"Verificare cerințe speciale: există material în video pentru „{requirements}”?...")
    prompt = f"""
You are a strict, no-nonsense video footage auditor. Inspect this {game} gameplay video carefully.
The user requested this specific theme / requirement: "{requirements}".

Your task is to determine whether this video actually contains clear, visible gameplay scenes matching "{requirements}".
- If the footage genuinely and clearly contains scenes of "{requirements}", return exists: true, and list the approximate timestamps (MM:SS) where it can be seen.
- If the footage does NOT contain "{requirements}" (or only contains unrelated gameplay like normal driving or walking), return exists: false, and explain what is actually shown in the video instead.
- Do NOT guess, do NOT hallucinate, and do NOT stretch the definition. Be completely strict.

Return ONLY a JSON object:
{{
  "exists": true,
  "reason": "1-2 sentence honest summary of what was found or why it does not exist",
  "timestamps": ["MM:SS"]
}}
"""
    try:
        resp = _generate(client, model, video_file, prompt, log, stop)
        data = _extract_json(resp.text)
        exists = bool(data.get("exists", False))
        reason = str(data.get("reason", "")).strip()
        return exists, reason
    except Exception as e:
        log(f"Atenție: verificarea preliminară a eșuat ({e}). Se continuă cu căutarea normală.")
        return True, ""


def _collect(client, model, video_file, info, n, game, requirements, used, log, stop, context="") -> list:
    """Cere până la n momente; întoarce doar momente valide (și, dacă s-a cerut o temă, doar cele care o respectă)."""
    found, used = [], list(used)
    remaining = n
    stalls = 0
    max_stalls = 1 if requirements else 3        # cu temă: dacă Gemini nu mai găsește nimic, ne oprim repede
    while remaining > 0 and stalls < max_stalls:
        batch = min(config.GEMINI_BATCH, remaining)
        resp = _generate(client, model, video_file, _build_prompt(batch, game, requirements, used, context), log, stop)
        try:
            raw = _extract_json(resp.text)
        except Exception as e:
            log(f"Răspuns invalid de la Gemini ({e}); reîncerc.")
            stalls += 1
            continue
        added = 0
        for m in raw if isinstance(raw, list) else []:
            if requirements and not (m.get("matches_request", False) and str(m.get("evidence", "")).strip()):
                continue                          # momentul nu conține tema cerută -> îl ignorăm
            v = _validate(m, info["duration"])
            if not v:
                continue
            if v["score"] < MIN_SCORE:
                log(f"  moment respins (scor calitate {v['score']:.0f} < {MIN_SCORE:.0f}): {v['title']}")
                continue
            span = (v["segments"][0][0], v["segments"][-1][1])
            if any(not (span[1] <= x["segments"][0][0] or span[0] >= x["segments"][-1][1]) for x in found):
                continue                          # se suprapune cu un moment deja ales
            found.append(v)
            used.append(f"{media.fmt_mmss(span[0])}-{media.fmt_mmss(span[1])}")
            added += 1
            remaining -= 1
            if remaining == 0:
                break
        stalls = 0 if added else stalls + 1
        log(f"  -> {len(found)}/{n} momente" + (f" cu tema „{requirements}”" if requirements else ""))
    return found


def find_moments(video_path: str, n: int, requirements: str, used_ranges: list,
                 game: str = config.DEFAULT_GAME, log=print, stop=lambda: False, warn=None,
                 context: str = "") -> list:
    """Alege momentele analizând video-ul pe bucăți (ordine aleatoare, doar cât e nevoie).
    Dacă tema cerută lipsește din footage, avertizează și completează fără temă."""
    import math
    import random
    warn = warn or log
    info = media.probe(video_path)
    client = genai.Client(api_key=config.load_api_key(), http_options=types.HttpOptions(
        timeout=240000, retry_options=types.HttpRetryOptions(attempts=1)))
    model = _pick_model(client, log)
    log(f"Model Gemini: {model}")

    ranges = media.chunk_ranges(info["duration"])
    order = list(range(len(ranges)))
    random.shuffle(order)
    log(f"Video împărțit în {len(ranges)} bucăți de ~{media.CHUNK_SEC // 60} min; analizez doar cât e necesar.")
    per_chunk = max(1, math.ceil(n / min(len(ranges), 3)))
    files = {}

    def chunk_file(ci):
        if ci not in files:
            files[ci] = _upload(client, video_path, log, stop, ranges[ci][0], ranges[ci][1])
        return files[ci]

    requirements = requirements.strip()
    moments = []
    used = list(used_ranges)

    def add_used(ms):
        for m in ms:
            used.append(f"{media.fmt_mmss(m['segments'][0][0])}-{media.fmt_mmss(m['segments'][-1][1])}")

    if requirements:
        for ci in order:
            if len(moments) >= n or stop():
                break
            vf = chunk_file(ci)
            exists, reason = check_theme_material(client, model, vf, requirements, game, log, stop)
            if not exists:
                log(f"  bucata {ci + 1}/{len(ranges)}: fără „{requirements}” ({reason[:120]})")
                continue
            log(f"✓ Material pentru „{requirements}” în bucata {ci + 1}/{len(ranges)}.")
            got = _collect(client, model, vf, info, min(per_chunk, n - len(moments)), game, requirements, used,
                           log, stop, context)
            for m in got:
                m["themed"] = True
            moments += got
            add_used(got)
        if not moments:
            msg = (f"Cerința specială „{requirements}” NU a fost găsită în footage.\n\n"
                   f"Generez automat cele mai bune {n} momente din video, fără cerințe speciale.")
            warn(msg)
            log(f"⚠ {msg}")
        elif len(moments) < n:
            warn(f"⚠ S-au găsit doar {len(moments)} din {n} momente cu tema „{requirements}”. "
                 f"Restul le generez automat, fără temă specifică.")

    for ci in order:
        remaining = n - len(moments)
        if remaining <= 0 or stop():
            break
        log(f"Se aleg {remaining} momente automat (bucata {ci + 1}/{len(ranges)})...")
        auto = _collect(client, model, chunk_file(ci), info, min(per_chunk, remaining), game, "", used,
                        log, stop, context)
        for m in auto:
            m["themed"] = False
        moments += auto
        add_used(auto)

    moments = polish_scripts(client, model, moments, game, context, log, stop)

    # Calibrare fină a cadrelor: snap la cel mai apropiat impact audio (sincronizare ritmică)
    for m in moments:
        new_segs = []
        for a, b in m.get("segments", []):
            a_snapped = media.snap_to_beat(video_path, a, window=0.6)
            new_segs.append([round(a_snapped, 2), round(b, 2)])
        m["segments"] = new_segs
        if m.get("climax_time"):
            m["climax_time"] = round(media.snap_to_beat(video_path, m["climax_time"], window=0.5), 2)

    return moments


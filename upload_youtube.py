#!/usr/bin/env python3
"""Încărcare automată a Shorts-urilor generate pe YouTube (YouTube Data API v3).

Automatizare completă:
  1. Preia automat fișierul `.txt` (ex: short_1.txt) aferent fiecărui clip și îl folosește
     direct ca descriere pe YouTube (inclusiv titlu și tag-uri din hashtag-uri).
  2. Poate fi rulat:
     - Manual per folder: python upload_youtube.py --dir output_shorts
     - Per fișier individual: python upload_youtube.py --file output_shorts/short_1.mp4
     - Cu simulare (fără consum de quota): python upload_youtube.py --dir output_shorts --dry-run
     - Cu programare automată: python upload_youtube.py --dir output_shorts --schedule-start "2026-11-23 18:00" --every-hours 8
     - Automat în fundal (daemon/watch): python upload_youtube.py --watch --dir output_shorts
     - Direct din GUI prin butonul „Urcă pe YouTube” sau automat la finalul generării.
  3. Ține evidența în cache/youtube_uploaded.json astfel încât niciun clip să nu fie încărcat de două ori.
  4. Protecție împotriva depășirii cotei zilnice YouTube API (max 6 clipuri/zi pe tier gratuit).
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
CLIENT_SECRET = os.path.join(BASE, "client_secret.json")
TOKEN_FILE = os.path.join(BASE, "cache", "youtube_token.json")
REGISTRY = os.path.join(BASE, "cache", "youtube_uploaded.json")
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
CATEGORY_GAMING = "20"
MAX_PER_DAY = 6


def check_client_secret() -> tuple:
    """Verifică existența client_secret.json și returnează (ok, mesaj)."""
    if os.path.exists(CLIENT_SECRET):
        return True, "OK"
    msg = (
        "Lipsește fișierul 'client_secret.json' pentru YouTube API.\n\n"
        "Pași rapizi de configurare (o singură dată, gratuit pe Google Cloud):\n"
        "1. Deschide https://console.cloud.google.com și creează un proiect nou (sau alege unul existent).\n"
        "2. Mergi la 'APIs & Services' -> 'Library' -> caută și activează 'YouTube Data API v3'.\n"
        "3. Mergi la 'OAuth consent screen' -> selectează 'External' -> completează numele aplicației "
        "și adaugă adresa ta de Gmail la 'Test users'.\n"
        "4. Mergi la 'Credentials' -> 'Create Credentials' -> 'OAuth client ID' -> tipul 'Desktop app'.\n"
        "5. Descarcă fișierul JSON descărcat și redenumește-l în rădăcina proiectului ca:\n"
        f"   {CLIENT_SECRET}\n\n"
        "După acest pas, prima rulare va deschide o pagină web pentru autorizare (o singură dată), "
        "iar token-ul va fi salvat automat în cache/youtube_token.json."
    )
    return False, msg


def get_service(log=print):
    """Inițializează și autentifică serviciul YouTube Data API v3."""
    ok, msg = check_client_secret()
    if not ok:
        raise FileNotFoundError(msg)

    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds = None
    if os.path.exists(TOKEN_FILE):
        try:
            creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
        except Exception as e:
            log(f"Token existent invalid ({e}); se reautentifică...")
            creds = None

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception:
                creds = None
        if not creds:
            log("Deschid browserul pentru autentificare Google YouTube...")
            flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRET, SCOPES)
            creds = flow.run_local_server(port=0)
        os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
        with open(TOKEN_FILE, "w", encoding="utf-8") as f:
            f.write(creds.to_json())
        try:
            os.chmod(TOKEN_FILE, 0o600)
        except Exception:
            pass
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def load_registry() -> dict:
    """Încarcă registrul clipurilor deja încărcate."""
    try:
        with open(REGISTRY, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_registry(reg: dict):
    """Salvează atomic registrul clipurilor încărcate."""
    os.makedirs(os.path.dirname(REGISTRY), exist_ok=True)
    tmp = REGISTRY + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=2, ensure_ascii=False)
    os.replace(tmp, REGISTRY)


def build_metadata(mp4: str) -> dict:
    """Extrage metadatele pentru YouTube (titlu, descriere, tag-uri).
    PRIORITIZEAZĂ fișierul .txt aferent fiecărui clip (ex: short_1.txt) pentru
    a folosi direct conținutul generat sau editat manual ca descriere pe YouTube!
    """
    folder, name = os.path.split(mp4)
    base_no_ext, _ = os.path.splitext(name)
    m = re.fullmatch(r"short_(\d+)\.mp4", name)
    cid = m.group(1) if m else None

    # Căutăm fișierul .txt aferent
    txt_candidates = []
    if cid:
        txt_candidates.append(os.path.join(folder, f"short_{cid}.txt"))
    txt_candidates.append(os.path.join(folder, f"{base_no_ext}.txt"))

    txt_path = next((p for p in txt_candidates if os.path.exists(p)), None)

    title = ""
    description = ""
    tags = []

    # 1. Citim fișierul .txt aferent clipului (conform cerinței explicite a utilizatorului)
    if txt_path:
        try:
            with open(txt_path, "r", encoding="utf-8") as f:
                raw_content = f.read().strip()
            
            lines = [l.strip() for l in raw_content.splitlines() if l.strip()]
            if lines:
                title = lines[0]  # Prima linie din fișier este titlul clipului
                # Întregul conținut al fișierului .txt este folosit ca descriere completă
                description = raw_content

            # Extragem hashtag-urile (#tag) din fișierul text pentru câmpul de tags YouTube
            found_tags = re.findall(r"#([A-Za-z0-9_]+)", raw_content)
            tags.extend(found_tags)
        except Exception:
            pass

    # 2. Completăm din meta_N.json dacă există și ceva lipsește
    meta_path = os.path.join(folder, f"meta_{cid}.json") if cid else ""
    if meta_path and os.path.exists(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
            if not title:
                title = str(meta.get("title", "")).strip()
            if not description:
                description = str(meta.get("description", "")).strip() or str(meta.get("voiceover_script", "")).strip()
            for t in meta.get("tags", []):
                clean_t = t.lstrip("#")
                if clean_t and clean_t not in tags:
                    tags.append(clean_t)
        except Exception:
            pass

    # 3. Fallback pe numele fișierului dacă titlul nu a fost găsit
    if not title:
        title = base_no_ext.replace("_", " ").title()

    # Asigurăm prezența hashtag-ului #Shorts în descriere și titlu (esențial pentru recunoașterea ca Short)
    if "#shorts" not in (title + " " + description).lower():
        description = (description + "\n\n" if description else "") + " ".join("#" + t for t in tags[:5]) + " #Shorts"

    # YouTube impune maxim 100 de caractere pentru titlu
    if "#shorts" not in title.lower():
        if len(title) > 91:
            title = title[:91].rstrip() + " #Shorts"
        else:
            title = title + " #Shorts"
    else:
        title = title[:100]

    # YouTube impune maxim 5000 caractere pentru descriere
    description = description[:4900].strip()

    # Curățăm tag-urile și eliminăm duplicatele
    seen = set()
    clean_tags = []
    for t in tags:
        t_low = t.lower()
        if t_low not in seen and len(t_low) >= 2:
            seen.add(t_low)
            clean_tags.append(t)

    return {
        "title": title,
        "description": description,
        "tags": clean_tags[:15],
        "txt_source": txt_path,
    }


def find_clips(directory: str) -> list:
    """Găsește toate videoclipurile short_*.mp4 dintr-un folder, ordonate numeric."""
    if not os.path.isdir(directory):
        return []
    files = []
    for name in os.listdir(directory):
        m = re.fullmatch(r"short_(\d+)\.mp4", name)
        if m:
            files.append((int(m.group(1)), os.path.join(directory, name)))
        elif name.lower().endswith(".mp4") and not name.endswith(".part.mp4"):
            files.append((999999, os.path.join(directory, name)))
    return [p for _, p in sorted(files)]


def upload_single_video(service, mp4: str, md: dict, privacy: str, publish_at: str = None, log=print) -> str:
    """Încarcă un videoclip cu suport pentru chunked resumable upload și retry automat."""
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    status = {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}
    if publish_at:
        status["privacyStatus"] = "private"  # Cerință YouTube API: publishAt necesită status inițial 'private'
        status["publishAt"] = publish_at

    body = {
        "snippet": {
            "title": md["title"],
            "description": md["description"],
            "tags": md["tags"],
            "categoryId": CATEGORY_GAMING,
        },
        "status": status,
    }

    media = MediaFileUpload(mp4, mimetype="video/mp4", chunksize=4 * 1024 * 1024, resumable=True)
    req = service.videos().insert(part="snippet,status", body=body, media_body=media)
    response, retries = None, 0

    last_pct = -1
    while response is None:
        try:
            st, response = req.next_chunk()
            if st:
                pct = int(st.progress() * 100)
                if pct != last_pct and pct % 20 == 0:
                    log(f"   Încărcare: {pct}%")
                    last_pct = pct
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and retries < 5:
                retries += 1
                time.sleep(2 ** retries)
                continue
            raise
        except (ConnectionError, TimeoutError, OSError):
            if retries >= 5:
                raise
            retries += 1
            time.sleep(2 ** retries)

    return response["id"]


def upload_batch(directory_or_files, privacy: str = "private", limit: int = MAX_PER_DAY,
                 schedule_start: str = None, every_hours: float = 8.0,
                 dry_run: bool = False, log=print, stop=lambda: False) -> list:
    """Funcție unificată de încărcare în lot, apelabilă direct din CLI sau din GUI."""
    if isinstance(directory_or_files, (list, tuple)):
        clips = [os.path.abspath(p) for p in directory_or_files]
    elif os.path.isfile(directory_or_files):
        clips = [os.path.abspath(directory_or_files)]
    elif os.path.isdir(directory_or_files):
        clips = find_clips(os.path.abspath(directory_or_files))
    else:
        log(f"Calea nu există: {directory_or_files}")
        return []

    reg = load_registry()
    todo = [c for c in clips if os.path.abspath(c) not in reg][:limit]

    if not todo:
        log("Nu există clipuri noi de încărcat (toate au fost deja urcate sau folderul e gol).")
        return []

    log(f"Clipurile găsite pentru încărcare ({len(todo)} noi):")
    for c in todo:
        md = build_metadata(c)
        txt_info = f" [din {os.path.basename(md['txt_source'])}]" if md.get("txt_source") else ""
        log(f"  • {os.path.basename(c)} -> \"{md['title']}\"{txt_info}")

    start_dt = None
    if schedule_start:
        try:
            start_dt = dt.datetime.strptime(schedule_start, "%Y-%m-%d %H:%M").astimezone()
        except Exception as e:
            log(f"Format dată programată invalid ({e}); folosește 'YYYY-MM-DD HH:MM'")

    service = None
    if not dry_run:
        try:
            service = get_service(log=log)
        except Exception as e:
            log(f"Eroare de autentificare YouTube: {e}")
            return []

    uploaded_results = []
    for i, mp4 in enumerate(todo):
        if stop():
            log("Încărcarea a fost oprită de utilizator.")
            break

        md = build_metadata(mp4)
        publish_at = None
        if start_dt:
            when = (start_dt + dt.timedelta(hours=every_hours * i)).astimezone(dt.timezone.utc)
            publish_at = when.strftime("%Y-%m-%dT%H:%M:%S.000Z")

        sched_info = f" (programat la {publish_at})" if publish_at else f" ({privacy})"
        log(f"\n[{i + 1}/{len(todo)}] Se încarcă {os.path.basename(mp4)}{sched_info}...")

        if dry_run:
            log(f"   [SIMULARE] Titlu: {md['title']}")
            log(f"   [SIMULARE] Descriere (din txt):\n{md['description'][:200]}...")
            log(f"   [SIMULARE] Tag-uri: {', '.join(md['tags'][:8])}")
            uploaded_results.append({"file": mp4, "id": "DRY_RUN_ID", "title": md["title"]})
            continue

        try:
            vid = upload_single_video(service, mp4, md, privacy, publish_at=publish_at, log=log)
            short_url = f"https://youtube.com/shorts/{vid}"
            log(f"   ✓ Succes! Clip publicat: {short_url}")

            reg[os.path.abspath(mp4)] = {
                "video_id": vid,
                "title": md["title"],
                "publish_at": publish_at,
                "privacy": privacy,
                "uploaded_at": dt.datetime.now().isoformat(timespec="seconds"),
                "txt_source": md.get("txt_source"),
            }
            save_registry(reg)
            uploaded_results.append({"file": mp4, "id": vid, "url": short_url, "title": md["title"]})
        except Exception as e:
            err_msg = str(e)
            log(f"   ⚠ EROARE la încărcare: {err_msg[:400]}")
            if "quotaExceeded" in err_msg or "uploadLimitExceeded" in err_msg:
                log("   Cota zilnică YouTube API a fost atinsă. Continuă mâine.")
                break

    return uploaded_results


def watch_and_upload(watch_dir: str, privacy: str = "private", poll_interval: int = 15,
                     limit_per_day: int = MAX_PER_DAY, dry_run: bool = False, log=print, stop=lambda: False):
    """Mod continuu de monitorizare: detectează automat când un Short este generat și îl încarcă."""
    log(f"Pornit mod automat de monitorizare pe: {watch_dir} (verificare la fiecare {poll_interval}s)")
    while not stop():
        try:
            reg = load_registry()
            all_clips = find_clips(watch_dir)
            pending = []
            for c in all_clips:
                if os.path.abspath(c) in reg:
                    continue
                # Verificăm dacă fișierul e stabil (nu mai este în curs de scriere)
                try:
                    s1 = os.path.getsize(c)
                    time.sleep(1)
                    s2 = os.path.getsize(c)
                    if s1 == s2 and s1 > 100000:
                        pending.append(c)
                except OSError:
                    pass

            if pending:
                log(f"\n[AUTO-UPLOAD] S-au detectat {len(pending)} clipuri noi!")
                upload_batch(pending, privacy=privacy, limit=limit_per_day, dry_run=dry_run, log=log, stop=stop)

        except Exception as e:
            log(f"[AUTO-UPLOAD] Eroare monitorizare: {e}")

        for _ in range(poll_interval):
            if stop():
                break
            time.sleep(1)


def main():
    ap = argparse.ArgumentParser(description="Upload automat YouTube Shorts (YouTube Data API v3)")
    ap.add_argument("--dir", help="Folder cu fișiere short_N.mp4 + short_N.txt")
    ap.add_argument("--file", help="Cale către un singur fișier .mp4")
    ap.add_argument("--privacy", choices=["private", "unlisted", "public"], default="private",
                    help="Vizibilitate: private (implicit, recomandat), unlisted sau public")
    ap.add_argument("--schedule-start", help='Prima dată programată în format "YYYY-MM-DD HH:MM"')
    ap.add_argument("--every-hours", type=float, default=8.0, help="Interval în ore între clipurile programate (ex: 8.0)")
    ap.add_argument("--limit", type=int, default=MAX_PER_DAY, help="Număr maxim de clipuri pe rulare (implicit 6)")
    ap.add_argument("--dry-run", action="store_true", help="Simulează încărcarea și afișează metadatele extrase din .txt")
    ap.add_argument("--watch", action="store_true", help="Rulare continuă: monitorizează folderul și încarcă automat clipurile noi")
    ap.add_argument("--interval", type=int, default=15, help="Interval de verificare în secunde pentru --watch (implicit 15)")
    args = ap.parse_args()

    target_dir = os.path.abspath(args.dir) if args.dir else os.path.join(BASE, "output_shorts")

    if args.watch:
        try:
            watch_and_upload(target_dir, privacy=args.privacy, poll_interval=args.interval,
                             limit_per_day=args.limit, dry_run=args.dry_run)
        except KeyboardInterrupt:
            print("\nModul watch a fost oprit.")
        return

    target = os.path.abspath(args.file) if args.file else target_dir
    upload_batch(target, privacy=args.privacy, limit=args.limit,
                 schedule_start=args.schedule_start, every_hours=args.every_hours,
                 dry_run=args.dry_run)


if __name__ == "__main__":
    main()

"""Randare FFmpeg 9:16: jump-cuts, fundal blur, zoom punch-in pe impact, grading, subtitrări, ducking + muzică, loudnorm."""
import glob
import os
import random
import subprocess
import threading

from . import config, media, sfx, styles, timeline as timeline_mod

_PROCS_LOCK = threading.Lock()
_ACTIVE_PROCS = set()


def kill_active_renders():
    """Oprește forțat toate procesele FFmpeg de randare active (apelată la Stop sau închidere GUI)."""
    with _PROCS_LOCK:
        for p in list(_ACTIVE_PROCS):
            try:
                p.terminate()
            except Exception:
                pass

FG_SIZE = 1080            # gameplay-ul se afișează pătrat 1080x1080 (crop central, mult mai mare decât 16:9)
FG_Y = 420                # poziția pe verticală (sub zona de titlu, deasupra zonei UI a platformei)
MAX_PUNCHES = 6


def pick_music() -> str:
    exts = ("mp3", "wav", "m4a", "ogg", "flac", "aac")
    files = []
    for e in exts:
        files += glob.glob(os.path.join(config.MUSIC_DIR, f"*.{e}"))
    return random.choice(files) if files else ""


def _has_audio(path: str) -> bool:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                          "stream=codec_type", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    return "audio" in out


# Delegat către modulul unificat timeline
fit_segments = timeline_mod.fit_segments



def _zoom_expr(duration: float, pulses: list, base: float, punch: float) -> str:
    terms = [f"{base}*t/{duration:.3f}"]
    for tp in pulses:
        terms.append(f"if(gte(t,{tp:.3f}),{punch}*exp(-7*(t-{tp:.3f})),0)")
    return "1+" + "+".join(terms)


def _esc_path(p: str) -> str:
    return p.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def render_short(src: str, segments: list, voice_wav: str, ass_path: str, out_path: str,
                 music: str = "", log=print, style: dict = None,
                 teaser_seg: list = None, climax_time: float = None,
                 timeline=None) -> tuple:
    style = style or styles.STYLES[0]
    info = media.probe(src)
    voice_dur = media.audio_duration(voice_wav)

    if timeline is None:
        timeline = timeline_mod.build_timeline(segments, voice_dur, info["duration"],
                                               teaser_seg=teaser_seg, climax_time=climax_time)

    all_segs = timeline.all_segs
    durs = [round(b - a, 3) for a, b in all_segs]
    D = timeline.duration
    has_audio = _has_audio(src)

    # momente de impact: cut-uri + peak-uri audio
    pulses, cum = [], 0.0
    for (a, b), d in zip(all_segs, durs):
        if cum > 0:
            pulses.append(cum + 0.02)
        pulses += [cum + p for p in media.audio_peaks(src, a, b, max_peaks=2)]
        cum += d
    pulses = sorted(pulses)
    pruned = []
    for p in pulses:
        if not pruned or p - pruned[-1] >= 1.5:
            pruned.append(p)
    pulses = pruned[:MAX_PUNCHES]

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    for a, b in all_segs:
        cmd += ["-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", src]
    k = len(all_segs)
    cmd += ["-i", voice_wav]
    voice_idx = k
    music_idx = None
    if music:
        mdur = 0.0
        try:
            mdur = media.audio_duration(music)
        except Exception:
            pass
        off = random.uniform(0, max(0.0, mdur - D - 5)) if mdur > D + 10 else 0.0
        cmd += ["-stream_loop", "-1", "-ss", f"{off:.2f}", "-t", f"{D + 1:.2f}", "-i", music]
        music_idx = k + 1

    # efecte sonore sincronizate din timeline
    whooshes = timeline.whooshes
    hook_pop_at = timeline.hook_pop_at
    mid_pop_at = timeline.mid_pop_at
    climax_pop_at = timeline.climax_pop_at

    extra_pops = []
    if mid_pop_at > hook_pop_at + 1.8:
        extra_pops.append((mid_pop_at, "mid"))
    if climax_pop_at > 0.0 and climax_pop_at != mid_pop_at:
        extra_pops.append((climax_pop_at, "climax"))

    sfx_wav = os.path.splitext(out_path)[0] + "_sfx.wav"
    sfx.make_track(sfx_wav, D, pop_at=hook_pop_at, whoosh_at=whooshes,
                   teaser_dur=timeline.teaser_dur, climax_at=climax_pop_at, extra_pops=extra_pops)
    sfx_idx = (music_idx if music_idx is not None else k) + 1
    cmd += ["-i", sfx_wav]

    f = []
    # --- concat segmente (jump-cuts) ---
    parts = []
    for i in range(k):
        f.append(f"[{i}:v]fps={config.OUT_FPS},setsar=1,format=yuv420p[cv{i}]")
        if has_audio:
            f.append(f"[{i}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[ca{i}]")
        else:
            f.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{durs[i]:.3f}[ca{i}]")
        parts.append(f"[cv{i}][ca{i}]")
    f.append("".join(parts) + f"concat=n={k}:v=1:a=1[vcat][gaudio]")

    # --- video ---
    f.append("[vcat]split=2[vb][vf]")
    f.append("[vb]scale=128:228:force_original_aspect_ratio=increase,crop=128:228,boxblur=luma_radius=6:luma_power=2,"
             f"scale={config.OUT_W}:{config.OUT_H}:flags=bilinear,eq=brightness=-0.14:saturation=1.2[bg]")
    z = _zoom_expr(D, pulses, style["zoom"], style["punch"])
    f.append(
        f"[vf]crop='min(iw,ih)':'min(iw,ih)',scale=w='{FG_SIZE}*({z})':h='{FG_SIZE}*({z})':eval=frame:flags=bilinear,"
        f"crop={FG_SIZE}:{FG_SIZE},unsharp=3:3:0.8:3:3:0.0,eq=contrast=1.08:saturation=1.18:gamma=0.98,"
        f"vignette=PI/6:eval=init[fg]"
    )
    acc = style["accent_hex"]
    f.append(
        f"[bg][fg]overlay=(W-w)/2:{FG_Y}:shortest=1,"
        f"drawbox=x=0:y={FG_Y - 6}:w=iw:h=6:color={acc}@0.9:t=fill,"
        f"drawbox=x=0:y={FG_Y + FG_SIZE}:w=iw:h=6:color={acc}@0.9:t=fill,"
        f"ass='{_esc_path(ass_path)}'[vsub]"
    )
    f.append(f"color=c={acc}@0.95:s={config.OUT_W}x16:r={config.OUT_FPS}:d={D:.3f}[pbar]")
    f.append(f"[vsub][pbar]overlay=x='-w+w*(t/{D:.3f})':y={config.OUT_H - 16}:eval=frame,format=yuv420p[vout]")

    # --- audio ---
    nkeys = 2 if music_idx is not None else 1
    keys = "".join(f"[vkey{i}]" for i in range(nkeys))
    # Curba de egalizare stil Shure SM7B: filtru trece-sus 75Hz, căldură 250Hz, claritate/prezență la 3.4kHz
    f.append(f"[{voice_idx}:a]aresample=48000,aformat=channel_layouts=stereo,highpass=f=75,"
             f"equalizer=f=250:width_type=o:w=1.0:g=1.5,equalizer=f=3400:width_type=o:w=1.2:g=2.8,"
             f"acompressor=threshold=0.07:ratio=3.5:attack=4:release=75:makeup=2.2,volume=1.22,"
             f"asplit={nkeys + 1}{keys}[vmix]")
    f.append(f"[gaudio]volume={config.GAME_VOLUME}[g]")
    f.append("[g][vkey0]sidechaincompress=threshold=0.02:ratio=14:attack=10:release=450:makeup=1[gd]")
    mix_in = "[gd]"
    if music_idx is not None:
        f.append(f"[{music_idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume={config.MUSIC_VOLUME},"
                 f"afade=t=in:d=1,afade=t=out:st={max(0.0, D - 2):.2f}:d=2,atrim=0:{D:.3f}[m]")
        f.append("[m][vkey1]sidechaincompress=threshold=0.02:ratio=8:attack=10:release=500:makeup=1[md]")
        mix_in += "[md]"
    f.append(f"[{sfx_idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.60[sx]")
    mix_in += "[sx]"
    n_in = 4 if music_idx is not None else 3
    f.append(f"{mix_in}[vmix]amix=inputs={n_in}:duration=first:normalize=0:dropout_transition=0,"
             f"loudnorm=I={config.TARGET_LUFS}:TP=-1.5:LRA=11,aresample=48000[aout]")

    cmd += ["-filter_complex", ";".join(f),
            "-map", "[vout]", "-map", "[aout]", "-t", f"{D:.3f}",
            "-c:v", "libx264", "-preset", config.X264_PRESET, "-crf", str(config.CRF), "-threads", "0",
            "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(config.OUT_FPS),
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out_path]

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    with _PROCS_LOCK:
        _ACTIVE_PROCS.add(proc)
    try:
        stdout, stderr = proc.communicate()
    finally:
        with _PROCS_LOCK:
            _ACTIVE_PROCS.discard(proc)
        try:
            os.remove(sfx_wav)
        except Exception:
            pass

    if proc.returncode != 0:
        if proc.returncode in (-15, -9) or "SIGTERM" in (stderr or "") or "SIGKILL" in (stderr or ""):
            raise InterruptedError("Randare oprită de utilizator.")
        raise RuntimeError("Randarea FFmpeg a eșuat:\n" + (stderr or "")[-2500:])
    return D, all_segs

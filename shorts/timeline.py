"""Modul unificat pentru calculul și sincronizarea temporală (timeline) a fiecărui clip.

Garantează că subtitrările ASS, efectele sonore SFX și filtrele FFmpeg citesc din EXACT
aceleași momente temporale (D, hook, mid, climax, whooshes) și mapează poziția REALĂ
a climax_time din sursă în montajul final.
"""
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class ClipTimeline:
    duration: float                      # Durata totală D a clipului final (secunde)
    teaser_active: bool
    teaser_dur: float
    hook_start: float                    # Debutul poveștii principale (după teaser)
    hook_pop_at: float                   # Pop-up exclamație deschidere
    mid_pop_at: float                    # Pop-up tensiune mediană (0.0 dacă lipsește)
    climax_at: float                     # Poziția REALĂ a climaxului în clipul montat (0..D)
    climax_pop_at: float                 # Sincronizat cu climax_at (0.0 dacă clipul e prea scurt)
    whooshes: List[float]                # Timestamp-urile cut-urilor pentru efectul whoosh
    fit_segs: List[List[float]]          # Segmentele finale adaptate
    all_segs: List[List[float]]          # [teaser_seg] + fit_segs
    source_climax_time: Optional[float]  # Timpul din sursa video originală
    climax_mapped: bool                  # True dacă climaxul a fost găsit și mapat din sursă


def fit_segments(segments: List[List[float]], voice_dur: float, video_dur: float,
                 climax_time: Optional[float] = None) -> List[List[float]]:
    """Potrivește durata clipului cu vocea (+0.5s după CTA), garantând că segmentul
    care conține momentul culminant (climax_time) NU este niciodată eliminat din montaj.
    """
    segs = [[round(float(a), 3), round(float(b), 3)] for a, b in segments]
    if not segs:
        return []

    target = max(6.0, voice_dur + 0.5)
    total = sum(b - a for a, b in segs)

    # Identificăm segmentul care conține climaxul
    climax_idx = None
    if climax_time is not None:
        for idx, (a, b) in enumerate(segs):
            if a <= climax_time <= b:
                climax_idx = idx
                break

    if total < target:
        grow = target - total
        a, b = segs[-1]
        b2 = min(video_dur, b + grow)
        grow -= (b2 - b)
        a2 = max(0.0, a - grow) if grow > 0 else a
        grow -= (a - a2)
        segs[-1] = [a2, b2]

        if grow > 0.05 and len(segs) > 1:
            s0_a, s0_b = segs[0]
            s0_a2 = max(0.0, s0_a - grow)
            segs[0] = [s0_a2, s0_b]

    elif total > target:
        excess = total - target

        while excess > 0.02 and len(segs) > 1:
            last_idx = len(segs) - 1
            if last_idx == climax_idx:
                # Ultimul segment conține climaxul: nu-l eliminăm!
                a, b = segs[last_idx]
                min_safe_b = max(a + 2.0, (climax_time + 0.6) if climax_time else a + 2.0)
                max_cut = max(0.0, b - min_safe_b)
                if max_cut > 0.05:
                    cut = min(excess, max_cut)
                    segs[last_idx] = [a, round(b - cut, 3)]
                    excess -= cut
                break
            else:
                a, b = segs[last_idx]
                seg_dur = b - a
                if seg_dur - excess >= 2.0:
                    segs[last_idx] = [a, round(b - excess, 3)]
                    excess = 0.0
                    break
                else:
                    excess -= seg_dur
                    segs.pop()
                    if excess < 0:
                        segs[-1][1] = min(video_dur, round(segs[-1][1] - excess, 3))
                        excess = 0.0
                        break

        if excess > 0.05 and len(segs) > 0 and climax_idx != 0:
            a, b = segs[0]
            seg_dur = b - a
            cut = min(excess, max(0.0, seg_dur - 2.0))
            if cut > 0:
                segs[0] = [round(a + cut, 3), b]
                excess -= cut

    return [[round(a, 3), round(b, 3)] for a, b in segs]


def build_timeline(segments: List[List[float]], voice_dur: float, video_dur: float,
                   teaser_seg: Optional[List[float]] = None,
                   climax_time: Optional[float] = None) -> ClipTimeline:
    """Construiește reprezentarea temporală completă și unificată a clipului final."""
    teaser_dur = round(teaser_seg[1] - teaser_seg[0], 3) if (teaser_seg and len(teaser_seg) == 2) else 0.0
    teaser_active = teaser_dur > 0.3

    story_target = max(6.0, voice_dur - teaser_dur) if teaser_active else voice_dur
    fit_segs = fit_segments(segments, story_target, video_dur, climax_time=climax_time)

    all_segs = ([teaser_seg] if teaser_active else []) + fit_segs
    durs = [round(b - a, 3) for a, b in all_segs]
    D = round(sum(durs), 3)

    hook_start = teaser_dur if teaser_active else 0.0
    hook_pop_at = round(hook_start + 0.05, 3)

    mid_pop_at = 0.0
    if D > 14.0:
        mid_calc = hook_start + (D - hook_start) * 0.42
        if mid_calc > hook_pop_at + 1.8 and mid_calc < D - 3.5:
            mid_pop_at = round(mid_calc, 3)

    climax_mapped = False
    climax_in_clip = 0.0

    if climax_time is not None:
        cum_t = teaser_dur
        for a, b in fit_segs:
            if a <= climax_time <= b:
                climax_in_clip = cum_t + (climax_time - a)
                climax_mapped = True
                break
            cum_t += (b - a)

    # Fallback documentat dacă climax_time nu a fost găsit în segmentele montate:
    # Plasam climaxul la momentul de payoff din final (~1.5s înainte de sfârșit)
    if not climax_mapped or climax_in_clip <= hook_start + 2.0 or climax_in_clip >= D - 0.2:
        climax_in_clip = max(hook_start + 4.0, D - 1.8) if D > 8.0 else max(0.5, D * 0.8)
        climax_mapped = False

    climax_at = round(climax_in_clip, 3)
    climax_pop_at = climax_at if D > 10.0 else 0.0

    whooshes = []
    c = 0.0
    for d in durs[:-1]:
        c += d
        whooshes.append(round(c - 0.05, 3))

    return ClipTimeline(
        duration=D,
        teaser_active=teaser_active,
        teaser_dur=teaser_dur,
        hook_start=round(hook_start, 3),
        hook_pop_at=hook_pop_at,
        mid_pop_at=mid_pop_at,
        climax_at=climax_at,
        climax_pop_at=climax_pop_at,
        whooshes=whooshes,
        fit_segs=fit_segs,
        all_segs=all_segs,
        source_climax_time=climax_time,
        climax_mapped=climax_mapped,
    )

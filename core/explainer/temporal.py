"""Temporal narration engine (Explainer v10).

Deep root cause of v1-v9 "narration does not match the video":
every stage described a STATIC instant, then played that clause
over seconds of MOTION.

* consensus vision saw one mid frame (pass A) or start+end stills
  (pass B) and answered a still-image checklist -- ACTION was
  guessed from a frozen pose;
* narration clauses were canned templates keyed to a CLIP *image*
  label ("fills the frame", "stares ahead") -- CLIP cannot see
  verbs, direction, or change, so verification could only check
  nouns;
* the played slice was the centre of the shot, chosen before the
  clause existed, so the subject the clause names often peaked
  late (or had already left) while narration started at frame 0;
* slice speed was stretched (slow-motion) to fit narration
  duration, changing the action the viewer sees;
* shots were narrated as isolated states, never as change from
  the previous shot, so it never sounded like a story.

v10 unit of narration = ACTION OVER TIME. Each selected shot is
sampled as an ordered frame sequence; motion analysis (frame
difference, global camera shift via phase correlation, change
centroid trajectory, change-area trend) classifies what actually
moves and which way; an ordered-frames vision prompt describes
START -> CHANGE -> END; the clause is built from the dominant
action across the whole slice; the slice in/out is re-chosen
around the moment the named subject peaks; verbs are verified
against motion + label trajectory (static clauses only for
static shots, fall/rise/lateral only with matching direction);
shots with an internal cut or action reversal are dropped, not
narrated around.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

# ------------------------------------------------------------ motion
MOTION_CLASSES = (
    "static", "camera_pan", "approach", "recede", "rise", "fall",
    "lateral", "action", "internal_cut",
)

# Clauses that claim stillness: only legal on static/camera shots.
STATIC_CLAUSE_RE = re.compile(
    r"\b(fills the frame|holds on|stares|stands|watches|waiting|"
    r"unmoving|still|silence|spread|stretches|dominates|looms|"
    r"gather|appears|holds the frame|holds their breath|"
    r"cannot look away|never leave)\b", re.I)
# Verb -> motion classes that can support it.
VERB_MOTION = {
    "fall": ("fall", "action"), "falls": ("fall", "action"),
    "drops": ("fall", "action"), "plummets": ("fall", "action"),
    "flies": ("rise", "lateral", "action"),
    "soars": ("rise", "lateral", "action"),
    "rises": ("rise", "action"), "climbs": ("rise", "action"),
    "walks": ("lateral", "action", "camera_pan"),
    "runs": ("lateral", "action"), "sprints": ("lateral", "action"),
    "crosses": ("lateral", "camera_pan", "action"),
    "turns": ("action", "lateral", "camera_pan", "approach"),
    "reaches": ("action", "approach"),
    "fights": ("action",), "clash": ("action",),
    "approaches": ("approach", "action"),
    "recedes": ("recede", "action"),
}


def classify_motion(frames: Sequence[Any]) -> Dict[str, Any]:
    """Classify dominant motion from ordered grayscale frames.

    frames: sequence of 2D numpy arrays (same shape, float or
    uint8). Pure/deterministic so it is unit-testable on synthetic
    sequences. Returns class + evidence numbers.
    """
    import numpy as np
    if len(frames) < 3:
        return {"class": "static", "mean_diff": 0.0, "max_diff": 0.0,
                "camera_shift": [0.0, 0.0], "centroid_shift": [0.0, 0.0],
                "area_trend": 0.0, "reversal": False, "mover": "static", "residual_diff": 0.0, "subject_centroid_shift": [0.0, 0.0],
                "internal_cut": False, "confidence": 0.0}
    grays = []
    for f in frames:
        arr = np.asarray(f, dtype=np.float32)
        if arr.max() > 1.5:
            arr = arr / 255.0
        grays.append(arr)
    h, w = grays[0].shape[:2]
    diffs, centroids, areas, shifts, residuals = [], [], [], [], []
    ys, xs = np.mgrid[0:h, 0:w]
    try:
        import cv2
        window = cv2.createHanningWindow((w, h), cv2.CV_32F)
    except Exception:
        cv2 = None
        window = None
    for i in range(len(grays) - 1):
        d = np.abs(grays[i + 1] - grays[i])
        diffs.append(float(d.mean()))
        total = float(d.sum()) + 1e-9
        centroids.append((float((d * xs).sum() / total) / w,
                          float((d * ys).sum() / total) / h))
        areas.append(float((d > 0.08).mean()))
        if cv2 is not None:
            try:
                # phaseCorrelate mutates its inputs (applies the
                # window in place) -- copies are mandatory, else
                # every later diff is computed on windowed frames.
                # v11: camera shift = MEDIAN of quadrant shifts.
                # Whole-frame phase correlation tracks a lone
                # moving subject and calls it a camera pan (the
                # v10 "slides past" over a head-turn). Background
                # quadrants agree on a real pan; a subject moving
                # in one quadrant is outvoted by the other three.
                qs = []
                for qy in (0, h // 2):
                    for qx in (0, w // 2):
                        a = grays[i][qy:qy + h // 2, qx:qx + w // 2]
                        b = grays[i + 1][qy:qy + h // 2,
                                         qx:qx + w // 2]
                        if a.std() < 0.01 and b.std() < 0.01:
                            qs.append((0.0, 0.0)); continue
                        qw = cv2.createHanningWindow(
                            (a.shape[1], a.shape[0]), cv2.CV_32F)
                        (sx, sy), _r = cv2.phaseCorrelate(
                            a.copy(), b.copy(), qw)
                        qs.append((float(sx) / w, float(sy) / h))
                # Only trust a shift >=3 quadrants agree on
                # (within 1% of frame); disagreement = subject
                # motion contaminating quadrants, not a pan.
                best = (0.0, 0.0)
                for q in qs:
                    agree = [o for o in qs
                             if abs(o[0] - q[0]) < 0.01
                             and abs(o[1] - q[1]) < 0.01]
                    if len(agree) >= 3:
                        best = (float(np.median([o[0] for o in agree])),
                                float(np.median([o[1] for o in agree])))
                        break
                shifts.append((max(-0.03, min(0.03, best[0])),
                               max(-0.03, min(0.03, best[1]))))
            except Exception:
                shifts.append((0.0, 0.0))
        else:
            shifts.append((0.0, 0.0))
        # v11 global-motion compensation: warp previous frame by
        # the measured camera shift; what still differs is subject
        # motion relative to background. Camera verbs are legal
        # only when residual is low; subject verbs only when the
        # residual (not the pan) carries the movement.
        sx_px, sy_px = shifts[-1][0] * w, shifts[-1][1] * h
        if cv2 is not None and (abs(sx_px) > 0.5 or abs(sy_px) > 0.5):
            mat = np.float32([[1, 0, sx_px], [0, 1, sy_px]])
            warped = cv2.warpAffine(grays[i], mat, (w, h),
                                    borderMode=cv2.BORDER_REPLICATE)
            residuals.append(float(np.abs(grays[i + 1] - warped).mean()))
        else:
            residuals.append(diffs[-1])
    mean_diff = float(np.mean(diffs))
    max_diff = float(np.max(diffs))
    median_diff = float(np.median(diffs)) + 1e-9
    # Internal cut: one transition dwarfs the rest.
    internal_cut = bool(max_diff > 0.18
                        and max_diff > 5.0 * median_diff)
    half = max(1, len(centroids) // 2)
    cx = float(np.mean([c[0] for c in centroids[half:]])
               - np.mean([c[0] for c in centroids[:half]]))
    cy = float(np.mean([c[1] for c in centroids[half:]])
               - np.mean([c[1] for c in centroids[:half]]))
    cam_x = float(np.sum([s[0] for s in shifts]))
    cam_y = float(np.sum([s[1] for s in shifts]))
    area_trend = float(np.mean(areas[half:]) - np.mean(areas[:half]))
    # Action reversal: centroid velocity flips sign strongly.
    reversal = False
    if len(centroids) >= 4:
        vx = [centroids[i + 1][0] - centroids[i][0]
              for i in range(len(centroids) - 1)]
        vy = [centroids[i + 1][1] - centroids[i][1]
              for i in range(len(centroids) - 1)]
        for v in (vx, vy):
            first = float(np.mean(v[:len(v) // 2]))
            second = float(np.mean(v[len(v) // 2:]))
            if first * second < 0 and abs(first) > 0.05 \
                    and abs(second) > 0.05:
                reversal = True
    cam_mag = (cam_x ** 2 + cam_y ** 2) ** 0.5
    residual_diff = float(np.mean(residuals)) if residuals else mean_diff
    # Subject centroid motion corrected for camera travel.
    subj_cx, subj_cy = cx - cam_x, cy - cam_y
    if mean_diff < 0.02:
        mover = "static"
    elif cam_mag > 0.05 and residual_diff < 0.55 * mean_diff:
        mover = "camera"
    elif residual_diff > 0.03 and cam_mag <= 0.05:
        mover = "subject"
    elif residual_diff > 0.03 and cam_mag > 0.05:
        mover = "both"
    else:
        mover = "ambiguous"
    # Residual motion after removing global camera shift decides
    # whether the SUBJECT moves or only the camera does.
    if internal_cut:
        cls, conf = "internal_cut", 0.9
    elif mean_diff < 0.02:
        cls, conf = "static", 0.85
    elif mover == "camera":
        cls, conf = "camera_pan", 0.75
    elif subj_cy > 0.07 and subj_cy > abs(subj_cx) and mover != "camera":
        cls, conf = "fall", 0.65
    elif subj_cy < -0.07 and abs(subj_cy) > abs(subj_cx) and mover != "camera":
        cls, conf = "rise", 0.65
    elif abs(subj_cx) > 0.07 and mover != "camera":
        cls, conf = "lateral", 0.65
    elif area_trend > 0.05:
        cls, conf = "approach", 0.55
    elif area_trend < -0.05:
        cls, conf = "recede", 0.55
    elif mean_diff >= 0.03:
        cls, conf = "action", 0.6
    elif cam_mag > 0.03:
        cls, conf = "camera_pan", 0.55
    else:
        cls, conf = "static", 0.5
    return {"class": cls, "mean_diff": round(mean_diff, 4),
            "max_diff": round(max_diff, 4),
            "camera_shift": [round(cam_x, 3), round(cam_y, 3)],
            "centroid_shift": [round(cx, 3), round(cy, 3)],
            "area_trend": round(area_trend, 4),
            "reversal": reversal, "internal_cut": internal_cut,
            "confidence": conf, "mover": mover,
            "residual_diff": round(residual_diff, 4),
            "subject_centroid_shift": [round(subj_cx, 3),
                                       round(subj_cy, 3)]}


def sample_frames(source: str, start: float, end: float,
                  count: int = 8, width: int = 160) -> List[Any]:
    """Ordered grayscale frames across a slice (motion analysis)."""
    frames: List[Any] = []
    try:
        import cv2
        cap = cv2.VideoCapture(source)
        fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
        for i in range(count):
            frac = i / max(1, count - 1)
            t = start + (end - start) * (0.02 + 0.96 * frac)
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            h = max(1, int(gray.shape[0] * width / gray.shape[1]))
            frames.append(cv2.resize(gray, (width, h)))
        cap.release()
    except Exception:
        return frames
    return frames


def motion_profile(source: str, start: float, end: float,
                   count: int = 8) -> Dict[str, Any]:
    return classify_motion(sample_frames(source, start, end, count))


# ------------------------------------------------- temporal vision
TEMPORAL_PROMPT = (
    "Each ROW shows {n} frames from ONE short clip, in time order "
    "left to right. For EACH row describe the CHANGE over time, "
    "not a single frame. Answer exactly one line per row:\n"
    "'N: START=<what is visible first> CHANGE=<the main action or "
    "movement, one verb phrase> END=<what is visible last> "
    "MOVES=<subject|camera|both|still|cut>'\n"
    "MOVES=cut if the scene itself changes inside the row. "
    "Never invent people or objects. No preamble."
)


def parse_temporal(raw: str, rows: int) -> List[Dict[str, str]]:
    """Parse START/CHANGE/END/MOVES lines; missing rows stay empty."""
    out = [{"start": "", "change": "", "end": "", "moves": ""}
           for _ in range(rows)]
    for line in str(raw or "").splitlines():
        m = re.match(r"\s*(?:ROW\s*)?(\d+)\s*[:.)]\s*(.*)", line, re.I)
        if not m:
            continue
        idx = int(m.group(1)) - 1
        if not (0 <= idx < rows):
            continue
        body = m.group(2)
        for field in ("start", "change", "end", "moves"):
            fm = re.search(field + r"\s*=\s*([^=]+?)(?=\s+(?:START|"
                           r"CHANGE|END|MOVES)\s*=|$)", body, re.I)
            if fm:
                out[idx][field] = fm.group(1).strip(" .")
    return out


# ------------------------------------------------------ alignment
def align_slice(scores: Sequence[float], shot_start: float,
                shot_end: float, want_seconds: float,
                ) -> Dict[str, Any]:
    """Choose slice in/out around where the named subject peaks.

    scores: CLIP score of the clause/label at evenly spaced
    frames across [shot_start, shot_end]. Narration must start
    when the subject is already visible and the peak must fall
    inside the first half of the played slice, so the words and
    the picture arrive together.
    """
    span = max(0.1, shot_end - shot_start)
    want = max(1.2, min(want_seconds, span))
    if not scores:
        mid = (shot_start + shot_end) / 2
        start = max(shot_start, mid - want / 2)
        return {"in": round(start, 3),
                "out": round(min(shot_end, start + want), 3),
                "peak_frac": 0.5, "peak_offset": round(want / 2, 3),
                "opening_score": None}
    peak = max(range(len(scores)), key=lambda i: scores[i])
    peak_time = shot_start + span * (peak / max(1, len(scores) - 1))
    # Peak at ~35% into the slice: subject visible at narration
    # start, action still unfolding while the clause plays.
    start = peak_time - want * 0.35
    start = max(shot_start, min(start, shot_end - want))
    if start < shot_start:
        start = shot_start
    out = min(shot_end, start + want)
    if out - start < want and out >= shot_end:
        start = max(shot_start, out - want)
    return {"in": round(start, 3), "out": round(out, 3),
            "peak_frac": round((peak_time - start)
                               / max(0.1, out - start), 3),
            "peak_offset": round(peak_time - start, 3),
            "opening_score": scores[0]}


# ------------------------------------------------- verb verification
def verify_clause_temporal(clause: str, motion: Dict[str, Any],
                           label_trajectory: Sequence[str] = (),
                           claimed_label: str = "",
                           ) -> Dict[str, Any]:
    """A clause is legal only if its verbs match the motion.

    CLIP (image model) cannot verify verbs; motion analysis can.
    Static clauses on moving shots and direction verbs without
    matching direction are the v9 mismatch class -- reject them.
    """
    issues: List[str] = []
    cls = motion.get("class", "static")
    if motion.get("internal_cut"):
        issues.append("internal_cut_inside_slice")
    if motion.get("reversal") and cls in ("fall", "rise", "lateral"):
        issues.append("action_reversal_inside_slice")
    low = clause.lower()
    mover = motion.get("mover", "")
    if "camera" in low and mover in ("subject", "static"):
        issues.append(f"camera_verb_but_mover_{mover}")
    if mover == "camera" and re.search(
            r"\b(falls|drops|plunges|rises|climbs|slides past|"
            r"crosses the frame|pulls away|shrinks away)\b", low) \
            and "camera" not in low:
        issues.append("subject_verb_but_camera_moves")
    if mover == "ambiguous" and re.search(
            r"\b(camera|falls|drops|rises|climbs|slides|crosses)\b",
            low):
        issues.append("direction_verb_on_ambiguous_motion")
    if STATIC_CLAUSE_RE.search(clause) and cls in (
            "fall", "rise", "lateral", "action", "approach"):
        issues.append(f"static_clause_on_{cls}_shot")
    for verb, allowed in VERB_MOTION.items():
        if re.search(r"\b" + verb + r"\b", low) \
                and cls not in allowed \
                and cls not in ("camera_pan",):
            # A stable claimed label can still support the verb
            # (e.g. "falls" label on every frame) -- trajectory
            # evidence beats a weak centroid estimate.
            stable = bool(label_trajectory) and all(
                claimed_label in t for t in label_trajectory)
            if not stable:
                issues.append(f"verb_{verb}_vs_motion_{cls}")
    if claimed_label and label_trajectory:
        present = sum(1 for t in label_trajectory
                      if claimed_label in t)
        if present == 0:
            issues.append("claimed_label_absent_all_frames")
        elif present < len(label_trajectory) / 2:
            issues.append("claimed_label_minority_of_frames")
    return {"ok": not issues, "issues": issues, "motion_class": cls}


# ------------------------------------------------------- narration
# Subject phrase per CLIP label (noun only -- the verb comes from
# motion, never from the static label template).
LABEL_SUBJECT = {
    "glowing circular device": "The glowing circular device",
    "face close-up": "That face",
    "red-haired man": "The red-haired hero",
    "old woman": "The old woman with white hair",
    "airplane": "The plane",
    "crowd watching": "The crowd",
    "rain": "The rain",
    "lightning": "Lightning",
    "bridge at sunset": "The bridge at sunset",
    "city rooftops": "The city rooftops",
    "open landscape": "The open landscape",
    "falling through sky": "The hero",
    "flying through sky": "The hero",
    "holding glowing object": "The glowing object",
    "large machine": "The towering machine",
    "empty scenery": "The empty scenery",
    "night sky": "The night sky",
    "two people together": "The figures together",
    "person walking alone": "The lone figure",
    "storm clouds": "The storm clouds",
    "dragon": "The dragon",
    "desert": "The desert",
    "snow mountains": "The snow mountains",
    "cave": "The cave",
    "woman with staff": "The young woman with her staff",
    "sword fight": "The sword fight",
    "forest": "The forest",
    "ocean": "The ocean",
    "fire": "The flames",
    "village": "The village",
}
# Motion verb phrases, variant-rotated for variety. Every phrase
# describes change across the slice, not an instant.
MOTION_PHRASE = {
    "static": ["holds the frame as tension builds",
               "stays locked in place, waiting",
               "does not move, and that says everything"],
    "camera_pan": ["slides past as the camera moves",
                   "reveals more as the camera pans across",
                   "drifts through frame with the camera"],
    "approach": ["grows larger as it comes closer",
                 "pushes toward the camera, closer every second",
                 "closes the distance fast"],
    "recede": ["shrinks away into the distance",
               "pulls back and leaves space behind",
               "falls away behind the action"],
    "rise": ["rises higher through the frame",
             "climbs upward, gaining height",
             "lifts into the sky above"],
    "fall": ["drops downward through the frame",
             "falls faster toward the ground",
             "plunges down without slowing"],
    "lateral": ["crosses the frame from side to side",
                "moves across the scene, unstoppable",
                "travels through the frame in motion"],
    "action": ["moves suddenly, changing the moment",
               "moves fast, everything changing at once",
               "bursts into action across the frame"],
}
# Label-implied action, used only when motion agrees (checked by
# verify_clause_temporal) -- richer than generic motion phrases.
LABEL_ACTION_VARIANTS = {
    "glowing circular device": ["pulses with growing light",
        "brightens as energy builds inside it",
        "spins light outward across the frame"],
    "rain": ["hammers down through the dark",
        "streaks past in sheets of water",
        "drives harder against everything below"],
    "falling through sky": ["falls through the open sky",
        "drops faster toward the ground below",
        "plummets through clouds and open air"],
    "flying through sky": ["flies through the open sky",
        "soars across the clouds overhead",
        "cuts through the air at speed"],
    "face close-up": ["changes as the moment lands",
        "tightens with a decision forming",
        "shifts from fear toward resolve"],
    "red-haired man": ["faces what is coming head-on",
        "locks onto the threat ahead",
        "holds his ground as danger closes in"],
    "old woman": ["waits, and her waiting means something",
        "watches him arrive without flinching",
        "holds the answer he came for"],
    "crowd watching": ["watches, unable to look away",
        "stares upward as one",
        "holds its breath together"],
    "holding glowing object": ["glows brighter in careful hands",
        "lights the fingers gripping it",
        "pulses between careful hands"],
    "city rooftops": ["spread below as the camera moves",
        "slide past beneath the action",
        "stretch toward the horizon"],
    "storm clouds": ["churn darker overhead",
        "gather and swallow the light",
        "roll in over the scene"],
    "empty scenery": ["waits, silent and bare",
        "stretches on without a soul",
        "holds its breath in stillness"],
    "night sky": ["darkens over the scene",
        "fills with stars overhead",
        "swallows the last light"],
    "two people together": ["face each other in the frame",
        "share the moment side by side",
        "stand together against what comes"],
    "large machine": ["looms larger over the scene",
        "dominates everything around it",
        "towers as the action moves beneath it"],
    "bridge at sunset": ["glows in the fading light",
        "stretches toward the setting sun",
        "carries the crossing into evening"],
    "open landscape": ["opens wider ahead",
        "rolls toward the distant horizon",
        "widens around the journey"],
    "lightning": ["tears across the stormy sky",
        "splits the darkness open",
        "flashes and vanishes overhead"],
}
LABEL_ACTION = {
    "falling through sky": "falls through the open sky",
    "flying through sky": "flies through the open sky",
    "person walking alone": "walks on alone, step after step",
    "airplane": "cuts across the sky overhead",
    "rain": "hammers down through the dark",
    "lightning": "tears across the stormy sky",
    "sword fight": "clashes at full speed, blades meeting",
    "ocean": "rolls in, wave after wave",
    "fire": "tears through everything nearby",
    "holding glowing object": "glows brighter in careful hands",
    "glowing circular device": "pulses with growing light",
    "crowd watching": "watches, unable to look away",
    "face close-up": "changes as the moment lands",
    "red-haired man": "faces what is coming head-on",
    "old woman": "waits, and her waiting means something",
    "woman with staff": "holds her ground, staff ready",
    "dragon": "spreads its wings over the scene",
}


def temporal_clause(event: Dict[str, Any], motion: Dict[str, Any],
                    identity: str = "The hero", variant: int = 0,
                    prev_event: Optional[Dict[str, Any]] = None,
                    vision_change: str = "") -> str:
    """Clause describing the dominant ACTION across the slice.

    Subject from verified label, verb from measured motion (or
    label action when motion does not contradict it). A state-
    change opener is added only when the previous shot's setting
    or subject genuinely differs.
    """
    labels = event.get("clip_labels", [])
    label = labels[0] if labels else ""
    subject = LABEL_SUBJECT.get(label, "")
    if not subject:
        subject = identity
    elif identity and identity.lower() not in ("the hero", "hero"):
        subject = subject.replace("The red-haired hero", identity) \
                         .replace("The hero", identity) \
                         .replace("red-haired hero", identity)
    cls = motion.get("class", "static")
    if motion.get("mover") == "ambiguous":
        # Cannot tell camera from subject: say only what is safe.
        clause = f"{subject} is caught in the movement."
        return _finish_clause(clause, event, prev_event, variant,
                              cls="action", subject=subject)
    scenery = label in ("desert", "forest", "city rooftops",
                        "open landscape", "snow mountains", "cave",
                        "village", "night sky", "storm clouds",
                        "empty scenery", "bridge at sunset",
                        "ocean")
    if scenery and cls in ("rise", "fall", "lateral", "approach",
                           "recede", "camera_pan", "action"):
        cam = {
            "rise": "The camera rises over",
            "fall": "The camera drops toward",
            "lateral": "The camera sweeps across",
            "approach": "The camera pushes into",
            "recede": "The camera pulls back from",
            "camera_pan": "The camera pans across",
            "action": "The camera moves through",
        }[cls]
        noun = subject[4:] if subject.startswith("The ") else subject
        clause = f"{cam} the {noun[0].lower() + noun[1:]}."
        return _finish_clause(clause, event, prev_event, variant,
                              subject=subject)
    if label == "face close-up" and cls in ("lateral", "camera_pan"):
        clause = f"{subject} turns as the camera moves."
        return _finish_clause(clause, event, prev_event, variant,
                              subject=subject)
    phrase = ""
    # Label action only when measured motion is compatible with
    # it; a falling shot must say "falls" even if the label is a
    # static noun ("red-haired man").
    label_motion_ok = {
        "falling through sky": ("fall", "action"),
        "flying through sky": ("rise", "lateral", "action"),
        "person walking alone": ("lateral", "action", "camera_pan"),
        "airplane": ("lateral", "rise", "action", "camera_pan"),
        "sword fight": ("action",),
        "face close-up": ("action", "approach", "camera_pan"),
        "red-haired man": ("static", "camera_pan"),
        "old woman": ("static", "camera_pan"),
        "crowd watching": ("static", "camera_pan", "action"),
        "woman with staff": ("static", "camera_pan", "action"),
        "dragon": ("action", "approach", "rise"),
    }
    allowed = label_motion_ok.get(label)
    if cls == "action" and label in (
            "red-haired man", "old woman", "face close-up",
            "crowd watching", "woman with staff",
            "two people together"):
        allowed = ("action",)
    if label in LABEL_ACTION_VARIANTS and \
            (allowed is None or cls in allowed):
        options = LABEL_ACTION_VARIANTS[label]
        phrase = options[variant % len(options)]
    elif label in LABEL_ACTION and (allowed is None or cls in allowed):
        phrase = LABEL_ACTION[label]
    if not phrase:
        options = MOTION_PHRASE.get(cls, MOTION_PHRASE["action"])
        phrase = options[variant % len(options)]
    clause = f"{subject} {phrase}."
    return _finish_clause(clause, event, prev_event, variant,
                          cls=cls, subject=subject)


def _finish_clause(clause, event, prev_event, variant, cls="action",
                   subject="The hero"):
    labels = event.get("clip_labels", [])
    # Short shot = short clause: TTS duration must fit the shot
    # at >=0.85x or refit slow-motions the action (v10 beat 5:
    # 8 words over a 2.1s shot rendered at 0.62x).
    span = float(event.get("end", 0)) - float(event.get("start", 0))
    if 0 < span < 2.4 and len(clause.split()) > 6:
        short_phrase = {
            "fall": "falls fast", "rise": "rises higher",
            "lateral": "crosses the frame", "action": "moves fast",
            "approach": "comes closer", "recede": "pulls away",
            "camera_pan": "slides past", "static": "holds still",
        }.get(cls, "moves")
        clause = f"{subject} {short_phrase}."
    # Story change: only with evidence the scene actually changed.
    if prev_event is not None:
        prev_labels = set(prev_event.get("clip_labels", []))
        changed = bool(labels) and labels[0] not in prev_labels
        same_subject = bool(set(labels) & prev_labels)
        if changed and not same_subject and variant % 2 == 0:
            clause = "Then the scene shifts. " + clause
        elif same_subject and cls in ("fall", "rise", "lateral",
                                      "action"):
            clause = "Still in motion, " + \
                (clause[:1].lower() + clause[1:]
                 if not clause.split()[0][:1].isupper()
                 or clause.startswith("The ")
                 else clause)
    return re.sub(r"\s+", " ", clause).strip()


def chain_temporal_clauses(events: Sequence[Dict[str, Any]],
                           motions: Sequence[Dict[str, Any]],
                           identity: str = "The hero",
                           question: str = "",
                           ) -> List[str]:
    """Per-shot temporal clauses, anti-repeat variant rotation."""
    clauses: List[str] = []
    for i, (event, motion) in enumerate(zip(events, motions)):
        best, best_cost = None, 10 ** 9
        for variant in range(6):
            cand = temporal_clause(
                event, motion, identity, variant=variant,
                prev_event=events[i - 1] if i else None)
            def _core(text):
                text = re.sub(r"^(then the scene shifts\.|still in "
                              r"motion,)\s*", "", text.lower())
                return text[:40]
            cost = 100 if _core(cand) in [_core(c) for c in clauses] else 0
            cost += sum(1 for c in clauses
                        if _core(c)[:24] == _core(cand)[:24])
            if cost < best_cost:
                best, best_cost = cand, cost
            if best_cost == 0:
                break
        clause = best or temporal_clause(event, motion, identity)
        if i in (0, len(events) - 1):
            # Question/cliffhanger adds ~1.5s TTS; a long base
            # clause over a short shot forces slow-motion.
            clause = re.sub(r"^Then the scene shifts\. ", "", clause)
            words = clause.rstrip(".").split()
            if len(words) > 7:
                words = words[:7]
                while words and words[-1].lower() in (
                        "as", "it", "from", "to", "the", "a", "in",
                        "on", "with", "and", "toward"):
                    words.pop()
                clause = " ".join(words).rstrip(",") + "."
        if i == 0 and question:
            clause = clause + " " + question
        if i == len(events) - 1 and len(events) > 1:
            clause = clause + " What happens next?"
        clauses.append(clause)
    return clauses


def describe_temporal_vision(provider, source: str,
                             events: Sequence[Dict[str, Any]],
                             work_dir, chunk: int = 6,
                             frames_per_shot: int = 5,
                             ) -> List[Dict[str, str]]:
    """Ordered-frames vision: START -> CHANGE -> END per shot.

    One contact sheet per chunk, each row = one shot's frames in
    time order. This is the first vision pass that can see action
    at all; earlier passes answered a still-image checklist.
    Results cached by slice in work_dir. Failures return empty
    dicts (deterministic motion evidence still applies).
    """
    import hashlib
    import json
    from pathlib import Path
    empty = {"start": "", "change": "", "end": "", "moves": ""}
    if provider is None or not hasattr(provider,
                                       "generate_with_images"):
        return [dict(empty) for _ in events]
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    cache_path = work / "temporal_vision_cache.json"
    cache = {}
    if cache_path.is_file():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            cache = {}
    model = getattr(provider, "model", "primary")
    keys = [hashlib.sha1(
        f"{source}|{e['start']:.2f}|{e['end']:.2f}|{model}"
        .encode()).hexdigest()[:16] for e in events]
    results: List[Optional[Dict[str, str]]] = [
        cache.get(k) for k in keys]
    pending = [i for i, r in enumerate(results) if r is None]
    if pending:
        try:
            import cv2
            import numpy as np
        except Exception:
            return [r or dict(empty) for r in results]
        cell_w, cell_h, label_h = 256, 144, 22
        for offset in range(0, len(pending), chunk):
            batch = pending[offset:offset + chunk]
            sheet = np.full(
                (len(batch) * (cell_h + label_h),
                 frames_per_shot * cell_w, 3), 255, dtype=np.uint8)
            cap = cv2.VideoCapture(source)
            fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
            for row, idx in enumerate(batch):
                event = events[idx]
                y = row * (cell_h + label_h)
                cv2.putText(sheet, f"ROW {row + 1}", (8, y + 16),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                            (0, 0, 0), 2)
                for col in range(frames_per_shot):
                    frac = col / max(1, frames_per_shot - 1)
                    t = event["start"] + (event["end"]
                                          - event["start"]) * frac
                    cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
                    ok, frame = cap.read()
                    if ok and frame is not None:
                        sheet[y + label_h:y + label_h + cell_h,
                              col * cell_w:(col + 1) * cell_w] = \
                            cv2.resize(frame, (cell_w, cell_h))
            cap.release()
            sheet_path = str(work / f"temporal_sheet_{offset}.jpg")
            cv2.imwrite(sheet_path, sheet,
                        [cv2.IMWRITE_JPEG_QUALITY, 82])
            prompt = TEMPORAL_PROMPT.format(n=frames_per_shot)
            prompt += (f" There are {len(batch)} rows, ROW 1 to "
                       f"ROW {len(batch)}.")
            raw = ""
            for max_width in (0, 768, 512):
                path = sheet_path
                if max_width:
                    small = cv2.imread(sheet_path)
                    if small is not None and small.shape[1] > max_width:
                        scale = max_width / small.shape[1]
                        small = cv2.resize(
                            small, (max_width,
                                    int(small.shape[0] * scale)))
                        path = sheet_path.replace(
                            ".jpg", f"_s{max_width}.jpg")
                        cv2.imwrite(path, small,
                                    [cv2.IMWRITE_JPEG_QUALITY, 80])
                try:
                    raw = provider.generate_with_images(
                        prompt, [path])
                except Exception:
                    raw = ""
                if raw and raw.strip():
                    break
            try:
                (work / f"temporal_sheet_{offset}_raw.txt") \
                    .write_text(raw or "", encoding="utf-8")
            except OSError:
                pass
            parsed = parse_temporal(raw or "", len(batch))
            for row, idx in enumerate(batch):
                results[idx] = parsed[row]
                if parsed[row].get("change") or \
                        parsed[row].get("moves"):
                    cache[keys[idx]] = parsed[row]
        try:
            cache_path.write_text(json.dumps(cache, indent=1),
                                  encoding="utf-8")
        except OSError:
            pass
    return [r or dict(empty) for r in results]

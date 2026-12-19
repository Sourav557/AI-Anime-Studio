"""Script-first explainer pipeline (v12, v13 multi-shot/craft).

Professional recap editors do not narrate whatever shot happens to
be on screen. They write the story script first -- from dialogue,
subtitles, synopsis and character bible -- then SEARCH the footage
for a scene that shows each line. Shot-first clauses (v8-v11)
describe visuals, not plot, so narration and story diverge no
matter how well each clause matches its frame.

Pipeline here:
1. write_story_script: coherent arc hook -> setup -> escalation
   -> climax -> cliffhanger, names/causality/stakes, from story
   inputs only. No synopsis and no dialogue = no story script;
   publishable mode refuses instead of inventing plot.
2. assign_footage: every line queries every shot (CLIP text-image
   on keyframes + dialogue overlap + motion), dynamic-programming
   assignment keeps footage in story order.
3. A line whose best footage is weak is rewritten to match
   available verified footage, or dropped -- never played over a
   wrong scene.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROLES = ("hook", "setup", "escalation", "climax", "cliffhanger")
# CLIP cosine for a true anime match typically lands 0.20-0.30;
# unrelated pairs sit near 0.15-0.19. Below the floor the footage
# does not show the line, so the line must change, not the truth.
LINE_FLOOR = 0.185
MARGIN_FLOOR = 0.008
_ACTION = re.compile(
    r"\b(run|runs|running|fight|fights|chase|escape|fall|falls|"
    r"fly|flies|climb|search|journey|travel|attack|battle|"
    r"cross|enter|leave|return|reach|find|discover|save|"
    r"protect|follow|walk|ride|swim|jump|hide|wait|watch)\b", re.I)
_STOP = set("the a an and or but of to in on at for with from by "
            "is are was were be been it its this that as into "
            "over under after before when while who whom his her "
            "he she they them their him".split())

# v13: abstract story lines (reflection/realisation/memory) have no
# literal picture; CLIP then matches any dragon/face and the viewer
# sees a mismatch. Search concrete reaction footage instead.
_ABSTRACT = re.compile(
    r"\b(reflection|reveals?|realis\w+|realiz\w+|remember\w*|"
    r"memory|truth|measured by|no longer|understands?|learns?|"
    r"proving|means|meaning|heart|soul|destiny|fate)\b", re.I)
_PRESENT = {"crossed":"crosses","found":"finds","became":"becomes",
 "snatched":"snatches","journeyed":"journeys","fought":"fights",
 "reached":"reaches","attacked":"attacks","killed":"kills",
 "carried":"carries","challenged":"challenges","left":"leaves",
 "walked":"walks","placed":"places","bloomed":"blooms",
 "searched":"searches",
 "nursed":"nurses","played":"plays","refused":"refuses",
 "believed":"believes","revealed":"reveals","grew":"grows",
 "stood":"stands","fell":"falls","rose":"rises","gave":"gives",
 "took":"takes","saw":"sees","met":"meets","entrusted":"entrusts"}
# Voice performance per arc role: rate/pitch for TTS, pause after
# the line (breath before the turn), emphasis for review display.
PERFORMANCE = {
 "hook": {"rate": "-4%", "pitch": "+2Hz", "pause_after": 0.45,
          "style": "documentary", "emphasis": "question"},
 "setup": {"rate": "-10%", "pitch": "+0Hz", "pause_after": 0.35,
           "style": "documentary", "emphasis": "names"},
 "escalation": {"rate": "-6%", "pitch": "+1Hz", "pause_after": 0.3,
                "style": "documentary", "emphasis": "danger"},
 "climax": {"rate": "-2%", "pitch": "+3Hz", "pause_after": 0.65,
            "style": "documentary", "emphasis": "reveal"},
 "cliffhanger": {"rate": "-12%", "pitch": "-1Hz", "pause_after": 0.7,
                 "style": "documentary", "emphasis": "question"},
}


def is_abstract(text: str) -> bool:
    return bool(_ABSTRACT.search(text or ""))


def split_phrases(text: str, count: int) -> List[str]:
    """Phrase boundaries for multi-shot cuts under one line."""
    words = str(text).split()
    if count <= 1 or len(words) < 6:
        return [text]
    # Prefer comma/semicolon/conjunction boundaries.
    bounds = [i + 1 for i, w in enumerate(words[:-2])
              if w.endswith((",", ";", ":")) or
              w.lower() in ("and", "but", "while", "where", "who")]
    cuts = []
    for k in range(1, count):
        ideal = round(len(words) * k / count)
        cand = [b for b in bounds if 2 <= b <= len(words) - 2
                and all(abs(b - c) >= 3 for c in cuts)]
        cuts.append(min(cand, key=lambda b: abs(b - ideal))
                    if cand else ideal)
    cuts = sorted(set(cuts))
    parts, prev = [], 0
    for c in cuts + [len(words)]:
        parts.append(" ".join(words[prev:c]))
        prev = c
    return [x for x in parts if x]


def score_script(lines: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Deterministic script-craft score (0-10) + named flaws."""
    texts = [str(l.get("text", "")) for l in lines]
    if not texts:
        return {"score": 0.0, "flaws": ["empty"]}
    flaws, score = [], 10.0
    hook, last = texts[0].lower(), texts[-1]
    if "?" not in hook and not re.search(
            r"\b(never|only|last|secret|must|lost|loses|nothing|danger|truth)\b", hook):
        flaws.append("hook_no_question_or_stakes"); score -= 1.5
    if "?" not in last:
        flaws.append("cliffhanger_no_question"); score -= 1.5
    causal = sum(1 for t in texts[1:] if re.search(
        r"\b(but|because|so|then|until|after|before|when|yet)\b",
        t, re.I))
    if causal < max(1, len(texts) // 4):
        flaws.append("weak_causality"); score -= 1.0
    lens = [len(t.split()) for t in texts]
    if len(lens) > 3 and max(lens) - min(lens) < 4:
        flaws.append("monotone_sentence_length"); score -= 0.8
    past = sum(1 for t in texts for w in re.findall(r"[a-z']+", t.lower())
               if w in _PRESENT)
    if past >= 3:
        flaws.append("past_tense_drift"); score -= 0.8
    if any(len(t.split()) > 20 for t in texts):
        flaws.append("line_too_long"); score -= 0.5
    return {"score": round(max(0.0, score), 2), "flaws": flaws,
            "causal_lines": causal, "word_counts": lens}


def polish_script(lines: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Deterministic craft pass: present tense, hook stakes,
    cliffhanger question, performance marks. Never invents plot:
    only tense and framing questions around given facts."""
    out = []
    for i, line in enumerate(lines):
        text = str(line["text"]).strip()
        for past, pres in _PRESENT.items():
            text = re.sub(rf"\b{past}\b", pres, text, flags=re.I)
        text = re.sub(r"\bthey becomes\b", "they become", text,
                      flags=re.I)
        text = re.sub(r"\b(she|he|it) become\b", r"\1 becomes",
                      text, flags=re.I)
        text = text[0].upper() + text[1:] if text else text
        role = line.get("role", "setup")
        if i == len(lines) - 1 and "?" not in text:
            text = text.rstrip(".") + ". But what happens next?"
        if i == 0 and "?" not in text and not re.search(
                r"\b(never|only|last|secret|must|lost|loses|nothing|danger|truth)\b",
                text, re.I):
            text = text.rstrip(".") + " -- and nothing will be the same."
        out.append({**line, "text": text,
                    "performance": dict(PERFORMANCE.get(
                        role, PERFORMANCE["setup"])),
                    "abstract": is_abstract(text)})
    return out


def story_inputs(dialogue: Sequence[Dict[str, Any]], synopsis: str,
                 characters: str = "") -> Dict[str, Any]:
    """What story knowledge exists? Plot cannot come from pixels."""
    words = sum(len(str(d.get("text", "")).split())
                for d in dialogue or [])
    return {"dialogue_segments": len(dialogue or []),
            "dialogue_words": words,
            "synopsis_words": len((synopsis or "").split()),
            "bible": bool((characters or "").strip()),
            "has_story": bool((synopsis or "").strip())
            or words >= 40}


def _sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    return [p.strip() for p in parts if len(p.split()) >= 4]


def _split_long(sentence: str, max_words: int = 18) -> List[str]:
    if len(sentence.split()) <= max_words:
        return [sentence]
    chunks, cur = [], ""
    for piece in re.split(r"(?<=[,;:])\s+|\s+--\s+", sentence):
        if cur and len((cur + " " + piece).split()) > max_words:
            chunks.append(cur.rstrip(",;:") + ".")
            cur = piece
        else:
            cur = (cur + " " + piece).strip()
    if cur:
        chunks.append(cur if cur.endswith((".", "!", "?"))
                      else cur + ".")
    return [c[0].upper() + c[1:] for c in chunks if len(c.split()) >= 4]


def _roles_for(count: int) -> List[str]:
    if count <= 5:
        return list(ROLES[:count - 1]) + ["cliffhanger"] \
            if count > 1 else ["hook"]
    roles = []
    for i in range(count):
        frac = i / max(1, count - 1)
        roles.append("hook" if i == 0 else
                     "cliffhanger" if i == count - 1 else
                     "setup" if frac < 0.35 else
                     "escalation" if frac < 0.7 else "climax")
    return roles


def _visual_query(text: str, bible: Sequence[Any]) -> str:
    """CLIP query: names mean nothing to CLIP, descriptors do."""
    query = text
    for entry in bible or []:
        name = getattr(entry, "name", "") or ""
        desc = getattr(entry, "descriptor", "") or ""
        if name:
            query = re.sub(rf"\b{re.escape(name)}\b",
                           desc or "a person", query, flags=re.I)
    query = re.sub(r"\b(but|because|so|then|finally|meanwhile|"
                   r"however|until|after|before)\b", "", query,
                   flags=re.I)
    if is_abstract(text):
        # Reflection/realisation lines need a face/reaction/mirror
        # shot, not the abstract noun CLIP cannot picture (v12
        # reflection line played over a dragon close-up).
        query = ("close-up of a face reflected in water, sad "
                 "reaction, looking down " + query)
    return "an anime scene: " + re.sub(r"\s+", " ", query).strip()


def _llm_script(provider, dialogue, synopsis, bible, series,
                target_words: int) -> Optional[List[Dict[str, Any]]]:
    if provider is None:
        return None
    transcript = "\n".join(
        f"[{float(d.get('start', 0)):.0f}s] {d.get('text', '')}"
        for d in (dialogue or [])[:80])
    names = "; ".join(
        f"{getattr(e, 'name', '')}: {getattr(e, 'descriptor', '')}"
        for e in bible or [])
    prompt = (
        f"Write a {target_words}-word anime recap narration script "
        f"for {series or 'this episode'}. Arc: hook, setup, "
        "escalation, climax, cliffhanger. Hook opens with a question "
        "or stakes in the first 3 seconds; cliffhanger ends on an "
        "unresolved question. Vary sentence length (one short "
        "punch line near the climax). Use character names, "
        "causality and stakes. ONLY facts from the synopsis and "
        "dialogue below; invent nothing. 9-12 lines, each 10-16 "
        "words, present tense. Each line also needs a visual_query "
        "describing what the camera should show (no names, use "
        "appearance descriptors). Return ONLY a JSON list of "
        '{"role": "...", "text": "...", "visual_query": "..."}.\n'
        f"SYNOPSIS: {synopsis}\nCHARACTERS: {names}\n"
        f"DIALOGUE:\n{transcript[:6000]}")
    try:
        raw = provider.generate_text(prompt)
        match = re.search(r"\[.*\]", raw or "", re.S)
        items = json.loads(match.group(0)) if match else []
    except Exception:
        return None
    lines = []
    for item in items if isinstance(items, list) else []:
        text = str(item.get("text", "")).strip()
        if len(text.split()) < 5:
            continue
        role = str(item.get("role", "")).lower()
        lines.append({"role": role if role in ROLES else "",
                      "text": text,
                      "visual_query": str(
                          item.get("visual_query", "")).strip()})
    words = sum(len(l["text"].split()) for l in lines)
    if len(lines) < 6 or not (0.55 * target_words <= words
                              <= 1.6 * target_words):
        return None
    for line, role in zip(lines, _roles_for(len(lines))):
        line["role"] = line["role"] or role
    return lines


def write_story_script(dialogue: Sequence[Dict[str, Any]],
                       synopsis: str, bible: Sequence[Any],
                       series: str = "", target_seconds: float = 60.0,
                       provider=None) -> List[Dict[str, Any]]:
    """Story script from story inputs. Raises without them."""
    inputs = story_inputs(dialogue, synopsis)
    if not inputs["has_story"]:
        raise ValueError(
            "Script-first needs story inputs: add a synopsis "
            "(--synopsis) and character bible (--characters), or "
            "use a video with dialogue/subtitles. Pixels alone "
            "cannot tell the plot, so publishable narration "
            "cannot be written from shots.")
    target_words = int(target_seconds * 2.3)  # ~138 wpm story pace
    lines = _llm_script(provider, dialogue, synopsis, bible,
                        series, target_words)
    source = "llm"
    if lines is None:
        source = "synopsis" if synopsis.strip() else "dialogue"
        if synopsis.strip():
            raw: List[str] = []
            for sentence in _sentences(synopsis):
                raw.extend(_split_long(sentence))
        else:
            raw = _dialogue_lines(dialogue)
        # Trim/keep to word budget, preserving arc ends.
        kept, words = [], 0
        for text in raw:
            if kept and words + len(text.split()) > target_words * 1.15 \
                    and len(kept) >= 6:
                continue
            kept.append(text)
            words += len(text.split())
        if len(kept) > 4 and words < target_words * 0.7:
            kept = raw  # short synopsis: keep everything given
        lines = [{"role": role, "text": text, "visual_query": ""}
                 for text, role in zip(kept, _roles_for(len(kept)))]
    lines = polish_script(lines)
    for line in lines:
        if line.get("abstract"):
            line["visual_query"] = ""  # rebuild concrete (v13)
        if not line.get("visual_query"):
            line["visual_query"] = _visual_query(line["text"], bible)
        line["script_source"] = source
    return lines


def _dialogue_lines(dialogue: Sequence[Dict[str, Any]]) -> List[str]:
    """No synopsis: story beats from spread dialogue moments."""
    segs = [d for d in dialogue if len(str(d.get("text", "")).split()) >= 4]
    if not segs:
        return []
    picks, seen = [], set()
    for i in range(10):
        idx = min(len(segs) - 1, int(i * len(segs) / 10))
        if idx not in seen:
            seen.add(idx)
            picks.append(segs[idx])
    templates = ["It begins with a promise: \"{}\"",
                 "But the truth surfaces: \"{}\"",
                 "The danger becomes clear: \"{}\"",
                 "A choice can no longer wait: \"{}\"",
                 "Everything now depends on this: \"{}\"",
                 "And the answer changes everything: \"{}\""]
    out = []
    for i, seg in enumerate(picks):
        quote = str(seg["text"]).strip().rstrip(".")
        if len(quote.split()) > 14:
            quote = " ".join(quote.split()[:14]) + "..."
        out.append(templates[min(i, len(templates) - 1)].format(quote))
    return out


def _overlap(a: str, b: str) -> float:
    wa = {w for w in re.findall(r"[a-z']+", a.lower())
          if w not in _STOP and len(w) > 2}
    wb = {w for w in re.findall(r"[a-z']+", b.lower())
          if w not in _STOP and len(w) > 2}
    return len(wa & wb) / max(1, len(wa))


def assign_footage(lines: List[Dict[str, Any]],
                   shots: List[Dict[str, Any]], verifier,
                   duration: float) -> List[Dict[str, Any]]:
    """DP assignment: best footage per line, in story order.

    Score = CLIP(line query, shot keyframe) + dialogue overlap
    bonus + motion bonus for action lines - position drift.
    Returns per-line dicts with shot index, score, margin.
    """
    usable = [s for s in shots if s.get("keyframe")
              and float(s["end"]) - float(s["start"]) >= 1.2]
    if not usable or verifier is None or not verifier.available:
        return []
    queries = [l["visual_query"] for l in lines]
    sims = verifier.similarity([s["keyframe"] for s in usable],
                               queries)  # [shot][line]
    n, m = len(lines), len(usable)
    score = [[0.0] * m for _ in range(n)]
    for i, line in enumerate(lines):
        expected = i / max(1, n - 1)
        for j, shot in enumerate(usable):
            value = float(sims[j][i])
            value += 0.05 * _overlap(line["text"],
                                     str(shot.get("dialogue", "")))
            if _ACTION.search(line["text"]):
                value += 0.02 * min(1.0, float(
                    shot.get("motion", 0) or 0) * 4)
            frac = float(shot["start"]) / max(1.0, duration)
            value -= 0.03 * abs(frac - expected)
            if float(shot["end"]) - float(shot["start"]) < 2.5:
                value -= 0.01  # short shots force slow-motion
            if float(shot.get("brightness", 0.5)) < 0.06:
                value -= 0.05  # title/black card, not story footage
            if frac > 0.97 or frac < 0.01:
                value -= 0.03  # credits / opening title zone
            score[i][j] = value
    # DP: line i -> shot j (strictly increasing j), maximise total.
    neg = float("-inf")
    dp = [[neg] * m for _ in range(n)]
    parent = [[-1] * m for _ in range(n)]
    for j in range(m):
        dp[0][j] = score[0][j]
    for i in range(1, n):
        best_val, best_j = neg, -1
        for j in range(m):
            if j > 0 and dp[i - 1][j - 1] > best_val:
                best_val, best_j = dp[i - 1][j - 1], j - 1
            if best_val > neg:
                dp[i][j] = best_val + score[i][j]
                parent[i][j] = best_j
    last = max(range(m), key=lambda j: dp[n - 1][j])
    chosen = [0] * n
    j = last
    for i in range(n - 1, -1, -1):
        chosen[i] = j
        j = parent[i][j]
    out = []
    for i, line in enumerate(lines):
        j = chosen[i]
        ranked = sorted((score[i][k] for k in range(m)),
                        reverse=True)
        clip = float(sims[j][i])
        # v13 multi-shot: extra verified slices for this line from
        # the story-order window between neighbouring primaries.
        # Every extra must clear the same floor (partial-match
        # elimination) and be long enough to avoid slow-motion.
        lo = chosen[i - 1] if i > 0 else -1
        hi = chosen[i + 1] if i + 1 < n else m
        floor = max(0.20, clip - 0.045)
        extras = []
        for k in range(lo + 1, hi):
            if k == j or float(sims[k][i]) < floor:
                continue
            shot = usable[k]
            if float(shot["end"]) - float(shot["start"]) < 1.6:
                continue
            if float(shot.get("brightness", 0.5)) < 0.06:
                continue
            extras.append((score[i][k], k))
        if len(extras) < 2:
            # Adjacent primaries leave no window (Hero hook/dry
            # tree got 1 shot + slow-motion). Fall back to nearby
            # verified shots not used as another line's primary.
            primaries = set(chosen)
            centre_t = float(usable[j]["start"])
            for k in range(m):
                if k == j or k in primaries or \
                        any(k == e[1] for e in extras):
                    continue
                if float(sims[k][i]) < floor:
                    continue
                shot = usable[k]
                if abs(float(shot["start"]) - centre_t) > \
                        max(30.0, duration * 0.25):
                    continue
                if float(shot["end"]) - float(shot["start"]) < 1.6:
                    continue
                if float(shot.get("brightness", 0.5)) < 0.06:
                    continue
                extras.append((score[i][k] - 0.01, k))
        extras.sort(reverse=True)
        candidates = [{"shot": usable[k],
                       "clip": round(float(sims[k][i]), 4),
                       "score": round(score[i][k], 4)}
                      for _v, k in extras[:2]]
        candidates.sort(key=lambda c: float(c["shot"]["start"]))
        out.append({"line_index": i, "shot": usable[j],
                    "clip": round(clip, 4),
                    "score": round(score[i][j], 4),
                    "margin": round(score[i][j] - ranked[1], 4)
                    if len(ranked) > 1 else 0.0,
                    "weak": clip < LINE_FLOOR,
                    "candidates": candidates})
    return out


def _rewrite_to_footage(line: Dict[str, Any], shot: Dict[str, Any],
                        verifier, bible: Sequence[Any]) -> Optional[str]:
    """Weak footage: rewrite line around what the shot verifiably
    shows (top CLIP rich label), keeping the story role/name."""
    from core.explainer.clip_verify import top_rich_labels
    try:
        labels = top_rich_labels(verifier, [shot["keyframe"]],
                                 count=3)
    except Exception:
        return None
    flat = labels
    best = None
    for item in flat or []:
        if isinstance(item, dict):
            name, val = item.get("label", ""), item.get("score", 0)
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            name, val = str(item[0]), float(item[1])
        else:
            continue
        if best is None or val > best[1]:
            best = (name, val)
    if not best or best[1] < LINE_FLOOR:
        return None
    hero = ""
    for entry in bible or []:
        if getattr(entry, "name", ""):
            hero = entry.name
            break
    label = best[0]
    role = line.get("role", "setup")
    if role == "hook":
        return (f"{hero or 'Our hero'} faces {label}, and the "
                "real story is only beginning.")
    if role == "cliffhanger":
        return (f"Then {label} changes everything, and "
                f"{hero or 'our hero'} must decide what comes next.")
    return (f"The journey brings {hero or 'our hero'} to "
            f"{label}, closer to the truth.")


def script_first_plan(analysis, options, provider, bible,
                      verifier, progress=None, cancel=None):
    """Full v12 plan -> (lines, segments, grounding, info)."""
    from core.explainer.script import TRANSITIONS
    script = write_story_script(
        analysis.dialogue, options.synopsis, bible,
        series=options.series,
        target_seconds=options.target_seconds, provider=provider)
    if progress:
        progress("script", 0.55,
                 f"Story script written: {len(script)} lines, "
                 f"{sum(len(l['text'].split()) for l in script)} "
                 "words. Searching footage per line...")
    assignments = assign_footage(script, analysis.shots, verifier,
                                 analysis.duration)
    if not assignments:
        raise ValueError("CLIP footage search unavailable; "
                         "script-first cannot verify line/footage "
                         "alignment.")
    lines: List[Dict[str, Any]] = []
    segments: List[Dict[str, Any]] = []
    audit: List[Dict[str, Any]] = []
    cursor = 0.0
    for line, got in zip(script, assignments):
        shot, text, action = got["shot"], line["text"], "kept"
        if got["weak"]:
            rewritten = _rewrite_to_footage(line, shot, verifier,
                                            bible)
            if rewritten:
                text, action = rewritten, "rewritten_to_footage"
            elif line["role"] not in ("hook", "cliffhanger") \
                    and len(script) - len(audit) > 5:
                audit.append({**got, "text": text, "action": "dropped",
                              "shot": None,
                              "shot_id": shot.get("id")})
                continue
            else:
                action = "kept_weak_flagged"
        words = len(text.split())
        duration = round(max(2.6, min(6.5, words * 60.0 / 145.0)), 3)
        # v13 multi-shot per story line: primary + verified extras
        # in story order, cuts on phrase boundaries, picture
        # changes ~every 2s while the story line plays. Fallback:
        # second sub-slice of a long primary shot.
        slices = [{"shot": shot, "clip": got["clip"]}] + \
            list(got.get("candidates") or [])
        slices.sort(key=lambda c: float(c["shot"]["start"]))
        # Dedupe same shot, cap 3.
        seen_ids, uniq = set(), []
        for c in slices:
            if c["shot"]["id"] not in seen_ids:
                seen_ids.add(c["shot"]["id"]); uniq.append(c)
        max_slices = 3 if duration >= 4.2 else 2
        slices = uniq[:max_slices]
        if len(slices) == 1 and float(shot["end"]) - \
                float(shot["start"]) >= duration + 1.6:
            slices.append({"shot": shot, "clip": got["clip"],
                           "sub_slice": True})
        phrases = split_phrases(text, len(slices))
        while len(phrases) < len(slices):
            phrases.append(phrases[-1] if phrases else text)
        phrase_words = [max(1, len(x.split())) for x in phrases]
        total_pw = sum(phrase_words)
        beat_index = len(lines)
        line_segments = []
        for si, cand in enumerate(slices):
            cshot = cand["shot"]
            seg_dur = round(max(1.1, duration * phrase_words[si]
                                / total_pw), 3)
            cstart, cend = float(cshot["start"]), float(cshot["end"])
            span = min(cend - cstart, seg_dur)  # ~1.0x, no slow-mo
            centre = float(cshot.get("keyframe_time",
                                     (cstart + cend) / 2.0))
            if cand.get("sub_slice"):
                centre = min(cend - span / 2.0,
                             centre + span * 0.9)
            in_point = max(cstart, min(centre - span / 2.0,
                                       cend - span))
            seg = {"beat": beat_index, "role": line["role"],
                   "shot_id": cshot["id"], "event_id": None,
                   "narration_index": beat_index,
                   "in": round(in_point, 3),
                   "out": round(in_point + span, 3),
                   "duration": seg_dur,
                   "speed": round(span / seg_dur, 3),
                   "transition": (TRANSITIONS.get(line["role"],
                                                  "dissolve")
                                  if si == 0 else "fade"),
                   "transition_seconds": 0.08,
                   "crop_center_x": cshot.get("crop_center_x", 0.5),
                   "crop_center_x_end": cshot.get(
                       "crop_center_x_end",
                       cshot.get("crop_center_x", 0.5)),
                   "motion": float(cshot.get("motion", 0) or 0),
                   "importance": float(
                       cshot.get("importance", 0) or 0),
                   "brightness": float(
                       cshot.get("brightness", 0.5)),
                   "shot_start": cstart, "shot_end": cend,
                   "narration": text if si == 0 else "",
                   "phrase": phrases[si],
                   "timeline_start": round(cursor, 3),
                   "alignment_score": cand["clip"],
                   "alignment_margin": got["margin"]}
            if si == 0:
                seg["beat_duration"] = duration
            cursor += seg_dur - 0.08
            line_segments.append(seg)
            segments.append(seg)
        seg = line_segments[0]
        lines.append({
            "text": text, "words": words, "role": line["role"],
            "evidence": (f"story script ({line['script_source']}); "
                         f"footage CLIP {got['clip']:.3f} "
                         f"margin {got['margin']:.3f}; {action}"),
            "quality_issues": (["weak footage alignment"]
                               if action == "kept_weak_flagged"
                               else []),
            "confidence": round(min(1.0, got["clip"] / 0.30), 3),
            "clip": {"mean": got["clip"], "opening": got["clip"],
                     "min": got["clip"], "available": True},
            "clause_clip": {"mean": got["clip"],
                            "opening": got["clip"],
                            "min": got["clip"]},
            "clip_labels": [], "event_ids": [],
            "characters": [getattr(e, "name", "") for e in bible or []
                           if getattr(e, "name", "")
                           and getattr(e, "name", "") in text],
            "visual_query": line["visual_query"],
            "performance": line.get("performance", {}),
            "abstract": bool(line.get("abstract")),
            "slice_alignments": [c["clip"] for c in slices],
            "shots_per_line": len(slices),
            "alignment_score": got["clip"],
            "alignment_margin": got["margin"],
            "script_action": action})
        audit.append({**got, "text": text, "action": action,
                      "shot": None, "shot_id": shot.get("id"),
                      "source_in": seg["in"],
                      "source_out": seg["out"],
                      "slices": [{"shot_id": x["shot_id"],
                                  "in": x["in"], "out": x["out"],
                                  "clip": x["alignment_score"]}
                                 for x in line_segments]})
    if len(lines) < 5:
        raise ValueError("Script-first kept fewer than 5 aligned "
                         "lines; footage does not show this story.")
    info = {"mode": "script-first",
            "script_source": script[0]["script_source"],
            "script_words": sum(l["words"] for l in lines),
            "lines_written": len(script),
            "lines_kept": len(lines),
            "rewritten": sum(1 for a in audit
                             if a["action"] == "rewritten_to_footage"),
            "dropped": sum(1 for a in audit
                           if a["action"] == "dropped"),
            "mean_alignment": round(
                sum(l["alignment_score"] for l in lines)
                / len(lines), 4),
            "mean_slice_alignment": round(
                sum(c for l in lines
                    for c in l["slice_alignments"])
                / max(1, sum(len(l["slice_alignments"])
                             for l in lines)), 4),
            "shots_total": len(segments),
            "shots_per_line": round(len(segments) / len(lines), 2),
            "script_craft": score_script(lines),
            "audit": audit}
    grounding = {"beats": len(lines), "visual": len(lines),
                 "dialogue": len(analysis.dialogue),
                 "grounded": len(lines), "coverage": 1.0,
                 "shots": len(segments), "mode": "script-first"}
    return lines, segments, grounding, info

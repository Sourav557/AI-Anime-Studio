"""Independent CLIP image-text verification for explainer beats (v6).

v5's consensus asked the same small vision LLM twice; both passes
misread the same slice the same way ("city" over a device close-up)
and agreed on the wrong fact. Agreement between correlated
witnesses is not verification.

v6 adds a genuinely independent witness: CLIP (ViT-B/32, ONNX,
CPU) scores the narration line and every closed-vocabulary fact
against the actual start/mid/end frames of the slice that will
play. Facts CLIP disagrees with are vetoed before narration is
built; beats whose opening frame does not match their line are
retrimmed or discarded in the pool, never narrated around.

The model is an optional dependency: onnxruntime + ~150 MB of
quantized ONNX weights downloaded once into the app data dir
(or $AAS_CLIP_DIR). When unavailable the verifier reports itself
unavailable and publishable mode must not claim verification --
it never silently passes.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

MODEL_REPO = "Xenova/clip-vit-base-patch32"
MODEL_FILES = {
    "vision_model_quantized.onnx": "onnx/vision_model_quantized.onnx",
    "text_model_quantized.onnx": "onnx/text_model_quantized.onnx",
    "vocab.json": "vocab.json",
    "merges.txt": "merges.txt",
}
# Calibrated on Hero v5 beats (audit/v6-calibration.json): generic
# "hero" lines score 0.21-0.24 whether they match or not -- CLIP
# absolute cosine on anime frames is inflated and weak. Concrete
# descriptions discriminate (true description was CLIP's best in
# 5/7 beats, 0.28 for the device close-up vs 0.21 for the wrong
# "city" line). So v6 narration must be concrete, and verification
# is relative: claimed facts must beat alternative labels, and the
# line must beat decoy lines. Absolute floors only catch garbage.
LINE_MATCH_MIN = 0.20
OPENING_MATCH_MIN = 0.19
FACT_VETO_MARGIN = 0.015

# Closed-vocabulary fact -> CLIP probe phrases. Multiple phrasings
# per fact are averaged; anime frames respond better to explicit
# "anime ..." prompts than bare nouns.
FACT_PROBES: Dict[str, Dict[str, List[str]]] = {
    "setting": {
        "city": ["an anime city street with buildings",
                 "a city skyline in an animated film"],
        "indoors": ["an indoor room in an animated film"],
        "landscape": ["an open outdoor landscape with fields and sky",
                      "a wide natural landscape in an animated film"],
        "sky": ["the sky with clouds in an animated film"],
        "night": ["a dark night scene in an animated film"],
        "bridge": ["a bridge over water in an animated film"],
        "rooftop": ["a rooftop overlooking a city"],
        "forest": ["a forest with many trees"],
        "desert": ["a desert with sand dunes"],
    },
    "object": {
        "glowing object": ["a glowing orb of light",
                           "a bright glowing object held in hands"],
        "device": ["a mechanical device close-up",
                   "a machine or gadget in an animated film"],
        "building": ["a tall building"],
        "tree": ["a single large tree"],
        "vehicle": ["a vehicle or aircraft"],
        "weapon": ["a weapon such as a sword"],
        "none": ["no notable object, only scenery"],
    },
    "action": {
        "standing": ["a person standing still"],
        "walking": ["a person walking"],
        "running": ["a person running fast"],
        "flying": ["a person flying through the air",
                   "a character soaring in the sky"],
        "falling": ["a person falling through the air"],
        "sitting": ["a person sitting down"],
        "holding": ["a person holding an object in their hands"],
        "reaching": ["a person reaching out with one arm"],
        "watching": ["a person looking at something"],
        "talking": ["two people talking to each other"],
        "fighting": ["two people fighting"],
        "climbing": ["a person climbing"],
        "pointing": ["a person pointing at the sky"],
        "turning": ["a person turning their head"],
    },
    "subject": {
        "man": ["an anime man", "a male animated character"],
        "woman": ["an anime woman", "a female animated character"],
        "person": ["an anime character", "one animated person"],
        "group": ["a crowd of people", "a group of animated people"],
        "none": ["an empty scene with no people",
                 "scenery with nobody in it"],
    },
}
# Extra decoy labels: if one of these beats the claimed fact by a
# margin, the fact is vetoed even if its absolute score is decent.
DECOY_PROBES = {
    "face close-up": ["a close-up of a person's face",
                      "an anime face filling the frame"],
    "device close-up": ["a close-up of a mechanical device"],
    "title card": ["a black title card with text"],
    "empty landscape": ["an empty landscape with no people"],
    "crowd": ["a crowd of people watching"],
}


def clip_dir() -> Path:
    env = os.environ.get("AAS_CLIP_DIR")
    if env:
        return Path(env)
    try:
        from core.paths import data_dir
        return Path(data_dir()) / "clip-vit-base-patch32"
    except Exception:
        return Path.home() / ".cache" / "aas-clip-vit-base-patch32"


def model_available(directory: Optional[Path] = None) -> bool:
    directory = directory or clip_dir()
    return all((directory / name).is_file() and
               (directory / name).stat().st_size > 1024
               for name in MODEL_FILES)


def download_model(directory: Optional[Path] = None) -> Path:
    """Download quantized CLIP ONNX weights once (~150 MB)."""
    directory = directory or clip_dir()
    directory.mkdir(parents=True, exist_ok=True)
    if model_available(directory):
        return directory
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    import urllib.request
    for local, remote in MODEL_FILES.items():
        target = directory / local
        if target.is_file() and target.stat().st_size > 1024:
            continue
        url = (f"https://huggingface.co/{MODEL_REPO}/resolve/main/"
               f"{remote}")
        tmp = target.with_suffix(target.suffix + ".part")
        urllib.request.urlretrieve(url, tmp)
        tmp.replace(target)
    if not model_available(directory):
        raise RuntimeError(f"CLIP model download incomplete: {directory}")
    return directory


# ------------------------------------------------------------ tokenizer
def _bytes_to_unicode() -> Dict[int, str]:
    bs = (list(range(ord("!"), ord("~") + 1))
          + list(range(ord("¡"), ord("¬") + 1))
          + list(range(ord("®"), ord("ÿ") + 1)))
    cs = bs[:]
    n = 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return dict(zip(bs, [chr(c) for c in cs]))


class _ClipTokenizer:
    """Standard CLIP BPE tokenizer (vocab.json + merges.txt)."""

    def __init__(self, directory: Path):
        self.encoder = json.loads(
            (directory / "vocab.json").read_text(encoding="utf-8"))
        merges = (directory / "merges.txt").read_text(
            encoding="utf-8").splitlines()[1:]
        self.ranks = {tuple(m.split()): i for i, m in
                      enumerate(merges) if m.strip()}
        self.byte_encoder = _bytes_to_unicode()
        self.cache: Dict[str, str] = {}
        self.pat = re.compile(
            r"<\|startoftext\|>|<\|endoftext\|>|'s|'t|'re|'ve|'m|"
            r"'ll|'d|[\w]+|[^\s\w]+", re.UNICODE)

    def _bpe(self, token: str) -> str:
        if token in self.cache:
            return self.cache[token]
        word = list(token[:-1]) + [token[-1] + "</w>"]
        pairs = {(word[i], word[i + 1]) for i in range(len(word) - 1)}
        if not pairs:
            return token + "</w>"
        while True:
            bigram = min(pairs, key=lambda p: self.ranks.get(p, 10 ** 9))
            if bigram not in self.ranks:
                break
            first, second = bigram
            new_word, i = [], 0
            while i < len(word):
                try:
                    j = word.index(first, i)
                except ValueError:
                    new_word.extend(word[i:])
                    break
                new_word.extend(word[i:j])
                i = j
                if word[i] == first and i < len(word) - 1 \
                        and word[i + 1] == second:
                    new_word.append(first + second)
                    i += 2
                else:
                    new_word.append(word[i])
                    i += 1
            word = new_word
            if len(word) == 1:
                break
            pairs = {(word[i], word[i + 1])
                     for i in range(len(word) - 1)}
        out = " ".join(word)
        self.cache[token] = out
        return out

    def encode(self, text: str, context: int = 77) -> List[int]:
        text = re.sub(r"\s+", " ", str(text).lower()).strip()
        ids: List[int] = []
        for token in self.pat.findall(text):
            encoded = "".join(self.byte_encoder[b]
                              for b in token.encode("utf-8"))
            for piece in self._bpe(encoded).split(" "):
                if piece in self.encoder:
                    ids.append(self.encoder[piece])
        sot = self.encoder["<|startoftext|>"]
        eot = self.encoder["<|endoftext|>"]
        ids = [sot] + ids[:context - 2] + [eot]
        return ids + [0] * (context - len(ids))


# ------------------------------------------------------------- verifier
class ClipVerifier:
    """CLIP zero-shot image-text scorer (ONNX, CPU, lazy-loaded)."""

    def __init__(self, directory: Optional[Path] = None,
                 auto_download: bool = True):
        self.directory = directory or clip_dir()
        self.available = False
        self.error = ""
        self._vision = None
        self._text = None
        self._tokenizer = None
        self._text_cache: Dict[str, Any] = {}
        try:
            import onnxruntime  # noqa: F401
        except Exception as exc:  # pragma: no cover - env dependent
            self.error = f"onnxruntime unavailable: {exc}"
            return
        if not model_available(self.directory):
            if not auto_download:
                self.error = (f"CLIP model not downloaded "
                              f"({self.directory})")
                return
            try:
                download_model(self.directory)
            except Exception as exc:
                self.error = f"CLIP model download failed: {exc}"
                return
        self.available = True

    def _sessions(self):
        if self._vision is None:
            import onnxruntime as ort
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = max(
                1, min(4, (os.cpu_count() or 2)))
            self._vision = ort.InferenceSession(
                str(self.directory / "vision_model_quantized.onnx"),
                opts, providers=["CPUExecutionProvider"])
            self._text = ort.InferenceSession(
                str(self.directory / "text_model_quantized.onnx"),
                opts, providers=["CPUExecutionProvider"])
            self._tokenizer = _ClipTokenizer(self.directory)
        return self._vision, self._text

    def encode_images(self, paths: Sequence[str]):
        import numpy as np
        from PIL import Image
        vision, _ = self._sessions()
        mean = np.array([0.48145466, 0.4578275, 0.40821073],
                        dtype=np.float32)
        std = np.array([0.26862954, 0.26130258, 0.27577711],
                       dtype=np.float32)
        batch = []
        for path in paths:
            img = Image.open(path).convert("RGB")
            # CLIP preprocessing: resize shortest side to 224, centre crop.
            w, h = img.size
            scale = 224 / min(w, h)
            img = img.resize((max(224, round(w * scale)),
                              max(224, round(h * scale))))
            w, h = img.size
            left, top = (w - 224) // 2, (h - 224) // 2
            img = img.crop((left, top, left + 224, top + 224))
            arr = np.asarray(img, dtype=np.float32) / 255.0
            arr = (arr - mean) / std
            batch.append(arr.transpose(2, 0, 1))
        embeds = vision.run(None, {"pixel_values":
                                   np.stack(batch)})[0]
        norms = np.linalg.norm(embeds, axis=1, keepdims=True)
        return embeds / np.maximum(norms, 1e-9)

    def encode_texts(self, texts: Sequence[str]):
        import numpy as np
        _, text_session = self._sessions()
        missing = [t for t in texts if t not in self._text_cache]
        if missing:
            ids = np.array([self._tokenizer.encode(t)
                            for t in missing], dtype=np.int64)
            embeds = text_session.run(None, {"input_ids": ids})[0]
            norms = np.linalg.norm(embeds, axis=1, keepdims=True)
            embeds = embeds / np.maximum(norms, 1e-9)
            for text, embed in zip(missing, embeds):
                self._text_cache[text] = embed
        return np.stack([self._text_cache[t] for t in texts])

    def similarity(self, image_paths: Sequence[str],
                   texts: Sequence[str]) -> List[List[float]]:
        """Cosine similarity matrix [image][text]."""
        images = self.encode_images(image_paths)
        text_embeds = self.encode_texts(texts)
        return (images @ text_embeds.T).tolist()

    def label_scores(self, image_paths: Sequence[str],
                     labels: Dict[str, List[str]]
                     ) -> Dict[str, List[float]]:
        """Mean probe score per label, per image."""
        flat: List[str] = []
        owners: List[str] = []
        for label, probes in labels.items():
            for probe in probes:
                flat.append(probe)
                owners.append(label)
        sims = self.similarity(image_paths, flat)
        out: Dict[str, List[float]] = {label: [] for label in labels}
        for row in sims:
            sums: Dict[str, List[float]] = {}
            for owner, score in zip(owners, row):
                sums.setdefault(owner, []).append(score)
            for label in labels:
                values = sums.get(label, [0.0])
                out[label].append(round(sum(values) / len(values), 4))
        return out


def verify_facts(verifier: ClipVerifier, frame_paths: Sequence[str],
                 facts: Dict[str, str]) -> Dict[str, Any]:
    """Veto consensus facts CLIP disagrees with on the real frames.

    For each field, the claimed value must be CLIP's best label for
    that field (within margin) on the mean of start/mid/end frames,
    and must not lose badly to a decoy (face/device close-up...).
    Vetoed facts become "unknown" -- narration then cannot use them.
    """
    if not verifier.available or not frame_paths:
        return {"available": False, "facts": dict(facts),
                "vetoed": [], "scores": {}}
    verified = dict(facts)
    vetoed: List[str] = []
    all_scores: Dict[str, Any] = {}
    decoys = verifier.label_scores(frame_paths, DECOY_PROBES)
    decoy_mean = {k: sum(v) / len(v) for k, v in decoys.items()}
    best_decoy = max(decoy_mean, key=decoy_mean.get)
    for field, probes in FACT_PROBES.items():
        claimed = str(facts.get(field, "unknown"))
        if claimed in ("unknown", "none") or claimed not in probes:
            continue
        scores = verifier.label_scores(frame_paths, probes)
        means = {k: sum(v) / len(v) for k, v in scores.items()}
        all_scores[field] = {k: round(v, 4) for k, v in means.items()}
        best = max(means, key=means.get)
        if means[claimed] < means[best] - FACT_VETO_MARGIN:
            vetoed.append(
                f"{field}:{claimed} vetoed by CLIP "
                f"({means[claimed]:.3f} < {best} {means[best]:.3f})")
            verified[field] = "unknown"
        elif field in ("setting", "subject") and \
                decoy_mean[best_decoy] > means[claimed] + 0.04:
            vetoed.append(
                f"{field}:{claimed} vetoed by CLIP decoy "
                f"{best_decoy} ({decoy_mean[best_decoy]:.3f} > "
                f"{means[claimed]:.3f})")
            verified[field] = "unknown"
    all_scores["decoys"] = {k: round(v, 4)
                            for k, v in decoy_mean.items()}
    return {"available": True, "facts": verified, "vetoed": vetoed,
            "scores": all_scores}


def score_line(verifier: ClipVerifier, frame_paths: Sequence[str],
               line: str) -> Dict[str, Any]:
    """CLIP score of a narration line vs start/mid/end frames.

    Opening frame is scored separately: the first thing the viewer
    sees must already match what the narration is saying.
    """
    if not verifier.available or not frame_paths:
        return {"available": False, "mean": None, "opening": None,
                "min": None, "per_frame": []}
    sims = verifier.similarity(frame_paths, [line])
    per_frame = [round(float(row[0]), 4) for row in sims]
    return {"available": True,
            "mean": round(sum(per_frame) / len(per_frame), 4),
            "opening": per_frame[0],
            "min": min(per_frame),
            "per_frame": per_frame,
            "passes": (sum(per_frame) / len(per_frame)
                       >= LINE_MATCH_MIN
                       and per_frame[0] >= OPENING_MATCH_MIN)}


# Rich concrete labels CLIP can actually discriminate on anime
# frames. Top labels (with margin) become narration detail; this
# is how "a glowing circular device fills the frame" replaces
# "the hero is in the city".
RICH_LABELS: Dict[str, List[str]] = {
    "glowing circular device": ["a close-up of a glowing circular "
                                "mechanical device"],
    "face close-up": ["a close-up of an anime character's face"],
    "red-haired man": ["an anime man with red hair"],
    "old woman": ["an elderly anime woman with white hair"],
    "airplane": ["an airplane flying in the sky"],
    "crowd watching": ["a crowd of people watching"],
    "rain": ["rain falling in a dark scene"],
    "lightning": ["lightning in a stormy sky"],
    "bridge at sunset": ["people on a bridge at sunset"],
    "city rooftops": ["anime city rooftops and buildings"],
    "open landscape": ["a wide open landscape under the sky"],
    "falling through sky": ["a person falling through the sky"],
    "flying through sky": ["a person flying through the sky"],
    "holding glowing object": ["hands holding a glowing object"],
    "large machine": ["a person on a large machine"],
    "empty scenery": ["empty scenery with no people"],
    "night sky": ["a dark night sky with stars"],
    "two people together": ["two anime characters standing together"],
    "person walking alone": ["one person walking alone outdoors"],
    "storm clouds": ["dark storm clouds in the sky"],
    "dragon": ["a dragon with wings"],
    "desert": ["a person in a vast desert"],
    "snow mountains": ["snowy mountains and ice"],
    "cave": ["inside a dark cave"],
    "woman with staff": ["a young woman holding a staff"],
    "sword fight": ["people fighting with swords"],
    "forest": ["a dense forest with tall trees"],
    "ocean": ["the ocean waves and shore"],
    "fire": ["fire and flames burning"],
    "village": ["a small village with houses"],
}


def top_rich_labels(verifier: ClipVerifier,
                    frame_paths: Sequence[str],
                    count: int = 3) -> List[Dict[str, Any]]:
    if not verifier.available or not frame_paths:
        return []
    scores = verifier.label_scores(frame_paths, RICH_LABELS)
    means = sorted(((sum(v) / len(v), k) for k, v in scores.items()),
                   reverse=True)
    return [{"label": label, "score": round(score, 4),
             "margin": round(score - means[1][0], 4)
             if label == means[0][1] and len(means) > 1 else None}
            for score, label in means[:count]]


def extract_frames(source: str, start: float, end: float,
                   out_dir: Path, tag: str,
                   fractions: Sequence[float] = (0.03, 0.5, 0.97)
                   ) -> List[str]:
    """Frames at slice fractions; first is the opening frame."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: List[str] = []
    try:
        import cv2
        cap = cv2.VideoCapture(source)
        fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
        span = max(0.1, end - start)
        for i, frac in enumerate(fractions):
            out = out_dir / f"{tag}_{i}.jpg"
            if not out.is_file():
                cap.set(cv2.CAP_PROP_POS_FRAMES,
                        int((start + span * frac) * fps))
                ok, frame = cap.read()
                if not ok or frame is None:
                    continue
                if frame.shape[1] > 480:
                    h = int(frame.shape[0] * 480 / frame.shape[1])
                    frame = cv2.resize(frame, (480, h))
                cv2.imwrite(str(out), frame,
                            [cv2.IMWRITE_JPEG_QUALITY, 85])
            if out.is_file():
                paths.append(str(out))
        cap.release()
    except Exception:
        return paths
    return paths


def frame_drift(verifier: ClipVerifier,
                frame_paths: Sequence[str]) -> Optional[float]:
    """Min image-image cosine inside a slice; low = internal cut
    or subject change the narration cannot cover."""
    if not verifier.available or len(frame_paths) < 2:
        return None
    embeds = verifier.encode_images(frame_paths)
    sims = embeds @ embeds.T
    return round(float(min(sims[i][i + 1]
                           for i in range(len(frame_paths) - 1))), 4)


def content_free_issues(text: str) -> List[str]:
    """Narration lines that say nothing visible (v5 template filler).

    "Then, the hero is in the city." is true of half the film and
    tells the viewer nothing: a publishable line needs an action
    or a concrete detail, not just existence + setting.
    """
    low = re.sub(r"^(then|but then|meanwhile|after that|and then),?\s+",
                 "", str(text or "").strip().lower())
    issues = []
    if re.match(r"(the \w+|he|she|they) (is|are) (in|on|at|under|"
                r"among|here)\b", low):
        issues.append("content_free:existence_plus_setting")
    if re.match(r"(the \w+|he|she) (is here|stands still)\b", low) \
            and len(low.split()) <= 8:
        issues.append("content_free:static_no_detail")
    return issues


# ------------------------------------------------------- v11 label safety
# v10 label errors: fire -> "holding glowing object", market ->
# "large machine", rooftop run -> "falling through sky". CLIP top-1
# was narrated with no competition check. v11: risky labels need a
# margin over runner-up AND over negative decoys, plus a colour
# prior where one exists; otherwise narration falls back to a
# safer generic subject instead of a wrong concrete noun.
NEGATIVE_LABELS: Dict[str, List[str]] = {
    "market stalls": ["a street market with stalls and crowds"],
    "campfire": ["a campfire with flames outdoors"],
    "interior room": ["an indoor room with furniture"],
    "text credits": ["white text credits on a black background"],
}
RISKY_LABELS = {"large machine", "glowing circular device",
                "holding glowing object", "dragon",
                "falling through sky", "old woman", "sword fight"}
GENERIC_FALLBACK = {
    "large machine": "two people together",
    "glowing circular device": "holding glowing object",
    "holding glowing object": "face close-up",
    "dragon": "open landscape",
    "falling through sky": "flying through sky",
    "old woman": "face close-up",
    "sword fight": "two people together",
}


def color_stats(frame_paths: Sequence[str]) -> Dict[str, float]:
    """Cheap colour priors from the actual frames (BGR via cv2)."""
    stats = {"orange_frac": 0.0, "bright_frac": 0.0,
             "dark_frac": 0.0, "frames": 0}
    try:
        import cv2
        import numpy as np
    except Exception:
        return stats
    oranges, brights, darks = [], [], []
    for path in frame_paths:
        img = cv2.imread(path)
        if img is None:
            continue
        b, g, r = [img[:, :, i].astype(float) for i in range(3)]
        oranges.append(float(((r > 140) & (g > 60) & (g < 190)
                              & (b < 110)).mean()))
        brights.append(float((img.max(axis=2) > 220).mean()))
        darks.append(float((img.mean(axis=2) < 40).mean()))
    if oranges:
        stats = {"orange_frac": round(sum(oranges) / len(oranges), 4),
                 "bright_frac": round(sum(brights) / len(brights), 4),
                 "dark_frac": round(sum(darks) / len(darks), 4),
                 "frames": len(oranges)}
    return stats


def assess_labels(top: Sequence[Dict[str, Any]],
                  negatives: Optional[Dict[str, float]] = None,
                  colors: Optional[Dict[str, float]] = None,
                  consensus_conf: float = 0.0,
                  ) -> Dict[str, Any]:
    """Decide which label may be narrated, or fall back safely.

    top: [{label, score, margin}] from top_rich_labels.
    Returns {safe_label, original_label, margin, reason, clip_only_ok}
    clip_only_ok: strong enough to verify a shot without LLM
    consensus (coverage anchors when consensus chunks fail).
    """
    if not top:
        return {"safe_label": "", "original_label": "",
                "margin": 0.0, "reason": "no_labels",
                "clip_only_ok": False}
    negatives = negatives or {}
    colors = colors or {}
    first = top[0]
    label, score = first["label"], float(first["score"])
    margin = float(first.get("margin") or 0.0)
    reason = "margin_ok"
    safe = label
    # Negative decoy beats the claimed label: it is probably that.
    neg_best = max(negatives, key=negatives.get) if negatives else ""
    if neg_best and negatives[neg_best] > score + 0.005:
        reason = f"negative_{neg_best}_wins"
        safe = {"market stalls": "village",
                "campfire": "fire",
                "interior room": "face close-up",
                "text credits": "empty scenery"}.get(neg_best, label)
    elif label in RISKY_LABELS and margin < 0.008 and consensus_conf < 0.70:
        reason = "risky_label_low_margin"
        safe = GENERIC_FALLBACK.get(label, label)
    # Colour priors: fire/glow claims need visible fire/glow.
    if safe == "fire" and colors.get("orange_frac", 1) < 0.01:
        safe, reason = "storm clouds", "fire_without_orange"
    if safe in ("holding glowing object",
                "glowing circular device") \
            and colors.get("orange_frac", 0) > 0.06 \
            and margin < 0.02 \
            and negatives.get("campfire", 0) > score - 0.03:
        # Orange flicker + weak margin = flames, not a device
        # (Sintel campfire narrated as glowing object).
        safe, reason = "fire", "orange_flicker_is_fire"
    if safe == "large machine" and neg_best == "market stalls" \
            and negatives.get(neg_best, 0) > score - 0.02:
        safe, reason = "village", "machine_vs_market"
    clip_only_ok = bool(score >= 0.25 and margin >= 0.010
                        and reason in ("margin_ok",))
    return {"safe_label": safe, "original_label": label,
            "score": score, "margin": margin, "reason": reason,
            "clip_only_ok": clip_only_ok,
            "negatives": {k: round(v, 4)
                          for k, v in negatives.items()},
            "colors": colors}

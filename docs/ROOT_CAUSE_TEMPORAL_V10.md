# Root cause: why narration never matched the video (v1–v9) and the v10 temporal fix

User report after v9: "slightly improved, still vast improvements
needed, video and narration are still different, it cannot narrate
nicely according to video."

## Deep root cause (verified in code + measured on v9 output)

Every stage described a **static instant**, then played that clause
over seconds of **motion**:

1. **Vision saw stills.** Consensus pass A = one mid frame, pass B =
   start+end stills, answering a still-image checklist. `ACTION`
   was guessed from a frozen pose (`understand.py`
   `_checklist_sheet`, `consensus.py` `CHECKLIST_PROMPT`:
   "Look at this animation frame").
2. **Clauses were static-label templates.** Narration came from
   canned phrases keyed to a CLIP *image* label ("fills the frame",
   "stares ahead", "stands together"). CLIP is an image model: it
   cannot verify verbs, direction, or change, so verification only
   ever checked nouns (`shot_script.py` `LABEL_CLAUSES`).
3. **Slice chosen before the clause existed.** The played slice was
   the centre of the shot; narration started at frame 0 regardless
   of when the named subject actually appears/peaks
   (`engine.py` slice centring).
4. **Speed stretched to fit words.** Slow-motion down to 0.53x
   changed the action the viewer sees vs the action described.
5. **Isolated states, no story change.** Shots narrated as poses,
   never as change from the previous shot.

### Measured evidence (v9 Hero + Sintel, 17 shots each, 6 frames/shot)

| Metric | Hero v9 | Sintel v9 |
|---|---|---|
| Top CLIP label changes inside the played slice | **14/17** | **16/17** |
| Clause CLIP peak after first third (words start before subject peaks) | **12/17** | **12/17** |
| Static clause over high-motion shot | 3/17 | 4/17 |
| Slow/fast-motion beyond ±15% | 8/17 (min 0.53x) | 3/17 (min 0.55x) |
| Mean frame-difference (motion) | 0.075 | 0.099 |

Examples: Hero beat 10 "the camera holds on one face" plays over
`flying → flying → flying → flying → face → face`; beat 15 "the
downpour swallows the scene" over `falling → flying → flying →
flying → old woman → rain`. Sintel hook "Hands hold a glowing
object" over `woman with staff → sword fight ×4 → glowing object`.
The clause was true of *one instant* and false of the clip.

## v10 temporal engine (`core/explainer/temporal.py`)

Unit of narration = **action over time**:

- **Motion analysis** per slice: ordered frames, frame difference,
  global camera shift (phase correlation — copies mandatory, it
  mutates inputs), change-centroid trajectory, change-area trend →
  class: static / camera_pan / approach / recede / rise / fall /
  lateral / action / internal_cut, plus reversal detection.
- **Temporal vision**: contact sheet of 5 ordered frames per shot,
  prompt asks START → CHANGE → END + MOVES subject/camera/both/
  still/cut. First vision pass that can see action. Cached.
- **Temporal clauses**: subject from verified label, **verb from
  measured motion** (label action only when motion is compatible);
  state-change opener only when the scene genuinely changed.
- **Word–visual alignment**: clause CLIP-scored at 8 points across
  the shot; slice in/out re-chosen so the subject peak falls at
  ~35% into the played slice — words and picture arrive together.
- **Verb verification**: static clauses only on static/camera
  shots; fall/rise/lateral verbs need matching direction or a
  stable label trajectory; claimed label must be present in at
  least half the frames. Internal cuts and action reversals are
  dropped, not narrated around.
- **Speed clamp**: never below 0.85x slow-motion to fit narration;
  TTS refit targets ~1.0x and preserves the aligned in-point.

## Remaining ceiling (honest)

Motion analysis knows *that* and *which way* things move, not
*why*. Plot causality still needs dialogue/synopsis/bible + a
vision model bigger than 3B on CPU (7B on GPU or BYOK cloud) and
human beat-sheet approval (built in v9). Draft tier still must not
claim publishable.

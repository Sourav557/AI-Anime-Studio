# V10 output analysis -> V11 fixes

Manual audit (parent): Hero 5 full / 7 partial / 1 mismatch (~6.5-7,
v9 was 7-7.5); Sintel 5 / 6 / 5 (~5.5-6). Rubric: Hero 5.40
(sync/narration/captions 0), Sintel 4.87.

## Flaw taxonomy (from v10 reports, both films)

| Flaw | Hero | Sintel | Root cause |
|---|---|---|---|
| repeated_phrase | 8 | 7 | duplicate reused slices (beats 2/3, 10/11 same shot) + template family |
| caption_too_dense | 7 | 6 | karaoke phrase display capped by narration remainder |
| caption_too_brief | 4 | 4 | same |
| verb_motion_mismatch | 4 | 2 | "still in motion" opener vs stationary check; camera/subject confusion |
| camera-vs-subject verb | partials | partials | whole-frame phase correlation tracks lone subject as "camera" ("slides past" over head-turn, "pulls away" over climbing) |
| label error (wrong noun) | 1 mismatch | 5 mismatch | CLIP top-1 narrated with no margin/negative/colour check: fire->glowing object, market->large machine, rooftop run->falling |
| truncated hook | "grows larger as it." | "crosses the frame from." | 7-word truncation left dangling predicate |
| coverage | climax 65% | last shot 49%, climax 14% | (a) credits tail 144s makes >85% impossible vs full duration; (b) consensus chunks a0/b0/a7/b7 failed (Ollama down), empty result CACHED as confidence 0, poisoning later runs; late windows unverified |
| rubric sync/narration/captions = 0 | yes | yes | evidence-text overlap + uncapped per-event penalties, not temporal binding |
| temporal vision empty | 0 described | 0 described | 3B returns empty on contact sheets; deterministic motion carried it |

## V11 fixes

1. Camera/subject: quadrant-agreement background shift (>=3 of 4
   quadrants agree), global-motion compensation residual, mover
   = camera/subject/both/ambiguous/static. Camera verbs only when
   mover=camera, subject direction verbs only when subject moves
   relative to background, ambiguous -> neutral clause.
2. Label safety: margin over runner-up, negative decoys (market
   stalls, campfire, interior, credits), colour priors (orange
   flicker = fire not glowing object; fire needs orange). Risky
   low-margin label -> safer generic subject, never wrong noun.
3. Coverage: effective story end excludes trailing credits shot;
   consensus chunk failure retried in halves; empty consensus
   never cached; strong-margin CLIP label verifies a shot alone
   (clip_only_ok) so coverage anchors survive model outages.
4. Rubric: sync scores temporal binding (CLIP-bound clause,
   temporal check issues, subject peak timing); repetition and
   caption penalties capped/aggregated.
5. Captions: display >=0.9s and <=17 chars/s, borrowing beat tail.
6. Best-of: v9-style and v10-temporal clause per shot, pick
   higher verified score (CLIP mean/min - verb issues - repeat).
   Temporal style no longer wins by fiat (Hero regressed in v10).
7. Duplicate reused slices only when <12 shots selected.

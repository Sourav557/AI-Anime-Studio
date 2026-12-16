# Pacing and Rhythm

Shot length is the recap's heartbeat. Vary it by beat; never metronome.

## Shot-length bounds

- Every story shot lands between 2.0s and 5.0s. Below 2.0s the viewer
  cannot read a panel; above 5.0s a still panel dies.
- Narration wins over the bound: if the voice line for a shot runs longer,
  the shot holds for the voice (plus ~0.12s tail) instead of cutting speech.
- The cold open is the one exception: ~1.25s teaser, then story pacing.

## Target length by beat (seconds)

| Beat         | Target | Why                                            |
|--------------|--------|------------------------------------------------|
| hook         | 2.2    | momentum; hard max 3.0                         |
| setup        | 3.2    | room to read place, character, stakes          |
| same_scene   | 2.8    | continuity beats move a little faster          |
| escalation   | 2.4    | short bursts raise pulse; cut on action        |
| reveal       | 3.6    | let the twist land; hold the reaction          |
| scene_change | 3.0    | re-orient the viewer, then move                |
| cliffhanger  | 3.4    | final hold before black                        |

- Add a small deterministic variation (+0.0/+0.2/+0.4s cycling by shot
  index) so consecutive shots are never identical lengths.
- Escalation runs compress: three escalation shots in a row should trend
  shorter, then a reveal or emotion beat breathes longer.
- Emotion beats hold: never rush a tear, a promise, or a goodbye below
  the setup target.

## Gaps and joins

- No dead air between story shots: close timeline gaps so picture is
  contiguous; narration bridges joins with J/L cuts (see audio playbook).
- Cut on movement or on a narration stress word, not on a fixed grid.
  Beat-sync major cuts to music only; leave weak beats alone.

## Speed ramps

- Speed changes only compress travel, repeated action, or dead time.
- Bounds: 0.5x to 2.0x. Action emphasis 1.10-1.25x; slow-motion emphasis
  0.5-0.75x on a single impact frame beat, never on dialogue.
- Speech always stays at natural speed (1.0x). If a ramp would change
  narration timing, trim picture instead.

## Anti-patterns

- Uniform 3.0s shots from start to finish.
- Cutting a panel before its narration line finishes.
- Speeding an emotional beat to hit a runtime target.

---
id: TASK-003
status: review
dependencies: []
---

# Pause and resume from the current library tile

## Outcome

Follow up on [TASK-001](TASK-001-library-keyboard-navigation.md). Listeners can
control the current song directly from its library tile and see the result
without looking down at the player.

## Acceptance

- [x] Clicking the playing song's tile pauses it. Clicking again resumes from
  the same point. Enter on the focused tile does the same, including when
  alternating between mouse and keyboard or after pausing in the player.
- [x] Each activation toggles once. Holding Enter does not repeatedly toggle.
  Keyboard focus stays on the tile and the player controls reflect playback.
- [x] Toggling leaves the audio source, queue position, history and upcoming
  order intact, including in shuffle mode. Selecting another playable track
  still starts it. Browsing, queue controls and non-playable tiles keep their
  existing behavior.
- [x] On pause, show only the pause bars centered over the tile. They grow
  slightly and fade away without a play triangle appearing.
- [x] On resume, briefly show the pause bars first, then replace them with
  the play triangle in the same spot. The triangle grows slightly and fades
  away. Both icons appear in sequence from a single click or Enter press.
- [x] Keep the layout steady. Rapid toggles replace the previous cue.
  A failed resume never flashes the play triangle.
- [ ] Review the motion by eye for subtlety and readability on both light and
  dark artwork. Keep the supplied recording, screenshot and extracts out of Git.

## Decisions

Only tile activation shows a cue. Resume holds the bars for 180 ms before
switching to the triangle. The final icon grows by 14% and fades over 520 ms.
Reduced motion preserves the timing and order with static icons. The Enter
hint and README describe both actions.

## Verification

With Vite on port 5173, run `uv run --with playwright python tests/check_library_browser.py`
and `uv run --with playwright python tests/check_music_controls_browser.py`.
Start midway through a shuffled queue,
let the track advance several seconds, click to pause, then press Enter to
resume. Repeat in reverse. Check elapsed time, queue entries, focus and icon
cleanup. For both inputs, verify that pause shows only bars and resume shows
bars followed by the triangle, even after a long pause when the original cue
has disappeared. Try rapid toggles and reduced motion during visual review.

The current tile is identified by the same URL the queue uses. It calls
the player's toggle through `App.tsx` and skips `useMusicQueue.selectTrack`,
which would reset the position. A resume cue requires successful playback.

## Checkpoint

The authoritative record is on `codex/task-003-library-tile-playback`.
Tested local implementation `b52f4731464a33b728989cb2333728c6592d9385`.
Only this review record changed after testing.

- `uv run --locked python scripts/build.py verify` passed the production
  build, 147 pytest tests and frontend lint. npm reported 13 audit findings
  on the existing lockfile. No dependencies changed.
- Edge passed the library, music controls, playback queue and screenshot mode
  checks. The fifth of ten shuffled tracks kept its audio source, bookmark
  and queue order across both input sequences. The checks also covered
  focus, held Enter, reduced motion, interrupted cues and a rejected resume.
- Inspected paused, introductory, play and fading frames in Edge on synthetic
  light and dark artwork. The tile bounds stayed fixed. Frames are in ignored
  `dist/task003-*.png`. No reference media or extracts are tracked.

For hands-on acceptance, click a playing tile, wait for the bars to disappear
and press Enter. Confirm that the bars and triangle are easy to distinguish
at normal speed on both light and dark covers. Repeat with the inputs reversed.

---
id: TASK-003
status: review
dependencies: []
---

# Play, pause and resume from library tiles

## Outcome

Follow up on [TASK-001](TASK-001-library-keyboard-navigation.md). Listeners can
start a song or control the current one from its library tile and see the result
without looking down at the player.

## Acceptance

- [x] Starting the first song or selecting a different playable song by click
  or Enter shows just the play triangle on the selected tile, with no pause bars.
- [x] Clicking the playing song's tile pauses it. Clicking again resumes from
  the same point. Enter on the focused tile does the same, including when
  alternating between mouse and keyboard or after pausing in the player.
- [x] Each click or keypress triggers one action. Holding Enter does not repeatedly toggle.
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

Only tile activation shows a cue. New selections go straight to the triangle.
Resume holds the bars for 180 ms before switching to the triangle. The
final icon grows by 14% and fades over 520 ms.
Reduced motion preserves the timing and order with static icons. The Enter
hint and README describe the controls.

## Verification

With Vite on port 5173, run `uv run --with playwright python tests/check_library_browser.py`
and `uv run --with playwright python tests/check_music_controls_browser.py`.
Click a track and use Enter to start a different one. Each should show only
the triangle. Midway through a shuffled queue, let the track advance several
seconds, click to pause, then press Enter to resume. Repeat in reverse.
Check elapsed time, queue entries, focus and icon cleanup.
For both inputs, verify that pause shows only bars and resume shows
bars followed by the triangle, even after a long pause when the original cue
has disappeared. Try rapid toggles and reduced motion during visual review.

The current tile is identified by the same URL the queue uses. It calls
the player's toggle through `App.tsx` and skips `useMusicQueue.selectTrack`,
which would reset the position. A resume cue requires successful playback.

## Checkpoint

The authoritative copy is on `codex/task-003-library-tile-playback` in
[draft PR #27](https://github.com/TomsBicans/twitch-spy/pull/27). The revision
directly after `19bc265` adds the play-only cue requested during Windows
testing. The PR records the matching Windows build and commit.

- 147 pytest tests, frontend lint and the production build passed.
- Edge library and music controls checks passed. Both click and Enter showed
  exactly one triangle for new selections. Switching tracks mid-animation
  cleared the old icon. The checks also covered focus, held Enter, reduced
  motion, pause and resume in a shuffled queue, and failed playback resumption.
- Inspected all three cues on light and dark sample artwork. Tile bounds
  stayed fixed. No reference media or extracted frames are tracked.

For hands-on acceptance, start a different song with each input and confirm
the triangle appears alone. Pause and resume on the same tile to check that
the existing timing still feels right.

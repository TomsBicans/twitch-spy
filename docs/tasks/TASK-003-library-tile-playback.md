---
id: TASK-003
status: done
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
- [x] Review the motion by eye for subtlety and readability on both light and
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

## Completion

[PR #27](https://github.com/TomsBicans/twitch-spy/pull/27) gives library tiles
distinct cues for play, pause and resume. The user tested and accepted Windows
x64 build `0.1.30.dev3+gdf7eca3fbc84` from implementation
`df7eca3fbc84cfebf54cd907025f84d5ba6ea596`.

- All 147 pytest tests, frontend lint and the production build passed.
  [Linux and Windows CI](https://github.com/TomsBicans/twitch-spy/actions/runs/51206506430)
  passed on the accepted implementation.
- The Windows smoke test passed. Edge verified all three cues in the
  packaged app using ten temporary MP3s.
- Edge library, music controls and playback queue checks passed. Click and
  Enter each showed one triangle for new selections. Switching tracks mid-animation
  cleared the old icon. The checks also covered focus, held Enter, reduced
  motion, pause and resume in a shuffled queue, and failed playback resumption.
- Inspected all three cues on light and dark sample artwork. Tile bounds
  stayed fixed. No reference media or extracted frames are tracked.

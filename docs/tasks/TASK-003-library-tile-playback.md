---
id: TASK-003
status: in-progress
dependencies: []
---

# Pause and resume from the current library tile

## Outcome

Follow up on [TASK-001](TASK-001-library-keyboard-navigation.md). Listeners can
control the current song directly from its library tile and see the result
without looking down at the player.

## Acceptance

- [ ] Clicking the playing song's tile pauses it. Clicking again resumes from
  the same point. Enter on the focused tile does the same, including when
  alternating between mouse and keyboard or after pausing in the player.
- [ ] Each activation toggles once. Holding Enter does not repeatedly toggle.
  Keyboard focus stays on the tile and the player controls reflect playback.
- [ ] Toggling leaves the audio source, queue position, history and upcoming
  order intact, including in shuffle mode. Selecting another playable track
  still starts it. Browsing, queue controls and non-playable tiles keep their
  existing behavior.
- [ ] On pause, show only the pause bars centered over the tile. They grow
  slightly and fade away without a play triangle appearing.
- [ ] On resume, briefly show the pause bars first, then replace them with
  the play triangle in the same spot. The triangle grows slightly and fades
  away. Both icons appear in sequence from a single click or Enter press.
- [ ] Keep the layout steady. Rapid toggles replace the previous cue.
  A failed resume never flashes the play triangle.
- [ ] Review the motion by eye for subtlety and readability on both light and
  dark artwork. Keep the supplied recording, screenshot and extracts out of Git.

## Proposed defaults

For reduced motion, keep the icon order and skip scaling and fading. Update the Enter hint and README
to describe both actions. Limit the animation to tile activation.

## Verification

Extend the browser checks in tests/check_library_browser.py and
tests/check_music_controls_browser.py. Start midway through a shuffled queue,
let the track advance several seconds, click to pause, then press Enter to
resume. Repeat in reverse. Check elapsed time, queue entries, focus and icon
cleanup. For both inputs, verify that pause shows only bars and resume shows
bars followed by the triangle, even after a long pause when the original cue
has disappeared. Try rapid toggles and reduced motion during visual review.

In client/src, components/JobList.tsx routes both inputs through App.tsx to
useMusicQueue.selectTrack, which resets queue position. For the current track,
reuse the playback toggle in components/AudioPlayer.tsx and skip selection.

## Checkpoint

Local changes on `codex/task-003-library-tile-playback` from `04501c9` use the
queue's track URL to route current-tile activation to the player. The production
client builds. Next, run the extended browser checks and review the cues on
light and dark artwork.

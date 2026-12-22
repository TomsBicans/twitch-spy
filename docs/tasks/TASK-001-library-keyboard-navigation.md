---
id: TASK-001
status: done
dependencies: []
---

# Browse and play library and queue tracks by keyboard

## Outcome

Listeners can search, move across the visible layout, play a song with Enter,
and start another search without reaching for the mouse. Browsing leaves the
current song playing. Preserve mouse controls and existing playback rules.

## Keyboard controls

| Key | Action |
| --- | --- |
| / | From a library tile or the unfocused page with the library visible, focus Search tracks and select the query for replacement. |
| Escape | In a nonempty search, clear the query and keep focus there. Consume this press so the queue stays open. Otherwise preserve existing Escape behavior. |
| Down | From search, focus the first result. Stay in search if there are no results. |
| Arrow keys | Move one tile horizontally or one row vertically in the same column. Up from the first row returns to search. Right at the end of a row enters the open queue. Otherwise stay put at missing neighbors. |
| Q | Toggle the queue outside text entry and protected controls. |
| Queue arrows | Up and Down browse earlier, current and upcoming songs. Left returns to the last library tile. Enter plays a past or upcoming song. |
| Enter | Activate the focused tile as a click would. Keep existing Space behavior. |

## Acceptance

- [x] Toggle the queue with Q, cross between the grid and sidebar, restore the last highlight on each side, browse beyond both batch boundaries without changing playback, and play a highlighted entry while keeping keyboard focus.

- [x] A keyboard user can enter and leave the grid with Tab or Shift+Tab without traversing every tile. Retry and error details remain keyboard accessible.
- [x] Focus is clearly distinct from Now Playing and scrolls into view above the player. Moving focus never starts playback. Enter plays a finished audio tile once and respects existing restrictions on other tiles.
- [x] Movement follows the current filtered and sorted layout after resizing or opening the queue. Moving into the next batch reveals more loaded matches beyond the initial 48 without losing focus.
- [x] The search shortcuts above work with the queue open or closed. Clearing behaves like Clear search, preserving sort, status and current playback. A short visible hint near search explains the keys.
- [x] Preserve typing (including literal slashes), text composition, modified shortcuts, sliders, dropdowns, nested controls, dialogs and disabled search in screenshot mode. Only consume keys handled by the active control.

## Verification

With Vite on port 5173, run `uv run --with playwright python tests/check_library_browser.py`
and `uv run --with playwright python tests/check_playback_queue_browser.py`.
Cover empty results, a partial last row, crossing the first batch and changing column count.
Check volume arrows and queue dismissal with their existing browser tests.

For hands-on review, play a song, press Q and browse with Up and Down.
Press Left, move to the library row's right edge and press Right again.
Confirm the queue highlight returns without changing playback. Press Enter
to play that entry, then Q to close the panel.

With the queue open and a library tile focused, press /, type a query, press Down, move
across and down, then press Enter. Press / and Escape to restore the full
filtered list. Confirm the song continues, the queue stays open and the focus
indicator is easy to follow against different artwork.

## Completion

[PR #25](https://github.com/TomsBicans/twitch-spy/pull/25) adds keyboard navigation
across search, the library and the playback queue. The tested implementation was
`aec8440fa9e1c121d97b79642784cbc0177583ad`. Linux and Windows CI passed on
`9ae5177`, which changed only this record after local verification.

- All 144 pytest tests, frontend lint and the production build passed.
- Edge browser checks passed for library, playback queue, music controls,
  volume and screenshot mode. They covered single activation, failed tracks,
  nested controls, layout changes, batch expansion and Escape during composition.
- The queue test verified Q outside search, focus restoration in both directions,
  Tab exit, 41 steps forward and six steps back across batch boundaries, and
  Enter activation in both directions. The cyan outline in `dist/queue-keyboard.png`
  distinguishes keyboard focus from the purple playing track.

The user accepted the feature after about ten minutes of hands-on testing and
reported that the shortcuts felt intuitive and responsive.

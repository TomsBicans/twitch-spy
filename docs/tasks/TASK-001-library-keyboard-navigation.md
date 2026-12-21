---
id: TASK-001
status: in-progress
dependencies: []
---

# Browse and play library tracks by keyboard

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
| Arrow keys | Move one tile horizontally or one row vertically in the same column. Stay put at missing neighbors. Up from the first row returns to search. |
| Enter | Activate the focused tile as a click would. Keep existing Space behavior. |

## Acceptance

- [ ] A keyboard user can enter and leave the grid with Tab or Shift+Tab without traversing every tile. Retry and error details remain keyboard accessible.
- [ ] Focus is clearly distinct from Now Playing and scrolls into view above the player. Moving focus never starts playback. Enter plays a finished audio tile once and respects existing restrictions on other tiles.
- [ ] Movement follows the current filtered and sorted layout after resizing or opening the queue. Moving into the next batch reveals more loaded matches beyond the initial 48 without losing focus.
- [ ] The search shortcuts above work with the queue open or closed. Clearing behaves like Clear search, preserving sort, status and current playback. A short visible hint near search explains the keys.
- [ ] Preserve typing (including literal slashes), text composition, modified shortcuts, sliders, dropdowns, nested controls, dialogs and disabled search in screenshot mode. Only consume keys handled by the active control.

## Verification

Extend `tests/check_library_browser.py` and run `uv run --with playwright python tests/check_library_browser.py`.
Cover empty results, a partial last row, crossing the first batch and changing column count.
Check volume arrows and queue dismissal with their existing browser tests.

For hands-on review, open the queue, press /, type a query, press Down, move
across and down, then press Enter. Press / and Escape to restore the full
filtered list. Confirm the song continues, the queue stays open and the focus
indicator is easy to follow against different artwork.

## Checkpoint

Branch `codex/task-001-library-keyboard-navigation` started from `7930184`
with the approved scope from planning `023962f`. Implemented grid navigation,
search shortcuts, focus styling and browser coverage. Library, queue, volume,
music controls and screenshot checks passed during development. Recheck the
final hint and focus styling before hands-on review.

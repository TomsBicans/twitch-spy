---
id: TASK-004
status: draft
dependencies: []
---

# Control PC playback from a phone via QR pairing

## Outcome

Scan a QR code in a running Twitch Spy player and control that player from an
Android or iPhone browser. Music continues through the PC's current output.
The goal is parity with desktop music controls, including choosing songs and
adjusting Twitch Spy's volume. The phone should work over 5G while the PC
uses home internet, without switching to Wi-Fi or installing a mobile app.

## Open decision - how should the phone reach the PC?

Minimize the number of intermediaries while keeping pairing as simple as
one scan. Prefer a direct connection when possible. The transport, hosting
of the remote page and need for an intermediary are still undecided.

Compare how each option loads the page, pairs the devices and carries
playback commands. Distinguish services needed only during setup from
those that must stay online or relay every command. Test what happens
when a direct connection fails on a mobile network. Decide whether a
relay fallback is worth the privacy, operating cost and maintenance tradeoffs.
Consider an existing Tailscale connection as an optional route, without
assuming every listener has one.

## Proposed first version

- Enable the remote explicitly on the PC. Show a short-lived,
  single-use QR invitation for the desktop tab that requested it. Let the user
  disconnect the phone from the PC. Pair again after the desktop session ends.
- Show the current song, elapsed time, play state and volume. Start with
  play/pause, previous/next, seek, mute and volume. Include the current queue
  so a listener can jump directly to a song.
- Decide whether library search and selection, shuffle, repeat and autoplay
  should ship alongside these controls or follow in a second pass. Whether
  to remember paired devices across sessions is also open.

## Proposed acceptance

- [ ] With the PC on home internet and phone Wi-Fi off, scan once and open
  the remote over mobile data. Verify on iPhone Safari and Android Chrome.
  Pairing during a song leaves its position, volume and queue intact. The phone
  never requests audio. Only the paired desktop tab responds, even with two open.
- [ ] Alternate PC and phone controls. Each action takes effect once. The phone
  reflects the actual desktop result, including automatic track changes and
  shuffle history. Changing volume leaves the system mixer alone.
- [ ] Lock the phone or interrupt mobile data. Music continues. On return,
  show fresh state before accepting commands and never replay stale skips.
  If the PC needs a local Play gesture, explain that on the phone.
- [ ] Reject unpaired commands, expired or reused invitations and revoked
  sessions. Closing the paired player ends control without keeping the app
  alive or switching to another tab. Disabling the remote closes network access.
- [ ] Verify from another device that the remote cannot access audio files,
  downloads, device sync, diagnostics or desktop shutdown, even when paired.

## Implementation and verification notes

The player in `client/src/components/AudioPlayer.tsx` and the queue in
`client/src/useMusicQueue.ts` remain authoritative. Show confirmed playback
state on the phone. Keep the desktop management endpoints private and
limit remote access to pairing and authorized playback features.

Before release, verify authenticated, encrypted communication on real phones.
A QR invitation alone does not encrypt traffic. Check firewall behavior and
give actionable feedback if the PC is unreachable. Cover session isolation,
revocation and shutdown alongside `tests/test_app_desktop.py`. Exercise two
browser contexts alongside `tests/check_playback_queue_browser.py`, then repeat
the pairing, playback and reconnect checks on both phones with a packaged build.

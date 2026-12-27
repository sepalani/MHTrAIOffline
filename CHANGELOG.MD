# Loc Lac Solo changelog

[Setup and use](README.MD) · [Testing and debugging](DEBUG.MD)

## v9 — Combined release

- Added [one build command](README.MD#rebuild) for all three regions,
  including the Dolphin codes, Riivolution patches and SD card ZIP.
  The Gecko codes are unchanged.
- Added a Riivolution test for each disc. All 190 tests passed on
  Python 2.7 and 3.14. See [how the patch works](WRITEUP.MD).

## v9 — RMHJ08 disc 0 revision 0 candidate

- Added a Japanese target with 73 DOL hooks, separate controller and
  board layouts, local phase updates and Japanese text boundary tests.
- Added disc and executable checks, a [mapping record](JP.MD), a GNU
  assembly audit and a disabled INI. US and PAL output is byte-identical
  to the previous releases. RMHE08 remains the default.
- Passed 65 Japanese modeled tests and 61 each for US and PAL.
  [Japanese Dolphin testing](DEBUG.MD#japanese-dolphin-checklist) is pending.

## v9 — RMHP08 disc 0 revision 0 candidate

- Ported the 76 DOL hooks to PAL. Added two branches for the relocated
  command queue and kept the original Village dispatcher and loaders.
- Added separate target profiles, executable checks, a GNU assembly audit
  and a disabled PAL INI. Both original US artifacts remain byte-identical.
- Ran 61 modeled tests for each region. [Dolphin acceptance testing](DEBUG.MD#pal-dolphin-checklist)
  is pending.

## v9 — Compose Message

- Made the shared text filter return no matches when running the offline
  patch. Confirming a draft now skips the missing network word tables
  and leaves the text unchanged, including in single-line fields.
- Kept sending separate from editing. Offline send requests report failure
  so the menu can release its input lock without recording a delivery.
- Added five tests for the filter branch, drafts, repeated edits, invalid
  pointers and both send modes.

## v8 — Player Search

- Changed **By Name**, **By ID** and **Gate Search** to complete locally.
  All three use the game’s empty-results notice and dismissal controls.
- Replaced both modes of the shared list reader with a zero result count.
  The local hunter and posted quest stay in place.

## v7 — City HUD and day/night cycle

- Cleared the soft reset block once after the Tavern finishes loading.
  This lets the game draw its clock, player list and seated action prompts.
  Later saves and area changes still control the flag.
- Derived the day/night phase from the game frame counter. The clock follows
  the hunter through quests and returns without server time.

## v6 — Quest completion and return

- Extended local quest handling to objective confirmation, result selection
  and special failure conditions. This addresses hunts that kept running
  after the final cutscene, including **The Jaggi Menace**.
- Replaced the waits for commands `0D/16` and `0D/19` with the game’s local
  objective and result paths. The game still decides the outcome, starts
  the countdown, calculates rewards and handles the return to town.

## v5 — Supply Box

- Routed item claims and scheduled supply drops through the game’s local
  routines so a pickup can finish without a server reply.
- Preserved pouch limits, the normal input delay and the game’s delivery
  schedule. Gathering, carving and the red delivery box were unchanged.

## v4 — Area travel and Tavern seating

- Made friend and session lookups report no match offline. This avoids
  the missing friend table that caused the Workshop exit crash.
- Added local reservations and releases for the 12 seats in Loc Lac.
  The game still handles movement, meals and payment.

## v3 — City clock initialization

- Initialized the 3,000-second schedule on every City entry and quest
  return. This prevents a zero clock step from freezing the game at
  the model-loading screen.

## v2 — First arrival in the Tavern

- Preserved the game’s quest-return flag on first entry and loaded the
  normal City resources. This addressed the immediate “Returning to
  Tavern…” stall.
- Prepared the local hunter before the loading checks, waited for the
  game’s model readiness check and added loading captions.

## v1 — Initial offline City support

- Added a solo City session through the return-to-town path while keeping
  the Village menu action intact.
- Created a local hunter in slot zero, handled quest posting, cancellation
  and readiness locally, and returned quest synchronization messages to
  that slot.
- Skipped network account writes while leaving hunter and system saves
  enabled.

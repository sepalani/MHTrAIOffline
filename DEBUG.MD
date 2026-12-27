# Testing and debugging Loc Lac Solo v9

[Setup and use](README.MD) · [Changelog](CHANGELOG.MD)

## RMHJ08 disc 0 revision 0

**Statically verified, gameplay unverified. All Japanese gameplay checks
are pending.** Use the [JP build and audit commands](JP.MD#identity-and-reproduction)
and [request traces](JP.MD#request-and-poll-paths). The PAL and US
addresses farther down this page apply only to those discs.

### Japanese Dolphin checklist

Use a separate copy of a Japanese save. Disconnect networking and keep
panic alerts visible. Record Dolphin version, game ID, disc/revision,
language and video mode. Boot cleanly from the title screen with only
[the matching code](README.MD#install-in-dolphin) enabled. Avoid save states.

1. [ ] **Village and City.** Confirm Village control. Stop emulation and
   boot again for City. Confirm the original loader runs and the Tavern
   becomes playable without a connection, login, account, subscription
   or false quest-return wait. Check the startup and send paths below
   for attempted network access.
2. [ ] **Tavern and travel.** After the fade, check the hunter's name,
   clock, list, gestures and HUD. Sit, open the meal menu, purchase a
   meal and stand. Visit Workshop, City Center and Lodge Street and
   return. Check control and HUD after every transition.
3. [ ] **Menus.** Try Name, ID and Gate Search where available. Dismiss
   empty results. Confirm `111` and a Japanese draft such as `ねこ`.
   Test conversion, edit, cancel, retry and repeated confirmation.
   Check that sending reports unavailable and releases input. Search
   again. Repeat with a quest posted and verify the hunter and quest
   remain intact. Record what the native keyboard does on cancellation.
4. [ ] **Board and supplies.** Check eligibility, fee and ID. Post,
   cancel, repost, ready and depart alone. Take the Map and one stack
   once each. Reopen the Supply Box and check remaining quantities,
   input and scheduled deliveries where applicable.
5. [ ] **Completion.** Pick an on-disc Japanese quest with a verified
   primary kill target. Record the title, ID, species and required N.
   At N−1 it should stay open. At N check confirmation, countdown,
   rewards, return to the Tavern and posting again. Use eight Jaggia
   only if the Japanese quest actually has that exact objective.
6. [ ] **Other outcomes and persistence.** Abandon and fail separate
   quests. Fully restart and check hunter and system saves, items,
   money and progression. Watch for unexpected network-account writes.
   Measure updates per emulated second and check phase at the half
   cycle and wrap, including after returning from a hunt.

### Japanese installation and breakpoints

Read big-endian words after a clean install. At `80000000/04` expect
`524D484A 30380000`. The unmodified instruction guards are `802C9614 =
881F0009`, `8039B864 = 806DBD68` and `8039BC8C = 3803FFFD`. The
installer writes the City branch last and should skip the next frame.

| Function | Address | Installed first word |
| --- | --- | --- |
| City marker → 80397EA8 | 802C984C | 480CE65C |
| City boot | 802C9858 | 9421FFE0 |
| Local init | 80397D38 | 9421FFF0 |
| Retired lobby update | 8027113C | 4E800020 |
| Lobby poll → 80271154 | 8039B834 | 4BED5920 |
| Schedule phase → 802713A8 | 8039E26C | 4BED313C |
| Layer accessor | 803FB028 | 2C030000 |
| Command queue | 80395A94 | 2C040000 |
| Seat / release | 8039DBA0 / 8039DC70 | 4BFFA268 / 4BFFA198 |
| Name / ID / Gate Search | 8039E730 / 8039E7F4 / 8039E8B8 | 4BFF96F4 / 4BFF9630 / 7C641B78 |
| Empty list | 8039EBA4 | 2C030000 |
| Filter / send | 803F7A7C / 804041D0 | 4BF9E028 / 7CC43378 |
| Post / poll | 803A2CF4 / 803A2B9C | 2C030000 / 3C808078 |
| Ready on / off | 803A37C0 / 803A38A0 | 3D408079 / 3D408079 |
| Hunt state → 80397E38 | 8039BA94 | 4BFFC3A4 |
| Phase 0A / 0B senders | 802A9A88 / 802A9AF4 | 38A4BC38 / 38A4BC40 |
| Account write wrapper / poll | 80414E0C / 80414E10 | 4E800020 / 3C808076 |

**Boot.** Break at dispatcher `802A5F1C`, Village `802700A4` or City
`802C9594`. Loader calls at `802C9568/74` select `80033C54/80033884`
according to overlay byte `8076927C`. Watch return byte `8076927D`,
wait byte `8076927E` and lobby wait `8075024C`. City poll LR is
`802C9F80`. During startup expect no original call from `8039801C`
to `803FAA68`. Check the gate at `80398594`, library slot `808A0638`,
queue and send hooks, and any network activity. A hit at a patched
entry alone does not establish a send. The account wrapper should
avoid `80415FB4` and the poll should clear byte `8076930D`. The native
hunter and system paths at `80414D54` and `80414DBC` remain available.

**Caption.** Watch 16 bytes at `80271A90` for `Loc Lac v9-` plus the
stage at `80271A9B`. Brief stages can pass between visible frames.

| Stage | What to check if it stays there |
| --- | --- |
| F / R | First load or actual return. Check file wait and stream steps. |
| A | Joining area 2. Check map and area bytes `80750121/22` for `15 02`. |
| P | Waiting for group 2 player, active byte and model pointer +13C. |
| C | Building card `80766620`. Check +124 player and +24 profile. |
| M | Waiting for readiness 1 from `803364C4`. |
| D | Joined. Check lobby state `80750298` for 9 and loading byte `80767868`. |
| X | Fade finished. System reset block `80768AC8` should clear once. |

**Menus and hunt.** Shared signed byte `80751F65` should become 01
on Search and FF on Send. List count word `80750DE0` should be zero.
Controller slot `808A05E8` should point to `80786920`. Watch state
`80786931`, substate `80786937`, selected index `80786A90`, party
count `8079291D`, board ID halfword `80796588` and ready byte
`8079648C`. In a hunt expect state 7 and slot zero. Compare LR with
[the dispatch table](JP.MD#quest-dispatch). Check quest pointer
`808A02C0` against `8073FB88` before inspecting timer +24, step +2C,
objective +94, count +9A and confirmation +2D8. Record changes without
editing them.

**Clock.** Watch counter `808A0478` and period `8078F57C` (3,000
seconds). At `80750060` check +18 for `47AFC800` and +30/+34/+38
for phase, depth and half cycle. Expect the half change and wrap at
counter residues 45,000 and 0 modulo 90,000.

**On failure**, capture the first warning, shortest reproduction,
PC, LR, saved SRR0, stack trace, last caption, relevant module bases,
watched fields and installed words. Check the caller, result pointer
and next poll before changing a hook. Stop emulation, disable the code
and restart to remove it.

## RMHP08 disc 0 revision 0

**Static checks passed. All Dolphin checks below are pending.** Use this
section for PAL. The later symptom guide and crash reports use US addresses.
See [PAL mapping and evidence](PAL.MD) for the DOL layout, fingerprints,
retail call sites and artifact hashes.

### Build and test PAL

Run from the repository root. Replace `PAL_DOL` with your PAL executable path.
The PAL verifier reads the supplied executable
and checks its sibling `boot.bin` when present. The builder defaults to
RMHE08. Use `--out` to write both files with LF endings. Use `--emit` to
print only the code lines. Neither option installs anything in Dolphin.

```sh
python src/build.py --target RMHP08 --check "PAL_DOL"
python src/test_patch.py -v
python src/build.py --target RMHP08 --check "PAL_DOL" --out out
python src/build.py --target RMHP08 --check "PAL_DOL" --emit
python src/build.py --target RMHE08 --out out
```

To test PAL alone, use `python src/test_patch.py --target RMHP08 -v`.
For an independent reassembly with devkitPPC, run the following command.
Omit `--prefix` if the PowerPC binutils are already on PATH.

```sh
python src/audit.py "PAL_DOL" --prefix C:/devkitPro/devkitPPC/bin/powerpc-eabi-
```

The 62 US and 62 PAL cases passed on Python 2.7.18 and 3.14.2. The harness
executes patch instructions and models retail calls. GNU binutils
2.47.20260726 assembled and linked the same 671 US and 673 PAL words.
The PAL audit also resolves all nine globals from the original DOL.
Fresh builds matched both US artifacts and the staged PAL files.
Mismatched digests, missing profile entries and an altered instruction
guard failed without changing the existing files.

### PAL installation check

Check these words after a clean boot. If the City marker is missing,
check the disc header, three guards and all 400 lines before testing play.

| Site | Address | Word |
| --- | --- | --- |
| Disc ID and revision | `80000000`, `80000004` | `524D4850`, `30380000` |
| Unmodified instruction guards | `803A16E8`, `80451344`, `80451740` | `98030009`, `806DBFC8`, `3803FFFD` |
| City marker, installed last | `803A16E4` | `480AC6EC` |
| Controller setup | `8044DC60` | `9421FFF0` |
| Lobby boot | `803A16F0` | `9421FFE0` |
| Lobby update | `80375D94` | `4E800020` |
| Filter and zero return | `80415A68`, `80427728` | `48011CC0`, `38600000` |
| Send | `8042D040` | `7CC43378` |
| Name and ID | `80453EEC`, `80453FB0` | `4BFF9E60`, `4BFF9D9C` |
| Gate and list | `80454074`, `80454368` | `7C641B78`, `2C030000` |
| Clock and quest routing | `80453AAC`, `8045169C` | `4BF22554`, `4BFFC6C4` |
| Friend check | `8045458C` | `4BFD319C` |
| Seat reserve and release | `804533CC`, `804534A4` | `4BFFA964`, `4BFFA88C` |

### PAL Dolphin checklist

Use an isolated copy of the save. Disconnect networking, keep panic alerts
on and enable only this PAL entry. Record Dolphin version, language, video
mode and revision. Start from the title screen each time.

1. Choose Village and confirm normal control. Stop and start a fresh City
   session. Expect the Tavern on map 21, area 2 without login or a false
   return. Watch `8037687B` for F on first arrival or R on a real return,
   then A, P if waiting for a player, C, M, D and finally X (`58`).
   Check that the normal loader runs at `80040F34` or `80040B28`.
   During entry the retail PAT startup at `8041A048` should stay idle.
2. Wait for the fade. Check the clock and player list, sit, verify the
   gesture and meal prompts, order food, stand and sit again. Visit Workshop,
   City Center and Lodge Street and return. Check for input loss or warnings.
3. Run Player Search by Name, ID and Gate. Dismiss each empty notice and
   repeat. Confirm `111` in Compose Message, edit again and cancel.
   A send reaching `8042D040` must finish as unavailable. Break at
   `80427718` to check the local failure path, then search again. The
   signed byte at `806C3045` should change from FF to 01. The count at
   `806C1E38` should be zero. Confirm no outbound request in the log.
4. Post, cancel, repost and depart alone. Check fees and the selected ID.
   Take the Map and a stack from the blue Supply Box. Close and reopen
   it to verify each item transferred once. Check scheduled drops if present.
5. On The Jaggi Menace or its localized equivalent, check that seven
   Jaggia leave the goal open. After the eighth, wait for the cutscene,
   message, countdown, rewards and return. Post another quest.
6. Abandon one quest and fail another. Check items, money and progression
   after a full restart. The network write at `80441668` should stay idle.
   Repeat entry and text input with another language and video mode if
   available. Count changes to `80796D28` per emulated second and check
   the half cycle and wrap at 45,000 and 90,000 updates.

| PAL watch | Address | Expected |
| --- | --- | --- |
| Caption | `80376870` | 12 characters with terminator |
| Soft reset byte | `8065AA80` | Cleared once at D to X |
| Lobby, list and seat toggles | `806ACFC4`, `806ACFC8`, `806ACFC9` | 00 when idle with HUD visible |
| Schedule seconds and float divisor | `806F15D8`, `806ACF20` | `00000BB8` and `47AFC800` |
| Phase, depth and half | `806ACF38`, `806ACF3C`, `806ACF40` | Finite phase and depth, half 0 or 1 |
| Controller pointer | `807972A8` | `806E8FF8` after setup |
| Quest pointer | `80797100` | Normally `806C7CD8` |
| Remaining count | `806C7D72` | Halfword zero after final kill |
| Objective and confirmation | `806C7D6C`, `806C7FB0` | Word bit `20` set in each |
| Quest step and time | `806C7D04`, `806C7CFC` | Byte 02 during countdown, word decreasing |

If a check fails, capture the smallest reproducing action, first warning,
PC, LR, saved SRR0, stack trace, last caption, relevant module addresses
and installed words. Stop emulation, disable the code and restart to remove it.

## RMHE08 reference guide

Use a backup save and start from the title screen with only the v9 code
enabled. A save state can restore old instructions or skip initialization.
For a quest issue, start a fresh quest so the patch sees the objective
as it happens.

| Symptom or task | Where to start |
| --- | --- |
| The code has no effect | [Verify the installation](#verify-the-installation) |
| City freezes on a loading screen | [City entry](#city-entry) |
| Clock, player list or seat prompts are missing | [City HUD and travel](#city-hud-and-travel) |
| Taking an item locks the menu | [Supply Box](#supply-box) |
| A hunt continues after the final cutscene | [Quest completion](#quest-completion) |
| A search stalls or crashes | [Player Search](#player-search) |
| The keyboard or send action fails | [Compose Message](#compose-message) |
| Check the executable, rebuild or run tests | [Build and test](#build-and-test) |

## Verify the installation

These addresses apply to **RMHE08, disc 0, revision 0**. After boot,
pause Dolphin and read the following 32-bit words in the debugger.
All memory addresses and raw values in this guide are hexadecimal.
Leave the values unchanged.

| Address | Expected 32-bit value in v9 |
| --- | --- |
| `803A1680` | `48087DE8` for City entry |
| `804155D4` | `48011CC0` for the text filter |
| `80427294` | `38600000` for the no-match return value |
| `80427298` | `4E800020` for the return to the keyboard caller |
| `80436220` | `7CC43378` for the offline send result pointer |
| `8042F3B8` | `4BFFA02C` for By Name |
| `8042F47C` | `4BFF9F68` for By ID |
| `8042F540` | `7C641B78` for Gate Search |
| `8042F834` | `2C030000` for the empty list |
| `8042EF78` | `4BF47024` for the local clock |
| `8042CB9C` | `4BFFC85C` for quest state routing |
| `8042FA58` | `4BFF783C` for the friend lookup |
| `8042E8CC` | `4BFFAAFC` for taking a seat |
| `8042E9A4` | `4BFFAA24` for releasing a seat |

If any word differs, stop emulation. Check the game revision, the 399-line
code entry and any competing patches. Restart from the title screen.
If the values still differ, [check the executable](#build-and-test).

### What to include in a report

- Dolphin version, disc ID and revision, the last menu action and whether
  the game still animates or accepts input.
- For a loading stall, the last caption and a screenshot of the Registers
  tab with PC and LR visible.
- For a panic, the first invalid address and PC, plus the saved SRR0, LR
  and stack trace from OSReport if available. A later PC of `80477164`
  is in `PPCHalt` and may only show where exception handling ended.

## City entry

Choose **City** from the mode menu. The local join loads the normal
first-entry resources, creates the local hunter `LOCAL1` with your
hunter’s name in slot zero and waits for the model. The destination is
the Tavern on map 21, area 2. A quest return uses the game's return flag.

The 12 bytes starting at `803767F8` hold the loading caption. Check the
last letter at `80376803` if a caption disappears too quickly to read.

| Last letter | Stage |
| --- | --- |
| `F` | First entry, loading files and lobby music |
| `R` | Returning from a quest. Report this on a fresh City entry. |
| `A` | Local join has started |
| `P` | Waiting for the active hunter and model pointer |
| `C` | Building the hunter card and copying the peer record |
| `M` | Waiting for the hunter model readiness check |
| `D` | Model ready, waiting for the loading screen to close |
| `X` | Join finished. This marker only appears in memory. |

If the picture freezes at `M`, also check the clock. The last caption
can remain on screen after execution has moved elsewhere. The 32-bit
schedule period at `806DBD70` should be `00000BB8`. The divisor at
`806AAAA0` should be `47AFC800` (90,000 as a float). A clock depth
of `7F800000` at `806AAABC` indicates positive infinity. In that case,
include f0 and f1 in the register screenshot.

## City HUD and travel

1. After loading, stand in the Tavern with all menus closed. Check for
   the day/night clock and the player list. The label over the hunter
   is drawn separately and can appear even if both are missing.
2. Choose **Sit at Bench** and wait for the seated idle animation. Check
   for the meal and gesture buttons before opening the kitchen. Press
   **A** to order food, close the menu and use **B** to stand.
3. Travel to the Workshop and back. Check the HUD after the fade and
   again after finishing a quest. The game still hides parts of the
   display during menus, cutscenes and area changes.

Repeat the trip to **City Center** and **Lodge Street**. If an exit
crashes, note the destination and whether the fade had begun. The
Workshop trace showed a read at `00003570` from PC `803F8910` during
the HUD friend lookup. The other exits may follow different paths.

### If the HUD is still missing

Pause while seated and idle, after the fade and before pressing **A**
again. Read these values in Dolphin's Memory view. Leave them unchanged.
The first five lines are individual bytes. The last two are words.

| Address | Expected value | Meaning |
| --- | --- | --- |
| `80376803` | `58` | Local join finished, internal marker X |
| `80658600` | `00` | Soft reset block released |
| `806AAB44` | `00` | No lobby screen open |
| `806AAB48` | `00` | Player list enabled |
| `806AAB49` | `00` | Seated controls enabled |
| `806AAAB8` | Float from 0 to below 1 | Clock phase, normally changing between frames |
| `806AAAC0` | `00000000` or `00000001` | Current half of the cycle |

If the marker is X but the block is back to `01`, a write breakpoint
on `80658600` can identify the next writer. If the block is clear, the
other useful byte is `806AAB6A`, normally zero outside an area change.
A full screenshot plus these values can distinguish those cases.

### How the clock and HUD work

The regular network update calls `setSoftresetFlag(true)` to clear the
byte at `system_w + 0x20`. The HUD checks it before drawing the player
list, clock and seat controls. A leftover `01` would explain missing
prompts even when ordering food works. That value was inferred from the
symptoms and code, and was never measured in the affected session.

The offline join clears this byte once after the model is ready and the
loading screen has closed. Soft reset is available again. Area changes
and saves retain control of the flag. The patch leaves the button
mappings, both HUD toggles and the draw routines untouched.

The normal phase query returns zero without a network instance. The
local phase is `(frame_counter % 90000) / 90000.0`. One cycle lasts
3,000 seconds at 30 updates per second, about 25 minutes per half.
The counter continues across a quest and return. Restarting can change
the time of day because there is no server clock.

## Supply Box

1. Depart alone on a regular low-rank City quest with supplies in camp.
   Leave room in your pouch.
2. Open the blue Supply Box and take the **Map**. Its slot should empty
   and the item should appear in the pouch. Allow the usual 30-frame
   delay before the next selection.
3. Take a stack such as First-aid Meds. The quantity should increase
   once. Close with **B**, reopen the box and check the same two slots.
4. If the quest has scheduled supplies, check the box after the delivery
   notice. The game decides when additional supplies arrive.

The online path sets a pending flag at player offset `0x659`, starts a
900-frame timer at `0x65A` and waits for a reply to the claim. If input
locks, release the confirm button, wait about 30 seconds at 30 FPS and
try **B**. Another attempt can restart the wait.

## Quest completion

### Test with The Jaggi Menace

1. Select **City**, post the quest and depart alone. Take an item from
   the blue Supply Box and verify the item appears in your pouch.
2. Slay the eight Jaggia. The main objective should stay open through
   the seventh kill. Allow the last kill’s cutscene to finish.
3. Look for the completion message and the return countdown. The game
   chooses the duration according to the quest. Do not select Abandon
   while the countdown runs.
4. Proceed through the reward and result screens. Check that the hunter
   arrives in the tavern, can post a second quest and keeps the expected
   items and progress after a full restart.

### If the quest still stalls

If there is no message after the eighth Jaggia, pause after the
cutscene, before leaving the field. Read the following values in hex
and include them in a report. Use the indicated width. The first
objective is assumed to be slot zero. The offsets are relative to the
quest work pointed to by the word at `80794C40`, normally `806C5858`.

| Address | Offset | Width | What to check |
| --- | --- | --- | --- |
| `806C58F2` | `9A` | 16 bits | Main target count remaining, normally zero after the last kill |
| `806C58EC` | `94` | 32 bits | Local objective flags, bit `0x20` set once finished |
| `806C5B30` | `2D8` | 32 bits | Confirmation flags, bit `0x20` set once confirmed |
| `806C5884` | `2C` | 8 bits | `01` hunting, `02` countdown, `03` after countdown, `04` waiting for result packet |
| `806C587C` | `24` | 32 bits | Remaining time in game frames |

If the local bit is set and the confirmation bit is clear, the game
has counted the kill but still needs objective confirmation. A step
of `04` indicates a wait for the quest result. For a stall after the
message, note whether the timer decreases, whether rewards appear and
the last loading caption. On a panic, keep the first warning and the
OSReport stack trace.

### Where to trace objective handling

The kill cutscene can run before the goal check receives confirmation.
The state query at `8042CB9C` uses the caller’s return address to
select the local path in five routines.

| Routine | Entry | Expected local action |
| --- | --- | --- |
| Supply Box pickup | `8027AF88` | Transfer the item and clear the slot |
| Scheduled supply drop | `803B6B14` | Apply an eligible delivery and show its notice |
| `quest_element_finish` | `803A9E68` | Record finish order and set the confirmation bit without waiting for `0D/16` |
| `quest_main_step` | `803B01C4` | Start the result message and countdown without waiting for `0D/19` |
| `quest_special_element_step` | `803B5700` | Handle special failure conditions |

The game checks the objective count and quest grade, runs its success or
failure routine, calculates rewards and changes scenes. The patch keeps
the City return flag intact. It does not force kills, results, payouts or
rank. Posting and cancellation use local state. The two quest
synchronization messages loop back to slot zero. Network account writes
are skipped, while normal save operations remain enabled.

## Player Search

Open **Online → Player Search** in the Tavern. The game should use its
normal no-results notice for every search. No request goes to a server.

| Option | Test | Expected after dismissing with A or B |
| --- | --- | --- |
| By Name | Enter `11` and choose OK | Return to the name form |
| By ID | Enter an ID the keyboard accepts and choose OK | Return to the ID form |
| Gate Search | Select it directly | Return to the submenu |

Press **B** again from a name or ID form to close it. Try searching a
second time, then close the menu and walk around. The empty list belongs
to the search page. The local hunter should remain in the City.

### How the offline search works

Dolphin reported a read from zero at `8042F428`, inside the name
submission routine. The patch intercepts the request before either
network call. It leaves the game’s exception handler and alerts untouched.

The game locks input, checks the request return value and polls a
signed status byte. The patch returns 1 and sets that byte to 1. This lets
the page unlock the controls on its next update. It then asks for the
list, which normally reads from a second unavailable network object.
The patch writes a 32-bit count of zero in both list modes. The game
selects its existing empty notice, state 9 for typed searches and 29
for Gate Search. No player data or network callback is fabricated.

These four network functions are replaced for the whole offline boot.
Other callers of the same list reader also receive an empty list. This
keeps social features and matchmaking offline.

### If the menu still stalls

Check the [installed words](#verify-the-installation). While the notice
is open, the status byte at `806C0BC5` should be `01`. The 32-bit count at
`806BF9B8` should be `00000000`. These fields are reused by other
menus. Leave them unchanged. For another panic, capture the first
invalid address and PC along with the search option and button used.

## Compose Message

1. In the Tavern, open **Online → Messages → Compose Message**. Select
   the message body and type `111`.
2. Select the keyboard’s return arrow. The keyboard should close, the
   draft should show `111` and the cursor should respond. Confirming
   text is separate from selecting **OK** on the message form.
3. Edit the text again, then cancel out of the keyboard and close the
   form. Check that you can walk around and reopen the menu.

If you attempt to send, the game may first validate the recipient or
display a confirmation. A request that reaches the send function should
report failure. There is no remote recipient or simulated delivery.

### Distinguish an edit from a send

The reported PC `80415698` is `0xC4` bytes into `filterReflectText`.
The first word table is at offset `0xBA4` in the network mediator. The
read at `00000BA4` matches a null mediator plus that offset. This
explains why confirming the keyboard could fail before any send.

V9 redirects the filter entry at `804155D4` to `80427294`, which
returns zero for no matches. It skips the table reads and leaves the
text untouched. **All callers of this filter during the patched boot**
get the same result, including the single-line check. Character limits,
the keyboard, input handling and Dolphin’s alerts remain unchanged.
Disable this code and restart the game before using an online service.

The message form waits for the keyboard in step 30. After a successful
edit or cancellation, it releases the input lock. Sending happens later
in steps 50 and 51. The existing send stub writes `FF` (signed −1) to
the result byte at `806C0BC5` when the form passes that address. Zero
would leave the menu waiting and one would signal a successful delivery.
This byte is also used by Player Search. Check it only during the
corresponding operation and leave it unchanged.

If Dolphin still warns, check the [installed words](#verify-the-installation)
and record the first PC and invalid address. Note whether it happened when
confirming text, choosing a recipient or pressing **OK** on the form.

## Build and test

Run these commands from the project root with Python 2.7 or Python 3.
The builder reads [src/loclac.ppc](src/loclac.ppc) alongside the Python
scripts. The last command writes a separate copy to `out/rebuilt.txt`.
Only the optional first command needs your own `main.dol`. Replace
`/path/to/main.dol` with its path or skip that command.

The optional executable check reads your local US `main.dol`. The target
SHA-1 is `bf4850739478caaedfe675949eb7c28595a7fde9`. If it differs, do
not use this build. Gecko checks the disc header and three instructions,
which cannot establish that the entire executable matches.

```sh
python src/build.py --check /path/to/main.dol
python src/test_patch.py -v
python src/build.py --emit > out/rebuilt.txt
```

The list uses 3,192 bytes for 399 Gecko lines and patches 76 functions.
All 671 US PowerPC words matched the original independent LLVM 19
assembly. The original 56 tests ran on Python 3.12 and 3.13. See the
[current test report](JP.MD#release-checks) for all three regions.

The harness executes the emitted patch instructions. The surrounding
game code is modeled. Five tests check the branch target, the
`111` draft in a populated Tavern, repeated edits, invalid pointers
and the two send modes. A separate stress run interleaved 12,000
modeled searches with 36,000 filter calls and 12,000 send attempts.
Every search produced an empty list. Every send reported failure.
The filter and send stubs preserved the draft and the posted quest.
The keyboard interface itself still needs an in-game check.

The HUD tests check which elements the game can draw while standing,
sitting, using menus and traveling. A separate two-cycle
run checked 180,002 game ticks and observed the changes at frames
45,000, 90,000, 135,000 and 180,000.

The quest tests include a representative eight-kill primary
objective, an optional secondary objective and a 60-second countdown.
The model checks for early clears, duplicate kills, missing confirmation,
timeouts, failures, the handoff to results and a simulated return to the
tavern. It checks all aligned return addresses in the five selected
functions and the gaps between the quest functions. It does not execute
the retail game, render messages or process real rewards or saves.
Gameplay has not been verified in Dolphin.

# Loc Lac Solo v9 · RMHJ08 disc 0 revision 0

**Statically verified, gameplay unverified.** [Install](README.MD#install-in-dolphin)
· [Owner test and breakpoints](DEBUG.MD#rmhj08-disc-0-revision-0)
· [Target map](src/RMHJ08.json) · [Retail fingerprints](src/RMHJ08-evidence.json)

## Identity and reproduction

For these commands, place your Japanese extraction in `iso/`. Both `iso/sys/boot.bin` and
`iso/disc/header.bin` start with `52 4D 48 4A 30 38 00 00`. The two header
comparisons use `524D484A` and `30380000`. The title is MONSTER HUNTER 3.
The private inventory of 4,248 files matched by relative path, byte count
and SHA-256 after analysis. Keep the extraction and private indexes local.

| File | Digest |
| --- | --- |
| `iso/sys/main.dol` (7,575,168 bytes) SHA-1 | `c74d20c0d7ba8497c3717224517531ad540b002d` |
| Same DOL SHA-256 | `994d489161983c438987fb59abe1d9127ed25e4892088a0a61e12e3b47244972` |
| `iso/data/mh3.sel` SHA-256 | `37620e258cdca0755a9d218cfaecd929bcf3863c508783f12d6a12ce22359d41` |
| [Gecko TXT](out/RMHJ08-LocLac-Solo-v9.txt) SHA-256 | `d7e9d26c7c360b1f519beaae0077599d2ee14450842b4f36f67bc6e6ced31634` |
| [Disabled INI](out/RMHJ08.ini) SHA-256 | `54eb039863453b970e4c6a39ee6f9eefacb2299d5e238f6fb1da012290e73fc9` |

~~~sh
python -B src/build.py --target RMHJ08 --check iso/sys/main.dol
python -B src/test_patch.py --target RMHJ08 -v
python -B src/test_patch.py -v
python -B src/audit.py --target RMHJ08 iso/sys/main.dol --prefix C:/devkitPro/devkitPPC/bin/powerpc-eabi-
python -B src/build.py --target RMHJ08 --check iso/sys/main.dol --out out
~~~

Omit the prefix with PowerPC binutils on PATH. An unqualified audit
expects a PAL DOL. The default **build** still selects US. Source-only
builds can omit `--check`. They validate the Japanese map and evidence
digests in [targets.py](src/targets.py) but cannot authenticate a disc.
Review any future map changes against the corresponding retail executable
before updating those digests.

## Images and coverage

Addresses, offsets and instruction lengths below are hexadecimal.
Big-endian DOL slots are zero-based. The entry at `8000403C` leads to
`800041A8`. Startup at `80004224/2C` sets r2 to `808A93C0` and r13 to
`808A4880`. The BSS envelope starts at `80731E80` with size `1773F8`.
Exclude file-backed D6 and D7 from usable BSS.

| Slot | File offset | VA | Bytes |
| --- | --- | --- | --- |
| T0 | 100 | 80004000 | 24E0 |
| T1 | 25E0 | 80031C80 | 5FAB80 |
| D0 | 5FD160 | 800064E0 | 13AA0 |
| D1 | 610C00 | 80019F80 | 17D00 |
| D2 | 628900 | 8062C800 | 180 |
| D3 | 628A80 | 8062C980 | 20 |
| D4 | 628AA0 | 8062C9C0 | 3D960 |
| D5 | 666400 | 8066A320 | C7B20 |
| D6 | 72DF20 | 8089C880 | 38C0 |
| D7 | 7317E0 | 808A13C0 | 7EA0 |

The 899 SEL names resolve using section 1 = T0, 2 = T1, 6 = D5,
7 = BSS, 8 = D6, 11 = `808A0140` and `FFF1` absolute. The 21 RSOs
under `data/rel` have 10,545 exports, 1,128 imports, 54,126 internal
and 24,745 external relocations. All imports resolved by name. The
private index records each section, symbol, site, type, target and addend.
`lobby_data` imports `lobby_w`, `net_data` imports the **slot** `net_ctrl_wk`,
`quest_data` imports `system_w`, and `map_town` imports `get_stg_w`
at `8037B2E8` plus two animation policies. All writes stay in DOL T1.
No module load address or reload patch is required.

**123 worksheet rows** comprise 117 direct matches, six replacements or
omissions and zero unresolved rows. The resulting target has 73 hooks,
27 retained routines, nine global spans, one caption, five caller ranges
and three retail guards. Only memcpy and memset use T0 among the routines.

| Reference role | Retail JP evidence and decision |
| --- | --- |
| Transfer flag and transfer level (two) | Lobby reset at `80270CEC` clears the state directly without these two calls. Omit both hooks. |
| Session manager readiness | Callers inline readiness. Supply local index 0 at `8039B8D0`, used from `8019D3B8` and `8019E494`. |
| Board record post | Shared filtering at `803A347C` forms part of the posting path. No separate post wrapper to retire. |
| Seen and handled setters (two) | Receivers at `802AAB78/9C` operate inline. Update the cleared eight-byte arrays at `808A04B8/C0` for slot 0, phases 0–7, state 7 only. The seen mask for the only slot is 1. |

Evidence rows give address, original length, original SHA-256, bytes
written and a direct reference. D1 exception records confirm 85 function
lengths. The other 20 use caller and return boundaries, including one
four-byte tail branch. No external direct branch enters a hook interior.
The two null references are the indirect callback materialized by
`803A2D58/64` and runtime scratch. The retired lobby body spans `980`
bytes at `8027113C`, with `954` available before scratch and `2E8`
written. Its original switch at `80271170–84` is gone, so the ten cases
in the old `806BCC40` table cannot dispatch there. Scratch occupies
`[80271A90,80271AA0)` before `80271ABC`, outside installed words and
guards. No live reference to that buffer was found. Two pointer-like
values in data at `80670E30` and `80673EA4` land in the untouched
interior of the news routine. Only its entry word changes.

## Retail contracts

- **City.** Dispatcher `802A5F1C` tests system +7D3 and selects
  `802C9594` or Village `802700A4`. City init `802C94BC` branches on
  +7D4. Calls at `802C9568/74` retain loaders `80033C54/80033884`.
  Preserve the dialog allocator `80397CF8` and pointer at controller
  +BFF0. The task calls the marker and boot at `802C963C/48`. State
  is byte +9, step and substep +A/B, area load +14. Textures, music,
  file wait (`802C9940`, 1 busy) and decimal stream pairs (1,90) and
  (1,1) follow the original first entry. System +7D5 selects real return.
  Map 21 and area 2 follow `802C9C10` and `80243314/30`. The wait at
  `802C9F60` uses lobby +12C and the poll at `802C9F7C` returns to
  `802C9F80`. Release system +7D6 and clear +20 once after the fade.
- **Network and saves.** Retire startup `80397D38`, including the call
  at `8039801C` to `803FAA68`. The frame gate at `80398594` requires
  both system +86B and a live controller word. Initialization clears the
  network flags and leaves the transport absent. The native service path
  includes EC configuration and charge checks. Verify prompt and traffic
  behavior in Dolphin. Exit calls `802CA55C/70` start and poll a network
  file write. Replace only the tail at `80414E0C` to `80415FB4` and
  its poll, clearing system +865 and returning 1. The next system save
  call `802CA57C`, hunter and system wrappers `80414D54/80414DBC` and
  the underlying file writers remain intact.
- **Controller.** `803976C4/D8` sets slot `808A05E8` to `80786920`.
  `8039769C/A8` constructs `807963F8`, stored at controller +168 by
  `80397750`. Advance +8000 then +7AD8 to the first profile. Party byte
  +BFFD is profile −3ADB, closing +BFFF, request +BDD8, join +8A38 and
  phases +8A40/41/43. Peer count +62E4 is a word. Active +8108 is peer
  list +C80. The list starts at +7488, profile copy at +74A8. Copy
  routine `8039D20C` uses a count and ten records of size `0x120`. Advance
  +6558 from the list to +D9E0 and fill ten download words with FF.
- **Hunter.** Clear `2E90` lobby bytes and ten cards of stride `130`.
  Player group 2 needs active byte +0, model pointer +13C and readiness
  1 at `803364C4`. Store the pointer at card +124 and build the
  `100`-byte profile at +24. The 19 decimal bytes from controller
  +7368 contain ASCII `LOCAL1` with NUL and a separate name at +7372.
  Mode is ID −7358. Card ID/name start at +3/+D, player ID at +5DB.
  `80271248/50` identify lobby state +1CE8/+1CF3. Subtract 1CF3 from
  the name destination to recover the base. memcpy `80004338`, memset
  `8000443C` and strncpy `8045CEE8` return the destination in r3.
- **Text.** User data +3 follows `80399798–AC`. The name limit at
  `802896F4` is eight payload bytes plus NUL. The board editor allows
  68 decimal bytes at `8022101C`. Copy up to 72 from request +8 and
  terminate at profile +1E0, matching `803A3454–70`. Native keyboard
  `8041E1BC` calls the SEL Unicode-to-Shift-JIS converter `803A0488`.
  Message body +1F has a 92-byte limit at `80419388`. Tests use valid
  byte sequences at the boundaries. The patch relies on native bounded
  strings. It does no transcoding. The original rejected edit path at
  `8041E2D4` can clear the input buffer. Verify conversion, cancellation,
  retry, glyphs and caption rendering in game.
- **Clock.** Counter `808A0478` advances at `80033084–94`. Period
  `8078F57C` uses 3,000 seconds from `8039E2B8`. The multiplier at
  `80269584` is 30.0. On both arrivals, pass phase in f1, stamp in
  r3 and seconds in r4 to `80269560` as at `8039C05C–6C`. Unsigned
  modulo and float divisor `47AFC800` both use 90,000 updates.
  Actual updates per emulated second still need measurement.

## Request and poll paths

| Action | Caller, reply and next step |
| --- | --- |
| Post | `8021FE44` supplies r3. A null record or zero halfword ID fails. Poll `8021FE70` reads controller +88 as signed word, 0 wait, −1 error, 1 continue to `8021FE94`. Native fee and eligibility code remains. |
| Join | Call `803A2C00` with r3=1 and r4 pointing at two zero words. The callback sets slot +6A, selected index +170 and slot flag +40. Profile stride is 26C. Store the real ID at +58 (word) and +190 (halfword), text +198, owner +1E4, name +224 and flag +264. |
| Members and ready | `8027B1B8` and `8027B250` pass three byte pointers in r3–r5. Return the count and write ready/count/count, or return 0 on missing outputs. Tails `803A3970/74/78` select on/off. On sets state 7 and substate 21 hex. Off restores state 1. Cancel/leave resets selection for repost. |
| Depart and return | `8019DB78` clears the entry flags and sets closing. Poll `8019F43C` accepts nonzero. Leave/abort at `8019F2D4` resets local state. Native quest logic determines return type. |
| Travel and seating | HUD calls `8020D94C/68` tolerate absent friends. `80256F94` passes seat+1 in r3, pointer +12E in r4. IDs 1–12 in Loc Lac return 1 and store signed byte 1. Action 41 checks it at `802536D4`. Release `80252A34` uses +12F then action 13. Reject remote invitations. |
| Search | Name and ID `8041248C/B8` use r4, Gate `804124E0` uses r3. Return 1 and store signed byte 1 at `80751F65` or return 0 without an output. Poll `80412504` waits on 0, unlocks at `80412514`. Both list calls `80412540/50` clear just the count word at r3 (`80750DE0`). Empty states 9/29 dismiss through `804122B4/2698`. |
| Edit | Poll `804193A8` waits on 0, unlocks on ±1 at `804193D0`. Wrappers `803F7DD8/E0` feed the common filter. Branch directly to `80395AA4` after the queue result store. Return 0 without reading the mediator or touching the r4 draft. |
| Send | `804195AC` passes the shared signed result byte in r6. Write FF if present and return 0. Poll `804195D0` sees −1, skips delivery and unlocks at `80419720`. Both search/send orders are modeled. |

## Quest dispatch

Both text sections yielded 117 direct linking calls to `8039BA94`.
No tail or indirect caller was identified. The following 13 return
addresses select local behavior. Each range starts at entry +4 and
excludes the end. Pickup is above the other four functions on Japan.

| Native path | Origin | Width | LR after each call |
| --- | --- | --- | --- |
| Supply Box pickup | 8034B360 | 130 | 8034B3AC |
| Objective confirmation | 801F7E04 | B8 | 801F7E70 |
| Main result and countdown | 801FC64C | BD4 | 801FC7A0, 801FC860, 801FCC2C, 801FCC7C, 801FCD84 |
| Special failure | 802019A4 | 338 | 80201A74, 80201BD0 |
| Scheduled supplies | 80202FE0 | 354 | 802030EC, 80203184, 8020324C, 802032C0 |

The first two origins are absolute. Subsequent signed slides are
−4848, −5358 and −163C. The [other 104 retail LRs](src/test_jp.json)
exercise the live controller predicate, including `802A9B14` inside
the now retired sender. Missing controller returns 0. State 7 and slot
zero remain available to native hunt logic. No objective count, result,
reward or unlock is forced. The modeled kill scenario is a fixture.
Choose a real Japanese quest for the owner test.

## Release checks

- Python 2.7.18 and 3.14.2 each passed 190 tests (62 US, 62 PAL,
  66 JP). The harness executes patch instructions with modeled retail
  calls. Checks include all six region mismatches, individual guard
  changes, fresh install, second frame, reload, protected ranges, LR
  boundaries and gaps, nulls, delayed player, HUD, clock, text and the Riivolution XML for each disc.
- GNU PowerPC binutils 2.47.20260726 assembled and linked the exact
  675 JP words at the decoded addresses. The separate PAL audit matched
  671 US and 673 PAL words. Japan needs no conditional relays. Its
  399 Gecko lines occupy 3,192 of 3,200 bytes including guards and padding.
- Fresh source-only builds reproduced both staged files. Raw `--emit`
  and the single disabled INI payload matched TXT byte for byte. Wrong
  DOL, conflicting headers, changed maps (including overlap, guard and
  storage), missing evidence, missing or overflowing operands and a
  mismatched address pair all failed without changing the prior files.
  Default and explicit US and PAL builds matched all four original files.
- Dolphin, real network and file I/O, rendering, service prompts, actual
  quest eligibility, progression and end-to-end play remain pending.
  Other online menus and downloadable content are outside this candidate.

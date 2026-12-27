# PAL port record for Loc Lac Solo v9

**RMHP08 disc 0 revision 0 · static verification complete · Dolphin pending**

[Installation](README.MD) · [Dolphin checklist](DEBUG.MD#pal-dolphin-checklist) ·
[Build commands](DEBUG.MD#build-and-test-pal)

## Identity and inputs

Both `iso/sys/boot.bin` and `iso/disc/header.bin` begin with
`52 4D 48 50 30 38 00 00`. The 6,693,120-byte `sys/main.dol` has
SHA-1 `7a1284fbf2a266400363af7510a44d0af3cb2a3e` and SHA-256
`db5c9939f677c33d15d446aa4ad19c28044d0b80c5b3cc75adc7f1340ecab162`.
The SHA-256 of `data/mh3.sel` is
`fcd98d8d56ed1289ff5edf4a292884a47677989b676b4cc7491f2be93f95d705`.
The private inventory covers 4,754 files. All input hashes were rechecked
after analysis. No disc file belongs in the distributable package.

The PAL analysis used Python 3.14.2, big-endian PowerPC GNU objdump and
binutils 2.47.20260726. US comparison copies with SHA-1
`33ca34a26c5632ce682f005979a52728052d28eb` and
`ec6f94855e69e7414cef400289548137460b170f` agree across both text slots.
Their full hashes differ from the US verifier's reference. They supplied
comparison evidence only. The original US digest requirement is unchanged.

## Address map

[RMHP08.json](src/RMHP08.json) covers all 123 worksheet entries.
The PAL and [US](src/RMHE08.json) profiles use the same symbol names.
Hex strings represent addresses and lengths. Field offsets are JSON
integers. All hook and retained routine addresses are in main.dol text 1
except `memcpy` and `memset` in text 0. Globals are zero-initialized.
No module code or module address is patched.

| DOL slot | File offset | Load address | Length in hex |
| --- | --- | --- | --- |
| Text 0 | 100 | 80004000 | 26E0 |
| Text 1 | 27E0 | 8003F260 | 530840 |
| Data 0 | 533020 | 800066E0 | 17DC0 |
| Data 1 | 54ADE0 | 8001E4A0 | 20DC0 |
| Data 2 | 56BBA0 | 8056FAA0 | 180 |
| Data 3 | 56BD20 | 8056FC20 | 20 |
| Data 4 | 56BD40 | 8056FC40 | D3A0 |
| Data 5 | 5790E0 | 8057CFE0 | DD9A0 |
| Data 6 | 656A80 | 807932E0 | 3940 |
| Data 7 | 65A3C0 | 80797F60 | 7D40 |

Entry `80006310` initializes r2 to `8079FF60` and r13 to `8079B2E0`.
BSS starts at `8065A980` with header length `145338`. File-backed small
data takes precedence inside the header's BSS envelope.

[RMHP08-evidence.json](src/RMHP08-evidence.json) records the entry,
fingerprinted span, original span SHA-256, replacement length and one
retail branch site for each hook, retained routine, caller and caption.
The two null references are a callback installed by pointer and the
runtime caption. `--check` verifies these records against the original DOL.
The profile records the three guard addresses and original words separately.

| Category | Checked | Evidence |
| --- | ---: | --- |
| Hooks | 76/76 | Unique normalized instruction context, original spans, incoming references and decoded writes |
| Retained routines | 29/29 | Original code, retail call or callback sites, argument and result usage |
| Globals | 9/9 | Original address pairs or SDA operands independently decoded by `audit.py` |
| Caption | 1/1 | Aligned 16 bytes at `80376870` inside the retired update body |
| Quest callers | 5/5 | 13 direct linking branches to `8045169C` |
| Instruction guards | 3/3 | Untouched task store, controller load and mode comparison |

The comparison masked relocation-sensitive immediates and relative branch
displacements, then checked original operands and callers in PAL. The
session code moved earlier while PAT control moved later. The PAL transfer
level routine includes an extra table lookup and spans `A4` bytes. Its
replacement is one return. The PAT accessor uses its full `20` bytes and
the network write starter uses all four bytes.

No external direct branch entered a hook interior. A table at `805EEC50`
points into the old lobby update. Its dispatch at `80375DCC–80375DE0` is
itself replaced and the entry now returns immediately. The original body
ends at `80376954`. The caption is beyond the `2E8`-byte replacement.
Two PAL-only non-linking branches at `8044DE78` and `8044DE7C` put the
command failure and zero return within conditional reach. They preserve LR.
The filter jumps directly to `80427728` after the result store.

The private RSO index records sections, exports, imports and relocation
sites in module-relative coordinates. All 1,168 import entries in 21
modules resolved against 919 SEL exports. The index covers 51,842
internal and 24,861 external relocation records. SEL section 2 confirms
texture loads, primitive initialization, file polling, stream playback,
user and move access, loading display and string copy. Section 1 confirms
the memory helpers. Section 7 offsets `E0` and `52644` give `system_w`
and `lobby_w`, both imported by `lobby_data.rso`. The quest and network
modules also import `system_w`. Repeated module load addresses remain a
runtime observation.

## Calling conventions and layout

* `800419DC` selects `8021F40C` for Village and `803A1418` for City.
  `803A13E8` and `803A13F4` retain their loader calls. The task in r3
  reaches the marker and boot routine from `803A14D0` and `803A14DC`.
  Bytes 9 and 10 select the substate and step. `803A1748` through
  `803A1778` supply the texture and first-entry music chain. Map 21 and
  area setup follow `803A1A90`. The original return flag is at
  `system_w + 7D5`. Dialog allocation still stores its pointer at
  controller offset `C144`.
* `8044D634` constructs `806E8FF8` and stores it through r13. The
  separate pair at `8044D6BC` stores `806F54D0` at controller offset
  `168`. Their difference is `C4D8`. Reset reaches it through
  `8000 + 44D8`. The party byte at `806F5149` is `387` bytes earlier.
  `8044DB3C–8044DB5C` confirms ten four-byte download entries and the
  `2EB8` lobby clear. The download displacement from peer zero is
  `C3C4 − 7488 = 4F3C`. The mode byte is `10 − 7368 = −7358` from the ID.
* `80375E04–80375ECC` clears ten `130`-byte cards, gets move group 2
  and accesses the player pointer at card offset `124`. Only slot zero
  gets the local ID and hunter name. The model pointer is at player
  offset `13C`. `8026836C` receives the player in r3 and returns readiness
  in r3. The card profile starts at `24`. `80452EB0` copies four `120`-byte
  peers with `100` profile bytes each. The two lobby copies start at
  `16B0` and `16BB`. The latter destination returned in r3 is reduced
  by `16BB` to recover the lobby base. ID and name copy bounds are
  seven and ten bytes, including termination. Localized text needs playtesting.
* `8044E2CC–8044E2DC` passes phase in f1, stamp in r3 and seconds in
  r4. `80452428` supplies 3,000 seconds and `8021F0CC` loads 30.0.
  `800402A4–800402AC` increments the game counter. Both modulo and
  float division use 90,000 updates. Actual updates per second in each
  video mode still need measurement. D to X clears only `system_w + 20`.
* `80320B20` passes quest data in r3. `80320B4C` polls for 1 or −1.
  `8042A4B4` materializes callback `8042A338`, which reads slot and
  profile words from r4 and uses profile stride `2B4`. The board keeps
  the halfword ID and 144-byte text limit. Ready wrappers at `8042B02C`
  through `8042B034` tail-call on or off. Cancel and leave reset local
  selection. The two phase helpers take slot in r3 and phase in r4.
  `80338C70` and `80338C98` use separate eight-byte arrays. Only slot
  zero and phases 0–7 in state 7 loop back.
* `8020F3B0` and `8020AE00` pass seat plus one in r3 and result bytes
  at lobby offsets `12E` and `12F` in r4. The reserve caller compares
  r3 with 1 before action 41. Only IDs 1–12 in Loc Lac succeed.
  The HUD calls membership and friend checks at `80324AAC` and `80324AC8`.
* Typed searches at `80443034` and `80443060` use r4. Gate at `80443088`
  uses r3. Success returns 1 and writes byte 1. `804430AC` polls and
  `804430C0` releases input. Both copies use r3 for a zero word count.
  `80445704` passes the shared result byte in r6 for send. `80445728`
  polls it and `80445764` unlocks input on failure. The filter leaves
  the draft in r4 untouched. Background status calls use r3, with
  absent output pointers ignored.
* `80440738` branches to `80441668`, which selects `network`. Its poll
  wrapper clears `system_w + 865` on completion. The adjacent unmodified
  wrappers at `80440680` and `804406E8` select the `data00` series
  and `system` respectively. Save behavior still needs a clean reload.

## Quest dispatch

All five tests compare the unsigned difference from entry plus four
against the width. The three sliding differences remain `−635C`, `−553C`
and `−1414`. Other callers read controller state 7 normally.

| Function | Entry to exclusive end | Width | Observed static return addresses |
| --- | --- | --- | --- |
| Pickup | 8027AFEC–8027B120 | 130 | 8027B03C |
| Finish | 803A9ECC–803A9F8C | BC | 803A9F40 |
| Main | 803B0228–803B0D38 | B0C | 803B0388, 803B0408, 803B0794, 803B07E4, 803B08F0 |
| Special | 803B5764–803B591C | 1B4 | 803B5818, 803B58C8 |
| Supply drop | 803B6B78–803B6E50 | 2D4 | 803B6C48, 803B6CC0, 803B6D8C, 803B6DE0 |

## Output SHA-256

| File | SHA-256 |
| --- | --- |
| RMHP08-LocLac-Solo-v9.txt | `c0e04996b82cb065cecf629f22ae027e7ec82c2c009e674640153bffd09f3241` |
| RMHP08.ini | `4cfbb9d82cf7dfe6445e6345f56b24d43344db8b379f039382a9b23cd9252015` |
| RMHE08-LocLac-Solo-v9.txt | `76893d3b0142be1424582eb04495a6f8bcec105c65cef5ddb06d29a81184eb0d` |
| RMHE08.ini | `a6665610c7f3041f9df8666f065bf5713ef2a6669df01912ecc0e7eb37606485` |

PAL uses 400 pairs and the full 3,200-byte list budget. US remains at
399 pairs and 3,192 bytes. Both counts include guards, padding and resets.
All required rows are mapped. Gameplay, timing, actual I/O and save
persistence remain unverified.

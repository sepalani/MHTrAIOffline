> [!CAUTION]
> **USE IT AT YOUR OWN RISK.** 
>  
> This is a proof of concept, while I tested it on both Dolphin and real hardware,
> it might still have bugs!

# MHTrAIOffline · Loc Lac Solo v9

Play ordinary City quests solo in *Monster Hunter Tri*. Choose **City**
to enter the Loc Lac Tavern without a server. **Village** works as usual.

[How it came together](WRITEUP.MD) · [Dolphin](#install-in-dolphin) ·
[Wii](#try-on-wii-with-riivolution) · [Testing](DEBUG.MD) · [Changelog](CHANGELOG.MD)

## Choose your disc

**Experimental. Back up your save first.** Autosaves still work.
Use only the code for your game ID, **disc 0, revision 0**. The TXT and
INI files contain the same code. Pick one format.

| Region | Game ID | Paste into Dolphin | Disabled INI fragment |
| --- | --- | --- | --- |
| North America | `RMHE08` | [399 lines](out/RMHE08-LocLac-Solo-v9.txt) | [RMHE08.ini](out/RMHE08.ini) |
| PAL | `RMHP08` | [400 lines](out/RMHP08-LocLac-Solo-v9.txt) | [RMHP08.ini](out/RMHP08.ini) |
| Japan | `RMHJ08` | [399 lines](out/RMHJ08-LocLac-Solo-v9.txt) | [RMHJ08.ini](out/RMHJ08.ini) |

All three builds passed the automated tests. Only PAL and Japan were
checked against matching game executables. Full playthroughs in Dolphin
and on Wii remain unverified.

## Install in Dolphin

1. Stop emulation. Use a clean game image and an isolated save copy.
   Disable other cheats, server patches and earlier Loc Lac codes.
2. Enable cheats in Dolphin. Right-click **Monster Hunter Tri** and
   open **Properties → Gecko Codes**.
3. Add **Loc Lac Solo v9**. Paste every line of the matching TXT above,
   save it and enable only this entry.
4. Start from the title screen and load your hunter normally. Avoid
   loading a save state, which can restore older code. See the [testing guide](DEBUG.MD) for your disc.

**Optional INI installation.** Instead of step 3, merge the matching
entry under `[Gecko]` in `GameSettings/RMHJ08.ini`, `GameSettings/RMHP08.ini` or
`GameSettings/RMHE08.ini` in your Dolphin user folder. Keep existing
settings. The supplied fragment ships disabled. Enable it in Dolphin
and use only one installation method.

## Try on Wii with Riivolution

Back up your save. Extract the `riivolution` folder from the
[SD card ZIP](out/LocLac-Solo-v9-Riivolution.zip) to the card root.
Disable other patches, insert the matching retail disc and open Riivolution.
Set **Loc Lac Solo v9** to **SD copy**, launch and choose **City**.
The **Wii save** choice uses your live save, including autosaves.

Read the [hardware guide](RIIVOLUTION.txt) for disc hashes and save details.
The XMLs filter by disc identity and apply the
Gecko payload once at launch. The three additional instruction checks in
Gecko do not carry over.

## Rebuild

All three regions share [loclac.ppc](src/loclac.ppc). The
[US](src/RMHE08.json), [PAL](src/RMHP08.json) and [Japanese](src/RMHJ08.json)
profiles tell the builder where each disc stores its code and data.

Run from the repository root with Python 3 or 2.7. No game files or
extra Python packages are needed.

```sh
python src/release.py
```

This rebuilds all six Dolphin files, the three [Riivolution XMLs](out/riivolution/)
and the SD card ZIP in [out/](out/). To check an existing release without
overwriting it, run these commands **before** rebuilding.

```sh
python src/release.py --check
python src/test_patch.py
```

The first command compares the files and ZIP contents with a fresh build.
The second runs the patch instructions with simulated calls to the game.

To build one region and verify your own matching executable, use its
game ID and path. Omit `--check /path/to/main.dol` for a source-only build.
The single-region builder defaults to RMHE08.

```sh
python src/build.py --target RMHP08 --check /path/to/main.dol --out out
```

See the [US checks](DEBUG.MD#build-and-test), [PAL port record](PAL.MD)
and [Japanese port record](JP.MD) for hashes and independent assembly checks.

## References

The project draws on InusualZ’s **mhtri-decomp**, sepalani’s **MH3SP**,
the **Gecko code type documentation** and the **Dolphin Emulator** project.

<details>
<summary>Source files, protocol handlers and emulator documentation</summary>

- [Word table offsets](https://github.com/InusualZ/mhtri-decomp/blob/main/src/Network/NetworkWiiMediator.h#L142-L144) and [text filtering and its two wrappers](https://github.com/InusualZ/mhtri-decomp/blob/main/src/Network/NetworkWiiMediator.cpp#L1266-L1522)
- [Compose Message input and send states](https://github.com/InusualZ/mhtri-decomp/blob/main/src/menu/menu_plsearch.cpp#L2307-L2398) and [message submission](https://github.com/InusualZ/mhtri-decomp/blob/main/src/Network/net_session_close.cpp#L2334-L2346)
- [Online submenu page numbers](https://github.com/InusualZ/mhtri-decomp/blob/main/src/menu/menu_item.cpp#L531-L540) and [menu return handling](https://github.com/InusualZ/mhtri-decomp/blob/main/src/menu/menu_item.cpp#L1342-L1359)
- [Player Search state transitions](https://github.com/InusualZ/mhtri-decomp/blob/main/src/menu/menu_plsearch.cpp#L2873-L3067) and [empty notice](https://github.com/InusualZ/mhtri-decomp/blob/main/src/menu/menu_plsearch.cpp#L3379-L3395)
- [Search requests](https://github.com/InusualZ/mhtri-decomp/blob/main/src/Network/network_pat_control.cpp#L7017-L7085), [list copy](https://github.com/InusualZ/mhtri-decomp/blob/main/src/Network/network_pat_control.cpp#L7121-L7148) and [list structure](https://github.com/InusualZ/mhtri-decomp/blob/main/src/Network/network_pat_control.h#L425-L438)
- [City HUD conditions](https://github.com/InusualZ/mhtri-decomp/blob/main/src/hud/move_work_update.cpp#L201-L240) and [seated button sprites](https://github.com/InusualZ/mhtri-decomp/blob/main/src/hud/fn_80324F7C.c#L82-L122)
- [Reset flag setter](https://github.com/InusualZ/mhtri-decomp/blob/main/src/pad_connect.cpp#L206-L214), [network frame](https://github.com/InusualZ/mhtri-decomp/blob/main/src/Network/network_pat_control.cpp#L3378-L3392) and [area changes](https://github.com/InusualZ/mhtri-decomp/blob/main/src/menu/multi_result.cpp#L565-L622)
- [Network phase query](https://github.com/InusualZ/mhtri-decomp/blob/main/src/Network/network_pat_control.cpp#L5923-L5938), [game frame counter](https://github.com/InusualZ/mhtri-decomp/blob/main/src/main.cpp#L929-L939) and [clock updates](https://github.com/InusualZ/mhtri-decomp/blob/main/src/lobby/lb_menu_pos_tbl.cpp#L97-L162)
- [Objective completion and confirmation](https://github.com/InusualZ/mhtri-decomp/blob/main/src/lobby/lb_quest_screen.cpp#L1407-L1492)
- [Kill target countdown](https://github.com/InusualZ/mhtri-decomp/blob/main/src/quest/quest_entry.cpp#L6466-L6516) and [quest goal and result transitions](https://github.com/InusualZ/mhtri-decomp/blob/main/src/quest/quest_entry.cpp#L3190-L3679)
- [Objective packet](https://github.com/InusualZ/mhtri-decomp/blob/main/src/lobby/lb_companion_ui.cpp#L907-L948) and [result packet](https://github.com/InusualZ/mhtri-decomp/blob/main/src/lobby/lb_companion_ui.cpp#L1012-L1106)
- [Quest record fields](https://github.com/InusualZ/mhtri-decomp/blob/main/src/quest/quest_types.h#L776-L837) and [return mode selection](https://github.com/InusualZ/mhtri-decomp/blob/main/src/Pl/pl_motion.cpp#L1774-L1810)
- [Claim and input handling](https://github.com/InusualZ/mhtri-decomp/blob/main/src/Pl/pl_act.cpp#L7626-L7651) and [input timer](https://github.com/InusualZ/mhtri-decomp/blob/main/src/Pl/pl_act.cpp#L8072-L8156)
- [Supply request and response](https://github.com/InusualZ/mhtri-decomp/blob/main/src/lobby/lb_companion_ui.cpp#L598-L672) and [controller state query](https://github.com/InusualZ/mhtri-decomp/blob/main/src/Network/network_pat_control.cpp#L5359-L5362)
- [Scheduled supply drops](https://github.com/InusualZ/mhtri-decomp/blob/main/src/quest/quest_entry.cpp#L6663-L6738) and [Supply Box frame update](https://github.com/InusualZ/mhtri-decomp/blob/main/src/hud/cockpit_quest.cpp#L1036-L1095)
- [Lobby HUD](https://github.com/InusualZ/mhtri-decomp/blob/main/src/hud/lobby_hud.cpp) and [network ID comparison](https://github.com/InusualZ/mhtri-decomp/blob/main/src/Network/NetworkUniqueId.cpp)
- [Seat identifiers](https://github.com/InusualZ/mhtri-decomp/blob/main/src/lobby/lb_menu_scratch.cpp), [bench actions](https://github.com/InusualZ/mhtri-decomp/blob/main/src/lobby/lb_npc.cpp) and [kitchen menu](https://github.com/InusualZ/mhtri-decomp/blob/main/src/lobby/lb_quest_ui.cpp)
- [City clock initialization and update](https://github.com/InusualZ/mhtri-decomp/blob/4b5b997f812183a23fd738d956caf3387c155106/src/lobby/lb_menu_pos_tbl.cpp) and [schedule fields](https://github.com/InusualZ/mhtri-decomp/blob/4b5b997f812183a23fd738d956caf3387c155106/src/Network/network_pat_control.h)
- [US symbol map and function sizes](https://github.com/InusualZ/mhtri-decomp/blob/4b5b997f812183a23fd738d956caf3387c155106/config/RMHE08/symbols.txt)
- [Mode dispatcher](https://github.com/InusualZ/mhtri-decomp/blob/4b5b997f812183a23fd738d956caf3387c155106/src/mh3_pad.cpp) and [lobby flow](https://github.com/InusualZ/mhtri-decomp/blob/4b5b997f812183a23fd738d956caf3387c155106/src/menu/multi_result.cpp)
- [Town setup](https://github.com/InusualZ/mhtri-decomp/blob/4b5b997f812183a23fd738d956caf3387c155106/src/lobby/lb_pane_ui.cpp), [lobby frames](https://github.com/InusualZ/mhtri-decomp/blob/4b5b997f812183a23fd738d956caf3387c155106/src/lobby/lb_npc.cpp) and [quest transitions](https://github.com/InusualZ/mhtri-decomp/blob/4b5b997f812183a23fd738d956caf3387c155106/src/Pl/pl_motion.cpp)
- [Player start and model readiness](https://github.com/InusualZ/mhtri-decomp/blob/4b5b997f812183a23fd738d956caf3387c155106/src/Pl/player_control.cpp) and [loading captions](https://github.com/InusualZ/mhtri-decomp/blob/4b5b997f812183a23fd738d956caf3387c155106/src/ef/system_core.cpp)
- [Client network controller](https://github.com/InusualZ/mhtri-decomp/blob/4b5b997f812183a23fd738d956caf3387c155106/src/Network/network_pat_control.cpp) and [session callbacks](https://github.com/InusualZ/mhtri-decomp/blob/4b5b997f812183a23fd738d956caf3387c155106/src/Network/net_session_close.cpp)
- [MH3SP PAT handlers](https://github.com/sepalani/MH3SP/blob/779746cda7d34005f73335ea420e2e8395389a3d/mh/pat.py)
- [Gecko formats](https://wiigeckocodes.github.io/codetypedocumentation.html) and [Dolphin's Gecko installer](https://github.com/dolphin-emu/dolphin/blob/master/Source/Core/Core/GeckoCode.cpp)

</details>

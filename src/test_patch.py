"""Small big-endian PPC harness for the exact Gecko output.

This is not Dolphin. Only patch instructions run. Calls to the unmodified
game are modeled narrowly so the external assumptions are explicit.
"""
from __future__ import print_function

import hashlib
import os
import struct
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

import build
import riivolution
from targets import JP, PAL, REGIONS, US, Target, read_json


def select_region():
    # type: () -> str
    """Run each model in a separate interpreter to isolate its globals."""
    if __name__ != '__main__':
        return US
    if '--target' in sys.argv:
        index = sys.argv.index('--target')
        del sys.argv[index]
        return sys.argv.pop(index)
    results = []
    for region in REGIONS:
        command = [sys.executable, '-B', __file__, '--target', region]
        results.append(subprocess.call(command + sys.argv[1:]))
    sys.exit(max(results))


TARGET = Target(select_region())
JAPAN = TARGET.region == JP
ADDRESSES = read_json('test_jp' if JAPAN else 'test_addresses')
# Expected offsets from retail callers, independent of the builder.
DIALOG = 0xBFF0 if JAPAN else 0xC144
DOWNLOADS = 0xD9E0 if JAPAN else 0xC3C4
PHASES = 0x8A40 if JAPAN else 0x82C4
LOADING_MODE = 0x9C if JAPAN else 0xA6
LOADING_TEXT = LOADING_MODE + 1
PEER_COUNT = 0x62E4 if JAPAN else 0x62E8
LOBBY_SIZE = 0x2E90 if JAPAN else 0x2EB8
HUNTER_ID = 0x1CE8 if JAPAN else 0x16B0
HUNTER_NAME = 0x1CF3 if JAPAN else 0x16BB
OWNER = 0x1E4 if JAPAN else 0x22C
REQUEST = 0xBDD8 if JAPAN else 0xBF2C
INVITE = 0xBF68 if JAPAN else 0xC0BC
RESULT_PTR = 0xC13C if JAPAN else 0xC47C
CLOSING = 0xBFFF if JAPAN else 0xC153


def va(reference):
    # type: (int) -> int
    """Independent correspondence table for the modeled retail callers."""
    if TARGET.region == US:
        return reference
    return int(ADDRESSES['%08X' % reference], 16)


MASK = 0xFFFFFFFF
STACK = 0x81700000
TASK = 0x81500000
USER = 0x81400000
PLAYER = 0x81300000
PARAMS = 0x81200000
OUT = 0x81100000
CTRL = va(0x806D3790)
PROFILE = va(0x806DFC68)
SYSTEM = va(0x806585E0)
RESET_BLOCK = SYSTEM + 0x20
CYCLE = 90000
LOBBY = va(0x806AAB44)
STATE = va(0x806BF530)
SEARCH_RESULT = STATE + (0x1CCD if JAPAN else 0x1695)
SEARCH_LIST = STATE + (0xB48 if JAPAN else 0x488)
SEARCH_PAGES = {19: 'submitTextSelect', 20: 'submitIdSelect',
                21: 'startLayerRefresh'}
MAIL_ID = PARAMS + 0x14
MAIL_BODY = PARAMS + 0x1F
MAIL_RESULT = STATE + (0x1CCD if JAPAN else 0x1695)
TEXT_FILTER = va(0x804155D4)
FILTER_TABLE_READ = va(0x80415698)
CARD = va(0x806BE340)
RETURN = 0x81600000
LOADING = va(0x80695320)
CAPTION = va(0x803767F8)
POLL_CALLER = {US: 0x803A1D98, PAL: 0x803A1DFC, JP: 0x802C9F80}[TARGET.region]
FRAME_COUNTER = va(0x80794868)
CLOCK = va(0x806AAA88)
PERIOD = va(0x806DBD70)
PHASE_GET = va(0x8042EF78)
CLOCK_SYNC = va(0x8021F020)
CTRL_SLOT = va(0x80794CF8)
QUEST = va(0x806C5858)
QUEST_PTR = va(0x80794C40)
MOVE = 0x81002000
ELEMENT = QUEST + 0x94
CONFIRMED = QUEST + 0x2D8
ORDER = QUEST + 0x309
ENTRY = QUEST + 0x6A3A
TIME_LEFT = QUEST + 0x24
STEP = QUEST + 0x2C
END_KIND = MOVE + 0xFA
SUPPLY = QUEST + 0x5E2
TAKEN = QUEST + 0x684
PICKUP = (va(0x8027AF88), va(0x8027B0BC))
FINISH = (va(0x803A9E68), va(0x803A9F28))
MAIN = (va(0x803B01C4), va(0x803B0CD4))
SPECIAL = (va(0x803B5700), va(0x803B58B8))
DROP = (va(0x803B6B14), va(0x803B6DEC))
LOCAL_ROUTINES = (PICKUP, FINISH, MAIN, SPECIAL, DROP)
STATE_QUERY = va(0x8042CB9C)
JP_OTHER_LRS = tuple(int(v, 16) for v in ADDRESSES.get('other_lrs', []))


class ClockStalled(ArithmeticError):
    """A floating-point subtraction failed to reduce the schedule depth."""


def single(value):
    # type: (float) -> float
    return struct.unpack('>f', struct.pack('>f', value))[0]


def sx(n, bits):
    # type: (int, int) -> int
    sign = 1 << (bits - 1)
    return (n & (sign - 1)) - (n & sign)


def install(source, ram):
    # type: (str, dict) -> dict
    """Decode 20, 22, 04, 06 and E0 as big-endian Gecko pairs."""
    rows = iter([int(x, 16) for x in line.split()]
                for line in source.splitlines())
    live, code = True, {}
    for header, word in rows:
        kind = header >> 24
        address = 0x80000000 | (header & 0xFFFFFF)
        if kind == 0xE0:
            assert word == 0x80008000
            live = True
        elif kind == 0x20:
            live = live and ram.get(address) == word
        elif kind == 0x22:
            live = live and ram.get(address) != word
        elif kind == 4:
            if live:
                code[address] = word
        elif kind == 6:
            assert word > 4 and word % 4 == 0
            for i in range(0, word, 8):
                x, y = next(rows)
                assert i + 4 < word or y == 0
                if live:
                    code[address + i] = x
                    if i + 4 < word:
                        code[address + i + 4] = y
        else:
            raise AssertionError('Unknown code %08X' % header)
    assert live
    return code


class Cpu(object):
    """Decoder with a sparse guest memory and stubs for retail calls."""

    def __init__(self):
        # type: () -> None
        self.names, writes = build.build(TARGET)
        self.code = install(build.gecko(writes, TARGET), dict(TARGET.guards))
        self.mem = {}  # type: dict
        self.calls = []  # type: list
        self.reg = [0] * 32
        self.reg[1] = STACK
        if JAPAN:
            self.reg[13] = 0x808A4880
        self.lr = RETURN
        self.fpr = [float('nan')] * 32
        self.player = PLAYER
        self.files_busy = False
        self.model_ready = True
        self.profile_ready = True
        self.audio = []  # type: list
        self.stage_map = -1
        self.setup_player()
        self.put(USER + 3, b'Gale\0')

    def setup_player(self):
        # type: () -> None
        self.store(self.player, 1)
        self.store(self.player + 0x13C, 0x81305000, 4)

    def read(self, address, size=1):
        # type: (int, int) -> int
        return sum(self.mem.get(address + i, 0) << (8 * (size - i - 1))
                   for i in range(size))

    def store(self, address, value, size=1):
        # type: (int, int, int) -> None
        if not 0x80000000 <= address < 0x81800000:
            raise AssertionError('Invalid store at %08X' % address)
        for i in range(size):
            self.mem[address + i] = (value >> (8 * (size - 1 - i))) & 255

    def put(self, address, data):
        # type: (int, bytes) -> None
        for i, n in enumerate(bytearray(data)):
            self.store(address + i, n)

    def load_float(self, address):
        # type: (int) -> float
        raw = struct.pack('>I', self.read(address, 4))
        return struct.unpack('>f', raw)[0]

    def schedule_step(self):
        # type: () -> None
        """Model the clock math at 8021F0DC, including the second tick."""
        now = self.read(FRAME_COUNTER, 4)
        stamp = self.read(CLOCK + 4, 4)
        depth = self.load_float(CLOCK + 0x34)
        previous = self.read(CLOCK + 0x38, 4)
        self.run('getSchedulePhase')
        phase = self.fpr[1]
        self.put(CLOCK + 0x30, struct.pack('>f', phase))
        if self.read(CLOCK, 4) == 0:
            depth = phase
            self.store(CLOCK, 1, 4)
            self.store(CLOCK + 4, now, 4)
        elif now > stamp:
            self.store(CLOCK + 4, now, 4)
            elapsed = single(float(now - stamp))
            step = self.load_float(CLOCK + 0x18)
            # Positive elapsed divided by +0 on the target gives +infinity.
            delta = single(elapsed / step) if step else float('inf')
            depth = single(depth + delta)
            while depth > 1.0:
                reduced = single(depth - 1.0)
                if reduced == depth:
                    self.put(CLOCK + 0x34, struct.pack('>f', depth))
                    raise ClockStalled('Schedule wrap never progresses')
                depth = reduced
            depth = max(phase, depth)
        selected = int(phase >= 0.5)
        self.store(CLOCK + 0x38, selected, 4)
        if previous != selected:
            self.store(CLOCK + 0x3C, 1, 4)
        self.put(CLOCK + 0x34, struct.pack('>f', depth))
        self.store(FRAME_COUNTER, (now + 1) & MASK, 4)

    def external(self, pc):
        # type: (int) -> None
        r = self.reg
        dest, src, count = r[3:6]
        self.calls.append(pc)
        result = 0
        if pc != CLOCK_SYNC:
            self.fpr[1] = float('nan')
        if pc == va(0x80428CAC):  # initWorkRecord
            self.store(va(0x80794CF8), CTRL, 4)
            self.store(CTRL + 0x168, PROFILE, 4)
            self.store(CTRL + 0x170, -1, 4)
            self.store(STATE, 0, 4)
        elif pc == va(0x804292B4):  # allocateDialogRecord
            self.store(CTRL + DIALOG, 0x81000000, 4)
        elif pc == va(0x8004D120):
            result = USER
        elif pc == PHASE_GET:
            # For comparison with the unmodified, disconnected query.
            self.fpr[1] = 0.0
        elif pc == CLOCK_SYNC:
            # syncItemListClock(u32 stamp, u32 count, f32 depth)
            assert 0.0 <= self.fpr[1] <= 1.0
            self.store(CLOCK + 0x14, src, 4)
            self.put(CLOCK + 0x18, struct.pack('>f', 30.0 * src))
            self.put(CLOCK + 0x30, struct.pack('>f', self.fpr[1]))
            self.put(CLOCK + 0x34, struct.pack('>f', self.fpr[1]))
            self.store(FRAME_COUNTER, dest, 4)
            self.store(CLOCK + 4, dest, 4)
            self.store(CLOCK + 0x38, int(self.fpr[1] >= 0.5), 4)
            self.store(CLOCK + 0x3C, 0, 4)
            self.store(CLOCK, 0, 4)
        elif pc in (va(0x800E3D40), va(0x80055054), va(0x80055204),
                    va(0x80054E04), va(0x800F22A8), va(0x80376978),
                    va(0x8042EBE8)):
            pass
        elif pc == va(0x800CEA34):  # file_loading_ck
            assert dest == src == 0
            result = int(self.files_busy)
        elif pc == va(0x800E4CA0):
            self.audio.append((dest, src))
        elif pc == va(0x800CF394):
            assert dest == 0
        elif pc == va(0x80040DE8):
            self.stage_map = dest
        elif pc == va(0x800D0F14):
            self.store(LOADING, dest)
            self.store(LOADING + LOADING_MODE, src)
            self.store(LOADING + LOADING_TEXT, 0)
        elif pc == va(0x800D0FCC):
            assert dest == CAPTION
            assert self.read(dest + 12) == 0
            for i in range(13):
                self.store(LOADING + LOADING_TEXT + i, self.read(dest + i))
        elif pc == va(0x80268308):  # pl_net_slot_ready_ck
            assert dest == self.player and self.read(dest) == 1
            assert self.read(dest + 0x13C, 4)
            result = int(self.model_ready)
        elif pc == va(0x800CFA90):
            assert dest == 2
            result = self.player
        elif pc == va(0x8004A5AC):
            assert dest == CARD + 0x24
            if self.profile_ready:
                self.store(dest + 0xF2, 17)
                result = 1
        elif pc == va(0x8042E3B0):
            self.store(dest, self.read(CTRL + PEER_COUNT, 4), 4)
            for i in range(0xB40 if JAPAN else 0x480):
                self.store(dest + 4 + i, self.read(CTRL + 0x7488 + i))
        elif pc == va(0x80433518):  # onSessionJoined
            assert self.read(src, 4) == self.read(src + 4, 4) == 0
            assert self.read(CTRL + 0x168, 4) == PROFILE
            self.store(CTRL + 0x6A, 0)
            self.store(CTRL + 0x170, 0, 4)
            self.store(CTRL + 0x40, 1)
            self.store(CTRL + 0x44, 1, 4)
            self.store(PROFILE + 0x90, 1, 4)
            self.store(PROFILE + 0x94, 0)
            self.store(CTRL + PHASES - 7, 1)
            self.store(CTRL + 0x17, 0x1D)
        elif pc == va(0x80434908):
            result = int(self.read(CTRL + 0x170, 4) != MASK)
        elif pc == va(0x80338A84):
            self.put(va(0x80794B90), b'\0' * 16)
        elif not JAPAN and pc == va(0x80338C0C):
            self.store(va(0x80794B90) + src, 1 << dest)
        elif not JAPAN and pc == va(0x80338C34):
            self.store(va(0x80794B98) + src, 1)
        elif pc in (va(0x80004000), va(0x8045F614), va(0x80004350)):
            assert count <= LOBBY_SIZE
            fill = False
            for i in range(count):
                value = self.read(src + i)
                if pc == va(0x8045F614):
                    fill = fill or value == 0
                    value = 0 if fill else value
                if pc == va(0x80004350):
                    value = src & 255
                self.store(dest + i, value)
            result = dest
        else:
            raise AssertionError('Unexpected game call %08X' % pc)
        for index in [0] + list(range(3, 13)):
            r[index] = 0xDEAD0000 + index
        r[3] = result

    def run(self, name, args=(), caller=RETURN):
        # type: (str, tuple, int) -> int
        pc = self.names[name]
        r = self.reg
        r[3:3 + len(args)] = args
        self.lr, compare = caller, 0
        for _ in range(1000):
            if pc == caller:
                assert r[1] == STACK
                return r[3]
            if pc not in self.code:
                self.external(pc)
                pc = self.lr
                continue
            word = self.code[pc]
            op = word >> 26
            d, a, b = [(word >> n) & 31 for n in (21, 16, 11)]
            imm = sx(word, 16)
            base = r[a] if a else 0
            nxt = pc + 4
            if word == 0x4E800020:
                nxt = self.lr
            elif op == 18:
                assert not word & 2
                if word & 1:
                    self.lr = nxt
                nxt = pc + sx(word & ~3, 26)
            elif op == 16:
                decision = {0x4182: compare == 0, 0x4082: compare != 0,
                            0x4180: compare < 0, 0x4080: compare >= 0}
                if decision[word >> 16]:
                    nxt = pc + imm
            elif op in (14, 15):
                r[d] = (base + (imm << (16 if op == 15 else 0))) & MASK
            elif op == 24:
                r[a] = r[d] | (word & 65535)
            elif op == 10:
                compare = r[a] - (word & 65535)
            elif op == 11:
                compare = sx(r[a], 32) - imm
            elif op == 31:
                sub = (word >> 1) & 1023
                if sub == 339:
                    self.reg[d] = self.lr
                elif sub == 467:
                    self.lr = self.reg[d]
                elif sub == 32:
                    compare = r[a] - r[b]
                elif sub == 40:
                    r[d] = (r[b] - r[a]) & MASK
                elif sub == 215:
                    self.store((base + r[b]) & MASK, r[d])
                elif sub == 444:
                    r[a] = r[d] | r[b]
                elif sub == 459:
                    r[d] = r[a] // r[b]
                elif sub == 235:
                    r[d] = (r[a] * r[b]) & MASK
                elif sub == 104:
                    r[d] = -r[a] & MASK
                else:
                    raise AssertionError('Bad opcode %08X' % word)
            elif op == 48:
                address = (base + imm) & MASK
                assert address % 4 == 0 and STACK - 64 <= address < STACK
                self.fpr[d] = self.load_float(address)
            elif op == 59:
                x, y = self.fpr[a], self.fpr[b]
                sub = (word >> 1) & 31
                if sub == 20:
                    self.fpr[d] = single(x - y)
                elif sub == 18:
                    self.fpr[d] = single(x / y)
                else:
                    raise AssertionError('Bad float opcode %08X' % word)
            elif op in (32, 34, 40):
                size = {32: 4, 34: 1, 40: 2}[op]
                address = (base + imm) & MASK
                if not 0x80000000 <= address <= 0x81800000 - size:
                    raise AssertionError('Invalid load at %08X' % address)
                r[d] = self.read(address, size)
            elif op in (36, 37, 38, 44):
                size = {36: 4, 37: 4, 38: 1, 44: 2}[op]
                self.store(base + imm, r[d], size)
                if op == 37:
                    r[a] = base + imm
            else:
                raise AssertionError('Bad opcode %08X' % word)
            pc = nxt
        raise AssertionError('Runaway branch in ' + name)


class PatchTests(unittest.TestCase):
    def setUp(self):
        # type: () -> None
        self.cpu = Cpu()
        self.run_ppc = self.cpu.run
        self.read = self.cpu.read

    def select_city(self):
        # type: () -> None
        self.cpu.store(SYSTEM + 0x7D3, 1)
        self.cpu.store(SYSTEM + 0x7D4, 1)
        self.run_ppc('initNetworkPatControl')
        self.run_ppc('game_mode_sub_state_set1', (TASK,))
        self.assertEqual(self.read(TASK + 9), 1)
        self.assertEqual(self.read(SYSTEM + 0x7D4, 2), 0)
        self.assertEqual(self.read(SYSTEM + 0x86B), 0)
        self.assertEqual(self.read(CTRL + DIALOG, 4), 0x81000000)
        self.assertEqual(self.read(CTRL + 0x10), 3)
        self.assertEqual(self.read(CTRL + DOWNLOADS, 40), (1 << 320) - 1)
        self.assertEqual(self.read(CTRL, 16), 0)
        self.assertEqual(self.read(CTRL + PHASES, 4), 0x02020002)

    def stage(self):
        # type: () -> str
        return chr(self.read(CAPTION + 11))

    def boot(self):
        # type: () -> None
        self.assertEqual(self.read(TASK + 9), 1)
        self.run_ppc('lobby_flow_boot_step', (TASK,))

    def finish_setup(self):
        # type: () -> None
        self.assertEqual(self.cpu.stage_map, 21)
        self.assertEqual(self.read(TASK + 9, 3), 0x020000)
        self.assertEqual(self.read(TASK + 0x14), 1)
        self.assertEqual(self.read(SYSTEM + 0x7D5, 2), 0)
        self.assertEqual(self.read(SYSTEM + 0x8B1), 1)
        self.assertEqual(self.stage(), 'A')
        # Model native scene setup and the final sound setup hold.
        self.cpu.store(LOBBY + 1, self.cpu.stage_map)
        self.cpu.store(LOBBY + 2, 2 if self.read(TASK + 0x14) == 1 else 0)
        self.cpu.store(STATE, 0, 4)
        self.cpu.store(LOBBY + 0x12C, 1)
        self.cpu.store(LOBBY + 0x172, 10, 2)
        self.cpu.store(TASK + 10, 1)
        self.cpu.store(LOADING + LOADING_TEXT, 0)

    def enter(self):
        # type: () -> None
        self.select_city()
        for _ in range(4):
            self.boot()
        self.finish_setup()

    def lobby_frame(self):
        # type: () -> bool
        """Main step 1 wait checks, player hold and end-of-frame clock."""
        self.assertEqual(self.read(TASK + 9, 2), 0x0201)
        poll = self.run_ppc('isServerSelectSubState', (), POLL_CALLER)
        self.assertEqual(poll, 0)
        held = self.read(LOBBY + 0x12C) == 1
        active = self.read(STATE + 3) == 1
        if held or not active:
            self.cpu.store(LOADING, 1)
            self.cpu.store(LOADING + LOADING_MODE, 3)
        elif self.read(TASK + 11) == 0:
            self.cpu.store(LOADING, 0)
            self.cpu.store(LOADING + LOADING_TEXT, 0)
            self.cpu.store(TASK + 11, 1)
        if self.cpu.player and not self.cpu.model_ready:
            self.cpu.store(LOBBY + 0x12C, 1)
        self.cpu.schedule_step()
        return self.read(LOADING) == 0

    def post(self, quest_id=11001):
        # type: (int) -> None
        self.cpu.store(PARAMS, quest_id, 2)
        self.cpu.put(PARAMS + 8, b'test\0')
        self.assertEqual(self.run_ppc('requestSessionJoin', (PARAMS,)), 1)
        self.assertEqual(self.run_ppc('getSessionJoinResult'), 1)
        self.assertEqual(self.run_ppc('getSelectedQuestId'), quest_id)
        self.assertEqual(self.run_ppc('isProfileUnselected'), 0)
        self.assertEqual(self.run_ppc('hasJoinedServer'), 1)
        self.assertEqual(self.read(PROFILE + 0x198, 4), 0x74657374)
        self.assertEqual(self.run_ppc('refreshAllProfiles'), PROFILE)

    def test_disc_install_and_reload(self):
        # type: () -> None
        target = TARGET
        lines = build.gecko(build.build(target)[1], target)
        ram = dict(target.guards)
        for other in REGIONS:
            if other != target.region:
                memory = dict(Target(other).guards)
                self.assertEqual(install(lines, memory), {})
        for mask in (1, 0x100, 0x10000):
            bad = ram.copy()
            bad[0x80000004] ^= mask
            self.assertEqual(install(lines, bad), {})
        first = install(lines, ram)
        sizes = {US: (671, 399), PAL: (673, 400), JP: (675, 399)}
        words, rows = sizes[target.region]
        self.assertEqual(len(first), words)
        if JAPAN:
            self.assertEqual(first[0x802C984C], 0x480CE65C)
            self.assertEqual(first[0x803F7A7C], 0x4BF9E028)
            self.assertEqual(first[0x8039BA94], 0x4BFFC3A4)
            self.assertEqual(first[0x8039E26C], 0x4BED313C)
        if target.region == PAL:
            self.assertEqual(first[0x803A16E4], 0x480AC6EC)
            self.assertEqual(first[0x80415A68], 0x48011CC0)
            self.assertEqual(first[0x8045169C], 0x4BFFC6C4)
            self.assertEqual(first[0x80453AAC], 0x4BF22554)
        clean = ram.copy()
        ram.update(first)
        self.assertEqual(install(lines, ram), {})
        self.assertEqual(install(lines, clean), first)
        self.assertEqual(lines.splitlines()[-2], '%08X %08X' % (
            target.marker - 0x80000000 + 0x04000000, first[target.marker]))
        self.assertEqual(len(lines.splitlines()), rows)
        for start, end in target.protected:
            self.assertFalse(any(start <= pc < end for pc in first))

    def test_artifact_bytes(self):
        # type: () -> None
        expected = {
            JP: ('d7e9d26c7c360b1f519beaae0077599d'
                 '2ee14450842b4f36f67bc6e6ced31634',
                 '54eb039863453b970e4c6a39ee6f9eef'
                 'acb2299d5e238f6fb1da012290e73fc9'),
            US: ('76893d3b0142be1424582eb04495a6f8'
                 'bcec105c65cef5ddb06d29a81184eb0d',
                 'a6665610c7f3041f9df8666f065bf571'
                 '3ef2a6669df01912ecc0e7eb37606485'),
            PAL: ('c0e04996b82cb065cecf629f22ae027e'
                  '7ec82c2c009e674640153bffd09f3241',
                  '4cfbb9d82cf7dfe6445e6345f56b24d4'
                  '3344db8b379f039382a9b23cd9252015')
        }
        lines = build.gecko(build.build(TARGET)[1], TARGET)
        files = build.artifacts(TARGET, lines)
        for name, digest in zip(sorted(files), expected[TARGET.region]):
            self.assertEqual(hashlib.sha256(files[name]).hexdigest(), digest)
        ini = files[TARGET.region + '.ini']
        self.assertEqual(ini.split(b'\n', 2)[2], lines.encode('ascii'))
        self.assertNotIn(b'Gecko_Enabled', ini)

    def test_invalid_operands_and_profiles(self):
        # type: () -> None
        self.assertRaises(ValueError, build.offset, 0x81000000)
        self.assertRaises(ValueError, build.offset, 0x80000002)
        for op, value in (('b', 2), ('bl', 1 << 25), ('beq', 32768)):
            self.assertRaises(ValueError, build.encode, 0, op,
                              [str(value)], {})
        target = Target(TARGET.region)
        del target.values['self_id']
        self.assertRaises(ValueError, build.build, target)
        target = Target(TARGET.region)
        target.caption = target.marker
        self.assertRaises(ValueError, target.validate)
        target = Target(TARGET.region)
        target.hooks['getNetworkLayerPat'] = (va(0x80041978), 4)
        self.assertRaises(ValueError, build.build, target)

    def test_real_call_lrs(self):
        # type: () -> None
        self.start_hunt()
        offsets = ((0x50,), (0x74,), (0x160, 0x1E0, 0x56C, 0x5BC, 0x6C8),
                   (0xB4, 0x164), (0xD0, 0x148, 0x214, 0x268))
        if JAPAN:
            offsets = ((0x50,), (0x70,), (0x158, 0x218, 0x5E4, 0x634, 0x73C),
                       (0xD4, 0x230), (0x110, 0x1A8, 0x270, 0x2E4))
        for bounds, sites, row in zip(LOCAL_ROUTINES, offsets, TARGET.callers):
            self.assertEqual(row[:2], bounds)
            self.assertEqual(row[2:], tuple(bounds[0] + n for n in sites))
            for lr in row[2:]:
                result = self.run_ppc('isServerSelectState', (), lr)
                self.assertEqual(result, 0)

    def test_interleaved_search_and_send(self):
        # type: () -> None
        self.enter()
        self.assertTrue(self.lobby_frame())
        for page in (19, 20, 21, 19):
            self.cpu.store(MAIL_RESULT - 1, 0xA5005A, 3)
            self.run_ppc('sendPeerMessage',
                         (MAIL_ID, MAIL_BODY, 0, MAIL_RESULT))
            self.assertEqual(self.read(MAIL_RESULT - 1, 3), 0xA5FF5A)
            self.assertEqual(self.submit_search(page), 1)
            self.assertEqual(self.read(MAIL_RESULT - 1, 3), 0xA5015A)

    def test_exact_gecko_reconstruction(self):
        # type: () -> None
        _, writes = build.build(TARGET)
        original = dict((addr + i * 4, word) for addr, words in writes
                        for i, word in enumerate(words))
        self.assertEqual(self.cpu.code, original)
        self.assertFalse(any(va(0x8021F2AC) <= pc < va(0x80220000)
                             for pc in original))
        self.assertNotIn(va(0x80041978), original)

    def test_riivolution_install(self):
        # type: () -> None
        game = TARGET.region
        root = ET.fromstring(riivolution.xml(TARGET, build.build(TARGET)[1]))
        self.assertEqual((root.tag, root.get('version')), ('wiidisc', '1'))
        identity = root.find('id')
        self.assertEqual(identity.attrib, dict(game=game[:3], developer='08',
                                               disc='0', version='0'))
        self.assertEqual([r.get('type') for r in identity], [game[3]])
        option = root.find('options/section/option')
        self.assertEqual(option.get('default'), '0')
        patches = {p.get('id'): p for p in root.findall('patch')}
        choices = {c.get('name'): [patches[p.get('id')] for p in c]
                   for c in option.findall('choice')}
        code, save = choices['SD copy']
        self.assertEqual(choices['Wii save'], [code])
        self.assertEqual(save.find('savegame').attrib,
                         dict(external='/LocLacSolo/v9/' + game, clone='true'))
        actual = {}
        for node in code:
            self.assertEqual(node.tag, 'memory')
            self.assertEqual(set(node.attrib), {'offset', 'value'})
            address = int(node.get('offset'), 0)
            value = node.get('value')
            self.assertEqual(len(value) % 8, 0)
            for i in range(0, len(value), 8):
                pc = address + i // 2
                self.assertNotIn(pc, actual)
                actual[pc] = int(value[i:i + 8], 16)
        self.assertEqual(int(code[-1].get('offset'), 0), TARGET.marker)
        self.assertEqual(actual, self.cpu.code)

    def test_guards(self):
        # type: () -> None
        _, writes = build.build(TARGET)
        for address, word in TARGET.guards:
            memory = dict(TARGET.guards)
            memory[address] = word ^ 1
            self.assertEqual(install(build.gecko(writes, TARGET), memory), {})

    def test_second_frame_and_account_write(self):
        # type: () -> None
        _, writes = build.build(TARGET)
        memory = dict(TARGET.guards)
        memory.update(self.cpu.code)
        self.assertEqual(install(build.gecko(writes, TARGET), memory), {})
        self.cpu.store(SYSTEM + 0x865, 1)
        self.run_ppc('startAccountLoad')
        self.assertEqual(self.run_ppc('pollAccountLoad'), 1)
        self.assertEqual(self.read(SYSTEM + 0x865), 0)
        self.assertEqual(self.cpu.calls, [])
        self.assertNotIn(va(0x804498C8), self.cpu.code)
        self.assertNotIn(va(0x804498CC), self.cpu.code)

    def test_wrong_dol(self):
        # type: () -> None
        self.assertRaises(ValueError, build.verify_dol,
                          os.path.abspath(__file__), build.build(TARGET)[1],
                          TARGET)

    def test_village_frame(self):
        # type: () -> None
        self.assertEqual(self.run_ppc('isNetCityMode'), 0)
        self.assertEqual(self.run_ppc('isLayerReady'), 0)
        self.assertEqual(self.run_ppc('isServerSelectSubState'), 0)
        self.assertEqual(self.run_ppc('getSelfName'), 0)
        self.assertEqual(self.read(CTRL + 0x10), 0)
        self.assertEqual(self.cpu.calls, [])

    def test_enter_from_city_menu(self):
        # type: () -> None
        self.select_city()
        self.cpu.store(STATE + LOBBY_SIZE - 1, 0xA1)
        self.cpu.store(STATE + LOBBY_SIZE, 0xA2)
        self.cpu.files_busy = True
        self.boot()
        self.assertEqual(self.read(STATE + LOBBY_SIZE - 1, 2), 0x00A2)
        self.assertEqual(self.stage(), 'F')
        self.assertEqual(self.read(LOADING + LOADING_TEXT, 12),
                         0x4C6F63204C61632076392D46)
        for _ in range(6):
            self.boot()
            self.assertEqual(self.read(TASK + 9, 3), 0x010100)
            self.assertEqual(self.cpu.stage_map, -1)
        self.assertEqual(self.cpu.audio, [])
        self.cpu.files_busy = False
        for expected in [2, 3, 0]:
            self.boot()
            self.assertEqual(self.read(TASK + 10), expected)
        self.assertEqual(self.cpu.audio, [(1, 90), (1, 1)])
        for address in (va(0x80055054), va(0x80055204), va(0x80054E04),
                        va(0x800F22A8)):
            self.assertEqual(self.cpu.calls.count(address), 1)
        self.finish_setup()
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.stage(), 'D')
        self.assertEqual(self.read(TASK + 11), 1)
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.stage(), 'X')

    def test_missing_clock_reproduces_second_frame_freeze(self):
        # type: () -> None
        self.enter()
        self.cpu.store(CLOCK + 0x18, 0, 4)
        self.cpu.store(FRAME_COUNTER, 0x6E4, 4)
        self.cpu.model_ready = False
        self.assertFalse(self.lobby_frame())
        self.assertEqual(self.stage(), 'M')
        self.assertRaises(ClockStalled, self.lobby_frame)
        self.assertEqual(self.read(CLOCK + 4, 4), 0x6E5)
        self.assertEqual(self.read(CLOCK + 0x34, 4), 0x7F800000)

    def test_city_clock_with_slow_model(self):
        # type: () -> None
        self.cpu.store(FRAME_COUNTER, 0x6E4, 4)
        self.enter()
        self.assertEqual(self.cpu.calls.count(CLOCK_SYNC), 1)
        self.assertLess(self.cpu.calls.index(CLOCK_SYNC),
                        self.cpu.calls.index(va(0x80040DE8)))
        self.assertEqual(self.read(FRAME_COUNTER, 4), 0x6E4)
        self.assertEqual(self.read(PERIOD, 4), 3000)
        self.assertEqual(self.read(CLOCK + 0x14, 4), 3000)
        self.assertEqual(self.read(CLOCK + 0x18, 4), 0x47AFC800)
        self.cpu.model_ready = False
        for _ in range(120):
            self.assertFalse(self.lobby_frame())
            self.assertEqual(self.stage(), 'M')
        self.assertAlmostEqual(self.cpu.load_float(CLOCK + 0x34),
                               (0x6E4 + 119.0) / CYCLE, places=6)
        self.cpu.model_ready = True
        self.assertTrue(self.lobby_frame())
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.stage(), 'X')

    def test_clock_reentry_after_hunt(self):
        # type: () -> None
        self.enter()
        self.cpu.store(CLOCK, 1, 4)
        self.cpu.store(CLOCK + 0x34, 0x7F800000, 4)
        self.cpu.store(CLOCK + 0x18, 0, 4)
        self.cpu.store(PERIOD, 0, 4)
        self.cpu.store(FRAME_COUNTER, 500001, 4)
        self.cpu.store(SYSTEM + 0x7D5, 1)
        self.run_ppc('game_mode_sub_state_set1', (TASK,))
        self.boot()
        self.boot()
        self.finish_setup()
        self.assertEqual(self.cpu.calls.count(CLOCK_SYNC), 2)
        self.assertEqual(self.read(PERIOD, 4), 3000)
        self.assertEqual(self.read(CLOCK + 4, 4), 500001)
        self.assertEqual(self.cpu.load_float(CLOCK + 0x34),
                         single((500001 % CYCLE) / float(CYCLE)))
        self.assertEqual(self.read(CLOCK + 0x38, 4), 1)
        self.assertEqual(self.read(CLOCK, 4), 0)
        self.assertTrue(self.lobby_frame())
        self.assertTrue(self.lobby_frame())

    def test_phase_and_finite_wrap(self):
        # type: () -> None
        self.cpu.store(FRAME_COUNTER, 56250, 4)
        self.enter()
        self.assertEqual(self.cpu.load_float(CLOCK + 0x34), 0.625)
        self.cpu.schedule_step()
        self.cpu.store(FRAME_COUNTER, 236250, 4)
        self.cpu.schedule_step()
        self.assertEqual(self.cpu.load_float(CLOCK + 0x34), 0.625)

    def hud_draws(self, menu=False, camera=False):
        # type: (bool, bool) -> tuple
        """Model the last block of move_work_update in the loaded City.

        Return eligibility for nameplate, roster, clock and seat controls.
        The nameplate is drawn outside the shared busy check.
        """
        ready = self.read(SYSTEM + 0x7D3) == 1 and not camera
        free = (ready and self.read(LOBBY + 0x26) != 1 and
                self.read(RESET_BLOCK) != 1 and self.read(LOBBY) == 0)
        seated = (self.read(PLAYER + 0xA) == 0 and
                  self.read(PLAYER + 0xC, 2) == 4)
        roster = self.read(LOBBY + 4) == 0 and self.read(CARD) == 1
        prompts = seated and self.read(LOBBY + 5) == 0
        return (ready, free and roster and not menu, free,
                free and prompts and not menu)

    def test_hud_after_join(self):
        # type: () -> None
        self.cpu.store(RESET_BLOCK - 1, 0xA501BCDE, 4)
        self.enter()
        self.cpu.model_ready = False
        for _ in range(3):
            self.assertFalse(self.lobby_frame())
            self.assertEqual(self.read(RESET_BLOCK), 1)
        self.cpu.model_ready = True
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.stage(), 'D')
        self.assertEqual(self.read(RESET_BLOCK), 1)
        self.assertEqual(self.hud_draws(), (True, False, False, False))
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.stage(), 'X')
        self.assertEqual(self.read(RESET_BLOCK - 1, 4), 0xA500BCDE)
        self.assertEqual(self.hud_draws(), (True, True, True, False))
        self.cpu.store(PLAYER + 0xC, 4, 2)
        self.assertEqual(self.hud_draws(), (True, True, True, True))
        self.assertEqual(self.read(SYSTEM + 0x86B), 0)
        self.assertEqual(self.run_ppc('isNetCityMode'), 0)

    def test_hud_respects_menu_toggles_and_camera(self):
        # type: () -> None
        self.enter()
        self.assertTrue(self.lobby_frame())
        self.assertTrue(self.lobby_frame())
        self.cpu.store(PLAYER + 0xC, 4, 2)
        self.assertEqual(self.hud_draws(menu=True),
                         (True, False, True, False))
        self.assertEqual(self.hud_draws(camera=True), (False,) * 4)
        for offset, expected in [(4, (True, False, True, True)),
                                 (5, (True, True, True, False)),
                                 (0, (True, False, False, False)),
                                 (0x26, (True, False, False, False))]:
            self.cpu.store(LOBBY + offset, 1)
            self.lobby_frame()
            self.assertEqual(self.hud_draws(), expected)
            self.cpu.store(LOBBY + offset, 0)
        self.cpu.store(PLAYER + 0xA, 1)
        self.assertEqual(self.hud_draws(), (True, True, True, False))

    def test_reset_block_is_released_once_and_again_on_return(self):
        # type: () -> None
        self.enter()
        self.cpu.store(RESET_BLOCK, 1)
        for _ in range(2):
            self.assertTrue(self.lobby_frame())
        self.assertEqual(self.read(RESET_BLOCK), 0)
        # Later holds belong to the game, including area/file changes.
        self.cpu.store(RESET_BLOCK, 1)
        for area in (2, 1, 2, 3, 0, 2):
            self.cpu.store(LOBBY + 2, area)
            self.lobby_frame()
            self.assertEqual(self.read(RESET_BLOCK), 1)
        self.cpu.store(SYSTEM + 0x7D5, 1)
        self.run_ppc('game_mode_sub_state_set1', (TASK,))
        self.boot()
        self.boot()
        self.finish_setup()
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.read(RESET_BLOCK), 1)
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.read(RESET_BLOCK), 0)
        self.assertEqual(self.hud_draws(), (True, True, True, False))

    def test_hud_does_not_change_village_or_quest(self):
        # type: () -> None
        self.cpu.store(RESET_BLOCK, 1)
        self.run_ppc('isServerSelectSubState')
        self.assertEqual(self.read(RESET_BLOCK), 1)
        self.enter()
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.stage(), 'D')
        for address, alt in ((LOADING, 1), (LOBBY + 1, 22),
                             (LOBBY + 2, 0), (CTRL + 0x11, 7),
                             (CTRL + 0x10, 0)):
            prev = self.read(address)
            self.cpu.store(address, alt)
            self.run_ppc('isServerSelectSubState')
            self.assertEqual(self.read(RESET_BLOCK), 1)
            self.cpu.store(address, prev)
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.read(RESET_BLOCK), 0)
        if JAPAN:
            sites = (0x802A175C, 0x8020E270, 0x8020DC58, 0x8020DF78,
                     0x8020E2D4, 0x8020E30C, 0x80269618, 0x80269750)
        else:
            sites = (va(0x80046EB4), va(0x800D0708), va(0x80324CC4),
                     va(0x80324F7C), va(0x803250B0), va(0x803252C8),
                     va(0x8021F0DC), va(0x8021F238))
        for pc in sites:
            self.assertNotIn(pc, self.cpu.code)

    def test_local_clock_boundaries(self):
        # type: () -> None
        self.enter()
        self.assertIn(PHASE_GET, self.cpu.code)
        self.assertEqual(self.cpu.names['getSchedulePhase'], PHASE_GET)
        self.cpu.fpr[2:] = [42.0] * 30
        for frame in (0, 1, 123, 44999, 45000, 45001, 89999, 90000,
                      90001, 135000, 179999, 180000, 0x80000000, MASK):
            self.cpu.store(FRAME_COUNTER, frame, 4)
            self.run_ppc('getSchedulePhase')
            self.assertEqual(self.cpu.fpr[1],
                             single((frame % CYCLE) / float(CYCLE)))
            self.assertEqual(self.read(FRAME_COUNTER, 4), frame)
            self.assertEqual(self.cpu.fpr[2:], [42.0] * 30)
        self.assertNotIn(PHASE_GET, self.cpu.calls)

    def test_clock_switches_at_half_and_full_cycle(self):
        # type: () -> None
        self.enter()
        for frame, expected, changed in [(1, 0, 0), (44999, 0, 0),
                                         (45000, 1, 1), (45001, 1, 0),
                                         (89999, 1, 0), (90000, 0, 1),
                                         (90001, 0, 0)]:
            self.cpu.store(FRAME_COUNTER, frame, 4)
            self.cpu.store(CLOCK + 0x3C, 0, 4)
            self.cpu.schedule_step()
            self.assertEqual(self.read(CLOCK + 0x38, 4), expected)
            self.assertEqual(self.read(CLOCK + 0x3C, 4), changed)
            self.assertEqual(self.cpu.load_float(CLOCK + 0x30),
                             single((frame % CYCLE) / float(CYCLE)))
            self.assertTrue(0 <= self.cpu.load_float(CLOCK + 0x34) <= 1)
        self.assertLess(self.cpu.load_float(CLOCK + 0x34), 0.001)

    def test_clock_is_inactive_outside_city_mode(self):
        # type: () -> None
        self.cpu.store(FRAME_COUNTER, 45000, 4)
        for mode, slot in [(0, 0), (0, CTRL), (1, 0), (2, CTRL)]:
            self.cpu.store(SYSTEM + 0x7D3, mode)
            self.cpu.store(CTRL_SLOT, slot, 4)
            self.run_ppc('getSchedulePhase')
            self.assertEqual(self.cpu.fpr[1], 0.0)

    def test_profile_buffers_after_quest_post(self):
        # type: () -> None
        self.enter()
        self.assertTrue(self.lobby_frame())
        self.assertTrue(self.lobby_frame())
        self.post()
        self.assertEqual(self.read(PROFILE + OWNER, 7), 0x4C4F43414C3100)
        self.assertEqual(self.read(PROFILE + OWNER + 64, 5), 0x47616C6500)
        self.assertEqual(self.read(STATE + HUNTER_ID, 7), 0x4C4F43414C3100)
        self.assertEqual(self.read(STATE + HUNTER_NAME, 5), 0x47616C6500)

    def test_no_read_through_absent_layer(self):
        # type: () -> None
        self.cpu.mem[12] = 0xAB
        self.assertEqual(self.run_ppc('getNetworkLayerPat', (0, 0)), 0)
        self.cpu.store(OUT + 12, PARAMS, 4)
        self.assertEqual(self.run_ppc('getNetworkLayerPat', (OUT, 1)), 0)
        self.assertEqual(self.run_ppc('getNetworkLayerPat', (OUT, 0)), PARAMS)

    def test_compose_entry_and_unmodified_callers(self):
        # type: () -> None
        self.assertEqual(self.cpu.names['filterReflectText'], TEXT_FILTER)
        self.assertEqual(FILTER_TABLE_READ - TEXT_FILTER,
                         0x98 if JAPAN else 0xC4)
        self.assertEqual(self.cpu.names['sendPeerMessage'], va(0x80436220))
        branch = self.cpu.code[TEXT_FILTER]
        self.assertEqual(branch & 0xFC000003, 0x48000000)
        dest = TEXT_FILTER + sx(branch, 26)
        self.assertEqual(dest, self.cpu.names['no_transport'])
        self.assertEqual(self.cpu.code[dest], 0x38600000)
        self.assertEqual(self.cpu.code[dest + 4], 0x4E800020)
        if JAPAN:
            sites = (0x803F7B14, 0x803F7DD8, 0x803F7DE0, 0x8041E1BC,
                     0x8041938C, 0x804195D0)
        else:
            sites = (FILTER_TABLE_READ, va(0x80415FAC), va(0x80416020),
                     va(0x80040770), va(0x8044E340), va(0x80477164))
        for pc in sites:
            self.assertNotIn(pc, self.cpu.code)

    def test_compose_confirm_111_in_tavern(self):
        # type: () -> None
        self.enter()
        self.assertTrue(self.lobby_frame())
        self.assertTrue(self.lobby_frame())
        self.post()
        self.cpu.put(MAIL_BODY, b'111\0')
        self.cpu.store(MAIL_RESULT, 0x5A)
        prior = self.cpu.mem.copy()
        calls = self.cpu.calls[:]
        # postMediatorRecord runs both passes even if the first matches.
        for table in ((0, 1) if JAPAN else (0, 2)):
            args = (0, MAIL_BODY, table)
            self.assertEqual(self.run_ppc('filterReflectText', args), 0)
            self.assertEqual(self.read(MAIL_BODY, 4), 0x31313100)
            self.assertEqual(self.cpu.mem, prior)
        self.assertEqual(self.cpu.calls, calls)
        self.assertEqual(self.run_ppc('getSelectedQuestId'), 11001)

    def test_compose_repeat_edits_and_single_line(self):
        # type: () -> None
        self.cpu.store(MAIL_BODY - 1, 0xA5)
        self.cpu.store(MAIL_BODY + 0xC0, 0x5A)
        for draft in (b'', b'111', b'112', b'\x82\xa0', b'x' * 191, b'1'):
            self.cpu.put(MAIL_BODY, draft + b'\0')
            expected = self.cpu.mem.copy()
            for table in (0, 2, 1, 3, MASK):
                args = (0, MAIL_BODY, table)
                self.assertEqual(self.run_ppc('filterReflectText', args), 0)
                self.assertEqual(self.cpu.mem, expected)
        self.assertEqual(self.cpu.calls, [])

    def test_compose_filter_never_dereferences_arguments(self):
        # type: () -> None
        # The harness traps any PPC load outside MEM1, including 0xBA4.
        # A non-null first argument also has to become a zero return.
        prior = self.cpu.mem.copy()
        for mediator in (0, 1, 0xBA4, MASK):
            for text in (0, 1, MASK):
                for table in (0, 1, 2):
                    args = (mediator, text, table)
                    result = self.run_ppc('filterReflectText', args)
                    self.assertEqual(result, 0)
                    self.assertEqual(self.cpu.reg[4:6], [text, table])
        self.assertEqual(self.cpu.mem, prior)
        self.assertEqual(self.cpu.calls, [])

    def test_compose_send_finishes_as_unavailable(self):
        # type: () -> None
        # State 51 polls the same byte as Player Search. A stale search
        # success must never be treated as delivery of the new message.
        self.assertEqual(MAIL_RESULT, SEARCH_RESULT)
        self.cpu.put(MAIL_ID, b'ABC123\0')
        self.cpu.put(MAIL_BODY, b'111\0')
        for mode in (0, 1):
            self.cpu.store(MAIL_RESULT - 1, 0xA5005A, 3)
            self.assertEqual(self.submit_search(19), 1)
            self.assertEqual(self.read(MAIL_RESULT), 1)
            for previous in (1, 0, 0xFF):
                self.cpu.store(MAIL_RESULT, previous)
                expected = self.cpu.mem.copy()
                expected[MAIL_RESULT] = 0xFF
                args = (MAIL_ID, MAIL_BODY, mode, MAIL_RESULT)
                self.run_ppc('sendPeerMessage', args)
                self.assertEqual(sx(self.read(MAIL_RESULT), 8), -1)
                self.assertEqual(self.cpu.mem, expected)
                self.run_ppc('sendPeerMessage', (MAIL_ID, MAIL_BODY, mode, 0))
                self.assertEqual(self.cpu.mem, expected)
        self.assertEqual(self.cpu.calls, [])

    def submit_search(self, page, result=SEARCH_RESULT, query=PARAMS):
        # type: (int, int, int) -> int
        """Use the two different submit ABIs in plsearch_page19_step."""
        args = (result,) if page == 21 else (query, result)
        return self.run_ppc(SEARCH_PAGES[page], args)

    def test_search_entry_points(self):
        # type: () -> None
        self.assertEqual(self.cpu.names['submitTextSelect'], va(0x8042F3B8))
        self.assertEqual(self.cpu.names['submitIdSelect'], va(0x8042F47C))
        self.assertEqual(self.cpu.names['startLayerRefresh'], va(0x8042F540))
        self.assertEqual(self.cpu.names['copyFriendList'], va(0x8042F834))
        self.assertEqual(va(0x8042F428) - self.cpu.names['submitTextSelect'],
                         0x68 if JAPAN else 0x70)
        if JAPAN:
            sites = (0x8039E798, 0x804121A0, 0x80412504, 0x80412698)
        else:
            sites = (va(0x8042F428), va(0x8044BF38), va(0x8044CF6C),
                     va(0x80477164))
        for pc in sites:
            self.assertNotIn(pc, self.cpu.code)
        self.assertEqual(SEARCH_RESULT, va(0x806C0BC5))
        self.assertEqual(SEARCH_LIST, va(0x806BF9B8))

    def test_search_reply_byte_and_no_network(self):
        # type: () -> None
        self.enter()
        self.assertTrue(self.lobby_frame())
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.read(CTRL, 4), 0)
        self.assertEqual(self.read(CTRL + RESULT_PTR, 4), 0)
        self.cpu.put(PARAMS, b'11\0')
        calls = self.cpu.calls[:]
        for page in (19, 20, 21):
            for old in (0, 1, 0xFF):
                self.cpu.store(SEARCH_RESULT - 1, 0xA5005A, 3)
                self.cpu.store(SEARCH_RESULT, old)
                expected = self.cpu.mem.copy()
                expected[SEARCH_RESULT] = 1
                self.assertEqual(self.submit_search(page), 1)
                self.assertEqual(self.cpu.mem, expected)
                self.assertEqual(self.read(SEARCH_RESULT - 1, 3), 0xA5015A)
        self.assertEqual(self.cpu.calls, calls)

    def test_search_empty_count_and_no_row_writes(self):
        # type: () -> None
        for address in (SEARCH_LIST, OUT):
            for mode in (0, 1):
                self.cpu.store(address - 4, 0xAABBCCDD, 4)
                self.cpu.store(address, MASK, 4)
                self.cpu.store(address + 4, 0x12345678, 4)
                expected = self.cpu.mem.copy()
                for i in range(4):
                    expected[address + i] = 0
                self.run_ppc('copyFriendList', (address, mode))
                self.assertEqual(self.read(address, 4), 0)
                self.assertEqual(self.cpu.mem, expected)
        self.assertEqual(self.cpu.calls, [])

    def test_search_without_output(self):
        # type: () -> None
        before = self.cpu.mem.copy()
        for page in (19, 20, 21):
            self.assertEqual(self.submit_search(page, 0), 0)
        for mode in (0, 1):
            self.run_ppc('copyFriendList', (0, mode))
        self.assertEqual(self.cpu.mem, before)
        self.assertEqual(self.cpu.calls, [])

    def test_search_ignores_query_and_preserves_caller(self):
        # type: () -> None
        self.cpu.reg[14:] = list(range(14, 32))
        for page in (19, 20, 21):
            self.cpu.reg[4] = 0
            self.assertEqual(self.submit_search(page, OUT, 0), 1)
            self.assertEqual(self.read(OUT), 1)
            self.run_ppc('copyFriendList', (SEARCH_LIST, int(page == 21)))
            self.assertEqual(self.cpu.reg[14:], list(range(14, 32)))
            self.assertEqual(self.cpu.reg[1], STACK)
            self.assertEqual(self.cpu.lr, RETURN)
        self.assertEqual(self.cpu.calls, [])

    def search_flow(self, page, button):
        # type: (int, int) -> tuple
        """Model the native menu frames after OK through dismissal.

        The PPC stubs execute in the harness. Only the original UI's
        lock, state switch and button handling are modeled here.
        """
        state, substep, locked = 20, 0, False
        for _ in range(4):
            if state == 20 and substep == 0:
                locked = True
                if self.submit_search(page) == 0:
                    return (3, locked)
                substep = 1
            elif state == 20:
                status = sx(self.read(SEARCH_RESULT), 8)
                if status == 0:
                    continue
                locked = False
                if status < 0:
                    return (3, locked)
                mode = int(page == 21)
                self.run_ppc('copyFriendList', (SEARCH_LIST, mode))
                state = 21
            elif state == 21:
                state = 22
                if self.read(SEARCH_LIST, 4) == 0:
                    state = 29 if page == 21 else 9
            elif state in (9, 29) and button & 0x30:
                # Page 21 closes. Name/ID go back to the edit form.
                return (2 if state == 29 else 1, locked)
        return (state, locked)

    def test_search_repeat_dismiss_and_unlock(self):
        # type: () -> None
        self.enter()
        self.assertTrue(self.lobby_frame())
        self.assertTrue(self.lobby_frame())
        self.cpu.put(PARAMS, b'11\0')
        calls = self.cpu.calls[:]
        for page in (19, 20, 21, 21, 20, 19):
            for button in (0, 0x10, 0x20):
                self.cpu.store(SEARCH_LIST, 100, 4)
                self.cpu.store(SEARCH_RESULT, 0)
                if button:
                    expected = 2 if page == 21 else 1
                else:
                    expected = 29 if page == 21 else 9
                self.assertEqual(self.search_flow(page, button),
                                 (expected, False))
                self.assertEqual(self.read(SEARCH_LIST, 4), 0)
        self.assertEqual(self.cpu.calls, calls)

    def test_search_keeps_local_hunter_and_posted_quest(self):
        # type: () -> None
        self.enter()
        self.assertTrue(self.lobby_frame())
        self.assertTrue(self.lobby_frame())
        self.post(11001)
        prior = self.cpu.mem.copy()
        for page in (19, 20, 21):
            self.search_flow(page, 0x20)
        prior[SEARCH_RESULT] = 1
        self.assertEqual(self.cpu.mem, prior)
        self.assertEqual(self.read(CARD + 0x124, 4), PLAYER)
        self.assertEqual(self.read(STATE + 4, 4), 1)
        self.assertEqual(self.run_ppc('getSelectedQuestId'), 11001)
        self.assertEqual(self.run_ppc('requestReadyOn'), 1)
        self.assertEqual(self.run_ppc('hasServerIndex', (0,)), 1)

    def test_workshop_friend_lookup(self):
        # type: () -> None
        """Use the US report and the corresponding retail HUD call."""
        self.enter()
        self.assertTrue(self.lobby_frame())
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.read(CARD), 1)
        hunter_id = CARD + 3
        self.assertEqual(hunter_id, va(0x806BE343))
        layer = self.run_ppc('getNetworkLayerPat', (0, 0))
        old_entry = layer + (0x3540 if JAPAN else 0x3568) + 4
        self.assertEqual(old_entry, 0x3544 if JAPAN else 0x356C)
        self.assertEqual(old_entry + 4, 0x3548 if JAPAN else 0x3570)
        self.assertEqual(self.cpu.names['hasFriendDetail'], va(0x8042FA58))
        self.assertEqual(self.cpu.names['isSessionMemberId'], va(0x80434E48))
        self.assertEqual(self.cpu.names['findFriendIndex'], va(0x80426E08))
        # A lookup should finish locally, before isSameNetId or equals.
        calls = self.cpu.calls[:]
        self.cpu.reg[28] = hunter_id
        self.cpu.reg[30] = old_entry
        self.cpu.reg[31] = hunter_id
        saved = self.cpu.reg[14:]
        for area in (2, 0, 2, 1, 2, 3, 2, 4, 2):
            self.cpu.store(LOBBY + 2, area)
            before = self.cpu.mem.copy()
            for ptr in (hunter_id, 0, OUT):
                self.assertEqual(self.run_ppc('isSessionMemberId', (ptr,)), 0)
                detail = self.run_ppc('hasFriendDetail', (ptr,),
                                      va(0x80324A68))
                self.assertEqual(detail, 0)
                self.assertEqual(self.run_ppc('findFriendIndex', (ptr,)),
                                 MASK)
            self.assertEqual(self.cpu.reg[14:], saved)
            self.assertEqual(self.cpu.mem, before)
        self.assertEqual(self.cpu.calls, calls)

    def test_original_id_area_and_meal_code(self):
        # type: () -> None
        if JAPAN:
            sites = (0x80404F74, 0x8039EE00, 0x80404EEC, 0x80404F64,
                     0x8020D770, 0x8020D968, 0x802C9CE4, 0x8027B134,
                     0x80256668, 0x80252924)
        else:
            sites = (va(0x803F8904), va(0x803F8910), va(0x803F893C),
                     va(0x804370CC), va(0x803248D4), va(0x80324A64),
                     va(0x803A203C), va(0x80390F20), va(0x8020C7CC),
                     va(0x8020AA2C))
        for pc in sites:
            self.assertNotIn(pc, self.cpu.code)

    def test_bench_reserve_and_release(self):
        # type: () -> None
        self.enter()
        self.assertTrue(self.lobby_frame())
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.cpu.names['checkOwnInvite'], va(0x8042E8CC))
        self.assertEqual(self.cpu.names['checkOtherInvite'], va(0x8042E9A4))
        self.assertEqual(self.read(CTRL + INVITE), 0)
        calls = self.cpu.calls[:]
        status = LOBBY + 0x12E
        for seat in range(1, 13):
            for _ in range(2):
                self.cpu.store(status - 1, 0xA500005A, 4)
                self.assertEqual(self.run_ppc('checkOwnInvite',
                                              (seat, status)), 1)
                self.assertEqual(self.read(status - 1, 4), 0xA501005A)
                self.assertEqual(self.run_ppc('checkOtherInvite',
                                              (seat, status + 1)), 1)
                self.assertEqual(self.read(status - 1, 4), 0xA501015A)
        self.assertEqual(self.read(CTRL + INVITE), 0)
        self.assertEqual(self.cpu.calls, calls)

    def test_invalid_and_multiplayer_invites(self):
        # type: () -> None
        self.enter()
        calls = self.cpu.calls[:]
        for name in ('checkOwnInvite', 'checkOtherInvite'):
            self.assertEqual(self.run_ppc(name, (1, 0)), 0)
            for seat in (0, 13, 14, 15, 255, MASK, 0x10001):
                self.cpu.store(OUT, 1)
                self.assertEqual(self.run_ppc(name, (seat, OUT)), 0)
                self.assertEqual(self.read(OUT), 255)
            self.cpu.store(LOBBY + 1, 22)
            self.cpu.store(OUT, 1)
            self.assertEqual(self.run_ppc(name, (1, OUT)), 0)
            self.assertEqual(self.read(OUT), 255)
            self.cpu.store(LOBBY + 1, 21)
        self.assertEqual(self.run_ppc('queueNetCommand', (1, OUT)), 0)
        self.assertEqual(self.read(OUT), 255)
        self.assertEqual(self.cpu.calls, calls)

    def test_unrelated_polls(self):
        # type: () -> None
        self.enter()
        calls = self.cpu.calls[:]
        for value in (0, 0x1D, 0x1F, 0x20, 0x21, 0x22, 0xFF):
            self.cpu.store(CTRL + 0x17, value)
            self.assertEqual(self.run_ppc('isServerSelectSubState'),
                             int(0x1F <= value <= 0x21))
        self.cpu.store(CTRL + 0x17, 0x19)
        for ptr, val in [(CTRL + 4, 1), (CTRL + 0x11, 7), (CTRL + 0x10, 0),
                         (LOBBY + 1, 22), (LOBBY + 2, 0), (CAPTION + 11, 0)]:
            saved = self.read(ptr)
            self.cpu.store(ptr, val)
            self.assertEqual(self.run_ppc('isServerSelectSubState'), 0)
            self.cpu.store(ptr, saved)
        self.assertEqual(self.cpu.calls, calls)
        self.assertEqual(self.read(LOBBY + 0x12C), 1)

    def test_wait_for_player_and_model(self):
        # type: () -> None
        self.enter()
        self.cpu.player = 0
        self.assertFalse(self.lobby_frame())
        self.assertEqual(self.stage(), 'P')
        self.cpu.player = PLAYER
        for ptr in (PLAYER, PLAYER + 0x13C):
            self.cpu.store(ptr, 0, 4)
            self.assertFalse(self.lobby_frame())
            self.assertEqual(self.stage(), 'P')
            self.cpu.setup_player()
        self.assertNotIn(va(0x8004A5AC), self.cpu.calls)
        self.cpu.profile_ready = False
        self.assertFalse(self.lobby_frame())
        self.assertEqual(self.stage(), 'C')
        self.assertEqual(self.read(STATE + 3), 0)
        self.cpu.profile_ready = True
        self.cpu.model_ready = False
        for _ in range(20):
            self.assertFalse(self.lobby_frame())
            self.assertEqual(self.stage(), 'M')
            self.assertEqual(self.read(LOADING + LOADING_TEXT + 11), ord('M'))
            self.assertEqual(self.read(STATE + 3), 0)
        self.assertEqual(self.cpu.calls.count(va(0x8004A5AC)), 2)
        self.cpu.model_ready = True
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.read(STATE + 3), 1)
        self.assertEqual(self.read(LOBBY + 0x12C), 0)

    def test_retry_early_hold_and_retire(self):
        # type: () -> None
        self.enter()
        self.run_ppc('isServerSelectSubState')
        self.assertEqual(self.read(STATE + 3), 1)
        self.cpu.store(LOBBY + 0x12C, 1)
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.cpu.calls.count(va(0x8004A5AC)), 1)
        self.assertTrue(self.lobby_frame())
        self.cpu.store(LOADING, 1)
        self.cpu.store(LOBBY + 0x12C, 1)
        self.run_ppc('isServerSelectSubState')
        self.assertEqual(self.read(LOBBY + 0x12C), 1)
        self.assertEqual(self.stage(), 'X')

    def test_city_card_and_frame(self):
        # type: () -> None
        self.enter()
        self.assertEqual(self.cpu.calls.count(va(0x80428CAC)), 1)
        self.assertEqual(self.run_ppc('isNetCityMode', (), POLL_CALLER), 0)
        self.assertEqual(self.run_ppc('isNetCityMode'), 0)
        self.assertEqual(self.run_ppc('getSelfName'), CTRL + 0x7368)
        self.cpu.player = 0
        self.assertFalse(self.lobby_frame())
        self.assertEqual(self.read(STATE + 3), 0)
        self.cpu.player = PLAYER
        self.cpu.store(LOBBY + 0x12C, 1)
        self.assertTrue(self.lobby_frame())
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.read(STATE, 4), 0x09000001)
        self.assertEqual(self.read(STATE + 4, 4), 1)
        self.assertEqual(self.read(CARD + 0x124, 4), PLAYER)
        self.assertEqual(self.read(PLAYER + 0x5DB, 7), 0x4C4F43414C3100)
        self.assertEqual(self.read(STATE + HUNTER_NAME, 4), 0x47616C65)
        self.assertEqual(self.read(STATE + 8 + 0x20 + 0xF2), 17)
        self.assertEqual(self.read(LOBBY + 0x12C), 0)
        self.assertEqual(self.cpu.calls.count(va(0x8004A5AC)), 1)

    def test_cancel_repost(self):
        # type: () -> None
        self.enter()
        self.post()
        self.run_ppc('runPendingAction6')
        self.assertEqual(self.run_ppc('hasJoinedServer'), 0)
        self.assertEqual(self.run_ppc('isProfileUnselected'), 1)
        self.assertEqual(self.read(PROFILE + 0x40, 4), 0)
        self.post(11002)

    def test_depart_and_return(self):
        # type: () -> None
        self.enter()
        self.assertTrue(self.lobby_frame())
        self.assertTrue(self.lobby_frame())
        self.post()
        buffers = (OUT, OUT + 1, OUT + 2)
        self.assertEqual(self.run_ppc('getProfileMemberCounts', buffers), 1)
        self.assertEqual(self.read(OUT, 3), 0x000101)
        self.assertEqual(self.run_ppc('isPartyCountRead'), 1)
        self.assertEqual(self.run_ppc('requestReadyOn'), 1)
        self.assertEqual(self.run_ppc('getOwnMemberFlag'), 1)
        self.assertEqual(self.read(CTRL + 0x11), 7)
        self.assertEqual(self.read(CTRL + 0x40, 4), 0x02000000)
        self.assertEqual(self.read(CTRL + 0x74, 4), 0x00FFFFFF)
        for i in range(4):
            self.assertEqual(self.run_ppc('hasServerIndex', (i,)), int(i == 0))
        self.assertEqual(self.run_ppc('net_session_close_start'), 1)
        self.assertEqual(self.read(CTRL + CLOSING), 1)
        for i in range(8):
            self.run_ppc('lb_sub0a_send', (0, i))
            self.run_ppc('lb_sub0b_send', (0, i))
            self.assertEqual(self.read(va(0x80794B90) + i), 1)
            self.assertEqual(self.read(va(0x80794B98) + i), 1)
        self.run_ppc('requestLeaveOrAbort')
        self.assertEqual(self.run_ppc('net_session_close_state_get'), 1)
        self.assertEqual(self.read(CTRL + 0x11), 0)
        # The retail main step sets this flag before departing.
        self.cpu.store(SYSTEM + 0x7D5, 1)
        self.run_ppc('game_mode_sub_state_set1', (TASK,))
        self.assertEqual(self.read(SYSTEM + 0x7D5), 1)
        self.boot()
        self.assertEqual(self.stage(), 'R')
        self.boot()
        self.assertEqual(self.cpu.calls.count(va(0x800F22A8)), 1)
        self.finish_setup()
        self.cpu.player = PLAYER + 0x1800
        self.cpu.setup_player()
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.read(CARD + 0x124, 4), self.cpu.player)
        self.assertEqual(self.cpu.calls.count(va(0x8004A5AC)), 2)
        self.assertEqual(self.run_ppc('getSelectedQuestId'), 0)
        self.post(11003)

    def test_phase_bounds(self):
        # type: () -> None
        for send in ('lb_sub0a_send', 'lb_sub0b_send'):
            self.run_ppc(send, (0, 3))
        self.assertEqual(self.cpu.calls, [])
        self.enter()
        self.post()
        self.run_ppc('requestReadyOn')
        calls = self.cpu.calls[:]
        for send in ('lb_sub0a_send', 'lb_sub0b_send'):
            for args in [(0, MASK), (0, 8), (1, 0), (0, 255)]:
                self.run_ppc(send, args)
        self.assertEqual(self.cpu.calls, calls)

    def start_hunt(self):
        # type: () -> None
        self.enter()
        self.assertTrue(self.lobby_frame())
        self.assertTrue(self.lobby_frame())
        self.post()
        self.assertEqual(self.run_ppc('requestReadyOn'), 1)
        self.assertEqual(self.run_ppc('net_session_close_start'), 1)
        self.assertEqual(self.read(CTRL_SLOT, 4), CTRL)
        self.assertEqual(self.read(CTRL + 0x11), 7)
        self.pouch = {}  # type: dict
        self.flights = []  # type: list

    def supply_frame(self, cell, room=99, confirm=True):
        # type: (int, int, bool) -> None
        """Model the two retail routines around the patched state query."""
        for offset in (0x5C2, 0x65A):
            ticks = self.read(PLAYER + offset, 2)
            if ticks:
                self.cpu.store(PLAYER + offset, ticks - 1, 2)
                if offset == 0x65A and ticks == 1:
                    self.cpu.store(PLAYER + 0x659, 0)
        if not confirm or self.read(PLAYER + 0x659):
            return
        if self.read(PLAYER + 0x5C2, 2):
            return
        pair = SUPPLY + cell * 4
        mask = TAKEN + (cell >> 5) * 4
        bit = 1 << (cell & 31)
        item = self.read(pair, 2)
        count = sx(self.read(pair + 2, 2), 16)
        if self.read(mask, 4) & bit or not item or not 0 < count <= room:
            return
        self.cpu.store(PLAYER + 0x5C2, 30, 2)
        if STATE_QUERY in self.cpu.code:
            # Representative LR. Every possible LR is checked separately.
            online = self.run_ppc('isServerSelectState', (), PICKUP[0] + 0x50)
        else:
            # The original query at this site is still active on v4.
            online = self.read(self.read(CTRL_SLOT, 4) + 0x11) == 7
        self.cpu.store(PLAYER + 0x65A, 900 if online else 0, 2)
        self.cpu.store(PLAYER + 0x659, int(online))
        if online:
            return
        self.pouch[item] = self.pouch.get(item, 0) + count
        self.cpu.store(mask, self.read(mask, 4) | bit, 4)
        self.flights.append((item, cell))
        self.cpu.store(pair, 0, 4)

    def test_supply_wait_without_hook(self):
        # type: () -> None
        self.start_hunt()
        del self.cpu.code[STATE_QUERY]
        self.cpu.store(SUPPLY, 0x00420001, 4)
        self.supply_frame(0)
        self.assertEqual(self.read(PLAYER + 0x65A, 2), 900)
        for _ in range(899):
            self.supply_frame(0, confirm=False)
        self.assertEqual(self.read(PLAYER + 0x659), 1)
        self.supply_frame(0, confirm=False)
        self.assertEqual(self.read(PLAYER + 0x659), 0)
        self.assertEqual(self.read(SUPPLY, 4), 0x00420001)
        self.assertEqual(self.pouch, {})
        self.supply_frame(0)
        self.assertEqual(self.read(PLAYER + 0x65A, 2), 900)

    def test_supply_all_slots_and_repeat_input(self):
        # type: () -> None
        self.start_hunt()
        for i in range(40):
            self.cpu.store(SUPPLY + 4 * i, ((100 + i) << 16) | 3, 4)
        for i in range(40):
            self.supply_frame(i)
            self.assertEqual(self.read(PLAYER + 0x659, 3), 0)
            self.assertEqual(self.read(PLAYER + 0x5C2, 2), 30)
            self.assertEqual(self.read(SUPPLY + 4 * i, 4), 0)
            self.assertEqual(self.pouch[100 + i], 3)
            for _ in range(30):
                self.supply_frame(i)
            self.assertEqual(len(self.flights), i + 1)
            self.assertEqual(self.flights[-1], (100 + i, i))
            self.assertEqual(self.pouch[100 + i], 3)
        self.assertEqual(self.read(TAKEN, 4), MASK)
        self.assertEqual(self.read(TAKEN + 4, 4), 0xFF)
        self.assertEqual(self.run_ppc('hasServerIndex', (0,)), 1)
        self.assertEqual(self.read(CTRL + 0x11), 7)

    def test_supply_pouch_and_taken_checks(self):
        # type: () -> None
        self.start_hunt()
        self.cpu.store(TAKEN, 1, 4)
        for i, pair in enumerate((0x00420001, 1, 0x00420000, 0x0042FFFF,
                                  0x00420003)):
            self.cpu.store(SUPPLY + 4 * i, pair, 4)
            self.supply_frame(i, room=2)
            self.assertEqual(self.read(SUPPLY + 4 * i, 4), pair)
        self.assertEqual(self.read(TAKEN, 4), 1)
        self.assertEqual(self.pouch, {})
        self.assertEqual(self.flights, [])
        self.supply_frame(4, room=3)
        self.assertEqual(self.read(TAKEN, 4), 0x11)
        self.assertEqual(self.pouch, {0x42: 3})

    def test_local_dispatch_extents(self):
        # type: () -> None
        self.start_hunt()
        self.assertEqual(self.cpu.names['isServerSelectState'], STATE_QUERY)
        self.assertEqual(DROP[1] - DROP[0], 0x358 if JAPAN else 0x2D8)
        self.assertEqual(PICKUP[1] - PICKUP[0], 0x134)
        before = self.cpu.mem.copy()
        calls = self.cpu.calls[:]
        saved = self.cpu.reg[13:]
        for start, end in LOCAL_ROUTINES:
            for pc in range(start, end, 4):
                self.assertNotIn(pc, self.cpu.code)
            for lr in range(start - 4, end + 8, 4):
                state = self.run_ppc('isServerSelectState', (), lr)
                self.assertEqual(state, int(not start < lr < end))
        if JAPAN:
            sites = JP_OTHER_LRS
        else:
            sites = (va(0x80272E30), va(0x80273228), va(0x80338E04),
                     va(0x80338EF4), va(0x803AA774), va(0x803B2C60),
                     va(0x802E5A14), va(0x8027B0BC), va(0x803A9F28),
                     va(0x803AA060), va(0x803AFF34), va(0x803AFE4C),
                     va(0x803B2354), va(0x8039756C), va(0x8028CDB0),
                     va(0x8028D778))
        # One original LR lies inside the retired 0B packet sender.
        overlap = set(sites).intersection(self.cpu.code)
        self.assertEqual(overlap, {0x802A9B14} if JAPAN else set())
        for pc in sites:
            self.assertEqual(self.run_ppc('isServerSelectState', (), pc), 1)
        self.assertEqual(self.cpu.mem, before)
        self.assertEqual(self.cpu.calls, calls)
        self.assertEqual(self.cpu.reg[13:], saved)

    def test_live_controller_and_quest_states(self):
        # type: () -> None
        self.assertEqual(self.run_ppc('isServerSelectState'), 0)
        self.start_hunt()
        self.cpu.store(CTRL_SLOT, OUT, 4)
        for state in range(256):
            self.cpu.store(OUT + 0x11, state)
            for caller in (0x80000004, va(0x80338E08), va(0x803B2C64),
                           0xFFFFFFFC):
                result = self.run_ppc('isServerSelectState', (), caller)
                self.assertEqual(result, int(state == 7))
            for routine in LOCAL_ROUTINES:
                result = self.run_ppc('isServerSelectState', (),
                                      routine[1] - 4)
                self.assertEqual(result, 0)
        self.cpu.store(CTRL_SLOT, CTRL, 4)
        self.assertEqual(self.run_ppc('isServerSelectState'), 1)
        self.run_ppc('requestLeaveOrAbort')
        self.assertEqual(self.run_ppc('isServerSelectState'), 0)

    def test_quest_dispatch_gaps(self):
        # type: () -> None
        """Check all aligned callers including the gaps in the quest code."""
        self.start_hunt()
        for lr in range(FINISH[0] - 4, DROP[1] + 8, 4):
            local = any(start < lr < end for start, end in LOCAL_ROUTINES)
            actual = self.run_ppc('isServerSelectState', (), lr)
            self.assertEqual(actual, int(not local), 'LR %08X' % lr)

    def quest_fixture(self, required=8):
        # type: (int) -> None
        """Model a primary slay objective and optional secondary objective."""
        self.start_hunt()
        put = self.cpu.store
        put(QUEST_PTR, QUEST, 4)
        put(MOVE + 0xDC, QUEST, 4)
        put(MOVE + 0x22DA, 1)
        put(SYSTEM + 0x7D5, 1)
        put(END_KIND, 2)
        put(STEP, 1)
        put(ENTRY + 2, 2)
        put(QUEST + 0x93, 2)
        put(ORDER, 0xFFFFFF, 3)
        put(TIME_LEFT, 72000, 4)
        for slot, count in enumerate((required, 1)):
            row = ELEMENT + slot * 0x60
            put(row, 9, 4)
            put(row + 6, count, 2)

    def network_path(self, routine):
        # type: (tuple) -> bool
        # Use the first verified bl in the selected function.
        lr = TARGET.callers[LOCAL_ROUTINES.index(routine)][2]
        return bool(self.run_ppc('isServerSelectState', (), lr))

    def slay_one(self, slot=0):
        # type: (int) -> bool
        """Model threshold, primary flag and finish-order confirmation."""
        row = ELEMENT + 0x60 * slot
        flags = self.read(row, 4)
        if flags & 0x60 or flags & 9 != 9 or self.read(END_KIND) != 2:
            return False
        left = max(0, self.read(row + 6, 2) - 1)
        self.cpu.store(row + 6, left, 2)
        if left:
            return False
        self.cpu.store(row, flags | 0x20, 4)
        if not self.network_path(FINISH):
            for i in range(3):
                if self.read(ORDER + i) == 0xFF:
                    self.cpu.store(ORDER + i, slot)
                    addr = CONFIRMED + slot * 4
                    self.cpu.store(addr, self.read(addr, 4) | 0x20, 4)
                    break
        return True

    def result_frame(self, demo=False, failed=False):
        # type: (bool, bool) -> str
        """Model grade 2 and a normal 60-second hunt at 30 FPS."""
        put = self.cpu.store
        if self.read(STEP) == 2:
            left = max(0, self.read(TIME_LEFT, 4) - 1)
            put(TIME_LEFT, left, 4)
            if self.read(STEP + 1) == 0:
                put(STEP + 1, 1)
            elif left == 0:
                put(END_KIND, self.read(END_KIND) + 1)
                put(STEP, 3)
                return 'results'
            return 'countdown'
        if self.read(STEP) != 1 or self.read(ENTRY + 2) != 2 or demo:
            return 'waiting'
        flags = self.read(ELEMENT, 4)
        goal = (flags & 0x48 == 8 and self.read(CONFIRMED, 4) & 0x20)
        if not goal and self.read(TIME_LEFT, 4) == 0:
            failed = True
        if not failed and not goal:
            return 'hunting'
        if failed:
            put(ENTRY + 2, 5)
        else:
            put(ENTRY, 1)
            put(ENTRY + 3, 4)
        if self.network_path(MAIN):
            put(STEP, 4)
            return 'awaiting result packet'
        if not failed:
            put(MOVE + 0xFD, 4)
        put(QUEST + 0x20, self.read(TIME_LEFT, 4), 4)
        put(END_KIND, 5 if failed else 3)
        put(STEP, 2)
        put(STEP + 1, 0)
        put(TIME_LEFT, 300 if failed else 1800, 4)
        return 'failure' if failed else 'clear'

    def test_jaggi_menace_clear_and_city_return(self):
        # type: () -> None
        self.quest_fixture()
        for count in range(1, 8):
            self.assertFalse(self.slay_one())
            self.assertEqual(self.read(ELEMENT + 6, 2), 8 - count)
            self.assertEqual(self.result_frame(), 'hunting')
            self.assertEqual(self.read(CONFIRMED, 4), 0)
        self.assertTrue(self.slay_one())
        self.assertEqual(self.read(ELEMENT + 6, 2), 0)
        self.assertEqual(self.read(ELEMENT, 4) & 0x20, 0x20)
        self.assertEqual(self.read(CONFIRMED, 4) & 0x20, 0x20)
        self.assertEqual(self.read(ORDER, 3), 0x00FFFF)
        self.assertEqual(self.result_frame(demo=True), 'waiting')
        self.assertEqual(self.result_frame(), 'clear')
        self.assertEqual(self.read(QUEST + 0x20, 4), 72000)
        self.assertEqual(self.read(END_KIND), 3)
        self.assertEqual(self.read(STEP), 2)
        self.assertEqual(self.read(MOVE + 0xFD), 4)
        self.assertEqual(self.read(TIME_LEFT, 4), 1800)
        for _ in range(1799):
            self.assertEqual(self.result_frame(), 'countdown')
        self.assertEqual(self.result_frame(), 'results')
        self.assertEqual(self.read(END_KIND), 4)
        self.assertEqual(self.read(STEP), 3)
        self.assertEqual(self.read(MOVE + 0x22DA), 1)
        self.assertEqual(self.read(CTRL + 0x11), 7)
        self.assertEqual(self.run_ppc('isServerSelectState', (),
                                      va(0x8028D780)), 1)
        # Assume the original result task has completed and closed the hunt.
        self.run_ppc('requestLeaveOrAbort')
        self.assertEqual(self.run_ppc('net_session_close_state_get'), 1)
        self.assertEqual(self.read(SYSTEM + 0x7D5), 1)
        self.run_ppc('game_mode_sub_state_set1', (TASK,))
        self.boot()
        self.assertEqual(self.stage(), 'R')
        self.boot()
        self.finish_setup()
        self.assertTrue(self.lobby_frame())
        self.assertTrue(self.lobby_frame())
        self.assertEqual(self.read(LOBBY + 1, 2), 0x1502)
        self.post(11002)

    def test_subquest_and_duplicate_kill(self):
        # type: () -> None
        self.quest_fixture(required=1)
        self.assertTrue(self.slay_one(1))
        self.assertFalse(self.slay_one(1))
        self.assertEqual(self.read(ORDER, 3), 0x01FFFF)
        self.assertEqual(self.read(CONFIRMED, 4), 0)
        self.assertEqual(self.result_frame(), 'hunting')
        self.assertTrue(self.slay_one())
        self.assertEqual(self.read(ORDER, 3), 0x0100FF)
        self.assertEqual(self.result_frame(), 'clear')
        self.assertFalse(self.slay_one())
        self.assertEqual(self.result_frame(), 'countdown')
        self.assertEqual(self.read(TIME_LEFT, 4), 1799)

    def test_unconfirmed_or_failed_objective(self):
        # type: () -> None
        self.quest_fixture()
        self.cpu.store(ELEMENT, 0x29, 4)
        self.assertEqual(self.result_frame(), 'hunting')
        self.cpu.store(CONFIRMED, 0x20, 4)
        self.cpu.store(ELEMENT, 0x69, 4)
        self.assertEqual(self.result_frame(), 'hunting')
        self.assertEqual(self.result_frame(failed=True), 'failure')
        self.assertEqual(self.read(END_KIND), 5)
        self.assertEqual(self.read(ENTRY + 2), 5)

    def test_timeout_remains_failure(self):
        # type: () -> None
        self.quest_fixture()
        self.cpu.store(TIME_LEFT, 0, 4)
        self.assertEqual(self.result_frame(), 'failure')
        self.assertEqual(self.read(TIME_LEFT, 4), 300)
        for _ in range(300):
            step = self.result_frame()
        self.assertEqual(step, 'results')
        self.assertEqual(self.read(END_KIND), 6)
        self.assertEqual(self.read(CONFIRMED, 4), 0)

    def test_invalid_and_unready(self):
        # type: () -> None
        self.enter()
        self.assertEqual(self.run_ppc('requestReadyOn'), 0)
        for ptr in (0, PARAMS):
            self.assertEqual(self.run_ppc('requestSessionJoin', (ptr,)), 0)
            self.assertEqual(self.run_ppc('getSessionJoinResult'), MASK)
        self.post()
        self.run_ppc('requestReadyOn')
        self.run_ppc('requestReadyOff')
        self.assertEqual(self.run_ppc('getOwnMemberFlag'), 0)
        self.assertNotEqual(self.read(CTRL + 0x11), 7)

    def test_no_session_objects(self):
        # type: () -> None
        self.enter()
        calls = self.cpu.calls[:]
        labels = ['setSessionDisplayName', 'broadcastSessionCommand',
                  'flushSession']
        if not JAPAN:
            labels.extend(['syncNetTransferFlag', 'applyTransferLevel',
                           'postQuestBoardRecord'])
        for label in labels:
            self.run_ppc(label, (0,))
        index = 'lowestServerIndex' if JAPAN else 'isSessionManagerReady'
        for label in ('getCityCount', 'getCityPageCount', 'getRoomPageCount',
                      'copyCityViews', index,
                      'getProfileFlag', 'requestProfileEnter'):
            self.assertEqual(self.run_ppc(label), 0)
        for label in ('pollBigDataFetch', 'pollNoticeFetch',
                      'sendUserProfilePart', 'sendUserPosition'):
            self.assertEqual(self.run_ppc(label), 1)
        self.assertEqual(self.run_ppc('getProfileEnterResult'), MASK)
        self.assertEqual(self.read(LOBBY + 0x176), 1)
        self.assertEqual(self.cpu.calls, calls)

    def test_city_without_initial_network_overlay(self):
        # type: () -> None
        self.cpu.store(SYSTEM + 0x7D3, 1)
        self.run_ppc('game_mode_sub_state_set1', (TASK,))
        self.assertEqual(self.read(TASK + 9), 1)
        self.assertEqual(self.cpu.calls.count(va(0x80428CAC)), 1)
        self.assertEqual(self.read(SYSTEM + 0x7D5), 0)
        self.assertEqual(self.read(CTRL + 0x10), 3)
        for label in ('runPendingAction7', 'requestLeave'):
            self.post()
            self.run_ppc(label)
            self.assertEqual(self.run_ppc('isProfileUnselected'), 1)

    def test_local_and_remote_results(self):
        # type: () -> None
        self.enter()
        self.run_ppc('requestFriendSync', (0,))
        for label in ('startRosterFetch', 'requestCommunityBlockList',
                      'requestFriendSync', 'sendProfileHead',
                      'sendProfileRecord', 'sendProfileRank',
                      'sendProfileRange7C', 'resendProfileRecord',
                      'requestCommunityNews'):
            self.cpu.store(OUT, 0)
            self.run_ppc(label, (OUT,))
            self.assertEqual(self.read(OUT), 1)
        for label, args in [('requestPeerProfileById', (0, OUT)),
                            ('requestEnterCity', (OUT, 1, 0)),
                            ('sendPeerMessage', (0, 0, 0, OUT)),
                            ('queueNetCommand', (23, OUT))]:
            self.cpu.store(OUT, 0)
            self.run_ppc(label, args)
            self.assertEqual(self.read(OUT), 255)
        self.cpu.store(CTRL + REQUEST, 0)
        self.run_ppc('setRequestStateOne')
        self.assertEqual(self.read(CTRL + REQUEST), 2)


if JAPAN:
    class JapaneseTests(unittest.TestCase):
        """Regional ABI and data boundaries with real Shift-JIS bytes."""

        def setUp(self):
            # type: () -> None
            self.cpu = Cpu()

        def test_hunter_and_board_limits(self):
            # type: () -> None
            cpu = self.cpu
            name = u'\u3042\u3044\u3046\u3048'.encode('shift_jis')
            board = u'\u72e9'.encode('shift_jis') * 34
            cpu.put(USER + 3, name + b'\0')
            cpu.store(CTRL + 0x737B, 0xFE)
            cpu.store(SYSTEM + 0x7D3, 1)
            cpu.run('initNetworkPatControl')
            self.assertEqual(cpu.read(CTRL + 0x737B), 0xFE)
            self.assertEqual(cpu.read(CTRL + 0x8108), 1)
            self.assertEqual(cpu.read(CTRL + 0x62E4, 4), 1)
            cpu.store(LOBBY + 1, 0x1502, 2)
            cpu.store(CAPTION + 11, ord('A'))
            cpu.store(STATE + 0xB48, 0xA5)
            cpu.run('isServerSelectSubState', (), POLL_CALLER)
            self.assertEqual(cpu.read(STATE + 0xB48), 0xA5)
            cpu.store(PARAMS, 0xA123, 2)
            cpu.put(PARAMS + 8, board + b'\0')
            cpu.store(PROFILE + 0x1E1, 0x77)
            self.assertEqual(cpu.run('requestSessionJoin', (PARAMS,)), 1)
            self.assertEqual(cpu.read(PROFILE + 0x58, 4), 0xA123)
            self.assertEqual(cpu.read(PROFILE + 0x190, 2), 0xA123)
            self.assertEqual(cpu.read(PROFILE + 0x264), 1)
            self.assertEqual(cpu.read(PROFILE + 0x1E1), 0x77)
            for i, value in enumerate(bytearray(board + b'\0')):
                self.assertEqual(cpu.read(PROFILE + 0x198 + i), value)
            for start in (CTRL + 0x7372, CTRL + 0x7492, CARD + 13,
                          STATE + 18, STATE + 0x1CF3, PROFILE + 0x224):
                for i, value in enumerate(bytearray(name + b'\0')):
                    self.assertEqual(cpu.read(start + i), value)

        def test_draft_and_result_boundaries(self):
            # type: () -> None
            cpu = self.cpu
            pair = u'\u732b'.encode('shift_jis')
            for draft in (pair * 46, b'1' + pair * 45, b'111', pair):
                cpu.put(MAIL_BODY - 1, b'\xAD' + draft + b'\0\xDA')
                cpu.put(MAIL_RESULT - 1, b'\xFE\0\xED')
                before = cpu.mem.copy()
                for table in (0, 1, 0):
                    cpu.run('filterReflectText', (0, MAIL_BODY, table))
                    self.assertEqual(cpu.mem, before)
                for label in ('submitTextSelect', 'sendPeerMessage',
                              'submitIdSelect', 'sendPeerMessage'):
                    args = (MAIL_ID, MAIL_BODY, 0, MAIL_RESULT)
                    send = label == 'sendPeerMessage'
                    cpu.run(label, args if send else (MAIL_BODY, MAIL_RESULT))
                    before[MAIL_RESULT] = 255 if send else 1
                    self.assertEqual(cpu.mem, before)

        def test_phase_storage_and_member_outputs(self):
            # type: () -> None
            cpu = self.cpu
            cpu.store(CTRL + 17, 7)
            cpu.put(0x808A04B7, b'\xAA' + b'\0' * 16 + b'\xBB')
            expected = cpu.mem.copy()
            for label, base in [('lb_sub0a_send', 0x808A04B8),
                                ('lb_sub0b_send', 0x808A04C0)]:
                for args in [(1, 0), (0, 8), (0, MASK), (0, 7), (0, 0)]:
                    cpu.run(label, args)
                    if args[0] == 0 and args[1] < 8:
                        expected[base + args[1]] = 1
                    self.assertEqual(cpu.mem, expected)
            for args in ((0, OUT, OUT), (OUT, 0, OUT), (OUT, OUT, 0)):
                self.assertEqual(cpu.run('getProfileMemberCounts', args), 0)
                self.assertEqual(cpu.mem, expected)

        def test_region_and_evidence(self):
            # type: () -> None
            self.assertEqual(len(set(JP_OTHER_LRS)), 104)
            self.assertEqual(TARGET.header, b'RMHJ08\0\0')
            self.assertEqual(len(TARGET.hooks), 73)
            self.assertEqual(len(TARGET.routines), 27)
            self.assertEqual(self.cpu.run('lowestServerIndex'), 0)
            reference = Target(US)
            for key in TARGET.hooks:
                if key == 'lowestServerIndex':
                    expected = 0x8039B8D0
                else:
                    expected = va(reference.hooks[key][0])
                self.assertEqual(self.cpu.names[key], expected)
            for key in TARGET.extern:
                expected = va(reference.extern[key])
                self.assertEqual(self.cpu.names[key], expected)
            self.assertEqual(TARGET.guards[2:], [
                (0x802C9614, 0x881F0009), (0x8039B864, 0x806DBD68),
                (0x8039BC8C, 0x3803FFFD)])
            target = Target(JP)
            del target.evidence['caption']
            self.assertRaises(ValueError, build.build, target)
            for key, value in [('revision', 1), ('disc', 1), ('guards', {})]:
                profile = read_json(JP)
                profile[key] = value
                self.assertRaises(ValueError, Target(JP).load, JP, profile)


if __name__ == '__main__':
    sys.stderr.write('Testing %s\n' % TARGET.region)
    unittest.main()

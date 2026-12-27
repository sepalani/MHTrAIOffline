"""Build the experimental Loc Lac Solo codes with Python 2.7 or 3.x."""
from __future__ import print_function

import argparse
import hashlib
import os
import re
import struct
import sys
import tempfile
from collections import namedtuple

from targets import (CALLERS, HERE, JP, REGIONS, US, Target, contains, require,
                     source_lines)

DEFAULT = Target(US)
# Retain the original module API for callers building the default target.
GUARDS = tuple(DEFAULT.guards)
TITLE = DEFAULT.title
EXPECTED = DEFAULT.sha1
Block = namedtuple('Block', 'name address limit insns')
# D-form opcode numbers and CR0 branch encodings.
MEM = {'lwz': 32, 'lbz': 34, 'stw': 36, 'stwu': 37,
       'stb': 38, 'lhz': 40, 'sth': 44, 'lfs': 48}
COND = {'beq': 0x41820000, 'bne': 0x40820000,
        'blt': 0x41800000, 'bge': 0x40800000}


def resolve(value, names):
    # type: (str, dict) -> int
    name, _, offset = value.partition('+')
    base = names[name] if name in names else int(name, 0)
    return base + int(offset or '0', 0)


def parse(path, target=DEFAULT):
    # type: (str, Target) -> tuple
    names, blocks, aliases = {}, [], {}
    pc = 0

    def substitute(match):
        # type: (object) -> str
        key = match.group(1)
        require(key in target.values, 'Missing operand ' + key)
        return str(target.values[key])

    with open(path) as src:
        for line in source_lines(src, target):
            line = re.sub(r'\$(\w+)', substitute, line)
            args = re.split(r'[ ,()]+', line.rstrip(')'))
            op = args.pop(0)
            if op in ('hook', 'extern', 'relay') or op.endswith(':'):
                key = op[:-1] if op.endswith(':') else args[0]
                require(key not in names and key not in aliases,
                        'Duplicate label ' + key)
                if op == 'hook':
                    require(key in target.hooks, 'Missing hook ' + key)
                    pc, limit = target.hooks[key]
                    blocks.append(Block(key, pc, limit, []))
                if op == 'extern':
                    require(key in target.extern, 'Missing external ' + key)
                    names[key] = target.extern[key]
                elif op == 'relay' and not target.relays:
                    aliases[key] = args[1]
                else:
                    names[key] = pc
                if op != 'relay' or not target.relays:
                    continue
                op, args = 'b', args[1:]
            blocks[-1].insns.append((pc, op, args))
            pc += 8 if op == 'addr' else 4
    for alias, label in aliases.items():
        names[alias] = names[label]
    require(set(target.extern).issubset(names) and
            set(b.name for b in blocks) == set(target.hooks),
            'Profile and source disagree')
    return names, blocks


def signed(value, bits):
    # type: (int, int) -> int
    bound = 1 << (bits - 1)
    require(-bound <= value < bound, 'Signed operand out of range')
    return value & (2 * bound - 1)


def operand(token, names):
    # type: (str, dict) -> int
    """Split an address into a high half and a signed D-form offset."""
    symbol, _, part = token.partition('@')
    if not part:
        return int(symbol, 0)
    address = resolve(symbol, names)
    require(0 <= address <= 0xFFFFFFFF, 'Address outside u32')
    if part == 'ha':
        return ((address + 32768) >> 16) & 65535
    require(part == 'l', 'Unknown address modifier ' + part)
    return ((address + 32768) & 65535) - 32768


def encode(pc, op, args, names):
    # type: (int, str, list, dict) -> list
    """Encode the small subset used here, including relative branches."""
    if op == 'blr':
        return [0x4E800020]
    if op == 'addr':
        reg, val = int(args[0]), resolve(args[1], names)
        require(0 < reg < 32 and 0 <= val <= 0xFFFFFFFF, 'Bad address')
        return [0x3C000000 | reg << 21 | (val >> 16),
                0x60000000 | reg << 21 | reg << 16 | (val & 65535)]
    if op in COND or op in ('b', 'bl'):
        disp = resolve(args[0], names) - pc
        require(disp % 4 == 0, 'Unaligned branch')
        if op in COND:
            return [COND[op] | signed(disp, 16)]
        return [0x48000000 | signed(disp, 26) | int(op == 'bl')]
    a = [operand(x, names) for x in args]
    reg = a[0]
    require(0 <= reg < 32, 'Invalid register')
    if op in MEM:
        require(0 < a[2] < 32, 'Invalid base register')
        return [MEM[op] << 26 | reg << 21 | a[2] << 16 | signed(a[1], 16)]
    if op == 'li':
        return [0x38000000 | reg << 21 | signed(a[1], 16)]
    if op == 'lis':
        require(0 <= a[1] <= 65535, 'High half out of range')
        return [0x3C000000 | reg << 21 | a[1]]
    if op == 'cmpwi':
        return [0x2C000000 | reg << 16 | signed(a[1], 16)]
    if op == 'cmplwi':
        require(0 <= a[1] <= 65535, 'Unsigned operand out of range')
        return [0x28000000 | reg << 16 | a[1]]
    if op == 'mflr':
        return [0x7C0802A6 | reg << 21]
    if op == 'mtlr':
        return [0x7C0803A6 | reg << 21]
    require(0 <= a[1] < 32, 'Invalid source register')
    if op == 'addi':
        return [0x38000000 | reg << 21 | a[1] << 16 | signed(a[2], 16)]
    if op == 'addis':
        return [0x3C000000 | reg << 21 | a[1] << 16 | signed(a[2], 16)]
    if op == 'cmplw':
        return [0x7C000040 | reg << 16 | a[1] << 11]
    if op == 'stbx':
        require(0 < a[1] and 0 <= a[2] < 32, 'Invalid index register')
        return [0x7C0001AE | reg << 21 | a[1] << 16 | a[2] << 11]
    if op == 'subf':
        require(0 <= a[2] < 32, 'Invalid minuend register')
        return [0x7C000050 | reg << 21 | a[1] << 16 | a[2] << 11]
    if op in ('divwu', 'mullw', 'fsubs', 'fdivs'):
        require(0 <= a[2] < 32, 'Invalid right operand')
        opcode = {'divwu': 0x7C000396, 'mullw': 0x7C0001D6,
                  'fsubs': 0xEC000028, 'fdivs': 0xEC000024}[op]
        return [opcode | reg << 21 | a[1] << 16 | a[2] << 11]
    if op == 'neg':
        return [0x7C0000D0 | reg << 21 | a[1] << 16]
    if op == 'mr':
        return [0x7C000378 | a[1] << 21 | reg << 16 | a[1] << 11]
    raise ValueError('Bad instruction ' + op)


def check_instruction(pc, op, args, names, words, high):
    # type: (int, str, list, dict, list, dict) -> None
    require(len(words) == (2 if op == 'addr' else 1), 'Wrong expansion')
    if op in COND or op in ('b', 'bl'):
        bits = 16 if op in COND else 26
        sign = 1 << (bits - 1)
        disp = ((words[0] & (2 * sign - 4)) ^ sign) - sign
        require(pc + disp == resolve(args[0], names) and
                words[0] & 3 == int(op == 'bl'), 'Bad branch at %08X' % pc)
    elif op == 'addr':
        require((words[0] & 65535) << 16 | (words[1] & 65535)
                == resolve(args[1], names), 'Bad absolute load')
    elif op == 'lis':
        high[args[0]] = words[0] & 65535
    elif op in MEM and args[1].endswith('@l'):
        address = resolve(args[1][:-2], names)
        require(high.get(args[2]) == (address + 32768) >> 16,
                'Incompatible high half at %08X' % pc)
    # A previous lis stops witnessing a signed low half on reassignment
    # or across a call. All address pairs in this source are local.
    if op in ('bl', 'b', 'blr'):
        high.clear()
    elif op in ('addr', 'lwz', 'lbz', 'lhz', 'li', 'mr', 'mflr', 'addi',
                'addis', 'subf', 'divwu', 'mullw', 'neg'):
        high.pop(args[0], None)
    elif op == 'stwu':
        high.pop(args[2], None)


def build(target=DEFAULT):
    # type: (Target) -> tuple
    target.validate()
    names, blocks = parse(os.path.join(HERE, 'loclac.ppc'), target)
    writes = []
    used = set(addr for addr, value in target.guards)
    used.update(range(target.caption, target.caption + 16, 4))
    used.update(target.routines.values())
    for row in target.callers:
        used.update(range(row[0], row[1], 4))
    for block in blocks:
        start, words, high = block.address, [], {}
        for pc, op, args in block.insns:
            require(pc == start + 4 * len(words), 'Bad PC')
            encoded = encode(pc, op, args, names)
            check_instruction(pc, op, args, names, encoded, high)
            words.extend(encoded)
        size = len(words) * 4
        require(0 < size <= block.limit, 'Overflow in ' + block.name)
        region = set(range(start, start + size, 4))
        require(not used.intersection(region), 'Overlap at ' + block.name)
        used.update(region)
        writes.append((start, words))
    if target.region != US:
        check_evidence(target, writes)
    return names, writes


def check_evidence(target, writes):
    # type: (Target, list) -> None
    expected = dict(target.routines)
    expected.update((k, row[0]) for k, row in target.hooks.items())
    expected.update((k, row[0]) for k, row in zip(CALLERS, target.callers))
    expected['caption'] = target.caption
    require(set(expected) == set(target.evidence),
            'Incomplete target evidence')
    lengths = {addr: 4 * len(words) for addr, words in writes}
    for key, address in expected.items():
        va, size, digest, used, ref = target.evidence[key]
        if key in target.hooks:
            limit = target.hooks[key][1]
            if key == 'lobby_net_update':
                limit = target.tail - address
            require(int(size, 16) == limit, 'Wrong extent for ' + key)
        extent = int(size, 16)
        require(extent % 4 == 0 and contains(target.text, address, extent),
                'Invalid evidence extent for ' + key)
        if key in CALLERS:
            require(address + extent == target.callers[CALLERS.index(key)][1],
                    'Wrong caller extent')
        require(int(va, 16) == address and
                int(used, 16) == lengths.get(address, 0) and
                int(size, 16) >= int(used, 16) and len(digest) == 64,
                'Unverified span for ' + key)


def offset(address):
    # type: (int) -> int
    require(0x80000000 <= address < 0x81000000 and address % 4 == 0,
            'Invalid Gecko address')
    return address - 0x80000000


def ordered_writes(writes, target):
    # type: (list, Target) -> list
    """Install the City entry branch after the code it calls."""
    ordered = sorted(writes, key=lambda pair: pair[0] == target.marker)
    marker, branch = ordered[-1]
    require(marker == target.marker and len(branch) == 1 and
            branch[0] & 0xFC000003 == 0x48000000, 'No City branch')
    return ordered


def gecko(writes, target=DEFAULT):
    # type: (list, Target) -> str
    rows = [(0xE0000000, 0x80008000)]
    for address, word in target.guards:
        rows.append((offset(address) | 0x20000000, word))
    ordered = ordered_writes(writes, target)
    marker, branch = ordered[-1]
    rows.append((0x22000000 | offset(marker), branch[0]))
    for address, words in ordered:
        start = offset(address)
        offset(address + len(words) * 4 - 4)
        if len(words) == 1:
            rows.append((0x04000000 | start, words[0]))
        else:
            rows.append((0x06000000 | start, len(words) * 4))
            padded = words + ([0] if len(words) % 2 else [])
            rows.extend(zip(padded[::2], padded[1::2]))
    rows.append((0xE0000000, 0x80008000))
    require(len(rows) * 8 <= 3200, 'Over the build budget for Gecko lines')
    return ''.join('%08X %08X\n' % row for row in rows)


def sections(data):
    # type: (bytes) -> list
    require(len(data) >= 256, 'Short DOL header')
    slots = [struct.unpack_from('>18I', data, i) for i in (0, 72, 144)]
    result = []
    for i, (off, va, size) in enumerate(zip(*slots)):
        if not size:
            continue
        require(256 <= off <= len(data) - size and
                (off | va | size) % 4 == 0 and
                0x80000000 <= va and va + size <= 0x81800000,
                'Invalid section extent')
        for _, other, base, n in result:
            require((off + size <= other or other + n <= off) and
                    (va + size <= base or base + n <= va), 'DOL overlap')
        result.append((i, off, va, size))
    return result


def verify_dol(path, writes, target=DEFAULT):
    # type: (str, list, Target) -> None
    with open(path, 'rb') as exe:
        data = exe.read()
    digest = hashlib.sha1(data).hexdigest()
    require(digest == target.sha1, 'Unsupported main.dol SHA-1 ' + digest)
    if target.sha256:
        require(hashlib.sha256(data).hexdigest() == target.sha256,
                'Unsupported main.dol SHA-256')
    folder = os.path.dirname(os.path.abspath(path))
    headers = [os.path.join(folder, 'boot.bin')]
    if os.path.basename(folder).lower() == 'sys':
        headers.append(os.path.join(folder, '..', 'disc', 'header.bin'))
    for boot in headers:
        if os.path.isfile(boot):
            with open(boot, 'rb') as header:
                require(header.read(8) == target.header, 'Wrong disc header')
    slots = sections(data)
    text = [(va, va + size) for i, _, va, size in slots if i < 7]
    bss, length, entry = struct.unpack_from('>III', data, 216)
    require(text == target.text and (bss, length) == target.bss and
            contains(text, entry, 4) and entry % 4 == 0, 'Wrong DOL layout')
    for address, size in target.data.values():
        for _, _, base, n in slots:
            require(address + size <= base or address >= base + n,
                    'Global overlaps file data')

    def read(va, size):
        # type: (int, int) -> bytes
        for i, off, base, n in slots:
            if i < 7 and base <= va and va + size <= base + n:
                start = off + va - base
                return data[start:start + size]
        raise ValueError('Unmapped text at %08X' % va)

    def word(va):
        # type: (int) -> int
        return struct.unpack('>I', read(va, 4))[0]

    for va, words in writes:
        read(va, 4 * len(words))
    read(target.caption, 16)
    for va, value in target.guards[2:]:
        require(word(va) == value, 'Guard mismatch at %08X' % va)
    for key, row in target.evidence.items():
        va, size, digest, used, ref = row
        address = int(va, 16)
        raw = read(address, int(size, 16))
        require(hashlib.sha256(raw).hexdigest() == digest,
                'Fingerprint mismatch for ' + key)
        if ref:
            pc = int(ref, 16)
            x = word(pc)
            require(x >> 26 == 18 and x & 2 == 0 and
                    (x & 0x03FFFFFC) == ((address - pc) & 0x03FFFFFC),
                    'Bad retail reference for ' + key)
    if target.region == JP:
        high = word(0x803A2D58)
        low = word(0x803A2D64)
        require(high >> 16 == 0x3C60 and low >> 16 == 0x3863 and
                ((high & 65535) << 16) + (low & 32767) - (low & 32768)
                == target.routines['onSessionJoined'], 'Bad join callback')
    query = target.hooks['isServerSelectState'][0]
    for row in target.callers:
        sites = tuple(pc + 4 for pc in range(row[0], row[1], 4)
                      if word(pc) == 0x48000001 | ((query - pc) & 0x03FFFFFC))
        require(sites == row[2:], 'Quest call sites disagree')
    require(writes == build(target)[1], 'Unexpected writes')
    sys.stderr.write('Reference DOL, text ranges and guards match.\n')


def artifacts(target, lines):
    # type: (Target, str) -> dict
    return {target.region + '-LocLac-Solo-v9.txt': lines.encode('ascii'),
            target.region + '.ini':
            ('[Gecko]\n$' + target.title + '\n' + lines).encode('ascii')}


def publish(directory, files):
    # type: (str, dict) -> None
    if not os.path.isdir(directory):
        os.makedirs(directory)
    pending = []
    try:
        for name, data in files.items():
            with tempfile.NamedTemporaryFile(dir=directory, delete=False) as f:
                pending.append((f.name, os.path.join(directory, name)))
                f.write(data)
        for temp, dest in pending:
            if os.name == 'nt' and not hasattr(os, 'replace'):
                import ctypes
                move = ctypes.windll.kernel32.MoveFileExW
                encoding = sys.getfilesystemencoding()
                require(move(temp.decode(encoding), dest.decode(encoding), 1),
                        'Move failed')
            else:
                getattr(os, 'replace', os.rename)(temp, dest)
    finally:
        for temp, _ in pending:
            if os.path.exists(temp):
                os.unlink(temp)


def main():
    # type: () -> None
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', choices=REGIONS, default=US)
    parser.add_argument('--check', metavar='MAIN.DOL')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--emit', action='store_true')
    mode.add_argument('--out', metavar='DIRECTORY',
                      help='write TXT and disabled INI together')
    args = parser.parse_args()
    target = Target(args.target)
    _, writes = build(target)
    lines = gecko(writes, target)
    if args.check:
        verify_dol(args.check, writes, target)
    if args.emit:
        if os.name == 'nt':
            import msvcrt
            msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
        getattr(sys.stdout, 'buffer', sys.stdout).write(lines.encode('ascii'))
    elif args.out:
        publish(args.out, artifacts(target, lines))
    elif not args.check:
        print('%s, %d functions, %d bytes in the Gecko list' %
              (target.title, len(writes), 8 * lines.count('\n')))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, IOError, OSError) as exc:
        sys.exit(str(exc))

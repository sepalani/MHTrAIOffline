"""Independent GNU PowerPC assembly and regional retail checks."""
from __future__ import print_function

import argparse
import os
import re
import shutil
import struct
import subprocess
import tempfile

import build
from targets import HERE, JP, PAL, US, Target, read_json, require, source_lines
from test_patch import install


def retail(path, target):
    # type: (str, Target) -> dict
    """Derive data operands from retail instructions, independently of JSON."""
    with open(path, 'rb') as exe:
        data = exe.read()

    slots = build.sections(data)

    def word(pc):
        # type: (int) -> int
        for _, offset, base, size in slots:
            if base <= pc <= base + size - 4:
                return struct.unpack_from('>I', data, offset + pc - base)[0]
        raise ValueError('Unmapped retail word at %08X' % pc)

    def low(pc):
        # type: (int) -> int
        return (word(pc) & 65535) - ((word(pc) & 32768) << 1)

    def pair(pc, gap=4):
        # type: (int, int) -> int
        return ((word(pc) & 65535) << 16) + low(pc + gap)

    if target.region == JP:
        return japanese(data, slots, word, low, pair, target)

    sda = ((word(0x80006504) & 65535) << 16) | (word(0x80006508) & 65535)
    addresses = dict(system_w=pair(0x803A1764), lobby_w=pair(0x803A1758),
                     lobby_state_block=pair(0x8044DB4C),
                     lobby_hunter_cards=pair(0x803769F4),
                     net_ctrl_work=pair(0x8044D634),
                     net_ctrl_slot=sda + low(0x8044D63C),
                     net_profile_table=pair(0x8044D6BC),
                     frame_counter=sda + low(0x800402A4),
                     sys_loading=pair(0x800D0F88))
    require(addresses['net_ctrl_work'] == pair(0x8044DC78) and
            addresses['net_ctrl_slot'] == sda + low(0x8045169C) and
            addresses['frame_counter'] == sda + low(0x8021F0E0) and
            pair(0x8042A4B4) == 0x8042A338, 'Retail pointer chain')
    require(pair(0x80041A3C) == 0x803A1418 and
            pair(0x80041A50) == 0x8021F40C, 'Mode dispatcher')
    require(low(0x8044DB58) == 0x2EB8 and low(0x80376A08) == 0x130 and
            low(0x8044DB44) == 40 and low(0x8044DB3C) + 65536 == 0xC3C4 and
            low(0x8042B8EC) + 65536 == 0xC151 and
            low(0x8044E2D8) + 65536 == 0x85E0 and
            low(0x80452428) == 3000, 'Retail structure mismatch')
    r2 = ((word(0x800064FC) & 65535) << 16) | (word(0x80006500) & 65535)
    rate = struct.unpack_from('>f', data, 0x65A3C0 + r2 - 0x80797F60 +
                              low(0x8021F0CC))[0]
    require(rate == 30.0, 'Unexpected game clock multiplier')
    for key, address in addresses.items():
        require(address == target.extern[key], 'Bad retail global ' + key)
    return addresses


def japanese(data, slots, word, low, pair, target):
    # type: (bytes, list, object, object, object, Target) -> dict
    """Recover JP witnesses and check references in the original image."""
    def absolute(pc):
        # type: (int) -> int
        return ((word(pc) & 65535) << 16) | (word(pc + 4) & 65535)

    r2, r13 = absolute(0x80004224), absolute(0x8000422C)
    require((r2, r13) == (0x808A93C0, 0x808A4880), 'JP startup')
    addresses = dict(system_w=pair(0x802C98BC, 8),
                     lobby_w=pair(0x802C98C0, 16),
                     lobby_state_block=pair(0x80397B74, 8),
                     lobby_hunter_cards=pair(0x80271B30, 8),
                     net_ctrl_work=pair(0x803976C4),
                     net_ctrl_slot=r13 + low(0x803976D8),
                     net_profile_table=pair(0x8039769C, 12),
                     frame_counter=r13 + low(0x80033084),
                     sys_loading=pair(0x802BE21C))
    for key, address in addresses.items():
        require(address == target.extern[key], 'Bad JP global ' + key)
    require(pair(0x802A5FC0, 8) == 0x802C9594 and
            pair(0x802A5FF4, 8) == 0x802700A4 and
            pair(0x803A2D58, 12) == 0x803A2C00 and
            pair(0x80397D48) == addresses['net_ctrl_work'] and
            r13 + low(0x8039BA94) == addresses['net_ctrl_slot'] and
            r13 + low(0x802695C8) == addresses['frame_counter'] and
            word(r2 + low(0x80269584)) == 0x41F00000 and
            pair(0x801F9824, 8) == 0x8073FB88 and
            r13 + low(0x801F9834) == 0x808A02C0, 'JP pointer chain')
    # A mix of literal lengths, signed SDA operands and upper-half offsets.
    witnesses = {
        0x80397750: 360, 0x803A2C68: 620, 0x80397B80: 11920,
        0x80397B54: 40, 0x80397B58: -9760, 0x80397D20: -16400,
        0x8039D21C: 25316, 0x8039D220: 29832, 0x8039D784: 10,
        0x80396498: -32504, 0x80396668: 29864, 0x803966D0: 256,
        0x803A422C: -16387, 0x803A3BE0: -16385, 0x8039C0C4: -16936,
        0x803A2C0C: -30152, 0x8039C224: -30144, 0x8039C218: -30141,
        0x8039E2B8: 3000, 0x8039C068: -29604, 0x803997A8: 3,
        0x802896F4: 8, 0x8022101C: 68, 0x80419388: 92,
        0x802711B0: 304, 0x80271230: 292, 0x80271268: 36,
        0x80271248: 7400, 0x80271250: 7411, 0x80271260: 1499,
        0x803A3430: 400, 0x803A3454: 72, 0x803A345C: 408,
        0x803A348C: 484, 0x803A34B4: 612, 0x803A2E18: 8,
        0x802AAB80: -17352, 0x802AABA4: -17344,
        0x804121CC: 2888, 0x80412488: 7373, 0x804195A8: 7373,
        0x80256F80: 302, 0x80252A2C: 303, 0x802C9F60: 300,
        0x802A1770: 32, 0x80243330: 2, 0x80243314: 21,
    }
    for pc, value in witnesses.items():
        require(low(pc) == value, 'JP operand mismatch at %08X' % pc)
    require(word(0x80414E0C) == 0x480011A8 and
            word(pair(0x80415FBC, 12) + low(0x80415FD8)) == 0x6E657477 and
            word(pair(0x804147F0, 12) + low(0x8041480C)) == 0x73797374 and
            word(word(pair(0x80414E6C, 28))) == 0x64617461, 'Save paths')
    # Data 1 has 12-byte exception index records with exact function sizes.
    extents = {}
    interiors = {}
    for key, row in target.evidence.items():
        entry, length = int(row[0], 16), int(row[1], 16)
        if key != 'caption':
            extents[entry] = length
        if key in target.hooks:
            for pc in range(entry + 4, entry + length, 4):
                interiors[pc] = entry
    matched = set()
    calls = []
    for slot, offset, base, length in slots:
        if slot == 8:
            for i in range(offset, offset + length - 11, 12):
                entry, size = struct.unpack_from('>II', data, i)
                if entry in extents:
                    require(size == extents[entry], 'Bad exception extent')
                    matched.add(entry)
        if slot >= 7:
            continue
        for i in range(0, length, 4):
            w = struct.unpack_from('>I', data, offset + i)[0]
            if w >> 26 not in (16, 18):
                continue
            pc = base + i
            sign = 1 << (15 if w >> 26 == 16 else 25)
            dst = (0 if w & 2 else pc) + (w & (sign - 4)) - (w & sign)
            if dst == 0x8039BA94:
                require(w >> 26 == 18 and w & 3 == 1, 'Unexpected JP caller')
                calls.append(pc + 4)
            if dst in interiors:
                entry = interiors[dst]
                require(entry <= pc < entry + extents[entry],
                        'External branch into hook at %08X' % dst)
    require(len(matched) == 85, 'JP exception index')
    for entry, size in extents.items():
        if entry not in matched and entry != 0x80414E0C:
            require(word(entry + size - 4) == 0x4E800020, 'JP leaf end')
    other = read_json('test_jp')['other_lrs']
    local = [lr for row in target.callers for lr in row[2:]]
    require(calls == sorted(local + [int(v, 16) for v in other]) and
            len(calls) == 117, 'JP caller inventory')
    return addresses


def assemble(target, addresses, prefix, directory):
    # type: (Target, dict, str, str) -> dict
    """Let GNU as place labels and GNU ld relocate branches across hooks."""
    symbols, assembly, script = [], [], []
    actual = {}
    if target.region != US:
        for name, row in target.evidence.items():
            addresses[name] = int(row[0], 16)
            for i in range(0, int(row[3], 16), 4):
                actual[addresses[name] + i] = None
    else:
        addresses.update(target.extern)
        addresses.update((k, row[0]) for k, row in target.hooks.items())
    for name in sorted(target.extern):
        if name in target.routines:
            symbols.append('%s = 0x%08X;' % (name, addresses[name]))
        else:
            assembly.append('.set %s,0x%08X' % (name, addresses[name]))
    with open(os.path.join(HERE, 'loclac.ppc')) as source:
        for line in source_lines(source, target):
            if line.startswith('extern '):
                continue
            line = re.sub(r'\$(\w+)', lambda m: str(target.values[m.group(1)]),
                          line)
            if line.startswith('hook '):
                name = line.split()[1]
                assembly.extend(['.section .%s,"ax"' % name, name + ':'])
                script.append((addresses[name], name))
            elif line.startswith('relay '):
                _, name, dest = line.split()
                if target.relays:
                    assembly.extend([name + ':', 'b ' + dest])
                else:
                    assembly.append('.set %s,%s' % (name, dest))
            elif line.startswith('addr '):
                reg, value = line[5:].split(',')
                assembly.extend(['lis %s,(%s)@h' % (reg, value),
                                 'ori %s,%s,(%s)@l' % (reg, reg, value)])
            else:
                assembly.append(line)
    symbols.append('SECTIONS {')
    for address, name in sorted(script):
        symbols.append('.%s 0x%08X : { *(.%s) }' % (name, address, name))
    symbols.append('}')
    for filename, lines in [('code.s', assembly), ('map.ld', symbols)]:
        with open(os.path.join(directory, filename), 'w') as stream:
            stream.write('\n'.join(lines) + '\n')
    for cmd in [('as', '-mgekko', '-mbig', '-o', 'code.o', 'code.s'),
                ('ld', '-T', 'map.ld', '-o', 'code.elf', 'code.o'),
                ('objcopy', '-O', 'binary', 'code.elf', 'code.bin')]:
        subprocess.check_call([prefix + cmd[0]] + list(cmd[1:]), cwd=directory)
    with open(os.path.join(directory, 'code.bin'), 'rb') as binary:
        image = binary.read()
    base = min(script)[0]
    for i in range(0, len(image), 4):
        word = struct.unpack_from('>I', image, i)[0]
        if word:
            require(target.region == US or base + i in actual,
                    'Unexpected instruction at %08X' % (base + i))
            actual[base + i] = word
    return actual


def main():
    # type: () -> None
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dol', help='Selected retail main.dol')
    parser.add_argument('--target', choices=[PAL, JP], default=PAL)
    parser.add_argument('--prefix', default='powerpc-eabi-')
    args = parser.parse_args()
    for region in ((US, PAL) if args.target == PAL else (JP,)):
        target = Target(region)
        _, writes = build.build(target)
        addresses = {}
        if region != US:
            build.verify_dol(args.dol, writes, target)
            addresses = retail(args.dol, target)
        directory = tempfile.mkdtemp()
        try:
            expected = assemble(target, addresses, args.prefix, directory)
        finally:
            shutil.rmtree(directory)
        decoded = install(build.gecko(writes, target), dict(target.guards))
        require(set(expected) == set(decoded), 'Different write intervals')
        for pc, word in expected.items():
            require(decoded[pc] == word, 'Word mismatch at %08X' % pc)
        print('%s: GNU assembly matches all %d words' % (region, len(decoded)))


if __name__ == '__main__':
    main()

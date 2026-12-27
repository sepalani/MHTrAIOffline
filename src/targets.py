"""Disc-specific facts and derived operands for the shared PPC source."""
from __future__ import print_function

import hashlib
import json
import os
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
US = 'RMHE08'
PAL = 'RMHP08'
JP = 'RMHJ08'
IDENTITIES = {US: (0, 0), PAL: (0, 0), JP: (0, 0)}
REGIONS = (US, PAL, JP)
# Pin the reviewed maps even when building without disc files.
JP_PROFILE = 'bf3b924f6a160db331da4db2e575d0719f71c5621de8feb465d231a9f4a604d1'
JP_EVIDENCE = ('d9607d3a106f9830ebd8e9621bede4ae'
               'de55dac23f08e2eda415cd1e37e89b79')
MARKER = 'game_mode_sub_state_set1'
CALLERS = ('pickup', 'quest_element_finish', 'quest_main_step',
           'quest_special_element_step', 'quest_supply_drop_step')


def require(ok, message):
    # type: (bool, str) -> None
    if not ok:
        raise ValueError(message)


def read_json(name):
    # type: (str) -> dict
    with open(os.path.join(HERE, name + '.json'), 'rb') as src:
        return json.loads(src.read().decode('ascii'))


def numbers(row):
    # type: (list) -> tuple
    return tuple(int(item, 16) for item in row)


def contains(ranges, start, size):
    # type: (list, int, int) -> bool
    return size > 0 and any(lo <= start and start + size <= hi
                            for lo, hi in ranges)


def fingerprint(data):
    # type: (dict) -> str
    raw = json.dumps(data, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(raw.encode('ascii')).hexdigest()


def source_lines(source, target):
    # type: (object, Target) -> object
    """Select the regional portions before either assembler sizes labels."""
    active = True
    conditional = False
    for raw in source:
        line = raw.partition('#')[0].strip()
        if line in ('if_jp', 'if_west'):
            require(not conditional, 'Nested source condition')
            conditional = True
            active = (target.region == JP) == (line == 'if_jp')
        elif line == 'endif':
            require(conditional, 'Unexpected endif')
            conditional = False
            active = True
        elif active and line:
            yield line
    require(not conditional, 'Unclosed source condition')


class Target(object):
    """No inheritance between discs. All numeric map strings are hex."""

    def __init__(self, region):
        # type: (str) -> None
        require(region in REGIONS, 'Unknown target')
        p = read_json(region)
        try:
            self.load(region, p)
        except (KeyError, TypeError, IndexError) as error:
            raise ValueError('Incomplete %s profile: %s' % (region, error))

    def load(self, region, p):
        # type: (str, dict) -> None
        require((p['id'], p['disc'], p['revision']) ==
                (region,) + IDENTITIES[region],
                'Unexpected disc identity')
        if region == JP:
            require(fingerprint(p) == JP_PROFILE, 'Unreviewed JP profile')
        self.region = region
        self.title = p['title']
        self.sha1 = p['sha1']
        self.sha256 = p['sha256'] if region != US else None
        self.header = region.encode('ascii') + struct.pack(
            'BB', p['disc'], p['revision'])
        self.guards = [(0x80000000 + 4 * i, word) for i, word in
                       enumerate(struct.unpack('>II', self.header))]
        self.guards.extend(sorted(numbers(pair) for pair in
                                  p['guards'].items()))
        self.text = [numbers(pair) for pair in p['text']]
        self.bss = numbers(p['bss'])
        self.protected = ([numbers(row) for row in p['protected'].values()]
                          if region != US else [])
        self.hooks = {k: numbers(v) for k, v in p['hooks'].items()}
        self.marker = self.hooks[MARKER][0]
        self.relays = p['relays']
        self.routines = {k: int(v, 16) for k, v in p['routines'].items()}
        self.data = {k: numbers(v) for k, v in p['globals'].items()}
        self.caption, size, self.tail = numbers(p['scratch']['caption'])
        self.extern = dict(self.routines)
        self.extern.update((k, v[0]) for k, v in self.data.items())
        self.extern['caption'] = self.caption
        self.callers = [numbers(p['callers'][k]) for k in CALLERS]
        counts = (73, 27) if region == JP else (76, 29)
        require((len(self.hooks), len(self.routines), len(self.data),
                 len(self.guards), size) == counts + (9, 5, 16),
                'Incomplete target map')
        self.values = self.operands(p)
        self.evidence = (read_json(region + '-evidence')
                         if region != US else {})
        self.validate()

    def validate(self):
        # type: () -> None
        if self.region == JP:
            require(fingerprint(self.evidence) == JP_EVIDENCE,
                    'Unreviewed JP evidence')
        start, limit = self.hooks['lobby_net_update']
        require(start + limit <= self.caption <= self.tail - 16 and
                self.caption % (16 if self.region != US else 4) == 0 and
                contains(self.text, start, self.tail - start),
                'Invalid caption reservation')
        for address, word in self.guards[2:]:
            require(address % 4 == 0 and contains(self.text, address, 4)
                    and 0 <= word <= 0xFFFFFFFF, 'Invalid guard')
        for address in self.routines.values():
            require(address % 4 == 0 and contains(self.text, address, 4),
                    'Invalid routine')
        base, length = self.bss
        spans = sorted(self.data.values())
        for (a, n), (start, _) in zip(spans, spans[1:]):
            require(a + n <= start, 'Overlapping globals')
        for address, size in spans:
            require(address % 4 == 0 and
                    contains([(base, base + length)], address, size),
                    'Invalid global')
        for address, limit in self.hooks.values():
            require((address | limit) % 4 == 0 and
                    contains(self.text, address, limit), 'Invalid hook')
            for lo, hi in self.protected:
                require(address >= hi or address + limit <= lo,
                        'Protected code overlap')

    def operands(self, p):
        # type: (dict) -> dict
        f = dict(p['fields'])
        ctrl = self.extern['net_ctrl_work']
        profile = self.extern['net_profile_table']
        require(profile == ctrl + self.data['net_ctrl_work'][1],
                'Unexpected controller layout')
        ticks = p['seconds'] * p['updates']
        require(0 < ticks < (1 << 23), 'Clock mantissa overflow')
        f.update(seconds=p['seconds'], ticks=ticks,
                 ticks_float=struct.unpack('>I', struct.pack('>f', ticks))[0],
                 active_delta=f['peer_active'] - f['peer_list'],
                 to_downloads=f['downloads'] - f['peer_list'],
                 to_mode=f['controller_mode'] - f['self_id'],
                 to_lobby=-f['lobby_name'],
                 to_lobby_name=f['lobby_name'] - f['lobby_id'],
                 to_count=ctrl + f['party_count'] - profile,
                 to_profile=profile - ctrl - 0x8000,
                 upper_count=f['party_count'] - 0x8000,
                 upper_closing=f['closing'] - 0x8000,
                 upper_request=f['request'] - 0x8000,
                 name_limit=f['name_bytes'] - 1,
                 name_end=f['self_name'] + f['name_bytes'] - 1,
                 id_tail=f['self_id'] + 4,
                 to_owner=f['board_owner'] - f['board_text'],
                 to_owner_name=f['owner_name'] - f['board_owner'],
                 download_bytes=4 * f['download_slots'])
        ordered = sorted((row[0], row[1]) for row in self.callers)
        require(all(a[1] <= b[0] for a, b in zip(ordered, ordered[1:])),
                'Overlapping quest callers')
        # Pickup is independently addressed and follows the quest unit on JP.
        previous = 0
        for i, row in enumerate(self.callers):
            start, stop = row[:2]
            origin = start + 4
            require((start | stop) % 4 == 0 and
                    contains(self.text, start, stop - start) and row[2:] and
                    all(origin <= lr < stop and lr % 4 == 0 for lr in row[2:]),
                    'Invalid quest caller ' + CALLERS[i])
            f['origin%d' % i] = origin if i < 2 else previous - origin
            f['width%d' % i] = stop - origin
            require(stop - origin <= 65535 and
                    (i < 2 or -32768 <= previous - origin < 0),
                    'Quest window out of range')
            previous = origin
        return f

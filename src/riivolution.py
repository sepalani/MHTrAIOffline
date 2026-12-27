"""Package the v9 Gecko payloads as standalone Riivolution memory patches."""
from __future__ import print_function

import io
import os
import struct
import zipfile

import build
from targets import HERE, REGIONS, Target, require

ROOT = os.path.dirname(HERE)
ARCHIVE = 'LocLac-Solo-v9-Riivolution.zip'


def xml(target, writes):
    # type: (Target, list) -> bytes
    game = target.region
    disc, version = struct.unpack('BB', target.header[6:])
    # Riivolution applies these once before startup. Its "original" check
    # is local to one write and cannot gate the entire list like Gecko.
    memory = []
    for address, words in build.ordered_writes(writes, target):
        for i in range(0, len(words), 16):
            value = ''.join('%08X' % w for w in words[i:i + 16])
            memory.append('    <memory offset="0x%08X" value="%s" />' %
                          (address + 4 * i, value))
    template = """<wiidisc version="1">
  <id game="{game}" developer="{maker}" disc="{disc}" version="{version}">
    <region type="{region}" />
  </id>
  <options>
    <section name="Monster Hunter Tri">
      <option name="Loc Lac Solo v9" default="0">
        <choice name="SD copy">
          <patch id="loclac-{id}" />
          <patch id="save-{id}" />
        </choice>
        <choice name="Wii save">
          <patch id="loclac-{id}" />
        </choice>
      </option>
    </section>
  </options>
  <patch id="save-{id}">
    <savegame external="/LocLacSolo/v9/{id}" clone="true" />
  </patch>
  <patch id="loclac-{id}">
{memory}
  </patch>
</wiidisc>
"""
    return template.format(game=game[:3], maker=game[4:], region=game[3],
                           disc=disc, version=version, id=game,
                           memory='\n'.join(memory)).encode('ascii')


def bundle(files):
    # type: (dict) -> bytes
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
        with open(os.path.join(ROOT, 'RIIVOLUTION.txt'), 'rb') as guide:
            archive.writestr(zipfile.ZipInfo('RIIVOLUTION.txt'), guide.read())
        for name in sorted(files):
            archive.writestr(zipfile.ZipInfo('riivolution/' + name),
                             files[name], zipfile.ZIP_DEFLATED)
    return data.getvalue()


def build_files():
    """Derive both formats from the same writes for each disc."""
    dolphin, patches = {}, {}
    for game in REGIONS:
        target = Target(game)
        _, writes = build.build(target)
        dolphin.update(build.artifacts(target, build.gecko(writes, target)))
        patches[game + '-LocLac-Solo-v9.xml'] = xml(target, writes)
    return dolphin, patches, {ARCHIVE: bundle(patches)}


def main():
    """Keep the original Wii-only command for existing Gecko builds."""
    out = os.path.join(ROOT, 'out')
    dolphin, patches, package = build_files()
    for name, expected in dolphin.items():
        if name.endswith('.txt'):
            with open(os.path.join(out, name), 'rb') as src:
                require(src.read().splitlines() == expected.splitlines(),
                        'Gecko TXT differs from the build for ' + name)
    build.publish(os.path.join(out, 'riivolution'), patches)
    build.publish(out, package)
    print(os.path.join(out, ARCHIVE))


if __name__ == '__main__':
    main()

"""Rebuild or verify all Loc Lac Solo files in out/."""
from __future__ import print_function

import argparse
import io
import os
import sys
import zipfile

import build
import riivolution
from targets import HERE, REGIONS, require

OUT = os.path.join(os.path.dirname(HERE), 'out')


def contents(data):
    # Compare the entries, since ZIP compression can vary across platforms.
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return sorted((entry.filename, archive.read(entry))
                      for entry in archive.infolist())


def check(directory, files):
    for name, expected in files.items():
        path = os.path.join(directory, name)
        with open(path, 'rb') as stream:
            actual = stream.read()
        if name == riivolution.ARCHIVE:
            actual, expected = contents(actual), contents(expected)
        require(actual == expected, 'Out of date: ' + path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true',
                        help='compare existing files without writing them')
    args = parser.parse_args()
    dolphin, xml, package = riivolution.build_files()
    process = check if args.check else build.publish
    process(OUT, dolphin)
    process(os.path.join(OUT, 'riivolution'), xml)
    process(OUT, package)
    print('%s Dolphin and Riivolution files for %s' %
          ('Verified' if args.check else 'Built', ', '.join(REGIONS)))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, IOError, OSError, zipfile.BadZipfile) as exc:
        sys.exit(str(exc))

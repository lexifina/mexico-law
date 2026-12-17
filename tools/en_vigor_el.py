"""Prints the law of Mexico as it stood on a given day, read from this repository's history.

    python tools/en_vigor_el.py 2026-10-07 constitucion art-082   # art. 82 the day before reform 285 took effect
    python tools/en_vigor_el.py 2026-10-08 constitucion 82        # the same article, by number, as amended
    python tools/en_vigor_el.py 2010-01-01 constitucion           # the whole Constitution on 1 January 2010
    python tools/en_vigor_el.py --law 2020-01-01 constitucion 41  # also name the decree behind that wording

A thin wrapper around tools/on.py: the version is chosen by each commit's `In-force:` trailer, never by its commit
date, and branches named wip* are ignored. A bare article number (`82`) means the article of the body of the act
(`art-082`), not a transitional provision. Standard library only.
"""
import re
import runpy
import subprocess
import sys
from pathlib import Path


def folders(act: str) -> list[str]:
    """The act's folder now (data/paths.json: ley/1970/ley-federal-del-trabajo, ley/ley-de-hidrocarburos, ...) and
    the folder it had before the layout moves (named by its id), which older commits hold."""
    import json
    out = subprocess.run(['git', 'show', 'main:data/paths.json'], capture_output=True, text=True, encoding='utf-8')
    try:
        now = json.loads(out.stdout).get('paths', {}).get(act) if out.returncode == 0 else None
    except ValueError:
        now = None
    return [now, act] if now else [act]


def article(act: str, unit: str) -> str:
    m = re.fullmatch(r'(\d+)(-?[a-z-]*)', unit)
    if not m:
        return unit
    dirs = folders(act)
    files = set()
    for ref in ('main', 'futuro'):
        out = subprocess.run(['git', 'ls-tree', '-r', '--name-only', ref, *[f'{d}/' for d in dirs]],
                             capture_output=True, text=True, encoding='utf-8')
        files.update(out.stdout.split())
    suffix = '-' + m.group(2).lstrip('-') if m.group(2) else ''
    for width in (3, 4):
        key = f'art-{int(m.group(1)):0{width}d}{suffix}'
        if any(f'{d}/{key}.md' in files for d in dirs):
            return key
    return unit


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    args = [a for a in sys.argv[1:] if a != '--law']
    if len(args) == 3:
        i = len(sys.argv) - 1 - sys.argv[::-1].index(args[2])
        sys.argv[i] = article(args[1], args[2])
    sys.argv[0] = str(Path(__file__).with_name('on.py'))
    runpy.run_path(sys.argv[0], run_name='__main__')

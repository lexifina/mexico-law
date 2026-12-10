"""Give every article its own file: correction commits for articles the text split filed inside another article's file.

    python -X utf8 tools/split_articles.py [--write] [--now YYYY-MM-DDTHH:MM:SSZ]

Splitting the Cámara's text into provisions recognised "Artículo 999.-", "Artículo 195-Z.-" or "Artículo 78 Decies.-"
as article headings but not "Artículo 1,000.-" (the Ordenanza General de la Armada writes its thousands with a comma),
"Artículo 195-Z-1." (a second suffix), "Artículo 58-1." (a number after the dash), "Artículo 78 Undecies." and the
other Latin ordinals past "Decies" or "Octavus", "Artículo 56 Bis" with no punctuation after it, or "Artículo 26-LL.-".
Each such article stayed inside the file of the article before it. This tool applies the corrected rule to the text
main published: in an article's file (art-*.md), a line after the first that starts "Artículo", "ARTÍCULO",
"ARTICULO" or "Art." and an article number is the heading of another article, which runs to the next such line. Lines
after a heading of transitional provisions ("DISPOSICIONES TRANSITORIAS", "Transitorios") are left where they are.
Every word stays: the article's file keeps its own text, and each article found inside it gets the file its number
gives (art-1000.md, art-195-z-1.md, art-058-1.md, art-078-undecies.md, art-056-bis.md, art-026-ll.md).

It reads every version of every act (tools/on.py: history and Reader) and, for each act whose files held such
articles, appends correction commits in the reading format tools/on.py describes: one per run of versions whose
corrected files are the same, Kind: correction, In-force, Corrects (<act> <from>..<to>, open "<from>.." for the
newest version), Supersedes, Reason, Act-path and one Files line per file. The tip then holds the newest version's
corrected files. Without --write it prints what it would do. With --write it adds the commits to main (plain
git plumbing with an index inside .git; nothing is rewritten) and a documentation commit with the acts' README.md
rows and data/versions.json unit counts. A second run finds nothing to correct and adds nothing."""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import unicodedata
import zoneinfo
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import on  # noqa: E402

HEAD_RE = re.compile(r'^(?:Artículo|ARTÍCULO|ARTICULO|Art\.)\s+[0-9]')
TRANS_RE = re.compile(r'^(?:disposiciones |artículos |articulos )?transitori(?:o|a)s?\b.{0,40}$', re.I)
LATIN = sorted(('bis', 'ter', 'quater', 'quáter', 'quat', 'quinquies', 'quintes', 'sexies', 'sexíes', 'sexties',
                'septies', 'octies', 'octavus', 'nonies', 'novenus', 'decies', 'undecies', 'duodecies', 'terdecies',
                'tredecies', 'quaterdecies', 'quatuordecies', 'quindecies', 'quinquiesdecies', 'sexdecies',
                'sexiesdecies', 'septdecies', 'septiesdecies', 'octodecies', 'octiesdecies', 'novodecies',
                'noviesdecies', 'novendecies', 'vicies'), key=len, reverse=True)
TOKEN_RE = re.compile(r'^(?:Artículo|ARTÍCULO|ARTICULO|Art\.)\s+(?P<n>\d{1,2},\d{3}|\d+)(?:[oº°]\.?)?'
                      r'(?P<dash>(?:-(?:[A-Z]{1,3}|\d+))(?:-\d+)?)?'
                      r'(?P<lat>\.?\s+(?:' + '|'.join(LATIN) + r'))?(?=\s|[.,:;](?!\d)|-(?![0-9A-Za-z])|$)', re.I)
SAME = {'quat': 'quater', 'quáter': 'quater', 'sexíes': 'sexies'}  # printed short or accented: the file name the act uses
AUTHOR = ('Lexifina', 'mexico-law@lexifina.com')
TZ = zoneinfo.ZoneInfo('America/Mexico_City')
REASON = 'articles filed inside another article\'s file: the text split did not read their headings'
RESTORE = 'the text in force now, restored at the tip after the corrections to earlier versions'


def g(*args: str, inp: bytes | None = None, env: dict | None = None) -> str:
    r = subprocess.run(['git', '-c', 'core.quotePath=false', *args], input=inp, capture_output=True,
                       env={**os.environ, **(env or {})})
    if r.returncode:
        raise SystemExit(f'git {" ".join(args[:3])}: {r.stderr.decode("utf-8", "replace").strip()}')
    return r.stdout.decode('utf-8')


class Blobs:
    def __init__(self):
        self.p = subprocess.Popen(['git', 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.cache: dict[str, str] = {}

    def text(self, oid: str) -> str:
        if oid not in self.cache:
            self.p.stdin.write(oid.encode() + b'\n')
            self.p.stdin.flush()
            head = self.p.stdout.readline().split()
            data = self.p.stdout.read(int(head[2]))
            self.p.stdout.read(1)
            self.cache[oid] = data.decode('utf-8')
        return self.cache[oid]


STEP = 10
SKIPPED: list[tuple[str, int, str]] = []


def number(line: str) -> int | None:
    m = TOKEN_RE.match(line)
    return int(m.group('n').replace(',', '')) if m else None


def key_of(head: str, width: int) -> tuple[str, str]:
    """(file key, label) of an article heading line."""
    m = TOKEN_RE.match(head)
    if not m:
        raise SystemExit(f'unreadable article heading: {head[:80]!r}')
    n = m.group('n')
    key = 'art-' + n.replace(',', '').zfill(width)
    if m.group('dash'):
        key += m.group('dash').lower()
    if m.group('lat'):
        word = m.group('lat').strip(' .').lower()
        word = SAME.get(word, word)
        key += '-' + unicodedata.normalize('NFKD', word).encode('ascii', 'ignore').decode()
    label = 'Artículo ' + re.sub(r'^\S+\s+', '', m.group(0)).rstrip(' .-')
    return key, label


def split(path: str, text: str, width: int, existing=frozenset()) -> dict[str, tuple[str, str | None]] | None:
    """{path: (text, label or None for the article's own file)} when the file holds other articles' headings."""
    lines = text.split('\n')
    if lines and lines[-1] == '':
        lines = lines[:-1]
    cuts, trans, keys = [], None, set()
    prev = number(lines[0]) if lines else None
    for i, line in enumerate(lines):
        if i and TRANS_RE.match(line.strip()):
            trans = i
            break
        if i and HEAD_RE.match(line):
            n = number(line)
            # An article of this act follows the one before it: the same number with a later suffix, or the next few
            # numbers. A lower or distant number is another act's article quoted in the text, and stays there.
            key = f'{path.rsplit("/", 1)[0]}/{key_of(line, width)[0]}.md' if n is not None else None
            # A number the act already has (the file's own, an earlier one here, or another file's) is printed twice
            # in the official text; that heading stays where it is.
            if prev is not None and n is not None and prev <= n <= prev + STEP and key != path \
                    and key not in existing and key not in keys:
                cuts.append(i)
                keys.add(key)
                prev = n
            else:
                SKIPPED.append((path, i + 1, line[:80]))
    if not cuts:
        return None
    if trans is not None:
        raise SystemExit(f'{path}: transitional provisions after an article found inside it; split it by hand')
    folder = path.rsplit('/', 1)[0]
    out = {path: ('\n'.join(lines[:cuts[0]]) + '\n', None)}
    for a, b in zip(cuts, cuts[1:] + [len(lines)]):
        key, label = key_of(lines[a], width)
        p = f'{folder}/{key}.md'
        if p in out:
            raise SystemExit(f'{path}: two articles give {key}')
        out[p] = ('\n'.join(lines[a:b]) + '\n', label)
    return out


NOTE = """## Articles with a file of their own (correction of 10 December 2026)

Splitting the Cámara's text into provisions did not read some article headings, and each of those articles stayed
inside the file of the article before it: Articles 1,000 to 1,868 of the Ordenanza General de la Armada (its
thousands are written with a comma), articles with a second suffix in the Ley Federal de Derechos ("195-Z-1"),
Articles 58-1 to 58-29 of the Ley Federal de Procedimiento Contencioso Administrativo, Latin ordinals after "Decies"
or "Octavus" ("Undecies", "Duodecies", "Novenus"), Articles 56 Bis to 56 Quinquies of the Reglamento del Senado (no
punctuation after the number) and Article 26-LL of the Ley del Impuesto Especial sobre Producción y Servicios; in
earlier versions, also headings printed with no punctuation after the number (Código Civil Federal, Articles 531 and
2414, to 2018; Código de Comercio, Article 944; Reglamento del Senado, Articles 260 to 264, 2017 to 2018) and
"Artículo 83 Quat." of the Ley Federal de Armas de Fuego y Explosivos.

`tools/split_articles.py` applies the corrected rule to every version of every act: in an article's file, a line
after the first that starts "Artículo", "ARTÍCULO", "ARTICULO" or "Art." and an article number is the heading of
another article, which runs to the next such line. Each such article gets the file its number gives (`art-1000.md`,
`art-195-z-1.md`, `art-058-1.md`, `art-078-undecies.md`, `art-056-bis.md`, `art-026-ll.md`). No word is changed,
added or left out. {n:,} articles of {acts} acts have a file of their own in the text in force now; the {k} correction
commits (`Kind: correction`) hold the corrected files of each version, and `tools/on.py` applies them by date. The
commits before them keep their text as first published.

Decrees' transitional provisions printed after an act's last article (the 1931 Ley Monetaria, Article 23, among
them) are still in that article's file.
"""


def n_new_all(acts: dict) -> int:
    return sum(1 for a in acts.values() for q in a['deltas'][a['days'][-1]] if q in a['labels'])


def day_before(day: str) -> str:
    return (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()


def noon(day: str) -> str:
    t = dt.datetime.combine(dt.date.fromisoformat(day), dt.time(12), TZ)
    off = t.utcoffset()
    sign = '-' if off < dt.timedelta(0) else '+'
    off = abs(off)
    return f'{int(t.timestamp())} {sign}{off.seconds // 3600:02d}{off.seconds % 3600 // 60:02d}'


def plan(blobs: Blobs) -> tuple[list[dict], dict]:
    table = on.paths(None)
    if not table:
        raise SystemExit('data/paths.json not found on main')
    rd = on.Reader('main')
    grep = r'^(Artículo|ARTÍCULO|ARTICULO|Art\.)\s+[0-9]'
    fixes, acts = [], {}
    for act, folder in sorted(table.items()):
        rows = rd.rows(folder)
        if not rows:
            continue
        hits = set()
        for h in sorted({r[0] for r in rows}):
            out = subprocess.run(['git', '-c', 'core.quotePath=false', 'grep', '-n', '-E', grep, h, '--',
                                  *[f'{v}/art-*.md' for v in on.variants(folder)]], capture_output=True)
            for line in out.stdout.decode('utf-8').splitlines():
                _, p, ln, _ = line.split(':', 3)
                if int(ln) > 1:
                    hits.add(h)
                    break
        if not hits:
            continue
        days = sorted({r[1] for r in rows})
        states, deltas, labels = {}, {}, {}
        for d in days:
            files, hit, _ = rd.files(folder, d, rows)
            files = files or {}
            width = 4 if any(re.search(r'/art-\d{4}', p) for p in files) else 3
            delta = {}
            for p, oid in sorted(files.items()):
                if '/art-' not in p:
                    continue
                parts = split(p, blobs.text(oid), width, files)
                if not parts:
                    continue
                for q, (t, lab) in parts.items():
                    if q != p and q in files:
                        raise SystemExit(f'{q} already exists on {d}')
                    delta[q] = t
                    if lab:
                        labels[q] = lab
            states[d] = (files, hit)
            deltas[d] = delta
        acts[act] = {'folder': folder, 'days': days, 'deltas': deltas, 'states': states, 'labels': labels,
                     'rows': rows}
        # Runs of days with the same corrected files; the newest day always opens its own (open) range.
        runs = []
        for d in days:
            if not deltas[d]:
                runs.append(None)
                continue
            if runs and runs[-1] and runs[-1]['delta'] == deltas[d] and d != days[-1]:
                runs[-1]['days'].append(d)
            else:
                runs.append({'days': [d], 'delta': deltas[d]})
        nxt = {d: (days[i + 1] if i + 1 < len(days) else None) for i, d in enumerate(days)}
        own = []
        for r in runs:
            if not r:
                continue
            start, last = r['days'][0], r['days'][-1]
            end = day_before(nxt[last]) if nxt[last] else None
            sup = on_state(rows, start)
            own.append({'act': act, 'folder': folder, 'from': start, 'to': end, 'files': dict(r['delta']),
                        'bad': sorted(r['delta']), 'supersedes': sup, 'reason': REASON, 'restored': []})
        if not own:
            del acts[act]
            continue
        # The tip must end on the newest version's corrected files.
        newest = days[-1]
        base_now = {p: blobs.text(o) for p, o in (states[newest][0]).items() if p in
                    {q for x in own for q in x['files']}}
        want_now = {**base_now, **deltas[newest]}
        touched = {q for x in own for q in x['files']}
        if own and own[-1]['from'] != newest:
            own.append({'act': act, 'folder': folder, 'from': newest, 'to': None, 'files': {}, 'bad': [],
                        'supersedes': on_state(rows, newest), 'reason': RESTORE, 'restored': []})
        last = own[-1]
        for q in sorted(touched):
            if q not in last['files']:
                last['files'][q] = want_now.get(q)
                last['restored'].append(q)
        fixes += own
    fixes.sort(key=lambda x: (x['from'], x['act']))
    return fixes, acts


def on_state(rows: list, day: str) -> str:
    hit = next((r for r in rows if r[1] <= day), None)
    return hit[0] if hit else 'none'


def message(x: dict, acts: dict, titles: dict) -> str:
    act, folder = x['act'], x['folder']
    t = titles.get(act, {})
    span = f'from {x["from"]} to {x["to"]}' if x['to'] else f'from {x["from"]} on'
    lab = acts[act]['labels']
    new = sorted((p for p in x['bad'] if p in lab), key=natural)
    own = [p for p in x['bad'] if p not in lab]
    lines = [f'Correction: {t.get("short", act)}, version in force from {x["from"]}', '']
    if x['bad']:
        body = (f'{t.get("title", act)}: in the version in force {span}, {len(new)} article'
                f'{"s" if len(new) != 1 else ""} ({label_list([lab[p] for p in new])}) stood inside the file of '
                f'{"another article" if len(own) == 1 else "other articles"} '
                f'({", ".join(p.rsplit("/", 1)[1] for p in own)}): the text split did not read their headings. '
                f'Each now has its own file; the article\'s file keeps its own text. No word is changed, added or '
                f'left out.')
        lines += wrap(body) + ['']
    else:
        lines += wrap(f'{t.get("title", act)}: the version in force {span} is the newest.') + ['']
    if x['restored']:
        lines += wrap(f'{len(x["restored"])} more file{"s" if len(x["restored"]) != 1 else ""} are set back to the '
                      'version in force now, because corrections to earlier versions changed them at the tip.') + ['']
    sub = g('log', '-1', '--format=%s', x['supersedes']).strip() if x['supersedes'] != 'none' else ''
    lines += wrap('The files of this commit hold the corrected text of this version, split at its article headings '
                  'by tools/split_articles.py. The history is not re-sorted: the commits before it keep their text '
                  'as first published, and readers apply this commit to the days in its Corrects range.' +
                  (f' It supersedes {x["supersedes"][:12]} ("{sub}").' if sub else '')) + ['']
    lines += ['Kind: correction', f'In-force: {x["from"]}', f'Corrects: {act} {x["from"]}..{x["to"] or ""}',
              f'Supersedes: {x["supersedes"]}', f'Reason: {x["reason"]}', f'Act-path: {folder}']
    lines += [f'Files: {p}' for p in sorted(x['files'])]
    return '\n'.join(lines) + '\n'


def natural(path: str) -> list:
    return [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', path)]


def label_list(labels: list[str]) -> str:
    if len(labels) <= 6:
        return ', '.join(labels)
    return f'{", ".join(labels[:3])}, …, {", ".join(labels[-2:])}'


def wrap(text: str, width: int = 100) -> list[str]:
    out, cur = [], ''
    for w in text.split():
        if cur and len(cur) + 1 + len(w) > width:
            out.append(cur)
            cur = w
        else:
            cur = f'{cur} {w}' if cur else w
    return out + ([cur] if cur else [])


def readme_rows(acts: dict, blobs: Blobs) -> dict[str, str]:
    """The act README.md files with rows for the new files and the corrected counts of the files split."""
    out = {}
    for act, a in acts.items():
        folder, days = a['folder'], a['days']
        seq = []
        for d in days:
            files = {p: blobs.text(o) for p, o in a['states'][d][0].items()}
            seq.append({**files, **a['deltas'][d]})
        involved = {q for d in days for q in a['deltas'][d]}
        counts, last = {}, {}
        for d, prev, cur in zip(days[1:], seq, seq[1:]):
            for q in involved:
                if prev.get(q) != cur.get(q):
                    counts[q] = counts.get(q, 0) + 1
                    last[q] = d
        newest = seq[-1]
        path = f'{folder}/README.md'
        text = g('show', f'HEAD:{path}')
        lines = text.rstrip('\n').split('\n')
        head = [i for i, l in enumerate(lines) if l.startswith('| --- |')][0]
        rows = {}
        for l in lines[head + 1:]:
            m = re.match(r'^\| (.*) \| \[([^\]]+)\.md\]\(', l)
            rows[m.group(2)] = l
        for q in sorted(involved):
            k = q.rsplit('/', 1)[1][:-3]
            if q in newest:
                label = a['labels'].get(q) or re.match(r'^\| (.*?) \| \[', rows[k]).group(1)
                rows[k] = f'| {label} | [{k}.md]({k}.md) | {counts.get(q, 0)} | {last.get(q, "")} |'
            else:
                rows.pop(k, None)
        out[path] = '\n'.join(lines[:head + 1] + [rows[k] for k in sorted(rows)]) + '\n'
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--write', action='store_true')
    ap.add_argument('--now', help='committer time of the first new commit (default: now, UTC)')
    args = ap.parse_args()
    if g('rev-parse', 'HEAD').strip() != g('rev-parse', 'main').strip():
        raise SystemExit('check out main first')
    if g('log', '-1', '--grep=split_articles.py', '--format=%H', 'main').strip():
        print('already applied: nothing to do')
        return
    blobs = Blobs()
    fixes, acts = plan(blobs)
    versions = json.loads(g('show', 'HEAD:data/versions.json'))
    titles = {a['slug']: a for a in versions['acts']}
    new_tip = sum(1 for a in acts.values() for q in a['deltas'][a['days'][-1]] if q in a['labels'])
    print(f'{len(acts)} acts, {len(fixes)} correction commits, {new_tip} new files at the tip')
    seen = sorted({(p.rsplit('/', 2)[-2], p.rsplit('/', 1)[1], t) for p, _, t in SKIPPED})
    print(f'{len(seen)} lines read as quoted articles of other acts and left in place')
    for row in seen[:40]:
        print('   skip', *row)
    for act, a in acts.items():
        d = a['days'][-1]
        n = sum(1 for q in a['deltas'][d] if q in a['labels'])
        print(f'  {act}: {len(a["days"])} versions, {sum(1 for x in fixes if x["act"] == act)} corrections, '
              f'{n} new files now')
    if not args.write:
        return
    git_dir = Path(g('rev-parse', '--absolute-git-dir').strip())
    idx = git_dir / 'split-articles.index'
    env = {'GIT_INDEX_FILE': str(idx)}
    if idx.exists():
        idx.unlink()
    base = g('rev-parse', 'HEAD').strip()
    g('read-tree', base, env=env)
    n_base = len(g('ls-files', env=env).splitlines())
    n_head = len(g('ls-tree', '-r', '--name-only', base).splitlines())
    if n_base != n_head:
        raise SystemExit(f'index holds {n_base} files, HEAD {n_head}')
    t0 = (dt.datetime.fromisoformat(args.now.replace('Z', '+00:00')) if args.now
          else dt.datetime.now(dt.timezone.utc)).replace(microsecond=0)
    head_ct = int(g('log', '-1', '--format=%ct', base).strip())
    clock = max(int(t0.timestamp()), head_ct + 1)
    parent = base
    for x in fixes:
        for p, t in sorted(x['files'].items()):
            if t is None:
                g('update-index', '--force-remove', '--', p, env=env)
            else:
                oid = g('hash-object', '-w', '--stdin', inp=t.encode('utf-8')).strip()
                g('update-index', '--add', '--cacheinfo', f'100644,{oid},{p}', env=env)
        tree = g('write-tree', env=env).strip()
        e = {'GIT_AUTHOR_NAME': AUTHOR[0], 'GIT_AUTHOR_EMAIL': AUTHOR[1], 'GIT_AUTHOR_DATE': noon(x['from']),
             'GIT_COMMITTER_NAME': AUTHOR[0], 'GIT_COMMITTER_EMAIL': AUTHOR[1],
             'GIT_COMMITTER_DATE': f'{clock} +0000'}
        parent = g('commit-tree', tree, '-p', parent, '-F', '-', inp=message(x, acts, titles).encode('utf-8'),
                   env={**env, **e}).strip()
        clock += 1
    # Documentation: the acts' README.md rows, data/versions.json unit counts, this tool and REPRODUCE.md.
    docs = readme_rows(acts, blobs)
    for a in versions['acts']:
        if a['slug'] in acts:
            st = acts[a['slug']]
            for v in a['versions']:
                d = max((x for x in st['days'] if x <= v['from']), default=None)
                if d:
                    v['units'] += sum(1 for q in st['deltas'][d] if q in st['labels'])
    docs['data/versions.json'] = json.dumps(versions, ensure_ascii=False, indent=1) + '\n'
    docs['tools/split_articles.py'] = (HERE / 'split_articles.py').read_text(encoding='utf-8')
    rep = g('show', f'{base}:REPRODUCE.md')
    note = NOTE.format(n=n_new_all(acts), acts=len(acts), k=len(fixes))
    anchor = '## What AI did and did not do'
    docs['REPRODUCE.md'] = rep.replace(anchor, note.rstrip('\n') + '\n\n' + anchor, 1) if anchor in rep else rep + '\n' + note
    for p, t in docs.items():
        oid = g('hash-object', '-w', '--stdin', inp=t.encode('utf-8')).strip()
        g('update-index', '--add', '--cacheinfo', f'100644,{oid},{p}', env=env)
    tree = g('write-tree', env=env).strip()
    e = {'GIT_AUTHOR_NAME': AUTHOR[0], 'GIT_AUTHOR_EMAIL': AUTHOR[1], 'GIT_AUTHOR_DATE': f'{clock} +0000',
         'GIT_COMMITTER_NAME': AUTHOR[0], 'GIT_COMMITTER_EMAIL': AUTHOR[1], 'GIT_COMMITTER_DATE': f'{clock} +0000'}
    n_new = sum(1 for a in acts.values() for q in a['deltas'][a['days'][-1]] if q in a['labels'])
    msg = (f'Articles with a file of their own: README rows, versions.json and tools/split_articles.py\n\n'
           + '\n'.join(wrap(f'{n_new:,} articles of {len(acts)} acts that stood inside another article\'s file now '
                            f'have their own, by the correction commits before this one. Each act\'s README.md lists '
                            f'them, data/versions.json counts them, REPRODUCE.md describes the rule, and '
                            f'tools/split_articles.py makes the corrections.')) + '\n\nKind: documentation\n')
    parent = g('commit-tree', tree, '-p', parent, '-F', '-', inp=msg.encode('utf-8'), env={**env, **e}).strip()
    g('update-ref', 'refs/heads/main', parent, base)
    g('reset', '-q', '--hard', 'main')
    idx.unlink()
    print('main', parent[:12], 'over', base[:12])


if __name__ == '__main__':
    main()

"""The citation rule of corpus.json: which lines cite article N of the act they stand in.

    python -X utf8 tools/citation_rule.py            # tests the rule on the cases below, in git grep and in Python
    python -X utf8 tools/citation_rule.py --audit    # and counts what it does with every "artículo N" of the record

`cites` finds the lines, with `git grep -i -E`; `not_followed_by`, a Python expression read at the end of what `cites`
matched (the character after the number included), leaves out
- another article's number: "46 Bis", "46-Ter", "46 Quáter" ... "46 Decies", a single capital letter ("15 A", "1o.-A");
- another act's article: "46 de la Ley ...", "46 del Código ...", "123 constitucional" (but not "46 de esta Ley", "46 de la
  presente Ley", "46 del presente Código").
Not found: the second and later articles of a list ("artículos 46, 47 y 48"), and an act that names itself in full.
Counted although it is another act's: a name after a fraction or paragraph ("artículo 46, fracción II, de la Ley X").
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (line, number, does it cite the act's own article)
CASES = [
    ('conforme al artículo 46 Bis de esta Ley', 46, False), ('artículo 46 bis', 46, False), ('artículo 46 Ter,', 46, False),
    ('artículo 46 Quáter', 46, False), ('artículo 46 Quater', 46, False), ('ARTÍCULO 46 QUÁTER', 46, False),
    ('artículo 46 Quinquies de', 46, False), ('artículo 46 Sexies', 46, False), ('artículo 46 Septies', 46, False),
    ('artículo 46 Octies', 46, False), ('artículo 46 Nonies', 46, False), ('artículo 46 Decies', 46, False),
    ('artículo 46-Bis', 46, False), ('artículo 32-A', 32, False), ('artículo 32-A.', 32, False), ('artículo 15 A', 15, False),
    ('artículo 15 A de esta Ley', 15, False), ('artículo 15 B, fracción I', 15, False), ('artículo 1o.-A de esta Ley', 1, False),
    ('artículo 1o-A', 1, False), ('artículo 460 de esta Ley', 46, False), ('artículo 146', 46, False),
    ('artículo 46 de la Ley Federal del Trabajo', 46, False), ('artículo 46 del Código Penal Federal', 46, False),
    ('artículo 107 de la Constitución', 107, False), ('artículo 123 constitucional', 123, False),
    ('artículo 5 del Reglamento', 5, False), ('el smart 46', 46, False),
    ('artículo 46 de esta Ley', 46, True), ('artículo 46 de la presente Ley', 46, True), ('artículo 46 de este Código', 46, True),
    ('artículo 46 del presente Código', 46, True), ('artículo 46', 46, True), ('artículo 46.', 46, True),
    ('artículo 46, fracción II', 46, True), ('artículo 46; y', 46, True), ('(artículo 46)', 46, True), ('Artículo 46.- El', 46, True),
    ('artículo 46 a que se refiere', 46, True), ('artículos 46 a 50', 46, True), ('artículos 46 y 47', 46, True),
    ('artículo 46 o 47', 46, True), ('artículo 46 tercer párrafo', 46, True), ('artículo 46 término', 46, True),
    ('artículo 46 sexto párrafo', 46, True), ('artículo 46 séptimo párrafo', 46, True), ('artículo 46 octavo párrafo', 46, True),
    ('artículo 46 quinto párrafo', 46, True), ('artículo 46 noveno', 46, True), ('artículo 46 décimo', 46, True),
    ('artículo 46 que', 46, True), ('artículo 46 deberá', 46, True), ('artículo 46 de', 46, True), ('artículo 46 en', 46, True),
    ('artículo 46 último párrafo', 46, True), ('artículo 46 apartado A', 46, True), ('ARTÍCULO 46 DE ESTA LEY', 46, True),
    ('artículo 4o. de esta Constitución', 4, True), ('artículo 4º', 4, True), ('art. 4 de esta Ley', 4, True),
    ('Artículo 1o.- Esta', 1, True), ('Artículo 51. A efecto de', 51, True),
    ('Artículo 1107.- A falta de domicilio', 1107, True), ('artículo 2o.-A', 2, False), ('artículo 4o. Bis', 4, False),
    ('artículo 46 constituye', 46, True), ('artículo 46 bisiesto', 46, True),
]



def own(rule: dict, line: str, n: int) -> bool:
    """Whether the rule counts the line as citing article n, read as global-law's tools/mcp_server.py reads it."""
    after = rule.get('not_followed_by')
    return bool(re.search(f'(?:{rule["cites"].replace("{n}", str(n))})' + (f'(?!{after})' if after else ''), line, re.I))


def test(rule: dict) -> list[str]:
    bad = [f'{line!r}: {"not " if cites else ""}counted as a citation of article {n}'
           for line, n, cites in CASES if own(rule, line, n) != cites]
    with tempfile.TemporaryDirectory() as tmp:     # git must find every line the full rule counts
        for i, (line, _, _) in enumerate(CASES):
            (Path(tmp) / f'{i:03}.md').write_text(line + '\n', encoding='utf-8', newline='\n')
        for n in sorted({c[1] for c in CASES}):
            r = subprocess.run(['git', 'grep', '--no-index', '-l', '-i', '-E', '-e', rule['cites'].replace('{n}', str(n))],
                               cwd=tmp, capture_output=True, text=True)
            if r.returncode > 1:
                return [f'git grep: {r.stderr.strip()[:200]}']
            hit = {int(Path(f).stem) for f in r.stdout.split()}
            bad += [f'git grep does not find {line!r} for article {n}'
                    for i, (line, k, cites) in enumerate(CASES) if k == n and cites and i not in hit]
    return bad


# The audit's reader: the same question put another way, over the text from the number on.
SEEN = re.compile(r'(?<![A-Za-zÀ-ÿ])(?i:art[íi]culos?|arts?\.) ?(\d+)(?!\d)')
PART = re.compile(r'(?:[oº°]\.?|\.º)?(?:\s*-\s*|\s+|\.-)(?:(?i:bis|ter|qu[aá]ter|[a-z]+ies|quintus)|[A-Z])(?![A-Za-zÀ-ÿ])')
OTHER = re.compile(r'(?:[oº°]\.?)?\s+(?i:constitucional|de\s+las?\s+(?:ley|leyes|constituci[oó]n)|del\s+(?:c[oó]digo|reglamento))(?![A-Za-zÀ-ÿ])')


def audit(rule: dict) -> None:
    out = subprocess.run(['git', 'grep', '-h', '-I', '-i', '-E', r'art(í|i|Í)?(culos?)?\.? ?[0-9]', '--', '*.md', ':!*README*'],
                         cwd=ROOT, capture_output=True).stdout.decode('utf-8')
    generic = {'cites': '[Aa]rt(í|i)?(culo|\\.)? ?{n}([^0-9]|$)'}
    count = {k: dict.fromkeys(('right', 'wrongly counted', 'missed'), 0) for k in ('this rule', 'the generic rule')}
    lines, shown = dict.fromkeys(out.splitlines()), 0
    for line in lines:
        for m in SEEN.finditer(line):
            if m[1].startswith('0') or len(m[1]) > 4:
                continue
            rest = line[m.end():m.end() + 60]
            want = not PART.match(rest) and not OTHER.match(rest)
            piece = line[max(0, m.start() - 1):m.end() + 60]
            later = SEEN.search(piece, m.end() - m.start() + 1)
            piece = piece[:later.start()] if later else piece
            for name, r in (('this rule', rule), ('the generic rule', generic)):
                got = own(r, piece, int(m[1]))
                kind = 'right' if got == want else 'wrongly counted' if got else 'missed'
                count[name][kind] += 1
                if name == 'this rule' and kind != 'right' and shown < 30:
                    shown += 1
                    print(f'  {kind}: {piece[:80]}')
    print(f'{len(lines)} lines')
    for name, c in count.items():
        print(f'{name}: {c}')


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--audit', action='store_true')
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    rule = json.loads((ROOT / 'corpus.json').read_text(encoding='utf-8'))['citation']
    bad = test(rule)
    for b in bad:
        print('FAIL', b)
    print(f'{len(CASES)} cases, {len(bad)} wrong')
    if args.audit:
        audit(rule)
    raise SystemExit(1 if bad else 0)


if __name__ == '__main__':
    main()

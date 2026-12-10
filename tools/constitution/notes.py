"""Write constitucion/1917/constitucion/notes.json: provisions whose reform decree defers when they apply.

    python -X utf8 tools/constitution/notes.py        # stdlib only; reads the transitorios files here and the OHCHR page

Each entry names provisions that a reform decree's transitorios make applicable only from a later date or electoral
process (staged commencement), and quotes that transitorio word for word from the decree as held in
constitucion/1917/constitucion/transitorios-*.md (the transitorios published with the official consolidation of the
Cámara de Diputados). The script fails if a quoted transitorio is not found in its file. Entries cover the decrees
whose transitorios name a date after today's text (2027 or later) for provisions of the articles.

It also records, under "ratified", the United Nations human-rights treaties and optional protocols Mexico has signed
and ratified or acceded to, as the treaty bodies' ratification status page of the Office of the High Commissioner for
Human Rights gives them (OHCHR): Art. 1 gives constitutional rank to the human rights in the treaties to which Mexico
is a party, without naming them, so the list records which ones they are; their texts are not held here.
"""
import html
import json
import re
import urllib.request
from pathlib import Path

D = Path('constitucion/1917/constitucion')
SOURCE = 'https://www.diputados.gob.mx/LeyesBiblio/pdf/CPEUM.pdf'

ENTRIES = [
    ('transitorios-2025-04-01-274.md', 'Segundo.',
     'Arts. 55 fr. VIII; 82 fr. VIII; 115 fr. I párr. primero; 116 párr. segundo fr. I párr. cuarto inciso c) y '
     'fr. II párr. segundo; 122 Apartado A fr. II párr. primero, fr. III párr. primero y fr. VI párr. tercero '
     'inciso f) (prohibición de nepotismo electoral)',
     'Decreto publicado en el DOF el 1 de abril de 2025, artículo Segundo transitorio', '2025-04-01',
     'aplicables a partir de los procesos electorales federales y locales de 2030'),
    ('transitorios-2025-04-01-274.md', 'Tercero.',
     'Arts. 59; 115 fr. I párr. segundo; 116 párr. segundo fr. II párr. segundo; 122 Apartado A fr. II párr. '
     'tercero y fr. VI párr. tercero inciso b) (prohibición de reelección)',
     'Decreto publicado en el DOF el 1 de abril de 2025, artículo Tercero transitorio', '2025-04-01',
     'aplicables a partir de los procesos electorales federales y locales de 2030'),
    ('transitorios-2026-03-03-279.md', 'Tercero.-',
     'Art. 123 Apartado A fr. IV (duración de la jornada laboral)',
     'Decreto publicado en el DOF el 3 de marzo de 2026, artículo Tercero transitorio', '2026-03-03',
     'la jornada se reduce de forma gradual cada 1 de enero: 48 horas en 2026, 46 en 2027, 44 en 2028, 42 en 2029 '
     'y 40 en 2030'),
    ('transitorios-2026-10-07-285.md', 'Segundo.',
     'Arts. 82 párr. primero y fr. I; 116 párr. segundo fr. I párrs. quinto y sexto; 122 Apartado A fr. III '
     'párrs. segundo y tercero (nacionalidad única)',
     'Decreto publicado en el DOF el 7 de octubre de 2026, artículo Segundo transitorio', '2026-10-07',
     'aplicable a partir del proceso electoral de 2028'),
]


def transitorio(text, head):
    for line in text.splitlines():
        if line.startswith(head + ' ') or line.startswith(head):
            return line.strip()
    raise SystemExit('not found: %s' % head)


OHCHR = 'https://tbinternet.ohchr.org/_layouts/15/TreatyBodyExternal/Treaty.aspx?CountryID=112&Lang=EN'


def ratified():
    req = urllib.request.Request(OHCHR, headers={'User-Agent': 'Mozilla/5.0'})
    page = urllib.request.urlopen(req, timeout=60).read().decode('utf-8', 'replace')
    out = []
    for row in re.findall(r'<tr[^>]*>(.*?)</tr>', page, re.S):
        c = [re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', x))).strip()
             for x in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)]
        if len(c) > 6 and c[0] == 'Mexico' and re.search(r'\d{4}', c[6]):
            out.append({"treaty": c[3], "abbreviation": c[4], "signature": c[5] if re.search(r"\d{4}", c[5]) else None,
                        "ratification_or_accession": c[6], "source": OHCHR})
    assert out, 'no rows read'
    return out


def main():
    status = []
    for fname, head, prov, by, date, applies in ENTRIES:
        text = (D / fname).read_text(encoding='utf-8')
        quote = transitorio(text, head)
        if head == 'Tercero.-':   # the decree's table follows its Tercero transitorio on the next line
            lines = text.splitlines()
            quote += ' ' + lines[lines.index(quote) + 1].strip() if quote in lines else ''
        status.append({"provision": prov, "state": "not-in-force", "by": by, "date": date,
                       "applies_from": applies, "transitorio": quote,
                       "source": SOURCE, "held": str(D / fname).replace('\\', '/')})
    out = D / 'notes.json'
    out.write_text(json.dumps({"status": status, "notes": [], "ratified": ratified()}, ensure_ascii=False, indent=2) + '\n',
                   encoding='utf-8', newline='\n')
    print(out, len(status), 'entries; every quoted transitorio found in its file')


if __name__ == '__main__':
    main()

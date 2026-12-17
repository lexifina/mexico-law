# Structure

Mexico's federal law, one folder per act, inside a folder for its kind of act and, where the data gives it, the year
of the act: `<kind>/<year>/<name>/`. The kinds are named as the acts call themselves: `ley/`, `codigo/`,
`reglamento/`, `acuerdo/`, `estatuto/`, `ordenanza/`, and the Constitution in `constitucion/`.

## Top-level folders

- `constitucion/1917/constitucion/`: the Constitution of 1917 as amended.
- `ley/`: the Leyes, in `ley/<year>/<name>/` (`ley/1970/ley-federal-del-trabajo/`, `ley/1995/ley-aduanera/`); the
  55 closed Leyes, whose year the data does not give, in `ley/<name>/` (`ley/ley-de-hidrocarburos/`,
  `ley/ley-del-impuesto-al-activo/`).
- `codigo/`: the codes, in `codigo/<year>/<name>/` (`codigo/1928/codigo-civil-federal/`,
  `codigo/1931/codigo-penal-federal/`); the closed Código Federal de Instituciones y Procedimientos Electorales in
  `codigo/codigo-federal-de-instituciones-y-procedimientos-electorales/`.
- `reglamento/`, `acuerdo/`, `estatuto/`, `ordenanza/`: the rules of Congress and its chambers, the Federal
  Judiciary's general agreements and rules, the Estatuto de Gobierno del Distrito Federal and the Ordenanza General de
  la Armada, in `<kind>/<year>/<name>/`.
- `data/`: the tables the tools and global-law read: `versions.json` (every act and the day each version took
  effect), `laws.csv` (the amending decrees), `commits.csv`, `paths.json` (each act id and its folder), `repo.json`,
  and the README charts.
- `tools/`: the build, append, check and reading scripts (`on.py` and `en_vigor_el.py` read an act on a given day).
- `vulnerabilities/` and `visualisations/`: each holds only a README so far.

`data/paths.json` maps every act id (its name in `data/versions.json`, and its folder's own name) to its folder:
`ley-federal-del-trabajo` -> `ley/1970/ley-federal-del-trabajo`.

## Inside an act's folder

- `README.md`: every provision and when it changed.
- `art-0076.md`, ...: one file per article; `transitorios-<DOF date>.md`: the transitional articles of each decree.

## The layout moves

Until 2026-11-11 every act's folder was at the top of the repository, named by its id (`ley-federal-del-trabajo/`).
The commit `Layout: every act in a folder by kind, year and number (data/paths.json)` moved 308 acts into
`<kind>/<year>/<name>/`; the 56 closed acts, whose year the data does not give, stayed at the top until 2026-12-17,
when the commit `Layout: the 56 closed acts into ley/ and codigo/` moved them into `ley/<name>/` and
`codigo/<name>/`. Neither move changed any text. Commits before each move hold the old paths: `git log --follow`
follows a file across them, and `tools/on.py` and `tools/en_vigor_el.py` take an act id or its folder and read every
layout.

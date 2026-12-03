"""Which fonts and colors a kit's name and numbers really show.

The database row of the kit (teamkits) names a font and a color, but some patches bring scripts that the game runs
before a match and that change them:

- the team's assignment file (fifa14.TEAM_ASSIGNMENT) may give a kit another name font, name color, name layout, number
  font, number colors or collar: assignKitDetails(team, kit, name font, "RRGGBB", layout, number font, shirt number
  color, shorts number color, fit, collar), -1 = what the database says;
- the player script looks for files named after the team, the kit or the team's tournament before the font of the
  database (NUMBER_FILES and NAME_FILES below, in its order).

What applies is worked out for a friendly match, without a tournament of its own (assignTournamentKitDetails is left
out on purpose). The clean game has neither the scripts nor the files: there the database is what it shows."""
import re

from . import kitprint
from .fifa14 import NAME_FONT, NUMBER_FONT, TEAM_ASSIGNMENT

FONT_FOLDER = 'data/sceneassets/jerseyfonts/'
NUMBER_FOLDER = 'data/sceneassets/kitnumbers/'
# tried in this order; {part} = 1 shirt, 2 shorts; {league} = the team's tournament in its assignment file
NUMBER_FILES = ('specifickitnumbers_{team}_{part}_{league}_{kit}', 'specifickitnumbers_{team}_{part}_0_{kit}',
                'specifickitnumbers_{team}_0_0_{color}', 'specifickitnumbers_0_0_{league}_{color}',
                'specifickitnumbers_0_0_0_{color}')
NAME_FILES = ('specificfont_{team}_1_{league}_{kit}', 'specificfont_{team}_1_0_{kit}', 'specificfont_{team}_0_0_0',
              'specificfont_0_0_{league}_0', 'specificfont_0_0_0_{league}', 'specificfont_0_0_0_0')
NUMBER_FALLBACK = NUMBER_FONT.format(0, 0)  # what the game shows when the font has no file of the color

COMMENT = re.compile(r'--\[\[.*?\]\]|--[^\r\n]*', re.S)
DETAILS = re.compile(r'\bassignKitDetails\s*\(([^()]*)\)')


def _value(text: str):
    """A script argument: a number, an [r, g, b] color, or None (-1 = what the database says)."""
    text = text.strip()
    if m := re.fullmatch(r'["\']\s*#?([0-9A-Fa-f]{6})\s*["\']', text):
        return [int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4)]
    return int(text) if re.fullmatch(r'\d+', text) else None


def overrides(script: bytes | None, tid: int) -> dict[int, dict]:
    """{kit type: {kitprint.PRINT key or 'collar': value}} the team's assignment file changes."""
    out: dict[int, dict] = {}
    for m in DETAILS.finditer(COMMENT.sub('', (script or b'').decode('latin-1'))):
        args = [_value(a) for a in m.group(1).split(',')]
        if len(args) < 10 or args[0] != tid or not isinstance(args[1], int):
            continue
        name_font, name_color, layout, numbers, shirt, shorts, _fit, collar = args[2:10]
        found = {'name_font': name_font, 'name_color': name_color, 'name_layout': layout, 'number_font': numbers,
                 'shorts_number_font': numbers, 'number_color': shirt, 'shorts_number_color': shorts, 'collar': collar}
        out[args[1]] = {k: v for k, v in found.items()
                        if v is not None and isinstance(v, list) == (k == 'name_color')}
    return out


def _first(files, paths) -> str | None:
    return next((p for p in paths if files.exists(p)), None)


def look(src, tid: int, kind: int, row: dict | None = None) -> dict:
    """The name and numbers of a kit as the game shows them: the kitprint.PRINT values and 'collar' (what the row says,
    with the script's changes) + 'number_path', 'shorts_number_path', 'name_path' (the files that draw them, None =
    the game has none). Empty when the team has no such row. row = the kit's teamkits row (default: the current
    one)."""
    row = row if row is not None else src.current_kits(tid).get(kind)
    if not row:
        return {}
    values = {**kitprint.print_of(row), 'collar': row.get('jerseycollargeometrytype'),
              **overrides(src.files.read(TEAM_ASSIGNMENT.format(tid)), tid).get(kind, {})}
    league = src.team_tournament(tid)

    def number(part, font, color):
        if font is None or color is None:
            return None
        names = [n.format(team=tid, part=part, league=league, kit=kind, color=color) for n in NUMBER_FILES
                 if league is not None or '{league}' not in n]
        return _first(src.files, [*(f'{NUMBER_FOLDER}{n}.rx3' for n in names), NUMBER_FONT.format(font, color),
                                  NUMBER_FALLBACK])

    values['number_path'] = number(1, values.get('number_font'), values.get('number_color'))
    values['shorts_number_path'] = number(2, values.get('shorts_number_font'), values.get('shorts_number_color'))
    font = values.get('name_font')
    names = [n.format(team=tid, league=league, kit=kind) for n in NAME_FILES
             if league is not None or '{league}' not in n]
    values['name_path'] = None if font is None else _first(
        src.files, [*(f'{FONT_FOLDER}{n}.ttf' for n in names), NAME_FONT.format(font)])
    return values

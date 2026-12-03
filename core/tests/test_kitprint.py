"""The name and numbers drawn over a kit for the 3D preview (fpx.kitprint)."""
from PIL import Image

from fpx import kitlook, kitprint
from fpx.fifa14 import NAME_FONT, NUMBER_FONT, TEAM_ASSIGNMENT


def _arc(down):
    """A 5-letter bar bent on a circle: (row of the middle letter, row of the last letter), from the top."""
    line = Image.new('RGBA', (500, 40), (255, 255, 255, 255))
    img = Image.new('RGBA', (1000, 1000), (0, 0, 0, 0))
    kitprint._paste_arc(img, line, [(i * 100, i * 100 + 90) for i in range(5)], 300, (250, 400, 750, 440), 500, 40,
                        False, False, down=down)
    rows = lambda x: [y for y in range(1000) if img.getpixel((x, y))[3] > 128]
    return min(rows(500)), min(rows(680))


def test_an_arc_bends_its_ends_toward_the_center():
    middle, end = _arc(down=True)  # center under the name: the ends go down
    assert end > middle + 20
    middle, end = _arc(down=False)  # center above it: the ends go up
    assert end < middle - 20


class _Files:
    def __init__(self, files):
        self.files = files

    def exists(self, path):
        return path in self.files

    def read(self, path):
        return self.files.get(path)


class _Source:
    """A source with one team (5) whose kit 0 asks for number font 7 (colors 1 and 2) and name font 3."""

    def __init__(self, files, script=b'', league=None):
        self.files = _Files({**{path: b'x' for path in files}, TEAM_ASSIGNMENT.format(5): script})
        self.league = league

    def team_tournament(self, tid):
        return self.league

    def current_kits(self, tid):
        return {0: {'numberfonttype': 7, 'numbercolor': 1, 'shortsnumberfonttype': 7, 'shortsnumbercolor': 2,
                    'jerseynamefonttype': 3, 'jerseynamelayouttype': 0, 'jerseynamecolorr': 1, 'jerseynamecolorg': 2,
                    'jerseynamecolorb': 3, 'jerseycollargeometrytype': 4}}


NUMBERS = 'data/sceneassets/kitnumbers/'
FONTS = 'data/sceneassets/jerseyfonts/'


def test_the_look_of_a_kit_without_scripts_is_its_row():
    src = _Source([NUMBER_FONT.format(7, 1), kitlook.NUMBER_FALLBACK, NAME_FONT.format(3)])
    found = kitlook.look(src, 5, 0)
    assert found['number_path'] == NUMBER_FONT.format(7, 1)
    assert found['shorts_number_path'] == kitlook.NUMBER_FALLBACK  # the font has no color 2: what the game falls back to
    assert found['name_path'] == NAME_FONT.format(3) and found['name_color'] == [1, 2, 3] and found['collar'] == 4
    assert kitlook.look(src, 5, 9) == {}


def test_a_script_changes_the_fonts_and_the_colors():
    script = b'''--assignKitDetails(5,0,1,"000000",1,1,1,1,1,1)
assignKitDetails(5,0,-1,"FF8000",1,9,4,-1,-1,11) --comment
assignKitDetails(6,0,8,-1,-1,8,8,8,-1,-1)
assignTournamentKitDetails(5,0,13,8,-1,-1,8,8,8,-1,-1)'''
    found = kitlook.look(_Source([NUMBER_FONT.format(9, 4), NUMBER_FONT.format(9, 2)], script), 5, 0)
    assert (found['number_font'], found['number_color']) == (9, 4) and found['number_path'] == NUMBER_FONT.format(9, 4)
    assert (found['shorts_number_font'], found['shorts_number_color']) == (9, 2)
    assert found['name_font'] == 3 and found['name_color'] == [255, 128, 0]
    assert found['name_layout'] == 1 and found['collar'] == 11


def test_files_of_the_team_come_before_the_font():
    table = [NUMBER_FONT.format(7, 1), NUMBER_FONT.format(7, 2), NAME_FONT.format(3)]
    team_color = NUMBERS + 'specifickitnumbers_5_0_0_2.rx3'
    shirt = NUMBERS + 'specifickitnumbers_5_1_0_0.rx3'
    found = kitlook.look(_Source([*table, team_color, shirt, FONTS + 'specificfont_5_0_0_0.ttf']), 5, 0)
    assert found['number_path'] == shirt and found['shorts_number_path'] == team_color
    assert found['name_path'] == FONTS + 'specificfont_5_0_0_0.ttf'
    # the files of the team's tournament: only with the tournament its script gives
    league = [NUMBERS + 'specifickitnumbers_5_1_13_0.rx3', NUMBERS + 'specifickitnumbers_0_0_13_2.rx3',
              FONTS + 'specificfont_0_0_13_0.ttf']
    assert kitlook.look(_Source(table + league), 5, 0)['number_path'] == NUMBER_FONT.format(7, 1)
    found = kitlook.look(_Source(table + league, league=13), 5, 0)
    assert [found['number_path'], found['shorts_number_path'], found['name_path']] == league

"""FIFA 14 (PC): the database, the language strings and where each picture, kit, font and face file lives.

Everything here describes the source game as it is. Nothing is adapted to any other game or tool.
"""
import datetime
import os
import re
import threading
from functools import cached_property

from . import attribdb, bench_seats, chants, chunk, rendercdb, t3db
from .gamefs import DATABASE, GameFiles

GAME = 'fifa14'
PLATFORM = 'pc'
META = 'data/db/fifa_ng_db-meta.xml'
DEFAULT_LANGUAGE = 'eng_us'

# names of the language database (data/loc/<language>.db, its _upd file overriding it): key -> stringid prefix
TEAM_NAME_STRINGS = {
    'full': 'TeamName_',
    'abbr15': 'TeamName_Abbr15_',
    'abbr10': 'TeamName_Abbr10_',
    'abbr7': 'TeamName_Abbr7_',
    'abbr3': 'TeamName_Abbr3_',
    'commentary': 'CT_TeamName_',
}
LEAGUE_NAME_STRINGS = {
    'full': 'LeagueName_',
    'abbr15': 'LeagueName_Abbr15_',
    'abbr': 'Labbr_',
    'trophy': 'TrophyName_',
    'trophy_abbr15': 'TrophyName_Abbr15_',
}
NATION_NAME_STRINGS = {'full': 'NationName_', 'abbr3': 'nationname_abbr3_'}
STADIUM_NAME_STRINGS = {'full': 'StadiumName_'}
# the names read in every language (screens of a country and a league): {kind: (keys, string id prefixes)}
def _split_names(strings: dict[str, str], table: dict) -> dict[int, dict[str, str]]:
    """{id: {key: text}} of the strings whose id is one of the table's prefixes plus a number."""
    prefixes = sorted(table.items(), key=lambda kv: -len(kv[1]))  # longest first: Abbr15 before ''
    out: dict[int, dict[str, str]] = {}
    for sid, text in strings.items():
        for key, prefix in prefixes:
            rest = sid[len(prefix):]
            if sid.startswith(prefix) and rest.isdigit():
                if text:
                    out.setdefault(int(rest), {})[key] = text
                break
    return out


LANGUAGE_NAME_KINDS = {'team': (TEAM_NAME_STRINGS, ('TeamName_', 'CT_TeamName_')),
                       'nation': (NATION_NAME_STRINGS, ('NationName_', 'nationname_abbr3_')),
                       'league': (LEAGUE_NAME_STRINGS, ('LeagueName_', 'Labbr_', 'TrophyName_')),
                       'stadium': (STADIUM_NAME_STRINGS, ('StadiumName_',))}

# pictures (game paths; {} = the id)
CREST = 'data/ui/imgassets/crest/l{}.dds'
# the team's crowd: 4 big flags (one texture each, the crest on stripes of its colors) and the big banner of the stands
CROWD_FLAG = 'data/sceneassets/flag/flag_{}.rx3'
CROWD_BANNER = 'data/sceneassets/banner/banner_{}.rx3'
PHOTO = 'data/ui/imgassets/heads/p{}.dds'
# every picture of a league the game reads, by kind: the logo (Kick-off), the wide banner, a small logo and a tiny one
# (a strip), each with a version for dark backgrounds (`_dark`)
LEAGUE_IMAGES = {
    'logo': 'data/ui/imgassets/league/l{}.dds',
    'logo_dark': 'data/ui/imgassets/league/dark/l{}.dds',
    'banner': 'data/ui/imgassets/league512x128/l{}.dds',
    'banner_dark': 'data/ui/imgassets/league512x128/dark/l{}.dds',
    'small': 'data/ui/imgassets/leaguelogos_sm/l{}.dds',
    'small_dark': 'data/ui/imgassets/leaguelogos_sm/dark/l{}.dds',
    'tiny': 'data/ui/imgassets/leaguelogos_tiny/l{}.dds',
    'tiny_dark': 'data/ui/imgassets/leaguelogos_tiny/dark/l{}.dds',
}
DARK = '_dark'  # suffix of a picture's version for dark backgrounds
FLAG_FOLDERS = re.compile(r'data/ui/imgassets/flags(\d+)x(\d+)/')
# every file the game draws a country's flag with (three small Apt screens and plain DDS files)
FLAG_FILES = ('data/ui/artassets/cardflags/{}.big', 'data/ui/artassets/countryflags/f_{}.big',
              'data/ui/artassets/miniflags/flag_{}.big')
# stadium files: the 3D scene (model, textures by time of day, the variants some patches add per home team), where
# the crowd sits, the lights' effects, and the pictures of the menus (Apt archives with one texture; 0, 1, 3, 4 = the picture's variant)
STADIUM_FOLDER = 'data/sceneassets/stadium/'
STADIUM_SCENE = re.compile(r'data/sceneassets/stadium/(?:specific)?stadium_(\d+)[._][^/]*$')
CROWD_FOLDER = 'data/sceneassets/crowdplacement/'
STADIUM_CROWD = re.compile(r'data/sceneassets/crowdplacement/crowd_(\d+)_[^/]*$')
# the glares of the floodlights and the light beams (only some stadiums have the last)
STADIUM_LIGHTS = {'data/sceneassets/fx/': re.compile(r'data/sceneassets/fx/glares_(\d+)_\d+\.(?:lnx|rx3)$'),
                  'data/sceneassets/volumefx/': re.compile(r'data/sceneassets/volumefx/volumefx_(\d+)_\d+\.rx3$')}
STADIUM_PICTURE_FOLDERS = {'large': 'data/ui/artassets/stadiumsbig/', 'small': 'data/ui/artassets/stadium/'}
STADIUM_PICTURES = {'large': re.compile(r'data/ui/artassets/stadiumsbig/st_(\d+)_(\d+)\.big$'),
                    'small': re.compile(r'data/ui/artassets/stadium/stadium_(\d+)_(\d+)\.big$')}
# times of day and weather a stadium allows: four slots (timeofday1..4 + tod1weather..4); time 1 = day, 3 = night,
# 5 = empty slot; weather is two flags (1 = rain, 2 = snow; 0 = clear sky only, e.g. stadiums with a roof)
ADBOARD_FOLDER = 'data/sceneassets/adboard/'
ADBOARD_FILE = re.compile(r'data/sceneassets/adboard/specificadboard_(\d+)_(\d+)_(\d+)_(\d+)\.rx3$')
ADBOARD_GAME_FILE = re.compile(r'data/sceneassets/adboard/adboard_(\d+)_(\d+)\.rx3$')
DRESSING_FOLDER = 'data/sceneassets/tournament/'
DRESSING_FILE = re.compile(r'data/sceneassets/tournament/specifictournament_(\d+)_(\d+)_(\d+)\.rx3$')
TEAM_ASSIGNMENT = 'data/fifarna/lua/assignments/teams/team_{}.lua'
STADIUM_SLOTS = 4
STADIUM_NO_TIME = 5
WEATHER_RAIN, WEATHER_SNOW = 1, 2
KIT = 'data/sceneassets/kit/kit_{}_{}_0.rx3'  # team, kit type
NAME_FONT = 'data/sceneassets/jerseyfonts/font_{}.ttf'
NUMBER_FONT = 'data/sceneassets/kitnumbers/kitnumbers_{}_{}.rx3'  # font, palette color
FACE_FOLDERS = ('data/sceneassets/heads/', 'data/sceneassets/faces/', 'data/sceneassets/hair/',
                'data/sceneassets/hairlod/')
FACE_FILE = re.compile(r'data/sceneassets/(?:heads|faces|hair|hairlod)/(head|eyes|face|hair|hairlod)_(\d+)_[^/]*\.rx3$')
FACE_BUMP = re.compile(r'data/sceneassets/heads/head_\d+_bump\.rx3$')  # the head's relief textures (normal maps...)
FACE_REQUIRED = ('head', 'face')  # a real face has at least its head model and its face textures

KIT_ROLES = {0: 'home', 1: 'away', 2: 'goalkeeper'}  # other kit types keep only their number

POSITIONS = ['GK', 'SW', 'RWB', 'RB', 'RCB', 'CB', 'LCB', 'LB', 'LWB', 'RDM', 'CDM', 'LDM', 'RM', 'RCM', 'CM',
             'LCM', 'LM', 'RAM', 'CAM', 'LAM', 'RF', 'CF', 'LF', 'RW', 'RS', 'ST', 'LS', 'LW', 'SUB', 'RES']

# database column -> neutral name of the player's ratings
ATTRIBUTES = {
    'overallrating': 'overall', 'potential': 'potential',
    'acceleration': 'acceleration', 'sprintspeed': 'sprint_speed', 'agility': 'agility', 'balance': 'balance',
    'jumping': 'jumping', 'stamina': 'stamina', 'strength': 'strength', 'reactions': 'reactions',
    'aggression': 'aggression', 'interceptions': 'interceptions', 'positioning': 'positioning', 'vision': 'vision',
    'ballcontrol': 'ball_control', 'crossing': 'crossing', 'dribbling': 'dribbling', 'finishing': 'finishing',
    'freekickaccuracy': 'freekick_accuracy', 'headingaccuracy': 'heading_accuracy', 'longpassing': 'long_passing',
    'shortpassing': 'short_passing', 'marking': 'marking', 'shotpower': 'shot_power', 'longshots': 'long_shots',
    'standingtackle': 'standing_tackle', 'slidingtackle': 'sliding_tackle', 'volleys': 'volleys', 'curve': 'curve',
    'penalties': 'penalties', 'gkdiving': 'gk_diving', 'gkhandling': 'gk_handling', 'gkkicking': 'gk_kicking',
    'gkreflexes': 'gk_reflexes', 'gkpositioning': 'gk_positioning',
    'skillmoves': 'skill_moves', 'weakfootabilitytypecode': 'weak_foot', 'internationalrep': 'international_rep',
    'attackingworkrate': 'attacking_work_rate', 'defensiveworkrate': 'defensive_work_rate',
}
APPEARANCE = ('headtypecode', 'headclasscode', 'hairtypecode', 'haircolorcode', 'skintonecode', 'skintypecode',
              'facialhairtypecode', 'facialhaircolorcode', 'eyecolorcode', 'eyebrowcode', 'sideburnscode',
              'bodytypecode', 'shoetypecode', 'shoecolorcode1', 'shoecolorcode2', 'gkglovetypecode',
              'jerseystylecode', 'jerseysleevelengthcode', 'socklengthcode', 'hashighqualityhead')
# traits: bits of trait1 / trait2 (bit = position in the tuple)
TRAITS1 = ('inflexible', 'long_throws', 'powerful_free_kicks', 'diver', 'injury_prone', 'injury_free',
           'avoids_weak_foot', 'dives_into_tackles', 'beat_defensive_line', 'selfish', 'leadership',
           'argues_with_officials', 'early_crosser', 'finesse_shot', 'flair', 'long_passer', 'long_shot_taker',
           'technical_dribbler', 'playmaker', 'pushes_up_for_corners', 'puncher', 'gk_long_thrower', 'power_header',
           'gk_one_on_one', 'giant_throw', 'outside_foot_shot', 'crowd_favourite', 'swerve_passer', 'second_wind',
           'acrobatic_clearance')
TRAITS2 = ('fancy_feet', 'fancy_passes', 'fancy_flicks', 'stutter_penalty', 'chipped_penalty', 'bicycle_kicks',
           'diving_header', 'driven_pass', 'gk_flat_kick', 'one_club_player', 'team_player')
TRAITS = {**{k: ('trait1', i) for i, k in enumerate(TRAITS1)}, **{k: ('trait2', i) for i, k in enumerate(TRAITS2)}}
ACCESSORIES = tuple(f'{kind}{n}' for n in (1, 2, 3, 4) for kind in ('accessorycode', 'accessorycolourcode'))
# accessorycode1-4 + accessorycolourcode1-4 are 4 slots of a list (any order); each code is one thing on one side of
# the body, checked in the game. Places in the order of the game's Accessories screen, then what only shows on the pitch.
ACCESSORY_PLACES = {
    'ankle_left': (14,), 'ankle_right': (15,),
    'hands': (16, 18, 19),                     # gloves; 18/19 = a pair of goalkeeper gloves (colour = glove model)
    'wrist_left': (8, 6, 24, 26, 4),           # band, bandage, wide band, bracelet, watch
    'wrist_right': (9, 7, 25, 27, 5),
    'knee_left': (10, 12), 'knee_right': (11, 13),  # tape, knee support
    'fingers_left': (22,), 'fingers_right': (23,),
    'hand_left': (28, 30), 'hand_right': (29, 31),  # yellow / red card held in the hand
    'ear': (2,),                               # earphone
}
ACCESSORY_TEXTURED = (2, 4, 5, 28, 29, 30, 31)  # drawn from their own picture: the colour does not apply
ACCESSORY_MODEL = (18, 19)                     # the colour picks the glove model


def accessories_by_place(row: dict) -> dict:
    """A players row's accessory slots as the game's screen shows them: what each place of the body has (code 0 =
    nothing; the first slot wins if two share a place), how many slots are used and how many hold codes with no
    known place."""
    slots = [(row.get(f'accessorycode{n}') or 0, row.get(f'accessorycolourcode{n}') or 0) for n in (1, 2, 3, 4)]
    places = []
    for place, codes in ACCESSORY_PLACES.items():
        code, colour = next(((c, k) for c, k in slots if c in codes), (0, 0))
        places.append({'place': place, 'code': code, 'colour': colour, 'single': len(codes) == 1,
                       'colour_kind': 'none' if not code or code in ACCESSORY_TEXTURED
                       else 'model' if code in ACCESSORY_MODEL else 'colour'})
    known = {c for codes in ACCESSORY_PLACES.values() for c in codes}
    return {'places': places, 'used': sum(1 for c, _ in slots if c), 'slots': len(slots),
            'others': sum(1 for c, _ in slots if c and c not in known)}


ANIMATIONS = ('runningcode1', 'runningcode2', 'finishingcode1', 'finishingcode2', 'animfreekickstartposcode',
              'animpenaltieskickstylecode', 'animpenaltiesmotionstylecode', 'animpenaltiesstartposcode', 'gkkickstyle',
              'gksavetype', 'faceposercode')
CLUB = ('domesticprestige', 'internationalprestige', 'transferbudget')
TACTICS = ('busbuildupspeed', 'buspassing', 'busdribbling', 'buspositioning', 'cccrossing', 'ccpassing', 'ccshooting',
           'ccpositioning', 'defmentality', 'defaggression', 'defteamwidth', 'defdefenderline')


def traits_of(row: dict) -> list[str]:
    """The trait keys a players row has (its trait1/trait2 bits)."""
    return [key for key, (column, bit) in TRAITS.items() if int(row.get(column) or 0) >> bit & 1]


TAKERS = {'penalty': 'penaltytakerid', 'free_kick': 'freekicktakerid', 'long_free_kick': 'longkicktakerid',
          'left_corner': 'leftcornerkicktakerid', 'right_corner': 'rightcornerkicktakerid'}

DATE_ZERO = datetime.date(1582, 10, 14)  # database dates are days since this day
SUSPECT_SHARE = 0.20  # a birth date shared by more than this share of the players is a placeholder


def to_date(days) -> str | None:
    if days is None:
        return None
    try:
        return (DATE_ZERO + datetime.timedelta(days=int(days))).isoformat()
    except (ValueError, OverflowError):
        return None


def position_name(code) -> str | None:
    return POSITIONS[code] if isinstance(code, int) and 0 <= code < len(POSITIONS) else None


class SourceError(Exception):
    """The folder is not a FIFA 14 installation this reader understands."""


class Fifa14Source:
    def __init__(self, path: str, language: str = DEFAULT_LANGUAGE):
        try:
            self.files = GameFiles(path)
        except FileNotFoundError as e:
            raise SourceError(f'game folder not found: {e}') from e
        meta_raw, db_raw = self.files.read(META), self.files.read(DATABASE)
        if meta_raw is None or db_raw is None:
            raise SourceError('database not found (data/db/fifa_ng_db.db and fifa_ng_db-meta.xml)')
        self.database_source = self.files.where(DATABASE)
        try:
            self.tables = t3db.read_tables(db_raw, t3db.load_meta(meta_raw))
        except t3db.DatabaseError as e:
            raise SourceError(str(e)) from e
        self.language = language
        self._index()
        self.warnings: list[str] = []  # language databases that could not be read
        self._names_by_language: dict[str, dict[str, dict[int, dict[str, str]]]] = {}
        self._names_lock = threading.Lock()  # the names in every language are read once (a thread may be at it)
        self.team_names = self._names(TEAM_NAME_STRINGS, ('TeamName_', 'CT_TeamName_'))
        self.league_names = self._names(LEAGUE_NAME_STRINGS, ('LeagueName_', 'Labbr_', 'TrophyName_'))
        self.nation_names = self._names(NATION_NAME_STRINGS, ('NationName_', 'nationname_abbr3_'))
        self.stadium_names = self._names(STADIUM_NAME_STRINGS, ('StadiumName_',))

    # ---- database -------------------------------------------------------------------------------------------

    def rows(self, table: str) -> list[dict]:
        return self.tables.get(table, {}).get('rows', [])

    @cached_property
    def _chant_catalog(self) -> dict[int, dict[str, chants.Chant]]:
        return chants.catalog(self.files)

    def team_chants(self, tid: int) -> dict[str, chants.Chant]:
        return self._chant_catalog.get(tid, {})

    def _index(self):
        self._lookups: dict = {}
        self.leagues = {r['leagueid']: r for r in self.rows('leagues')}
        self.teams = {r['teamid']: r for r in self.rows('teams')}
        self.players = {r['playerid']: r for r in self.rows('players')}
        self.nations = {r['nationid']: r for r in self.rows('nations')}
        self.name_texts = {r['nameid']: r['name'] for r in self.rows('playernames')}
        self.edited_names = {r['playerid']: r for r in self.rows('editedplayernames')}
        self.league_teams: dict[int, list[int]] = {}
        self.team_leagues: dict[int, list[int]] = {}
        for link in self.rows('leagueteamlinks'):
            self.league_teams.setdefault(link['leagueid'], []).append(link['teamid'])
            self.team_leagues.setdefault(link['teamid'], []).append(link['leagueid'])
        self.team_links: dict[int, list[dict]] = {}
        self.player_links: dict[int, list[dict]] = {}
        for link in self.rows('teamplayerlinks'):
            self.team_links.setdefault(link['teamid'], []).append(link)
            self.player_links.setdefault(link['playerid'], []).append(link)
        self.team_kits: dict[int, list[dict]] = {}
        for row in self.rows('teamkits'):
            self.team_kits.setdefault(row['teamtechid'], []).append(row)
        counts: dict[int, int] = {}
        for p in self.players.values():
            if p.get('birthdate') is not None:
                counts[p['birthdate']] = counts.get(p['birthdate'], 0) + 1
        total = len(self.players) or 1
        self.suspect_birthdates = {d for d, n in counts.items() if n / total > SUSPECT_SHARE}
        self.national_teams = {n['teamid']: nid for nid, n in self.nations.items() if n.get('teamid', -1) >= 0}
        self.nation_leagues: dict[int, list[int]] = {}
        for lid, row in self.leagues.items():
            self.nation_leagues.setdefault(row.get('countryid'), []).append(lid)
        self.stadiums = {r['stadiumid']: r for r in self.rows('stadiums')}
        self.team_stadiums: dict[int, list[int]] = {}
        self.stadium_teams: dict[int, list[int]] = {}
        for link in self.rows('teamstadiumlinks'):
            self.team_stadiums.setdefault(link['teamid'], []).append(link['stadiumid'])
            self.stadium_teams.setdefault(link['stadiumid'], []).append(link['teamid'])
        self.stadium_custom_names = {r['teamid']: r['stadiumcustomname'] for r in self.rows('stadiumassignments')
                                     if r.get('stadiumcustomname')}

    def _team_formation_row(self, tid: int) -> dict | None:
        """The formations row the team plays: the one its teamformationteamstylelinks row points at, else its own."""
        if 'teamformationteamstylelinks' in self.tables:
            link = next(iter(self._by('teamformationteamstylelinks', 'teamid').get(tid, [])), None)
            if link is not None:
                row = next(iter(self._by('formations', 'formationid').get(link.get('formationid'), [])), None)
                if row is not None:
                    return row
        return next((r for r in self._by('formations', 'teamid').get(tid, [])), None)

    @staticmethod
    def _formation_view(row: dict) -> dict:
        positions = []
        for i in range(11):
            code = row.get(f'position{i}')
            positions.append({'code': code, 'name': position_name(code),
                              'x': row.get(f'offset{i}x'), 'y': row.get(f'offset{i}y')})
        owner = row.get('teamid')
        return {'id': row.get('formationid'), 'name': row.get('formationname'), 'base': row.get('relativeformationid'),
                'shared': owner == -1, 'positions': positions,
                'row': {k: v for k, v in row.items() if k not in ('teamid', 'formationid')}}

    def formation(self, tid: int) -> dict | None:
        """The formation the team plays: the shared one its teamformationteamstylelinks row points at (`shared`:
        a formation of team -1, which other teams may use too), else its own row. Name, which of the source's
        generic formations it is (base), its 11 positions (code, name, x/y on the pitch: 0-1, own goal at y 0) and
        the whole row (`row`: every column but teamid and formationid)."""
        row = self._team_formation_row(tid)
        return None if row is None else self._formation_view(row)

    @cached_property
    def formations(self) -> dict[int, dict]:
        """{formationid: row} of every row of the formations table."""
        return {r['formationid']: r for r in self.rows('formations') if isinstance(r.get('formationid'), int)}

    @cached_property
    def formation_teams(self) -> dict[int, list[int]]:
        """{formationid: [team ids]} of the teams that play each formation (formation())."""
        out: dict[int, list[int]] = {}
        for tid in self.teams:
            row = self._team_formation_row(tid)
            if row is not None:
                out.setdefault(row.get('formationid'), []).append(tid)
        return out

    def formation_by_id(self, fid: int) -> dict | None:
        """One row of the formations table as formation() gives a team's, with `team_id`: the team the row belongs
        to (None for a shared one, team -1)."""
        row = self.formations.get(fid)
        if row is None:
            return None
        owner = row.get('teamid')
        return {**self._formation_view(row), 'team_id': owner if isinstance(owner, int) and owner >= 0 else None}

    def tables_with(self, column: str) -> list[str]:
        return [name for name, t in self.tables.items() if column in t['fields']]

    def related_rows(self, column: str, value: int, skip=()) -> dict[str, list[dict]]:
        """{table: rows} of every table with `column` == value (the raw layer of an exported item)."""
        out = {}
        for name in self.tables_with(column):
            if name in skip:
                continue
            found = self._by(name, column).get(value)
            if found:
                out[name] = found
        return out

    def _by(self, table: str, column: str) -> dict:
        """{value: rows} of one table by one column (built once, on first use)."""
        key = (table, column)
        if key not in self._lookups:
            index: dict = {}
            for r in self.rows(table):
                index.setdefault(r.get(column), []).append(r)
            self._lookups[key] = index
        return self._lookups[key]

    # ---- language strings --------------------------------------------------------------------------------

    def languages(self) -> list[str]:
        found = {os.path.basename(p)[:-3] for p in self.files.list('data/loc/') if p.endswith('.db')}
        return sorted(n for n in found if not n.endswith('_upd'))

    def language_names(self, kind: str, oid: int) -> dict[str, dict[str, str]]:
        """{key: {language: text}} of a team, country, league or stadium (`kind` 'team' / 'nation' / 'league' /
        'stadium') in every language database of the game (read once, see load_language_names)."""
        if kind not in self._names_by_language:
            self.load_language_names()
        out: dict[str, dict[str, str]] = {}
        for lang, names in self._names_by_language[kind].items():
            for key, text in names.get(oid, {}).items():
                out.setdefault(key, {})[lang] = text
        return out

    def load_language_names(self) -> None:
        """Reads the names of teams, countries, leagues and stadiums in every language database of the game, each
        database once for the four kinds (reading one is slow: the backend does it in the background after loading)."""
        with self._names_lock:
            missing = [k for k in LANGUAGE_NAME_KINDS if k not in self._names_by_language]
            if not missing:
                return
            starts = tuple(s for k in missing for s in LANGUAGE_NAME_KINDS[k][1])
            per_language = {lang: self._strings(lang, starts) for lang in self.languages()}
            for kind in missing:
                table, own = LANGUAGE_NAME_KINDS[kind]
                self._names_by_language[kind] = {
                    lang: _split_names({sid: text for sid, text in strings.items() if sid.startswith(own)}, table)
                    for lang, strings in per_language.items()}

    def _names(self, table: dict, starts: tuple, language: str | None = None) -> dict[int, dict[str, str]]:
        """{id: {key: text}} of the language database (the chosen one unless `language` is given); the _upd database
        overrides the base one."""
        return _split_names(self._strings(language or self.language, starts), table)

    def _strings(self, language: str, starts: tuple) -> dict[str, str]:
        """{string id: text} of the language database whose ids start with one of `starts` (_upd overrides)."""
        strings = {}
        for name in (language, f'{language}_upd'):
            raw = self.files.read(f'data/loc/{name}.db')
            if raw is None:
                continue
            try:
                strings.update(t3db.read_strings(raw, lambda sid: sid.startswith(starts)))
            except t3db.DatabaseError as e:
                self.warnings.append(f'data/loc/{name}.db: {e}')
        return strings

    # ---- names --------------------------------------------------------------------------------------------

    def player_names(self, pid: int) -> dict[str, str]:
        """first, last, common and jersey names (edited names of the database win over the name table)."""
        p = self.players.get(pid, {})
        out = {
            'first': self.name_texts.get(p.get('firstnameid'), ''),
            'last': self.name_texts.get(p.get('lastnameid'), ''),
            'common': self.name_texts.get(p.get('commonnameid'), ''),
            'jersey': self.name_texts.get(p.get('playerjerseynameid'), ''),
        }
        edited = self.edited_names.get(pid)
        if edited:
            for key, column in (('first', 'firstname'), ('last', 'surname'), ('common', 'commonname'),
                                ('jersey', 'playerjerseyname')):
                if edited.get(column):
                    out[key] = edited[column]
        return {k: v for k, v in out.items() if v}

    def player_display_name(self, pid: int) -> str:
        n = self.player_names(pid)
        return n.get('common') or ' '.join(x for x in (n.get('first'), n.get('last')) if x) or f'#{pid}'

    def team_all_names(self, tid: int) -> dict[str, str]:
        out = {'database': self.teams.get(tid, {}).get('teamname') or ''}
        out.update(self.team_names.get(tid, {}))
        return {k: v for k, v in out.items() if v}

    def team_display_name(self, tid: int) -> str:
        n = self.team_all_names(tid)
        return n.get('full') or n.get('database') or f'#{tid}'

    def league_all_names(self, lid: int) -> dict[str, str]:
        out = {'database': self.leagues.get(lid, {}).get('leaguename') or ''}
        out.update(self.league_names.get(lid, {}))
        return {k: v for k, v in out.items() if v}

    def league_display_name(self, lid: int) -> str:
        n = self.league_all_names(lid)
        return n.get('full') or n.get('database') or f'#{lid}'

    def nation_name(self, nid) -> str | None:
        """The country's name as the screens show it (language database), else the database name."""
        return self.nation_names.get(nid, {}).get('full') or (self.nations.get(nid) or {}).get('nationname') or None

    def nation_all_names(self, nid: int) -> dict[str, str]:
        out = {'database': (self.nations.get(nid) or {}).get('nationname') or ''}
        out.update(self.nation_names.get(nid, {}))
        return {k: v for k, v in out.items() if v}

    def stadium_all_names(self, sid: int) -> dict[str, str]:
        out = {'database': (self.stadiums.get(sid) or {}).get('name') or ''}
        out.update(self.stadium_names.get(sid, {}))
        return {k: v for k, v in out.items() if v}

    def stadium_display_name(self, sid: int) -> str:
        """The database name first: it is the one the game shows (patches leave StadiumName_ texts behind)."""
        n = self.stadium_all_names(sid)
        return n.get('database') or n.get('full') or f'#{sid}'

    # ---- files --------------------------------------------------------------------------------------------

    def _existing(self, path: str) -> str | None:
        return path if self.files.exists(path) else None

    def crest_path(self, tid: int) -> str | None:
        return self._existing(CREST.format(tid))

    def crowd_paths(self, tid: int) -> dict[str, str]:
        """{'flags', 'banner'}: the team's crowd files the game has (CROWD_FLAG, CROWD_BANNER)."""
        found = {'flags': self._existing(CROWD_FLAG.format(tid)), 'banner': self._existing(CROWD_BANNER.format(tid))}
        return {k: v for k, v in found.items() if v}

    def photo_path(self, pid: int) -> str | None:
        return self._existing(PHOTO.format(pid))

    def league_image_paths(self, lid: int) -> dict[str, str]:
        return {k: p.format(lid) for k, p in LEAGUE_IMAGES.items() if self.files.exists(p.format(lid))}

    @cached_property
    def _flag_folder(self) -> str | None:
        sizes = {m.group(0): int(m.group(1)) * int(m.group(2))
                 for p in self.files.list('data/ui/imgassets/flags') if (m := FLAG_FOLDERS.match(p))}
        return max(sizes, key=sizes.get) if sizes else None

    def flag_path(self, nid) -> str | None:
        folder = self._flag_folder
        return self._existing(f'{folder}f_{nid}.dds') if folder else None

    def flag_files(self, nid) -> list[str]:
        """Game paths of every flag file of the country (the big picture first)."""
        found = [self.flag_path(nid)] + [self._existing(p.format(nid)) for p in FLAG_FILES]
        return [p for p in found if p]

    # ---- stadiums -----------------------------------------------------------------------------------------------

    def _by_stadium(self, folder: str, pattern: re.Pattern) -> dict[int, list[str]]:
        out: dict[int, list[str]] = {}
        for path in self.files.list(folder):
            m = pattern.match(path)
            if m:
                out.setdefault(int(m.group(1)), []).append(path)
        return out

    @cached_property
    def _stadium_files(self) -> dict[int, list[str]]:
        out = self._by_stadium(STADIUM_FOLDER, STADIUM_SCENE)
        for folder, pattern in ((CROWD_FOLDER, STADIUM_CROWD), *STADIUM_LIGHTS.items()):
            for sid, paths in self._by_stadium(folder, pattern).items():
                out.setdefault(sid, []).extend(paths)
        return out

    @cached_property
    def _stadium_lighting(self) -> dict[int, dict[str, dict[str, list]]]:
        out: dict[int, dict[str, dict[str, list]]] = {}
        for path in (rendercdb.BASE, rendercdb.PATCH):  # the patch's records go over the game's
            try:
                found = rendercdb.records(self.files.read(path) or b'')
            except (rendercdb.RenderCdbError, chunk.ChunkError):
                continue  # a game without the file, or with a damaged one: no settings from it
            for key, record in found:
                m = rendercdb.STADIUM.match(key)
                if m:
                    out.setdefault(int(m.group(1)), {})[m.group(2)] = rendercdb.fields(record)
        return out

    def stadium_lighting(self, sid: int) -> dict[str, dict[str, list]]:
        """{time of day: {field: values}} of the game's light and sky settings of the stadium ({} = it has none)."""
        return self._stadium_lighting.get(sid, {})

    @cached_property
    def _stadium_technical_areas(self) -> dict[int, dict[str, list[float]]]:
        try:
            return attribdb.stadium_areas(self.files.read(attribdb.VLT) or b'', self.files.read(attribdb.BIN) or b'',
                                          self.stadiums)
        except (attribdb.AttribDbError, chunk.ChunkError):
            return {}  # a game without the file, or with a damaged one: no areas from it

    def stadium_technical_areas(self, sid: int) -> dict[str, list[float]]:
        """{area: [x1, y1, x2, y2]} where the coaches stand (attribdb.AREAS; {} = the game's default ones)."""
        return self._stadium_technical_areas.get(sid, {})

    def stadium_bench_seats(self, sid: int) -> list[int] | None:
        """Where the substitutes sit (bench_seats.read; None = the scene has no place for them, or there is no scene)."""
        try:
            data = self.files.read(STADIUM_FOLDER + f'stadium_{sid}.rx3')
        except chunk.ChunkError:
            return None
        return bench_seats.read(data) if data else None

    @cached_property
    def _stadium_pictures(self) -> dict[str, dict[int, dict[int, str]]]:
        out: dict[str, dict[int, dict[int, str]]] = {}
        for size, pattern in STADIUM_PICTURES.items():
            found = out.setdefault(size, {})
            for path in self.files.list(STADIUM_PICTURE_FOLDERS[size]):
                m = pattern.match(path)
                if m:
                    found.setdefault(int(m.group(1)), {})[int(m.group(2))] = path
        return out

    # ---- advertising boards ---------------------------------------------------------------------------------------

    @cached_property
    def _adboards(self) -> list[dict]:
        """Every board file of a patch's stadium script: specificadboard_<team>_<tournament>_<stadium>_<variant>.rx3
        (0 = any; the clean game has none: it picks its boards from a table of its executable)."""
        out = []
        for path in self.files.list(ADBOARD_FOLDER):
            m = ADBOARD_FILE.match(path)
            if m:
                team, tournament, stadium, variant = (int(g) for g in m.groups())
                out.append({'team': team, 'tournament': tournament, 'stadium': stadium, 'variant': variant,
                            'path': path})
        return sorted(out, key=lambda b: (b['team'], b['tournament'], b['stadium'], b['variant']))

    @cached_property
    def all_adboards(self) -> dict[str, dict]:
        """Every board file the game reads by a known name, by file name (without .rx3): the game's own boards
        (adboard_<number>_<group>: kind 'game') and the ones a patch's stadium script names
        (specificadboard_<team>_<tournament>_<stadium>_<variant>: kind 'specific'). Stray copies are left out."""
        out = {}
        for path in self.files.list(ADBOARD_FOLDER):
            name = path.rsplit('/', 1)[1][:-4]
            if m := ADBOARD_GAME_FILE.match(path):
                out[name] = {'name': name, 'path': path, 'kind': 'game', 'number': int(m.group(1)),
                             'group': int(m.group(2))}
            elif m := ADBOARD_FILE.match(path):
                team, tournament, stadium, variant = (int(g) for g in m.groups())
                out[name] = {'name': name, 'path': path, 'kind': 'specific', 'team': team, 'tournament': tournament,
                             'stadium': stadium, 'variant': variant}
        return dict(sorted(out.items()))

    def team_adboards(self, tid: int) -> list[dict]:
        """The board files named after the team: {tournament, stadium, variant, path} (0 = any)."""
        return [b for b in self._adboards if b['team'] == tid]

    def league_adboards(self, lid: int) -> list[dict]:
        """The board files of a tournament id equal to the league's, for any team: {stadium, variant, path}."""
        return [b for b in self._adboards if b['team'] == 0 and b['tournament'] == lid]

    # ---- stadium dressing ---------------------------------------------------------------------------------------

    @cached_property
    def _dressings(self) -> list[dict]:
        """Every dressing file of a patch's stadium script: specifictournament_<team>_<tournament>_<stadium>.rx3, the
        picture of the stadium's "tournament" part (banners on the stands; 0 = any). The clean game has none: it takes
        tournament_<competition>_0.rx3."""
        out = []
        for path in self.files.list(DRESSING_FOLDER):
            m = DRESSING_FILE.match(path)
            if m:
                team, tournament, stadium = (int(g) for g in m.groups())
                out.append({'team': team, 'tournament': tournament, 'stadium': stadium, 'path': path})
        return sorted(out, key=lambda b: (b['team'], b['tournament'], b['stadium']))

    def team_dressings(self, tid: int) -> list[dict]:
        """The dressing files named after the team: {tournament, stadium, path} (0 = any)."""
        return [b for b in self._dressings if b['team'] == tid]

    def league_dressings(self, lid: int) -> list[dict]:
        """The dressing files of a tournament id equal to the league's, for any team: {stadium, path} (0 = any)."""
        return [b for b in self._dressings if b['team'] == 0 and b['tournament'] == lid]

    def stadium_dressings(self, sid: int) -> list[dict]:
        """The dressing files of the stadium, for any team: {tournament, path} (0 = any)."""
        return [b for b in self._dressings if b['team'] == 0 and b['stadium'] == sid]

    def team_tournament(self, tid: int) -> int | None:
        """The tournament a patch's script gives the team (assignTeamTournament in its assignment file), or None."""
        data = self.files.read(TEAM_ASSIGNMENT.format(tid))
        m = re.search(rb'assignTeamTournament\(\s*' + str(tid).encode() + rb'\s*,\s*(-?\d+)\s*\)', data or b'')
        return int(m.group(1)) if m else None

    def stadium_files(self, sid: int) -> list[str]:
        """Game paths of the stadium's scene: models, textures and crowd placement (not the menu pictures)."""
        return sorted(self._stadium_files.get(sid, []))

    def stadium_conditions(self, sid: int) -> list[dict]:
        """[{time_of_day, rain, snow}] of the stadium's used slots (the match screen only offers these)."""
        row = self.stadiums.get(sid) or {}
        out = []
        for slot in range(1, STADIUM_SLOTS + 1):
            time = row.get(f'timeofday{slot}')
            if not isinstance(time, int) or time == STADIUM_NO_TIME:
                continue
            weather = row.get(f'tod{slot}weather') or 0
            out.append({'time_of_day': time, 'rain': bool(weather & WEATHER_RAIN), 'snow': bool(weather & WEATHER_SNOW)})
        return out

    def stadium_pictures(self, sid: int, size: str = 'large') -> dict[int, str]:
        """{variant: game path} of the menu pictures of the stadium ('large' or 'small')."""
        return dict(sorted(self._stadium_pictures.get(size, {}).get(sid, {}).items()))

    def current_kits(self, tid: int) -> dict[int, dict]:
        """{kit type: teamkits row} of the current kits (year 0: the ones in kit_<team>_<type>_0.rx3)."""
        return {r['teamkittypetechid']: r for r in self.team_kits.get(tid, []) if r.get('year', 0) == 0}

    def kit_paths(self, tid: int) -> dict[int, str]:
        """{kit type: game path} of every current kit file of the team."""
        prefix = f'data/sceneassets/kit/kit_{tid}_'
        out = {}
        for path in self._kit_files.get(tid, []):
            m = re.fullmatch(re.escape(prefix) + r'(\d+)_0\.rx3', path)
            if m:
                out[int(m.group(1))] = path
        return dict(sorted(out.items()))

    @cached_property
    def _kit_files(self) -> dict[int, list[str]]:
        out: dict[int, list[str]] = {}
        for path in self.files.list('data/sceneassets/kit/kit_'):
            m = re.match(r'data/sceneassets/kit/kit_(\d+)_', path)
            if m:
                out.setdefault(int(m.group(1)), []).append(path)
        return out

    @cached_property
    def _face_files(self) -> dict[int, dict[str, str]]:
        """{player id: {game path: kind}} of every head, bump, eyes, face, hair and hair LOD file."""
        out: dict[int, dict[str, str]] = {}
        for folder in FACE_FOLDERS:
            for path in self.files.list(folder):
                m = FACE_FILE.match(path)
                if m:
                    kind = 'bump' if FACE_BUMP.match(path) else m.group(1)
                    out.setdefault(int(m.group(2)), {})[path] = kind
        return out

    def face_paths(self, pid: int) -> dict[str, str] | None:
        """{game path: kind} of the player's real face, or None when the game has no real face for him."""
        files = self._face_files.get(pid)
        if not files or not all(k in files.values() for k in FACE_REQUIRED):
            return None
        return dict(sorted(files.items()))

    def has_face(self, pid: int) -> bool:
        return self.face_paths(pid) is not None

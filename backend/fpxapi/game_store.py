"""The game that was read, as a SQLite file: <data>/cache/games/<token>.sqlite, so a list can be one query. Only a cache,
made again every time a game opens (a patch may have changed the same folder); only the open game's is kept.

Each row a list shows (views.Index) is a row of its table, one column per value, plus
  search         what the search box looks in (folded: no case, no accents)
  <column>_sort  a text folded, in the order the lists use
`ord` keeps the order the game's own tables have (`player_ord`: a player's teams). `documents`: what the screen of one item
shows that no list has (documents.py); `player_rows`: a player's names and database row, whose columns `meta` has."""
import json
import logging
import os
import sqlite3
from contextlib import closing

from fpx import looks

from . import documents, tree
from .views import EQUIPMENT_KIND, Index, fold

log = logging.getLogger('fpxapi')

# the columns of each table: a value kept as it is, 'flag' (true or false) or 'json'
PLAIN, FLAG, JSON = 'plain', 'flag', 'json'
ROWS: dict[str, dict[str, str]] = {
    'nations': {'id': PLAIN, 'name': PLAIN, 'database_name': PLAIN, 'abbr3': PLAIN, 'confederation': PLAIN,
                'top_tier': PLAIN, 'league_count': PLAIN, 'player_count': PLAIN, 'national_team_id': PLAIN,
                'has_flag': FLAG},
    'leagues': {'id': PLAIN, 'name': PLAIN, 'database_name': PLAIN, 'level': PLAIN, 'country_id': PLAIN,
                'country': PLAIN, 'team_count': PLAIN, 'adboard_count': PLAIN, 'adboard_names': JSON,
                'has_logo': FLAG},
    'teams': {'id': PLAIN, 'name': PLAIN, 'abbr3': PLAIN, 'league_ids': JSON, 'league': PLAIN, 'overall': PLAIN,
              'player_count': PLAIN, 'has_crest': FLAG, 'kit_count': PLAIN, 'national_team_of': PLAIN,
              'colors': JSON},
    'players': {'id': PLAIN, 'name': PLAIN, 'overall': PLAIN, 'potential': PLAIN, 'position': PLAIN,
                'position_code': PLAIN, 'nationality_id': PLAIN, 'nationality': PLAIN, 'birthdate': PLAIN,
                'birthdate_suspect': FLAG, 'age': PLAIN, 'height': PLAIN, 'team_id': PLAIN, 'team': PLAIN,
                'team_ids': JSON, 'has_face': FLAG, 'has_photo': FLAG},
    'stadiums': {'id': PLAIN, 'name': PLAIN, 'language_name': PLAIN, 'capacity': PLAIN, 'country_id': PLAIN,
                 'country': PLAIN, 'home_team_id': PLAIN, 'home_team': PLAIN, 'team_count': PLAIN, 'picture': PLAIN,
                 'has_3d': FLAG},
    'adboards': {'id': PLAIN, 'kind': PLAIN, 'number': PLAIN, 'group': PLAIN, 'team_id': PLAIN, 'team': PLAIN,
                 'tournament': PLAIN, 'league': PLAIN, 'stadium': PLAIN, 'variant': PLAIN},
    'formations': {'id': PLAIN, 'name': PLAIN, 'base': PLAIN, 'shared': FLAG, 'positions': JSON,
                   'position_names': JSON, 'team_id': PLAIN, 'team': PLAIN, 'team_count': PLAIN},
    # boots, gloves, balls, eyes, hair, beards and kit fonts together: `list` says which
    'equipment': {'id': PLAIN, 'name': PLAIN, 'wearers': PLAIN, 'listed': FLAG, 'files': PLAIN},
}
# the texts a list can be sorted by (views.SORTS)
SORTED_TEXTS = {'nations': ('name',), 'leagues': ('name', 'country'), 'teams': ('name', 'league'),
                'players': ('name', 'nationality', 'team'), 'stadiums': ('name', 'country'),
                'adboards': ('id', 'kind', 'team', 'league'), 'formations': ('name', 'team'), 'equipment': ('name',)}

LINKS = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;
CREATE TABLE nation_leagues (nation INTEGER, league INTEGER, ord INTEGER, PRIMARY KEY (nation, league)) WITHOUT ROWID;
CREATE TABLE league_teams (league INTEGER, team INTEGER, ord INTEGER, PRIMARY KEY (league, team)) WITHOUT ROWID;
CREATE TABLE squads (team INTEGER, player INTEGER, jersey INTEGER, position INTEGER, ord INTEGER,
                     player_ord INTEGER,
                     PRIMARY KEY (team, player)) WITHOUT ROWID;
CREATE TABLE chants (team INTEGER, chant TEXT, ord INTEGER, name TEXT, sample INTEGER,
                     PRIMARY KEY (team, chant)) WITHOUT ROWID;
CREATE TABLE team_formations (team INTEGER PRIMARY KEY, id INTEGER, name TEXT);
CREATE TABLE parts (owner TEXT, owner_id INTEGER, part TEXT, list TEXT, item, ord INTEGER,
                    PRIMARY KEY (owner, owner_id, part, list, item)) WITHOUT ROWID;
CREATE TABLE insides (owner TEXT, id INTEGER, total INTEGER, PRIMARY KEY (owner, id)) WITHOUT ROWID;
CREATE TABLE documents (list TEXT, id, data TEXT, PRIMARY KEY (list, id));
CREATE TABLE player_rows (player INTEGER PRIMARY KEY, names TEXT, data TEXT);
CREATE TABLE users (list TEXT, item INTEGER, owner_id INTEGER, PRIMARY KEY (list, item, owner_id)) WITHOUT ROWID;
CREATE TABLE font_colors (font INTEGER PRIMARY KEY, colors TEXT);
CREATE TABLE names (kind TEXT, id INTEGER, key TEXT, lang TEXT, text TEXT,
                    PRIMARY KEY (kind, id, key, lang)) WITHOUT ROWID;
"""
INDEXES = """
CREATE INDEX nation_leagues_league ON nation_leagues (league);
CREATE INDEX league_teams_team ON league_teams (team);
CREATE INDEX squads_player ON squads (player);
CREATE INDEX parts_item ON parts (list, item);
CREATE INDEX players_overall ON players (overall, id);
"""
# how many nodes the selection tree has right inside each country, league, team and player (tree.Tree.children)
INSIDES = """
INSERT INTO insides SELECT 'nation', n.nation, COUNT(*) FROM nation_leagues n JOIN leagues l ON l.id = n.league
    GROUP BY n.nation;
INSERT INTO insides SELECT 'league', l.id, (SELECT COUNT(*) FROM league_teams t WHERE t.league = l.id)
    + EXISTS (SELECT 1 FROM parts p WHERE p.owner = 'league' AND p.owner_id = l.id) FROM leagues l;
INSERT INTO insides SELECT 'team', t.id, (SELECT COUNT(*) FROM squads s WHERE s.team = t.id)
    + (SELECT COUNT(DISTINCT p.part) FROM parts p WHERE p.owner = 'team' AND p.owner_id = t.id)
    + EXISTS (SELECT 1 FROM chants c WHERE c.team = t.id) FROM teams t;
INSERT INTO insides SELECT 'player', p.owner_id, COUNT(*) FROM parts p WHERE p.owner = 'player' GROUP BY p.owner_id;
"""
NAME_KINDS = {'nation': 'nations', 'league': 'leagues', 'team': 'teams', 'stadium': 'stadiums'}  # fpx's kind: table


def _table(name: str) -> str:
    listed = name == 'equipment'
    columns = [f'"{c}"' for c in ROWS[name]] + [f'"{c}_sort"' for c in SORTED_TEXTS[name]] + ['search']
    # no declared types: a value comes back as it went in
    return (f"CREATE TABLE {name} ({'list, ' if listed else ''}{', '.join(columns)}, "
            f"PRIMARY KEY ({'list, ' if listed else ''}id)) WITHOUT ROWID")


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def _values(table: str, row: dict, search: str) -> tuple:
    if row.keys() != ROWS[table].keys():  # a value added to a list needs its column here
        raise ValueError(f'{table}: {sorted(row.keys() ^ ROWS[table].keys())}')
    kept = [json.dumps(row[c], ensure_ascii=False) if kind == JSON else row[c] for c, kind in ROWS[table].items()]
    folded = [None if row[c] is None else fold(row[c]) for c in SORTED_TEXTS[table]]
    return (*kept, *folded, search)


def summary(table: str, row: sqlite3.Row) -> dict:
    """The row of views.Index a table's row was made from."""
    out = {}
    for column, kind in ROWS[table].items():
        value = row[column]
        out[column] = json.loads(value) if kind == JSON else bool(value) if kind == FLAG and value is not None else value
    return out


def _insert(con: sqlite3.Connection, table: str, rows: list[tuple]) -> None:
    if rows:  # OR IGNORE: the game's link tables may say the same thing twice
        con.executemany(f"INSERT OR IGNORE INTO {table} VALUES ({','.join('?' * len(rows[0]))})", rows)


def _parts(src) -> list[tuple]:
    """What goes in the package with each team, league and player, by the part of the selection tree it is."""
    out = []

    def add(owner, oid, part, lst, items):
        out.extend((owner, oid, part, lst, item, n) for n, item in enumerate(items))
    empty = tree.Tree({}, src)  # only what it reads from the game is used
    for tid in src.teams:
        add('team', tid, 'stadium', 'stadiums', src.team_stadiums.get(tid, []))
        add('team', tid, 'adboards', 'adboards', [tree.board_name(b['path']) for b in src.team_adboards(tid)])
        if ball := empty.ball_code(tid):
            add('team', tid, 'ball', 'balls', [ball])
        for kind, fonts in looks.team_fonts(src, tid).items():
            add('team', tid, 'fonts', tree.FONT_LIST[kind], sorted(fonts))
    for lid in src.leagues:
        add('league', lid, 'adboards', 'adboards', [tree.board_name(b['path']) for b in src.league_adboards(lid)])
    for pid in src.players:
        for part in tree.PLAYER_PARTS:
            if code := empty.gear_code(part, pid):
                add('player', pid, part, tree.PART_LIST[part], [code])
    return out


def build(path: str, src, idx: Index) -> None:
    """Writes the game at `path` (whole before it takes its name)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    _remove(tmp)
    with closing(sqlite3.connect(tmp)) as con:
        con.execute('PRAGMA synchronous = OFF')  # a cache: nothing to protect from a power cut
        con.executescript(LINKS + ';\n'.join(map(_table, ROWS)) + ';')
        for table in ROWS:
            if table != 'equipment':
                _insert(con, table, [_values(table, row, idx.search_text[table][i])
                                     for i, row in getattr(idx, table).items()])
        for lst in EQUIPMENT_KIND:
            _insert(con, 'equipment', [(lst, *_values('equipment', row, idx.search_text[lst][i]))
                                       for i, row in idx.equipment[lst].items()])
        _insert(con, 'nation_leagues', [(nid, lid, n) for nid, lids in src.nation_leagues.items()
                                        for n, lid in enumerate(lids)])
        _insert(con, 'league_teams', [(lid, tid, n) for lid, tids in src.league_teams.items()
                                      for n, tid in enumerate(tids) if tid in src.teams])
        his = {(pid, ln['teamid']): n for pid, links in src.player_links.items() for n, ln in enumerate(links)}
        _insert(con, 'squads', [(tid, ln['playerid'], ln.get('jerseynumber'), ln.get('position'), n, his[ln['playerid'], tid])
                                for tid, links in src.team_links.items() for n, ln in enumerate(links)])
        _insert(con, 'chants', [(tid, key, n, chant.name, chant.sample_id) for tid in src.teams
                                for n, (key, chant) in enumerate(src.team_chants(tid).items())])
        _insert(con, 'team_formations', [(tid, f['id'], f['name']) for tid in src.teams if (f := src.formation(tid))])
        _insert(con, 'parts', _parts(src))
        _insert(con, 'documents', [(lst, oid, _json(data)) for lst, oid, data in documents.every(src, idx)])
        _insert(con, 'users', list(documents.users(src, idx)))
        columns = list(dict.fromkeys(c for row in src.players.values() for c in row))
        _insert(con, 'player_rows', [(pid, _json(src.player_names(pid)), _json([row.get(c) for c in columns]))
                                     for pid, row in src.players.items()])
        _insert(con, 'meta', [('player_columns', _json(columns))])
        _insert(con, 'meta', [('game_dir', src.files.root), ('language', src.language)])
        con.executescript(INDEXES + INSIDES)
        con.execute('ANALYZE')
        con.commit()
        con.execute('PRAGMA journal_mode = WAL')  # the names of every language come later, while the lists read
    os.replace(tmp, path)


def add_font_colors(path: str, idx: Index) -> None:
    """The color each file of the number fonts shows (views.Index.font_colors: thousands of files to read, so they come
    after the game is open)."""
    rows = [(code, json.dumps(idx.font_colors(code, include_missing=True))) for code in idx.font_files['number_fonts']]
    with closing(sqlite3.connect(path, timeout=30)) as con, con:
        con.execute('PRAGMA synchronous = OFF')
        _insert(con, 'font_colors', rows)


def add_names(path: str, src) -> None:
    """The names of countries, leagues, teams and stadiums in every language (src.load_language_names: slow to read,
    so they come after the game is open; `meta` says when they are in)."""
    rows = [(kind, oid, key, lang, text) for kind, table in NAME_KINDS.items() for oid in getattr(src, table)
            for key, texts in src.language_names(kind, oid).items() for lang, text in texts.items()]
    with closing(sqlite3.connect(path, timeout=30)) as con, con:
        con.execute('PRAGMA synchronous = OFF')
        _insert(con, 'names', rows)
        con.execute("INSERT OR REPLACE INTO meta VALUES ('names', 'ready')")


def _remove(path: str) -> None:
    for name in (path, path + '-wal', path + '-shm', path + '-journal'):
        try:
            os.remove(name)
        except FileNotFoundError:
            pass


def forget_others(path: str) -> None:
    """Deletes the files of the games opened before the one at `path`."""
    folder = os.path.dirname(path)
    for name in os.listdir(folder):
        if name.endswith(('.sqlite', '.sqlite.tmp')) and name != os.path.basename(path):
            try:
                _remove(os.path.join(folder, name))
            except OSError:  # still being read: the next game that opens tries again
                log.info('%s is in use: left for later', name)

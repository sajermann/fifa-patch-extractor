"""The export basket on disk: <data>/basket.sqlite. It is the user's work, not a cache, and it holds what the user picked
even when the loaded game does not have it, so no table points at the game's.

`ord` keeps the order things were picked in: the package and the screens follow it."""
import json
import os
import sqlite3
from contextlib import closing

VERSION = 1  # PRAGMA user_version

SCHEMA = f"""
CREATE TABLE picks (list TEXT, item, ord INTEGER, PRIMARY KEY (list, item)) WITHOUT ROWID;
CREATE TABLE teams (team INTEGER PRIMARY KEY, crest_no_background INTEGER, ord INTEGER);
CREATE TABLE team_players (team INTEGER, player INTEGER, ord INTEGER, PRIMARY KEY (team, player)) WITHOUT ROWID;
CREATE TABLE team_chants (team INTEGER, chant TEXT, ord INTEGER, PRIMARY KEY (team, chant)) WITHOUT ROWID;
CREATE TABLE off (owner TEXT, id INTEGER, part TEXT, ord INTEGER, PRIMARY KEY (owner, id, part)) WITHOUT ROWID;
CREATE TABLE form (field TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;
CREATE INDEX team_players_player ON team_players (player);
PRAGMA user_version = {VERSION};
"""
TABLES = ('picks', 'teams', 'team_players', 'team_chants', 'off', 'form')
NOT_LISTS = ('teams', 'off', 'form')  # the parts of a basket with tables of their own; the others are lists of ids

Rows = dict[str, list[tuple]]


def rows_of(basket: dict) -> Rows:
    """The rows of every table, for a basket as state.empty_basket describes."""
    teams = basket['teams'].items()
    return {
        'picks': [(name, item, n) for name, items in basket.items() if name not in NOT_LISTS
                  for n, item in enumerate(dict.fromkeys(items))],
        'teams': [(int(k), int(bool(v['crest_no_background'])), n) for n, (k, v) in enumerate(teams)],
        'team_players': [(int(k), p, n) for k, v in teams for n, p in enumerate(dict.fromkeys(v['players']))],
        'team_chants': [(int(k), c, n) for k, v in teams for n, c in enumerate(dict.fromkeys(v.get('chants', [])))],
        'off': [(*_owner(key), part, n) for n, (key, part) in enumerate(
            (key, part) for key, parts in basket['off'].items() for part in dict.fromkeys(parts))],
        'form': [(k, json.dumps(v, ensure_ascii=False)) for k, v in basket['form'].items()],
    }


def _owner(key: str) -> tuple[str, int]:
    kind, _, oid = key.partition(':')
    return kind, int(oid)


def _connect(path: str) -> sqlite3.Connection:
    return sqlite3.connect(path, timeout=30)


def _write(con: sqlite3.Connection, rows: Rows, tables) -> None:
    with con:  # one transaction: all of it or nothing
        for table in tables:
            con.execute(f'DELETE FROM {table}')
            if rows[table]:
                con.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * len(rows[table][0]))})", rows[table])


def create(path: str, rows: Rows) -> None:
    """A new file, whole before it takes its name."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    if os.path.exists(tmp):
        os.remove(tmp)
    with closing(_connect(tmp)) as con:
        con.executescript(SCHEMA)
        _write(con, rows, TABLES)
    os.replace(tmp, path)


def update(path: str, rows: Rows, before: Rows | None) -> None:
    """Writes the tables that changed since `before` (the rows the file has; None = not known, so all of them)."""
    changed = [t for t in TABLES if before is None or rows[t] != before[t]]
    if changed:
        with closing(_connect(path)) as con:
            _write(con, rows, changed)


def read(path: str) -> dict:
    """The basket of the file, shaped as state.empty_basket (a list nobody picked from is missing)."""
    out: dict = {'teams': {}, 'off': {}, 'form': {}}
    with closing(_connect(path)) as con:
        for name, item in con.execute('SELECT list, item FROM picks ORDER BY list, ord'):
            out.setdefault(name, []).append(item)
        for team, crest in con.execute('SELECT team, crest_no_background FROM teams ORDER BY ord'):
            out['teams'][str(team)] = {'players': [], 'crest_no_background': bool(crest), 'chants': []}
        for table, column, key in (('team_players', 'player', 'players'), ('team_chants', 'chant', 'chants')):
            for team, item in con.execute(f'SELECT team, {column} FROM {table} ORDER BY team, ord'):
                if str(team) in out['teams']:
                    out['teams'][str(team)][key].append(item)
        for owner, oid, part in con.execute('SELECT owner, id, part FROM off ORDER BY ord'):
            out['off'].setdefault(f'{owner}:{oid}', []).append(part)
        out['form'] = {k: json.loads(v) for k, v in con.execute('SELECT field, value FROM form')}
    return out

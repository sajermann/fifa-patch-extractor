"""The screen of one item, one query each: its line of the list (queries.page_sql), what it always shows (documents.py) and
the lists inside it, as JSON columns. What only the game's files say (where a file is, the pictures there are) is read by
the caller."""
import json
import sqlite3
from contextlib import closing
from typing import Optional

from fpx import fifa14

from . import game_store, queries, tree

NAME_KIND = {table: kind for kind, table in game_store.NAME_KINDS.items()}
USED_BY_TEAMS = ('balls', 'number_fonts', 'name_fonts')


def _lines(kind: str, ids: str, order: str, more: str = '') -> str:
    """A list inside the item, as a JSON column (_read_lines): the lines the list of `kind` shows for the (id, ord) that
    `ids` selects; `more`: columns of its own."""
    columns, joined = queries.inside_columns(kind)
    kept = [*(f't."{c}"' for c in game_store.ROWS[kind]), *(f't.{c}' for c in _line_extras(kind, more))]
    return f"""(SELECT json_group_array(json_array({', '.join(kept)})) FROM (
        SELECT r.*, {columns} {more + ',' if more else ''} s.ord FROM ({ids}) s CROSS JOIN {kind} r ON r.id = +s.id {joined}
        ORDER BY {order}) t)"""


def _line_extras(kind: str, more: str) -> list[str]:
    own = ['_own', '_on', '_full', '_inside'] + (['_players'] if kind == 'teams' else [])
    return own + ([more.rsplit(' AS ', 1)[1]] if more else [])


def _read_lines(kind: str, text: str, more: str = '') -> list[dict]:
    names = [*game_store.ROWS[kind], *([*_line_extras(kind, ''), more] if more else _line_extras(kind, ''))]
    out = []
    for values in json.loads(text):
        row = {**dict(zip(names, values)), 'basket_list': kind, 'picked': 0}
        out.append({**queries.line(kind, row), **({more: row[more]} if more else {})})
    return out


def _one(game: str, basket: str, kind: str, oid, columns: dict[str, str], **scopes: str) -> tuple[Optional[dict], dict]:
    """(the item's line of its list with its document, the other `columns`); (None, {}) when the game does not have it.
    `scopes`: queries of the ids of the countries, leagues and teams the lists inside it show."""
    more = {**columns, 'document': f"(SELECT data FROM documents d WHERE d.list = '{kind}' AND d.id = r.id)"}
    if kind in NAME_KIND:
        more['language_names'] = f"""(SELECT json_group_array(json_array(key, lang, text)) FROM names n
            WHERE n.kind = '{NAME_KIND[kind]}' AND n.id = r.id)"""
        more['names_ready'] = "EXISTS (SELECT 1 FROM meta WHERE key = 'names')"
    sql = queries.page_sql(kind, [kind], queries.only(kind), 'r.id', ''.join(f'{v} AS {k}_, ' for k, v in more.items()),
                           scopes, one=True)
    with closing(queries.connect(game, basket)) as con:
        row = con.execute(sql, {'id': oid, 'size': 1, 'page': 1}).fetchone()
    if row is None:
        return None, {}
    found = {k: row[f'{k}_'] for k in more}
    return {**queries.line(kind, row), **json.loads(found.pop('document') or '{}')}, found


def _languages(src, kind: str, oid: int, found: dict) -> dict:
    """{key: {language: text}}. Right after the game opens they are still being read: waits for them."""
    if not found['names_ready']:
        return src.language_names(NAME_KIND[kind], oid)
    out: dict = {}
    for key, lang, text in json.loads(found['language_names']):
        out.setdefault(key, {})[lang] = text
    return out


def nation(game: str, basket: str, src, nid: int) -> Optional[dict]:
    leagues = 'SELECT league AS id, ord FROM nation_leagues WHERE nation = :id'
    out, found = _one(game, basket, 'nations', nid, {
        'leagues': _lines('leagues', leagues, 'COALESCE(r.level, 99), r.name_sort, s.ord')}, leagues=_ids(leagues))
    return out and {
        **out, 'name_keys': list(fifa14.NATION_NAME_STRINGS), 'language_names': _languages(src, 'nations', nid, found),
        'leagues': _read_lines('leagues', found['leagues']),
        'flag_files': [{'path': p, 'where': src.files.where(p)} for p in src.flag_files(nid)]}


def _ids(rows: str) -> str:
    return f'SELECT id FROM ({rows})'


def league(game: str, basket: str, src, lid: int) -> Optional[dict]:
    teams = 'SELECT team AS id, ord FROM league_teams WHERE league = :id'
    country = 'SELECT country_id AS id, 0 AS ord FROM leagues WHERE id = :id'
    out, found = _one(game, basket, 'leagues', lid, {
        'teams': _lines('teams', teams, 'r.name_sort, s.ord'),
        'country': _lines('nations', country, 'r.id'),
        'boards_off': "EXISTS (SELECT 1 FROM b.off f WHERE f.owner = 'league' AND f.id = r.id AND f.part = 'adboards')"},
        teams=_ids(teams), nations=_ids(country))
    if out is None:
        return None
    # whether the league's own board files go (the selection tree's node; None = it has none)
    boards = ('full' if out['in_basket'] and not found['boards_off'] else 'none') if out['adboards'] else None
    return {**out, 'name_keys': list(fifa14.LEAGUE_NAME_STRINGS),
            'language_names': _languages(src, 'leagues', lid, found),
            'country_row': next(iter(_read_lines('nations', found['country'])), None),
            'images': list(src.league_image_paths(lid)), 'teams': _read_lines('teams', found['teams']),
            'basket_boards': boards}


def formation(game: str, basket: str, fid: int) -> Optional[dict]:
    """One row of the formations table: its columns (positions, spots, work rates, runs) and the teams that play it."""
    teams = 'SELECT team AS id, team AS ord FROM team_formations WHERE id = :id'
    out, found = _one(game, basket, 'formations', fid, {'teams': _lines('teams', teams, 'r.name_sort, s.ord')},
                      teams=_ids(teams))
    return out and {**out, 'teams': _read_lines('teams', found['teams'])}


def stadium(game: str, basket: str, src, sid: int) -> Optional[dict]:
    teams = "SELECT owner_id AS id, owner_id AS ord FROM parts WHERE list = 'stadiums' AND item = :id AND owner = 'team'"
    custom = 'stadium_custom_name'
    column = f"(SELECT json_extract(d.data, '$.{custom}') FROM documents d WHERE d.list = 'teams' AND d.id = r.id) AS {custom}"
    out, found = _one(game, basket, 'stadiums', sid, {'teams': _lines('teams', teams, 'r.name_sort, s.ord', column)},
                      teams=_ids(teams))
    return out and {**out, 'name_keys': list(fifa14.STADIUM_NAME_STRINGS),
                    'language_names': _languages(src, 'stadiums', sid, found),  # the Data tab
                    'teams': _read_lines('teams', found['teams'], custom)}


def adboard(game: str, name: str) -> Optional[dict]:
    with closing(queries.connect(game)) as con:
        row = con.execute("SELECT data FROM documents WHERE list = 'adboards' AND id = ?", (name,)).fetchone()
    return json.loads(row['data']) if row else None


def team(game: str, basket: str, src, tid: int) -> Optional[dict]:
    """Everything of the team's screen but its kits and crowd, which come from the game's files."""
    leagues = 'SELECT j.value AS id, j.key AS ord FROM teams t, json_each(t.league_ids) j WHERE t.id = :id'
    squad = [f'"{c}"' for c in game_store.ROWS['players']]
    out, found = _one(game, basket, 'teams', tid, {
        'league_rows': _lines('leagues', leagues, 's.ord'),
        'roster': f"""(SELECT json_group_array(json_array({', '.join(f't.{c}' for c in squad)}, t.jersey, t.place, t.back,
                t.mine, t.inside)) FROM (
            SELECT p.*, s.jersey, s.position AS place, json_extract(x.names, '$.jersey') AS back,
                EXISTS (SELECT 1 FROM b.team_players k WHERE k.team = s.team AND k.player = s.player) AS mine,
                {queries.IN_PLAYERS.format('s.player')} AS inside
            FROM squads s CROSS JOIN players p ON p.id = +s.player LEFT JOIN player_rows x ON x.player = s.player
            WHERE s.team = :id ORDER BY COALESCE(s.position, 99), COALESCE(p.overall, 0) DESC, s.ord) t)""",
        'crest': 'COALESCE((SELECT k.crest_no_background FROM b.teams k WHERE k.team = r.id), 0)',
        'chants_on': '(SELECT json_group_array(k.chant) FROM b.team_chants k WHERE k.team = r.id)',
        'parts': """(SELECT json_group_object(part, off) FROM (SELECT DISTINCT p.part, EXISTS (SELECT 1 FROM b.off f
            WHERE f.owner = 'team' AND f.id = r.id AND f.part = p.part) AS off
            FROM parts p WHERE p.owner = 'team' AND p.owner_id = r.id))""",
        'stadiums': """(SELECT json_group_array(json(data)) FROM (SELECT d.data FROM parts p
            JOIN documents d ON d.list = 'stadiums' AND d.id = p.item
            WHERE p.owner = 'team' AND p.owner_id = r.id AND p.part = 'stadium' ORDER BY p.ord))"""},
        leagues=_ids(leagues))
    if out is None:
        return None
    roster = []
    names = [*game_store.ROWS['players'], 'jersey', 'place', 'back', 'mine', 'inside']
    for values in json.loads(found['roster']):
        p = dict(zip(names, values))
        roster.append({**game_store.summary('players', p), 'jersey_number': p['jersey'], 'link_position': p['place'],
                       'back_name': p['back'], 'link_position_name': fifa14.position_name(p['place']),
                       'picked': bool(p['mine']), 'in_basket': bool(p['inside'])})
    chants_on = set(json.loads(found['chants_on']))
    parts = json.loads(found['parts'])
    return {**out, 'name_keys': list(fifa14.TEAM_NAME_STRINGS), 'language_names': _languages(src, 'teams', tid, found),
            'league_rows': _read_lines('leagues', found['league_rows']), 'crest_no_background': bool(found['crest']),
            'roster': roster, 'stadiums': [s['detail'] for s in json.loads(found['stadiums'])],
            'chants': [{**c, 'state': 'full' if c['id'] in chants_on else 'none'} for c in out['chants']],
            # the team's parts in the basket (the selection tree's nodes): full | none, or None = the team has none
            'basket_parts': {part: ('full' if out['in_basket'] and not parts[part] else 'none') if part in parts else None
                             for part in tree.TEAM_PARTS}}


def player(game: str, basket: str, pid: int) -> Optional[dict]:
    out, found = _one(game, basket, 'players', pid, {
        'row': '(SELECT x.data FROM player_rows x WHERE x.player = r.id)',
        'columns': "(SELECT value FROM meta WHERE key = 'player_columns')",
        'names': '(SELECT x.names FROM player_rows x WHERE x.player = r.id)',
        'teams': """(SELECT json_group_array(json_array(team, name, jersey, position, mine)) FROM (
            SELECT s.team, t.name, s.jersey, s.position,
                EXISTS (SELECT 1 FROM b.team_players k WHERE k.team = s.team AND k.player = s.player) AS mine
            FROM squads s LEFT JOIN teams t ON t.id = +s.team WHERE s.player = r.id ORDER BY s.player_ord))""",
        'gear': """(SELECT json_group_array(json_array(p.part, p.item, e.name, e.id IS NOT NULL, EXISTS (SELECT 1 FROM b.off f
                WHERE f.owner = 'player' AND f.id = r.id AND f.part = p.part)))
            FROM parts p LEFT JOIN equipment e ON e.list = p.list AND e.id = p.item
            WHERE p.owner = 'player' AND p.owner_id = r.id)"""})
    if out is None:
        return None
    row = dict(zip(json.loads(found['columns']), json.loads(found['row'])))
    gear = {part: ({'code': code, 'name': name, 'found': bool(known)}, off)
            for part, code, name, known, off in json.loads(found['gear'])}
    return {
        **out,
        # the Accessories tab: the boot and goalkeeper glove he wears, and the generic eyes, hair and beard the game
        # shows on him (None: his face has its own, or none), each with whether it goes in the package (the player's
        # parts in the selection tree: full | none, or None = he has none)
        **{part: gear[part][0] if part in gear else None for part in tree.PLAYER_PARTS},
        'basket_parts': {part: ('full' if out['in_basket'] and not gear[part][1] else 'none') if part in gear else None
                         for part in tree.PLAYER_PARTS},
        'names': json.loads(found['names']),
        'weight': row.get('weight'),
        'preferred_foot': {1: 'right', 2: 'left'}.get(row.get('preferredfoot')),
        'positions': [{'code': p, 'name': fifa14.position_name(p)}
                      for p in (row.get(f'preferredposition{i}') for i in range(1, 5)) if isinstance(p, int) and p >= 0],
        'attributes': {name: row[col] for col, name in fifa14.ATTRIBUTES.items() if col in row},
        'appearance': {col: row[col] for col in fifa14.APPEARANCE if col in row},
        'traits': fifa14.traits_of(row),
        'all_traits': list(fifa14.TRAITS),
        'accessories': {col: row[col] for col in fifa14.ACCESSORIES if col in row},
        'accessory_places': fifa14.accessories_by_place(row),
        'animations': {col: row[col] for col in fifa14.ANIMATIONS if col in row},
        'career': {'contract_until': row.get('contractvaliduntil'), 'joined': fifa14.to_date(row.get('playerjointeamdate')),
                   'retiring': row.get('isretiring')},
        'teams': [{'id': tid, 'name': name, 'jersey_number': jersey, 'position': position,
                   'position_name': fifa14.position_name(position), 'picked': bool(mine)}
                  for tid, name, jersey, position, mine in json.loads(found['teams'])],
        'standalone': out['in_basket'] and out['basket_key'] == f'player:0:{pid}',
        'raw': row,
    }


def equipment(game: str, basket: str, kind: str, code: int) -> Optional[dict]:
    """A boot, glove, ball, generic eyes, hair or beard or kit font, with every player (`players`) or team (`teams`) of the
    game that uses it, in the basket or not, and the colors of a number font (None: not read yet)."""
    table = 'teams' if kind in USED_BY_TEAMS else 'players'
    out, found = _one(game, basket, kind, code, {
        'users': f"""(SELECT json_group_array(json_array(id, name)) FROM (SELECT o.id, o.name FROM users u
            JOIN {table} o ON o.id = +u.owner_id WHERE u.list = '{kind}' AND u.item = r.id ORDER BY o.name_sort, o.id))""",
        'colors': f"(SELECT colors FROM font_colors WHERE font = r.id AND '{kind}' = 'number_fonts')"})
    return out and {**out, table: [{'id': i, 'name': name} for i, name in json.loads(found['users'])],
                    'font_colors': json.loads(found['colors']) if found['colors'] else None}


def lookup(game: str, table: str, ids: list[int]) -> list[dict]:
    """Names of a few items by id, in the order asked."""
    with closing(queries.connect(game)) as con:
        rows: list[sqlite3.Row] = con.execute(f"SELECT id, name FROM {table} WHERE id IN ({','.join('?' * len(ids))})",
                                              ids).fetchall()
    names = {r['id']: r['name'] for r in rows}
    return [{'id': i, 'name': names[i]} for i in ids if i in names]

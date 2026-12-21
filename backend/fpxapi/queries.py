"""What the lists show, one query each: the open game's tables (game_store) with the basket's (basket_store) attached as
`b`. Search, filters, order, page and what goes with what are SQL; only the page shown is read."""
import json
import os
import sqlite3
from contextlib import closing
from typing import Optional

from . import game_store, tree, views

VIA_SHOWN = 3  # owner names a list row shows (the rest only counted)

# what each owner of a part is in the basket: its kind, id, and its place in the order the basket has
# (the teams, the leagues, the players on their own and then the teams' players)
OWNERS = {
    'team': "SELECT 'team' AS owner, team AS id, 0 AS kind_ord, ord FROM b.teams",
    'league': "SELECT 'league', item, 1, ord FROM b.picks WHERE list = 'leagues'",
    'player': """SELECT 'player', id, 2, MIN(ord) FROM (
                     SELECT item AS id, ord FROM b.picks WHERE list = 'players' UNION ALL
                     SELECT p.player, (t.ord + 1) * 1000000 + p.ord FROM b.team_players p JOIN b.teams t ON t.team = p.team)
                 GROUP BY id""",
}
OWNERS_OF = {'stadiums': ('team',), 'adboards': ('team', 'league'), 'balls': ('team',),
             **{lst: ('team',) for lst in tree.FONT_LIST.values()},
             **{lst: ('player',) for lst in tree.PART_LIST.values()}}
# A unary + ("id = +t.team") takes the declared type off a column: the ids of the lists' tables have none, and SQLite only
# looks a value up in their key (instead of reading the whole table) when the other side has none either.
NODE = {'stadiums': 'onestadium', 'adboards': 'adboard', 'formations': 'oneformation'}  # the selection tree's kinds
INSIDE = {'nations': 'nation', 'leagues': 'league', 'teams': 'team', 'players': 'player'}  # the ones with things inside
IN_PLAYERS = """(EXISTS (SELECT 1 FROM b.picks k WHERE k.list = 'players' AND k.item = {0})
    OR EXISTS (SELECT 1 FROM b.team_players k WHERE k.player = {0}))"""


def connect(game: str, basket: Optional[str] = None) -> sqlite3.Connection:
    con = sqlite3.connect(_uri(game), uri=True, timeout=30)
    con.row_factory = sqlite3.Row
    if basket:
        con.execute('ATTACH ? AS b', (_uri(basket),))
    return con


def _uri(path: str) -> str:
    """Only a file that is there (never made empty by opening it)."""
    path = os.path.abspath(path).replace('\\', '/').replace('%', '%25').replace('?', '%3f').replace('#', '%23')
    return f"file:{'' if path.startswith('/') else '/'}{path}?mode=rw"


def _going(lists, one: bool = False) -> str:
    """The parts that go in the package with a team, league or player of the basket, of `lists` (`one`: only :id)."""
    owners = ' UNION ALL '.join(OWNERS[o] for o in OWNERS if any(o in OWNERS_OF[lst] for lst in lists))
    names = ', '.join(f"'{lst}'" for lst in lists)
    return f"""owners (owner, id, kind_ord, ord) AS MATERIALIZED ({owners}),
        going AS MATERIALIZED (
            SELECT p.list, p.item, o.owner, o.id, o.kind_ord, o.ord
            FROM owners o CROSS JOIN parts p
                ON p.owner = o.owner AND p.owner_id = o.id AND p.list IN ({names}) {'AND p.item = :id' if one else ''}
            WHERE NOT EXISTS (SELECT 1 FROM b.off f WHERE f.owner = p.owner AND f.id = p.owner_id AND f.part = p.part))"""


GONE = """gone (player, n) AS MATERIALIZED (
            SELECT f.id, COUNT(*) FROM b.off f CROSS JOIN parts p
                ON p.owner = 'player' AND p.owner_id = f.id AND p.part = f.part
            WHERE f.owner = 'player' GROUP BY f.id)"""  # how many parts are left out of each player


def _states(nations: str = '', leagues: str = '', teams: str = '') -> str:
    """How much of what is right inside each country, league and team goes: <kind>_now (id, own: the item itself goes,
    on_: how many of the nodes inside have something that goes, full_: how many go whole; the total is in `insides`).
    Only for the ids the given queries select and, for a country or a league, what is inside it. A team not in the
    basket has no line."""
    none = 'SELECT NULL AS id WHERE 0'
    return f"""nation_scope (id) AS MATERIALIZED ({nations or none}),
        league_scope (id) AS MATERIALIZED ({leagues or none} UNION
            SELECT l.id FROM nation_scope s CROSS JOIN nation_leagues n ON n.nation = s.id JOIN leagues l ON l.id = +n.league),
        team_scope (id) AS MATERIALIZED (SELECT s.id FROM ({teams or none} UNION
            SELECT t.team FROM league_scope s CROSS JOIN league_teams t ON t.league = s.id) s JOIN b.teams k ON k.team = s.id),
        {GONE},
        squad_now (id, on_, gone) AS MATERIALIZED (
            SELECT s.id, COUNT(*), COUNT(g.player) FROM team_scope s CROSS JOIN b.team_players k ON k.team = s.id
            CROSS JOIN squads q ON q.team = k.team AND q.player = k.player LEFT JOIN gone g ON g.player = k.player
            GROUP BY s.id),
        team_now (id, own, on_, full_) AS MATERIALIZED (
            SELECT id, 1, parts_on + (chants_on > 0) + players_on,
                   parts_on + (chants_on > 0 AND chants_on = chants_all) + players_full
            FROM (SELECT s.id, COALESCE(q.on_, 0) AS players_on, COALESCE(q.on_ - q.gone, 0) AS players_full,
                    (SELECT COUNT(DISTINCT p.part) FROM parts p WHERE p.owner = 'team' AND p.owner_id = s.id
                        AND NOT EXISTS (SELECT 1 FROM b.off f WHERE f.owner = 'team' AND f.id = s.id AND f.part = p.part))
                        AS parts_on,
                    (SELECT COUNT(*) FROM chants c JOIN b.team_chants k ON k.team = c.team AND k.chant = c.chant
                     WHERE c.team = s.id) AS chants_on,
                    (SELECT COUNT(*) FROM chants c WHERE c.team = s.id) AS chants_all
                  FROM team_scope s LEFT JOIN squad_now q ON q.id = s.id)),
        league_now (id, own, on_, full_) AS MATERIALIZED (
            SELECT id, own, boards + teams_on, boards + teams_full
            FROM (SELECT s.id, EXISTS (SELECT 1 FROM b.picks k WHERE k.list = 'leagues' AND k.item = s.id) AS own,
                    EXISTS (SELECT 1 FROM b.picks k WHERE k.list = 'leagues' AND k.item = s.id)
                        AND EXISTS (SELECT 1 FROM parts p WHERE p.owner = 'league' AND p.owner_id = s.id)
                        AND NOT EXISTS (SELECT 1 FROM b.off f WHERE f.owner = 'league' AND f.id = s.id
                                                                    AND f.part = 'adboards') AS boards,
                    COUNT(t.id) AS teams_on, COALESCE(SUM(t.full_ = i.total), 0) AS teams_full
                  FROM league_scope s LEFT JOIN league_teams m ON m.league = s.id LEFT JOIN team_now t ON t.id = m.team
                  LEFT JOIN insides i ON i.owner = 'team' AND i.id = t.id GROUP BY s.id)),
        nation_now (id, own, on_, full_) AS MATERIALIZED (
            SELECT s.id, EXISTS (SELECT 1 FROM b.picks k WHERE k.list = 'nations' AND k.item = s.id),
                   COALESCE(SUM(l.own OR l.on_ > 0), 0), COALESCE(SUM(l.own AND l.full_ = i.total), 0)
            FROM nation_scope s LEFT JOIN nation_leagues n ON n.nation = s.id LEFT JOIN league_now l ON l.id = +n.league
            LEFT JOIN insides i ON i.owner = 'league' AND i.id = l.id GROUP BY s.id)"""


def state_of(own: Optional[bool], on: int, full: int, total: int) -> str:
    """The checkbox of a node (the states of tree.py). own: the item itself goes (None: a group, only what is inside);
    on, full, total: the nodes right inside that have something that goes, that go whole, and all of them."""
    if total == 0:
        return 'full' if own else 'none'
    if own is not False and full == total:
        return 'full'
    if on == 0:
        return 'only' if own else 'none'
    return 'part'


def _words(q: str, params: dict) -> list[str]:
    out = []
    for n, word in enumerate(views.fold(q).split()):
        params[f'w{n}'] = word
        out.append(f'instr(r.search, :w{n}) > 0')
    return out


def _filters(kind: str, asked: dict, params: dict) -> list[str]:
    """The conditions of the filters of one list (`asked`: what the screen sent; a value it does not know = none)."""
    out = []

    def yes_no(name: str, condition: str):
        if asked.get(name) in ('yes', 'no'):
            out.append(condition if asked[name] == 'yes' else f'NOT ({condition})')
    q = asked.get('q') or ''
    words = _words(q, params)
    if kind == 'adboards' and words:  # the whole name of a board = that one
        params['name'] = q.strip().lower()
        out.append(f"CASE WHEN EXISTS (SELECT 1 FROM adboards WHERE id = :name) THEN r.id = :name "
                   f"ELSE {' AND '.join(words)} END")
    else:
        out += words

    def value(name: str, condition: str):
        if asked.get(name) is not None:
            params[name] = asked[name]
            out.append(condition)
    if kind == 'nations':
        value('confederation', 'r.confederation = :confederation')
        yes_no('leagues', 'r.league_count > 0')
    elif kind == 'leagues':
        value('country', 'r.country_id = :country')
        value('level', 'r.level = :level')
    elif kind == 'teams':
        value('league', 'r.id IN (SELECT team FROM league_teams WHERE league = :league)')
        yes_no('kits', 'r.kit_count > 0')
        yes_no('national', 'r.national_team_of IS NOT NULL')
    elif kind == 'players':
        if asked.get('team') is not None:  # a team says more than its league
            value('team', 'r.id IN (SELECT player FROM squads WHERE team = :team)')
        else:
            value('league', 'r.id IN (SELECT s.player FROM league_teams t JOIN squads s ON s.team = t.team '
                            'WHERE t.league = :league)')
        value('nation', 'r.nationality_id = :nation')
        value('position', 'r.position_code = :position')
        value('min_overall', 'COALESCE(r.overall, 0) >= :min_overall')
        value('max_overall', 'COALESCE(r.overall, 0) <= :max_overall')
        yes_no('face', 'r.has_face')
    elif kind == 'stadiums':
        value('country', 'r.country_id = :country')
        yes_no('home', 'r.home_team_id IS NOT NULL')
    elif kind == 'adboards' and asked.get('kind') in ('game', 'specific'):
        params['kind'] = asked['kind']
        out.append('r.kind = :kind')
    elif kind == 'formations':
        if asked.get('kind') in ('shared', 'team'):
            out.append('r.shared' if asked['kind'] == 'shared' else 'NOT r.shared')
        yes_no('used', 'r.team_count > 0')
    elif kind == 'fonts':
        yes_no('used', f'{TEAM_COUNT} > 0')
    elif kind in views.EQUIPMENT_KIND:
        yes_no('used', 'r.wearers > 0')
    if kind in ('teams', 'players'):
        yes_no('in_basket', 'EXISTS (SELECT 1 FROM b.teams k WHERE k.team = r.id)' if kind == 'teams'
               else IN_PLAYERS.format('r.id'))
        return out
    going = '' if kind not in OWNERS_OF and kind != 'fonts' else ' OR EXISTS (SELECT 1 FROM going g WHERE g.list = {0} AND g.item = r.id)'
    yes_no('in_basket', f'(EXISTS (SELECT 1 FROM b.picks k WHERE k.list = {{0}} AND k.item = r.id){going})'
           .format(_list_sql(kind)))
    return out


# the teams whose kits use a font
TEAM_COUNT = "(SELECT COUNT(*) FROM parts p WHERE p.list = r.list AND p.item = r.id AND p.owner = 'team')"


def _table(kind: str) -> str:
    return 'equipment' if kind == 'fonts' or kind in views.EQUIPMENT_KIND else kind


def _list_sql(kind: str) -> str:
    """The basket's list a row belongs to."""
    return 'r.list' if _table(kind) == 'equipment' else f"'{kind}'"


def _order(kind: str, key: str, desc: bool) -> str:
    way = 'DESC' if desc else 'ASC'
    if kind == 'fonts' and key in ('kind', 'team_count'):
        by = 'r.list' if key == 'kind' else TEAM_COUNT
    else:
        by = f'r."{key}_sort"' if key in game_store.SORTED_TEXTS[_table(kind)] else f'r."{key}"'
    # empty values last, always by id; the number fonts first when a name font has the same id
    return f'{by} IS NULL, {by} {way}, CASE WHEN {by} IS NULL THEN r.id END, r.id {way}' + \
        (', r.list DESC' if kind == 'fonts' else '')


def only(kind: str, lists: Optional[list[str]] = None) -> str:
    """The condition of the lines of `lists` in the table they share; without it, of the line :id of `kind`."""
    if lists:
        return f"r.list IN ({', '.join(repr(lst) for lst in lists)})"
    return 'r.id = :id' + (f" AND r.list = '{kind}'" if _table(kind) == 'equipment' else '')


def page_sql(kind: str, lists: list[str], where: str, order: str, more: str = '', scopes: Optional[dict] = None,
             one: bool = False) -> str:
    """The lines (`line`) of a list that pass `where`, only the :page of :size of them. For the screen of `one` item (:id):
    `more` columns and the `scopes` (_states) of the lists they have."""
    table, of = _table(kind), _list_sql(kind)
    owned = kind == 'fonts' or kind in OWNERS_OF
    going = _going(lists, one) + ',' if owned else ''
    via = f"""(SELECT COUNT(*) FROM going g WHERE g.list = {of} AND g.item = r.id) AS via_total,
        (SELECT json_group_array(name) FROM (
            SELECT COALESCE(NULLIF(CASE g.owner WHEN 'team' THEN (SELECT name FROM teams WHERE id = +g.id)
                                                WHEN 'league' THEN (SELECT name FROM leagues WHERE id = +g.id)
                                                ELSE (SELECT name FROM players WHERE id = +g.id) END, ''), '#' || g.id) AS name
            FROM going g WHERE g.list = {of} AND g.item = r.id
            ORDER BY g.kind_ord, g.ord LIMIT {VIA_SHOWN})) AS via_names,""" if owned else ''
    fonts = f"""{TEAM_COUNT} AS team_count,
        (SELECT colors FROM font_colors WHERE font = r.id AND r.list = 'number_fonts') AS font_colors,""" \
        if kind == 'fonts' else ''
    state, joined = inside_columns(kind) if kind in INSIDE else ('', '')
    now = ''
    if kind == 'players':
        now = f', {GONE}'
    elif kind in INSIDE or scopes:
        asked = [(INSIDE.get(kind) and kind, 'SELECT id FROM shown'), *(scopes or {}).items()]
        now = ', ' + _states(**{lst: ' UNION '.join(sql for name, sql in asked if name == lst) for lst, _ in asked if lst})
    same = 'r.id = s.id' + (' AND r.list = s.list' if table == 'equipment' else '')
    return f"""WITH {going}
        found AS MATERIALIZED (SELECT r.id, {of} AS list, ROW_NUMBER() OVER (ORDER BY {order}) AS n
                               FROM {table} r WHERE {where}),
        counted AS MATERIALIZED (SELECT COUNT(*) AS total FROM found),
        shown AS MATERIALIZED (SELECT * FROM found ORDER BY n LIMIT :size OFFSET
            (SELECT (MIN(:page, MAX(1, (total + :size - 1) / :size)) - 1) * :size FROM counted)){now}
        SELECT r.*, s.list AS basket_list, (SELECT total FROM counted) AS _total, {via} {fonts} {state} {more}
               EXISTS (SELECT 1 FROM b.picks k WHERE k.list = s.list AND k.item = r.id) AS picked
        FROM shown s CROSS JOIN {table} r ON {same} {joined} ORDER BY s.n"""


def line(kind: str, r) -> dict:
    """What a list shows of a row of page_sql."""
    item = {**game_store.summary(_table(kind), r), 'in_basket': bool(r['picked']),
            'basket_key': _key(r['basket_list'], r['id']), 'basket_state': 'full' if r['picked'] else 'none',
            'basket_count': None}
    if kind in INSIDE:
        own, on = bool(r['_own']), r['_on'] or 0
        item.update(in_basket=own, basket_key=f"player:{r['_team']}:{r['id']}" if kind == 'players'
                    else f"{INSIDE[kind]}:{r['id']}", basket_state=state_of(own, on, r['_full'] or 0, r['_inside']),
                    basket_count={'on': on, 'total': r['_inside']} if r['_inside'] else None)
    if kind == 'teams':
        item['basket_players'] = r['_players']
    if kind == 'fonts' or kind in OWNERS_OF:
        item['basket_via'] = {'names': json.loads(r['via_names']), 'total': r['via_total']} if r['via_total'] else None
    if kind == 'fonts':
        item.update(kind=r['basket_list'], team_count=r['team_count'],
                    font_colors=json.loads(r['font_colors']) if r['font_colors'] else None)
    return item


def item_list(game: str, basket: str, kind: str, asked: dict, sort: Optional[str], direction: Optional[str],
              page: int, size: int, ids_only: bool = False) -> dict:
    """One page of a list, each line with its node of the selection tree: basket_key, in_basket (the item itself goes),
    basket_state and basket_count ({on, total} of what is right inside: countries, leagues, teams and players). The
    items that also go as a part of something (stadiums, adboards, 'fonts' and the lists of equipment) say with which
    teams, leagues or players (basket_via). `ids_only`: the ids (fonts: the selection tree's keys) of every line that
    passes the filters."""
    params: dict = {'size': size if size in views.PAGE_SIZES else views.DEFAULT_PAGE_SIZE, 'page': max(1, page)}
    key, desc = views.order_of(kind, sort, direction)
    lists = [views.FONT_TYPES[asked['type']]] if asked.get('type') in views.FONT_TYPES else \
        list(views.FONT_TYPES.values()) if kind == 'fonts' else [kind]
    table, of = _table(kind), _list_sql(kind)
    where = ' AND '.join(([only(kind, lists)] if table == 'equipment' else []) + _filters(kind, asked, params)) or '1'
    if ids_only:
        going = _going(lists) + ',' if kind == 'fonts' or kind in OWNERS_OF else ''
        with closing(connect(game, basket)) as con:
            rows = con.execute(f"WITH {going} one AS (SELECT 1) SELECT r.id, {of} AS list FROM {table} r WHERE {where} "
                               f"ORDER BY {'r.list DESC, ' if kind == 'fonts' else ''}r.id", params).fetchall()
        return {'ids': [_key(r['list'], r['id']) if kind == 'fonts' else r['id'] for r in rows]}
    with closing(connect(game, basket)) as con:
        rows = con.execute(page_sql(kind, lists, where, _order(kind, key, desc)), params).fetchall()
    items = [line(kind, r) for r in rows]
    total = rows[0]['_total'] if rows else 0
    pages = max(1, -(-total // params['size']))
    return {'items': items, 'total': total, 'page': min(params['page'], pages), 'size': params['size'], 'pages': pages,
            'sort': key, 'dir': 'desc' if desc else 'asc'}


def inside_columns(kind: str) -> tuple[str, str]:
    """(columns, joins) that say how much of what is inside each line `r` goes: _own, _on, _full, _inside. They read the
    CTEs of _states (players: GONE)."""
    one = INSIDE[kind]
    total = f"LEFT JOIN insides i ON i.owner = '{one}' AND i.id = r.id"
    if kind == 'players':  # his node is where the basket has him: on his own, or the first of its teams that does
        own = IN_PLAYERS.format('r.id')
        on = f'CASE WHEN {own} THEN i.total - COALESCE(g.n, 0) ELSE 0 END'
        return f"""{own} AS _own, {on} AS _on, {on} AS _full, COALESCE(i.total, 0) AS _inside,
            CASE WHEN EXISTS (SELECT 1 FROM b.picks k WHERE k.list = 'players' AND k.item = r.id) THEN 0
                 ELSE COALESCE((SELECT t.team FROM b.team_players p JOIN b.teams t ON t.team = p.team
                                WHERE p.player = r.id ORDER BY t.ord LIMIT 1), 0) END AS _team,""", \
            f'{total} LEFT JOIN gone g ON g.player = r.id'
    players = '(SELECT COUNT(*) FROM b.team_players p WHERE p.team = r.id) AS _players,' if kind == 'teams' else ''
    return f"""w.own AS _own, w.on_ AS _on, w.full_ AS _full, COALESCE(i.total, 0) AS _inside, {players}""", \
        f'{total} LEFT JOIN {one}_now w ON w.id = r.id'


def _key(lst: str, item) -> str:
    """The selection tree's node of an item picked on its own."""
    return f'{NODE[lst]}:{item}' if lst in NODE else f'gear:{lst}:{item}'


PICKED = """SELECT list, COUNT(*) AS n FROM b.picks WHERE list {} GROUP BY list
    UNION ALL SELECT 'teams', COUNT(*) FROM b.teams
    UNION ALL SELECT 'players', COUNT(*) FROM (SELECT player FROM b.team_players
                                               UNION SELECT item FROM b.picks WHERE list = 'players')"""


COUNTED = ('nations', 'leagues', 'teams', 'players', 'stadiums', 'adboards', 'formations', *views.EQUIPMENT_KIND)


def _counts_sql(game: bool) -> str:
    """(list, n) of how many of each go in the package. With a game open, the stadiums, board files, equipment and fonts
    are the ones picked on their own and the ones that go with something (each once, equipment and fonts only if the
    game has them)."""
    if not game:
        return PICKED.format("<> 'players'")
    return f"""WITH {_going(tree.OWNED_LISTS)},
            every AS (SELECT list, item FROM going UNION
                      SELECT list, item FROM b.picks WHERE list IN (SELECT DISTINCT list FROM equipment)
                                                           OR list IN ('stadiums', 'adboards'))
            SELECT list, COUNT(*) AS n FROM every e WHERE list IN ('stadiums', 'adboards')
                OR EXISTS (SELECT 1 FROM equipment r WHERE r.list = e.list AND r.id = e.item) GROUP BY list
            UNION ALL {PICKED.format("IN ('nations', 'leagues', 'formations')")}"""


def _counted(rows) -> dict:
    return {**dict.fromkeys(COUNTED, 0), **dict(rows)}


def _connect_any(game: Optional[str], basket: str) -> sqlite3.Connection:
    """The game's tables with the basket's, or only the basket's when no game is open."""
    if game:
        return connect(game, basket)
    con = sqlite3.connect(':memory:', uri=True, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute('ATTACH ? AS b', (_uri(basket),))
    return con


def counts(game: Optional[str], basket: str) -> dict:
    """How many of each go in the package (_counts_sql)."""
    with closing(_connect_any(game, basket)) as con:
        return _counted(tuple(r) for r in con.execute(_counts_sql(bool(game))).fetchall())


def basket_view(game: Optional[str], basket: str) -> dict:
    """What the basket has, in the order it was picked, with the names the open game gives (None: it lacks it, or no game
    is open; equipment: `found`), its form and its counts."""
    def picked(lst: str, values: str) -> str:
        return f"""(SELECT json_group_array(json_array({values})) FROM (
            SELECT k.item AS id FROM b.picks k WHERE k.list = '{lst}' ORDER BY k.ord) k)"""

    def named(table: str) -> str:
        return f'(SELECT name FROM {table} WHERE id = k.id)' if game else 'NULL'
    gear = {lst: picked(lst, f"""k.id, {f"EXISTS (SELECT 1 FROM equipment e WHERE e.list = '{lst}' AND e.id = k.id)"
                                        if game else 0},
                         {f"(SELECT name FROM equipment e WHERE e.list = '{lst}' AND e.id = k.id)" if game else 'NULL'}""")
            for lst in views.EQUIPMENT_KIND}
    columns = {
        **{lst: picked(lst, f'k.id, {named(lst)}') for lst in ('nations', 'leagues', 'players', 'stadiums', 'formations')},
        'adboards': picked('adboards', f"k.id, {'(SELECT id FROM adboards WHERE id = k.id)' if game else 'NULL'}"),
        'teams': f"""(SELECT json_group_array(json_array(k.id, name, mine, roster, crest)) FROM (
            SELECT k.team AS id, {'(SELECT name FROM teams WHERE id = +k.team)' if game else 'NULL'} AS name, k.crest_no_background AS crest,
                   (SELECT COUNT(*) FROM b.team_players p WHERE p.team = k.team) AS mine,
                   {'(SELECT player_count FROM teams WHERE id = +k.team)' if game else 'NULL'} AS roster
            FROM b.teams k ORDER BY k.ord) k)""",
        **gear,
        'form': '(SELECT json_group_object(field, json(value)) FROM b.form)',
        'counts': f'(SELECT json_group_object(list, n) FROM ({_counts_sql(bool(game))}))',
    }
    with closing(_connect_any(game, basket)) as con:
        row = con.execute(f"SELECT {', '.join(f'{sql} AS {name}' for name, sql in columns.items())}").fetchone()
    found = {name: json.loads(row[name]) for name in columns}
    out = {lst: [{'id': i, 'name': name} for i, name in found[lst]]
           for lst in ('nations', 'leagues', 'players', 'stadiums', 'formations', 'adboards')}
    out['teams'] = [{'id': i, 'name': name, 'players': mine, 'roster': roster, 'crest_no_background': bool(crest)}
                    for i, name, mine, roster, crest in found['teams']]
    out.update({lst: [{'id': i, 'found': bool(known), 'name': name} for i, known, name in found[lst]] for lst in gear})
    return {**out, 'form': found['form'], 'counts': _counted(found['counts'].items())}


def options(game: str) -> dict:
    """The small lists of the filter selects: leagues, countries that something is from, teams, confederations and
    levels."""
    with closing(sqlite3.connect(_uri(game), uri=True, timeout=30)) as con:
        rows = con.execute("""SELECT 'leagues', id, name, name_sort AS s FROM leagues
            UNION ALL SELECT 'teams', id, name, name_sort FROM teams
            UNION ALL SELECT 'nations', id, name, name_sort FROM nations WHERE id IN (
                SELECT nationality_id FROM players UNION SELECT country_id FROM leagues UNION SELECT country_id FROM stadiums)
            UNION ALL SELECT DISTINCT 'confederations', confederation, NULL, NULL FROM nations WHERE confederation IS NOT NULL
            UNION ALL SELECT DISTINCT 'levels', level, NULL, NULL FROM leagues WHERE level IS NOT NULL
            ORDER BY s, 2""").fetchall()
    out: dict = {name: [] for name in ('leagues', 'nations', 'confederations', 'teams', 'levels')}
    for name, oid, text, _ in rows:
        out[name].append(oid if name in ('confederations', 'levels') else {'id': oid, 'name': text})
    return out


# ---- the selection tree -------------------------------------------------------------------------------------------

ORPHAN_LEAGUES = 'SELECT id FROM leagues WHERE id NOT IN (SELECT league FROM nation_leagues)'
ORPHAN_TEAMS = 'SELECT team AS id, ord FROM b.teams WHERE team NOT IN (SELECT team FROM league_teams)'
PART_KINDS = ', '.join(f"'{kind}'" for kind in tree.PLAYER_PARTS)
TWO_IDS = ('player', 'chant', 'gear', *tree.PLAYER_PARTS)  # the kinds whose key has two


def _named(table: str, oid: str) -> str:
    """The name of an item, `#id` when the game does not have it."""
    return f"COALESCE((SELECT name FROM {table} WHERE id = +{oid}), '#' || {oid})"


def _place(parts, column: str) -> str:
    return f"CASE {column} {' '.join(f'WHEN {part!r} THEN {n}' for n, part in enumerate(parts))} END"


def _children(kind: str, ids: list) -> list[str]:
    """What is right inside a node, as queries of (its place, kind, a, b): a and b are the ids of the node's key."""
    if kind == 'nation':
        return ["SELECT n.ord, 'league', n.league, NULL FROM nation_leagues n JOIN leagues l ON l.id = +n.league "
                "WHERE n.nation = :a"]
    if kind == 'league':
        return ["SELECT DISTINCT -1, 'leagueboards', owner_id, NULL FROM parts WHERE owner = 'league' AND owner_id = :a",
                "SELECT ord, 'team', team, NULL FROM league_teams WHERE league = :a"]
    if kind == 'team':
        return [f"SELECT DISTINCT {_place(tree.TEAM_PARTS, 'part')} - 10, part, owner_id, NULL FROM parts "
                "WHERE owner = 'team' AND owner_id = :a",
                "SELECT -2, 'teamformation', team, NULL FROM team_formations WHERE team = :a",
                "SELECT DISTINCT -1, 'chants', team, NULL FROM chants WHERE team = :a",
                "SELECT ord, 'player', team, player FROM squads WHERE team = :a"]
    if kind == 'chants':
        return ["SELECT ord, 'chant', team, chant FROM chants WHERE team = :a"]
    if kind == 'player':
        return [f"SELECT {_place(tree.PLAYER_PARTS, 'part')}, part, :a, owner_id FROM parts "
                "WHERE owner = 'player' AND owner_id = :b"]
    if kind == 'group':
        node = {'players': "'player', 0, item", **{lst: f"'{one}', item, NULL" for lst, one in NODE.items()}}
        return [f"SELECT ord, {node.get(ids[0], "'gear', list, item")} FROM b.picks WHERE list = :a"]
    if kind == 'root':  # the countries and leagues with nothing that goes are left out afterwards
        return ["SELECT id, 'nation', id, NULL FROM nations",
                f"SELECT 1e9 + id, 'league', id, NULL FROM ({ORPHAN_LEAGUES})",
                f"SELECT 2e9 + ord, 'team', id, NULL FROM ({ORPHAN_TEAMS})",
                f"SELECT DISTINCT 3e9 + {_place(tree.GROUPS, 'list')}, 'group', list, NULL FROM b.picks "
                f"WHERE list IN ({', '.join(map(repr, tree.GROUPS))})"]
    return []


def _went_in(kind: str) -> str:
    """How many leagues, teams and players go inside a node, for the notice of what came with it (columns)."""
    leagues = {'nation': 'SELECT league AS id FROM nation_leagues WHERE nation = :a',
               'root': f'SELECT league AS id FROM nation_leagues UNION ALL {ORPHAN_LEAGUES}'}.get(kind)
    teams = 'SELECT team AS id FROM league_teams WHERE league = :a' if kind == 'league' else None
    if leagues:
        teams = f'SELECT t.team AS id FROM ({leagues}) l JOIN league_teams t ON t.league = l.id'
    if kind == 'root':
        teams += f' UNION ALL SELECT id FROM ({ORPHAN_TEAMS})'
    squads = 'SELECT :a AS id' if kind == 'team' else teams

    def count(what: str, ids: Optional[str], table: str) -> str:
        return f'(SELECT {what} FROM ({ids}) x JOIN {table} w ON w.id = x.id)' if ids else '0'
    alone = {'root': "(SELECT COUNT(*) FROM b.picks WHERE list = 'players')",
             'group': "(SELECT COUNT(*) FROM b.picks WHERE list = 'players' AND :a = 'players')"}.get(kind, '0')
    return f"""{count('COALESCE(SUM(w.own), 0)', leagues, 'league_now')} AS leagues_in,
            {count('COUNT(*)', teams, 'team_now')} AS teams_in,
            {count('COALESCE(SUM(w.on_), 0)', squads, 'squad_now')} + {alone} AS players_in"""


def _tree_sql(kind: str, ids: list) -> str:
    nodes = ' UNION ALL '.join(['SELECT NULL, :kind, :a, :b', *_children(kind, ids)])
    states = _states("SELECT a AS id FROM nodes WHERE kind = 'nation'", "SELECT a AS id FROM nodes WHERE kind = 'league'",
                     "SELECT a AS id FROM nodes WHERE kind = 'team'")

    def on(owner: str, oid: str, part: str) -> str:  # not left out
        return f"NOT EXISTS (SELECT 1 FROM b.off f WHERE f.owner = '{owner}' AND f.id = {oid} AND f.part = {part})"

    def picked(lst: str) -> str:
        return f"EXISTS (SELECT 1 FROM b.picks k WHERE k.list = '{lst}' AND k.item = n.a)"

    def team_part(value: str, part: str, joined: str = '') -> str:
        return f"(SELECT {value} FROM parts p {joined} WHERE p.owner = 'team' AND p.owner_id = n.a AND p.part = '{part}')"
    has_team = 'EXISTS (SELECT 1 FROM b.teams k WHERE k.team = n.a)'
    has_player = """CASE WHEN n.a = 0 THEN EXISTS (SELECT 1 FROM b.picks k WHERE k.list = 'players' AND k.item = n.b)
                ELSE EXISTS (SELECT 1 FROM b.team_players k WHERE k.team = n.a AND k.player = n.b) END"""
    player_left = f"({has_player}) * (n.total - COALESCE((SELECT g.n FROM gone g WHERE g.player = n.b), 0))"
    chants_on = """(SELECT COUNT(*) FROM b.team_chants k JOIN chants c ON c.team = k.team AND c.chant = k.chant
                WHERE k.team = n.a)"""
    # a part of a player: its code and the list that has it
    code = "(SELECT p.item FROM parts p WHERE p.owner = 'player' AND p.owner_id = n.b AND p.part = n.kind)"
    code_list = f"CASE n.kind {' '.join(f'WHEN {part!r} THEN {lst!r}' for part, lst in tree.PART_LIST.items())} END"
    return f"""WITH nodes (ord, kind, a, b) AS MATERIALIZED ({nodes}),
        {states},
        now (kind, id, own, on_, full_) AS MATERIALIZED (
            SELECT 'nation', * FROM nation_now UNION ALL SELECT 'league', * FROM league_now
            UNION ALL SELECT 'team', * FROM team_now),
        n AS (SELECT n.*, CASE n.kind WHEN 'chants' THEN (SELECT COUNT(*) FROM chants WHERE team = n.a)
                              WHEN 'group' THEN (SELECT COUNT(*) FROM b.picks WHERE list = n.a)
                              ELSE COALESCE((SELECT i.total FROM insides i WHERE i.owner = n.kind
                                             AND i.id = CASE n.kind WHEN 'player' THEN n.b ELSE n.a END), 0) END AS total
              FROM nodes n)
        SELECT n.ord, n.kind, n.a, n.b, n.total,
            CASE WHEN n.kind IN ('nation', 'league') THEN COALESCE(w.own, 0)
                 WHEN n.kind IN ('team', 'teamformation') THEN {has_team}
                 WHEN n.kind = 'player' THEN {has_player}
                 WHEN n.kind IN ('stadium', 'ball', 'adboards', 'fonts') THEN {has_team} AND {on('team', 'n.a', 'n.kind')}
                 WHEN n.kind = 'leagueboards' THEN {picked('leagues')} AND {on('league', 'n.a', "'adboards'")}
                 WHEN n.kind = 'chant' THEN EXISTS (SELECT 1 FROM b.team_chants k WHERE k.team = n.a AND k.chant = n.b)
                 WHEN n.kind IN ({PART_KINDS}) THEN ({has_player}) AND {on('player', 'n.b', 'n.kind')}
                 WHEN n.kind = 'onestadium' THEN {picked('stadiums')}
                 WHEN n.kind = 'adboard' THEN {picked('adboards')}
                 WHEN n.kind = 'oneformation' THEN {picked('formations')}
                 WHEN n.kind = 'gear' THEN EXISTS (SELECT 1 FROM b.picks k WHERE k.list = n.a AND k.item = n.b)
            END AS own,
            CASE n.kind WHEN 'player' THEN {player_left} WHEN 'chants' THEN {chants_on} WHEN 'group' THEN n.total
                        ELSE COALESCE(w.on_, 0) END AS on_,
            CASE n.kind WHEN 'player' THEN {player_left} WHEN 'chants' THEN {chants_on}
                        WHEN 'group' THEN n.total - (SELECT COUNT(*) FROM b.picks k JOIN gone g ON g.player = k.item
                                                     WHERE k.list = 'players' AND n.a = 'players')
                        ELSE COALESCE(w.full_, 0) END AS full_,
            CASE n.kind WHEN 'nation' THEN {_named('nations', 'n.a')}
                        WHEN 'league' THEN {_named('leagues', 'n.a')}
                        WHEN 'team' THEN {_named('teams', 'n.a')}
                        WHEN 'player' THEN {_named('players', 'n.b')}
                        WHEN 'onestadium' THEN {_named('stadiums', 'n.a')}
                        WHEN 'oneformation' THEN {_named('formations', 'n.a')}
                        WHEN 'stadium' THEN (SELECT group_concat(name, ', ') FROM (
                            SELECT {_named('stadiums', 'p.item')} AS name FROM parts p
                            WHERE p.owner = 'team' AND p.owner_id = n.a AND p.part = 'stadium' ORDER BY p.ord))
                        WHEN 'teamformation' THEN (SELECT name FROM team_formations WHERE team = n.a)
                        WHEN 'ball' THEN {team_part('e.name', 'ball', "JOIN equipment e ON e.list = 'balls' AND e.id = p.item")}
                        WHEN 'chant' THEN (SELECT name FROM chants WHERE team = n.a AND chant = n.b)
                        WHEN 'gear' THEN (SELECT name FROM equipment WHERE list = n.a AND id = n.b)
                        WHEN 'adboard' THEN n.a WHEN 'group' THEN n.a
                        ELSE (SELECT name FROM equipment WHERE list = {code_list} AND id = {code}) END AS name,
            CASE n.kind WHEN 'league' THEN (SELECT country FROM leagues WHERE id = +n.a)
                        WHEN 'player' THEN (SELECT position FROM players WHERE id = +n.b) END AS detail,
            CASE WHEN n.kind = 'ball' THEN {team_part('p.item', 'ball')}
                 WHEN n.kind = 'chant' THEN (SELECT sample FROM chants WHERE team = n.a AND chant = n.b)
                 WHEN n.kind = 'gear' THEN n.b WHEN n.kind IN ({PART_KINDS}) THEN {code} END AS code,
            CASE n.kind WHEN 'teamformation' THEN (SELECT id FROM team_formations WHERE team = n.a) END AS formation,
            CASE n.kind WHEN 'adboards' THEN {team_part('COUNT(*)', 'adboards')}
                        WHEN 'fonts' THEN {team_part('COUNT(*)', 'fonts')}
                        WHEN 'leagueboards' THEN (SELECT COUNT(*) FROM parts p WHERE p.owner = 'league' AND p.owner_id = n.a)
            END AS files,
            CASE WHEN n.kind IN ({PART_KINDS}) THEN (SELECT COUNT(*) FROM parts p
                WHERE p.list = {code_list} AND p.item = {code} AND p.owner = 'player' AND p.owner_id <> n.b
                AND {IN_PLAYERS.format('p.owner_id')} AND {on('player', 'p.owner_id', 'p.part')}) ELSE 0 END AS shared,
            {_went_in(kind)}
        FROM n LEFT JOIN now w ON w.kind = n.kind AND w.id = n.a
        ORDER BY n.ord IS NOT NULL, n.ord"""


def tree_view(game: str, basket: str, key: str, inside: bool) -> dict:
    """One node of the selection tree and the ones right inside it: {node, children}, each {key, kind, id, name, detail,
    code, state, count: {on, total} of what is right inside | None, shared: the other players of the basket that take the
    same thing}. A team's formation is only shown: it always goes with the team (locked). `inside`: the node also says
    how many leagues, teams and players of it go. ValueError: not a key."""
    kind, ids = tree.parse(key)
    if any(isinstance(i, int) and i >= 1 << 63 for i in ids):  # more than SQLite can hold
        raise ValueError(key)
    a, b = (*ids, None, None)[:2]
    with closing(connect(game, basket)) as con:
        rows = con.execute(_tree_sql(kind, ids), {'kind': kind, 'a': a, 'b': b}).fetchall()
    node, *children = [_node(r) for r in rows]
    if kind == 'root':
        children = [c for c in children if c['state'] != 'none' or c['kind'] not in ('nation', 'league')]
        node['state'] = state_of(None, len(children), sum(c['state'] == 'full' for c in children), len(children))
        node['count'] = {'on': len(children), 'total': len(children)} if children else None
    if inside:
        node['inside'] = {name: rows[0][f'{name}_in'] for name in ('leagues', 'teams', 'players')}
    return {'node': node, 'children': children}


def _node(r: sqlite3.Row) -> dict:
    kind, a, b = r['kind'], r['a'], r['b']
    two = kind in TWO_IDS
    own = None if kind in ('chants', 'group', 'root') else bool(r['own'])
    out = {'key': kind if kind == 'root' else f'{kind}:{a}:{b}' if two else f'{kind}:{a}', 'kind': kind,
           'id': b if two else a, 'name': r['name'], 'detail': r['detail'], 'code': r['code'],
           'state': state_of(own, r['on_'], r['full_'], r['total']),
           'count': {'on': r['on_'], 'total': r['total']} if r['total'] else None, 'shared': r['shared']}
    if kind == 'teamformation':
        out.update(id=r['formation'], locked=True)
    if r['files'] is not None:
        out['count_files'] = r['files']
    return out

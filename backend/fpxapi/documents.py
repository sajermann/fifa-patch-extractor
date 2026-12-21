"""What the screen of one item shows that never changes while the game is open and that no list has: written once, as one
JSON text per item, with the game's tables (game_store), so the screen is one query (details.py)."""
from typing import Iterator

from fpx import equipment, fifa14, looks

from . import tree, views
from .views import EQUIPMENT_LISTS, Index, asset_name


def every(src: fifa14.Fifa14Source, idx: Index) -> Iterator[tuple[str, int | str, dict]]:
    """(list, id, what its screen shows) of the countries, leagues, teams, stadiums, formations and board files."""
    for nid in src.nations:
        yield 'nations', nid, _nation(src, idx, nid)
    for lid in src.leagues:
        yield 'leagues', lid, _league(src, lid)
    for tid in src.teams:
        yield 'teams', tid, _team(src, idx, tid)
    for sid in src.stadiums:
        yield 'stadiums', sid, _stadium(src, idx, sid)
    for fid in src.formations:
        yield 'formations', fid, _formation(src, fid)
    for name, board in idx.adboards.items():
        yield 'adboards', name, _adboard(idx, board)


def _nation(src, idx: Index, nid: int) -> dict:
    team = idx.nations[nid]['national_team_id']
    audio = (src.related_rows('nationid', nid).get('audionation') or [None])[0]
    return {'names': src.nation_all_names(nid),
            'national_team': {'id': team, 'name': idx.teams[team]['name']} if team in idx.teams else None,
            'audio': audio or None, 'raw': src.nations[nid]}


def _league(src, lid: int) -> dict:
    return {'names': src.league_all_names(lid),
            'adboards': [{'name': asset_name(b), 'stadium': b['stadium'] or None, 'variant': b['variant']}
                         for b in src.league_adboards(lid)],
            'raw': src.leagues[lid]}


def _team(src, idx: Index, tid: int) -> dict:
    row = src.teams[tid]
    ball = row.get('balltype')
    rival = row.get('rivalteam')

    def player(pid):
        pid = pid if isinstance(pid, int) and pid > 0 else None
        return {'id': pid, 'name': idx.players[pid]['name']} if pid in idx.players else None
    return {
        'names': src.team_all_names(tid),
        'ratings': {'attack': row.get('attackrating'), 'midfield': row.get('midfieldrating'),
                    'defense': row.get('defenserating')},
        'colors': [[row.get(f'teamcolor{i}r'), row.get(f'teamcolor{i}g'), row.get(f'teamcolor{i}b')] for i in (1, 2, 3)],
        'leagues': [{'id': lid, 'name': idx.leagues[lid]['name']} for lid in src.team_leagues.get(tid, [])
                    if lid in idx.leagues],
        'captain': player(row.get('captainid')),
        'takers': {k: player(row.get(col)) for k, col in fifa14.TAKERS.items()},
        'formation': src.formation(tid),
        'club': {k: row.get(k) for k in fifa14.CLUB if k in row},
        'rival': {'id': rival, 'name': idx.teams[rival]['name']} if rival in idx.teams else None,
        'tactics': {k: row.get(k) for k in fifa14.TACTICS if k in row},
        'stadium_custom_name': src.stadium_custom_names.get(tid),
        'adboards': [asset_name(b) for b in src.team_adboards(tid)],
        'ball': equipment_ref(idx, 'balls', ball if isinstance(ball, int) and ball > 0 else None),
        'chants': [{'id': chant.id, 'name': chant.name, 'sample_id': chant.sample_id,
                    'groups': list(dict.fromkeys(use.group for use in chant.uses))}
                   for chant in src.team_chants(tid).values()],
        'raw': row,
    }


def equipment_ref(idx: Index, kind: str, code: int | None) -> dict | None:
    """A database assignment can point to a code missing from the equipment catalogue."""
    if code is None:
        return None
    item = idx.equipment[kind].get(code)
    return {'code': code, 'name': item['name'] if item else None, 'found': item is not None}


def _stadium(src, idx: Index, sid: int) -> dict:
    return {
        'detail': idx.stadium(sid),
        # the dressing files a patch's stadium script names after the stadium (banners on the stands; none in the
        # clean game): the tournament they are for (None = any), and the league with that id
        'dressings': [{'name': asset_name(b), 'tournament': b['tournament'] or None,
                       'league': idx.leagues[b['tournament']]['name'] if b['tournament'] in idx.leagues else None}
                      for b in src.stadium_dressings(sid)],
    }


def _formation(src, fid: int) -> dict:
    found = src.formation_by_id(fid)
    return {'columns': {k: v for k, v in found['row'].items() if isinstance(v, (int, float)) and not isinstance(v, bool)},
            'row': src.formations[fid]}


def _adboard(idx: Index, board: dict) -> dict:
    return {
        **board,
        'competitions': [{'id': cid, 'name': idx.leagues[cid]['name'] if cid in idx.leagues else None}
                         for cid, number in views.GAME_ADBOARD_BY_COMPETITION.items() if number == board['number']],
        'default': board['number'] == views.DEFAULT_GAME_ADBOARD,
        'stadium_name': idx.stadiums[board['stadium']]['name'] if board['stadium'] in idx.stadiums else None,
    }


def users(src, idx: Index) -> Iterator[tuple[str, int, int]]:
    """(list, code, id of the player or team) of who the game's database says uses each boot, glove, ball, eyes, hair,
    beard and kit font (whether or not it goes with him in a package: that is `parts`)."""
    columns = {EQUIPMENT_LISTS[kind]: (table, column) for kind, (table, column, *_) in equipment.EQUIPMENT.items()}
    columns.update({EQUIPMENT_LISTS[kind]: ('players', looks.COLUMN[kind]) for kind in looks.PLAYER_KINDS})
    for lst, (table, column) in columns.items():
        for oid, row in getattr(src, table).items():
            if row.get(column) in idx.equipment[lst]:
                yield lst, row[column], oid
    for tid in src.teams:
        for kind, fonts in looks.team_fonts(src, tid).items():
            for font in fonts:
                yield tree.FONT_LIST[kind], font, tid

"""What goes with what, worked out from the game itself: the tests compare the queries with it."""
from fpx import fifa14, looks
from fpxapi import tree


def with_owners(d: dict, src: fifa14.Fifa14Source) -> dict[str, dict]:
    """The stadiums, board files, boots, gloves, balls, generic eyes, hair and beards and kit fonts that go as a part
    of something else of the basket, by list: {stadiums: {id: [owner key]}, adboards: {file name: [...]},
    <GEAR_LISTS>: {code: [...]}}. Owner keys: team:<id>, league:<id>, player:<id>. A part left out (the basket's
    `off`) does not count. The fonts are the ones the kits' rows name."""
    off = d.get('off', {})
    # dicts as ordered sets: a big selection has thousands of owners, and looking each one up in a list took seconds
    out: dict[str, dict] = {lst: {} for lst in tree.OWNED_LISTS}

    def add(lst, item, owner):
        out[lst].setdefault(item, {})[owner] = None
    players = dict.fromkeys(d['players'])
    for k, team in d['teams'].items():
        tid = int(k)
        players.update(dict.fromkeys(team['players']))
        parts_off = off.get(f'team:{tid}', [])
        if 'stadium' not in parts_off:
            for sid in src.team_stadiums.get(tid, []):
                add('stadiums', sid, f'team:{tid}')
        if 'adboards' not in parts_off:
            for b in src.team_adboards(tid):
                add('adboards', tree.board_name(b['path']), f'team:{tid}')
        ball = (src.teams.get(tid) or {}).get('balltype')
        if 'ball' not in parts_off and isinstance(ball, int) and ball > 0:
            add('balls', ball, f'team:{tid}')
        if 'fonts' not in parts_off:
            for kind, fonts in looks.team_fonts(src, tid).items():
                for font in fonts:
                    add(tree.FONT_LIST[kind], font, f'team:{tid}')
    for lid in d['leagues']:
        if 'adboards' not in off.get(f'league:{lid}', []):
            for b in src.league_adboards(lid):
                add('adboards', tree.board_name(b['path']), f'league:{lid}')
    for pid in players:
        row = src.players.get(pid) or {}
        for kind in tree.GEAR_PARTS:
            code = row.get(tree.GEAR_COLUMN[kind])
            if isinstance(code, int) and code > 0 and kind not in off.get(f'player:{pid}', []):
                add(tree.PART_LIST[kind], code, f'player:{pid}')
        for kind, code in looks.player_parts(src, pid).items():
            if kind not in off.get(f'player:{pid}', []):
                add(tree.PART_LIST[kind], code, f'player:{pid}')
    return {lst: {item: list(owners) for item, owners in items.items()} for lst, items in out.items()}

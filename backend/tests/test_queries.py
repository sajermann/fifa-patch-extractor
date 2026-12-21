"""The lists, the counts, the selection tree and the filters are one query each, and say what tree.py says."""
import json
import sqlite3

import fakegame
from owners import with_owners
import pytest
from conftest import wait
from fpxapi import main, tree, views

GEAR = tuple(views.EQUIPMENT_KIND)
INSIDE = {'/api/nations': 'nations', '/api/leagues': 'leagues', '/api/teams': 'teams', '/api/players': 'players'}
LISTS = {'/api/stadiums': 'stadiums', '/api/adboards': 'adboards', '/api/formations': 'formations', '/api/fonts': 'fonts',
         **{f'/api/equipment/{kind}': kind for kind in GEAR}}
ASKED = ['', '?q=a&in_basket=yes&sort=name&dir=desc', '?in_basket=no&page=9', '?ids_only=true&in_basket=yes']


@pytest.fixture
def statements(monkeypatch):
    """The SQL run since the list was last cleared."""
    seen: list[str] = []
    connect = sqlite3.connect

    def traced(*args, **kwargs):
        con = connect(*args, **kwargs)
        con.set_trace_callback(seen.append)
        return con
    monkeypatch.setattr(sqlite3, 'connect', traced)
    return seen


def _reads(statements) -> list[str]:
    return [s for s in statements if s.split()[0] in ('SELECT', 'WITH')]


@pytest.fixture
def picked(client):
    """A basket with whole teams, parts left out, a player on his own and items on their own."""
    wait(lambda: sqlite3.connect(main.source.tables).execute("SELECT 1 FROM meta WHERE key = 'names'").fetchone())

    def op(key, mode='all'):
        assert client.post('/api/basket', json={'op': 'tree', 'args': {'key': key, 'mode': mode}}).status_code == 200
    op(f'player:0:{fakegame.SMALL_TEAM_PLAYERS[0]}')
    op(f'league:{fakegame.LEAGUE}')
    op(f'team:{fakegame.SMALL_TEAM}')
    op(f'fonts:{fakegame.SMALL_TEAM}', 'none')
    op(f"boot:{fakegame.TEAM}:{main.source.src.team_links[fakegame.TEAM][0]['playerid']}", 'none')
    for kind, items in main.source.index.equipment.items():
        if items:
            op(f'gear:{kind}:{max(items)}')
    op('oneformation:8')
    return client


@pytest.mark.parametrize('url', [*LISTS, *INSIDE])
@pytest.mark.parametrize('asked', ASKED)
def test_a_list_is_one_query(picked, statements, url, asked):
    statements.clear()
    assert picked.get(url + asked).status_code == 200
    read = _reads(statements)
    assert len(read) == 1 and ('ids_only' in asked or ' LIMIT ' in read[0]), read


def test_the_status_counts_with_one_query(picked, statements):
    statements.clear()
    counts = picked.get('/api/status').json()['basket']
    assert len(_reads(statements)) == 1
    d, idx = main.basket.data, main.source.index
    owned = with_owners(d, main.source.src)
    want = {name: len(d[name]) for name in ('nations', 'leagues', 'teams', 'formations')}
    want['players'] = len(main.basket.player_ids())
    want.update({lst: len(set(d[lst]) | set(owned[lst])) for lst in ('stadiums', 'adboards')})
    want.update({lst: len({c for c in {*d[lst], *owned[lst]} if c in idx.equipment[lst]}) for lst in GEAR})
    assert counts == want and counts['boots'] and counts['number_fonts']


def test_the_status_with_no_game_open(picked, monkeypatch):
    monkeypatch.setattr(main.source, 'state', 'loading')
    counts = picked.get('/api/status').json()['basket']
    d = main.basket.data
    assert counts == {**{name: len(d[name]) for name in counts}, 'players': len(main.basket.player_ids())}



@pytest.mark.parametrize('game', [True, False])
def test_the_basket_is_one_query(picked, statements, monkeypatch, game):
    """What the Export page lists: the basket in the order it was picked, with the open game's names, in one query."""
    if not game:
        monkeypatch.setattr(main.source, 'state', 'loading')
    statements.clear()
    view = picked.get('/api/basket').json()
    assert len(_reads(statements)) == 1
    d, idx = main.basket.data, main.source.index
    for lst in ('nations', 'leagues', 'players', 'stadiums', 'formations'):
        table = getattr(idx, lst)
        assert view[lst] == [{'id': i, 'name': table[i]['name'] if game and i in table else None} for i in d[lst]]
    assert view['adboards'] == [{'id': i, 'name': i if game and i in idx.adboards else None} for i in d['adboards']]
    assert view['teams'] == [{'id': int(k), 'name': idx.teams[int(k)]['name'] if game else None, 'players': len(v['players']),
                              'roster': idx.teams[int(k)]['player_count'] if game else None,
                              'crest_no_background': v['crest_no_background']} for k, v in d['teams'].items()]
    for lst in GEAR:
        assert view[lst] == [{'id': i, 'found': game and i in idx.equipment[lst],
                              'name': idx.equipment[lst][i]['name'] if game and i in idx.equipment[lst] else None} for i in d[lst]]
    assert view['form'] == d['form'] and view['counts'] == picked.get('/api/status').json()['basket']
    assert view['teams'] and view['players'] and view['boots']


@pytest.mark.parametrize('url, kind', LISTS.items())
def test_a_line_says_what_it_goes_with(picked, url, kind):
    d, idx = main.basket.data, main.source.index
    owned = with_owners(d, main.source.src)
    every = picked.get(url, params={'size': 100}).json()['items']
    assert every or not idx.equipment[kind]
    inside = set()
    for line in every:
        lst = line['kind'] if kind == 'fonts' else kind
        owners = owned.get(lst, {}).get(line['id'], [])
        assert line['in_basket'] == (line['id'] in d[lst]) == (line['basket_state'] == 'full')
        if kind == 'formations':
            assert 'basket_via' not in line
        else:
            names = [{'team': idx.teams, 'league': idx.leagues, 'player': idx.players}[o.split(':')[0]][int(o.split(':')[1])]['name']
                     for o in owners[:3]]
            assert line['basket_via'] == ({'names': names, 'total': len(owners)} if owners else None)
        if line['in_basket'] or owners:
            inside.add(line['basket_key'])
    for want in ('yes', 'no'):
        got = {line['basket_key'] for line in picked.get(url, params={'size': 100, 'in_basket': want}).json()['items']}
        assert got == {line['basket_key'] for line in every if (line['basket_key'] in inside) == (want == 'yes')}


def test_a_page_past_the_end_is_the_last(client):
    last = client.get('/api/formations', params={'page': 99, 'size': 25}).json()
    assert (last['page'], last['pages'], last['total'], len(last['items'])) == (1, 1, 3, 3)
    none = client.get('/api/stadiums', params={'q': 'nothing like this', 'page': 4}).json()
    assert (none['page'], none['pages'], none['total'], none['items']) == (1, 1, 0, [])


def test_the_fonts_show_their_colors_before_they_are_saved(client):
    wait(lambda: sqlite3.connect(main.source.tables).execute('SELECT 1 FROM font_colors').fetchone())
    saved = client.get('/api/fonts').json()
    with sqlite3.connect(main.source.tables) as con:
        con.execute('DELETE FROM font_colors')
    assert client.get('/api/fonts').json() == saved
    assert any(line['font_colors'] for line in saved['items'])


def test_a_search_is_only_text(client):
    for q in ('%', "'", '"', '_', ':w0', '\\'):
        assert client.get('/api/stadiums', params={'q': q}).status_code == 200


FILTERS = {'nations': ['confederation=1', 'leagues=yes'], 'leagues': ['country=54', 'level=1'],
           'teams': [f'league={fakegame.LEAGUE}', 'kits=yes', 'national=no'],
           'players': [f'team={fakegame.TEAM}', f'league={fakegame.LEAGUE}', 'nation=54', 'position=0', 'min_overall=60',
                       'max_overall=60', 'face=yes', 'face=no']}


@pytest.mark.parametrize('kind, asked', [(kind, asked) for kind in FILTERS for asked in FILTERS[kind]])
def test_the_filters_are_in_the_query(picked, statements, kind, asked):
    src, idx = main.source.src, main.source.index
    name, value = asked.split('=')
    want = {'confederation': lambda r: r['confederation'] == int(value), 'leagues': lambda r: r['league_count'] > 0,
            'country': lambda r: r['country_id'] == int(value), 'level': lambda r: r['level'] == int(value),
            'league': lambda r: r['id'] in (src.league_teams[int(value)] if kind == 'teams' else
                                            [p['playerid'] for t in src.league_teams[int(value)] for p in src.team_links[t]]),
            'kits': lambda r: r['kit_count'] > 0, 'national': lambda r: r['national_team_of'] is None,
            'team': lambda r: r['id'] in [p['playerid'] for p in src.team_links[int(value)]],
            'nation': lambda r: r['nationality_id'] == int(value), 'position': lambda r: r['position_code'] == int(value),
            'min_overall': lambda r: r['overall'] >= int(value), 'max_overall': lambda r: r['overall'] <= int(value),
            'face': lambda r: r['has_face'] == (value == 'yes')}[name]
    statements.clear()
    got = picked.get(f'/api/{kind}?ids_only=true&{asked}').json()['ids']
    assert len(_reads(statements)) == 1
    assert got == sorted(r['id'] for r in getattr(idx, kind).values() if want(r))


def _baskets(d) -> list[dict]:
    """`d` and what a few clicks more make of it: every state a checkbox can have."""
    src, out = main.source.src, [d]
    for clicks in ([(f'nation:{n}', 'all') for n in src.nations], [(f'nation:{n}', 'only') for n in src.nations],
                   [(f'league:{fakegame.LEAGUE}', 'only')], [(f'leagueboards:{fakegame.LEAGUE}', 'none')],
                   [(f'team:{t}', 'only') for t in src.teams], [(f'team:{t}', 'all') for t in src.teams],
                   [(f'player:0:{p}', 'only') for p in list(src.players)[:4]], [('root', 'none')],
                   [(f'fonts:{fakegame.TEAM}', 'all')]):
        d = json.loads(json.dumps(d))
        for key, mode in clicks:
            tree.set_node(d, src, key, mode)
        out.append(d)
    return out


def test_the_tree_and_the_lists_agree_with_the_clicks(picked):
    src = main.source.src
    seen = set()
    for basket in _baskets(main.basket.data):
        main.basket.replace(basket)
        t = tree.Tree(main.basket.data, src)
        todo = ['root', *(f'nation:{n}' for n in src.nations), *(f'league:{x}' for x in src.leagues),
                *(f'team:{x}' for x in src.teams)]
        done = set()
        while todo:
            key = todo.pop()
            if key in done:
                continue
            done.add(key)
            view = picked.get('/api/tree', params={'key': key, 'inside': True}).json()
            kids = t.children(key)
            assert sorted(c['key'] for c in view['children'] if c['kind'] != 'teamformation') == sorted(kids), key
            for node in [view['node'], *view['children']]:
                if node['kind'] == 'teamformation':
                    continue
                inside = t.children(node['key'])
                assert node['state'] == t.state(node['key']), node
                assert node['count'] == ({'on': sum(t.state(k) != 'none' for k in inside), 'total': len(inside)}
                                         if inside else None), node
                seen.add(node['state'])
            todo += kids
        for kind in FILTERS:
            for line in picked.get(f'/api/{kind}', params={'size': 100}).json()['items']:
                inside = t.children(line['basket_key'])
                assert line['basket_state'] == t.state(line['basket_key']), line
                assert line['basket_count'] == ({'on': sum(t.state(k) != 'none' for k in inside), 'total': len(inside)}
                                                if inside else None), line
                assert line['in_basket'] == t.self_on(line['basket_key']), line
    assert seen == {'full', 'only', 'part', 'none'}


@pytest.mark.parametrize('url', ['/api/tree', f'/api/tree?key=nation:54&inside=true', f'/api/tree?key=team:{fakegame.TEAM}',
                                 f'/api/tree?key=player:{fakegame.TEAM}:{fakegame.STAR}', '/api/tree?key=group:players',
                                 '/api/options'])
def test_the_tree_and_the_filters_lists_are_one_query(picked, statements, url):
    statements.clear()
    assert picked.get(url).status_code == 200
    assert len(_reads(statements)) == 1


def test_a_thing_two_players_take_says_so(picked):
    src = main.source.src
    whole = main.basket.data
    for tid in src.teams:
        tree.set_node(whole, src, f'team:{tid}', 'all')
    main.basket.replace(whole)
    t, taken = tree.Tree(whole, src), {}
    for tid in src.teams:
        for pid in t.roster(tid):
            for part in tree.PLAYER_PARTS:
                if code := t.gear_code(part, pid):
                    taken.setdefault((part, code), set()).add(pid)
    for tid in src.teams:
        for pid in t.roster(tid):
            for node in picked.get('/api/tree', params={'key': f'player:{tid}:{pid}'}).json()['children']:
                assert node['shared'] == len(taken[node['kind'], node['code']] - {pid})


@pytest.mark.parametrize('key', ['', 'nope:1', 'team', 'team:x', 'group:x', 'team:' + '9' * 30])
def test_a_key_that_is_not_one(client, key):
    assert client.get('/api/tree', params={'key': key}).status_code == 400


DETAILS = {f'/api/nations/{54}': 1, f'/api/leagues/{fakegame.LEAGUE}': 1, f'/api/teams/{fakegame.TEAM}': 1,
           f'/api/players/{fakegame.STAR}': 1, '/api/formations/8': 1, f'/api/teams/{fakegame.TEAM}/kits': 0,
           '/api/lookup?kind=teams&ids=1,2': 1, '/api/teams/987654': 1}


@pytest.mark.parametrize('url', [*DETAILS, 'stadiums', 'adboards', *GEAR])
def test_a_detail_is_one_query(picked, statements, url):
    if '/' not in url:  # the first the game has
        ids = list(getattr(main.source.index, url, None) or main.source.index.equipment.get(url, ()))
        if not ids:
            pytest.skip('none in the small game')
        url = f"/api/{'equipment/' if url in GEAR else ''}{url}/{ids[0]}"
    statements.clear()
    assert picked.get(url).status_code == (404 if '987654' in url else 200)
    assert len(_reads(statements)) == DETAILS.get(url, 1)


def test_the_lists_inside_a_detail_are_the_lists(picked):
    """The lines a detail shows are the ones the list of that kind shows, checkbox included."""
    src = main.source.src
    rows = {kind: {r['id']: r for r in picked.get(f'/api/{kind}', params={'size': 100}).json()['items']}
            for kind in ('nations', 'leagues', 'teams')}
    for nid in src.nations:
        d = picked.get(f'/api/nations/{nid}').json()
        assert {k: d[k] for k in rows['nations'][nid]} == rows['nations'][nid]
        assert sorted(x['id'] for x in d['leagues']) == sorted(src.nation_leagues.get(nid, []))
        assert all(x == rows['leagues'][x['id']] for x in d['leagues'])
    for lid in src.leagues:
        d = picked.get(f'/api/leagues/{lid}').json()
        assert d['country_row'] == rows['nations'].get(src.leagues[lid]['countryid'])
        assert sorted(x['id'] for x in d['teams']) == sorted(src.league_teams.get(lid, []))
        assert all(x == rows['teams'][x['id']] for x in d['teams'])
    t = tree.Tree(main.basket.data, src)
    for tid in src.teams:
        d = picked.get(f'/api/teams/{tid}').json()
        assert [x['id'] for x in d['league_rows']] == src.team_leagues.get(tid, [])
        assert all(x == rows['leagues'][x['id']] for x in d['league_rows'])
        assert {p['id'] for p in d['roster'] if p['picked']} == {p for p in t.roster(tid) if t.has_player(tid, p)}
        assert d['basket_parts'] == {p: t.state(f'{p}:{tid}') if p in t.team_parts(tid) else None for p in tree.TEAM_PARTS}
    for pid in src.players:
        d = picked.get(f'/api/players/{pid}').json()
        key = d['basket_key'].partition(':')[2]
        assert d['basket_parts'] == {p: t.state(f'{p}:{key}') if t.gear_code(p, pid) else None for p in tree.PLAYER_PARTS}
        assert d['raw'] == src.players[pid] and d['names'] == src.player_names(pid)


def test_equipment_names_everyone_that_uses_it(picked):
    for pid, row in main.source.src.players.items():
        if row.get('shoetypecode') in main.source.index.equipment['boots']:
            assert pid in [p['id'] for p in picked.get(f"/api/equipment/boots/{row['shoetypecode']}").json()['players']]

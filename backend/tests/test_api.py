import json
import sqlite3
import os
import zipfile

import fakegame
from conftest import wait


LOOKS = {'eyes': 0, 'hair': 0, 'beards': 0, 'number_fonts': 0, 'name_fonts': 0}
# no formation, boot, glove, ball, generic eyes, hair, beard or kit font on its own
NO_GEAR = {'formations': 0, 'boots': 0, 'gloves': 0, 'balls': 0, **LOOKS}
# what a full league of the fake game takes with it: the team's stadium, 3 board files (2 of the team, 1 of the
# league), the star's boot, the keepers' glove and the team's ball
WITH_LEAGUE = {'stadiums': 1, 'adboards': 3, 'formations': 0, 'boots': 1, 'gloves': 1, 'balls': 1, **LOOKS,
               'number_fonts': 1, 'name_fonts': 1}  # and the fonts of the team's kits

def test_status(client):
    s = client.get('/api/status').json()
    assert s['source']['state'] == 'ready'
    assert s['source']['counts'] == {'leagues': 2, 'teams': 2, 'players': 21, 'nations': 2, 'stadiums': 1, 'adboards': 4,
                                         'formations': 3, 'boots': 2, 'gloves': 1, 'balls': 1, **LOOKS,
                                         'number_fonts': 1, 'name_fonts': 1}
    assert s['source']['suspect_birthdates']


def test_source_errors(client, tmp_path):
    r = client.post('/api/source', json={'path': str(tmp_path / 'nothing')})
    assert r.status_code == 400 and r.json()['detail']['code'] == 'folder_not_found'


def test_lists_page_filter_sort(client):
    r = client.get('/api/players', params={'size': 25}).json()
    assert r['total'] == 21 and len(r['items']) == 21 and r['sort'] == 'overall' and r['dir'] == 'desc'
    assert r['items'][0]['id'] == fakegame.STAR
    r = client.get('/api/players', params={'q': 'STAR plaYer', 'size': 25}).json()  # every word, no accents, any case
    assert [p['id'] for p in r['items']] == [fakegame.STAR]
    r = client.get('/api/players', params={'team': fakegame.SMALL_TEAM, 'sort': 'name', 'dir': 'asc'}).json()
    assert r['total'] == 6
    r = client.get('/api/players', params={'position': 0}).json()
    assert {p['id'] for p in r['items']} >= {fakegame.KEEPER, fakegame.BACKUP_KEEPER}
    r = client.get('/api/players', params={'face': 'yes'}).json()
    assert [p['id'] for p in r['items']] == [fakegame.STAR]
    r = client.get('/api/players', params={'min_overall': 90}).json()
    assert all(p['overall'] >= 90 for p in r['items'])
    r = client.get('/api/players', params={'size': 25, 'page': 9}).json()
    assert r['page'] == 1  # clamped to the last page
    r = client.get('/api/teams', params={'league': fakegame.LEAGUE}).json()
    assert [t['id'] for t in r['items']] == [fakegame.TEAM] and r['items'][0]['kit_count'] == 3
    assert r['items'][0]['colors'] == [[200, 10, 20], [250, 250, 250]]  # the colors the database has
    r = client.get('/api/teams', params={'national': 'yes'}).json()
    assert r['items'] == []
    r = client.get('/api/leagues', params={'q': 'nowhere'}).json()
    assert [x['id'] for x in r['items']] == [fakegame.LEAGUE]
    opts = client.get('/api/options').json()
    assert {n['id'] for n in opts['nations']} == {54, 52} and opts['positions'][0]['name'] == 'GK'


def test_details(client):
    t = client.get(f'/api/teams/{fakegame.TEAM}').json()
    assert t['names']['abbr3'] == 'TAT' and len(t['roster']) == 16 and t['captain']['id'] == fakegame.STAR
    assert 'kits' not in t  # their own request: only the Kits tab asks
    kits = client.get(f'/api/teams/{fakegame.TEAM}/kits').json()
    assert [k['role'] for k in kits] == ['home', 'away', 'goalkeeper']
    assert t['formation']['name'] == '4-4-2' and len(t['formation']['positions']) == 11
    assert t['club'] == {} and t['rival'] is None  # the fake teams have no club columns
    assert t['ball'] == {'code': fakegame.GAME_BALL, 'name': 'L01', 'found': True}
    p = client.get(f'/api/players/{fakegame.STAR}').json()
    assert p['names']['last'] == 'Plàyer' and len(p['face_files']) == 5 and p['raw']['playerid'] == fakegame.STAR
    assert p['traits'] == ['leadership', 'finesse_shot', 'one_club_player'] and len(p['all_traits']) == 41
    # the Accessories tab: his boot (and no glove), not in the empty basket
    assert p['boot'] == {'code': fakegame.GAME_BOOT, 'name': 'B01', 'found': True} and p['glove'] is None
    assert p['basket_parts'] == {'boot': 'none', 'glove': None, 'eyes': None, 'hair': None, 'beard': None}
    keeper = client.get(f'/api/players/{fakegame.KEEPER}').json()
    assert keeper['glove'] == {'code': fakegame.GAME_GLOVE, 'name': 'G01', 'found': True} and keeper['boot'] is None
    lg = client.get(f'/api/leagues/{fakegame.LEAGUE}').json()
    assert lg['images'] == ['logo', 'logo_dark', 'banner', 'small', 'small_dark', 'tiny'] and lg['teams'][0]['id'] == fakegame.TEAM
    assert lg['language_names']['full'] == {'eng_us': 'Test Premier Division of Nowhere'}
    assert lg['language_names']['abbr'] == {'eng_us': 'TST 1'} and lg['name_keys'][0] == 'full'
    assert lg['country_row']['id'] == 54 and lg['country_row']['name'] == 'Republic of Nowhere'
    assert client.get('/api/players/1').status_code == 404


def test_images(client):
    for url in (f'/api/image/crest/{fakegame.TEAM}?nobg=true&size=32', f'/api/image/photo/{fakegame.STAR}',
                f'/api/image/league/{fakegame.LEAGUE}/logo', f'/api/image/kit/{fakegame.TEAM}/1/jersey?size=32'):
        r = client.get(url)
        assert r.status_code == 200 and r.content[:4] == b'\x89PNG', url
    assert client.get(f'/api/image/crest/{fakegame.SMALL_TEAM}').status_code == 422  # broken file
    assert client.get(f'/api/image/photo/{fakegame.KEEPER}').status_code == 404


def test_basket(client):
    def op(name, **args):
        r = client.post('/api/basket', json={'op': name, 'args': args})
        assert r.status_code == 200, r.text
        return r.json()
    assert op('add_league', id=fakegame.LEAGUE) == {'nations': 0, 'leagues': 1, 'teams': 1, 'players': 16, **WITH_LEAGUE}
    assert op('set_team', id=fakegame.TEAM, players=[fakegame.STAR, fakegame.KEEPER])['players'] == 2
    assert op('add_players', ids=[fakegame.SHARED, fakegame.STAR])['players'] == 3  # STAR already inside
    rows = client.get('/api/players', params={'in_basket': 'yes'}).json()['items']
    assert {p['id'] for p in rows} == {fakegame.STAR, fakegame.KEEPER, fakegame.SHARED}
    assert op('pick', team=fakegame.TEAM, player=fakegame.BACKUP_KEEPER, on=True)['players'] == 4
    assert op('pick', team=fakegame.TEAM, player=fakegame.BACKUP_KEEPER, on=False)['players'] == 3
    assert op('remove_players', ids=[fakegame.STAR])['players'] == 2
    view = client.get('/api/basket').json()
    assert view['teams'][0]['players'] == 1 and view['players'][0]['id'] == fakegame.SHARED
    assert op('remove_league', id=fakegame.LEAGUE) == {'nations': 0, 'leagues': 0, 'teams': 0, 'players': 1, 'stadiums': 0, 'adboards': 0, **NO_GEAR}
    assert client.post('/api/basket', json={'op': 'nope'}).status_code == 400


def test_nations(client):
    r = client.get('/api/nations', params={'leagues': 'yes'}).json()
    assert r['total'] == 2 and r['sort'] == 'name'
    r = client.get('/api/nations', params={'q': 'republic'}).json()  # the name of the language database
    row, = r['items']
    assert row['id'] == 54 and row['name'] == 'Republic of Nowhere' and row['database_name'] == 'Nowhereland'
    assert row['abbr3'] == 'NWH' and row['league_count'] == 1 and row['player_count'] == 21
    n = client.get('/api/nations/54').json()
    assert [lg['id'] for lg in n['leagues']] == [fakegame.LEAGUE] and n['audio']['chantregionindex'] == 7
    assert n['language_names'] == {'full': {'eng_us': 'Republic of Nowhere'}, 'abbr3': {'eng_us': 'NWH'}}
    assert n['name_keys'] == ['full', 'abbr3']
    assert [f['path'] for f in n['flag_files']] == ['data/ui/imgassets/flags512x512/f_54.dds',
                                                    'data/ui/artassets/countryflags/f_54.big']
    assert client.get('/api/nations/1').status_code == 404

    def op(name, **args):
        return client.post('/api/basket', json={'op': name, 'args': args}).json()
    assert op('add_nation', id=54) == {'nations': 1, 'leagues': 1, 'teams': 1, 'players': 16, **WITH_LEAGUE}  # leagues and teams
    assert client.get('/api/basket').json()['nations'] == [{'id': 54, 'name': 'Republic of Nowhere'}]
    assert op('remove_nation', id=54) == {'nations': 0, 'leagues': 0, 'teams': 0, 'players': 0, 'stadiums': 0, 'adboards': 0, **NO_GEAR}


def test_team_stadium(client):
    t = client.get(f'/api/teams/{fakegame.TEAM}').json()
    assert t['language_names']['full'] == {'eng_us': 'Test Athletic Club'} and t['name_keys'][0] == 'full'
    assert set(t['ratings']) == {'attack', 'midfield', 'defense'}
    assert [lg['id'] for lg in t['league_rows']] == [fakegame.LEAGUE]
    stadium, = t['stadiums']
    assert stadium['id'] == fakegame.STADIUM and stadium['name'] == 'Test Ground' and stadium['capacity'] == 12345
    assert stadium['home_team']['id'] == fakegame.TEAM and stadium['country'] == 'Republic of Nowhere'
    assert stadium['pictures'] == [1, 3] and len(stadium['files']) == len(fakegame.STADIUM_FILES)
    assert t['stadium_custom_name'] == 'Custom Park'
    r = client.get(f'/api/image/stadium/{fakegame.STADIUM}/1')
    assert r.status_code == 200 and r.content[:4] == b'\x89PNG'
    assert client.get(f'/api/image/stadium/{fakegame.STADIUM}/2').status_code == 404
    assert client.get(f'/api/teams/{fakegame.SMALL_TEAM}').json()['stadiums'] == []
    assert stadium['times'] == [1]
    r = client.get(f'/api/preview/stadium/{fakegame.STADIUM}.glb')
    assert r.status_code == 200 and r.content[:4] == b'glTF'
    assert client.get(f'/api/preview/stadium/{fakegame.STADIUM}.glb', params={'tod': 3}).status_code == 404
    assert client.get(f'/api/preview/stadium/{fakegame.STADIUM}.glb', params={'tod': 2}).status_code == 404


def test_stadiums(client):
    r = client.get('/api/stadiums', params={'q': 'custom park'}).json()  # the name a team gives it is searched too
    row, = r['items']
    assert row['id'] == fakegame.STADIUM and row['name'] == 'Test Ground' and row['language_name'] == 'Test Arena'
    assert row['home_team_id'] == fakegame.TEAM and row['picture'] == 1 and row['has_3d'] is True
    assert client.get('/api/stadiums', params={'home': 'no'}).json()['total'] == 0
    d = client.get(f'/api/stadiums/{fakegame.STADIUM}').json()
    assert d['detail']['times'] == [1] and d['teams'][0]['stadium_custom_name'] == 'Custom Park'
    assert d['detail']['conditions'] == [{'time_of_day': 1, 'rain': True, 'snow': True},
                                         {'time_of_day': 3, 'rain': True, 'snow': False}]
    assert [(b['tournament'], b['league']) for b in d['dressings']] == [(None, None), (fakegame.LEAGUE, client.get(f'/api/leagues/{fakegame.LEAGUE}').json()['name'])]
    for b in d['dressings']:
        r = client.get(f'/api/image/dressing/{fakegame.STADIUM}/{b["name"]}', params={'size': 64})
        assert r.status_code == 200 and r.headers['content-type'] == 'image/png'
    assert client.get(f'/api/image/dressing/{fakegame.STADIUM}/nothing').status_code == 404
    assert client.get('/api/stadiums/999').status_code == 404
    # the fake game has no attribute database, and its scene no place for the substitutes
    assert client.get(f'/api/stadiums/{fakegame.STADIUM}/sideline').json() == {'technical_areas': None, 'bench_seats': None}
    assert client.get('/api/stadiums/999/sideline').status_code == 404

    def op(name, **args):
        return client.post('/api/basket', json={'op': name, 'args': args}).json()
    assert op('add_stadium', id=fakegame.STADIUM)['stadiums'] == 1
    assert client.get('/api/stadiums', params={'in_basket': 'yes'}).json()['total'] == 1
    job = client.post('/api/export').json()  # a stadium alone is enough to export
    wait(lambda: client.get(f'/api/export/{job["id"]}').json()['state'] != 'running')
    ended = client.get(f'/api/export/{job["id"]}').json()
    result = ended['result']
    assert result['counts']['stadiums'] == 1 and result['counts']['teams'] == 0
    assert ended['step'] == 'write' and ended['step_done'] == ended['step_total'] > 1  # the zip has its own step
    assert ended['done'] == ended['total'] == 2  # the stadium and its country
    assert ended['bytes_done'] == ended['bytes_total'] > 0 and ended['elapsed'] >= 0 and ended['workers'] >= 1
    client.delete(f'/api/exports/{result["name"]}')
    assert op('remove_stadium', id=fakegame.STADIUM)['stadiums'] == 0


def test_preview(client):
    look = client.get(f'/api/preview/look/{fakegame.STAR}').json()
    assert look['real'] is True and look['head'] == fakegame.STAR  # his own face files
    assert look['generic_in_game'] is True  # his row does not ask the game for them (no headclasscode 0)
    keeper = client.get(f'/api/preview/look/{fakegame.KEEPER}').json()  # a head file alone is no real face
    assert keeper['real'] is False and keeper['head'] == 2500 + fakegame.KEEPER % 7
    assert client.get('/api/preview/look/1').json()['head'] == 1  # unknown player = the model player
    r = client.get(f'/api/preview/kit-print/{fakegame.TEAM}/0.png', params={'number': 10, 'name': 'Starman'})
    assert r.status_code == 200 and r.content[:4] == b'\x89PNG'
    assert client.get(f'/api/preview/kit-print/{fakegame.TEAM}/9.png').status_code == 404  # no such kit
    assert client.get('/api/preview/mesh/jersey/0.glb').status_code == 404  # no body models in the fake game
    assert client.get('/api/preview/mesh/nope/0.glb').status_code == 404
    t = client.get(f'/api/teams/{fakegame.TEAM}').json()
    star = next(r for r in t['roster'] if r['id'] == fakegame.STAR)
    assert star['back_name'] == 'PLÀYER'


def test_selections(client):
    client.post('/api/basket', json={'op': 'add_team', 'args': {'id': fakegame.SMALL_TEAM}})
    s = client.post('/api/selections', json={'name': 'Mine'}).json()
    assert s['teams'] == 1 and s['players'] == 6
    client.post('/api/basket', json={'op': 'clear'})
    assert client.post(f'/api/selections/{s["id"]}/load').json()['players'] == 6
    assert client.post('/api/selections', json={'name': ' mine '}).json()['id'] == s['id']  # same name = update
    assert client.delete(f'/api/selections/{s["id"]}').status_code == 200
    assert client.get('/api/selections').json() == []


def test_selection_counts_what_goes_along(client):
    """A saved selection shows the same counts as the header, whoever saved it."""
    from fpxapi import main
    client.post('/api/basket', json={'op': 'add_league', 'args': {'id': fakegame.LEAGUE}})
    header = client.get('/api/basket').json()['counts']
    assert header['stadiums'] == 1 and header['boots'] == 1
    saved = client.post('/api/selections', json={'name': 'Along'}).json()

    def shown():
        return next(s for s in client.get('/api/selections').json() if s['id'] == saved['id'])
    assert saved['counted'] and {k: shown()[k] for k in header} == header
    path = main.selections._path(saved['id'])
    with open(path, encoding='utf-8') as f:
        data = json.load(f)

    def rewrite(**fields):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump({k: v for k, v in {**data, **fields}.items() if v is not None}, f)
    rewrite(counts=None, game='another')  # of a game that is not open: not known
    assert shown()['counted'] is False
    rewrite(counts=None, game=None)  # saved by an older version, from the open folder
    assert {k: shown()[k] for k in header} == header and shown()['updated_at'] == saved['updated_at']
    rewrite(counts=None)
    assert {k: shown()[k] for k in header} == header
    client.delete(f'/api/selections/{saved["id"]}')


def test_selection_file(client):
    """A selection goes out as a file and comes back as a new one, on this computer or on another."""
    client.post('/api/basket', json={'op': 'add_team', 'args': {'id': fakegame.SMALL_TEAM}})
    saved = client.post('/api/selections', json={'name': 'Série A / 26'}).json()
    r = client.get(f'/api/selections/{saved["id"]}/file')
    assert 'filename="S-rie-A-26.fpxselection.json"' in r.headers['content-disposition']
    data = r.json()
    assert set(data) == {'format', 'version', 'name', 'game', 'counts', 'basket'} and data['game']  # no folder of this computer
    client.post('/api/basket', json={'op': 'clear'})
    added = client.post('/api/selections/import', content=r.content).json()
    assert added['name'] == 'Série A / 26 (2)' and added['id'] != saved['id'] and added['players'] == 6
    assert client.get('/api/basket').json()['counts']['players'] == 0  # the basket waits for Load
    loaded = client.post(f'/api/selections/{added["id"]}/load').json()
    assert loaded['players'] == 6 and loaded['other_game'] is False
    other = client.post('/api/selections/import', content=json.dumps({**data, 'name': 'Other', 'game': 'x'})).json()
    assert client.post(f'/api/selections/{other["id"]}/load').json()['other_game'] is True
    total = len(client.get('/api/selections').json())

    def refused(content):
        answer = client.post('/api/selections/import', content=content)
        assert answer.status_code == 400
        return answer.json()['detail']['code']
    for bad in (b'', b'\xff\x00', b'[]', b'{}', json.dumps({**data, 'format': 'x'}), json.dumps({**data, 'name': ' '}),
                json.dumps({**data, 'basket': []}), json.dumps({**data, 'basket': {'nations': None}}),
                json.dumps({**data, 'basket': {'players': [2 ** 70]}}), json.dumps({**data, 'name': '\ud800'})):
        assert refused(bad) == 'invalid_selection_file'
    assert refused(json.dumps({**data, 'version': 2})) == 'newer_selection_file'
    assert len(client.get('/api/selections').json()) == total
    assert client.get('/api/selections/abc/file').status_code == 404
    for s in client.get('/api/selections').json():
        client.delete(f'/api/selections/{s["id"]}')


def test_selection_keeps_package_fields(client):
    """Each saved selection keeps the Package fields; loading one brings them back."""
    form = {'patch_name': 'Patch A', 'credits': 'Me', 'credits_url': 'https://a.example', 'include_originals': False}
    client.post('/api/basket', json={'op': 'set_form', 'args': form})
    a = client.post('/api/selections', json={'name': 'A'}).json()
    client.post('/api/basket', json={'op': 'set_form', 'args': {'patch_name': 'Patch B', 'credits': '',
                                                                  'credits_url': '', 'include_originals': True}})
    client.post('/api/selections', json={'name': 'B'})
    client.post(f'/api/selections/{a["id"]}/load')
    assert {k: client.get('/api/basket').json()['form'][k] for k in form} == form


def test_export(client):
    assert client.post('/api/export').json()['detail']['code'] == 'basket_empty'
    client.post('/api/basket', json={'op': 'add_league', 'args': {'id': fakegame.LEAGUE}})
    client.post('/api/basket', json={'op': 'set_form', 'args': {'patch_name': 'My Patch!', 'credits_url': 'bad link'}})
    assert client.post('/api/export').json()['detail']['code'] == 'invalid_link'
    client.post('/api/basket', json={'op': 'set_form', 'args': {'credits_url': 'example.com'}})
    job = client.post('/api/export').json()
    wait(lambda: client.get(f'/api/export/{job["id"]}').json()['state'] != 'running')
    job = client.get(f'/api/export/{job["id"]}').json()
    assert job['state'] == 'done', job['error']
    result = job['result']
    assert result['name'].startswith('My-Patch-') and result['counts']['players'] == 16
    assert result['counts']['stadiums'] == 1  # the team's stadium goes by default
    listed = client.get('/api/exports').json()
    assert listed[0]['name'] == result['name']
    r = client.get(f'/api/exports/{result["name"]}')
    assert r.status_code == 200
    path = os.path.join(os.environ['FPX_DATA_DIR'], 'exports', result['name'])
    with zipfile.ZipFile(path) as z:
        m = json.loads(z.read('package.json'))
    assert m['source']['patch_name'] == 'My Patch!' and m['credits']['url'] == 'https://example.com'
    assert client.get('/api/exports/..%2Fconfig.json').status_code == 404
    assert client.delete(f'/api/exports/{result["name"]}').status_code == 200


def test_selected_chant_survives_saved_selection_and_exports_on_its_own(client, monkeypatch):
    from fpx.chants import Chant, ChantUse
    from fpxapi import main

    tid = fakegame.TEAM
    source_path = 'audiodata/chants/chants/example.sbs'
    use = ChantUse('TEAM_HIGH', 1, 2, (103,), 3, 0)
    first = Chant('example-00000020', 'First recording', 21, source_path, 32, [use])
    second = Chant('example-00000040', 'Second recording', 22, source_path, 64, [use])
    monkeypatch.setattr(main.source.src, '_chant_catalog', {tid: {c.id: c for c in (first, second)}}, raising=False)
    wait(lambda: sqlite3.connect(main.source.tables).execute("SELECT 1 FROM meta WHERE key = 'names'").fetchone())
    main.source.tables = main.source._write(main.source.src, main.source.index, 'chants')
    monkeypatch.setattr(main.package.chants, 'read_sps', lambda files, chant: bytes([chant.sample_id]))

    key = f'chant:{tid}:{second.id}'
    assert client.post('/api/basket', json={'op': 'tree', 'args': {'key': key, 'mode': 'all'}}).status_code == 200
    sid = client.post('/api/selections', json={'name': 'One chant'}).json()['id']
    client.post('/api/basket', json={'op': 'clear'})
    assert client.post(f'/api/selections/{sid}/load').status_code == 200
    state = client.get('/api/tree', params={'key': f'chants:{tid}'}).json()
    assert state['node']['state'] == 'part'
    assert [(c['name'], c['state']) for c in state['children']] == [(first.name, 'none'), (second.name, 'full')]

    group = f'chants:{tid}'
    for mode, expected in [('all', 'full'), ('none', 'none')]:
        assert client.post('/api/basket', json={'op': 'tree', 'args': {'key': group, 'mode': mode}}).status_code == 200
        state = client.get('/api/tree', params={'key': group}).json()
        assert state['node']['state'] == expected
        assert all(c['state'] == expected for c in state['children'])
    client.post('/api/basket', json={'op': 'tree', 'args': {'key': key, 'mode': 'all'}})

    client.post('/api/basket', json={'op': 'set_form', 'args': {'patch_name': 'One chant', 'include_originals': False}})
    path = f"/api/export/{client.post('/api/export').json()['id']}"
    wait(lambda: client.get(path).json()['state'] != 'running')
    job = client.get(path).json()
    assert job['state'] == 'done', job['error']
    with zipfile.ZipFile(os.path.join(os.environ['FPX_DATA_DIR'], 'exports', job['result']['name'])) as z:
        team, = json.loads(z.read('package.json'))['teams']
        chant, = team['chants']
        assert (chant['id'], chant['uses'][0]['group'], team['roster']) == (second.id, use.group, [])
        assert [p for p in z.namelist() if p.endswith('.sps')] == [chant['audio']]
        assert z.read(chant['audio']) == bytes([second.sample_id])


def test_adboards(client):
    r = client.get('/api/adboards').json()
    assert [b['id'] for b in r['items']] == ['adboard_3_0', f'specificadboard_0_{fakegame.LEAGUE}_0_0',
                                             f'specificadboard_{fakegame.TEAM}_0_0_1', f'specificadboard_{fakegame.TEAM}_{fakegame.LEAGUE}_0_0']
    own = client.get('/api/adboards', params={'kind': 'specific', 'q': 'test athletic'}).json()['items']
    assert {b['team_id'] for b in own} == {fakegame.TEAM} and len(own) == 2  # searched by the team's name
    league = next(b for b in r['items'] if b['tournament'] == fakegame.LEAGUE and b['team_id'] is None)
    assert league['league'] and league['variant'] == 0
    listed = {row['id']: row for row in client.get('/api/leagues').json()['items']}
    assert listed[fakegame.LEAGUE]['adboard_names'] == [league['id']]
    assert listed[fakegame.PLAIN_LEAGUE]['adboard_names'] == []
    country_league, = client.get('/api/nations/54').json()['leagues']
    assert country_league['adboard_names'] == [league['id']]
    target = client.get('/api/adboards', params={'q': league['id']}).json()['items']
    assert [b['id'] for b in target] == [league['id']]
    detail = client.get(f"/api/adboards/{league['id']}").json()
    assert detail['id'] == league['id'] and detail['league'] == league['league']
    assert detail['competitions'] == [] and not detail['default']
    game = client.get('/api/adboards/adboard_3_0').json()
    assert {c['id'] for c in game['competitions']} == {14, 50, 60, 61}
    assert client.get('/api/adboards/nope').status_code == 404
    assert client.get(f"/api/image/adboard/{league['id']}", params={'size': 32}).status_code == 200
    img = client.get('/api/image/adboard/adboard_3_0', params={'size': 32})
    assert img.status_code == 200 and img.headers['content-type'] == 'image/png'
    assert client.get('/api/image/adboard/nope').status_code == 404

    def op(name, **args):
        return client.post('/api/basket', json={'op': name, 'args': args}).json()
    assert op('add_adboard', id='adboard_3_0')['adboards'] == 1
    assert client.get('/api/adboards', params={'in_basket': 'yes'}).json()['total'] == 1
    assert client.get('/api/basket').json()['adboards'] == [{'id': 'adboard_3_0', 'name': 'adboard_3_0'}]
    client.post('/api/basket', json={'op': 'set_form', 'args': {'include_adboards': False}})
    job = client.post('/api/export').json()  # a board alone is enough to export
    wait(lambda: client.get(f'/api/export/{job["id"]}').json()['state'] != 'running')
    result = client.get(f'/api/export/{job["id"]}').json()['result']
    assert result['counts']['adboards'] == 1 and result['counts']['teams'] == 0
    path = os.path.join(os.environ['FPX_DATA_DIR'], 'exports', result['name'])
    with zipfile.ZipFile(path) as z:
        m = json.loads(z.read('package.json'))
    assert m['includes_adboards'] is False and m['adboards'][0]['name'] == 'adboard_3_0'
    client.delete(f'/api/exports/{result["name"]}')
    client.post('/api/basket', json={'op': 'set_form', 'args': {'include_adboards': True}})
    assert op('remove_adboard', id='adboard_3_0')['adboards'] == 0


def test_equipment_pictures_saved_on_disk(tmp_path, monkeypatch):
    """A drawn picture is kept on disk by its files' content: the second time it is not drawn again."""
    from fpxapi import main
    monkeypatch.setattr(main, 'DRAWN_DIR', str(tmp_path))
    calls = []

    def draw():
        calls.append(1)
        return b'PNG'
    assert main._drawn_on_disk('boot|1|128|a|b', draw) == b'PNG'
    assert main._drawn_on_disk('boot|1|128|a|b', draw) == b'PNG' and len(calls) == 1
    assert main._drawn_on_disk('boot|1|128|a|changed', draw) == b'PNG' and len(calls) == 2
    assert main._drawn_on_disk('ball|2|128|a|b', lambda: None) is None  # cannot be drawn: remembered as such
    assert main._drawn_on_disk('ball|2|128|a|b', draw) is None and len(calls) == 2


def test_lists_show_what_goes_with_a_team(client):
    """A team of the basket takes its boards, stadium and ball: their lists show them as going with it."""
    team_name = client.get(f'/api/teams/{fakegame.TEAM}').json()['name']
    client.post('/api/basket', json={'op': 'add_team', 'args': {'id': fakegame.TEAM}})
    boards = {b['id']: b for b in client.get('/api/adboards').json()['items']}
    mine = boards[f'specificadboard_{fakegame.TEAM}_0_0_1']
    assert mine['in_basket'] is False and mine['basket_via'] == {'names': [team_name], 'total': 1}
    assert boards['adboard_3_0']['basket_via'] is None
    assert client.get('/api/adboards', params={'in_basket': 'yes'}).json()['total'] == 2
    stadium = client.get('/api/stadiums', params={'q': 'custom park'}).json()['items'][0]
    assert stadium['basket_via']['names'] == [team_name]
    ball = client.get('/api/equipment/balls').json()['items'][0]
    assert ball['basket_via']['names'] == [team_name]
    boots = client.get('/api/equipment/boots').json()['items']  # a boot goes with the players that wear it
    boot = next(b for b in boots if b['id'] == fakegame.GAME_BOOT)
    assert boot['basket_via']['total'] >= 1 and all(n and not n.startswith('#') for n in boot['basket_via']['names'])
    # a part left out of the team does not go with it
    client.post('/api/basket', json={'op': 'tree', 'args': {'key': f'adboards:{fakegame.TEAM}', 'mode': 'none'}})
    assert client.get('/api/adboards', params={'in_basket': 'yes'}).json()['total'] == 0
    client.post('/api/basket', json={'op': 'clear'})


def test_equipment(client):
    boots = client.get('/api/equipment/boots').json()
    assert [b['id'] for b in boots['items']] == [fakegame.GAME_BOOT, fakegame.GAME_BOOT * 10 + 1]
    boot = boots['items'][0]
    assert (boot['name'], boot['wearers'], boot['listed'], boot['files'], boot['in_basket']) == ('B01', 1, True, 2, False)
    detail_url = f'/api/equipment/boots/{fakegame.GAME_BOOT}'
    detail = client.get(detail_url).json()
    assert detail['mesh'] == f'shoe_{fakegame.GAME_BOOT}.rx3'
    assert detail['textures'] == [f'shoe_{fakegame.GAME_BOOT}_0_textures.rx3']
    assert detail['players'] == [{'id': fakegame.STAR, 'name': client.get(f'/api/players/{fakegame.STAR}').json()['name']}]
    assert client.get('/api/equipment/boots/0').status_code == 404
    assert client.get('/api/equipment/boots', params={'q': 'b01'}).json()['total'] == 1
    assert client.get('/api/equipment/boots', params={'used': 'no'}).json()['total'] == 1
    glove = client.get('/api/equipment/gloves').json()['items'][0]
    assert glove['name'] == 'G01'
    glove_url = f'/api/equipment/gloves/{fakegame.GAME_GLOVE}'
    glove_detail = client.get(glove_url).json()
    assert glove_detail['mesh'] == f'gkglove_{fakegame.GAME_GLOVE}.rx3'
    assert glove_detail['textures'] == [f'gkglove_{fakegame.GAME_GLOVE}_textures.rx3']
    assert len(glove_detail['players']) == glove['wearers']
    assert {fakegame.KEEPER, fakegame.BACKUP_KEEPER} <= {p['id'] for p in glove_detail['players']}
    assert client.get('/api/equipment/gloves/0').status_code == 404
    ball_url = f'/api/equipment/balls/{fakegame.GAME_BALL}'
    ball_detail = client.get(ball_url).json()
    assert ball_detail['mesh'] == f'ball_{fakegame.GAME_BALL}.rx3'
    assert ball_detail['textures'] == [f'ball_{fakegame.GAME_BALL}_textures.rx3']
    assert ball_detail['wearers'] == 1
    assert ball_detail['teams'] == [{'id': fakegame.TEAM, 'name': client.get(f'/api/teams/{fakegame.TEAM}').json()['name']}]
    assert client.get('/api/equipment/balls/0').status_code == 404
    assert client.get('/api/equipment/hats').status_code == 404
    assert client.get('/api/status').json()['source']['counts']['balls'] == 1
    # the fake game's meshes are not real meshes: no picture (the screen shows its placeholder)
    assert client.get(f'/api/image/equipment/boots/{fakegame.GAME_BOOT}').status_code == 404

    def op(name, **args):
        return client.post('/api/basket', json={'op': name, 'args': args})
    assert op('add_equipment', kind='boots', id=fakegame.GAME_BOOT).json()['boots'] == 1
    assert client.get(detail_url).json()['in_basket']
    assert op('remove_equipment', kind='boots', id=fakegame.GAME_BOOT).json()['boots'] == 0
    assert op('add_equipment', kind='gloves', id=fakegame.GAME_GLOVE).json()['gloves'] == 1
    assert client.get(glove_url).json()['in_basket']
    assert op('remove_equipment', kind='gloves', id=fakegame.GAME_GLOVE).json()['gloves'] == 0
    assert op('add_equipment', kind='balls', id=fakegame.GAME_BALL).json()['balls'] == 1
    assert client.get(ball_url).json()['in_basket']
    assert op('add_equipment', kind='hats', id=1).status_code == 400
    assert client.get('/api/equipment/balls', params={'in_basket': 'yes'}).json()['total'] == 1
    assert client.get('/api/basket').json()['balls'] == [{'id': fakegame.GAME_BALL, 'found': True, 'name': 'L01'}]
    job = client.post('/api/export').json()  # a ball alone is enough to export
    wait(lambda: client.get(f'/api/export/{job["id"]}').json()['state'] != 'running')
    result = client.get(f'/api/export/{job["id"]}').json()['result']
    assert result['counts']['balls'] == 1 and result['counts']['teams'] == 0
    path = os.path.join(os.environ['FPX_DATA_DIR'], 'exports', result['name'])
    with zipfile.ZipFile(path) as z:
        m = json.loads(z.read('package.json'))
    assert m['balls'][0]['source_id'] == fakegame.GAME_BALL and m['boots'] == []
    client.delete(f'/api/exports/{result["name"]}')
    assert op('remove_equipment', kind='balls', id=fakegame.GAME_BALL).json()['balls'] == 0


def test_selection_tree(client):
    def op(name, **args):
        r = client.post('/api/basket', json={'op': name, 'args': args})
        assert r.status_code == 200, r.text
        return r.json()

    def node(key):
        return client.get('/api/tree', params={'key': key, 'inside': True}).json()

    def row(kind, rid):
        return next(r for r in client.get(f'/api/{kind}', params={'size': 100}).json()['items'] if r['id'] == rid)

    # a country with everything inside, then the country alone
    counts = op('tree', key='nation:54', mode='all')
    assert (counts['nations'], counts['leagues'], counts['teams'], counts['players']) == (1, 1, 1, 16)
    n = node('nation:54')
    assert n['node']['state'] == 'full' and n['node']['inside'] == {'leagues': 1, 'teams': 1, 'players': 16}
    assert row('nations', 54)['basket_state'] == 'full' and row('nations', 54)['basket_count'] == {'on': 1, 'total': 1}
    counts = op('tree', key='nation:54', mode='only')
    assert (counts['nations'], counts['leagues'], counts['teams'], counts['players']) == (1, 0, 0, 0)
    assert row('nations', 54)['basket_state'] == 'only'

    # inside a team: its parts and players; a boot left out of the star, the ball left out of the team
    op('tree', key=f'league:{fakegame.LEAGUE}', mode='all')
    assert node('nation:54')['node']['state'] == 'full'
    t = node(f'team:{fakegame.TEAM}')
    assert [c['kind'] for c in t['children'][:5]] == ['stadium', 'ball', 'adboards', 'fonts', 'teamformation'] \
        and len(t['children']) == 21 and t['children'][4]['state'] == 'full' and t['node']['count']['total'] == 20
    star = f'player:{fakegame.TEAM}:{fakegame.STAR}'
    assert [c['key'] for c in node(star)['children']] == [f'boot:{fakegame.TEAM}:{fakegame.STAR}']
    op('tree', key=f'boot:{fakegame.TEAM}:{fakegame.STAR}', mode='none')
    op('tree', key=f'ball:{fakegame.TEAM}', mode='none')
    assert node(star)['node']['state'] == 'only' and node(f'team:{fakegame.TEAM}')['node']['state'] == 'part'
    assert row('nations', 54)['basket_state'] == 'part'
    assert row('players', fakegame.STAR)['basket_key'] == star

    # a player picked in a team out of the basket brings the team alone (no parts, no other player)
    op('tree', key=f'player:{fakegame.SMALL_TEAM}:8101', mode='all')
    small = node(f'team:{fakegame.SMALL_TEAM}')
    assert small['node']['state'] == 'part' and small['node']['inside']['players'] == 1

    # the whole tree: the two countries
    root = node('root')
    assert [c['key'] for c in root['children']] == ['nation:52', 'nation:54']

    job = client.post('/api/export').json()
    wait(lambda: client.get(f'/api/export/{job["id"]}').json()['state'] != 'running')
    counts = client.get(f'/api/export/{job["id"]}').json()['result']['counts']
    assert (counts['boots'], counts['balls'], counts['gloves'], counts['stadiums']) == (0, 0, 1, 1)

    # "select all": the ids of every row that passes the filters, then many nodes at once
    ids = client.get('/api/players', params={'team': fakegame.SMALL_TEAM, 'ids_only': True}).json()['ids']
    assert sorted(ids) == sorted(fakegame.SMALL_TEAM_PLAYERS)
    op('tree_many', keys=[f'player:0:{i}' for i in ids], mode='all')
    assert [c['key'] for c in node('root')['children']][-1] == 'group:players'
    op('tree', key='root', mode='none')
    assert client.get('/api/basket').json()['counts']['players'] == 0
    assert client.post('/api/basket', json={'op': 'tree', 'args': {'key': 'team:x', 'mode': 'all'}}).status_code == 400


def test_old_basket_switches(tmp_path):
    from fpxapi.state import Basket
    path = tmp_path / 'basket.json'
    path.write_text(json.dumps({'leagues': [9001], 'teams': {'7001': {'players': [8001]}},
                                'form': {'include_stadiums': False, 'include_equipment': False}}))
    b = Basket(str(tmp_path / 'basket.sqlite'), str(path))
    assert b.data['off'] == {'team:7001': ['stadium', 'ball'], 'player:8001': ['boot', 'glove']}
    assert b.data['form']['include_stadiums'] is True and b.data['form']['include_adboards'] is True
    sel = b.selection()
    assert sel.teams[7001].stadium is False and sel.teams[7001].adboards is True and sel.no_gear == {8001: ['boot', 'glove']}


def test_team_and_league_parts(client):
    t = client.get(f'/api/teams/{fakegame.TEAM}').json()
    assert t['basket_parts'] == {'stadium': 'none', 'ball': 'none', 'adboards': 'none', 'fonts': 'none'}  # not in the basket yet
    assert len(t['adboards']) == 2 and t['ball']['code'] > 0
    client.post('/api/basket', json={'op': 'tree', 'args': {'key': f'team:{fakegame.TEAM}', 'mode': 'all'}})
    client.post('/api/basket', json={'op': 'tree', 'args': {'key': f'stadium:{fakegame.TEAM}', 'mode': 'none'}})
    t = client.get(f'/api/teams/{fakegame.TEAM}').json()
    assert t['basket_parts'] == {'stadium': 'none', 'ball': 'full', 'adboards': 'full', 'fonts': 'full'}
    assert client.get(f'/api/teams/{fakegame.SMALL_TEAM}').json()['basket_parts']['stadium'] is None  # has none
    lg = client.get(f'/api/leagues/{fakegame.LEAGUE}').json()
    assert [b['name'] for b in lg['adboards']] == [f'specificadboard_0_{fakegame.LEAGUE}_0_0'] and lg['basket_boards'] == 'none'
    client.post('/api/basket', json={'op': 'tree', 'args': {'key': f'league:{fakegame.LEAGUE}', 'mode': 'all'}})
    assert client.get(f'/api/leagues/{fakegame.LEAGUE}').json()['basket_boards'] == 'full'


def test_export_settings_stay_in_range(client):
    machine = client.get('/api/machine').json()
    assert {'cores', 'memory_mb', 'default_cores', 'workers'} <= set(machine)
    cfg = client.put('/api/settings', json={'export_cores': 10_000, 'export_memory_percent': 1}).json()
    assert cfg['export_cores'] == (machine['cores'] or 1) and cfg['export_memory_percent'] == 10
    cfg = client.put('/api/settings', json={'export_cores': None, 'export_memory_percent': None}).json()
    assert cfg['export_cores'] is None and cfg['export_memory_percent'] is None


def test_formations(client):
    r = client.get('/api/formations').json()
    assert [f['id'] for f in r['items']] == [8, 50, 60] and r['sort'] == 'id'
    shared = client.get('/api/formations', params={'kind': 'shared'}).json()
    assert [f['id'] for f in shared['items']] == [8, 60]
    own, = client.get('/api/formations', params={'kind': 'team'}).json()['items']
    assert own['id'] == 50 and own['team_id'] == fakegame.TEAM and own['team'] and own['team_count'] == 1
    assert [f['id'] for f in client.get('/api/formations', params={'used': 'no'}).json()['items']] == [8]
    assert [f['id'] for f in client.get('/api/formations', params={'q': 'wm'}).json()['items']] == [60]
    assert sorted(client.get('/api/formations', params={'ids_only': True}).json()['ids']) == [8, 50, 60]
    d = client.get('/api/formations/60').json()
    assert d['name'] == 'WM' and d['shared'] and [t['id'] for t in d['teams']] == [fakegame.SMALL_TEAM]
    assert d['columns']['position0'] == 0 and d['basket_key'] == 'oneformation:60' and not d['in_basket']
    assert client.get('/api/formations/999').status_code == 404
    team_tree = client.get('/api/tree', params={'key': f'team:{fakegame.SMALL_TEAM}'}).json()
    shown, = [c for c in team_tree['children'] if c['kind'] == 'teamformation']  # shown only, with the team
    assert shown['name'] == 'WM' and shown['locked'] and shown['state'] == 'none'

    def op(name, **args):
        return client.post('/api/basket', json={'op': name, 'args': args}).json()
    assert op('add_formation', id=60)['formations'] == 1
    assert client.get('/api/formations', params={'in_basket': 'yes'}).json()['total'] == 1
    assert client.get('/api/basket').json()['formations'] == [{'id': 60, 'name': 'WM'}]
    node = client.get('/api/tree', params={'key': 'group:formations'}).json()
    assert node['node']['state'] == 'full' and [c['key'] for c in node['children']] == ['oneformation:60']
    assert node['children'][0]['name'] == 'WM'
    client.post('/api/basket', json={'op': 'tree', 'args': {'key': 'oneformation:50', 'mode': 'all'}})
    assert client.get('/api/basket').json()['counts']['formations'] == 2
    job = client.post('/api/export').json()  # formations alone are enough to export
    wait(lambda: client.get(f'/api/export/{job["id"]}').json()['state'] != 'running')
    result = client.get(f'/api/export/{job["id"]}').json()['result']
    assert result['counts']['formations'] == 2 and result['counts']['teams'] == 0
    assert op('remove_formation', id=60)['formations'] == 1
    client.post('/api/basket', json={'op': 'tree', 'args': {'key': 'group:formations', 'mode': 'none'}})
    assert client.get('/api/basket').json()['counts']['formations'] == 0


def test_kit_fonts_list_detail_picture_and_basket(client):
    fonts = client.get('/api/equipment/number_fonts').json()
    row = fonts['items'][0]
    assert (row['id'], row['name'], row['files'], row['in_basket']) == (1, None, 2, False)
    assert row['wearers'] > 0  # the kits of the fake game use number font 1
    detail = client.get('/api/equipment/number_fonts/1').json()
    assert detail['file_names'] == ['kitnumbers_1_1.rx3', 'kitnumbers_1_2.rx3'] and detail['colors'] == [1, 2]
    assert fakegame.TEAM in {t['id'] for t in detail['teams']}
    assert client.get('/api/equipment/name_fonts/2').json()['file_names'] == ['font_2.ttf']
    picture = client.get('/api/image/equipment/number_fonts/1')
    assert picture.status_code == 200 and picture.content[:4] == b'\x89PNG'
    sample = client.get('/api/equipment/number_fonts/1/sample.png', params={'color': 2})
    assert sample.status_code == 200 and sample.content[:4] == b'\x89PNG'
    assert client.get('/api/equipment/number_fonts/1/sample.png', params={'color': 99}).status_code == 404
    assert client.get('/api/equipment/name_fonts/2/sample.png', params={'text': 'ABC'}).status_code == 404

    combined = client.get('/api/fonts', params={'sort': 'kind', 'dir': 'desc'}).json()['items']
    assert [(font['kind'], font['id']) for font in combined] == [('number_fonts', 1), ('name_fonts', 2)]
    assert combined[0]['team_count'] == len(detail['teams'])
    assert [color['color'] for color in combined[0]['font_colors']] == [1, 2]
    assert combined[1]['font_colors'] is None
    assert client.get('/api/fonts', params={'type': 'name', 'ids_only': True}).json()['ids'] == ['gear:name_fonts:2']
    assert client.get('/api/equipment/eyes/1').status_code == 404  # the fake game has no generic eyes
    # picked on its own: in the basket's counts and in the tree's group
    counts = client.post('/api/basket', json={'op': 'add_equipment', 'args': {'kind': 'name_fonts', 'id': 2}}).json()
    assert counts['name_fonts'] == 1
    assert client.get('/api/fonts', params={'in_basket': 'yes', 'ids_only': True}).json()['ids'] == ['gear:name_fonts:2']
    group = client.get('/api/tree', params={'key': 'group:name_fonts'}).json()
    assert [c['key'] for c in group['children']] == ['gear:name_fonts:2']
    client.post('/api/basket', json={'op': 'remove_equipment', 'args': {'kind': 'name_fonts', 'id': 2}})
    # a team's fonts go with it, unless left out
    client.post('/api/basket', json={'op': 'tree', 'args': {'key': f'team:{fakegame.TEAM}', 'mode': 'all'}})
    assert client.get('/api/basket').json()['counts']['number_fonts'] == 1
    client.post('/api/basket', json={'op': 'tree', 'args': {'key': f'fonts:{fakegame.TEAM}', 'mode': 'none'}})
    assert client.get('/api/basket').json()['counts']['number_fonts'] == 0
    client.post('/api/basket', json={'op': 'clear', 'args': {}})

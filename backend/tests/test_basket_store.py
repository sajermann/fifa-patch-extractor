"""The basket's file: the older one is converted once, nothing picked is lost and half a change is none."""
import json
import os
import sqlite3

import fakegame
import pytest
from fpxapi import basket_store, main, state

PICKED = {
    'nations': [54, 14], 'leagues': [9002, 9001], 'players': [9, 3, 999999999], 'stadiums': [7, 2],
    'adboards': ['specificadboard_0_1_0_0', '5'], 'formations': [60, 8], 'boots': [30, 4], 'number_fonts': [0],
    'teams': {'7002': {'players': [5, 1, 3], 'crest_no_background': True, 'chants': ['b:1', 'a']},
              '7001': {'players': [], 'crest_no_background': False, 'chants': []}},
    'off': {'team:7002': ['fonts', 'ball'], 'player:3': ['boot'], 'league:9001': ['adboards']},
    'form': {'patch_name': 'Açaí', 'credits': '"x"', 'credits_url': '', 'include_originals': False},
}


def _paths(tmp_path, content=None):
    old = tmp_path / 'basket.json'
    if content is not None:
        old.write_text(content, encoding='utf-8')
    return str(tmp_path / 'basket.sqlite'), str(old)


def _as_text(basket) -> str:
    return json.dumps(basket)  # the order counts too


def test_the_old_file_becomes_tables_once(tmp_path):
    new, old = _paths(tmp_path, json.dumps(PICKED))
    first = state.Basket(new, old)
    for name, value in PICKED.items():
        if name != 'form':
            assert _as_text(first.data[name]) == _as_text(value)
    assert first.data['form']['patch_name'] == 'Açaí' and first.data['form']['include_originals'] is False
    assert not os.path.exists(old) and json.loads(open(old + '.bak', encoding='utf-8').read()) == PICKED
    again = state.Basket(new, old)
    assert _as_text(again.data) == _as_text(first.data) and again.selection() == first.selection()
    # another old file there later does not come back over the tables
    with open(old, 'w', encoding='utf-8') as f:
        json.dump({'nations': [1]}, f)
    assert state.Basket(new, old).data['nations'] == [54, 14]


def test_a_damaged_file_is_kept(tmp_path):
    new, old = _paths(tmp_path, '{"nations": [5')
    b = state.Basket(new, old)
    assert b.data == state.empty_basket()
    b.apply('add_stadium', None, {'id': 7})
    assert open(old, encoding='utf-8').read() == '{"nations": [5' and state.Basket(new, old).data['stadiums'] == [7]
    with open(new, 'wb') as f:
        f.write(b'not a database, long enough to look at' * 40)
    assert state.Basket(new, old).data == state.empty_basket() and os.path.isfile(new + '.damaged')


def test_a_conversion_that_fails_loses_nothing(tmp_path, monkeypatch):
    new, old = _paths(tmp_path, json.dumps(PICKED))

    def full(*_):
        raise sqlite3.OperationalError('disk full')
    with monkeypatch.context() as m:
        m.setattr(basket_store, 'create', full)
        b = state.Basket(new, old)
        assert b.data['nations'] == [54, 14] and os.path.isfile(old) and not os.path.exists(new)
        with pytest.raises(sqlite3.OperationalError):
            b.apply('add_stadium', None, {'id': 11})
        assert b.data['stadiums'] == [7, 2]
    b.apply('add_stadium', None, {'id': 11})
    assert state.Basket(new, old).data['stadiums'] == [7, 2, 11] and os.path.isfile(old + '.bak')


def test_what_is_on_screen_is_what_is_saved(client):
    def op(name, **args):
        r = client.post('/api/basket', json={'op': name, 'args': args})
        saved = state.Basket(main.basket.path).data
        now = {**main.basket.data, 'teams': {k: {'chants': [], **v} for k, v in main.basket.data['teams'].items()}}
        assert saved == now and list(saved['teams']) == list(now['teams'])
        return r.status_code
    team, league = fakegame.TEAM, fakegame.LEAGUE
    player = main.source.src.team_links[team][0]['playerid']
    assert op('tree', key=f'league:{league}', mode='all') == 200
    assert op('tree', key=f'ball:{team}', mode='none') == 200
    assert op('tree', key=f'boot:{team}:{player}', mode='none') == 200
    assert op('tree', key=f'chants:{team}', mode='all') == 200
    assert op('pick', team=team, player=player, on=False) == 200
    assert op('pick', team=team, player=player, on=True) == 200  # now the last of the squad
    assert op('set_team', id=team, crest_no_background=True) == 200
    assert op('set_form', patch_name='N01', include_originals=False) == 200
    before = _as_text(main.basket.data)
    assert op('add_stadium', id={'a': 1}) == 400 and op('add_stadium', id=2 ** 70) == 400
    assert op('tree_many', keys=[f'team:{team}', 'team:x'], mode='none') == 400  # the first one is not half done
    assert _as_text(main.basket.data) == before
    saved = client.post('/api/selections', json={'name': 'N01'}).json()['id']
    assert op('clear') == 200 and op('remove_equipment', kind='boots', id=1) == 200
    assert client.post(f'/api/selections/{saved}/load').status_code == 200
    assert main.basket.data['form'] == json.loads(before)['form']
    assert op('add_formation', id=8) == 200
    assert {k: v for k, v in main.basket.data.items() if k not in ('teams', 'formations')} == \
        {k: v for k, v in json.loads(before).items() if k not in ('teams', 'formations')}
    client.delete(f'/api/selections/{saved}')

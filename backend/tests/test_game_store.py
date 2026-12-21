"""The open game's tables say the same as the game read in memory."""
import json
import os
import sqlite3
from contextlib import closing

import pytest
from owners import with_owners
from conftest import wait
from fpxapi import game_store, main, state, tree, views


def _rows(sql, *args):
    with closing(sqlite3.connect(main.source.tables)) as con:
        con.row_factory = sqlite3.Row
        return con.execute(sql, args).fetchall()


def test_every_list_row_comes_back_the_same(client):
    idx = main.source.index
    for table in game_store.ROWS:
        if table != 'equipment':
            found = {r['id']: r for r in _rows(f'SELECT * FROM {table}')}
            assert {i: game_store.summary(table, r) for i, r in found.items()} == getattr(idx, table)
            assert {i: r['search'] for i, r in found.items()} == idx.search_text[table]
    for lst in views.EQUIPMENT_KIND:
        found = {r['id']: r for r in _rows('SELECT * FROM equipment WHERE list = ?', lst)}
        assert {i: game_store.summary('equipment', r) for i, r in found.items()} == idx.equipment[lst]
        assert {i: r['search'] for i, r in found.items()} == idx.search_text[lst]


@pytest.mark.parametrize('kind', list(game_store.SORTED_TEXTS))
def test_the_sort_columns_give_the_order_of_the_lists(client, kind):
    where, lists = ("WHERE list = 'boots'", 'boots') if kind == 'equipment' else ('', kind)
    rows = main.source.index.equipment['boots'] if kind == 'equipment' else getattr(main.source.index, kind)
    for column in sorted(views.SORTS[lists]):
        by = f'{column}_sort' if column in game_store.SORTED_TEXTS[kind] else column
        for way in ('asc', 'desc'):
            found = [r['id'] for r in _rows(f'SELECT id FROM {kind} {where} ORDER BY "{by}" IS NULL, "{by}" {way}, id {way}')]
            missing = {i for i, r in rows.items() if r[column] is None}  # last, in no promised order
            want = [r['id'] for r in sorted((r for r in rows.values() if r[column] is not None), reverse=way == 'desc',
                    key=lambda r: (views.fold(r[column]) if isinstance(r[column], str) else r[column], r['id']))]
            assert [i for i in found if i not in missing] == want, (column, way)


def test_the_links_and_parts_are_the_trees(client):
    src = main.source.src
    whole = state.empty_basket()
    for nid in src.nations:
        tree.set_node(whole, src, f'nation:{nid}', 'all')
    for tid in src.teams:
        tree.set_node(whole, src, f'team:{tid}', 'all')
    owned: dict = {lst: {} for lst in tree.OWNED_LISTS}
    players = {p for t in whole['teams'].values() for p in t['players']}
    for r in _rows('SELECT * FROM parts'):
        if r['owner'] != 'player' or r['owner_id'] in players:
            owned[r['list']].setdefault(r['item'], set()).add(f"{r['owner']}:{r['owner_id']}")
    assert owned == {lst: {i: set(o) for i, o in items.items()} for lst, items in with_owners(whole, src).items()}
    for tid in src.teams:
        assert [r['player'] for r in _rows('SELECT player FROM squads WHERE team = ? ORDER BY ord', tid)] == \
            [ln['playerid'] for ln in src.team_links.get(tid, [])]
        assert [r['chant'] for r in _rows('SELECT chant FROM chants WHERE team = ? ORDER BY ord', tid)] == list(src.team_chants(tid))


def test_the_names_of_every_language_come_after(client):
    wait(lambda: _rows("SELECT 1 FROM meta WHERE key = 'names'"))
    src = main.source.src
    for kind, table in game_store.NAME_KINDS.items():
        for oid in getattr(src, table):
            found: dict = {}
            for r in _rows('SELECT * FROM names WHERE kind = ? AND id = ?', kind, oid):
                found.setdefault(r['key'], {})[r['lang']] = r['text']
            assert found == src.language_names(kind, oid)


def test_only_the_open_game_is_kept(client, game_dir, monkeypatch):
    wait(lambda: _rows("SELECT 1 FROM meta WHERE key = 'names'"))
    before = main.source.tables

    def load():
        client.post('/api/source', json={'path': game_dir})
        wait(lambda: main.source.state in ('ready', 'error'))
        return main.source.state
    assert load() == 'ready' and main.source.tables != before
    wait(lambda: _rows("SELECT 1 FROM meta WHERE key = 'names'"))
    assert [n for n in os.listdir(main.source.folder) if n.endswith('.sqlite')] == [os.path.basename(main.source.tables)]

    def full(*_):
        raise sqlite3.OperationalError('disk full')
    monkeypatch.setattr(game_store, 'build', full)
    assert load() == 'error' and 'disk full' in client.get('/api/status').json()['source']['error']
    assert client.get('/api/boots').status_code != 200


def test_a_new_value_of_a_list_needs_its_column(client):
    row = dict(next(iter(main.source.index.teams.values())))
    with pytest.raises(ValueError, match='shirt'):
        game_store._values('teams', {**row, 'shirt': 1}, '')  # noqa: SLF001
    assert json.loads(game_store._values('teams', row, '')[3]) == row['league_ids']  # noqa: SLF001

import contextlib
import io
import json
import os
import zipfile

import pytest
from PIL import Image

import fakegame
from fpx import chunk, equipment, package
from fpx.fifa14 import Fifa14Source
from fpx.package import Options, Selection, TeamPick


def _roster(src, tid):
    return [ln['playerid'] for ln in src.team_links[tid]]


@pytest.fixture(scope='module')
def src(loose_game):
    return Fifa14Source(loose_game)


def test_league_team_players(src):
    pkg = package.build(src, Selection(leagues=[fakegame.LEAGUE],
                                       teams={fakegame.TEAM: TeamPick(_roster(src, fakegame.TEAM), True)}),
                        Options(patch_name='My patch', credits='Someone', credits_url='example.com'))
    m = pkg.manifest
    assert m['format'] == 'fifa-patch-package' and m['format_version'] == 1
    assert m['source']['game'] == 'fifa14' and m['source']['patch_name'] == 'My patch'
    assert m['credits'] == {'text': 'Someone', 'url': 'https://example.com'}
    league, = m['leagues']
    assert league['source_id'] == fakegame.LEAGUE and league['country_nation_id'] == 54
    assert league['names']['full'] == 'Test Premier Division of Nowhere'
    # a dark picture equal to its light one is left out; a different one goes
    assert set(league['images']) == {'logo', 'banner', 'small', 'small_dark', 'tiny'}
    assert all(league['images'][k]['image'] in pkg.files for k in league['images'])
    assert f'leagues/{fakegame.LEAGUE}/logo_dark.png' not in pkg.files
    assert league['raw']['leagues'][0]['leaguename'] == 'Test League (1)'
    team, = m['teams']
    assert team['names']['abbr3'] == 'TAT' and team['league_ids'] == [fakegame.LEAGUE]
    assert team['colors']['primary'] == [200, 10, 20]
    assert team['crest']['preferred'] == 'no_background' and team['crest']['image_no_background'] in pkg.files
    assert team['captain_id'] == fakegame.STAR and team['takers']['penalty'] == fakegame.STAR
    assert len(team['roster']) == 16 and {k['role'] for k in team['kits']} == {'home', 'away', 'goalkeeper'}
    home = team['kits'][0]
    assert home['collar'] == 3 and home['jersey'] in pkg.files and home['print_positions'] == fakegame.KIT_POSITIONS
    assert home['number_font']['ink_color'] == [250, 250, 250] and home['number_font']['file'] in pkg.files
    assert home['shorts_number_font']['ink_color'] == [10, 10, 10]  # read through its chunkzip container
    assert home['name_font']['file'] == 'game/data/sceneassets/jerseyfonts/font_2.ttf'
    assert len(team['crowd']['flags']['images']) == 4 and 'banner' not in team['crowd']
    assert all(name in pkg.files for name in team['crowd']['flags']['images'])
    assert team['raw']['teamstadiumlinks'] == [{'teamid': fakegame.TEAM, 'stadiumid': 3}]
    assert len(team['raw']['teamkits']) == 4  # every kit row, the classic one too
    players = {p['source_id']: p for p in m['players']}
    assert len(players) == 16
    star = players[fakegame.STAR]
    assert star['names']['last'] == 'Plàyer' and star['birthdate'] and not star['birthdate_suspect']
    assert star['attributes']['overall'] == 95 and star['positions'][0]['name'] == 'ST'
    assert star['traits'] == ['leadership', 'finesse_shot', 'one_club_player']
    assert team['formation']['name'] == '4-4-2' and team['formation']['base'] == 8
    assert [p['name'] for p in team['formation']['positions']][:3] == ['GK', 'RB', 'CB']
    assert team['formation']['positions'][0]['y'] == pytest.approx(0.05)  # a float32 of the database
    assert not team['formation']['shared'] and team['formation']['row']['formationname'] == '4-4-2'
    assert 'teamid' not in team['formation']['row'] and 'formationid' not in team['formation']['row']
    # a team pointing at a shared formation of the patch (teamformationteamstylelinks): that one, whole
    small = src.formation(fakegame.SMALL_TEAM)
    assert small['shared'] and small['name'] == 'WM' and small['base'] == 24
    assert small['row']['position10'] == 27 and small['row']['attackingrole_5'] == 2
    assert star['face'] and all(f['file'] in pkg.files for f in star['face']['files'].values())
    assert sorted(f['kind'] for f in star['face']['files'].values()) == ['bump', 'eyes', 'face', 'hair', 'head']
    assert star['photo']['image'] in pkg.files and star['photo']['original'] in pkg.files
    assert star['teams'] == [{'team_id': fakegame.TEAM, 'jersey_number': 10, 'position': 25, 'position_name': 'ST'}]
    assert players[fakegame.KEEPER]['face'] is None
    assert {n['source_id'] for n in m['nations']} == {54}
    assert pkg.warnings == []


def test_values_are_not_adapted(src):
    """Codes, texts and positions go exactly as the source has them (sub/reserve positions included)."""
    roster = _roster(src, fakegame.TEAM)
    pkg = package.build(src, Selection(teams={fakegame.TEAM: TeamPick(roster)}))
    team = pkg.manifest['teams'][0]
    subs = [r for r in team['roster'] if r['position'] == 28]
    assert subs and all(r['position_name'] == 'SUB' for r in subs)
    assert team['league_ids'] == [fakegame.LEAGUE]  # the source's links, even with the league left out
    assert 'image_no_background' not in team['crest'] and 'preferred' not in team['crest']
    for p in pkg.manifest['players']:
        row = src.players[p['source_id']]
        assert p['appearance']['headtypecode'] == row['headtypecode'] >= 2500
        assert p['height'] == row['height']


def test_partial_roster_and_standalone_player(src):
    small_roster = _roster(src, fakegame.SMALL_TEAM)
    pkg = package.build(src, Selection(
        teams={fakegame.TEAM: TeamPick([fakegame.STAR, fakegame.SHARED]), fakegame.SMALL_TEAM: TeamPick(small_roster)},
        players=[fakegame.KEEPER]))
    players = {p['source_id']: p for p in pkg.manifest['players']}
    assert set(players) == {fakegame.STAR, fakegame.KEEPER} | set(small_roster)
    assert {t['team_id'] for t in players[fakegame.SHARED]['teams']} == {fakegame.TEAM, fakegame.SMALL_TEAM}
    assert players[fakegame.KEEPER]['teams'] == []  # went alone
    assert players[fakegame.KEEPER]['names']['first'] == 'Edited'
    assert len(players[fakegame.KEEPER]['raw']['teamplayerlinks']) == 1  # raw keeps the source's links
    assert players[small_roster[1]]['birthdate_suspect'] is True


def test_unreadable_files_are_left_out(src):
    pkg = package.build(src, Selection(teams={fakegame.SMALL_TEAM: TeamPick(_roster(src, fakegame.SMALL_TEAM))}))
    team = pkg.manifest['teams'][0]
    assert team['crest'] is None and team['kits'] == []
    assert len(pkg.warnings) == 2


def test_without_originals(src):
    pkg = package.build(src, Selection(teams={fakegame.TEAM: TeamPick([fakegame.STAR])}),
                        Options(include_originals=False))
    team = pkg.manifest['teams'][0]
    assert 'original' not in team['crest'] and 'original' not in team['kits'][0]
    assert not any(n.startswith('game/data/ui/') or n.endswith('kit_7001_0_0.rx3') for n in pkg.files)
    star = pkg.manifest['players'][0]
    assert all(f['file'] in pkg.files for f in star['face']['files'].values())  # faces have no other form


def test_nation_picked_alone(src):
    """A country picked on its own: every name, its leagues, the flag files and the rows that belong to it."""
    pkg = package.build(src, Selection(nations=[54]))
    nation, = pkg.manifest['nations']
    assert nation['name'] == 'Nowhereland'  # the database name, as before
    assert nation['names'] == {'database': 'Nowhereland', 'full': 'Republic of Nowhere', 'abbr3': 'NWH'}
    assert nation['league_ids'] == [fakegame.LEAGUE]
    assert nation['flag']['image'] in pkg.files and nation['flag']['original'] in pkg.files
    assert nation['flag_files'] == ['game/data/ui/artassets/countryflags/f_54.big']
    assert nation['raw']['audionation'][0]['chantregionindex'] == 7
    assert pkg.manifest['leagues'] == [] and pkg.manifest['stadiums'] == []


def test_names_of_every_language(tmp_path):
    """The names go in every language database of the source (language_names), not only the chosen one."""
    root = fakegame.build(str(tmp_path))
    fakegame.write_strings_db(os.path.join(root, 'Game', 'data', 'loc', 'por_br.db'), [
        (f'StadiumName_{fakegame.STADIUM}', 'Arena BR'), (f'LeagueName_{fakegame.LEAGUE}', 'Liga BR'),
        (f'TeamName_{fakegame.TEAM}', 'Time BR'), ('NationName_54', 'Nação BR')])
    pkg = package.build(Fifa14Source(root), Selection(
        leagues=[fakegame.LEAGUE], teams={fakegame.TEAM: TeamPick([fakegame.STAR])}, nations=[54]))
    m = pkg.manifest
    stadium, = m['stadiums']
    assert stadium['names']['full'] == 'Test Arena'  # the chosen language, as before
    assert stadium['language_names'] == {'full': {'eng_us': 'Test Arena', 'por_br': 'Arena BR'}}
    assert m['leagues'][0]['language_names']['full'] == {'eng_us': 'Test Premier Division of Nowhere',
                                                         'por_br': 'Liga BR'}
    assert m['leagues'][0]['language_names']['abbr'] == {'eng_us': 'TST 1'}  # a language without it is left out
    assert m['teams'][0]['language_names']['full'] == {'eng_us': 'Test Athletic Club', 'por_br': 'Time BR'}
    nation, = [n for n in m['nations'] if n['source_id'] == 54]
    assert nation['language_names']['full'] == {'eng_us': 'Republic of Nowhere', 'por_br': 'Nação BR'}


def test_team_stadium(src):
    pkg = package.build(src, Selection(teams={fakegame.TEAM: TeamPick([fakegame.STAR])}))
    team = pkg.manifest['teams'][0]
    assert team['stadium_ids'] == [fakegame.STADIUM] and team['stadium_custom_name'] == 'Custom Park'
    stadium, = pkg.manifest['stadiums']
    assert stadium['source_id'] == fakegame.STADIUM and stadium['names'] == {'database': 'Test Ground', 'full': 'Test Arena'}
    assert stadium['capacity'] == 12345 and stadium['year_built'] == 1901
    assert stadium['home_team_id'] == fakegame.TEAM and stadium['team_ids'] == [fakegame.TEAM]
    assert stadium['country_nation_id'] == 54 and 54 in {n['source_id'] for n in pkg.manifest['nations']}
    assert set(stadium['files']) == set(fakegame.STADIUM_FILES)  # the home team's dressing and the crowd too
    assert all(pkg.files[z] == fakegame.STADIUM_FILES[p] for p, z in stadium['files'].items())
    assert [p['variant'] for p in stadium['pictures']] == [1, 3]
    picture = Image.open(io.BytesIO(pkg.files[stadium['pictures'][0]['image']]))
    assert picture.size == fakegame.STADIUM_PICTURE  # cut to what the menu draws
    assert stadium['conditions'] == [{'time_of_day': 1, 'rain': True, 'snow': True},  # unused slots (5) left out
                                     {'time_of_day': 3, 'rain': True, 'snow': False}]
    assert stadium['raw']['stadiums'][0]['name'] == 'Test Ground'
    assert stadium['lighting'] is None  # the fake game has no rendering settings
    assert stadium['technical_areas'] is None  # nor an attribute database
    assert pkg.manifest['includes_stadiums'] is True and pkg.warnings == []

    without = package.build(src, Selection(teams={fakegame.TEAM: TeamPick([fakegame.STAR])}),
                            Options(include_stadiums=False))
    assert without.manifest['stadiums'] == [] and without.manifest['teams'][0]['stadium_ids'] == [fakegame.STADIUM]
    assert not any('stadium' in n for n in without.files)

    alone = package.build(src, Selection(stadiums=[fakegame.STADIUM]), Options(include_stadiums=False))
    stadium, = alone.manifest['stadiums']  # picked on its own: goes even with the team stadiums off
    assert stadium['source_id'] == fakegame.STADIUM and alone.manifest['teams'] == []
    assert {n['source_id'] for n in alone.manifest['nations']} == {54}  # its country


def test_stadium_technical_areas(tmp_path):
    """Where the coaches stand: the four rectangles of the stadium's collection in the attribute database."""
    import struct

    from fpx import attribdb

    def chunk_of(tag, body):
        body += bytes(-(8 + len(body)) % 16)
        return tag[::-1] + struct.pack('<I', 8 + len(body)) + body
    areas = {a: [float(100 * i + n) for n in range(4)] for i, a in enumerate(attribdb.AREAS)}
    at = 0x18  # the collection, after Vers
    collection = struct.pack('<QQQIIIHHQ', attribdb.hash64(f'stadium_{fakegame.STADIUM}'), 0, 0, 4, 0, 4, 1, 2, 0) + bytes(16)
    pointers = b''
    for i, name in enumerate(attribdb.AREAS.values()):
        collection += struct.pack('<QQ', name, 0)
        pointers += struct.pack('<IHHII', at + 0x48 + 16 * i, 3, 1, 16 * i, 0)
    key = attribdb.hash64(f'presentation/stadium_{fakegame.STADIUM}')
    exports = struct.pack('<IIQQII', 1, 0, key, attribdb.hash64(attribdb.COLLECTION_TYPE), len(collection), at)
    vlt = (chunk_of(b'Vers', bytes(8)) + chunk_of(b'DatN', collection) + chunk_of(b'ExpN', exports)
           + chunk_of(b'PtrN', pointers + bytes(24)))
    game = fakegame.build(str(tmp_path / 'game'))
    os.makedirs(os.path.join(game, 'Game', 'data', 'attribdb2'))
    for path, data in ((attribdb.VLT, vlt), (attribdb.BIN, b''.join(struct.pack('<4f', *r) for r in areas.values()))):
        with open(os.path.join(game, 'Game', *path.split('/')), 'wb') as f:
            f.write(data)
    pkg = package.build(Fifa14Source(game), Selection(stadiums=[fakegame.STADIUM]), Options())
    stadium, = pkg.manifest['stadiums']
    assert json.loads(pkg.files[stadium['technical_areas']]) == areas
    with open(os.path.join(game, 'Game', *attribdb.VLT.split('/')), 'wb') as f:
        f.write(vlt[:-4])  # damaged: the stadium goes without them
    pkg = package.build(Fifa14Source(game), Selection(stadiums=[fakegame.STADIUM]), Options())
    assert pkg.manifest['stadiums'][0]['technical_areas'] is None


def test_stadium_lighting(tmp_path):
    """The stadium's light and sky: the game's record, with the patch file's over it."""
    import struct

    from fpx import rendercdb

    def text(s):
        return bytes([len(s)]) + s.encode()

    def cdb(*records):
        out = b'CDB!' + struct.pack('>IH', 1, 9999)  # the patches' count is wrong: the records are read to the end
        for key, sky, light in records:
            out += text(key) + struct.pack('>H', 2) + text('env_dry') + b'f' + struct.pack('>H4f', 4, *sky)
            out += text('weather_dry') + b's' + struct.pack('>H', 1) + text(light)
        return out
    key = f'stadiumdb/stad_{fakegame.STADIUM}_'
    game = fakegame.build(str(tmp_path / 'game'))
    for path, data in ((rendercdb.BASE, cdb((key + '1', (0, 1, 2, 1), 'day'), (key + '3', (0, 3, 1, 3), 'old'))),
                       (rendercdb.PATCH, cdb((key + '3', (0, 3, 105, 3), 'night')))):
        with open(os.path.join(game, 'Game', *path.split('/')), 'wb') as f:
            f.write(data)
    pkg = package.build(Fifa14Source(game), Selection(stadiums=[fakegame.STADIUM]), Options())
    stadium, = pkg.manifest['stadiums']
    assert json.loads(pkg.files[stadium['lighting']]) == {'1': {'env_dry': [0, 1, 2, 1], 'weather_dry': ['day']},
                                                          '3': {'env_dry': [0, 3, 105, 3], 'weather_dry': ['night']}}
    assert rendercdb.records(b'CDB!' + bytes([0, 0, 0, 1, 0, 0, 0, 0])) == []  # the clean game's empty patch file
    for bad in (b'', cdb((key + '1', (0, 1, 2, 1), 'day'))[:-2]):
        with pytest.raises(rendercdb.RenderCdbError):
            rendercdb.records(bad)


def test_stadium_3d(src):
    """The scene as GLB: the wall with its texture found by name (the textures file has another order) and the baked
    light on the 2nd UV set; the sky left out; meters."""
    from fpx import stadium3d
    assert stadium3d.available(src.files, fakegame.STADIUM) == [1]  # no night textures in the fake game
    assert stadium3d.available(src.files, 999) == []
    glb = stadium3d.glb(src.files, fakegame.STADIUM, 1)
    length = int.from_bytes(glb[12:16], 'little')
    doc = json.loads(glb[20:20 + length])
    assert [n['name'] for n in doc['nodes']] == ['mesh0']  # the sky mesh is not there
    mat, = doc['materials']
    assert mat['name'] == 'diffuseopaque' and mat['occlusionTexture']['texCoord'] == 1
    position = doc['accessors'][doc['meshes'][0]['primitives'][0]['attributes']['POSITION']]
    assert position['max'] == [10.0, 5.0, 0.0]  # cm in the file, meters in the GLB
    binary = glb[20 + length + 8:]

    def color(tex):
        view = doc['bufferViews'][doc['images'][doc['textures'][tex]['source']]['bufferView']]
        data = binary[view['byteOffset']:view['byteOffset'] + view['byteLength']]
        return Image.open(io.BytesIO(data)).convert('RGB').getpixel((4, 4))
    assert color(mat['pbrMetallicRoughness']['baseColorTexture']['index'])[0] > 180  # 'wall' is red
    assert color(mat['occlusionTexture']['index'])[0] in range(110, 150)  # 'lm_0' is grey
    with pytest.raises(stadium3d.StadiumError):
        stadium3d.glb(src.files, fakegame.STADIUM, 3)


def test_write_zip(src, tmp_path):
    pkg = package.build(src, Selection(leagues=[fakegame.LEAGUE]))
    path = str(tmp_path / f'out{package.EXTENSION}')
    package.write(pkg, path)
    with zipfile.ZipFile(path) as z:
        manifest = json.loads(z.read('package.json'))
        assert manifest['leagues'][0]['images']['logo']['image'] in z.namelist()
    assert not os.path.exists(path + '.tmp')
    bad = package.Package({}, {'../evil.txt': b'x'}, [])
    with pytest.raises(ValueError):
        package.write(bad, str(tmp_path / 'bad.zip'))


def test_archived_install_gives_the_same_package(loose_game, archived_game):
    sel = Selection(leagues=[fakegame.LEAGUE], teams={fakegame.TEAM: TeamPick([fakegame.STAR])})
    a = package.build(Fifa14Source(loose_game), sel).manifest
    b = package.build(Fifa14Source(archived_game), sel).manifest
    for m in (a, b):
        m.pop('created_at')
        m['source'].pop('database_from')
    # the loose crest of the archived install is another picture: same structure, other bytes
    assert a == b


def test_normalize_link():
    assert package.normalize_link('site.com/x') == 'https://site.com/x'
    assert package.normalize_link('javascript:alert(1)') is None
    assert package.normalize_link('ftp://a.com') is None
    assert package.normalize_link('') is None


def test_adboards_of_a_patch(src):
    """The board files of a patch's stadium script, by team and by league, as the source names them."""
    pkg = package.build(src, Selection(leagues=[fakegame.LEAGUE, fakegame.PLAIN_LEAGUE],
                                       teams={fakegame.TEAM: TeamPick([]), fakegame.SMALL_TEAM: TeamPick([])}))
    league = {lg['source_id']: lg for lg in pkg.manifest['leagues']}
    teams = {tm['source_id']: tm for tm in pkg.manifest['teams']}
    team = teams[fakegame.TEAM]
    assert team['adboard_tournament_id'] == fakegame.LEAGUE
    assert [(b['tournament'], b['stadium'], b['variant']) for b in team['adboards']] == [(None, None, 1), (fakegame.LEAGUE, None, 0)]
    board = team['adboards'][1]
    assert board['source_path'] == f'data/sceneassets/adboard/specificadboard_{fakegame.TEAM}_{fakegame.LEAGUE}_0_0.rx3'
    assert board['image'] == f'teams/{fakegame.TEAM}/adboards/{fakegame.LEAGUE}_0_0.png' and board['original'] in pkg.files
    assert Image.open(io.BytesIO(pkg.files[board['image']])).convert('RGB').getpixel((1, 1)) == (200, 0, 0)
    assert [(b['stadium'], b['variant']) for b in league[fakegame.LEAGUE]['adboards']] == [(None, 0)]
    assert league[fakegame.PLAIN_LEAGUE]['adboards'] == [] and teams[fakegame.SMALL_TEAM]['adboards'] == []
    assert teams[fakegame.SMALL_TEAM]['adboard_tournament_id'] is None
    assert not [w for w in pkg.warnings if 'adboard' in w]  # (SMALL_TEAM's own broken files warn, by design)


def test_adboards_on_their_own_and_without_them(src):
    assert list(src.all_adboards) == ['adboard_3_0', f'specificadboard_0_{fakegame.LEAGUE}_0_0',
                                      f'specificadboard_{fakegame.TEAM}_0_0_1', f'specificadboard_{fakegame.TEAM}_{fakegame.LEAGUE}_0_0']
    pkg = package.build(src, Selection(teams={fakegame.TEAM: TeamPick([])},
                                       adboards=['adboard_3_0', f'specificadboard_{fakegame.TEAM}_0_0_1', 'nope']),
                        Options(include_adboards=False, include_originals=False))
    m = pkg.manifest
    assert m['includes_adboards'] is False and m['teams'][0]['adboards'] == []  # the team's ones stay out
    game, own = m['adboards']
    assert (game['name'], game['kind'], game['number'], game['group']) == ('adboard_3_0', 'game', 3, 0)
    assert (own['kind'], own['team'], own['tournament'], own['variant']) == ('specific', fakegame.TEAM, 0, 1)
    assert game['image'] == 'adboards/adboard_3_0.png' and game['image'] in pkg.files and 'original' not in game
    assert 'adboard nope: not in the game' in pkg.warnings


def test_equipment_of_the_exported_players_and_teams(src):
    roster = _roster(src, fakegame.TEAM)
    pkg = package.build(src, Selection(teams={fakegame.TEAM: TeamPick(roster)}), Options(include_originals=False))
    m = pkg.manifest
    assert m['includes_equipment'] is True
    boot, = m['boots']
    assert boot['source_id'] == fakegame.GAME_BOOT and boot['name'] == 'B01'
    assert sorted(boot['files']) == [f'data/sceneassets/shoe/shoe_{fakegame.GAME_BOOT}.rx3',
                                     f'data/sceneassets/shoe/shoe_{fakegame.GAME_BOOT}_0_textures.rx3']  # not 151
    assert [r['shoetype'] for r in boot['raw']['playerboots']] == [fakegame.GAME_BOOT]
    assert all(pkg.files[z] for z in boot['files'].values())  # the files go even without the originals
    glove, = m['gloves']
    assert glove['name'] == 'G01' and len(glove['files']) == 2
    ball, = m['balls']
    assert ball['name'] == 'L01' and [r['ballid'] for r in ball['raw']['teamballs']] == [fakegame.GAME_BALL]
    pkg = package.build(src, Selection(teams={fakegame.TEAM: TeamPick(roster)}), Options(include_equipment=False))
    assert pkg.manifest['boots'] == pkg.manifest['gloves'] == pkg.manifest['balls'] == []


def test_equipment_picked_on_its_own(src):
    sel = Selection(players=[fakegame.KEEPER], boots=[fakegame.GAME_BOOT], balls=[fakegame.GAME_BALL, 999])
    pkg = package.build(src, sel, Options(include_equipment=False))
    m = pkg.manifest
    assert [b['source_id'] for b in m['boots']] == [fakegame.GAME_BOOT]
    assert [b['source_id'] for b in m['balls']] == [fakegame.GAME_BALL]  # 999: no files
    assert m['gloves'] == []  # the keeper's glove only goes with include_equipment
    assert 'ball 999: no files in the game' in pkg.warnings
    pkg = package.build(src, Selection(players=[fakegame.KEEPER], gloves=[fakegame.GAME_GLOVE]))
    assert [g['source_id'] for g in pkg.manifest['gloves']] == [fakegame.GAME_GLOVE]  # once, not twice



def test_equipment_items(src):
    boots = equipment.items(src, 'boot')
    assert sorted(boots) == [fakegame.GAME_BOOT, fakegame.GAME_BOOT * 10 + 1]  # shoe_15 and shoe_151
    boot = boots[fakegame.GAME_BOOT]
    assert boot['name'] == 'B01' and boot['wearers'] == 1 and boot['listed'] is True
    assert boot['files'] == [f'data/sceneassets/shoe/shoe_{fakegame.GAME_BOOT}.rx3',
                             f'data/sceneassets/shoe/shoe_{fakegame.GAME_BOOT}_0_textures.rx3']
    glove = equipment.items(src, 'glove')[fakegame.GAME_GLOVE]
    assert glove['name'] == 'G01' and glove['wearers'] == sum(p['gkglovetypecode'] == fakegame.GAME_GLOVE for p in src.players.values()) and glove['listed'] is None
    ball = equipment.items(src, 'ball')[fakegame.GAME_BALL]
    assert ball['name'] == 'L01' and ball['wearers'] == 1 and ball['listed'] is True


def _everything(src):
    return Selection(leagues=[fakegame.LEAGUE], teams={fakegame.TEAM: TeamPick(_roster(src, fakegame.TEAM), True)},
                     stadiums=[fakegame.STADIUM])


def _same(pkg):
    m = dict(pkg.manifest)
    m.pop('created_at')
    return m, pkg.files, sorted(pkg.warnings)


def test_threads_give_the_same_package_and_report_every_step(src):
    one = package.build(src, _everything(src))
    seen = []
    many = package.build(src, _everything(src), progress=seen.append, workers=4)
    assert _same(one) == _same(many)
    steps = list(dict.fromkeys(s['step'] for s in seen))
    assert steps == [s for s in package.EXPORT_STEPS if s != 'write']
    last = seen[-1]
    assert last['done'] == last['total'] > 0  # the countries counted too
    players = [s['item'] for s in seen if s['step'] == 'players' and s['item']]
    assert {p['id'] for p in players} == set(_roster(src, fakegame.TEAM)) and all(p['name'] for p in players)


def test_write_in_threads_gives_a_valid_zip(src, tmp_path):
    pkg = package.build(src, _everything(src))
    pkg.files['big.bin'] = os.urandom(300_000) + b'\0' * 2_000_000  # some compress, some do not
    seen = []
    path = os.path.join(tmp_path, 'p.fifapkg.zip')
    package.write(pkg, path, progress=seen.append, workers=4, memory_budget=1)
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        assert json.loads(z.read(package.MANIFEST)) == pkg.manifest
        assert {n: z.read(n) for n in z.namelist() if n != package.MANIFEST} == pkg.files
        assert z.getinfo('big.bin').compress_size < 1_000_000
    last = seen[-1]
    assert last['step'] == 'write' and last['step_done'] == last['step_total'] == len(pkg.files) + 1
    assert last['bytes_done'] == last['bytes_total']


def test_a_stopped_export_leaves_no_file(src, tmp_path):
    import threading
    cancel = threading.Event()

    def stop(state):
        if state['step'] == 'players' and state['step_done'] >= 1:
            cancel.set()
    with pytest.raises(package.ExportCancelled):
        package.build(src, _everything(src), progress=stop, workers=2, cancel=cancel)
    pkg = package.build(src, _everything(src))
    path = os.path.join(tmp_path, 'p.fifapkg.zip')
    cancel = threading.Event()
    with pytest.raises(package.ExportCancelled):
        package.write(pkg, path, progress=lambda s: s['step_done'] >= 2 and cancel.set(), workers=2, cancel=cancel)
    assert os.listdir(tmp_path) == []


def test_files_kept_on_the_disk_give_the_same_zip(src, tmp_path):
    spool = os.path.join(tmp_path, 'parts')
    in_memory = package.build(src, _everything(src))
    on_disk = package.build(src, _everything(src), workers=3, spool=spool)
    assert isinstance(on_disk.files, package.Spool)
    # the loose files of the game that go as they are stay where they are: only the others are copied
    # (a chunked container is stored unpacked: that one is copied)
    def as_it_is(name):
        loose = name.startswith('game/') and src.files.loose_file(name[len('game/'):])
        with open(loose, 'rb') if loose else contextlib.nullcontext() as f:
            return bool(loose) and not chunk.is_chunked(f.read(8))
    originals = [n for n in on_disk.files if as_it_is(n)]
    assert originals and len(os.listdir(spool)) == len(on_disk.files) - len(originals)
    assert dict(on_disk.files.items()) == in_memory.files
    path = os.path.join(tmp_path, 'p.fifapkg.zip')
    package.write(on_disk, path, workers=3)
    on_disk.files.close()
    assert not os.path.exists(spool)
    with zipfile.ZipFile(path) as z:
        assert {n: z.read(n) for n in z.namelist() if n != package.MANIFEST} == in_memory.files


def test_a_face_without_its_eyes_and_hair_takes_the_generic_ones_of_the_source(tmp_path):
    root = fakegame.build(str(tmp_path / 'game'))
    assets = os.path.join(root, 'Game', 'data', 'sceneassets')
    os.remove(os.path.join(assets, 'heads', f'eyes_{fakegame.STAR}_0_textures.rx3'))  # the face lacks its eyes
    generic = {'heads/eyes_9_1_textures.rx3': b'generic eyes 9', 'hair/hair_301_1_0.rx3': b'generic hair 301',
               'hair/hair_301_1_textures.rx3': b'generic hair 301 textures',
               'hairlod/hairlod_301_1_0.rx3': b'generic hairlod 301'}
    for name, data in generic.items():
        os.makedirs(os.path.dirname(os.path.join(assets, name)), exist_ok=True)
        with open(os.path.join(assets, name), 'wb') as f:
            f.write(data)
    src = Fifa14Source(root)
    src.players[fakegame.STAR]['eyecolorcode'] = 9
    src.players[fakegame.STAR]['hairtypecode'] = 301  # his hair has no textures file: the generic one goes
    pkg = package.build(src, Selection(players=[fakegame.STAR, fakegame.KEEPER]))
    parts = pkg.manifest['generic_parts']
    assert pkg.files[parts['eyes']['9']['file']] == b'generic eyes 9'
    hair = parts['hair']['301']['files']
    assert {k: pkg.files[v] for k, v in hair.items()} == {'hair': b'generic hair 301',
                                                           'hair_textures': b'generic hair 301 textures',
                                                           'hairlod': b'generic hairlod 301'}
    assert not pkg.warnings  # the keeper has no real face: nothing of his goes
    # a whole face needs none
    assert package.build(src, Selection(players=[fakegame.KEEPER])).manifest['generic_parts'] ==         {'eyes': {}, 'hair': {}, 'hairlod': {}, 'beard': {}}


def test_a_generic_head_takes_the_generic_eyes_and_hair_of_its_codes(tmp_path):
    # a patch of the source may add its own codes (eyes 8, hair 123): the package brings their files
    root = fakegame.build(str(tmp_path / 'game'))
    assets = os.path.join(root, 'Game', 'data', 'sceneassets')
    for name, data in {'heads/eyes_8_1_textures.rx3': b'patch eyes 8', 'hair/hair_123_1_0.rx3': b'patch hair 123',
                       'hair/hair_123_1_textures.rx3': b'patch hair 123 textures'}.items():
        os.makedirs(os.path.dirname(os.path.join(assets, name)), exist_ok=True)
        with open(os.path.join(assets, name), 'wb') as f:
            f.write(data)
    src = Fifa14Source(root)
    src.players[fakegame.KEEPER].update(eyecolorcode=8, hairtypecode=123)  # the keeper has no real face
    pkg = package.build(src, Selection(players=[fakegame.KEEPER]))
    parts = pkg.manifest['generic_parts']
    assert pkg.files[parts['eyes']['8']['file']] == b'patch eyes 8'
    assert {k: pkg.files[v] for k, v in parts['hair']['123']['files'].items()} == {
        'hair': b'patch hair 123', 'hair_textures': b'patch hair 123 textures'}


def test_a_generic_head_takes_every_generic_face_of_a_beard_the_game_lacks(tmp_path):
    # a patch of the source may add its own beards (facialhairtypecode 9): the skin of a generic head has the beard
    # drawn in, one file per eyebrow, sideburns, beard color, skin type and tone: the package brings all of them
    root = fakegame.build(str(tmp_path / 'game'))
    faces = os.path.join(root, 'Game', 'data', 'sceneassets', 'faces')
    os.makedirs(faces, exist_ok=True)
    for name in ('face_0_1_0_0_0_0_9_0_4', 'face_0_1_0_2_0_3_9_1_8', 'face_0_1_0_0_0_0_6_0_4',
                 'face_0_1_0_0_0_0_10_0_4'):
        with open(os.path.join(faces, f'{name}_textures.rx3'), 'wb') as f:
            f.write(name.encode())
    src = Fifa14Source(root)
    src.players[fakegame.KEEPER]['facialhairtypecode'] = 9  # the keeper has no real face
    parts = package.build(src, Selection(players=[fakegame.KEEPER])).manifest['generic_parts']
    assert set(parts['beard']) == {'9'}
    pkg = package.build(src, Selection(players=[fakegame.KEEPER]))
    files = pkg.manifest['generic_parts']['beard']['9']['files']
    assert {k: pkg.files[v] for k, v in files.items()} == {'0_0_0_0_4': b'face_0_1_0_0_0_0_9_0_4',
                                                           '2_0_3_1_8': b'face_0_1_0_2_0_3_9_1_8'}
    # a beard FIFA 14 itself has (0-7) and a real face take none
    src.players[fakegame.KEEPER]['facialhairtypecode'] = 6
    src.players[fakegame.STAR]['facialhairtypecode'] = 10
    parts = package.build(src, Selection(players=[fakegame.KEEPER, fakegame.STAR])).manifest['generic_parts']
    assert parts['beard'] == {}


def test_a_face_with_its_hair_but_not_the_one_seen_from_afar_takes_only_the_generic_one_from_afar(tmp_path):
    root = fakegame.build(str(tmp_path / 'game'))
    assets = os.path.join(root, 'Game', 'data', 'sceneassets')
    for name, data in {f'hair/hair_{fakegame.STAR}_0_textures.rx3': b'own hair textures',
                       'hair/hair_301_1_0.rx3': b'generic hair 301', 'hair/hair_301_1_textures.rx3': b'g',
                       'hairlod/hairlod_301_1_0.rx3': b'generic hairlod 301'}.items():
        os.makedirs(os.path.dirname(os.path.join(assets, name)), exist_ok=True)
        with open(os.path.join(assets, name), 'wb') as f:
            f.write(data)
    src = Fifa14Source(root)
    src.players[fakegame.STAR]['hairtypecode'] = 301
    parts = package.build(src, Selection(players=[fakegame.STAR])).manifest['generic_parts']
    assert parts['hair'] == {} and set(parts['hairlod']) == {'301'}
    # hair code 0 is no hair (the game has no generic of it): nothing goes
    src.players[fakegame.STAR]['hairtypecode'] = 0
    parts = package.build(src, Selection(players=[fakegame.STAR])).manifest['generic_parts']
    assert parts['hair'] == {} and parts['hairlod'] == {}


def test_kit_crest_is_exported_only_when_the_game_draws_it(src, monkeypatch):
    """crest_cm with a picture = the game draws it; transparent (or missing) = painted on the jersey and shorts."""
    def home_kit(picture):
        monkeypatch.setattr(package.kitprint, 'crest', lambda d: picture)
        pkg = package.build(src, Selection(leagues=[], teams={fakegame.TEAM: TeamPick([], True)}), Options())
        return pkg.manifest['teams'][0]['kits'][0], pkg.files
    kit, files = home_kit(Image.new('RGBA', (16, 16), (200, 0, 0, 255)))
    assert Image.open(io.BytesIO(files[kit['crest']])).convert('RGBA').getpixel((3, 3)) == (200, 0, 0, 255)
    for picture in (Image.new('RGBA', (16, 16), (200, 0, 0, 0)), None):
        kit, files = home_kit(picture)
        assert kit['crest'] is None and not any(n.endswith('kits/0/crest.png') for n in files)


def test_stadium_dressings(src):
    """The dressing files of a patch's stadium script (the stadium's "tournament" part), by stadium, league and team."""
    pkg = package.build(src, Selection(leagues=[fakegame.LEAGUE], teams={fakegame.TEAM: TeamPick([fakegame.STAR])}))
    stadium, = pkg.manifest['stadiums']
    assert [d['tournament'] for d in stadium['dressings']] == [None, fakegame.LEAGUE]
    own = stadium['dressings'][0]
    assert own['source_path'] == f'data/sceneassets/tournament/specifictournament_0_0_{fakegame.STADIUM}.rx3'
    assert own['image'] == f'stadiums/{fakegame.STADIUM}/dressings/0.png'
    assert Image.open(io.BytesIO(pkg.files[own['image']])).convert('RGB').getpixel((1, 1)) == (10, 20, 30)
    league = next(lg for lg in pkg.manifest['leagues'] if lg['source_id'] == fakegame.LEAGUE)
    assert [d['stadium'] for d in league['dressings']] == [fakegame.STADIUM]
    team = next(t for t in pkg.manifest['teams'] if t['source_id'] == fakegame.TEAM)
    assert [(d['tournament'], d['stadium']) for d in team['dressings']] == [(None, None)]
    assert not [w for w in pkg.warnings if 'dressing' in w]


def test_formations_on_their_own(src):
    assert sorted(src.formations) == [8, 50, 60]
    assert src.formation_teams == {50: [fakegame.TEAM], 60: [fakegame.SMALL_TEAM]}
    own = src.formation_by_id(50)
    assert own['team_id'] == fakegame.TEAM and not own['shared'] and own['name'] == '4-4-2'
    assert src.formation_by_id(60)['team_id'] is None and src.formation_by_id(60)['shared']
    assert src.formation_by_id(999) is None
    pkg = package.build(src, Selection(formations=[60, 8, 999, 60]), Options(include_originals=False))
    m = pkg.manifest
    assert m['teams'] == [] and [f['source_id'] for f in m['formations']] == [60, 8]
    shared, generic = m['formations']
    assert shared['name'] == 'WM' and shared['shared'] and shared['team_id'] is None
    assert shared['team_ids'] == [fakegame.SMALL_TEAM] and generic['team_ids'] == []
    assert len(shared['positions']) == 11 and shared['positions'][0]['name'] == 'GK'
    assert 'teamid' not in shared['row'] and 'formationid' not in shared['row']
    assert 'formation 999: not in the game' in pkg.warnings
    assert package.build(src, Selection(), Options()).manifest['formations'] == []  # nothing picked: none


def _write_assets(root, files: dict[str, bytes]) -> None:
    assets = os.path.join(root, 'Game', 'data', 'sceneassets')
    for name, data in files.items():
        os.makedirs(os.path.dirname(os.path.join(assets, name)), exist_ok=True)
        with open(os.path.join(assets, name), 'wb') as f:
            f.write(data)


def test_eyes_hair_beards_and_fonts_picked_on_their_own(tmp_path):
    root = fakegame.build(str(tmp_path / 'game'))
    _write_assets(root, {'heads/eyes_8_1_textures.rx3': b'eyes 8', 'hair/hair_123_1_0.rx3': b'hair 123',
                         'hair/hair_123_1_textures.rx3': b'hair 123 textures',
                         'hairlod/hairlod_123_1_0.rx3': b'hairlod 123',
                         'faces/face_0_1_0_0_0_0_9_0_4_textures.rx3': b'beard 9 a',
                         'faces/face_0_1_0_2_0_3_9_1_8_textures.rx3': b'beard 9 b'})
    src = Fifa14Source(root)
    from fpx import looks
    assert looks.game_codes(src, 'eyes') == {8} and looks.game_codes(src, 'hair') == {123}
    assert looks.game_codes(src, 'beard') == {9} and looks.game_codes(src, 'numberfont') == {1}
    assert looks.game_codes(src, 'namefont') == {2}
    pkg = package.build(src, Selection(eyes=[8], hair=[123, 5], beards=[9], number_fonts=[1], name_fonts=[2]))
    m = pkg.manifest

    def files(item):
        return {path.rsplit('/', 1)[-1]: pkg.files[name] for path, name in item['files'].items()}
    assert [(i['source_id'], files(i)) for i in m['eyes']] == [(8, {'eyes_8_1_textures.rx3': b'eyes 8'})]
    assert [(i['source_id'], files(i)) for i in m['hair']] == [(123, {
        'hair_123_1_0.rx3': b'hair 123', 'hair_123_1_textures.rx3': b'hair 123 textures',
        'hairlod_123_1_0.rx3': b'hairlod 123'})]  # hair 5: the game has no files of it
    assert 'hair 5: no files in the game' in pkg.warnings
    assert sorted(files(m['beards'][0])) == ['face_0_1_0_0_0_0_9_0_4_textures.rx3', 'face_0_1_0_2_0_3_9_1_8_textures.rx3']
    assert sorted(files(m['number_fonts'][0])) == ['kitnumbers_1_1.rx3', 'kitnumbers_1_2.rx3']
    assert m['name_fonts'][0]['source_id'] == 2 and list(files(m['name_fonts'][0])) == ['font_2.ttf']
    assert m['generic_parts'] == {'eyes': {}, 'hair': {}, 'hairlod': {}, 'beard': {}}  # no player asked for them


def test_a_player_s_generic_parts_and_a_team_s_fonts_can_stay_out(tmp_path):
    root = fakegame.build(str(tmp_path / 'game'))
    _write_assets(root, {'heads/eyes_8_1_textures.rx3': b'eyes 8', 'hair/hair_123_1_0.rx3': b'hair 123',
                         'hair/hair_123_1_textures.rx3': b'hair 123 textures'})
    src = Fifa14Source(root)
    src.players[fakegame.KEEPER].update(eyecolorcode=8, hairtypecode=123)  # the keeper has no real face
    from fpx import looks
    assert looks.player_parts(src, fakegame.KEEPER) == {'eyes': 8, 'hair': 123}
    assert looks.player_parts(src, fakegame.STAR) == {}  # his face has its own eyes and hair
    parts = package.build(src, Selection(players=[fakegame.KEEPER], no_gear={fakegame.KEEPER: ['hair']})).manifest
    assert set(parts['generic_parts']['eyes']) == {'8'} and parts['generic_parts']['hair'] == {}
    # a team without its fonts: its kits name them, without their files
    roster = _roster(src, fakegame.TEAM)
    kits = package.build(src, Selection(teams={fakegame.TEAM: TeamPick(roster, fonts=False)})).manifest['teams'][0]['kits']
    fonted = [k for k in kits if 'number_font' in k]
    assert fonted and all('file' not in k['number_font'] and 'file' not in k['name_font'] for k in fonted)
    assert all(k['number_font']['id'] == 1 for k in fonted)
    kits = package.build(src, Selection(teams={fakegame.TEAM: TeamPick(roster)})).manifest['teams'][0]['kits']
    assert all('file' in k['number_font'] for k in kits if 'number_font' in k)


def test_bench_seats():
    """Where the substitutes sit: the first three markers of each team in the scene."""
    import struct

    from fpx import bench_seats

    def scene(teams):
        found = [(f'SLC_BenchPlayer{team}_{i}', x, -4000 - i) for team, side in teams
                 for i, x in enumerate((side * 600, side * 500, side * 700, side * 800))]
        return fakegame._rx3([(bench_seats.NAMES, fakegame._names([(1, 'mesh'), *((bench_seats.MARKER, n) for n, *_ in found)])),
                              *((bench_seats.MARKER, struct.pack('<I7f', 32, x, 5, z, 0, 0, 0, 0)) for _, x, z in found)])
    assert bench_seats.read(scene([('Home', -1), ('Away', 1)])) == [-700, -600, -500, -4001, 5, 500, 600, 700, -4001, 5]
    for nothing in (scene([('Home', -1)]), scene([]), fakegame.stadium_scene(), b'', b'S01'):
        assert bench_seats.read(nothing) is None

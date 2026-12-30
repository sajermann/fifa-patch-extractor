"""What the backend keeps while it runs: the loaded game (read in a background thread), the export basket, the saved
selections and the export jobs."""
import copy
import datetime
import hashlib
import json
import logging
import os
import shutil
import sqlite3
import sys
import threading
import time
import uuid

from fpx import fifa14, package

from . import basket_store, game_store, settings, tree
from .views import EQUIPMENT_KIND as EQUIPMENT_LISTS, Index

log = logging.getLogger('fpxapi')

# a query lets the other threads run at every row it reads, and with Python's usual 5 ms a turn the lists took seconds
# while the slow reads of a game that has just opened (SourceHolder._slow_reads) were going on
sys.setswitchinterval(0.0005)


def _now() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def _write_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _read_json(path: str):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# ---- the loaded game --------------------------------------------------------------------------------------------

class SourceHolder:
    """The game being browsed. Loading runs in a thread; `status()` tells the interface where it is."""

    def __init__(self, folder: str):
        self.folder = folder  # where the open game's tables go (game_store)
        self.lock = threading.Lock()
        self.src: fifa14.Fifa14Source | None = None
        self.index: Index | None = None
        self.path: str | None = None
        self.state = 'empty'  # empty | loading | ready | error
        self.error: str | None = None
        self.loaded_at: float | None = None
        self.token = ''  # changes on every load (image URLs carry it, so the browser never mixes two games)
        self.tables: str | None = None  # the open game's file

    def load(self, path: str, language: str) -> None:
        with self.lock:
            if self.state == 'loading':
                raise RuntimeError('busy')
            self.state, self.error, self.path = 'loading', None, path
        threading.Thread(target=self._load, args=(path, language), daemon=True).start()

    def _load(self, path: str, language: str) -> None:
        started = time.time()
        try:
            src = fifa14.Fifa14Source(path, language)
            index = Index(src)
            token = uuid.uuid4().hex[:8]
            tables = self._write(src, index, token)
        except fifa14.SourceError as e:
            with self.lock:
                self.state, self.error = 'error', str(e)
            return
        except Exception as e:  # noqa: BLE001 - the interface shows it; the cause goes to the log
            log.exception('loading %s failed', path)
            with self.lock:
                self.state, self.error = 'error', f'{type(e).__name__}: {e}'
            return
        with self.lock:
            self.src, self.index, self.state = src, index, 'ready'
            self.loaded_at = time.time()
            self.token, self.tables = token, tables
        log.info('loaded %s in %.1f s', path, time.time() - started)
        # the fonts' colors and the names in every language (the Names tabs): slow to read, so in the background
        threading.Thread(target=self._slow_reads, args=(src, index, tables), daemon=True).start()

    def _write(self, src: fifa14.Fifa14Source, index: Index, token: str) -> str:
        """Writes the game's tables (the lists read them: without them the game does not open)."""
        started = time.time()
        path = os.path.join(self.folder, f'{token}.sqlite')
        game_store.build(path, src, index)
        game_store.forget_others(path)
        log.info('tables of the game written in %.1f s', time.time() - started)
        return path

    def _slow_reads(self, src: fifa14.Fifa14Source, index: Index, tables: str) -> None:
        started = time.time()
        try:
            game_store.add_font_colors(tables, index)
        except Exception:  # noqa: BLE001 - the fonts list reads the ones it shows
            log.exception('reading the colors of the number fonts failed')
        try:
            src.load_language_names()
            if self.tables == tables:  # another game may have opened meanwhile
                game_store.add_names(tables, src)
        except Exception:  # noqa: BLE001 - a screen that needs them reads them again (and fails there)
            log.exception('reading the names in every language failed')
            return
        log.info('names in every language read in %.1f s', time.time() - started)

    def status(self) -> dict:
        out = {'state': self.state, 'path': self.path, 'error': self.error, 'token': self.token}
        if self.state == 'ready' and self.src:
            src = self.src
            out.update({
                'game_dir': src.files.root,
                'database_from': src.database_source,
                'language': src.language,
                'languages': src.languages(),
                'counts': {'leagues': len(src.leagues), 'teams': len(src.teams), 'players': len(src.players),
                           'nations': len(src.nations), 'stadiums': len(src.stadiums), 'adboards': len(src.all_adboards),
                           'formations': len(src.formations),
                           **{kind: len(rows) for kind, rows in self.index.equipment.items()}},
                'suspect_birthdates': [fifa14.to_date(d) for d in sorted(src.suspect_birthdates)],
                'warnings': src.warnings,
            })
        return out


# ---- the export basket ------------------------------------------------------------------------------------------

def empty_basket() -> dict:
    """nations: [ids]; leagues: [ids]; teams: {"<id>": {"players": [ids], "crest_no_background": bool, "chants": [ids]}}; players:
    [ids] that go without a team; stadiums: [ids] picked on their own; adboards: [board file names] picked on their
    own; formations: [ids of formations rows] picked on their own; boots, gloves, balls, eyes, hair, beards,
    number_fonts, name_fonts: [codes] picked on their own; off: the parts left out of a team, league or player
    (see tree.py); form: the export screen's fields."""
    return {'nations': [], 'leagues': [], 'teams': {}, 'players': [], 'stadiums': [], 'adboards': [],
            'formations': [], **{lst: [] for lst in EQUIPMENT_LISTS}, 'off': {},
            'form': {'patch_name': '', 'credits': '', 'credits_url': '', 'include_originals': True,
                     'include_stadiums': True, 'include_adboards': True, 'include_equipment': True}}


class Basket:
    """The basket (`data`, as empty_basket describes), saved in the tables of basket_store after every change.
    `old_path`: the JSON file older versions kept it in, converted once and then kept as <name>.bak."""

    def __init__(self, path: str, old_path: str | None = None):
        self.path = path
        self.old_path = old_path
        self.lock = threading.Lock()
        self.saved: basket_store.Rows | None = None  # the rows the file has (None = not known: all are written)
        self.data = self._open()

    def _open(self) -> dict:
        if os.path.isfile(self.path):
            try:
                return self._read()
            except sqlite3.OperationalError:  # in use or out of reach, not damaged: never start over because of it
                raise
            except (sqlite3.DatabaseError, ValueError):
                log.exception('%s is damaged: kept as .damaged, the basket starts empty', self.path)
                os.replace(self.path, self.path + '.damaged')
                return empty_basket()
        old = _read_json(self.old_path) if self.old_path else None
        if not isinstance(old, dict):
            if self.old_path and os.path.isfile(self.old_path):
                log.warning('%s could not be read: left as it is, the basket starts empty', self.old_path)
            return empty_basket()
        self.data = self._clean(old)
        try:
            self.save()
            log.info('basket converted from %s', self.old_path)
        except (OSError, sqlite3.Error):  # the JSON file stays; the next change tries again and shows the error
            log.exception('the basket could not be converted from %s', self.old_path)
        return self.data

    def _read(self) -> dict:
        return self._clean(basket_store.read(self.path))

    @staticmethod
    def _clean(data) -> dict:
        """A basket with everything this version has and only what it understands."""
        out = empty_basket()
        if isinstance(data, dict):
            out['nations'] = [i for i in data.get('nations', []) if isinstance(i, int)]  # missing in older baskets
            out['leagues'] = [i for i in data.get('leagues', []) if isinstance(i, int)]
            teams = data.get('teams', {})
            if isinstance(teams, dict):
                for k, v in teams.items():
                    if str(k).isdigit() and isinstance(v, dict):
                        chants = v.get('chants', [])
                        out['teams'][str(k)] = {'players': [i for i in v.get('players', []) if isinstance(i, int)],
                                                'crest_no_background': bool(v.get('crest_no_background')),
                                                'chants': [c for c in chants if isinstance(c, str)]
                                                if isinstance(chants, list) else []}
            out['players'] = [i for i in data.get('players', []) if isinstance(i, int)]
            out['stadiums'] = [i for i in data.get('stadiums', []) if isinstance(i, int)]  # missing in older baskets
            out['adboards'] = [i for i in data.get('adboards', []) if isinstance(i, str)]  # missing in older baskets
            out['formations'] = [i for i in data.get('formations', [])  # missing in older baskets
                                 if isinstance(i, int) and not isinstance(i, bool)]
            for kind in EQUIPMENT_LISTS:  # missing in older baskets
                out[kind] = [i for i in data.get(kind, []) if isinstance(i, int) and not isinstance(i, bool)]
            off = data.get('off')  # missing in older baskets
            if isinstance(off, dict):
                for k, v in off.items():
                    allowed = {'team': tree.TEAM_PARTS, 'league': ('adboards',), 'player': tree.PLAYER_PARTS}.get(
                        str(k).partition(':')[0], ())
                    parts = [p for p in v if p in allowed] if isinstance(v, list) else []
                    if parts and str(k).partition(':')[2].isdigit():
                        out['off'][str(k)] = parts
            if isinstance(data.get('form'), dict):
                out['form'].update({k: v for k, v in data['form'].items() if k in out['form']})
        _absorb_include_flags(out)
        return out

    def save(self) -> None:
        rows = basket_store.rows_of(self.data)
        if not os.path.isfile(self.path):
            basket_store.create(self.path, rows)
            self._retire_old()
        else:
            basket_store.update(self.path, rows, self.saved)
        self.saved = rows

    def file(self) -> str:
        """The path of the basket's tables, written first when there is none yet (an empty basket never changed, or an
        older one that could not be converted)."""
        if not os.path.isfile(self.path):
            with self.lock:
                if not os.path.isfile(self.path):
                    self.save()
        return self.path

    def _retire_old(self) -> None:
        if self.old_path and os.path.isfile(self.old_path) and _read_json(self.old_path) is not None:
            try:
                os.replace(self.old_path, self.old_path + '.bak')
            except OSError:  # it is not read again anyway: the tables are there
                log.warning('%s could not be renamed', self.old_path, exc_info=True)

    def replace(self, data: dict) -> None:
        with self.lock:
            before, self.data = self.data, self._clean(data)
            try:
                self.save()
            except BaseException:
                self.data = before
                raise

    # ---- operations (src: the loaded game, for "a league = its teams", "a team = its roster") ----

    def apply(self, op: str, src: fifa14.Fifa14Source | None, args: dict) -> None:
        with self.lock:
            before = copy.deepcopy(self.data)
            try:
                getattr(self, f'_op_{op}')(src, **args)
                self.save()
            except BaseException as e:  # half an operation is none
                self.data = before
                if isinstance(e, (sqlite3.InterfaceError, sqlite3.ProgrammingError, OverflowError)):
                    raise ValueError(str(e)) from e  # an id no table can hold
                raise

    def _need(self, src):
        if src is None:
            raise ValueError('no game loaded')
        return src

    def _op_add_nation(self, src, id: int):
        """A country with its leagues (and their teams)."""
        src = self._need(src)
        if id not in self.data['nations']:
            self.data['nations'].append(id)
        for lid in src.nation_leagues.get(id, []):
            self._op_add_league(src, lid)

    def _op_remove_nation(self, src, id: int, with_leagues: bool = True):
        self.data['nations'] = [i for i in self.data['nations'] if i != id]
        if with_leagues and src:
            for lid in src.nation_leagues.get(id, []):
                self._op_remove_league(src, lid)

    def _op_add_stadium(self, src, id: int):
        if id not in self.data['stadiums']:
            self.data['stadiums'].append(id)

    def _op_remove_stadium(self, src, id: int):
        self.data['stadiums'] = [i for i in self.data['stadiums'] if i != id]

    def _op_add_adboard(self, src, id: str):
        if not isinstance(id, str) or not id:
            raise ValueError('id')
        if id not in self.data['adboards']:
            self.data['adboards'].append(id)

    def _op_remove_adboard(self, src, id: str):
        self.data['adboards'] = [i for i in self.data['adboards'] if i != id]

    def _op_add_formation(self, src, id: int):
        if isinstance(id, bool) or not isinstance(id, int):
            raise ValueError('id')
        if id not in self.data['formations']:
            self.data['formations'].append(id)

    def _op_remove_formation(self, src, id: int):
        self.data['formations'] = [i for i in self.data['formations'] if i != id]

    def _op_add_equipment(self, src, kind: str, id: int):
        """A boot, glove, ball, generic eyes, hair or beard or kit font on its own (kind: views.EQUIPMENT_KIND; id: its
        code, 0 only for a font)."""
        if kind not in EQUIPMENT_LISTS or not isinstance(id, int) or isinstance(id, bool) \
                or id < (0 if kind in tree.FONT_LIST.values() else 1):
            raise ValueError('kind or id')
        if id not in self.data[kind]:
            self.data[kind].append(id)

    def _op_remove_equipment(self, src, kind: str, id: int):
        if kind not in EQUIPMENT_LISTS:
            raise ValueError('kind')
        self.data[kind] = [i for i in self.data[kind] if i != id]

    def _op_add_league(self, src, id: int):
        src = self._need(src)
        if id not in self.data['leagues']:
            self.data['leagues'].append(id)
        for tid in src.league_teams.get(id, []):
            self._op_add_team(src, tid)

    def _op_remove_league(self, src, id: int, with_teams: bool = True):
        self.data['leagues'] = [i for i in self.data['leagues'] if i != id]
        if with_teams and src:
            for tid in src.league_teams.get(id, []):
                self.data['teams'].pop(str(tid), None)

    def _op_add_team(self, src, id: int, players: list[int] | None = None):
        src = self._need(src)
        roster = [ln['playerid'] for ln in src.team_links.get(id, [])]
        if str(id) not in self.data['teams']:
            self.data['teams'][str(id)] = {'players': roster if players is None else
                                           [p for p in players if p in set(roster)],
                                           'crest_no_background': False}

    def _op_remove_team(self, src, id: int):
        self.data['teams'].pop(str(id), None)

    def _op_set_team(self, src, id: int, players: list[int] | None = None, crest_no_background: bool | None = None):
        team = self.data['teams'].get(str(id))
        if team is None:
            self._op_add_team(src, id, players)
            team = self.data['teams'][str(id)]
        elif players is not None:
            team['players'] = list(dict.fromkeys(players))
        if crest_no_background is not None:
            team['crest_no_background'] = bool(crest_no_background)

    def _op_pick(self, src, team: int, player: int, on: bool):
        """One player in or out of a team's roster (a team not in the basket comes in with only this player)."""
        picked = self.data['teams'].get(str(team))
        if picked is None:
            if on:
                self._op_add_team(src, team, [player])
            return
        if on and player not in picked['players']:
            picked['players'].append(player)
        elif not on:
            picked['players'] = [p for p in picked['players'] if p != player]

    def _op_add_players(self, src, ids: list[int]):
        inside = self.player_ids()
        for pid in ids:
            if pid not in inside and pid not in self.data['players']:
                self.data['players'].append(pid)

    def _op_remove_players(self, src, ids: list[int]):
        gone = set(ids)
        self.data['players'] = [p for p in self.data['players'] if p not in gone]
        for team in self.data['teams'].values():
            team['players'] = [p for p in team['players'] if p not in gone]

    def _op_tree(self, src, key: str, mode: str):
        """A click in the selection tree (or a list's checkbox): see tree.set_node."""
        tree.set_node(self.data, self._need(src), key, mode)

    def _op_tree_many(self, src, keys: list[str], mode: str):
        if not isinstance(keys, list):
            raise ValueError('keys')
        for key in keys:
            tree.set_node(self.data, self._need(src), key, mode)

    def _op_clear(self, src):
        form = self.data['form']
        self.data = empty_basket()
        self.data['form'] = form

    def _op_set_form(self, src, **fields):
        for k, v in fields.items():
            if k in self.data['form']:
                self.data['form'][k] = bool(v) if k.startswith('include_') else str(v or '')

    # ---- reading ----

    def player_ids(self) -> set[int]:
        out = set(self.data['players'])
        for team in self.data['teams'].values():
            out.update(team['players'])
        return out

    def selection(self) -> package.Selection:
        off = self.data['off']
        return package.Selection(
            nations=list(self.data['nations']),
            leagues=list(self.data['leagues']),
            teams={int(k): package.TeamPick(list(v['players']), v['crest_no_background'],
                                            chants=list(v.get('chants', [])),
                                            **{p: p not in off.get(f'team:{k}', []) for p in tree.TEAM_PARTS})
                   for k, v in self.data['teams'].items()},
            league_no_adboards=[int(k[7:]) for k, v in off.items() if k.startswith('league:') and 'adboards' in v],
            no_gear={int(k[7:]): list(v) for k, v in off.items() if k.startswith('player:')},
            players=list(self.data['players']),
            stadiums=list(self.data['stadiums']),
            adboards=list(self.data['adboards']),
            formations=list(self.data['formations']),
            **{kind: list(self.data[kind]) for kind in EQUIPMENT_LISTS})


def _absorb_include_flags(basket: dict) -> None:
    """Older baskets left the stadiums, board files or equipment of every item out with one switch of the export
    screen; now each team, league and player says it (`off`). A switch that is off becomes the same parts left out
    of the items the basket has, and goes back on."""
    form = basket['form']
    players = set(basket['players']) | {p for v in basket['teams'].values() for p in v['players']}
    turned_off = {
        'include_stadiums': [(f'team:{t}', 'stadium') for t in basket['teams']],
        'include_adboards': [(f'team:{t}', 'adboards') for t in basket['teams']]
        + [(f'league:{lid}', 'adboards') for lid in basket['leagues']],
        'include_equipment': [(f'team:{t}', 'ball') for t in basket['teams']]
        + [(f'player:{p}', k) for p in sorted(players) for k in tree.GEAR_PARTS],
    }
    for flag, parts in turned_off.items():
        if form.get(flag) is False:
            for owner, part in parts:
                current = basket['off'].setdefault(owner, [])
                if part not in current:
                    current.append(part)
            form[flag] = True


# ---- saved selections -------------------------------------------------------------------------------------------

SELECTION_FORMAT = 'fifa-patch-extractor-selection'
SELECTION_VERSION = 1  # goes up when the shape of the file changes; a later field must be optional
MAX_ID = 2 ** 63 - 1  # the biggest id the tables of the basket hold


def game_mark(src: fifa14.Fifa14Source) -> str:
    """Tells one game (patch) from another: a selection keeps only ids, and the same id may be another team in another
    patch. The same for every language the names are read in."""
    rows = [sorted((tid, str(r.get('teamname') or '')) for tid, r in src.teams.items()),
            sorted((lid, str(r.get('leaguename') or '')) for lid, r in src.leagues.items()), sorted(src.players)]
    return hashlib.sha256(json.dumps(rows).encode('ascii')).hexdigest()[:16]


class Selections:
    """Baskets saved under a name: <data>/selections/<id>.json. `game`: the game_mark of the game open when it was saved
    (missing in the ones saved by older versions). `counts`: how many of each went in the package with that game, what
    goes along with the teams, leagues and players included (queries.counts); null or missing = not known yet."""

    def __init__(self, folder: str):
        self.folder = folder

    def _path(self, sid: str) -> str:
        if not sid or not all(c in '0123456789abcdef' for c in sid):
            raise KeyError(sid)
        return os.path.join(self.folder, f'{sid}.json')

    def _all(self) -> list[dict]:
        if not os.path.isdir(self.folder):
            return []
        found = (_read_json(os.path.join(self.folder, n)) for n in os.listdir(self.folder) if n.endswith('.json'))
        return [d for d in found if isinstance(d, dict) and d.get('id') and d.get('name')]

    @staticmethod
    def _summary(d: dict) -> dict:
        b = d.get('basket') or {}
        teams = b.get('teams') or {}
        players = set(b.get('players') or [])
        for t in teams.values():
            players.update(t.get('players') or [])
        return {'id': d['id'], 'name': d['name'], 'created_at': d.get('created_at'), 'updated_at': d.get('updated_at'),
                'source_path': d.get('source_path'), 'nations': len(b.get('nations') or []),
                'leagues': len(b.get('leagues') or []), 'teams': len(teams),
                'stadiums': len(b.get('stadiums') or []),
                'adboards': len(b.get('adboards') or []),
                'formations': len(b.get('formations') or []),
                **{kind: len(b.get(kind) or []) for kind in EQUIPMENT_LISTS},
                'players': len(players), **(d.get('counts') or {}), 'counted': bool(d.get('counts'))}

    def list(self) -> list[dict]:
        return sorted((self._summary(d) for d in self._all()), key=lambda s: s['updated_at'] or '', reverse=True)

    def save(self, name: str, basket: dict, source_path: str | None, game: str | None = None,
             counts: dict | None = None) -> dict:
        name = (name or '').strip()
        if not name:
            raise ValueError('name')
        same = next((d for d in self._all() if d['name'].strip().lower() == name.lower()), None)
        now = _now()
        data = {'id': same['id'] if same else uuid.uuid4().hex, 'name': name,
                'created_at': same.get('created_at', now) if same else now, 'updated_at': now,
                'source_path': source_path, 'game': game, 'counts': counts, 'basket': basket}
        _write_json(self._path(data['id']), data)
        return self._summary(data)

    def count_missing(self, source_path: str | None, game: str, count) -> None:
        """Counts, once, the selections of the open game that have no counts yet (`count`: basket -> counts)."""
        for d in self._all():
            same = d['game'] == game if d.get('game') else bool(d.get('source_path') and d['source_path'] == source_path)
            if same and not d.get('counts'):
                d['counts'] = count(Basket._clean(d.get('basket')))
                _write_json(self._path(d['id']), d)

    def to_file(self, sid: str) -> dict:
        """What the downloaded file holds: no id and no folder of this computer."""
        data = self.get(sid)
        return {'format': SELECTION_FORMAT, 'version': SELECTION_VERSION, 'name': data.get('name'),
                'game': data.get('game'), 'counts': data.get('counts'), 'basket': data.get('basket') or {}}

    def add_file(self, content: bytes) -> dict:
        """Adds the selection of a downloaded file, always as a new one: a name already in use gets a number.
        ValueError('version'): made by a newer app; any other ValueError: not a selection file."""
        try:
            data = json.loads(content.decode('utf-8-sig'))
            if not isinstance(data, dict) or data.get('format') != SELECTION_FORMAT:
                raise ValueError('format')
            version, name, game = data.get('version'), data.get('name'), data.get('game')
            if type(version) is not int or not isinstance(name, str) or not name.strip():
                raise ValueError('fields')
            if version <= SELECTION_VERSION:
                if not isinstance(data.get('basket'), dict):
                    raise ValueError('basket')
                basket = Basket._clean(data['basket'])
                for rows in basket_store.rows_of(basket).values():
                    if any(isinstance(v, int) and abs(v) > MAX_ID for row in rows for v in row):
                        raise ValueError('id')
                json.dumps([name, basket], ensure_ascii=False).encode('utf-8')  # text no file can hold
        except (TypeError, AttributeError, RecursionError) as e:
            raise ValueError('damaged') from e
        if version > SELECTION_VERSION:
            raise ValueError('version')
        used = {d['name'].strip().lower() for d in self._all()}
        name = base = name.strip()
        n = 2
        while name.lower() in used:
            name = f'{base} ({n})'
            n += 1
        counts = data.get('counts')
        if not isinstance(counts, dict) or not all(k in empty_basket() and type(n) is int and 0 <= n <= MAX_ID
                                                   for k, n in counts.items()):
            counts = None
        return self.save(name, basket, None, game if isinstance(game, str) else None, counts)

    def get(self, sid: str) -> dict:
        data = _read_json(self._path(sid))
        if not isinstance(data, dict):
            raise KeyError(sid)
        return data

    def delete(self, sid: str) -> None:
        path = self._path(sid)
        if not os.path.isfile(path):
            raise KeyError(sid)
        os.remove(path)


# ---- export jobs ------------------------------------------------------------------------------------------------

class ExportJob:
    """One export: where it is (package.EXPORT_STEPS, the item, the items and bytes done) and its clock."""

    def __init__(self):
        self.id = uuid.uuid4().hex[:12]
        self.state = 'running'  # running | done | error | cancelled
        self.progress: dict = {'step': None, 'step_done': 0, 'step_total': 0, 'done': 0, 'total': 0, 'item': None,
                               'bytes_done': 0, 'bytes_total': 0}
        self.workers = 1
        self.error: str | None = None
        self.result: dict | None = None
        self.started_at = time.time()
        self.finished_at: float | None = None
        self.cancel = threading.Event()

    def as_dict(self) -> dict:
        return {'id': self.id, 'state': self.state, 'steps': list(package.EXPORT_STEPS), **self.progress,
                'workers': self.workers, 'stopping': self.cancel.is_set() and self.state == 'running',
                'elapsed': round((self.finished_at or time.time()) - self.started_at, 1),
                'error': self.error, 'result': self.result}


class Exports:
    def __init__(self):
        self.lock = threading.Lock()
        self.jobs: dict[str, ExportJob] = {}

    def running(self) -> ExportJob | None:
        return next((j for j in self.jobs.values() if j.state == 'running'), None)

    def start(self, src, selection, options, folder: str, file_name: str, workers: int = 1) -> ExportJob:
        with self.lock:
            if self.running():
                raise RuntimeError('busy')
            job = ExportJob()
            job.workers = workers
            self.jobs = {job.id: job}  # only the last job is kept
        for name in os.listdir(folder) if os.path.isdir(folder) else []:  # parts of an export the app never ended
            if name.startswith('.') and name.endswith('.parts'):
                shutil.rmtree(os.path.join(folder, name), ignore_errors=True)
        threading.Thread(target=self._run, args=(job, src, selection, options, folder, file_name), daemon=True).start()
        return job

    def _run(self, job, src, selection, options, folder, file_name):
        def progress(state):
            job.progress = state
        # the files wait in a folder beside the package, not in the memory (a whole patch passes tens of GB)
        spool = os.path.join(folder, f'.{file_name}.parts')
        pkg = None
        try:
            pkg = package.build(src, selection, options, progress, workers=job.workers, cancel=job.cancel,
                                spool=spool)
            items = dict(job.progress)
            path = os.path.join(folder, file_name)

            def writing(state):  # the items' count stays as it ended: the write step has its own
                job.progress = {**state, 'done': items['done'], 'total': items['total']}
            package.write(pkg, path, writing, workers=job.workers, cancel=job.cancel)
            m = pkg.manifest
            job.result = {'name': file_name, 'path': path, 'size': os.path.getsize(path), 'warnings': pkg.warnings,
                          'counts': {k: len(m[k]) for k in ('nations', 'leagues', 'teams', 'players', 'stadiums', 'adboards',
                                                                   'formations', 'boots', 'gloves', 'balls',
                                                                   *package.LOOK_LISTS.values()) if k in m}}
            job.state = 'done'
            log.info('export: %s in %.1f s with %s thread(s)', file_name, time.time() - job.started_at, job.workers)
        except package.ExportCancelled:
            log.info('export stopped by the user')
            job.state = 'cancelled'
        except Exception as e:  # noqa: BLE001 - shown on the export screen; the cause goes to the log
            log.exception('export failed')
            job.state, job.error = 'error', f'{type(e).__name__}: {e}'
        finally:
            if pkg is not None and isinstance(pkg.files, package.Spool):
                pkg.files.close()
            shutil.rmtree(spool, ignore_errors=True)
            job.finished_at = time.time()

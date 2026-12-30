"""HTTP API of the extractor (FastAPI). The interface is served from the same address (frontend/dist)."""
import datetime
import hashlib
import json
import logging
import os
import re
import sqlite3
import tempfile
from collections import OrderedDict
from contextlib import asynccontextmanager
from threading import Lock, get_ident
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import settings  # noqa: I001 - first: it puts the core folder on the path

from fpx import (equipment, fifa14, images, kitfonts, kitlook, kitprint, looks, package, preview, rx3, stadium3d,  # noqa: E402
                 workers)

from . import basket_store, chant_preview, details, dialogs, queries, views  # noqa: E402
from .state import Basket, Exports, Selections, SourceHolder, game_mark

log = logging.getLogger('fpxapi')

source = SourceHolder(os.path.join(settings.DATA_DIR, 'cache', 'games'))
basket = Basket(os.path.join(settings.DATA_DIR, 'basket.sqlite'), os.path.join(settings.DATA_DIR, 'basket.json'))
selections = Selections(os.path.join(settings.DATA_DIR, 'selections'))
exports = Exports()


class ApiError(HTTPException):
    """An error the interface translates: `code` names the message, `detail` adds context."""

    def __init__(self, status: int, code: str, detail: str = ''):
        super().__init__(status_code=status, detail={'code': code, 'detail': detail})


def ready():
    if source.state != 'ready' or source.src is None or source.index is None:
        raise ApiError(409, 'no_source')
    return source.src, source.index


# ---- status and settings ------------------------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(_: FastAPI):
    cfg = settings.load()  # the game loaded last opens again by itself
    if cfg.source_dir and os.path.isdir(cfg.source_dir):
        source.load(cfg.source_dir, cfg.game_language)
    yield


app = FastAPI(title='FIFA Patch Extractor', version=settings.APP_VERSION, lifespan=lifespan)


@app.get('/api/status')
def get_status():
    cfg = settings.load()
    return {'version': settings.APP_VERSION, 'source': source.status(), 'config': cfg.model_dump(),
            'exports_dir': cfg.exports_dir(), 'basket': basket_counts()}


class SettingsBody(BaseModel):
    language: Optional[settings.Language] = None
    game_language: Optional[str] = None
    output_dir: Optional[str] = None
    export_cores: Optional[int] = None  # null = the default
    export_memory_percent: Optional[int] = None


@app.get('/api/machine')
def machine():
    """What an export may use on this machine (fpx.workers.describe): cores and memory the system reports (None
    when it does not tell), the defaults and the threads the saved settings give."""
    cfg = settings.load()
    return workers.describe(cfg.export_cores, cfg.export_memory_percent)


@app.put('/api/settings')
def put_settings(body: SettingsBody):
    cfg = settings.load()
    fields = body.model_dump(exclude_unset=True)
    if 'output_dir' in fields and fields['output_dir'] and not os.path.isdir(fields['output_dir']):
        raise ApiError(400, 'folder_not_found', fields['output_dir'])
    reload = 'game_language' in fields and fields['game_language'] != cfg.game_language
    cfg = settings.save(settings.Config.model_validate({**cfg.model_dump(), **fields}))  # validated: the ranges
    if reload and cfg.source_dir and source.state != 'loading':
        source.load(cfg.source_dir, cfg.game_language)
    return cfg.model_dump()


@app.post('/api/dialog/folder')
def pick_folder(body: dict):
    try:
        return {'path': dialogs.browse_folder(body.get('initial'), body.get('title') or 'Choose a folder')}
    except dialogs.DialogError as e:
        raise ApiError(500, 'dialog_failed', str(e))


class SourceBody(BaseModel):
    path: str


@app.post('/api/source')
def load_source(body: SourceBody):
    path = body.path.strip().strip('"')
    if not os.path.isdir(path):
        raise ApiError(400, 'folder_not_found', path)
    cfg = settings.remember_source(settings.load(), path)
    try:
        source.load(path, cfg.game_language)
    except RuntimeError:
        raise ApiError(409, 'busy')
    return source.status()


@app.delete('/api/source/recent')
def forget_recent(path: str):
    cfg = settings.load()
    cfg.recent_sources = [p for p in cfg.recent_sources if p != path]
    return settings.save(cfg).model_dump()


# ---- lists --------------------------------------------------------------------------------------------------------

def basket_counts() -> dict:
    """How many of each go in the package (queries.counts)."""
    return queries.counts(source.tables if source.state == 'ready' else None, basket.file())


def _items(name: str, sort, dir, page, size, ids_only: bool, /, **asked) -> dict:
    """A page (or the ids) of a list: one query."""
    ready()
    return queries.item_list(source.tables, basket.file(), name, asked, sort, dir, page, size, ids_only)


@app.get('/api/nations')
def list_nations(q: str = '', confederation: Optional[int] = None, leagues: Optional[str] = None,
                 in_basket: Optional[str] = None, sort: Optional[str] = None, dir: Optional[str] = None,
                 page: int = 1, size: int = views.DEFAULT_PAGE_SIZE, ids_only: bool = False):
    return _items('nations', sort, dir, page, size, ids_only, q=q, confederation=confederation, leagues=leagues,
                  in_basket=in_basket)


@app.get('/api/stadiums')
def list_stadiums(q: str = '', country: Optional[int] = None, home: Optional[str] = None,
                  in_basket: Optional[str] = None, sort: Optional[str] = None, dir: Optional[str] = None,
                  page: int = 1, size: int = views.DEFAULT_PAGE_SIZE, ids_only: bool = False):
    return _items('stadiums', sort, dir, page, size, ids_only, q=q, country=country, home=home, in_basket=in_basket)


@app.get('/api/adboards')
def list_adboards(q: str = '', kind: Optional[str] = None, in_basket: Optional[str] = None, sort: Optional[str] = None,
                  dir: Optional[str] = None, page: int = 1, size: int = views.DEFAULT_PAGE_SIZE, ids_only: bool = False):
    """The board files of the game: its own boards and the ones a patch's stadium script names."""
    return _items('adboards', sort, dir, page, size, ids_only, q=q, kind=kind, in_basket=in_basket)


@app.get('/api/formations')
def list_formations(q: str = '', kind: Optional[str] = None, used: Optional[str] = None,
                    in_basket: Optional[str] = None, sort: Optional[str] = None, dir: Optional[str] = None,
                    page: int = 1, size: int = views.DEFAULT_PAGE_SIZE, ids_only: bool = False):
    """The rows of the formations table: the shared ones (team -1, any team may point at them) and the teams' own;
    kind: shared | team; used: a team plays it."""
    return _items('formations', sort, dir, page, size, ids_only, q=q, kind=kind, used=used, in_basket=in_basket)


@app.get('/api/fonts')
def list_fonts(q: str = '', type: Optional[str] = None, used: Optional[str] = None, in_basket: Optional[str] = None,
               sort: Optional[str] = None, dir: Optional[str] = None, page: int = 1,
               size: int = views.DEFAULT_PAGE_SIZE, ids_only: bool = False):
    """The kit number and name fonts in one table, with separate basket keys for shared ids."""
    _, idx = ready()
    out = _items('fonts', sort, dir, page, size, ids_only, q=q, type=type, used=used, in_basket=in_basket)
    for row in out.get('items', ()):
        if row['kind'] == 'number_fonts':
            if row['font_colors'] is None:  # the game has just opened: not in its tables yet
                row['font_colors'] = idx.font_colors(row['id'])
            row['font_colors'] = [{**c, 'missing': []} for c in row['font_colors']]  # only the font's screen shows them
    return out


@app.get('/api/equipment/{kind}')
def list_equipment(kind: str, q: str = '', used: Optional[str] = None, in_basket: Optional[str] = None,
                   sort: Optional[str] = None, dir: Optional[str] = None, page: int = 1,
                   size: int = views.DEFAULT_PAGE_SIZE, ids_only: bool = False):
    """The game's boots, goalkeeper gloves or balls (kind: boots | gloves | balls); used: worn by a player / a team."""
    if kind not in views.EQUIPMENT_KIND:
        raise ApiError(404, 'not_found')
    return _items(kind, sort, dir, page, size, ids_only, q=q, used=used, in_basket=in_basket)


@app.get('/api/equipment/{kind}/{code}')
def equipment_detail(kind: str, code: int):
    """The equipment's files and the players or teams that use it, regardless of the basket."""
    one = views.EQUIPMENT_KIND.get(kind)
    if one is None:
        raise ApiError(404, 'not_found')
    src, idx = ready()
    out = _found(details.equipment(source.tables, basket.file(), kind, code))
    colors = out.pop('font_colors')
    if one not in looks.KINDS:
        files = equipment.code_files(one, code, src.files.list(equipment.folder(one)))
        return {**out, 'mesh': equipment.mesh_path(one, code).rsplit('/', 1)[-1],
                'textures': [path.rsplit('/', 1)[-1] for path in files if path.endswith('_textures.rx3')]}
    files = looks.code_files(one, code, looks.listing(src, one)) if one in looks.PLAYER_KINDS else idx.font_files[kind][code]
    if one == 'numberfont' and colors is None:  # the game has just opened: not in its tables yet
        colors = idx.font_colors(code, include_missing=True)
    return {**out, 'file_names': [path.rsplit('/', 1)[-1] for path in files],
            'colors': [c['color'] for c in colors] if colors is not None else None, 'font_colors': colors}


@app.get('/api/leagues')
def list_leagues(q: str = '', country: Optional[int] = None, level: Optional[int] = None,
                 in_basket: Optional[str] = None, sort: Optional[str] = None, dir: Optional[str] = None,
                 page: int = 1, size: int = views.DEFAULT_PAGE_SIZE, ids_only: bool = False):
    return _items('leagues', sort, dir, page, size, ids_only, q=q, country=country, level=level, in_basket=in_basket)


@app.get('/api/teams')
def list_teams(q: str = '', league: Optional[int] = None, kits: Optional[str] = None, national: Optional[str] = None,
               in_basket: Optional[str] = None, sort: Optional[str] = None, dir: Optional[str] = None,
               page: int = 1, size: int = views.DEFAULT_PAGE_SIZE, ids_only: bool = False):
    return _items('teams', sort, dir, page, size, ids_only, q=q, league=league, kits=kits, national=national,
                  in_basket=in_basket)


@app.get('/api/players')
def list_players(q: str = '', team: Optional[int] = None, league: Optional[int] = None,
                 nation: Optional[int] = None, position: Optional[int] = None,
                 min_overall: Optional[int] = None, max_overall: Optional[int] = None,
                 face: Optional[str] = None, in_basket: Optional[str] = None,
                 sort: Optional[str] = None, dir: Optional[str] = None,
                 page: int = 1, size: int = views.DEFAULT_PAGE_SIZE, ids_only: bool = False):
    return _items('players', sort, dir, page, size, ids_only, q=q, team=team, league=league, nation=nation,
                  position=position, min_overall=min_overall, max_overall=max_overall, face=face, in_basket=in_basket)


@app.get('/api/options')
def filter_options():
    """Small lists for the filter selects (queries.options) and the positions."""
    ready()
    return {**queries.options(source.tables),
            'positions': [{'id': i, 'name': n} for i, n in enumerate(fifa14.POSITIONS[:28])]}


@app.get('/api/lookup')
def lookup(kind: str, ids: str = ''):
    """Names of a few items by id (filter chips, links)."""
    ready()
    if kind not in ('nations', 'leagues', 'teams', 'players', 'stadiums'):
        raise ApiError(400, 'bad_request', kind)
    return details.lookup(source.tables, kind,
                          [int(x) for x in ids.split(',') if x.strip().lstrip('-').isdigit()][:200])


# ---- details ------------------------------------------------------------------------------------------------------

def _found(detail: Optional[dict]) -> dict:
    if detail is None:
        raise ApiError(404, 'not_found')
    return detail


@app.get('/api/nations/{nid}')
def nation_detail(nid: int):
    src, _ = ready()
    return _found(details.nation(source.tables, basket.file(), src, nid))


@app.get('/api/adboards/{name}')
def adboard_detail(name: str):
    ready()
    return _found(details.adboard(source.tables, name))


@app.get('/api/formations/{fid}')
def formation_detail(fid: int):
    ready()
    return _found(details.formation(source.tables, basket.file(), fid))


@app.get('/api/stadiums/{sid}')
def stadium_detail(sid: int):
    src, _ = ready()
    return _found(details.stadium(source.tables, basket.file(), src, sid))


@app.get('/api/stadiums/{sid}/sideline')
def stadium_sideline(sid: int):
    """Where the coaches stand and the substitutes sit (null = the stadium has none). Read from the game's files: asked
    only when their tab is opened."""
    src, _ = ready()
    if sid not in src.stadiums:
        raise ApiError(404, 'not_found')
    areas = src.stadium_technical_areas(sid)
    return {'technical_areas': [round(v) for area in ('home', 'away') for v in areas[area]] if areas else None,
            'bench_seats': src.stadium_bench_seats(sid)}


@app.get('/api/leagues/{lid}')
def league_detail(lid: int):
    src, _ = ready()
    return _found(details.league(source.tables, basket.file(), src, lid))


KIT_FIELDS = ('jerseycollargeometrytype', 'jerseynamefonttype', 'jerseynamelayouttype', 'jerseybacknamefontcase',
              'jerseybacknameplacementcode', 'numberfonttype', 'numbercolor', 'jerseyfrontnumberplacementcode',
              'shortsnumberfonttype', 'shortsnumbercolor', 'shortsnumberplacementcode')
# the fields a patch's script may change: what the game shows goes (fpx.kitlook)
LOOK_FIELDS = {'jerseycollargeometrytype': 'collar', 'jerseynamefonttype': 'name_font',
               'jerseynamelayouttype': 'name_layout', 'numberfonttype': 'number_font', 'numbercolor': 'number_color',
               'shortsnumberfonttype': 'shorts_number_font', 'shortsnumbercolor': 'shorts_number_color'}


def _font_name(src, path) -> str | None:
    """The family name of a name font file, as the FIFA 14 Studio lists it."""
    data = src.files.read(path) if path else None
    return kitfonts.family_name(data) if data else None


def _number_ink(src, path) -> list[int] | None:
    """The color the digits of a number file show."""
    data = src.files.read(path) if path else None
    return kitfonts.ink_color(data) if data else None


def _number_missing(src, path) -> list[int]:
    """The digits the game does not find in a number file."""
    data = src.files.read(path) if path else None
    return kitfonts.missing_digits(data) if data else []


@app.get('/api/teams/{tid}')
def team_detail(tid: int):
    src, _ = ready()
    out = _found(details.team(source.tables, basket.file(), src, tid))
    crest = src.crest_path(tid)
    return {**out, 'crest_where': src.files.where(crest) if crest else None, 'crowd': _crowd_info(src, tid),
            'chant_preview': chant_preview.decoder() is not None}


@app.get('/api/teams/{tid}/kits')
def team_kits(tid: int):
    """The team's kits, read from the game's files (their fonts and colors): only the Kits tab asks for them."""
    src, _ = ready()
    if tid not in src.teams:
        raise ApiError(404, 'not_found')
    kit_rows = src.current_kits(tid)
    kits = []
    for kit_type, path in src.kit_paths(tid).items():
        krow = kit_rows.get(kit_type) or {}
        look = kitlook.look(src, tid, kit_type, krow)  # the name and numbers the game shows (a patch's script counts)
        kits.append({'type': kit_type, 'role': fifa14.KIT_ROLES.get(kit_type), 'source_path': path,
                     'where': src.files.where(path),
                     'name_color': look.get('name_color'),
                     'fields': {k: look.get(LOOK_FIELDS.get(k), krow.get(k)) for k in KIT_FIELDS if k in krow},
                     # what the numbers mean on screen: the name font's family name and the color the digits show
                     'name_font_name': _font_name(src, look.get('name_path')),
                     'number_rgb': _number_ink(src, look.get('number_path')),
                     'shorts_number_rgb': _number_ink(src, look.get('shorts_number_path')),
                     'number_missing': _number_missing(src, look.get('number_path')),
                     'shorts_number_missing': _number_missing(src, look.get('shorts_number_path'))})
    return kits


@app.get('/api/teams/{tid}/chants/{chant_id}/audio')
def chant_audio(tid: int, chant_id: str):
    src, idx = ready()
    chant = src.team_chants(tid).get(chant_id) if tid in idx.teams else None
    if chant is None:
        raise ApiError(404, 'not_found')
    exe = chant_preview.decoder()
    if not exe:
        raise ApiError(503, 'chant_decoder_missing')
    try:
        wav = chant_preview.wav_file(exe, src.files, chant)
    except chant_preview.PreviewError as error:
        raise ApiError(422, 'chant_preview_failed', str(error))
    except OSError as error:
        log.warning('Cannot prepare chant %s: %s', chant.id, error)
        raise ApiError(422, 'chant_preview_failed', type(error).__name__)
    return FileResponse(wav, media_type='audio/wav')


@app.get('/api/players/{pid}')
def player_detail(pid: int):
    src, _ = ready()
    out = _found(details.player(source.tables, basket.file(), pid))
    photo = src.photo_path(pid)
    return {**out, 'face_files': [{'path': p, 'kind': k, 'where': src.files.where(p)}
                                  for p, k in (src.face_paths(pid) or {}).items()],
            'photo_where': src.files.where(photo) if photo else None}


# ---- pictures -----------------------------------------------------------------------------------------------------

class PictureCache:
    """Last PNGs served (decoding a DDS or a kit takes a while; lists ask the same pictures again and again)."""

    def __init__(self, limit=600):
        self.items: OrderedDict = OrderedDict()
        self.limit = limit
        self.lock = Lock()

    def get(self, key, make):
        with self.lock:
            if key in self.items:
                self.items.move_to_end(key)
                return self.items[key]
        data = make()
        with self.lock:
            self.items[key] = data
            while len(self.items) > self.limit:
                self.items.popitem(last=False)
        return data


pictures = PictureCache()
IMAGE_HEADERS = {'Cache-Control': 'private, max-age=86400'}  # URLs carry the source token (?v=)


def _png(key, make):
    src, _ = ready()
    try:
        data = pictures.get((source.token, *key), make)
    except images.UNREADABLE as e:
        raise ApiError(422, 'unreadable_file', str(e))
    if data is None:
        raise ApiError(404, 'not_found')
    return Response(data, media_type='image/png', headers=IMAGE_HEADERS)


def _dds(path, size=None, no_background=False):
    def make():
        src = source.src
        if not path:
            return None
        data = src.files.read(path)
        if data is None:
            return None
        img = images.decode_dds(data)
        if no_background:
            img = images.remove_background(img)
        if size:
            img = images.thumbnail(img, size)
        return images.png(img)
    return make


def _size(size: Optional[int]) -> Optional[int]:
    return min(max(size, 16), 1024) if size else None


@app.get('/api/image/crest/{tid}')
def crest_image(tid: int, size: Optional[int] = None, nobg: bool = False):
    src, _ = ready()
    return _png(('crest', tid, _size(size), nobg), _dds(src.crest_path(tid), _size(size), nobg))


@app.get('/api/image/photo/{pid}')
def photo_image(pid: int, size: Optional[int] = None):
    src, _ = ready()
    return _png(('photo', pid, _size(size)), _dds(src.photo_path(pid), _size(size)))


@app.get('/api/image/league/{lid}/{kind}')
def league_image(lid: int, kind: str, size: Optional[int] = None):
    src, _ = ready()
    return _png(('league', lid, kind, _size(size)), _dds(src.league_image_paths(lid).get(kind), _size(size)))


@app.get('/api/image/flag/{nid}')
def flag_image(nid: int, size: Optional[int] = None):
    src, _ = ready()
    return _png(('flag', nid, _size(size)), _dds(src.flag_path(nid), _size(size)))


@app.get('/api/image/adboard/{name}')
def adboard_image(name: str, size: Optional[int] = None):
    """A board file's picture (512x1024 in the game: 16 bands), or `size` pixels wide."""
    src, _ = ready()
    found = src.all_adboards.get(name)
    s = _size(size)

    def make():
        if not found:
            return None
        data = src.files.read(found['path'])
        textures = rx3.textures(data) if data else []
        if not textures:
            return None
        img = rx3.to_image(data, textures[0])
        if s:
            img = img.resize((s, round(s * img.height / img.width)))
        return images.png(img)
    return _png(('adboard', name, s), make)


@app.get('/api/image/dressing/{sid}/{name}')
def dressing_image(sid: int, name: str, size: Optional[int] = None):
    """A stadium dressing file's picture (1024x512 in the game), or `size` pixels wide."""
    src, _ = ready()
    found = next((b for b in src.stadium_dressings(sid) if views.asset_name(b) == name), None)
    s = _size(size)

    def make():
        if not found:
            return None
        data = src.files.read(found['path'])
        textures = rx3.textures(data) if data else []
        if not textures:
            return None
        img = rx3.to_image(data, textures[0])
        if s:
            img = img.resize((s, round(s * img.height / img.width)))
        return images.png(img)
    return _png(('dressing', sid, name, s), make)


@app.get('/api/image/equipment/{kind}/{code}')
def equipment_image(kind: str, code: int, size: Optional[int] = None):
    """A boot, glove or ball drawn from its mesh and colour texture (boots: design 0, else the first one)."""
    one = views.EQUIPMENT_KIND.get(kind)
    src, idx = ready()
    if one is None or code not in idx.equipment[kind]:
        raise ApiError(404, 'not_found')
    width = _size(size) or 512
    if one in looks.KINDS:
        return _png(('equipment', kind, code, width),
                    lambda: _look_image(src, one, code, idx.font_files.get(kind, {}).get(code)))

    def make():
        mesh_path = equipment.mesh_path(one, code)
        texture_path = equipment.texture_file(src.files, one, code)
        mesh_stamp = src.files.stamp(mesh_path)
        texture_stamp = src.files.stamp(texture_path) if texture_path else None
        if mesh_stamp is None or texture_stamp is None:
            return None

        def draw():
            mesh, texture = src.files.read(mesh_path), src.files.read(texture_path)
            if mesh is None or texture is None:
                return None
            try:
                return images.png(equipment.thumbnail(one, mesh, texture, width))
            except Exception:  # noqa: BLE001 - a file it cannot draw: the screen shows its placeholder
                log.warning('cannot draw %s %s', one, code, exc_info=True)
                return None
        return _drawn_on_disk(f'{one}|{code}|{width}|{mesh_stamp}|{texture_stamp}', draw)
    return _png(('equipment', kind, code, width), make)


def _look_image(src, one: str, code: int, files: list[str] | None = None) -> bytes | None:
    """A generic eyes, hair or beard (on the model head) or a kit font, drawn from its files (saved on disk: a head
    takes seconds)."""
    if files is None:
        files = looks.code_files(one, code, looks.listing(src, one))
    stamps = '|'.join(f'{p}:{src.files.stamp(p)}' for p in files)

    def draw():
        try:
            return images.png(looks.thumbnail(src, one, code, files))
        except Exception:  # noqa: BLE001 - a file it cannot draw: the screen shows its placeholder
            log.warning('cannot draw %s %s', one, code, exc_info=True)
            return None
    return _drawn_on_disk(f'{one}|{code}|{stamps}', draw)


@app.get('/api/equipment/{kind}/{code}/sample.png')
def font_sample(kind: str, code: int, color: int = 0, text: str = ''):
    """The ten digits of a number font in one color, or a text set in a name font."""
    src, idx = ready()
    files = idx.font_files.get(kind, {}).get(code)
    if not files:
        raise ApiError(404, 'not_found')
    path = looks.number_color_files(files).get(color) if kind == 'number_fonts' else files[0]
    sample = text.strip()[:40] or 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'

    def make():
        data = src.files.read(path) if path else None
        if data is None:
            return None
        image = looks.digits_sample(data) if kind == 'number_fonts' else looks.name_sample(data, sample)
        return images.png(image) if image is not None else None

    return _png(('font-sample', kind, code, color, sample), make)


EQUIPMENT_DRAWING = 1  # raise when the drawing changes: the pictures saved on disk are drawn again
DRAWN_DIR = os.path.join(settings.DATA_DIR, 'cache', 'equipment')


def _drawn_on_disk(mark: str, draw) -> bytes | None:
    """A boot, glove or ball picture saved on disk (drawing one from its mesh takes seconds), found again by `mark`:
    what it is plus the stamps of its files (GameFiles.stamp: a file that changes gives a new mark, without reading
    it). A file that cannot be drawn is remembered too (an empty file)."""
    digest = hashlib.sha1(f'{EQUIPMENT_DRAWING}|{mark}'.encode()).hexdigest()
    path = os.path.join(DRAWN_DIR, digest[:2], digest + '.png')
    try:
        with open(path, 'rb') as f:
            data = f.read()
        return data or None
    except OSError:
        pass
    data = draw()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f'{path}.{os.getpid()}.{get_ident()}.tmp'
        with open(tmp, 'wb') as f:
            f.write(data or b'')
        os.replace(tmp, path)
    except OSError:
        log.warning('cannot save the picture %s', path, exc_info=True)
    return data


@app.get('/api/image/stadium/{sid}/{variant}')
def stadium_image(sid: int, variant: int, size: Optional[int] = None):
    src, _ = ready()
    path = (src.stadium_pictures(sid, 'large') or src.stadium_pictures(sid, 'small')).get(variant)
    s = _size(size)

    def make():
        if not path:
            return None
        data = src.files.read(path)
        if data is None:
            return None
        img = images.apt_picture(data)
        return images.png(images.thumbnail(img, s) if s else img)
    return _png(('stadium', sid, variant, s), make)


def _crowd_textures(src, tid: int, key: str) -> list:
    path = src.crowd_paths(tid).get(key)
    data = src.files.read(path) if path else None
    if data is None:
        return []
    try:
        return images.crowd_textures(data)
    except images.UNREADABLE:
        return []


def _crowd_info(src, tid: int) -> dict:
    """The team's crowd files: how many flag pictures and whether it has a banner (and where each file is)."""
    paths = src.crowd_paths(tid)
    return {'flags': len(_crowd_textures(src, tid, 'flags')),
            'banner': bool(_crowd_textures(src, tid, 'banner')),
            'flags_where': src.files.where(paths['flags']) if 'flags' in paths else None,
            'banner_where': src.files.where(paths['banner']) if 'banner' in paths else None,
            'flags_path': paths.get('flags'), 'banner_path': paths.get('banner')}


@app.get('/api/image/crowd/{tid}/{part}')
def crowd_image(tid: int, part: str, size: Optional[int] = None):
    """One of the team's crowd pictures: 'flag0'-'flag3' or 'banner'."""
    src, _ = ready()
    s = _size(size)
    if part == 'banner':
        key, index = 'banner', 0
    elif part.startswith('flag') and part[4:].isdigit():
        key, index = 'flags', int(part[4:])
    else:
        raise ApiError(404, 'not_found')

    def make():
        pics = _crowd_textures(src, tid, key)
        if index >= len(pics):
            return None
        return images.png(images.thumbnail(pics[index], s) if s else pics[index])
    return _png(('crowd', tid, part, s), make)


@app.get('/api/image/kit/{tid}/{kit_type}/{part}')
def kit_image(tid: int, kit_type: int, part: str, size: Optional[int] = None):
    src, _ = ready()
    if part not in images.KIT_TEXTURES:
        raise ApiError(404, 'not_found')
    path = src.kit_paths(tid).get(kit_type)
    s = _size(size)

    def make():
        if not path:
            return None
        data = src.files.read(path)
        img = images.kit_textures(data)[part]
        return images.png(images.thumbnail(img, s) if s else img)
    return _png(('kit', tid, kit_type, part, s), make)


# ---- 3D preview: a player of the game wearing a kit (game meshes as GLB, textures as PNG) -------------------------

PREVIEW_HEADERS = {'Cache-Control': 'private, max-age=3600'}  # URLs carry the source token (?v=)


def _preview(make, media_type: str):
    ready()
    try:
        data = make()
    except (preview.PreviewError, *images.UNREADABLE) as e:
        raise ApiError(404, 'not_found', str(e))
    return Response(data, media_type=media_type, headers=PREVIEW_HEADERS)


@app.get('/api/preview/look/{pid}')
def preview_look(pid: int):
    """How the preview dresses a player (his head, face, hair, skin, boots, height); an unknown id = the model. A
    player whose real face files exist shows them even when his row asks for a generic head (headclasscode 1): they
    are what the package takes."""
    src, _ = ready()
    row = src.players.get(pid)
    if row and src.has_face(pid):
        row = {**row, 'headclasscode': 0}
    out = preview.look(src.files, pid if row else None, row)
    out['generic_in_game'] = bool(row) and src.players[pid].get('headclasscode') != 0 and out['real']
    return out


@app.get('/api/preview/mesh/{part}/{code}.glb')
def preview_mesh(part: str, code: int, collar: int = 0, real: bool = False):
    src, _ = ready()
    return _preview(lambda: preview.mesh_glb(src.files, part, code, collar, real), 'model/gltf-binary')


@app.get('/api/preview/texture/{name}/{code}.png')
def preview_texture(name: str, code: int, real: bool = False):
    src, _ = ready()
    return _preview(lambda: preview.texture_png(src.files, name, code, real), 'image/png')


@app.get('/api/preview/face/{key}.png')
def preview_face(key: str):
    src, _ = ready()
    return _preview(lambda: preview.face_png(src.files, key), 'image/png')


@app.get('/api/preview/kit-print/{tid}/{kind}.png')
def preview_kit_print(tid: int, kind: int, part: str = 'jersey', number: Optional[int] = None,
                      name: Optional[str] = None):
    """What the game draws over the kit's jersey or shorts texture (crest, name, numbers): a transparent picture with
    the same UVs, with the name and number of the player who wears it."""
    src, _ = ready()
    if part not in images.KIT_TEXTURES:
        raise ApiError(404, 'not_found')
    path = src.kit_paths(tid).get(kind)
    values = kitlook.look(src, tid, kind)
    size = (1024, 1024) if part == 'jersey' else (1024, 512)

    def make():
        if not path:
            raise preview.PreviewError(f'team {tid} kit {kind}')
        img = kitprint.decal(src.files, src.files.read(path), part, size, values, number=number, name=name)
        return images.png(img)
    key = (source.token, 'kit-print', tid, kind, part, number, name)
    return _preview(lambda: pictures.get(key, make), 'image/png')


class StadiumCache:
    """The last stadiums built (a big one takes seconds and tens of MB; the page asks for it once per time of day)."""

    def __init__(self, limit=4):
        self.items: OrderedDict = OrderedDict()
        self.limit = limit
        self.lock = Lock()
        self.building = Lock()  # one at a time: two big stadiums at once would only double the wait

    def get(self, key, make):
        with self.lock:
            if key in self.items:
                self.items.move_to_end(key)
                return self.items[key]
        with self.building:
            with self.lock:
                if key in self.items:
                    return self.items[key]
            data = make()
            with self.lock:
                self.items[key] = data
                while len(self.items) > self.limit:
                    self.items.popitem(last=False)
        return data


stadium_models = StadiumCache()


@app.get('/api/preview/stadium/{sid}.glb')
def preview_stadium(sid: int, tod: int = 1):
    """The stadium in 3D (stadium3d.glb); tod 1 = day textures, 3 = night."""
    src, _ = ready()
    if tod not in stadium3d.TIMES:
        raise ApiError(404, 'not_found')
    try:
        data = stadium_models.get((source.token, sid, tod), lambda: stadium3d.glb(src.files, sid, tod))
    except stadium3d.StadiumError as e:
        raise ApiError(404, 'not_found', str(e))
    return Response(data, media_type='model/gltf-binary', headers=PREVIEW_HEADERS)


# ---- basket -------------------------------------------------------------------------------------------------------

class BasketOp(BaseModel):
    op: str
    args: dict[str, Any] = {}


BASKET_OPS = {'tree', 'tree_many', 'add_equipment', 'remove_equipment', 'add_adboard', 'remove_adboard', 'add_stadium', 'remove_stadium', 'add_formation', 'remove_formation', 'add_nation', 'remove_nation', 'add_league', 'remove_league', 'add_team', 'remove_team', 'set_team', 'pick', 'add_players',
              'remove_players', 'clear', 'set_form'}


@app.post('/api/basket')
def basket_op(body: BasketOp):
    if body.op not in BASKET_OPS:
        raise ApiError(400, 'bad_request', body.op)
    src = source.src if source.state == 'ready' else None
    try:
        basket.apply(body.op, src, body.args)
    except (TypeError, ValueError) as e:
        raise ApiError(400, 'bad_request', str(e))
    return basket_counts()


@app.get('/api/basket')
def basket_view():
    """The basket with names (items the loaded game does not have are listed as missing): one query."""
    return queries.basket_view(source.tables if source.state == 'ready' else None, basket.file())


@app.get('/api/tree')
def tree_view(key: str = 'root', inside: bool = False):
    """One node of the selection tree and the nodes right inside it (inside: also how many leagues, teams and
    players of it go)."""
    ready()
    try:
        return queries.tree_view(source.tables, basket.file(), key, inside)
    except ValueError:
        raise ApiError(400, 'bad_request', key)


# ---- saved selections ---------------------------------------------------------------------------------------------

class SelectionBody(BaseModel):
    name: str


MAX_SELECTION_FILE = 32 * 1024 * 1024


def _open_game() -> Optional[str]:
    return game_mark(source.src) if source.state == 'ready' and source.src else None


def _counts_of(data: dict) -> dict:
    """What basket_counts gives for a basket that is not the current one."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, 'basket.sqlite')
        basket_store.create(path, basket_store.rows_of(data))
        return queries.counts(source.tables, path)


@app.get('/api/selections')
def list_selections():
    game = _open_game()
    if game:
        try:
            selections.count_missing(source.path, game, _counts_of)
        except (OSError, sqlite3.Error):  # the list opens without them
            log.exception('counting the saved selections failed')
    return selections.list()


@app.post('/api/selections')
def save_selection(body: SelectionBody):
    try:
        return selections.save(body.name, basket.data, source.path, _open_game(),
                               basket_counts() if source.state == 'ready' else None)
    except ValueError:
        raise ApiError(400, 'name_required')


@app.post('/api/selections/import')
async def import_selection(request: Request):
    """Adds a downloaded selection file (the request body) to the saved ones; the basket stays as it is."""
    content = bytearray()
    async for part in request.stream():
        content += part
        if len(content) > MAX_SELECTION_FILE:
            raise ApiError(400, 'invalid_selection_file')
    try:
        return selections.add_file(bytes(content))
    except ValueError as e:
        raise ApiError(400, 'newer_selection_file' if str(e) == 'version' else 'invalid_selection_file')


@app.get('/api/selections/{sid}/file')
def download_selection(sid: str):
    try:
        data = selections.to_file(sid)
    except KeyError:
        raise ApiError(404, 'not_found')
    name = f'{_slug(data["name"]) or "selection"}.fpxselection.json'
    return Response(json.dumps(data, ensure_ascii=False, indent=1).encode('utf-8'), media_type='application/json',
                    headers={'Content-Disposition': f'attachment; filename="{name}"'})


@app.post('/api/selections/{sid}/load')
def load_selection(sid: str):
    try:
        data = selections.get(sid)
    except KeyError:
        raise ApiError(404, 'not_found')
    basket.replace(data.get('basket') or {})
    made_in, now = data.get('game'), _open_game()
    return {**basket_counts(), 'other_game': bool(made_in and now and made_in != now)}


@app.delete('/api/selections/{sid}')
def delete_selection(sid: str):
    try:
        selections.delete(sid)
    except KeyError:
        raise ApiError(404, 'not_found')
    return {'ok': True}


# ---- export -------------------------------------------------------------------------------------------------------

def _slug(name: str) -> str:
    return re.sub(r'[^A-Za-z0-9._-]+', '-', name or '').strip('-.')[:60]


def _file_name(patch_name: str) -> str:
    slug = _slug(patch_name)
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    return f'{slug + "-" if slug else ""}{stamp}{package.EXTENSION}'


@app.post('/api/export')
def start_export():
    src, _ = ready()
    form = basket.data['form']
    selection = basket.selection()
    if not (selection.nations or selection.leagues or selection.teams or selection.players or selection.stadiums
            or selection.adboards or selection.formations or selection.boots or selection.gloves or selection.balls):
        raise ApiError(400, 'basket_empty')
    if form.get('credits_url') and not package.normalize_link(form['credits_url']):
        raise ApiError(400, 'invalid_link')
    options = package.Options(patch_name=form.get('patch_name', ''), credits=form.get('credits', ''),
                              credits_url=form.get('credits_url', ''),
                              include_originals=bool(form.get('include_originals', True)),
                              include_stadiums=bool(form.get('include_stadiums', True)),
                              include_adboards=bool(form.get('include_adboards', True)),
                              include_equipment=bool(form.get('include_equipment', True)),
                              tool_version=settings.APP_VERSION)
    cfg = settings.load()
    try:
        job = exports.start(src, selection, options, cfg.exports_dir(), _file_name(form.get('patch_name', '')),
                            workers.plan(cfg.export_cores, cfg.export_memory_percent))
    except RuntimeError:
        raise ApiError(409, 'busy')
    return job.as_dict()


@app.post('/api/export/{job_id}/cancel')
def cancel_export(job_id: str):
    """Asks the running export to stop: it stops before the next item or file and writes nothing."""
    job = exports.jobs.get(job_id)
    if job is None:
        raise ApiError(404, 'not_found')
    if job.state == 'running':
        job.cancel.set()
    return job.as_dict()


@app.get('/api/export/{job_id}')
def export_status(job_id: str):
    job = exports.jobs.get(job_id)
    if job is None:
        raise ApiError(404, 'not_found')
    return job.as_dict()


def _exports_dir() -> str:
    return settings.load().exports_dir()


@app.get('/api/exports')
def list_exports():
    folder = _exports_dir()
    if not os.path.isdir(folder):
        return []
    out = []
    for n in os.listdir(folder):
        full = os.path.join(folder, n)
        if n.endswith(package.EXTENSION) and os.path.isfile(full):
            st = os.stat(full)
            out.append({'name': n, 'size': st.st_size,
                        'modified': datetime.datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(
                            timespec='seconds')})
    return sorted(out, key=lambda e: e['modified'], reverse=True)


def _export_path(name: str) -> str:
    name = os.path.basename(name)
    path = os.path.join(_exports_dir(), name)
    if not name.endswith(package.EXTENSION) or not os.path.isfile(path):
        raise ApiError(404, 'not_found')
    return path


@app.get('/api/exports/{name}')
def download_export(name: str):
    path = _export_path(name)
    return FileResponse(path, media_type='application/zip', filename=os.path.basename(path))


@app.delete('/api/exports/{name}')
def delete_export(name: str):
    os.remove(_export_path(name))
    return {'ok': True}


@app.post('/api/exports/open-folder')
def open_exports_folder():
    folder = _exports_dir()
    os.makedirs(folder, exist_ok=True)
    if hasattr(os, 'startfile'):
        os.startfile(folder)  # noqa: S606 - the user's own folder, opened in Explorer
    return {'path': folder}


from . import notification_routes  # noqa: E402,F401 - the notification center (before the interface's catch-all)


# ---- errors and the interface ---------------------------------------------------------------------------------------

@app.exception_handler(ApiError)
def api_error(_: Request, exc: ApiError):
    return JSONResponse(status_code=exc.status_code, content={'detail': exc.detail})


if os.path.isdir(settings.FRONTEND_DIST):
    assets = os.path.join(settings.FRONTEND_DIST, 'assets')
    if os.path.isdir(assets):
        app.mount('/assets', StaticFiles(directory=assets), name='assets')

    @app.get('/{path:path}', include_in_schema=False)
    def spa(path: str):
        full = os.path.normpath(os.path.join(settings.FRONTEND_DIST, path))
        if path and full.startswith(os.path.normpath(settings.FRONTEND_DIST)) and os.path.isfile(full):
            return FileResponse(full)
        if path.startswith('api/'):
            raise ApiError(404, 'not_found')
        return FileResponse(os.path.join(settings.FRONTEND_DIST, 'index.html'), headers={'Cache-Control': 'no-cache'})

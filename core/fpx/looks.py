"""Generic eyes, hair and beards and the kit fonts of the source game: which ones it has, who uses them, their files
and pictures. They go in a package with the players and kits that use them, or on their own.

  eyes        players.eyecolorcode       -> data/sceneassets/heads/eyes_<code>_1_textures.rx3
  hair        players.hairtypecode       -> data/sceneassets/hair/hair_<code>_1_0.rx3 + hair_<code>_1_textures.rx3
                                            (+ data/sceneassets/hairlod/hairlod_<code>_1_0.rx3, the hair seen from afar)
  beard       players.facialhairtypecode -> data/sceneassets/faces/face_0_1_0_<eyebrow>_<sideburns>_<color>_<code>_
                                            <skintype>_<skintone>_textures.rx3: the skin of the generic head with the
                                            beard drawn in, one file per combination
  numberfont  teamkits.numberfonttype / shortsnumberfonttype -> data/sceneassets/kitnumbers/kitnumbers_<font>_<color>.rx3
              (one file per color code, the color painted in)
  namefont    teamkits.jerseynamefonttype -> data/sceneassets/jerseyfonts/font_<font>.ttf
Hair 0 is no hair and beard 0 a face without one: never listed. A code is listed only when the game has its files.

A player with a real face shows his own eyes and hair (files of his face); the generic ones only when the face lacks
them, and the generic beard only on a generic head (player_parts).
"""
import io
import re

from PIL import Image, ImageDraw, ImageFont

from . import images, kitfonts, preview, rx3, rx3mesh

KINDS = ('eyes', 'hair', 'beard', 'numberfont', 'namefont')
PLAYER_KINDS = ('eyes', 'hair', 'beard')
FONT_KINDS = ('numberfont', 'namefont')
COLUMN = {'eyes': 'eyecolorcode', 'hair': 'hairtypecode', 'beard': 'facialhairtypecode'}
FONT_COLUMNS = {'numberfont': ('numberfonttype', 'shortsnumberfonttype'), 'namefont': ('jerseynamefonttype',)}
FOLDER = {'eyes': 'data/sceneassets/heads/', 'hair': 'data/sceneassets/hair/', 'beard': 'data/sceneassets/faces/',
          'numberfont': 'data/sceneassets/kitnumbers/', 'namefont': 'data/sceneassets/jerseyfonts/'}
# the file that lists a code (group 1 = the code)
LISTED = {'eyes': re.compile(r'/eyes_(\d+)_1_textures\.rx3$'), 'hair': re.compile(r'/hair_(\d+)_1_0\.rx3$'),
          'beard': re.compile(r'/face_0_1_0_\d+_\d+_\d+_(\d+)_\d+_\d+_textures\.rx3$'),
          'numberfont': re.compile(r'/kitnumbers_(\d+)_\d+\.rx3$'), 'namefont': re.compile(r'/font_(\d+)\.ttf$')}
# every file of one code ({} = the code)
CODE_FILES = {'eyes': (r'heads/eyes_{}_1_textures\.rx3',),
              'hair': (r'hair/hair_{}_1_0\.rx3', r'hair/hair_{}_1_textures\.rx3', r'hairlod/hairlod_{}_1_0\.rx3'),
              'beard': (r'faces/face_0_1_0_\d+_\d+_\d+_{}_\d+_\d+_textures\.rx3',),
              'numberfont': (r'kitnumbers/kitnumbers_{}_\d+\.rx3',), 'namefont': (r'jerseyfonts/font_{}\.ttf',)}
HAIR_LOD_FOLDER = 'data/sceneassets/hairlod/'
GAME_BEARDS = range(0, 8)  # the beards FIFA 14 itself has: a patch's own codes go above
# a player's own eyes and hair (a real face): when his face has them, the generic ones of his codes do not show
OWN = {'eyes': ('data/sceneassets/heads/eyes_{}_0_textures.rx3',),
       'hair': ('data/sceneassets/hair/hair_{}_0_0.rx3', 'data/sceneassets/hair/hair_{}_0_textures.rx3')}
OWN_HAIR_LOD = 'data/sceneassets/hairlod/hairlod_{}_0_0.rx3'


def _code(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def lowest(kind: str) -> int:
    """The lowest code listed (a font may be 0; eyes, hair and beard 0 are none)."""
    return 0 if kind in FONT_KINDS else 1


def listing(src, kind: str) -> list[str]:
    out = list(src.files.list(FOLDER[kind]))
    if kind == 'hair':
        out += list(src.files.list(HAIR_LOD_FOLDER))
    return out


def code_files(kind: str, code: int, found: list[str]) -> list[str]:
    """Every file of one code in the kind's folders (found = their listing)."""
    own = [re.compile(r'/' + p.format(code) + '$') for p in CODE_FILES[kind]]
    return sorted(p for p in found if any(rx.search(p) for rx in own))


def codes(kind: str, found: list[str]) -> list[int]:
    out = {int(m.group(1)) for p in found if (m := LISTED[kind].search(p))}
    if kind == 'hair':  # a hair without its texture is not one the game can draw
        out = {c for c in out if any(p.endswith(f'/hair_{c}_1_textures.rx3') for p in found)}
    return sorted(c for c in out if c >= lowest(kind))


def game_codes(src, kind: str) -> set[int]:
    """The codes of the kind the source game has files of (read once per loaded game)."""
    cache = src.__dict__.setdefault('_look_codes', {})
    if kind not in cache:
        cache[kind] = set(codes(kind, listing(src, kind)))
    return cache[kind]


def player_parts(src, pid: int, face_paths=None) -> dict[str, int]:
    """{kind: code} of the generic eyes, hair and beard the game shows on a player and has files of: his codes when
    his real face lacks its own eyes or hair (hair: also when it lacks only the hair seen from afar), or all of them
    on a generic head (beard: only the ones the destination game may lack, above GAME_BEARDS). Hair 0 = no hair."""
    return {k: c for k, c in wanted_parts(src, pid, face_paths).items() if c in game_codes(src, k)}


def wanted_parts(src, pid: int, face_paths=None) -> dict[str, int]:
    """player_parts, whether the game has the files or not."""
    row = src.players.get(pid) or {}
    paths = {p.lower() for p in ((src.face_paths(pid) or {}) if face_paths is None else face_paths)}
    out = {}
    eyes = _code(row.get('eyecolorcode'))
    if eyes and eyes > 0 and not all(p.format(pid) in paths for p in OWN['eyes']):
        out['eyes'] = eyes
    hair = _code(row.get('hairtypecode'))
    if hair and hair > 0 and not (all(p.format(pid) in paths for p in OWN['hair'])
                                  and OWN_HAIR_LOD.format(pid) in paths):
        out['hair'] = hair
    beard = _code(row.get('facialhairtypecode'))
    if not paths and beard is not None and beard not in GAME_BEARDS:
        out['beard'] = beard
    return out


def team_fonts(src, tid: int) -> dict[str, set[int]]:
    """{kind: font ids} the team's kits name in the database."""
    out: dict[str, set[int]] = {k: set() for k in FONT_KINDS}
    for row in src.current_kits(tid).values():
        for kind, columns in FONT_COLUMNS.items():
            for column in columns:
                if (font := _code(row.get(column))) is not None and font >= 0:
                    out[kind].add(font)
    return out


def items(src, kind: str) -> dict[int, dict]:
    """The kind's codes the game has files of: {code: {code, name, files, wearers}}. wearers: how many players use it
    (fonts: how many kits)."""
    found = listing(src, kind)
    wearers: dict[int, int] = {}
    if kind in PLAYER_KINDS:
        for r in src.players.values():
            if (c := _code(r.get(COLUMN[kind]))) is not None:
                wearers[c] = wearers.get(c, 0) + 1
    else:
        for r in src.rows('teamkits'):
            for c in {_code(r.get(column)) for column in FONT_COLUMNS[kind]} - {None}:
                wearers[c] = wearers.get(c, 0) + 1
    by_code: dict[int, list[str]] = {}
    for c in codes(kind, found):
        by_code[c] = []
    rx = [re.compile(r'/' + p.replace('{}', r'(\d+)') + '$') for p in CODE_FILES[kind]]
    for p in found:
        for r in rx:
            if (m := r.search(p)) and int(m.group(1)) in by_code:
                by_code[int(m.group(1))].append(p)
                break
    return {c: {'code': c, 'name': None, 'files': sorted(files), 'wearers': wearers.get(c, 0)}
            for c, files in by_code.items()}


def number_color_files(files: list[str]) -> dict[int, str]:
    """The RX3 file for each color code of a number font."""
    return {int(m.group(1)): p for p in files if (m := re.search(r'_(\d+)\.rx3$', p))}


# ---------------------------------------------------------------- pictures

FRAME = (-15.0, 150.5, 15.0, 186.5)  # cm (x0, y0, x1, y1) around the head in the reference pose
LIGHT = (0.35, 0.45, 0.82)  # towards the viewer, from the upper left
SIZE = 128
BEARD_COLOR = 1  # the beard color its picture is drawn in: a dark one
DARK, LIGHT_BG = (38, 42, 48, 255), (226, 229, 233, 255)  # behind the digits: the one they stand out from
MISSING_TEXTURE = Image.new('RGBA', (32, 32))
MISSING_TEXTURE.putdata([(40, 90, 220, 255) if ((x // 4) + (y // 4)) % 2 else (40, 200, 70, 255)
                         for y in range(32) for x in range(32)])


class ThumbError(LookupError):
    pass


def _texture(d: bytes, index: int) -> Image.Image:
    d = rx3.unpack(d)
    return rx3.to_image(d, rx3.textures(d)[index]).convert('RGBA')


def _shade(n) -> float:
    ln = (n[0] ** 2 + n[1] ** 2 + n[2] ** 2) ** 0.5 or 1
    return 0.45 + 0.65 * max(0.0, (n[0] * LIGHT[0] + n[1] * LIGHT[1] + n[2] * LIGHT[2]) / ln)


def _draw(out, zbuf, size, mesh, tex, alpha=None, uv_alpha='t0', tint=(1.0, 1.0, 1.0)):
    """Rasterizes mesh (orthographic, front) with z-buffer, per-vertex light and optional alpha test (alpha =
    (grey image, threshold) sampled with the uv_alpha set)."""
    x0, y0, x1, y1 = FRAME
    sx, sy = size / (x1 - x0), size / (y1 - y0)
    a = mesh['attrs']
    pts = [((p[0] - x0) * sx, (y1 - p[1]) * sy, p[2]) for p in a['p0']]
    uv, uva = a['t0'], a.get(uv_alpha, a['t0'])
    light = [_shade(n) for n in a['n0']] if 'n0' in a else [1.0] * len(pts)
    px, (tw, th) = tex.load(), tex.size
    if alpha:
        apx, (aw, ah), cut = alpha[0].load(), alpha[0].size, alpha[1]
    idx = mesh['indices']
    for t in range(0, len(idx) - 2, 3):
        i0, i1, i2 = idx[t:t + 3]
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = pts[i0], pts[i1], pts[i2]
        area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if area == 0:
            continue
        inv = 1.0 / area
        for y in range(max(0, int(min(ay, by, cy))), min(size - 1, int(max(ay, by, cy))) + 1):
            fy = y + 0.5
            for x in range(max(0, int(min(ax, bx, cx))), min(size - 1, int(max(ax, bx, cx))) + 1):
                fx = x + 0.5
                w0 = ((bx - fx) * (cy - fy) - (cx - fx) * (by - fy)) * inv
                w1 = ((cx - fx) * (ay - fy) - (ax - fx) * (cy - fy)) * inv
                w2 = 1 - w0 - w1
                if w0 < 0 or w1 < 0 or w2 < 0:
                    continue
                z = w0 * az + w1 * bz + w2 * cz
                k = y * size + x
                if z <= zbuf[k]:
                    continue
                if alpha:
                    u = w0 * uva[i0][0] + w1 * uva[i1][0] + w2 * uva[i2][0]
                    v = w0 * uva[i0][1] + w1 * uva[i1][1] + w2 * uva[i2][1]
                    if apx[int(u % 1 * aw), int(v % 1 * ah)] < cut:
                        continue
                u = w0 * uv[i0][0] + w1 * uv[i1][0] + w2 * uv[i2][0]
                v = w0 * uv[i0][1] + w1 * uv[i1][1] + w2 * uv[i2][1]
                c = px[int(u % 1 * tw), int(v % 1 * th)]
                s = w0 * light[i0] + w1 * light[i1] + w2 * light[i2]
                zbuf[k] = z
                out[x, y] = (min(255, int(c[0] * s * tint[0])), min(255, int(c[1] * s * tint[1])),
                             min(255, int(c[2] * s * tint[2])), 255)


def head(files: dict, size: int = SIZE, hair_rgb=None) -> Image.Image:
    """A head seen from the front: its face texture, eyes and hair (cap + strands, alpha tested). files: {kind: RX3
    bytes} ('head', 'face', 'eyes', 'hair', 'hair_textures')."""
    img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    out, zbuf = img.load(), [-1e9] * (size * size)
    face = _texture(files['face'], 0)
    eyes = _texture(files['eyes'], 0) if files.get('eyes') else MISSING_TEXTURE
    for m in rx3mesh.meshes(rx3.unpack(files['head'])):
        _draw(out, zbuf, size, m, eyes if 'eyes' in m['name'] else face)
    if files.get('hair') and files.get('hair_textures'):
        coeff, cm = _texture(files['hair_textures'], 0), _texture(files['hair_textures'], 1)
        cap_alpha, strands_alpha = coeff.getchannel('R'), coeff.getchannel('B')
        # a generic hair is grey: the game tints it with the hair color
        tint = tuple(min(2.0, c / 255 * 1.8) for c in hair_rgb) if hair_rgb else (0.9,) * 3
        for m in rx3mesh.meshes(rx3.unpack(files['hair'])):
            alpha = cap_alpha if 'alphaA' in m['name'] else strands_alpha
            _draw(out, zbuf, size, m, cm, (alpha, 110), 't1', tint)
    return img


def _face_texture(files, codes_: dict) -> bytes:
    """The generic face texture file of these codes (a combination the game lacks: the plain face of the tone)."""
    key = preview.face_key({**preview.MODEL_LOOK, **codes_})
    for k in (key, '_'.join(['0'] * 5 + [key.split('_')[-1]]), '0_0_0_0_0_4'):
        data = files.read(preview.ASSETS + preview.GENERIC_FACE.format(k))
        if data is not None:
            return data
    raise ThumbError('no generic face')


def _model_head(files, hair: int | None = None, beard: int | None = None) -> Image.Image:
    """The model head wearing a hair or a beard of the game."""
    a, look = preview.ASSETS, preview.MODEL_LOOK
    codes_ = {'facialhairtypecode': beard, 'facialhaircolorcode': BEARD_COLOR} if beard is not None else {}
    data = {'head': files.read(a + preview.MESHES['head'].format(code=look['headtypecode'], cls=1)),
            'face': _face_texture(files, codes_),
            'eyes': files.read(a + preview.TEXTURES['eyes'][0].format(code=1, cls=1))}
    color = look['haircolorcode']
    if hair is not None:
        data['hair'] = files.read(a + preview.MESHES['hair'].format(code=hair, cls=1))
        data['hair_textures'] = files.read(a + preview.TEXTURES['hair'][0].format(code=hair, cls=1))
    if data['head'] is None:
        raise ThumbError('no model head')
    rgb = preview.HAIR_COLORS[color]
    return head({k: v for k, v in data.items() if v is not None}, SIZE,
                hair_rgb=((rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255))


def eyes_picture(texture: bytes, width: int = SIZE) -> Image.Image:
    """The picture of an eye: the middle of its texture (the iris), enlarged."""
    d = rx3.unpack(texture)
    img = rx3.to_image(d, rx3.textures(d)[0]).convert('RGB')
    w, h = img.size
    side = max(8, min(w, h) * 3 // 8)
    box = ((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2)
    return img.crop(box).resize((width, width), Image.LANCZOS).convert('RGBA')


def _luma(color) -> float:
    return 0.2126 * color[0] + 0.7152 * color[1] + 0.0722 * color[2]


def _behind(color) -> tuple[int, int, int, int]:
    """The background the digits stand out from."""
    return LIGHT_BG if color is not None and _luma(color) < 110 else DARK


def digits_sample(data: bytes, size: int = 96) -> Image.Image | None:
    """The ten digits in their game's order, with an empty place for missing digits."""
    glyphs = kitfonts.digits(data)
    if not glyphs:
        return None
    img = Image.new('RGBA', (size * 10, size + 16), _behind(kitfonts.ink_color(data)))
    for i, glyph in enumerate(glyphs):
        if glyph is not None:
            img.alpha_composite(glyph.resize((size, size), Image.LANCZOS), (i * size, 8))
    return img


def name_sample(data: bytes, text: str, size: int = 72) -> Image.Image | None:
    """A text in the game's name font, white on dark."""
    try:
        font = ImageFont.truetype(io.BytesIO(data), size)
        left, top, right, bottom = font.getbbox(text)
        sample = Image.new('RGBA', (max(1, right - left) + 32, max(1, bottom - top) + 32), DARK)
        ImageDraw.Draw(sample).text((16 - left, 16 - top), text, font=font, fill=(255, 255, 255, 255))
        return sample
    except Exception:  # noqa: BLE001 - any broken font file
        return None


def font_picture(kind: str, data: bytes, width: int = 256) -> Image.Image | None:
    """A number font: 1 and 0 of the file; a name font: the first letters."""
    if kind == 'numberfont':
        glyphs = kitfonts.digits(data)
        if not glyphs or not any(glyphs[:2]):
            return None
        half = width // 2
        img = Image.new('RGBA', (width, half), _behind(kitfonts.ink_color(data)))
        for i, digit in enumerate((1, 0)):
            if glyphs[digit] is not None:
                img.alpha_composite(glyphs[digit].resize((half, half), Image.LANCZOS), (i * half, 0))
        return img
    sample = name_sample(data, 'ABC', width)
    if sample is None:
        return None
    img = Image.new('RGBA', (width, width // 2), DARK)
    sample.thumbnail(img.size, Image.LANCZOS)
    img.alpha_composite(sample, ((width - sample.width) // 2, (img.height - sample.height) // 2))
    return img


def thumbnail(src, kind: str, code: int, files: list[str]) -> Image.Image:
    """The item's picture (files = its game paths); raises ThumbError or one of images.UNREADABLE when there is
    none."""
    if kind == 'eyes':
        data = src.files.read(files[0]) if files else None
        if data is None:
            raise ThumbError(f'eyes {code}')
        return eyes_picture(data)
    if kind == 'hair':
        return _model_head(src.files, hair=code)
    if kind == 'beard':
        return _model_head(src.files, beard=code)
    path = (files[0] if kind == 'namefont' else
            next((p for p in files if p.endswith(f'_{code}_1.rx3')), files[0] if files else None))
    data = src.files.read(path) if path else None
    img = font_picture(kind, data) if data is not None else None
    if img is None:
        raise ThumbError(f'{kind} {code}')
    return img


UNREADABLE = (*images.UNREADABLE, ThumbError)

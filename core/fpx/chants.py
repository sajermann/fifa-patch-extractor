"""Team-specific recordings in the FIFA 14 Harmony sound banks."""
import logging
from dataclasses import dataclass, field
from pathlib import PureWindowsPath
from xml.etree import ElementTree

from .gamefs import GameFiles

log = logging.getLogger(__name__)
EVENTS = 'audiodata/chants/crowdevent/chants_events.xml'
BANKS = 'audiodata/chants/'


class ChantError(ValueError):
    """A malformed or unsupported chant bank or stream."""


@dataclass(frozen=True)
class ChantUse:
    group: str
    group_key: int
    parameter_key: int
    event_ids: tuple[int, ...]
    dataset_id: int
    row: int


@dataclass
class Chant:
    id: str
    name: str | None
    sample_id: int
    source_path: str
    offset: int
    uses: list[ChantUse] = field(default_factory=list)


def _int(data: bytes, pos: int, width: int = 4, *, signed: bool = False) -> int:
    if pos < 0 or pos + width > len(data):
        raise ChantError('value outside bank index')
    return int.from_bytes(data[pos:pos + width], 'little', signed=signed)


def _series(data: bytes, pos: int, width: int, count: int) -> list[int]:
    if width not in (1, 2, 4, 8) or pos + width * count > len(data):
        raise ChantError('invalid bank table')
    return [_int(data, pos + i * width, width) for i in range(count)]


def _datasets(data: bytes):
    if data[:4] != b'SBle':
        raise ChantError('expected a little-endian Harmony bank')
    table = _int(data, 0x18)
    for i in range(_int(data, 0x0a, 2)):
        pos = _int(data, table + i * 8)
        if data[pos:pos + 4] != b'TESD':
            raise ChantError('missing Harmony data set')
        yield pos


def _field(data: bytes, dataset: int, tag: bytes) -> list[int] | None:
    count = _int(data, dataset + 0x38)
    start = dataset + _int(data, dataset + 0x40, 2)
    for i in range(_int(data, dataset + 0x3c, 2)):
        pos = start + i * 0x18
        if data[pos:pos + 4] != tag:
            continue
        mode = _int(data, pos + 5, 1)
        base = _int(data, pos + 8, 8)
        if mode == 0:
            return [base] * count
        if mode == 1:
            step = _int(data, pos + 6, 2, signed=True)
            return [base + step * i for i in range(count)]
        table = _int(data, pos + 0x10)
        if mode == 2:
            shift, width = data[pos + 6:pos + 8]
            return [base + (delta << shift) for delta in _series(data, table, width, count)]
        if mode == 4:
            return _series(data, table, 8, count)
        raise ChantError(f'unsupported bank field mode {mode}')
    return None


def _team_rows(data: bytes, dataset: int, parameter_key: int):
    """The one-parameter selection tables: a team id and an interval of sample rows."""
    if _int(data, dataset + 0x3e, 2) != 1:
        return
    param = dataset + _int(data, dataset + 0x44, 2)
    if _int(data, param) != parameter_key:
        return
    count = _int(data, param + 4, 3)
    width = _int(data, param + 7, 1)
    base = _int(data, param + 8)
    ids = [base + value for value in _series(data, _int(data, param + 0x10), width, count)] if width else [base]
    total = _int(data, dataset + 0x38)
    table = _int(data, dataset + _int(data, dataset + 0x42, 2))
    if table:
        width = 1 if total <= 0xff else 2 if total <= 0xffff else 4
        limits = _series(data, table, width, len(ids) + 1)
        if limits[0] != 0 or limits[-1] != total or limits != sorted(limits):
            raise ChantError('invalid team selection intervals')
    elif len(ids) == total:
        limits = range(total + 1)  # one row per team, with no explicit interval table
    elif len(ids) == 1:
        limits = (0, total)
    else:
        raise ChantError('missing team selection intervals')
    for i, team_id in enumerate(ids):
        yield team_id, range(limits[i], limits[i + 1])


def _groups(files: GameFiles) -> dict:
    """Group/parameter keys and the events that can use them, from the active XML."""
    data = files.read(EVENTS)
    if not data:
        return {}
    groups = {}
    for event in ElementTree.fromstring(data).iter('GraffitiEvent'):
        for bank in event.findall('GraffitiBank'):
            params = bank.findall('SelectionParm')
            if len(params) != 1 or params[0].get('Name') != 'sfx_team_id':
                continue
            key = int(bank.attrib['SampleGroupKey'], 0), int(params[0].attrib['SampleParameterKey'], 0)
            _, events = groups.setdefault(key, (bank.attrib['SampleGroupName'], set()))
            events.add(int(event.attrib['EventId']))
    return groups


def _names(files: GameFiles, path: str) -> dict[int, list[str | None]]:
    """Optional original filenames, indexed by data set id and row."""
    try:
        data = files.read(f'{path}_debug')
        if not data:
            return {}
        base = _int(data, 0x20)
        names = {}
        for dataset in _datasets(data):
            try:
                refs = _field(data, dataset, b'CRS.')
            except ChantError:
                continue
            if refs is None:
                continue
            rows = []
            for ref in refs:
                start = base + ref
                end = data.find(b'\0', start)
                name = PureWindowsPath(data[start:end].decode('utf-8', 'replace')).stem if end > start else None
                rows.append(name)
            names[_int(data, dataset + 8)] = rows
        return names
    except (OSError, ValueError) as error:
        log.debug('Missing chant names in %s: %s', path, error)
        return {}


def _bank_rows(files: GameFiles, index: str, stream: str, groups: dict):
    data = files.read(index)
    if not data:
        return
    labels = _names(files, index)
    bank = PureWindowsPath(stream).stem
    for dataset in _datasets(data):
        group_key = _int(data, dataset + 0x0c)
        for (key, param), (group, events) in groups.items():
            if key != group_key:
                continue
            try:
                selections = list(_team_rows(data, dataset, param))
                if not selections:
                    continue
                offsets = _field(data, dataset, b'FFO.')
                sample_ids = _field(data, dataset, b'DIS.')
            except ChantError as error:
                log.warning('Skipping chant group %s in %s: %s', group, index, error)
                continue
            if offsets is None or sample_ids is None:
                continue
            dataset_id = _int(data, dataset + 8)
            names = labels.get(dataset_id, [])
            for tid, rows in selections:
                for row in rows:
                    offset = offsets[row]
                    name = names[row] if row < len(names) else None
                    use = ChantUse(group, key, param, tuple(sorted(events)), dataset_id, row)
                    yield tid, Chant(f'{bank}-{offset:08x}', name, sample_ids[row], stream, offset, [use])


def catalog(files: GameFiles) -> dict[int, dict[str, Chant]]:
    try:
        groups = _groups(files)
    except (OSError, ValueError, ElementTree.ParseError, KeyError) as error:
        log.warning('Cannot read chant events: %s', error)
        return {}
    out: dict[int, dict[str, Chant]] = {}
    if not groups:
        return out
    for index in files.list(BANKS):
        if not index.endswith('.sbr'):
            continue
        stream = index.removesuffix('.sbr') + '.sbs'
        if not files.exists(stream):
            continue
        try:
            for tid, chant in _bank_rows(files, index, stream, groups):
                team = out.setdefault(tid, {})
                if chant.id in team:
                    team[chant.id].uses.extend(chant.uses)
                else:
                    team[chant.id] = chant
        except (OSError, ValueError) as error:
            log.warning('Cannot read chant bank %s: %s', index, error)
    return {tid: dict(sorted(team.items(), key=lambda item: (item[1].sample_id, item[0])))
            for tid, team in out.items()}


def read_sps(files: GameFiles, chant: Chant) -> bytes:
    """Read only this recording's SPS blocks from the source stream."""
    with files.open_raw(chant.source_path) as (stream, base, size):
        limit = base + size
        start = base + chant.offset
        if not base <= start < limit:
            raise ChantError('chant starts outside the bank')
        stream.seek(start)
        if stream.read(4) == b'slot':
            start += 0x30
        pos = start
        while pos + 4 <= limit:
            stream.seek(pos)
            header = stream.read(4)
            if len(header) != 4:
                break
            kind = header[0]
            length = int.from_bytes(header[1:], 'big')
            if (kind not in ((0x48,) if pos == start else (0x44, 0x45))
                    or length < 4 or pos + length > limit):
                raise ChantError('invalid SPS block')
            pos += length
            if kind == 0x45:
                stream.seek(start)
                data = stream.read(pos - start)
                if len(data) != pos - start:
                    raise ChantError('truncated SPS')
                return data
    raise ChantError('missing SPS end block')

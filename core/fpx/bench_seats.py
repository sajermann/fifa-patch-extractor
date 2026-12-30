"""Where the substitutes sit in a stadium: markers of its 3D scene (stadium_<id>.rx3).

A marker is a 32-byte section MARKER (u32 size, x, y, z, 4 floats of rotation; cm, y up) and its name an entry of the names
section, in the same order. The substitutes take the ones named slc_benchplayerhome* / slc_benchplayeraway*, in file
order; the game shows SEATS of each team, so only the first ones matter. They go in the package inside the scene.
"""
import struct

from . import rx3

NAMES, MARKER = 0x4C9B9EB2, 0x28DA5CE2
TEAMS = ('home', 'away')
PREFIX = 'slc_benchplayer'
SEATS = 3  # substitutes of each team the game shows


def _places(d: bytes) -> dict[str, list[tuple[float, float, float]]]:
    if d[:4] != b'RX3l':
        raise ValueError('not a scene of the PC game')
    count = struct.unpack_from('<I', d, 12)[0]
    table = [struct.unpack_from('<4I', d, 16 + 16 * i) for i in range(count)]
    p = next(off for kind, off, _, _ in table if kind == NAMES)
    entries, names = struct.unpack_from('<I', d, p + 4)[0], []
    p += 16
    for _ in range(entries):
        kind, length = struct.unpack_from('<2I', d, p)
        if kind == MARKER:
            names.append(d[p + 8:p + 8 + length].split(b'\0')[0].decode('ascii', 'replace').lower())
        p += 8 + length
    places = [struct.unpack_from('<3f', d, off + 4) for kind, off, _, _ in table if kind == MARKER]
    if len(names) != len(places):
        raise ValueError('markers without a name')
    return {team: [at for name, at in zip(names, places) if name.startswith(PREFIX + team)] for team in TEAMS}


def read(data: bytes) -> list[int] | None:
    """[x1, x2, x3, z, y] of the home team's substitutes, then of the away one's (whole cm); None when the scene has no
    place for both (or is not one this can read)."""
    try:
        found = _places(rx3.unpack(data))
    except (ValueError, struct.error, StopIteration, IndexError):
        return None
    out = []
    for team in TEAMS:
        used = found[team][:SEATS]
        if not used:
            return None
        xs = sorted(round(x) for x, _, _ in used)
        out += xs + xs[-1:] * (SEATS - len(xs))
        out += [round(sum(z for _, _, z in used) / len(used)), round(sum(y for _, y, _ in used) / len(used))]
    return out

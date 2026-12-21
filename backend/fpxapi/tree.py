"""The selection tree of the basket: what is inside each item, the state of its checkbox and what a click does.

Node keys (ids of the loaded game):
  nation:<id>          its leagues
  league:<id>          its board files (part) and its teams
  team:<id>            its stadium, ball, board files and kit fonts (parts) and its roster
  player:<team>:<id>   a player of a team's roster (team 0 = a player that goes without a team); its boot, glove and
                       the generic eyes, hair and beard the game shows on him (fpx.looks.player_parts)
  stadium:<team> ball:<team> adboards:<team> fonts:<team>   parts of a team (fonts: the files of its kits' fonts)
  teamformation:<team> the formation the team plays: shown only, it always goes with the team (no checkbox of its own;
                       the destination decides what to do with it, never a package of a team without its formation)
  chants:<team>         the team's chant recordings
  chant:<team>:<id>     one recording picked for that team
  leagueboards:<id>    the board files of a league
  boot:<team>:<player> glove:<team>:<player> eyes:<team>:<player> hair:<team>:<player> beard:<team>:<player>
                       parts of a player
  onestadium:<id> adboard:<file name> oneformation:<id> gear:<list>:<code>   items picked on their own (list: boots,
                       gloves, balls, eyes, hair, beards, number_fonts, name_fonts)
  group:<players|stadiums|adboards|formations|<list>>   the items that go on their own, together
  root                 everything in the basket

A part is left out by naming it in the basket's `off`: {"team:<id>": ["stadium", "ball", "adboards"],
"league:<id>": ["adboards"], "player:<id>": ["boot", "glove", "eyes", "hair", "beard"]}; anything not named there
goes with its owner.

States: full = the item and everything inside; only = the item without anything inside; part = some of it;
none = nothing of it.

The lists and the tree on the screen say the same with SQL (queries.py: _states, tree_view); the class here is for the
clicks and the details. A test compares the two on every node.
"""
from fpx import fifa14, looks

TEAM_PARTS = ('stadium', 'ball', 'adboards', 'fonts')
GEAR_PARTS = ('boot', 'glove')
PLAYER_PARTS = (*GEAR_PARTS, *looks.PLAYER_KINDS)
GEAR_COLUMN = {'boot': 'shoetypecode', 'glove': 'gkglovetypecode'}
# the list of items picked on their own of each part of a player, and of the kit fonts
PART_LIST = {'boot': 'boots', 'glove': 'gloves', 'eyes': 'eyes', 'hair': 'hair', 'beard': 'beards'}
FONT_LIST = {'numberfont': 'number_fonts', 'namefont': 'name_fonts'}
GEAR_LISTS = ('boots', 'gloves', 'balls', 'eyes', 'hair', 'beards', 'number_fonts', 'name_fonts')
GROUPS = ('players', 'stadiums', 'adboards', 'formations', *GEAR_LISTS)
OWNED_LISTS = ('stadiums', 'adboards', *GEAR_LISTS)  # can go on their own or as a part of something
MODES = ('all', 'none', 'only')


def parse(key: str) -> tuple[str, list]:
    """(kind, ids) of a node key; raises ValueError on a malformed one."""
    if not isinstance(key, str) or not key:
        raise ValueError('key')
    kind, _, rest = key.partition(':')
    if kind == 'root' and not rest:
        return kind, []
    if kind == 'adboard' and rest:
        return kind, [rest]
    if kind == 'group' and rest in GROUPS:
        return kind, [rest]
    if kind == 'gear':
        lst, _, code = rest.partition(':')
        if lst in GEAR_LISTS and code.isdigit():
            return kind, [lst, int(code)]
        raise ValueError(key)
    if kind == 'chant':
        team, _, chant = rest.partition(':')
        if team.isdigit() and chant and ':' not in chant:
            return kind, [int(team), chant]
        raise ValueError(key)
    parts = rest.split(':')
    size = {'nation': 1, 'league': 1, 'team': 1, 'stadium': 1, 'ball': 1, 'adboards': 1, 'leagueboards': 1,
            'chants': 1, 'onestadium': 1, 'oneformation': 1, 'fonts': 1, 'player': 2,
            **{k: 2 for k in PLAYER_PARTS}}.get(kind)
    if size is None or len(parts) != size or not all(p.isdigit() for p in parts):
        raise ValueError(key)
    return kind, [int(p) for p in parts]


# ---- reading --------------------------------------------------------------------------------------------------------

class Tree:
    """The tree of one basket over the loaded game (built per request: states are remembered while it lives)."""

    def __init__(self, data: dict, src: fifa14.Fifa14Source):
        self.d = data
        self.src = src
        self._states: dict[str, str] = {}
        self._looks: dict[int, dict[str, int]] = {}

    # -- the basket
    def off(self, owner: str) -> list[str]:
        return self.d.get('off', {}).get(owner, [])

    def team(self, tid: int) -> dict | None:
        return self.d['teams'].get(str(tid))

    def has_player(self, tid: int, pid: int) -> bool:
        if tid == 0:
            return pid in self.d['players']
        team = self.team(tid)
        return bool(team) and pid in team['players']

    # -- the game
    def gear_code(self, kind: str, pid: int) -> int | None:
        """The code of a part of the player: his boot or glove, or the generic eyes, hair or beard the game shows on
        him (None: he has none)."""
        if kind not in GEAR_COLUMN:
            if pid not in self._looks:
                self._looks[pid] = looks.player_parts(self.src, pid)
            return self._looks[pid].get(kind)
        code = (self.src.players.get(pid) or {}).get(GEAR_COLUMN[kind])
        return code if isinstance(code, int) and code > 0 else None

    def ball_code(self, tid: int) -> int | None:
        code = (self.src.teams.get(tid) or {}).get('balltype')
        return code if isinstance(code, int) and code > 0 else None

    def roster(self, tid: int) -> list[int]:
        return [ln['playerid'] for ln in self.src.team_links.get(tid, [])]

    def team_parts(self, tid: int) -> list[str]:
        out = []
        if self.src.team_stadiums.get(tid):
            out.append('stadium')
        if self.ball_code(tid):
            out.append('ball')
        if self.src.team_adboards(tid):
            out.append('adboards')
        if any(looks.team_fonts(self.src, tid).values()):
            out.append('fonts')
        return out

    def children(self, key: str) -> list[str]:
        kind, ids = parse(key)
        if kind == 'nation':
            return [f'league:{lid}' for lid in self.src.nation_leagues.get(ids[0], []) if lid in self.src.leagues]
        if kind == 'league':
            lid = ids[0]
            boards = [f'leagueboards:{lid}'] if self.src.league_adboards(lid) else []
            return boards + [f'team:{tid}' for tid in self.src.league_teams.get(lid, []) if tid in self.src.teams]
        if kind == 'team':
            tid = ids[0]
            parts = [f'{p}:{tid}' for p in self.team_parts(tid)]
            if self.src.team_chants(tid):
                parts.append(f'chants:{tid}')
            return parts + [f'player:{tid}:{pid}' for pid in self.roster(tid)]
        if kind == 'chants':
            return [f'chant:{ids[0]}:{chant}' for chant in self.src.team_chants(ids[0])]
        if kind == 'player':
            tid, pid = ids
            return [f'{k}:{tid}:{pid}' for k in PLAYER_PARTS if self.gear_code(k, pid)]
        if kind == 'group':
            name = ids[0]
            if name == 'players':
                return [f'player:0:{pid}' for pid in self.d['players']]
            if name == 'stadiums':
                return [f'onestadium:{sid}' for sid in self.d['stadiums']]
            if name == 'adboards':
                return [f'adboard:{n}' for n in self.d['adboards']]
            if name == 'formations':
                return [f'oneformation:{fid}' for fid in self.d['formations']]
            return [f'gear:{name}:{c}' for c in self.d[name]]
        if kind == 'root':
            return self.root()
        return []

    def root(self) -> list[str]:
        """The top items of the basket: the countries that have something picked, the leagues of no country and the
        teams of no league that are picked, then the groups of the items picked on their own."""
        out = [f'nation:{nid}' for nid in self.src.nations if self.state(f'nation:{nid}') != 'none']
        in_nation = {lid for lids in self.src.nation_leagues.values() for lid in lids}
        out += [f'league:{lid}' for lid in self.src.leagues
                if lid not in in_nation and self.state(f'league:{lid}') != 'none']
        in_league = {tid for tids in self.src.league_teams.values() for tid in tids}
        out += [f'team:{k}' for k in self.d['teams'] if int(k) not in in_league]
        out += [f'group:{g}' for g in GROUPS if self.d[g]]
        return out

    def self_on(self, key: str) -> bool | None:
        """Whether the item itself goes (None: a group, made only of what is inside)."""
        kind, ids = parse(key)
        if kind == 'nation':
            return ids[0] in self.d['nations']
        if kind == 'league':
            return ids[0] in self.d['leagues']
        if kind == 'team':
            return self.team(ids[0]) is not None
        if kind == 'player':
            return self.has_player(*ids)
        if kind in TEAM_PARTS:
            return self.team(ids[0]) is not None and kind not in self.off(f'team:{ids[0]}')
        if kind == 'chant':
            return ids[1] in (self.team(ids[0]) or {}).get('chants', [])
        if kind == 'leagueboards':
            return ids[0] in self.d['leagues'] and 'adboards' not in self.off(f'league:{ids[0]}')
        if kind in PLAYER_PARTS:
            return self.has_player(*ids) and kind not in self.off(f'player:{ids[1]}')
        if kind == 'onestadium':
            return ids[0] in self.d['stadiums']
        if kind == 'adboard':
            return ids[0] in self.d['adboards']
        if kind == 'oneformation':
            return ids[0] in self.d['formations']
        if kind == 'gear':
            return ids[1] in self.d[ids[0]]
        return None

    def state(self, key: str) -> str:
        if key in self._states:
            return self._states[key]
        kind, ids = parse(key)
        own = self.self_on(key)
        if own is False and kind in ('team', 'player'):  # nothing inside goes without its owner
            out = 'none'
        elif own is False and kind == 'league' and not any(
                str(t) in self.d['teams'] for t in self.src.league_teams.get(ids[0], [])):
            out = 'none'
        else:
            states = [self.state(k) for k in self.children(key)]
            if not states:
                out = 'full' if own else 'none'
            elif own is None:
                out = 'full' if all(s == 'full' for s in states) else \
                    'part' if any(s != 'none' for s in states) else 'none'
            elif own:
                out = 'full' if all(s == 'full' for s in states) else \
                    'only' if all(s == 'none' for s in states) else 'part'
            else:
                out = 'part' if any(s != 'none' for s in states) else 'none'
        self._states[key] = out
        return out


# ---- changing -----------------------------------------------------------------------------------------------------

def _set_off(d: dict, owner: str, parts, off: bool) -> None:
    current = d.setdefault('off', {}).get(owner, [])
    now = list(dict.fromkeys(current + list(parts))) if off else [p for p in current if p not in parts]
    if now:
        d['off'][owner] = now
    else:
        d['off'].pop(owner, None)


def _in_basket(d: dict, pid: int) -> bool:
    return pid in d['players'] or any(pid in v['players'] for v in d['teams'].values())


def _ensure_team(d: dict, tid: int) -> None:
    """A team that comes in because something inside it was picked: alone, with none of its parts."""
    if str(tid) not in d['teams']:
        d['teams'][str(tid)] = {'players': [], 'crest_no_background': False}
        _set_off(d, f'team:{tid}', TEAM_PARTS, True)


def _ensure_player(d: dict, tid: int, pid: int) -> None:
    """A player that comes in because its boot or glove was picked (or itself): a player new to the basket comes
    without its parts."""
    new = not _in_basket(d, pid)
    if tid == 0:
        if pid not in d['players']:
            d['players'].append(pid)
    else:
        _ensure_team(d, tid)
        roster = d['teams'][str(tid)]['players']
        if pid not in roster:
            roster.append(pid)
    if new:
        _set_off(d, f'player:{pid}', PLAYER_PARTS, True)


def set_node(d: dict, src: fifa14.Fifa14Source, key: str, mode: str) -> None:
    """mode: all = the item and everything inside; none = nothing of it; only = the item without anything inside."""
    if mode not in MODES:
        raise ValueError('mode')
    kind, ids = parse(key)
    tree = Tree(d, src)
    if kind in ('nation', 'league'):
        i = ids[0]
        lst = d['nations' if kind == 'nation' else 'leagues']
        if mode == 'none':
            d[kind + 's'] = [x for x in lst if x != i]
        elif i not in lst:
            lst.append(i)
        if kind == 'league':
            _set_off(d, f'league:{i}', ('adboards',), mode == 'only')
            if mode == 'none':
                d['off'].pop(f'league:{i}', None)
        for child in tree.children(key):
            if parse(child)[0] != 'leagueboards':
                set_node(d, src, child, 'all' if mode == 'all' else 'none')
        return
    if kind == 'team':
        tid = ids[0]
        if mode == 'none':
            d['teams'].pop(str(tid), None)
            d.setdefault('off', {}).pop(f'team:{tid}', None)
            return
        crest = (d['teams'].get(str(tid)) or {}).get('crest_no_background', False)
        roster = tree.roster(tid) if mode == 'all' else []
        d['teams'][str(tid)] = {'players': roster, 'crest_no_background': crest,
                               'chants': list(src.team_chants(tid)) if mode == 'all' else []}
        _set_off(d, f'team:{tid}', TEAM_PARTS, mode == 'only')
        for pid in roster:
            _set_off(d, f'player:{pid}', PLAYER_PARTS, False)
        return
    if kind == 'player':
        tid, pid = ids
        if mode == 'none':
            if tid == 0:
                d['players'] = [p for p in d['players'] if p != pid]
            elif str(tid) in d['teams']:
                d['teams'][str(tid)]['players'] = [p for p in d['teams'][str(tid)]['players'] if p != pid]
            if not _in_basket(d, pid):
                d.setdefault('off', {}).pop(f'player:{pid}', None)
            return
        if tid == 0 and pid not in d['players']:  # a player picked from a list: where a team of the basket has it
            tid = next((int(k) for k, v in d['teams'].items() if pid in v['players']), 0)
        _ensure_player(d, tid, pid)
        _set_off(d, f'player:{pid}', PLAYER_PARTS, mode == 'only')
        return
    if kind in TEAM_PARTS:
        tid = ids[0]
        if mode != 'none':
            _ensure_team(d, tid)
        if str(tid) in d['teams']:
            _set_off(d, f'team:{tid}', (kind,), mode == 'none')
        return
    if kind in ('chants', 'chant'):
        tid = ids[0]
        available = src.team_chants(tid)
        if kind == 'chant' and ids[1] not in available:
            raise ValueError(key)
        picks = list(available) if kind == 'chants' else [ids[1]]
        if mode != 'none' and picks:
            _ensure_team(d, tid)
        if team := tree.team(tid):
            if kind == 'chants':
                team['chants'] = picks if mode == 'all' else []
                return
            current = team.get('chants', [])
            team['chants'] = ([p for p in current if p != ids[1]] if mode == 'none'
                              else list(dict.fromkeys(current + picks)))
        return
    if kind == 'leagueboards':
        lid = ids[0]
        if mode != 'none' and lid not in d['leagues']:
            d['leagues'].append(lid)
        _set_off(d, f'league:{lid}', ('adboards',), mode == 'none')
        return
    if kind in PLAYER_PARTS:
        tid, pid = ids
        if mode != 'none':
            _ensure_player(d, tid, pid)
        if _in_basket(d, pid):
            _set_off(d, f'player:{pid}', (kind,), mode == 'none')
        return
    if kind in ('onestadium', 'adboard', 'oneformation', 'gear'):
        lst_name, item = {'onestadium': ('stadiums', ids[0]), 'adboard': ('adboards', ids[0]),
                          'oneformation': ('formations', ids[0])}.get(kind) or (ids[0], ids[1])
        lst = d[lst_name]
        if mode == 'none':
            d[lst_name] = [x for x in lst if x != item]
        elif item not in lst:
            lst.append(item)
        return
    if kind in ('group', 'root') and mode == 'none':
        for child in tree.children(key):
            set_node(d, src, child, 'none')


def board_name(path: str) -> str:
    """The file name (without .rx3) of a board path; a board picked on its own is already one."""
    return path if '/' not in path else path.rsplit('/', 1)[-1].rsplit('.', 1)[0]

export type RGB = [number | null, number | null, number | null]

export interface SourceStatus {
  state: 'empty' | 'loading' | 'ready' | 'error'
  path: string | null
  error: string | null
  token: string
  game_dir?: string
  database_from?: string
  language?: string
  languages?: string[]
  counts?: { leagues: number; teams: number; players: number; nations: number; stadiums: number; adboards: number; formations?: number; boots?: number; gloves?: number; balls?: number; eyes?: number; hair?: number; beards?: number; number_fonts?: number; name_fonts?: number }
  suspect_birthdates?: (string | null)[]
  warnings?: string[]
}

export interface Config {
  language: 'pt-BR' | 'en' | null
  source_dir: string | null
  recent_sources: string[]
  game_language: string
  output_dir: string | null
  /** what an export may use (null = the defaults) */
  export_cores: number | null
  export_memory_percent: number | null
}

/** GET /api/machine: this machine and the export's defaults (fpx.workers.describe). */
export interface MachineInfo {
  cores: number | null
  memory_mb: number | null
  default_cores: number
  default_memory_percent: number
  memory_percent_range: [number, number]
  worker_memory_mb: number
  workers: number
}

export interface BasketCounts {
  nations: number
  stadiums: number
  adboards: number
  /** formations picked on their own (missing before they existed) */
  formations?: number
  leagues: number
  teams: number
  players: number
  /** boots, gloves and balls picked on their own (missing before they existed) */
  boots?: number
  gloves?: number
  balls?: number
  /** generic eyes, hair and beards and kit fonts picked on their own (missing before they existed) */
  eyes?: number
  hair?: number
  beards?: number
  number_fonts?: number
  name_fonts?: number
}

export interface Status {
  version: string
  source: SourceStatus
  config: Config
  exports_dir: string
  basket: BasketCounts
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  size: number
  pages: number
  sort: string
  dir: 'asc' | 'desc'
}

/** State of an item in the selection tree: full = it and everything inside; only = it alone; part = some of it. */
export type TreeState = 'full' | 'only' | 'part' | 'none'

/** A list row's node in the selection tree (count: how much of what is right inside goes; null = nothing inside). */
export interface BasketNode {
  basket_key: string
  basket_state: TreeState
  basket_count: { on: number; total: number } | null
}

/** One row of the selection tree (see the backend's tree.py for the kinds and keys). */
export interface TreeNode {
  key: string
  kind: string
  id: number | string | null
  name: string | null
  detail: string | null
  /** boot, glove or ball code (its picture) */
  code: number | null
  state: TreeState
  count: { on: number; total: number } | null
  /** boot or glove: other players of the basket that take the same one */
  shared: number
  /** board files of a team or league */
  count_files?: number
  /** asked with inside=true: how many leagues, teams and players of it go */
  inside?: { leagues: number; teams: number; players: number }
  /** shown only: its checkbox follows the owner (a team's formation) */
  locked?: boolean
}

export interface TreeView {
  node: TreeNode
  children: TreeNode[]
}

export interface NationRow extends BasketNode {
  id: number
  name: string
  database_name: string | null
  abbr3: string | null
  confederation: number | null
  top_tier: number | null
  league_count: number
  player_count: number
  national_team_id: number | null
  has_flag: boolean
  in_basket: boolean
}

/** A board file of the game: one of its own boards (kind game: number, group) or one a patch's stadium script names
 * (kind specific: team, tournament, stadium, variant; null = any). */
interface AdboardInfo {
  id: string
  kind: 'game' | 'specific'
  number: number | null
  group: number | null
  team_id: number | null
  team: string | null
  tournament: number | null
  /** the league whose id is the tournament's, when there is one */
  league: string | null
  stadium: number | null
  variant: number | null
}

export interface AdboardRow extends AdboardInfo, BasketNode {
  in_basket: boolean
  basket_via: BasketVia | null
}

export interface AdboardDetail extends AdboardInfo {
  competitions: { id: number; name: string | null }[]
  default: boolean
  stadium_name: string | null
}

/** The teams, leagues or players of the basket an item goes with (it goes even when not picked on its own):
 * the first few names and how many there are. */
export interface BasketVia {
  names: string[]
  total: number
}

/** A row of the formations table (GET /api/formations): a shared one (team -1, any team may point at it) or a
 * team's own. */
export interface FormationRow extends BasketNode {
  id: number
  name: string
  /** which of the source's generic formations it is (relativeformationid) */
  base: number | null
  shared: boolean
  /** the 11 position codes and their names */
  positions: number[]
  position_names: string[]
  /** the team the row belongs to (null = shared) */
  team_id: number | null
  team: string | null
  /** teams that play it */
  team_count: number
  in_basket: boolean
}

export interface FormationDetail extends FormationRow {
  /** the numeric columns of the row: positionN, offsetNx/y, attackingrole_N, defensiverole_N, attackingdirection_N... */
  columns: Record<string, number>
  /** the whole row of the database */
  row: Record<string, unknown>
  teams: TeamRow[]
}

export interface StadiumRow extends BasketNode {
  id: number
  name: string
  /** the StadiumName_ text of the language database (patches often leave it behind) */
  language_name: string | null
  capacity: number | null
  country_id: number | null
  country: string | null
  home_team_id: number | null
  home_team: string | null
  team_count: number
  /** first picture variant of the menus (lists), or null */
  picture: number | null
  has_3d: boolean
  in_basket: boolean
  basket_via: BasketVia | null
}

export interface LeagueRow extends BasketNode {
  id: number
  name: string
  database_name: string | null
  level: number | null
  country_id: number | null
  country: string | null
  /** the league's own board files */
  adboard_count: number
  adboard_names: string[]
  team_count: number
  has_logo: boolean
  in_basket: boolean
}

export interface TeamRow extends BasketNode {
  id: number
  name: string
  abbr3: string | null
  league_ids: number[]
  league: string | null
  overall: number | null
  player_count: number
  has_crest: boolean
  kit_count: number
  national_team_of: number | null
  /** the team's colors (teamcolor1..3) the database has */
  colors: RGB[]
  in_basket: boolean
  basket_players: number
}

export interface PlayerRow extends BasketNode {
  id: number
  name: string
  overall: number | null
  potential: number | null
  position: string | null
  position_code: number | null
  nationality_id: number | null
  nationality: string | null
  birthdate: string | null
  birthdate_suspect: boolean
  age: number | null
  height: number | null
  team_id: number | null
  team: string | null
  team_ids: number[]
  has_face: boolean
  has_photo: boolean
  in_basket: boolean
}

export type Raw = Record<string, string | number | null>

export interface LeagueDetail extends LeagueRow {
  names: Record<string, string>
  /** the keys of the language names (full, abbr15, abbr, trophy, trophy_abbr15) */
  name_keys: string[]
  /** {key: {language: text}} in every language database of the game */
  language_names: Record<string, Record<string, string>>
  /** the league's country as a row of the countries list (null = no country) */
  country_row: (NationRow & { in_basket: boolean }) | null
  images: string[]
  teams: TeamRow[]
  raw: Raw
  /** the league's own board files */
  adboards: { name: string; stadium: number | null; variant: number }[]
  /** whether they go in the package (full | none), null = the league has none */
  basket_boards: TreeState | null
}

export interface NationDetail extends NationRow {
  names: Record<string, string>
  /** the keys of the language names (full, abbr3) */
  name_keys: string[]
  /** {key: {language: text}} in every language database of the game */
  language_names: Record<string, Record<string, string>>
  national_team: Ref | null
  leagues: LeagueRow[]
  flag_files: { path: string; where: string | null }[]
  audio: Raw | null
  raw: Raw
}

export interface StadiumInfo {
  id: number
  name: string
  names: Record<string, string>
  capacity: number | null
  year_built: number | null
  country_id: number | null
  country: string | null
  home_team: Ref | null
  team_count: number
  /** times of day the match screen offers in this stadium (1 = day, 3 = night) and the weather allowed in each */
  conditions: { time_of_day: number; rain: boolean; snow: boolean }[]
  pictures: number[]
  files: { path: string; where: string | null }[]
  /** times of day the 3D preview can show (1 = day, 3 = night); empty = no 3D files */
  times: number[]
  raw: Raw
}

/** Where the coaches stand ([x1, y1, x2, y2] of home, then of away; cm) and the substitutes sit ([x1, x2, x3, z, y]);
 * null = the stadium has none. */
export interface StadiumSideline {
  technical_areas: number[] | null
  bench_seats: number[] | null
}

export interface StadiumDetail extends StadiumRow {
  detail: StadiumInfo
  name_keys: string[]
  /** StadiumName_ in every language of the game: {key: {language: text}} */
  language_names: Record<string, Record<string, string>>
  teams: (TeamRow & { stadium_custom_name: string | null })[]
  /** the dressing files a patch's stadium script names after the stadium: the tournament (null = any) and the
   * league with that id */
  dressings: { name: string; tournament: number | null; league: string | null }[]
}

export interface KitInfo {
  type: number
  role: 'home' | 'away' | 'goalkeeper' | null
  source_path: string
  where: string | null
  name_color: RGB | null
  fields: Record<string, number | null>
  /** the name font's family name, and the colors the number color codes show */
  name_font_name: string | null
  number_rgb: RGB | null
  shorts_number_rgb: RGB | null
  /** The digits the game does not find in the number files (their textures have wrong names). */
  number_missing: number[]
  shorts_number_missing: number[]
}

export interface RosterRow extends PlayerRow {
  back_name: string | null
  jersey_number: number | null
  link_position: number | null
  link_position_name: string | null
  picked: boolean
}

export interface Ref {
  id: number
  name: string
}

interface EquipmentRef {
  code: number
  name: string | null
  /** False when the source assigns a code without the corresponding equipment files. */
  found?: boolean
}

export interface Formation {
  id: number | null
  name: string | null
  /** which of the game's generic formations it is (relativeformationid) */
  base: number | null
  /** the 11 places: position code and name, x/y on the pitch (0-1, own goal at y 0) */
  positions: { code: number | null; name: string | null; x: number | null; y: number | null }[]
}

export interface TeamDetail extends TeamRow {
  names: Record<string, string>
  /** the keys of the language names and {key: {language: text}} in every language database of the game */
  name_keys: string[]
  language_names: Record<string, Record<string, string>>
  /** attack, midfield and defense ratings of the database */
  ratings: { attack: number | null; midfield: number | null; defense: number | null }
  /** the team's leagues as rows of the leagues list */
  league_rows: (LeagueRow & { in_basket: boolean })[]
  colors: RGB[]
  leagues: Ref[]
  crest_where: string | null
  crest_no_background: boolean
  /** the crowd's files of the team: how many big flags and whether it has its own banner */
  crowd: CrowdInfo
  roster: RosterRow[]
  captain: Ref | null
  takers: Record<string, Ref | null>
  stadiums: StadiumInfo[]
  stadium_custom_name: string | null
  formation: Formation | null
  club: Record<string, number | null>
  rival: Ref | null
  tactics: Record<string, number | null>
  raw: Raw
  /** board files a patch names after the team (file names) */
  adboards: string[]
  chants: TeamChant[]
  chant_preview: boolean
  /** the team's ball (teams.balltype), null = none */
  ball: EquipmentRef | null
  /** the team's parts in the basket: full = they go, none = left out, null = the team has none */
  basket_parts: Record<'stadium' | 'ball' | 'adboards', TreeState | null> & { fonts?: TreeState | null }
}

export interface TeamChant {
  id: string
  name: string | null
  sample_id: number
  groups: string[]
  state: TreeState
}

export interface PlayerTeamLink {
  id: number
  name: string | null
  jersey_number: number | null
  position: number | null
  position_name: string | null
  picked: boolean
}

export interface PlayerDetail extends PlayerRow {
  names: Record<string, string>
  weight: number | null
  preferred_foot: 'left' | 'right' | null
  positions: { code: number; name: string | null }[]
  attributes: Record<string, number>
  appearance: Record<string, number>
  teams: PlayerTeamLink[]
  standalone: boolean
  face_files: { path: string; kind: string; where: string | null }[]
  traits: string[]
  all_traits: string[]
  accessories: Record<string, number>
  /** the accessory slots by place of the body, as the game's screen shows them */
  accessory_places: AccessoryPlaces
  animations: Record<string, number>
  career: { contract_until: number | null; joined: string | null; retiring: number | null }
  photo_where: string | null
  /** the boot and goalkeeper glove he wears (null = none; missing in older backends) */
  boot?: EquipmentRef | null
  glove?: EquipmentRef | null
  /** the generic eyes, hair and beard the game shows on him (null = his face has its own, or none) */
  eyes?: EquipmentRef | null
  hair?: EquipmentRef | null
  beard?: EquipmentRef | null
  /** his parts in the basket (the selection tree's nodes): full | none, or null = he has none */
  basket_parts?: { boot: TreeState | null; glove: TreeState | null; eyes?: TreeState | null; hair?: TreeState | null; beard?: TreeState | null }
  raw: Raw
}

export interface PreviewLook {
  real: boolean
  head: number
  hair: number
  hair_color: string
  eyes: number | null
  face: string
  skin: number
  sleeve: number
  socks: number
  shoe: number
  glove: number
  scale: number
  query?: string
  /** a real face shown although the player's row asks the game for a generic head (headclasscode 1) */
  generic_in_game?: boolean
}

export interface Options {
  leagues: Ref[]
  nations: { id: number; name: string | null }[]
  confederations: number[]
  positions: Ref[]
  teams: Ref[]
  levels: number[]
}

/** The boots, goalkeeper gloves and balls lists (their basket keys and URLs too). */
export type GearKind = 'boots' | 'gloves' | 'balls'
export type FontKind = 'number_fonts' | 'name_fonts'
/** The generic eyes, hair and beards and the kit fonts lists (their basket keys too). */
export type LookKind = 'eyes' | 'hair' | 'beards' | FontKind
/** Every list of items picked on their own the same way: equipment and looks. */
export type EquipmentKind = GearKind | LookKind
export const LOOK_KINDS: LookKind[] = ['eyes', 'hair', 'beards', 'number_fonts', 'name_fonts']
export const isLook = (kind: string): kind is LookKind => (LOOK_KINDS as string[]).includes(kind)
export const isFont = (kind: EquipmentKind): kind is FontKind => kind === 'number_fonts' || kind === 'name_fonts'

/** A boot, glove or ball of the game (`id` = its code in the players' / teams' rows). */
export interface EquipmentRow extends BasketNode {
  id: number
  /** its name in the game's texts; null = it has none */
  name: string | null
  /** how many players (boots, gloves) or teams (balls) use it */
  wearers: number
  /** whether its list table has a row for it (boots: playerboots, balls: teamballs); gloves: null */
  listed: boolean | null
  files: number
  in_basket: boolean
  basket_via: BasketVia | null
}

export interface FontColor {
  color: number
  rgb: number[] | null
  missing: number[]
}

export interface FontRow extends EquipmentRow {
  kind: FontKind
  team_count: number
  font_colors: FontColor[] | null
}

export type EquipmentDetail = EquipmentRow & (
  | { mesh: string; textures: string[] }
  /** a generic eyes, hair or beard or a kit font: its files' names (number fonts: also their color codes) */
  | { file_names: string[]; colors: number[] | null; font_colors: FontColor[] | null }
) & ({ players: Ref[] } | { teams: Ref[] })

export interface BasketForm {
  patch_name: string
  credits: string
  credits_url: string
  include_originals: boolean
  include_stadiums: boolean
  include_adboards: boolean
  /** the boots and gloves of the exported players and the balls of the exported teams (missing in older baskets) */
  include_equipment?: boolean
}

export interface BasketView {
  nations: { id: number; name: string | null }[]
  stadiums: { id: number; name: string | null }[]
  /** board files picked on their own (file names; name null = the loaded game lacks it) */
  adboards: { id: string; name: string | null }[]
  /** formations picked on their own (missing in older backends) */
  formations?: { id: number; name: string | null }[]
  /** boots, gloves, balls picked on their own (found false = the loaded game lacks it; missing in older backends) */
  boots?: BasketGear[]
  gloves?: BasketGear[]
  balls?: BasketGear[]
  eyes?: BasketGear[]
  hair?: BasketGear[]
  beards?: BasketGear[]
  number_fonts?: BasketGear[]
  name_fonts?: BasketGear[]
  leagues: { id: number; name: string | null }[]
  teams: { id: number; name: string | null; players: number; roster: number | null; crest_no_background: boolean }[]
  players: { id: number; name: string | null }[]
  form: BasketForm
  counts: BasketCounts
}

export interface BasketGear {
  id: number
  found: boolean
  name: string | null
}

export interface SavedSelection {
  id: string
  name: string
  created_at: string | null
  updated_at: string | null
  source_path: string | null
  /** false: only what was picked is known, not what goes along with it (its game has not been open since) */
  counted: boolean
  nations?: number
  stadiums?: number
  adboards?: number
  formations?: number
  boots?: number
  gloves?: number
  balls?: number
  eyes?: number
  hair?: number
  beards?: number
  number_fonts?: number
  name_fonts?: number
  leagues: number
  teams: number
  players: number
}

export type ExportStep = 'prepare' | 'leagues' | 'teams' | 'players' | 'stadiums' | 'nations' | 'adboards' | 'formations' | 'equipment' | 'looks' | 'write'

/** An export and where it is (fpx.package.EXPORT_STEPS). */
export interface ExportJob {
  id: string
  state: 'running' | 'done' | 'error' | 'cancelled'
  steps: ExportStep[]
  step: ExportStep | null
  /** items or files of the current step */
  step_done: number
  step_total: number
  /** items of every step but the zip (the countries join the total once known) */
  done: number
  total: number
  /** the item (or zip file) the export is on */
  item: { kind: string; id: number | string | null; name: string | null } | null
  bytes_done: number
  bytes_total: number
  elapsed: number
  workers: number
  stopping: boolean
  error: string | null
  result: {
    name: string
    path: string
    size: number
    warnings: string[]
    counts: { nations: number; leagues: number; teams: number; players: number; stadiums?: number; adboards?: number; boots?: number; gloves?: number; balls?: number; eyes?: number; hair?: number; beards?: number; number_fonts?: number; name_fonts?: number }
  } | null
}

export interface ExportFile {
  name: string
  size: number
  modified: string
}

export interface AccessoryPlace {
  place: string
  code: number
  colour: number
  /** the place holds one thing only (yes / no) */
  single: boolean
  /** colour: a named colour; model: the glove model; none: no colour (nothing, or drawn from its own picture) */
  colour_kind: 'colour' | 'model' | 'none'
}

export interface AccessoryPlaces {
  places: AccessoryPlace[]
  used: number
  slots: number
  others: number
}

/** The team's crowd files (data/sceneassets/flag/flag_<id>.rx3 and banner/banner_<id>.rx3). */
export interface CrowdInfo {
  flags: number
  banner: boolean
  flags_where: string | null
  banner_where: string | null
  flags_path: string | null
  banner_path: string | null
}

export type NotificationKind = 'error' | 'warning' | 'success' | 'info'
export type NotificationReadState = 'all' | 'read' | 'unread'

/** A message of the interface kept by the backend (notification center). */
export interface AppNotification {
  id: number
  kind: NotificationKind
  title: string
  description?: string | null
  created_at: string // ISO 8601
  read: boolean
  language?: string | null // interface language it was written in
}

export interface NewNotification {
  kind: NotificationKind
  title: string
  description?: string
  created_at?: string
  language?: string
}

export interface NotificationQuery {
  offset?: number
  limit?: number
  kind?: NotificationKind
  state?: NotificationReadState
}

export interface NotificationPage {
  total: number // matching the filters
  unread: number // all unread ones
  items: AppNotification[]
}

/** The given ids, or (all) every notification matching the filters except `exclude`. */
export interface NotificationSelection {
  ids?: number[]
  all?: boolean
  kind?: NotificationKind
  state?: NotificationReadState
  exclude?: number[]
}

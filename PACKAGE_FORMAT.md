# Package format (`fifa-patch-package`, version 1)

A package is one zip file (`*.fifapkg.zip`) with the countries, leagues, teams, players and stadiums picked from a FIFA PC installation,
**exactly as the source game has them**. The extractor never adapts a value to any other game or tool: whoever
imports a package decides how to use each value (convert codes, clean names, resize pictures...).

## Layout

```
package.json                       the manifest (below)
leagues/<id>/<kind>.png            league pictures, decoded (kinds below: logo.png, banner.png, small.png...)
leagues/<id>/adboards/<stadium>_<variant>.png             advertising boards of the league, decoded
leagues/<id>/dressings/<stadium>.png                      stadium dressings of the league, decoded
teams/<id>/crest.png               crest, decoded (crest-no-background.png when asked)
teams/<id>/kits/<type>/jersey.png  kit textures, decoded (shorts.png beside it)
teams/<id>/crowd/flag_<n>.png      the crowd's big flags, decoded (n = 0-3); banner.png = the big banner of the stands
teams/<id>/adboards/<tournament>_<stadium>_<variant>.png  advertising boards of the team, decoded
teams/<id>/chants/<id>.sps         selected crowd recordings in their source format
teams/<id>/dressings/<tournament>_<stadium>.png          stadium dressings of the team, decoded
players/<id>/photo.png             player photo, decoded
nations/<id>/flag.png              flag, decoded
stadiums/<id>/picture-<n>.png      stadium picture of the menus, decoded (n = the game's picture variant)
stadiums/<id>/lighting.json        light and sky settings of the stadium, by time of day
stadiums/<id>/technical_areas.json  where the coaches stand in the stadium
stadiums/<id>/dressings/<tournament>.png  dressings of the stadium, decoded
adboards/<file name>.png           advertising board picked on its own, decoded
balls/<id>/picture.png             the ball's picture of the match settings, decoded
game/<game path>                   files as the game reads them (chunked containers already unpacked):
                                   always the fonts, face, stadium scene, boot, glove and ball files; the original pictures,
                                   kits and the other flag files too when "includes_originals" is true
```

`<id>` is always the id of the source database. `<game path>` is the path inside the game folder, lower case with
`/` separators (e.g. `game/data/sceneassets/kit/kit_1_0_0.rx3`).

## `package.json`

```jsonc
{
  "format": "fifa-patch-package",
  "format_version": 1,                 // a reader refuses versions newer than the ones it knows
  "source": {
    "game": "fifa14", "platform": "pc",
    "patch_name": "…" | null,          // typed by the user
    "language": "eng_us",              // language database the names were read from
    "database_from": "loose" | "<archive>.big"
  },
  "tool": { "name": "fifa-patch-extractor", "version": "0.1.0" },
  "created_at": "2026-01-01T12:00:00+00:00",
  "includes_originals": true,
  "includes_stadiums": true,           // the stadiums of the exported teams went too
  "includes_adboards": true,           // the boards of the exported teams and leagues went too
  "includes_equipment": true,          // the boots, gloves and balls of the exported players and teams went too
                                       // (the ones picked on their own go anyway)
                                       // true does not mean every item has them: the user can leave a team's
                                       // stadium, ball or boards, a league's boards or a player's boot or glove
                                       // out one by one (that team's adboards are then empty, and so on)
  "credits": { "text": "…", "url": "https://…" } | null,
  "leagues": [League], "teams": [Team], "players": [Player], "nations": [Nation], "stadiums": [Stadium],
  "adboards": [Adboard], "formations": [Formation],
  "boots": [Equipment], "gloves": [Equipment], "balls": [Equipment],
  "eyes": [Look], "hair": [Look], "beards": [Look], "number_fonts": [Look], "name_fonts": [Look]
}
```

Every item has `source_id` and `raw`: `{table name: [rows]}` with the database rows that belong to it, every column,
values as stored (integers already include the field's range offset, as the game uses them).

Leagues, teams, nations and stadiums also have `language_names`: `{name key: {language: text}}`, the same keys as the
language-database part of `names` (not `database`), read from every language database of the source (`data/loc/<language>.db`,
its `_upd` database winning), e.g. `{"full": {"eng_us": "…", "por_br": "…"}}`. A language without that text is left
out. Missing in packages made before it: read `names` (one language, `source.language`) instead.

### League

| field | meaning |
|---|---|
| `names` | every name the game has: `database` (the `leagues` row), `full`, `abbr15`, `abbr`, `trophy`, `trophy_abbr15` (language database; missing ones left out) |
| `level`, `country_nation_id` | from the `leagues` row |
| `team_ids` | every team of the league in the source (not only the exported ones) |
| `images` | `{kind: {image, source_path, original?}}`, only the kinds the source game has: `logo` (`league/l<id>.dds`, 256x256), `banner` (`league512x128`, 512x128), `small` (`leaguelogos_sm`, 256x256), `tiny` (`leaguelogos_tiny`, 256x64), each with `<kind>_dark` (the `dark/` folder: the version for dark backgrounds). A `_dark` picture equal to its light one is left out: the importer uses the light one |
| `adboards[]` | `{image, source_path, original?, stadium, variant}`: the board files a patch's stadium script names after a tournament id equal to the league's id, for any team (`specificadboard_0_<league>_<stadium>_<variant>.rx3`; `stadium` null = any). Empty in the clean game (it picks its boards from a table of its executable) |
| `dressings[]` | `{image, source_path, original?, stadium}`: the dressing files a patch's stadium script names after a tournament id equal to the league's id, for any team (`specifictournament_0_<league>_<stadium>.rx3`; `stadium` null = any): the picture of the stadium's "tournament" part (banners on the stands). Empty in the clean game (it takes `tournament_<competition>_0.rx3`) |
| `raw` | rows with this `leagueid` (`leagues`, `leagueteamlinks`, ...) |

### Team

| field | meaning |
|---|---|
| `names` | `database`, `full`, `abbr15`, `abbr10`, `abbr7`, `abbr3`, `commentary` |
| `colors` | `{primary, secondary, tertiary}` as `[r, g, b]` |
| `league_ids` | every league of the team in the source |
| `national_team_of` | nation id when the team is a national team |
| `crest` | `{image, source_path, original?, image_no_background?, preferred?}` (`preferred: "no_background"` when the user asked for it) |
| `kits[]` | `type` (kit type id), `role` (`home`, `away`, `goalkeeper` or null), `jersey`, `shorts`, `crest` (the picture the game draws over the kit in the two crest rectangles of `print_positions`; null = none, the crest is painted on `jersey` / `shorts`; left out by older extractors = unknown), `source_path`, `original?`, `print_positions` (8 rectangles `[u0, v0, u1, v1]`: crest, back number, front number, name, name arc center, name arc tangent, shorts crest, shorts number), `colors`, `name_color`, `name_font {id, file?, family_name?}`, `name_layout`, `name_case`, `back_name_placement`, `number_font {id, color, file?, ink_color?}`, `front_number_placement`, `shorts_number_font {…}`, `shorts_number_placement`, `collar` |
| `roster[]` | the exported players: `player_id`, `jersey_number`, `position` (the game's code, 28 = substitute, 29 = reserve), `position_name` |
| `formation` | `{id, name, base, shared, positions[], row}`: the `formations` row the team plays with: the one its `teamformationteamstylelinks` row points at (`shared: true` when it belongs to team -1, a formation other teams may use too), else its own row. `base` = which of the source's generic formations it is (its `relativeformationid`; a patch may have generic formations the game does not have, so compare the positions); each position `{code, name, x, y}`, 0-1 with the own goal at y 0; `row` = every column of that row but `teamid` and `formationid` (roles, run directions, offsets…). Null when the team has neither |
| `adboards[]` | `{image, source_path, original?, tournament, stadium, variant}`: the board files a patch's stadium script names after the team (`specificadboard_<team>_<tournament>_<stadium>_<variant>.rx3`; `tournament` / `stadium` null = any). Empty in the clean game |
| `dressings[]` | `{image, source_path, original?, tournament, stadium}`: the dressing files a patch's stadium script names after the team (`specifictournament_<team>_<tournament>_<stadium>.rx3`; `tournament` / `stadium` null = any). Empty in the clean game |
| `adboard_tournament_id` | the tournament the patch's script gives the team (`assignTeamTournament` in `data/fifarna/lua/assignments/teams/team_<id>.lua`), or null. Its meaning is the patch's (a league id, an era…) |
| `stadium_ids`, `stadium_custom_name` | stadiums of the team in the source (`teamstadiumlinks`) and the name it gives its stadium (`stadiumassignments`), or null |
| `captain_id`, `takers` | ids as in the database (`penalty`, `free_kick`, `long_free_kick`, `left_corner`, `right_corner`); they may point to players that are not in the package |
| `crowd` | `{flags?: {images: [4 zip paths], source_path, original?}, banner?: {image, source_path, original?}}` or null: the crowd's big flags (`flag_<id>.rx3`, one picture per flag) and the big banner of the stands (`banner_<id>.rx3`); only what the source game has |
| `chants[]?` | The team's selected recordings, each with `id`, `name` (null when the original label is unavailable), `sample_id`, `audio` (SPS member in the zip), `source_path` (SBS bank), `source_offset` (byte offset in that bank) and `uses` (each with `group`, `group_key`, `parameter_key`, `event_ids`, `dataset_id`, `row`). The team `source_id` is the source `sfx_team_id`. The recording itself is always included when selected, regardless of `includes_originals`. An omitted field or an empty array means no chants in the package. |
| `raw` | rows with this `teamid` (only the exported `teamplayerlinks`) + every `teamkits` row of the team |

The fonts, colors, `name_layout` and `collar` of a kit are the ones its source game **shows**. In the clean game that
is the kit's `teamkits` row. A patch may bring scripts that change them per team and kit (`assignKitDetails` in
`data/fifarna/lua/assignments/teams/team_<id>.lua`) and font files named after a team, a kit or a tournament
(`specifickitnumbers_<team>_<part>_<tournament>_<kit>.rx3`, `specificfont_<team>_<part>_<tournament>_<kit>.ttf`), which
the game uses before the font of the row. So `file` / `source_path` say which file draws it; `id` and `color` are only
the font and color numbers asked for, and two kits with the same `id` and `color` may have different files. Packages
made before 03/12/2026 have only what the row says (`raw.teamkits` always has the rows as stored).
The user may leave a team's font files out: its kits then have the font `id` and `color` without `file` /
`source_path` (the destination picks a font of its own).
`ink_color` is the color the number font file really shows (some club fonts ignore the palette index).

### Player

| field | meaning |
|---|---|
| `names` | `first`, `last`, `common`, `jersey` (edited names of the database win; accents kept) |
| `birthdate`, `birthdate_suspect` | ISO date; suspect = the same date is shared by more than 20% of the players (a placeholder) |
| `height`, `weight`, `preferred_foot` | as in the database (`right` / `left`) |
| `positions[]` | `{code, name}` of the preferred positions |
| `nationality_id` | nation id of the source (see `nations`) |
| `traits` | the trait keys the player has (bits of `trait1`/`trait2`: `leadership`, `finesse_shot`, ...) |
| `attributes` | ratings with neutral names (`acceleration`, `sprint_speed`, `finishing`, ..., `overall`, `potential`, `skill_moves`, `weak_foot`) |
| `appearance` | appearance codes as the game stores them (`headtypecode`, `hairtypecode`, `skintonecode`, ...) |
| `photo` | `{image, source_path, original?}` or null |
| `face` | `{files: {game path: {kind, file}}}` (kinds: `head`, `bump`, `face`, `eyes`, `hair`, `hairlod`; `bump` = `heads/head_<id>_bump.rx3`, the head's relief textures, only some faces have it) or null |
| `teams[]` | links to the teams of this package whose roster has the player: `team_id`, `jersey_number`, `position`, `position_name` |
| `raw` | rows with this `playerid` (every `teamplayerlinks` row of the source, too) + the `playernames` rows of its names |

### Generic parts

`generic_parts`: the source game's generic eyes and hair that a player drawn from codes uses (the game shows the
generic part of the player's `eyecolorcode` / `hairtypecode`; a patch may change these files or add codes of its
own). The codes of the exported players without a `face` (a generic head) and of those whose `face` lacks its
eyes, its hair or its hair seen from afar (hair code 0 = no hair: none). Optional (packages made before it have
none; packages made before 28/11/2026 have only the codes of the faces that lack a part). The user may leave a
player's generic eyes, hair or beard out: its code is then not taken for him.

| field | meaning |
|---|---|
| `eyes` | `{"<eyecolorcode>": {file, source_path}}` (`heads/eyes_<code>_1_textures.rx3`) |
| `hair` | `{"<hairtypecode>": {files: {hair, hair_textures, hairlod?}}}` (`hair/hair_<code>_1_0.rx3`, `hair_<code>_1_textures.rx3`, `hairlod/hairlod_<code>_1_0.rx3`) |
| `hairlod` | `{"<hairtypecode>": {file, source_path}}` (`hairlod/hairlod_<code>_1_0.rx3`): faces that have their own hair but not the hair seen from afar |
| `beard` | `{"<facialhairtypecode>": {files: {"<eyebrow>_<sideburns>_<beard color>_<skin type>_<skin tone>": file}}}` (`faces/face_0_1_0_<eyebrowcode>_<sideburnscode>_<facialhaircolorcode>_<facialhairtypecode>_<skintypecode>_<skintonecode>_textures.rx3`): the skin of a generic head, with the beard drawn in. Only beards FIFA 14 itself lacks (codes above 7) worn by an exported generic head; every file the source has of that code. Optional (older packages have none) |

### Nation

The countries picked on their own and every country referenced by the leagues, teams, players and stadiums.

| field | meaning |
|---|---|
| `name` | the `nations` row's name |
| `names` | `database`, `full`, `abbr3` (language database; missing ones left out) |
| `national_team_id`, `confederation`, `top_tier` | from the `nations` row |
| `league_ids` | every league of the country in the source (`leagues.countryid`; not only the exported ones) |
| `flag` | `{image, source_path, original?}` of the big flag (`flags512x512`) |
| `flag_files` | the other flag files of the game (`cardflags`, `countryflags`, `miniflags`), only with originals |
| `raw` | rows with this `nationid` (`nations`, `audionation` = commentary and crowd sound regions, `rowteamnationlinks`) |

### Stadium

The stadiums of the exported teams (when the export asked for them; a stadium shared by teams goes once).

| field | meaning |
|---|---|
| `names` | `database` (the `stadiums` row), `full` (language database) |
| `capacity`, `year_built`, `country_nation_id`, `home_team_id` | from the `stadiums` row (`home_team_id` null = no home team) |
| `team_ids` | every team that plays there in the source |
| `conditions[]` | `{time_of_day, rain, snow}`: the times of day the stadium offers (`1` = day, `3` = night) and, for each, whether rain and snow are allowed (both false = clear sky only). From `timeofday1..4` and `tod1weather..4` of the `stadiums` row (weather bit 1 = rain, bit 2 = snow; time `5` = unused slot, left out) |
| `pictures[]` | `{variant, image, source_path, original?}`: the menu pictures, cut to the part the screen draws |
| `files` | `{game path: zip path}` of the scene: model (where the substitutes sit are markers inside it), textures, the variants some patches add per home team (`specificstadium_*`), crowd placement, the glares of the floodlights (`fx/glares_*`; the `.lnx` is a text that names its effect `glares_<id>_<n>`) and the light beams (`volumefx_*`, only some stadiums) |
| `dressings[]` | `{image, source_path, original?, tournament}`: the dressing files a patch's stadium script names after the stadium, for any team (`specifictournament_0_<tournament>_<stadium>.rx3`; `tournament` null = any): the picture of the stadium's "tournament" part (banners on the stands), one texture in the layout of the game's `tournament_<competition>_0.rx3` (1024x512 in the game). Empty in the clean game |
| `lighting` | zip path of the stadium's light and sky settings, or null when the source has none: `{time of day: {field: values}}` with the fields of the record `stadiumdb/stad_<id>_<time of day>` of `data/rendering.cdb` (or `data/rendering_patch.cdb`, which goes over it): `weather_<dry, overcast, rain, snow>` = the light set, `env_*` = groups of four numbers with the sky |
| `technical_areas` | zip path of the areas of the stadium's coaches, or null when the source has none for it (the game then uses its default ones): `{home, away, warmup_home, warmup_away}`, each `[x1, y1, x2, y2]` in cm: x along the sideline from the middle of the pitch, y across it from its center (the sideline is at -3400, or 3400 on the other side). From `data/attribdb2/attribdb.vlt` and `.bin` |
| `raw` | rows with this `stadiumid` (`stadiums`, `teamstadiumlinks`, `audiostadium`; not fixtures or saves) |

### Adboard

The board files picked on their own (the ones of the exported teams and leagues are in their `adboards`, when
`includes_adboards`).

| field | meaning |
|---|---|
| `name` | the file name without `.rx3` (the id of the board in the source) |
| `kind` | `game`: one of the game's own boards, `adboard_<number>_<group>.rx3` (`number`, `group`; the game picks it by competition from a table of its executable). `specific`: a file a patch's stadium script names, `specificadboard_<team>_<tournament>_<stadium>_<variant>.rx3` (`team`, `tournament`, `stadium`, `variant`; 0 = any) |
| `image`, `source_path`, `original?` | the picture decoded, where it was read and the file as the game reads it |

A board picture is 512x1024 in the game: 16 bands of 512x64, one ad per band (top to bottom). Teams' and leagues'
`adboards` are left empty when `includes_adboards` is false, or when the user left that team's or league's boards
out.

### Formation

The rows of the `formations` table picked on their own (a team's formation goes inside the team, in its
`formation`). Missing in packages made before them: read as an empty list.

| field | meaning |
|---|---|
| `source_id` | the `formationid` of the row in the source |
| `name`, `base` | `formationname` and `relativeformationid` (which of the source's generic formations it is) |
| `shared` | true for a row of team -1 (a formation any team may point at, `teamformationteamstylelinks`) |
| `team_id` | the team the row belongs to (`teamid`), null for a shared one |
| `team_ids` | the source's teams that play it (the ones whose team `formation` is this row) |
| `positions` | the 11 places, as in the team's `formation`: `{code, name, x, y}`, 0-1 with the own goal at y 0 |
| `row` | every column of the row but `teamid` and `formationid` (roles, run directions, offsets…) |

### Equipment (boots, gloves, balls)

The boots, goalkeeper gloves and balls picked on their own, plus (when `includes_equipment` is true) the boots
(`players.shoetypecode`) and goalkeeper gloves (`players.gkglovetypecode`) the exported players wear and the balls
(`teams.balltype`) of the exported teams, once each, except the ones the user left out of a player or team (code 0 = none, left out). Missing in packages made before them:
read as empty lists.

| field | meaning |
|---|---|
| `source_id` | the code in the source (the value of the players / teams column) |
| `name` | its name in the language database (`CreatePlayerBoot_<code>`, `GkGlovePattern_<code>`, `BallName_<code>`), null when the source has none |
| `files` | `{game path: zip path}` of every file of that code as the source has it: boot `shoe_<code>.rx3` + `shoe_<code>_<design>_textures.rx3`, glove `gkglove_<code>.rx3` + `gkglove_<code>_textures.rx3`, ball `ball_<code>.rx3` + `ball_<code>_textures.rx3` + the match settings picture `data/ui/artassets/settingsimg/ball_<code>.big` |
| `picture?` | balls: `{image, source_path, original?}` of the match settings picture, decoded |
| `raw` | boots: the `playerboots` rows of the code; balls: the `teamballs` rows; gloves: none |

### Look (generic eyes, hair, beards and kit fonts picked on their own)

Generic eyes, hair and beards and kit fonts the user picked on their own, as the source game has them (a patch may
change the game's or add codes of its own). The ones the exported players and kits use go in `generic_parts` and in
the kits (`file` of each font), not here; a code may be in both. Missing in packages made before them: read as empty
lists.

| field | meaning |
|---|---|
| `source_id` | the code in the source: `eyecolorcode` (eyes), `hairtypecode` (hair), `facialhairtypecode` (beards), the font id of `numberfonttype` / `shortsnumberfonttype` (number fonts) or of `jerseynamefonttype` (name fonts) |
| `name` | name fonts: the font's family name, when the file has one; else null |
| `files` | `{game path: zip path}` of every file of that code as the source has it: eyes `heads/eyes_<code>_1_textures.rx3`; hair `hair/hair_<code>_1_0.rx3` + `hair_<code>_1_textures.rx3` (+ `hairlod/hairlod_<code>_1_0.rx3`); beard every `faces/face_0_1_0_<eyebrowcode>_<sideburnscode>_<facialhaircolorcode>_<code>_<skintypecode>_<skintonecode>_textures.rx3`; number font every `kitnumbers/kitnumbers_<code>_<color>.rx3` (one per color code); name font `jerseyfonts/font_<code>.ttf` |
| `raw` | none (`{}`) |

## Versions

Adding optional fields keeps `format_version`. Changing or removing a field raises it.

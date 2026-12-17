# FIFA Patch Extractor

by: Bruno Sajermann

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/brunosajermann)

*Versão em português [mais abaixo](#português).*

A desktop app for people who **make their own patches**. Point it at a **FIFA 14 (PC)** installation — clean or with
a patch installed — browse everything the game has, pick what you want and export it as a single, documented
**package** (`.fifapkg.zip`): the database rows, the names in every language, and the files that go with them
(crests, kits, faces, photos, flags, stadiums, advertising boards, boots, gloves and balls).

The goal is to make the game's and the patches' data **easy to reuse**: instead of digging through `.big` archives
and database tables by hand, you get a clean package that a patch-making tool (or your own script) can read and turn
into a new patch.

The interface is available in Portuguese (Brazil) and English, with light and dark themes.

> [!IMPORTANT]
> **No game and no patch is included.** This repository and its releases contain no file from FIFA 14 or from any
> patch. You need your own copy of the game, and of any patch you want to read, **obtained legally**. The app only
> reads the installation you point it at.
>
> **You are responsible for what you do with the exported content.** The authors of this project are not
> responsible for any redistribution of game or patch content by users. Content from patches made by other people
> belongs to its authors: ask for permission when needed and keep their credits when you share it.
>
> Independent fan-made tool. Not affiliated with, sponsored or endorsed by Electronic Arts or FIFA; "FIFA" and
> "EA SPORTS" are trademarks of their respective owners.

## What it does

- **Reads the game as it is installed**: loose files and the game's `.big` archives, the main database and its
  language databases. Works with a clean game or with any patch on top. **The game folder is only read, never
  written.**
- **One screen for each kind of data**, each with a detail page:
  - **Countries**: names in every language, flags, commentary and crowd settings.
  - **Leagues**: names, logo, teams, advertising boards.
  - **Teams**: names, crest, kits (with a 3D preview of a player wearing them), squad, formation, stadium, crowd
    flags and banner, advertising boards.
  - **Players**: names, photo, ratings, appearance, boots and gloves, real face (with a 3D preview).
  - **Stadiums**: names, menu pictures and a 3D preview; the scene files and lighting go into the package.
  - **Advertising boards**, **boots**, **gloves** and **balls**.
  - The raw database row of every item, column by column.
- **Fast lists**: paged, filtered and sorted, with the state of every screen kept in the address bar.
- **Export basket** across the screens: a league brings its teams, a team brings its squad (or only the players you
  tick), a player can go alone. You choose what goes along (stadiums, boards, boots/gloves/balls, original files).
  Baskets can be saved under a name and opened again later.
- **Credits in the package**: type the patch name and a link to its authors, and they travel with the package.

## The package

The package keeps every value **exactly as the source game has it**. The extractor does not know, and does not care,
which tool will read it: converting codes, names or pictures for another game or another patch is the job of
whoever imports the package. That keeps the package neutral and reusable by any tool.

The format is open and documented in [PACKAGE_FORMAT.md](PACKAGE_FORMAT.md).

## Requirements

- Windows 10 or 11 (64-bit)
- Your own installation of **FIFA 14 for PC**, clean or with a patch

## Download

Get the latest version on the [Releases](../../releases) page: the **installer** (`…_x64-setup.exe`) or the
**portable** zip (unzip and run `fifa-patch-extractor.exe`). Open the app, choose the game folder and browse.

## Development

Python 3.12+ and Node 22+:

```
start.bat
```

or by hand: `python -m fpxapi` in `backend/` (API on http://localhost:8772) and `npm run dev` in `frontend/`
(http://localhost:5176).

`start.bat` prepares the Windows audio preview decoder on the first run. For manual development setup, run
`python tools/prepare_audio_decoder.py` from the repository root. Exporting selected chants works independently
of the preview decoder.

- `core/fpx/` — reading the game (no web): `gamefs` (loose files + BIG archives), `chunk`, `big`, `t3db` (database),
  `rx3`, `images`, `kitfonts`, `fifa14` (where everything lives in FIFA 14) and `package` (the export).
- `backend/fpxapi/` — FastAPI: lists, details, pictures, basket, saved selections, export jobs.
- `frontend/` — React + Vite + TypeScript + Tailwind + shadcn/ui; texts in `src/i18n/` (pt-BR and English).
- `desktop/` — Tauri packaging (see [desktop/README.md](desktop/README.md)).

Tests use a small invented game built by the tests themselves (`core/tests/fakegame.py`), never a real one:

```
cd core && python -m pytest -q
cd backend && python -m pytest -q
```

Before publishing, `python tools/check_clean.py` checks that no game file, absolute path or private note slipped
into the repository.

## License

GPL v3 with an attribution term — see [LICENSE](LICENSE) and [NOTICE](NOTICE). Suggestions and questions are
welcome in the Discussions tab ([CONTRIBUTING.md](CONTRIBUTING.md)).

---

## Português

Um app de computador para quem **faz os próprios patches**. Aponte para uma instalação do **FIFA 14 (PC)** — limpa ou
com patch — navegue por tudo o que o jogo tem, escolha o que quiser e exporte num único **pacote** documentado
(`.fifapkg.zip`): as linhas do banco, os nomes em todos os idiomas e os arquivos que vão junto (escudos, uniformes,
faces, fotos, bandeiras, estádios, placas de publicidade, chuteiras, luvas e bolas).

O objetivo é deixar os dados do jogo e dos patches **fáceis de reaproveitar**: em vez de garimpar arquivos `.big` e
tabelas do banco na mão, você recebe um pacote organizado que uma ferramenta de criar patches (ou um script seu)
consegue ler e transformar num patch novo.

A interface está em português (Brasil) e inglês, com tema claro e escuro.

> [!IMPORTANT]
> **Nenhum jogo e nenhum patch acompanha o app.** Este repositório e as versões publicadas não trazem nenhum arquivo
> do FIFA 14 nem de patch algum. Você precisa ter a sua cópia do jogo, e de cada patch que quiser ler,
> **adquirida de forma legal**. O app só lê a instalação que você indicar.
>
> **Você é responsável pelo que fizer com o conteúdo exportado.** Os autores deste projeto não se responsabilizam
> por nenhuma redistribuição de conteúdo do jogo ou de patches feita pelos usuários. O conteúdo de patches feitos
> por outras pessoas pertence aos seus autores: peça permissão quando for preciso e mantenha os créditos ao
> compartilhar.
>
> Ferramenta independente feita por fãs. Não é afiliada, patrocinada nem aprovada pela Electronic Arts nem pela
> FIFA; "FIFA" e "EA SPORTS" são marcas de seus respectivos donos.

### O que ele faz

- **Lê o jogo do jeito que está instalado**: arquivos soltos e os `.big` do jogo, o banco principal e os bancos de
  idioma. Funciona com o jogo limpo ou com qualquer patch por cima. **A pasta do jogo só é lida, nunca alterada.**
- **Uma tela para cada tipo de dado**, cada uma com página de detalhe:
  - **Países**: nomes em todos os idiomas, bandeiras, narração e torcida.
  - **Ligas**: nomes, logo, times, placas de publicidade.
  - **Times**: nomes, escudo, uniformes (com prévia 3D de um jogador vestindo), elenco, formação, estádio, bandeiras
    e faixa da torcida, placas de publicidade.
  - **Jogadores**: nomes, foto, atributos, aparência, chuteira e luva, face real (com prévia 3D).
  - **Estádios**: nomes, imagens dos menus e prévia 3D; os arquivos da cena e a iluminação vão no pacote.
  - **Placas de publicidade**, **chuteiras**, **luvas** e **bolas**.
  - A linha do banco de cada item, coluna por coluna.
- **Listas rápidas**: paginadas, com filtro e ordenação, e o estado de cada tela guardado no endereço.
- **Cesta de exportação** que atravessa as telas: a liga leva os times, o time leva o elenco (ou só os jogadores que
  você marcar), o jogador pode ir sozinho. Você escolhe o que vai junto (estádios, placas, chuteiras/luvas/bolas,
  arquivos originais). As cestas podem ser salvas com um nome e abertas depois.
- **Créditos no pacote**: informe o nome do patch e um link para os autores, e eles vão junto com o pacote.

### O pacote

O pacote leva cada valor **do jeito que o jogo de origem tem**. O extrator não sabe para qual ferramenta está
exportando: converter códigos, nomes ou imagens para outro jogo ou outro patch é trabalho de quem importa. Assim o
pacote fica neutro e qualquer ferramenta pode usar. O formato é aberto e está em [PACKAGE_FORMAT.md](PACKAGE_FORMAT.md).

### Requisitos e download

- Windows 10 ou 11 (64 bits) e a **sua** instalação do **FIFA 14 de PC**, limpa ou com patch.
- Baixe a versão mais nova na página [Releases](../../releases): o **instalador** (`…_x64-setup.exe`) ou o zip
  **portátil** (descompacte e abra o `fifa-patch-extractor.exe`). Abra o app, escolha a pasta do jogo e navegue.

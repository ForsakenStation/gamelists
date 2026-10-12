# AGENTS.md — ForsakenStation Gamelists

## Project Overview

This is a **data-only repository** containing EmulationStation/Batocera-compatible
`gamelist.xml` files for 96 retro gaming platforms. There is no application code,
build system, or test suite. Each platform has its own directory with a single
`gamelist.xml` file.

The data is consumed by EmulationStation-compatible frontends (e.g. Batocera,
RetroBat, ForsakenStation) to display game metadata in the UI.

## Repository Structure

```
gamelists/
  <platform>/gamelist.xml    # one per platform (96 total)
  README.md
  .gitignore
```

Platforms include: 3do, adam, advision, amiga500, amiga1200, amigacd32, amstradcpc,
apple2, atari2600, atari5200, atari7800, atari800, atarijaguar, atarilynx, atarist,
arduboy, bbcmicro, c64, cdi, colecovision, cps1, cps2, cps3, dreamcast, fds,
gamegear, intellivision, mame, mastersystem, msx1, msx2, neogeo, pico8, snes,
snes-msu1, xbox, zmachine, zx81, and many more.

Largest files: mame (~104k lines), amiga500 (~33k lines), atari800 (~22k lines),
snes (~21k lines). Total: ~386k lines across all files.

## Build / Lint / Test Commands

There are **no build, lint, or test commands**. This repository contains only XML
data files. Validation must be done manually or with external XML tools.

### Useful validation commands (not part of the repo, but helpful)

```bash
# Validate XML well-formedness for a single platform
xmllint --noout <platform>/gamelist.xml

# Validate all gamelist files
for f in */gamelist.xml; do xmllint --noout "$f" && echo "OK: $f"; done

# Count games in a platform
grep -c '<game>' <platform>/gamelist.xml

# Search for a game across all platforms
grep -rl '<name>Game Title</name>' */gamelist.xml
```

## XML Schema and Data Conventions

### Document structure

Every file follows the same structure:

```xml
<?xml version="1.0" encoding="utf-8"?>
<gameList>
	<game>
		<path>./relative/path/to/rom.zip</path>
		<name>Display Name</name>
		<desc>Game description text.</desc>
		<releasedate>YYYYMMDDTHHMMSS</releasedate>
		<developer>Developer Name</developer>
		<publisher>Publisher Name</publisher>
		<genre>Genre / Sub-genre</genre>
		<players>1-2</players>
		<rating>0.8</rating>
	</game>
</gameList>
```

### Field reference

| Field         | Required | Format / Notes                                        |
|---------------|----------|-------------------------------------------------------|
| `<path>`      | Yes      | Relative path starting with `./`, typically `.zip`    |
| `<name>`      | Yes      | Display name. Non-games use `ZZZ(notgame):#NONGAME`  |
| `<desc>`      | No       | Free-text description. May be multi-line. Supports `lang` attribute for translations. |

Only `<path>` and `<name>` are present on every entry. All other fields are optional
and may be omitted entirely (not left as empty tags).

### Multi-language support (translations)

The `<desc>` element supports an optional `lang` attribute for translations:

```xml
<game>
    <path>./rom.zip</path>
    <name>Mega Man 2</name>
    <desc lang="en">Classic action platformer game.</desc>
    <desc lang="es">Clásico juego de acción y plataformas.</desc>
    <desc lang="fr">Jeu d'action et de plateforme classique.</desc>
    <desc lang="de">Klassisches Action-Plattform-Spiel.</desc>
    <releasedate>19881224T000000</releasedate>
    <developer>Capcom</developer>
    <publisher>Capcom</publisher>
    <genre>Action / Platformer</genre>
    <players>1</players>
    <rating>0.95</rating>
</game>
```

**Language codes:** Use ISO 639-1 codes (`en`, `es`, `fr`, `de`, `it`, `pt`, `ja`, `ko`, `zh`, etc.)

**Field order with translations:** When adding multiple `<desc>` elements with `lang`, place them consecutively after `<name>` and before `<releasedate>`.

**Note:** The `lang` attribute is a non-standard extension. Frontends that don't support it will display the first `<desc>` found or all of them concatenated.

### XML encoding rules

- File encoding is **UTF-8** (`<?xml version="1.0" encoding="utf-8"?>`)
- Apostrophes in text: encoded as `&apos;`
- Ampersands in text: encoded as `&amp;`
- Quotes in text: encoded as `&amp;quot;` (double-encoded through `&amp;`)
- Angle brackets in text: use standard XML entities (`&lt;`, `&gt;`)
- No CDATA sections are used; all special characters are entity-encoded

### Formatting rules

- **Indentation:** One tab character per level
- **Element nesting:** `<gameList>` > `<game>` > field elements (3 levels)
- **No trailing whitespace** on lines
- **No blank lines** between `<game>` entries
- **No self-closing tags** — omit optional fields entirely rather than using `<field/>`
- **No attributes** on any elements (except `<desc lang="...">` for translations)
- Last line: `</gameList>` with no trailing newline in most files

### Path conventions

- Paths are relative, always starting with `./`
- ROM files are typically `.zip` archives
- Subdirectories within a platform categorize ROMs:
  - `./- Aftermarket -/` — homebrew/aftermarket releases
  - `./- Alternates -/` — alternate versions
  - `./- Japan -/`, `./- USA -/`, etc. — region-specific
  - `./` (root) — primary/canonical versions

### Non-game entries

Test suites, BIOS files, and utilities use a special name format:
```xml
<name>ZZZ(notgame):#NONGAME</name>
```
This sorts them to the end of the list and marks them for filtering.

## Editing Guidelines

1. **Preserve existing formatting** — use tabs for indentation, match the existing
   style exactly. Do not reformat or re-indent files.

2. **Keep field order consistent** — follow this order within `<game>`:
   `path`, `name`, `desc` (with optional `lang` variants), `releasedate`, `developer`, `publisher`, `genre`,
   `players`, `rating`.

3. **Omit unknown fields** — do not add empty tags. If a value is unknown, omit
   the element entirely.

4. **Entity-encode special characters** — always encode `&`, `'`, `"`, `<`, `>`
   in text content using XML entities.

5. **Add translations with lang attribute** — use multiple `<desc lang="xx">` elements
   after `<name>`. Place English (`en`) first as fallback. Use ISO 639-1 codes.

6. **Do not add XML comments** — the existing files contain no comments.

7. **File size awareness** — some files are very large (mame: 104k lines). Avoid
   loading entire files into memory when only searching or appending.

8. **One game per `<game>` block** — each ROM variant gets its own entry, even if
   it shares metadata with another variant (e.g. NTSC vs PAL).

9. **Alphabetical ordering** — games within a platform are generally ordered
   alphabetically by `<path>`, grouped by subdirectory.

## Git Conventions

- Branch: `main`
- Commit messages are brief and descriptive: `Add more gamelist and data`
- No CI/CD pipeline — commits go directly to main
- No pull request workflow currently in use

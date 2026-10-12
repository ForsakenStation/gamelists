#!/usr/bin/env python3
"""
Gamelist Translator - Translate game descriptions using LLMs

Usage:
    python translate_gamelist.py dreamcast/gamelist.xml --target-langs es fr de
    python translate_gamelist.py dreamcast/gamelist.xml --provider ollama --model llama3
    python translate_gamelist.py dreamcast/gamelist.xml --dry-run

Environment variables:
    OPENAI_API_KEY      - For OpenAI API
    ANTHROPIC_API_KEY   - For Anthropic API
"""

import argparse
import os
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

LLM_PROVIDERS = ["openai", "anthropic", "ollama", "prompt"]


@dataclass
class Game:
    path: str
    name: str
    description_en: Optional[str]
    releasedate: Optional[str]
    developer: Optional[str]
    publisher: Optional[str]
    genre: Optional[str]
    players: Optional[str]
    rating: Optional[str]
    translations: dict  # lang -> translated text


@dataclass
class Config:
    provider: str = "openai"
    model: str = "gpt-4o-mini"
    target_langs: list = None  # type: ignore[assignment]
    dry_run: bool = False
    batch_size: int = 10
    backup: bool = True


def parse_gamelist(filepath: str) -> list[Game]:
    """Parse gamelist.xml and return list of Game objects."""
    tree = ET.parse(filepath)
    root = tree.getroot()

    games = []
    for game_elem in root.findall("game"):
        # Helper to get element text safely
        def get_text(elem: Optional[ET.Element]) -> Optional[str]:
            return elem.text if elem is not None else None

        # Get English description (first <desc> without lang, or with lang="en")
        desc_en = None
        translations = {}

        for desc_elem in game_elem.findall("desc"):
            lang = desc_elem.get("lang", "en")
            text = desc_elem.text or ""
            if lang == "en":
                desc_en = text
            else:
                translations[lang] = text

        game = Game(
            path=get_text(game_elem.find("path")) or "",
            name=get_text(game_elem.find("name")) or "",
            description_en=desc_en,
            releasedate=get_text(game_elem.find("releasedate")),
            developer=get_text(game_elem.find("developer")),
            publisher=get_text(game_elem.find("publisher")),
            genre=get_text(game_elem.find("genre")),
            players=get_text(game_elem.find("players")),
            rating=get_text(game_elem.find("rating")),
            translations=translations,
        )
        games.append(game)

    return games


def build_prompt(game: Game, platform: str, target_langs: list[str]) -> str:
    """Build prompt for LLM translation."""
    genre = game.genre or "Unknown"

    prompt = f"""Plataforma: {platform}
Género: {genre}

Game original:
<path>{game.path}</path>
<name>{game.name}</name>
<desc>{game.description_en or "(sin descripción)"}</desc>
<releasedate>{game.releasedate or "N/A"}</releasedate>
<developer>{game.developer or "N/A"}</developer>
<publisher>{game.publisher or "N/A"}</publisher>
<genre>{genre}</genre>
<players>{game.players or "N/A"}</players>
<rating>{game.rating or "N/A"}</rating>

Traduce la descripción a los siguientes idiomas: {", ".join(target_langs)}
Mantén el inglés original como fallback.

Devuelve SOLO los tags <desc lang="xx"> uno por línea, sin otro XML.
Ejemplo de formato de salida:
<desc lang="en">English text...</desc>
<desc lang="es">Texto en español...</desc>
<desc lang="fr">Texte en français...</desc>

Traducción:"""

    return prompt


def call_llm(
    prompt: str, config: Config, game_name: str = "", filepath: str = ""
) -> dict[str, str]:
    """Call LLM API and return translations."""
    translations: dict[str, str] = {}
    text = ""

    if config.provider == "openai":
        try:
            from openai import OpenAI

            client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
            response = client.chat.completions.create(
                model=config.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
            )
            text = response.choices[0].message.content
        except ImportError:
            print("Error: openai library not installed. Run: pip install openai")
            sys.exit(1)
        except Exception as e:
            print(f"Error calling OpenAI: {e}")
            sys.exit(1)

    elif config.provider == "anthropic":
        try:
            import anthropic

            client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
            response = client.messages.create(
                model=config.model,
                max_tokens=1024,
                messages=[{"role": "user", "content": prompt}],
            )
            text = response.content[0].text
        except ImportError:
            print("Error: anthropic library not installed. Run: pip install anthropic")
            sys.exit(1)
        except Exception as e:
            print(f"Error calling Anthropic: {e}")
            sys.exit(1)

    elif config.provider == "ollama":
        import requests

        try:
            response = requests.post(
                "http://localhost:11434/api/generate",
                json={
                    "model": config.model,
                    "prompt": prompt,
                    "stream": False,
                },
                timeout=120,
            )
            if response.status_code != 200:
                print(
                    f"Error: Ollama returned status {response.status_code}: {response.text[:200]}"
                )
                return {}
            text = response.json().get("response", "")
        except Exception as e:
            print(f"Error calling Ollama: {e}")
            return {}

    elif config.provider == "prompt":
        # Save prompt to file for later processing
        if filepath:
            prompt_file = filepath + ".prompts.txt"
            with open(prompt_file, "a", encoding="utf-8") as f:
                f.write(f"\n--- GAME: {game_name} ---\n")
                f.write(prompt)
                f.write("\n")
            print(f"  Prompt saved to {prompt_file}")
        return {}  # Don't wait for input, just save

    # Parse translations from response
    for line in text.strip().split("\n"):
        line = line.strip()
        if line.startswith("<desc lang=") and ">" in line:
            # Extract lang and content
            parts = line.split(">", 1)
            if len(parts) == 2:
                lang_attr = parts[0].replace("<desc lang=", "").strip('"')
                content = parts[1].replace("</desc>", "").strip()
                translations[lang_attr] = content

    return translations


def translate_games(
    games: list[Game], platform: str, config: Config, filepath: str
) -> list[Game]:
    """Translate games in batches with progress saving."""
    # Filter games that need translation
    games_to_translate = [
        g
        for g in games
        if g.description_en
        and not any(lang in g.translations for lang in config.target_langs)
    ]

    # Load progress if resuming
    start_batch = 0
    progress_file = filepath + ".progress"
    if os.path.exists(progress_file):
        with open(progress_file, "r") as f:
            start_batch = int(f.read().strip())
        print(f"Resuming from batch {start_batch + 1}")
        # Mark already translated games
        for g in games_to_translate[: start_batch * config.batch_size]:
            for lang in config.target_langs:
                if lang in g.translations:
                    pass

    total_batches = (
        len(games_to_translate) + config.batch_size - 1
    ) // config.batch_size
    print(f"Games to translate: {len(games_to_translate)}/{len(games)}")
    print(f"Total batches: {total_batches}")

    for i in range(
        start_batch * config.batch_size, len(games_to_translate), config.batch_size
    ):
        batch = games_to_translate[i : i + config.batch_size]
        batch_num = i // config.batch_size + 1
        print(f"\n[{batch_num}/{total_batches}] Processing batch...")

        for game in batch:
            # Check if any target lang is missing
            missing_langs = [
                lang for lang in config.target_langs if lang not in game.translations
            ]

            if not missing_langs:
                continue

            print(f"  Translating: {game.name[:50]}...")

            if config.dry_run:
                print(f"    [DRY RUN] Would translate to: {missing_langs}")
                continue

            prompt = build_prompt(game, platform, missing_langs)
            translations = call_llm(prompt, config, game.name, filepath)

            # Update game translations
            for lang, text in translations.items():
                game.translations[lang] = text

        # Save progress after each batch
        if not config.dry_run:
            with open(progress_file, "w") as f:
                f.write(str(batch_num))
            # Save partial XML
            write_gamelist_partial(filepath, games, config, len(games_to_translate))
            print(f"  [PROGRESS SAVED] Batch {batch_num}/{total_batches}")

        # Rate limiting - be nice to the API
        if not config.dry_run and i + config.batch_size < len(games_to_translate):
            import time

            time.sleep(1)

    # Clean up progress file when done
    if not config.dry_run and os.path.exists(progress_file):
        os.remove(progress_file)
        print("\nTranslation complete! Progress file removed.")

    return games


def write_gamelist_partial(
    filepath: str,
    games: list[Game],
    config: Config,
    total_games: int = None,  # type: ignore[assignment]
):
    """Write games back to gamelist.xml (partial/ incremental)."""
    # Build XML
    root = ET.Element("gameList")

    for game in games:
        game_elem = ET.SubElement(root, "game")

        # Add path
        path_elem = ET.SubElement(game_elem, "path")
        path_elem.text = game.path

        # Add name
        name_elem = ET.SubElement(game_elem, "name")
        name_elem.text = game.name

        # Add English description (original or from translations)
        desc_text = game.description_en
        if not desc_text and "en" in game.translations:
            desc_text = game.translations["en"]

        if desc_text:
            desc_elem = ET.SubElement(game_elem, "desc")
            desc_elem.text = desc_text
            desc_elem.set("lang", "en")

        # Add other translations
        for lang, text in game.translations.items():
            if lang == "en":
                continue  # Already added
            desc_elem = ET.SubElement(game_elem, "desc")
            desc_elem.text = text
            desc_elem.set("lang", lang)

        # Add other fields
        for field, value in [
            ("releasedate", game.releasedate),
            ("developer", game.developer),
            ("publisher", game.publisher),
            ("genre", game.genre),
            ("players", game.players),
            ("rating", game.rating),
        ]:
            if value:
                elem = ET.SubElement(game_elem, field)
                elem.text = value

    # Write to temp file then rename (atomic)
    tree = ET.ElementTree(root)
    ET.indent(tree, space="\t")
    temp_path = filepath + ".tmp"
    tree.write(temp_path, encoding="utf-8", xml_declaration=True)
    os.replace(temp_path, filepath)


def write_gamelist(filepath: str, games: list[Game], config: Config):
    """Write games back to gamelist.xml."""
    # Backup original
    if config.backup and not config.dry_run:
        import shutil

        backup_path = filepath + ".bak"
        shutil.copy(filepath, backup_path)
        print(f"Backup created: {backup_path}")

    # Build XML
    root = ET.Element("gameList")

    for game in games:
        game_elem = ET.SubElement(root, "game")

        # Add path
        path_elem = ET.SubElement(game_elem, "path")
        path_elem.text = game.path

        # Add name
        name_elem = ET.SubElement(game_elem, "name")
        name_elem.text = game.name

        # Add English description (original or from translations)
        desc_text = game.description_en
        if not desc_text and "en" in game.translations:
            desc_text = game.translations["en"]

        if desc_text:
            desc_elem = ET.SubElement(game_elem, "desc")
            desc_elem.text = desc_text
            desc_elem.set("lang", "en")

        # Add other translations
        for lang, text in game.translations.items():
            if lang == "en":
                continue  # Already added
            desc_elem = ET.SubElement(game_elem, "desc")
            desc_elem.text = text
            desc_elem.set("lang", lang)

        # Add other fields
        for field, value in [
            ("releasedate", game.releasedate),
            ("developer", game.developer),
            ("publisher", game.publisher),
            ("genre", game.genre),
            ("players", game.players),
            ("rating", game.rating),
        ]:
            if value:
                elem = ET.SubElement(game_elem, field)
                elem.text = value

    # Write to file
    tree = ET.ElementTree(root)
    ET.indent(tree, space="\t")

    if config.dry_run:
        print("\n[DRY RUN] Would write XML:")
        tree.write(sys.stdout, encoding="unicode", xml_declaration=True)
    else:
        tree.write(filepath, encoding="utf-8", xml_declaration=True)
        print(f"\nWritten to: {filepath}")


def main():
    parser = argparse.ArgumentParser(description="Translate gamelist.xml descriptions")
    parser.add_argument("gamelist", help="Path to gamelist.xml file")
    parser.add_argument(
        "--target-langs",
        nargs="+",
        default=["es"],
        help="Target language codes (default: es)",
    )
    parser.add_argument(
        "--provider",
        choices=LLM_PROVIDERS,
        default="openai",
        help="LLM provider (default: openai)",
    )
    parser.add_argument(
        "--model", default=None, help="Model name (default varies by provider)"
    )
    parser.add_argument(
        "--batch-size", type=int, default=10, help="Games per batch (default: 10)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Don't actually translate, just show what would happen",
    )
    parser.add_argument(
        "--no-backup", action="store_true", help="Don't create backup of original file"
    )

    args = parser.parse_args()

    # Validate file
    if not os.path.exists(args.gamelist):
        print(f"Error: File not found: {args.gamelist}")
        sys.exit(1)

    # Get platform name from directory
    platform = Path(args.gamelist).parent.name

    # Config
    config = Config(
        provider=args.provider,
        model=args.model
        or (
            "gpt-4o-mini"
            if args.provider == "openai"
            else "claude-3-haiku"
            if args.provider == "anthropic"
            else "llama3"
        ),
        target_langs=args.target_langs,
        dry_run=args.dry_run,
        batch_size=args.batch_size,
        backup=not args.no_backup,
    )

    print(f"Platform: {platform}")
    print(f"Provider: {config.provider}/{config.model}")
    print(f"Target langs: {config.target_langs}")
    print(f"Dry run: {config.dry_run}")
    print("-" * 40)

    # Parse
    games = parse_gamelist(args.gamelist)
    print(f"Loaded {len(games)} games")

    # Translate
    games = translate_games(games, platform, config, args.gamelist)

    # Write final version
    write_gamelist(args.gamelist, games, config)


if __name__ == "__main__":
    main()

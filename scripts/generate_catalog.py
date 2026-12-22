#!/usr/bin/env python3
"""Genera un catàleg compacte a partir de les metadades de la KB."""

import argparse
import csv
import io
from pathlib import Path
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]


def compact(value):
    return " ".join(str(value).split())


def read_metadata(path):
    with path.open(encoding="utf-8-sig") as source:
        if source.readline().strip() != "---":
            raise ValueError(f"{path}: falta la capçalera YAML.")
        header = []
        for line in source:
            if line.strip() == "---":
                break
            header.append(line)
        else:
            raise ValueError(f"{path}: la capçalera YAML no està tancada.")
        metadata = yaml.safe_load("".join(header))
        if not isinstance(metadata, dict):
            raise ValueError(f"{path}: les metadades han de ser un mapa YAML.")
        title = metadata.get("title")
        if title is None:
            for line in source:
                if line.startswith("# "):
                    title = line[2:].strip()
                    break
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"{path}: falta un títol vàlid.")
        tags = metadata.get("tags", [])
        if not isinstance(tags, list) or any(
            not isinstance(tag, (str, int, float)) or isinstance(tag, bool)
            or not compact(tag) for tag in tags
        ):
            raise ValueError(f"{path}: tags ha de ser una llista de textos o nombres.")
        return compact(title), sorted({compact(tag) for tag in tags})


def generate_catalog(docs):
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(("path", "title", "tags"))
    for path in sorted(docs.rglob("*.md")):
        title, tags = read_metadata(path)
        writer.writerow((path.relative_to(docs).as_posix(), title, ", ".join(tags)))
    return output.getvalue()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Comprova sense modificar fitxers.")
    arguments = parser.parse_args(argv)
    target = ROOT / "catalog.tsv"
    try:
        content = generate_catalog(ROOT / "docs")
        if arguments.check:
            if not target.is_file() or target.read_text(encoding="utf-8") != content:
                print("Catàleg absent o desactualitzat. Executeu: "
                      "uv run --locked python scripts/generate_catalog.py", file=sys.stderr)
                return 1
            print("El catàleg està actualitzat.")
        else:
            target.write_text(content, encoding="utf-8")
            print("Catàleg generat: catalog.tsv")
    except (OSError, ValueError, yaml.YAMLError) as error:
        print(f"No s'ha pogut generar el catàleg: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

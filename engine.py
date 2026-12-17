#!/usr/bin/env python3
"""JSON bridge used by the macOS app and a standalone batch exporter."""
import argparse
import json
from pathlib import Path
import sys

from plotmech.model import read_book
from plotmech.render import atomic_write, compile_pdf, source_for


def request(data):
    action = data["action"]
    if action not in ("compile", "source"):
        raise ValueError("Expected action 'source' or 'compile'.")
    source = source_for(data["sheet"])
    if action == "compile":
        atomic_write(data["output"], compile_pdf(source))
    return {"source": source}


def main():
    if len(sys.argv) == 1:
        try:
            response = request(json.load(sys.stdin))
        except (ValueError, KeyError, TypeError, OSError, ArithmeticError) as error:
            response = {"error": str(error)}
        print(json.dumps(response))
        return
    parser = argparse.ArgumentParser(description="Export a PlotMech worksheet to a standalone PDF or LaTeX file.")
    parser.add_argument("workbook", type=Path)
    parser.add_argument("output", type=Path, help="Destination ending in .pdf or .tex")
    parser.add_argument("--sheet", type=int, default=1, help="Sheet number, starting at 1")
    args = parser.parse_args()
    try:
        sheets = read_book(args.workbook)
        if not 1 <= args.sheet <= len(sheets):
            parser.error(f"Choose a sheet from 1 to {len(sheets)}.")
        source = source_for(sheets[args.sheet - 1])
        extension = args.output.suffix.lower()
        if extension not in (".pdf", ".tex"):
            parser.error("Use .pdf or .tex for the output file.")
        atomic_write(args.output, compile_pdf(source) if extension == ".pdf" else source.encode("utf-8"))
    except (ValueError, OSError, ArithmeticError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

"""Generate, merge and compile LaTeX without relying on a desktop toolkit."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from .latex import generate
from .model import validate_sheet

BEGIN = "% BEGIN PLOTMECH DATA"
END = "% END PLOTMECH DATA"


def split_source(text):
    """Keep custom text on either side of the marker lines byte-for-byte."""
    lines = text.splitlines(keepends=True)
    markers = [(i, s.strip()) for i, s in enumerate(lines) if s.strip() in (BEGIN, END)]
    if [value for i, value in markers] != [BEGIN, END]:
        raise ValueError(f"Linked mode needs exactly one pair of marker lines:\n{BEGIN}\n{END}\n"
                         "Restore the markers or switch to Manual to compile as written.")
    start, end = markers[0][0] + 1, markers[1][0]
    return "".join(lines[:start]), "".join(lines[start:end]), "".join(lines[end:])


def source_for(sheet):
    validate_sheet(sheet)
    if sheet["mode"] == "manual":
        if not sheet["source"].strip():
            raise ValueError("The manual LaTeX document is empty.")
        return sheet["source"]
    generated = generate(sheet)
    if sheet["mode"] == "generated":
        return generated
    before, _, after = split_source(sheet["source"])
    return before + split_source(generated)[1] + after


def compile_pdf(source):
    """Return a fresh PDF, or raise without replacing a previous result."""
    program = shutil.which("pdflatex")
    if not program and Path("/Library/TeX/texbin/pdflatex").is_file():
        program = "/Library/TeX/texbin/pdflatex"
    if not program:
        raise ValueError("pdfLaTeX was not found. Install TeX Live on Linux or MacTeX on macOS, then restart PlotMech.")
    with tempfile.TemporaryDirectory(prefix="plotmech-") as directory:
        folder = Path(directory)
        (folder / "profile.tex").write_text(source, encoding="utf-8")
        env = dict(os.environ, openin_any="p", openout_any="p")
        # A frozen helper's library path is for its own interpreter, not TeX.
        if "LD_LIBRARY_PATH_ORIG" in env:
            env["LD_LIBRARY_PATH"] = env.pop("LD_LIBRARY_PATH_ORIG")
        env.pop("TEXMFOUTPUT", None)
        try:
            result = subprocess.run(
                [program, "-no-shell-escape", "-interaction=nonstopmode",
                 "-halt-on-error", "-file-line-error", "profile.tex"],
                cwd=directory, env=env, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError("pdfLaTeX timed out after 120 seconds. Check loops or split the profile.") from exc
        pdf = folder / "profile.pdf"
        if result.returncode or not pdf.is_file():
            log = result.stdout.decode("utf-8", errors="replace")
            raise ValueError("pdfLaTeX failed.\n" + "\n".join(log.strip().splitlines()[-24:]))
        return pdf.read_bytes()


def atomic_write(path, data):
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(data)
            handle.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)

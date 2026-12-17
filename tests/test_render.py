import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from plotmech.model import auto_label, column_name, new_sheet, parse_color, read_book
from plotmech.render import BEGIN, END, atomic_write, source_for, split_source

ROOT = Path(__file__).resolve().parents[1]


class ProjectTests(unittest.TestCase):
    def test_colours(self):
        for text, value in [(" Red ", (204, 0, 0)), ("Green", (0, 153, 51)),
                            ("light_cyan", (15, 140, 207)), ("blue", (0, 0, 255)),
                            ("0, 12, 255", (0, 12, 255)), ("rgb(0,12,255)", (0, 12, 255)),
                            ("#000cff", (0, 12, 255)), ("Nblue", (25, 49, 152))]:
            self.assertEqual(parse_color(text), value)
        for text in ["00", "x", "256,1,1", "-1,1,2", "black!90", r"\danger"]:
            with self.assertRaises(ValueError):
                parse_color(text)

    def test_suggested_labels(self):
        self.assertEqual([auto_label(i, 7) for i in range(7)],
                         ["RC", "TS1", "I1", "TS2", "I2", "TS3", "PC"])
        self.assertEqual([column_name(i) for i in [0, 25, 26, 701, 702]], ["A", "Z", "AA", "ZZ", "AAA"])

    def test_linked_source(self):
        sheet = new_sheet()
        initial = source_for(sheet)
        sheet.update(mode="linked", source="% custom header\n" + initial + "% footer")
        sheet["cells"][2][1] = "-1.53"
        linked = source_for(sheet)
        self.assertTrue(linked.startswith("% custom header\n"))
        self.assertTrue(linked.endswith("% footer"))
        self.assertIn("{-1.53}", split_source(linked)[1])
        sheet.update(mode="manual", source=linked)
        sheet["cells"][2][1] = "invalid"
        self.assertEqual(source_for(sheet), linked)

    def test_missing_or_duplicate_markers(self):
        for source in [BEGIN, END + "\n" + BEGIN, BEGIN + "\n" + BEGIN + "\n" + END]:
            with self.assertRaisesRegex(ValueError, "marker"):
                split_source(source)

    def test_project_round_trip(self):
        sheets = [new_sheet("Sheet Ω"), new_sheet("Another")]
        sheets[0].update(mode="manual", source="custom")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "a.plotmech"
            atomic_write(path, json.dumps({"version": 1, "sheets": sheets}).encode())
            self.assertEqual(read_book(path), sheets)
            sheets[1]["cells"][1].append("extra")
            atomic_write(path, json.dumps({"version": 1, "sheets": sheets}).encode())
            with self.assertRaises(ValueError):
                read_book(path)

    def helper(self, action, sheet, output=None):
        data = {"action": action, "sheet": sheet, "output": str(output)}
        proc = subprocess.run([sys.executable, ROOT / "engine.py"], input=json.dumps(data),
                              capture_output=True, text=True, check=True)
        return json.loads(proc.stdout)

    def test_mac_helper(self):
        sheet = new_sheet()
        sheet["settings"].pop("ymin")
        sheet["settings"].pop("ymax")
        self.assertEqual(self.helper("source", sheet)["source"], source_for(sheet))
        sheet["cells"][1][1] = "2"
        self.assertIn("B2", self.helper("source", sheet)["error"])

    @unittest.skipUnless(shutil.which("pdflatex"), "requires pdfLaTeX")
    def test_bad_tex_does_not_replace_pdf(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "plot.pdf"
            sheet = new_sheet()
            self.assertIn("source", self.helper("compile", sheet, path))
            pdf = path.read_bytes()
            self.assertTrue(pdf.startswith(b"%PDF-"))
            sheet.update(mode="manual", source=r"\invalidcommand")
            self.assertIn("profile.tex", self.helper("compile", sheet, path)["error"])
            self.assertEqual(path.read_bytes(), pdf)

"""Regression cases for worksheet-to-LaTeX generation."""
from pathlib import Path
import shutil
import unittest

from plotmech.latex import generate, _offsets
from plotmech.model import read_book
from plotmech.render import compile_pdf, split_source


def reference():
    return read_book(Path(__file__).resolve().parents[1] / "examples/Reference.plotmech")[0]


def profile(*energies, **settings):
    cells = [["blue", "Path 0"]] + [["", str(x)] for x in energies]
    return {"cells": cells, "settings": settings}


class LatexTests(unittest.TestCase):
    def test_reference(self):
        _, data, _ = split_source(generate(reference()))
        self.assertIn("ymin=-26, ymax=8, ytick distance=5", data)
        self.assertIn(r"\definecolor{path2}{RGB}{15,140,207}", data)
        self.assertEqual(data.count(r"\Connector{"), 24)
        self.assertEqual(data.count(r"\Level{"), 25)
        self.assertEqual(data.count(r"\Level{black}"), 1)
        self.assertIn(r"\State{TS4}{1}", data)
        self.assertIn(r"\Energy{-24.0}", data)

    def test_paths_may_end_independently_and_unused_pairs_are_ignored(self):
        sheet = {"cells": [
            ["12,34,56", "", "", "", "#123456", ""],
            ["", "0", "", "", "Reactant", "0"],
            ["", "+2.35", "", "", "Product", "−3.56"],
            ["", "2e-2", "", "", "", ""],
        ]}
        _, data, _ = split_source(generate(sheet))
        self.assertIn(r"\definecolor{path0}{RGB}{12,34,56}", data)
        self.assertNotIn("path1", data)
        self.assertIn(r"\State{Product}{2}", data)
        self.assertIn(r"\Energy{-3.6}", data)
        self.assertIn(r"\Energy{2.4}", data)
        self.assertEqual(data.count(r"\Connector{path2}"), 1)

    def test_invalid_inputs_report_the_cell(self):
        for energies, where in [
            ([], "B2"), ([1], "B2"), (["", 1], "B2"), ([0, "", 3], "B3"),
            ([0, "2 kcal/mol"], "B3"), ([0, "NaN"], "B3"), ([0, "1e9999"], "B3"),
        ]:
            with self.subTest(energies=energies), self.assertRaisesRegex(ValueError, where):
                generate(profile(*energies))
        with self.assertRaisesRegex(ValueError, "C1"):
            generate({"cells": [["", "", "256,0,0", ""], ["", "", "", "0"]]})
        with self.assertRaisesRegex(ValueError, "B3"):
            generate({"cells": [["red", ""], ["", "0"], ["PC", ""]]})

    def test_plot_settings(self):
        sheet = profile(0, -3.455, ymin=-4, ymax=1, decimals=2, labels=False, line=4)
        _, data, _ = split_source(generate(sheet))
        self.assertIn(r"\def\LevelWidth{4pt}", data)
        self.assertIn("ymin=-4, ymax=1", data)
        self.assertNotIn(r"\State{", data)
        self.assertIn(r"\Energy{-3.46}", data)
        self.assertIn("{-3.455}", data)  # Only the printed annotation is rounded.
        sheet["settings"]["values"] = False
        self.assertNotIn(r"\Annotation{", split_source(generate(sheet))[1])
        sheet["settings"]["ymin"] = -3
        with self.assertRaisesRegex(ValueError, "y-axis"):
            generate(sheet)

    def test_crowded_labels_preserve_order_and_clearance(self):
        positions = [(0, False), (0, False), (1, True), (11, False), (26, True)]
        shifts = _offsets(positions, font=11, line=3)
        centres = [y + offset for (y, _), offset in zip(positions, shifts)]
        for a, b in zip(centres, centres[1:]):
            self.assertGreater(b - a, 13)
        for centre in centres:
            self.assertTrue(all(abs(centre - y) > 8 for y, _ in positions))

    def test_tied_energies_share_connectors_and_plateaus(self):
        sheet = {"cells": [["blue", "A", "green", "B"], ["", "0", "", "0"], ["", "2", "", "2"]]}
        _, data, _ = split_source(generate(sheet))
        self.assertIn(r"\Connector{path0}{1}{0}{1.5}{1}", data)
        self.assertIn(r"\Connector{path1}{1.5}{1}{2}{2}", data)
        self.assertIn(r"\Level{path0}{2}{2}{2.5}{2}", data)
        self.assertIn(r"\Level{path1}{2.5}{2}{3}{2}", data)

    def test_long_path_keeps_every_link(self):
        source = generate(profile(*range(101)))
        self.assertGreater(source.count(r"\begin{tikzpicture}"), 1)
        self.assertEqual(source.count(r"\Connector{"), 100)
        self.assertIn(r"\State{TS50}{0}", source)
        self.assertIn(r"\Energy{100.0}", source)

    @unittest.skipUnless(shutil.which("pdflatex"), "requires a local pdfLaTeX installation")
    def test_compile_escaped_labels_flat_profile_and_continuation_pages(self):
        sheet = profile(0, 0, 0, 0, width=5, decimals=0)
        sheet["cells"][2][0] = r"α ↔ ΔG‡ H₂O 50% & #_~^$\input{not-a-file}"
        source = generate(sheet)
        self.assertNotIn(r"\input{", source)
        self.assertGreater(source.count(r"\begin{tikzpicture}"), 1)
        self.assertTrue(compile_pdf(source).startswith(b"%PDF-"))

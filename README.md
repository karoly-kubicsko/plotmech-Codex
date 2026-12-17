# PlotMech

Create a Gibbs free energy profile from a spreadsheet, preview the actual PDF and export the plot or its standalone LaTeX source. The Linux and macOS apps use the same local plotting engine and exchange editable `.plotmech` workbooks.

![Linux worksheet with the three-path example and compiled PDF](docs/Linux.png)

## Start on Linux

On Debian or Ubuntu with Python 3.10 or later, install the downloaded package from the directory containing it.

```sh
sudo apt install ./plotmech_1.0.0_all.deb
plotmech
```

Alternatively, run from the extracted source directory.

```sh
sudo apt install python3-pyqt5 python3-pyqt5.qtsvg poppler-utils texlive-latex-extra texlive-pictures
./plotmech-linux
```

On other distributions install Python 3.10+, PyQt5 with QtSvg, Poppler's `pdfinfo` and `pdftocairo`, and TeX Live with pdfLaTeX, standalone, TikZ and PGFPlots 1.17 or newer. Run `python3 linux.py` with that Python installation. The Debian package can be rebuilt with `./packaging/build-deb.sh`.

Linux starts with an unsaved copy of the reference profile. Choose **New** for a blank workbook. To open a saved project directly, use **Open** or `./plotmech-linux path/to/book.plotmech`.

## Start on macOS

Download a prebuilt app from the latest successful [macOS build](https://github.com/karoly-kubicsko/plotmech-Codex/actions/workflows/macos.yml). Sign in to GitHub and select **PlotMech-macOS-Intel** for an Intel Mac or **PlotMech-macOS-Apple-Silicon** for an M-series Mac. Extract both ZIP files and move PlotMech.app into Applications. Prebuilt apps include the plotting engine and require no Xcode or Python installation.

Use macOS 14 or newer and install [MacTeX](https://www.tug.org/mactex/). The SwiftUI app uses native Liquid Glass controls on macOS 26 and standard controls on earlier versions. The grid uses AppKit and the preview uses PDFKit.

To build from source, install Xcode 26 and Python 3.10 or newer with venv support. Select the full Xcode installation in Xcode's command line tools settings. Run this from the extracted source directory.

```sh
./macOS/script/build_and_run.sh
```

The first build downloads PyInstaller into a project-local virtual environment. Set `PYTHON` to an appropriate interpreter if the system version is older, for example `PYTHON=python3.12 ./macOS/script/build_and_run.sh`. The app bundles the rendering helper. It uses MacTeX from PATH or `/Library/TeX/texbin`. Copy `macOS/dist/PlotMech.app` to Applications to keep it. The build is locally signed and has no Apple notarization.

To produce the bundle without opening it, pass `--build-only`. The included GitHub Actions workflow builds and archives the app on a macOS 26 runner. It checks the bundled generator independently of MacTeX.

Choose **Insert Example Sheet** in the empty PDF pane or open [Reference.plotmech](examples/Reference.plotmech). Press **⌘R** to compile.

## Create a profile

1. Put a colour in **A1** and a path name in **B1**. A new path starts at **B2 = 0.0**.
2. Enter one energy per row in **B3** downward, in kcal/mol. Use a decimal point. Enter energies relative to the reference, not successive energy differences.
3. Leave **A2** downward blank to accept the suggested state names, or type your own. The first state is RC, the last is PC and internal rows alternate TS1, I1, TS2, I2 and so on. The generated subscripts follow the column pairs, starting at 0.
4. Choose **Add Path** or **Path** to add columns C/D, E/F and so on. Add rows from the toolbar, press Enter after editing the last cell, or paste a rectangle from a spreadsheet. Each path may end at a different row. Leave unused trailing cells blank. Gaps within a path are flagged with their cell addresses.
5. Choose **Run** (Ctrl+Enter on Linux, ⌘R on macOS). Zoom into the actual PDF, then choose **Export PDF** to save it. **Save** preserves the editable workbook, including all sheets and LaTeX edits.
6. Use **+** beside the sheet tabs for another plot. The sheet menu lets you rename, duplicate and delete sheets. Use **Export All Sheets as PDFs** to make a separate file for each sheet.

For a quick two-step example, paste the following tab-separated cells starting at A1.

```text
red	Path 0	15,140,207	Path 1
RC	0.0	RC	0.0
TS1	0.9	TS1	4.6
I1	-24.0	I1	-15.3
TS2	-17.1	TS2	-7.8
PC	-23.4	PC	-16.1
```

Use the colour swatch or type a case-insensitive name, `15,140,207`, `rgb(15,140,207)` or `#0F8CCF`. The supplied palette takes precedence over CSS names, so `red` means 204,0,0 and `green` means 0,153,51. Path names identify columns in the worksheet. Use the label column to control the names printed on the plot. The app supports spreadsheet copy and paste and saves JSON workbooks, without Excel formulas or native XLSX import.

### Plot and LaTeX settings

**Plot settings** controls figure size, font size, level thickness, decimal places, axis limits and label visibility. Rounding applies to printed energy labels only. The PDF has a shared black reference, coloured plateaus and dashed links. Equal energies share a multicolour plateau. The renderer moves labels vertically and fits their width to the available space. Very long labels can become small. Longer paths continue on additional pages with the same energy axis and one repeated boundary level.

The **LaTeX** view has three modes.

| Mode | Behaviour |
| --- | --- |
| Generated | Read the entire source generated from the worksheet. |
| Linked | Edit the preamble, drawing commands and surrounding text. The worksheet updates the block between the two PLOTMECH DATA markers. |
| Manual | Edit and compile the whole document. Worksheet and plot settings no longer change this source. |

For a linked style edit, change `dashed` to `densely dashed` in the `link/.style` definition. Change an energy and run again to see both edits. Duplicate a sheet first if you want to keep two versions. Restoring Generated discards the custom template after confirmation.

The plot is generated locally by `plotmech/latex.py` and [template.tex](plotmech/template.tex). The app inserts commands for each populated path and level, including axis bounds and annotation offsets. Exported TeX is a complete snapshot that compiles independently with pdfLaTeX. See [the reference source](examples/Reference.tex) and [result](examples/Reference.pdf).

Only compile custom LaTeX that you trust, including sources saved in other people's workbooks. A temporary folder, restricted TeX file access, a 120-second timeout and disabled shell escape reduce risk but do not sandbox TeX. Use self-contained documents. An invalid plot or TeX error leaves the previous preview available. Correct the indicated cell or source line and run again.

## Command line and tests

The engine needs only the Python standard library for TeX generation. PDF output also requires pdfLaTeX.

```sh
python3 engine.py examples/Reference.plotmech profile.tex
python3 engine.py examples/Reference.plotmech profile.pdf --sheet 1
QT_QPA_PLATFORM=offscreen /usr/bin/python3 -m unittest discover -v
```

The test suite includes Qt clipboard and editing, sheet operations, template merging, equal energies, long paths, actual TeX compilation and failure recovery. Qt and TeX tests skip where their dependencies are absent. On a Mac, run `swift test --package-path macOS` and `./macOS/script/build_and_run.sh --verify` to test the workbook model and check launch.

#!/usr/bin/env bash
set -euo pipefail

mode="${1:-run}"
case "$mode" in
  run|--verify|--build-only) ;;
  *) echo "Usage: $0 [--build-only|--verify]" >&2; exit 2 ;;
esac
if [[ "$(uname -s)" != Darwin ]]; then
  echo "This build requires macOS and Xcode 26." >&2
  exit 1
fi

cd "$(dirname "$0")/.."
project="$PWD"
root="$(cd .. && pwd)"
app="$project/dist/PlotMech.app"

if [[ "$mode" != --build-only ]] && pgrep -x PlotMech >/dev/null; then
  osascript -e 'tell application id "org.plotmech.PlotMech" to quit'
  if pgrep -x PlotMech >/dev/null; then
    echo "Close the running PlotMech before rebuilding." >&2
    exit 1
  fi
fi

target="${TARGET_ARCH:-$(uname -m)}"
swift build --arch "$target" -c release
executable="$(swift build --arch "$target" -c release --show-bin-path)/PlotMech"

# Build a standalone Python helper so the installed app needs only MacTeX.
python="${PYTHON:-python3}"
arch -"$target" "$python" -c 'import sys; assert sys.version_info >= (3, 10), "Use Python 3.10 or later"'
if [[ ! -x .build/venv/bin/python ]]; then
  arch -"$target" "$python" -m venv .build/venv
fi
python="$project/.build/venv/bin/python"
if ! arch -"$target" "$python" -m PyInstaller --version >/dev/null 2>&1; then
  arch -"$target" "$python" -m pip install 'pyinstaller>=6.10,<7'
fi
work="$(mktemp -d "$project/.build/packaging.XXXXXXXX")"
trap 'rm -rf "$work"' EXIT
contents="$work/PlotMech.app/Contents"
mkdir -p "$contents/MacOS" "$contents/Resources" "$project/dist"
cp "$executable" "$contents/MacOS/"
cp Info.plist "$contents/"
cp PlotMech.icns "$contents/Resources/"
cp "$root/examples/Reference.plotmech" "$contents/Resources/"
cd "$root"
arch -"$target" "$python" -c 'from plotmech.model import COLORS; import json; print(json.dumps(COLORS))' > "$contents/Resources/palette.json"
arch -"$target" "$python" -m PyInstaller --noconfirm --onedir --target-arch "$target" --name engine \
  --distpath "$contents/Resources" --workpath "$work/build" --specpath "$work" \
  --add-data "$root/plotmech/template.tex:plotmech" "$root/engine.py"
plutil -lint "$contents/Info.plist"
codesign --force --deep --sign - "$work/PlotMech.app"
if [[ -d "$app" ]]; then mv "$app" "$work/previous.app"; fi
mv "$work/PlotMech.app" "$app"
echo "Built $app"
if [[ "$mode" != --build-only ]]; then
  /usr/bin/open -n "$app"
  if [[ "$mode" == --verify ]]; then
    sleep 2
    pgrep -x PlotMech >/dev/null
  fi
fi

#!/bin/sh
# Build a platform-independent Debian package without root access.
set -eu
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
base=$work/usr/share/plotmech
mkdir -p "$work/DEBIAN" "$work/usr/bin" "$base/plotmech" "$base/examples" dist
cat > "$work/DEBIAN/control" <<'EOF'
Package: plotmech
Version: 1.0.0
Architecture: all
Section: science
Priority: optional
Maintainer: PlotMech contributors <noreply@users.noreply.github.com>
Depends: python3 (>= 3.10), python3-pyqt5, python3-pyqt5.qtsvg, poppler-utils, texlive-latex-extra, texlive-pictures
Recommends: fonts-open-sans
Description: Create Gibbs free energy diagrams with LaTeX
 An editable worksheet, LaTeX source editor and PDF preview for reaction profiles.
EOF
install -m 644 plotmech/*.py plotmech/*.tex plotmech/*.qss plotmech/*.svg "$base/plotmech/"
install -m 644 linux.py engine.py "$base/"
install -m 644 examples/Reference.plotmech "$base/examples/"
install -Dm644 packaging/plotmech.desktop "$work/usr/share/applications/plotmech.desktop"
install -Dm644 plotmech/plotmech.svg "$work/usr/share/icons/hicolor/scalable/apps/plotmech.svg"
install -Dm644 packaging/plotmech.xml "$work/usr/share/mime/packages/plotmech.xml"
install -Dm644 README.md "$work/usr/share/doc/plotmech/README.md"
cat > "$work/usr/bin/plotmech" <<'EOF'
#!/bin/sh
exec /usr/bin/python3 /usr/share/plotmech/linux.py "$@"
EOF
chmod 755 "$work/usr/bin/plotmech"
find "$work" -type d -exec chmod 755 {} +
dpkg-deb --build --root-owner-group "$work" dist/plotmech_1.0.0_all.deb

#!/usr/bin/env bash
# Build Linux packages for Stealth Lunix: .deb, .AppImage and .flatpak.
#
# Requirements:
#   - python3 with PyQt6 and requests, and PyInstaller available as
#     `python3 -m PyInstaller` (or set PYINSTALLER=/path/to/pyinstaller)
#   - dpkg-deb (Debian/Ubuntu)
#   - appimagetool (auto-downloaded to the build dir if missing)
#   - flatpak with org.gnome.Platform//51 installed as runtime and sdk
#     (used as the build sandbox; the bundle itself declares that runtime)
#
# Usage: packaging/build-packages.sh [deb] [appimage] [flatpak]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="$(sed -n 's/^CURRENT_VERSION = "\(.*\)"/\1/p' "${ROOT}/steamlunix_core.py")"
BUILD="${BUILD_DIR:-/tmp/stealth-lunix-packaging}"
OUT="${OUT_DIR:-${ROOT}/dist-packages}"
APP_ID="org.stealthlunix.StealthLunix"
FP_RUNTIME="org.gnome.Platform"
FP_SDK="org.gnome.Platform"
FP_BRANCH="51"
PYINSTALLER="${PYINSTALLER:-}"
APPIMAGETOOL="${APPIMAGETOOL:-}"

TARGETS=("$@")
[ ${#TARGETS[@]} -eq 0 ] && TARGETS=(deb appimage flatpak)

for arg in "$@"; do
    case "${arg}" in
        deb|appimage|flatpak) ;;
        -h|--help) sed -n '2,13p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Unknown target: ${arg}" >&2; exit 1 ;;
    esac
done

mkdir -p "${BUILD}" "${OUT}"

need() { command -v "$1" >/dev/null 2>&1 || { echo "Missing tool: $1" >&2; exit 1; }; }

build_bundle() {
    local bundle="${BUILD}/pyinstaller/dist/stealth-lunix"
    if [ -x "${bundle}/stealth-lunix" ] && [ "${REBUILD:-0}" != "1" ]; then
        echo "[bundle] reusing ${bundle}"
        return 0
    fi
    echo "[bundle] PyInstaller build..."
    if [ -n "${PYINSTALLER}" ]; then
        "${PYINSTALLER}" --noconfirm --clean --windowed --name stealth-lunix \
            --distpath "${BUILD}/pyinstaller/dist" --workpath "${BUILD}/pyinstaller/work" \
            --specpath "${BUILD}/pyinstaller" --icon "${ROOT}/icon.ico" \
            --hidden-import PyQt6 --hidden-import PyQt6.QtNetwork \
            --add-data "${ROOT}/ui/resources:ui/resources" \
            --add-data "${ROOT}/icon.ico:." \
            --add-data "${ROOT}/engine/slssteam-x64/bin:engine/slssteam-x64/bin" \
            --add-data "${ROOT}/engine/slssteam-x64/res:engine/slssteam-x64/res" \
            "${ROOT}/main.py"
    else
        (cd "${ROOT}" && python3 -m PyInstaller --noconfirm --clean --windowed --name stealth-lunix \
            --distpath "${BUILD}/pyinstaller/dist" --workpath "${BUILD}/pyinstaller/work" \
            --specpath "${BUILD}/pyinstaller" --icon "${ROOT}/icon.ico" \
            --hidden-import PyQt6 --hidden-import PyQt6.QtNetwork \
            --add-data "${ROOT}/ui/resources:ui/resources" \
            --add-data "${ROOT}/icon.ico:." \
            --add-data "${ROOT}/engine/slssteam-x64/bin:engine/slssteam-x64/bin" \
            --add-data "${ROOT}/engine/slssteam-x64/res:engine/slssteam-x64/res" \
            "${ROOT}/main.py")
    fi
    if [ ! -x "${bundle}/stealth-lunix" ]; then
        echo "PyInstaller bundle not found: ${bundle}" >&2
        exit 1
    fi
}

build_deb() {
    need dpkg-deb
    echo "[deb] staging..."
    local stage="${BUILD}/deb/root"
    rm -rf "${stage}"
    local app="${stage}/usr/lib/stealth-lunix"
    install -d "${app}" "${stage}/usr/bin" "${stage}/usr/share/applications" \
        "${stage}/usr/share/metainfo" "${stage}/usr/share/doc/stealth-lunix" \
        "${stage}/DEBIAN"
    cp "${ROOT}/main.py" "${ROOT}/gui.py" "${ROOT}/steamlunix_core.py" "${ROOT}/icon.ico" "${app}/"
    cp -a "${ROOT}/ui" "${ROOT}/stealthlunix" "${app}/"
    find "${app}" -name "__pycache__" -type d -prune -exec rm -rf {} +
    install -d "${app}/engine/slssteam-x64/bin" "${app}/engine/slssteam-x64/res"
    cp -a "${ROOT}/engine/slssteam-x64/bin/." "${app}/engine/slssteam-x64/bin/"
    cp -a "${ROOT}/engine/slssteam-x64/res/." "${app}/engine/slssteam-x64/res/"
    cat > "${stage}/usr/bin/stealth-lunix" <<'EOF'
#!/bin/sh
exec python3 /usr/lib/stealth-lunix/main.py "$@"
EOF
    chmod 755 "${stage}/usr/bin/stealth-lunix"
    install -Dm644 "${ROOT}/packaging/stealth-lunix.desktop" \
        "${stage}/usr/share/applications/stealth-lunix.desktop"
    install -Dm644 "${ROOT}/packaging/org.stealthlunix.StealthLunix.metainfo.xml" \
        "${stage}/usr/share/metainfo/org.stealthlunix.StealthLunix.metainfo.xml"
    for size in 16 24 32 48 64 128 256 512; do
        install -Dm644 "${ROOT}/packaging/icons/stealth-lunix-${size}.png" \
            "${stage}/usr/share/icons/hicolor/${size}x${size}/apps/stealth-lunix.png"
    done
    install -Dm644 "${ROOT}/README.md" "${stage}/usr/share/doc/stealth-lunix/README.md"
    install -Dm644 "${ROOT}/INSANEFAMILY.md" "${stage}/usr/share/doc/stealth-lunix/INSANEFAMILY.md"
    install -Dm644 "${ROOT}/LICENSE" "${stage}/usr/share/doc/stealth-lunix/LICENSE"
    install -Dm644 "${ROOT}/LICENSE" "${stage}/usr/share/doc/stealth-lunix/copyright"
    local installed_size
    installed_size="$(du -sk "${stage}" | cut -f1)"
    cat > "${stage}/DEBIAN/control" <<EOF
Package: stealth-lunix
Version: ${VERSION}
Section: games
Priority: optional
Architecture: amd64
Depends: python3 (>= 3.10), python3-requests, python3-pyqt6 | python3-pyqt5
Installed-Size: ${installed_size}
Maintainer: ShyninG <104718984+T-RVSP@users.noreply.github.com>
Homepage: https://github.com/T-RVSP/Stealth-Lunix
Description: Steam Family Sharing and DLC unlocker for Linux
 Stealth Lunix is the Linux port of Stealth Luma: profile manager (Steam
 accounts, installed games and DLC), Lua manifest generation and launch of
 Steam with the bundled 64-bit slsteam-moon-x64 engine (LD_AUDIT).
EOF
    (cd "${stage}" && find usr -type f ! -path "usr/share/doc/*" -exec md5sum {} + > DEBIAN/md5sums)
    chmod 644 "${stage}/DEBIAN/control" "${stage}/DEBIAN/md5sums"
    local deb="${OUT}/Stealth-Lunix-${VERSION}-amd64.deb"
    dpkg-deb --root-owner-group -Zxz --build "${stage}" "${deb}" >/dev/null
    echo "[deb] ${deb}"
}

build_appimage() {
    build_bundle
    echo "[appimage] staging AppDir..."
    local appdir="${BUILD}/appimage/Stealth-Lunix.AppDir"
    rm -rf "${appdir}"
    install -d "${appdir}/usr/lib/stealth-lunix" "${appdir}/usr/bin" \
        "${appdir}/usr/share/applications" "${appdir}/usr/share/metainfo"
    cp -a "${BUILD}/pyinstaller/dist/stealth-lunix/." "${appdir}/usr/lib/stealth-lunix/"
    cat > "${appdir}/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "${0}")")"
export PATH="${HERE}/usr/bin:${PATH}"
exec "${HERE}/usr/lib/stealth-lunix/stealth-lunix" "$@"
EOF
    chmod 755 "${appdir}/AppRun"
    ln -s ../lib/stealth-lunix/stealth-lunix "${appdir}/usr/bin/stealth-lunix"
    install -Dm644 "${ROOT}/packaging/stealth-lunix.desktop" "${appdir}/stealth-lunix.desktop"
    install -Dm644 "${ROOT}/packaging/stealth-lunix.desktop" \
        "${appdir}/usr/share/applications/stealth-lunix.desktop"
    install -Dm644 "${ROOT}/packaging/org.stealthlunix.StealthLunix.metainfo.xml" \
        "${appdir}/usr/share/metainfo/org.stealthlunix.StealthLunix.metainfo.xml"
    install -Dm644 "${ROOT}/packaging/icons/stealth-lunix-256.png" "${appdir}/stealth-lunix.png"
    for size in 16 24 32 48 64 128 256 512; do
        install -Dm644 "${ROOT}/packaging/icons/stealth-lunix-${size}.png" \
            "${appdir}/usr/share/icons/hicolor/${size}x${size}/apps/stealth-lunix.png"
    done
    local tool="${APPIMAGETOOL}"
    if [ -z "${tool}" ]; then
        if command -v appimagetool >/dev/null 2>&1; then
            tool="$(command -v appimagetool)"
        else
            tool="${BUILD}/appimagetool-x86_64.AppImage"
            if [ ! -x "${tool}" ]; then
                curl -fsSL -o "${tool}" \
                    https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
                chmod +x "${tool}"
            fi
        fi
    fi
    local out="${OUT}/Stealth-Lunix-${VERSION}-x86_64.AppImage"
    APPIMAGE_EXTRACT_AND_RUN=1 ARCH=x86_64 "${tool}" --no-appstream "${appdir}" "${out}" >/dev/null
    echo "[appimage] ${out}"
}

build_flatpak() {
    need flatpak
    build_bundle
    echo "[flatpak] staging build dir..."
    local fp="${BUILD}/flatpak/build"
    rm -rf "${fp}" "${BUILD}/flatpak/repo"
    flatpak build-init "${fp}" "${APP_ID}" "${FP_SDK}//${FP_BRANCH}" "${FP_RUNTIME}//${FP_BRANCH}" >/dev/null
    install -d "${fp}/files/lib" "${fp}/files/bin" "${fp}/files/share/applications" \
        "${fp}/files/share/metainfo" "${fp}/files/share/doc/stealth-lunix"
    cp -a "${BUILD}/pyinstaller/dist/stealth-lunix" "${fp}/files/lib/stealth-lunix"
    cat > "${fp}/files/bin/stealth-lunix" <<'EOF'
#!/bin/sh
exec /app/lib/stealth-lunix/stealth-lunix "$@"
EOF
    chmod 755 "${fp}/files/bin/stealth-lunix"
    install -Dm644 "${ROOT}/packaging/stealth-lunix.desktop" \
        "${fp}/files/share/applications/stealth-lunix.desktop"
    install -Dm644 "${ROOT}/packaging/org.stealthlunix.StealthLunix.metainfo.xml" \
        "${fp}/files/share/metainfo/org.stealthlunix.StealthLunix.metainfo.xml"
    for size in 16 24 32 48 64 128 256 512; do
        install -Dm644 "${ROOT}/packaging/icons/stealth-lunix-${size}.png" \
            "${fp}/files/share/icons/hicolor/${size}x${size}/apps/stealth-lunix.png"
    done
    install -Dm644 "${ROOT}/README.md" "${fp}/files/share/doc/stealth-lunix/README.md"
    install -Dm644 "${ROOT}/INSANEFAMILY.md" "${fp}/files/share/doc/stealth-lunix/INSANEFAMILY.md"
    install -Dm644 "${ROOT}/LICENSE" "${fp}/files/share/doc/stealth-lunix/LICENSE"
    flatpak build-finish "${fp}" --command=stealth-lunix \
        --share=ipc --share=network --socket=x11 --socket=wayland \
        --socket=fallback-x11 --device=dri --filesystem=home \
        --talk-name=org.freedesktop.Flatpak >/dev/null
    flatpak build-export --arch=x86_64 "${BUILD}/flatpak/repo" "${fp}" stable >/dev/null
    local out="${OUT}/Stealth-Lunix-${VERSION}.flatpak"
    flatpak build-bundle --arch=x86_64 "${BUILD}/flatpak/repo" "${out}" "${APP_ID}" stable >/dev/null
    echo "[flatpak] ${out}"
}

for target in "${TARGETS[@]}"; do
    case "${target}" in
        deb) build_deb ;;
        appimage) build_appimage ;;
        flatpak) build_flatpak ;;
    esac
done

ls -lh "${OUT}" | tail -n +2

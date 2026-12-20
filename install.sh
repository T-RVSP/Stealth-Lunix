#!/usr/bin/env bash
# Stealth Lunix installer.
#   ./install.sh                 install app deps + build/install the Linux engine
#   ./install.sh --no-gui        skip PyQt5 (CLI only)
#   ./install.sh --app-only      skip engine build
#   ./install.sh --engine-only   only build/install the engine
#   ./install.sh --no-build      install engine from an existing build/
#   ./install.sh --uninstall     remove the desktop launcher and Steam engine
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENGINE_DIR="${SCRIPT_DIR}/engine/slssteam-x64"

NO_GUI=0
APP_ONLY=0
ENGINE_ONLY=0
UNINSTALL=0
ENGINE_ARGS=()

for arg in "$@"; do
    case "${arg}" in
        --no-gui)       NO_GUI=1 ;;
        --app-only)     APP_ONLY=1 ;;
        --engine-only)  ENGINE_ONLY=1 ;;
        --uninstall)    UNINSTALL=1 ;;
        --no-build|--container|--no-container) ENGINE_ARGS+=("${arg}") ;;
        -h|--help)      sed -n '2,9p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Option inconnue: ${arg}" >&2; exit 1 ;;
    esac
done

if [ "${UNINSTALL}" = "1" ]; then
    rm -f "${HOME}/.local/share/SLSsteam/steam-x64.sh" \
          "${HOME}/.local/share/SLSsteam/SLSsteam.so" \
          "${HOME}/.local/share/SLSsteam/library-inject.so"
    rm -f "${HOME}/.local/bin/stealth-lunix"
    rm -f "${HOME}/.local/share/applications/stealth-lunix.desktop"
    echo "Stealth Lunix desinstalle."
    exit 0
fi

if ! command -v python3 >/dev/null 2>&1; then
    echo "python3 est requis." >&2
    exit 1
fi

if [ "${ENGINE_ONLY}" = "0" ]; then
    MISSING=""
    python3 -c "import requests" >/dev/null 2>&1 || MISSING="${MISSING} requests"
    if [ "${NO_GUI}" = "0" ]; then
        python3 -c "import PyQt6" >/dev/null 2>&1 || python3 -c "import PyQt5" >/dev/null 2>&1 \
            || MISSING="${MISSING} PyQt6"
    fi
    if [ -n "${MISSING}" ]; then
        echo "[*] Dependances Python manquantes:${MISSING}"
        if python3 -m pip --version >/dev/null 2>&1; then
            echo "[*] Installation via pip..."
            if [ "${NO_GUI}" = "1" ]; then
                python3 -m pip install --user "requests>=2.31"
            else
                python3 -m pip install --user -r "${SCRIPT_DIR}/requirements.txt"
            fi
        else
            echo "[!] pip est absent du systeme." >&2
            echo "    Installez les paquets systeme: sudo apt install python3-requests python3-pyqt6" >&2
            echo "    Puis relancez ./install.sh." >&2
            echo "    (Option --no-gui: CLI seulement, sans PyQt6.)" >&2
            exit 1
        fi
    else
        echo "[*] Dependances Python deja presentes (requests, Qt)."
    fi
fi

if [ "${APP_ONLY}" = "0" ]; then
    echo "[*] Compilation et installation du moteur 64 bits (slsteam-moon-x64)..."
    python3 "${SCRIPT_DIR}/main.py" install-engine ${ENGINE_ARGS[@]+"${ENGINE_ARGS[@]}"}
fi

if [ "${ENGINE_ONLY}" = "0" ]; then
    PYTHON_BIN="$(command -v python3)"
    mkdir -p "${HOME}/.local/bin" "${HOME}/.local/share/applications"
    cat > "${HOME}/.local/bin/stealth-lunix" <<EOF
#!/usr/bin/env bash
exec "${PYTHON_BIN}" "${SCRIPT_DIR}/main.py" "\$@"
EOF
    chmod +x "${HOME}/.local/bin/stealth-lunix"
    cat > "${HOME}/.local/share/applications/stealth-lunix.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Stealth Lunix
Comment=Steam Family Sharing / DLC unlock (Linux)
Exec="${PYTHON_BIN}" "${SCRIPT_DIR}/main.py"
Path=${SCRIPT_DIR}
Icon=${SCRIPT_DIR}/ui/resources/app-icon.png
Terminal=false
Categories=Game;
StartupNotify=true
StartupWMClass=steamlunix
EOF
    chmod +x "${HOME}/.local/share/applications/stealth-lunix.desktop"
    command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "${HOME}/.local/share/applications" || true
    # Some sessions do not source ~/.profile; make the launcher visible in bash.
    if ! grep -q 'Stealth Lunix PATH' "${HOME}/.bashrc" 2>/dev/null; then
        printf '\n# Stealth Lunix PATH\ncase ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) export PATH="$HOME/.local/bin:$PATH" ;; esac\n' >> "${HOME}/.bashrc"
    fi
    echo "[*] Lanceur: stealth-lunix (ou python3 ${SCRIPT_DIR}/main.py)"
fi

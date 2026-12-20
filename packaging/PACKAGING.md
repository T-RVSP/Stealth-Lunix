# Paquets Linux — Stealth Lunix

Formats construits pour la release 1.0.0 :

| Format | Fichier | Contenu / dépendances |
|--------|---------|------------------------|
| Debian / Ubuntu | `Stealth-Lunix-1.0.0-amd64.deb` | sources Python + moteur précompilé ; dépend de `python3`, `python3-requests`, `python3-pyqt6` (ou `python3-pyqt5`) |
| AppImage | `Stealth-Lunix-1.0.0-x86_64.AppImage` | bundle PyInstaller autonome (Python, PyQt6, moteur) |
| Flatpak | `Stealth-Lunix-1.0.0.flatpak` | bundle construit sur `org.gnome.Platform//51` ; embarque le même bundle autonome |
| Archive | `Stealth-Lunix-1.0.0.tar.gz` | sources + binaires du moteur, installateur `install.sh` |
| Arch (non construit) | `packaging/arch/PKGBUILD` | `makepkg -si` |

## Installation

```bash
# Debian / Ubuntu
sudo apt install ./Stealth-Lunix-1.0.0-amd64.deb
stealth-lunix

# AppImage
chmod +x Stealth-Lunix-1.0.0-x86_64.AppImage
./Stealth-Lunix-1.0.0-x86_64.AppImage

# Flatpak (runtime org.gnome.Platform//51 requis)
flatpak install --user ./Stealth-Lunix-1.0.0.flatpak
flatpak run org.stealthlunix.StealthLunix
```

Le `.deb` installe `/usr/lib/stealth-lunix`, `/usr/bin/stealth-lunix`, une entrée `.desktop`, l'AppStream et les icônes hicolor 16 à 512 px. L'AppImage et le Flatpak utilisent les mêmes entrée `.desktop`, métadonnées AppStream et icônes.

## Reconstruire les paquets

```bash
./packaging/build-packages.sh              # deb + appimage + flatpak
./packaging/build-packages.sh deb          # un seul format
OUT_DIR=dist-packages BUILD_DIR=/tmp/build ./packaging/build-packages.sh
```

Prérequis de construction :

- `python3` avec PyQt6 et `requests`, et PyInstaller (`python3 -m PyInstaller` ou `PYINSTALLER=/chemin/vers/pyinstaller`) ;
- `dpkg-deb` pour le `.deb` ;
- `appimagetool` (téléchargé automatiquement dans `BUILD_DIR` s'il est absent) pour l'AppImage ;
- `flatpak` avec le runtime **et** le sdk `org.gnome.Platform//51` installés (utilisé comme bac à sable de construction) pour le Flatpak ;
- `desktop-file-validate` pour vérifier l'entrée `.desktop`.

Le script fait un bundle PyInstaller (`stealth-lunix/` + `_internal/`) qui embarque `engine/slssteam-x64/bin` et `res`. Dans les paquets, le binaire précompilé est embarqué et copié automatiquement dans `~/.local/share/SLSsteam` au premier lancement (icône, menu, CLI `launch`) ; aucune demande d'installation n'apparaît. `install-engine` utilise aussi ce binaire (pas de compilation).

## Flatpak : Steam sur l'hôte

Le bac à sable Flatpak a son propre espace de PID. Quand `/.flatpak-info` existe, le code passe par `flatpak-spawn --host` pour lancer/arrêter Steam et lire ses processus (`--talk-name=org.freedesktop.Flatpak` et `--filesystem=home` sont déclarés). Le lancement réel de Steam depuis le Flatpak n'a pas été testé ici ; le `.deb`, l'AppImage et l'archive sont les formats recommandés.

## Formats non construits

- **RPM** : le spec est fourni (`packaging/rpm/stealth-lunix.spec`) ; `rpmbuild` n'était pas disponible sur la machine de construction.
- **Arch** : `packaging/arch/PKGBUILD` fourni ; `makepkg` n'était pas disponible.

## Vérifications effectuées

- `.deb` : `dpkg-deb -I` et `-c` OK, `desktop-file-validate` OK, extraction puis `main.py --version` = `1.0.0` et `install-engine --no-build` copie `SLSsteam.so` / `library-inject.so` / `steam-x64.sh`.
- AppImage : `--appimage-extract-and-run --version` = `1.0.0`, `status` OK, `install-engine` OK (binaire précompilé), démarrage GUI hors écran sans erreur.
- Flatpak : `flatpak install --user --bundle` OK, `flatpak run ... --version` = `1.0.0`, `status` OK. Installation du moteur et lancement de Steam depuis le Flatpak non testés.

# Stealth Lunix

Gestionnaire graphique pour **Stealth Lunix**, version Linux de **Stealth Luma** :
déverrouilleur Steam en **mode furtif** (partage familial et DLC).  
Il prépare le fichier Lua du profil actif, gère vos profils (comptes Steam et jeux) et lance Steam avec le moteur 64 bits injecté.

**Développé par [ShyninG](https://github.com/T-RVSP)** — Version **1.0.2**

---

## Nouveautés 1.0.2

- **Purge du cache Steam non appliquée sous Linux** : Stealth Luma 1.7.8 supprime `appcache/packageinfo.vdf` et `appcache/appinfo.vdf` avant le lancement. Sous Linux, le moteur 64 bits a besoin de `appcache/appinfo.vdf` avant le démarrage de Steam (sinon avertissement `AppInfoProvision: no Steam appinfo cache found` et plantage Steam dans `CPICSJobRequestProductInfoUpdate`). Ces deux fichiers ne sont donc pas supprimés.
- **Spacewar `-onlinefix` par jeu (option)** (correctif Stealth Luma 1.7.8) : clic droit sur un jeu dans la liste (profil jeu ou profils liés d'un profil compte Steam) pour activer ou désactiver l'option. Elle ajoute `-onlinefix -realappid` ou retire les deux options dans `LaunchOptions` de l'AppID dans `Steam/userdata/<compte>/config/localconfig.vdf`. Un jeu activé porte un badge vert (pastille verte + nom en vert gras). Par défaut, rien n'est activé. Sous Linux, le moteur lit `-onlinefix` dans les options de lancement et envoie le statut `GamesPlayed` sous Spacewar (AppID 480) : Steam affiche « Spacewar » dans le profil. Avec `-realappid`, le jeu garde son vrai AppID sur son canal Steam (certains DRM Steam refusent de démarrer sinon, erreur `V:0000065432`). Sans `-realappid`, le jeu tourne entièrement sous Spacewar 480. Un seul jeu `-onlinefix` à la fois. Relancer Steam (bouton Lancer) pour appliquer un changement.
- **Limite de 1000 entrées par profil** (correctif Stealth Luma 1.7.7) au lieu de 168 ; les profils jeux liés sont toujours reliés automatiquement au profil Steam et le Lua est écrit même quand la liste est vide.
- **Lancement CLI** : le profil Steam fusionne bien ses profils jeux liés comme dans l'interface.

## Nouveautés 1.0.0

- Première version Linux de **Stealth Luma** : même interface (en-tête, éditeur de jeux/DLC à gauche, profil et liste des jeux actifs à droite, boutons FR/EN, paramètres, zone de notification, réduction au lancement), même thème sombre et même icône.
- Moteur natif 64 bits **slsteam-moon-x64** (`engine/slssteam-x64/`) injecté par `LD_AUDIT` dans `steamrt64`, à la place des DLL Windows.
- **Nouvelle méthode Famille Steam** (InsaneFamilyPatch 1.2.1) : **tout** jeu lancé (profil jeu ou bibliothèque du compte) est retiré du `CMsgClientGamesPlayed` sortant et de `SharedLibraryStopPlaying` (9406) : le client l'affiche comme lancé, le profil Steam reste sans jeu en cours et les membres de la famille peuvent lancer le même jeu en même temps. Les succès/stats sont mis en mémoire pendant la partie puis envoyés au serveur avec le vrai AppID à la fermeture du jeu. Les serveurs online du vrai jeu sont utilisés (AppID réel conservé, `FakeAppIds` ignoré). Le downgrade Steam a été retiré.
- Profils **Compte Steam** lus dans `config/loginusers.vdf` (non supprimables, jusqu'à 1000 entrées fusionnées) et profils **jeux installés** créés automatiquement depuis `appmanifest_*.acf`, avec rechargement des DLC.
- Mise à jour, restauration et nettoyage : vérification des releases au démarrage, retrait du Lua de session à la fermeture, arrêt et relance normale de Steam si nécessaire.
- Interface et CLI bilingues **FR / EN**.

---

## Installation

**[Télécharger Stealth Lunix 1.0.2](https://github.com/T-RVSP/Stealth-Lunix/releases/latest)**

1. Téléchargez `Stealth-Lunix-1.0.2.tar.gz` depuis la page [Releases](https://github.com/T-RVSP/Stealth-Lunix/releases) et extrayez-le.
2. Dans le dossier extrait, lancez `./install.sh` (dépendances Python + moteur 64 bits + lanceur `~/.local/bin/stealth-lunix`).
3. Lancez **Stealth Lunix** depuis le menu applications ou avec `stealth-lunix`.

Ou depuis un clone du dépôt :

```bash
git clone https://github.com/T-RVSP/Stealth-Lunix.git
cd Stealth-Lunix
./install.sh                 # dependances Python + installe le moteur
# ou etape par etape :
python3 main.py install-engine           # compile et installe (ou --no-build)
python3 main.py status
```

### Prérequis

- Linux x86_64 avec Steam natif en client **64 bits** (`~/.local/share/Steam/steamrt64/` présent). Flatpak non supporté.
- Python 3.10+ avec `requests` (et `PyQt6` ou `PyQt5` pour l'interface graphique).
- Pour recompiler le moteur : `g++`, `make`, `libssl-dev`, `libcurl4-openssl-dev`. Un binaire déjà compilé est fourni dans `engine/slssteam-x64/bin/`.

### Paquets Linux

Chaque release fournit plusieurs formats (voir [PACKAGING.md](PACKAGING.md)) :

| Paquet | Fichier | Installation |
|--------|---------|--------------|
| **.deb** (Debian / Ubuntu) | `Stealth-Lunix-1.0.2-amd64.deb` | `sudo apt install ./Stealth-Lunix-1.0.2-amd64.deb` |
| **AppImage** | `Stealth-Lunix-1.0.2-x86_64.AppImage` | `chmod +x` puis lancer |
| **Flatpak** | `Stealth-Lunix-1.0.2.flatpak` | `flatpak install --user ./Stealth-Lunix-1.0.2.flatpak` puis `flatpak run org.stealthlunix.StealthLunix` |
| **Archive source** | `Stealth-Lunix-1.0.2.tar.gz` | `./install.sh` |

Le `.deb` utilise `python3`, `python3-requests` et `python3-pyqt6` du système. L'AppImage et le Flatpak embarquent Python, PyQt6 et le moteur 64 bits (aucune dépendance Python à installer). Dans les trois paquets, le moteur est copié automatiquement dans `~/.local/share/SLSsteam` au premier lancement : aucune fenêtre ne le demande. Un `PKGBUILD` Arch (`packaging/arch/`) et un spec RPM (`packaging/rpm/`) sont fournis dans le dépôt.

### Mise à jour

Au démarrage, l'application peut vérifier GitHub et proposer de télécharger la dernière version. Remplacez le dossier par la nouvelle archive puis relancez `./install.sh` : profils et paramètres sont conservés dans `~/.config/stealthlunix/`.

### Désinstallation

```bash
./install.sh --uninstall
```

Retire le lanceur, l'entrée `.desktop`, le wrapper et le moteur (`~/.local/share/SLSsteam/`). Les profils et réglages restent dans `~/.config/stealthlunix/`.

---

## Fonctionnalités

### Profils

| Type | Description |
|------|-------------|
| **Compte Steam** | Profil lié à un compte de `loginusers.vdf` (mode Famille). Non supprimable. Regroupe les profils jeux liés. |
| **Profil jeu** | Créé via **+ Profil** ou automatiquement pour chaque jeu installé ; charge les DLC. |

- Limite de **1000 entrées** par profil (AppList / Lua)
- **Recharger les DLC** : importe la configuration (jeu + DLC) du profil correspondant au jeu sélectionné ; sur un profil Steam, réintègre les profils exclus
- **Ajouter** / **Retirer** : gère les jeux et DLC du profil actif

### Mode furtif (Lancer)

Au clic sur **Lancer** :

1. Fermeture de Steam si nécessaire
2. Synchronisation des options `-onlinefix -realappid` dans `userdata/<compte>/config/localconfig.vdf` (jeux marqués uniquement)
3. Écriture du Lua du profil actif dans `<Steam>/config/stplug-in/` (`steamlunix.lua` + un fichier par AppID)
4. Relance de Steam via le wrapper `~/.local/share/SLSsteam/steam-x64.sh` (`LD_AUDIT=.../SLSsteam.so STEAM_FORCE_CLIENT=steamrt64 steam.sh`)
5. Réduction de l'application dans la zone de notification

À la **fermeture** de Stealth Lunix, le Lua de session est retiré ; si Steam avait été lancé en mode furtif, il est arrêté puis relancé normalement, sans injection.

### Moteur 64 bits

Le client Steam Linux est passé en 64 bits (`steamrt64/steamclient.so`) le 11 novembre 2026 ; l'ancien moteur 32 bits ne se charge plus. Stealth Lunix embarque **slsteam-moon-x64** (`engine/slssteam-x64/`, AGPL-3.0, source fournie) :

- lecture des manifestes Lua `<Steam>/config/stplug-in/*.lua` (`addappid(...)`) ;
- déverrouillage des licences / apps via `CUser::CheckAppOwnership`, app data et paquets ;
- partage familial : option `DisableFamilyShareLock: yes` (méthode InsaneFamilyPatch 1.2.1, voir [INSANEFAMILY.md](INSANEFAMILY.md)) — masque tout jeu lancé côté serveur, met en cache les succès jusqu'à la fermeture du jeu (envoi avec le vrai AppID) et garde le vrai AppID pour l'online.

Modifications locales par rapport à slsteam-moon-x64 : locators `CUser::CheckAppOwnership` et `CSteamEngine::PostCallback` mis à jour pour le client steamrt64 de décembre 2026 ; hooks `IClientAppManager::RunIPCFrame`, `IClientUserStats::RunIPCFrame` et ping `steamui.so` rendus optionnels (signatures changées).

### Spacewar `-onlinefix`

Dans la liste des jeux d'un profil jeu ou des profils jeux liés d'un profil compte Steam, un clic droit sur un jeu propose **Activer Spacewar -onlinefix** ou **Désactiver Spacewar -onlinefix**. L'action écrit `-onlinefix -realappid` dans `LaunchOptions` de l'AppID dans `Steam/userdata/<compte>/config/localconfig.vdf`, ou retire les deux options. Un jeu activé est repéré par une pastille verte et un nom en vert gras. La synchronisation est refaite au lancement, juste après la fermeture de Steam. Au démarrage du jeu, le moteur 64 bits lit `-onlinefix` et envoie le statut `GamesPlayed` sous Spacewar (AppID 480) : le profil Steam affiche « Spacewar ». `-realappid` garde le vrai AppID sur le canal Steam du jeu pour ne pas casser les DRM Steam (`Application load error V:0000065432`).

### Paramètres

- Chemin Steam
- **Version Steam** affichée + bouton **Restaurer** (arrêt de Steam, désinstallation du moteur 64 bits et retrait du Lua ; aucune mise à jour Steam n'est modifiée)
- Vérification des mises à jour au démarrage
- Interface **bilingue FR / EN**

### Éditeur manuel

Tableau central pour ajouter des jeux / DLC non détectés (ID Steam, nom, type Game/DLC), puis **Ajouter** au profil actif.

### Ligne de commande

```bash
stealth-lunix                       # interface graphique
stealth-lunix status                # Steam, moteur, Lua, profil actif
stealth-lunix profiles              # liste les profils
stealth-lunix profile ajouter --help
stealth-lunix lua                   # ecrit le Lua du profil actif
stealth-lunix launch                # arrete Steam, ecrit le Lua, relance via le wrapper
stealth-lunix cleanup               # retire le Lua de session
stealth-lunix restore               # arrete Steam, retire le moteur et le Lua
```

---

## Données locales

| Élément | Emplacement |
|---------|-------------|
| Configuration | `~/.config/stealthlunix/config.json` |
| Profils | `~/.config/stealthlunix/profiles/` |
| Journal de l'application | `~/.config/stealthlunix/steamlunix.log` |
| Moteur et wrapper | `~/.local/share/SLSsteam/` (`SLSsteam.so`, `library-inject.so`, `steam-x64.sh`) |
| Configuration du moteur | `~/.config/SLSsteam/config.yaml` |
| Journal du moteur | `~/.SLSsteam.log` (chercher `Loaded successfully`) |
| Lua de session | `<Steam>/config/stplug-in/steamlunix.lua` |

---

## Risques

L’utilisation d’un déverrouilleur Steam comporte un **risque** pour votre compte ou vos jeux (bannissement possible).  
Certains titres détectent les fichiers injectés ou vérifient la possession des jeux côté serveur.  
Stealth Lunix ne fonctionne pas avec tous les jeux.

---

## Crédits

| Auteur | Rôle |
|--------|------|
| **[ShyninG](https://github.com/T-RVSP)** | Stealth Lunix(Linux) / Stealth Luma (Windows) — adaptation et développement principal |
| **[swwayps](https://github.com/swwayps)** | slsteam-moon-x64 (moteur 64 bits) |
| **[AceSLS](https://github.com/AceSLS)** | SLSsteam (moteur d'origine) |
| **InsaneFamilyPatch** | Méthode Famille Steam (cs.rin.ru, sujet `t=163270`) |
| **[OpenSteamTool](https://github.com/OpenSteamTool)** | Référence de la méthode de filtrage `GamesPlayed` |
| **[BlueAmulet](https://github.com/BlueAmulet)** | Fork GreenLuma 2024 Manager |
| **[ImaniiTy](https://github.com/ImaniiTy)** | GreenLuma Reborn Manager (original) |
| **Steam006** | GreenLuma (moteur sous-jacent) |

## Licence

Voir le fichier [LICENSE](LICENSE) (MIT) pour l'application. Le moteur `engine/slssteam-x64/` reste sous GNU AGPL-3.0 (voir `engine/slssteam-x64/LICENSE`).

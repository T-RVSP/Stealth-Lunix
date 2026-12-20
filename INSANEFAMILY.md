# InsaneFamilyPatch — notes de travail (Linux)

Mémo pour la méthode « Famille Steam » côté Linux, équivalent de `INSANEFAMILY.md`
du dépôt Windows `T-RVSP/Stealth-Luma`.

## Méthode déployée

- Référence : InsaneFamilyPatch 1.2.1 (dossier `InsaneFamilyPatch1.2.1/` du projet,
  `InsaneFamily.dll` désassemblé pour retrouver la logique réseau).
- Côté Linux, la DLL Windows est remplacée par le moteur 64 bits
  **slsteam-moon-x64** (`engine/slssteam-x64/`), injecté par `LD_AUDIT` dans
  `steamrt64` via `~/.local/share/SLSsteam/steam-x64.sh`.
- Option : `DisableFamilyShareLock: yes` dans `~/.config/SLSsteam/config.yaml`.
- Ce que le moteur lit : `<Steam>/config/stplug-in/*.lua` (`addappid(APPID)`).
  Stealth Lunix écrit le Lua du profil actif dans
  `<Steam>/config/stplug-in/steamlunix.lua` (agrégat) et `<appid>.lua`.

## Nouvelle méthode Famille (celle qui tient plus de 5 minutes)

L'ancienne méthode bloquait en bloc le message entrant 9406
(`SharedLibraryStopPlaying`) et le service 146 `FamilyGroupsClient.NotifyRunningApps#1`,
et réécrivait `owner_id = 1` dans `CMsgClientGamesPlayed`. Le serveur et le client
désynchronisaient leurs registres : déconnexion Steam au bout du compte à rebours
de 5 minutes.

La méthode InsaneFamilyPatch / OpenSteamTool appliquée dans le moteur :

1. **Masquer à l'envoi** : dans `Apps::sendGamesPlayed` (`src/feats/apps.cpp`), les
   entrées du `CMsgClientGamesPlayed` sortant sont retirées quand l'app est ajoutée
   sans licence native, ou quand c'est un jeu partagé famille emprunté. Le serveur
   ne crée donc pas de bail de partage pour ces apps.
2. **Ne plus réécrire `owner_id`** : les `set_owner_id(1)` ont été supprimés.
3. **Ne plus bloquer le trafic entrant** : `hkCMInterface_RecvPkt` laisse passer les
   messages ; seul `SharedLibraryStopPlaying` (9406) est filtré, et uniquement pour
   retirer les entrées des apps masquées (message vidé si la liste devient vide).
4. **Suivi des jeux empruntés** : `FamilyShare::observeOwnership` est appelé dans
   `hkUser_CheckAppOwnership` juste après `CUser_CheckAppOwnership` ; une app est
   marquée empruntée si la réponse est vraie et que `familyShared` est vrai ou que
   `owner` / `realOwner` diffère du compte courant. Le registre est vidé au
   changement de compte.

Code :

- `src/feats/familyshare.hpp` / `src/feats/familyshare.cpp` :
  `observeOwnership`, `isHiddenFromServer`.
- `src/feats/apps.cpp` : filtrage sortant `CMsgClientGamesPlayed`.
- `src/hooks.cpp` : filtrage ciblé 9406 et appel `observeOwnership`.
- `src/feats/stats_policy.cpp` : `StatsPolicy::hasNativeLicense`.

## Compilation et installation

```bash
cd engine/slssteam-x64
make -j"$(nproc)" bin/SLSsteam.so     # cible unique ; le make global demande
                                       # tools/library-inject/main.cpp (absent ici)
cd ../..
python3 main.py install-engine --no-build
```

`install-engine` copie `bin/SLSsteam.so` et `bin/library-inject.so` dans
`~/.local/share/SLSsteam/`, réécrit le wrapper `steam-x64.sh` et crée
`~/.config/SLSsteam/config.yaml` depuis `res/config.yaml` s'il manque.

## Vérifications

Journal du moteur : `~/.SLSsteam.log`

- Bon signe au chargement : `Loaded successfully`.
- Bon signe partage familial :
  - `FamilySharing: recorded lender <compte> for AppId=<ID> ...`
  - `FamilyShare: hiding appid <ID> from GamesPlayed`
  - `FamilySharing: filtered StopPlaying ...`
- Mauvais signe : `FamilyShare: hiding appid` absent alors qu'un jeu ajouté ou
  partagé est lancé → le masquage ne s'applique pas, la déconnexion à 5 minutes
  revient.

Contrôles texte après build :

```bash
strings engine/slssteam-x64/bin/SLSsteam.so | grep -E "FamilyShar"
```

## Pièges déjà vus

- Le client Steam Linux est passé en 64 bits (`steamrt64/steamclient.so`) le
  11 novembre 2026 : l'ancien moteur 32 bits ne se charge plus, le repli
  `ubuntu12_32` plante. Le projet cible uniquement `steamrt64`.
- `make` global échoue sur `tools/library-inject/main.cpp` manquant : utiliser
  la cible `bin/SLSsteam.so`.
- Les hooks `IClientAppManager::RunIPCFrame`, `IClientUserStats::RunIPCFrame` et
  le ping `steamui.so` ont changé de signature sur ce client : ils sont rendus
  optionnels, les crochets vtable DLC/lancement de l'AppManager ne s'installent
  pas. Possession, apps, manifestes et partage familial fonctionnent.
- `~/.config/SLSsteam/config.yaml` est créé seulement s'il est absent : après une
  mise à jour du moteur, vérifier que `DisableFamilyShareLock: yes` y est (le
  défaut compilé est `true`).
- Le Lua est relu à chaud par le moteur ; écrire le fichier pendant que Steam
  tourne suffit.

## Si un AppID n'est pas détecté

1. Vérifier que `<Steam>/config/stplug-in/steamlunix.lua` existe et contient
   `addappid(<APPID>)`.
2. Vérifier `Loaded successfully` puis les lignes `FamilyShar` dans
   `~/.SLSsteam.log`.
3. Vérifier que le profil actif contient l'AppID (`python3 main.py profiles`).
4. Vérifier que le processus Steam tourne bien en `steamrt64` et que le wrapper
   `~/.local/share/SLSsteam/steam-x64.sh` est utilisé (pas le lanceur Steam
   standard).

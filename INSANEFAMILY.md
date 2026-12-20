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

1. **Masquer à l'envoi** : dans `Apps::sendGamesPlayed` (`src/feats/apps.cpp`), toutes
   les entrées réelles du `CMsgClientGamesPlayed` sortant sont retirées quand
   `DisableFamilyShareLock` est actif, qu'elles viennent d'un profil jeu ou de la
   bibliothèque du compte. Le client garde son état local « en jeu », mais le serveur
   ne voit aucun jeu : le profil Steam n'affiche rien, aucun bail de partage n'est
   créé, et les membres de la famille peuvent lancer le même jeu plusieurs fois.
   La présence riche sortante est également supprimée pendant le masquage.
2. **Ne plus réécrire `owner_id`** : les `set_owner_id(1)` ont été supprimés.
3. **Ne plus bloquer le trafic entrant** : `hkCMInterface_RecvPkt` laisse passer les
   messages ; seul `SharedLibraryStopPlaying` (9406) est filtré pour retirer les
   entrées des apps masquées (message vidé si la liste devient vide).
4. **Suivi des jeux empruntés** : `FamilyShare::observeOwnership` est appelé dans
   `hkUser_CheckAppOwnership` juste après `CUser_CheckAppOwnership` ; le registre est
   vidé au changement de compte (conservé pour le journal).
5. **Succès/stats en mémoire** : `src/feats/achievementcache.{hpp,cpp}` intercepte
   les `CMsgClientStoreUserStats2` (eMsg 5466) sortants (WebSocket et chemin classique)
   pendant qu'un jeu masqué tourne, fusionne les stats par `stat_id` en mémoire et
   les renvoie au serveur avec le **vrai AppID** (`game_id` réel) quand le jeu se
   ferme, c'est-à-dire quand il disparaît du `CMsgClientGamesPlayed` sortant. Si
   l'envoi échoue (contexte WebSocket indisponible), le tampon est conservé et
   réessayé au prochain événement.
6. **Serveurs online du vrai jeu** : `FakeAppIds::getFakeAppId` renvoie 0 quand
   `DisableFamilyShareLock` est actif, donc l'AppID réel est utilisé partout
   (Networking, Matchmaking, GameCoordinator, etc.) au lieu de Spacewar ou d'un
   AppID factice. La furtivité vient du masquage `GamesPlayed` ci-dessus, pas d'un
   changement d'AppID. Le système de downgrade Steam a été retiré du wrapper Python.

Code :

- `src/feats/familyshare.hpp` / `src/feats/familyshare.cpp` :
  `observeOwnership`, `isHiddenFromServer` (vrai pour toute app tant que
  `DisableFamilyShareLock` est actif).
- `src/feats/apps.cpp` : filtrage sortant `CMsgClientGamesPlayed` (tous les jeux),
  suivi des AppIds lancés et déclenchement du vidage des stats à la fermeture.
- `src/feats/achievementcache.hpp` / `.cpp` : cache mémoire des stats/succès par
  AppID réel et envoi à la fermeture.
- `src/feats/manifestcode.cpp` : capture des `StoreUserStats2` sortants, envoi
  différé via `sendClientFrame` sur la WebSocket Steam, suppression de la présence
  riche.
- `src/feats/fakeappid.cpp` : `FakeAppIds` ignoré pendant le masquage (AppID réel
  pour l'online).
- `src/hooks.cpp` : filtrage ciblé 9406, appel `observeOwnership`, capture du
  chemin classique `CProtoBufMsgBase::Send`.
- `src/feats/stats_policy.cpp` : `StatsPolicy::hasNativeLicense`.
- `steamlunix_core.py`, `ui/i18n.py`, `ui/theme.py` : restes du downgrade Steam
  supprimés (marqueur client 32 bits, textes et styles de downgrade).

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
  - `FamilyShare: hiding appid <ID> from GamesPlayed` (pour tout jeu lancé)
  - `FamilySharing: filtered StopPlaying ...`
  - `AchievementCache: buffered N stat(s) for appid <ID> ...`
  - `AchievementCache: sent N stat(s) for real appid <ID> with real game_id to server`
  - `FakeAppIds: disabled by DisableFamilyShareLock, real AppId kept for online servers`
- Mauvais signe : `FamilyShare: hiding appid` absent alors qu'un jeu est lancé →
  le masquage ne s'applique pas, la déconnexion à 5 minutes revient ; ou aucune
  ligne `AchievementCache: sent` à la fermeture du jeu → le contexte WebSocket
  était indisponible (les stats restent en mémoire pour un nouvel essai).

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

#!/usr/bin/env python3
"""Stealth Lunix entry point: CLI commands or Qt GUI."""

from __future__ import annotations

import argparse
import atexit
import os
import sys

import steamlunix_core as core


def cmd_status(args) -> int:
    cfg = core.Config.load()
    steam = cfg.steam_path
    manager = core.ProfileManager()
    active = manager.first_or_default(cfg.last_profile)
    status = core.engine_status(steam)
    lua = core.lua_status(steam)
    print("%s %s" % (core.APP_NAME, core.CURRENT_VERSION))
    print("Steam          : %s" % (steam or "introuvable"))
    print("Steam actif    : %s%s" % (
        "oui" if core.is_steam_running(steam) else "non",
        " (client %s bits)" % core.running_client_kind() if core.running_client_kind() else ""))
    print("Moteur source  : %s" % ("present" if status["source_present"] else "absent"))
    print("Moteur 64 bits : %s (%s)" % ("oui" if status["installed"] else "non", status["module"]))
    print("Wrapper LD_AUDIT: %s" % ("oui" if status["wrapper_present"] else "non"))
    print("Processus injecte: %s" % ("oui" if status["injected"] else "non"))
    print("Log moteur charge: %s (%s)" % ("oui" if status["log_loaded"] else "non", status["log_path"]))
    print("Lua present    : %s (%d entrees)" % (
        "oui" if lua["present"] else "non", lua["entries"]))
    if active:
        print("Profil actif   : %s (%d entrees)" % (active.name, len(active.games)))
    return 0


def cmd_profiles(args) -> int:
    manager = core.ProfileManager()
    for name in sorted(manager.profiles):
        profile = manager.profiles[name]
        print("%s\t%d entrees" % (name, len(profile.games)))
        for game in profile.games:
            print("  %-10s %-4s %s" % (game.id, game.type, game.name))
    return 0


def cmd_profile(args) -> int:
    manager = core.ProfileManager()
    name = args.name
    if args.action == "create":
        profile = manager.create_profile(name)
        print("Profil cree: %s" % profile.name if profile else "Nom invalide")
        return 0
    if args.action == "delete":
        return 0 if manager.delete(name) else 1
    profile = manager.get(name)
    if not profile:
        print("Profil introuvable: %s" % name, file=sys.stderr)
        return 1
    if args.action == "add":
        if not str(args.appid).isdigit():
            print("AppID invalide", file=sys.stderr)
            return 2
        game = core.Game(str(args.appid), args.game_name or "App %s" % args.appid,
                         "DLC" if args.type == "dlc" else "Game")
        profile.add_game(game)
        profile.export()
        print("Ajoute: %s %s" % (game.id, game.name))
    elif args.action == "remove":
        print("Retire" if profile.remove_game(str(args.appid)) else "Absent")
        profile.export()
    elif args.action == "dlc":
        if not str(args.appid).isdigit():
            print("AppID invalide", file=sys.stderr)
            return 2
        dlcs = core.fetch_game_dlcs(str(args.appid), args.game_name or "", None)
        added = sum(1 for dlc in dlcs if profile.add_game(dlc))
        profile.export()
        print("%d DLC trouve(s), %d ajoute(s)" % (len(dlcs), added))
    elif args.action == "import-installed":
        cfg = core.Config.load()
        added = core.add_installed_games(profile, cfg.steam_path)
        print("%d jeu(x) installe(s) ajoute(s)" % added)
    return 0


def cmd_lua(args) -> int:
    cfg = core.Config.load()
    manager = core.ProfileManager()
    profile = manager.first_or_default(args.profile or cfg.last_profile)
    if not profile:
        print("Aucun profil", file=sys.stderr)
        return 1
    if not cfg.steam_path:
        print("Steam introuvable", file=sys.stderr)
        return 1
    for path in core.write_lua(profile.games, cfg.steam_path, profile.name):
        print("Ecrit: %s" % path)
    return 0


def cmd_cleanup(args) -> int:
    cfg = core.Config.load()
    removed = core.cleanup_session(cfg.steam_path)
    print("Lua retire: %s" % ", ".join(removed) if removed else "Rien a retirer")
    return 0


def cmd_install_engine(args) -> int:
    cfg = core.Config.load()
    if not cfg.steam_path:
        print("Steam introuvable", file=sys.stderr)
        return 1
    print("Installation du moteur dans %s" % cfg.steam_path)
    code = core.install_engine(cfg.steam_path, no_build=args.no_build,
                               container=args.container, on_output=print)
    if code == 0:
        print("Moteur installe.")
    else:
        print("Echec installation (code %d)" % code, file=sys.stderr)
    return code


def cmd_restore(args) -> int:
    cfg = core.Config.load()
    if not cfg.steam_path:
        print("Steam introuvable", file=sys.stderr)
        return 1
    print("Arret de Steam et restauration...")
    code = core.restore_steam(cfg.steam_path, on_output=print)
    print("Restauration terminee." if code == 0 else "Restauration partielle (code %d)" % code)
    return code


def cmd_launch(args) -> int:
    cfg = core.Config.load()
    manager = core.ProfileManager()
    profile = manager.first_or_default(args.profile or cfg.last_profile)
    if not profile:
        print("Aucun profil", file=sys.stderr)
        return 1
    if not cfg.steam_path:
        print("Steam introuvable", file=sys.stderr)
        return 1
    if not core.ensure_engine_installed(cfg.steam_path):
        print("Moteur non installe. Lancez: main.py install-engine", file=sys.stderr)
        return 1
    cfg.last_profile = profile.name
    cfg.save()
    core.ensure_steam_profile_links(manager, cfg.steam_path)
    games = core.get_launch_games_for_profile(profile, manager)
    core.stealth_launch(cfg.steam_path, profile, games)
    print("Steam lance avec le profil '%s' (%d entrees)." % (profile.name, len(games)))
    if args.wait:
        try:
            while core.is_steam_running(cfg.steam_path):
                import time
                time.sleep(1.0)
        except KeyboardInterrupt:
            pass
        removed = core.cleanup_session(cfg.steam_path)
        print("Session terminee, Lua retire: %s" % ", ".join(removed))
    else:
        print("Le Lua reste actif jusqu'a 'main.py cleanup'.")
    return 0


def cmd_gui(args) -> int:
    try:
        from gui import run_gui
    except ImportError as err:
        print("Interface graphique indisponible (PyQt6/PyQt5 manquant): %s" % err, file=sys.stderr)
        print("Utilisez les commandes CLI: python3 main.py status", file=sys.stderr)
        return 1
    return run_gui()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="stealthlunix", description=core.APP_NAME)
    parser.add_argument("--version", action="version", version=core.CURRENT_VERSION)
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("status", help="etat Steam, moteur et Lua")
    sub.add_parser("profiles", help="lister les profils")
    sub.add_parser("cleanup", help="retirer le Lua de la session")
    sub.add_parser("gui", help="interface graphique")

    p = sub.add_parser("profile", help="gerer un profil")
    p.add_argument("action", choices=["create", "delete", "add", "remove", "dlc", "import-installed"])
    p.add_argument("name")
    p.add_argument("appid", nargs="?")
    p.add_argument("--game-name", default="")
    p.add_argument("--type", choices=["game", "dlc"], default="game")

    p = sub.add_parser("install-engine", help="compiler et installer le moteur")
    p.add_argument("--no-build", action="store_true")
    p.add_argument("--container", action="store_true")

    p = sub.add_parser("restore", help="arreter Steam, retirer moteur et Lua")

    p = sub.add_parser("launch", help="lancer Steam en mode furtif")
    p.add_argument("profile", nargs="?")
    p.add_argument("--wait", action="store_true", help="attendre la fin de Steam puis nettoyer")

    lp = sub.add_parser("lua", help="ecrire le Lua du profil")
    lp.add_argument("profile", nargs="?")
    return parser


def main(argv: list[str]) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        return cmd_gui(args)
    handlers = {
        "status": cmd_status,
        "profiles": cmd_profiles,
        "profile": cmd_profile,
        "lua": cmd_lua,
        "cleanup": cmd_cleanup,
        "install-engine": cmd_install_engine,
        "restore": cmd_restore,
        "launch": cmd_launch,
        "gui": cmd_gui,
    }
    try:
        return handlers[args.command](args)
    except RuntimeError as err:
        print("Erreur: %s" % err, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

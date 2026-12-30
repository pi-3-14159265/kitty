"""Unified command-line interface for installed Kitty builds."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def _ensure_windows_launchers():
    if os.name != "nt":
        return

    local_app_data = os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        return

    launcher_dir = Path(local_app_data) / "Microsoft" / "WindowsApps"
    if not launcher_dir.is_dir():
        return

    python = str(Path(sys.executable)).replace('"', '""')
    launchers = {
        "kitty.cmd": '@echo off\r\n"%s" -m kitty %%*\r\n' % python,
        "kitty-build.cmd": '@echo off\r\n"%s" -m comp %%*\r\n' % python,
        "kitty-decomp.cmd": '@echo off\r\n"%s" -m decomp %%*\r\n' % python,
    }
    for name, content in launchers.items():
        target = launcher_dir / name
        try:
            if not target.is_file() or target.read_text(encoding="utf-8") != content:
                target.write_text(content, encoding="utf-8", newline="")
        except OSError:
            return


def main(argv=None):
    _ensure_windows_launchers()
    parser = argparse.ArgumentParser(
        prog="kitty",
        description="Compile and decompile Kitty/Scratch projects",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("version", help="print the Kitty version")

    build = subparsers.add_parser(
        "build",
        aliases=["compile", "comp"],
        help="compile Python source into .sb3",
    )
    build.add_argument("scripts", nargs="+", help="Python files or a directory")
    build.add_argument("-o", "--output", help="output .sb3 path")
    build.add_argument("--lean", action="store_true",
                       help="compile custom blocks that never wait and never call themselves as one procedure")
    build.add_argument("--recursion", action="store_true",
                       help="with --lean, allow custom blocks that call themselves")
    build.add_argument("--pause", action="store_true",
                       help="with --lean, allow custom blocks that wait")
    build.add_argument("--fast", "-fast", action="store_true",
                       help="rewrite the script to run fewer blocks (includes --lean --recursion --pause)")

    run = subparsers.add_parser("run", help="play an .sb3 file in your browser")
    run.add_argument("source", help="the .sb3 file to play")
    run.add_argument("-v", "--verbose", action="store_true",
                     help="print what the project and the player do while it plays")
    run.add_argument("--watch", action="store_true", help="reload the page's project when the .sb3 file changes")
    run.add_argument("--port", type=int, default=0, help="port on 127.0.0.1 (default: any free port)")
    run.add_argument("--no-browser", action="store_true", help="print the address without opening a browser")

    decompile = subparsers.add_parser(
        "decomp",
        aliases=["decompile"],
        help="decompile .sb3 into a Kitty Python project folder",
    )
    decompile.add_argument("source", help="Scratch .sb3 file")
    decompile.add_argument("directory", nargs="?", help="new or empty output folder")

    args = parser.parse_args(argv)
    if args.command == "version":
        import kitty
        print(kitty.__version__)
        return 0
    if args.command == "run":
        from kitty_player import main as run_main
        options = ["--port", str(args.port)]
        options += ["--verbose"] if args.verbose else []
        options += ["--watch"] if args.watch else []
        options += ["--no-browser"] if args.no_browser else []
        return run_main([args.source, *options])
    if args.command in {"build", "compile", "comp"}:
        from comp import main as build_main
        forwarded = []
        if args.lean:
            forwarded.append("--lean")
        if args.recursion:
            forwarded.append("--recursion")
        if args.pause:
            forwarded.append("--pause")
        if args.fast:
            forwarded.append("--fast")
        if args.output:
            forwarded.extend(["--output", args.output])
        return build_main([*forwarded, *args.scripts])

    from decomp import main as decompile_main
    return decompile_main(args.source, args.directory)


if __name__ == "__main__":
    raise SystemExit(main())

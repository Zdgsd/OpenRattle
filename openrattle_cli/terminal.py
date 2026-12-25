"""The human side of OpenRattle. Slash commands are parsed only from user input."""
import argparse
import os
import subprocess
import sys
from pathlib import Path

from .policy import ROOT, Policy, model_checker
from .provider import Astra, Provider
from .session import Session, count
from .state import MAX_BATCH, SKILL, project, valid_text
from .workspace import Refused, Workspace

HELP = """Enter a coding request, or use a local command:
  /changes    Review edits    /undo     Reverse the latest edit
  /check      Replay cases    /status   Last request, usage and time
  /guard [enable|reset]       Review the repeated-read policy
  /remember TEXT              Add a project note
  /memory     List notes      /forget   Delete notes and clear chat
  /skill NAME TEXT            Save a reusable prompt
  /skills     List prompts    /drop NAME   Delete a prompt
  /use NAME [TASK]            Send a saved prompt to the model
  /clear      Clear chat and read cache    /quit   End session
The model receives notes on every request and skills only on /use."""


def visible(text):
    return "".join(ch if ch.isprintable() or ch == "\n" else ascii(ch)[1:-1] for ch in str(text))


def tell(text):
    print("  " + visible(text).replace("\n", "\n  "), flush=True)


def confirm(question):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        tell("Approval requires an interactive terminal. Declined.")
        return False
    try:
        return input(f"\n{question} Type yes to approve [no] › ").strip() == "yes"
    except EOFError:
        return False


def report(policy):
    s = policy.state
    model = "AnTT dispatch model enabled" if policy.verify else "native replay only"
    totals = [count(len(s.cases), "dispatch case"), count(len(s.conflicts), "conflict case"),
              count(len(s.stalls), "read stall")]
    return f"Local checks passed · {', '.join(totals)} · {model}"


def command(session, line, screen=None):
    cmd, _, arg = line.partition(" ")
    arg = arg.strip()
    state, policy, w = session.state, session.policy, session.workspace
    tell = session.tell
    if cmd == "/help":
        tell(HELP)
    elif cmd == "/status":
        tell(session.status())
    elif cmd == "/check":
        policy.check(state.early)
        if policy.verify:
            policy.verify(state.cases)
        tell(report(policy))
    elif cmd == "/guard":
        if arg in ("enable", "reset"):
            tell(policy.select(arg == "enable", w.confirm))
        else:
            tell(policy.propose())
    elif cmd == "/clear":
        session.clear()
        if screen:
            screen.clear()
        tell("Cleared chat and read cache. Session undo remains available.")
    elif cmd == "/changes":
        tell("\n".join(change.preview() for change in w.undo_stack) or "No session edits.")
    elif cmd == "/undo":
        w.undo()
        session.clear()
    elif cmd == "/memory":
        tell("\n".join(state.notes) or "No project notes.")
    elif cmd == "/remember":
        if not valid_text(arg) or len(state.notes) >= 12:
            raise Refused("Use /remember TEXT (1–512 printable characters, up to 12 notes).")
        state.notes.append(arg)
        state.save()
        tell("Saved. This note goes to the model with future requests in this project.")
    elif cmd == "/forget":
        if w.confirm("Remove all project notes and clear this chat?"):
            state.notes.clear()
            state.save()
            session.clear()
            if screen:
                screen.clear()
            tell("Notes and chat cleared.")
    elif cmd == "/skill":
        name, _, text = arg.partition(" ")
        if not SKILL.fullmatch(name) or not valid_text(text) or len(state.skills) >= 12:
            raise Refused("Use /skill name TEXT (lowercase name, 1–512 characters, up to 12 skills).")
        if name in state.skills:
            raise Refused("Name already used. Use /drop NAME before replacing it.")
        state.skills[name] = text
        state.save()
        tell(f"Saved. Run with /use {name}.")
    elif cmd == "/skills":
        tell("\n".join(f"{k} · {v}" for k, v in state.skills.items()) or "No project skills.")
    elif cmd in ("/use", "/drop"):
        name, _, task = arg.partition(" ")
        if name not in state.skills or (cmd == "/drop" and task):
            raise Refused("Unknown skill. Use /skills to list saved prompts.")
        if cmd == "/use":
            session.turn(state.skills[name] + (f"\nTask: {task}" if task else ""))
            tell(session.status())
        elif w.confirm(f"Delete skill {name}?"):
            del state.skills[name]
            state.save()
            tell("Skill removed.")
    else:
        tell("Unknown command. Use /help.")


def interactive(session, screen=None):
    tell = session.tell
    while True:
        try:
            line = (screen.read() if screen else input("\nopenrattle › ")).strip()
            if line in ("/quit", "/exit"):
                return 0
            if line.startswith("/"):
                command(session, line, screen)
            elif line:
                session.turn(line)
                tell(session.status())
        except EOFError:
            return 0
        except KeyboardInterrupt:
            if screen:
                import curses
                # ncurses can leave an interrupted read queued as a second input error.
                curses.flushinp()
            session.clear()
            tell("Interrupted. Check /changes and the files; completed edits remain on disk.")
        except Refused as exc:
            tell(exc)


def workspace_session(args, root, state, provider, verify, screen=None):
    show, approve = (screen.tell, screen.confirm) if screen else (tell, confirm)
    policy = Policy(state, show, verify=verify)
    session = Session(Workspace(root, policy, show, approve), provider, args.budget)
    if screen:
        screen.welcome = (f"{provider.model} · {provider.host}", str(root), report(policy))
    else:
        show(report(policy))
        show(f"OpenRattle · {root}\n{provider.model} at {provider.host} · {args.budget} attempts per request")
        show("Use a disposable project. Visible files, results and saved notes can go to the model.\n"
             "Edits and tests require review. /help for commands · Ctrl-C to interrupt.")
    if args.ask is not None:
        result = session.turn(args.ask)
        show(session.status())
        return 0 if result == "answered" else 1
    return interactive(session, screen)


def full_screen(args):
    if args.plain or args.demo or args.check or args.ask is not None:
        return False
    if sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get("TERM") not in (None, "", "dumb"):
        try:
            import curses
        except ImportError:
            pass
        else:
            try:
                curses.setupterm()
                if curses.tigetstr("cup"):
                    return True
            except curses.error:
                pass
    if args.tui:
        raise ValueError("--tui requires an interactive terminal with curses. Try --plain.")
    return False


def main():
    parser = argparse.ArgumentParser(prog="openrattle", description="Review coding changes in a local project.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="try a scripted session in a temporary project")
    mode.add_argument("--check", action="store_true", help="replay local cases offline and exit")
    mode.add_argument("--ask", metavar="TASK", help="handle one request and exit; approvals still require a terminal")
    display = parser.add_mutually_exclusive_group()
    display.add_argument("--tui", action="store_true", help="require the full-screen interface (automatic on supported terminals)")
    display.add_argument("--plain", action="store_true", help="use the line-oriented terminal")
    parser.add_argument("--workspace", type=Path, default=Path.cwd(), help="project directory (default: here)")
    parser.add_argument("--astra", action="store_true", help="use GPT-6.3 Astra via your local OpenCode Xingchi connection")
    parser.add_argument("--url", help="Chat Completions base URL or full /v1/responses endpoint")
    parser.add_argument("--model", help="model ID for a direct endpoint")
    parser.add_argument("--budget", type=int, default=os.environ.get("OPENRATTLE_BUDGET", "24"),
                        help="tool attempts per user request (1–64)")
    args = parser.parse_args()
    if not 1 <= args.budget <= MAX_BATCH:
        parser.error("budget must be 1–64")
    if args.astra and (args.url is not None or args.model is not None):
        parser.error("--astra selects its own provider and model; omit --url and --model")
    if args.ask is not None and not args.ask.strip():
        parser.error("--ask requires a nonempty request")
    if args.tui and (args.ask is not None or args.check or args.demo):
        parser.error("--tui is for interactive sessions; omit --ask, --check and --demo")
    try:
        use_tui = full_screen(args)
        verify = model_checker()
        if args.demo:
            from .demo import demonstrate
            demonstrate(tell, verify)
            return 0
        root = args.workspace.resolve(strict=True)
        if not root.is_dir():
            raise ValueError("workspace must be a directory")
        with project(root) as state:
            if args.check:
                tell(report(Policy(state, tell, verify=verify)))
                return 0
            if ROOT.is_relative_to(root) or root.is_relative_to(ROOT):
                raise ValueError("choose a --workspace separate from the running OpenRattle installation")
            if args.astra:
                provider = Astra()
            else:
                url = args.url or os.environ.get("OPENRATTLE_URL", "http://127.0.0.1:8080")
                model = args.model or os.environ.get("OPENRATTLE_MODEL", "qwythos-35b")
                provider = Provider(url, model, os.environ.get("OPENRATTLE_KEY", ""))
            if use_tui:
                import curses
                from .tui import Screen

                def launch(win):
                    screen = Screen(win, root, provider.model, args.budget)
                    try:
                        sys.stdout.write("\x1b[?2004h")  # Bracket multiline pastes on supporting terminals.
                        sys.stdout.flush()
                        return workspace_session(args, root, state, provider, verify, screen)
                    finally:
                        sys.stdout.write("\x1b[?2004l")
                        sys.stdout.flush()

                try:
                    return curses.wrapper(launch)
                except curses.error as exc:
                    raise RuntimeError("Terminal error. Check completed edits before restarting with --plain.") from exc
            return workspace_session(args, root, state, provider, verify)
    except (OSError, RuntimeError, ValueError, RecursionError, subprocess.TimeoutExpired) as exc:
        print(f"OpenRattle stopped: {visible(exc)}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130

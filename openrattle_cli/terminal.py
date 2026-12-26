"""The human side of OpenRattle. Slash commands are parsed only from user input."""
import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from .policy import ROOT, Policy, model_checker
from .provider import Astra, Provider
from .session import Session, count
from .state import MAX_BATCH, SKILL, Project, project, valid_text
from .workspace import Refused, Workspace

HELP = """Enter a coding request, or use a local command:
  /plan       Read only       /build    Allow reviewed edits and tests
  /models     Choose a model  /model ID   Set a direct model on this endpoint
  /tasks      Show checklist  /todo TEXT  Add task    /done N   Toggle task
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


def test_tools_available():
    from .runner import BWRAP
    return all(os.access(p, os.X_OK) for p in (BWRAP, '/usr/bin/prlimit', '/usr/bin/python3'))


def doctor():
    tell(f'Python {sys.version.split()[0]} · {sys.platform}')
    try:
        import curses
    except ImportError:
        supported = False
    else:
        try:
            curses.setupterm()
            supported = bool(curses.tigetstr('cup'))
        except (curses.error, OSError):
            supported = False
    tell('Terminal · ' + ('cursor positioning available' if supported else 'try --plain or a UTF-8 terminal with curses'))
    tell('Bubblewrap · ' + ('test tools installed; namespaces untested' if test_tools_available() else
                            'tests unavailable; install bubblewrap, util-linux and python3'))
    tell('Model · no network probe. Use --astra or --url URL --model ID. Try --tour offline.')
    tell('Native gate · running offline controls…')
    with tempfile.TemporaryDirectory() as tmp:
        tell(report(Policy(Project(Path(tmp)), tell, verify=model_checker())))
    return 0


def choose_model(session, name, screen):
    from .demo import Tour
    if isinstance(session.provider, Tour):
        raise Refused('The offline tour cannot connect to a provider. Exit and open a project first.')
    direct = getattr(session, 'direct', session.provider)
    if not name:
        if not screen:
            session.tell(f'{session.provider.model} · {session.provider.host}. Use /model ID or start with --astra.')
            return
        options = []
        if isinstance(direct, Provider):
            models = [direct.model, *os.environ.get('OPENRATTLE_MODELS', '').split(',')[:24]]
            options.extend((m, direct.host) for m in dict.fromkeys(models) if valid_text(m))
        options.append(('Astra', 'Xingchi via local OpenCode'))
        options.append(('Connect', 'Use another endpoint without an API key'))
        index = screen.pick('Models · switches clear chat', options)
        if index is None:
            return
        if index == len(options) - 1:
            url = screen.field('Connect · no API key', 'Model endpoint URL', 'Only enter a trusted URL. No keys or passwords.')
            if not url:
                return
            model = screen.field('Connect · no API key', 'Model ID', 'Enter the model name from your provider.')
            if not model:
                return
            try:
                selected = direct = Provider(url, model, '')
                _ = selected.endpoint.port
            except ValueError as exc:
                raise Refused('Use an HTTPS or loopback HTTP endpoint without credentials and a valid model ID.') from exc
        elif index == len(options) - 2:
            try:
                selected = Astra()
            except (ValueError, OSError, RecursionError) as exc:
                raise Refused('Astra unavailable. Start your local OpenCode v2 service configured for Xingchi.') from exc
        else:
            name = options[index][0]
            selected = direct
    else:
        if not isinstance(direct, Provider) or not valid_text(name) or ' ' in name:
            raise Refused('Use /model ID on a direct connection. For a different endpoint restart with --url and --model.')
        selected = direct
    if name:
        if selected is session.provider and selected.model == name:
            return
        selected.model = name
    session.direct = direct
    session.provider = selected
    session.clear()
    if screen:
        screen.clear()
        screen.model = selected.model
    session.tell(f'{selected.model} · {selected.host}. Chat and read snapshots cleared. Project notes still apply.')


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
        tell(HELP + ('\n/new fresh chat · /sessions switch chats · /rename TITLE · /close\n'
                     'F1 /keys · F2 /settings · F3 /dashboard · F4 /diff · Ctrl-F /find\n'
                     '/context · /activity · /about · /theme · /sidebar · /details\n'
                     'Ctrl-P commands · Tab models · @path Tab complete · Ctrl-X then 1–7 for tabs' if screen else ''))
    elif screen and cmd in screen.dialogs:
        screen.open_dialog(cmd)
    elif screen and cmd in ('/new', '/sessions'):
        screen.switch_chat(session, cmd == '/new')
    elif screen and cmd == '/rename':
        if not valid_text(arg) or len(arg) > 80:
            raise Refused('Use /rename TITLE (1–80 printable characters).')
        screen.title = arg
    elif screen and cmd == '/close':
        if w.confirm('Close this chat and discard its dialogue and draft? Edits and undo stay.'):
            screen.switch_chat(session, False, close=True)
    elif cmd in ('/plan', '/build'):
        session.plan = cmd == '/plan'
        tell('Plan · model tools are read-only.' if session.plan else 'Build · edits and tests require review.')
    elif cmd in ('/model', '/models'):
        choose_model(session, arg, screen)
    elif cmd in ('/todo', '/done', '/tasks'):
        tasks = session.tasks
        if cmd == '/todo':
            if not valid_text(arg) or len(tasks) >= 24:
                raise Refused('Use /todo TEXT (up to 24 tasks of 512 characters each).')
            tasks.append((False, arg))
        elif cmd == '/done':
            if len(arg) > 2 or not arg.isdecimal() or not 1 <= int(arg) <= len(tasks):
                raise Refused('Use /done N with a number from /tasks.')
            done, task = tasks[int(arg) - 1]
            tasks[int(arg) - 1] = (not done, task)
        tell('\n'.join(f'{i}. [{"x" if done else " "}] {task}' for i, (done, task) in enumerate(tasks, 1))
             or 'No tasks yet. Add one with /todo TEXT.')
    elif screen and cmd in ('/sidebar', '/details'):
        screen.toggle(cmd)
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
    session = Session(Workspace(root, policy, show, approve), provider, args.budget, view=screen)
    session.plan = args.plan
    if screen:
        screen.session = session
        screen.tour = args.tour
        screen.model = provider.model
        screen.project = visible(root.name).replace('\n', ' ')
        screen.configure(None if args.tour else root)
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
    if args.plain or args.demo or args.check or args.doctor or args.ask is not None:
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
    if args.settings:
        raise ValueError('--settings requires an interactive terminal with curses.')
    if args.tui:
        raise ValueError("--tui requires an interactive terminal with curses. Try --plain.")
    return False


def start(args, verify, screen=None):
    if args.settings:
        if screen is None:
            raise ValueError('--settings requires an interactive terminal with curses.')
        screen.configure(ROOT)
        try:
            screen.open_dialog('/settings')
        except EOFError:
            pass
        return 0
    root = (args.workspace or args.directory or Path.cwd()).expanduser().resolve(strict=True)
    if screen and not (args.tour or args.workspace or args.directory) and (
            root == Path.home().resolve() or root.is_relative_to(ROOT) or ROOT.is_relative_to(root)):
        screen.configure(ROOT)
        hint = 'Choose a disposable project without secrets.'
        while True:
            try:
                choice = screen.field('Open a project', 'Project path · Enter for offline tour', hint)
                if choice is None:
                    return 0
                if not choice:
                    args.tour = True
                    break
                if choice == '/settings':
                    screen.open_dialog('/settings')
                    continue
                try:
                    root = Path(choice).expanduser().resolve(strict=True)
                    if root.is_dir() and not (root.is_relative_to(ROOT) or ROOT.is_relative_to(root)):
                        break
                except (OSError, ValueError, RuntimeError):
                    pass
                hint = 'Choose an existing folder separate from the installation.'
            except EOFError:
                return 0
    if args.tour:
        from .demo import Tour
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'practice'
            root.mkdir()
            (root / 'banner.txt').write_text('Hello, Jo!\n')
            if not screen:
                tell('Offline tour · Send any request to review a scripted greeting change. Try /undo afterward.')
            return workspace_session(args, root, Project(Path(tmp)), Tour(), verify, screen)
    if not root.is_dir():
        raise ValueError('workspace must be a directory')
    if not args.check and (ROOT.is_relative_to(root) or root.is_relative_to(ROOT)):
        raise ValueError('Choose a project separate from the installation, or run openrattle --tour.')
    with project(root) as state:
        if args.check:
            tell(report(Policy(state, tell, verify=verify)))
            return 0
        if args.astra:
            provider = Astra()
        else:
            url = args.url or os.environ.get('OPENRATTLE_URL', 'http://127.0.0.1:8080')
            model = args.model or os.environ.get('OPENRATTLE_MODEL', 'qwythos-35b')
            provider = Provider(url, model, os.environ.get('OPENRATTLE_KEY', ''), args.stream)
        return workspace_session(args, root, state, provider, verify, screen)


def main():
    parser = argparse.ArgumentParser(prog="openrattle", description="Review coding changes in a local project.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="try a scripted session in a temporary project")
    mode.add_argument('--tour', action='store_true', help='practice a reviewed edit offline in a temporary project')
    mode.add_argument('--doctor', action='store_true', help='check local installation without contacting a provider')
    mode.add_argument("--check", action="store_true", help="replay local cases offline and exit")
    mode.add_argument("--ask", metavar="TASK", help="handle one request and exit; approvals still require a terminal")
    mode.add_argument('--settings', action='store_true', help='open settings on their own, without a project or model')
    display = parser.add_mutually_exclusive_group()
    display.add_argument("--tui", action="store_true", help="require the full-screen interface (automatic on supported terminals)")
    display.add_argument("--plain", action="store_true", help="use the line-oriented terminal")
    parser.add_argument('directory', type=Path, nargs='?', help='project directory (default: here)')
    parser.add_argument('--workspace', type=Path, help='alternative to the positional project directory')
    parser.add_argument('--plan', action='store_true', help='start with read-only model tools')
    parser.add_argument('--stream', action='store_true', help='request streaming Chat Completions; TUI previews answer text')
    parser.add_argument("--astra", action="store_true", help="use GPT-6.3 Astra via your local OpenCode Xingchi connection")
    parser.add_argument("--url", help="Chat Completions base URL or full /v1/responses endpoint")
    parser.add_argument("--model", help="model ID for a direct endpoint")
    parser.add_argument("--budget", type=int, default=os.environ.get("OPENRATTLE_BUDGET", "24"),
                        help="tool attempts per user request (1–64)")
    args = parser.parse_args()
    if not 1 <= args.budget <= MAX_BATCH:
        parser.error("budget must be 1–64")
    if args.directory and args.workspace:
        parser.error('choose either a directory or --workspace')
    if args.settings and (args.plain or args.directory or args.workspace or args.astra or args.url or args.model
                          or args.stream or args.plan):
        parser.error('--settings opens the interactive terminal without a project or model')
    if args.astra and (args.url is not None or args.model is not None or args.stream):
        parser.error('--astra selects its own provider and model; omit --url, --model and --stream')
    if args.ask is not None and not args.ask.strip():
        parser.error("--ask requires a nonempty request")
    if args.tui and (args.ask is not None or args.check or args.demo or args.doctor):
        parser.error('--tui is for interactive sessions; omit --ask, --check, --demo and --doctor')
    try:
        if args.doctor:
            return doctor()
        use_tui = full_screen(args)
        verify = None if args.settings else model_checker()
        if args.demo:
            from .demo import demonstrate
            demonstrate(tell, verify)
            return 0
        if not use_tui:
            return start(args, verify)
        import curses
        from .tui import Screen

        def launch(win):
            screen = Screen(win, Path.cwd(), '', args.budget)
            try:
                curses.set_escdelay(50)
            except curses.error:
                pass
            try:
                sys.stdout.write('\x1b[?2004h')
                sys.stdout.flush()
                return start(args, verify, screen)
            finally:
                sys.stdout.write('\x1b[?2004l')
                sys.stdout.flush()

        try:
            return curses.wrapper(launch)
        except curses.error as exc:
            raise RuntimeError('Terminal error. Check completed edits before restarting with --plain.') from exc
    except (OSError, RuntimeError, ValueError, RecursionError, subprocess.TimeoutExpired) as exc:
        print(f"OpenRattle stopped: {visible(exc)}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130

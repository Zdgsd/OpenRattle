"""The human side of OpenRattle. Slash commands are parsed only from user input."""
import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from .policy import ROOT, Policy, model_checker
from .provider import Astra, Provider, descriptions
from .runner import TOOLS_REQUIRED, test_tools_installed
from .session import Session, count
from .skills import BUILTINS
from .state import SKILL, Project, project, valid_text
from .workspace import SEARCH_MODES, Refused, Workspace

HELP = """Enter a coding request, or use a local command:
  /plan       Read only       /build    Allow reviewed edits and tests
  /models     Choose a model  /model ID   Set a direct model on this endpoint
  /tasks      Show checklist  /todo TEXT  Add task    /done N   Toggle task
  /changes    Review edits    /undo     Reverse the latest edit
  /journal    Last request    /recover  Inspect an interrupted operation
  /python-change TASK         Require a reviewed Python edit and current unittest results
  /stage-python TASK          Review and test Python changes in a private candidate
  /map [NAME]                 Python imports, definitions, aliases and referencing scopes
  /plan FILE.py ...           Select a staged edit checklist; /plan refreshes it in read-only mode
  /stage-plan TASK            Stage Python edits limited to the selected files
  /repair-python TASK         Reproduce one failure, stage a fix and allow two repairs
  /retry-repair TASK          Review a saved partial fix and start a fresh repair
  /candidate                  Show the combined diff    /discard-candidate   Remove checkpoint
  /review-python /path/to/checks.json    Check and review a staged candidate offline
  /rollback-candidate         Review restoring promoted files from the checkpoint
  /check      Replay cases    /status   Last request, usage and time
  /tools      List workspace tools and test prerequisites
  /guard [enable|reset]       Review the repeated-read policy
  /remember TEXT              Add a project note
  /memory     List notes      /forget [N]  Delete one or all notes and clear chat
  /ponytail [on|off]          Inspect or change compact coding guidance
  /skill NAME TEXT            Save a reusable prompt
  /skills     List prompts    /drop NAME   Delete a project prompt
  /use NAME [TASK]            Send a project or bundled ECC prompt
  /clear      Clear chat and read cache    /quit   End session
The model receives notes on every request. /use adds a prompt to this chat."""


def test_tools_available():
    return test_tools_installed()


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
                selected = direct = Provider(url, model, '', read_pages=session.read_pages, repo_search=session.repo_search)
                _ = selected.endpoint.port
            except ValueError as exc:
                raise Refused('Use an HTTPS or loopback HTTP endpoint without credentials and a valid model ID.') from exc
        elif index == len(options) - 2:
            try:
                selected = Astra(read_pages=session.read_pages, repo_search=session.repo_search)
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
        return input(f"\n{question} Type yes to approve [no] › ") == "yes"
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
    elif cmd == '/build' or (cmd == '/plan' and not arg):
        session.plan = cmd == '/plan'
        tell('Plan · model tools are read-only.' if session.plan else 'Build · edits and tests require review.')
        if session.plan and session.planned:
            from .planning import plan
            plan(session)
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
    elif cmd == "/journal":
        tell(w.journal.summary())
    elif cmd == "/recover":
        session.clear()
        if w.journal.pending and session.decision:
            session.decision = ("Blocked", "interrupted operation; start a fresh request")
        tell(w.journal.recover())
    elif cmd in ("/map", "/plan", "/stage-plan"):
        from .planning import plan, show_map

        if cmd == "/map":
            tell(show_map(w, arg))
        elif cmd == "/plan":
            plan(session, arg)
        elif arg:
            session.stage(arg, paths=plan(session, start=True))
            tell(session.status())
        else:
            raise Refused("Use /stage-plan TASK after selecting files with /plan.")
    elif cmd in ("/python-change", "/stage-python", "/repair-python", "/retry-repair"):
        if not arg:
            raise Refused(f"Use {cmd} TASK to request a Python edit and test run.")
        if cmd == "/python-change":
            session.turn(arg, python_change=True)
        else:
            session.stage(arg, repair=cmd == "/repair-python", retry=cmd == "/retry-repair")
        tell(session.status())
    elif cmd in ("/candidate", "/discard-candidate"):
        from .candidate import Candidate

        candidate = Candidate(w)
        if cmd == "/candidate":
            tell(candidate.summary())
        else:
            tell(candidate.discard())
    elif cmd in ("/review-python", "/rollback-candidate"):
        from .review import review, rollback

        session.clear()
        session.decision = None
        session.accepted = session.failed_review = None
        session.last = "Blocked · review did not complete. Inspect /journal."
        if cmd == "/review-python":
            path = Path(arg)
            session.last, session.accepted = review(w, path)
            if session.accepted is None:
                session.failed_review = (path, w.journal.requests[-1]["calls"][0]["target"])
        else:
            session.last = rollback(w)
        tell(session.status())
    elif cmd == "/tools":
        schemas = descriptions(session.read_pages, session.repo_search)
        tools = {name: text for name, (text, _) in schemas.items()}
        if not test_tools_installed():
            tools["test"] = f"unavailable · {TOOLS_REQUIRED}"
        tell("\n".join(f"{name} · {text}" for name, text in tools.items()))
    elif cmd == "/check":
        policy.check(state.early)
        if policy.verify:
            policy.verify(state.cases)
        if w.journal.pending:
            raise Refused("Unresolved operation. Inspect /journal and use /recover.")
        tell(f"{report(policy)} · {count(w.journal.check(), 'historical Python decision')} replayed")
    elif cmd == "/guard":
        if arg in ("enable", "reset"):
            tell(policy.select(arg == "enable", w.confirm))
        else:
            tell(policy.propose())
    elif cmd == "/clear":
        session.clear()
        session.planned = ()
        if screen:
            screen.clear()
        tell("Cleared chat and read cache. Session undo remains available.")
    elif cmd == "/changes":
        tell("\n".join(change.preview() for change in w.undo_stack) or "No session edits.")
    elif cmd == "/undo":
        w.undo()
        session.clear()
    elif cmd == "/memory":
        tell("\n".join(f"{i}. {note}" for i, note in enumerate(state.notes, 1)) or "No project notes.")
    elif cmd == "/remember":
        if not valid_text(arg) or len(state.notes) >= 12:
            raise Refused("Use /remember TEXT (1–512 printable characters, up to 12 notes).")
        state.notes.append(arg)
        state.save()
        tell("Saved. This note goes to the model with future requests in this project.")
    elif cmd == "/forget":
        if arg and arg not in {str(i) for i in range(1, len(state.notes) + 1)}:
            raise Refused("Use /memory to find the note number, then /forget N.")
        target = f"note {arg}" if arg else "all project notes"
        if w.confirm(f"Remove {target} and clear this chat?"):
            if arg:
                del state.notes[int(arg) - 1]
            else:
                state.notes.clear()
            state.save()
            session.clear()
            if screen:
                screen.clear()
            tell("Note removed and chat cleared." if arg else "Notes and chat cleared.")
    elif cmd == "/ponytail":
        if arg not in ("", "on", "off"):
            raise Refused("Use /ponytail on or /ponytail off.")
        if arg:
            session.ponytail = arg == "on"
        tell(f"Ponytail guidance: {'on' if session.ponytail else 'off'} for this session.")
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
        tell("\n".join(f"{k} · {v}" for k, v in (BUILTINS | state.skills).items()))
    elif cmd in ("/use", "/drop"):
        name, _, task = arg.partition(" ")
        prompts = BUILTINS | state.skills if cmd == "/use" else state.skills
        if name not in prompts or (cmd == "/drop" and task):
            raise Refused("Unknown skill. Use /skills to list saved prompts.")
        if cmd == "/use":
            session.turn(prompts[name] + (f"\nTask: {task}" if task else ""))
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
    session = Session(Workspace(root, policy, show, approve), provider, args.budget, ponytail=args.ponytail,
                      read_pages=args.read_pages, repo_search=args.repo_search, reserve_verification=args.reserve_verification,
                      compact_context=args.compact_context, parallel_reads=args.parallel_reads, view=screen)
    risk = "No tool count cap. Provider charges can accumulate. Ctrl-C to interrupt."
    session.plan = args.plan
    if screen:
        screen.session = session
        screen.tour = args.tour
        screen.model = provider.model
        screen.project = visible(root.name).replace('\n', ' ')
        screen.configure(None if args.tour else root)
    else:
        show(report(policy))
        limit = risk if args.budget is None else f"{args.budget} attempts per request"
        show(f"OpenRattle · {root}\n{provider.model} at {provider.host} · {limit}")
        show("Use a disposable project. Visible files, results and saved notes can go to the model.\n"
             "Edits and tests require review. /help for commands · Ctrl-C to interrupt.")
    if session.workspace.journal.pending:
        show(session.workspace.journal.summary())
    if args.ask is not None or args.python_change is not None or args.stage_python is not None:
        change = args.ask is None
        if args.stage_python is not None:
            result = session.stage(args.stage_python)
        else:
            result = session.turn(args.python_change if change else args.ask, python_change=change)
        show(session.status())
        if change:
            return 0 if session.decision and session.decision[0] == "CandidateReady" else 1
        return 0 if result == "answered" else 1
    return interactive(session, screen)


def full_screen(args):
    if (args.plain or args.demo or args.check or args.doctor or args.ask is not None
            or args.python_change is not None or args.stage_python is not None):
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


def tool_budget(text):
    if text == "unlimited":
        return None
    if not text.isascii() or not text.isdecimal() or int(text) < 1:
        raise argparse.ArgumentTypeError("expected a positive tool count or unlimited")
    return int(text)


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
            policy = Policy(state, tell, verify=verify)
            journal = Workspace(root, policy, tell, confirm).journal
            if journal.pending:
                tell(journal.summary())
                return 1
            tell(report(policy))
            return 0
        if args.astra:
            provider = Astra(read_pages=args.read_pages, repo_search=args.repo_search)
        else:
            url = args.url or os.environ.get('OPENRATTLE_URL', 'http://127.0.0.1:8080')
            model = args.model or os.environ.get('OPENRATTLE_MODEL', 'qwen4-35b')
            provider = Provider(url, model, os.environ.get('OPENRATTLE_KEY', ''), stream=args.stream,
                                read_pages=args.read_pages, repo_search=args.repo_search)
        return workspace_session(args, root, state, provider, verify, screen)


def main():
    parser = argparse.ArgumentParser(prog="openrattle", description="Review coding changes in a local project.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="try a scripted session in a temporary project")
    mode.add_argument('--tour', action='store_true', help='practice a reviewed edit offline in a temporary project')
    mode.add_argument('--doctor', action='store_true', help='check local installation without contacting a provider')
    mode.add_argument("--check", action="store_true", help="replay local cases offline and exit")
    mode.add_argument("--ask", metavar="TASK", help="handle one request and exit; approvals still require a terminal")
    mode.add_argument("--python-change", metavar="TASK", help="require a reviewed Python edit and current unittest results")
    mode.add_argument("--stage-python", metavar="TASK", help="stage reviewed Python changes outside the project and test the candidate")
    mode.add_argument('--settings', action='store_true', help='open settings on their own, without a project or model')
    display = parser.add_mutually_exclusive_group()
    display.add_argument("--tui", action="store_true", help="require the full-screen interface (automatic on supported terminals)")
    display.add_argument("--plain", action="store_true", help="use the line-oriented terminal")
    parser.add_argument('directory', type=Path, nargs='?', help='project directory (default: here)')
    parser.add_argument('--workspace', type=Path, help='alternative to the positional project directory')
    parser.add_argument('--plan', action='store_true', help='start with read-only model tools')
    parser.add_argument('--stream', action='store_true', help='request streaming Chat Completions; TUI previews answer text')
    parser.add_argument("--astra", action="store_true", help="use GPT-6.3 Astra via your local OpenCode Xingchi connection")
    parser.add_argument("--url", help="Chat Completions base URL, /v1/responses or /v1/messages endpoint")
    parser.add_argument("--model", help="model ID for a direct endpoint")
    parser.add_argument("--ponytail", action="store_true", help="use compact Ponytail coding guidance")
    parser.add_argument("--read-pages", action="store_true", help="allow bounded line ranges on the read tool")
    parser.add_argument("--repo-search", choices=SEARCH_MODES,
                        help="enable filename globs (files) or globs plus Python name lookup (python)")
    parser.add_argument("--reserve-verification", action="store_true",
                        help="reserve room for a full read, edit, test and answer on finite Python changes")
    parser.add_argument("--compact-context", action="store_true",
                        help="shorten repeated or pre-edit reads and prompt for a report after passing Python tests")
    parser.add_argument("--parallel-reads", action="store_true",
                        help="collect 2–4 independent full-file reads together, rechecking the group before delivery")
    parser.add_argument("--budget", type=tool_budget, default=os.environ.get("OPENRATTLE_BUDGET", argparse.SUPPRESS),
                        help="positive tool count or unlimited (interactive: unlimited; one-shot and pipes: 24)")
    args = parser.parse_args()
    one_shot = args.ask is not None or args.python_change is not None or args.stage_python is not None
    if not hasattr(args, "budget"):
        interactive_turn = not one_shot and sys.stdin.isatty() and sys.stdout.isatty()
        args.budget = None if interactive_turn else 24
    if args.plan and (args.python_change is not None or args.stage_python is not None):
        parser.error('--plan permits only read-only model tools')
    if args.ask is not None and not args.ask.strip():
        parser.error("--ask requires a nonempty request")
    if args.python_change is not None and not args.python_change.strip():
        parser.error("--python-change requires a nonempty request")
    if args.stage_python is not None and not args.stage_python.strip():
        parser.error("--stage-python requires a nonempty request")
    if args.tui and (one_shot or args.check or args.demo or args.doctor):
        parser.error("--tui is for interactive sessions; omit --ask, --python-change, --stage-python, --check, --demo and --doctor")
    if args.directory and args.workspace:
        parser.error('choose either a directory or --workspace')
    if args.settings and (args.plain or args.directory or args.workspace or args.astra or args.url or args.model
                          or args.stream or args.plan):
        parser.error('--settings opens the interactive terminal without a project or model')
    if args.astra and (args.url is not None or args.model is not None or args.stream):
        parser.error('--astra selects its own provider and model; omit --url, --model and --stream')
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
    except (OSError, RuntimeError, ValueError, RecursionError, subprocess.TimeoutExpired, Refused) as exc:
        print(f"OpenRattle stopped: {visible(exc)}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130

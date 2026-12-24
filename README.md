# agent-grid

[![shellcheck](https://github.com/smokepm/manager-agent-grid/actions/workflows/shellcheck.yml/badge.svg)](https://github.com/smokepm/manager-agent-grid/actions/workflows/shellcheck.yml)
![version](https://img.shields.io/badge/version-0.24.0-61afef)
![license](https://img.shields.io/badge/license-MIT-98c379)
![platform](https://img.shields.io/badge/runs%20on-Linux%20%7C%20WSL-c678dd)

Run several Claude Code agents side by side in tmux, one per folder. Give each folder a queue of tasks and its agent works through them in order. Add `--manager` for a manager that oversees them: it tries to refute or break each analyst's work and sends problems back before the next task starts. Add `--gh` to also connect those folders to GitHub and auto-push Claude's code changes. Works on Linux (Fedora, Ubuntu/Debian) and on Windows through WSL.

<p align="center"><img src="docs/demo.svg" alt="spawn opens with its logo, then three folders are picked to open as agents" width="820"></p>

Or the same agents as a page in your browser, with `spawn --web`:

<p align="center"><img src="docs/web-demo.gif" alt="spawn in the browser: three folders are picked and given a task, one agent asks permission and is answered with a button, and each shows whether its work was checked" width="820"></p>

```
spawn                 pick folders, get a tmux grid with Claude running in each
spawn --gh            same, plus connect each folder to GitHub and auto-push changes
spawn --manager       same grid, plus a manager that tests each analyst's finished work
spawn --worktrees 3   three agents on one repo, each on its own branch
spawn -w work         reopen a saved workspace
spawn --overview      every agent's status at a glance; jump to the one that needs you
spawn --queue add "…" give a folder's agent its next task; it starts when the last one is done
spawn --web           the same agents as a page in your browser, no terminal needed
spawn --doctor        check that everything is set up
```

## What you get

- **spawn**: a folder picker that opens each selection in a tiled tmux pane (or tab) running Claude, or any command you choose. When a command exits (like `/exit` in Claude), the pane stays as a normal shell.
- **GitHub mode, `spawn --gh`**: connects each picked folder to a repo (choose an existing one, or create a private one), then commits and pushes code after every Claude turn in those panes. Data files never leave your machine. Plain `spawn` never touches GitHub.
- **Worktrees, `spawn --worktrees N`**: N agents on the same repo, each in its own git worktree and branch, so they don't edit the same files.
- **Workspaces**: save a base folder, folder selection, and options under a name, and reopen them with one command.
- **Status and notifications**: every pane shows **[working]**, **[needs you]**, **[done]**, or **[checks failed]**, the status bar counts them, and you get a desktop notification when an agent finishes or needs you.
- **Self-verification**: put a check script in a folder's `.agent-grid/verify.sh`, and Claude can't finish a turn until it passes. Failures go back to Claude to fix, automatically.
- **An optional manager, `spawn --manager`**: analysts write a workflow for each process their code runs. When one finishes, the manager runs every workflow in a contained copy of the folder, runs your own checks (your tests, known-good outputs, and hidden checks only you can see), then a second Claude tries to refute or break the work. Real problems go back to the analyst, and nothing is pushed until the work survives.
- **A task queue per folder**: list the tasks in `.agent-grid/queue.md` and the agent works through them in order, each in a fresh conversation. With the manager on, a task has to pass before the next one starts.
- **Orchestration**: start every agent on the same prompt or on each folder's own `TASK.md`, message all agents at once, and see everything in one overview with live previews.
- **A page in your browser, `spawn --web`**: pick folders, describe the task, and answer Claude with buttons, for people who'd rather not use a terminal. It shows the same agents as the grid.
- **Token use per agent**: each pane shows what its folder used today, and `spawn --stats` breaks it down by folder, including the manager's tests.
- **Doctor**: one command that checks the whole setup and shows recent auto-push activity.
- **Environment**: zsh with oh-my-zsh and Powerlevel10k, a themed tmux with handy key bindings, a Python venv (pandas, openpyxl, jupyter), Claude Code, the GitHub CLI, a Nerd Font, and VS Code terminal settings.
- **WSL extra**: `winpy` runs Windows Python, for scripts that need Windows-only libraries like win32com or xlwings.

## Install

### Windows (WSL)

1. Clone or download this repo on Windows.
2. In PowerShell, from the repo's `windows` folder:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\setup-windows.ps1
   ```
   This installs the font and VS Code extensions, then WSL with the latest Fedora (`-Distro Ubuntu` for Ubuntu). Installing WSL needs an Administrator PowerShell; if that step is skipped, rerun as admin. Restart if asked.
3. Open the distro from the Start menu, create your Linux user, and run the command the script printed. It looks like:
   ```bash
   cp -r "/mnt/c/Users/<you>/agent-grid" ~/agent-grid && bash ~/agent-grid/install.sh
   ```

### Linux (Fedora, Ubuntu/Debian)

```bash
git clone https://github.com/<owner>/agent-grid ~/agent-grid
bash ~/agent-grid/install.sh
```

For a private repo, either download the ZIP, or install the GitHub CLI first (`sudo dnf install gh` or `sudo apt install gh`), run `gh auth login`, then `gh repo clone <owner>/agent-grid ~/agent-grid`.

### Both

The installer asks one question, an optional GitHub org for `spawn --gh` (blank means your personal account), sets everything up, and finishes with a `spawn --doctor` report.

| Option | Effect |
|---|---|
| `--no-shell` | Skip oh-my-zsh, Powerlevel10k, and changing your login shell |
| `--no-vscode` | Skip VS Code install, settings, and extensions |
| `--autostart` | Open every new terminal inside tmux (off by default) |
| `--no-autostart` | Turn that back off |

Then:

1. Open a new terminal (on Linux, log out and back in first). The Powerlevel10k wizard runs once. If you use `--autostart`, choose **Instant prompt: Off**.
2. `claude` to log in.

The first `spawn --gh` walks you through `gh auth login` if you haven't done it.

## Usage

### spawn

| Command | What it does |
|---|---|
| `spawn` | Picker for folders under the current directory, then Claude in each |
| `spawn -b ~/projects` | Picker for folders under `~/projects` |
| `spawn api web` | Open those folders directly, no picker |
| `spawn --gh` | GitHub mode: connect the folders and auto-push Claude's changes |
| `spawn --manager` | Launch with the manager (a manager pane, and reviews of each analyst's finished work) |
| `spawn --no-manager` | Launch without it, when it's on in the config (`REVIEW_DEFAULT=1`) or a workspace |
| `spawn --worktrees 3` | Three agents on the current repo, each on its own branch |
| `spawn -r` | Resume each folder's last conversation (fresh Claude if none) |
| `spawn -R` | Pick which past conversation to resume in each folder, with a preview |
| `spawn --import-desktop` | WSL: bring Claude Desktop app sessions into WSL |
| `spawn -c "npm run dev"` | Run any command instead of Claude |
| `spawn -c ""` | Plain shells |
| `spawn -t` | One tab per folder instead of a tiled grid |
| `spawn --close` | Close each pane when its command exits, instead of keeping a shell |
| `spawn --prompt "text"` | Start every agent on the same prompt |
| `spawn --prompt-file TASK.md` | Start each agent on its own folder's `TASK.md` |
| `spawn --overview` | All agents, most urgent first, with a live preview; Enter jumps there |
| `spawn --test [DIR]` | Run the manager's test on a folder now |
| `spawn --watch [DIR]` | Follow the manager's reviews of a folder live |
| `spawn --findings [DIR]` | A folder's open findings: everything found since its last passing test, including findings handed to you |
| `spawn --web` | Open spawn as a page in your browser (see [In the browser](#in-the-browser-spawn---web)) |
| `spawn --web-icon` | WSL: put a **spawn** icon on the Windows desktop that opens that page |
| `spawn --stats [DAYS]` | Per folder, the last 7 days (or DAYS): handoffs, passes, send-backs, times it came to you, median wait, check coverage, and tokens used (analysts and manager) |
| `spawn --queue [DIR]` | A folder's task queue: show it, `add TEXT`, `edit`, `pause`, `resume`, or `next` (see [The queue](#the-queue)) |
| `spawn --setup [DIR]` | Have Claude set up a folder's checks, with a summary for you to confirm |
| `spawn --hidden [DIR]` | Your hidden checks for a folder, kept outside it |
| `agent-check init` | Start a folder's `checks.toml` by hand |
| `agent-check` | Run a folder's check commands yourself |
| `spawn --clean` | Delete every test copy |
| `spawn --send "text"` | Message running agents (pick which, or `--all`). It skips, and names, any that are asking you something or where Claude isn't running |
| `spawn -h` | All options |

Options combine, e.g. `spawn --gh -r -b ~/projects`.

In the picker: type to filter, `Enter` adds a folder, `Tab` marks several, `Esc` or **[ Done ]** launches. The preview shows each folder's git status and files. `.` is the base folder itself.

### In the browser: `spawn --web`

```bash
spawn --web                # opens the page; keep it running while you use it
spawn --web-icon           # WSL: a desktop icon that does the same, with no terminal window
```

- **Start**: tick folders, describe the task, press Start. You can give each folder its own task, line up several tasks (they go in [the queue](#the-queue)), turn the manager on, or continue the last conversation.
- **Follow along**: each agent is a conversation, with what it did folded into one line. Orange always means an agent needs you.
- **Side by side**: every agent at once, tiled like tmux, each with its own conversation, message box, and answer buttons. The names along the top, or – on a pane, show or hide it (the agent keeps going), and ⤢ opens one full size. The button is there when two or more agents are open.
- **Close**: × on a pane ends that agent. **Close all** next to Replied ends every agent that has replied and has no tasks left on its list. Both ask first, and an agent that has gone back to work in the meantime is left open. Files and conversations are saved. Replied only means Claude has ended its turn, so read its last message before closing. The label says what checked the work: **Replied, not checked**, **Passed your checks** (your `verify.sh`), **Passed the manager's test**, or **The manager read it, nothing was run**. Only work that passed a check gets the green tick.
- **Answer**: permissions, choices, and the folder trust question show up as buttons. The page checks the question is still the one on screen before it answers.
- **Screen**: Claude's own terminal screen, for anything the page doesn't cover, such as logging in the first time. If Claude asks something the page can't read, it says so and sends you here.
- **After an update**: open spawn again, and the page restarts itself on the new version. Your agents keep going.

The page drives the same tmux panes, so you can use it and the terminal at the same time. Agents it starts open in their own tmux windows. Closing the page doesn't stop them.

Messages are pasted into Claude, which labels longer ones as pasted text. The page shows that label too.

**Who can use it.** Only you, on this computer. It listens on `127.0.0.1`, and needs a key that changes every time it starts; `spawn --web` opens the page with it. Each person runs their own copy with their own Claude login.

It needs `python3` and nothing else. It uses port 7788, or the next free one; `WEB_PORT` in the config changes that. Started from the icon, it ends itself after 30 minutes with no page open and no agents running (`WEB_IDLE_MINUTES`, 0 to keep it on).

### Workspaces

```bash
spawn --save work -b ~/projects api web     # save these folders (and launch them)
spawn --save clients -b ~/clients           # pick nothing to save just the base folder
spawn -w work                               # reopen
spawn -w work -r --gh                       # options given with -w override what's saved
spawn --list                                # list workspaces
spawn --forget work                         # delete one
```

A workspace saved without folders opens the picker under its base folder, which makes a handy shortcut for a directory you work in often.

### Past conversations: `spawn -R`

```
spawn -R                                    # pick folders, then a conversation for each
spawn -R api web                            # same, for these folders
spawn -w work -R                            # with a workspace (saving with -R remembers it)
```

After you pick folders, `-R` shows each folder's past Claude conversations, newest first: when it was last used and its title (Claude's summary, or your first message), with a preview of the last few messages. Pick one to resume it in that folder's pane, or **[ New conversation ]** (or `Esc`) to start fresh. Folders with no past conversations skip the question. `-r` is the quick version: it resumes each folder's most recent conversation without asking. Set `PICK_SESSIONS=1` to always be asked.

**Claude Desktop sessions on WSL.** The Desktop app keeps its Code sessions in your Windows profile, named after the Windows path (`C--Users-...`), so Claude Code in WSL never sees them. agent-grid brings them over, renamed to match the WSL path, before `-R` and `-r` look (marked **[desktop]** in the list), and `spawn --import-desktop` does it on demand. It copies, so the Desktop app keeps its own; a conversation continued in both places keeps the newer copy. `spawn --doctor` tells you when there are Desktop sessions WSL hasn't seen. Conversations from the Desktop app's Chat tab live in your claude.ai account, not on disk, so they can't be resumed here.

### GitHub mode: `spawn --gh`

1. For each folder you pick, spawn checks for a GitHub remote. Connected folders go straight through. For the rest, it opens a picker of your org's repos (filtered by folder name) to connect to, or creates a new private repo.
2. The panes open with auto-push on, marked **[auto-push]** on the pane border.
3. Every time Claude finishes a turn in one of those panes, its code changes are committed and pushed.

What gets pushed:

- **Only code:** changes to tracked files, plus new files matching `CODE_EXT` (by default common source files: `py md toml ts tsx js jsx sh sql r R go rs`). Spreadsheets, CSV, PDF, JSON, and anything else stay local unless already tracked.
- New repos get a `.gitignore` that keeps data files, `Archive/`, `__pycache__/`, and Claude worktrees out.
- Connecting to an existing repo never changes your files. It lists what differs, and the next Claude turn pushes that list, so review it first.

Auto-push is per pane. The same folder opened with plain `spawn` (or a plain `claude`) doesn't push. If you `/exit` and start `claude` again in an [auto-push] pane, it still pushes. To connect a folder without launching anything, run `gh-connect` inside it (`gh-connect -h` for options).

Every auto-push attempt is logged to `~/.local/state/agent-grid/auto-commit.log`, and `spawn --doctor` shows the latest entries, including failed pushes and why.

### Worktrees: `spawn --worktrees N`

Run it inside a git repo (or pass `-b` or a folder). Each pane runs `claude --worktree agent-1`, `agent-2`, and so on, so every agent works in its own copy of the repo on its own branch. Panes are labeled `repo: agent-1` etc. Add `--gh` to push each agent's branch as it works.

### Status and notifications

Every agent pane reports what it's doing on its border:

| Label | Meaning |
|---|---|
| **[setting up checks]** | A setup Claude is building this folder's checks (`spawn --setup`) |
| **[checks ready: your turn]** | Setup has posted its summary and questions: answer them, then type `/exit` |
| **[working]** | Claude is working on your last message |
| **[checking]** | Running the folder's verification |
| **[manager testing]** | The manager is testing this agent's last change; the agent waits for the verdict |
| **[manager queued for Excel]** | Waiting for another folder's Excel test to finish |
| **[needs you]** | Claude is waiting for permission or input |
| **[needs your decision]** | A workflow stopped on purpose (exit 3) until you decide something, such as which of two sources is right. The analyst isn't sent back for it |
| **[context 250k: /clear before the next task]** | The session's latest reply carried more than `CONTEXT_WARN_K` thousand tokens. A fresh session is faster and keeps early decisions from getting buried; the analyst's `NOTES.md` carries over |
| **[done]** | Finished its turn |
| **[checks failed]** | Verification still failed after `VERIFY_MAX` tries, handed back to you |
| **[manager flagged]** | Handed back to you: the manager still sees problems after `REVIEW_MAX` rounds, the analyst stopped without writing a workflow it was asked for, your hidden checks failed, or the manager couldn't test safely |
| **[task 2/5]** | The folder's queue: task 2 of 5 is in progress. **[next 3/5 paused]** or **[next 3/5 waiting]** when the next one is held (see [The queue](#the-queue)) |
| **[1.2M tokens today]** | Tokens this folder's agents and its manager tests used today: fresh input, cache reads, and output together. `spawn --stats` breaks them down |

The tmux status bar counts them (e.g. `2 need you  3 done`). When an agent finishes or needs you and you're not looking at its pane, you get a desktop notification (Windows toast on WSL, `notify-send` on Linux). Turn notifications off with `NOTIFY=0` in the config.

### Self-verification

Add a check to any folder:

```bash
mkdir -p .agent-grid
cat > .agent-grid/verify.sh << 'CHECK'
#!/usr/bin/env bash
# Exit 0 if the work is right, non-zero (with a helpful message) if not.
python3 -m pytest -q
CHECK
```

Every time Claude finishes a turn in that folder, the check runs (only if files changed since it last passed). If it fails, Claude is sent back with the output and told to fix the cause, up to `VERIFY_MAX` times (default 3). Only after the check passes does the turn end, and only then does `--gh` auto-push, so failing work never reaches GitHub. If it still fails, the pane shows **[checks failed]** and you're notified.

Good checks compare outputs against known-good results: tests, a reconciliation against last year's or hand-built totals, a schema check on an export. Results are logged and shown by `spawn --doctor`.

### The manager

The manager is opt-in: launch with `spawn --manager`, or set `REVIEW_DEFAULT=1` in the config to launch it every time. You'll see a pane labeled **manager**, and agent panes marked **[managed]**. Without it, the grid still runs `verify.sh` (see Self-verification), so your deterministic checks keep working. The agents doing the work are the analysts. The manager's only job is to refute or break their work.

Each review is done by a fresh Claude, started when an analyst hands off its finished work (see below). That's deliberate: a reviewer that sat through the analyst's reasoning tends to adopt it, while a fresh one sees only the work, your checks, and a written record of earlier rounds (see below). The manager pane is the shared view of all of it.

#### Workflows: the analyst's hand-off

A workflow is a repeatable run the manager can execute: a build, a test run, a report, a data run. The analyst writes one for each process its code runs:

```
.agent-grid/workflows/report/
  run.sh        the exact commands that produce the outputs, using paths relative to the folder
  WORKFLOW.md   Purpose, Inputs, Outputs, Correct means, Edge cases
```

Analysts are told about this at the start of each managed session. A handoff that changed code without a workflow goes back for one.

#### Your checks: the answer key

The analyst writes "Correct means," so on its own it can share the analyst's misunderstandings. Your checks are the independent part: they come from you, a spec, or known-good results, never from the code being tested. They live in `.agent-grid/checks.toml`.

You don't have to write them by hand. When you launch a folder that has no checks, `spawn` asks:

```
reports has no checks for the manager yet. Have Claude set them up first? [Y/n/never]
```

Say yes, and before the analyst starts, a setup Claude works out what "correct" means for the folder from independent sources: tests you wrote, a spec or requirements document, known-good outputs from a past release or an earlier checked run, and documents that state the rules. It writes `checks.toml`, runs the checks to confirm they pass, and ends with a summary: each check and where it came from, what's protected, anything it couldn't find or had to assume, and what the checks can't catch. While it works the pane shows **[setting up checks]**; when its summary is up, **[checks ready: your turn]**. Look it over, correct anything it got wrong, and type `/exit`. The analyst then starts in the same pane. Run `spawn --setup ~/projects/reports` any time to set up or review a folder's checks; "never" stops the question for that folder.

The setup Claude is told never to take a rule or an expected value from the code being tested, or from Claude memory notes or earlier sessions, since any of those could carry the code's mistakes. It runs with Claude's auto memory off, so nothing it learns leaks into the analyst's sessions. It searches only the folder and the one it sits in, and asks you for anything it can't find there. Its summary is worth your one look: everything after trusts it.

To write them by hand instead, `agent-check init` creates a commented `checks.toml`:

```toml
protect = ["tests/", "SPEC.md"]          # yours: analysts can read and run these, never change them

[[check]]                                # commands that must pass, after the workflows run
name = "unit tests"
run = "python3 -m pytest -q tests/"

[[golden]]                               # known inputs, known-good outputs
name = "March sample"
inputs = { "data/input.csv" = ".agent-grid/golden/march/input.csv" }
expect = { "out/report.csv" = ".agent-grid/golden/march/report.csv" }
```

- **Protected paths:** your own tests, fixtures, and specs. Coding agents are known to "fix" a failing test by editing the test; here they can't. `checks.toml`, `.agent-grid/golden/`, and `review.md` are always protected.
- **Check commands:** anything that exits 0 when the work is right: a test suite, a validator, a script that re-adds a total. They run from the folder root in the test copy, after the workflows.
- **Golden tests:** the workflow runs in its own copy with the known inputs swapped in, and each output must match its known-good version exactly. Text files ignore Windows line endings, and `.xlsx` files compare cell values. Where exact is too strict (timestamps, ordering), `compare` names a command that decides instead.

Your files are read-only to analysts: agent-grid blocks their edits to them, and blocks shell commands that would change them. Analysts can still read and run them, because seeing what fails is how they fix the code. They're also told that if a check looks wrong, they should stop and say so rather than change the code to fit it. A script that writes there anyway is caught at the next test: the result says your files changed and you're notified. Your files are never auto-pushed to GitHub. A folder without `checks.toml` still gets tested, but every pass says only the analyst's own criteria were used. Run `agent-check` in the folder any time to run your check commands yourself.

**Your hidden checks.** Write a few checks of your own with `spawn --hidden ~/projects/reports`: scripts that exit 0 when the work is right, using cases you worked out yourself. They're kept in `~/.config/agent-grid/hidden/`, outside the folder, and agent-grid blocks analysts from reading them, so the code can't be tuned to them. They run on every test, and a failure comes to you, not the analyst, because either the code or your check is wrong. The files go by the folder's path, so run `spawn --hidden` again after moving a folder. (The block stops the obvious ways of reading them; treat it as a strong deterrent, not a vault.)

What checks can't cover is behavior no test or known-good example reaches: a new kind of input, a changed rule. That's the manager's main target, and your own review is still the last check.

#### Outputs

If your checks read files the workflows write, list them under `outputs` in `checks.toml`:

```toml
outputs = ["out/report.csv"]
```

They're deleted from the test copy before the workflows run, so a workflow that stops writing one fails instead of passing on an old copy.

#### Domain packs and plugins

Some kinds of projects have their own notion of "correct": a field with its own rules, reference data, or known-good results. Two things let you teach agent-grid about one, without changing agent-grid itself.

A **domain pack** is a short file of extra setup steps, saved as `~/.config/agent-grid/domains/<name>.md`: a title, a "Use when:" line, and the steps. Setup reads them all and follows the one that fits the folder, or none.

The simplest way to add a checker of your own is as a `[[check]]` command. `agent-check` ignores sections it doesn't know, so your checker can keep its settings in the same `checks.toml`, and `SETUP_TOOLS_EXTRA` (e.g. `"Bash(my-checker:*)"`) lets setup sessions run it without asking.

A **plugin** goes further, for a checker that applies to a whole kind of project: it can protect its own files, run golden tests (for example last period's inputs through the workflow), and add hidden checks. It's an executable at `~/.config/agent-grid/plugins/<name>/plugin`, which agent-grid runs as `plugin EVENT` from the folder (or a test copy of it), with `AGENT_GRID_DIR` set to the real folder and `AGENT_GRID_KEY` to its key. Exit 3 from any event means "doesn't apply to this folder"; anything it doesn't recognize should exit 3 too.

| Event | Run in | What the plugin does |
|---|---|---|
| `tools` | anywhere | Print setup's pre-approved tools, one per line, e.g. `Bash(mytool:*)` |
| `protect` | the folder | Print more paths analysts can't change, one per line |
| `remove` | a fresh copy | Print outputs to delete before the baseline run, so stale ones can't pass |
| `check` | the test copy, after the workflows | Print a report; exit 0 pass, 1 fail (back to the analyst), 2 can't be used (to you) |
| `golden` | a fresh copy | Print a JSON array of golden tests: `name`, `workflow`, `inputs` and `expect` (lists of `[path, file]` pairs), `remove`, `compare` |
| `hidden` | the test copy | Exit 0 pass, 1 fail (to you, not the analyst), 2 can't be used |

`spawn --doctor` lists the plugins it finds, and `agent-check` runs their checks along with yours.

#### Handoff: the manager checks finished work

The analyst works through the whole task at its own pace; nothing is tested while it works. When the task is done, it hands off: it makes sure its workflows are current, summarizes what it changed, and ends its reply with:

```
HANDOFF: ready for the manager
```

Analysts are told to do this at the start of each managed session. You can also hand off for them: type `/handoff` in the analyst's pane, or press `Ctrl+b H`. Then the test below runs once.

- **Fix rounds happen on their own.** If the manager sends problems back, the analyst's next finished turn is tested again, without another handoff, until the work passes or comes to you.
- **A reply without a code change comes to you.** If the analyst answers findings without changing any code or workflow (it disagrees, or the fix needs something only you can change, like your checks), running the same test again would give the same result. So the pane shows **[manager flagged]** and the log has the analyst's reply, instead of another round.
- **A new instruction is new work.** Anything you type other than `/handoff` cancels a pending handoff; the analyst hands off again when it's done.
- **Nothing is pushed until a handoff passes**, with `--gh`.

To test every turn that changed something instead, the way agent-grid used to, set `MANAGER_WHEN=every-turn`.

#### What happens at a handoff

1. **Checks.** `verify.sh` runs, if the folder has one.
2. **Workflow checks.** These cost nothing and run before anything else:
   - each workflow has both files and a "Correct means" section;
   - nothing refers to the folder by its full path, which would make a test in a copy touch the real files. Files in `_archive` folders are skipped, since they don't run. Analysts are also stopped from writing the full path into a workflow or code file in the first place.

   Problems go back to the analyst.
3. **Snapshot.** The folder is copied as it is right now. Folders on a Windows drive under WSL get their copy on the Windows side, so `winpy` and Excel can open the files.

   A folder over `WORKFLOW_COPY_MAX_MB` is copied without what's inside its `.scratch` and `_archive` folders, except anything a `run.sh` or `checks.toml` names by path. If it's still too big, list what the workflows don't need in `.agent-grid/copy-skip`, one folder or file per line; those are never copied. The file is yours, like `checks.toml`: analysts can't change it. The log, the manager, and the result all say what was left out. A folder that's still over the limit gets a read-only review instead: the manager reads the changes, and nothing is run.
4. **The analyst waits.** The pane shows **[manager testing]** until the verdict. Your other analysts keep working.
5. **Baseline.** Each `run.sh` runs once, exactly as written. Outputs your checks read (your `outputs` list, each golden test's expected outputs, and any a plugin names) are removed first, so a workflow that stops writing one can't pass on a stale copy. A failure goes straight back with the error. A workflow that exits 3 has stopped on purpose until you decide something (analysts are told to do this when sources disagree or an amount is over its maximum): the test stops there, the pane shows **[needs your decision]** with what it printed, and the analyst isn't sent back. You're notified once, not at every handoff, until it's resolved.
6. **Your checks.** Your check commands on this run's outputs, then each golden test in its own copy, and any checks a domain pack adds. If any fails, it goes straight back to the analyst with what failed, without spending a manager review. If `checks.toml` itself is unusable (a missing file, a renamed column), it comes to you instead.
7. **Your hidden checks**, if you've written any with `spawn --hidden`. A failure comes to you; the analyst isn't told.
8. **Refute or break it.** The manager, a second Claude, works in the copy with full tools:
   - checks the outputs against "Correct means" and your `review.md`, by computing rather than reading the code;
   - goes after what your checks can't see: anything new this year, and rules in the code they don't test;
   - feeds in altered inputs (duplicates, blanks, zero and negative amounts, values at and over limits, missing columns) and runs `agent-check` on the results, so your checks judge its attacks too;
   - reruns to confirm the results don't change, and reads the changed code for wrong rules.
9. **Verdict.**
   - **Graded findings** (`MANAGER_GRADING=1`, the default). Each problem is **BLOCKING** or **HARDENING**. BLOCKING means a wrong result on the real inputs, a broken rule from your instructions (a tie-out claimed but never checked, silently choosing between sources that disagree, an amount over a stated maximum), or a wrong result on realistic bad input. Everything else is HARDENING: unlikely made-up inputs, a crash where nothing wrong is written, stale docs. Only BLOCKING problems fail the test. HARDENING ones are listed in the saved review and counted in the pass line ("2 hardening item(s) for later"), without costing the analyst another round. `MANAGER_GRADING=0` fails on any problem.
   - Each round's findings and the analyst's reply to them are kept as a record, **including findings handed to you after the last round**. The next review gets that record and is told to verify each earlier finding is really fixed, and to raise a disputed one again only with new evidence that answers the analyst's argument. A pass clears the record. `spawn --findings` shows it.
   - **Fix rounds are quick re-checks** (`FIX_ROUND=quick`, the default). After a send-back, the manager doesn't test everything again. It reruns the workflows and your checks, confirms each earlier BLOCKING finding is fixed, and checks that the files changed since the last round didn't break what worked (it's given the list). It looks for new problems only in what changed, with a shorter time budget (`RECHECK_MINUTES`, default 10). The analyst is asked to fix only the BLOCKING findings, so the re-check has less to cover. `FIX_ROUND=full` tests in full every round, as before.
   - **A time budget.** The manager is told how long it has (`MANAGER_MINUTES`, default 20) and the clock time it ends, and spends it on what could change the real results first. When time is nearly up it gives its verdict on what it checked and lists what it didn't get to. It's stopped 10 minutes past its budget, and never past `TEST_TIMEOUT`.
   - Problems go straight back to the analyst, which picks up where it left off.
   - After `REVIEW_MAX` rounds (default 2), the pane shows **[manager flagged]** and you're notified.
   - A test that can't finish, from a timeout for example, is also flagged, never passed.
   - A pass is logged with what it covered, e.g. "passed: ran 1 workflow(s) in a copy; your 2 check command(s) passed; 1 golden test(s) matched; your 1 hidden check(s) passed; the manager found nothing". If something was missing, like golden tests, the line says so.
10. **Push.** With `--gh`, only a version that passed is pushed. If you edit a file by hand while a test runs, that edit isn't pushed until the next test has covered it.

A change to your checks or protected files triggers a new test even if no code changed. A handoff where only notes and docs changed (`.md` files such as NOTES.md or a write-up, outside `.agent-grid`) isn't tested again: it logs "only notes or docs (md) changed since the last passing test". `DOC_EXT` sets which extensions count (`DOC_EXT=` turns this off). In a folder with no workflows, code changes send the turn back for one. If the analyst then stops without changing anything, it comes straight to you with its reply, instead of being asked again. Where no code changed, the manager reads the changed text files (notes, configs), logged as "read-only review ... nothing was run". If only data or output files changed, it logs "nothing to review" rather than calling that a pass.

#### Containment

Each test runs inside [bubblewrap](https://github.com/containers/bubblewrap), because it runs the analyst's code and gives the manager a shell. The test copy is writable, `/tmp` is the test's own (nothing written there is left behind or seen outside), and your home directory is writable because Claude keeps its session files there, with these exceptions:

- **Read-only:** agent-grid itself, `~/.config/agent-grid` (your settings, hidden checks, domain packs, and plugins), each plugin's own folder, `~/.local/bin`, Claude's `settings.json`, `CLAUDE.md`, commands, skills and agents, `~/.venv` (the Python every real run uses, so a test can't install or upgrade packages in it), and your shell and git config. So nothing a test runs can rewrite your checks, the tools that run them, the hooks that enforce them, or the environment your real runs depend on.
- **Hidden:** `~/.ssh`, `~/.config/gh`, `~/.aws`, and `~/.gnupg`. A test never needs your credentials.

Everything else is read-only: the real folder, every folder beside it, and every Windows drive. So a script that writes to `S:\` by mistake fails instead of writing. `spawn --doctor` confirms it works.

**No containment, no test.** If bubblewrap isn't working, the manager doesn't run anything: the pane shows **[manager flagged]** and `spawn --doctor` says why. If you accept the risk, `ALLOW_UNCONTAINED=1` runs the workflows uncontained and limits the manager to reading (no shell, no edits).

Windows programs started from WSL (`winpy`, Excel) run on the Windows side, outside any Linux containment, so they could still write anywhere on Windows. The manager is told that writing outside the folder is a problem, but keeping outputs inside the folder is the real protection.

Excel tests take turns: if two folders' workflows use `winpy`, `win32com`, or `xlwings`, the second waits (**[manager queued for Excel]**), because Excel automation breaks when two runs drive it at once.

#### Your data

Test copies and saved reviews contain your project's data (which may be sensitive), so they're kept only as long as they're useful:

- **Passing copies** are deleted immediately.
- **The latest failed copy** for each folder is kept as `<folder>-last-failed` for `WORKFLOW_KEEP_DAYS` (default 3), so you can rerun the manager's inputs. The review file says where it is.
- **Saved reviews** are deleted after `REVIEW_KEEP_DAYS` (default 30).

Copies are private to your user. `spawn --clean` deletes every copy now.

**Keeping client data out of git.** Set `COMMIT_BLOCK_PATTERN` to a regular expression for data that must never be committed, for example parcel numbers: `COMMIT_BLOCK_PATTERN='\b[0-9]{3}-[0-9]{3}-[0-9]{2,3}\b'`. In every pane spawn opens, with or without the manager, an analyst's `git commit` that would add matching text (in changed or new files) is blocked, and the analyst is told which files and why. `auto-commit` skips the commit the same way. `COMMIT_BLOCK_ALLOW` exempts lines such as made-up examples (`'999-999-'`).

#### Watching a review

```bash
spawn --watch ~/projects/reports      # or Ctrl+b W in that analyst's pane
```

This shows a review as it happens: each step the hook takes (the baseline run, your checks, your golden tests), then everything the manager does (its reasoning, each command it runs, and the first lines of what came back), then the verdict. It stays open and picks up each new review for that folder, so a split with `Ctrl+b W` next to an analyst works like having its manager beside it. With no folder, it watches the pane you're in, or lets you pick an agent. Live logs contain your project's data and are kept for `REVIEW_KEEP_DAYS`.

#### Folder rules and the feed

Give the manager folder-specific rules in `.agent-grid/review.md`:

```markdown
Every record in the input file must appear exactly once in the output.
Never change the public functions in api.py; callers depend on them.
```

A folder with a `review.md` is always managed, even without `--manager` (or with `--no-manager`): its pane is marked **[managed]** and the manager pane opens for it. Put rules a computer can check in `checks.toml`, and anything else for the manager in `review.md`.

The manager pane shows each agent's status in plain words with its last result (for example "CHECKS READY: YOUR TURN" or "done ... last: passed: ..."), then recent workflow results, reviews, and checks for the folders on screen (entries for folders you've closed stay in the log but drop off the pane), and the latest findings. Press `o` for the overview, `r` to open the latest findings in full, `q` to close it. Reviews are saved in `~/.local/state/agent-grid/reviews/`. To test a folder by hand, without an analyst, run `spawn --test ~/projects/reports`.

#### Costs and limits

A test reruns your processes several times and uses your Claude plan, so expect several minutes and some usage per handoff (or per changed turn, with `MANAGER_WHEN=every-turn`). `WORKFLOW_TIMEOUT` caps each run. The manager gets `MANAGER_MINUTES` for a full test and `RECHECK_MINUTES` for a fix round, never more than `TEST_TIMEOUT`. For a faster, less thorough manager, set `REVIEW_MODEL=sonnet`. For a folder on a Windows drive whose workflows don't use Excel, `WORKFLOW_SANDBOX=~/.cache/agent-grid` makes the test copies on the Linux side, which is much faster. That's why it's opt-in: launch with `spawn --manager` when the work is worth it, such as new logic or a folder you haven't checked before.

### Orchestration

```bash
spawn -w clients --prompt-file TASK.md      # each folder's own TASK.md as the first prompt
spawn api web --prompt "Upgrade to v3 and run the tests"
spawn --send "Summarize what you changed"   # pick agents (all preselected)
spawn --send "Pause and commit" --all
spawn --overview                            # status + live preview; Enter jumps to that pane
```

A per-folder `TASK.md` works like a spec: the goal, the inputs, what "done" looks like, and how to check it. Folders without one start with a normal, empty Claude.

### The queue

Give a folder a list of tasks and its agent works through them one after another, without you starting each one. The tasks live in the folder's `.agent-grid/queue.md`, one per line:

```markdown
- [x] Build the FY 2026-27 roll from the county extract
- [ ] Reconcile the roll to the approved budget
  Flag any difference over $1, with the parcels behind it.
- [ ] Write the summary for the checker
```

Indented lines under a task belong to it. When a task is finished, it's checked off and the next one starts in a fresh conversation (`/clear`), so context doesn't pile up; the analyst keeps `NOTES.md` current so nothing is lost between tasks.

**When a task counts as finished.** Each task is sent with an instruction to end the reply with a `HANDOFF:` line once it's done. With the manager on, the task also has to pass its test, after any fix rounds, so the next task never starts on top of work that failed. Without the manager, the folder's `verify.sh` (if any) has to pass. If the analyst needs your answer, it asks and stops without the line, and the queue waits. If the manager hands the work to you, the queue waits until it passes.

**You stay in charge.** Before the next task starts, the pane border counts down (`QUEUE_DELAY`, default 10 seconds). If you type in the pane meanwhile, your turn wins and the next task starts when it ends.

```bash
spawn --queue                     # this folder's queue: done, now, and next
spawn --queue ~/projects/reports add "Add a summary of what changed since last month"
spawn --queue edit                # add, reword, or reorder tasks in $EDITOR
spawn --queue pause               # the current task finishes; the next one waits
spawn --queue resume              # go on (starts the next task now if the agent is idle)
spawn --queue next                # you've finished the current task yourself: check it off, start the next
```

When spawn opens a folder in a new conversation and its queue has tasks left, the agent starts on the next one. Resumed conversations (`-r`, or a pick in `-R`) aren't given a task. You get a notification when a folder's whole queue is done. spawn waits for Claude to be idle (from `claude agents --json`) before it types anything into a pane.

### tmux keys

Press `Ctrl+b`, release, then:

| Key | Action |
|---|---|
| `A` | spawn picker as a popup, starting from this pane's folder |
| `G` | Same, in GitHub mode (`spawn --gh`) |
| `O` | Overview of every agent, most urgent first; Enter jumps to it |
| `M` | Send a message to agents |
| `H` | Hand the analyst in this pane off to the manager (types `/handoff`) |
| `W` | Watch this agent's manager live, in a split beside it |
| `z` | Zoom this pane / back to the grid |
| arrows | Move between panes (or click) |
| `S` | Sync typing to every pane, e.g. to send `/exit` to all. Press again to turn off. |
| `K` | Kill the whole session (asks first) |
| `x` | Close just this pane |
| `d` | Detach. Agents keep running; `tmux attach -t grid` (or `spawn`) brings you back. |
| `c` / `%` / `"` | New tab / split side by side / split top-bottom, in the current folder |

### Shell extras

`chat` opens a general Claude conversation in `~/chat`, `chats` lists past ones, `ask <question>` gives a one-shot answer, `ll`, and `zshrc` edits and reloads your config.

## Configuration

Settings live in `~/.config/agent-grid/config`; workspaces in `~/.config/agent-grid/workspaces/`.

| Setting | Meaning |
|---|---|
| `GH_ORG` | Repo owner for `spawn --gh` (blank = your account) |
| `CODE_EXT` | File types auto-push may add, separated by `\|` |
| `TMUX_AUTOSTART` | `1` opens every terminal inside tmux, `0` (default) doesn't |
| `TMUX_SESSION` | Session name (default `grid`) |
| `SCREENSHOTS` | Where Claude looks when you say "latest screenshot" |
| `NOTIFY` | `1` (default) sends desktop notifications, `0` doesn't |
| `VERIFY_MAX` | How many times a failing check goes back to Claude (default 3) |
| `VERIFY_TIMEOUT` | Seconds a check may run (default 600) |
| `REVIEW_DEFAULT` | `0` (default): the manager is opt-in (`spawn --manager`). `1` launches it with every spawn |
| `MANAGER_WHEN` | `handoff` (default): the manager tests once the analyst hands off its finished work. `every-turn`: it tests every turn that changed something |
| `REVIEW_MAX` | Rounds the manager's findings go back to the analyst (default 2) |
| `MANAGER_GRADING` | `1` (default): only BLOCKING findings fail a test; HARDENING ones are listed for later. `0`: any finding fails it |
| `MANAGER_MINUTES` | Minutes the manager is told it has for a full test (default 20). It's stopped 10 minutes past this, never past `TEST_TIMEOUT` |
| `RECHECK_MINUTES` | Minutes for a fix round's re-check (default 10) |
| `FIX_ROUND` | `quick` (default): after a send-back, the manager re-checks its findings and what changed. `full`: it tests everything again |
| `DOC_EXT` | Extensions that don't trigger a test when they're all that changed (default `md`; blank turns this off) |
| `CONTEXT_WARN_K` | Thousands of tokens of session context past which the pane border suggests `/clear` (default 200) |
| `COMMIT_BLOCK_PATTERN` | Regular expression for client data that must not be committed, e.g. parcel numbers (default: none) |
| `COMMIT_BLOCK_ALLOW` | Lines matching this are exempt from `COMMIT_BLOCK_PATTERN`, e.g. made-up examples (default: none) |
| `REVIEW_TIMEOUT` | Seconds a read-only review may take (default 900). The manager is told to finish in two thirds of it |
| `REVIEW_MODEL` | Model for the manager (blank = your default) |
| `REVIEW_TOOLS` | Tools for read-only reviews (default `Read,Grep,Glob`) |
| `WORKFLOW_TIMEOUT` | Seconds each workflow run may take (default 900) |
| `TEST_TIMEOUT` | Most seconds the manager may spend testing, whatever its budget (default 2400) |
| `TEST_TOOLS` | Tools the manager has in the copy (default `Read,Grep,Glob,Bash,Edit,Write`) |
| `CONTAIN` | `1` (default) runs tests inside bubblewrap. `0` turns it off, which stops testing unless `ALLOW_UNCONTAINED=1` |
| `ALLOW_UNCONTAINED` | `0` (default): no containment, no test. `1`: run workflows uncontained, with a read-only manager |
| `SETUP_TOOLS_EXTRA` | Extra tools setup sessions may use without asking, e.g. `"Bash(my-checker:*)"` for a checker of your own |
| `EXCEL_WAIT` | Seconds an Excel test waits for another to finish (default 3600) |
| `WORKFLOW_SANDBOX` | Where copies are made (blank = system temp, or Windows temp for folders on a Windows drive) |
| `WORKFLOW_COPY_MAX_MB` | Most to copy for a test (default 2000). Bigger folders are copied without old scratch and archive files; if that isn't enough, they get a read-only review |
| `WORKFLOW_KEEP_FAILED` | `1` (default) keeps the latest failed copy for you to inspect |
| `WORKFLOW_KEEP_DAYS` | Days a failed copy is kept (default 3) |
| `REVIEW_KEEP_DAYS` | Days saved reviews are kept (default 30) |
| `PICK_SESSIONS` | `1` asks which past conversation to resume in each folder on every launch (like `-R`); `0` (default) only with `-R` |
| `BANNER` | `1` (default) shows the spawn logo at launch, one color per letter; `0` hides it. `NO_COLOR` prints it without color |
| `QUEUE_DELAY` | Seconds between a finished task and the next one in the queue (default 10), so you can step in |
| `AUTO_IMPORT_DESKTOP` | WSL: `1` (default) brings Claude Desktop sessions over before `-R` and `-r`; `0` only with `spawn --import-desktop` |
| `ANALYST_AUTO_MEMORY` | `1` (default) leaves Claude's auto memory on for analysts; `0` turns it off. Setup sessions and the manager always run without it |
| `WIN_PY` | WSL only: Windows `python.exe` used by `winpy` |

Your own tmux settings go in `~/.tmux.conf` below the agent-grid block. Claude style rules are in `config/claude-style.md` (copied into `~/.claude/CLAUDE.md` on install), so edit them to taste.

## Updating

The tools and configs are linked from this repo, so:

```bash
git -C ~/agent-grid pull && bash ~/agent-grid/install.sh
```

Re-running keeps your answers, doesn't duplicate anything, and removes links to tools that no longer exist. Updating from before 0.22.0, it asks once whether to keep launching the manager with every spawn, since it's opt-in now. `spawn --version` shows what you're on; see [CHANGELOG.md](CHANGELOG.md).

## Uninstall

```bash
bash ~/agent-grid/uninstall.sh
```

Removes the tools, shell and tmux hooks, and the Claude hooks. Packages, oh-my-zsh, Claude Code, your venv, config, and workspaces are left alone.

## Troubleshooting

Start with `spawn --doctor`. It names the problem and the fix for most of these.

| Problem | Fix |
|---|---|
| `command not found` right after install | Open a new terminal, or run `rehash` |
| `Ctrl+b` toggles the VS Code sidebar | Re-run `install.sh` (it sets `commandsToSkipShell`), then restart VS Code |
| A pane doesn't auto-push | Only panes launched with `--gh` push (look for **[auto-push]** on the border). `spawn --doctor` shows what the hook did |
| No status labels, notifications, or workflow tests | Re-run `install.sh` (it raises the hook time limit for workflow tests), restart Claude sessions that were open before install (hooks load at startup), then check `spawn --doctor` |
| A check keeps sending Claude back | Run `.agent-grid/verify.sh` yourself to see the failure. `VERIFY_MAX` caps the retries |
| The manager flags something you disagree with | Press `r` in the manager pane to read it, tell the agent why it's fine, or launch without `--manager` |
| Turns keep coming back about a missing workflow | The analyst changed code without a workflow. Ask it to write `.agent-grid/workflows/<name>/` (see The manager) |
| A workflow passes for the analyst but fails for the manager | It probably depends on something outside the folder, or on `.git`/a venv that isn't copied. Open `<folder>-last-failed` in the temp folder and run its `run.sh` |
| "couldn't finish testing" | Raise `TEST_TIMEOUT` or `WORKFLOW_TIMEOUT`, or split a long run into smaller workflows |
| "couldn't finish its review" | The folder was too big to copy, so the manager could only read the changes, and ran out of time. Nothing was pushed. List what the workflows don't need in `.agent-grid/copy-skip` so they get a real test (the log names the biggest folders), or raise `REVIEW_TIMEOUT` |
| "Your checks ... changed since the last test" and you didn't change them | An analyst edited them. Restore your copy (or `git checkout .agent-grid/checks.toml`) and tell the analyst |
| "checks.toml can't be used" | Run `agent-check plan` in the folder to see why: often a missing file or a misspelled setting |
| Doctor says bubblewrap can't run (Ubuntu 24.04+) | `echo 'kernel.apparmor_restrict_unprivileged_userns=0' \| sudo tee /etc/sysctl.d/60-agent-grid.conf && sudo sysctl --system`, or `CONTAIN=0` |
| `winpy` workflows fail only under the manager | Run `spawn --doctor`. If Windows programs don't start inside containment, `CONTAIN=0` with `ALLOW_UNCONTAINED=1` tests them uncontained, with a read-only manager |
| "push failed" in the doctor log | Run `git push` in that folder to see the full error |
| `$'\r': command not found` (WSL) | The scripts got Windows line endings: `sed -i 's/\r$//' ~/agent-grid/install.sh ~/agent-grid/bin/*` |
| `-R` or `claude --resume` doesn't list Desktop app sessions (WSL) | Run `spawn --import-desktop` (it needs `rsync`). Only Code sessions on this PC come over; Chat-tab conversations live in your claude.ai account |
| tmux sessions gone | WSL or the machine restarted. Conversations are saved: `spawn -r` (or `spawn -w NAME -r`) resumes them |

## License

MIT. See [LICENSE](LICENSE).

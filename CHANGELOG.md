# Changelog

## 0.24.0 (2026-12-24)

- **spawn in the browser, `spawn --web`.** The same agents as a page, for people who'd rather not use a terminal: pick folders, describe the task, read each agent as a conversation, and answer its questions with buttons. It drives the same tmux panes as the grid, listens only on this computer, and needs a key that changes each time it starts. Standard-library Python, nothing to install.
- **Side by side in the browser.** `spawn --web` can show several agents at once, tiled like tmux. Each pane has its conversation or screen, its own message box, and its answer buttons. Panes keep their place when a status changes, and which ones are hidden is remembered in the browser.
- **Close agents from the page.** × on a pane closes one, and the button next to Replied closes all that have replied and have no tasks left. Both ask first, and one that has gone back to work is left open.
- **`spawn --web-icon`** (WSL) puts an icon on the Windows desktop that opens it with no terminal window.
- **`spawn --detached`** launches without attaching to tmux, and prints the panes it opened.
- **`spawn --send` checks before it types.** It used to type into every pane it was given: a message sent to a pane where Claude had exited ran as a shell command, and one sent to an open question answered it. Now it skips those, says which and why, and exits 1 if it skipped any.
- **Big folders get a real test.** A folder over `WORKFLOW_COPY_MAX_MB` is copied without its old `.scratch` and `_archive` files, and `.agent-grid/copy-skip` lists anything else to leave out. Before, it got a read-only review that usually ran out of time. That review now has 15 minutes instead of 5 (`REVIEW_TIMEOUT`; re-running `install.sh` updates the old default) and is told its time limit.
- **"Replied, not checked" instead of "Finished" in the browser.** The label says what checked the work, and only work that passed a check gets the green tick.
- **Every answer stays in view in the browser.** In a short pane the question scrolls and its answers don't, so No is never below the fold.
- **A question the page can't read is no longer hidden.** If Claude words one in a new way, the page says Claude is waiting and opens its screen, instead of showing a message box. It won't type into it either.
- **The page restarts itself after an update.** Opening spawn while an older page was running kept the old program behind the new page.
- **A start that fails doesn't add its tasks.** Trying again used to put them on the list twice.
- **Tests**: `bash tests/run.sh`, with a stand-in for Claude and its own tmux server.

## 0.23.0 (2026-12-11)

- **A task queue per folder.** Put tasks in `.agent-grid/queue.md`, one `- [ ]` line each, and the agent works through them in order. A task is finished when the analyst ends its reply with a `HANDOFF:` line and, with the manager on, the work passes its test. It's checked off, and after a short countdown (`QUEUE_DELAY`, default 10 seconds) the next task starts in a fresh conversation. A question for you, a send-back, or work handed to you holds the queue. Typing in the pane during the countdown wins. `spawn --queue [DIR]` shows it, and takes `add TEXT`, `edit`, `pause`, `resume`, and `next`. spawn starts a folder's next task when it opens the folder in a new conversation, and notifies you when a queue is done. The pane border shows **[task 2/5]**.
- **Token use per agent.** Every finished turn records its session's tokens (each reply counted once), and every manager test records its own. The pane border shows the folder's total today, and `spawn --stats` adds a table per folder: fresh input, cache reads, output, and the manager's share.
- **spawn waits for Claude to be idle before typing.** The queue checks `claude agents --json` for the pane's own Claude session, so nothing is typed while Claude is busy or still starting.
- **A logo at launch.** `spawn` opens with "spawn" in large slanted letters, one color per letter, like oh-my-zsh's, with the version under it. It only shows in a terminal, so the status bar and scripts are unaffected. `BANNER=0` in the config hides it; `NO_COLOR` or a terminal without 256 colors prints it plain.

## 0.22.0 (2026-12-01)

- **The manager is opt-in.** Plain `spawn` launches the grid without it; `spawn --manager` adds it for that launch, and `REVIEW_DEFAULT=1` in the config launches it every time, as before. A test reruns your processes and uses your Claude plan, so it's worth turning on for new logic or an unfamiliar folder, not for every run. `verify.sh` still runs without the manager, so deterministic checks keep working.
- **Upgrading asks once.** Configs from earlier installs say `REVIEW_DEFAULT=1` because that was the default, so `install.sh` asks whether to keep the manager on. If not, saved workspaces that recorded it as on are switched off too (`spawn -w NAME --manager` still turns it on). New configs carry `CONFIG_VERSION=2`.
- **Client data stays out of git without the manager too.** `COMMIT_BLOCK_PATTERN` only blocked an analyst's `git commit` in managed sessions, so with the manager off it would have stopped working for most launches. Now it applies in every pane spawn opens (they carry `AGENT_GRID_PANE=1`), managed or not. Claude sessions started outside spawn are unaffected.
- **Folders with a `review.md` show it.** They were always reviewed, with or without the manager flag, but only got the **[managed]** mark and the manager pane when the manager was on. Now they get both either way.
- `spawn --list` marks workspaces that launch the manager with `--manager`, the picker says "(with the manager)" when it's on, and `spawn --doctor` shows whether it's opt-in or on for every launch.

## 0.21.0 (2026-11-23)

Shorter manager tests. One handoff kept its analyst waiting 1 hour 20 minutes: a 34-minute full test, a fix, then a second full test of the same work.

- **Fix rounds are quick re-checks.** After a send-back, the manager confirms each earlier BLOCKING finding is fixed and that the files changed since the last round didn't break what worked, instead of testing everything again. Workflows and your checks still run in full. `RECHECK_MINUTES` (default 10) is its budget. `FIX_ROUND=full` restores full tests every round.
- **The analyst fixes only BLOCKING findings.** HARDENING ones stay in the saved review for you, so a fix round has less to fix and less to re-check.
- **A time budget.** The manager is told how many minutes it has (`MANAGER_MINUTES`, default 20) and when they end, and gives its verdict on what it checked when time is nearly up, listing what it didn't get to. It's stopped 10 minutes past its budget, never past `TEST_TIMEOUT`, and a stopped test still comes to you, not passed.
- **Notes don't trigger a test.** A handoff where only `.md` files changed since the last passing test (NOTES.md, a comparison write-up) isn't tested again. Workflows, your checks and protected files, and any other file still trigger one. `DOC_EXT` sets the extensions (`DOC_EXT=` turns it off).
- Rerun `install.sh` to add the new settings to your config, or add them by hand. Without them, the defaults apply.

## 0.20.0 (2026-10-28)

From a review of a month of manager results: 85% of findings were real, but only 14% changed the real numbers. Most interruptions came from loops the grid itself could stop, and findings handed to you after the last round were dropped.

- **Graded findings.** The manager grades each problem BLOCKING (a wrong result on the real inputs, a broken rule from your instructions, or a wrong result on realistic bad input) or HARDENING (anything else). Only BLOCKING problems fail a test. HARDENING ones stay in the review and the pass line counts them. `MANAGER_GRADING=0` restores fail-on-anything.
- **Nothing gets lost.** Findings handed to you after the last round now stay on the record, so the next test re-checks them. `spawn --findings [DIR]` shows a folder's open findings. The read-only review for big folders keeps the same record.
- **Rounds converge.** Later rounds re-check earlier findings and look for new problems mainly in what changed since the last round, which they're given as a list.
- **Waiting on your decision.** A workflow that exits 3 has stopped on purpose until you decide something. The test stops there, the pane shows **[needs your decision]**, the analyst isn't sent back, and you're notified once rather than at every handoff. Analysts are told about exit 3 in the workflow instructions.
- **One notice for a broken checks.toml.** An unusable `checks.toml` or plugin notifies you once, not at every handoff, until a test passes.
- **`spawn --stats [DAYS]`:** per folder, handoffs, passes, send-backs, times it came to you, median wait, and check coverage (checks, golden tests, hidden checks), with the period before for comparison.
- **Session context in the border.** When a session's latest reply carries more than `CONTEXT_WARN_K` thousand tokens (default 200), its pane says so, and a pass logs a reminder to start fresh. Analysts are told to keep `NOTES.md` current so a fresh session can pick up.
- **Client data stays out of git.** With `COMMIT_BLOCK_PATTERN` set (for example parcel numbers), an analyst's `git commit` that would add matching text is blocked with the file names, and `auto-commit` skips it. `COMMIT_BLOCK_ALLOW` exempts made-up examples.
- **A tighter sandbox.** Tests get their own `/tmp`. `~/.venv` and Claude's commands, skills and agents are read-only during tests.
- Fixed: the protected-file check made newer versions of grep print "stray \\" warnings, which showed up in analysts' block messages.

## 0.19.0 (2026-10-28)

- **A review that doesn't finish isn't a pass.** When a folder is too big to copy, the manager reviews the changes read-only. If that review ran out of time, gave no verdict, or couldn't start, the work counted as passed and was pushed. Now it comes to you (**[manager flagged]** and a notification), and nothing is pushed.
- **Analysts check before handing off.** `/handoff` and the start-of-session briefing tell analysts to run each workflow and then `agent-check` first, so a failing check costs seconds instead of a round.
- **Full paths stopped where they're written.** An analyst's edit that puts the folder's full path in a workflow or code file is blocked right away, instead of costing a test round. The full-path check skips `_archive` folders, since their files don't run.
- **Manager pane:** findings wrap to the pane's width, with bullets indented, and `**bold**` shows as bold instead of asterisks.
- **tmux defaults for Claude Code:** `allow-passthrough` and extended keys, so Shift+Enter adds a newline and Claude's notifications and progress bar reach the outer terminal.
- Rerun `install.sh` to update the installed `/handoff` command.

## 0.18.0 (2026-10-06)

- **Handoff:** the manager no longer tests every turn. Analysts work through the whole task, then hand off by ending their reply with `HANDOFF: ready for the manager` (they're told to at the start of each session). You can hand off for them with `/handoff` or `Ctrl+b H`. Fix rounds after a handoff are tested on their own. `MANAGER_WHEN=every-turn` restores the old behavior.
- **No pointless rounds:** when the analyst answers a send-back without changing any code or workflow, it comes straight to you with its reply instead of rerunning the same test. This happens in both modes.
- New: a `/handoff` command in `~/.claude/commands/` (installed by `install.sh`, removed by `uninstall.sh`), and `spawn --doctor` shows which mode the manager is in.

## 0.17.0 (2026-10-05)

- **Pick up past conversations:** `spawn -R` (or `--sessions`) asks, for each folder you pick, which past Claude conversation to resume: newest first, titled with Claude's summary or your first message, with a preview of the last few messages, or a new one. Workspaces remember `-R`, and `PICK_SESSIONS=1` makes it the default.
- **Claude Desktop sessions on WSL:** the Desktop app keeps its sessions under the Windows profile, named after Windows paths, so WSL never saw them. `spawn --import-desktop` copies them into WSL under the matching names, and it happens automatically before `-R` and `-r` (`AUTO_IMPORT_DESKTOP=0` turns that off). They're marked [desktop] in the list. `spawn --doctor` says when there are new ones.
- The installer now installs `rsync`.

## 0.16.1 (2026-10-02)

Safer tests, merged in from a parallel 0.16.0.

- **No containment, no test.** If bubblewrap isn't working, the manager runs nothing and flags the folder, and `spawn --doctor` says why. `ALLOW_UNCONTAINED=1` runs workflows uncontained with a read-only manager (no shell, no edits).
- **A tighter sandbox.** Inside a test, agent-grid itself, `~/.config/agent-grid` (settings, hidden checks, domain packs, plugins), each plugin's own folder, `~/.local/bin`, Claude's settings and CLAUDE.md, and your shell and git config are read-only; `~/.ssh`, `~/.config/gh`, `~/.aws`, and `~/.gnupg` are hidden. Nothing a test runs can rewrite your checks, the tools that run them, or the hooks that enforce them.
- **`outputs` in checks.toml:** files the workflows write that your checks read, deleted before each run so an old copy can't pass.
- **`SETUP_TOOLS_EXTRA`:** extra tools setup sessions may use without asking, for a checker of your own.
- Fixed: GitHub's shellcheck (0.9) flagged a warning in agent-hook, so the repo's check failed.

## 0.16.0 (2026-10-02)

agent-grid's first version as a general tool.

- **The grid:** `spawn` opens Claude Code in a tmux pane per folder, with workspaces, worktrees, GitHub auto-push (`--gh`), an overview of every agent, and desktop notifications.
- **The manager:** analysts write a workflow for each process their code runs. When one finishes a turn, the manager runs every workflow in a contained copy of the folder, runs your checks, and has a second Claude try to refute or break the work. Problems go back to the analyst for up to `REVIEW_MAX` rounds, then to you.
- **Your checks** (`.agent-grid/checks.toml`, `agent-check`): protected paths for your own tests and specs, check commands that must pass, and golden tests (known inputs with known-good outputs). Analysts can read your checks but a hook blocks them from changing them, and they're told to stop and explain when a check looks wrong.
- **Hidden checks** (`spawn --hidden`): scripts of your own kept outside the folder, where analysts can't read them. A failure comes to you.
- **Setup** (`spawn --setup`): Claude works out what "correct" means from your tests, specs, and known-good outputs, writes `checks.toml`, and summarizes where every check came from for you to confirm. It runs with auto memory off and never takes rules from the code or from earlier sessions.
- **Domain packs and plugins:** extra setup steps and extra checks for one kind of project, added in `~/.config/agent-grid/` without changing agent-grid.
- **Clear status:** each pane and the manager pane say in plain words what's happening and what the last result covered.

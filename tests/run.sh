#!/usr/bin/env bash
# Tests for agent-grid, with a stand-in for Claude: bash tests/run.sh
# Everything happens in a temporary home folder with its own tmux server, so your agents,
# settings, and logs aren't touched. Needs tmux, jq, python3 and bubblewrap.
ROOT=$(cd "$(dirname "$0")/.." && pwd)
# Not in /tmp: the manager's containment hides it, and the stand-in with it
mkdir -p "${XDG_CACHE_HOME:-$HOME/.cache}"
TOP=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/agent-grid-tests.XXXXXX")
unset TMUX TMUX_PANE AGENT_GRID_REVIEW AGENT_GRID_PANE AGENT_GRID_SETUP AGENT_GRID_NESTED CLAUDE_PROJECT_DIR
unset XDG_CONFIG_HOME XDG_STATE_HOME

home() {   # a fresh home folder for one group of tests; $1 = name, the rest = config lines
  export HOME="$TOP/$1" TMPDIR="$TOP/$1/tmp" TMUX_TMPDIR="$TOP/$1" FAKE_DIR="$TOP/$1/fake"; shift
  mkdir -p "$HOME/bin" "$TMPDIR" "$FAKE_DIR" "$HOME/.config/agent-grid"
  printf '%s\n' NOTIFY=0 QUEUE_DELAY=0 "$@" > "$HOME/.config/agent-grid/config"
  # tmux names a pane after the program's first argument, so the stand-in has to be "claude"
  printf '#!/usr/bin/env bash\nexec -a claude python3 %q "$@"\n' "$ROOT/tests/fake-claude" > "$HOME/bin/claude"
  chmod +x "$HOME/bin/claude"
  export PATH="$HOME/bin:$PATH"
  LOG="$HOME/.local/state/agent-grid/agent-hook.log"
  trap 'tmux kill-server 2>/dev/null' EXIT
}
is()    { if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "FAIL  $1: expected [$3], got [$2]"; fi; }
has()   { if [[ "$2" == *"$3"* ]]; then echo "ok    $1"; else echo "FAIL  $1: no [$3] in [${2:0:600}]"; fi; }
hasnt() { if [[ "$2" != *"$3"* ]]; then echo "ok    $1"; else echo "FAIL  $1: found [$3]"; fi; }
agent() {   # $1 = folder name, $2 = what the stand-in shows ("" = Claude has exited); prints the pane
  local id; mkdir -p "$HOME/$1"
  if tmux has-session -t t 2>/dev/null; then id=$(tmux new-window -P -F '#{pane_id}' -t t: -c "$HOME/$1" 'bash --norc')
  else id=$(tmux new-session -d -x 120 -y 40 -P -F '#{pane_id}' -s t -c "$HOME/$1" 'bash --norc'); fi
  tmux set -p -t "$id" @agent 1
  if [ -n "$2" ]; then
    echo "$2" > "$HOME/$1/.fake"; tmux send-keys -t "$id" claude Enter
    for _ in $(seq 50); do tmux capture-pane -p -t "$id" | grep -q '❯' && break; sleep 0.1; done
  fi
  echo "$id"
}
page() {   # what the page would say about a pane: "words|checked"
  python3 -B -c 'import sys; sys.path.insert(0, sys.argv[1]); import server as s
print(*[a["words"] + "|" + str(a["checked"]) for a in s.GRID.snapshot(True)["agents"] if a["id"] == sys.argv[2]])' "$ROOT/lib/web" "$1"
}
stop_hook() {   # $1 = folder, $2 = pane, $3 = Claude's last message: a turn ends
  jq -n --arg d "$1" --arg m "$3" '{hook_event_name: "Stop", session_id: "s1", cwd: $d, last_assistant_message: $m}' \
    | TMUX_PANE="$2" CLAUDE_PROJECT_DIR="$1" "$ROOT/bin/agent-hook"
}

# ---- spawn --send -------------------------------------------------
t_send() {
  home send
  local out rc; agent ready idle >/dev/null; agent asking ask >/dev/null; agent unknown odd >/dev/null; agent gone "" >/dev/null
  out=$("$ROOT/bin/spawn" --send 'touch ran-as-a-command' --all 2>&1); rc=$?
  is    "send: the ready agent gets the message, once" "$(cat "$HOME/ready/got.txt" 2>/dev/null)" "touch ran-as-a-command"
  is    "send: an open permission question isn't answered" "$(cat "$HOME/asking/got.txt" 2>/dev/null)" ""
  is    "send: neither is a question it can't read" "$(cat "$HOME/unknown/got.txt" 2>/dev/null)" ""
  is    "send: nothing runs as a shell command" "$(ls "$HOME/gone")" ""
  has   "send: says why it skipped the question" "$out" "skipped  asking: Claude is asking you something"
  has   "send: says why it skipped the exited one" "$out" "skipped  gone: Claude isn't running here"
  has   "send: counts them" "$out" "Sent to 1 of 4 agent(s)."
  is    "send: a skip isn't a success" "$rc" 1
}

# ---- What a test copy leaves out ----------------------------------
big() { mkdir -p "$(dirname "$1")"; head -c "${2}M" /dev/zero > "$1"; }
project() {   # $1 = folder, $2 = run.sh
  mkdir -p "$1/.agent-grid/workflows/run"
  printf '%s\n' "$2" > "$1/.agent-grid/workflows/run/run.sh"
  printf '## Correct means\nIt runs.\n' > "$1/.agent-grid/workflows/run/WORKFLOW.md"
  echo 'print(1)' > "$1/main.py"
}
t_copy() {
  home copy WORKFLOW_COPY_MAX_MB=4
  local d out
  # Over the limit because of old scratch files: left out, except what run.sh names
  d="$HOME/scratchy"; project "$d" 'set -e; test -f ".scratch/used here/in.txt"; test "$(ls .scratch)" = "used here"; test -z "$(ls sub/_archive)"; test -f main.py'
  big "$d/.scratch/old/a.bin" 5; big "$d/sub/_archive/old.bin" 3; big "$d/.scratch/loose [1].bin" 2
  mkdir -p "$d/.scratch/used here"; echo x > "$d/.scratch/used here/in.txt"
  out=$("$ROOT/bin/agent-hook" --test "$d" 2>&1)
  has   "copy: a folder full of old scratch files gets a real test" "$out" "RESULT: PASS"
  has   "copy: and says what was left out" "$out" "files that no run.sh or checks.toml names in .scratch, sub/_archive."
  has   "copy: the manager is told too" "$(cat "$FAKE_DIR/prompt.txt")" "Not in this copy of the folder"
  # Under the limit: everything is copied, as before
  d="$HOME/small"; project "$d" 'test -f .scratch/old/a.bin && test -f _archive/b.bin'
  big "$d/.scratch/old/a.bin" 1; big "$d/_archive/b.bin" 1
  out=$("$ROOT/bin/agent-hook" --test "$d" 2>&1)
  has   "copy: a small folder is copied whole" "$out" "RESULT: PASS"
  hasnt "copy: with nothing to report" "$out" "Not in this copy"
  # Too big for another reason: says so, names the folder, and copy-skip fixes it
  d="$HOME/training"; project "$d" 'test ! -e "Training/FY 2025-26" && test -f keep/x.txt && test -f .agent-grid/workflows/run/WORKFLOW.md'
  big "$d/Training/FY 2025-26/a.bin" 6; mkdir -p "$d/keep"; echo x > "$d/keep/x.txt"; echo x > "$HOME/outside.txt"
  out=$("$ROOT/bin/agent-hook" --test "$d" 2>&1)
  has   "copy: too big says why" "$out" "Not tested: the folder is over WORKFLOW_COPY_MAX_MB"
  has   "copy: and names the biggest folder" "$out" "Largest: Training (6 MB)"
  printf '# not needed\r\nTraining\\FY 2025-26\\\r\n.agent-grid\r\n../outside.txt\r\n.\r\n' > "$d/.agent-grid/copy-skip"
  out=$("$ROOT/bin/agent-hook" --test "$d" 2>&1)
  has   "copy: copy-skip leaves a folder out" "$out" "RESULT: PASS"
  has   "copy: and nothing but that folder" "$out" "to keep it small: Training/FY 2025-26 (listed in .agent-grid/copy-skip)."
  # A run that needs a file that was left out: the analyst is told how to get it copied
  d="$HOME/needs"; project "$d" 'python3 main.py'
  echo 'open(".scratch/" + "data.bin")' > "$d/main.py"; big "$d/.scratch/data.bin" 6
  out=$("$ROOT/bin/agent-hook" --test "$d" 2>&1)
  has   "copy: a run missing a left-out file fails" "$out" "RESULT: FAIL"
  has   "copy: with the way to fix it" "$out" "name that file or folder by its path in run.sh"
}

# ---- What the page says about a finished turn ---------------------
t_checked() {
  home checked WORKFLOW_COPY_MAX_MB=2
  local d id
  id=$(agent plain idle); d="$HOME/plain"
  stop_hook "$d" "$id" "Which rate should I use?"
  is    "label: nothing checked it" "$(page "$id")" "Replied, not checked|False"
  mkdir -p "$d/.agent-grid"; echo 'exit 0' > "$d/.agent-grid/verify.sh"; echo a > "$d/a.py"
  stop_hook "$d" "$id" "Done."
  is    "label: your verify.sh passed" "$(page "$id")" "Passed your checks|True"
  jq -n --arg d "$d" '{hook_event_name: "UserPromptSubmit", session_id: "s1", cwd: $d, prompt: "more"}' \
    | TMUX_PANE="$id" CLAUDE_PROJECT_DIR="$d" "$ROOT/bin/agent-hook"
  is    "label: a new message clears it" "$(tmux show -pqv -t "$id" @checked)" ""

  export AGENT_GRID_REVIEW=1
  id=$(agent tested idle); d="$HOME/tested"; project "$d" 'echo ok > out.txt'
  stop_hook "$d" "$id" "HANDOFF: ready for the manager"
  is    "label: the manager's test passed" "$(page "$id")" "Passed the manager's test|True"
  stop_hook "$d" "$id" "HANDOFF: ready for the manager"
  is    "label: nothing new to check isn't a pass" "$(page "$id")" "Replied, nothing new to check|False"

  id=$(agent huge idle); d="$HOME/huge"; project "$d" 'true'; big "$d/data/a.bin" 5
  stop_hook "$d" "$id" "HANDOFF: ready for the manager"
  is    "label: read-only isn't a test" "$(page "$id")" "The manager read it, nothing was run|False"
  has   "review: the log says why nothing ran" "$(cat "$LOG")" "the folder is too big to copy, so nothing was run"
  has   "review: the manager knows its time" "$(cat "$FAKE_DIR/prompt.txt")" "you have about 10 minutes"
}

# ---- The page: starting, updating, and questions it can't read ----
page_py() { python3 -B -c "import sys, json, time; sys.path.insert(0, '$ROOT/lib/web'); import server as s
$1"; }
t_page() {
  home page WEB_IDLE_MINUTES=0
  trap 'kill $(jobs -p) 2>/dev/null; tmux kill-server 2>/dev/null' EXIT
  local d out id pid new info="$HOME/.local/state/agent-grid/web/server.json"
  # A start that fails leaves the task list as it was, however often it's tried
  local try='
s.SPAWN = sys.argv[1] if len(sys.argv) > 1 else "/bin/false"
for _ in range(2):
    try: s.GRID.start([{"path": s.os.environ["D"], "tasks": ["first", "second"]}], False, False, False)
    except s.Problem as e: print("Problem:", e)'
  d="$HOME/new"; mkdir -p "$d"
  out=$(D="$d" page_py "$try" 2>&1)
  has   "start: a failed start says so" "$out" "Problem: Couldn't start new"
  is    "start: and leaves no tasks behind" "$(ls -A "$d")" ""
  d="$HOME/has"; mkdir -p "$d/.agent-grid"; printf -- '- [ ] mine\n' > "$d/.agent-grid/queue.md"
  D="$d" page_py "$try" >/dev/null 2>&1
  is    "start: your own tasks stay" "$(cat "$d/.agent-grid/queue.md")" "- [ ] mine"
  d="$HOME/good"; mkdir -p "$d"; echo idle > "$d/.fake"
  D="$d" page_py "print(s.GRID.start([{'path': s.os.environ['D'], 'tasks': ['first', 'second']}], False, False, False)['opened'])" >/dev/null 2>&1
  is    "start: a good start adds each task once" "$(grep -c '^- \[ \]' "$d/.agent-grid/queue.md")" 2

  # Opening the page again reuses it; after an update the old program is replaced
  serve() { "$ROOT/bin/spawn" --web --no-open --port 7970 > "$HOME/$1.log" 2>&1 & for _ in $(seq 50); do grep -q 'spawn is' "$HOME/$1.log" && break; sleep 0.1; done; }
  serve one; pid=$(jq .pid "$info"); serve two
  has   "update: the same version is reused" "$(cat "$HOME/two.log")" "already open"
  is    "update: by the same program" "$(jq .pid "$info")" "$pid"
  jq '.code = "older"' "$info" > "$info.new" && mv "$info.new" "$info"; serve three; new=$(jq .pid "$info")
  has   "update: an older one is restarted" "$(cat "$HOME/three.log")" "spawn was updated"
  is    "update: the old program is gone" "$([ -d "/proc/$pid" ] && echo running)" ""
  is    "update: the new one answers" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$(jq .port "$info")/?key=$(jq -r .key "$info")")" 303
  # server.json can name a program that isn't ours: never stop that one
  sleep 60 & pid=$!
  is    "update: another program is never stopped" "$(page_py "print(s.stop_page($pid))")$(kill -0 $pid && echo ' running')" "False running"
  kill "$pid" "$new" 2>/dev/null

  # A question the page can't read: it says so, and doesn't type into it
  id=$(agent reworded reworded)
  out=$(page_py "
g = s.GRID; first = g.snapshot(True)['agents']; time.sleep(2.3)
a = next(a for a in g.snapshot(True)['agents'] if a['id'] == '$id'); print(a['status'], a['menu'], a['unread'])
try: g.send('$id', 'hello')
except s.Problem as e: print(e)")
  has   "unread: the page knows a question is open" "$out" "waiting None True"
  has   "unread: and won't type into it" "$out" "Open the screen view to answer it first"
  is    "unread: so nothing was answered" "$(cat "$HOME/reworded/got.txt" 2>/dev/null)" ""
  id=$(agent readable ask)
  has   "unread: a normal question still gets buttons" "$(page_py "
a = next(a for a in s.GRID.snapshot(True)['agents'] if a['id'] == '$id'); print(len(a['menu']['options']), a['unread'])")" "2 False"
}

for t in t_send t_copy t_checked t_page; do ( "$t" ) > "$TOP/$t.out" 2>&1 & done
wait
cat "$TOP"/t_*.out
bad=$(cat "$TOP"/t_*.out | grep -vc '^ok ')
echo; echo "$(cat "$TOP"/t_*.out | grep -c '^ok ') passed, $bad other line(s)"
if [ "$bad" -eq 0 ]; then rm -rf "$TOP"; else echo "Left for a look: $TOP"; exit 1; fi

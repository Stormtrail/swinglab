# Agent Instructions — SwingLab

This project uses **bd** (beads) for issue tracking and **Linear** for pipeline orchestration.

## Project Context

**Shanktuary Swing Lab** — PySide6 force plate golf swing analyzer.

- **Language:** Python 3.10+
- **UI:** PySide6 + pyqtgraph
- **Tests:** `python -m pytest tests/ -v`
- **Linear project:** SwingLab Development (team: ShanktuarySportsScience)

## Beads Quick Reference

```bash
bd ready              # Find available work
bd show <id>          # View issue details
bd update <id> --status in_progress  # Claim work
bd close <id>         # Complete work
bd sync               # Sync with git
```

---

## Linear Pipeline Protocol

If your sling args contain **`LINEAR:`**, you are working a Linear pipeline stage.
Read this section carefully — it overrides the standard polecat work lifecycle.

### Linear API Access

**Use `curl` against Linear's GraphQL API directly.** Do NOT use `mcp__Linear__*` tools — the
MCP SSE transport hangs indefinitely and will waste your entire session.

```bash
LINEAR_KEY=$(grep LINEAR_API_KEY /home/shreen/gt/swinglab-discord-bot/.env | cut -d= -f2)
```

**⚠️ CRITICAL: Updating Linear is MANDATORY before exiting.**
You MUST post your stage comment AND move the issue to Human Review before running
`gt done`. If the curl call fails, **retry up to 3 times with a 5-second delay**.
Do NOT exit without confirming the Linear update succeeded (check for `"success": true`
in the response). If all retries fail, persist your findings to the bead notes so
the sync timer can recover.

**Read an issue:**
```bash
curl -s --max-time 15 -X POST https://api.linear.app/graphql \
  -H "Authorization: $LINEAR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"query": "{ issue(id: \"<IDENTIFIER>\") { id identifier title description url state { name } comments { nodes { body createdAt user { name } } } } }"}' | python3 -m json.tool
```

**Post a comment** (requires the issue UUID from the `id` field above, NOT the identifier):
```bash
curl -s --max-time 15 -X POST https://api.linear.app/graphql \
  -H "Authorization: $LINEAR_KEY" \
  -H "Content-Type: application/json" \
  -d "{\"query\": \"mutation { commentCreate(input: { issueId: \\\"<ISSUE_UUID>\\\", body: \\\"<COMMENT_BODY>\\\" }) { success } }\"}" | python3 -m json.tool
```

**Move issue to a state** (can use identifier like SHA-6):
```bash
curl -s --max-time 15 -X POST https://api.linear.app/graphql \
  -H "Authorization: $LINEAR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"query": "mutation { issueUpdate(id: \"<IDENTIFIER>\", input: { stateId: \"<STATE_ID>\" }) { success } }"}' | python3 -m json.tool
```

**State IDs (ShanktuarySportsScience team):**

| State | ID |
|-------|-----|
| Todo | `c184b789-8a72-4890-a5cf-e9da56175a0e` |
| In Progress | `7afd864c-fd51-45a2-8a26-482ba41accf5` |
| Human Review | `094a475f-9bd0-489d-9667-5b25299bd6dc` |
| Gate Approved | `f8b87d6e-afcb-42f2-a342-c6ae4608d397` |
| Rework | `e77875fd-cc4f-4634-b20c-3f2b8bbcfb4e` |
| Done | `e052dd42-2d08-46cf-b065-82f588c3f806` |
| Canceled | `e75e1bfb-aa4c-4683-a14a-f1ddd273b3c2` |

### How it works

The Mayor polls Linear for issues in the SwingLab Development project and slings
them to polecats with args like: `LINEAR: investigate SHA-42 https://linear.app/...`

Your args tell you:
1. **The stage** — investigate, implement, code-review, or merge
2. **The issue identifier** — e.g. SHA-42
3. **The issue URL** — link to the Linear issue

### Agent traceability (REQUIRED)

Every Linear comment you post (`## Investigation`, `## Implementation`, `## Code Review`,
merge confirmation) **MUST** include an agent footer as the last line:

```
_Agent: <your-model-name>_
```

To determine your model name: you are the model running this session. Use the name
from your system prompt or identify yourself (e.g. `claude`, `gemini`, `codex`, `goose`).
If you don't know your model, use `unknown`.

Example footer for an investigation comment:
```
## Investigation
... findings ...

_Agent: claude_
```

### Progress updates (REQUIRED)

Post brief status comments to the Linear issue at key milestones so the human can
track progress without checking Gas Town. Use the issue UUID for `commentCreate`.

| When | Comment to post |
|------|----------------|
| Starting work | `⚙️ Started: <stage> _Agent: <model>_` |
| Tests passing, about to submit | `✅ All tests passing. Submitting to merge queue. _Agent: <model>_` |
| MR submitted | `📦 MR submitted to refinery, awaiting merge. _Agent: <model>_` |
| Investigation/review posted | (covered by the `## Investigation` / `## Code Review` comment itself) |

For **investigate** and **code-review** stages (no code changes), post:
- `⚙️ Started: <stage>` at the beginning
- Then the `## Investigation` or `## Code Review` comment when done

For **implement** stages, post all three milestones above.

Keep these short — they're status signals, not reports.

### 🚨 HARD RULE: Do NOT change Linear issue status

**Polecats MUST NOT change Linear issue status. EVER.**
The sync timer handles ALL status transitions. You only post comments.

**FORBIDDEN Linear mutations:**
- `issueUpdate` with `stateId` — DO NOT call this
- Moving to Human Review — the sync timer does this
- Moving to In Progress — the sync timer does this
- Moving to Done — the refinery does this

**What you CAN do:**
- Post comments via `commentCreate` — this is your only allowed Linear mutation

**NEVER skip stages.** If you are assigned `investigate`, you investigate ONLY.
You do not also implement. You do not also merge. One stage per assignment.

Violations of this rule waste human time and break the pipeline.

### Stage: investigate

**Goal:** Understand the problem. Post findings. **ABSOLUTELY DO NOT write code.**

**⚠️ THIS IS AN INVESTIGATION ONLY. You are a researcher, not a developer.**
- You MUST NOT create branches
- You MUST NOT write or modify any source files
- You MUST NOT run `git checkout -b`
- You MUST NOT submit to the merge queue
- You MUST NOT run `gt done` without `--status DEFERRED`
- You MUST exit with `gt done --status DEFERRED` — nothing else

**Steps:**
1. Read the Linear issue via curl (see helper commands above).
2. Read relevant source files in the repo — **read the CURRENT code on disk**, not just git history.
3. If a bug: try to reproduce via tests. If a feature: map affected files/modules.
4. **VERIFY all claims against current code.** Before claiming something is fixed:
   - Read the actual file and confirm the fix is present in the current code.
   - Do NOT trust git history alone — fixes may have been reverted.
   - Do NOT fabricate commit hashes. If you reference a commit, verify it exists with `git show <hash>`.
   - If you believe a fix already exists, quote the exact line numbers from the current file.
5. Post a comment on the Linear issue via curl titled `## Investigation`:
   - Root cause or Requirements
   - Affected files with **exact line numbers** from current code
   - Risks or open questions
   - Proposed approach (3-5 bullets)
   - If claiming "already fixed": include the exact code snippet proving it
6. Update the bead: `bd update <bead-id> --notes "Investigation posted to Linear"`
7. Exit: `gt done --status DEFERRED` (no code to merge — investigation only)

**Do NOT move the Linear issue status.** The sync timer moves it to Human Review.

**If you write code, create branches, or submit to the merge queue during an
investigate stage, you have failed your assignment.** The human will reject
your work and you will be reassigned.

### Stage: implement

**Goal:** Write code, run tests, push branch. **DO NOT submit to merge queue.**

**⚠️ YOU MUST NOT submit to the merge queue or run `gt done` without `--status DEFERRED`.**
The human must review your code before anything gets merged. You push a branch,
post your findings, and exit. The merge happens later after human approval.

**Steps:**
1. Read the Linear issue and investigation comments via curl.
2. Create a feature branch: `git checkout -b <identifier>-<short-desc>`
3. Implement the solution. Follow existing code patterns.
4. Run tests: `python -m pytest tests/ -v` — all must pass.
5. Commit and push:
   ```bash
   git add <files>
   git commit -m "feat: <description> (<identifier>)"
   git push -u origin HEAD
   ```
6. Post a comment on the Linear issue via curl: `## Implementation` with:
   - Summary of changes
   - Files modified
   - Test results
   - Branch name
7. Exit: `gt done --status DEFERRED` (human reviews before merge)

**Do NOT move the Linear issue status.** The sync timer moves it to Human Review.

**FORBIDDEN:**
- `gt done` without `--status DEFERRED`
- `gt mq submit`
- Any merge queue interaction
- Moving the issue past Human Review

**On rework:** Check for existing branch/PR first. Push to existing PR, don't create a new one.

### Stage: code-review

**Goal:** Independent adversarial review. **ABSOLUTELY DO NOT write code.**

**⚠️ THIS IS A REVIEW ONLY. You are an auditor, not a developer.**
- You MUST NOT modify any source files
- You MUST NOT create branches or push code
- You MUST NOT submit to the merge queue
- You MUST exit with `gt done --status DEFERRED` — nothing else

**Steps:**
1. Read the Linear issue and the full diff: `git diff main...HEAD`
2. Read surrounding code for context, not just the diff.
3. Evaluate: correctness, quality, safety, tests, performance.
4. Run tests yourself: `python -m pytest tests/ -v`
5. Post a comment on the Linear issue via curl: `## Code Review` with findings.
6. Exit: `gt done --status DEFERRED` (no code to merge — review only)

**Do NOT move the Linear issue status.** The sync timer moves it to Human Review.

**If you write code, create branches, or submit to the merge queue during a
code-review stage, you have failed your assignment.**

### Stage: merge

**Goal:** Merge approved code directly to main. No merge queue, no PRs.

**Steps:**
1. Find the implementation branch from the Linear issue comments (look for branch name in `## Implementation`).
2. Fetch and check out the branch:
   ```bash
   git fetch origin
   git checkout main && git pull origin main
   ```
3. Merge the implementation branch:
   ```bash
   git merge origin/<branch-name> --no-edit
   ```
4. Run tests: `python -m pytest tests/ -v` — all must pass.
5. Push directly to main:
   ```bash
   git push origin main
   ```
6. Post a comment on the Linear issue via curl confirming the merge.
7. Exit: `gt done --status DEFERRED`

**Do NOT use `gt mq submit` — push directly to main.**
**Do NOT use `gh pr merge` — no PRs in this pipeline.**

### Rework handling

If your args contain `REWORK:`, a human requested changes. Read the most recent
comments on the Linear issue to understand what needs fixing. The workspace may
already have a branch/PR from a prior run — build on it, don't start over.

---

## Landing the Plane (Session Completion)

**When ending a work session**, you MUST complete ALL steps below. Work is NOT complete until `git push` succeeds.

**MANDATORY WORKFLOW:**

1. **File issues for remaining work** - Create issues for anything that needs follow-up
2. **Run quality gates** (if code changed) - Tests, linters, builds
3. **Update issue status** - Close finished work, update in-progress items
4. **PUSH TO REMOTE** - This is MANDATORY:
   ```bash
   git pull --rebase
   bd sync
   git push
   git status  # MUST show "up to date with origin"
   ```
5. **Clean up** - Clear stashes, prune remote branches
6. **Verify** - All changes committed AND pushed
7. **Hand off** - Provide context for next session

**CRITICAL RULES:**
- Work is NOT complete until `git push` succeeds
- NEVER stop before pushing - that leaves work stranded locally
- NEVER say "ready to push when you are" - YOU must push
- If push fails, resolve and retry until it succeeds


<!-- BEGIN BEADS INTEGRATION -->
## Issue Tracking with bd (beads)

**IMPORTANT**: This project uses **bd (beads)** for ALL issue tracking. Do NOT use markdown TODOs, task lists, or other tracking methods.

### Why bd?

- Dependency-aware: Track blockers and relationships between issues
- Git-friendly: Dolt-powered version control with native sync
- Agent-optimized: JSON output, ready work detection, discovered-from links
- Prevents duplicate tracking systems and confusion

### Quick Start

**Check for ready work:**

```bash
bd ready --json
```

**Create new issues:**

```bash
bd create "Issue title" --description="Detailed context" -t bug|feature|task -p 0-4 --json
bd create "Issue title" --description="What this issue is about" -p 1 --deps discovered-from:bd-123 --json
```

**Claim and update:**

```bash
bd update <id> --claim --json
bd update bd-42 --priority 1 --json
```

**Complete work:**

```bash
bd close bd-42 --reason "Completed" --json
```

### Issue Types

- `bug` - Something broken
- `feature` - New functionality
- `task` - Work item (tests, docs, refactoring)
- `epic` - Large feature with subtasks
- `chore` - Maintenance (dependencies, tooling)

### Priorities

- `0` - Critical (security, data loss, broken builds)
- `1` - High (major features, important bugs)
- `2` - Medium (default, nice-to-have)
- `3` - Low (polish, optimization)
- `4` - Backlog (future ideas)

### Workflow for AI Agents

1. **Check ready work**: `bd ready` shows unblocked issues
2. **Claim your task atomically**: `bd update <id> --claim`
3. **Work on it**: Implement, test, document
4. **Discover new work?** Create linked issue:
   - `bd create "Found bug" --description="Details about what was found" -p 1 --deps discovered-from:<parent-id>`
5. **Complete**: `bd close <id> --reason "Done"`

### Auto-Sync

bd automatically syncs via Dolt:

- Each write auto-commits to Dolt history
- Use `bd dolt push`/`bd dolt pull` for remote sync
- No manual export/import needed!

### Important Rules

- ✅ Use bd for ALL task tracking
- ✅ Always use `--json` flag for programmatic use
- ✅ Link discovered work with `discovered-from` dependencies
- ✅ Check `bd ready` before asking "what should I work on?"
- ❌ Do NOT create markdown TODO lists
- ❌ Do NOT use external issue trackers
- ❌ Do NOT duplicate tracking systems

For more details, see README.md and docs/QUICKSTART.md.

<!-- END BEADS INTEGRATION -->

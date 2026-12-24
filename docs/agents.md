# Using Charlie from AI coding agents

Agents use Charlie the same way people do, through the CLI, with two additions: `--json` output they can rely on, and a skill that tells them when and how to ask.

## Setup

```bash
pip install charlie-xsoar
cd ~/src/content
charlie skill             # Claude Code: writes .claude/skills/charlie/SKILL.md
charlie skill --agents    # Codex, Cursor, Copilot and others: writes .agents/skills/charlie/SKILL.md
```

Commit the file to share it with your team, or add `--user` to install it for all your projects. Run the command again after upgrading Charlie. There is nothing else to configure: `charlie setup` is not needed.

Then ask as usual, for example "rename the `to` argument of SendEmailToManager and fix everything that calls it".

## Why a CLI and a skill rather than an MCP server

Coding agents already have a shell, so a CLI works in all of them without a running server or per-client configuration. An MCP server's tool definitions also have to be made available in every session, while a skill costs one line until it is needed. Output can be piped through `jq`, and you can run the exact command the agent ran. An MCP server would only add reach to clients with no shell, such as chat apps. If that becomes useful it can be a thin wrapper over the same payloads.

## `--root`: answer from this checkout

```bash
charlie --root . impact SendEmailToManager --json
```

`--root PATH` (or the `CHARLIE_ROOT` environment variable) answers from the content repo containing `PATH`, whatever `charlie setup` was pointed at. It climbs to the top of the repo, so it works from any subfolder. Each root has its own index, so agents working in separate git worktrees do not disturb each other. Indexes of deleted folders are cleaned up.

## Freshness

Every command compares the content files with the index first and rebuilds it when anything was added, edited, deleted or checked out. On all of demisto/content the comparison takes about 0.1 seconds and a rebuild about 7. Notices go to stderr, so stdout is only ever the answer.

Charlie writes indexes to its user data folder (`~/.local/share/charlie` on Linux, `~/Library/Application Support/charlie` on macOS). If your agent runs in a sandbox, allow writes there.

## JSON output

`impact`, `uses`, `show`, `check`, `diff`, `compare` and `search` accept `--json` and print one line of compact JSON. `--limit N` keeps the first N entries of the long lists, nearest first for `impact`, `uses` and `diff`. Totals and counts always describe the full result.

`schema_version` is `1`. Fields may be added without changing it. It goes up if a field is removed, renamed or changes meaning.

Every payload has `index` (`compare` has one for each side): `root`, `indexed_at`, `stale` (true only when the indexed folder no longer exists) and `unreadable`, the content files that could not be parsed and so are missing from the answer. Every component has:

| Field | Meaning |
|---|---|
| `key` | Unique and accepted anywhere a name is. `null` when the repo does not define it |
| `name`, `type`, `id` | Display name, component type and XSOAR id |
| `file` | Defining file, relative to `index.root`. `null` when the repo does not define it |

| Command | Fields |
|---|---|
| `impact`, `uses` | `targets`, `direction`, `total`, `counts` by type, `incident_types`, `truncated`, and `results`, where each component adds `depth`, `via` (key of the previous hop) and `relation`. `uses` adds `undefined`: names needed at any depth that the repo does not define, with `referenced_by` |
| `show` | The component itself, plus `defined`, `pack`, `aliases`, `used_by_total`, `uses_total`, `truncated`, and `used_by` and `uses`, where each component adds `relation`, `builtin` and `locations` |
| `check` | `packs`, `missing_total`, `unreferenced_total`, `truncated`, `missing` and `unreferenced` |
| `diff` | `base`, `head`, `changed` (with `changed_files`, `total`, `counts` and `incident_types` each), `deleted`, `unmatched`, then `total`, `counts`, `incident_types`, `truncated` and `affected` for the change as a whole |
| `compare` | `left` and `right` (with `environment` and `index` each), `only_left_total`, `only_right_total`, `different_total` and `truncated`. `only_left` and `only_right` list components with `pack`, `needs` (what the other side lacks for it to work there) and `wanted_by` (what refers to it on the other side). `different` entries have `left`, `right`, `pack`, `added`, `removed` and `needs` |
| `search` | `total`, `truncated` and `results`, where each component adds `pack` |

### Errors

Failures exit with status 1 and print an error in the same format:

```json
{"schema_version":1,"error":{"code":"ambiguous","message":"'send-mail' matches more than one component","hint":"…","candidates":[{"key":"integration-command:Gmail/send-mail","name":"send-mail","type":"integration-command"}]}}
```

| Code | Meaning |
|---|---|
| `ambiguous` | Several components match. Use a candidate's `key`, or `--all-matches` with `impact` and `uses` |
| `not_found` | Nothing matches. `candidates` holds close names, if any |
| `no_index` | Nothing is indexed and no `--root` was given |
| `no_content` | The folder holds no XSOAR content |
| `index_not_writable` | The index could not be saved |
| `unknown_pack` | `--pack` names a pack that is not in the repo |
| `unknown_environment`, `same_environment` | `compare` needs two different environments that exist |
| `no_name` | The command needs a component name |
| `git_error` | `diff` could not read the git history |

Mistyped options are reported by the CLI itself, on stderr, with status 2.

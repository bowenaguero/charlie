---
name: charlie
description: Look up XSOAR content dependencies before and after changing them. Use when working in a Cortex XSOAR content repo (Packs/, playbooks, automations, integrations, incident fields, layouts, lists, classifiers, mappers) to find what breaks if a script, command, field or playbook changes, what uses a component, what a playbook relies on, or which file defines a name.
allowed-tools: Bash(charlie --root . impact *) Bash(charlie --root . uses *) Bash(charlie --root . show *) Bash(charlie --root . check *) Bash(charlie --root . diff *) Bash(charlie --root . search *)
---

# Charlie: XSOAR dependency lookup

XSOAR components refer to each other by id, display name, cliName or `Brand|||command`, often not the name you are looking at. Text search therefore misses real references and returns false ones. Charlie resolves them all, so use it instead of grep for dependency questions.

## Commands

Run from anywhere inside the content repo. No setup is needed: the index builds itself on first use and refreshes itself after any edit, branch switch or pull.

```bash
charlie --root . impact "NAME" --json --limit 40   # everything that depends on NAME, through any number of hops
charlie --root . uses "NAME" --json --limit 40     # everything NAME relies on
charlie --root . show "NAME" --json --limit 40     # where NAME is defined, plus its direct links both ways
charlie --root . diff HEAD --json --limit 40       # uncommitted changes to tracked files, and everything they affect
charlie --root . check --pack PACK --json --limit 40   # broken references and unused content in one pack
charlie --root . search "email subject" --type field --json --limit 20   # find components by part of the name
```

- `--root` goes before the subcommand.
- Quote names. Commands look like `"Gmail|||send-mail"`, and an unquoted `|` is a shell pipe.
- Names are case-insensitive. A `key` from earlier output, such as `playbook:Phishing - Generic v3`, also works and is never ambiguous.
- One command name is often defined by several integrations. For "who uses `send-mail`, whichever integration provides it", add `--all-matches` to `impact` instead of asking per integration.
- `--depth 1` keeps only direct links.

## When to use which

- **Before renaming, deleting or changing the inputs, outputs or arguments of a component:** `impact`. Direct callers (`depth` 1) may need edits, so list every one with `--depth 1 --limit 0` and read each `file`. Deeper results are what to retest.
- **To find a definition or the exact call sites:** `show`. `file` is the definition, and `used_by[].locations` are the places inside each caller, such as `tasks.12.task.script`. Arguments sit next to that, under `tasks.12.scriptarguments`.
- **To understand a playbook before editing it:** `uses`. Its `undefined` list names everything the playbook needs, at any depth, that this repo does not define: a typo, a deleted component, or content that lives elsewhere.
- **After editing:** `diff HEAD` for what to retest, then `check --pack` for references you broke. For the whole branch, use `diff` with the default branch's name. Git leaves new files out until you run `git add -N` on them.

## Reading the output

- `file` is relative to `index.root`. Check that `index.root` is the repo you are editing.
- `total`, `counts` and `incident_types` always describe the full result, even when `truncated` is true, so quote those for totals. Results are nearest first. Raise `--limit` only if you need the rest.
- `index.unreadable` lists content files that are not valid YAML or JSON. They are missing from every answer, so fix any you just edited.
- `via` is the key of the component one hop closer to the target.
- `"stale": true` means the content folder is gone, so do not rely on the result.

Failures exit with status 1 and print `{"error": {"code", "message", "hint", "candidates"}}`:

- `ambiguous`: repeat with one of the candidates' `key`, or use `--all-matches`.
- `not_found`: the candidates are close names. With none, nothing defines or references that name. Try part of it with `search`.
- `no_content`, `no_index`, `index_not_writable`, `unknown_pack`, `git_error`: follow `hint`.

## Limits

Charlie reads static content. It cannot see names built at runtime (`executeCommand(variable)`), content that exists only on the XSOAR server, or test playbooks, which it skips on purpose. "Nothing depends on this" means nothing in the repo does. Say so before deleting something.

If `charlie` is not installed, ask the user to run `uv tool install git+https://github.com/bowenaguero/charlie`.

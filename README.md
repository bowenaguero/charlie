# charlie

Map Cortex XSOAR content pack dependencies from the CLI.

![Charlie](/images/charlie.webp)

## Background

XSOAR content packs are deeply interconnected — automations, integrations, fields, layouts, classifiers, and incident types can all be referenced by other components across dozens of packs. Understanding the full blast radius of a change is painful without tooling.

Charlie indexes your content repository into a local SQLite database and maps those relationships. Given any component, it tells you what depends on it — and renders the result as a tree, an interactive HTML graph, or a DOT file for downstream tooling.

## Prereqs

- Install uv from [https://docs.astral.sh/uv/getting-started/installation/](https://docs.astral.sh/uv/getting-started/installation/)
- Access to a Cortex XSOAR content repository (git URL) or a live XSOAR instance
- Optional: [ripgrep](https://github.com/BurntSushi/ripgrep#installation) for `--text` searches
- Optional: [demisto-sdk](https://github.com/demisto/demisto-sdk) when downloading content from a live instance

## Install

```bash
uv tool install git+https://github.com/bowenaguero/charlie
```

## Setup

If you already have the content on disk, point Charlie at it:

```bash
charlie index ~/src/content        # a content repo, a Packs/ folder, or a demisto-sdk download
```

![charlie index](docs/images/index.gif)

Or let Charlie fetch it. `setup` clones your content repo (or downloads custom content from a live XSOAR instance) and indexes it:

```bash
charlie setup
```

## Usage

Ask a question about any component by name. Names are matched case-insensitively against ids, display names and cliNames. `--type` is only needed when a name exists as more than one type, and Charlie tells you when that happens. If nothing matches, it suggests close names.

```bash
# What breaks if I change this? Everything that depends on it, through any number of hops
charlie impact "Gmail|||send-mail"
charlie impact emailsubject --depth 2

# What does this rely on?
charlie uses "Phishing - Generic v3"

# One component: where it lives, what uses it and what it uses
charlie show "Email Subject"

# Any of the above as JSON, for scripts and CI
charlie impact SetIncidentSeverity --json
```

`impact` starts with a one-line summary (how many playbooks, scripts and so on, and which incident types end up affected), then prints the chain as a tree so you can see how each component is reached.

![charlie impact](docs/images/impact.gif)

`uses` walks the other way, from a component down to everything it relies on:

![charlie uses](docs/images/uses.gif)

`show` gives one component's details and its direct links in both directions:

![charlie show](docs/images/show.gif)

When a name is ambiguous Charlie prints the exact command for each match, and when nothing matches it suggests close names:

![name lookup](docs/images/names.gif)

### Review a change

`diff` reads what changed in git, maps each file to the component it defines (a script's `.py` counts as the script), and reports everything that depends on each one. With one revision it compares against your working tree; with two it compares them the way a pull request does.

```bash
charlie diff main                       # your working tree against main
charlie diff origin/main HEAD           # two revisions, from their merge base
charlie diff origin/main --output markdown > impact.md   # a table to paste into a PR
```

![charlie diff](docs/images/diff.gif)

### Find broken references

`check` lists references to content that is neither in the repo nor a platform built-in, grouped by what is missing and who uses it. It also lists playbooks, scripts and lists that nothing in the repo calls. Those can still run by hand or from a job, so treat them as leads.

```bash
charlie check                     # the whole repo
charlie check --pack Phishing     # only components in one pack (repeatable)
charlie check --strict            # exit 1 when anything is missing, for CI
charlie check --json
```

![charlie check](docs/images/check.gif)

### Reference-level detail

`scan` lists every direct reference with its file location, and can export a graph:

```bash
charlie scan --target MyAutomation
charlie scan --target MyAutomation --text           # also raw text matches (needs ripgrep; noisy)
charlie scan --target MyAutomation --output html    # interactive graph in the browser
charlie scan --target MyAutomation --output dot     # DOT file for Graphviz
charlie search                                      # pick a component interactively, then scan it
```

![charlie scan](docs/images/scan.gif)

## AI coding agents

Charlie works with Claude Code, Codex, Cursor and other coding agents. Install the skill in your content repo and the agent will check dependencies before it changes something:

```bash
cd ~/src/content
charlie skill             # or: charlie skill --agents, for agents other than Claude Code
```

[docs/agents.md](docs/agents.md) covers the JSON format, error codes and the `--root` option.

## Re-index

Charlie notices when content files have changed and re-indexes before answering, so you rarely need to do this yourself. To force it, or to fetch the latest content first:

```bash
charlie index            # rebuild now
charlie index --pull     # git pull, or download from XSOAR again, then rebuild
```

## How it works

Charlie reads every playbook, script, integration, field, layout, incident type, classifier, mapper and list, and records each reference between them: sub-playbooks, scripts and commands a task runs, fields read in conditions, inputs and `${incident.*}` expressions, fields written by `setIncident`, lists, `executeCommand` calls in script code, layouts' fields and scripts, and more. Each reference is linked to the component it points at, whichever identifier it uses (id, name, cliName or `Brand|||command`).

References to platform built-ins (such as `setIncident` or the `severity` field) are kept but flagged as built-in. References to content that isn't in the repo are kept too, so you can still search for them. Test playbooks and release notes are skipped.

## Recording the demos

The GIFs above are recorded with [VHS](https://github.com/charmbracelet/vhs) from the tapes in `docs/tapes/`, against a sparse checkout of six packs from [demisto/content](https://github.com/demisto/content):

```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/demisto/content.git demo/content
git -C demo/content sparse-checkout set Packs/Phishing Packs/Gmail Packs/CommonPlaybooks Packs/CommonScripts Packs/CommonTypes Packs/Base
make demos    # needs vhs, ttyd and ffmpeg on PATH
```

## Component Types

| Type | Value | Description |
|---|---|---|
| Playbook | `playbook` | XSOAR playbook (referenced as a sub-playbook) |
| Automation | `automation` | Script/automation not tied to an integration |
| Integration command | `integration-command` | Command exposed by an integration (`Brand\|\|\|cmd` or `cmd`) |
| Integration | `integration` | Integration/connector (brand-level reference) |
| Field | `field` | Incident or indicator field (reads and writes) |
| Layout | `layout` | Incident layout definition |
| List | `list` | XSOAR list |
| Classifier | `classifier` | Incoming classifier |
| Mapper | `mapper` | Incoming or outgoing mapper |
| Incident type | `incidenttype` | Incident type definition |

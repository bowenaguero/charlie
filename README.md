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

Clones your content repo (or downloads from a live XSOAR instance), indexes all references into a local SQLite database, and saves the config.

```bash
charlie setup
```

## Usage

Names are matched case-insensitively. `--type` is only needed when a name exists as more than one type (for example a playbook and an incident type both called `Phishing`); Charlie tells you when that happens. If nothing matches, it suggests close names.

```bash
# Find everything that references a component
charlie scan --target MyAutomation

# Disambiguate a name used by several component types
charlie scan --target Phishing --type playbook

# Integration commands: brand-qualified or bare
charlie scan --target "Gmail|||send-mail"
charlie scan --target send-mail --type integration-command

# Fields: use the cliName that playbooks reference
charlie scan --target emailsubject

# Pick a component interactively
charlie search

# Also include raw text matches (needs ripgrep; can be noisy)
charlie scan --target MyAutomation --text

# Override the repo path (skips managed clone)
charlie scan --target MyAutomation --repo /path/to/repo

# Export as an HTML graph (opens in browser automatically)
charlie scan --target MyAutomation --output html

# Export as a DOT file
charlie scan --target MyAutomation --output dot
```

## Re-index

After pulling changes to your content repo manually, re-run the indexer without re-cloning.

```bash
charlie reindex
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
| Classifier | `classifier` | Content classifier |
| Incident type | `incidenttype` | Incident type definition |

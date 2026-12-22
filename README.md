# charlie

See what depends on what in your Cortex XSOAR content.

![Charlie](/images/charlie.webp)

Charlie answers three questions about a Cortex XSOAR content repo from your terminal: what breaks if I change this, what does this rely on, and what is broken or unused?

![charlie impact](docs/images/impact.gif)

## Install

You need Python 3.10 or newer. The package is called `charlie-xsoar`, and the command is `charlie`:

```bash
pip install charlie-xsoar       # or: uv tool install charlie-xsoar, or pipx install charlie-xsoar
charlie --install-completion    # optional: complete commands and component names with Tab
```

If you installed Charlie from GitHub before it was on PyPI, remove that copy first with `uv tool uninstall charlie`. Your setup and index are kept.

## Set up

Point Charlie at content you already have. A content repo, a `Packs/` folder and a `demisto-sdk` download all work:

```bash
charlie index ~/src/content
```

![charlie index](docs/images/index.gif)

Or let Charlie fetch it. Run `charlie setup` to be asked, or name the source:

```bash
charlie setup https://github.com/acme/content.git   # clones it
charlie setup xsoar                                 # downloads custom content from a live server
```

Downloading from a server needs [demisto-sdk](https://github.com/demisto/demisto-sdk) and the `DEMISTO_BASE_URL` and `DEMISTO_API_KEY` environment variables, plus `XSIAM_AUTH_ID` on XSOAR 8. Add `--insecure` if the server has a self-signed certificate; Charlie remembers it for later downloads.

`charlie status` shows what is indexed, where it came from and whether it is up to date.

## Use

| Question | Command |
|---|---|
| What breaks if I change this? | `charlie impact NAME` |
| What does this rely on? | `charlie uses NAME` |
| Where is this, and what is linked to it? | `charlie show NAME` |
| What does my branch affect? | `charlie diff origin/main` |
| What is broken or unused? | `charlie check` |
| What is it called again? | `charlie search WORDS` |
| Which packs does this pack need? | `charlie pack NAME` |

### Ask about a component

```bash
charlie impact emailsubject             # everything that depends on it, through any number of hops
charlie impact emailsubject --depth 1   # only what refers to it directly
charlie uses "Phishing - Generic v3"
charlie show "Email Subject" --locations   # with the task or key where each reference is
```

`impact` and `uses` start with a summary, then show how each component is reached. `uses` reads the other way, from a component down to everything it needs:

![charlie uses](docs/images/uses.gif)

`show` lists the direct links in both directions:

![charlie show](docs/images/show.gif)

Names can be an id, a display name or a cliName, in any case. A command that several integrations share is written `Brand|||command`. If you leave the name out, mistype it, or it matches more than one component, Charlie lets you pick:

![picking a component](docs/images/names.gif)

`--type` narrows a name down without asking, for example `--type script`.

### Look around

```bash
charlie search email --type field
charlie search "original email" --pack Phishing
charlie pack Phishing
```

![charlie search](docs/images/search.gif)

![charlie pack](docs/images/pack.gif)

### Use it in scripts

In a terminal, long results are shortened, and `--full` shows everything. When you pipe or redirect the output, it is always complete, has no colors and keeps one component per line, so `grep` works. `search` prints tab-separated name, type and pack. Errors go to stderr. `impact`, `uses`, `show`, `check` and `diff` take `--json`.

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
charlie status           # how far behind the remote you are, among other things
```

![charlie status](docs/images/status.gif)

Charlie never pulls on its own. When you do ask for the latest content, the clone Charlie made is reset to match the remote, so keep your own edits in a separate folder. A folder you manage yourself is only ever pulled, never reset. If it cloned the repo for you, it asks the remote once a day whether there are new commits and tells you when there are. In a folder you manage yourself, only `charlie status` contacts the remote, and it does not fetch or change anything there.

## How it works

Charlie reads every component in the [table below](#component-types) and records each reference between them: sub-playbooks, scripts and commands a task runs, fields read in conditions, inputs and `${incident.*}` expressions, fields written by `setIncident`, lists, `executeCommand` calls in script code, fields and scripts in layouts, scripts behind widgets, playbooks started by jobs, and more. Each reference is linked to the component it points at, whichever identifier it uses (id, name, cliName or `Brand|||command`).

References to platform built-ins (such as `setIncident` or the `severity` field) are kept but flagged as built-in. References to content that isn't in the repo are kept too, so you can still search for them. Test playbooks and release notes are skipped. Files that are not valid YAML or JSON are skipped too, and `index` and `status` name them.

An integration's default mapper and classifier only matter when it fetches incidents, so `impact` stops there: changing a field does not count as affecting every playbook that sends mail through an integration whose mapper fills that field.

## Recording the demos

The GIFs above are recorded with [VHS](https://github.com/charmbracelet/vhs) from the tapes in `docs/tapes/`, against a sparse checkout of six packs from [demisto/content](https://github.com/demisto/content):

```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/demisto/content.git demo/content
git -C demo/content sparse-checkout set Packs/Phishing Packs/Gmail Packs/CommonPlaybooks Packs/CommonScripts Packs/CommonTypes Packs/Base
make demos    # needs vhs, ttyd and ffmpeg on PATH
```

## Component types

`--type` takes the first column, in singular or plural. JSON output uses the second.

| Type | In JSON | What it is |
|---|---|---|
| `playbook` | `playbook` | Playbook or sub-playbook |
| `script` | `automation` | Automation script |
| `command` | `integration-command` | Command of an integration (`Brand\|\|\|command`) |
| `integration` | `integration` | Integration |
| `field` | `field` | Incident or indicator field |
| `layout` | `layout` | Incident or indicator layout |
| `list` | `list` | XSOAR list |
| `classifier` | `classifier` | Classifier |
| `mapper` | `mapper` | Incoming or outgoing mapper |
| `incident-type` | `incidenttype` | Incident type |
| `indicator-type` | `indicatortype` | Indicator type, with its reputation and formatting scripts |
| `generic-field`, `generic-type` | `genericfield`, `generictype` | Fields and types of custom objects such as threat intel reports |
| `job` | `job` | Scheduled job |
| `pre-process-rule` | `preprocessrule` | Pre-process rule |
| `dashboard`, `widget`, `report` | same | Dashboards, widgets and reports, with their scripts and queries |
| `trigger`, `layout-rule` | `trigger`, `layoutrule` | XSIAM playbook triggers and layout rules |

Not read yet: correlation, parsing and modeling rules, wizards, and playbook or script names built at run time.

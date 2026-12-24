<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.png">
    <img src="docs/images/banner-light.png" alt="Charlie: see what depends on what in your Cortex XSOAR content" width="100%">
  </picture>
</p>

You are about to rename a field. Which playbooks read it? Which layouts show it? Charlie reads your whole content repo, connects the references, and answers in your terminal.

![charlie impact lists everything that depends on the Email Subject field](docs/images/impact.gif)

**[Get started](#get-started)** · **[Ask a question](#ask-a-question)** · **[Prod and dev](#prod-and-dev)** · **[Keep content fresh](#keep-content-fresh)** · **[Scripts and CI](#scripts-and-ci)** · **[AI coding agents](#ai-coding-agents)** · **[Reference](#reference)**

## Get started

You need Python 3.10 or newer.

```bash
pip install charlie-xsoar        # or: uv tool install charlie-xsoar
charlie index ~/src/content      # the folder that holds your content
charlie impact "Email Subject"   # what breaks if I change this?
```

`index` takes a content repo, a `Packs/` folder or a `demisto-sdk` download.

No local copy of your content? `charlie setup` fetches it for you:

```bash
charlie setup https://github.com/acme/content.git   # clone a repo
charlie setup xsoar                                 # download from a live server
```

<details>
<summary><b>Downloading from a live XSOAR server</b></summary>
<br>

Install [demisto-sdk](https://github.com/demisto/demisto-sdk) and set these environment variables:

| Variable | Value |
|---|---|
| `DEMISTO_BASE_URL` | Your server's URL |
| `DEMISTO_API_KEY` | An API key |
| `XSIAM_AUTH_ID` | The key's ID, on XSOAR 8 only |

If the server has a self-signed certificate, add `--insecure`. Charlie remembers it for later downloads.

</details>

<details>
<summary><b>Tab completion for commands and component names</b></summary>
<br>

```bash
charlie --install-completion
```

</details>

<details>
<summary><b>Upgrading a copy you installed from GitHub</b></summary>
<br>

The package is now called `charlie-xsoar`, so remove the old copy first. Your setup and index are kept.

```bash
uv tool uninstall charlie
uv tool install charlie-xsoar
```

</details>

## Ask a question

| You want to know | Run |
|---|---|
| [What breaks if I change this?](#what-breaks-if-i-change-this) | `charlie impact NAME` |
| [What does this rely on?](#what-does-this-rely-on) | `charlie uses NAME` |
| [Where is this, and what links to it?](#where-is-this-and-what-links-to-it) | `charlie show NAME` |
| [What does my branch affect?](#what-does-my-branch-affect) | `charlie diff origin/main` |
| [How do dev and prod differ?](#prod-and-dev) | `charlie compare dev prod` |
| [What is broken or unused?](#what-is-broken-or-unused) | `charlie check` |
| [What was it called again?](#what-was-it-called-again) | `charlie search WORDS` |
| [Which packs does this pack need?](#which-packs-does-this-pack-need) | `charlie pack NAME` |

`NAME` can be an id, a display name or a cliName, in any case. If you leave it out, mistype it, or it matches several components, Charlie lets you pick.

<details>
<summary><b>Watch: picking a component</b></summary>
<br>

![Picking a component from a list after typing part of its name](docs/images/names.gif)

`--type` narrows a name down without asking, for example `--type script`. A command that several integrations share is written `Brand|||command`.

</details>

### What breaks if I change this?

```bash
charlie impact emailsubject             # everything that depends on it
charlie impact emailsubject --depth 1   # only direct references
```

You get a summary first, then how each component is reached, through any number of steps. The recording at the top shows one.

### What does this rely on?

```bash
charlie uses "Phishing - Generic v3"
```

The same view in the other direction: from a component down to everything it needs.

<details>
<summary><b>Watch: charlie uses</b></summary>
<br>

![charlie uses lists everything a playbook needs](docs/images/uses.gif)

</details>

### Where is this, and what links to it?

```bash
charlie show "Email Subject"
charlie show "Email Subject" --locations   # and the task or key of each reference
```

Its id, pack and file, and the direct links in both directions.

<details>
<summary><b>Watch: charlie show</b></summary>
<br>

![charlie show lists the direct links of a field](docs/images/show.gif)

</details>

### What does my branch affect?

```bash
charlie diff main               # your working tree against main
charlie diff origin/main HEAD   # compared like a pull request

# a table to paste into a PR
charlie diff origin/main --output markdown > impact.md
```

Charlie maps each changed file to the component it defines, then reports everything that depends on it. A script's `.py` file counts as the script.

![charlie diff lists what a branch changed and what depends on it](docs/images/diff.gif)

### What is broken or unused?

```bash
charlie check                     # the whole repo
charlie check --pack Phishing     # one pack; repeat it for more
```

- **Missing:** references to content that is neither in the repo nor built into the platform, and who uses each one.
- **Unreferenced:** playbooks, scripts and lists that nothing in the repo calls. They can still run by hand or from a job, so treat them as leads.

<details>
<summary><b>Watch: charlie check</b></summary>
<br>

![charlie check lists missing and unreferenced content](docs/images/check.gif)

</details>

### What was it called again?

```bash
charlie search email --type field
charlie search "original email" --pack Phishing
```

<details>
<summary><b>Watch: charlie search</b></summary>
<br>

![charlie search finds components by part of their name](docs/images/search.gif)

</details>

### Which packs does this pack need?

```bash
charlie pack Phishing
```

Which packs it needs, which packs need it, and the components behind each link.

<details>
<summary><b>Watch: charlie pack</b></summary>
<br>

![charlie pack lists the packs a pack needs and the packs that need it](docs/images/pack.gif)

</details>

## Prod and dev

If you have more than one environment, such as a branch for prod and one for dev, give each a name and ask either of them. The names and branches are up to you.

```bash
charlie env add prod https://github.com/acme/content.git --branch master
charlie env add dev https://github.com/acme/content.git --branch develop

charlie --env dev impact "Email Subject"   # ask one of them
charlie env use dev                        # or make it the one every command answers from
charlie env list
```

- An environment is a branch of a git repo, or a folder on your computer. Each has its own index, and Charlie clones each repo to a folder of its own.
- `--env` goes before the command. Setting `CHARLIE_ENV` does the same.
- `charlie index --all --pull` gets the latest content for all of them.
- `charlie env remove NAME` deletes Charlie's copy. A folder of your own is left alone.
- Whatever you set up with `charlie setup` or `charlie index PATH` is the environment called `default`.

### How do they differ?

```bash
charlie compare dev prod                         # everything that differs
charlie compare dev prod "Phishing - Generic"    # one component
charlie compare dev prod --output markdown > changes.md
```

You see what exists on one side only and what is different. For each component in dev, Charlie also names what prod lacks for it to work there. If dev no longer has a component that something in dev still uses, it says so.

- `--type` and `--pack` narrow the result, and `--json` prints it for scripts.
- File layout, generated ids, version counters and the position of tasks on the canvas don't count as differences.
- `compare` works on components. To see the changed lines, use `git diff`.

## Keep content fresh

When files change on disk, Charlie re-indexes before it answers. It never pulls from the remote unless you ask:

```bash
charlie status           # what is indexed, and how far behind the remote it is
charlie index --pull     # get the latest content, then index it
charlie index            # rebuild the index now
```

<details>
<summary><b>Watch: charlie status</b></summary>
<br>

![charlie status shows a clone behind its remote, then up to date after a pull](docs/images/status.gif)

</details>

How Charlie treats your files depends on who made the copy:

| | A clone Charlie made | A folder you manage |
|---|---|---|
| **Checks the remote** | Once a day, and in `charlie status` | Only in `charlie status` |
| **`index --pull`** | Resets it to match the remote, so don't edit files there | Runs an ordinary `git pull` |

## Scripts and CI

Pipe or redirect any command and you get the complete result, without colors and with one component per line. Errors go to stderr.

```bash
charlie impact emailsubject | grep playbook
charlie check --strict                       # exit 1 when anything is missing
charlie impact emailsubject --json
```

- `impact`, `uses`, `show`, `search`, `check`, `diff` and `compare` take `--json`.
- `search` prints name, type and pack, separated by tabs.
- In a terminal, long results are shortened. `--full` shows everything.

## AI coding agents

Give Claude Code, Codex, Cursor and other agents a skill that has them check dependencies before they change something. Run this in your content repo:

```bash
charlie skill             # Claude Code
charlie skill --agents    # other agents
```

[docs/agents.md](docs/agents.md) covers the JSON format, error codes and the `--root` option.

## Reference

<details>
<summary><b>Component types</b></summary>
<br>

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

</details>

<details>
<summary><b>What counts as a reference</b></summary>
<br>

- **Playbooks:** sub-playbooks, the scripts and commands each task runs, fields and lists in conditions, inputs and `${incident.*}` expressions, and fields written by `setIncident`.
- **Scripts:** `executeCommand` calls in the code.
- **Layouts, dashboards, widgets and reports:** the fields and scripts they show or run.
- **Everything else:** mapped fields, playbooks started by jobs and triggers, and more.

Each reference is linked to its component by whichever identifier it uses: id, name, cliName or `Brand|||command`. References to platform built-ins, such as `setIncident` or the `severity` field, are kept and marked as built-in. References to content outside the repo are kept too, so you can still look them up.

`impact` stops at an integration's default mapper and classifier, because they only matter when it fetches incidents. Changing a field doesn't count as affecting every playbook that sends mail through that integration.

</details>

<details>
<summary><b>What Charlie doesn't read</b></summary>
<br>

- Correlation, parsing and modeling rules, and wizards.
- Playbook and script names that are built at run time.
- Test playbooks and release notes.
- Files that aren't valid YAML or JSON. `index` and `status` name them.

</details>

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) covers setting up the project, running the tests and re-recording the demos. Charlie is released under the [MIT license](LICENSE).

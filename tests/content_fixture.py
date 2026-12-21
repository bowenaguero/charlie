import json
from pathlib import Path

# A small Packs/ tree shaped like demisto/content, covering every relation charlie extracts.

PHISHING_PLAYBOOK = """\
id: phishing-generic-id
name: Phishing - Generic
version: -1
inputs:
- key: Reporter
  value:
    complex:
      root: incident
      accessor: emailfrom
tasks:
  '1':
    id: '1'
    type: regular
    task:
      name: Parse the email
      script: ParseEmailFiles
      iscommand: false
      brand: ''
    scriptarguments:
      subject:
        simple: ${incident.emailsubject}
  '2':
    id: '2'
    type: playbook
    task:
      name: Enrich indicators
      playbookId: enrich-id
      playbookName: Enrich Indicators
  '3':
    id: '3'
    type: regular
    task:
      name: Reply to the reporter
      script: Gmail|||send-mail
      iscommand: true
      brand: Gmail
  '4':
    id: '4'
    type: regular
    task:
      name: Reply on any mail integration
      script: '|||send-mail'
      iscommand: true
      brand: ''
  '5':
    id: '5'
    type: regular
    task:
      name: Set classification
      script: Builtin|||setIncident
      iscommand: true
      brand: Builtin
    scriptarguments:
      emailclassification:
        simple: malicious
      severity:
        simple: '3'
  '6':
    id: '6'
    type: condition
    task:
      name: Is it malicious?
      type: condition
    conditions:
    - label: yes
      condition:
      - - operator: isEqualString
          left:
            value:
              simple: incident.emailclassification
            iscontext: true
          right:
            value:
              simple: malicious
  '7':
    id: '7'
    type: regular
    task:
      name: Load allow list
      script: Builtin|||getList
      iscommand: true
      brand: Builtin
    scriptarguments:
      listName:
        simple: AllowedDomains
  '8':
    id: '8'
    type: regular
    task:
      name: Notify
      script: SendNotification
      iscommand: false
      brand: ''
    scriptarguments:
      message:
        simple: Blocked domains ${lists.BlockedDomains}
  '9':
    id: '9'
    type: title
    task:
      name: Done
"""

ENRICH_PLAYBOOK = """\
id: enrich-id
name: Enrich Indicators
version: -1
tasks:
  '1':
    id: '1'
    type: regular
    task:
      name: Look up reputation
      script: '|||url'
      iscommand: true
      brand: ''
"""

TEST_PLAYBOOK = """\
id: Phishing test
name: Phishing test
tasks:
  '1':
    id: '1'
    type: playbook
    task:
      name: Run the real thing
      playbookId: phishing-generic-id
"""

PARSE_SCRIPT = """\
commonfields:
  id: ParseEmailFiles
name: ParseEmailFiles
script: ''
type: python
dependson:
  must:
  - Gmail|||gmail-get-attachments
"""

PARSE_SCRIPT_CODE = """\
import demistomock as demisto

def main():
    res = demisto.executeCommand("SendNotification", {"message": "parsed"})
    allow = demisto.executeCommand("getList", {"listName": "AllowedDomains"})
"""

NOTIFY_SCRIPT = """\
commonfields:
  id: SendNotification
name: SendNotification
script: |-
  demisto.results("ok")
type: python
"""


def _integration(integration_id: str, commands: list[str], classifier: str = "", mapper: str = "") -> str:
    lines = [
        "commonfields:",
        f"  id: {integration_id}",
        f"name: {integration_id}",
        f"display: {integration_id} Display",
    ]
    if classifier:
        lines.append(f"defaultclassifier: {classifier}")
    if mapper:
        lines.append(f"defaultmapperin: {mapper}")
    lines += ["script:", "  script: ''", "  commands:"]
    lines += [f"  - name: {c}" for c in commands]
    return "\n".join(lines) + "\n"


def _write(path: Path, content: str | dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content) if isinstance(content, dict) else content, encoding="utf-8")


def build_content_repo(root: Path) -> Path:
    packs = root / "Packs"
    phishing = packs / "Phishing"
    _write(phishing / "Playbooks" / "playbook-Phishing_-_Generic.yml", PHISHING_PLAYBOOK)
    # Same playbook shipped again for a newer server version; must not double-count.
    _write(phishing / "Playbooks" / "playbook-Phishing_-_Generic_6_8.yml", PHISHING_PLAYBOOK)
    _write(phishing / "TestPlaybooks" / "playbook-Phishing_test.yml", TEST_PLAYBOOK)
    _write(phishing / "Scripts" / "ParseEmailFiles" / "ParseEmailFiles.yml", PARSE_SCRIPT)
    _write(phishing / "Scripts" / "ParseEmailFiles" / "ParseEmailFiles.py", PARSE_SCRIPT_CODE)
    _write(phishing / "Scripts" / "SendNotification" / "SendNotification.yml", NOTIFY_SCRIPT)
    _write(
        phishing / "IncidentTypes" / "incidenttype-Phishing.json",
        {"id": "Phishing", "name": "Phishing", "playbookId": "phishing-generic-id", "layout": "Phishing Layout"},
    )
    _write(
        phishing / "Layouts" / "layoutscontainer-Phishing.json",
        {
            "id": "Phishing Layout",
            "name": "Phishing Layout",
            "group": "incident",
            "detailsV2": {
                "tabs": [
                    {
                        "sections": [
                            {
                                "items": [
                                    {"fieldId": "incident_emailsubject"},
                                    {"fieldId": "severity"},
                                    {"fieldId": "emailclassification"},
                                ]
                            },
                            {"items": [], "query": "", "queryType": "script", "scriptId": "SendNotification"},
                        ]
                    }
                ]
            },
        },
    )
    for cli_name, name in (
        ("emailsubject", "Email Subject"),
        ("emailclassification", "Email Classification"),
        ("emailfrom", "Email From"),
    ):
        _write(
            phishing / "IncidentFields" / f"incidentfield-{name.replace(' ', '_')}.json",
            {"id": f"incident_{cli_name}", "name": name, "cliName": cli_name, "associatedTypes": ["Phishing"]},
        )
    _write(
        phishing / "Lists" / "AllowedDomains" / "AllowedDomains.json",
        {"id": "AllowedDomains", "name": "AllowedDomains"},
    )
    _write(
        phishing / "Lists" / "BlockedDomains" / "BlockedDomains.json",
        {"id": "BlockedDomains", "name": "BlockedDomains"},
    )
    _write(phishing / "Playbooks" / "playbook-Enrich_Indicators.yml", ENRICH_PLAYBOOK)
    _write(phishing / "ReleaseNotes" / "1_0_1.md", "Uses send-mail")

    gmail = packs / "Gmail"
    _write(
        gmail / "Integrations" / "Gmail" / "Gmail.yml",
        _integration("Gmail", ["send-mail", "gmail-get-attachments", "url"], "Gmail - Classifier", "Gmail-mapper"),
    )
    _write(
        gmail / "Classifiers" / "classifier-Gmail.json",
        {
            "id": "Gmail - Classifier",
            "name": "Gmail - Classifier",
            "type": "classification",
            "keyTypeMap": {"Gmail": "Phishing"},
        },
    )
    _write(
        gmail / "Classifiers" / "classifier-mapper-incoming-Gmail.json",
        {
            "id": "Gmail-mapper",
            "name": "Gmail - Incoming Mapper",
            "type": "mapping-incoming",
            "mapping": {"Phishing": {"internalMapping": {"Email Subject": {"simple": "subject"}}}},
        },
    )
    _write(packs / "EWS" / "Integrations" / "EWS" / "EWS.yml", _integration("EWS v2", ["send-mail"]))
    return packs

from __future__ import annotations

from enum import Enum


class ComponentType(str, Enum):
    PLAYBOOK = "playbook"
    AUTOMATION = "automation"
    INTEGRATION_COMMAND = "integration-command"
    FIELD = "field"
    LAYOUT = "layout"
    LIST = "list"
    CLASSIFIER = "classifier"
    MAPPER = "mapper"
    INCIDENT_TYPE = "incidenttype"
    INTEGRATION = "integration"
    INDICATOR_TYPE = "indicatortype"
    GENERIC_FIELD = "genericfield"
    GENERIC_TYPE = "generictype"
    DASHBOARD = "dashboard"
    WIDGET = "widget"
    REPORT = "report"
    JOB = "job"
    PREPROCESS_RULE = "preprocessrule"
    TRIGGER = "trigger"
    LAYOUT_RULE = "layoutrule"

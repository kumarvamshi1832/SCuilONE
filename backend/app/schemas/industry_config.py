from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

AUTO_CREATE_BOOLEAN_KEYS = (
    "auto_create_contract_on_estimate_accept",
    "auto_create_project_on_contract_sign",
    "auto_send_recurring_invoices",
)


class IndustryConfigUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled_modules: list[str] | None = Field(default=None, max_length=100)
    settings: dict[str, Any] | None = None
    dashboard_widgets: list[str] | None = Field(default=None, max_length=100)
    report_widgets: list[str] | None = Field(default=None, max_length=100)
    custom_labels: dict[str, str] | None = None

    @field_validator("settings")
    @classmethod
    def validate_settings_schema(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        if value is None:
            return value
        for key in AUTO_CREATE_BOOLEAN_KEYS:
            if key in value and not isinstance(value[key], bool):
                raise ValueError(f"'{key}' must be a boolean (true or false).")
        if "discount_approval_rules" in value:
            rules = value["discount_approval_rules"]
            if not isinstance(rules, list):
                raise ValueError("'discount_approval_rules' must be a list of rule objects.")
            for idx, rule in enumerate(rules):
                if not isinstance(rule, dict):
                    raise ValueError(f"discount_approval_rules[{idx}] must be an object.")
                max_pct = rule.get("max_percent")
                if isinstance(max_pct, bool) or not isinstance(max_pct, (int, float)) or max_pct < 0 or max_pct > 100:
                    raise ValueError(f"discount_approval_rules[{idx}].max_percent must be a number between 0 and 100.")
                perm = rule.get("approver_permission")
                if perm is not None and (not isinstance(perm, str) or not perm.strip()):
                    raise ValueError(f"discount_approval_rules[{idx}].approver_permission must be a non-empty string or null.")
        return value

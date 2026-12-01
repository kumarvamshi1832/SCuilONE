from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

AUTO_CREATE_BOOLEAN_KEYS = (
    "auto_create_contract_on_estimate_accept",
    "auto_create_project_on_contract_sign",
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
    def validate_auto_create_booleans(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        if value is None:
            return value
        for key in AUTO_CREATE_BOOLEAN_KEYS:
            if key in value and not isinstance(value[key], bool):
                raise ValueError(f"'{key}' must be a boolean (true or false).")
        return value

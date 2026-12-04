from __future__ import annotations

from json import JSONDecodeError, loads
from os import getenv
from typing import TYPE_CHECKING

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from constants import BASE_PATH

if TYPE_CHECKING:
    from pathlib import Path


class ApplicationSettings(BaseSettings):
    GROUP_ACCESS_TOKEN: SecretStr
    CONVERSATION_ID: int
    NOTIFICATION_JOIN_OFFSET: int = 20
    ADMINS_CONVERSATION_ID: int

    SHEETS_SERVICE_ACCOUNT_JSON: SecretStr | None = None
    SHEETS_SERVICE_ACCOUNT_FILENAME: str = "service_account.json"
    SPREADSHEET_ID: str
    DATABASE_SHEET_NAME: str = "181Б"
    DATABASE_SHEET_START_RANGE: int = 1
    DATABASE_SHEET_END_RANGE: int = 500
    DATABASE_MOCK_FILENAME: str | None = None

    LOG_CONSOLE_ENABLED: bool = True

    OTEL_ENABLED: bool = False
    OTEL_SERVICE_NAME: str = "tsutmb-hostel"
    OTEL_SERVICE_VERSION: str = "0.1.0"
    OTEL_SERVICE_INSTANCE_ID: str | None = None
    OTEL_ENVIRONMENT: str = "production"
    OTEL_EXPORTER_OTLP_ENDPOINT: str | None = None
    OTEL_BEARER_TOKEN: SecretStr | None = None
    OTEL_EXPORTER_OTLP_HEADERS: SecretStr | None = None
    OTEL_LOG_LEVEL: str = "INFO"

    model_config = SettingsConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validate_observability(self) -> ApplicationSettings:
        if self.OTEL_ENABLED and not self.OTEL_EXPORTER_OTLP_ENDPOINT:
            msg = "OTEL_EXPORTER_OTLP_ENDPOINT is required when OTEL_ENABLED=true"
            raise ValueError(msg)
        if not (self.LOG_CONSOLE_ENABLED or self.OTEL_ENABLED):
            msg = "At least one logging sink must be enabled"
            raise ValueError(msg)
        return self

    def get_service_account_credentials(self) -> dict[str, str]:
        if self.SHEETS_SERVICE_ACCOUNT_JSON is not None:
            raw_credentials = self.SHEETS_SERVICE_ACCOUNT_JSON.get_secret_value().strip()
            if raw_credentials:
                return self._parse_json_object(raw_credentials, "SHEETS_SERVICE_ACCOUNT_JSON")

        path = BASE_PATH / self.SHEETS_SERVICE_ACCOUNT_FILENAME
        try:
            raw_credentials = path.read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            msg = (
                "Google service-account credentials are not configured. "
                "Set SHEETS_SERVICE_ACCOUNT_JSON or provide "
                f"{self.SHEETS_SERVICE_ACCOUNT_FILENAME} in {BASE_PATH}."
            )
            raise FileNotFoundError(msg) from exc
        return self._parse_json_object(raw_credentials, str(path))

    def get_mock_database_path(self) -> Path | None:
        return BASE_PATH / self.DATABASE_MOCK_FILENAME if self.DATABASE_MOCK_FILENAME else None

    def get_otel_service_instance_id(self) -> str:
        return self.OTEL_SERVICE_INSTANCE_ID or getenv("HOSTNAME") or "unknown"

    def _get_otel_signal_endpoint(self, signal: str) -> str:
        if self.OTEL_EXPORTER_OTLP_ENDPOINT is None:
            msg = "OTEL_EXPORTER_OTLP_ENDPOINT is not configured"
            raise ValueError(msg)
        endpoint = self.OTEL_EXPORTER_OTLP_ENDPOINT.rstrip("/")
        suffix = f"/v1/{signal}"
        if endpoint.endswith(suffix):
            return endpoint
        if endpoint.endswith(("/v1/logs", "/v1/traces")):
            endpoint = endpoint.rsplit("/v1/", maxsplit=1)[0]
        return f"{endpoint}{suffix}"

    def get_otel_logs_endpoint(self) -> str:
        return self._get_otel_signal_endpoint("logs")

    def get_otel_traces_endpoint(self) -> str:
        return self._get_otel_signal_endpoint("traces")

    def get_otel_headers(self) -> dict[str, str] | None:
        headers: dict[str, str] = {}
        if self.OTEL_EXPORTER_OTLP_HEADERS is not None:
            raw_headers = self.OTEL_EXPORTER_OTLP_HEADERS.get_secret_value().strip()
            if raw_headers:
                for item in raw_headers.split(","):
                    key, separator, value = item.partition("=")
                    if not separator or not key.strip():
                        msg = "OTEL_EXPORTER_OTLP_HEADERS must use comma-separated key=value pairs"
                        raise ValueError(msg)
                    headers[key.strip()] = value.strip()

        if self.OTEL_BEARER_TOKEN is not None:
            token = self.OTEL_BEARER_TOKEN.get_secret_value().strip()
            if token:
                headers = {
                    key: value for key, value in headers.items() if key.lower() != "authorization"
                }
                headers["Authorization"] = f"Bearer {token}"

        return headers or None

    @staticmethod
    def _parse_json_object(raw_value: str, source: str) -> dict[str, str]:
        try:
            value = loads(raw_value)
        except JSONDecodeError as exc:
            msg = f"Invalid JSON in {source}"
            raise ValueError(msg) from exc
        if not isinstance(value, dict):
            msg = f"{source} must contain a JSON object"
            raise TypeError(msg)
        return value

    @classmethod
    def load(cls) -> ApplicationSettings:
        return cls()

import unittest
from unittest.mock import patch

from settings import ApplicationSettings


class TelemetryHeadersTests(unittest.TestCase):
    def settings(self, **kwargs):
        with patch.dict("os.environ", {}, clear=True):
            return ApplicationSettings(
                GROUP_ACCESS_TOKEN="test-only",
                CONVERSATION_ID=1,
                ADMINS_CONVERSATION_ID=2,
                SPREADSHEET_ID="test-only",
                **kwargs,
            )

    def test_bearer_only(self):
        settings = self.settings(OTEL_BEARER_TOKEN="test-token")
        self.assertEqual(settings.get_otel_headers(), {"Authorization": "Bearer test-token"})

    def test_bearer_overrides_legacy_authorization_and_preserves_other_headers(self):
        settings = self.settings(
            OTEL_BEARER_TOKEN="test-token",
            OTEL_EXPORTER_OTLP_HEADERS="authorization=Bearer old-test, X-Project=test",
        )
        self.assertEqual(
            settings.get_otel_headers(),
            {"X-Project": "test", "Authorization": "Bearer test-token"},
        )

    def test_legacy_headers_without_bearer(self):
        settings = self.settings(OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer test-legacy")
        self.assertEqual(settings.get_otel_headers(), {"Authorization": "Bearer test-legacy"})

    def test_no_headers(self):
        self.assertIsNone(self.settings().get_otel_headers())

    def test_blank_token_preserves_headers(self):
        settings = self.settings(OTEL_BEARER_TOKEN=" ", OTEL_EXPORTER_OTLP_HEADERS="X-Project=test")
        self.assertEqual(settings.get_otel_headers(), {"X-Project": "test"})

    def test_invalid_header_format(self):
        with self.assertRaisesRegex(ValueError, "comma-separated key=value"):
            self.settings(OTEL_EXPORTER_OTLP_HEADERS="invalid").get_otel_headers()

"""在独立临时数据库中检查实际 main.app 的旧路由开关。"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from config import legacy_message_api_enabled
from routers.message import get_legacy_message_router

BACKEND_DIR = Path(__file__).resolve().parents[1]
LEGACY_PATHS = {
    "/message/send",
    "/message/list",
    "/message/{message_id}/detail",
    "/message/{message_id}/status",
    "/message/{message_id}/reply",
}
V2_PATHS = {
    "/auth/login",
    "/auth/me",
    "/parent/students",
    "/parent/students/{student_id}/teachers",
    "/teacher/classes",
    "/v2/messages",
    "/v2/parent/messages",
    "/v2/teacher/messages",
    "/v2/messages/{message_id}",
    "/v2/messages/{message_id}/status",
    "/v2/messages/{message_id}/reply",
}

PROBE = """
import json
from fastapi.testclient import TestClient
from main import app

with TestClient(app) as client:
    paths = set(client.get('/openapi.json').json()['paths'])
    old_statuses = [
        client.post('/message/send', json={}).status_code,
        client.get('/message/list').status_code,
        client.get('/message/1/detail').status_code,
        client.put('/message/1/status', json={}).status_code,
        client.post('/message/1/reply', json={}).status_code,
    ]
    print(json.dumps({
        'paths': sorted(paths),
        'docs_status': client.get('/docs').status_code,
        'old_statuses': old_statuses,
        'v2_unauthorized': client.get('/v2/parent/messages').status_code,
    }))
"""


class LegacyMessageApiTests(unittest.TestCase):
    def probe_main(self, value: str | None):
        with tempfile.TemporaryDirectory() as temp_dir:
            env = os.environ.copy()
            env.pop("ENABLE_LEGACY_MESSAGE_API", None)
            env["PYTHON_DOTENV_DISABLED"] = "1"
            env["PYTHONPATH"] = str(BACKEND_DIR)
            if value is not None:
                env["ENABLE_LEGACY_MESSAGE_API"] = value
            result = subprocess.run(
                [sys.executable, "-c", PROBE],
                cwd=temp_dir,
                env=env,
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
            return json.loads(result.stdout)

    def test_default_main_has_no_legacy_routes_or_docs_entries(self):
        result = self.probe_main(None)
        self.assertEqual(result["docs_status"], 200)
        self.assertFalse(LEGACY_PATHS & set(result["paths"]))
        self.assertTrue(V2_PATHS <= set(result["paths"]))
        self.assertEqual(result["old_statuses"], [404] * 5)
        self.assertEqual(result["v2_unauthorized"], 401)

    def test_explicit_true_restores_legacy_routes_for_compatibility(self):
        result = self.probe_main("true")
        self.assertTrue(LEGACY_PATHS <= set(result["paths"]))
        self.assertEqual(result["old_statuses"], [422, 200, 404, 422, 422])
        self.assertEqual(result["v2_unauthorized"], 401)

    def test_invalid_values_stay_disabled_without_polluting_other_tests(self):
        self.assertEqual(self.probe_main("1")["old_statuses"], [404] * 5)
        for value in ("", "false", "1", "yes", "invalid"):
            with self.subTest(value=value), patch.dict(
                os.environ, {"ENABLE_LEGACY_MESSAGE_API": value}
            ):
                self.assertFalse(legacy_message_api_enabled())
                self.assertEqual(get_legacy_message_router().routes, [])
        with patch.dict(os.environ, {"ENABLE_LEGACY_MESSAGE_API": " TRUE "}):
            self.assertTrue(legacy_message_api_enabled())
            self.assertEqual(len(get_legacy_message_router().routes), 5)
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(legacy_message_api_enabled())

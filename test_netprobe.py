import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests

import netprobe_cli


class TestNetProbeCLI(unittest.TestCase):
    @patch("netprobe_cli.requests.request")
    def test_send_rest_request_json_success(self, mock_request):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.reason = "OK"
        mock_response.headers = {"Content-Type": "application/json"}
        mock_response.json.return_value = {"id": 1, "title": "test"}
        mock_request.return_value = mock_response

        result = netprobe_cli.send_rest_request("GET", "https://example.com/api/test")

        self.assertTrue(result["request_completed"])
        self.assertTrue(result["success"])
        self.assertEqual(result["status_code"], 200)
        self.assertTrue(result["is_json"])
        self.assertIn("PHT", result["timestamp"])
        self.assertEqual(result["body"]["id"], 1)

    @patch("netprobe_cli.requests.request")
    def test_send_rest_request_post_with_json_body(self, mock_request):
        mock_response = MagicMock()
        mock_response.status_code = 201
        mock_response.reason = "Created"
        mock_response.headers = {"Content-Type": "application/json"}
        mock_response.json.return_value = {"id": 101, "title": "NetProbe"}
        mock_request.return_value = mock_response

        payload = {"title": "NetProbe", "body": "test", "userId": 1}
        result = netprobe_cli.send_rest_request("POST", "https://example.com/posts", json_body=payload)

        self.assertTrue(result["request_completed"])
        self.assertTrue(result["success"])
        self.assertEqual(result["status_code"], 201)
        mock_request.assert_called_once()

    @patch("netprobe_cli.requests.request")
    def test_send_rest_request_404_not_success(self, mock_request):
        mock_response = MagicMock()
        mock_response.status_code = 404
        mock_response.reason = "Not Found"
        mock_response.headers = {"Content-Type": "text/html"}
        mock_response.json.side_effect = ValueError("No JSON")
        mock_response.text = "<html>Not Found</html>"
        mock_request.return_value = mock_response

        result = netprobe_cli.send_rest_request("GET", "https://example.com/missing")

        self.assertTrue(result["request_completed"])
        self.assertFalse(result["success"])
        self.assertEqual(result["status_code"], 404)
        self.assertFalse(result["is_json"])

    @patch("netprobe_cli.requests.request")
    def test_send_rest_request_network_error(self, mock_request):
        mock_request.side_effect = requests.ConnectionError("Connection refused")

        result = netprobe_cli.send_rest_request("GET", "https://example.com/down")

        self.assertFalse(result["request_completed"])
        self.assertFalse(result["success"])
        self.assertIsNone(result["status_code"])
        self.assertIn("Connection refused", result["error"])

    def test_run_response_checks_all_pass(self):
        sample_result = {
            "request_completed": True,
            "success": True,
            "method": "GET",
            "url": "https://example.com",
            "status_code": 200,
            "reason": "OK",
            "elapsed_ms": 120.0,
            "headers": {"Content-Type": "application/json; charset=utf-8"},
            "body": {"ok": True},
            "is_json": True,
            "timestamp": "2026-12-27 05:30:00 PM PHT",
            "error": None,
        }
        checks = dict((name, ok) for name, ok, _ in netprobe_cli.run_response_checks(sample_result))
        self.assertTrue(all(checks.values()))

    def test_run_response_checks_fails_on_non_json(self):
        sample_result = {
            "request_completed": True,
            "success": True,
            "method": "GET",
            "url": "https://example.com",
            "status_code": 200,
            "reason": "OK",
            "elapsed_ms": 50.0,
            "headers": {"Content-Type": "text/html"},
            "body": "<html>OK</html>",
            "is_json": False,
            "timestamp": "2026-12-27 05:30:00 PM PHT",
            "error": None,
        }
        checks = dict((name, ok) for name, ok, _ in netprobe_cli.run_response_checks(sample_result))
        self.assertFalse(checks["test_valid_json_if_declared"])

    def test_format_ph_timestamp_is_12_hour_pht(self):
        utc_time = datetime(2026, 12, 27, 9, 30, 0, tzinfo=timezone.utc)
        formatted = netprobe_cli.format_ph_timestamp(utc_time)
        self.assertEqual(formatted, "2026-12-27 05:30:00 PM PHT")

    def test_export_result_creates_unique_files_with_pht(self):
        sample_result = {
            "request_completed": True,
            "success": True,
            "method": "GET",
            "url": "https://example.com",
            "status_code": 200,
            "reason": "OK",
            "elapsed_ms": 42.5,
            "headers": {"Content-Type": "application/json"},
            "body": {"ok": True},
            "is_json": True,
            "timestamp": "2026-12-27 05:30:00 PM PHT",
            "error": None,
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            file1 = netprobe_cli.export_result_to_file(sample_result, reports_dir=tmp_path)
            file2 = netprobe_cli.export_result_to_file(sample_result, reports_dir=tmp_path)

            self.assertTrue(file1.exists())
            self.assertTrue(file2.exists())
            self.assertNotEqual(file1, file2)
            self.assertIn("PHT", file1.name)
            self.assertIn("Timestamp (PHT)", file1.read_text(encoding="utf-8"))

    @patch.dict("os.environ", {"WEBEX_ACCESS_TOKEN": "", "WEBEX_ROOM_ID": ""}, clear=False)
    def test_send_webex_missing_env(self):
        ok, msg = netprobe_cli.send_webex_notification(
            {
                "request_completed": True,
                "success": True,
                "method": "GET",
                "url": "https://example.com",
                "status_code": 200,
                "reason": "OK",
                "elapsed_ms": 12.3,
                "headers": {"Content-Type": "application/json"},
                "is_json": True,
                "timestamp": "2026-12-27 05:30:00 PM PHT",
                "error": None,
            }
        )
        self.assertFalse(ok)
        self.assertIn("Missing", msg)

    @patch("netprobe_cli.requests.post")
    @patch.dict(
        "os.environ",
        {"WEBEX_ACCESS_TOKEN": "fake_token", "WEBEX_ROOM_ID": "fake_room"},
        clear=False,
    )
    def test_send_webex_with_attachment_and_unit_tests(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        sample_result = {
            "request_completed": True,
            "success": True,
            "method": "GET",
            "url": "https://example.com/posts/1",
            "status_code": 200,
            "reason": "OK",
            "elapsed_ms": 120.5,
            "headers": {"Content-Type": "application/json"},
            "body": {"id": 1},
            "is_json": True,
            "timestamp": "2026-12-27 05:30:00 PM PHT",
            "error": None,
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            report_path = netprobe_cli.export_result_to_file(sample_result, reports_dir=Path(tmpdir))
            ok, msg = netprobe_cli.send_webex_notification(sample_result, attachment_path=report_path)

            self.assertTrue(ok)
            self.assertIn(report_path.name, msg)

            _, kwargs = mock_post.call_args
            self.assertIn("files", kwargs)
            self.assertIn("data", kwargs)
            self.assertIn("NetProbe CLI — Results Summary", kwargs["data"]["markdown"])
            self.assertIn("4 passed, 0 failed", kwargs["data"]["markdown"])
            self.assertIn("test_request_succeeded", kwargs["data"]["markdown"])

    # --- New tests for schema-aware POST / PUT / PATCH workflow ---

    def test_infer_resource_fields_from_dict_and_list(self):
        dict_result = {
            "request_completed": True,
            "is_json": True,
            "body": {"id": 1, "title": "Hello", "userId": 1},
        }
        fields, sample = netprobe_cli.infer_resource_fields("https://example.com/posts/1", original_result=dict_result)
        self.assertEqual(fields, ["id", "title", "userId"])
        self.assertEqual(sample["id"], 1)

        list_result = {
            "request_completed": True,
            "is_json": True,
            "body": [{"id": 10, "name": "Item A"}, {"id": 11, "name": "Item B"}],
        }
        fields, sample = netprobe_cli.infer_resource_fields("https://example.com/items", original_result=list_result)
        self.assertEqual(fields, ["id", "name"])
        self.assertEqual(sample["id"], 10)

    def test_coerce_field_value_matches_types(self):
        self.assertIs(netprobe_cli.coerce_field_value("true", False), True)
        self.assertIs(netprobe_cli.coerce_field_value("no", True), False)
        self.assertEqual(netprobe_cli.coerce_field_value("42", 1), 42)
        self.assertAlmostEqual(netprobe_cli.coerce_field_value("3.14", 0.5), 3.14)
        self.assertEqual(netprobe_cli.coerce_field_value('{"a": 1}', {}), {"a": 1})
        self.assertEqual(netprobe_cli.coerce_field_value("hello", "world"), "hello")

    @patch("netprobe_cli.menu_select_with_confirmation", return_value=(1, "Proceed with this payload"))
    @patch("builtins.input", side_effect=["New Post", ""])
    def test_collect_structured_json_body_post_blank_is_null(self, _mock_input, _mock_menu):
        payload = netprobe_cli.collect_structured_json_body(
            method="POST",
            fields=["title", "body"],
            sample_data={"title": "Sample", "body": "Text"},
        )
        self.assertEqual(payload, {"title": "New Post", "body": None})

    @patch("netprobe_cli.menu_select_with_confirmation", return_value=(1, "Proceed with this payload"))
    @patch("builtins.input", side_effect=["", "Updated Title", "Updated Body"])
    def test_collect_structured_json_body_put_warns_on_blank(self, _mock_input, _mock_menu):
        payload = netprobe_cli.collect_structured_json_body(
            method="PUT",
            fields=["title", "body"],
            sample_data={"title": "Old Title", "body": "Old Body"},
        )
        self.assertEqual(payload, {"title": "Updated Title", "body": "Updated Body"})

    @patch("netprobe_cli.menu_select_with_confirmation", return_value=(1, "Proceed with this payload"))
    @patch("builtins.input", side_effect=["Patched Title", ""])
    def test_collect_structured_json_body_patch_skips_blank(self, _mock_input, _mock_menu):
        payload = netprobe_cli.collect_structured_json_body(
            method="PATCH",
            fields=["title", "body"],
            sample_data={"title": "Old Title", "body": "Old Body"},
        )
        self.assertEqual(payload, {"title": "Patched Title"})


if __name__ == "__main__":
    unittest.main()
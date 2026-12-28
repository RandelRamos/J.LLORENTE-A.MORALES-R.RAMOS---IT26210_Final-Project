import json
import os
import subprocess
import sys
import time
import unittest
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from dotenv import load_dotenv
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table

# Load environment variables from .env
load_dotenv()

console = Console()
REPORTS_DIR = Path("reports")
WEBEX_API_URL = "https://webexapis.com/v1/messages"
PH_TZ = timezone(timedelta(hours=8), name="PHT")

TEST_DESCRIPTIONS = {
    "test_send_rest_request_json_success": "Verifies GET returns 200 OK, parsed JSON, and PHT timestamp",
    "test_send_rest_request_post_with_json_body": "Verifies POST sends JSON payload and handles 201 Created",
    "test_send_rest_request_404_not_success": "Verifies HTTP 404 marks completed=True and success=False",
    "test_send_rest_request_network_error": "Verifies connection/timeout errors are caught cleanly",
    "test_run_response_checks_all_pass": "Verifies all 4 checks pass on a valid 2xx JSON response",
    "test_run_response_checks_fails_on_non_json": "Verifies non-JSON responses fail the JSON validation check",
    "test_format_ph_timestamp_is_12_hour_pht": "Verifies timestamps use 12-hour AM/PM Philippine Time",
    "test_export_result_creates_unique_files_with_pht": "Verifies exported .txt reports never overwrite and include PHT",
    "test_send_webex_missing_env": "Verifies missing Webex .env credentials return a clear error",
    "test_send_webex_with_attachment_and_unit_tests": "Verifies Webex sends Results Summary and .txt attachment",
    "test_infer_resource_fields_from_dict_and_list": "Verifies resource keys are detected from JSON object or list",
    "test_coerce_field_value_matches_types": "Verifies string inputs convert to bool, int, float, and JSON types",
    "test_collect_structured_json_body_post_blank_is_null": "Verifies POST sets blank inputs to null (None)",
    "test_collect_structured_json_body_put_warns_on_blank": "Verifies PUT warns and re-prompts when a field is left blank",
    "test_collect_structured_json_body_patch_skips_blank": "Verifies PATCH omits blank fields so existing values stay untouched",
}


def get_ph_time() -> datetime:
    """Returns the current date and time in Philippine Time (UTC+8)."""
    return datetime.now(PH_TZ)


def format_ph_timestamp(dt: Optional[datetime] = None) -> str:
    """Formats a datetime as 12-hour Philippine Time (UTC+8)."""
    target = dt.astimezone(PH_TZ) if dt is not None else get_ph_time()
    return target.strftime("%Y-%m-%d %I:%M:%S %p PHT")


def read_confirmation_key() -> str:
    """
    Waits for the user to press [Enter] or [Backspace].
    Returns 'enter' or 'backspace'.
    Works natively on Windows (msvcrt) and macOS/Linux (termios/tty),
    with a fallback for non-interactive terminals.
    """
    try:
        if os.name == "nt":
            import msvcrt

            while True:
                key = msvcrt.getch()
                if key in (b"\r", b"\n"):
                    return "enter"
                if key == b"\x08":
                    return "backspace"
        else:
            import termios
            import tty

            fd = sys.stdin.fileno()
            old_settings = termios.tcgetattr(fd)
            try:
                tty.setraw(fd)
                while True:
                    ch = sys.stdin.read(1)
                    if ch in ("\r", "\n"):
                        return "enter"
                    if ch in ("\x7f", "\x08"):
                        return "backspace"
            finally:
                termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
    except Exception:
        fallback = input("(Enter = continue, b + Enter = reselect): ").strip().lower()
        return "backspace" if fallback in ("b", "back", "backspace") else "enter"


def print_banner() -> None:
    """Displays the green bordered header panel."""
    banner_text = (
        "[bold white]NetProbe CLI - Interactive REST API Tester[/bold white]\n"
        "[dim]REST API Testing, File Export & Webex Notifications[/dim]"
    )
    console.print(
        Panel(
            banner_text,
            border_style="green",
            box=box.ROUNDED,
            padding=(0, 2),
            expand=False,
        )
    )
    console.print()


def menu_select_with_confirmation(
    title: str,
    options: List[str],
    allow_quit: bool = False,
) -> Optional[Tuple[int, str]]:
    """
    Displays a numbered menu, captures selection, and asks for
    [Enter] / [Backspace] confirmation before proceeding.
    Returns (index, label) or None if the user chooses to quit.
    """
    while True:
        console.print(f"[bold yellow]--- {title} ---[/bold yellow]")
        for idx, opt in enumerate(options, start=1):
            console.print(f"  • \\[[cyan]{idx}[/cyan]] {opt}")

        prompt_suffix = " or 'q' to quit" if allow_quit else ""
        choice = input(f"Enter option number (1-{len(options)}){prompt_suffix}: ").strip()

        if allow_quit and choice.lower() == "q":
            console.print("Exiting NetProbe CLI...")
            return None

        if not choice.isdigit() or not (1 <= int(choice) <= len(options)):
            console.print(f"[red]Invalid selection. Please enter a number between 1 and {len(options)}.[/red]\n")
            continue

        selected_idx = int(choice)
        selected_label = options[selected_idx - 1]

        console.print()
        console.print(f"Selected: {selected_label}")
        console.print("[yellow]Continue with selected option?[/yellow]")
        console.print("  • Press [Enter] to continue")
        console.print("  • Press [Backspace] to reselect")

        action = read_confirmation_key()
        console.print()
        if action == "enter":
            return selected_idx, selected_label


def text_input_with_confirmation(
    title: str,
    prompt_label: str,
    allow_empty: bool = False,
) -> str:
    """
    Prompts for text input and asks for [Enter] / [Backspace]
    confirmation before proceeding.
    """
    while True:
        console.print(f"[bold yellow]--- {title} ---[/bold yellow]")
        user_input = input(f"{prompt_label}: ").strip()

        if not user_input and not allow_empty:
            console.print("[red]Input cannot be empty. Please try again.[/red]\n")
            continue

        console.print()
        shown_value = user_input if user_input else "(empty)"
        console.print(f"Entered: {shown_value}")
        console.print("[yellow]Continue with entered text?[/yellow]")
        console.print("  • Press [Enter] to continue")
        console.print("  • Press [Backspace] to re-enter")

        action = read_confirmation_key()
        console.print()
        if action == "enter":
            return user_input


def post_webex_markdown(
    markdown_message: str,
    attachment_path: Optional[Path] = None,
) -> Tuple[bool, str]:
    """Helper to send any Markdown message (and optional .txt file) to Webex."""
    token = os.getenv("WEBEX_ACCESS_TOKEN", "").strip()
    room_id = os.getenv("WEBEX_ROOM_ID", "").strip()

    if not token or not room_id:
        return False, "Missing WEBEX_ACCESS_TOKEN or WEBEX_ROOM_ID in .env file."

    headers = {
        "Authorization": f"Bearer {token}",
    }

    try:
        if attachment_path and Path(attachment_path).exists():
            report_file = Path(attachment_path)
            with report_file.open("rb") as fh:
                resp = requests.post(
                    WEBEX_API_URL,
                    headers=headers,
                    data={
                        "roomId": room_id,
                        "markdown": markdown_message,
                    },
                    files={
                        "files": (report_file.name, fh, "text/plain"),
                    },
                    timeout=20,
                )
        else:
            headers["Content-Type"] = "application/json"
            payload = {
                "roomId": room_id,
                "markdown": markdown_message,
            }
            resp = requests.post(
                WEBEX_API_URL,
                headers=headers,
                json=payload,
                timeout=15,
            )

        if resp.status_code in (200, 201):
            if attachment_path and Path(attachment_path).exists():
                return True, f"Notification and report ({Path(attachment_path).name}) sent to Webex room successfully!"
            return True, "Notification sent to Webex room successfully!"
        return False, f"Webex API error ({resp.status_code}): {resp.text}"
    except requests.RequestException as exc:
        return False, f"Failed to reach Webex API: {exc}"


def send_rest_request(
    method: str,
    url: str,
    headers: Optional[Dict[str, str]] = None,
    json_body: Optional[Any] = None,
    timeout: int = 15,
) -> Dict[str, Any]:
    """Executes an HTTP request and returns a structured result dictionary."""
    start_time = time.perf_counter()
    try:
        response = requests.request(
            method=method.upper(),
            url=url,
            headers=headers or {},
            json=json_body,
            timeout=timeout,
        )
        elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)

        try:
            body_data = response.json()
            is_json = True
        except ValueError:
            body_data = response.text
            is_json = False

        is_2xx = 200 <= response.status_code < 300

        return {
            "request_completed": True,
            "success": is_2xx,
            "method": method.upper(),
            "url": url,
            "status_code": response.status_code,
            "reason": response.reason,
            "elapsed_ms": elapsed_ms,
            "headers": dict(response.headers),
            "body": body_data,
            "is_json": is_json,
            "timestamp": format_ph_timestamp(),
            "error": None if is_2xx else f"HTTP {response.status_code} {response.reason}",
        }
    except requests.RequestException as exc:
        elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return {
            "request_completed": False,
            "success": False,
            "method": method.upper(),
            "url": url,
            "status_code": None,
            "reason": "Request Error",
            "elapsed_ms": elapsed_ms,
            "headers": {},
            "body": None,
            "is_json": False,
            "timestamp": format_ph_timestamp(),
            "error": str(exc),
        }


def run_response_checks(result: Dict[str, Any]) -> List[Tuple[str, bool, str]]:
    """Evaluates the API response against standard validation checks."""
    checks: List[Tuple[str, bool, str]] = []

    # 1. Request succeeded (no connection/timeout error)
    req_ok = bool(result.get("request_completed", result["success"]))
    checks.append(
        ("test_request_succeeded", req_ok, "OK" if req_ok else str(result["error"]))
    )

    # 2. HTTP Status code is 2xx
    status = result["status_code"]
    status_ok = req_ok and status is not None and 200 <= status < 300
    status_detail = "OK" if status_ok else (f"Got {status}" if status is not None else "No status")
    checks.append(("test_status_code_2xx", status_ok, status_detail))

    # 3. Latency under 2000ms
    latency_ok = result["elapsed_ms"] < 2000
    latency_detail = "OK" if latency_ok else f"{result['elapsed_ms']} ms (>= 2000 ms)"
    checks.append(("test_latency_under_2000ms", latency_ok, latency_detail))

    # 4. Valid JSON if Content-Type declares JSON (FAIL if not JSON)
    content_type = ""
    for k, v in result.get("headers", {}).items():
        if k.lower() == "content-type":
            content_type = v.lower()
            break

    if not req_ok:
        json_ok = False
        json_detail = "No response received"
    elif "application/json" in content_type:
        json_ok = result["is_json"]
        json_detail = "OK" if json_ok else "Invalid JSON body"
    else:
        json_ok = False
        json_detail = f"Expected JSON, got {content_type.split(';')[0] or 'non-JSON'}"
    checks.append(("test_valid_json_if_declared", json_ok, json_detail))

    return checks


def format_body_panel(
    body_data: Any,
    is_json: bool,
    error_text: Optional[str] = None,
    border_style: str = "bright_blue",
    title: Optional[str] = None,
) -> Panel:
    """Builds a syntax-highlighted Panel matching the Parsed Response Body style."""
    if error_text is not None:
        renderable: Any = f"[red]{error_text}[/red]"
    elif is_json:
        formatted_json = json.dumps(body_data, indent=2)
        renderable = Syntax(
            formatted_json,
            "json",
            theme="monokai",
            line_numbers=True,
            word_wrap=True,
        )
    else:
        renderable = Syntax(
            str(body_data)[:2000],
            "text",
            theme="monokai",
            line_numbers=True,
            word_wrap=True,
        )

    return Panel(
        renderable,
        title=title,
        border_style=border_style,
        box=box.ROUNDED,
        padding=(0, 1),
    )


def infer_resource_fields(
    url: str,
    original_result: Optional[Dict[str, Any]] = None,
) -> Tuple[Optional[List[str]], Optional[Dict[str, Any]]]:
    """
    Fetches/inspects the target resource to determine its exact JSON keys.
    Returns (list_of_field_names, sample_dict) or (None, None) if unavailable.
    """
    source = original_result if original_result is not None else send_rest_request(method="GET", url=url)
    if not source.get("request_completed") or not source.get("is_json"):
        return None, None

    body = source.get("body")
    if isinstance(body, dict):
        return list(body.keys()), body
    if isinstance(body, list) and len(body) > 0 and isinstance(body[0], dict):
        return list(body[0].keys()), body[0]

    return None, None


def coerce_field_value(raw_value: str, sample_value: Any) -> Any:
    """Attempts to match the original field's type (int, float, bool, list, dict) when possible."""
    if isinstance(sample_value, bool):
        if raw_value.lower() in ("true", "1", "yes"):
            return True
        if raw_value.lower() in ("false", "0", "no"):
            return False
    elif isinstance(sample_value, int) and not isinstance(sample_value, bool):
        try:
            return int(raw_value)
        except ValueError:
            pass
    elif isinstance(sample_value, float):
        try:
            return float(raw_value)
        except ValueError:
            pass
    elif isinstance(sample_value, (dict, list)):
        try:
            return json.loads(raw_value)
        except json.JSONDecodeError:
            pass
    return raw_value


def collect_structured_json_body(
    method: str,
    fields: List[str],
    sample_data: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Prompts the user for each existing field in the resource, then asks for
    confirmation to proceed or edit any specific field before sending.
    - POST: blank input -> null (None)
    - PUT: blank input -> warning and re-prompt (full resource required)
    - PATCH: blank input -> omitted from payload (remains untouched)
    """
    def prompt_single_field(field: str) -> Tuple[bool, Any]:
        """Returns (should_include_in_payload, coerced_value)."""
        sample_val = sample_data.get(field)

        if method == "POST":
            raw = input(f"  {field}: ").strip()
            return True, (None if raw == "" else coerce_field_value(raw, sample_val))

        if method == "PUT":
            while True:
                raw = input(f"  {field} [current: {sample_val!r}]: ").strip()
                if raw == "":
                    console.print(
                        f"  [bold red]Warning:[/bold red] PUT requires all resource fields to be updated. "
                        f"Please enter a value for '[cyan]{field}[/cyan]'."
                    )
                    continue
                return True, coerce_field_value(raw, sample_val)

        # PATCH
        raw = input(f"  {field} [current: {sample_val!r}]: ").strip()
        if raw == "":
            return False, None
        return True, coerce_field_value(raw, sample_val)

    console.print(f"[bold yellow]-- Resource Fields Detected ({len(fields)} fields) --[/bold yellow]")
    console.print(f"  Fields: {', '.join(f'[cyan]{f}[/cyan]' for f in fields)}")
    if method == "POST":
        console.print("  [dim]Leave a field blank by pressing enter to set its value to null.[/dim]\n")
    elif method == "PUT":
        console.print("  [dim]All fields must be provided for PUT (full resource update).[/dim]\n")
    elif method == "PATCH":
        console.print("  [dim]Leave a field blank by pressing enter to keep its current value untouched.[/dim]\n")

    payload: Dict[str, Any] = {}

    for field in fields:
        include, value = prompt_single_field(field)
        if include:
            payload[field] = value

    # Review & Confirmation Loop (Proceed or Edit any field)
    while True:
        console.print()
        console.print("[bold yellow]-- Prepared JSON Request Body --[/bold yellow]")
        console.print(format_body_panel(payload, is_json=True, border_style="green"))
        console.print()

        confirm_choice = menu_select_with_confirmation(
            "Confirm JSON Request Body",
            [
                "Proceed with this payload",
                "Edit a field",
            ],
        )

        if confirm_choice and confirm_choice[0] == 1:
            return payload

        # Let the user choose which field to edit
        field_choice = menu_select_with_confirmation(
            "Select Field to Edit",
            fields,
        )
        if field_choice:
            _, selected_field = field_choice
            include, value = prompt_single_field(selected_field)
            if include:
                payload[selected_field] = value
            else:
                payload.pop(selected_field, None)


def display_result(
    result: Dict[str, Any],
    original_result: Optional[Dict[str, Any]] = None,
) -> None:
    """Renders the Response Summary (with status code legend), Parsed Body, Before/After, and Unit Test Evaluation."""
    req_completed = bool(result.get("request_completed", result["success"]))

    # --- Response Summary ---
    console.print("[bold yellow]-- Response Summary --[/bold yellow]")
    summary_table = Table(
        box=box.ROUNDED,
        show_header=False,
        expand=True,
        border_style="white",
    )
    summary_table.add_column("Field", width=18, no_wrap=True)
    summary_table.add_column("Value")

    summary_table.add_row(
        "Request",
        f"[bold yellow]{result['method']}[/bold yellow] {result['url']}",
    )

    if req_completed:
        status_color = "green" if 200 <= result["status_code"] < 300 else "red"
        summary_table.add_row(
            "Status",
            f"[bold {status_color}]{result['status_code']} {result['reason']}[/bold {status_color}]",
        )
        summary_table.add_row("Latency", f"{result['elapsed_ms']:.2f} ms")
        fmt_label = "JSON" if result["is_json"] else "TEXT"
        summary_table.add_row("Format", fmt_label)
    else:
        summary_table.add_row("Status", "[bold red]FAILED[/bold red]")
        summary_table.add_row("Latency", f"{result['elapsed_ms']:.2f} ms")
        summary_table.add_row("Format", "N/A")

    console.print(
        Panel(
            summary_table,
            border_style="cyan",
            box=box.ROUNDED,
            padding=(0, 1),
        )
    )

    # --- Status Code Legend (RFC 9110 Standard HTTP Status Codes) ---
    legend_text = (
        "[bold white]Status Code Legend:[/bold white]\n"
        "  [cyan]1xx[/cyan] Informational (100 Continue, 101 Switching Protocols)\n"
        "  [green]2xx[/green] Success (200 OK, 201 Created, 204 No Content)\n"
        "  [yellow]3xx[/yellow] Redirection (301 Moved Permanently, 302 Found, 304 Not Modified)\n"
        "  [red]4xx[/red] Client Error (400 Bad Request, 401 Unauthorized, 403 Forbidden, 404 Not Found)\n"
        "  [magenta]5xx[/magenta] Server Error (500 Internal Server Error, 502 Bad Gateway, 503 Service Unavailable)"
    )
    console.print(legend_text)

    # --- Parsed Response Body ---
    console.print()
    console.print("[bold yellow]-- Parsed Response Body --[/bold yellow]")
    console.print(
        format_body_panel(
            body_data=result["body"],
            is_json=result["is_json"],
            error_text=None if req_completed else str(result["error"]),
            border_style="bright_blue",
        )
    )

    # --- Before & After Comparison (for PUT, PATCH, DELETE) ---
    if original_result is not None and result["method"] in ("PUT", "PATCH", "DELETE"):
        console.print()
        console.print("[bold yellow]-- Before & After Comparison --[/bold yellow]")
        orig_completed = bool(original_result.get("request_completed", original_result["success"]))
        console.print(
            format_body_panel(
                body_data=original_result["body"],
                is_json=original_result["is_json"],
                error_text=None if orig_completed else str(original_result["error"]),
                border_style="yellow",
                title="[bold yellow]Before (Original Data)[/bold yellow]",
            )
        )
        console.print(
            format_body_panel(
                body_data=result["body"],
                is_json=result["is_json"],
                error_text=None if req_completed else str(result["error"]),
                border_style="green" if req_completed and result["success"] else "red",
                title=f"[bold green]After ({result['method']} Response)[/bold green]"
                if req_completed and result["success"]
                else f"[bold red]After ({result['method']} Failed)[/bold red]",
            )
        )

    # --- Unit Test Evaluation ---
    checks = run_response_checks(result)
    passed = sum(1 for _, ok, _ in checks if ok)
    failed = len(checks) - passed

    console.print(f"\n  [italic]Unit Test Evaluation ({passed} passed, {failed} failed)[/italic]\n")

    eval_table = Table(box=box.SIMPLE_HEAD, show_edge=False, pad_edge=False)
    eval_table.add_column("Test Check", style="cyan", min_width=28)
    eval_table.add_column("Status", justify="left", min_width=8)
    eval_table.add_column("Details", style="white")

    for name, ok, details in checks:
        status_badge = "[bold green]PASS[/bold green]" if ok else "[bold red]FAIL[/bold red]"
        eval_table.add_row(name, status_badge, details)

    console.print(eval_table)
    console.print()


def format_result_text(result: Dict[str, Any]) -> str:
    """Formats the result dictionary into a plain-text report using Philippine Time."""
    req_completed = bool(result.get("request_completed", result["success"]))
    ph_timestamp = result.get("timestamp") or format_ph_timestamp()
    if "PHT" not in ph_timestamp:
        ph_timestamp = f"{ph_timestamp} PHT"

    lines = [
        "=" * 60,
        "NetProbe CLI - REST API Test Report",
        "=" * 60,
        f"Timestamp (PHT) : {ph_timestamp}",
        f"Method          : {result['method']}",
        f"Endpoint URL    : {result['url']}",
    ]

    if req_completed:
        lines.extend(
            [
                f"Status          : {result['status_code']} {result['reason']}",
                f"Response Time   : {result['elapsed_ms']} ms",
                "-" * 60,
                "Response Headers:",
                json.dumps(result["headers"], indent=2),
                "-" * 60,
                "Response Body:",
                json.dumps(result["body"], indent=2) if result["is_json"] else str(result["body"]),
            ]
        )
    else:
        lines.extend(
            [
                "Status          : FAILED",
                f"Error           : {result['error']}",
                f"Elapsed Time    : {result['elapsed_ms']} ms",
            ]
        )

    lines.append("=" * 60)
    return "\n".join(lines)


def export_result_to_file(result: Dict[str, Any], reports_dir: Path = REPORTS_DIR) -> Path:
    """
    Exports the API test result to a new unique text file inside reports/
    stamped with Philippine Time (12-hour AM/PM). Never overwrites existing files.
    """
    reports_dir.mkdir(parents=True, exist_ok=True)
    timestamp_slug = get_ph_time().strftime("%Y%m%d_%I%M%S%p_PHT_%f")
    filename = f"netprobe_report_{result['method']}_{timestamp_slug}.txt"
    filepath = reports_dir / filename

    counter = 1
    while filepath.exists():
        filepath = reports_dir / f"netprobe_report_{result['method']}_{timestamp_slug}_{counter}.txt"
        counter += 1

    filepath.write_text(format_result_text(result), encoding="utf-8")
    return filepath


def send_webex_notification(
    result: Dict[str, Any],
    attachment_path: Optional[Path] = None,
) -> Tuple[bool, str]:
    """
    Sends an individual 'NetProbe CLI — Results Summary' Webex notification
    (with unit test pass/fail results) and optionally attaches the exported .txt report.
    """
    req_completed = bool(result.get("request_completed", result["success"]))
    status_text = (
        f"{result['status_code']} {result['reason']}"
        if req_completed
        else f"FAILED ({result['error']})"
    )

    checks = run_response_checks(result)
    passed = sum(1 for _, ok, _ in checks if ok)
    failed = len(checks) - passed
    check_lines = "\n".join(
        f"  - `{'PASS' if ok else 'FAIL'}` **{name}** — {details}"
        for name, ok, details in checks
    )

    markdown_message = (
        f"**NetProbe CLI — Results Summary**\n"
        f"- **Timestamp:** {result['timestamp']}\n"
        f"- **Method:** `{result['method']}`\n"
        f"- **Endpoint:** {result['url']}\n"
        f"- **Status:** {status_text}\n"
        f"- **Response Time:** {result['elapsed_ms']} ms\n"
        f"- **Unit Test Evaluation:** {passed} passed, {failed} failed\n"
        f"{check_lines}"
    )

    return post_webex_markdown(markdown_message, attachment_path=attachment_path)


def run_unit_tests_with_ui() -> None:
    """Runs test_netprobe.py, displays easy-to-read results, and sends an individual Webex alert."""
    console.print("[bold yellow]-- Running Unit Tests (test_netprobe.py) --[/bold yellow]")
    timestamp = format_ph_timestamp()

    class ReadableTestResult(unittest.TextTestResult):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self.outcomes: List[Tuple[str, str, str]] = []

        def _short_name(self, test: unittest.TestCase) -> str:
            return test.id().split(".")[-1]

        def addSuccess(self, test: unittest.TestCase) -> None:
            super().addSuccess(test)
            self.outcomes.append((self._short_name(test), "PASS", ""))

        def addFailure(self, test: unittest.TestCase, err: Any) -> None:
            super().addFailure(test, err)
            self.outcomes.append((self._short_name(test), "FAIL", str(err[1])))

        def addError(self, test: unittest.TestCase, err: Any) -> None:
            super().addError(test, err)
            self.outcomes.append((self._short_name(test), "ERROR", str(err[1])))

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=".", pattern="test_netprobe.py")

    stream = StringIO()
    start_time = time.perf_counter()
    runner = unittest.TextTestRunner(stream=stream, resultclass=ReadableTestResult, verbosity=0)
    test_result = runner.run(suite)
    elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)

    outcomes: List[Tuple[str, str, str]] = getattr(test_result, "outcomes", [])
    total = test_result.testsRun
    failed_count = len(test_result.failures) + len(test_result.errors)
    passed_count = total - failed_count

    results_table = Table(
        box=box.ROUNDED,
        show_header=True,
        header_style="bold white",
        expand=True,
    )
    results_table.add_column("Test Name", style="cyan", no_wrap=False)
    results_table.add_column("What It Checks", style="white")
    results_table.add_column("Result", justify="center", width=8)

    for name, status, detail in outcomes:
        desc = TEST_DESCRIPTIONS.get(name, "Unit test verification")
        if detail:
            desc = f"{desc} ({detail})"
        badge = "[bold green]PASS[/bold green]" if status == "PASS" else f"[bold red]{status}[/bold red]"
        results_table.add_row(name, desc, badge)

    overall_label = "[bold green]ALL TESTS PASSED[/bold green]" if failed_count == 0 else "[bold red]SOME TESTS FAILED[/bold red]"
    console.print(
        Panel(
            results_table,
            title=f"Unit Test Results — {passed_count}/{total} Passed ({elapsed_ms} ms)",
            subtitle=overall_label,
            border_style="green" if failed_count == 0 else "red",
            box=box.ROUNDED,
        )
    )
    console.print()

    # Send individual Webex notification: "NetProbe CLI — Unit Test Report"
    summary_lines = "\n".join(
        f"  - `{status}` **{name}** — {TEST_DESCRIPTIONS.get(name, 'Unit test verification')}"
        for name, status, _ in outcomes
    )
    webex_markdown = (
        f"**NetProbe CLI — Unit Test Report**\n"
        f"- **Timestamp:** {timestamp}\n"
        f"- **Overall Status:** {'PASSED' if failed_count == 0 else 'FAILED'}\n"
        f"- **Summary:** {passed_count} passed, {failed_count} failed (out of {total} tests)\n"
        f"- **Duration:** {elapsed_ms} ms\n"
        f"- **Details:**\n{summary_lines}"
    )

    ok, msg = post_webex_markdown(webex_markdown)
    color = "green" if ok else "red"
    console.print(f"[{color}]Webex: {msg}[/{color}]\n")


def install_requirements_with_ui() -> None:
    """Installs packages from requirements.txt, displays results, and sends an individual Webex alert."""
    console.print("[bold yellow]-- Installing Requirements (requirements.txt) --[/bold yellow]")
    req_file = Path("requirements.txt")
    timestamp = format_ph_timestamp()

    if not req_file.exists():
        console.print("[red]Error: requirements.txt not found in the current directory.[/red]\n")
        post_webex_markdown(
            f"**NetProbe CLI — Requirements Installation Report**\n"
            f"- **Timestamp:** {timestamp}\n"
            f"- **Status:** FAILED\n"
            f"- **Details:** `requirements.txt` was not found."
        )
        return

    packages = [
        line.strip()
        for line in req_file.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]

    start_time = time.perf_counter()
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r", str(req_file)],
            capture_output=True,
            text=True,
            check=False,
        )
        elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
        success = proc.returncode == 0
        output_text = (proc.stdout + "\n" + proc.stderr).strip()
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
        success = False
        output_text = str(exc)

    status_badge = "[bold green]SUCCESS[/bold green]" if success else "[bold red]FAILED[/bold red]"
    panel_body = (
        f"[bold white]Status:[/bold white] {status_badge}\n"
        f"[bold white]Packages:[/bold white] {', '.join(packages)}\n"
        f"[bold white]Duration:[/bold white] {elapsed_ms} ms\n\n"
        f"{output_text[:1500]}"
    )
    console.print(
        Panel(
            panel_body,
            title="Requirements Installation Output",
            border_style="green" if success else "red",
            box=box.ROUNDED,
        )
    )
    console.print()

    # Send individual Webex notification: "NetProbe CLI — Requirements Installation Report"
    pkg_list = ", ".join(f"`{p}`" for p in packages) if packages else "None"
    webex_markdown = (
        f"**NetProbe CLI — Requirements Installation Report**\n"
        f"- **Timestamp:** {timestamp}\n"
        f"- **Status:** {'SUCCESS' if success else 'FAILED'}\n"
        f"- **Packages:** {pkg_list}\n"
        f"- **Duration:** {elapsed_ms} ms"
    )
    ok, msg = post_webex_markdown(webex_markdown)
    color = "green" if ok else "red"
    console.print(f"[{color}]Webex: {msg}[/{color}]\n")


def run_netprobe_tester() -> None:
    """Interactive REST API testing loop."""
    while True:
        # 1. Select HTTP Method
        method_choice = menu_select_with_confirmation(
            "Select HTTP Method",
            ["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_quit=True,
        )
        if method_choice is None:
            break
        _, method = method_choice

        # 2. Enter API Endpoint URL (+ Pre-flight GET confirmation for PUT, PATCH, DELETE)
        original_result: Optional[Dict[str, Any]] = None
        while True:
            url = text_input_with_confirmation(
                "API Endpoint URL",
                "Enter API Endpoint URL",
            )

            if method in ("PUT", "PATCH", "DELETE"):
                console.print(f"Fetching current data from {url} before {method}...\n")
                original_result = send_rest_request(method="GET", url=url)
                orig_completed = bool(original_result.get("request_completed", original_result["success"]))

                console.print("[bold yellow]-- Current Data (Parsed Response Body) --[/bold yellow]")
                console.print(
                    format_body_panel(
                        body_data=original_result["body"],
                        is_json=original_result["is_json"],
                        error_text=None if orig_completed else str(original_result["error"]),
                        border_style="bright_blue",
                    )
                )
                console.print()
                console.print(f"[yellow]Is this the data you want to {method}?[/yellow]")
                console.print("  • Press [Enter] to continue")
                console.print("  • Press [Backspace] to re-enter URL")

                confirm_data = read_confirmation_key()
                console.print()
                if confirm_data == "enter":
                    break
            else:
                break

        # 3. Optional JSON Body for POST / PUT / PATCH (Schema-Aware)
        json_body = None
        if method in ("POST", "PUT", "PATCH"):
            body_choice = menu_select_with_confirmation(
                "Include JSON Request Body?",
                ["Yes - Enter JSON Payload", "No - Skip Payload"],
            )
            if body_choice and body_choice[0] == 1:
                fields, sample_data = infer_resource_fields(url, original_result=original_result)

                if fields and sample_data is not None:
                    # Show current data reference for PUT / PATCH
                    if original_result is not None and method in ("PUT", "PATCH"):
                        orig_completed = bool(original_result.get("request_completed", original_result["success"]))
                        console.print("[bold yellow]-- Original Data Reference --[/bold yellow]")
                        console.print(
                            format_body_panel(
                                body_data=original_result["body"],
                                is_json=original_result["is_json"],
                                error_text=None if orig_completed else str(original_result["error"]),
                                border_style="yellow",
                            )
                        )
                        console.print()

                    json_body = collect_structured_json_body(method, fields, sample_data)
                else:
                    # Fallback if resource schema cannot be inferred via GET
                    console.print(
                        "[yellow]Note: Could not detect resource fields via GET. "
                        "Falling back to manual JSON input.[/yellow]\n"
                    )
                    while True:
                        raw_body = text_input_with_confirmation(
                            "JSON Request Body",
                            "Enter valid JSON string",
                        )
                        try:
                            json_body = json.loads(raw_body)
                            break
                        except json.JSONDecodeError as err:
                            console.print(f"[red]Invalid JSON: {err}. Please try again.[/red]\n")

        # 4. Execute Request & Display Output
        console.print(f"Sending {method} request to {url}...\n")
        result = send_rest_request(method=method, url=url, json_body=json_body)
        display_result(result, original_result=original_result)

        # 5. Export Results to Text File
        saved_path: Optional[Path] = None
        export_choice = menu_select_with_confirmation(
            "Export Results to Text File?",
            ["Yes - Save to reports folder", "No - Skip Export"],
        )
        if export_choice and export_choice[0] == 1:
            saved_path = export_result_to_file(result)
            console.print(f"[green]Report saved to:[/green] [bold cyan]{saved_path}[/bold cyan]\n")

        # 6. Send Notification via Webex
        webex_choice = menu_select_with_confirmation(
            "Send Result to Webex Room?",
            ["Yes - Send Webex Notification", "No - Skip Webex"],
        )
        if webex_choice and webex_choice[0] == 1:
            ok, msg = send_webex_notification(result, attachment_path=saved_path)
            color = "green" if ok else "red"
            console.print(f"[{color}]{msg}[/{color}]\n")

        # 7. Run Another Test?
        again_choice = menu_select_with_confirmation(
            "Run Another API Test?",
            ["Yes - New Request", "No - Return to Main Menu"],
        )
        if again_choice and again_choice[0] == 2:
            break


def main() -> None:
    print_banner()

    while True:
        main_choice = menu_select_with_confirmation(
            "Main Menu",
            [
                "Start NetProbe CLI",
                "Run Unit Test on NetProbe CLI",
                "Install Requirements for NetProbe CLI",
            ],
            allow_quit=True,
        )
        if main_choice is None:
            console.print("Thank you for using NetProbe CLI!")
            break

        selection = main_choice[0]
        if selection == 1:
            run_netprobe_tester()
        elif selection == 2:
            run_unit_tests_with_ui()
        elif selection == 3:
            install_requirements_with_ui()


if __name__ == "__main__":
    main()
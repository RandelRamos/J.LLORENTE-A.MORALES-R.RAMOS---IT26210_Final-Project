# NetProbe CLI

An interactive Python command-line tool for testing REST API endpoints, evaluating responses with automated checks, exporting timestamped reports in **Philippine Time (`PHT`, UTC+8)**, and sending individual notifications to **Cisco Webex** spaces.

---

## Features

- **Interactive Main Menu** with `[Enter]` / `[Backspace]` confirmation prompts:
  1. **Start NetProbe CLI** — Send `GET`, `POST`, `PUT`, `PATCH`, and `DELETE` requests with schema-aware JSON payloads.
  2. **Run Unit Test on NetProbe CLI** — Execute the **15-test suite** in `test_netprobe.py` with a readable Rich table summary and automatic Webex alert.
  3. **Install Requirements for NetProbe CLI** — Install packages from `requirements.txt` directly from the CLI and send an installation report to Webex.
- **Schema-Aware `POST` / `PUT` / `PATCH` Workflow:**
  - Automatically inspects the resource's existing JSON fields via `GET` before prompting so no extra/invalid fields are created.
  - **`POST`:** Leave a field blank by pressing `Enter` to set its value to `null`.
  - **`PUT`:** Requires every resource field to be provided and displays a warning if any field is left blank.
  - **`PATCH`:** Leave a field blank by pressing `Enter` to keep its current value untouched.
  - **Review & Edit Loop:** After completing all fields, review the prepared JSON payload and choose either **Proceed with this payload** or **Edit a field** to fix any mistakes without re-entering everything.
- **Safe `PUT` / `PATCH` / `DELETE` Verification:**
  - Runs a pre-flight `GET` request after you enter the **API Endpoint URL** and displays the current data in a **Parsed Response Body** panel for confirmation before modifying or deleting it.
  - Displays the **Original Data Reference** again inside the JSON Request Body prompt for `PUT` and `PATCH`.
  - Renders a **Before & After Comparison** under the Parsed Response Body showing the original data alongside the updated response.
- **Rich Terminal Output:**
  - **Response Summary** displaying the HTTP method, URL, status code, latency (`ms`), and format (`JSON` / `TEXT`).
  - **RFC 9110 Status Code Legend** directly underneath the summary explaining `1xx`–`5xx` codes.
  - **Parsed Response Body** with line-numbered Monokai syntax highlighting.
  - **Unit Test Evaluation** checking request completion, `2xx` status, latency under `2000 ms`, and JSON validity.
- **Non-Overwriting `.txt` Report Exports** — Saves unique reports to `reports/` using 12-hour AM/PM **PHT** timestamps in both the filename and `Timestamp (PHT)` header.
- **Three Individual Webex Notifications** (sent via `POST https://webexapis.com/v1/messages`):
  - **NetProbe CLI — Results Summary** (includes unit test pass/fail breakdown and attaches the exported `.txt` report if saved)
  - **NetProbe CLI — Unit Test Report**
  - **NetProbe CLI — Requirements Installation Report**

---

## Project Structure

```text
netprobe-cli/
├── .env                  # Local Webex credentials (ignored by Git)
├── .env.example          # Environment variable template
├── .gitignore            # Ignores .env, __pycache__, reports/, *.pyc
├── README.md             # Project documentation
├── requirements.txt      # Python dependencies
├── netprobe_cli.py       # Main interactive CLI application
├── test_netprobe.py      # Automated unit tests (15 tests)
└── reports/              # Auto-created folder for exported .txt reports
```

---

## Requirements

- **Python 3.8+** (`python3`)
- Packages listed in `requirements.txt`:
  - `requests>=2.31.0`
  - `rich>=13.7.0`
  - `python-dotenv>=1.0.1`

---

## Setup & Installation

1. **Clone or open the repository** in VSCode:
   ```bash
   git clone [https://github.com/](https://github.com/)<your-username>/<your-repo>.git
   cd netprobe-cli
   ```

2. **Install dependencies** (directly via `pip`, or run Option `3` inside NetProbe CLI):
   ```bash
   python3 -m pip install -r requirements.txt
   ```

3. **Configure Webex credentials (`.env`):**
   Copy `.env.example` to `.env`:
   - **Windows (PowerShell):**
     ```powershell
     Copy-Item .env.example .env
     ```
   - **macOS / Linux:**
     ```bash
     cp .env.example .env
     ```
   Open `.env` and add your credentials from the [Webex Developer Portal](https://developer.webex.com/):
   ```env
   WEBEX_ACCESS_TOKEN=your_actual_token_here
   WEBEX_ROOM_ID=your_actual_room_id_here
   ```
   *(Never commit `.env` to GitHub—it is already excluded in `.gitignore`.)*

---

## How to Operate NetProbe CLI

Launch the application from the project root directory:

```bash
python3 netprobe_cli.py
```

### Navigation & Confirmation Controls
- Type the **option number** (or `q` to quit where prompted) and press **`Enter`**.
- After each selection or text entry, NetProbe CLI asks you to confirm:
  - Press **`Enter`** to confirm and continue.
  - Press **`Backspace`** to go back and reselect/re-enter.
  - *(In non-interactive IDE consoles without raw key support, press `Enter` to continue or type `b` + `Enter` to reselect.)*

### Main Menu Options

#### Option `1` — Start NetProbe CLI (REST API Testing)
1. **Select HTTP Method:** Choose `1` (`GET`), `2` (`POST`), `3` (`PUT`), `4` (`PATCH`), or `5` (`DELETE`). Type `q` to return to the Main Menu.
2. **Enter API Endpoint URL:** Paste the full target URL (e.g., `https://jsonplaceholder.typicode.com/posts/1`).
   - For **`PUT`**, **`PATCH`**, and **`DELETE`**, NetProbe CLI automatically performs a pre-flight `GET` request, shows the current data in a **Parsed Response Body** panel, and asks you to confirm (`Enter` to continue, `Backspace` to re-enter the URL).
3. **Optional JSON Body (`POST`, `PUT`, `PATCH` only):**
   - Choose `1` (`Yes - Enter JSON Payload`) to enter values for the resource's detected fields, or `2` (`No - Skip Payload`).
   - NetProbe CLI detects the exact JSON keys from the resource so no extra fields are added:
     - **`POST`:** Leave a field blank by pressing `Enter` to set its value to `null`.
     - **`PUT`:** Leaving any field blank triggers a warning and re-prompts until all fields have values.
     - **`PATCH`:** Leave a field blank by pressing `Enter` to keep its current value untouched.
   - After completing all fields, review the **Prepared JSON Request Body** and select **Proceed with this payload** or **Edit a field** to fix any mistakes.
   - *(If the endpoint's fields cannot be inferred via `GET`, it falls back to manual raw JSON input.)*
4. **Review the Results:**
   - **Response Summary:** Shows the request method/URL, HTTP status code, latency (`ms`), and response format (`JSON` or `TEXT`).
   - **Status Code Legend:** Quick RFC 9110 reference for `1xx`–`5xx` status codes directly below the summary.
   - **Parsed Response Body:** Syntax-highlighted JSON or text response.
   - **Before & After Comparison (`PUT`, `PATCH`, `DELETE`):** Shows the **Before (Original Data)** panel followed by the **After (`<METHOD>` Response)** panel.
   - **Unit Test Evaluation:** Shows `PASS` / `FAIL` for `test_request_succeeded`, `test_status_code_2xx`, `test_latency_under_2000ms`, and `test_valid_json_if_declared`.
5. **Export Results to Text File:** Choose `1` to save a unique, non-overwriting `.txt` report inside `reports/` stamped with 12-hour **PHT** time, or `2` to skip.
6. **Send Result to Webex Room:** Choose `1` to send **`NetProbe CLI — Results Summary`** (including the unit test breakdown and the exported `.txt` file attachment if you saved one) to your Webex room, or `2` to skip.
7. **Run Another API Test?:** Choose `1` to test another endpoint or `2` to return to the Main Menu.

#### Option `2` — Run Unit Test on NetProbe CLI
1. Automatically discovers and executes all **15 unit tests** in `test_netprobe.py`.
2. Displays a formatted table showing each test name, a plain-English description of what it checks, and its `PASS` / `FAIL` / `ERROR` status.
3. Automatically sends an individual **`NetProbe CLI — Unit Test Report`** notification to your configured Webex room, then returns to the Main Menu.

#### Option `3` — Install Requirements for NetProbe CLI
1. Reads `requirements.txt` and runs `python3 -m pip install -r requirements.txt` automatically.
2. Displays the installation status (`SUCCESS` / `FAILED`), package list, duration, and pip output.
3. Automatically sends an individual **`NetProbe CLI — Requirements Installation Report`** notification to your configured Webex room, then returns to the Main Menu.

### Exiting the Program
- From the **Main Menu**, enter **`q`** and press **`Enter`** to close NetProbe CLI.

---

### Quick Test Endpoints (`JSONPlaceholder`)
You can test all five HTTP methods using `https://jsonplaceholder.typicode.com/`:
- **GET:** `https://jsonplaceholder.typicode.com/posts/1`
- **POST:** `https://jsonplaceholder.typicode.com/posts` (fields detected from the first item in the list; blank fields become `null`)
- **PUT:** `https://jsonplaceholder.typicode.com/posts/1` (all detected fields required)
- **PATCH:** `https://jsonplaceholder.typicode.com/posts/1` (blank fields remain untouched)
- **DELETE:** `https://jsonplaceholder.typicode.com/posts/1`

---

## Running Unit Tests via Terminal (Optional)

You can also run the 15 unit tests directly without opening the menu:

```bash
python3 -m unittest test_netprobe.py -v
```

### What the Tests Cover (15 Tests)
1. `test_send_rest_request_json_success` — `GET` 200 OK JSON parsing and PHT timestamp
2. `test_send_rest_request_post_with_json_body` — `POST` JSON payload and `201 Created`
3. `test_send_rest_request_404_not_success` — `404 Not Found` handling
4. `test_send_rest_request_network_error` — Connection/timeout exception handling
5. `test_run_response_checks_all_pass` — All 4 checks passing on valid 2xx JSON
6. `test_run_response_checks_fails_on_non_json` — Non-JSON failure detection
7. `test_format_ph_timestamp_is_12_hour_pht` — 12-hour AM/PM `PHT` formatting
8. `test_export_result_creates_unique_files_with_pht` — Unique, non-overwriting `.txt` exports with `PHT`
9. `test_send_webex_missing_env` — Graceful error when `.env` credentials are missing
10. `test_send_webex_with_attachment_and_unit_tests` — Webex `Results Summary` Markdown + `.txt` attachment
11. `test_infer_resource_fields_from_dict_and_list` — Resource field detection from JSON object or list
12. `test_coerce_field_value_matches_types` — Smart type conversion (`bool`, `int`, `float`, JSON)
13. `test_collect_structured_json_body_post_blank_is_null` — `POST` blank fields set to `null`
14. `test_collect_structured_json_body_put_warns_on_blank` — `PUT` warning and re-prompt on blank field
15. `test_collect_structured_json_body_patch_skips_blank` — `PATCH` omits blank fields to keep existing values
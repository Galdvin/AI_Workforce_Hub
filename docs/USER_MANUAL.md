# User Manual – AI Workforce Hub

## 1. Signing In
1. Open the AI Workforce Hub URL (default `http://localhost:5173`).
2. Enter your assigned username and password (initial bootstrap administrator username is `admin`; password comes from `BOOTSTRAP_ADMIN_PASSWORD` or the initial setup output).
3. Change the default password immediately in **Administration → Users & Roles**.

## 2. Using the Data Cleaning & Validation Agent
1. Navigate to **Data Intelligence → Data Cleaning Agent**.
2. Drag and drop an Excel (`.xlsx`, `.xls`), `.csv`, `.tsv`, `.txt`, `.json`, or `.xml` dataset.
3. For Excel workbooks, pick the worksheet and check the columns to process.
4. Click **Run Data Profiling** to inspect completeness, detected types, null placeholders, languages, and anomalies.
5. Select **Hotel & OTA Travel** or **General Business**, toggle AI refinement if an AI provider is configured, and click **Run Cleaning Job**.
6. Inspect **Before / After & Quality** to review cell-level changes, quality scores, and download formula-injection-protected exports (`Cleaned_Data.xlsx`, `Rejected_Records.xlsx`, `Review_Required.xlsx`, `Duplicate_Records.xlsx`, `Data_Quality_Report.xlsx`, `Processing_Audit_Report.xlsx`).

## 3. Human Review Queue & Correction Dictionary
1. Go to **Data Intelligence → Review Queue**.
2. Approve, Reject, or Edit uncertain corrections.
3. Use **Apply to similar** and **Save to dictionary** to reuse approved mappings automatically on future datasets.
4. Critical validation failures cannot be bypassed by bulk approval.

## 4. Using the Scraper Monitoring Agent
1. Go to **Scraper Intelligence → Scraper Monitoring** and click **Register Scraper**.
2. Provide the scraper technology, approved executable/script path, output file path, expected minimum records, and log file path.
3. Enable **Auto-Clean** to automatically queue a Data Cleaning job when the scraper completes with valid output.
4. Use **Scraper Monitoring** to view live heartbeats, CPU/memory, sanitized logs, execution history, and trigger approved Start/Stop/Restart controls.
5. Go to **Incident Management** to inspect deduplicated incidents, deterministic error categories, AI Root Cause Analysis, and controlled recovery retries.

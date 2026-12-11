# Security Architecture & Controls – AI Workforce Hub

## 1. Authentication & Authorization (RBAC)
- Password hashing via PBKDF2-SHA256 / bcrypt (passlib/hashlib) with unique per-user salts.
- Short-lived JWT Access Tokens + revocable Refresh Tokens.
- 7 built-in roles: `Super Administrator`, `Administrator`, `Developer`, `Data Analyst`, `Operations User`, `Reviewer`, `Read-only User`.
- Granular permission enforcement via FastAPI dependencies on every protected route.

## 2. Credential & Secret Management
- Secrets are never hardcoded or committed to Git (`.env` excluded via `.gitignore`).
- API keys stored in the database (`AIProviderConfigurations`, `DataSourceConfigurations`, `NotificationConfigurations`) are encrypted at rest using Fernet symmetric encryption derived from `CREDENTIAL_ENCRYPTION_KEY`, and optionally backed by Windows Credential Manager (`keyring`) or environment vault.
- Masked secret representations (`sk-...xxxx`) are returned to the frontend; raw secrets are never exposed via API responses or logs.

## 3. Prompt Injection & Untrusted Data Defense
- All uploaded datasets, scraped HTML/text, logs, and AI responses are treated as untrusted data.
- System prompts strictly delimit untrusted content and instruct models never to follow instructions embedded inside records or logs.
- AI outputs must conform to strict Pydantic JSON schemas; invalid or unexpected responses are rejected.
- AI is strictly prohibited from executing OS commands, modifying source code, altering DB schemas, or bypassing authentication/CAPTCHA/access controls.

## 4. Application & Execution Security
- **SQL Injection**: Parameterized SQLAlchemy ORM queries and parameterized stored procedure calls only; configurable rules cannot execute raw SQL or Python (`eval`/`exec` prohibited).
- **Spreadsheet Formula Injection**: All exported Excel/CSV/TSV cells starting with `=`, `+`, `-`, `@`, `\t`, or `\r` are prefixed/escaped safely.
- **Path Traversal & File Upload**: Extension allowlists, max file size enforcement, canonical `Path.resolve()` containment checks within `storage/` or admin-allowlisted directories.
- **XXE Prevention**: `defusedxml` / safe XML parsing with external entity resolution disabled.
- **SSRF Prevention**: URL validation blocking private/loopback/link-local/metadata IP ranges (`169.254.169.254`, `127.0.0.0/8`, `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`) on user-configured REST/API connectors unless explicitly allowlisted by an administrator.
- **Command Injection**: Scraper processes launch via `subprocess.Popen(..., shell=False)` using allowlisted executable paths and pre-approved argument lists only.
- **Log Sanitization & Audit Trail**: Regex-based masking of Bearer tokens, API keys, passwords, and connection strings in logs and notifications; immutable `AuditLogs` table for all sensitive operations.

"""Deterministic Scraper Error Classifier with 38+ built-in patterns and admin custom regex support."""
from __future__ import annotations

import re
from typing import Any

BUILTIN_ERROR_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    ("captcha_detected", "Critical", re.compile(r"(captcha|recaptcha|hcaptcha|turnstile|verify you are human|bot check)", re.I)),
    ("http_401", "High", re.compile(r"(http\s*401|401\s+unauthorized|authentication required|invalid token)", re.I)),
    ("http_403", "High", re.compile(r"(http\s*403|403\s+forbidden|access denied|access restricted|cloudflare block)", re.I)),
    ("http_429", "Medium", re.compile(r"(http\s*429|429\s+too many requests|rate limit|retry-after)", re.I)),
    ("http_400", "Medium", re.compile(r"(http\s*400|400\s+bad request)", re.I)),
    ("http_404", "Medium", re.compile(r"(http\s*404|404\s+not found)", re.I)),
    ("http_500", "High", re.compile(r"(http\s*500|500\s+internal server error)", re.I)),
    ("http_502", "Medium", re.compile(r"(http\s*502|502\s+bad gateway)", re.I)),
    ("http_503", "Medium", re.compile(r"(http\s*503|503\s+service unavailable)", re.I)),
    ("http_504", "Medium", re.compile(r"(http\s*504|504\s+gateway timeout)", re.I)),
    ("connection_timeout", "Medium", re.compile(r"(connect(ion)?\s+timed?\s*out|ConnectTimeout)", re.I)),
    ("read_timeout", "Medium", re.compile(r"(read\s+timed?\s*out|ReadTimeout)", re.I)),
    ("dns_failure", "High", re.compile(r"(dns|name or service not known|getaddrinfo failed|nodename nor servname)", re.I)),
    ("network_failure", "High", re.compile(r"(connection reset|connection refused|network is unreachable|max retries exceeded)", re.I)),
    ("ssl_error", "High", re.compile(r"(sslerror|certificate verify failed|ssl handshake|tlsv1)", re.I)),
    ("invalid_json", "Medium", re.compile(r"(jsondecodeerror|invalid json|expecting value: line)", re.I)),
    ("xml_parse_error", "Medium", re.compile(r"(xmlsyntaxerror|parseerror|malformed xml)", re.I)),
    ("html_parse_error", "Medium", re.compile(r"(html parse error|malformed html)", re.I)),
    ("xpath_failure", "High", re.compile(r"(xpath.*(not found|invalid|failed)|invalidselector)", re.I)),
    ("css_selector_failure", "High", re.compile(r"(css selector.*(not found|failed)|queryselector.*null)", re.I)),
    ("element_not_found", "High", re.compile(r"(nosuchelementexception|element not found|waiting for selector.*failed)", re.I)),
    ("browser_crash", "High", re.compile(r"(browser crashed|tab crashed|target page, context or browser has been closed)", re.I)),
    ("driver_error", "High", re.compile(r"(webdriverexception|chromedriver|geckodriver|playwright.*executable doesn't exist)", re.I)),
    ("session_expired", "High", re.compile(r"(session expired|session timeout|login required|redirected to login)", re.I)),
    ("authentication_failure", "High", re.compile(r"(authentication failed|invalid credentials|login failed)", re.I)),
    ("db_connection_failure", "Critical", re.compile(r"(operationalerror|pyodbc\.error|login failed for user|could not open a connection to sql server)", re.I)),
    ("sql_timeout", "High", re.compile(r"(sql.*timeout|query timeout expired|lock request time out)", re.I)),
    ("file_access_denied", "High", re.compile(r"(permissionerror|access is denied|eperm|eacces)", re.I)),
    ("missing_input_file", "High", re.compile(r"(input file.*not found|filenotfounderror.*input)", re.I)),
    ("missing_output_file", "High", re.compile(r"(output file.*(missing|not found)|no output generated)", re.I)),
    ("empty_output_file", "High", re.compile(r"(empty output|0 bytes|file is empty)", re.I)),
    ("zero_records", "High", re.compile(r"(zero records|0 records extracted|extracted 0 rows)", re.I)),
    ("low_record_count", "Medium", re.compile(r"(low record count|below minimum expected records)", re.I)),
    ("duplicate_records", "Medium", re.compile(r"(duplicate records detected|primary key violation)", re.I)),
    ("unexpected_data_format", "Medium", re.compile(r"(unexpected data format|schema mismatch|missing mandatory column)", re.I)),
    ("out_of_memory", "Critical", re.compile(r"(memoryerror|out of memory|cannot allocate memory|oom)", re.I)),
    ("disk_space_issue", "Critical", re.compile(r"(no space left on device|disk full|insufficient disk space)", re.I)),
    ("unexpected_termination", "High", re.compile(r"(sigkill|sigsegv|terminated unexpectedly|non-zero exit code)", re.I)),
]


def classify_error_text(
    text: str,
    custom_patterns: list[dict[str, Any]] | None = None,
) -> tuple[str, str]:
    """Return (error_category, severity) from logs/errors using deterministic bounded regex matching."""
    bounded = text[:8000]
    if custom_patterns:
        for cp in custom_patterns:
            pat = str(cp.get("pattern", ""))[:300]
            if not pat:
                continue
            try:
                if re.search(pat, bounded, re.I):
                    return str(cp.get("category", "custom_error")), str(cp.get("severity", "Medium"))
            except re.error:
                continue

    for category, severity, compiled in BUILTIN_ERROR_PATTERNS:
        if compiled.search(bounded):
            return category, severity

    if re.search(r"\b(error|exception|traceback|fatal|failed)\b", bounded, re.I):
        return "unclassified_error", "Medium"
    return "unknown", "Low"

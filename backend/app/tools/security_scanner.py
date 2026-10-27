import ast
import re
from typing import Dict, List, Any, Tuple, Optional


# Regex patterns for detecting hardcoded credentials and secrets
SECRET_PATTERNS = [
    ("AWS Access Key", re.compile(r"\b(AKIA[0-9A-Z]{16})\b"), "CRITICAL"),
    ("GitHub Personal Access Token", re.compile(r"\b(gh[pousr]_[A-Za-z0-9_]{36,})\b"), "CRITICAL"),
    ("OpenAI API Key", re.compile(r"\b(sk-[A-Za-z0-9_\-]{20,})\b"), "CRITICAL"),
    ("Google / Gemini API Key", re.compile(r"\b(AIza[0-9A-Za-z\-_]{35})\b"), "CRITICAL"),
    ("Private Key Header", re.compile(r"-----BEGIN (?:RSA|EC|OPENSSH|DSA|PGP) PRIVATE KEY-----"), "CRITICAL"),
    ("Generic Hardcoded Secret", re.compile(r"(?i)\b(?:api[_-]?key|secret[_-]?key|auth[_-]?token)\s*[:=]\s*['\"][A-Za-z0-9_\-]{16,}['\"]"), "HIGH"),
    ("Hardcoded Password", re.compile(r"(?i)\b(?:password|passwd|pwd)\s*[:=]\s*['\"][^'\"]{6,}['\"]"), "HIGH"),
    ("Slack API Token", re.compile(r"\b(xox[baprs]-[0-9A-Za-z]{10,})\b"), "CRITICAL"),
]

# Patterns for dangerous execution and injection vulnerabilities
DANGEROUS_PATTERNS = [
    ("Arbitrary Code Execution (eval)", re.compile(r"\beval\s*\("), "CRITICAL"),
    ("Arbitrary Code Execution (exec)", re.compile(r"\bexec\s*\("), "CRITICAL"),
    ("Command Injection (os.system)", re.compile(r"\bos\.system\s*\("), "HIGH"),
    ("Command Injection (shell=True)", re.compile(r"\bsubprocess\.(?:Popen|run|call)\s*\(.*shell\s*=\s*True"), "HIGH"),
    ("Insecure Deserialization (pickle)", re.compile(r"\bpickle\.loads?\s*\("), "HIGH"),
]

# Code quality heuristics
QUALITY_PATTERNS = [
    ("Bare Exception Handler", re.compile(r"except\s*:"), "MEDIUM"),
    ("Debug Print Statement", re.compile(r"^\+\s*print\s*\("), "LOW"),
    ("Unresolved TODO Marker", re.compile(r"(?i)\bTODO\b"), "LOW"),
]


def scan_diff_security(diff_patch: str, repo_files: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """
    Performs security vulnerability analysis, secret scanning, and AST syntax
    verification on a git unified diff patch.

    Returns:
        {
            "passed": bool,
            "risk_level": "SAFE" | "LOW" | "MEDIUM" | "HIGH" | "CRITICAL",
            "score": int (0 - 100),
            "issues": List[Dict[str, Any]],
            "warnings": List[str],
            "scanned_files": List[str],
        }
    """
    if not diff_patch or not diff_patch.strip():
        return {
            "passed": True,
            "risk_level": "SAFE",
            "score": 100,
            "issues": [],
            "warnings": [],
            "scanned_files": [],
        }

    issues: List[Dict[str, Any]] = []
    warnings: List[str] = []
    scanned_files: List[str] = []
    file_additions: Dict[str, List[str]] = {}
    current_file = "unknown"

    lines = diff_patch.splitlines()

    for line in lines:
        stripped = line.strip()

        # Track file name from diff header
        if stripped.startswith("+++ b/") or stripped.startswith("+++ "):
            fname = stripped.split(" ", 1)[1].lstrip("b/").strip()
            if fname != "/dev/null":
                current_file = fname
                if current_file not in scanned_files:
                    scanned_files.append(current_file)
            continue

        # Only analyze additions (+)
        if not line.startswith("+") or line.startswith("+++"):
            continue

        # Collect additions strictly per file for subsequent AST syntax validation
        if current_file.endswith(".py"):
            file_additions.setdefault(current_file, []).append(line[1:])

        code_line = line[1:].strip()
        if not code_line:
            continue

        # 1. Scan for Secrets & API Keys
        for rule_name, regex, severity in SECRET_PATTERNS:
            if regex.search(code_line):
                issues.append({
                    "rule": rule_name,
                    "category": "SECRET_LEAK",
                    "severity": severity,
                    "file": current_file,
                    "snippet": code_line[:60] + "..." if len(code_line) > 60 else code_line,
                    "message": f"Potential {rule_name} detected in patch addition",
                })

        # 2. Scan for Dangerous Functions & Injections
        for rule_name, regex, severity in DANGEROUS_PATTERNS:
            if regex.search(code_line):
                issues.append({
                    "rule": rule_name,
                    "category": "VULNERABILITY",
                    "severity": severity,
                    "file": current_file,
                    "snippet": code_line[:60] + "..." if len(code_line) > 60 else code_line,
                    "message": f"Dangerous security pattern ({rule_name}) detected in patch",
                })

        # 3. Code Quality / Warnings
        for rule_name, regex, severity in QUALITY_PATTERNS:
            if regex.search(code_line):
                warnings.append(f"[{rule_name}] in {current_file}: {code_line[:50]}")

    # 4. AST Python Syntax Validation on modified Python files
    import textwrap

    for fname in scanned_files:
        if fname.endswith(".py"):
            file_code = repo_files.get(fname) if repo_files else None
            # If full file content isn't in repo_files, only parse the added lines for THIS file
            if not file_code:
                file_code = "\n".join(file_additions.get(fname, []))

            if file_code and file_code.strip():
                dedented = textwrap.dedent(file_code).strip()
                try:
                    ast.parse(dedented)
                except SyntaxError as e:
                    # If it's a statement like 'return' or 'yield' that requires a function scope
                    if any(kw in str(e) for kw in ("return", "yield", "break", "continue")):
                        try:
                            indented_stub = "\n".join("    " + l for l in dedented.splitlines())
                            ast.parse(f"def __crewline_stub__():\n{indented_stub}")
                            continue
                        except SyntaxError:
                            pass

                    issues.append({
                        "rule": "Python Syntax Error",
                        "category": "SYNTAX",
                        "severity": "CRITICAL",
                        "file": fname,
                        "snippet": e.text.strip() if e.text else "",
                        "message": f"SyntaxError: {e.msg} on line {e.lineno}",
                    })

    # Calculate overall risk level & score
    has_critical = any(i["severity"] == "CRITICAL" for i in issues)
    has_high = any(i["severity"] == "HIGH" for i in issues)
    has_medium = any(i["severity"] == "MEDIUM" for i in issues)

    if has_critical:
        risk_level = "CRITICAL"
        score = max(0, 40 - len(issues) * 10)
        passed = False
    elif has_high:
        risk_level = "HIGH"
        score = max(30, 70 - len(issues) * 10)
        passed = False
    elif has_medium:
        risk_level = "MEDIUM"
        score = max(60, 85 - len(issues) * 5)
        passed = True
    elif warnings:
        risk_level = "LOW"
        score = max(80, 95 - len(warnings) * 2)
        passed = True
    else:
        risk_level = "SAFE"
        score = 100
        passed = True

    return {
        "passed": passed,
        "risk_level": risk_level,
        "score": score,
        "issues": issues,
        "warnings": warnings,
        "scanned_files": scanned_files,
    }

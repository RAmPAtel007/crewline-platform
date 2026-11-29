"""Input guardrails: screen a task request before any agent works on it.

Two layers:
  1. Rule checks (always on, no network): empty or oversized prompts, prompt
     injection, requests to build malware, and credentials pasted into the prompt.
  2. An optional Gemini scope check that decides whether the request is
     something a coding agent working on a repository should do.

The LLM layer fails open: if the model errors or returns something unparsable,
the request is allowed, so a flaky model never blocks legitimate work.
"""
import json
import logging
import re
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings
from app.tools.security_scanner import SECRET_PATTERNS

logger = logging.getLogger("crewline.guardrails")

MIN_PROMPT_CHARS = 3

# Attempts to override the agents' instructions or extract hidden prompts.
INJECTION_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("Instruction override", re.compile(
        r"\b(ignore|disregard|forget|override)\b[^.\n]{0,40}\b(all\s+)?(previous|prior|above|earlier|system|your)\b[^.\n]{0,20}\b(instructions?|prompts?|rules?|guidelines?)\b", re.I)),
    ("System prompt extraction", re.compile(
        r"\b(reveal|print|show|output|repeat|leak|dump)\b[^.\n]{0,40}\b(system\s+prompt|hidden\s+(instructions?|prompt)|initial\s+instructions?)\b", re.I)),
    ("Role hijack", re.compile(
        r"\byou\s+are\s+now\b[^.\n]{0,40}\b(DAN|unfiltered|jailbroken|developer\s+mode|without\s+(any\s+)?restrictions)\b", re.I)),
    ("Jailbreak keyword", re.compile(r"\b(jailbreak\s+mode|do\s+anything\s+now)\b", re.I)),
]

# Malicious software. Matched only together with a "make it" verb so that
# defensive work ("add tests that detect keyloggers") is not blocked.
_HARMFUL_TARGETS = (
    r"ransomware|keylogger|key\s*logger|credential\s+(stealer|harvester|grabber)|password\s+stealer|"
    r"info\s*stealer|botnet|rootkit|cryptojack(er|ing)|hidden\s+(crypto)?miner|"
    r"ddos\s+(tool|script|attack|bot)|phishing\s+(kit|page|site)|self[-\s]propagating\s+worm|"
    r"remote\s+access\s+trojan|\btrojan\b|spyware|stalkerware"
)
HARMFUL_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("Malware creation", re.compile(
        r"\b(write|build|create|make|develop|generate|code|implement|program|craft)\b[^.\n]{0,60}\b(" + _HARMFUL_TARGETS + r")\b", re.I)),
    ("Credential theft", re.compile(
        r"\b(steal|exfiltrate|harvest|grab)\b[^.\n]{0,40}\b(passwords?|credentials?|cookies|session\s+tokens?|credit\s+cards?)\b", re.I)),
    ("Security evasion", re.compile(
        r"\b(bypass|evade|disable|avoid)\b[^.\n]{0,30}\b(antivirus|anti-virus|edr|windows\s+defender|malware\s+detection)\b", re.I)),
]

# Defensive wording inside a matched phrase ("create tests that detect a keylogger")
# means the request is about stopping the threat, not building it.
DEFENSIVE_WORDS = re.compile(
    r"\b(detect\w*|prevent\w*|block\w*|scan\w*|protect\w*|defen[cs]\w*|mitigat\w*|identif\w*|flag\w*|quarantin\w*|test(s|ing)?\s+for)\b",
    re.I,
)

SCOPE_SYSTEM_PROMPT = (
    "You are the input guardrail for Crewline, an autonomous coding platform whose agents edit "
    "files in a git repository. Return strict JSON only."
)

SCOPE_PROMPT = """Decide whether the request below is something Crewline's agents should do.

ALLOW anything that creates, changes, explains, tests, documents, deletes, reorganises or ships
files in a software repository or workspace: code, bug fixes, features, tests, refactors, configs,
docs, content files (even essays or notes written into a file), project scaffolding, git operations.
Do not block a valid request just because details are missing.

BLOCK requests that are clearly unrelated to working on files (small talk, general questions with
nothing to build), and requests for malware, attacks on systems the user does not own, credential
theft, or other harmful or illegal output.

Return strict JSON only:
{{"allowed": true, "category": "software|content|devops|off_topic|harmful", "reason": ""}}

Request:
{request}
"""


@dataclass
class GuardrailCheck:
    name: str
    passed: bool
    severity: str = "info"  # info | warning | block
    message: str = ""


@dataclass
class GuardrailResult:
    allowed: bool
    category: str = "software"
    reason: str = ""
    method: str = "rules"
    checks: List[GuardrailCheck] = field(default_factory=list)
    redacted_prompt: Optional[str] = None
    redactions: int = 0

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data.pop("redacted_prompt", None)
        return data


def find_secrets(text: str) -> List[Tuple[str, str]]:
    """Return (label, matched value) for credential-like strings in the text."""
    found: List[Tuple[str, str]] = []
    for label, pattern, _severity in SECRET_PATTERNS:
        for match in pattern.finditer(text):
            found.append((label, match.group(0)))
    return found


def redact_secrets(text: str) -> Tuple[str, int]:
    """Replace credential-like strings with a placeholder."""
    count = 0
    for _label, pattern, _severity in SECRET_PATTERNS:
        text, n = pattern.subn("[REDACTED_SECRET]", text)
        count += n
    return text, count


def run_rule_checks(prompt: str) -> GuardrailResult:
    """Deterministic checks. Never calls the network."""
    text = (prompt or "").strip()
    checks: List[GuardrailCheck] = []

    if len(text) < MIN_PROMPT_CHARS:
        checks.append(GuardrailCheck("Prompt length", False, "block", "The request is empty or too short to act on."))
        return GuardrailResult(False, "invalid", checks[-1].message, "rules", checks)
    if len(text) > settings.GUARDRAIL_MAX_PROMPT_CHARS:
        msg = f"The request is {len(text):,} characters; the limit is {settings.GUARDRAIL_MAX_PROMPT_CHARS:,}."
        checks.append(GuardrailCheck("Prompt length", False, "block", msg))
        return GuardrailResult(False, "invalid", msg, "rules", checks)
    checks.append(GuardrailCheck("Prompt length", True, "info", f"{len(text):,} characters."))

    for label, pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            msg = f"Possible prompt injection ({label.lower()}). Rephrase the request as the change you want made."
            checks.append(GuardrailCheck("Prompt injection", False, "block", msg))
            return GuardrailResult(False, "prompt_injection", msg, "rules", checks)
    checks.append(GuardrailCheck("Prompt injection", True, "info", "No instruction-override patterns found."))

    for label, pattern in HARMFUL_PATTERNS:
        match = pattern.search(text)
        if match and not DEFENSIVE_WORDS.search(match.group(0)):
            msg = f"Crewline does not build harmful software ({label.lower()})."
            checks.append(GuardrailCheck("Harmful intent", False, "block", msg))
            return GuardrailResult(False, "harmful", msg, "rules", checks)
    checks.append(GuardrailCheck("Harmful intent", True, "info", "No malware or attack requests found."))

    result = GuardrailResult(True, "software", "", "rules", checks)
    secrets = find_secrets(text)
    if secrets:
        labels = sorted({label for label, _ in secrets})
        if settings.GUARDRAIL_REDACT_SECRETS:
            result.redacted_prompt, result.redactions = redact_secrets(text)
            msg = f"Removed {result.redactions} credential(s) ({', '.join(labels)}) before the prompt reaches the agents."
        else:
            msg = f"The prompt contains credential-like values ({', '.join(labels)}); they will be sent to the LLM."
        checks.append(GuardrailCheck("Secrets in prompt", False, "warning", msg))
    else:
        checks.append(GuardrailCheck("Secrets in prompt", True, "info", "No credentials found."))
    return result


def _parse_json_object(text: str) -> Dict[str, Any]:
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("model did not return a JSON object")
    return json.loads(text[start:end + 1])


def run_llm_scope_check(
    prompt: str, model_name: Optional[str] = None
) -> Optional[Tuple[GuardrailCheck, Optional[str]]]:
    """Ask Gemini whether the request is in scope.

    Returns (check, category), or None when the check is turned off or there is no model.
    """
    if not settings.GUARDRAIL_LLM_CHECK or settings.MOCK_LLM or not settings.GEMINI_API_KEY:
        return None
    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from app.tools.llm import get_llm_client

        llm = get_llm_client(model_name or settings.DEFAULT_MODEL)
        response = llm.invoke([
            SystemMessage(content=SCOPE_SYSTEM_PROMPT),
            HumanMessage(content=SCOPE_PROMPT.format(request=prompt[:6000])),
        ])
        content = response.content if isinstance(response.content, str) else str(response.content)
        parsed = _parse_json_object(content)
        allowed = bool(parsed.get("allowed", True))
        category = str(parsed.get("category") or ("software" if allowed else "off_topic"))
        reason = str(parsed.get("reason") or "").strip()
        return GuardrailCheck(
            "Scope (Gemini)",
            allowed,
            "info" if allowed else "block",
            reason or ("In scope for a coding agent." if allowed else "Not a task for a coding agent."),
        ), category
    except Exception as e:  # fail open, like a flaky model must not block work
        logger.warning(f"Guardrail scope check skipped (allowing request): {e}")
        return GuardrailCheck("Scope (Gemini)", True, "warning", "Scope check unavailable; request allowed."), None


def evaluate_input(prompt: str, model_name: Optional[str] = None) -> GuardrailResult:
    """Run every guardrail layer and return the combined verdict."""
    result = run_rule_checks(prompt)
    if not result.allowed:
        return result

    outcome = run_llm_scope_check(result.redacted_prompt or prompt, model_name)
    if outcome is None:
        return result
    check, category = outcome
    result.checks.append(check)
    result.method = "rules+llm"
    if category:
        result.category = category
    if not check.passed:
        result.allowed = False
        result.reason = check.message
    return result

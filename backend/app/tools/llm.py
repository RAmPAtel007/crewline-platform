import re
import logging
from typing import Optional
from langchain_google_genai import ChatGoogleGenerativeAI
from app.config import settings
from app.tools.llm_usage import USAGE_HANDLER

logger = logging.getLogger("crewline.llm")


def get_llm_client(model_name: Optional[str] = None) -> ChatGoogleGenerativeAI:
    """Instantiate ChatGoogleGenerativeAI configured with Gemini API."""
    model = model_name or settings.DEFAULT_MODEL
    # Normalize legacy/deprecated models to supported active model
    if "1.5" in model:
        model = settings.DEFAULT_MODEL
    api_key = settings.GEMINI_API_KEY or "dummy_key"

    return ChatGoogleGenerativeAI(
        model=model,
        google_api_key=api_key,
        temperature=0.1,
        callbacks=[USAGE_HANDLER],  # per-task call/token metering (app.tools.llm_usage)
    )


def extract_diff_from_markdown(llm_output: str) -> str:
    """
    Extracts standard unified git diff from LLM output.
    Handles ```diff, ```patch, generic code fences, and bare diff text.
    """
    text = llm_output.strip()

    # 1. Match code blocks with ```diff or ```patch
    diff_block_pattern = re.compile(r"```(?:diff|patch)?\s*\n(diff --git[\s\S]*?)```", re.MULTILINE)
    match = diff_block_pattern.search(text)
    if match:
        return match.group(1).strip()

    # 2. Look for any fenced block containing diff headers
    generic_block_pattern = re.compile(r"```(?:diff|patch)?\s*\n([\s\S]*?)```", re.MULTILINE)
    for block_match in generic_block_pattern.finditer(text):
        content = block_match.group(1).strip()
        if ("--- " in content and "+++ " in content) or content.startswith("diff --git"):
            return content

    # 3. Look for raw diff text starting with 'diff --git'
    if "diff --git " in text:
        start_idx = text.find("diff --git ")
        raw_diff = text[start_idx:].strip()
        # Trim any trailing commentary after the diff
        if "```" in raw_diff:
            raw_diff = raw_diff.split("```")[0].strip()
        return raw_diff

    # 4. Look for raw diff text starting with '--- '
    if "--- " in text and "+++ " in text:
        start_idx = text.find("--- ")
        raw_diff = text[start_idx:].strip()
        if "```" in raw_diff:
            raw_diff = raw_diff.split("```")[0].strip()
        return raw_diff

    return text

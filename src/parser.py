import json
import logging
import re
from pathlib import Path
from typing import Generator, Dict, Any, List, Optional

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)


def find_jsonl_files() -> List[Path]:
    """Find all JSONL files in ~/.claude/projects/"""
    base_path = Path.home() / ".claude" / "projects"
    if not base_path.exists():
        return []
    return list(base_path.glob("*/*.jsonl"))


def parse_jsonl_file(path: Path) -> Generator[Dict[str, Any], None, None]:
    """Generator yielding parsed JSONL entries"""
    try:
        with open(path, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except json.JSONDecodeError as e:
                    logger.warning(f"Skipping invalid JSON at {path}:{line_num}: {e}")
    except Exception as e:
        logger.error(f"Error reading file {path}: {e}")


def extract_code_blocks(text: str) -> List[Dict[str, str]]:
    """Extract code blocks from markdown text"""
    if not text:
        return []

    pattern = r'```(\w+)?\n(.*?)```'
    matches = re.findall(pattern, text, re.DOTALL)

    return [
        {"language": lang.strip() if lang else "unknown", "code": code.strip()}
        for lang, code in matches
    ]


def detect_language(code: str) -> str:
    """Heuristic language detection"""
    code_lower = code.lower()

    # Python indicators
    if re.search(r'\bdef\s+\w+\s*\(|import\s+\w+|from\s+\w+\s+import|__init__|self\.|print\(', code):
        return "python"

    # JavaScript/TypeScript indicators
    if re.search(r'\bfunction\s+\w+\s*\(|const\s+\w+|let\s+\w+|var\s+\w+|=>|console\.log|require\(|import\s+.*from', code):
        return "javascript"

    # Bash indicators
    if re.search(r'^#!/bin/(ba)?sh|^\s*\$\s+[\w-]+|\becho\s+|if\s+\[\[|\bexport\s+', code, re.MULTILINE):
        return "bash"

    # Java indicators
    if re.search(r'\bpublic\s+class|\bprivate\s+\w+\s+\w+|System\.out\.println|@Override', code):
        return "java"

    # SQL indicators
    if re.search(r'\bSELECT\s+.*\s+FROM\b|\bINSERT\s+INTO\b|\bUPDATE\s+.*\s+SET\b|\bCREATE\s+TABLE\b', code_lower):
        return "sql"

    return "unknown"


def extract_role(entry: Dict[str, Any]) -> str:
    """Extract role from JSONL entry"""
    msg = entry.get("message", {})
    role = msg.get("role")
    if role:
        return role
    return entry.get("type", "unknown")


def extract_content(entry: Dict[str, Any]) -> str:
    """Extract content from JSONL entry, handling both string and array formats"""
    msg = entry.get("message", {})
    content_raw = msg.get("content", "")

    if isinstance(content_raw, str):
        return content_raw

    if isinstance(content_raw, list):
        text_parts = []
        for block in content_raw:
            if isinstance(block, dict):
                if block.get("type") == "text":
                    text_parts.append(block.get("text", ""))
        return "\n".join(text_parts)

    return ""


def extract_thinking(entry: Dict[str, Any]) -> Optional[str]:
    """Extract thinking from JSONL entry"""
    content = entry.get("message", {}).get("content", [])
    if not isinstance(content, list):
        return None
    for item in content:
        if item.get("type") == "thinking":
            return item.get("thinking", "")
    return None


def extract_tool_uses(entry: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract tool uses from JSONL entry"""
    msg = entry.get("message", {})
    content_raw = msg.get("content", "")

    if not isinstance(content_raw, list):
        return []

    tools = []
    for block in content_raw:
        if isinstance(block, dict) and block.get("type") == "tool_use":
            tools.append({
                "name": block.get("name", ""),
                "input": block.get("input", {})
            })

    return tools


def detect_correction(text: str) -> bool:
    """Check if message contains correction indicators"""
    if not text:
        return False

    text_lower = text.lower()
    correction_keywords = ["sorry", "let me fix", "actually", "oops", "mistake"]

    return any(keyword in text_lower for keyword in correction_keywords)


def categorize_code(code: str, language: str, context: Optional[str] = None) -> str:
    """Categorize code as new_code/fix/test/config"""
    code_lower = code.lower()
    context_lower = (context or "").lower()

    # Test detection
    if re.search(r'\btest_|\b@test\b|\bassert\s+|describe\(|it\(|expect\(|def test|unittest', code_lower):
        return "test"

    # Config detection
    config_patterns = [
        r'\.json$', r'\.yaml$', r'\.yml$', r'\.toml$', r'\.ini$', r'\.env$',
        r'"?\w+"?\s*:\s*', r'^\s*[\w-]+\s*=\s*'
    ]
    if any(re.search(p, code_lower, re.MULTILINE) for p in config_patterns):
        return "config"

    # Fix detection
    fix_indicators = ["fix", "bug", "error", "issue", "correct", "repair"]
    if any(ind in context_lower for ind in fix_indicators):
        return "fix"

    return "new_code"


def extract_usage(entry: Dict[str, Any]) -> Dict[str, int]:
    """Extract aggregated token usage from JSONL entry (only for assistant messages)"""
    if entry.get("type") != "assistant":
        return {"input_tokens": 0, "output_tokens": 0}

    msg = entry.get("message", {})
    usage = msg.get("usage", {})

    input_tokens = usage.get("input_tokens", 0)
    cache_creation = usage.get("cache_creation_input_tokens", 0)
    cache_read = usage.get("cache_read_input_tokens", 0)
    total_input = input_tokens + cache_creation + cache_read

    output_tokens = usage.get("output_tokens", 0)

    return {
        "input_tokens": total_input,
        "output_tokens": output_tokens
    }


def is_relevant_entry(entry: Dict[str, Any]) -> bool:
    """Filter out internal/technical entries that don't provide user value"""
    entry_type = entry.get("type")

    # Keep only user and assistant messages
    if entry_type not in ("user", "assistant"):
        return False

    # Skip technical caveat messages
    if entry.get("isMeta") is True:
        return False

    return True

"""Keeps .env.example in step with every environment variable the code reads."""
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
_READ = re.compile(r"""(?:_env|_env_bool|_env_int|_env_float|environ\.get)\(\s*["']([A-Z][A-Z0-9_]+)["']""")
_MODULE = re.compile(r"""_module_controls\(\s*["']([a-z_]+)["']""")


def _code_vars():
    names, modules = set(), set()
    for path in (ROOT / "src").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        names.update(_READ.findall(text))
        modules.update(_MODULE.findall(text))
    for m in modules:
        names.add(f"MODULE_{m.upper()}_ENABLED")
        names.add(f"MODULE_{m.upper()}_DRY_RUN")
    return names


def _example_vars():
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    return set(re.findall(r"^([A-Z][A-Z0-9_]+)=", text, re.M))


def test_every_variable_the_code_reads_is_in_env_example():
    missing = _code_vars() - _example_vars()
    assert not missing, f".env.example lacks: {sorted(missing)}"


def test_env_example_lists_nothing_the_code_ignores():
    # AI_AUDIT_ALLOW_EXTERNAL_PII is read through a wrapped call the regex misses.
    extra = _example_vars() - _code_vars() - {"AI_AUDIT_ALLOW_EXTERNAL_PII", "MODULE_REHIRE_DETECTION_DRY_RUN"}
    assert not extra, f".env.example lists unread variables: {sorted(extra)}"

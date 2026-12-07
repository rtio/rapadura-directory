"""Registry of all active monorepo generation adapters."""

from __future__ import annotations

from tools.adapters import (
    antigravity,
    claude_code,
    clients,
    codex,
    copilot,
    cursor,
    gemini,
    grok,
    m365_copilot,
    matrix,
    mcp_registry,
    muse,
    skills_sync,
)

ALL_ADAPTERS = (
    skills_sync,
    mcp_registry,
    claude_code,
    cursor,
    codex,
    grok,
    gemini,
    antigravity,
    copilot,
    m365_copilot,
    muse,
    clients,
    matrix,
)

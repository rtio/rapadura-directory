#!/usr/bin/env python3
"""Validate catalog integrity, platform schemas, Agent Skills, deeplinks, and security invariants."""

from __future__ import annotations

import argparse
import base64
import json
import re
import struct
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.build_icons import desired_icons  # noqa: E402
from tools.catalog import Catalog  # noqa: E402
from tools.generate import desired_outputs  # noqa: E402

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
KEBAB_ID_RE = re.compile(r"^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$")
REGISTRY_NAME_RE = re.compile(r"^[a-z0-9.-]+/[a-z0-9-]+$")
COMMIT_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
SECRET_PATTERNS = (
    "rpd_live_",
    "ghp_",
    "github_pat_",
    "-----begin private key-----",
    "-----begin rsa private key-----",
    "-----begin openssh private key-----",
)


def _png_dimensions(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if len(data) < 24 or not data.startswith(PNG_SIGNATURE) or data[12:16] != b"IHDR":
        raise ValueError(f"{path} is not a valid PNG")
    return struct.unpack(">II", data[16:24])


def _parse_frontmatter(text: str, path: Path) -> dict[str, object]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"{path}: missing YAML frontmatter")
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise ValueError(f"{path}: unterminated YAML frontmatter")
    meta: dict[str, object] = {}
    i = 1
    while i < end_idx:
        raw = lines[i]
        if not raw.strip() or raw.lstrip().startswith("#"):
            i += 1
            continue
        if raw.startswith((" ", "\t")):
            i += 1
            continue
        key, sep, val = raw.partition(":")
        if not sep:
            raise ValueError(f"{path}: malformed frontmatter line: {raw!r}")
        key = key.strip()
        val = val.strip()
        if val in (">-", ">", "|", "|-"):
            folded: list[str] = []
            j = i + 1
            while j < end_idx and (lines[j].startswith((" ", "\t")) or not lines[j].strip()):
                if lines[j].strip():
                    folded.append(lines[j].strip())
                j += 1
            meta[key] = " ".join(folded)
            i = j
            continue
        if not val:
            nested: dict[str, str] = {}
            j = i + 1
            while j < end_idx and (lines[j].startswith((" ", "\t")) or not lines[j].strip()):
                stripped = lines[j].strip()
                if stripped:
                    nk, _, nv = stripped.partition(":")
                    nested[nk.strip()] = nv.strip().strip("\"'")
                j += 1
            meta[key] = nested
            i = j
            continue
        meta[key] = val.strip("\"'")
        i += 1
    return meta


def validate_catalog_files(catalog: Catalog, root: Path, errors: list[str]) -> None:
    brand = catalog.brand
    if not KEBAB_ID_RE.match(brand.get("name", "")):
        errors.append(f"brand.name must match kebab-case identifier, got {brand.get('name')!r}")
    for key in ("websiteURL", "docsURL", "privacyPolicyURL", "termsOfServiceURL", "repositoryURL", "gatewayURL", "iconURL"):
        parts = urlsplit(brand.get(key, ""))
        if parts.scheme != "https" or not parts.netloc:
            errors.append(f"brand.{key} must be an https URL, got {brand.get(key)!r}")

    service_ids: set[str] = set()
    for svc in catalog.services:
        sid = svc.get("id", "")
        if sid in service_ids or not sid:
            errors.append(f"duplicate or empty service id: {sid!r}")
        service_ids.add(sid)
        inventory = svc.get("tools")
        allowed = svc.get("xaiAllowedTools")
        if not isinstance(inventory, list) or not inventory or not all(isinstance(t, str) and t for t in inventory):
            errors.append(f"service {sid}: invalid tool inventory")
            inventory = []
        elif len(set(inventory)) != len(inventory):
            errors.append(f"service {sid}: duplicate tool")
        if (not isinstance(allowed, list) or not allowed
                or not all(isinstance(t, str) and t in inventory for t in allowed)
                or len(set(allowed)) != len(allowed)):
            errors.append(f"service {sid}: invalid xAI tool allowlist")
        if not REGISTRY_NAME_RE.match(svc.get("registryName", "")):
            errors.append(f"service {sid}: invalid registryName {svc.get('registryName')!r}")
        if not svc.get("endpointPath", "").startswith("/mcp"):
            errors.append(f"service {sid}: endpointPath must start with /mcp")
        if not (root / "skills" / svc.get("skill", "") / "SKILL.md").is_file():
            errors.append(f"service {sid}: missing skill skills/{svc.get('skill')}/SKILL.md")
        for wf_skill in svc.get("workflowSkills", []):
            if not (root / "skills" / wf_skill / "SKILL.md").is_file():
                errors.append(f"service {sid}: missing workflowSkill skills/{wf_skill}/SKILL.md")

    platform_ids: set[str] = set()
    for plat in catalog.platforms:
        pid = plat.get("id", "")
        if pid in platform_ids or not pid:
            errors.append(f"duplicate or empty platform id: {pid!r}")
        platform_ids.add(pid)
        for req in ("name", "vendor", "category", "integrationType", "status", "capabilitiesSummary", "authAndOnboarding", "installLinkOrCommand", "submissionLink", "limitationsAndBlockers"):
            if not isinstance(plat.get(req), str) or not plat[req].strip():
                errors.append(f"platform {pid}: missing or empty field {req!r}")
        for svc_ref in plat.get("services", []):
            if svc_ref not in service_ids:
                errors.append(f"platform {pid}: unknown service reference {svc_ref!r}")
        artifacts = plat.get("artifacts", [])
        if not artifacts:
            errors.append(f"platform {pid}: artifacts list must be non-empty")
        for rel in artifacts:
            if not (root / rel).exists():
                errors.append(f"platform {pid}: missing referenced artifact {rel!r}")


def validate_schemas(catalog: Catalog, root: Path, errors: list[str]) -> None:
    mcp_url = catalog.service_url(catalog.service("mcp"))
    pages_url = catalog.service_url(catalog.service("pages"))

    # Official MCP Registry server.json files
    for svc in catalog.services:
        path = root / "platforms" / "mcp-registry" / f"server.{svc['id']}.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        for req in ("$schema", "name", "description", "version", "remotes"):
            if not doc.get(req):
                errors.append(f"{path.relative_to(root)}: missing {req}")
        if len(doc.get("description", "")) > 100:
            errors.append(f"{path.relative_to(root)}: description exceeds 100-char MCP Registry limit")
        if doc.get("remotes", [{}])[0].get("type") != "streamable-http":
            errors.append(f"{path.relative_to(root)}: expected streamable-http remote")

    # Cursor schemas (exact allowed keys from cursor/plugins)
    cursor_mp = json.loads((root / ".cursor-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    allowed_mp = {"name", "owner", "metadata", "plugins"}
    if set(cursor_mp) - allowed_mp:
        errors.append(f".cursor-plugin/marketplace.json: extra keys {set(cursor_mp) - allowed_mp}")
    if set(cursor_mp.get("owner", {})) - {"name", "email"}:
        errors.append(".cursor-plugin/marketplace.json owner has disallowed keys")
    for entry in cursor_mp.get("plugins", []):
        if set(entry) - {"name", "source", "description", "minClientVersions"}:
            errors.append(f".cursor-plugin/marketplace.json plugin {entry.get('name')}: extra keys")
        pjson = root / entry["source"] / ".cursor-plugin" / "plugin.json"
        if not pjson.is_file():
            errors.append(f"missing {pjson.relative_to(root)}")
            continue
        pdoc = json.loads(pjson.read_text(encoding="utf-8"))
        allowed_cursor_plugin = {
            "name", "displayName", "description", "version", "minClientVersions", "author",
            "publisher", "homepage", "repository", "license", "logo", "keywords", "category",
            "tags", "commands", "agents", "skills", "rules", "hooks", "variables", "mcpServers",
        }
        if set(pdoc) - allowed_cursor_plugin:
            errors.append(f"{pjson.relative_to(root)}: disallowed keys {set(pdoc) - allowed_cursor_plugin}")
        if set(pdoc.get("author", {})) - {"name", "email"}:
            errors.append(f"{pjson.relative_to(root)}: author allows only name and email")
        if pdoc.get("name") != entry["name"]:
            errors.append(f"{pjson.relative_to(root)}: name mismatch vs marketplace")

    # Copilot Agent Plugins 1.0 strict schema checks
    cop_plugin = json.loads((root / "platforms" / "copilot" / "rapadura" / "plugin.json").read_text(encoding="utf-8"))
    allowed_ap_plugin = {"$schema", "name", "version", "description", "author", "homepage", "repository", "license", "keywords", "extensions"}
    if set(cop_plugin) - allowed_ap_plugin:
        errors.append(f"platforms/copilot/rapadura/plugin.json: disallowed keys {set(cop_plugin) - allowed_ap_plugin}")
    cop_mcp = json.loads((root / "platforms" / "copilot" / "rapadura" / "mcp.json").read_text(encoding="utf-8"))
    if set(cop_mcp) != {"$schema", "mcpServers"}:
        errors.append(f"platforms/copilot/rapadura/mcp.json: invalid top-level keys {set(cop_mcp)}")
    for srv_name, srv in cop_mcp["mcpServers"].items():
        if set(srv) - {"type", "url", "headers"} or srv.get("type") != "streamable-http":
            errors.append(f"platforms/copilot/rapadura/mcp.json server {srv_name}: invalid streamableHttpServer fields")
    cop_mp = json.loads((root / ".github" / "plugin" / "marketplace.json").read_text(encoding="utf-8"))
    if "awesome-copilot" in str(cop_mp.get("$schema", "")):
        errors.append(".github/plugin/marketplace.json must not reference awesome-copilot collection.schema.json")

    # Grok marketplace & xai entry template
    grok_mp = json.loads((root / ".grok-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    for entry in grok_mp.get("plugins", []):
        if not (root / entry["source"] / ".grok-plugin" / "plugin.json").is_file():
            errors.append(f".grok-plugin/marketplace.json missing target for {entry['name']}")
    xai_entry = json.loads((root / "platforms" / "grok" / "xai-marketplace-entry.json").read_text(encoding="utf-8"))
    sha = xai_entry.get("source", {}).get("sha", "")
    if sha != "REPLACE_WITH_40_CHAR_MAIN_COMMIT_SHA" and not COMMIT_SHA_RE.match(sha):
        errors.append(f"platforms/grok/xai-marketplace-entry.json: invalid sha {sha!r}")

    # Gemini extension (both subfolder package & root gallery manifest)
    gem = json.loads((root / "platforms" / "gemini" / "rapadura" / "gemini-extension.json").read_text(encoding="utf-8"))
    if gem["mcpServers"]["rapadura"].get("httpUrl") != mcp_url:
        errors.append("gemini-extension.json httpUrl mismatch")
    if not (root / "platforms" / "gemini" / "rapadura" / gem["contextFileName"]).is_file():
        errors.append("gemini-extension.json missing contextFileName target")
    root_gem = json.loads((root / "gemini-extension.json").read_text(encoding="utf-8"))
    if root_gem["mcpServers"]["rapadura"].get("httpUrl") != mcp_url:
        errors.append("root gemini-extension.json httpUrl mismatch")
    pages_entry = root_gem["mcpServers"].get("rapadura-pages", {})
    if pages_entry.get("httpUrl") != pages_url:
        errors.append("root gemini-extension.json missing or mismatched rapadura-pages httpUrl")
    if pages_entry.get("oauth", {}).get("scopes") != [catalog.service("pages")["oauthScope"]]:
        errors.append("root gemini-extension.json rapadura-pages oauth scopes mismatch")
    if not (root / root_gem["contextFileName"]).is_file():
        errors.append("root gemini-extension.json missing contextFileName target")

    # Antigravity plugin
    agy_cfg = json.loads((root / "platforms" / "antigravity" / "rapadura" / "mcp_config.json").read_text(encoding="utf-8"))
    if agy_cfg["mcpServers"]["rapadura"].get("url") != mcp_url:
        errors.append("platforms/antigravity/rapadura/mcp_config.json url mismatch")

    # Codex marketplace & plugin
    codex_mp = json.loads((root / ".agents" / "plugins" / "marketplace.json").read_text(encoding="utf-8"))
    for entry in codex_mp.get("plugins", []):
        p = root / entry["source"]["path"] / ".codex-plugin" / "plugin.json"
        if not p.is_file():
            errors.append(f"missing Codex plugin {p.relative_to(root)}")

    # M365 Copilot & Muse dimensions
    if _png_dimensions(root / "platforms" / "m365-copilot" / "color.png") != (192, 192):
        errors.append("m365-copilot color.png must be 192x192")
    if _png_dimensions(root / "platforms" / "m365-copilot" / "outline.png") != (32, 32):
        errors.append("m365-copilot outline.png must be 32x32")
    if _png_dimensions(root / "platforms" / "muse" / "icon-512.png") != (512, 512):
        errors.append("muse icon-512.png must be 512x512")

    ai_plugin = json.loads((root / "platforms" / "m365-copilot" / "ai-plugin.json").read_text(encoding="utf-8"))
    if not isinstance(ai_plugin.get("namespace"), str) or not ai_plugin["namespace"].strip():
        errors.append("m365-copilot ai-plugin.json missing required namespace")
    if ai_plugin["runtimes"][0]["spec"]["url"] != pages_url:
        errors.append("m365-copilot ai-plugin.json must target /mcp/pages")

    # OpenCode 2.x non-deprecated mcp.servers.<name> schema
    opencode = json.loads((root / "platforms" / "clients" / "configs" / "opencode.json").read_text(encoding="utf-8"))
    oc_servers = opencode.get("mcp", {}).get("servers", {})
    if not isinstance(oc_servers, dict) or not oc_servers:
        errors.append("opencode.json missing mcp.servers object")
    else:
        for srv_name, srv in oc_servers.items():
            if set(srv) != {"type", "url"} or srv.get("type") != "remote":
                errors.append(f"opencode.json server {srv_name}: invalid RemoteConfigEncoded shape {srv!r}")

    # Deeplink round-trip decoding
    cursor_md = (root / "platforms" / "cursor" / "deeplinks.md").read_text(encoding="utf-8")
    cursor_urls = re.findall(r"(?:cursor://anysphere\.cursor-deeplink/mcp/install|https://cursor\.com/install-mcp)\?[^\s`]+", cursor_md)
    if len(cursor_urls) != 4:
        errors.append(f"expected 4 Cursor deeplinks, found {len(cursor_urls)}")
    for link in cursor_urls:
        qs = parse_qs(urlsplit(link).query)
        cfg = json.loads(base64.b64decode(unquote(qs["config"][0])).decode("utf-8"))
        expected = mcp_url if qs["name"][0] == "rapadura" else pages_url
        if cfg != {"type": "http", "url": expected}:
            errors.append(f"Cursor deeplink payload mismatch for {qs['name'][0]}: {cfg!r}")

    vscode_md = (root / "platforms" / "copilot" / "deeplinks.md").read_text(encoding="utf-8")
    vs_links = re.findall(r"(?:vscode(?:-insiders)?:mcp/install|https://vscode\.dev/redirect/mcp/install)\?[^\s`]+", vscode_md)
    if len(vs_links) != 6:
        errors.append(f"expected 6 VS Code deeplinks, found {len(vs_links)}")
    for link in vs_links:
        cfg = json.loads(unquote(urlsplit(link).query))
        expected = mcp_url if cfg["name"] == "rapadura" else pages_url
        if cfg.get("url") != expected or cfg.get("type") != "http":
            errors.append(f"VS Code deeplink payload mismatch: {cfg!r}")

    def _json_strings(node: object) -> list[str]:
        if isinstance(node, str):
            return [node]
        if isinstance(node, list):
            out: list[str] = []
            for item in node:
                out.extend(_json_strings(item))
            return out
        if isinstance(node, dict):
            out = []
            for val in node.values():
                out.extend(_json_strings(val))
            return out
        return []

    def _resolve_plugin_rel(plugin_root: Path, rel: object) -> Path | None:
        if not isinstance(rel, str) or not rel.strip():
            return None
        resolved_root = plugin_root.resolve()
        candidate = (resolved_root / rel).resolve()
        if candidate != resolved_root and not candidate.is_relative_to(resolved_root):
            return None
        return candidate

    def _selected_mcp_config_has_pages(plugin_root: Path) -> tuple[bool, bool, str]:
        """Return (is_plugin_bundle, configures_pages_url, label) for manifest-selected MCP config."""
        cursor_manifest = plugin_root / ".cursor-plugin" / "plugin.json"
        if cursor_manifest.is_file():
            doc = json.loads(cursor_manifest.read_text(encoding="utf-8"))
            cfg = _resolve_plugin_rel(plugin_root, doc.get("mcpServers"))
            ok = cfg is not None and cfg.is_file() and pages_url in _json_strings(json.loads(cfg.read_text(encoding="utf-8")))
            return True, ok, cfg.name if cfg else "mcpServers"

        codex_manifest = plugin_root / ".codex-plugin" / "plugin.json"
        if codex_manifest.is_file():
            doc = json.loads(codex_manifest.read_text(encoding="utf-8"))
            openai_ext = doc.get("extensions", {}).get("com.openai", {})
            cfg = _resolve_plugin_rel(plugin_root, openai_ext.get("mcp_servers"))
            ok = cfg is not None and cfg.is_file() and pages_url in _json_strings(json.loads(cfg.read_text(encoding="utf-8")))
            return True, ok, cfg.name if cfg else "extensions.com.openai.mcp_servers"

        claude_manifest = plugin_root / ".claude-plugin" / "plugin.json"
        if claude_manifest.is_file():
            doc = json.loads(claude_manifest.read_text(encoding="utf-8"))
            mcp_ref = doc.get("mcpServers")
            if isinstance(mcp_ref, dict):
                return True, pages_url in _json_strings(mcp_ref), "plugin.json:mcpServers"
            cfg = _resolve_plugin_rel(plugin_root, mcp_ref) if isinstance(mcp_ref, str) else (plugin_root / ".mcp.json")
            ok = cfg is not None and cfg.is_file() and pages_url in _json_strings(json.loads(cfg.read_text(encoding="utf-8")))
            return True, ok, cfg.name if cfg else ".mcp.json"

        if (plugin_root / ".grok-plugin" / "plugin.json").is_file():
            cfg = plugin_root / ".mcp.json"
            ok = cfg.is_file() and pages_url in _json_strings(json.loads(cfg.read_text(encoding="utf-8")))
            return True, ok, ".mcp.json"

        gem_manifest = plugin_root / "gemini-extension.json"
        if gem_manifest.is_file():
            ok = pages_url in _json_strings(json.loads(gem_manifest.read_text(encoding="utf-8")))
            return True, ok, "gemini-extension.json"

        if (plugin_root / "plugin.json").is_file():
            cfg = (plugin_root / "mcp_config.json") if (plugin_root / "mcp_config.json").is_file() else (plugin_root / "mcp.json")
            ok = cfg.is_file() and pages_url in _json_strings(json.loads(cfg.read_text(encoding="utf-8")))
            return True, ok, cfg.name

        return False, False, ""

    # Do not bundle `rapadura-pages` in plugins whose manifest-selected MCP config only connects `/mcp`.
    platforms_dir = root / "platforms"
    if platforms_dir.is_dir():
        for skills_dir in sorted(platforms_dir.rglob("skills")):
            if not skills_dir.is_dir() or not (skills_dir / "rapadura-pages").is_dir():
                continue
            plugin_root = skills_dir.parent
            is_bundle, has_pages_url, cfg_label = _selected_mcp_config_has_pages(plugin_root)
            if is_bundle and not has_pages_url:
                errors.append(
                    f"{(skills_dir / 'rapadura-pages').relative_to(root)}: bundles rapadura-pages skill without configuring {pages_url} in {cfg_label}"
                )


def validate_skills(catalog: Catalog, root: Path, errors: list[str]) -> None:
    canonical_dir = root / "skills"
    canonical_names: set[str] = set()
    for skill_dir in sorted(canonical_dir.iterdir()):
        if not skill_dir.is_dir():
            continue
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.is_file():
            errors.append(f"{skill_dir.relative_to(root)}: missing SKILL.md")
            continue
        meta = _parse_frontmatter(skill_md.read_text(encoding="utf-8"), skill_md)
        name = str(meta.get("name", ""))
        desc = str(meta.get("description", ""))
        if not SKILL_NAME_RE.match(name) or len(name) > 64 or name != skill_dir.name:
            errors.append(f"{skill_md.relative_to(root)}: invalid skill name {name!r}")
        if not desc or len(desc) > 1024:
            errors.append(f"{skill_md.relative_to(root)}: description must be 1..1024 chars")
        canonical_names.add(skill_dir.name)

    expected_skills = {svc["skill"] for svc in catalog.services if svc.get("skill")}
    for svc in catalog.services:
        expected_skills.update(svc.get("workflowSkills", []))
    if canonical_names != expected_skills:
        errors.append(
            f"unexpected canonical skills set: {sorted(canonical_names)} (want {sorted(expected_skills)})"
        )

    def _is_ignored_artifact(path: Path) -> bool:
        return "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"} or path.name == ".DS_Store"

    canonical_files = {
        skill_name: {
            p.relative_to(canonical_dir / skill_name): p.read_bytes()
            for p in sorted((canonical_dir / skill_name).rglob("*"))
            if p.is_file() and not _is_ignored_artifact(p)
        }
        for skill_name in canonical_names
    }

    skill_roots = [root / ".agents" / "skills"]
    platforms_dir = root / "platforms"
    if platforms_dir.is_dir():
        for plat in sorted(platforms_dir.iterdir()):
            if plat.is_dir() and (plat / "skills").is_dir():
                skill_roots.append(plat / "skills")
            for nested in sorted(plat.iterdir()) if plat.is_dir() else []:
                if nested.is_dir() and (nested / "skills").is_dir():
                    skill_roots.append(nested / "skills")

    for target_root in skill_roots:
        if not target_root.is_dir():
            errors.append(f"missing synced skill directory: {target_root.relative_to(root)}")
            continue
        for child in sorted(target_root.iterdir()):
            if not child.is_dir():
                errors.append(f"unexpected file in synced skills root: {child.relative_to(root)}")
                continue
            if child.name not in canonical_names:
                errors.append(f"orphan synced skill directory: {child.relative_to(root)}")
                continue
            actual = {
                p.relative_to(child): p.read_bytes()
                for p in sorted(child.rglob("*"))
                if p.is_file() and not _is_ignored_artifact(p)
            }
            expected = canonical_files[child.name]
            extra = set(actual) - set(expected)
            missing = set(expected) - set(actual)
            if extra:
                errors.append(f"orphan synced skill files in {child.relative_to(root)}: {sorted(str(x) for x in extra)}")
            if missing:
                errors.append(f"missing synced skill files in {child.relative_to(root)}: {sorted(str(x) for x in missing)}")
            for rel in sorted(set(actual) & set(expected)):
                if actual[rel] != expected[rel]:
                    errors.append(f"skill drift in {(child / rel).relative_to(root)}")


def validate_hygiene(root: Path, errors: list[str]) -> None:
    for top in ("catalog", "skills", ".agents", "platforms", "preview", "assets", "claude", "chatgpt", ".github", "docs"):
        base = root / top
        if not base.exists():
            continue
        for p in base.rglob("*"):
            if p.is_symlink():
                errors.append(f"symlink forbidden: {p.relative_to(root)}")
            if p.is_file() and p.suffix in {".json", ".md", ".yaml", ".yml", ".mdc", ".txt"}:
                content_lower = p.read_text(encoding="utf-8").lower()
                for term in SECRET_PATTERNS:
                    if term in content_lower:
                        errors.append(f"secret pattern {term!r} found in {p.relative_to(root)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)

    errors: list[str] = []
    catalog = Catalog.load(ROOT)

    for path, content in desired_icons(ROOT / "assets" / "rapadura-icon-1024.png").items():
        if not path.is_file() or path.read_bytes() != content:
            errors.append(f"icon drift: {path.relative_to(ROOT)} (run python3 tools/build_icons.py)")

    validate_catalog_files(catalog, ROOT, errors)
    if not errors:
        for path, content in desired_outputs(catalog, ROOT).items():
            if not path.is_file() or path.read_bytes() != content:
                errors.append(f"generated drift: {path.relative_to(ROOT)} (run python3 tools/generate.py)")

    validate_skills(catalog, ROOT, errors)
    validate_schemas(catalog, ROOT, errors)
    validate_hygiene(ROOT, errors)

    if errors:
        for err in errors:
            print(f"validation error: {err}", file=sys.stderr)
        return 1
    print(
        f"validation ok: {len(catalog.services)} services, {len(catalog.platforms)} platforms, "
        f"all schemas, skills, icons, and deeplinks verified"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

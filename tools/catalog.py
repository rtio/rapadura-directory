"""Canonical catalog loader and shared URL/asset helpers."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[1]


def dump_json(data: Any) -> bytes:
    """Serialize JSON deterministically with 2-space indentation and trailing newline."""
    return (json.dumps(data, indent=2) + "\n").encode("utf-8")


@dataclass(frozen=True)
class Catalog:
    brand: dict[str, Any]
    services: list[dict[str, Any]]
    platforms: list[dict[str, Any]]

    @classmethod
    def load(cls, root: Path = ROOT) -> "Catalog":
        catalog_dir = root / "catalog"
        brand = json.loads((catalog_dir / "brand.json").read_text(encoding="utf-8"))
        services = json.loads((catalog_dir / "services.json").read_text(encoding="utf-8"))
        platforms = json.loads((catalog_dir / "platforms.json").read_text(encoding="utf-8"))
        return cls(brand=brand, services=services, platforms=platforms)

    @property
    def gateway_url(self) -> str:
        return self.brand["gatewayURL"].rstrip("/")

    def service(self, service_id: str) -> dict[str, Any]:
        for svc in self.services:
            if svc["id"] == service_id:
                return svc
        raise KeyError(f"unknown Rapadura service: {service_id!r}")

    def service_url(self, svc: dict[str, Any]) -> str:
        return self.gateway_url + svc["endpointPath"]

    def resource_metadata_url(self, svc: dict[str, Any]) -> str:
        return self.gateway_url + svc["resourceMetadataPath"]

    def oauth_urls(self) -> dict[str, str]:
        base = self.gateway_url
        return {
            "authorizationUrl": f"{base}/oauth/authorize",
            "tokenUrl": f"{base}/oauth/token",
            "registrationUrl": f"{base}/oauth/register",
            "revocationUrl": f"{base}/oauth/revoke",
        }

    def asset_bytes(self, key: str, root: Path = ROOT) -> bytes:
        rel = self.brand["iconFiles"][key]
        return (root / rel).read_bytes()

    def skill_files(self, skill_name: str, root: Path = ROOT) -> dict[Path, bytes]:
        """Return {relative_path_under_skill: bytes} for a shared skill under skills/."""
        base = root / "skills" / skill_name
        if not base.is_dir():
            raise FileNotFoundError(f"missing skill directory: {base}")
        files: dict[Path, bytes] = {}
        for path in sorted(base.rglob("*")):
            if path.is_file() and not path.is_symlink():
                if "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"} or path.name == ".DS_Store":
                    continue
                files[path.relative_to(base)] = path.read_bytes()
        return files

    @staticmethod
    def cursor_deeplinks(server_name: str, url: str) -> dict[str, str]:
        payload = json.dumps({"type": "http", "url": url}, separators=(",", ":")).encode("utf-8")
        encoded = base64.b64encode(payload).decode("ascii")
        q_name = quote(server_name, safe="")
        q_cfg = quote(encoded, safe="")
        return {
            "cursor": f"cursor://anysphere.cursor-deeplink/mcp/install?name={q_name}&config={q_cfg}",
            "https": f"https://cursor.com/install-mcp?name={q_name}&config={q_cfg}",
            "config_b64": encoded,
        }

    @staticmethod
    def vscode_deeplinks(server_name: str, url: str) -> dict[str, str]:
        payload = json.dumps({"name": server_name, "type": "http", "url": url}, separators=(",", ":"))
        encoded = quote(payload, safe="")
        return {
            "vscode": f"vscode:mcp/install?{encoded}",
            "vscode_insiders": f"vscode-insiders:mcp/install?{encoded}",
            "https": f"https://vscode.dev/redirect/mcp/install?{encoded}",
        }

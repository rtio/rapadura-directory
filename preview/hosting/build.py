"""Build opt-in Hosting previews outside the directory release pipeline."""

import argparse
import tempfile
from pathlib import Path

from chatgpt.build import validate_png
from tools.build_packages import build_deterministic_zip
from tools.catalog import ROOT, Catalog, dump_json

HERE = Path(__file__).resolve().parent
SCHEMAS = "https://agent-plugins.org/schemas/1.0.0"


def build(output: Path, *, recovery: bool = False) -> tuple[Path, Path]:
    catalog = Catalog.load()
    brand = catalog.brand
    service = catalog.service("mcp")
    name = "rapadura-recovery" if recovery else "rapadura-history"
    scopes = ["mcp:read", "mcp:publish"] if recovery else ["mcp:read"]
    if not set(scopes).issubset(service["oauthScopesSupported"]):
        raise ValueError("Hosting requires explicit gateway scopes")
    description = (
        "Review static site versions and confirm a rollback. Publishing access also allows "
        "creation, publishing, restoration and owner requests for sites and apps."
        if recovery else "Inspect a static site's version history and see which version is live."
    )
    common = {
        "name": name, "version": brand["version"], "description": description,
        "author": {"name": brand["developerName"]}, "homepage": brand["websiteURL"],
        "license": brand["license"],
    }
    interface = {k: brand[k] for k in (
        "category", "developerName", "websiteURL", "privacyPolicyURL", "termsOfServiceURL"
    )}
    interface.update({
        "displayName": "Rapadura Recovery" if recovery else "Rapadura History",
        "shortDescription": "Preview a site rollback" if recovery else "Explore site versions",
        "longDescription": f"{description} Read access includes sites, apps, non-secret variable values, logs, limits and operations. {brand['memberAccessNote']}",
        "supportURL": service["documentationURL"],
        "defaultPrompt": [
            "Show the versions of my Rapadura site.",
            "Preview a rollback of my site." if recovery else "Which version of my site is live?",
        ],
        "composerIcon": "./assets/icon.png", "logo": "./assets/logo.png",
    })
    plugin = {"$schema": f"{SCHEMAS}/plugin.schema.json", **common,
              "extensions": {"com.openai": {"interface": interface}}}
    url = catalog.service_url(service)
    oauth = catalog.oauth_urls()
    auth = {
        "type": "oauth", "client": {"mode": "dcr"},
        **{key: oauth[key] for key in ("authorizationUrl", "tokenUrl", "registrationUrl")},
        "resource": url, "baseScopes": scopes, "defaultScopes": [],
    }
    server = {"type": service["transport"], "url": url,
              "extensions": {"com.openai": {"auth": auth}}}
    mcp = {"$schema": f"{SCHEMAS}/mcp.schema.json", "mcpServers": {name: server}}
    logo = (ROOT / brand["iconFiles"]["1024"]).read_bytes()
    validate_png(logo)
    with tempfile.TemporaryDirectory() as directory:
        stage = Path(directory)
        skills = ["rapadura-history"] + (["rapadura-recovery"] if recovery else [])
        files = {}
        for skill in skills:
            path = f"skills/{skill}/SKILL.md"
            files[path] = (HERE / path).read_bytes()
        chat = {"plugin.json": dump_json(plugin), "mcp.json": dump_json(mcp),
                "assets/icon.png": logo, "assets/logo.png": logo}
        # Claude uses a pre-authorized connection. Never register an unscoped server.
        required = " and ".join(f"`{scope}`" for scope in scopes)
        readme = (
            f"# {interface['displayName']} for Claude\n\n{description}\n\n"
            f"This preview requires an existing Rapadura connection to `{url}` with {required}. "
            "It provides workflows only. It does not connect a server or change your permissions. "
            "Read access includes sites, apps, non-secret variable values, logs, limits and operations. "
            "If the consent screen offers unrestricted access, cancel.\n\n"
            f"{brand['memberAccessNote']}\n\n## Try it\n\n"
            + "".join(f"- {prompt}\n" for prompt in interface["defaultPrompt"])
        )
        claude = {
            ".claude-plugin/plugin.json": dump_json({**common, "icon": ".claude-plugin/icon.png"}),
            ".claude-plugin/icon.png": logo,
            "README.md": readme.encode(),
        }
        for path, data in {**files, **chat, **claude}.items():
            (stage / path).parent.mkdir(parents=True, exist_ok=True)
            (stage / path).write_bytes(data)
        return (
            build_deterministic_zip(stage, output / f"{name}-chatgpt.zip", (*files, *chat)),
            build_deterministic_zip(stage, output / f"{name}-claude.zip", (*files, *claude)),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist" / "hosting-preview")
    parser.add_argument("--recovery", action="store_true", help="Include rollback and request publishing access in ChatGPT")
    args = parser.parse_args()
    for archive in build(args.output_dir, recovery=args.recovery):
        print(archive)

"""Connector registry and permission model.

Morpheus connects to accounts and services only through official routes:
OAuth, official APIs, or a locally installed official CLI that the user
authenticated themselves (e.g. Claude Code). Morpheus never collects,
scrapes or stores passwords, and never stores raw tokens: a grant records
only the connector, an account label, the least-privilege scopes the
owner approved, and an opaque reference name for wherever the official
credential actually lives (the provider's OAuth store, the OS keychain,
the CLI's own login). Grants are revocable at any time.
"""

from __future__ import annotations

from typing import Any

CONNECTORS: dict[str, dict[str, Any]] = {
    "claude-code": {
        "category": "code",
        "name": "Claude Code",
        "kind": "local_cli",
        "auth": "official CLI login, done by the user inside Claude Code "
                "itself (`claude` then `/login`), or the user's own "
                "ANTHROPIC_API_KEY environment variable. Morpheus never "
                "sees or stores the credential.",
        "scopes": ["code:read", "code:write", "tasks:execute"],
        "capabilities": ["claude-code", "code", "frontend", "backend",
                         "android-development", "ios-development"],
        "setup": "Install Claude Code, run `claude` once and log in with "
                 "your own account, then `morpheus claude status`.",
    },
    "github": {
        "category": "code",
        "name": "GitHub",
        "kind": "oauth_or_token",
        "auth": "OAuth app or a fine-grained personal access token created "
                "by the owner, kept in the OS keychain / secret store.",
        "scopes": ["repo:read", "repo:write", "issues:write"],
        "capabilities": ["source-control", "deploy"],
        "setup": "Create a fine-grained token limited to the repositories "
                 "Morpheus may touch; grant only the scopes needed.",
    },
    "dns": {
        "category": "infrastructure",
        "name": "Domain / DNS provider",
        "kind": "official_api",
        "auth": "Provider API token (e.g. Cloudflare) scoped to one zone, "
                "created by the domain owner.",
        "scopes": ["dns:read", "dns:write"],
        "capabilities": ["dns"],
        "setup": "Create a zone-scoped API token at your DNS provider; "
                 "DNS changes still need per-step owner approval.",
    },
    "google-play": {
        "category": "stores",
        "name": "Google Play Console",
        "kind": "official_api",
        "auth": "Play Developer API service account owned by the developer.",
        "scopes": ["play:publish"],
        "capabilities": ["play-store-publishing"],
        "setup": "Link a service account in Play Console with release "
                 "permissions for your app only.",
    },
    "app-store": {
        "category": "stores",
        "name": "App Store Connect",
        "kind": "official_api",
        "auth": "App Store Connect API key owned by the developer.",
        "scopes": ["appstore:publish", "testflight:upload"],
        "capabilities": ["app-store-publishing", "ios-build"],
        "setup": "Create an App Store Connect API key with the minimum "
                 "role; signing identities stay with the owner.",
    },
    "social": {
        "category": "social",
        "name": "Social networks",
        "kind": "oauth",
        "auth": "Official OAuth per network (LinkedIn, X, etc.), granted "
                "by the account owner; no password sharing, no scraping.",
        "scopes": ["social:read", "social:post"],
        "capabilities": ["social-publishing"],
        "setup": "Authorize the official app for each network and grant "
                 "only read or post scope, as needed.",
    },
    "gitlab": {
        "category": "code", "name": "GitLab", "kind": "oauth_or_token",
        "auth": "OAuth or a project access token created by the owner, "
                "kept in the OS keychain / secret store.",
        "scopes": ["repo:read", "repo:write", "issues:write"],
        "capabilities": ["source-control", "deploy"],
        "setup": "Create a scoped token for only the projects Morpheus "
                 "may touch.",
    },
    "cloud-deploy": {
        "category": "cloud", "name": "Cloud / deploy (AWS, GCP, Azure, "
        "Vercel, Cloudflare)", "kind": "official_api",
        "auth": "Provider IAM/OIDC or scoped API token owned by the "
                "account holder; deploys still need owner approval.",
        "scopes": ["deploy:read", "deploy:write"],
        "capabilities": ["deploy", "backend"],
        "setup": "Create a least-privilege deploy role/token for one "
                 "project/environment.",
    },
    "email-calendar": {
        "category": "communication", "name": "Email and calendar "
        "(Gmail / Google Calendar, Outlook)", "kind": "oauth",
        "auth": "Official OAuth granted by the account owner; read and "
                "send are separate scopes.",
        "scopes": ["mail:read", "mail:send", "calendar:read",
                   "calendar:write"],
        "capabilities": ["communication", "scheduling"],
        "setup": "Authorize the official app; grant send/write only if "
                 "Morpheus should act, not just read.",
    },
    "messaging": {
        "category": "communication", "name": "Messaging (Slack, Discord, "
        "Telegram, WhatsApp Business)", "kind": "official_api",
        "auth": "Official bot/app tokens or OAuth per platform, created "
                "by the workspace/account owner.",
        "scopes": ["messages:read", "messages:send"],
        "capabilities": ["communication", "social-publishing"],
        "setup": "Install the official app/bot in only the channels "
                 "Morpheus may use.",
    },
    "data-files": {
        "category": "data", "name": "Data and files (Drive, Sheets, "
        "databases)", "kind": "oauth_or_token",
        "auth": "Official OAuth or a read-only database role owned by "
                "the data owner.",
        "scopes": ["files:read", "files:write", "data:read", "data:write"],
        "capabilities": ["data", "research"],
        "setup": "Share only the folders/datasets Morpheus needs; prefer "
                 "read-only first.",
    },
    "payments": {
        "category": "commerce", "name": "Payments (Stripe and similar)",
        "kind": "official_api",
        "auth": "Restricted API key owned by the merchant. Any charge, "
                "payout or price change is owner-gated, always.",
        "scopes": ["payments:read", "payments:write"],
        "capabilities": ["commerce"],
        "setup": "Create a restricted key; Morpheus never moves money "
                 "without explicit owner approval per action.",
    },
}


def connector_catalog() -> list[dict[str, Any]]:
    return [{"id": cid, **spec} for cid, spec in sorted(CONNECTORS.items())]

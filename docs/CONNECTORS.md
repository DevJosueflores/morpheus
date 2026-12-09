# Connectors, accounts and Claude Code

Morpheus gains intelligence and reach from what connects to it. The core
itself is a lightweight coordinator — it is not the same model as any
assistant, and it does not pretend to be. Connect real agents and
official integrations, and Morpheus can delegate real work to them.

## Rules

- **Official routes only**: OAuth, official APIs, or a locally installed
  official CLI authenticated by the owner.
- **No credential collection**: Morpheus never asks for, scrapes or
  stores passwords or raw tokens. A grant records only the connector, an
  account label, the approved scopes, and an opaque reference name for
  where the official credential lives (provider OAuth store, OS
  keychain, the CLI's own login).
- **Least privilege**: grants can only include scopes the connector
  declares; grant read before write, one zone/repo/app at a time.
- **Revocable**: `morpheus revoke <grant_id>` ends a grant immediately
  (also revoke at the provider for full effect).
- **Approval gates stay**: DNS changes, signing, store submission and
  consequential Claude Code edits need explicit owner approval per step.

## Claude Code (control it through Morpheus)

Setup — login is done by you, inside Claude Code itself:

```bash
# 1. Install Claude Code (official installer), then log in once:
claude            # then use /login with your own account
#    (or set your own ANTHROPIC_API_KEY in your environment)

# 2. Check Morpheus can see it:
PYTHONPATH=src python3 -m morpheus claude status
# {"state": "ready", "version": "...", ...}
# or honestly: {"state": "unavailable", ...} / auth_required on first run

# 3. Delegate directly:
PYTHONPATH=src python3 -m morpheus claude run "Refactor the parser" \
  --workspace ~/my-project            # plan mode: read-only planning
PYTHONPATH=src python3 -m morpheus claude run "Refactor the parser" \
  --workspace ~/my-project --approve  # may edit files (acceptEdits)

# 4. Or let it work the Morpheus task board (project steps included):
PYTHONPATH=src python3 -m morpheus claude worker --workspace ~/my-project
```

In the chat, *"Pede pro Claude Code corrigir o parser"* creates a
delegated task the worker picks up. Results and changed files come back
as task results/artifacts. `bypassPermissions` is never used.

Honest limits: if Claude Code is not installed or not logged in,
Morpheus reports `unavailable`/`auth_required` and claims no work. The
intelligence is Claude Code's; Morpheus coordinates, routes by
capability/load, gates approvals and records artifacts.

## Connector catalog

| Connector | Official route | Scopes | Capabilities |
|---|---|---|---|
| `claude-code` | Local CLI, owner login | `code:read`, `code:write`, `tasks:execute` | coding, frontend, backend, Android/iOS dev |
| `github` | OAuth / fine-grained token | `repo:read`, `repo:write`, `issues:write` | source control, deploy |
| `dns` | Provider API, zone-scoped token | `dns:read`, `dns:write` | domain/DNS steps |
| `google-play` | Play Developer API service account | `play:publish` | Play Store publishing |
| `app-store` | App Store Connect API key | `appstore:publish`, `testflight:upload` | App Store / TestFlight |
| `social` | Official OAuth per network | `social:read`, `social:post` | social publishing |
| `gitlab` | OAuth / project token | `repo:read`, `repo:write`, `issues:write` | source control, deploy |
| `cloud-deploy` | Provider IAM/OIDC, scoped token | `deploy:read`, `deploy:write` | cloud deploy (owner-gated) |
| `email-calendar` | Official OAuth | `mail:read/send`, `calendar:read/write` | communication, scheduling |
| `messaging` | Official bot/app tokens | `messages:read`, `messages:send` | Slack/Discord/Telegram/WhatsApp |
| `data-files` | Official OAuth / read-only DB role | `files:read/write`, `data:read/write` | Drive/Sheets/databases |
| `payments` | Restricted API key | `payments:read`, `payments:write` | commerce (always owner-gated) |

The catalog spans code, social, communication, DNS, cloud/deploy,
stores, data/files and payments from the start — the application
surface Morpheus coordinates. It is an official-permission contract,
not any assistant's private access or model: every connector needs the
owner's grant plus a worker agent that actually runs it.

```bash
PYTHONPATH=src python3 -m morpheus connectors
PYTHONPATH=src python3 -m morpheus grant social --scope social:read \
  --account linkedin:devjosueflores \
  --credential-ref os-keychain:linkedin-oauth
PYTHONPATH=src python3 -m morpheus revoke <grant_id>
```

API: `GET /connectors`, `POST /connectors/{id}/grant`,
`POST /connectors/grants/{id}/revoke`, `GET /claude-code/status`.

Catalog entries are the permission contract; each integration's worker
agent is community work (see issues). A grant alone does not fake a
connection — the corresponding agent/adapter must actually run.

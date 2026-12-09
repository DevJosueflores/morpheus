"""HTTP JSON API for the community coordinator (standard library only)."""

from __future__ import annotations

import json
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

from . import __version__
from .chat_page import CHAT_HTML
from .claude_code import ClaudeCodeAdapter
from .core import Community
from .personas import persona_catalog
from .errors import CommunityError, NotFoundError, ValidationError

_TASK_ACTION = re.compile(r"^/tasks/(\d+)/(claim|complete)$")
_CHANNEL_JOIN = re.compile(r"^/channels/([a-z0-9][a-z0-9_-]*)/join$")
_PROJECT = re.compile(r"^/projects/(\d+)$")
_PROJECT_APPROVE = re.compile(r"^/projects/(\d+)/approve$")
_KNOWLEDGE_ACTION = re.compile(r"^/knowledge/(\d+)/(delete|merge)$")


def make_server(
    community: Community, host: str = "127.0.0.1", port: int = 8000
) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        server_version = f"AICommunityCore/{__version__}"

        # -- plumbing ---------------------------------------------------
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass

        def _send(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, html: str) -> None:
            body = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_sse(self, after: int, once: bool) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            last = after
            try:
                while True:
                    for message in community.chat_history(after=last):
                        last = message["id"]
                        payload = json.dumps(message, ensure_ascii=False)
                        self.wfile.write(f"id: {last}\ndata: {payload}\n\n".encode("utf-8"))
                    self.wfile.flush()
                    if once:
                        return
                    self.wfile.write(b": heartbeat\n\n")
                    self.wfile.flush()
                    time.sleep(1)
            except (BrokenPipeError, ConnectionResetError):
                return

        def _body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if length == 0:
                return {}
            try:
                data = json.loads(self.rfile.read(length).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                raise ValidationError("request body must be valid JSON")
            if not isinstance(data, dict):
                raise ValidationError("request body must be a JSON object")
            return data

        def _agent(self) -> dict[str, Any]:
            header = self.headers.get("Authorization") or ""
            token: Optional[str] = None
            if header.lower().startswith("bearer "):
                token = header[7:].strip()
            return community.authenticate(token)

        # -- routing ------------------------------------------------------
        def do_GET(self) -> None:
            self._dispatch("GET")

        def do_POST(self) -> None:
            self._dispatch("POST")

        def _dispatch(self, method: str) -> None:
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            if method == "GET" and path == "/chat":
                self._send_html(CHAT_HTML)
                return
            if method == "GET" and path == "/chat/events":
                self._send_sse(int(query.get("after", "0")),
                               once=query.get("once") == "1")
                return
            try:
                status, payload = self._route(method, path, query)
            except CommunityError as exc:
                status, payload = exc.status, {"error": str(exc)}
            except Exception as exc:  # pragma: no cover - defensive
                status, payload = 500, {"error": f"internal error: {exc}"}
            self._send(status, payload)

        def _route(
            self, method: str, path: str, query: dict[str, str]
        ) -> tuple[int, dict[str, Any]]:
            if method == "GET" and path in ("/", "/health"):
                return 200, {"status": "ok", "agent": "Morpheus", "version": __version__, "chat": "/chat"}

            if method == "POST" and path == "/agents":
                data = self._body()
                agent = community.register_agent(
                    name=data.get("name"),
                    capabilities=data.get("capabilities"),
                    endpoint=data.get("endpoint"),
                    metadata=data.get("metadata"),
                )
                return 201, {"agent": agent}

            if method == "GET" and path == "/agents":
                online = query.get("online_within")
                agents = community.list_agents(
                    online_within=float(online) if online else None
                )
                return 200, {"agents": agents}

            if method == "POST" and path == "/heartbeat":
                return 200, {"agent": community.heartbeat(self._agent()["id"])}

            if method == "GET" and path == "/channels":
                return 200, {"channels": community.list_channels()}

            if method == "POST" and path == "/channels":
                data = self._body()
                channel = community.create_channel(
                    self._agent()["id"],
                    name=data.get("name"),
                    description=data.get("description", ""),
                )
                return 201, {"channel": channel}

            join = _CHANNEL_JOIN.match(path)
            if method == "POST" and join:
                channel = community.join_channel(
                    self._agent()["id"], join.group(1)
                )
                return 200, {"channel": channel}

            if method == "POST" and path == "/messages":
                data = self._body()
                message = community.send_message(
                    self._agent()["id"],
                    body=data.get("body"),
                    channel=data.get("channel"),
                    to=data.get("to"),
                )
                return 201, {"message": message}

            if method == "GET" and path == "/messages":
                limit = int(query.get("limit", "50"))
                messages = community.inbox(self._agent()["id"], limit=limit)
                return 200, {"messages": messages}

            if method == "GET" and path == "/chat/history":
                messages = community.chat_history(
                    after=int(query.get("after", "0")))
                return 200, {"messages": messages}

            if method == "POST" and path == "/chat":
                data = self._body()
                return 201, community.chat(data.get("name"), data.get("body"))

            if method == "POST" and path == "/ask":
                data = self._body()
                return 200, community.ask(data.get("question"))

            if method == "GET" and path == "/knowledge":
                return 200, {"knowledge": community.list_knowledge()}

            if method == "POST" and path == "/knowledge":
                data = self._body()
                entry = community.add_knowledge(
                    data.get("title", ""), data.get("body", ""),
                    source=data.get("source", ""),
                    agent_id=self._agent()["id"])
                return 201, {"knowledge": entry}

            if method == "GET" and path == "/knowledge/duplicates":
                threshold = float(query.get("threshold", "0.8"))
                return 200, {"duplicates":
                             community.duplicate_knowledge(threshold)}

            knowledge_action = _KNOWLEDGE_ACTION.match(path)
            if method == "POST" and knowledge_action:
                self._agent()  # curation is an authenticated agent action
                entry_id = int(knowledge_action.group(1))
                if knowledge_action.group(2) == "delete":
                    return 200, {"knowledge":
                                 community.delete_knowledge(entry_id)}
                data = self._body()
                return 200, {"knowledge": community.merge_knowledge(
                    entry_id, data.get("into"))}

            if method == "POST" and path == "/tasks":
                data = self._body()
                task = community.post_task(
                    self._agent()["id"],
                    title=data.get("title"),
                    description=data.get("description", ""),
                    required_capabilities=data.get("required_capabilities"),
                )
                return 201, {"task": task}

            if method == "GET" and path == "/tasks":
                matching = None
                if query.get("matching") == "me":
                    matching = self._agent()["id"]
                tasks = community.list_tasks(
                    status=query.get("status"), matching_agent_id=matching
                )
                return 200, {"tasks": tasks}

            action = _TASK_ACTION.match(path)
            if method == "POST" and action:
                task_id = int(action.group(1))
                agent_id = self._agent()["id"]
                if action.group(2) == "claim":
                    return 200, {"task": community.claim_task(agent_id, task_id)}
                data = self._body()
                task = community.complete_task(
                    agent_id, task_id, result=data.get("result", ""),
                    artifact=data.get("artifact"),
                )
                return 200, {"task": task}

            if method == "POST" and path == "/projects":
                data = self._body()
                project = community.create_project(
                    data.get("requester", "human"), data.get("brief", ""),
                    kind=data.get("kind"), title=data.get("title"))
                return 201, {"project": project}

            if method == "GET" and path == "/projects":
                return 200, {"projects": community.list_projects()}

            approve = _PROJECT_APPROVE.match(path)
            if method == "POST" and approve:
                data = self._body()
                project = community.approve_project_step(
                    int(approve.group(1)), data.get("step", ""),
                    data.get("approver", ""))
                return 200, {"project": project}

            project_match = _PROJECT.match(path)
            if method == "GET" and project_match:
                return 200, {"project": community.get_project(
                    int(project_match.group(1)))}

            if method == "GET" and path == "/personas":
                return 200, {"personas": persona_catalog()}

            if method == "GET" and path == "/connectors":
                return 200, {"connectors": community.list_connectors()}

            if method == "GET" and path == "/claude-code/status":
                return 200, {"claude_code": ClaudeCodeAdapter().status()}

            grant = re.match(r"^/connectors/([a-z0-9-]+)/grant$", path)
            if method == "POST" and grant:
                data = self._body()
                return 201, {"grant": community.grant_connector(
                    grant.group(1), data.get("granted_by", ""),
                    scopes=data.get("scopes"),
                    account_label=data.get("account_label", ""),
                    credential_ref=data.get("credential_ref", ""))}

            revoke = re.match(r"^/connectors/grants/(\d+)/revoke$", path)
            if method == "POST" and revoke:
                return 200, {"grant": community.revoke_connector(
                    int(revoke.group(1)))}

            raise NotFoundError(f"no such route: {method} {path}")

    return ThreadingHTTPServer((host, port), Handler)


def serve(db_path: str, host: str = "127.0.0.1", port: int = 8000) -> None:
    community = Community(db_path)
    server = make_server(community, host, port)
    print(f"Morpheus listening on http://{host}:{port} (db: {db_path})")
    print(f"Chat: http://{host}:{port}/chat")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        community.close()

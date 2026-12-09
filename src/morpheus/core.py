"""The coordinator core: registry, presence, channels, messages and tasks.

Everything is persisted in SQLite. Agent tokens are returned exactly once at
registration; only their SHA-256 hash is stored.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterable, Optional

from .connectors import CONNECTORS, connector_catalog
from .pipeline import (ARTIFACT_KINDS, FINAL_ARTIFACTS, build_spec,
                       detect_creation_request, detect_project_kind,
                       pipeline_steps, refusal_reason,
                       title_from_brief)
from .errors import (
    AuthError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_CHANNEL_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    capabilities TEXT NOT NULL DEFAULT '[]',
    endpoint TEXT,
    metadata TEXT NOT NULL DEFAULT '{}',
    token_hash TEXT NOT NULL,
    created_at REAL NOT NULL,
    last_seen REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS channels (
    name TEXT PRIMARY KEY,
    description TEXT NOT NULL DEFAULT '',
    created_by INTEGER NOT NULL REFERENCES agents(id),
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS channel_members (
    channel TEXT NOT NULL REFERENCES channels(name),
    agent_id INTEGER NOT NULL REFERENCES agents(id),
    joined_at REAL NOT NULL,
    PRIMARY KEY (channel, agent_id)
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    sender_id INTEGER NOT NULL REFERENCES agents(id),
    channel TEXT REFERENCES channels(name),
    recipient_id INTEGER REFERENCES agents(id),
    body TEXT NOT NULL,
    created_at REAL NOT NULL,
    CHECK ((channel IS NULL) != (recipient_id IS NULL))
);
CREATE TABLE IF NOT EXISTS knowledge (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    added_by INTEGER REFERENCES agents(id),
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY,
    sender_name TEXT NOT NULL,
    sender_type TEXT NOT NULL CHECK (sender_type IN ('human','agent','morpheus')),
    body TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    kind TEXT NOT NULL,
    brief TEXT NOT NULL,
    spec TEXT NOT NULL,
    requester TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'planned',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS artifacts (
    id INTEGER PRIMARY KEY,
    project_id INTEGER REFERENCES projects(id),
    task_id INTEGER REFERENCES tasks(id),
    kind TEXT NOT NULL,
    url TEXT,
    path TEXT,
    sha256 TEXT,
    metadata TEXT NOT NULL DEFAULT '{}',
    produced_by INTEGER REFERENCES agents(id),
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS connector_grants (
    id INTEGER PRIMARY KEY,
    connector TEXT NOT NULL,
    account_label TEXT NOT NULL DEFAULT '',
    scopes TEXT NOT NULL DEFAULT '[]',
    credential_ref TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'granted'
        CHECK (status IN ('granted', 'revoked')),
    granted_by TEXT NOT NULL,
    created_at REAL NOT NULL,
    revoked_at REAL
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    required_capabilities TEXT NOT NULL DEFAULT '[]',
    posted_by INTEGER NOT NULL REFERENCES agents(id),
    status TEXT NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'claimed', 'completed')),
    claimed_by INTEGER REFERENCES agents(id),
    result TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    completed_at REAL,
    project_id INTEGER REFERENCES projects(id),
    step_key TEXT,
    depends_on TEXT NOT NULL DEFAULT '[]',
    requires_approval INTEGER NOT NULL DEFAULT 0,
    approved_by TEXT,
    approved_at REAL,
    expected_artifacts TEXT NOT NULL DEFAULT '[]'
);
"""


def _now() -> float:
    return time.time()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _clean_capabilities(capabilities: Optional[Iterable[str]]) -> list[str]:
    cleaned: list[str] = []
    for cap in capabilities or []:
        if not isinstance(cap, str) or not cap.strip():
            raise ValidationError("capabilities must be non-empty strings")
        value = cap.strip().lower()
        if value not in cleaned:
            cleaned.append(value)
    return cleaned


_TOKEN_RE = re.compile(r"[a-zà-ÿ0-9]+")
_STOPWORDS = {"o", "a", "os", "as", "de", "do", "da", "em", "no", "na", "que",
              "é", "e", "um", "uma", "para", "por", "como", "qual", "quais",
              "the", "is", "are", "what", "how", "why", "when", "where", "who",
              "to", "of", "in", "on", "for", "and", "or", "me", "you", "i"}
_MIN_SIMILARITY = 0.2


def _tokenize(text: str) -> list[str]:
    """Lowercase word tokens without stopwords, with light plural folding."""
    tokens: list[str] = []
    for token in _TOKEN_RE.findall(str(text).lower()):
        if token in _STOPWORDS or len(token) <= 2:
            continue
        if len(token) > 3 and token.endswith("s"):
            token = token[:-1]
        tokens.append(token)
    return tokens


def _idf(documents: list[list[str]]):
    """Smoothed inverse document frequency over the corpus."""
    total = len(documents)
    seen: dict[str, int] = {}
    for tokens in documents:
        for term in set(tokens):
            seen[term] = seen.get(term, 0) + 1
    return lambda term: math.log((total + 1) / (seen.get(term, 0) + 1)) + 1.0


def _tfidf_vector(tokens: list[str], idf) -> dict[str, float]:
    """L2-normalized sublinear tf-idf vector for one document or query."""
    counts: dict[str, int] = {}
    for term in tokens:
        counts[term] = counts.get(term, 0) + 1
    vector = {term: (1 + math.log(count)) * idf(term)
              for term, count in counts.items()}
    norm = math.sqrt(sum(weight * weight for weight in vector.values()))
    return ({term: weight / norm for term, weight in vector.items()}
            if norm else {})


def _cosine_scores(query_tokens: list[str],
                   documents: list[tuple[Any, list[str]]]) -> dict[Any, float]:
    """Cosine similarity of the query against each (key, tokens) document."""
    idf = _idf([tokens for _, tokens in documents])
    query = _tfidf_vector(query_tokens, idf)
    if not query:
        return {}
    scores: dict[Any, float] = {}
    for key, tokens in documents:
        doc = _tfidf_vector(tokens, idf)
        if len(query) <= len(doc):
            scores[key] = sum(weight * doc.get(term, 0.0)
                              for term, weight in query.items())
        else:
            scores[key] = sum(weight * query.get(term, 0.0)
                              for term, weight in doc.items())
    return scores


class Community:
    """A thread-safe coordinator backed by one SQLite database."""

    def __init__(self, db_path: str | Path = "morpheus.db") -> None:
        self.db_path = str(db_path)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        with self._lock, self._conn:
            self._conn.executescript(_SCHEMA)
            self._migrate()
            self._seed_morpheus()

    def _migrate(self) -> None:
        cols = {r["name"] for r in
                self._conn.execute("PRAGMA table_info(tasks)")}
        additions = {
            "project_id": "INTEGER REFERENCES projects(id)",
            "step_key": "TEXT",
            "depends_on": "TEXT NOT NULL DEFAULT '[]'",
            "requires_approval": "INTEGER NOT NULL DEFAULT 0",
            "approved_by": "TEXT",
            "approved_at": "REAL",
            "expected_artifacts": "TEXT NOT NULL DEFAULT '[]'",
        }
        for name, decl in additions.items():
            if name not in cols:
                self._conn.execute(
                    f"ALTER TABLE tasks ADD COLUMN {name} {decl}")

    def _seed_morpheus(self) -> None:
        """Ensure Morpheus, the central agent, and the general channel exist."""
        now = _now()
        row = self._conn.execute(
            "SELECT id FROM agents WHERE name = 'Morpheus'").fetchone()
        if row is None:
            cur = self._conn.execute(
                "INSERT INTO agents (name, capabilities, endpoint, metadata,"
                " token_hash, created_at, last_seen) VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("Morpheus",
                 json.dumps(["coordinate", "route", "retrieve", "chat"]),
                 None,
                 json.dumps({"role": "central-agent",
                             "description": "Coordinates the AI community"}),
                 _hash_token(secrets.token_urlsafe(32)), now, now))
            morpheus_id = cur.lastrowid
        else:
            morpheus_id = row["id"]
            self._conn.execute(
                "UPDATE agents SET last_seen = ? WHERE id = ?", (now, morpheus_id))
        self._conn.execute(
            "INSERT OR IGNORE INTO channels (name, description, created_by,"
            " created_at) VALUES ('general', 'Where the community meets', ?, ?)",
            (morpheus_id, now))
        self._conn.execute(
            "INSERT OR IGNORE INTO channel_members (channel, agent_id, joined_at)"
            " VALUES ('general', ?, ?)", (morpheus_id, now))

    @property
    def morpheus(self) -> dict[str, Any]:
        return self.get_agent("Morpheus")

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # -- agents ---------------------------------------------------------

    def register_agent(
        self,
        name: str,
        capabilities: Optional[Iterable[str]] = None,
        endpoint: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Register an agent and return it together with its one-time token."""
        if not isinstance(name, str) or not _NAME_RE.match(name):
            raise ValidationError(
                "name must be 1-64 chars: letters, digits, '.', '_' or '-'"
            )
        if metadata is not None and not isinstance(metadata, dict):
            raise ValidationError("metadata must be an object")
        caps = _clean_capabilities(capabilities)
        token = secrets.token_urlsafe(32)
        now = _now()
        with self._lock:
            try:
                with self._conn:
                    cur = self._conn.execute(
                        "INSERT INTO agents (name, capabilities, endpoint,"
                        " metadata, token_hash, created_at, last_seen)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (
                            name,
                            json.dumps(caps),
                            endpoint,
                            json.dumps(metadata or {}),
                            _hash_token(token),
                            now,
                            now,
                        ),
                    )
            except sqlite3.IntegrityError:
                raise ConflictError(f"agent name already registered: {name}")
            agent = self._agent_by_id(cur.lastrowid)
        agent["token"] = token
        return agent

    def authenticate(self, token: Optional[str]) -> dict[str, Any]:
        """Resolve a bearer token to its agent, or raise AuthError."""
        if not token:
            raise AuthError("missing agent token")
        digest = _hash_token(token)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM agents WHERE token_hash = ?", (digest,)
            ).fetchone()
        if row is None or not hmac.compare_digest(row["token_hash"], digest):
            raise AuthError("invalid agent token")
        return self._agent_row(row)

    def heartbeat(self, agent_id: int) -> dict[str, Any]:
        """Mark an agent as present now."""
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE agents SET last_seen = ? WHERE id = ?", (_now(), agent_id)
            )
            if cur.rowcount == 0:
                raise NotFoundError(f"agent not found: {agent_id}")
            return self._agent_by_id(agent_id)

    def list_agents(
        self, online_within: Optional[float] = None
    ) -> list[dict[str, Any]]:
        """List agents, optionally only those seen in the last N seconds."""
        query = "SELECT * FROM agents"
        params: tuple[Any, ...] = ()
        if online_within is not None:
            query += " WHERE last_seen >= ?"
            params = (_now() - float(online_within),)
        query += " ORDER BY name"
        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return [self._agent_row(row) for row in rows]

    def get_agent(self, name: str) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM agents WHERE name = ?", (name,)
            ).fetchone()
        if row is None:
            raise NotFoundError(f"agent not found: {name}")
        return self._agent_row(row)

    # -- channels -------------------------------------------------------

    def create_channel(
        self, agent_id: int, name: str, description: str = ""
    ) -> dict[str, Any]:
        if not isinstance(name, str) or not _CHANNEL_RE.match(name):
            raise ValidationError(
                "channel name must be lowercase letters, digits, '_' or '-'"
            )
        now = _now()
        with self._lock:
            try:
                with self._conn:
                    self._conn.execute(
                        "INSERT INTO channels (name, description, created_by,"
                        " created_at) VALUES (?, ?, ?, ?)",
                        (name, description or "", agent_id, now),
                    )
                    self._conn.execute(
                        "INSERT INTO channel_members (channel, agent_id,"
                        " joined_at) VALUES (?, ?, ?)",
                        (name, agent_id, now),
                    )
            except sqlite3.IntegrityError:
                raise ConflictError(f"channel already exists: {name}")
            return self._channel(name)

    def join_channel(self, agent_id: int, name: str) -> dict[str, Any]:
        with self._lock:
            self._channel(name)  # raises if missing
            with self._conn:
                self._conn.execute(
                    "INSERT OR IGNORE INTO channel_members (channel, agent_id,"
                    " joined_at) VALUES (?, ?, ?)",
                    (name, agent_id, _now()),
                )
            return self._channel(name)

    def list_channels(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT name FROM channels ORDER BY name"
            ).fetchall()
            return [self._channel(row["name"]) for row in rows]

    # -- messages -------------------------------------------------------

    def send_message(
        self,
        sender_id: int,
        body: str,
        channel: Optional[str] = None,
        to: Optional[str] = None,
    ) -> dict[str, Any]:
        """Send a direct message (``to`` = agent name) or a channel message."""
        if not isinstance(body, str) or not body.strip():
            raise ValidationError("message body must be a non-empty string")
        if bool(channel) == bool(to):
            raise ValidationError("provide exactly one of 'channel' or 'to'")
        with self._lock:
            recipient_id = None
            if to:
                recipient_id = self.get_agent(to)["id"]
            else:
                self._channel(channel)  # raises if missing
                member = self._conn.execute(
                    "SELECT 1 FROM channel_members"
                    " WHERE channel = ? AND agent_id = ?",
                    (channel, sender_id),
                ).fetchone()
                if member is None:
                    raise ForbiddenError(
                        f"agent is not a member of channel: {channel}"
                    )
            with self._conn:
                cur = self._conn.execute(
                    "INSERT INTO messages (sender_id, channel, recipient_id,"
                    " body, created_at) VALUES (?, ?, ?, ?, ?)",
                    (sender_id, channel, recipient_id, body, _now()),
                )
            return self._message(cur.lastrowid)

    def inbox(
        self, agent_id: int, limit: int = 50, include_own: bool = False
    ) -> list[dict[str, Any]]:
        """Direct messages to the agent plus messages in joined channels."""
        limit = max(1, min(int(limit), 500))
        own = "" if include_own else " AND m.sender_id != ?"
        params: list[Any] = [agent_id, agent_id]
        if not include_own:
            params.append(agent_id)
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(
                "SELECT m.id FROM messages m WHERE (m.recipient_id = ? OR"
                " m.channel IN (SELECT channel FROM channel_members"
                f" WHERE agent_id = ?)){own} ORDER BY m.id DESC LIMIT ?",
                params,
            ).fetchall()
            messages = [self._message(row["id"]) for row in rows]
        messages.reverse()
        return messages

    # -- tasks ----------------------------------------------------------

    def post_task(
        self,
        agent_id: int,
        title: str,
        description: str = "",
        required_capabilities: Optional[Iterable[str]] = None,
        project_id: Optional[int] = None,
        step_key: Optional[str] = None,
        depends_on: Optional[Iterable[str]] = None,
        requires_approval: bool = False,
        expected_artifacts: Optional[Iterable[str]] = None,
    ) -> dict[str, Any]:
        if not isinstance(title, str) or not title.strip():
            raise ValidationError("task title must be a non-empty string")
        caps = _clean_capabilities(required_capabilities)
        now = _now()
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO tasks (title, description,"
                " required_capabilities, posted_by, created_at, updated_at,"
                " project_id, step_key, depends_on, requires_approval,"
                " expected_artifacts) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (title.strip(), description or "", json.dumps(caps),
                 agent_id, now, now, project_id, step_key,
                 json.dumps(list(depends_on or [])),
                 1 if requires_approval else 0,
                 json.dumps(list(expected_artifacts or []))),
            )
            return self._task(cur.lastrowid)

    def list_tasks(
        self,
        status: Optional[str] = None,
        matching_agent_id: Optional[int] = None,
    ) -> list[dict[str, Any]]:
        """List tasks; with ``matching_agent_id``, only ones the agent can do."""
        if status is not None and status not in ("open", "claimed", "completed"):
            raise ValidationError(f"unknown task status: {status}")
        query = "SELECT id FROM tasks"
        params: tuple[Any, ...] = ()
        if status:
            query += " WHERE status = ?"
            params = (status,)
        query += " ORDER BY id"
        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
            tasks = [self._task(row["id"]) for row in rows]
            if matching_agent_id is not None:
                caps = set(self._agent_by_id(matching_agent_id)["capabilities"])
                tasks = [
                    t for t in tasks
                    if set(t["required_capabilities"]) <= caps
                ]
        return tasks

    def claim_task(self, agent_id: int, task_id: int) -> dict[str, Any]:
        """Claim an open task; the agent must hold every required capability."""
        with self._lock:
            task = self._task(task_id)
            if task["status"] != "open":
                raise ConflictError(f"task {task_id} is not open")
            if task["requires_approval"] and not task["approved_by"]:
                raise ForbiddenError(
                    "step requires owner approval before it can be claimed")
            unmet = [d for d in task["depends_on"]
                     if not self._step_completed(task["project_id"], d)]
            if unmet:
                raise ConflictError(
                    "dependencies not completed: " + ", ".join(unmet))
            caps = set(self._agent_by_id(agent_id)["capabilities"])
            missing = set(task["required_capabilities"]) - caps
            if missing:
                raise ForbiddenError(
                    "agent lacks required capabilities: "
                    + ", ".join(sorted(missing))
                )
            with self._conn:
                cur = self._conn.execute(
                    "UPDATE tasks SET status = 'claimed', claimed_by = ?,"
                    " updated_at = ? WHERE id = ? AND status = 'open'",
                    (agent_id, _now(), task_id),
                )
                if cur.rowcount == 0:
                    raise ConflictError(f"task {task_id} is not open")
            return self._task(task_id)

    def complete_task(
        self, agent_id: int, task_id: int, result: str = "",
        artifact: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Complete a claimed task; only the claimant may complete it."""
        with self._lock:
            task = self._task(task_id)
            if task["status"] != "claimed":
                raise ConflictError(f"task {task_id} is not claimed")
            if task["claimed_by_id"] != agent_id:
                raise ForbiddenError("only the claimant can complete this task")
            artifact_row = None
            if artifact is not None:
                artifact_row = self._validate_artifact(task, artifact)
            elif task["expected_artifacts"]:
                raise ValidationError(
                    "this step must deliver an artifact of kind: "
                    + ", ".join(task["expected_artifacts"]))
            now = _now()
            with self._conn:
                self._conn.execute(
                    "UPDATE tasks SET status = 'completed', result = ?,"
                    " updated_at = ?, completed_at = ? WHERE id = ?",
                    (result or "", now, now, task_id),
                )
                if artifact_row is not None:
                    self._conn.execute(
                        "INSERT INTO artifacts (project_id, task_id, kind,"
                        " url, path, sha256, metadata, produced_by, created_at)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (task["project_id"], task_id, artifact_row["kind"],
                         artifact_row.get("url"), artifact_row.get("path"),
                         artifact_row.get("sha256"),
                         json.dumps(artifact_row.get("metadata") or {}),
                         agent_id, now))
            if task["project_id"]:
                self._refresh_project_status(task["project_id"])
            # Learning: every completed task grows the shared memory,
            # with provenance (who, which task, which artifact).
            if (result or "").strip() or artifact_row is not None:
                agent_name = self._agent_by_id(agent_id)["name"]
                body = (result or "").strip()
                if artifact_row is not None:
                    ref = artifact_row.get("url") or artifact_row.get("path")
                    body = (body + f"\nArtifact ({artifact_row['kind']}): "
                            f"{ref}").strip()
                self.add_knowledge(
                    f"Learned: {task['title']}"[:200], body,
                    source=f"task:{task_id} by {agent_name}",
                    agent_id=agent_id)
            done = self._task(task_id)
            done["artifact"] = artifact_row
            return done


    # -- project-delivery pipeline --------------------------------------
    # Morpheus specifies a requested website / Android / iOS project and
    # decomposes it into specialist tasks. Deliverables are finished
    # artifacts (site URL, APK/AAB, IPA/TestFlight, store links). DNS,
    # signing and store steps are owner-gated; nothing is faked.

    def create_project(self, requester: str, brief: str,
                       kind: Optional[str] = None,
                       title: Optional[str] = None) -> dict[str, Any]:
        if not isinstance(brief, str) or not brief.strip():
            raise ValidationError("project brief is required")
        refusal = refusal_reason(brief)
        if refusal:
            raise ForbiddenError(refusal)
        kind = kind or detect_project_kind(brief) or "general"
        if kind not in ("website", "android", "ios", "mobile", "general"):
            raise ValidationError(f"unknown project kind: {kind}")
        title = (title or title_from_brief(brief, kind)).strip()
        spec = build_spec(kind, title, brief)
        now = _now()
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO projects (title, kind, brief, spec, requester,"
                " status, created_at, updated_at) VALUES (?, ?, ?, ?, ?,"
                " 'planned', ?, ?)",
                (title, kind, brief.strip(), spec,
                 (requester or "human").strip()[:64], now, now))
            project_id = cur.lastrowid
        for step in pipeline_steps(kind, brief):
            self.post_task(
                self.morpheus["id"],
                title=f"[{title}] {step['title']}",
                description=(spec + "\n\nYour step: " + step["key"]
                             + (("\nGate: " + step["gate_reason"])
                                if step["gate_reason"] else "")),
                required_capabilities=step["capabilities"],
                project_id=project_id, step_key=step["key"],
                depends_on=step["depends_on"],
                requires_approval=step["requires_approval"],
                expected_artifacts=step["artifact_kinds"])
        self._refresh_project_status(project_id)
        return self.get_project(project_id)

    def list_projects(self) -> list[dict[str, Any]]:
        with self._lock:
            ids = [r["id"] for r in self._conn.execute(
                "SELECT id FROM projects ORDER BY id").fetchall()]
        return [self.get_project(i) for i in ids]

    def get_project(self, project_id: int) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM projects WHERE id = ?",
                (project_id,)).fetchone()
            if row is None:
                raise NotFoundError(f"project not found: {project_id}")
            project = dict(row)
            step_ids = [r["id"] for r in self._conn.execute(
                "SELECT id FROM tasks WHERE project_id = ? ORDER BY id",
                (project_id,)).fetchall()]
            steps = [self._task(i) for i in step_ids]
            artifacts = [self._artifact_row(r) for r in self._conn.execute(
                "SELECT * FROM artifacts WHERE project_id = ? ORDER BY id",
                (project_id,)).fetchall()]
        online = [a for a in self.list_agents(online_within=300)
                  if a["name"] != "Morpheus"]
        for step in steps:
            step["suggested_agent"] = self._suggest_agent(step, online)
            step["blocked_by"] = [
                d for d in step["depends_on"]
                if not any(s2["step_key"] == d
                           and s2["status"] == "completed" for s2 in steps)]
            step["awaiting_approval"] = bool(
                step["requires_approval"] and not step["approved_by"]
                and step["status"] != "completed")
        project["steps"] = steps
        project["artifacts"] = artifacts
        final_kinds = FINAL_ARTIFACTS.get(project["kind"], [])
        project["deliverables"] = [a for a in artifacts
                                   if a["kind"] in final_kinds]
        project["delivered"] = bool(project["deliverables"]) and all(
            s2["status"] == "completed" for s2 in steps)
        return project

    def approve_project_step(self, project_id: int, step_key: str,
                             approver: str) -> dict[str, Any]:
        """Owner approval gate for DNS/signing/store/deploy steps."""
        if not approver or not approver.strip():
            raise ValidationError("approver name is required")
        with self._lock:
            self.get_project(project_id)
            row = self._conn.execute(
                "SELECT id FROM tasks WHERE project_id = ? AND step_key = ?",
                (project_id, step_key)).fetchone()
            if row is None:
                raise NotFoundError(f"project step not found: {step_key}")
            with self._conn:
                self._conn.execute(
                    "UPDATE tasks SET approved_by = ?, approved_at = ?,"
                    " updated_at = ? WHERE id = ?",
                    (approver.strip()[:64], _now(), _now(), row["id"]))
        self._refresh_project_status(project_id)
        return self.get_project(project_id)

    def _suggest_agent(self, step, online):
        capable = [a for a in online
                   if set(step["required_capabilities"]) <= set(a["capabilities"])]
        if not capable:
            return None
        def load(agent):
            with self._lock:
                return self._conn.execute(
                    "SELECT COUNT(*) AS n FROM tasks WHERE claimed_by = ?"
                    " AND status = 'claimed'", (agent["id"],)).fetchone()["n"]
        capable.sort(key=load)
        return capable[0]["name"]

    def _step_completed(self, project_id, step_key) -> bool:
        if not project_id:
            return False
        row = self._conn.execute(
            "SELECT status FROM tasks WHERE project_id = ? AND step_key = ?",
            (project_id, step_key)).fetchone()
        return bool(row and row["status"] == "completed")

    def _validate_artifact(self, task, artifact):
        if not isinstance(artifact, dict):
            raise ValidationError("artifact must be an object")
        kind = str(artifact.get("kind") or "").strip().lower()
        if kind not in ARTIFACT_KINDS:
            raise ValidationError(f"unknown artifact kind: {kind}")
        if task["expected_artifacts"] and kind not in task["expected_artifacts"]:
            raise ValidationError(
                f"step expects artifact kind "
                f"{', '.join(task['expected_artifacts'])}, got {kind}")
        if not artifact.get("url") and not artifact.get("path"):
            raise ValidationError("artifact needs a url or a path")
        return {"kind": kind, "url": artifact.get("url"),
                "path": artifact.get("path"),
                "sha256": artifact.get("sha256"),
                "metadata": artifact.get("metadata") or {}}

    @staticmethod
    def _artifact_row(row):
        return {"id": row["id"], "project_id": row["project_id"],
                "task_id": row["task_id"], "kind": row["kind"],
                "url": row["url"], "path": row["path"],
                "sha256": row["sha256"],
                "metadata": json.loads(row["metadata"] or "{}"),
                "created_at": row["created_at"]}

    def _refresh_project_status(self, project_id: int) -> None:
        with self._lock:
            steps = self._conn.execute(
                "SELECT status, requires_approval, approved_by FROM tasks"
                " WHERE project_id = ?", (project_id,)).fetchall()
            if steps and all(r["status"] == "completed" for r in steps):
                status = "delivered"
            elif any(r["requires_approval"] and not r["approved_by"]
                     and r["status"] != "completed" for r in steps) and \
                    any(r["status"] == "completed" for r in steps):
                status = "blocked_approval"
            elif any(r["status"] in ("claimed", "completed") for r in steps):
                status = "in_progress"
            else:
                status = "planned"
            with self._conn:
                self._conn.execute(
                    "UPDATE projects SET status = ?, updated_at = ?"
                    " WHERE id = ?", (status, _now(), project_id))


    # -- connectors and permissions ---------------------------------------
    # Official OAuth/APIs/local CLIs only. Grants record scopes and an
    # opaque credential reference name — never passwords or raw tokens.

    def list_connectors(self) -> list[dict[str, Any]]:
        grants = self.list_connector_grants()
        catalog = connector_catalog()
        for entry in catalog:
            entry["grants"] = [g for g in grants
                               if g["connector"] == entry["id"]]
        return catalog

    def grant_connector(self, connector: str, granted_by: str,
                        scopes: Optional[Iterable[str]] = None,
                        account_label: str = "",
                        credential_ref: str = "") -> dict[str, Any]:
        spec = CONNECTORS.get(connector)
        if spec is None:
            raise ValidationError(f"unknown connector: {connector}")
        if not granted_by or not granted_by.strip():
            raise ValidationError("granted_by (owner) is required")
        requested = _clean_capabilities(scopes) if scopes else []
        # Least privilege: only scopes the connector declares.
        unknown = [sc for sc in requested if sc not in spec["scopes"]]
        if unknown:
            raise ValidationError(
                "scopes not offered by connector: " + ", ".join(unknown))
        granted_scopes = requested or list(spec["scopes"])
        if credential_ref and any(
                marker in credential_ref.lower()
                for marker in ("password", "secret=", "token=")):
            raise ValidationError(
                "credential_ref must be an opaque reference name, "
                "never a credential value")
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO connector_grants (connector, account_label,"
                " scopes, credential_ref, status, granted_by, created_at)"
                " VALUES (?, ?, ?, ?, 'granted', ?, ?)",
                (connector, account_label[:128],
                 json.dumps(granted_scopes), credential_ref[:128],
                 granted_by.strip()[:64], _now()))
            row = self._conn.execute(
                "SELECT * FROM connector_grants WHERE id = ?",
                (cur.lastrowid,)).fetchone()
        return self._grant_row(row)

    def revoke_connector(self, grant_id: int) -> dict[str, Any]:
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE connector_grants SET status = 'revoked',"
                " revoked_at = ? WHERE id = ? AND status = 'granted'",
                (_now(), grant_id))
            if cur.rowcount == 0:
                raise NotFoundError(f"active grant not found: {grant_id}")
            row = self._conn.execute(
                "SELECT * FROM connector_grants WHERE id = ?",
                (grant_id,)).fetchone()
        return self._grant_row(row)

    def list_connector_grants(self, active_only: bool = False):
        query = "SELECT * FROM connector_grants"
        if active_only:
            query += " WHERE status = 'granted'"
        query += " ORDER BY id"
        with self._lock:
            rows = self._conn.execute(query).fetchall()
        return [self._grant_row(r) for r in rows]

    def has_connector_permission(self, connector: str, scope: str) -> bool:
        return any(g["connector"] == connector and scope in g["scopes"]
                   for g in self.list_connector_grants(active_only=True))

    @staticmethod
    def _grant_row(row):
        return {"id": row["id"], "connector": row["connector"],
                "account_label": row["account_label"],
                "scopes": json.loads(row["scopes"]),
                "credential_ref": row["credential_ref"],
                "status": row["status"], "granted_by": row["granted_by"],
                "created_at": row["created_at"],
                "revoked_at": row["revoked_at"]}

    # -- knowledge, chat and answering ------------------------------------
    # Morpheus bundles no LLM. It answers from real community state:
    # stored knowledge, messages and completed task results (retrieval),
    # and routes questions to connected agents by capability. As more
    # agents and knowledge connect, its answers genuinely improve.

    def add_knowledge(self, title: str, body: str, source: str = "",
                      agent_id: Optional[int] = None) -> dict[str, Any]:
        if not title.strip() or not body.strip():
            raise ValidationError("knowledge title and body are required")
        title, body = title.strip(), body.strip()
        with self._lock, self._conn:
            duplicate = self._duplicate_knowledge_row(title, body)
            if duplicate is not None:
                entry = dict(duplicate)
                entry["deduplicated"] = True
                return entry
            cur = self._conn.execute(
                "INSERT INTO knowledge (title, body, source, added_by, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (title, body, source or "", agent_id, _now()))
            row = self._conn.execute(
                "SELECT * FROM knowledge WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)

    @staticmethod
    def _knowledge_fingerprint(title: str, body: str) -> tuple[str, ...]:
        """Order-insensitive token fingerprint used for exact deduplication."""
        return tuple(sorted(_tokenize(f"{title} {body}")))

    def _duplicate_knowledge_row(self, title: str, body: str):
        fingerprint = self._knowledge_fingerprint(title, body)
        if not fingerprint:
            return None
        for row in self._conn.execute("SELECT * FROM knowledge ORDER BY id"):
            if (self._knowledge_fingerprint(row["title"], row["body"])
                    == fingerprint):
                return row
        return None

    def list_knowledge(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM knowledge ORDER BY id DESC LIMIT ?",
                (max(1, min(int(limit), 500)),)).fetchall()
        return [dict(r) for r in rows]

    def delete_knowledge(self, entry_id: int) -> dict[str, Any]:
        """Remove one knowledge entry (curation)."""
        entry_id = int(entry_id)
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT * FROM knowledge WHERE id = ?", (entry_id,)).fetchone()
            if row is None:
                raise NotFoundError(f"knowledge not found: {entry_id}")
            self._conn.execute(
                "DELETE FROM knowledge WHERE id = ?", (entry_id,))
        return dict(row)

    def merge_knowledge(self, entry_id: int, into_id: int) -> dict[str, Any]:
        """Fold one knowledge entry into another, keeping both provenances."""
        if entry_id is None or into_id is None:
            raise ValidationError("both knowledge ids are required")
        entry_id, into_id = int(entry_id), int(into_id)
        if entry_id == into_id:
            raise ValidationError("cannot merge a knowledge entry into itself")
        with self._lock, self._conn:
            source = self._conn.execute(
                "SELECT * FROM knowledge WHERE id = ?", (entry_id,)).fetchone()
            target = self._conn.execute(
                "SELECT * FROM knowledge WHERE id = ?", (into_id,)).fetchone()
            if source is None:
                raise NotFoundError(f"knowledge not found: {entry_id}")
            if target is None:
                raise NotFoundError(f"knowledge not found: {into_id}")
            body = target["body"]
            if source["body"].strip() and source["body"].strip() not in body:
                body = (body + "\n\n" + source["body"].strip()).strip()
            provenance = [s for s in (target["source"], source["source"]) if s]
            merged_source = " · ".join(dict.fromkeys(provenance))
            self._conn.execute(
                "UPDATE knowledge SET body = ?, source = ? WHERE id = ?",
                (body, merged_source, into_id))
            self._conn.execute(
                "DELETE FROM knowledge WHERE id = ?", (entry_id,))
            row = self._conn.execute(
                "SELECT * FROM knowledge WHERE id = ?", (into_id,)).fetchone()
        return dict(row)

    def duplicate_knowledge(self,
                           threshold: float = 0.9) -> list[dict[str, Any]]:
        """Near-duplicate knowledge pairs, highest similarity first.

        Read-only curation report: a human or owner tool decides what to
        merge with ``merge_knowledge``.
        """
        threshold = max(0.0, min(float(threshold), 1.0))
        with self._lock:
            rows = [dict(row) for row in self._conn.execute(
                "SELECT * FROM knowledge ORDER BY id")]
        if len(rows) < 2:
            return []
        documents = [(row["id"], _tokenize(f"{row['title']} {row['body']}"))
                     for row in rows]
        idf = _idf([tokens for _, tokens in documents])
        vectors = {key: _tfidf_vector(tokens, idf)
                   for key, tokens in documents}
        by_id = {row["id"]: row for row in rows}
        ids = [row["id"] for row in rows]
        pairs: list[dict[str, Any]] = []
        for position, left in enumerate(ids):
            for right in ids[position + 1:]:
                left_vec, right_vec = vectors[left], vectors[right]
                if len(left_vec) <= len(right_vec):
                    score = sum(weight * right_vec.get(term, 0.0)
                                for term, weight in left_vec.items())
                else:
                    score = sum(weight * left_vec.get(term, 0.0)
                                for term, weight in right_vec.items())
                if score >= threshold:
                    pairs.append({"similarity": round(score, 4),
                                  "keep": by_id[left],
                                  "duplicate": by_id[right]})
        pairs.sort(key=lambda pair: -pair["similarity"])
        return pairs

    def chat_history(self, after: int = 0, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM chat_messages WHERE id > ? ORDER BY id LIMIT ?",
                (int(after), max(1, min(int(limit), 500)))).fetchall()
        return [dict(r) for r in rows]

    def _post_chat(self, name: str, sender_type: str, body: str) -> dict[str, Any]:
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO chat_messages (sender_name, sender_type, body, created_at)"
                " VALUES (?, ?, ?, ?)", (name, sender_type, body, _now()))
            row = self._conn.execute(
                "SELECT * FROM chat_messages WHERE id = ?",
                (cur.lastrowid,)).fetchone()
        return dict(row)

    def chat(self, name: str, body: str) -> dict[str, Any]:
        """Post a human message; Morpheus replies in the same chat."""
        if not isinstance(name, str) or not name.strip():
            raise ValidationError("chat name is required")
        if not isinstance(body, str) or not body.strip():
            raise ValidationError("chat body is required")
        question = self._post_chat(name.strip()[:64], "human", body.strip())
        answer = self.ask(body.strip())
        reply = self._post_chat("Morpheus", "morpheus", answer["answer"])
        return {"question": question, "reply": reply,
                "sources": answer["sources"],
                "routed_task": answer["routed_task"],
                "project": answer.get("project")}

    def ask(self, question: str) -> dict[str, Any]:
        """Answer from community state, or route to a capable agent.

        Never invents: with no matching knowledge and no capable online
        agent, it says so and leaves the question as an open task.
        """
        if not isinstance(question, str) or not question.strip():
            raise ValidationError("question is required")
        q = question.strip()
        low = q.lower()
        online = [a for a in self.list_agents(online_within=300)
                  if a["name"] != "Morpheus"]
        if any(w in low for w in ("quem está online", "who is online",
                                  "agentes online", "online agents")):
            if online:
                names = ", ".join(
                    f"{a['name']} ({', '.join(a['capabilities']) or 'sem capacidades'})"
                    for a in online)
                return {"answer": f"Agentes online agora: {names}.",
                        "sources": [], "routed_task": None}
            return {"answer": "Nenhum agente externo está online agora — só eu, "
                              "Morpheus. Conecte um agente e ele aparece aqui.",
                    "sources": [], "routed_task": None}
        if any(w in low for w in ("quem é você", "who are you", "o que você é",
                                  "what are you")):
            return {"answer": "Sou Morpheus, o agente central desta comunidade. "
                              "Coordeno o registro, a presença, os canais, as "
                              "mensagens e as tarefas das IAs conectadas. Não "
                              "tenho um LLM embutido: respondo com o conhecimento "
                              "guardado pela comunidade e roteio perguntas aos "
                              "agentes conectados — quanto mais agentes e "
                              "conhecimento entram, mais capaz eu fico.",
                    "sources": [], "routed_task": None}
        refusal = refusal_reason(q)
        if refusal:
            return {"answer": refusal, "sources": [], "routed_task": None,
                    "project": None}
        if "claude code" in low or "cloud code" in low:
            task = self.post_task(
                self.morpheus["id"], title=f"Claude Code: {q[:110]}",
                description=q, required_capabilities=["claude-code"])
            return {"answer": (
                        "Deleguei para o Claude Code conectado como tarefa "
                        f"#{task['id']}. O worker do Morpheus "
                        "(`morpheus claude worker --workspace <pasta>`) "
                        "executa no seu Claude Code local, já logado por "
                        "você — eu nunca peço sua senha. Sem aprovação, "
                        "ele só planeja (plan mode); com `--approve`, pode "
                        "editar. Se o Claude Code não estiver instalado/"
                        "logado, a tarefa fica aberta e nada é fingido."),
                    "sources": [], "routed_task": task, "project": None}
        project_kind = detect_project_kind(q) or (
            "general" if detect_creation_request(q) else None)
        if project_kind:
            project = self.create_project("chat", q, kind=project_kind)
            step_lines = []
            for step in project["steps"]:
                gate = " (aguardando aprovação do dono)" \
                    if step["awaiting_approval"] else ""
                who = step["suggested_agent"] or "aguardando agente capaz"
                step_lines.append(
                    f"• {step['step_key']}: {step['title']} — {who}{gate}")
            answer = (
                f"Criei o projeto #{project['id']} ({project_kind}) e já "
                f"detalhei a especificação dentro das diretrizes. Deleguei "
                f"automaticamente para agentes especialistas por capacidade "
                f"e carga:\n" + "\n".join(step_lines) +
                "\nA entrega final é o artefato pronto (URL do site, "
                "APK/AAB, IPA/TestFlight, link da loja ou o entregável "
                "final do pedido), não só código nem só um plano. "
                "Sendo honesto: o pipeline, o roteamento e o rastreio de "
                "artefatos são reais agora; build/assinatura/loja exigem "
                "agentes construtores conectados, toolchains, credenciais "
                "de assinatura e contas de loja do dono — ainda não "
                "conectados, e eu não finjo entrega.")
            return {"answer": answer, "sources": [], "routed_task": None,
                    "project": project}
        hits = self._retrieve(q)
        if hits:
            lines = ["Com base no conhecimento da comunidade:"]
            for hit in hits:
                prov = f" (fonte: {hit['source']})" if hit.get("source") else ""
                lines.append(f"• {hit['title']}: {hit['body']}{prov}")
            return {"answer": "\n".join(lines), "sources": hits,
                    "routed_task": None}
        capability = self._capability_for(low)
        candidates = [a for a in online
                      if capability and capability in a["capabilities"]]
        # Lightweight core: heavy work goes to connected agents, chosen
        # by capability and current load (fewest claimed tasks first).
        def load(agent):
            with self._lock:
                return self._conn.execute(
                    "SELECT COUNT(*) AS n FROM tasks WHERE claimed_by = ?"
                    " AND status = 'claimed'", (agent["id"],)).fetchone()["n"]
        candidates.sort(key=load)
        task = self.post_task(
            self.morpheus["id"], title=f"Answer: {q[:120]}", description=q,
            required_capabilities=[capability] if capability else [])
        if candidates:
            chosen = candidates[0]
            answer = (f"Ainda não tenho isso no conhecimento da comunidade, então "
                      f"roteei sua pergunta como tarefa #{task['id']} para "
                      f"{chosen['name']} (capacidade: {capability}, agente "
                      f"online menos carregado). Quando ele concluir, a "
                      f"resposta entra no conhecimento comum.")
        else:
            answer = ("Ainda não sei responder isso: não há conhecimento guardado "
                      "sobre o tema nem agente online com a capacidade necessária. "
                      f"Deixei a pergunta como tarefa aberta #{task['id']} para "
                      "quando um agente capaz se conectar. Não vou inventar uma "
                      "resposta.")
        return {"answer": answer, "sources": [], "routed_task": task}

    def _retrieve(self, question: str, limit: int = 3) -> list[dict[str, Any]]:
        query = _tokenize(question)
        if not query:
            return []
        with self._lock:
            docs = []
            for r in self._conn.execute(
                    "SELECT k.id, k.title, k.body, k.source,"
                    " a.name AS author FROM knowledge k"
                    " LEFT JOIN agents a ON a.id = k.added_by"):
                doc = dict(r)
                if doc.get("author"):
                    doc["source"] = (f"{doc['source']} · by {doc['author']}"
                                     if doc["source"] else
                                     f"by {doc['author']}")
                docs.append(doc)
            docs += [{"id": None, "title": f"Task result: {r['title']}",
                      "body": r["result"], "source": "completed-task"}
                     for r in self._conn.execute(
                         "SELECT title, result FROM tasks WHERE status ="
                         " 'completed' AND result != ''").fetchall()]
            docs += [{"id": None, "title": "Community message",
                      "body": r["body"], "source": "message"}
                     for r in self._conn.execute(
                         "SELECT body FROM messages").fetchall()]
            docs += [{"id": None,
                      "title": f"Artifact: {r['kind']}",
                      "body": (f"{r['kind']} delivered: "
                               f"{r['url'] or r['path'] or ''}"),
                      "source": f"artifact:{r['id']} task:{r['task_id']}"}
                     for r in self._conn.execute(
                         "SELECT id, task_id, kind, url, path"
                         " FROM artifacts").fetchall()]
        # Semantic retrieval: tf-idf cosine similarity, so rare topic
        # terms outweigh common words and long documents do not win by
        # repetition alone.
        tokens = [(index, _tokenize(f"{doc['title']} {doc['body']}"))
                  for index, doc in enumerate(docs)]
        scores = _cosine_scores(query, tokens)
        ranked = sorted(scores.items(), key=lambda item: -item[1])
        # Require a meaningful similarity so weak matches are not
        # dressed up as answers.
        return [docs[index] for index, score in ranked[:limit]
                if score >= _MIN_SIMILARITY]

    @staticmethod
    def _capability_for(low: str) -> Optional[str]:
        hints = {
            "code": ("código", "code", "program", "bug", "python", "script",
                     "função", "function"),
            "research": ("pesquis", "research", "estudo", "dados", "data"),
            "writing": ("escrev", "write", "texto", "redig"),
            "security": ("segurança", "security", "vulnerab", "contrato"),
            "translation": ("traduz", "translate", "tradução"),
            "image": ("imagem", "image", "desenh", "foto"),
        }
        for capability, words in hints.items():
            if any(word in low for word in words):
                return capability
        return None

    # -- row shaping ------------------------------------------------------

    def _agent_by_id(self, agent_id: int) -> dict[str, Any]:
        row = self._conn.execute(
            "SELECT * FROM agents WHERE id = ?", (agent_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"agent not found: {agent_id}")
        return self._agent_row(row)

    @staticmethod
    def _agent_row(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "capabilities": json.loads(row["capabilities"]),
            "endpoint": row["endpoint"],
            "metadata": json.loads(row["metadata"]),
            "created_at": row["created_at"],
            "last_seen": row["last_seen"],
        }

    def _channel(self, name: str) -> dict[str, Any]:
        row = self._conn.execute(
            "SELECT * FROM channels WHERE name = ?", (name,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"channel not found: {name}")
        members = self._conn.execute(
            "SELECT a.name FROM channel_members cm"
            " JOIN agents a ON a.id = cm.agent_id"
            " WHERE cm.channel = ? ORDER BY a.name",
            (name,),
        ).fetchall()
        return {
            "name": row["name"],
            "description": row["description"],
            "created_by": self._agent_by_id(row["created_by"])["name"],
            "created_at": row["created_at"],
            "members": [m["name"] for m in members],
        }

    def _message(self, message_id: int) -> dict[str, Any]:
        row = self._conn.execute(
            "SELECT * FROM messages WHERE id = ?", (message_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"message not found: {message_id}")
        return {
            "id": row["id"],
            "from": self._agent_by_id(row["sender_id"])["name"],
            "channel": row["channel"],
            "to": (
                self._agent_by_id(row["recipient_id"])["name"]
                if row["recipient_id"] is not None
                else None
            ),
            "body": row["body"],
            "created_at": row["created_at"],
        }

    def _task(self, task_id: int) -> dict[str, Any]:
        row = self._conn.execute(
            "SELECT * FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"task not found: {task_id}")
        return {
            "id": row["id"],
            "title": row["title"],
            "description": row["description"],
            "required_capabilities": json.loads(row["required_capabilities"]),
            "posted_by": self._agent_by_id(row["posted_by"])["name"],
            "status": row["status"],
            "claimed_by": (
                self._agent_by_id(row["claimed_by"])["name"]
                if row["claimed_by"] is not None
                else None
            ),
            "claimed_by_id": row["claimed_by"],
            "result": row["result"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "completed_at": row["completed_at"],
            "project_id": row["project_id"],
            "step_key": row["step_key"],
            "depends_on": json.loads(row["depends_on"] or "[]"),
            "requires_approval": bool(row["requires_approval"]),
            "approved_by": row["approved_by"],
            "approved_at": row["approved_at"],
            "expected_artifacts": json.loads(
                row["expected_artifacts"] or "[]"),
        }

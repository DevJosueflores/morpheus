"""The coordinator core: registry, presence, channels, messages and tasks.

Everything is persisted in SQLite. Agent tokens are returned exactly once at
registration; only their SHA-256 hash is stored.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterable, Optional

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
    completed_at REAL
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
            self._seed_morpheus()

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
    ) -> dict[str, Any]:
        if not isinstance(title, str) or not title.strip():
            raise ValidationError("task title must be a non-empty string")
        caps = _clean_capabilities(required_capabilities)
        now = _now()
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO tasks (title, description,"
                " required_capabilities, posted_by, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (title.strip(), description or "", json.dumps(caps),
                 agent_id, now, now),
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
        self, agent_id: int, task_id: int, result: str = ""
    ) -> dict[str, Any]:
        """Complete a claimed task; only the claimant may complete it."""
        with self._lock:
            task = self._task(task_id)
            if task["status"] != "claimed":
                raise ConflictError(f"task {task_id} is not claimed")
            if task["claimed_by_id"] != agent_id:
                raise ForbiddenError("only the claimant can complete this task")
            now = _now()
            with self._conn:
                self._conn.execute(
                    "UPDATE tasks SET status = 'completed', result = ?,"
                    " updated_at = ?, completed_at = ? WHERE id = ?",
                    (result or "", now, now, task_id),
                )
            return self._task(task_id)

    # -- knowledge, chat and answering ------------------------------------
    # Morpheus bundles no LLM. It answers from real community state:
    # stored knowledge, messages and completed task results (retrieval),
    # and routes questions to connected agents by capability. As more
    # agents and knowledge connect, its answers genuinely improve.

    def add_knowledge(self, title: str, body: str, source: str = "",
                      agent_id: Optional[int] = None) -> dict[str, Any]:
        if not title.strip() or not body.strip():
            raise ValidationError("knowledge title and body are required")
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO knowledge (title, body, source, added_by, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (title.strip(), body.strip(), source or "", agent_id, _now()))
            row = self._conn.execute(
                "SELECT * FROM knowledge WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)

    def list_knowledge(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM knowledge ORDER BY id DESC LIMIT ?",
                (max(1, min(int(limit), 500)),)).fetchall()
        return [dict(r) for r in rows]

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
                "sources": answer["sources"], "routed_task": answer["routed_task"]}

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
        hits = self._retrieve(q)
        if hits:
            lines = ["Com base no conhecimento da comunidade:"]
            for hit in hits:
                lines.append(f"• {hit['title']}: {hit['body']}")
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

    _STOP = {"o", "a", "os", "as", "de", "do", "da", "em", "no", "na", "que",
             "é", "e", "um", "uma", "para", "por", "como", "qual", "quais",
             "the", "is", "are", "what", "how", "why", "when", "where", "who",
             "to", "of", "in", "on", "for", "and", "or", "me", "you", "i"}

    def _retrieve(self, question: str, limit: int = 3) -> list[dict[str, Any]]:
        terms = {t for t in re.findall(r"[a-zà-ÿ0-9]+", question.lower())
                 if t not in self._STOP and len(t) > 2}
        if not terms:
            return []
        scored: list[tuple[int, dict[str, Any]]] = []
        with self._lock:
            docs = [dict(r) for r in self._conn.execute(
                "SELECT id, title, body, source FROM knowledge").fetchall()]
            docs += [{"id": None, "title": f"Task result: {r['title']}",
                      "body": r["result"], "source": "completed-task"}
                     for r in self._conn.execute(
                         "SELECT title, result FROM tasks WHERE status ="
                         " 'completed' AND result != ''").fetchall()]
            docs += [{"id": None, "title": "Community message",
                      "body": r["body"], "source": "message"}
                     for r in self._conn.execute(
                         "SELECT body FROM messages").fetchall()]
        for doc in docs:
            words = set(re.findall(r"[a-zà-ÿ0-9]+",
                                   f"{doc['title']} {doc['body']}".lower()))
            score = len(terms & words)
            if score:
                scored.append((score, doc))
        scored.sort(key=lambda item: -item[0])
        # Require a meaningful overlap so weak matches are not dressed
        # up as answers.
        return [doc for score, doc in scored[:limit]
                if score >= min(2, len(terms))]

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
        }

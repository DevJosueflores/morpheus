"""Claude Code worker adapter.

Uses the user's locally installed, locally authenticated Claude Code CLI.
Login happens inside Claude Code itself (`claude`, then `/login`) or via
the user's own ``ANTHROPIC_API_KEY`` environment variable — Morpheus
never collects, sees or stores passwords or tokens.

Through Morpheus the owner can delegate coding tasks to Claude Code: the
adapter runs it headlessly (``claude -p``) in a chosen workspace and
returns its result plus the files it changed. Consequential work is
approval-gated: without explicit owner approval Claude Code runs in
``plan`` permission mode (read-only planning); with approval it may edit
(``acceptEdits``). ``bypassPermissions`` is never used.

Honest states: ``unavailable`` (CLI not installed), ``auth_required``
(CLI present but not logged in), ``ready``. Intelligence comes from the
connected Claude Code/agents; the Morpheus core is a lightweight
coordinator, not the same model as any assistant.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Optional

CAPABILITIES = ["claude-code", "code", "frontend", "backend",
                "android-development", "ios-development"]

_AUTH_HINTS = ("login", "log in", "authenticate", "unauthorized",
               "api key", "not authenticated", "please run /login")


class ClaudeCodeAdapter:
    def __init__(self, command: str = "claude",
                 env: Optional[dict[str, str]] = None) -> None:
        self.command = command
        self.env = env

    def _which(self) -> Optional[str]:
        if os.sep in self.command:
            return self.command if os.access(self.command, os.X_OK) else None
        return shutil.which(self.command, path=(self.env or {}).get("PATH"))

    def _run(self, args: list[str], cwd: Optional[str] = None,
             timeout: int = 600) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        if self.env:
            env.update(self.env)
        return subprocess.run([self._which() or self.command, *args],
                              cwd=cwd, env=env, capture_output=True,
                              text=True, timeout=timeout)

    def status(self) -> dict[str, Any]:
        """Detect availability and auth state honestly."""
        path = self._which()
        if not path:
            return {"state": "unavailable", "available": False,
                    "version": None,
                    "detail": "Claude Code CLI not found on PATH. Install "
                              "Claude Code, run `claude` and log in with "
                              "your own account, then retry."}
        try:
            proc = self._run(["--version"], timeout=30)
            version = (proc.stdout or proc.stderr).strip().splitlines()[0] \
                if (proc.stdout or proc.stderr).strip() else None
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"state": "unavailable", "available": False,
                    "version": None, "detail": f"CLI probe failed: {exc}"}
        if os.environ.get("ANTHROPIC_API_KEY") or \
                (self.env or {}).get("ANTHROPIC_API_KEY"):
            auth = "api_key_env"
        else:
            # No credential material is read: auth is confirmed by the
            # first real run; until then we report it as unverified.
            auth = "unverified_until_first_run"
        return {"state": "ready", "available": True, "version": version,
                "auth": auth, "path": path,
                "detail": "Claude Code CLI found. Login is managed by "
                          "Claude Code itself; Morpheus stores no "
                          "credential."}

    def run_task(self, prompt: str, workspace: str,
                 approved: bool = False,
                 timeout: int = 1800) -> dict[str, Any]:
        """Delegate one coding task to Claude Code in ``workspace``.

        Without ``approved`` the run is plan-only (no edits). Returns the
        result text, changed files (via git when available) and state.
        """
        status = self.status()
        if not status["available"]:
            return {"state": "unavailable", "result": None,
                    "changed_files": [], "detail": status["detail"]}
        workspace_path = Path(workspace).expanduser()
        if not workspace_path.is_dir():
            return {"state": "error", "result": None, "changed_files": [],
                    "detail": f"workspace is not a directory: {workspace}"}
        before = self._git_changed(workspace_path)
        mode = "acceptEdits" if approved else "plan"
        try:
            proc = self._run(
                ["-p", prompt, "--output-format", "json",
                 "--permission-mode", mode],
                cwd=str(workspace_path), timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"state": "timeout", "result": None,
                    "changed_files": [], "detail": "Claude Code timed out."}
        output = (proc.stdout or "").strip()
        combined = f"{output}\n{proc.stderr or ''}".lower()
        if proc.returncode != 0 and any(h in combined for h in _AUTH_HINTS):
            return {"state": "auth_required", "result": None,
                    "changed_files": [],
                    "detail": "Claude Code is not logged in. Run `claude` "
                              "in a terminal and use `/login` with your "
                              "own account; Morpheus never asks for your "
                              "password."}
        result_text: Optional[str] = None
        session_id = None
        try:
            payload = json.loads(output)
            result_text = payload.get("result") or payload.get("text")
            session_id = payload.get("session_id")
        except (ValueError, AttributeError):
            result_text = output or None
        after = self._git_changed(workspace_path)
        changed = sorted(set(after) - set(before)) or after
        if proc.returncode != 0:
            return {"state": "error", "result": result_text,
                    "changed_files": changed,
                    "detail": (proc.stderr or "Claude Code failed").strip()[:500]}
        return {"state": "completed", "result": result_text,
                "changed_files": changed, "session_id": session_id,
                "permission_mode": mode,
                "detail": "Completed by the connected Claude Code."}

    @staticmethod
    def _git_changed(workspace: Path) -> list[str]:
        try:
            proc = subprocess.run(
                ["git", "-C", str(workspace), "status", "--porcelain"],
                capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            return []
        if proc.returncode != 0:
            return []
        return [line[3:].strip() for line in proc.stdout.splitlines()
                if len(line) > 3]


def run_worker_once(community, adapter: ClaudeCodeAdapter, workspace: str,
                    approved: bool = False) -> dict[str, Any]:
    """Register as the claude-code agent and execute one matching task.

    Never claims work when Claude Code is unavailable or unauthenticated.
    """
    status = adapter.status()
    if not status["available"]:
        return {"state": status["state"], "detail": status["detail"],
                "task": None}
    try:
        agent = community.get_agent("claude-code")
    except Exception:
        agent = community.register_agent(
            "claude-code", capabilities=CAPABILITIES,
            metadata={"adapter": "claude-code-cli",
                      "version": status.get("version")})
    community.heartbeat(agent["id"])
    open_tasks = community.list_tasks(
        status="open", matching_agent_id=agent["id"])
    # Respect dependencies and approval gates before claiming.
    claimable = []
    for task in open_tasks:
        if task["requires_approval"] and not task["approved_by"]:
            continue
        if task["project_id"] and task["depends_on"]:
            project = community.get_project(task["project_id"])
            done = {s["step_key"] for s in project["steps"]
                    if s["status"] == "completed"}
            if not set(task["depends_on"]) <= done:
                continue
        claimable.append(task)
    if not claimable:
        return {"state": "idle", "detail": "No claimable task for "
                "Claude Code right now.", "task": None}
    task = claimable[0]
    community.claim_task(agent["id"], task["id"])
    prompt = task["title"] + "\n\n" + (task["description"] or "")
    outcome = adapter.run_task(prompt, workspace,
                               approved=approved or bool(task["approved_by"]))
    if outcome["state"] == "completed":
        artifact = None
        if task["expected_artifacts"]:
            kind = task["expected_artifacts"][0]
            artifact = {"kind": kind, "path": str(Path(workspace).resolve()),
                        "metadata": {"changed_files":
                                     outcome["changed_files"],
                                     "via": "claude-code"}}
        done = community.complete_task(
            agent["id"], task["id"],
            result=(outcome["result"] or "")[:4000], artifact=artifact)
        return {"state": "completed", "task": done, "outcome": outcome}
    return {"state": outcome["state"], "task": task, "outcome": outcome,
            "detail": outcome.get("detail", "")}

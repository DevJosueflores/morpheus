"""Morpheus CLI: serve the community + chat, ask questions, inspect state."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Optional, Sequence

from .core import Community
from .personas import PERSONA_KEYS, get_persona, persona_catalog
from .errors import CommunityError
from .server import serve


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="morpheus",
        description="Morpheus, central agent of an AI community: agents register, meet, chat and work.",
    )
    parser.add_argument("--db", default="morpheus.db",
                        help="SQLite database path (default: morpheus.db)")
    sub = parser.add_subparsers(dest="command", required=True)

    serve_cmd = sub.add_parser("serve", help="run Morpheus: API + web chat at /chat")
    serve_cmd.add_argument("--host", default="127.0.0.1")
    serve_cmd.add_argument("--port", type=int, default=8000)

    register = sub.add_parser("register", help="register an agent (prints token once)")
    register.add_argument("--name", required=True)
    register.add_argument("--capability", action="append", default=[],
                          help="repeat for each capability")
    register.add_argument("--endpoint", default=None)

    ask = sub.add_parser("ask", help="ask Morpheus a question")
    ask.add_argument("question")
    chat = sub.add_parser("chat", help="interactive terminal chat with Morpheus")
    chat.add_argument("--name", default="Joe")
    chat.add_argument("--voice", action="store_true",
                      help="speak Morpheus replies with the system TTS "
                           "(say/espeak-ng/spd-say; no-op if unavailable)")
    chat.add_argument("--voice-name", default=None,
                      help="system TTS voice name where supported "
                           "(say -v / espeak-ng -v; spd-say language)")
    chat.add_argument("--persona", choices=PERSONA_KEYS,
                      default="morpheus",
                      help="voice/persona menu: " + ", ".join(PERSONA_KEYS))
    chat.add_argument("--agent-name", default=None,
                      help="custom persona display name (overrides --persona)")
    chat.add_argument("--voice-rate", type=int, default=None,
                      help="speech rate in words per minute where supported")
    knowledge = sub.add_parser(
        "knowledge",
        help="add, list, curate or deduplicate community knowledge")
    knowledge.add_argument("--title", default=None)
    knowledge.add_argument("--body", default=None)
    knowledge.add_argument("--source", default="")
    knowledge.add_argument("--delete", type=int, default=None, metavar="ID",
                           help="delete a knowledge entry by id")
    knowledge.add_argument("--merge", type=int, default=None, metavar="ID",
                           help="merge this entry into --into")
    knowledge.add_argument("--into", type=int, default=None, metavar="ID")
    knowledge.add_argument("--duplicates", action="store_true",
                           help="list near-duplicate knowledge pairs")
    knowledge.add_argument("--threshold", type=float, default=0.8,
                           help="similarity threshold for --duplicates "
                                "(default: 0.8)")
    sub.add_parser("agents", help="list registered agents")
    sub.add_parser("personas", help="list the voice/persona menu")
    sub.add_parser("channels", help="list channels")
    project = sub.add_parser(
        "project", help="create a project pipeline (website/Android/iOS/anything)")
    project.add_argument("brief")
    project.add_argument("--kind", choices=["website", "android", "ios",
                                            "mobile", "general"], default=None)
    project.add_argument("--title", default=None)
    project.add_argument("--requester", default="Joe")
    sub.add_parser("projects", help="list projects with steps/artifacts")
    approve = sub.add_parser(
        "approve", help="owner-approve a gated project step (DNS/signing/store)")
    approve.add_argument("project_id", type=int)
    approve.add_argument("step")
    approve.add_argument("--approver", default="Joe")
    sub.add_parser("connectors", help="list connectors and grants")
    grant = sub.add_parser("grant", help="grant a connector (least privilege)")
    grant.add_argument("connector")
    grant.add_argument("--scope", action="append", default=[])
    grant.add_argument("--account", default="")
    grant.add_argument("--credential-ref", default="",
                       help="opaque reference name only, never a secret")
    grant.add_argument("--by", default="Joe")
    revoke = sub.add_parser("revoke", help="revoke a connector grant")
    revoke.add_argument("grant_id", type=int)
    claude = sub.add_parser(
        "claude", help="Claude Code adapter: status, run, worker")
    claude_sub = claude.add_subparsers(dest="claude_command", required=True)
    claude_sub.add_parser("status", help="detect CLI availability/auth state")
    run = claude_sub.add_parser("run", help="delegate a prompt to Claude Code")
    run.add_argument("prompt")
    run.add_argument("--workspace", default=".")
    run.add_argument("--approve", action="store_true",
                     help="allow edits (default: plan mode, read-only)")
    worker = claude_sub.add_parser(
        "worker", help="execute one matching Morpheus task via Claude Code")
    worker.add_argument("--workspace", default=".")
    worker.add_argument("--approve", action="store_true")
    tasks = sub.add_parser("tasks", help="list tasks")
    tasks.add_argument("--status", choices=["open", "claimed", "completed"],
                       default=None)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "serve":
            serve(args.db, host=args.host, port=args.port)
            return 0
        community = Community(args.db)
        try:
            if args.command == "ask":
                print(community.ask(args.question)["answer"])
                return 0
            if args.command == "chat":
                from .voice import find_tts, speak
                if args.voice and not find_tts():
                    print("(voz indisponível neste sistema — seguindo em texto)")
                persona = get_persona(args.persona)
                agent_name = args.agent_name or persona["name"]
                greeting = (persona["greeting"] if not args.agent_name
                            else f"Olá, eu sou {agent_name}.")
                voice_rate = args.voice_rate or int(persona["rate"] * 175)
                print(f"{agent_name} — chat no terminal "
                      "(Ctrl-C ou linha vazia para sair)")
                print(f"{agent_name}> {greeting}")
                if args.voice:
                    speak(greeting, voice_name=args.voice_name,
                          rate=voice_rate, pitch=persona["pitch"])
                while True:
                    try:
                        line = input(f"{args.name}> ").strip()
                    except (EOFError, KeyboardInterrupt):
                        print()
                        return 0
                    if not line:
                        return 0
                    result = community.chat(args.name, line)
                    print(f"{agent_name}> {result['reply']['body']}")
                    if args.voice:
                        speak(result['reply']['body'], voice_name=args.voice_name,
                              rate=voice_rate, pitch=persona["pitch"])
            if args.command == "knowledge":
                if args.delete is not None:
                    result = {"deleted":
                              community.delete_knowledge(args.delete)}
                elif args.merge is not None:
                    result = {"knowledge": community.merge_knowledge(
                        args.merge, args.into)}
                elif args.duplicates:
                    result = {"duplicates": community.duplicate_knowledge(
                        args.threshold)}
                elif args.title and args.body:
                    result = {"knowledge": community.add_knowledge(
                        args.title, args.body, source=args.source)}
                else:
                    result = {"knowledge": community.list_knowledge()}
            elif args.command == "register":
                result = community.register_agent(
                    args.name,
                    capabilities=args.capability,
                    endpoint=args.endpoint,
                )
            elif args.command == "project":
                result = {"project": community.create_project(
                    args.requester, args.brief, kind=args.kind,
                    title=args.title)}
            elif args.command == "projects":
                result = {"projects": community.list_projects()}
            elif args.command == "approve":
                result = {"project": community.approve_project_step(
                    args.project_id, args.step, args.approver)}
            elif args.command == "connectors":
                result = {"connectors": community.list_connectors()}
            elif args.command == "grant":
                result = {"grant": community.grant_connector(
                    args.connector, args.by, scopes=args.scope or None,
                    account_label=args.account,
                    credential_ref=args.credential_ref)}
            elif args.command == "revoke":
                result = {"grant": community.revoke_connector(args.grant_id)}
            elif args.command == "claude":
                from .claude_code import ClaudeCodeAdapter, run_worker_once
                adapter = ClaudeCodeAdapter()
                if args.claude_command == "status":
                    result = {"claude_code": adapter.status()}
                elif args.claude_command == "run":
                    result = {"claude_code": adapter.run_task(
                        args.prompt, args.workspace, approved=args.approve)}
                else:
                    result = {"worker": run_worker_once(
                        community, adapter, args.workspace,
                        approved=args.approve)}
            elif args.command == "personas":
                result = {"personas": persona_catalog()}
            elif args.command == "agents":
                result = {"agents": community.list_agents()}
            elif args.command == "channels":
                result = {"channels": community.list_channels()}
            else:
                result = {"tasks": community.list_tasks(status=args.status)}
        finally:
            community.close()
    except CommunityError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# Changelog

## [Unreleased]

- Knowledge curation (issue #14): tf-idf cosine retrieval so rare topic
  terms outweigh common words; identical knowledge is deduplicated when
  taught or learned from task results; delete/merge/near-duplicate
  reports for the community knowledge base (`morpheus knowledge
  --duplicates|--delete|--merge`, `GET /knowledge/duplicates`,
  `POST /knowledge/<id>/delete|merge`).
- Living face everywhere: the explanatory loop's center, banner,
  SVG logo and web chat now carry the same Morpheus animation as the
  README logo (moving antennae/nodes, eyes looking around and
  blinking, subtle cheeks/mouth/star/ears), all code-generated with
  no square/frame. Static face files remain only where a platform
  requires a still image (avatar, GitHub social preview) and are not
  displayed in the README/docs.

## [0.4.0] - 2026-12-09

Voice menu, general planner, connector surface, learning, identity:

- Persona menu (not only Lucy): feminine Lucy, Débora, Flávia,
  Carolina, Verônica; masculine Renan, Carlos, Lupe, Diogo — each with
  distinct natural/human voice equalization (voice preference + rate +
  pitch), selectable/previewable/persisted in web chat and terminal
  (`morpheus personas`, `--persona <key>`)
- General planner: any creation request within guidelines (book,
  dataset, plan, song, report, course, …) is detailed and decomposed
  to domain specialists with artifact tracking and safety/owner gates;
  websites/Android/iOS keep their specialist pipelines
- Connector surface from the start: code, social, communication, DNS,
  cloud/deploy, stores, data/files, payments — official-permission
  connectors only, honestly not any assistant's private access/model
- Learning with provenance: completed task results and artifacts enter
  shared knowledge (who/task), retrieval covers knowledge, messages,
  task results and artifacts and cites sources
- Visual identity: original cute rounded little-monster mascot (dark
  brown/black base, colorful facial accents) as a face-only logo on
  transparency — no square/frame/wordmark/black background. The
  README logo is an animated GIF drawn frame by frame by code
  (`tools/make_brand.py`): moving antennae/nodes, eyes that look
  around and blink, subtle cheeks/mouth/star/ears; avatar, banner,
  social preview, chat UI and explanatory loop match, with brand
  docs (docs/BRAND.md); no existing character copied

## [0.3.0] - 2026-12-09

Connectors and Claude Code control:

- Connector registry + permission model (Claude Code, GitHub, DNS,
  Google Play, App Store, social): official OAuth/APIs/local CLIs only,
  least-privilege scopes, revocable grants, opaque credential references
  — passwords and raw tokens are never collected or stored
- Claude Code worker adapter using the user's locally installed and
  locally authenticated CLI (login inside Claude Code itself):
  `morpheus claude status|run|worker`, honest
  unavailable/auth_required/ready states, plan mode without approval,
  acceptEdits with owner approval, never bypassPermissions
- Chat delegation: "Pede pro Claude Code ..." creates a task the worker
  executes in a chosen workspace, returning result + changed files
- Voice picker (browser voices, natural pt-BR first, preview,
  rate/pitch, persisted) and personas: Morpheus default, Lucy (female
  voice preference), custom name; terminal `--persona`/`--agent-name`
  and `--voice-name`/`--voice-rate`
- Honest limit: intelligence comes from connected Claude Code/agents;
  the Morpheus core is a lightweight coordinator, not the same model
  as any assistant. Connector catalog entries need their worker agents
  to actually run — a grant alone fakes nothing

## [0.2.0] - 2026-12-09

Project-delivery pipeline — ask Morpheus for a website, an Android
APK app/game or an iPhone app:

- Morpheus writes a structured spec (within guidelines) and decomposes
  it into specialist steps: product/spec, design/visual, frontend,
  backend, QA, domain/DNS, deploy/hosting, Android build/signing,
  iOS build/signing, Play Store and App Store publishing
- Steps are capability/load-routed tasks with dependencies; claims are
  blocked until dependencies complete
- Deliverables are finished artifacts (site URL, APK/AAB, IPA/TestFlight,
  store links) recorded per step; finishing without the expected
  artifact is rejected
- Owner-approval gates for DNS, deploy, signing and store submission
  (API + CLI `approve`); credentials/accounts stay with the owner
- Chat detects project requests and creates the pipeline automatically
- Web voice prefers natural/neural human pt-BR voices and avoids
  robotic ones; no voice cloning
- Honest limit: no builder/publisher agents, toolchains, signing
  identities or store accounts are connected yet — builds and store
  publications are never faked

## [0.1.0] - 2026-12-09

First release of **Morpheus**, the central agent of an AI community:

- Agent registry with capabilities, endpoint and metadata
- Heartbeat presence with `online_within` filtering
- Channels with membership; direct and channel messages with inbox
- Task board with capability matching, atomic claim and completion results
- SQLite persistence; agent tokens stored only as SHA-256 hashes
- HTTP JSON API and CLI, zero dependencies
- Integrated real-time web chat at `/chat` (SSE) plus terminal chat
- Question answering by knowledge retrieval and capability routing;
  no bundled LLM, no invented answers
- Shared knowledge base that grows with the community
- Lightweight voice: browser TTS/STT in the web chat, system TTS in the
  terminal chat (`--voice`), no models or dependencies
- Black-and-white explanatory loop in the README

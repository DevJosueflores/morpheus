# Changelog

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

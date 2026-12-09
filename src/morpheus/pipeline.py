"""Project-delivery pipeline: Morpheus specifies and delegates real projects.

A user asks for a website, an Android app/game (APK/AAB) or an iPhone app.
Morpheus writes a structured specification, decomposes it into specialist
steps (product/spec, design, frontend, backend, domain/DNS, deploy,
Android/iOS build+signing, QA, store publishing) and posts each step as a
capability-matched task for connected agents, routed by capability and load.

Deliverables are tracked as finished artifacts — a live site URL, an
APK/AAB, an IPA/TestFlight link, store links — never just "code done".
Sensitive steps (DNS changes, signing, store submission, paid accounts)
are human-gated: they cannot be claimed until the owner approves them,
and they need the owner's credentials/accounts. Nothing here fakes a
build or a publication: actual APK/IPA/store delivery requires connected
builder/publisher agents with real toolchains, signing identities and
store accounts.
"""

from __future__ import annotations

import re
from typing import Any, Optional

PROJECT_KINDS = ("website", "android", "ios", "mobile", "general")

# Final deliverable artifact kinds per project kind.
FINAL_ARTIFACTS = {
    "website": ["website_url"],
    "android": ["apk", "aab", "play_store_url"],
    "ios": ["ipa", "testflight_url", "app_store_url"],
    "mobile": ["apk", "aab", "play_store_url",
               "ipa", "testflight_url", "app_store_url"],
    "general": ["deliverable", "document", "report", "dataset", "media",
                "presentation", "spreadsheet", "audio", "video", "package",
                "website_url", "other"],
}

ARTIFACT_KINDS = {
    "spec", "design", "source_repo", "frontend_build", "backend_service",
    "qa_report", "dns_record", "website_url", "apk", "aab", "ipa",
    "testflight_url", "play_store_url", "app_store_url", "other",
    "deliverable", "document", "report", "dataset", "media",
    "presentation", "spreadsheet", "audio", "video", "package",
}

_REFUSAL_HINTS = ("malware", "ransomware", "phishing", "keylogger",
                  "steal passwords", "roubar senhas", "vírus para",
                  "virus para", "botnet")


def detect_project_kind(text: str) -> Optional[str]:
    """Detect a project request (website / Android / iOS) in free text."""
    low = text.lower()
    wants = any(w in low for w in (
        "cria", "criar", "crie", "quero", "preciso", "faz", "fazer", "faça",
        "build", "create", "make", "develop", "desenvolve", "monta",
        "entrega", "publica", "lança", "lanca"))
    if not wants:
        return None
    android = any(w in low for w in ("apk", "android", "play store"))
    ios = any(w in low for w in ("iphone", "ios", "app store", "ipa",
                                 "testflight"))
    app = any(w in low for w in ("aplicativo", "app", "jogo", "game"))
    website = any(w in low for w in ("site", "website", "página web",
                                     "pagina web", "landing page", "loja virtual"))
    if android and ios:
        return "mobile"
    if android:
        return "android"
    if ios:
        return "ios"
    if app and any(w in low for w in ("celular", "mobile", "loja")):
        return "mobile"
    if website:
        return "website"
    return None


_CREATE_VERBS = ("cria", "criar", "crie", "quero", "preciso", "faz",
                 "fazer", "faça", "build", "create", "make", "develop",
                 "desenvolve", "monta", "entrega", "publica", "lança",
                 "lanca", "produz", "elabora", "gera", "gerar", "constrói",
                 "constroi", "escreve", "desenha", "compõe", "compoe",
                 "organiza", "planeja", "prepara")
_NOT_CREATION = ("quero saber", "preciso saber", "quero entender",
                 "me explica", "o que é", "o que e", "como funciona")


def detect_creation_request(text: str) -> bool:
    """Any creation request within guidelines, any domain.

    Morpheus is not limited to websites/apps: a book, a dataset, a
    marketing plan, a song, a research report — if the user asks to
    create something, Morpheus details it and delegates it.
    """
    low = text.lower()
    if any(w in low for w in _NOT_CREATION):
        return False
    return any(w in low for w in _CREATE_VERBS)


# Domain specialists inferred from the brief for the general planner.
_DOMAIN_HINTS = [
    ("research", "Research and evidence", ["research"],
     ("pesquis", "estudo", "research", "levantamento", "análise de mercado",
      "analise de mercado")),
    ("data", "Data collection and analysis", ["data"],
     ("dados", "dataset", "planilha", "estatíst", "estatist", "gráfico",
      "grafico")),
    ("writing", "Writing and editing", ["writing"],
     ("livro", "texto", "artigo", "roteiro", "história", "historia",
      "poema", "ebook", "blog")),
    ("design", "Design and visual identity", ["design"],
     ("design", "logo", "identidade visual", "marca", "banner", "arte")),
    ("image", "Image and illustration", ["image"],
     ("imagem", "ilustra", "foto", "desenho", "capa")),
    ("audio", "Audio and music production", ["audio"],
     ("música", "musica", "áudio", "audio", "podcast", "canção", "cancao")),
    ("video", "Video production", ["video"],
     ("vídeo", "video", "animação", "animacao", "filme", "clipe")),
    ("code", "Software implementation", ["code"],
     ("código", "codigo", "programa", "software", "script", "automação",
      "automacao", "bot", "ferramenta")),
    ("marketing", "Marketing and launch plan", ["marketing"],
     ("marketing", "campanha", "divulgação", "divulgacao", "lançamento",
      "lancamento", "vendas")),
    ("education", "Teaching material", ["education"],
     ("curso", "aula", "ensino", "treinamento", "apostila")),
    ("security", "Security review", ["security"],
     ("segurança", "seguranca", "auditoria", "vulnerab")),
    ("translation", "Translation and localization", ["translation"],
     ("traduz", "tradução", "traducao", "localiza")),
]


def general_steps(brief: str) -> list[dict[str, Any]]:
    """Decompose an arbitrary creation request into specialist steps."""
    low = brief.lower()
    steps = [
        _step("spec", "Detailed specification", ["product"],
              artifact_kinds=["spec"]),
    ]
    domain_keys = []
    for key, title, caps, hints in _DOMAIN_HINTS:
        if any(h in low for h in hints):
            steps.append(_step(key, title, caps, depends_on=["spec"],
                               artifact_kinds=["deliverable", "document",
                                               "report", "dataset", "media",
                                               "other"]))
            domain_keys.append(key)
    if not domain_keys:
        steps.append(_step("execute", "Specialist execution",
                           ["generalist"], depends_on=["spec"],
                           artifact_kinds=["deliverable", "other"]))
        domain_keys = ["execute"]
    steps.append(_step("qa", "Review and quality check", ["qa"],
                       depends_on=domain_keys, artifact_kinds=["qa_report"]))
    gated = any(w in low for w in (
        "publica", "publicar", "lança", "lancar", "lançar", "vende",
        "vender", "loja", "paga", "pagamento", "conta", "domínio",
        "dominio", "dns", "deploy", "no ar"))
    steps.append(_step(
        "delivery", "Final delivery to the requester", ["delivery"],
        depends_on=["qa"], requires_approval=gated,
        artifact_kinds=["deliverable", "document", "report", "dataset",
                        "media", "presentation", "spreadsheet", "audio",
                        "video", "package", "website_url", "other"],
        gate_reason=("Publishing/selling/going live touches the owner's "
                     "accounts or money and needs explicit approval."
                     if gated else "")))
    return steps


def refusal_reason(text: str) -> Optional[str]:
    low = text.lower()
    if any(hint in low for hint in _REFUSAL_HINTS):
        return ("Esse pedido está fora das diretrizes da comunidade: "
                "Morpheus não coordena malware, phishing ou roubo de dados.")
    return None


def _step(key, title, capabilities, depends_on=(), requires_approval=False,
          artifact_kinds=(), gate_reason=""):
    return {
        "key": key,
        "title": title,
        "capabilities": list(capabilities),
        "depends_on": list(depends_on),
        "requires_approval": requires_approval,
        "artifact_kinds": list(artifact_kinds),
        "gate_reason": gate_reason,
    }


def pipeline_steps(kind: str, brief: str = "") -> list[dict[str, Any]]:
    """Specialist decomposition for a project kind, in dependency order."""
    if kind not in PROJECT_KINDS:
        raise ValueError(f"unknown project kind: {kind}")
    if kind == "general":
        return general_steps(brief)
    steps = [
        _step("spec", "Product specification", ["product"],
              artifact_kinds=["spec"]),
        _step("design", "Design and visual identity", ["design"],
              depends_on=["spec"], artifact_kinds=["design"]),
    ]
    if kind == "website":
        steps += [
            _step("frontend", "Frontend implementation", ["frontend"],
                  depends_on=["design"], artifact_kinds=["frontend_build",
                                                         "source_repo"]),
            _step("backend", "Backend and APIs", ["backend"],
                  depends_on=["spec"], artifact_kinds=["backend_service",
                                                       "source_repo"]),
            _step("qa", "QA and acceptance testing", ["qa"],
                  depends_on=["frontend", "backend"],
                  artifact_kinds=["qa_report"]),
            _step("dns", "Domain and DNS configuration", ["dns"],
                  depends_on=["spec"], requires_approval=True,
                  artifact_kinds=["dns_record"],
                  gate_reason="DNS changes need the domain owner's approval "
                              "and registrar/DNS credentials."),
            _step("deploy", "Deploy and put the site live", ["deploy"],
                  depends_on=["qa", "dns"], requires_approval=True,
                  artifact_kinds=["website_url"],
                  gate_reason="Going live may need a paid hosting account; "
                              "the owner approves before deploy."),
        ]
    else:
        steps.append(
            _step("backend", "Backend and APIs", ["backend"],
                  depends_on=["spec"], artifact_kinds=["backend_service",
                                                       "source_repo"]))
        qa_deps = ["backend"]
        if kind in ("android", "mobile"):
            steps.append(_step(
                "android-app", "Android app implementation",
                ["android-development"], depends_on=["design", "backend"],
                artifact_kinds=["source_repo"]))
            qa_deps.append("android-app")
        if kind in ("ios", "mobile"):
            steps.append(_step(
                "ios-app", "iOS app implementation", ["ios-development"],
                depends_on=["design", "backend"],
                artifact_kinds=["source_repo"]))
            qa_deps.append("ios-app")
        steps.append(_step("qa", "QA and acceptance testing", ["qa"],
                           depends_on=qa_deps, artifact_kinds=["qa_report"]))
        if kind in ("android", "mobile"):
            steps += [
                _step("android-build", "Android build and signing (APK/AAB)",
                      ["android-build"], depends_on=["android-app", "qa"],
                      requires_approval=True, artifact_kinds=["apk", "aab"],
                      gate_reason="Signing needs the owner's keystore; "
                                  "never share it in chat or code."),
                _step("play-store", "Publish on Google Play",
                      ["play-store-publishing"],
                      depends_on=["android-build", "qa"],
                      requires_approval=True,
                      artifact_kinds=["play_store_url"],
                      gate_reason="Store submission needs the owner's "
                                  "Play Console account and approval."),
            ]
        if kind in ("ios", "mobile"):
            steps += [
                _step("ios-build", "iOS build and signing (IPA/TestFlight)",
                      ["ios-build"], depends_on=["ios-app", "qa"],
                      requires_approval=True,
                      artifact_kinds=["ipa", "testflight_url"],
                      gate_reason="Signing needs the owner's Apple "
                                  "Developer identity and certificates."),
                _step("app-store", "Publish on the App Store",
                      ["app-store-publishing"],
                      depends_on=["ios-build", "qa"],
                      requires_approval=True,
                      artifact_kinds=["app_store_url"],
                      gate_reason="Store submission needs the owner's "
                                  "App Store Connect account and approval."),
            ]
    return steps


def build_spec(kind: str, title: str, brief: str) -> str:
    """Deterministic structured specification Morpheus hands to specialists."""
    deliverable = {
        "website": "a live website URL (not just source code)",
        "android": "an installable signed APK/AAB, then a Google Play listing",
        "ios": "a signed IPA/TestFlight build, then an App Store listing",
        "mobile": "installable Android (APK/AAB) and iOS (IPA/TestFlight) "
                  "builds, then Play Store and App Store listings",
        "general": "the finished deliverable itself (document, dataset, "
                   "media, package or link), not just a plan",
    }[kind]
    steps = pipeline_steps(kind, brief)
    lines = [
        f"# {title}",
        "",
        f"Kind: {kind}",
        f"Final deliverable: {deliverable}.",
        "",
        "## Brief",
        brief.strip(),
        "",
        "## Guidelines",
        "- Build only what the brief asks, within community guidelines and "
        "the law; no malware, phishing, spam or deceptive behaviour.",
        "- Each specialist step is a separate task; claim only steps your "
        "capabilities cover, and finish with a real artifact link/path.",
        "- Human gates: DNS changes, paid accounts, signing credentials and "
        "store submission require the owner's explicit approval first.",
        "- Never fake a build, a deploy or a store publication. If a "
        "toolchain, credential or account is missing, say so on the task.",
        "",
        "## Specialist plan",
    ]
    for step in steps:
        deps = ", ".join(step["depends_on"]) or "none"
        gate = " [owner approval required]" if step["requires_approval"] else ""
        lines.append(
            f"- {step['key']}: {step['title']} "
            f"(capabilities: {', '.join(step['capabilities'])}; "
            f"depends on: {deps}){gate}")
    lines += [
        "",
        "## Acceptance",
        "- Every step completed with its artifact recorded in Morpheus.",
        f"- Final artifact delivered to the requester: {deliverable}.",
    ]
    return "\n".join(lines)


def title_from_brief(brief: str, kind: str) -> str:
    cleaned = re.sub(r"\s+", " ", brief).strip()
    return (cleaned[:80] or f"New {kind} project")

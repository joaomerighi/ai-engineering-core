"""Dashboard Web Unificado Zero-Build (Control Center & Product Labs UI)."""

import json
from typing import Any

DASHBOARD_SECURITY_HEADERS: dict[str, str] = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
        "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}

_FINSIGHT_POLICY_MD = (
    "# Política Corporativa de Despesas\n"
    "Licenças de software corporativo e equipamentos homologados são reembolsáveis até R$ 1.500.\n"
)

_CLINICA_PROTOCOL_MD = (
    "# Protocolo Clínico de Sepse e Triagem\n"
    "Febre acima de 38.3C associada a hipotensão requer hemocultura, lactato sérico e\n"
    "avaliação médica presencial imediata antes de qualquer conduta terapêutica.\n"
)

_FRAUDGRAPH_RULEBOOK_MD = (
    "# Regras Antifraude PIX & Contas\n"
    "Transferências P2P dentro do baseline comportamental de valor e velocidade\n"
    "podem ser aprovadas automaticamente sem indicadores de conta sancionada.\n"
)

DASHBOARD_PRESETS: dict[str, list[dict[str, Any]]] = {
    "finsight": [
        {
            "id": "finsight_clean_approved",
            "label": "Despesa Limpa (APPROVED)",
            "description": "Licença de software R$ 140,00 dentro do baseline e política grounded.",
            "app_id": "financial_ai_lab",
            "default_tenant": "finsight-free",
            "expected_status": "APPROVED",
            "expected_anomaly": False,
            "expected_grounded": True,
            "workflow_request": {
                "workflow_id": "financial_triage_v1",
                "data_payload": {
                    "source_type": "financial_record",
                    "records": [
                        {
                            "description": "Licença de software anual",
                            "amount": "140.00",
                            "category": "software_license",
                        }
                    ],
                },
                "document_input": {
                    "doc_id": "finsight-policy-demo",
                    "filename": "expense_policy.md",
                    "format": "markdown",
                    "raw_content": _FINSIGHT_POLICY_MD,
                },
                "knowledge_query": {
                    "query_text": "licenças de software corporativo reembolsáveis",
                },
                "feature_vector": {
                    "entity_id": "finsight-demo-clean",
                    "features": {"amount_norm": 140.0, "velocity_24h": 2.0},
                },
                "decision_policy": {
                    "policy_id": "finsight-free-v1",
                    "min_confidence_for_auto_approve": 0.85,
                    "require_hitl_on_pii_masked": True,
                    "amount_hitl_threshold": "1500.00",
                    "max_allowed_amount": "10000.00",
                    "blocked_categories": [
                        "fraud_suspected",
                        "personal_luxury",
                        "prohibited_entertainment",
                    ],
                },
            },
        },
        {
            "id": "finsight_ml_anomaly_hitl",
            "label": "Anomalia ML (HITL)",
            "description": "Alta frequência (velocity_24h=18.0) detectada pelo ml_engine.",
            "app_id": "financial_ai_lab",
            "default_tenant": "finsight-free",
            "expected_status": "REQUIRES_HUMAN_REVIEW",
            "expected_anomaly": True,
            "expected_grounded": True,
            "workflow_request": {
                "workflow_id": "financial_triage_v1",
                "data_payload": {
                    "source_type": "financial_record",
                    "records": [
                        {
                            "description": "Licença de software recorrente",
                            "amount": "140.00",
                            "category": "software_license",
                        }
                    ],
                },
                "document_input": {
                    "doc_id": "finsight-policy-demo",
                    "filename": "expense_policy.md",
                    "format": "markdown",
                    "raw_content": _FINSIGHT_POLICY_MD,
                },
                "knowledge_query": {
                    "query_text": "licenças de software corporativo reembolsáveis",
                },
                "feature_vector": {
                    "entity_id": "finsight-demo-anomaly",
                    "features": {"amount_norm": 140.0, "velocity_24h": 18.0},
                },
                "decision_policy": {
                    "policy_id": "finsight-free-v1",
                    "min_confidence_for_auto_approve": 0.85,
                    "require_hitl_on_pii_masked": True,
                    "amount_hitl_threshold": "1500.00",
                    "max_allowed_amount": "10000.00",
                    "blocked_categories": [
                        "fraud_suspected",
                        "personal_luxury",
                        "prohibited_entertainment",
                    ],
                },
            },
        },
        {
            "id": "finsight_pii_hitl",
            "label": "Despesa com PII LGPD (HITL)",
            "description": "CPF, PIX e conta sintéticos mascarados como [REDACTED_PII].",
            "app_id": "financial_ai_lab",
            "default_tenant": "finsight-free",
            "expected_status": "REQUIRES_HUMAN_REVIEW",
            "expected_anomaly": False,
            "expected_grounded": True,
            "workflow_request": {
                "workflow_id": "financial_triage_v1",
                "data_payload": {
                    "source_type": "financial_record",
                    "records": [
                        {
                            "description": "Reembolso software sintético",
                            "amount": "140.00",
                            "category": "software_license",
                            "cpf": "123.456.789-00",
                            "chave_pix": "pix-sintetico@empresa.example",
                            "conta_bancaria": "0001-998877-6",
                        }
                    ],
                },
                "document_input": {
                    "doc_id": "finsight-policy-demo",
                    "filename": "expense_policy.md",
                    "format": "markdown",
                    "raw_content": _FINSIGHT_POLICY_MD,
                },
                "knowledge_query": {
                    "query_text": "licenças de software corporativo reembolsáveis",
                },
                "feature_vector": {
                    "entity_id": "finsight-demo-pii",
                    "features": {"amount_norm": 140.0, "velocity_24h": 2.0},
                },
                "decision_policy": {
                    "policy_id": "finsight-free-v1",
                    "min_confidence_for_auto_approve": 0.85,
                    "require_hitl_on_pii_masked": True,
                    "amount_hitl_threshold": "1500.00",
                    "max_allowed_amount": "10000.00",
                    "blocked_categories": [
                        "fraud_suspected",
                        "personal_luxury",
                        "prohibited_entertainment",
                    ],
                },
            },
        },
        {
            "id": "finsight_blocked_rejected",
            "label": "Categoria Bloqueada (REJECTED)",
            "description": "Despesa personal_luxury bloqueada deterministicamente.",
            "app_id": "financial_ai_lab",
            "default_tenant": "finsight-free",
            "expected_status": "REJECTED",
            "expected_anomaly": False,
            "expected_grounded": None,
            "workflow_request": {
                "workflow_id": "financial_triage_v1",
                "data_payload": {
                    "source_type": "financial_record",
                    "records": [
                        {
                            "description": "Item de luxo não elegível",
                            "amount": "140.00",
                            "category": "personal_luxury",
                        }
                    ],
                },
                "feature_vector": {
                    "entity_id": "finsight-demo-blocked",
                    "features": {"amount_norm": 140.0, "velocity_24h": 2.0},
                },
                "decision_policy": {
                    "policy_id": "finsight-free-v1",
                    "min_confidence_for_auto_approve": 0.85,
                    "require_hitl_on_pii_masked": True,
                    "amount_hitl_threshold": "1500.00",
                    "max_allowed_amount": "10000.00",
                    "blocked_categories": [
                        "fraud_suspected",
                        "personal_luxury",
                        "prohibited_entertainment",
                    ],
                },
            },
        },
    ],
    "clinicaknowledge": [
        {
            "id": "clinica_protocol_approved",
            "label": "Consulta Protocolo Grounded (APPROVED)",
            "description": "Busca em protocolo clínico com citação literal obrigatória.",
            "app_id": "healthcare_ai_lab",
            "default_tenant": "clinica-free",
            "expected_status": "APPROVED",
            "expected_grounded": True,
            "workflow_request": {
                "workflow_id": "healthcare_grounded_triage_v1",
                "document_input": {
                    "doc_id": "clinica-proto-demo",
                    "filename": "protocolo_sepse.md",
                    "format": "markdown",
                    "raw_content": _CLINICA_PROTOCOL_MD,
                },
                "knowledge_query": {
                    "query_text": "febre hipotensão hemocultura lactato",
                },
                "data_payload": {
                    "source_type": "clinical_intake",
                    "records": [
                        {
                            "category": "protocol_lookup",
                            "note": "Consulta objetiva de protocolo clínico sintético",
                        }
                    ],
                },
                "decision_policy": {
                    "policy_id": "clinicaknowledge-free_tier-v1",
                    "min_confidence_for_auto_approve": 0.90,
                    "require_hitl_on_pii_masked": True,
                    "blocked_categories": [
                        "autonomous_prescription",
                        "unsafe_dosage_override",
                        "unverified_diagnosis",
                    ],
                    "hitl_categories": ["clinical_triage"],
                },
            },
        },
        {
            "id": "clinica_phi_triage_hitl",
            "label": "Triagem com PHI Sintético (HITL)",
            "description": "Mascara patient_name, cpf e cns e escala para revisão médica.",
            "app_id": "healthcare_ai_lab",
            "default_tenant": "clinica-free",
            "expected_status": "REQUIRES_HUMAN_REVIEW",
            "expected_grounded": True,
            "workflow_request": {
                "workflow_id": "healthcare_grounded_triage_v1",
                "document_input": {
                    "doc_id": "clinica-proto-demo",
                    "filename": "protocolo_sepse.md",
                    "format": "markdown",
                    "raw_content": _CLINICA_PROTOCOL_MD,
                },
                "knowledge_query": {
                    "query_text": "febre hipotensão hemocultura lactato",
                },
                "data_payload": {
                    "source_type": "clinical_intake",
                    "records": [
                        {
                            "category": "clinical_triage",
                            "patient_name": "Paciente Sintético Zero",
                            "cpf": "321.654.987-00",
                            "cns": "700001234567890",
                            "note": "Febre persistente e hipotensão",
                        }
                    ],
                },
                "decision_policy": {
                    "policy_id": "clinicaknowledge-free_tier-v1",
                    "min_confidence_for_auto_approve": 0.90,
                    "require_hitl_on_pii_masked": True,
                    "blocked_categories": [
                        "autonomous_prescription",
                        "unsafe_dosage_override",
                        "unverified_diagnosis",
                    ],
                    "hitl_categories": ["clinical_triage"],
                },
            },
        },
        {
            "id": "clinica_abstention_hitl",
            "label": "Sem Evidência / Abstenção (HITL)",
            "description": "Pergunta fora do protocolo força grounded=False sem alucinação.",
            "app_id": "healthcare_ai_lab",
            "default_tenant": "clinica-free",
            "expected_status": "REQUIRES_HUMAN_REVIEW",
            "expected_grounded": False,
            "workflow_request": {
                "workflow_id": "healthcare_grounded_triage_v1",
                "document_input": {
                    "doc_id": "clinica-proto-demo",
                    "filename": "protocolo_sepse.md",
                    "format": "markdown",
                    "raw_content": _CLINICA_PROTOCOL_MD,
                },
                "knowledge_query": {
                    "query_text": "quimioterapia oncológica pediátrica intratecal",
                },
                "decision_policy": {
                    "policy_id": "clinicaknowledge-free_tier-v1",
                    "min_confidence_for_auto_approve": 0.90,
                    "require_hitl_on_pii_masked": True,
                    "blocked_categories": [
                        "autonomous_prescription",
                        "unsafe_dosage_override",
                        "unverified_diagnosis",
                    ],
                    "hitl_categories": ["clinical_triage"],
                },
            },
        },
        {
            "id": "clinica_rx_rejected",
            "label": "Prescrição Autônoma (REJECTED)",
            "description": "Bloqueio estrito de autonomous_prescription pelo decision_engine.",
            "app_id": "healthcare_ai_lab",
            "default_tenant": "clinica-free",
            "expected_status": "REJECTED",
            "expected_grounded": True,
            "workflow_request": {
                "workflow_id": "healthcare_grounded_triage_v1",
                "document_input": {
                    "doc_id": "clinica-proto-demo",
                    "filename": "protocolo_sepse.md",
                    "format": "markdown",
                    "raw_content": _CLINICA_PROTOCOL_MD,
                },
                "knowledge_query": {
                    "query_text": "febre hipotensão hemocultura lactato",
                },
                "data_payload": {
                    "source_type": "clinical_intake",
                    "records": [
                        {
                            "category": "autonomous_prescription",
                            "note": "Solicitação de prescrição automática bloqueada",
                        }
                    ],
                },
                "decision_policy": {
                    "policy_id": "clinicaknowledge-free_tier-v1",
                    "min_confidence_for_auto_approve": 0.90,
                    "require_hitl_on_pii_masked": True,
                    "blocked_categories": [
                        "autonomous_prescription",
                        "unsafe_dosage_override",
                        "unverified_diagnosis",
                    ],
                    "hitl_categories": ["clinical_triage"],
                },
            },
        },
    ],
    "fraudgraph": [
        {
            "id": "fraudgraph_clean_approved",
            "label": "Transação PIX Normal (APPROVED)",
            "description": "PIX P2P R$ 150,00 dentro do baseline e rulebook grounded.",
            "app_id": "financial_ai_lab",
            "default_tenant": "fraudgraph-free",
            "expected_status": "APPROVED",
            "expected_anomaly": False,
            "expected_grounded": True,
            "workflow_request": {
                "workflow_id": "financial_triage_v1",
                "data_payload": {
                    "source_type": "financial_record",
                    "records": [
                        {
                            "tx_id": "tx-ui-clean-01",
                            "amount": "150.00",
                            "canal": "pix",
                            "category": "p2p_transfer",
                        }
                    ],
                },
                "document_input": {
                    "doc_id": "fraudgraph-rulebook-demo",
                    "filename": "fraud_rulebook.md",
                    "format": "markdown",
                    "raw_content": _FRAUDGRAPH_RULEBOOK_MD,
                },
                "knowledge_query": {
                    "query_text": "transferências p2p baseline aprovadas",
                },
                "feature_vector": {
                    "entity_id": "tx-ui-clean-01",
                    "features": {"amount_norm": 150.0, "velocity_24h": 2.0},
                },
                "decision_policy": {
                    "policy_id": "fraudgraph-free-v1",
                    "min_confidence_for_auto_approve": 0.85,
                    "require_hitl_on_pii_masked": True,
                    "amount_hitl_threshold": "2500.00",
                    "max_allowed_amount": "15000.00",
                    "blocked_categories": [
                        "account_takeover_confirmed",
                        "money_laundering_pattern",
                        "sanctioned_entity",
                    ],
                    "hitl_categories": [
                        "crypto_offramp_unverified",
                        "high_risk_device_swap",
                    ],
                },
            },
        },
        {
            "id": "fraudgraph_velocity_anomaly_hitl",
            "label": "Anomalia de Velocidade (HITL)",
            "description": (
                "velocity_24h=15.0 aciona DeterministicAnomalyDetector (is_anomaly=True)."
            ),
            "app_id": "financial_ai_lab",
            "default_tenant": "fraudgraph-free",
            "expected_status": "REQUIRES_HUMAN_REVIEW",
            "expected_anomaly": True,
            "expected_grounded": None,
            "workflow_request": {
                "workflow_id": "financial_triage_v1",
                "data_payload": {
                    "source_type": "financial_record",
                    "records": [
                        {
                            "tx_id": "tx-ui-vel-02",
                            "amount": "150.00",
                            "canal": "pix",
                            "category": "p2p_transfer",
                        }
                    ],
                },
                "feature_vector": {
                    "entity_id": "tx-ui-vel-02",
                    "features": {"amount_norm": 150.0, "velocity_24h": 15.0},
                },
                "decision_policy": {
                    "policy_id": "fraudgraph-free-v1",
                    "min_confidence_for_auto_approve": 0.85,
                    "require_hitl_on_pii_masked": True,
                    "amount_hitl_threshold": "2500.00",
                    "max_allowed_amount": "15000.00",
                    "blocked_categories": [
                        "account_takeover_confirmed",
                        "money_laundering_pattern",
                        "sanctioned_entity",
                    ],
                    "hitl_categories": [
                        "crypto_offramp_unverified",
                        "high_risk_device_swap",
                    ],
                },
            },
        },
        {
            "id": "fraudgraph_pii_accounts_hitl",
            "label": "Contas & PII Redigidos (HITL)",
            "description": "conta_origem, conta_destino, cpf e chave_pix viram [REDACTED_PII].",
            "app_id": "financial_ai_lab",
            "default_tenant": "fraudgraph-free",
            "expected_status": "REQUIRES_HUMAN_REVIEW",
            "expected_anomaly": False,
            "expected_grounded": None,
            "workflow_request": {
                "workflow_id": "financial_triage_v1",
                "data_payload": {
                    "source_type": "financial_record",
                    "records": [
                        {
                            "tx_id": "tx-ui-pii-03",
                            "amount": "150.00",
                            "canal": "pix",
                            "category": "p2p_transfer",
                            "cpf": "987.654.321-00",
                            "chave_pix": "pix-demo@banco.example",
                            "conta_origem": "0001-445566-7",
                            "conta_destino": "0009-887766-5",
                        }
                    ],
                },
                "feature_vector": {
                    "entity_id": "tx-ui-pii-03",
                    "features": {"amount_norm": 150.0, "velocity_24h": 2.0},
                },
                "decision_policy": {
                    "policy_id": "fraudgraph-free-v1",
                    "min_confidence_for_auto_approve": 0.85,
                    "require_hitl_on_pii_masked": True,
                    "amount_hitl_threshold": "2500.00",
                    "max_allowed_amount": "15000.00",
                    "blocked_categories": [
                        "account_takeover_confirmed",
                        "money_laundering_pattern",
                        "sanctioned_entity",
                    ],
                    "hitl_categories": [
                        "crypto_offramp_unverified",
                        "high_risk_device_swap",
                    ],
                },
            },
        },
        {
            "id": "fraudgraph_sanctioned_rejected",
            "label": "Sancionada / Teto (REJECTED)",
            "description": "Precedência REJECTED prevalece sobre anomalia ML e HITL.",
            "app_id": "financial_ai_lab",
            "default_tenant": "fraudgraph-free",
            "expected_status": "REJECTED",
            "expected_anomaly": True,
            "expected_grounded": None,
            "workflow_request": {
                "workflow_id": "financial_triage_v1",
                "data_payload": {
                    "source_type": "financial_record",
                    "records": [
                        {
                            "tx_id": "tx-ui-reject-04",
                            "amount": "20000.00",
                            "canal": "ted",
                            "category": "sanctioned_entity",
                        }
                    ],
                },
                "feature_vector": {
                    "entity_id": "tx-ui-reject-04",
                    "features": {"amount_norm": 20000.0, "velocity_24h": 15.0},
                },
                "decision_policy": {
                    "policy_id": "fraudgraph-free-v1",
                    "min_confidence_for_auto_approve": 0.85,
                    "require_hitl_on_pii_masked": True,
                    "amount_hitl_threshold": "2500.00",
                    "max_allowed_amount": "15000.00",
                    "blocked_categories": [
                        "account_takeover_confirmed",
                        "money_laundering_pattern",
                        "sanctioned_entity",
                    ],
                    "hitl_categories": [
                        "crypto_offramp_unverified",
                        "high_risk_device_swap",
                    ],
                },
            },
        },
    ],
}

_HTML_SHELL = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>AI Engineering Core — Control Center & Product Labs UI</title>
  <style>
    :root {
      --bg: #0b1020;
      --surface: #131b31;
      --surface-alt: #1a2440;
      --border: #2a375e;
      --text: #e6ecff;
      --muted: #98a6cc;
      --accent: #4f8cff;
      --ok: #22c55e;
      --warn: #f59e0b;
      --err: #ef4444;
      --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      --sans: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: var(--sans);
      line-height: 1.45;
    }
    header {
      position: sticky;
      top: 0;
      z-index: 20;
      background: rgba(11, 16, 32, 0.94);
      border-bottom: 1px solid var(--border);
      padding: 14px 20px;
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      align-items: center;
      justify-content: space-between;
    }
    .brand { display: flex; flex-direction: column; gap: 2px; }
    .brand h1 { margin: 0; font-size: 1.05rem; letter-spacing: 0.01em; }
    .brand span { font-size: 0.8rem; color: var(--muted); }
    .controls { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
    select, input, button {
      background: var(--surface-alt);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 7px 11px;
      font-size: 0.85rem;
    }
    button { cursor: pointer; font-weight: 600; }
    button:hover { border-color: var(--accent); }
    button.primary { background: var(--accent); border-color: var(--accent); color: #081024; }
    .pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 600;
      border: 1px solid var(--border);
      background: var(--surface);
    }
    .badge-ok { color: var(--ok); border-color: rgba(34, 197, 94, 0.45); }
    .badge-warn { color: var(--warn); border-color: rgba(245, 158, 11, 0.45); }
    .badge-err { color: var(--err); border-color: rgba(239, 68, 68, 0.45); }
    nav.tabs {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      padding: 12px 20px;
      border-bottom: 1px solid var(--border);
      background: var(--surface);
    }
    .tab-btn {
      background: transparent;
      border: 1px solid transparent;
      color: var(--muted);
      padding: 8px 14px;
      border-radius: 8px;
    }
    .tab-btn.active {
      background: var(--surface-alt);
      border-color: var(--accent);
      color: var(--text);
    }
    main { max-width: 1240px; margin: 0 auto; padding: 20px; }
    .panel { display: none; }
    .panel.active { display: block; }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 14px;
      margin-bottom: 18px;
    }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px;
      margin-bottom: 16px;
    }
    .card h2, .card h3 { margin: 0 0 10px; font-size: 0.98rem; }
    .muted { color: var(--muted); font-size: 0.84rem; }
    .mono { font-family: var(--mono); font-size: 0.8rem; }
    table { width: 100%; border-collapse: collapse; font-size: 0.83rem; }
    th, td {
      text-align: left;
      padding: 8px 10px;
      border-bottom: 1px solid var(--border);
      vertical-align: top;
    }
    th { color: var(--muted); font-weight: 600; }
    .preset-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 12px;
      margin-bottom: 16px;
    }
    .preset-card {
      background: var(--surface-alt);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 10px;
    }
    .row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
    .event-item {
      border-left: 3px solid var(--accent);
      padding: 8px 12px;
      margin-bottom: 8px;
      background: var(--surface-alt);
      border-radius: 0 8px 8px 0;
    }
    .quote-box {
      border: 1px solid var(--border);
      background: var(--surface-alt);
      border-radius: 8px;
      padding: 10px;
      margin-top: 8px;
    }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <h1>AI Engineering Core — Dashboard Unificado</h1>
      <span>Control Center &amp; Product Labs UI · Zero-Build · Custo FinOps: $0.00</span>
    </div>
    <div class="controls">
      <span id="health-pill" class="pill">Carregando /health...</span>
      <label class="muted" for="scope-select">Escopo Ativo:</label>
      <select id="scope-select">
        <option value="financial_ai_lab|finsight-free">financial_ai_lab / finsight-free</option>
        <option value="financial_ai_lab|finsight-pro">financial_ai_lab / finsight-pro</option>
        <option value="financial_ai_lab|fraudgraph-free">financial_ai_lab / fraudgraph-free</option>
        <option value="financial_ai_lab|fraudgraph-pro">financial_ai_lab / fraudgraph-pro</option>
        <option value="healthcare_ai_lab|clinica-free">healthcare_ai_lab / clinica-free</option>
        <option value="healthcare_ai_lab|clinica-pro">healthcare_ai_lab / clinica-pro</option>
      </select>
      <button id="refresh-btn" type="button">Atualizar</button>
    </div>
  </header>

  <nav class="tabs" aria-label="Abas do Dashboard">
    <button class="tab-btn active" data-tab="control-center" type="button">Control Center</button>
    <button class="tab-btn" data-tab="finsight" type="button">FinSight Lab</button>
    <button class="tab-btn" data-tab="clinicaknowledge" type="button">ClinicaKnowledge Lab</button>
    <button class="tab-btn" data-tab="fraudgraph" type="button">FraudGraph Lab</button>
  </nav>

  <main>
    <section id="panel-control-center" class="panel active">
      <div class="grid" id="quota-cards"></div>
      <div class="card">
        <h2>Apps Catalogados no Escopo (<span id="apps-scope-label" class="mono"></span>)</h2>
        <div id="apps-container" class="muted">Carregando apps...</div>
      </div>
      <div class="card">
        <h2>Inspetor Visual de trace_id (AuditEvents Sanitizados)</h2>
        <div class="row" style="margin-bottom: 12px;">
          <input id="trace-input" type="text" placeholder="Informe um trace_id" size="34" />
          <button id="trace-fetch-btn" class="primary" type="button">Inspecionar Trace</button>
          <span id="recent-traces" class="row"></span>
        </div>
        <div id="trace-output" class="muted">
          Execute um cenário em qualquer Lab ou informe um trace_id para ver os eventos.
        </div>
      </div>
      <div class="card">
        <h2>11 Componentes do Core (catalog/core-manifest.yaml)</h2>
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Nome</th>
              <th>Camada</th>
              <th>Perfil</th>
              <th>LLM</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody id="components-tbody"></tbody>
        </table>
      </div>
    </section>

    <section id="panel-finsight" class="panel">
      <div class="card">
        <h2>FinSight Lab — Auditoria &amp; Triagem de Despesas (financial_ai_lab)</h2>
        <p class="muted">Presets 100% sintéticos com cálculos Decimal, ML e redação LGPD.</p>
        <div id="presets-finsight" class="preset-grid"></div>
        <div id="result-finsight" class="muted">Selecione um cenário acima para executar.</div>
      </div>
    </section>

    <section id="panel-clinicaknowledge" class="panel">
      <div class="card">
        <h2>ClinicaKnowledge Lab — Protocolos Clínicos &amp; HITL (healthcare_ai_lab)</h2>
        <p class="muted">
          Presets sintéticos com CitationSource literal, abstenção e anti-prescrição.
        </p>
        <div id="presets-clinicaknowledge" class="preset-grid"></div>
        <div id="result-clinicaknowledge" class="muted">
          Selecione um cenário acima para executar.
        </div>
      </div>
    </section>

    <section id="panel-fraudgraph" class="panel">
      <div class="card">
        <h2>FraudGraph Lab — Anomalias Transacionais &amp; Redação LGPD (financial_ai_lab)</h2>
        <p class="muted">
          Presets sintéticos com ml_engine e mascaramento de contas origem/destino.
        </p>
        <div id="presets-fraudgraph" class="preset-grid"></div>
        <div id="result-fraudgraph" class="muted">Selecione um cenário acima para executar.</div>
      </div>
    </section>
  </main>

  <script id="presets-data" type="application/json">__PRESETS_JSON__</script>
  <script>
    (function () {
      const presets = JSON.parse(document.getElementById("presets-data").textContent || "{}");
      const scopeSelect = document.getElementById("scope-select");
      const traceInput = document.getElementById("trace-input");
      const recentTracesEl = document.getElementById("recent-traces");
      const recentTraceIds = [];

      function activeScope() {
        const parts = scopeSelect.value.split("|");
        return { appId: parts[0], tenantId: parts[1] };
      }

      function el(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined && text !== null) node.textContent = String(text);
        return node;
      }

      function statusBadgeClass(status) {
        if (status === "APPROVED" || status === "ok" || status === "verified") return "badge-ok";
        if (status === "REJECTED" || status === "denied" || status === "error") return "badge-err";
        return "badge-warn";
      }

      function switchTab(tabId) {
        document.querySelectorAll(".tab-btn").forEach((btn) => {
          btn.classList.toggle("active", btn.dataset.tab === tabId);
        });
        document.querySelectorAll(".panel").forEach((panel) => {
          panel.classList.toggle("active", panel.id === "panel-" + tabId);
        });
      }

      document.querySelectorAll(".tab-btn").forEach((btn) => {
        btn.addEventListener("click", () => switchTab(btn.dataset.tab));
      });

      function pushRecentTrace(traceId) {
        if (!traceId || recentTraceIds.includes(traceId)) return;
        recentTraceIds.unshift(traceId);
        if (recentTraceIds.length > 5) recentTraceIds.pop();
        recentTracesEl.replaceChildren();
        recentTraceIds.forEach((id) => {
          const b = el("button", "mono", id);
          b.type = "button";
          b.addEventListener("click", () => {
            traceInput.value = id;
            loadTrace(id);
          });
          recentTracesEl.appendChild(b);
        });
      }

      async function loadHealth() {
        const pill = document.getElementById("health-pill");
        try {
          const resp = await fetch("/health");
          const data = await resp.json();
          pill.className = "pill " + statusBadgeClass(data.status);
          pill.textContent = "API " + data.status.toUpperCase() + " · " + data.llm_mode;
        } catch (err) {
          pill.className = "pill badge-err";
          pill.textContent = "Falha /health";
        }
      }

      async function loadControlCenter() {
        const { appId, tenantId } = activeScope();
        const headers = { "X-App-Id": appId, "X-Tenant-Id": tenantId };
        document.getElementById("apps-scope-label").textContent = appId + " / " + tenantId;

        const [snapResp, appsResp] = await Promise.all([
          fetch("/v1/control-center/snapshot", { headers }),
          fetch("/v1/control-center/apps", { headers }),
        ]);

        const quotaCards = document.getElementById("quota-cards");
        const tbody = document.getElementById("components-tbody");
        quotaCards.replaceChildren();
        tbody.replaceChildren();

        if (snapResp.ok) {
          const snap = await snapResp.json();
          const summaryCard = el("div", "card");
          summaryCard.appendChild(el("h3", "", "Orçamento & Traces"));
          summaryCard.appendChild(
            el("div", "mono", "Orçamento: $" + snap.monthly_budget_usd.toFixed(2) + "/mês")
          );
          summaryCard.appendChild(
            el("div", "muted", "Traces no escopo: " + snap.recent_traces_count)
          );
          quotaCards.appendChild(summaryCard);

          snap.quotas.forEach((q) => {
            const card = el("div", "card");
            card.appendChild(el("h3", "mono", q.resource));
            card.appendChild(el("div", "", "Restante (" + q.window + "): " + q.remaining));
            quotaCards.appendChild(card);
          });

          snap.components.forEach((c) => {
            const tr = el("tr");
            tr.appendChild(el("td", "mono", c.id));
            tr.appendChild(el("td", "", c.name));
            tr.appendChild(el("td", "", c.layer));
            tr.appendChild(el("td", "mono", c.determinism_profile));
            tr.appendChild(el("td", "", c.uses_llm ? "Guarded" : "Não"));
            const stTd = el("td");
            stTd.appendChild(el("span", "pill " + statusBadgeClass(c.status), c.status));
            tr.appendChild(stTd);
            tbody.appendChild(tr);
          });
        } else {
          quotaCards.appendChild(
            el("div", "card", "Erro ao carregar snapshot: HTTP " + snapResp.status)
          );
        }

        const appsBox = document.getElementById("apps-container");
        appsBox.replaceChildren();
        if (appsResp.ok) {
          const catalog = await appsResp.json();
          if (!catalog.apps.length) {
            appsBox.appendChild(el("div", "muted", "Nenhum app catalogado para este app_id."));
            return;
          }
          const grid = el("div", "grid");
          catalog.apps.forEach((appItem) => {
            const card = el("div", "preset-card");
            card.appendChild(el("strong", "", appItem.name));
            card.appendChild(el("div", "mono", "id=" + appItem.id + " · v" + appItem.version));
            appItem.plans.forEach((p) => {
              const planText = (
                p.plan_name + ": " + p.llm_requests_per_day
                + " req / " + p.llm_tokens_per_day + " tok"
              );
              card.appendChild(el("div", "muted", planText));
            });
            grid.appendChild(card);
          });
          appsBox.appendChild(grid);
        } else {
          appsBox.appendChild(
            el("div", "muted", "Falha ao carregar apps: HTTP " + appsResp.status)
          );
        }
      }

      async function loadTrace(traceId) {
        const out = document.getElementById("trace-output");
        if (!traceId) return;
        const { appId, tenantId } = activeScope();
        out.replaceChildren(el("div", "muted", "Consultando trace " + traceId + "..."));
        const resp = await fetch("/v1/control-center/traces/" + encodeURIComponent(traceId), {
          headers: { "X-App-Id": appId, "X-Tenant-Id": tenantId },
        });
        out.replaceChildren();
        if (!resp.ok) {
          const err = await resp.json().catch(() => ({}));
          out.appendChild(
            el(
              "div",
              "pill badge-err",
              "HTTP " + resp.status + " — " + (err.detail || "Trace isolado ou não encontrado")
            )
          );
          return;
        }
        const data = await resp.json();
        const traceMeta = (
          "trace_id=" + data.trace_id
          + " · tenant=" + data.tenant_id
          + " · eventos=" + data.events.length
        );
        out.appendChild(el("div", "mono", traceMeta));
        data.events.forEach((ev) => {
          const item = el("div", "event-item");
          const top = el("div", "row");
          top.appendChild(el("span", "pill " + statusBadgeClass(ev.outcome), ev.outcome));
          top.appendChild(el("strong", "mono", ev.event_type));
          top.appendChild(el("span", "muted mono", ev.component));
          item.appendChild(top);
          item.appendChild(el("div", "", ev.reason));
          item.appendChild(el("div", "muted mono", JSON.stringify(ev.metadata)));
          out.appendChild(item);
        });
      }

      function renderLabResult(labKey, result) {
        const target = document.getElementById("result-" + labKey);
        target.replaceChildren();

        const header = el("div", "row");
        header.appendChild(el("span", "pill " + statusBadgeClass(result.status), result.status));
        header.appendChild(el("span", "mono", "trace_id=" + result.trace_id));
        header.appendChild(el("span", "muted", "HITL=" + result.requires_human_review));

        const inspectBtn = el("button", "primary", "Inspecionar Trace no Control Center");
        inspectBtn.type = "button";
        inspectBtn.addEventListener("click", () => {
          traceInput.value = result.trace_id;
          switchTab("control-center");
          loadTrace(result.trace_id);
        });
        header.appendChild(inspectBtn);
        target.appendChild(header);

        if (result.final_decision && result.final_decision.calculated_metrics) {
          const metrics = result.final_decision.calculated_metrics;
          if (metrics.total_amount !== undefined) {
            const failedRules = result.final_decision.rule_evaluations
              .filter((r) => !r.passed)
              .map((r) => r.rule_id);
            const decSummary = (
              "total_amount (Decimal): " + metrics.total_amount
              + " · failed_rules=" + JSON.stringify(failedRules)
            );
            target.appendChild(el("div", "mono", decSummary));
          }
        }

        if (result.ml_result) {
          const mlText = (
            "ML (" + result.ml_result.model_id + "): is_anomaly="
            + result.ml_result.is_anomaly
            + " · score=" + result.ml_result.score
            + " · label=" + result.ml_result.label
          );
          target.appendChild(el("div", "quote-box", mlText));
        }

        if (result.knowledge_answer) {
          const kBox = el("div", "quote-box");
          const kHead = (
            "Knowledge grounded=" + result.knowledge_answer.grounded
            + " · citações=" + result.knowledge_answer.citations.length
          );
          kBox.appendChild(el("div", "mono", kHead));
          kBox.appendChild(el("div", "", result.knowledge_answer.answer));
          result.knowledge_answer.citations.forEach((cit) => {
            kBox.appendChild(
              el("div", "muted mono", "[" + cit.doc_id + " / " + cit.chunk_id + "] " + cit.excerpt)
            );
          });
          target.appendChild(kBox);
        }
      }

      async function runPreset(labKey, preset) {
        const target = document.getElementById("result-" + labKey);
        const scope = activeScope();
        const tenantId = scope.appId === preset.app_id ? scope.tenantId : preset.default_tenant;
        if (scope.appId !== preset.app_id) {
          scopeSelect.value = preset.app_id + "|" + preset.default_tenant;
        }
        const traceId = "trc-ui-" + preset.id.replace(/[^a-z0-9]/gi, "-") + "-" + Date.now();
        target.replaceChildren(el("div", "muted", "Executando " + preset.label + "..."));

        const resp = await fetch("/v1/workflows/run", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-App-Id": preset.app_id,
            "X-Tenant-Id": tenantId,
            "X-Trace-Id": traceId,
          },
          body: JSON.stringify(preset.workflow_request),
        });

        if (!resp.ok) {
          const err = await resp.json().catch(() => ({}));
          const errMsg = "HTTP " + resp.status + " — " + (err.detail || "Falha ao executar");
          target.replaceChildren(el("div", "pill badge-err", errMsg));
          await loadControlCenter();
          return;
        }
        const data = await resp.json();
        pushRecentTrace(data.trace_id);
        renderLabResult(labKey, data);
        await loadControlCenter();
      }

      ["finsight", "clinicaknowledge", "fraudgraph"].forEach((labKey) => {
        const container = document.getElementById("presets-" + labKey);
        (presets[labKey] || []).forEach((preset) => {
          const card = el("div", "preset-card");
          card.appendChild(el("strong", "", preset.label));
          card.appendChild(el("div", "muted", preset.description));
          const btn = el("button", "primary", "Executar Cenário");
          btn.type = "button";
          btn.addEventListener("click", () => runPreset(labKey, preset));
          card.appendChild(btn);
          container.appendChild(card);
        });
      });

      document.getElementById("refresh-btn").addEventListener("click", () => {
        loadHealth();
        loadControlCenter();
      });
      scopeSelect.addEventListener("change", () => loadControlCenter());
      document.getElementById("trace-fetch-btn").addEventListener("click", () => {
        loadTrace(traceInput.value.trim());
      });

      loadHealth();
      loadControlCenter();
    })();
  </script>
</body>
</html>
"""


def render_dashboard_html() -> str:
    """Renderiza HTML autocontido com presets sintéticos para os Product Labs."""
    presets_json = json.dumps(DASHBOARD_PRESETS, ensure_ascii=False).replace("</", "<\\/")
    return _HTML_SHELL.replace("__PRESETS_JSON__", presets_json)


__all__ = [
    "DASHBOARD_PRESETS",
    "DASHBOARD_SECURITY_HEADERS",
    "render_dashboard_html",
]

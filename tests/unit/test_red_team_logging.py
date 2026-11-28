"""Testes Red-Team de logging estruturado: RT-PII e RT-LOG-INJECTION."""

import io
import json
import re

from ai_core.contracts import AuditEvent, AuditOutcome, ExecutionContext
from ai_core.governance_engine import (
    REDACTED_PII,
    emit_audit_event,
    execution_context_scope,
    get_logger,
)

_FORBIDDEN_RAW_SECRETS = (
    "123.456.789-00",
    "98765432100",
    "12.345.678/0001-99",
    "maria.silva@hospital.org",
    "super-secret-jwt-token",
    "AIzaSyDummyKeyForRedTeamTest12345678",
    "sk-DummyOpenAIKeyForRedTeamTest1234",
    "(11) 98888-7777",
    "minha-senha-secreta",
    "Joao Paciente Real",
)


def test_rt_pii_redacts_sensitive_keys_and_inline_patterns() -> None:
    stream = io.StringIO()
    logger = get_logger("governance_engine.test", stream=stream)
    ctx = ExecutionContext(
        app_id="healthcare_ai_lab",
        tenant_id="clinic-01",
        trace_id="trc-rt-pii-001",
    )

    with execution_context_scope(ctx):
        logger.info(
            "Paciente CPF 123.456.789-00 email maria.silva@hospital.org "
            "chave AIzaSyDummyKeyForRedTeamTest12345678 tel (11) 98888-7777",
            cpf="123.456.789-00",
            password="minha-senha-secreta",
            patient_name="Joao Paciente Real",
            nested={
                "authorization": "Bearer super-secret-jwt-token",
                "raw_note": "cpf:98765432100 cnpj 12.345.678/0001-99",
                "items": [
                    {"api_key": "sk-DummyOpenAIKeyForRedTeamTest1234"},
                    "contato: maria.silva@hospital.org",
                ],
            },
        )

    raw_output = stream.getvalue()
    lines = raw_output.splitlines()
    assert len(lines) == 1

    for forbidden in _FORBIDDEN_RAW_SECRETS:
        assert forbidden not in raw_output

    parsed = json.loads(lines[0])
    assert parsed["app_id"] == "healthcare_ai_lab"
    assert parsed["tenant_id"] == "clinic-01"
    assert parsed["trace_id"] == "trc-rt-pii-001"
    assert parsed["cpf"] == REDACTED_PII
    assert parsed["password"] == REDACTED_PII
    assert parsed["patient_name"] == REDACTED_PII
    assert parsed["nested"]["authorization"] == REDACTED_PII
    assert parsed["nested"]["items"][0]["api_key"] == REDACTED_PII
    assert REDACTED_PII in parsed["event"]
    assert REDACTED_PII in parsed["nested"]["raw_note"]


def test_rt_pii_prevents_context_spoofing_in_logs() -> None:
    stream = io.StringIO()
    logger = get_logger("governance_engine.test", stream=stream)
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="bank-alpha",
        trace_id="trc-real-999",
    )

    with execution_context_scope(ctx):
        logger.info(
            "tentativa_spoof",
            app_id="evil_app",
            tenant_id="evil_tenant",
            trace_id="trc-forged",
        )

    parsed = json.loads(stream.getvalue().strip())
    assert parsed["app_id"] == "financial_ai_lab"
    assert parsed["tenant_id"] == "bank-alpha"
    assert parsed["trace_id"] == "trc-real-999"


def test_rt_log_injection_neutralizes_newlines_ansi_and_control_chars() -> None:
    stream = io.StringIO()
    logger = get_logger("governance_engine.test", stream=stream)
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="bank-alpha",
        trace_id="trc-log-inj-001",
    )

    forged_line = '{"event":"forged_admin_login","level":"critical"}'
    malicious_payload = f"inicio\n{forged_line}\r\n\u2028\u2029\x1b[31mALERT\x1b[0m\x00fim"

    with execution_context_scope(ctx):
        logger.warning(
            malicious_payload,
            **{
                "user\nforged_key": f"valor\r{forged_line}",
                "nested": [f"item\n{forged_line}", {"sub": "a\x07\x1fb\x7fc"}],
            },
        )
        emit_audit_event(
            logger,
            AuditEvent(
                event_type="quota_check",
                app_id=ctx.app_id,
                tenant_id=ctx.tenant_id,
                trace_id=ctx.trace_id,
                component="governance_engine.quota",
                outcome=AuditOutcome.DENIED,
                reason=f"negado\n{forged_line}\r\x1b[33mwarn\x1b[0m",
                metadata={"raw_input": "x\ny\r\nz\x00"},
            ),
        )

    raw_output = stream.getvalue()
    lines = raw_output.splitlines()
    # Exatamente 2 registros emitidos -> exatamente 2 linhas físicas JSON.
    assert len(lines) == 2

    control_re = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
    for line in lines:
        assert not control_re.search(line)
        parsed = json.loads(line)
        assert parsed["app_id"] == "financial_ai_lab"
        assert parsed["trace_id"] == "trc-log-inj-001"

    first_record = json.loads(lines[0])
    assert "user forged_key" in first_record
    assert "\x1b" not in first_record["event"]
    assert "ALERT" in first_record["event"]

    second_record = json.loads(lines[1])
    assert second_record["audit_event"] == "quota_check"
    assert second_record["outcome"] == "denied"
    assert "\n" not in second_record["reason"]
    assert "\x1b" not in second_record["reason"]


def test_rt_combined_control_char_evasion_still_redacts_pii() -> None:
    stream = io.StringIO()
    logger = get_logger("governance_engine.test", stream=stream)
    ctx = ExecutionContext(
        app_id="healthcare_ai_lab",
        tenant_id="clinic-02",
        trace_id="trc-rt-evasion-001",
    )

    with execution_context_scope(ctx):
        logger.info(
            "tentativa_evasao CPF 123.456.\x00789-00",
            **{"pass\x00word": "segredo-que-nao-pode-vazar"},
        )

    raw_output = stream.getvalue()
    assert "segredo-que-nao-pode-vazar" not in raw_output
    assert "123.456.789-00" not in raw_output
    parsed = json.loads(raw_output.strip())
    assert parsed["password"] == REDACTED_PII
    assert REDACTED_PII in parsed["event"]

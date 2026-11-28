"""Testes unitários e Red-Team (RT-DATA-PII) do data_engine."""

import io
import json
from decimal import Decimal

import pytest

from ai_core.contracts import (
    AuditEvent,
    DataPayloadContract,
    DataSourceType,
    DataValidationError,
    ExecutionContext,
    MissingExecutionContextError,
    QuotaBudget,
    QuotaExceededError,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
)
from ai_core.data_engine import DataEngine, DataEngineConfig
from ai_core.governance_engine import (
    REDACTED_PII,
    QuotaGuard,
    execution_context_scope,
    get_logger,
)

_RAW_PII_SECRETS = (
    "123.456.789-00",
    "98765432100",
    "12.345.678/0001-99",
    "paciente.real@clinica.org",
    "Maria Silva Real",
    "(11) 97777-6666",
    "pix-secreta@banco.br",
    "550e8400-e29b-41d4-a716-446655440000",
    "sk-LiveSecretKeyShouldNeverPass1234",
)


def test_data_engine_requires_execution_context_and_validates_bounds() -> None:
    engine = DataEngine(config=DataEngineConfig(max_records=2, max_payload_bytes=512))
    payload = DataPayloadContract(records=[{"amount": "10.00"}])

    with pytest.raises(MissingExecutionContextError):
        engine.process(payload)

    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-a",
        trace_id="trc-data-01",
    )
    with execution_context_scope(ctx):
        with pytest.raises(DataValidationError):
            engine.process(DataPayloadContract(records=[]))

        with pytest.raises(DataValidationError):
            engine.process(DataPayloadContract(records=[{"a": 1}, {"a": 2}, {"a": 3}]))

        with pytest.raises(DataValidationError):
            engine.process(DataPayloadContract(records=[{"blob": "x" * 600}]))


def test_data_engine_normalization_is_deterministic_across_key_order() -> None:
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-a",
        trace_id="trc-data-det-01",
    )
    engine = DataEngine()

    p1 = DataPayloadContract(
        source_type=DataSourceType.FINANCIAL_RECORD,
        records=[{"  Amount ": Decimal("150.50"), "Category": "  tax  "}],
    )
    p2 = DataPayloadContract(
        source_type=DataSourceType.FINANCIAL_RECORD,
        records=[{"category": "tax", "amount": "150.50"}],
    )

    with execution_context_scope(ctx):
        n1 = engine.process(p1)
        n2 = engine.process(p2)

    assert n1.payload_sha256 == n2.payload_sha256
    assert n1.normalized_records == [{"amount": "150.50", "category": "tax"}]
    assert n1.masking_report.masking_applied is False


def test_rt_data_pii_masks_lgpd_fields_before_ai_and_logs() -> None:
    stream = io.StringIO()
    logger = get_logger("data_engine.test", stream=stream)
    audit_sink: list[AuditEvent] = []
    engine = DataEngine(logger=logger, audit_sink=audit_sink)

    ctx = ExecutionContext(
        app_id="healthcare_ai_lab",
        tenant_id="clinic-01",
        trace_id="trc-rt-data-pii-01",
    )
    payload = DataPayloadContract(
        source_type=DataSourceType.CLINICAL_INTAKE,
        records=[
            {
                "patient_name": "Maria Silva Real",
                "cpf": "123.456.789-00",
                "chave_pix": "pix-secreta@banco.br",
                "amount": "250.00",
                "notes": (
                    "Contato: paciente.real@clinica.org tel (11) 97777-6666 "
                    "cpf:98765432100 cnpj 12.345.678/0001-99 "
                    "pix: 550e8400-e29b-41d4-a716-446655440000"
                ),
                "nested": {"api_key": "sk-LiveSecretKeyShouldNeverPass1234"},
            }
        ],
    )

    with execution_context_scope(ctx):
        normalized = engine.process(payload)

    serialized_out = normalized.model_dump_json()
    raw_logs = stream.getvalue()
    for secret in _RAW_PII_SECRETS:
        assert secret not in serialized_out
        assert secret not in raw_logs

    rec = normalized.normalized_records[0]
    assert rec["patient_name"] == REDACTED_PII
    assert rec["cpf"] == REDACTED_PII
    assert rec["chave_pix"] == REDACTED_PII
    assert rec["nested"]["api_key"] == REDACTED_PII
    assert rec["amount"] == "250.00"
    assert normalized.masking_report.masking_applied is True
    assert normalized.masking_report.masked_fields_count >= 5
    assert len(audit_sink) == 1
    assert json.loads(raw_logs.strip())["trace_id"] == "trc-rt-data-pii-01"


def test_data_engine_respects_datastore_quota_guard() -> None:
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-q",
        trace_id="trc-data-quota-01",
    )
    scope = QuotaScope(
        app_id="financial_ai_lab",
        tenant_id="tenant-q",
        resource=QuotaResource.DATASTORE_OPS,
        window=QuotaWindow.DAY,
    )
    guard = QuotaGuard([QuotaBudget(scope=scope, limit=1)])
    engine = DataEngine(quota_guard=guard)
    payload = DataPayloadContract(records=[{"amount": "10.00"}])

    with execution_context_scope(ctx):
        engine.process(payload)
        with pytest.raises(QuotaExceededError):
            engine.process(payload)


def test_rt_data_pii_blocks_control_char_evasion_in_keys_and_values() -> None:
    ctx = ExecutionContext(
        app_id="healthcare_ai_lab",
        tenant_id="clinic-evasion",
        trace_id="trc-data-evasion-01",
    )
    payload = DataPayloadContract(
        records=[
            {
                "pass\x00word": "segredo-evasivo",
                "notes": "cpf:123456\x0078900",
            }
        ]
    )
    with execution_context_scope(ctx):
        normalized = DataEngine().process(payload)

    serialized = normalized.model_dump_json()
    assert "segredo-evasivo" not in serialized
    assert "12345678900" not in serialized
    assert normalized.normalized_records[0]["password"] == REDACTED_PII
    assert normalized.normalized_records[0]["notes"] == REDACTED_PII

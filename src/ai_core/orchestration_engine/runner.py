"""Executor multi-motor determinístico e idempotente do orchestration_engine."""

import json
import time
from collections.abc import Callable
from threading import RLock
from typing import Any

from pydantic import BaseModel, Field

from ai_core.ai_engine import MockModelProvider, ModelGateway, RawModelResponse
from ai_core.contracts import (
    AuditedDecisionContract,
    AuditEvent,
    AuditOutcome,
    DataSourceType,
    DecisionStatus,
    ExecutionContext,
    KnowledgeAnswer,
    LLMMode,
    MaskingReport,
    MLPredictionRequest,
    MLPredictionResult,
    MLTaskType,
    ModelGatewayError,
    ModelInferenceRequest,
    NormalizedDataContract,
    PromptSpec,
    WorkflowExecutionError,
    WorkflowRunRequest,
    WorkflowRunResult,
    WorkflowStepStatus,
    WorkflowStepTrace,
)
from ai_core.data_engine import DataEngine
from ai_core.decision_engine import DecisionEngine
from ai_core.document_engine import DocumentEngine
from ai_core.governance_engine import (
    QuotaGuard,
    emit_audit_event,
    get_execution_context,
    get_logger,
)
from ai_core.knowledge_engine import KnowledgeEngine
from ai_core.ml_engine import MLEngine


class _WorkflowTriageOutput(BaseModel):
    category: str = Field(..., min_length=2)
    summary: str = Field(..., min_length=2)
    confidence: float = Field(..., ge=0.0, le=1.0)


def _default_workflow_mock_provider() -> MockModelProvider:
    def _fin_handler(req: ModelInferenceRequest, ctx: ExecutionContext) -> RawModelResponse:
        records = req.sanitized_payload.normalized_records
        raw_cat = records[0].get("category") if records else None
        category = (
            str(raw_cat).strip() if isinstance(raw_cat, str) and raw_cat.strip() else "standard"
        )
        return RawModelResponse(
            raw_text=json.dumps(
                {
                    "category": category,
                    "summary": f"financial_triage:{ctx.tenant_id}",
                    "confidence": 0.93,
                }
            ),
            provider="mock",
            model_name="mock-workflow-v1",
            tokens_in=30,
            tokens_out=20,
            latency_ms=1.0,
        )

    def _health_handler(req: ModelInferenceRequest, ctx: ExecutionContext) -> RawModelResponse:
        records = req.sanitized_payload.normalized_records
        raw_cat = records[0].get("category") if records else None
        category = (
            str(raw_cat).strip()
            if isinstance(raw_cat, str) and raw_cat.strip()
            else "clinical_triage"
        )
        return RawModelResponse(
            raw_text=json.dumps(
                {
                    "category": category,
                    "summary": f"healthcare_triage:{ctx.tenant_id}",
                    "confidence": 0.91,
                }
            ),
            provider="mock",
            model_name="mock-workflow-v1",
            tokens_in=32,
            tokens_out=22,
            latency_ms=1.0,
        )

    def _know_handler(req: ModelInferenceRequest, _ctx: ExecutionContext) -> RawModelResponse:
        chunk_id = req.sanitized_payload.normalized_records[0]["chunk_id"]
        return RawModelResponse(
            raw_text=json.dumps(
                {
                    "answer": "Evidencia clinica recuperada com proveniencia auditavel.",
                    "cited_chunk_ids": [chunk_id],
                    "confidence": 0.92,
                }
            ),
            provider="mock",
            model_name="mock-workflow-v1",
            tokens_in=28,
            tokens_out=18,
            latency_ms=1.0,
        )

    return MockModelProvider(
        handlers={
            "workflow.financial_triage": _fin_handler,
            "workflow.healthcare_triage": _health_handler,
            "knowledge.grounded_synthesis": _know_handler,
        }
    )


class OrchestrationEngine:
    """Coordena fluxos entre motores com idempotência, retries limitados e trilha única."""

    def __init__(
        self,
        *,
        data_engine: DataEngine,
        document_engine: DocumentEngine,
        knowledge_engine: KnowledgeEngine,
        ai_gateway: ModelGateway,
        ml_engine: MLEngine,
        decision_engine: DecisionEngine,
        logger: Any | None = None,
        audit_sink: list[AuditEvent] | None = None,
    ) -> None:
        self._data_engine = data_engine
        self._document_engine = document_engine
        self._knowledge_engine = knowledge_engine
        self._ai_gateway = ai_gateway
        self._ml_engine = ml_engine
        self._decision_engine = decision_engine
        self._logger = logger if logger is not None else get_logger("orchestration_engine")
        self._audit_sink = audit_sink
        self._idempotency_lock = RLock()
        self._idempotency_cache: dict[tuple[str, str, str], WorkflowRunResult] = {}

    @classmethod
    def create_default(
        cls,
        *,
        quota_guard: QuotaGuard,
        logger: Any | None = None,
        audit_sink: list[AuditEvent] | None = None,
    ) -> "OrchestrationEngine":
        """Fábrica padrão conectando os 6 motores do Core em modo seguro."""
        shared_logger = logger if logger is not None else get_logger("orchestration_engine")
        ai_gateway = ModelGateway(
            quota_guard,
            providers={LLMMode.MOCK: _default_workflow_mock_provider()},
            logger=shared_logger,
            audit_sink=audit_sink,
        )
        return cls(
            data_engine=DataEngine(
                quota_guard=quota_guard,
                logger=shared_logger,
                audit_sink=audit_sink,
            ),
            document_engine=DocumentEngine(logger=shared_logger, audit_sink=audit_sink),
            knowledge_engine=KnowledgeEngine(
                model_gateway=ai_gateway,
                logger=shared_logger,
                audit_sink=audit_sink,
            ),
            ai_gateway=ai_gateway,
            ml_engine=MLEngine(logger=shared_logger, audit_sink=audit_sink),
            decision_engine=DecisionEngine(logger=shared_logger, audit_sink=audit_sink),
            logger=shared_logger,
            audit_sink=audit_sink,
        )

    def _record_audit(self, event: AuditEvent) -> None:
        if self._audit_sink is not None:
            self._audit_sink.append(event)
        emit_audit_event(self._logger, event)

    def _run_step(
        self,
        *,
        step_id: str,
        engine_name: str,
        fn: Callable[[], Any],
        traces: list[WorkflowStepTrace],
        max_retries: int = 0,
    ) -> Any:
        started = time.perf_counter()
        attempts = 0
        for attempt in range(1, max_retries + 2):
            attempts = attempt
            try:
                output = fn()
                duration_ms = round((time.perf_counter() - started) * 1000.0, 3)
                traces.append(
                    WorkflowStepTrace(
                        step_id=step_id,
                        engine_name=engine_name,
                        status=WorkflowStepStatus.SUCCEEDED,
                        attempts=attempts,
                        duration_ms=duration_ms,
                        detail=f"Etapa '{step_id}' concluída.",
                    )
                )
                return output
            except ModelGatewayError as exc:
                if exc.transient and attempt <= max_retries:
                    continue
                duration_ms = round((time.perf_counter() - started) * 1000.0, 3)
                traces.append(
                    WorkflowStepTrace(
                        step_id=step_id,
                        engine_name=engine_name,
                        status=WorkflowStepStatus.FAILED,
                        attempts=attempts,
                        duration_ms=duration_ms,
                        detail=f"Falha na etapa '{step_id}': {exc.message[:200]}",
                    )
                )
                raise
            except Exception as exc:
                duration_ms = round((time.perf_counter() - started) * 1000.0, 3)
                traces.append(
                    WorkflowStepTrace(
                        step_id=step_id,
                        engine_name=engine_name,
                        status=WorkflowStepStatus.FAILED,
                        attempts=attempts,
                        duration_ms=duration_ms,
                        detail=f"Falha na etapa '{step_id}': {str(exc)[:200]}",
                    )
                )
                raise

    def run(
        self,
        request: WorkflowRunRequest,
        *,
        context: ExecutionContext | None = None,
    ) -> WorkflowRunResult:
        """Executa o workflow solicitado sob contexto único com idempotência por tenant."""
        ctx = context if context is not None else get_execution_context()

        if request.idempotency_key is not None:
            cache_key = (ctx.app_id, ctx.tenant_id, request.idempotency_key)
            with self._idempotency_lock:
                cached = self._idempotency_cache.get(cache_key)
                if cached is not None:
                    return cached.model_copy(update={"idempotent_replay": True})

        started = time.perf_counter()
        if request.workflow_id == "financial_triage_v1":
            result = self._run_financial_triage(request, ctx, started)
        elif request.workflow_id == "healthcare_grounded_triage_v1":
            result = self._run_healthcare_grounded_triage(request, ctx, started)
        else:
            raise WorkflowExecutionError(
                f"Workflow '{request.workflow_id}' não registrado no orchestration_engine.",
                details={"trace_id": ctx.trace_id, "workflow_id": request.workflow_id},
            )

        if request.idempotency_key is not None:
            cache_key = (ctx.app_id, ctx.tenant_id, request.idempotency_key)
            with self._idempotency_lock:
                self._idempotency_cache[cache_key] = result

        self._record_audit(
            AuditEvent(
                event_type="workflow_executed",
                app_id=ctx.app_id,
                tenant_id=ctx.tenant_id,
                trace_id=ctx.trace_id,
                component="orchestration_engine.runner",
                outcome=AuditOutcome.ALLOWED,
                reason=(
                    f"Workflow '{request.workflow_id}' finalizado com status={result.status} "
                    f"(hitl={result.requires_human_review})."
                ),
                metadata={
                    "workflow_id": request.workflow_id,
                    "status": str(result.status),
                    "requires_human_review": result.requires_human_review,
                    "steps_count": len(result.step_traces),
                    "total_duration_ms": result.total_duration_ms,
                },
            )
        )
        return result

    def _run_financial_triage(
        self,
        request: WorkflowRunRequest,
        ctx: ExecutionContext,
        started: float,
    ) -> WorkflowRunResult:
        if request.data_payload is None:
            raise WorkflowExecutionError(
                "Workflow 'financial_triage_v1' exige 'data_payload'.",
                details={"trace_id": ctx.trace_id},
            )
        traces: list[WorkflowStepTrace] = []

        normalized = self._run_step(
            step_id="normalize_data",
            engine_name="data_engine",
            fn=lambda: self._data_engine.process(request.data_payload, context=ctx),  # type: ignore[arg-type]
            traces=traces,
        )

        knowledge_answer: KnowledgeAnswer | None = None
        if request.document_input is not None and request.knowledge_query is not None:
            extracted_policy = self._run_step(
                step_id="extract_policy_document",
                engine_name="document_engine",
                fn=lambda: self._document_engine.extract(request.document_input, context=ctx),  # type: ignore[arg-type]
                traces=traces,
            )
            self._run_step(
                step_id="index_policy_knowledge",
                engine_name="knowledge_engine",
                fn=lambda: self._knowledge_engine.index_document(extracted_policy, context=ctx),
                traces=traces,
            )
            knowledge_answer = self._run_step(
                step_id="query_policy_knowledge",
                engine_name="knowledge_engine",
                fn=lambda: self._knowledge_engine.query(request.knowledge_query, context=ctx),  # type: ignore[arg-type]
                traces=traces,
            )

        ml_result: MLPredictionResult | None = None
        if request.feature_vector is not None:
            ml_req = MLPredictionRequest(
                model_id="financial_anomaly_detector_v1",
                task_type=MLTaskType.ANOMALY_DETECTION,
                feature_vector=request.feature_vector,
            )
            ml_result = self._run_step(
                step_id="ml_anomaly_score",
                engine_name="ml_engine",
                fn=lambda: self._ml_engine.predict(ml_req, context=ctx),
                traces=traces,
            )
        else:
            traces.append(
                WorkflowStepTrace(
                    step_id="ml_anomaly_score",
                    engine_name="ml_engine",
                    status=WorkflowStepStatus.SKIPPED,
                    attempts=0,
                    duration_ms=0.0,
                    detail="Etapa ML ignorada: feature_vector não informado.",
                )
            )

        prompt = request.prompt_spec or PromptSpec(
            prompt_id="workflow.financial_triage",
            prompt_version="1.0.0",
            system_instruction="Classifique o registro financeiro sanitizado.",
            user_template="Emita categoria, resumo e confiança.",
        )
        candidate = self._run_step(
            step_id="ai_classification",
            engine_name="ai_engine",
            fn=lambda: self._ai_gateway.invoke(
                ModelInferenceRequest(
                    prompt=prompt,
                    sanitized_payload=normalized,
                    output_schema_name="_WorkflowTriageOutput",
                    estimated_tokens=96,
                ),
                _WorkflowTriageOutput,
                context=ctx,
            ),
            traces=traces,
            max_retries=1,
        )

        decision: AuditedDecisionContract = self._run_step(
            step_id="deterministic_decision",
            engine_name="decision_engine",
            fn=lambda: self._decision_engine.evaluate(
                candidate,
                normalized,
                request.decision_policy,
                context=ctx,
            ),
            traces=traces,
        )

        final_status = decision.status
        requires_hitl = decision.requires_human_review
        if (
            ml_result is not None
            and ml_result.is_anomaly
            and final_status != DecisionStatus.REJECTED
        ):
            final_status = DecisionStatus.REQUIRES_HUMAN_REVIEW
            requires_hitl = True
            traces.append(
                WorkflowStepTrace(
                    step_id="ml_anomaly_hitl_gate",
                    engine_name="orchestration_engine",
                    status=WorkflowStepStatus.REQUIRES_HUMAN_REVIEW,
                    attempts=1,
                    duration_ms=0.0,
                    detail="Anomalia detectada pelo ml_engine escalonada para revisão humana.",
                )
            )

        if (
            knowledge_answer is not None
            and not knowledge_answer.grounded
            and final_status != DecisionStatus.REJECTED
        ):
            final_status = DecisionStatus.REQUIRES_HUMAN_REVIEW
            requires_hitl = True
            traces.append(
                WorkflowStepTrace(
                    step_id="policy_abstention_hitl_gate",
                    engine_name="orchestration_engine",
                    status=WorkflowStepStatus.REQUIRES_HUMAN_REVIEW,
                    attempts=1,
                    duration_ms=0.0,
                    detail=(
                        "Política sem evidência suficiente (abstenção): "
                        "escalonado para revisão humana."
                    ),
                )
            )

        total_ms = round((time.perf_counter() - started) * 1000.0, 3)
        return WorkflowRunResult(
            workflow_id=request.workflow_id,
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            trace_id=ctx.trace_id,
            status=final_status,
            step_traces=traces,
            final_decision=decision,
            knowledge_answer=knowledge_answer,
            ml_result=ml_result,
            requires_human_review=requires_hitl,
            total_duration_ms=total_ms,
        )

    def _run_healthcare_grounded_triage(
        self,
        request: WorkflowRunRequest,
        ctx: ExecutionContext,
        started: float,
    ) -> WorkflowRunResult:
        if request.document_input is None or request.knowledge_query is None:
            raise WorkflowExecutionError(
                "Workflow 'healthcare_grounded_triage_v1' exige "
                "'document_input' e 'knowledge_query'.",
                details={"trace_id": ctx.trace_id},
            )
        traces: list[WorkflowStepTrace] = []

        extracted = self._run_step(
            step_id="extract_document",
            engine_name="document_engine",
            fn=lambda: self._document_engine.extract(request.document_input, context=ctx),  # type: ignore[arg-type]
            traces=traces,
        )
        self._run_step(
            step_id="index_knowledge",
            engine_name="knowledge_engine",
            fn=lambda: self._knowledge_engine.index_document(extracted, context=ctx),
            traces=traces,
        )
        knowledge_answer: KnowledgeAnswer = self._run_step(
            step_id="query_knowledge",
            engine_name="knowledge_engine",
            fn=lambda: self._knowledge_engine.query(request.knowledge_query, context=ctx),  # type: ignore[arg-type]
            traces=traces,
        )

        if not knowledge_answer.grounded:
            traces.append(
                WorkflowStepTrace(
                    step_id="abstention_hitl_gate",
                    engine_name="orchestration_engine",
                    status=WorkflowStepStatus.REQUIRES_HUMAN_REVIEW,
                    attempts=1,
                    duration_ms=0.0,
                    detail="Abstenção no knowledge_engine: escalonado para revisão humana.",
                )
            )
            total_ms = round((time.perf_counter() - started) * 1000.0, 3)
            return WorkflowRunResult(
                workflow_id=request.workflow_id,
                app_id=ctx.app_id,
                tenant_id=ctx.tenant_id,
                trace_id=ctx.trace_id,
                status=DecisionStatus.REQUIRES_HUMAN_REVIEW,
                step_traces=traces,
                knowledge_answer=knowledge_answer,
                requires_human_review=True,
                total_duration_ms=total_ms,
            )

        sanitized_for_ai = NormalizedDataContract(
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            trace_id=ctx.trace_id,
            source_type=DataSourceType.TEXT,
            schema_version="1.0",
            payload_sha256=extracted.content_sha256,
            normalized_records=[
                {
                    "doc_id": cit.doc_id,
                    "chunk_id": cit.chunk_id,
                    "excerpt": cit.excerpt,
                }
                for cit in knowledge_answer.citations
            ],
            masking_report=MaskingReport(masked_fields_count=0, masking_applied=False),
        )
        if request.data_payload is not None:
            sanitized_for_ai = self._run_step(
                step_id="sanitize_intake",
                engine_name="data_engine",
                fn=lambda: self._data_engine.process(request.data_payload, context=ctx),  # type: ignore[arg-type]
                traces=traces,
            )

        prompt = request.prompt_spec or PromptSpec(
            prompt_id="workflow.healthcare_triage",
            prompt_version="1.0.0",
            system_instruction="Avalie triagem clínica com base estrita em evidências.",
            user_template="Emita categoria, resumo e confiança.",
        )
        candidate = self._run_step(
            step_id="ai_triage_synthesis",
            engine_name="ai_engine",
            fn=lambda: self._ai_gateway.invoke(
                ModelInferenceRequest(
                    prompt=prompt,
                    sanitized_payload=sanitized_for_ai,
                    output_schema_name="_WorkflowTriageOutput",
                    estimated_tokens=96,
                ),
                _WorkflowTriageOutput,
                context=ctx,
            ),
            traces=traces,
            max_retries=1,
        )
        decision = self._run_step(
            step_id="deterministic_decision",
            engine_name="decision_engine",
            fn=lambda: self._decision_engine.evaluate(
                candidate,
                sanitized_for_ai,
                request.decision_policy,
                context=ctx,
            ),
            traces=traces,
        )
        total_ms = round((time.perf_counter() - started) * 1000.0, 3)
        return WorkflowRunResult(
            workflow_id=request.workflow_id,
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            trace_id=ctx.trace_id,
            status=decision.status,
            step_traces=traces,
            final_decision=decision,
            knowledge_answer=knowledge_answer,
            requires_human_review=decision.requires_human_review,
            total_duration_ms=total_ms,
        )


__all__ = ["OrchestrationEngine"]

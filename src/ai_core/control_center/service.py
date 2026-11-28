"""Control Center — Inspeção de catálogo vivo, cotas e traces isolados por tenant."""

from collections.abc import Sequence
from pathlib import Path

import yaml

from ai_core.contracts import (
    AuditEvent,
    ComponentCatalogEntry,
    ControlCenterError,
    ControlCenterSnapshot,
    ExecutionContext,
    QuotaResource,
    QuotaSnapshotEntry,
    QuotaWindow,
    TraceAuditSummary,
)
from ai_core.governance_engine import QuotaGuard, get_execution_context

_DEFAULT_MANIFEST_PATH = Path(__file__).resolve().parents[3] / "catalog" / "core-manifest.yaml"


class ControlCenterService:
    """Serviço somente leitura do plano de controle isolado por (app_id, tenant_id)."""

    def __init__(
        self,
        *,
        manifest_path: Path | None = None,
        quota_guard: QuotaGuard | None = None,
        audit_store: Sequence[AuditEvent] | None = None,
    ) -> None:
        self._manifest_path = manifest_path if manifest_path is not None else _DEFAULT_MANIFEST_PATH
        self._quota_guard = quota_guard
        self._audit_store: Sequence[AuditEvent] = audit_store if audit_store is not None else ()

    def _load_manifest(self) -> dict:
        if not self._manifest_path.exists():
            raise ControlCenterError(
                f"Manifesto não encontrado em '{self._manifest_path}'.",
            )
        try:
            data = yaml.safe_load(self._manifest_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ControlCenterError(f"Falha ao ler manifesto: {exc}") from exc
        if not isinstance(data, dict) or "components" not in data or "project" not in data:
            raise ControlCenterError("Manifesto YAML inválido para o Control Center.")
        return data

    def get_snapshot(
        self,
        *,
        context: ExecutionContext | None = None,
    ) -> ControlCenterSnapshot:
        """Retorna snapshot do catálogo, cotas e contagem de traces do tenant ativo."""
        ctx = context if context is not None else get_execution_context()
        manifest = self._load_manifest()

        components = [
            ComponentCatalogEntry(
                id=str(comp["id"]),
                name=str(comp["name"]),
                layer=str(comp["layer"]),
                status=str(comp["status"]),
                determinism_profile=str(comp["determinism_profile"]),
                uses_llm=bool(comp["quota_profile"]["uses_llm"]),
            )
            for comp in manifest["components"]
        ]

        quotas: list[QuotaSnapshotEntry] = []
        if self._quota_guard is not None:
            for res in (
                QuotaResource.LLM_REQUESTS,
                QuotaResource.LLM_TOKENS,
                QuotaResource.DATASTORE_OPS,
            ):
                quotas.append(
                    QuotaSnapshotEntry(
                        resource=res.value,
                        window=QuotaWindow.DAY.value,
                        remaining=self._quota_guard.get_remaining(
                            res,
                            QuotaWindow.DAY,
                            context=ctx,
                        ),
                    )
                )

        tenant_traces = {
            ev.trace_id
            for ev in self._audit_store
            if ev.app_id == ctx.app_id and ev.tenant_id == ctx.tenant_id
        }

        return ControlCenterSnapshot(
            project_id=str(manifest["project"]["id"]),
            project_version=str(manifest["project"]["version"]),
            monthly_budget_usd=float(manifest["finops_policy"]["monthly_budget_usd"]),
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            components=components,
            quotas=quotas,
            recent_traces_count=len(tenant_traces),
        )

    def get_trace_audit(
        self,
        trace_id: str,
        *,
        context: ExecutionContext | None = None,
    ) -> TraceAuditSummary:
        """Consulta eventos de um trace_id estritamente dentro do (app_id, tenant_id) ativo."""
        ctx = context if context is not None else get_execution_context()
        scoped_events = [
            ev
            for ev in self._audit_store
            if ev.trace_id == trace_id and ev.app_id == ctx.app_id and ev.tenant_id == ctx.tenant_id
        ]
        if not scoped_events:
            raise ControlCenterError(
                f"Trace '{trace_id}' não encontrado no escopo do tenant ativo.",
                details={"trace_id": trace_id, "app_id": ctx.app_id, "tenant_id": ctx.tenant_id},
            )
        return TraceAuditSummary(
            trace_id=trace_id,
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            events=scoped_events,
        )


__all__ = ["ControlCenterService"]

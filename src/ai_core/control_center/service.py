"""Control Center — Inspeção de catálogo vivo, cotas e traces isolados por tenant."""

from collections.abc import Sequence
from pathlib import Path

import yaml

from ai_core.contracts import (
    AppCatalogEntry,
    AppCatalogResponse,
    AppPlanSummary,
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
_DEFAULT_APPS_CATALOG_DIR = Path(__file__).resolve().parents[3] / "catalog" / "apps"


class ControlCenterService:
    """Serviço somente leitura do plano de controle isolado por (app_id, tenant_id)."""

    def __init__(
        self,
        *,
        manifest_path: Path | None = None,
        apps_catalog_dir: Path | None = None,
        quota_guard: QuotaGuard | None = None,
        audit_store: Sequence[AuditEvent] | None = None,
    ) -> None:
        self._manifest_path = manifest_path if manifest_path is not None else _DEFAULT_MANIFEST_PATH
        self._apps_catalog_dir = (
            apps_catalog_dir if apps_catalog_dir is not None else _DEFAULT_APPS_CATALOG_DIR
        )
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

    def list_apps(
        self,
        *,
        context: ExecutionContext | None = None,
    ) -> AppCatalogResponse:
        """Lista manifestos de Product Labs filtrados estritamente pelo app_id ativo."""
        ctx = context if context is not None else get_execution_context()
        apps: list[AppCatalogEntry] = []
        if not self._apps_catalog_dir.exists():
            return AppCatalogResponse(app_id=ctx.app_id, tenant_id=ctx.tenant_id, apps=apps)

        for manifest_file in sorted(self._apps_catalog_dir.glob("*-manifest.yaml")):
            try:
                data = yaml.safe_load(manifest_file.read_text(encoding="utf-8"))
            except Exception as exc:
                raise ControlCenterError(
                    f"Falha ao ler manifesto de app '{manifest_file.name}': {exc}"
                ) from exc
            if not isinstance(data, dict) or "app" not in data or not isinstance(data["app"], dict):
                raise ControlCenterError(f"Manifesto de app inválido em '{manifest_file.name}'.")
            app_meta = data["app"]
            app_id = str(app_meta.get("app_id", ""))
            if app_id != ctx.app_id:
                continue

            raw_plans = data.get("plans") or {}
            plans = [
                AppPlanSummary(
                    plan_name=str(plan_name),
                    llm_requests_per_day=int(plan_cfg.get("llm_requests_per_day", 0)),
                    llm_tokens_per_day=int(plan_cfg.get("llm_tokens_per_day", 0)),
                    datastore_ops_per_day=int(plan_cfg.get("datastore_ops_per_day", 0)),
                )
                for plan_name, plan_cfg in sorted(raw_plans.items())
                if isinstance(plan_cfg, dict)
            ]
            finops = data.get("finops_policy") or {}
            apps.append(
                AppCatalogEntry(
                    id=str(app_meta["id"]),
                    name=str(app_meta["name"]),
                    app_id=app_id,
                    status=str(app_meta["status"]),
                    version=str(app_meta["version"]),
                    blueprint=str(app_meta["blueprint"]),
                    monthly_budget_usd=float(finops.get("monthly_budget_usd", 0.0)),
                    plans=plans,
                )
            )

        return AppCatalogResponse(
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            apps=apps,
        )


__all__ = ["ControlCenterService"]

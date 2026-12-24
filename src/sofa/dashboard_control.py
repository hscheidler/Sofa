"""Runtime delegates behind the dashboard's ``/api/control`` route.

The HTTP handler validates the request and calls one method here. Each method delegates to the
project's existing entry point: the ledger owns pause/resume, the controller owns start/stop/launch,
the deploy module owns the update install, the decision module owns gate decisions and operator
notes, and the store owns their durable records. Keeping the state changes outside
``src/sofa/dashboard.py`` preserves the handler's stateless, no-writes boundary.
"""

from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Mapping

from diwan import Ledger, Refused


class ControlSurface:
    """One project's delegates for start/stop/update, pause/resume, decisions and operator notes."""

    def __init__(
        self,
        repo: Path | str,
        env: Mapping[str, str] | None = None,
        ledger_path: Path | str | None = None,
        *,
        ledger_factory: Any = None,
        request: Any = None,
        stop_controller: Any = None,
        launch: Any = None,
        serving: Any = None,
        decide: Any = None,
        record_guidance: Any = None,
        request_retrospective: Any = None,
        deploy_latest: Any = None,
        file_issue: Any = None,
    ) -> None:
        self.repo = Path(repo)
        self.env = dict(env or {})
        self._ledger_path = Path(ledger_path) if ledger_path is not None else None
        self._ledger_factory = ledger_factory
        self._request = request
        self._stop_controller = stop_controller
        self._launch = launch
        self._serving = serving
        self._decide = decide
        self._record_guidance = record_guidance
        self._request_retrospective = request_retrospective
        self._deploy_latest = deploy_latest
        self._file_issue = file_issue

    def _ledger(self) -> Any:
        if self._ledger_factory is not None:
            return self._ledger_factory()
        path = self._ledger_path
        if path is None:
            from .project_config import ledger_path
            try:
                path = ledger_path(self.repo)
            except Exception:
                path = self.repo / ".sofa" / "ledger.db"
        return Ledger(path)

    def _request_status(self) -> Any:
        if self._request is not None:
            return self._request(self.repo, "status")
        from . import controller as controller_module
        return controller_module.request(self.repo, "status")

    def _stop(self, current: Any) -> Any:
        if self._stop_controller is not None:
            return self._stop_controller(self.repo, current, force=False)
        from . import controller as controller_module
        return controller_module.stop_controller(self.repo, current, force=False)

    def _launch_controller(self) -> Any:
        profile = self.repo / ".sofa" / "project.json"
        if self._launch is not None:
            return self._launch(self.repo, self.env, profile, None, None, lambda _message: None)
        from . import controller as controller_module
        return controller_module.launch(self.repo, self.env, profile, None, None, lambda _message: None)

    @contextmanager
    def _store(self):
        if self._serving is not None:
            with self._serving(self.repo, self.env) as store:
                yield store
            return
        from .project import serving
        with serving(self.repo, self.env) as store:
            yield store

    @staticmethod
    def _operator_text(value: Any, field: str) -> str:
        from .planning import text
        return text(value, field).strip()

    def pause(self, reason: str) -> dict[str, Any]:
        message = self._operator_text(reason, "reason")
        ledger = self._ledger()
        ledger.pause("operator pause: " + message)
        return {"paused": ledger.paused_reason()}

    def resume(self, reason: str, actor: str = "operator") -> dict[str, Any]:
        message = self._operator_text(reason, "reason")
        ledger = self._ledger()
        paused = ledger.paused_reason()
        if not (isinstance(paused, str) and paused.startswith("operator pause")):
            raise Refused("ledger is not paused by the operator console")
        operator = (actor.strip() if isinstance(actor, str) and actor.strip() else "operator")
        ledger.resume(operator=operator + ": " + message)
        return {"paused": ledger.paused_reason()}

    def _controller_reason(self, reason: Any) -> str:
        return self._operator_text(reason, "reason") if isinstance(reason, str) and reason.strip() else "operator"

    @staticmethod
    def _budget_amount(value: Any) -> Decimal:
        if isinstance(value, bool) or value is None:
            raise ValueError("budget must be a positive USD amount")
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                raise ValueError("budget must be a positive USD amount")
            try:
                amount = Decimal(raw)
            except InvalidOperation as exc:
                raise ValueError("budget must be a positive USD amount") from exc
        elif isinstance(value, (int, float)):
            amount = Decimal(str(value))
        else:
            raise ValueError("budget must be a positive USD amount")
        if not amount.is_finite() or amount <= 0:
            raise ValueError("budget must be a positive USD amount")
        return amount

    def set_budget(self, budget: Any, actor: str = "operator") -> dict[str, Any]:
        """Update the project ledger pool budget through the ledger's own guard."""
        amount = self._budget_amount(budget)
        operator = actor.strip() if isinstance(actor, str) and actor.strip() else "operator"
        ledger = self._ledger()
        result = ledger.set_budget(amount, operator=operator + ": budget updated")
        return result if isinstance(result, dict) else {
            "soft_usd": float(amount), "hard_usd": float(amount)}

    def set_pool_parallel_tasks(self, pool: str, tasks: Any, actor: str = "operator") -> dict[str, Any]:
        """Persist one editable model pool's parallel task setting in today's operator binding."""
        from . import pool_settings
        result = pool_settings.set_parallel_tasks(self.repo, pool, tasks)
        return result if isinstance(result, dict) else {"pool": pool, "parallel_tasks": result}

    def set_gateway_optimizer(self, optimizer: Any, actor: str = "operator") -> dict[str, Any]:
        """Persist the project's speed/cost gateway optimizer setting."""
        from . import gateway_optimizer
        return gateway_optimizer.set_optimizer(self.repo, optimizer)

    def run_scheduled_task(self, name: Any, actor: str = "operator") -> dict[str, Any]:
        """Queue one configured scheduled task immediately without touching its schedule state."""
        import subprocess
        from .profile import declared_profile_name, load_profile
        from .project_config import load_workflow
        from .triggers import run_scheduled_task_now
        task_name = self._operator_text(name, "scheduled task")
        _cfg, template, _shared = load_workflow(self.repo)
        profile, _versions = load_profile(name=declared_profile_name(template))
        revision = subprocess.check_output(
            ["git", "-C", str(self.repo), "rev-parse", "HEAD^{commit}"], text=True).strip()
        with self._store() as store:
            return run_scheduled_task_now(store, self.repo, profile, revision, task_name)

    def create_issue(self, title: Any, description: Any, actor: str = "operator") -> dict[str, Any]:
        """File one trusted internal issue for intake through the CLI's filing entry point."""
        issue_title = self._operator_text(title, "title").strip()
        issue_description = self._operator_text(description, "description").strip()
        if self._file_issue is not None:
            result = self._file_issue(self.repo, self.env, issue_title, issue_description)
        else:
            from . import project as project_module
            result = project_module.file_issue(self.repo, self.env, issue_title, issue_description)
        return result if isinstance(result, dict) else {"id": str(result)}

    def start(self, reason: str) -> dict[str, Any]:
        self._controller_reason(reason)
        result = self._launch_controller()
        return result if isinstance(result, dict) else {"state": str(result)}

    def stop(self, reason: str) -> dict[str, Any]:
        self._controller_reason(reason)
        current = self._request_status()
        result = self._stop(current)
        return result if isinstance(result, dict) else {"state": str(result)}

    def _deploy_build(self) -> dict[str, Any]:
        if self._deploy_latest is not None:
            result = self._deploy_latest(self.repo)
            return result if isinstance(result, dict) else {"deployed": result}
        from . import deploy
        repo = Path(self.repo)
        try:
            deploy._git(repo, "fetch", "origin", "main")
            deploy._git(repo, "merge", "--ff-only", "origin/main")
        except Exception as exc:  # noqa: BLE001 - surfaced as a named refusal
            raise Refused("update could not sync origin/main: " + (str(exc) or type(exc).__name__)) from exc
        lib = Path(deploy.LIB)
        prefix = lib.parent.parent if lib.name == "sofa" and lib.parent.name == "libexec" else None
        try:
            if prefix is None:
                deploy.install(repo)
            else:
                deploy.install(repo, prefix)
        except Exception as exc:  # noqa: BLE001 - surfaced as a named refusal
            raise Refused("update install failed: " + (str(exc) or type(exc).__name__)) from exc
        return {"deployed_revision": deploy.installed_revision(lib)}

    def update(self, reason: str) -> dict[str, Any]:
        """Stop gracefully, install the latest build, then start the controller."""
        self._controller_reason(reason)
        from . import controller as controller_module
        current = self._request_status()
        if current and not controller_module.blocked_state(current):
            result = self._stop(current)
            blocked = controller_module.blocked_state(result)
            if blocked:
                raise Refused(blocked)
        deployed = self._deploy_build()
        result = self._launch_controller()
        state = result if isinstance(result, dict) else {"state": str(result)}
        return {**deployed, **state}

    def restart(self, reason: str) -> dict[str, Any]:
        self._operator_text(reason, "reason")
        from . import controller as controller_module
        current = self._request_status()
        if current and not controller_module.blocked_state(current):
            result = self._stop(current)
            blocked = controller_module.blocked_state(result)
            if blocked:
                raise Refused(blocked)
        result = self._launch_controller()
        return result if isinstance(result, dict) else {"state": str(result)}

    def decide(self, gate: str, decision: str, actor: str, answer: str) -> dict[str, Any]:
        from . import decisions as decisions_module
        with self._store() as store:
            item = store.issue(gate)
            metadata = item.get("metadata")
            sofa = metadata.get("sofa") if isinstance(metadata, dict) else None
            sofa = sofa if isinstance(sofa, dict) else {}
            raw_record = sofa.get("decision")
            record = raw_record if isinstance(raw_record, dict) else {}
            if item.get("type") == "gate":
                gate_id, waiter = gate, sofa.get("waiter")
                if not waiter:
                    raise Refused("gate has no waiting item")
                try:
                    waiter_meta = store.issue(waiter).get("metadata")
                    waiter_sofa = waiter_meta.get("sofa") if isinstance(waiter_meta, dict) else None
                    waiter_record = waiter_sofa.get("decision") if isinstance(waiter_sofa, dict) else None
                    if isinstance(waiter_record, dict):
                        record = waiter_record
                except Exception:
                    pass
            else:
                waiter = gate
                record_id = record.get("id")
                if not isinstance(record_id, str) or not record_id:
                    raise Refused("item has no waiting decision")
                gate_id = record_id
            if not (isinstance(actor, str) and actor.strip()):
                actor = str(record.get("owner") or "operator")
            writer = self._decide or decisions_module.decide
            result = writer(store, waiter, gate_id, decision, actor, answer)
        return result if isinstance(result, dict) else {"decision": result}

    def guidance(self, item: str, guidance: str, actor: str = "operator") -> dict[str, Any]:
        from . import decisions as decisions_module
        writer = self._record_guidance or decisions_module.record_operator_guidance
        with self._store() as store:
            return writer(store, item, guidance, actor)

    def retrospective(self, item: str, reason: str, human: str = "",
                      actor: str = "operator") -> dict[str, Any]:
        from . import decisions as decisions_module
        writer = self._request_retrospective or decisions_module.request_operator_retrospective
        with self._store() as store:
            return writer(store, item, reason, human, actor)

    def set_priority(self, item: str, priority: Any, actor: str = "operator") -> dict[str, Any]:
        """Update one work item's fixed 0..4 priority from the item popup."""
        raw = str(priority or "").strip().split("-", 1)[0]
        if raw not in {"0", "1", "2", "3", "4"}:
            raise ValueError("priority must be 0-urgent, 1-high, 2-normal, 3-low or 4-backlog")
        with self._store() as store:
            store.issue(item)
            updated = store.update(item, priority=int(raw))
        return {"id": item, "priority": int(raw), "state": str(updated.get("status") or "")}

    def reopen(self, item: str, reason: str = "", actor: str = "operator") -> dict[str, Any]:
        """Reopen a closed item, preserving its worktree and metadata for the next step."""
        with self._store() as store:
            current = store.issue(item)
            if str(current.get("status") or "") != "closed":
                raise Refused("item is not closed")
            updated = store.reopen(item, actor)
        return {"id": item, "state": str(updated.get("status") or "open"),
                "reason": self._operator_text(reason, "reason") if reason else ""}

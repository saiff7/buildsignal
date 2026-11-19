"""BuildSignal management commands.

init | seed | reset-demo | evaluate | evaluate-ai | verify-audit | export-scenarios
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

from app.config import get_settings  # noqa: E402


def init_db() -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    command.upgrade(cfg, "head")
    from app.database import SessionLocal
    from app.services.readiness_engine.config_store import ensure_rule_versions

    with SessionLocal() as db:
        created = ensure_rule_versions(db)
        db.commit()
    print(f"Database ready ({get_settings().database_url.split(':', 1)[0]}); rule versions created: {created}")


def seed() -> None:
    from app.database import SessionLocal
    from app.seed.seed import run_seed

    with SessionLocal() as db:
        summary = run_seed(db)
    new = sum(1 for i in summary["imports"] if not i["idempotent"])
    print(
        f"Seed complete: project_id={summary['project_id']} project_created={summary['project_created']} "
        f"new_imports={new} idempotent_imports={len(summary['imports']) - new} "
        f"demo_review_actions={summary['review_actions_created']}"
    )


def reset_demo() -> None:
    s = get_settings()
    if s.database_url.startswith("sqlite:///"):
        Path(s.database_url.removeprefix("sqlite:///")).unlink(missing_ok=True)
    else:
        import app.models  # noqa: F401
        from app.database import Base, engine

        Base.metadata.drop_all(engine)
        with engine.begin() as conn:
            conn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    shutil.rmtree(s.upload_dir, ignore_errors=True)
    init_db()
    seed()


def evaluate() -> int:
    from app.database import SessionLocal
    from app.services.evaluation.runner import run_and_persist

    out_dir = BACKEND / "evaluation" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    failed = 0
    with SessionLocal() as db:
        for run in run_and_persist(db, "all", "cli:make-evaluate"):
            m = json.loads(run.metrics_json)
            results = json.loads(run.results_json)
            (out_dir / f"{run.evaluation_name}.json").write_text(
                json.dumps(
                    {
                        "evaluation_run_id": run.id,
                        "name": run.evaluation_name,
                        "dataset_version": run.dataset_version,
                        "rule_set": run.rule_version,
                        "metrics": m,
                        "results": results,
                    },
                    indent=2,
                    default=str,
                )
            )
            fl = m["finding_level"]
            print(
                f"[{run.evaluation_name}] cases={m['cases']} passed={m['passed']} failed={m['failed']} "
                f"precision={fl['precision']} recall={fl['recall']} f1={fl['f1']} "
                f"classification_accuracy={m['classification_accuracy']} false_clear={m['false_clear_count']} "
                f"false_positive={m['false_positive_count']} evidence_coverage={m['evidence_coverage']} "
                f"critical={m['critical_passed']}/{m['critical_cases']} "
                f"reproducible={m['reproducible_cases']}/{m['cases']}"
            )
            for r in results:
                if not r["passed"]:
                    print(
                        f"  FAILED {r['id']}: {r['name']} missing={r.get('missing')} unexpected={r.get('unexpected')} "
                        f"error={r.get('error')}"
                    )
            failed += m["failed"] + m["false_clear_count"]
    return 1 if failed else 0


def evaluate_ai() -> None:
    from app.database import SessionLocal
    from app.services.evaluation.ai_eval import run_ai_evaluation

    with SessionLocal() as db:
        run = run_ai_evaluation(db, "cli:make-evaluate-ai")
        m = json.loads(run.metrics_json)
    out = BACKEND / "evaluation" / "results" / "ai_field_note_extraction.json"
    out.write_text(
        json.dumps(
            {"evaluation_run_id": run.id, "status": run.status, "metrics": m, "results": json.loads(run.results_json)},
            indent=2,
        )
    )
    print(f"[ai_field_note_extraction] status={run.status} " + json.dumps(m))


def verify_audit() -> int:
    from app.database import SessionLocal
    from app.services.audit.chain import verify_chain

    with SessionLocal() as db:
        v = verify_chain(db)
    print(json.dumps(v.as_dict(), indent=2))
    return 0 if v.valid else 1


def export_scenarios() -> None:
    from app.services.evaluation.scenarios import DATASET_VERSION, export_json

    path = BACKEND / "evaluation" / "golden_scenarios.json"
    path.write_text(json.dumps({"dataset_version": DATASET_VERSION, "scenarios": export_json()}, indent=1))
    print(f"Wrote {path}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "command", choices=["init", "seed", "reset-demo", "evaluate", "evaluate-ai", "verify-audit", "export-scenarios"]
    )
    cmd = p.parse_args().command
    rc = {
        "init": init_db,
        "seed": seed,
        "reset-demo": reset_demo,
        "evaluate": evaluate,
        "evaluate-ai": evaluate_ai,
        "verify-audit": verify_audit,
        "export-scenarios": export_scenarios,
    }[cmd]()
    sys.exit(rc or 0)

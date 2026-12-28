"""Validation guard for `.github/workflows/ci.yml`.

Ensures the automated CI workflow stays well-formed, least-privilege, version-pinned
in lockstep with `deploy-web.yml`, and enforces both web/Python test suites plus the
`web/dist` privacy audit.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

ROOT = Path(__file__).resolve().parents[1]
CI_WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
DEPLOY_WORKFLOW = ROOT / ".github" / "workflows" / "deploy-web.yml"


def _load_workflow(path: Path) -> dict:
    assert path.is_file(), f"missing workflow: {path}"
    doc = yaml.safe_load(path.read_text())
    assert isinstance(doc, dict), f"{path} did not parse to a mapping"
    if True in doc and "on" not in doc:
        doc["on"] = doc.pop(True)
    return doc


@pytest.fixture(scope="module")
def ci_doc() -> dict:
    return _load_workflow(CI_WORKFLOW)


@pytest.fixture(scope="module")
def deploy_doc() -> dict:
    return _load_workflow(DEPLOY_WORKFLOW)


def test_ci_yaml_parses_with_web_and_python_jobs(ci_doc: dict):
    assert ci_doc.get("name") == "CI"
    assert {"web", "python"} <= set(ci_doc.get("jobs", {}))


def test_ci_triggers_on_push_and_pull_request(ci_doc: dict):
    on = ci_doc["on"]
    assert "pull_request" in on
    assert "main" in on.get("push", {}).get("branches", [])


def test_ci_permissions_are_read_only(ci_doc: dict):
    assert ci_doc.get("permissions") == {"contents": "read"}


def test_ci_tool_versions_match_deploy_workflow(ci_doc: dict, deploy_doc: dict):
    ci_env = ci_doc.get("env", {})
    deploy_env = deploy_doc.get("env", {})
    for key in ("NODE_VERSION", "PYTHON_VERSION", "UV_VERSION"):
        assert key in ci_env, f"CI missing {key}"
        assert re.fullmatch(r"\d+(\.\d+){1,2}", str(ci_env[key]))
        assert str(ci_env[key]) == str(deploy_env[key]), (
            f"CI/deploy tool drift on {key}: ci={ci_env[key]} vs deploy={deploy_env[key]}"
        )


def test_ci_actions_are_pinned_and_jobs_have_timeouts(ci_doc: dict):
    for name, job in ci_doc["jobs"].items():
        assert isinstance(job.get("timeout-minutes"), int) and job["timeout-minutes"] > 0, (
            f"job {name} missing timeout-minutes"
        )
        for step in job.get("steps", []):
            uses = step.get("uses")
            if not uses:
                continue
            assert "@" in uses, f"unpinned action in {name}: {uses}"
            ref = uses.split("@", 1)[1]
            assert ref not in {"main", "master", "latest", "HEAD"}, (
                f"floating action ref in {name}: {uses}"
            )


def test_ci_enforces_typecheck_tests_privacy_audit_and_pytest(ci_doc: dict):
    web_runs = "\n".join(str(s.get("run", "")) for s in ci_doc["jobs"]["web"]["steps"])
    assert "tsc --noEmit" in web_runs
    assert "tsconfig.node.json" in web_runs
    assert "tsx --test" in web_runs
    assert "npm run build" in web_runs
    for needle in ("/Volumes/", "/Users/", "adobe-screenshot", "plate-fontid", "adobe_to_ofl"):
        assert needle in web_runs, f"privacy audit missing banned needle {needle!r}"

    py_runs = "\n".join(str(s.get("run", "")) for s in ci_doc["jobs"]["python"]["steps"])
    assert "libcairo2" in py_runs
    assert ".[dev,render]" in py_runs
    assert "pytest" in py_runs

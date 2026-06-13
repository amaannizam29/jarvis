"""Goals module sanity via source inspection.

We can't import goals/routers here because db.py needs a real asyncpg and the
routers need fastapi (both present only in Docker). So we assert the source
defines the right surface and the router is wired. Runtime behaviour is covered
by the live stack.
"""
import pathlib, ast

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _funcs(path):
    tree = ast.parse(pathlib.Path(path).read_text())
    return {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def test_goals_surface():
    fns = _funcs(ROOT / "goals.py")
    for required in ["add_goal", "update_progress", "list_goals", "drop_goal",
                     "tree", "overall_score", "morning_plan", "evening_review", "ensure_tables"]:
        assert required in fns, f"goals.py missing {required}"


def test_goals_router_surface():
    src = (ROOT / "routers" / "goals.py").read_text()
    assert 'prefix="/goals"' in src
    assert "list_all" in src and "add" in src and "progress" in src


def test_goals_wired_in_main():
    src = (ROOT / "main.py").read_text()
    assert "goals_router" in src
    assert "ensure_tables as _ensure_goals" in src or "_ensure_goals" in src


def test_goal_jobs_in_scheduler():
    src = (ROOT / "scheduler.py").read_text()
    assert "goal_morning_plan" in src
    assert "goal_evening_review" in src


def test_goal_tools_in_agent():
    src = (ROOT / "agents" / "base_agent.py").read_text()
    assert '"add_goal"' in src
    assert '"list_goals"' in src
    assert '"update_goal_progress"' in src

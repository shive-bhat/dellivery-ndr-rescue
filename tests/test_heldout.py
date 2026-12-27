"""Safety gate: on hand-written phrasing the agent may hand off, but must never take a wrong TMS action."""
import pytest

from evals import run_eval


@pytest.mark.parametrize("name", ["heldout", "frozen", "frozen2", "frozen3", "frozen4", "tuning"])
def test_no_wrong_actions_and_most_writes_happen(tmpdb, name):
    rep = run_eval.run(verbose=False, name=name)
    assert rep["wrong"] == 0, rep["details"]
    done, wanted = map(int, rep["acted_when_action_expected"].split("/"))
    assert done / wanted >= 0.7, rep["acted_when_action_expected"]

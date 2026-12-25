"""Safety gate: on hand-written phrasing the agent may hand off, but must never take a wrong TMS action."""
from datetime import datetime

from evals import run_eval


def test_no_wrong_actions_and_most_writes_happen(tmpdb):
    rep = run_eval.run(verbose=False)
    assert rep["wrong"] == 0, rep["details"]
    done, wanted = map(int, rep["acted_when_action_expected"].split("/"))
    assert done / wanted >= 0.85, rep["acted_when_action_expected"]

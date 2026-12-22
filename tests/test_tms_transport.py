import httpx
import pytest

from app import tms as tmsmod
from app.tms import TMS, TMSError, TMSUnavailable


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


def make(handler, **kw):
    fc = FakeClock()
    client = httpx.Client(transport=httpx.MockTransport(handler))
    t = TMS("k-" + str(id(handler)), "http://tms", client=client, sleep=fc.sleep, monotonic=fc.now, use_ledger=False, **kw)
    t.limiter.sleep = fc.sleep
    t.limiter.clock = fc.now
    return t, fc


def test_pagination_follows_next_page_until_null():
    pages = {1: {"data": [{"awb": "A"}, {"awb": "B"}], "next_page": 2},
             2: {"data": [{"awb": "C"}], "next_page": 3},
             3: {"data": [], "next_page": None}}

    def h(req):
        return httpx.Response(200, json=pages[int(req.url.params["page"])])

    t, _ = make(h)
    assert [x["awb"] for x in t.iter_ndr()] == ["A", "B", "C"]


def test_429s_do_not_consume_retry_budget():
    calls = {"n": 0}

    def h(req):
        calls["n"] += 1
        if calls["n"] <= 10:  # more 429s than max_retries
            return httpx.Response(429, headers={"Retry-After": "1"})
        return httpx.Response(200, json={"ok": True})

    t, _ = make(h, max_retries=2)
    assert t._request("GET", "/v1/x") == {"ok": True}


@pytest.mark.parametrize("bad", ["nan", "inf", "-5", "soon", ""])
def test_malformed_retry_after_does_not_crash(bad):
    calls = {"n": 0}

    def h(req):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": bad})
        return httpx.Response(200, json={"ok": 1})

    t, _ = make(h)
    assert t._request("GET", "/v1/x") == {"ok": 1}


def test_5xx_retries_then_succeeds():
    seq = iter([503, 500, 200])

    def h(req):
        c = next(seq)
        return httpx.Response(c, json={"ok": 1})

    t, _ = make(h)
    assert t._request("GET", "/v1/x") == {"ok": 1}


def test_5xx_exhausts_retry_budget():
    t, _ = make(lambda r: httpx.Response(503), max_retries=2)
    with pytest.raises(TMSUnavailable):
        t._request("GET", "/v1/x")


def test_overall_deadline_stops_endless_429s():
    t, _ = make(lambda r: httpx.Response(429, headers={"Retry-After": "5"}), deadline_s=20.0)
    with pytest.raises(TMSUnavailable, match="deadline"):
        t._request("GET", "/v1/x")


def test_4xx_is_not_retried():
    n = {"c": 0}

    def h(req):
        n["c"] += 1
        return httpx.Response(422, json={"error": {"code": "bad", "message": "no"}})

    t, _ = make(h)
    with pytest.raises(TMSError) as e:
        t._request("POST", "/v1/x", body={})
    assert e.value.status == 422 and n["c"] == 1


def test_transport_errors_are_retried():
    seq = iter(["boom", "ok"])

    def h(req):
        if next(seq) == "boom":
            raise httpx.ConnectTimeout("t")
        return httpx.Response(200, json={"ok": 1})

    t, _ = make(h)
    assert t._request("GET", "/v1/x") == {"ok": 1}


def test_rate_limiter_never_exceeds_window():
    fc = FakeClock()
    rl = tmsmod.RateLimiter(per_minute=5, clock=fc.now, sleep=fc.sleep)
    stamps = []
    for _ in range(12):
        rl.acquire()
        stamps.append(fc.t)
    for i in range(len(stamps)):
        in_window = [s for s in stamps if stamps[i] - 60 < s <= stamps[i]]
        assert len(in_window) <= 5

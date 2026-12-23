"""Concurrency: a shared LLMClient is safe, and clients made for separate nodes share nothing."""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from helpers import FakeCreate
from test_advocates import VALID, fixture

from tribunal.agents import run_advocate
from tribunal.assets import ADVOCATE_SLUGS
from tribunal.llm import LLMClient


def test_the_lazy_api_function_is_built_exactly_once_under_8_threads(kit):
    c = LLMClient(kit.settings)
    built = []
    fake = FakeCreate([kit.reply(VALID) for _ in range(8)])

    def slow_make():
        built.append(threading.get_ident())
        time.sleep(0.05)  # widen the race window
        return fake

    c.provider.make_create = slow_make
    barrier = threading.Barrier(8)

    def go(_):
        barrier.wait()
        return run_advocate("jon_snow", c)

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(go, range(8)))
    assert len(built) == 1
    assert len(fake.requests) == 8 and all(r.output.agent.slug == "jon_snow" for r in results)


def test_a_shared_client_keeps_each_threads_records_apart(kit):
    """Four advocates at once on ONE client: every result holds only its own calls and output."""
    replies = {}
    for slug in ADVOCATE_SLUGS:
        out = fixture("valid_advocate.json")
        out["position"] = f"MARK-{slug.upper()} the killing was a last resort."
        replies[slug] = out

    class ByPrompt(FakeCreate):
        def __call__(self, **kwargs):
            time.sleep(0.02)
            text = kit.everything(kwargs)
            slug = next(s for s in ADVOCATE_SLUGS if f"YOUR PROFILE: {_name(s)}" in text)
            return kit.reply(replies[slug])

    def _name(slug):
        from tribunal.assets import load_all
        return load_all().advocates[slug].name

    c = LLMClient(kit.settings, create=ByPrompt([]))
    with ThreadPoolExecutor(4) as pool:
        results = dict(zip(ADVOCATE_SLUGS, pool.map(lambda s: run_advocate(s, c), ADVOCATE_SLUGS)))
    for slug, r in results.items():
        assert f"MARK-{slug.upper()}" in r.output.position
        assert [rec.agent for rec in r.records] == [slug]


def test_separate_clients_share_no_state(kit):
    a, b = LLMClient(kit.settings), LLMClient(kit.settings)
    assert a._create_lock is not b._create_lock and a.provider is not b.provider
    assert a.settings is b.settings or a.settings == b.settings  # same values; no mutation by calls
    before = dict(a.settings)
    a._create = FakeCreate([kit.reply(VALID)])
    run_advocate("jon_snow", a)
    assert a.settings == before and b._create is None

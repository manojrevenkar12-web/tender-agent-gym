import pytest

from tender.config import agent, lab, world


@pytest.fixture(scope="session")
def W():
    return world()


@pytest.fixture(scope="session")
def A():
    return agent()


@pytest.fixture(scope="session")
def L():
    return lab()


@pytest.fixture(scope="session")
def small(W):
    """A two-week world with a handful of small tenders, for fast simulation tests."""
    w = dict(W, days=10, tenders_per_week=4.0, lanes={"median": 25, "sigma": 0.3, "min": 10, "max": 40})
    return w

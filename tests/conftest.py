from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def _fixture_json_files() -> list[Path]:
    if not FIXTURES.exists():
        return []
    return [p for p in FIXTURES.iterdir() if p.suffix == ".json"]


@pytest.fixture(autouse=True)
def _skip_if_no_fixtures(request):
    """Skip fixture-driven tests if the fixtures directory is empty.

    Fixtures are derived from a real HAR capture and are gitignored to avoid
    publishing personal league data. A fresh clone will have no fixtures; tests
    that need them should be marked with `@pytest.mark.uses_fixtures`.
    """
    if request.node.get_closest_marker("uses_fixtures") and not _fixture_json_files():
        pytest.skip("no HAR fixtures present (see README for regenerating them)")


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "uses_fixtures: test depends on tests/fixtures/*.json captured from a real HAR",
    )


def load(name: str):
    import json

    with (FIXTURES / name).open() as f:
        return json.load(f)


def find_fixture(*substrings: str) -> str:
    """Return the first fixture filename containing all given substrings."""
    for fn in _fixture_json_files():
        name = fn.name.lower()
        if all(s.lower() in name for s in substrings):
            return fn.name
    raise FileNotFoundError(f"No fixture matches {substrings}")

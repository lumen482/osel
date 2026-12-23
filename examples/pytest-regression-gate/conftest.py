"""pytest wiring: two options, a place to collect scores, and a report at the end."""

import pytest
from regression_gate import Scores

# The version under development. pytest tests this one unless you pass --app-version.
CURRENT_VERSION = "v2"

GATE = "test_no_real_regression"
REPORTS = pytest.StashKey[dict]()


def pytest_addoption(parser):
    parser.addoption(
        "--app-version", default=CURRENT_VERSION,
        help="which version of the app to test (default: %(default)s, the one under development)",
    )
    parser.addoption("--record-baseline", action="store_true", help="save the scores as the new baseline")


@pytest.fixture(scope="session")
def app_version(request):
    return request.config.getoption("--app-version")


@pytest.fixture(scope="session")
def scores():
    """{case id: score}, filled by the tests and read by the gate."""
    return Scores()


@pytest.fixture
def show_report(request):
    reports = request.config.stash.setdefault(REPORTS, {})
    name = request.node.name
    reports[name] = "The gate stopped before it could compare anything. See the error above."

    def show(text):
        reports[name] = text

    return show


def pytest_collection_modifyitems(items):
    items.sort(key=lambda item: item.name.startswith(GATE))  # gates run last


def pytest_terminal_summary(terminalreporter, config):
    if config.option.collectonly:
        return
    if config.pluginmanager.hasplugin("dsession"):  # pytest-xdist: the tests ran in other processes
        reports = [
            "Running under pytest-xdist: the gate's report is not shown here. Run in one process to see it."
        ]
    else:
        reports = list(config.stash.get(REPORTS, {}).values()) or [
            "The regression gate did not run: no scores were compared with the baseline.\n"
            "Run the whole suite, without -k or --lf, to check for a regression."
        ]
    terminalreporter.section("osel regression gate")
    for report in reports:
        terminalreporter.write_line(report)

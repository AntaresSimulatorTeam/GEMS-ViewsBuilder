# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""Fixtures of the functional tests. See README.md.

Each pipeline runs once per session, with `scripts/run.sh`, on a copy of `scripts/` and `study/` in a
temporary folder. The pipelines that the selected tests need start at the same time.

Executables: Antares Simulator from `ANTARES_SOLVER` (or `antares-solver` on the PATH); GemsPy and GVB
from the Python environment of the tests. Without Antares Simulator, the tests of the `simulator` and
`simulator-hybrid` pipelines are skipped, except in CI (`CI` set), where they fail.

Each test that takes a `pipeline` argument runs once per pipeline, with the marker of the pipeline
(`simulator`, `simulator_hybrid`, `gemspy`): `pytest tests/functional -m simulator` runs one pipeline.
`@pytest.mark.pipelines(...)` restricts a test to some pipelines.
"""

import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "scripts"))

PIPELINES = ("simulator", "simulator-hybrid", "gemspy")
NEEDS_SIMULATOR = ("simulator", "simulator-hybrid")
TIMEOUT_SECONDS = 900
SELECTED = pytest.StashKey[set[str]]()


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "functional: functional test, runs Antares Simulator, GemsPy and GVB")
    config.addinivalue_line("markers", "pipelines(*names): run the test for these pipelines only")
    for pipeline in PIPELINES:
        config.addinivalue_line("markers", f"{marker_name(pipeline)}: test of the pipeline {pipeline}")


def marker_name(pipeline: str) -> str:
    return pipeline.replace("-", "_")


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    if "pipeline" not in metafunc.fixturenames:
        return
    restricted = metafunc.definition.get_closest_marker("pipelines")
    names = restricted.args if restricted else PIPELINES
    metafunc.parametrize("pipeline", [pytest.param(p, marks=getattr(pytest.mark, marker_name(p)), id=p) for p in names])


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if HERE in Path(str(item.path)).parents:
            item.add_marker(pytest.mark.functional)


def pytest_collection_finish(session: pytest.Session) -> None:
    """Remember the pipelines of the selected tests, to start them together."""
    selected = set()
    for item in session.items:
        callspec = getattr(item, "callspec", None)
        if callspec is not None and "pipeline" in callspec.params:
            selected.add(callspec.params["pipeline"])
    session.config.stash[SELECTED] = selected


@dataclass
class Run:
    pipeline: str
    returncode: int
    log: str

    def require_success(self) -> None:
        if self.returncode != 0:
            pytest.fail(f"pipeline {self.pipeline} failed (exit code {self.returncode}), end of its log:\n{self.log}")


class Runner:
    """Runs the pipelines in a copy of the functional tests, each once."""

    def __init__(self, root: Path, antares_solver: str | None) -> None:
        self.root = root
        self.antares_solver = antares_solver
        functional = root / "functional"
        ignore = shutil.ignore_patterns("output", "logs", "work", "__pycache__")
        shutil.copytree(HERE / "scripts", functional / "scripts", ignore=ignore)
        shutil.copytree(HERE / "study", functional / "study", ignore=ignore)
        self.run_script = functional / "scripts/run.sh"
        self.study = functional / "study"
        # what the checks read: one link per pipeline that succeeded, as in the work folder of run.sh
        self.work = root / "work"
        self.work.mkdir()
        self._processes: dict[str, subprocess.Popen[str]] = {}
        self._runs: dict[str, Run] = {}

    def available(self, pipeline: str) -> bool:
        return pipeline not in NEEDS_SIMULATOR or self.antares_solver is not None

    def start(self, pipelines: set[str]) -> None:
        bin_folder = Path(sys.executable).parent
        for pipeline in sorted(pipelines):
            if pipeline in self._processes or not self.available(pipeline):
                continue
            env = os.environ | {
                "WORK": str(self.root / f"work-{pipeline}"),
                "CHECKS": "0",
                "GVB": str(bin_folder / "gems-views-builder"),
                "GEMSPY": str(bin_folder / "gemspy"),
                "PYTHON": sys.executable,
                "ANTARES_SOLVER": self.antares_solver or "",
            }
            self._processes[pipeline] = subprocess.Popen(
                ["bash", str(self.run_script), pipeline],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )

    def run(self, pipeline: str) -> Run:
        """The run of a pipeline, started if needed. Skips (fails in CI) without Antares Simulator."""
        if not self.available(pipeline):
            message = f"pipeline {pipeline}: no Antares Simulator (set ANTARES_SOLVER)"
            if os.environ.get("CI"):
                pytest.fail(message)
            pytest.skip(message)
        if pipeline not in self._runs:
            self.start({pipeline})
            output, _ = self._processes[pipeline].communicate(timeout=TIMEOUT_SECONDS)
            returncode = self._processes[pipeline].returncode
            log = self.root / f"work-{pipeline}" / f"{pipeline}.log"
            text = log.read_text() if log.is_file() else output
            self._runs[pipeline] = Run(pipeline, returncode, "\n".join(text.splitlines()[-30:]))
            if returncode == 0:
                (self.work / pipeline).symlink_to((self.root / f"work-{pipeline}" / pipeline).resolve())
        return self._runs[pipeline]

    def stop(self) -> None:
        for process in self._processes.values():
            if process.poll() is None:
                process.kill()


@pytest.fixture(scope="session")
def runner(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Iterator[Runner]:
    antares_solver = os.environ.get("ANTARES_SOLVER") or shutil.which("antares-solver")
    runner = Runner(tmp_path_factory.mktemp("functional"), antares_solver)
    runner.start(request.config.stash.get(SELECTED, set()))
    yield runner
    runner.stop()


@pytest.fixture(scope="session")
def run_pipeline(runner: Runner) -> Callable[[str], Run]:
    """Function that returns the run of a pipeline, failing the test if the run failed."""

    def run_pipeline(pipeline: str) -> Run:
        result = runner.run(pipeline)
        result.require_success()
        return result

    return run_pipeline


@pytest.fixture
def run(run_pipeline: Callable[[str], Run], pipeline: str) -> Run:
    """The run of the pipeline of the test, which must have succeeded."""
    return run_pipeline(pipeline)


@pytest.fixture(scope="session")
def study(runner: Runner) -> Path:
    """The copy of `study/` that the pipelines run."""
    return runner.study


@pytest.fixture(scope="session")
def work(runner: Runner) -> Path:
    """Work folder: a link to the output folder of each pipeline that has run, as in `run.sh`."""
    return runner.work

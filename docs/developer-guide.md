# Developer guide

!!! warning "Work in progress"
    This page is being written.

## Tests

| Folder | What | When it runs |
|---|---|---|
| `tests/unit`, `tests/e2e`, `tests/*.py` | unit and end-to-end tests, on small inputs | on every push, Python 3.11 to 3.14 |
| `tests/functional` | functional tests: GVB on the Simulation Tables of Antares Simulator and GemsPy, with the production inputs, compared with the legacy outputs of Antares Simulator | on push to `main`, on pull requests that change `tests/functional/`, and by hand |

```bash
uv run pytest tests/ --ignore=tests/functional     # unit and end-to-end tests
uv run pytest tests/functional                     # functional tests, about 40 s
```

The functional tests need Antares Simulator (`ANTARES_SOLVER`); the CI uses the version of
`tests/functional/versions.json`. Without it, the pipelines that use it are skipped. Their reference
study, known differences and scripts are described in
[`tests/functional/README.md`](https://github.com/AntaresSimulatorTeam/GEMS-ViewsBuilder/blob/main/tests/functional/README.md).

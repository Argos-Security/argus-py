# Verification

Everything below was run on this machine before committing.

## Commands

```bash
uv sync --all-extras
uv run ruff check src tests benchmarks
uv run ruff format --check src tests benchmarks
uv run mypy
uv run pytest -q
uv run python benchmarks/bench.py
```

Python 3.9/3.10/3.12 were additionally exercised in isolated venvs with
`pip install -e '.[all]' pytest`; the primary `.venv` is 3.12. CI covers
3.9–3.14.

## Results

- `ruff check`: all checks passed.
- `ruff format --check`: 70 files already formatted.
- `mypy`: no issues in 59 source files.
- `pytest`: 154 passed.
- Integration (`test-apps/fake_argos.py` + real framework servers):
  - FastAPI: `/`, `/api/todos`, POST all 200; XSS POST 403 with
    `X-Argos-Verdict: block`; spec loaded (2 paths).
  - Flask: same, XSS POST 403; spec loaded (2 paths).
  - Starlette: same, XSS POST 403; spec loaded (2 paths).
- Build: `python -m build` produced `argos_python-1.4.0-py3-none-any.whl` and
  sdist; `twine check` passed both; wheel contains `argos/py.typed`.

Integration output actually observed:

```
[py/fastapi]  /=✓ 200  /api/todos=✓ 200  POST=✓ 200
[py/fastapi] BLOCK=✓ status=403 verdict='block'
[py/flask]    /=✓ 200  /api/todos=✓ 200  POST=✓ 200
[py/flask] BLOCK=✓ status=403 verdict='block'
[py/starlette] /=✓ 200  /api/todos=✓ 200  POST=✓ 200
[py/starlette] BLOCK=✓ status=403 verdict='block'
```

## Contract verification (from `../CONTRACT.md`)

The real ingestion parser requires:

- `POST /api/v1/ingest`, body `{payload, metadata}`;
- headers `X-API-Key` and `X-Environment-ID`, never `Authorization`;
- `payload.schema_version == 2`;
- `payload.event.type`, `.method`, `.path`, `.timestamp`;
- `payload.actor.ip`;
- `payload.data` as an object;
- `metadata.env_id`.

Evidence in this repository:

| Requirement | Test |
|---|---|
| Flat README event normalised to v2 | `tests/test_ingest.py::TestV2Contract::test_readme_flat_event_is_normalised_and_accepted` |
| Missing `event.type` rejected before network | `tests/test_ingest.py::TestV2Contract::test_missing_event_type_is_rejected_client_side` |
| Missing `actor.ip` rejected before network | `tests/test_ingest.py::TestV2Contract::test_missing_actor_ip_is_rejected_client_side` |
| Missing environment rejected | `tests/test_ingest.py::TestV2Contract::test_missing_environment_is_rejected_client_side` |
| v2 payload passthrough | `tests/test_ingest.py::TestV2Contract::test_explicit_v2_payload_passes_through` |
| Both required headers, no Authorization | `tests/test_transport.py::TestTransport::test_success_and_headers` |
| 403 `verdict: BLOCK` surfaced as a block | `tests/test_ingest.py::TestBlockedResponse::test_403_block_is_surfaced_as_a_verdict` |
| Strict parser mock rejects malformed requests | `tests/conftest.py::StrictIngestTransport` (used throughout `test_ingest.py`) |
| Batch uses v2 | `tests/test_ingest.py::TestBatchContract` |

The strict mock mirrors the parser's required fields and returns HTTP 400 for
missing fields; it is not a permissive stub that accepts anything. The fake
gateway in `test-apps/fake_argos.py` implements the same checks for the live
framework integration jobs.

## What is not verified here

- No call to the production Argos backend was made. There is no API key on this
  machine and the service may not be reachable.
- The real ingestion service was not started locally; the strict mock and fake
  gateway are transcriptions of `CONTRACT.md`.
- Django is covered by unit tests with `RequestFactory`, not a running Django
  project.
- No load/soak testing; see `benchmarks.md`.
- GitHub Actions workflows were validated by syntax review and equivalent
  local commands, but not executed on GitHub (the repository is private and
  this machine has read-only access).

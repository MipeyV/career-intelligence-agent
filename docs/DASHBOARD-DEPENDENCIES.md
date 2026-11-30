# Optional dashboard dependency review

## Approved optional extra

The user approved this dependency set on 2026-11-30. P1 uses a separate `dashboard` extra with
`streamlit==1.67.0`, without Streamlit's auth, PDF, Snowflake, chart or performance
extras. The base CLI and approved `ollama` extra keep their installation contracts.
The framework is installed only when this extra is selected.

Metadata was checked on 2026-11-30 against
[PyPI](https://pypi.org/project/streamlit/1.67.0/). Streamlit declares Python >=3.11
and Apache-2.0 licensing. Our supported interpreter remains Python 3.12. A scratch
resolution using uv 0.12.12 and a copy of the current lock retained all 45 existing
package versions and added these 24 entries (including Streamlit):

| Package | Proposed locked version |
| --- | --- |
| altair | 6.3.0 |
| attrs | 26.1.0 |
| click | 8.5.1 |
| itsdangerous | 2.2.0 |
| jinja2 | 3.1.6 |
| jsonschema | 4.26.0 |
| jsonschema-specifications | 2025.9.1 |
| markupsafe | 3.0.4 |
| narwhals | 2.30.0 |
| numpy | 2.5.5 |
| pandas | 3.1.2 |
| pillow | 13.0.0 |
| protobuf | 7.36.2 |
| pyarrow | 26.0.1 |
| pydeck | 0.9.3 |
| python-dateutil | 4.0.0 |
| python-multipart | 0.0.34 |
| referencing | 0.37.0 |
| rpds-py | 2026.9.1 |
| starlette | 1.10.0 |
| streamlit | 1.67.0 |
| tzdata | 2026.6 |
| uvicorn | 0.55.0 |
| watchdog | 7.1.1 |

The approved project lock contains artifact hashes. This resolution is not a
security audit. Shared transitives can also become part of the dashboard
installation without adding a new lock entry. Actual base, Ollama and dashboard
environments and isolated wheels are checked separately; see the actual validation
record in [the dashboard guide](DASHBOARD.md).

## Boundaries and verification

The first interface reads one operator-configured workspace on loopback. Rendering
does not collect, infer, write configuration or migrate data. SDK imports remain
inside their existing lazy adapter. Do not initialize a writer Store in a UI
query or use Streamlit's session state/cache as profile storage or authorization.

Launch through a project wrapper which sets local server address, headless mode,
usage telemetry off, file watching off and safe browser error details. Review
these explicit settings against the pinned implementation. No Community Cloud,
authentication service, third-party component, external font/map/chart resource,
remote profile inference or public hosting is enabled. Keep the first view to
built-in text/layout/widgets and safely validated explicit application links.
The dependency itself includes broader capabilities which P1 does not activate.

Use the official [configuration reference](https://docs.streamlit.io/develop/api-reference/configuration/config.toml)
and [AppTest interface](https://docs.streamlit.io/develop/api-reference/app-testing/st.testing.v1.apptest).
Offline application tests must exercise the actual pinned adapter with synthetic
temporary SQLite and prove no writes/provider calls across reruns and filtering.
Add Windows/Linux dashboard CI and isolated-wheel smoke checks while retaining
the existing base/Ollama jobs. Separately inspect the actual browser view locally.
This review authorizes no model/source network trial and makes no shared-user
isolation, semantic-quality or browser-test success claim.

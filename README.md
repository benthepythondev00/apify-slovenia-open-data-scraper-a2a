# Slovenia Open Data Scraper A2A Agent

A [Agent-to-Agent (A2A) protocol v1.0](https://a2a-protocol.org/latest/) Agent Card and JSON-RPC 2.0 server for the public [Slovenia Open Data Scraper Apify Actor](https://apify.com/benthepythondev/slovenia-open-data-scraper). AI agents discover the card at `/.well-known/agent-card.json`, read its two skills, and send a task to `POST /a2a`. The server runs the Apify Actor, maps the response to A2A task artifacts, and returns Slovenia podatki.gov.si catalog records or a deterministic catalog summary.

Everything uses the Python standard library (Python 3.9 or newer). There are no third-party dependencies.

## What is in this repository

| File | Purpose |
| --- | --- |
| `server.py` | A2A v1.0 HTTP server: `GET /.well-known/agent-card.json`, `GET /.well-known/agents.json`, `POST /a2a` (JSON-RPC 2.0), `GET /health`. |
| `agent-card.json` | Committed A2A v1.0 Agent Card for the Slovenia Open Data Scraper agent. |
| `agents.json` | `agents.json` catalog entry (array format) with the agent's two capabilities and JSON Schemas. |
| `data/slovenia-open-data-scraper-actor.json` | Snapshot of the live Apify Store metadata used to build the card. |
| `scripts/generate_card.py` | Regenerates the card, catalog and snapshot from the public Apify Store API (`--write`, `--check`). |
| `tests/test_server.py` | Offline test suite: card schema, JSON-RPC methods, task lifecycle, cancellation, auth, text intent, summary math, and a local mock of the Apify API. |
| `Dockerfile` | Container entry point for the server. |

## Quick start

```bash
git clone https://github.com/benthepythondev00/apify-slovenia-open-data-scraper-a2a.git
cd apify-slovenia-open-data-scraper-a2a
python3 -m unittest discover -s tests -v

export APIFY_TOKEN=<your Apify API token>
export A2A_PUBLIC_URL=https://your-agent-host.example
python3 server.py --host 127.0.0.1 --port 8787
```

`GET /health` returns `{"status": "healthy"}`. The Agent Card is served at `http://127.0.0.1:8787/.well-known/agent-card.json`.

Environment variables:

| Variable | Required | Purpose |
| --- | --- | --- |
| `APIFY_TOKEN` | yes for catalog lookups | Apify API token used to run `benthepythondev/slovenia-open-data-scraper`. |
| `A2A_PUBLIC_URL` | recommended | Public HTTPS origin baked into the served card and catalog URLs. |
| `A2A_BEARER_TOKEN` | when exposed publicly | When set, `POST /a2a` requires `Authorization: Bearer <token>` and the served card declares the bearer scheme. |
| `APIFY_BASE_URL` | no | Override the Apify API base (default `https://api.apify.com`). |
| `A2A_ACTOR_ID` | no | Override the Actor id (default `benthepythondev~slovenia-open-data-scraper`). |
| `A2A_RUN_TIMEOUT` | no | Seconds to wait for one Actor run (default `240`). |

The committed `agent-card.json` and `agents.json` use the RFC 2606 reserved host `https://apify-slovenia-open-data-scraper-a2a.example.com` as the deployment placeholder. The server replaces that origin at request time with `A2A_PUBLIC_URL` (or the request `Host` header), so the card served at `/.well-known/agent-card.json` always advertises the real endpoint. If you deploy the server at `https://agent.example.org`, set `A2A_PUBLIC_URL=https://agent.example.org` and the served interface URL becomes `https://agent.example.org/a2a`.

## Agent Card

The card at `GET /.well-known/agent-card.json` follows the A2A v1.0 AgentCard shape:

- `supportedInterfaces`: one JSON-RPC interface (`protocolBinding: "JSONRPC"`, `protocolVersion: "1.0"`) at `/a2a`.
- `provider`: `benthepythondev`, `https://apify.com/benthepythondev`.
- `documentationUrl` and skill links: the live product page on apify.com.
- `capabilities`: `streaming`, `pushNotifications` and `extendedAgentCard` are `false`.
- `skills`: `slovenia-open-data.search_datasets` and `slovenia-open-data.catalog_summary`.
- Caching headers: `Cache-Control: public, max-age=3600` and an `ETag` (conditional `If-None-Match` returns 304).

The same server serves `GET /.well-known/agents.json`, an array-based multi-agent catalog entry with each capability's `input_schema` and `output_schema` (see [agents.json spec](https://www.a2a-registry.org/resources/agents-json-spec)).

## Skills

### `slovenia-open-data.search_datasets`

Searches the Slovenia podatki.gov.si open-data catalog and returns normalized catalog rows. The input maps directly to the Apify Actor input:

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `query` | string | `""` | Optional case-insensitive filter on dataset names, titles, notes and descriptions. Leave empty to browse the latest catalog records. Maximum 200 characters. |
| `maxResults` | integer | `3` | 1 to 1000. Each saved row is one pay-per-event result charge. |

Each row includes `id`, `organization_id`, `tags_id`, `extras_id`, `resources_id`, `additional_resources_id`, `individual_resources_id`, `name`, `organization_name`, `tags_name`, `resources_name`, `additional_resources_name`, `individual_resources_name`, `title`, `source` and `scraped_at`. Output artifact: JSON with `skill`, `input`, `count`, `items` and the `runId`, `datasetId` and `source` (the apify.com product URL), plus a plain-text summary part.

Representative row from a public Actor run (dataset `cvN9KZ6hsqweQl7pf`, 2026-11-21):

```json
{
  "id": "20e26740-19a1-474f-8558-b8392f4b40df",
  "organization_id": "2632845000",
  "tags_id": "594bff95-6960-4c69-81fb-4b69b8c6dc09",
  "extras_id": "1134c828-cf40-4ffb-9de5-78354817a060",
  "resources_id": "9f65f977-5b42-4d65-8204-d25590070b7f",
  "additional_resources_id": null,
  "individual_resources_id": null,
  "name": "api-pjn",
  "organization_name": "ministrstvo_za_notranje_zadeve_in_javno_upravo",
  "tags_name": "Javna naročila",
  "resources_name": "API_obrazec",
  "additional_resources_name": null,
  "individual_resources_name": null,
  "title": "API za portal javnih naročil",
  "source": "Slovenia Open Data",
  "scraped_at": "2026-11-21T01:34:45.825864+00:00"
}
```

The Actor reads the public podatki.gov.si CKAN endpoint. When the upstream API keeps failing after retries, the Actor serves a bundled catalogue snapshot of 2026-11-19 and marks each returned row with `data_source` set to `bundled snapshot 2026-11-19 (live API unavailable)`.

### `slovenia-open-data.catalog_summary`

Runs the same search and computes aggregates from the returned rows only:

- `dataset_count`
- `by_organization` and `by_tag` counts
- `resource_field_counts` for `resources`, `additional_resources` and `individual_resources`
- `with_resources_count` and `with_resources_share`
- `with_extras_count` and `with_extras_share`
- `titled_count` and `title_share`
- `top_organizations`: up to ten organization names with row counts

Rows without an organization are grouped as `unknown` and rows without a tag as `uncategorized`. No figure is estimated or invented.

## JSON-RPC endpoint

Send JSON-RPC 2.0 requests to `POST /a2a` with the A2A `A2A-Version: 1.0` header. Methods implemented: `SendMessage`, `GetTask`, `ListTasks`, `CancelTask`. Unsupported capabilities return the A2A error codes: `-32004` for streaming and extended card requests, `-32003` for push notification configuration, `-32001` for unknown tasks, `-32002` for canceling a finished task, `-32009` for an unsupported `A2A-Version`.

Search example:

```bash
curl -s -X POST http://127.0.0.1:8787/a2a \
  -H 'Content-Type: application/json' \
  -H 'A2A-Version: 1.0' \
  -d '{
    "jsonrpc": "2.0",
    "id": 1,
    "method": "SendMessage",
    "params": {
      "message": {
        "messageId": "msg-1",
        "role": "ROLE_USER",
        "parts": [
          {"data": {"query": "zdravje", "maxResults": 25}}
        ]
      }
    }
  }'
```

The response is `{"result": {"task": {...}}}` with `status.state` set to `TASK_STATE_COMPLETED` and the rows in `artifacts[0].parts[0].data`. A plain-text part also works: `"Find health datasets in podatki.gov.si, 25 results"` maps to `query=health` and `maxResults=25`. Add `configuration.returnImmediately: true` to return the task before the Actor finishes, then poll `GetTask` or call `CancelTask`.

Summary example: include `"skill": "slovenia-open-data.catalog_summary"` in the data part, or write a request such as `"Summarize the dataset catalog by organization"`.

A task is kept in process memory (last 500 tasks) and is not persisted across restarts. Use `historyLength` and `includeArtifacts` on `GetTask` and `ListTasks` to control response size.

## Deploying

Run behind an HTTPS reverse proxy and set `A2A_PUBLIC_URL` to the public origin. Set `A2A_BEARER_TOKEN` whenever the endpoint is reachable from the public internet, because every successful search runs the paid Apify Actor on the server's Apify account.

```bash
docker build -t slovenia-open-data-a2a .
docker run --rm -p 8787:8787 \
  -e APIFY_TOKEN=<your Apify token> \
  -e A2A_PUBLIC_URL=https://your-agent-host.example \
  -e A2A_BEARER_TOKEN=<random token> \
  slovenia-open-data-a2a
```

## Registry discovery

- Agent Card: `https://<your-host>/.well-known/agent-card.json`
- Multi-agent catalog: `https://<your-host>/.well-known/agents.json`
- Public A2A registries can index the card URL once the server is reachable; the A2A protocol discovery guide lists well-known URI and registry mechanisms: https://a2a-protocol.org/latest/topics/agent-discovery/

## Keeping the card current

```bash
python3 scripts/generate_card.py --check   # compares live Apify Store metadata with the committed files
python3 scripts/generate_card.py --write   # refreshes data/slovenia-open-data-scraper-actor.json, agent-card.json and agents.json
```

The generator reads the public Apify Store API and needs no key. `--check` exits non-zero if the Actor title, description, version, icon, categories, pricing model or example input drifts from the committed snapshot.

## Pricing and terms

The Slovenia Open Data Scraper Actor is pay-per-event on Apify; the live prices, limits and terms are on the product page: https://apify.com/benthepythondev/slovenia-open-data-scraper

This project is an independent A2A wrapper around the public Apify Actor. It is not endorsed by Apify or by podatki.gov.si. The Actor page on apify.com is the authoritative source for pricing and terms.

## License

MIT. See `LICENSE`.

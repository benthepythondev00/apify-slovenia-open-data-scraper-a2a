import http.server
import json
import pathlib
import sys
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import generate_card  # noqa: E402
import server  # noqa: E402

FIXTURE_ROWS = [
    {
        "id": "20e26740-19a1-474f-8558-b8392f4b40df",
        "organization_id": "2632845000",
        "tags_id": "594bff95-6960-4c69-81fb-4b69b8c6dc09",
        "extras_id": "1134c828-cf40-4ffb-9de5-78354817a060",
        "resources_id": "9f65f977-5b42-4d65-8204-d25590070b7f",
        "additional_resources_id": None,
        "individual_resources_id": None,
        "name": "api-pjn",
        "organization_name": "ministrstvo_za_notranje_zadeve_in_javno_upravo",
        "tags_name": "Javna naročila",
        "resources_name": "API_obrazec",
        "additional_resources_name": None,
        "individual_resources_name": None,
        "title": "API za portal javnih naročil",
        "source": "Slovenia Open Data",
        "scraped_at": "2026-11-21T01:34:45.825864+00:00",
    },
    {
        "id": "40da1d9e-e4e0-4228-bbb6-6b51eb10063c",
        "organization_id": "5022932000",
        "tags_id": "16c0177f-1b95-44f3-a762-eff1c20a1d3e",
        "extras_id": "641209c6-770f-4bda-b2a3-bb24a13144cf",
        "resources_id": "d37948e8-f8e6-4621-957b-1c50ef8a5c71",
        "additional_resources_id": None,
        "individual_resources_id": None,
        "name": "surs2975703s",
        "organization_name": "vlada_republike_slovenije_statisticni_urad_republike_slovenije",
        "tags_name": "Statistični urad Republike Slovenije",
        "resources_name": "Izbor podatkov",
        "additional_resources_name": None,
        "individual_resources_name": None,
        "title": "Poslovanje podjetij sektorja IKT (SKD 2025), Slovenija, letno",
        "source": "Slovenia Open Data",
        "scraped_at": "2026-11-21T01:34:45.825934+00:00",
    },
    {
        "id": "4f36566b-db7f-4850-97fa-901f68c9972c",
        "organization_id": None,
        "tags_id": None,
        "extras_id": None,
        "resources_id": None,
        "additional_resources_id": None,
        "individual_resources_id": None,
        "name": "brez-org",
        "organization_name": None,
        "tags_name": None,
        "resources_name": None,
        "additional_resources_name": None,
        "individual_resources_name": None,
        "title": None,
        "source": "Slovenia Open Data",
        "scraped_at": "2026-11-21T01:34:45.826000+00:00",
    },
    {
        "id": "5a1f0c2d-3b4e-4f60-8a91-b2c3d4e5f607",
        "organization_id": "2632845000",
        "tags_id": "594bff95-6960-4c69-81fb-4b69b8c6dc09",
        "extras_id": "e4e5e6e7-1111-2222-3333-444455556666",
        "resources_id": "7f8a9b0c-1111-2222-3333-444455556666",
        "additional_resources_id": "8a9b0c1d-2222-3333-4444-555566667777",
        "individual_resources_id": None,
        "name": "zdravje-izvajalci",
        "organization_name": "ministrstvo_za_notranje_zadeve_in_javno_upravo",
        "tags_name": "Javna naročila",
        "resources_name": "API_obrazec",
        "additional_resources_name": "Dodatni vir",
        "individual_resources_name": None,
        "title": "Zdravstveni izvajalci v Sloveniji",
        "source": "Slovenia Open Data",
        "scraped_at": "2026-11-21T01:34:45.826100+00:00",
    },
]


class MockApify(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address):
        super().__init__(address, MockApifyHandler)
        self.lock = threading.Lock()
        self.actor_inputs = []
        self.runs = {}
        self.aborts = []
        self.counter = 0
        self.token = "test-token"


class MockApifyHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        return

    def _send(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        return query.get("token", [""])[0] == self.server.token

    def do_POST(self):
        if not self._authorized():
            return self._send(401, {"error": {"type": "unauthorized"}})
        path = urllib.parse.urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        if path == "/v2/acts/benthepythondev~slovenia-open-data-scraper/runs":
            with self.server.lock:
                self.server.counter += 1
                run_id = f"run-{self.server.counter}"
                dataset_id = f"ds-{self.server.counter}"
                status = "FAILED" if body.get("query") == "fail" else "RUNNING"
                run = {
                    "id": run_id,
                    "status": status,
                    "defaultDatasetId": dataset_id,
                    "statusMessage": "Simulated actor failure" if status == "FAILED" else "",
                    "query": body.get("query") or "",
                }
                self.server.runs[run_id] = run
                self.server.actor_inputs.append(body)
            return self._send(200, {"data": run})
        if path.startswith("/v2/actor-runs/") and path.endswith("/abort"):
            run_id = path.split("/")[3]
            with self.server.lock:
                run = self.server.runs.get(run_id)
                if run:
                    run["status"] = "ABORTED"
                self.server.aborts.append(run_id)
            return self._send(200, {"data": run or {}})
        return self._send(404, {"error": {"type": "record-not-found"}})

    def do_GET(self):
        if not self._authorized():
            return self._send(401, {"error": {"type": "unauthorized"}})
        path = urllib.parse.urlparse(self.path).path
        if path.startswith("/v2/actor-runs/"):
            run_id = path.split("/")[3]
            with self.server.lock:
                run = self.server.runs.get(run_id)
                if not run:
                    return self._send(404, {"error": {"type": "record-not-found"}})
                if run["status"] == "RUNNING" and run.get("query") != "slow":
                    run["status"] = "SUCCEEDED"
                payload = dict(run)
            return self._send(200, {"data": payload})
        if path.startswith("/v2/datasets/") and path.endswith("/items"):
            return self._send(200, FIXTURE_ROWS)
        return self._send(404, {"error": {"type": "record-not-found"}})


def request(url, method="GET", payload=None, headers=None, raw=None):
    data = None
    request_headers = {"X-IE-Probe": "1"}
    if raw is not None:
        data = raw.encode("utf-8") if isinstance(raw, str) else raw
        request_headers["Content-Type"] = "application/json"
    elif payload is not None:
        data = json.dumps(payload).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    if headers:
        request_headers.update(headers)
    req = urllib.request.Request(url, data=data, method=method, headers=request_headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers, exc.read()


class A2AServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mock = MockApify(("127.0.0.1", 0))
        cls.mock_url = f"http://127.0.0.1:{cls.mock.server_address[1]}"
        cls.mock_thread = threading.Thread(target=cls.mock.serve_forever, daemon=True)
        cls.mock_thread.start()
        client = server.ApifyClient(
            token="test-token",
            base_url=cls.mock_url,
            actor="benthepythondev~slovenia-open-data-scraper",
            timeout=5,
            poll_interval=0.01,
        )
        cls.httpd = server.create_server(
            "127.0.0.1", 0, client=client, public_url="", bearer_token=""
        )
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.mock.shutdown()
        cls.mock.server_close()

    def rpc(self, method, params=None, headers=None, request_id=1):
        payload = {"jsonrpc": "2.0", "id": request_id, "method": method}
        if params is not None:
            payload["params"] = params
        status, resp_headers, body = request(self.base + "/a2a", "POST", payload, headers)
        self.assertEqual(status, 200)
        return json.loads(body.decode("utf-8"))

    def search_message(self, data=None, text=None, context_id=None, task_id=None):
        parts = []
        if data is not None:
            parts.append({"data": data, "mediaType": "application/json"})
        if text is not None:
            parts.append({"text": text, "mediaType": "text/plain"})
        message = {"messageId": "msg-" + str(time.time_ns()), "role": "ROLE_USER", "parts": parts}
        if context_id:
            message["contextId"] = context_id
        if task_id:
            message["taskId"] = task_id
        return message

    def last_actor_input(self):
        with self.mock.lock:
            return self.mock.actor_inputs[-1]

    # ---- discovery files -------------------------------------------------------------------------------------------

    def test_card_is_valid_a2a_v1(self):
        status, headers, body = request(self.base + "/.well-known/agent-card.json")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Access-Control-Allow-Origin"), "*")
        self.assertIn("max-age=3600", headers.get("Cache-Control", ""))
        self.assertTrue(headers.get("ETag"))
        card = json.loads(body)
        committed = json.loads((ROOT / "agent-card.json").read_text(encoding="utf-8"))
        self.assertEqual(generate_card.validate_card(committed), [])
        self.assertEqual(card["supportedInterfaces"][0]["url"], self.base + "/a2a")
        self.assertEqual(card["skills"], committed["skills"])
        self.assertEqual(card["provider"], committed["provider"])
        self.assertEqual(card["capabilities"], committed["capabilities"])
        self.assertEqual(card["documentationUrl"], "https://apify.com/benthepythondev/slovenia-open-data-scraper")
        self.assertEqual(card["provider"], {"organization": "benthepythondev", "url": "https://apify.com/benthepythondev"})
        self.assertEqual(len(card["skills"]), 2)
        self.assertEqual(
            {s["id"] for s in card["skills"]},
            {"slovenia-open-data.search_datasets", "slovenia-open-data.catalog_summary"},
        )
        etag = headers["ETag"]
        status2, headers2, body2 = request(
            self.base + "/.well-known/agent-card.json", headers={"If-None-Match": etag}
        )
        self.assertEqual(status2, 304)
        self.assertEqual(body2, b"")

    def test_card_uses_configured_public_url(self):
        card = self.httpd.a2a.card_for("https://agent.example.org")
        self.assertEqual(card["supportedInterfaces"][0]["url"], "https://agent.example.org/a2a")
        catalog = self.httpd.a2a.agents_for("https://agent.example.org")
        self.assertEqual(catalog[0]["url"], "https://agent.example.org/a2a")
        self.assertEqual(catalog[0]["agent_card_url"], "https://agent.example.org/.well-known/agent-card.json")

    def test_agents_catalog_is_valid_array(self):
        status, _, body = request(self.base + "/.well-known/agents.json")
        self.assertEqual(status, 200)
        catalog = json.loads(body)
        self.assertIsInstance(catalog, list)
        self.assertEqual(len(catalog), 1)
        agent = catalog[0]
        for key in ("name", "description", "url", "version", "capabilities", "authentication"):
            self.assertIn(key, agent)
        self.assertEqual(agent["url"], self.base + "/a2a")
        self.assertEqual([c["name"] for c in agent["capabilities"]], ["search_datasets", "catalog_summary"])
        for cap in agent["capabilities"]:
            self.assertEqual(cap["input_schema"]["type"], "object")
            self.assertEqual(cap["input_schema"]["properties"]["maxResults"]["default"], 3)
            self.assertIn("query", cap["input_schema"]["properties"])

    def test_health_index_aliases_and_404(self):
        status, _, body = request(self.base + "/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "healthy")
        status, _, _ = request(self.base + "/agent-card.json")
        self.assertEqual(status, 200)
        status, _, _ = request(self.base + "/agents.json")
        self.assertEqual(status, 200)
        status, _, _ = request(self.base + "/does-not-exist")
        self.assertEqual(status, 404)
        status, _, _ = request(self.base + "/a2a")
        self.assertEqual(status, 405)
        status, _, _ = request(self.base + "/", "OPTIONS")
        self.assertEqual(status, 204)

    def test_committed_files_match_snapshot(self):
        snapshot = json.loads(
            (ROOT / "data" / "slovenia-open-data-scraper-actor.json").read_text(encoding="utf-8")
        )
        card = json.loads((ROOT / "agent-card.json").read_text(encoding="utf-8"))
        agents = json.loads((ROOT / "agents.json").read_text(encoding="utf-8"))
        base = card["supportedInterfaces"][0]["url"][: -len("/a2a")]
        self.assertEqual(card, generate_card.build_card(snapshot, base))
        self.assertEqual(agents, generate_card.build_agents(snapshot, base))
        self.assertEqual(card["name"], snapshot["title"])
        self.assertEqual(card["description"], snapshot["description"])
        self.assertEqual(card["version"], snapshot["version"])
        self.assertEqual(card["iconUrl"], snapshot["picture_url"])
        self.assertEqual(snapshot["store_url"], "https://apify.com/benthepythondev/slovenia-open-data-scraper")

    def test_prose_and_catalog_policy(self):
        for name in ("README.md", "llms.txt", "agent-card.json", "agents.json"):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertNotIn("\u2014", text, name)
            self.assertNotIn("\u2013", text, name)
            self.assertNotIn("github.io", text, name)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("https://apify.com/benthepythondev/slovenia-open-data-scraper", readme)
        for forbidden in ("stripe.com", "gumroad.com", "rapidapi.com", "api.market", "mcpize", "paypal", "lemonsqueezy"):
            self.assertNotIn(forbidden, readme.lower())

    # ---- JSON-RPC core ---------------------------------------------------------------------------------------------

    def test_send_message_search_completed(self):
        response = self.rpc(
            "SendMessage",
            {"message": self.search_message(data={"query": "zdravje", "maxResults": 10})},
        )
        self.assertNotIn("error", response)
        task = response["result"]["task"]
        self.assertEqual(task["status"]["state"], "TASK_STATE_COMPLETED")
        self.assertEqual(len(task["artifacts"]), 1)
        artifact = task["artifacts"][0]
        payload = artifact["parts"][0]["data"]
        self.assertEqual(payload["skill"], "slovenia-open-data.search_datasets")
        self.assertEqual(payload["count"], len(FIXTURE_ROWS))
        self.assertEqual(payload["items"], FIXTURE_ROWS)
        self.assertEqual(payload["source"], "https://apify.com/benthepythondev/slovenia-open-data-scraper")
        self.assertEqual(payload["input"], {"query": "zdravje", "maxResults": 10})
        self.assertIn("https://apify.com/benthepythondev/slovenia-open-data-scraper", artifact["parts"][1]["text"])
        self.assertEqual([m["role"] for m in task["history"]], ["ROLE_USER", "ROLE_AGENT"])
        self.assertEqual(task["status"]["message"]["role"], "ROLE_AGENT")
        self.assertEqual(self.last_actor_input()["query"], "zdravje")

    def test_send_message_text_intent(self):
        response = self.rpc(
            "SendMessage",
            {"message": self.search_message(text="Find health datasets in podatki.gov.si, 25 results")},
        )
        self.assertNotIn("error", response)
        self.assertEqual(response["result"]["task"]["status"]["state"], "TASK_STATE_COMPLETED")
        sent = self.last_actor_input()
        self.assertEqual(sent["query"], "health")
        self.assertEqual(sent["maxResults"], 25)

    def test_send_message_summary_skill(self):
        response = self.rpc(
            "SendMessage",
            {
                "message": self.search_message(
                    data={"skill": "slovenia-open-data.catalog_summary", "query": "zdravje", "maxResults": 50}
                )
            },
        )
        self.assertNotIn("error", response)
        task = response["result"]["task"]
        self.assertEqual(task["status"]["state"], "TASK_STATE_COMPLETED")
        payload = task["artifacts"][0]["parts"][0]["data"]
        summary = payload["summary"]
        self.assertEqual(summary["dataset_count"], 4)
        self.assertEqual(
            summary["by_organization"],
            {
                "ministrstvo_za_notranje_zadeve_in_javno_upravo": 2,
                "vlada_republike_slovenije_statisticni_urad_republike_slovenije": 1,
                "unknown": 1,
            },
        )
        self.assertEqual(
            summary["by_tag"],
            {"Javna naročila": 2, "Statistični urad Republike Slovenije": 1, "uncategorized": 1},
        )
        self.assertEqual(
            summary["resource_field_counts"],
            {"resources": 3, "additional_resources": 1, "individual_resources": 0},
        )
        self.assertEqual(summary["with_resources_count"], 3)
        self.assertEqual(summary["with_resources_share"], 0.75)
        self.assertEqual(summary["with_extras_count"], 3)
        self.assertEqual(summary["with_extras_share"], 0.75)
        self.assertEqual(summary["titled_count"], 3)
        self.assertEqual(summary["title_share"], 0.75)
        self.assertEqual(
            summary["top_organizations"],
            [
                {"organization_name": "ministrstvo_za_notranje_zadeve_in_javno_upravo", "count": 2},
                {"organization_name": "vlada_republike_slovenije_statisticni_urad_republike_slovenije", "count": 1},
            ],
        )
        text = task["artifacts"][0]["parts"][1]["text"]
        self.assertIn("Summary of 4", text)
        self.assertIn("Top organizations:", text)
        self.assertIn("Rows with at least one linked resource: 75.0 percent", text)
        self.assertIn("Rows with extras: 75.0 percent", text)
        self.assertIn("https://apify.com/benthepythondev/slovenia-open-data-scraper", text)

    def test_send_message_summary_from_text(self):
        response = self.rpc(
            "SendMessage",
            {"message": self.search_message(text="Summarize the dataset catalog by organization")},
        )
        self.assertNotIn("error", response)
        task = response["result"]["task"]
        self.assertEqual(task["status"]["state"], "TASK_STATE_COMPLETED")
        payload = task["artifacts"][0]["parts"][0]["data"]
        self.assertEqual(payload["skill"], "slovenia-open-data.catalog_summary")
        self.assertEqual(self.last_actor_input()["query"], "")
        self.assertEqual(self.last_actor_input()["maxResults"], 3)

    def test_accepts_wrapped_input_and_arguments(self):
        response = self.rpc(
            "SendMessage",
            {
                "message": self.search_message(
                    data={"skill": "slovenia-open-data.search_datasets", "input": {"query": "promet", "maxResults": 5}}
                )
            },
        )
        self.assertNotIn("error", response)
        sent = self.last_actor_input()
        self.assertEqual(sent["query"], "promet")
        self.assertEqual(sent["maxResults"], 5)
        response = self.rpc(
            "SendMessage",
            {"message": self.search_message(data={"arguments": {"query": "zdravje", "maxResults": 3}})},
        )
        self.assertNotIn("error", response)
        sent = self.last_actor_input()
        self.assertEqual(sent["query"], "zdravje")
        self.assertEqual(sent["maxResults"], 3)

    def test_invalid_params_errors(self):
        cases = [
            {"maxResults": 0},
            {"maxResults": 1001},
            {"maxResults": "10"},
            {"maxResults": True},
            {"query": 123},
            {"query": "x" * 201},
            {"unknown": 1},
            {"skill": "slovenia-open-data.nope"},
        ]
        for data in cases:
            response = self.rpc("SendMessage", {"message": self.search_message(data=data)})
            self.assertEqual(response["error"]["code"], -32602, data)
            self.assertEqual(response["error"]["data"][0]["reason"], "INVALID_PARAMS")

    def test_invalid_message_shapes(self):
        response = self.rpc("SendMessage", {})
        self.assertEqual(response["error"]["code"], -32602)
        response = self.rpc("SendMessage", {"message": {"messageId": "m1", "role": "ROLE_AGENT", "parts": [{"text": "hi"}]}})
        self.assertEqual(response["error"]["code"], -32602)
        response = self.rpc("SendMessage", {"message": {"messageId": "m2", "role": "ROLE_USER", "parts": []}})
        self.assertEqual(response["error"]["code"], -32602)

    def test_task_lifecycle_and_listing(self):
        context_id = "ctx-lifecycle-1"
        sent = self.rpc("SendMessage", {"message": self.search_message(data={"query": "promet"}, context_id=context_id)})
        task = sent["result"]["task"]
        task_id = task["id"]
        got = self.rpc("GetTask", {"id": task_id})
        self.assertEqual(got["result"]["id"], task_id)
        self.assertEqual(got["result"]["contextId"], context_id)
        self.assertEqual(got["result"]["status"]["state"], "TASK_STATE_COMPLETED")
        listed = self.rpc("ListTasks", {"contextId": context_id, "pageSize": 10, "includeArtifacts": False})
        result = listed["result"]
        self.assertEqual(result["totalSize"], 1)
        self.assertEqual(result["tasks"][0]["id"], task_id)
        self.assertNotIn("artifacts", result["tasks"][0])
        filtered = self.rpc("ListTasks", {"contextId": context_id, "status": "TASK_STATE_COMPLETED"})
        self.assertEqual(filtered["result"]["totalSize"], 1)
        filtered = self.rpc("ListTasks", {"contextId": context_id, "status": "TASK_STATE_FAILED"})
        self.assertEqual(filtered["result"]["totalSize"], 0)

    def test_get_and_cancel_unknown_and_terminal(self):
        missing = self.rpc("GetTask", {"id": "nope"})
        self.assertEqual(missing["error"]["code"], -32001)
        self.assertEqual(missing["error"]["data"][0]["reason"], "TASK_NOT_FOUND")
        cancel_missing = self.rpc("CancelTask", {"id": "nope"})
        self.assertEqual(cancel_missing["error"]["code"], -32001)
        sent = self.rpc("SendMessage", {"message": self.search_message(data={"maxResults": 2})})
        task_id = sent["result"]["task"]["id"]
        cancel_done = self.rpc("CancelTask", {"id": task_id})
        self.assertEqual(cancel_done["error"]["code"], -32002)
        self.assertEqual(cancel_done["error"]["data"][0]["reason"], "TASK_NOT_CANCELABLE")

    def test_unknown_method_and_unsupported_capabilities(self):
        response = self.rpc("NopeMethod", {})
        self.assertEqual(response["error"]["code"], -32601)
        for method in ("SendStreamingMessage", "SubscribeToTask", "GetExtendedAgentCard"):
            response = self.rpc(method, {})
            self.assertEqual(response["error"]["code"], -32004, method)
            self.assertEqual(response["error"]["data"][0]["reason"], "UNSUPPORTED_OPERATION")
        response = self.rpc("CreateTaskPushNotificationConfig", {})
        self.assertEqual(response["error"]["code"], -32003)

    def test_version_header(self):
        response = self.rpc("ListTasks", {}, headers={"A2A-Version": "0.3"})
        self.assertEqual(response["error"]["code"], -32009)
        response = self.rpc("ListTasks", {}, headers={"A2A-Version": "1.0"})
        self.assertNotIn("error", response)

    def test_return_immediately_and_cancel(self):
        response = self.rpc(
            "SendMessage",
            {
                "message": self.search_message(data={"query": "slow", "maxResults": 5}),
                "configuration": {"returnImmediately": True},
            },
        )
        task = response["result"]["task"]
        task_id = task["id"]
        self.assertIn(task["status"]["state"], ("TASK_STATE_SUBMITTED", "TASK_STATE_WORKING"))
        deadline = time.time() + 3
        while time.time() < deadline:
            with self.mock.lock:
                if self.mock.actor_inputs and self.mock.actor_inputs[-1].get("query") == "slow":
                    break
            time.sleep(0.01)
        canceled = self.rpc("CancelTask", {"id": task_id})
        self.assertEqual(canceled["result"]["status"]["state"], "TASK_STATE_CANCELED")
        deadline = time.time() + 3
        while time.time() < deadline and not self.mock.aborts:
            time.sleep(0.01)
        self.assertTrue(self.mock.aborts)
        got = self.rpc("GetTask", {"id": task_id})
        self.assertEqual(got["result"]["status"]["state"], "TASK_STATE_CANCELED")

    def test_return_immediately_completes(self):
        response = self.rpc(
            "SendMessage",
            {
                "message": self.search_message(data={"query": "zdravje", "maxResults": 1}),
                "configuration": {"returnImmediately": True},
            },
        )
        task_id = response["result"]["task"]["id"]
        deadline = time.time() + 3
        state = None
        while time.time() < deadline:
            got = self.rpc("GetTask", {"id": task_id})
            state = got["result"]["status"]["state"]
            if state in ("TASK_STATE_COMPLETED", "TASK_STATE_FAILED"):
                break
            time.sleep(0.02)
        self.assertEqual(state, "TASK_STATE_COMPLETED")
        self.assertEqual(got["result"]["artifacts"][0]["parts"][0]["data"]["count"], 4)

    def test_actor_failure_becomes_failed_task(self):
        response = self.rpc("SendMessage", {"message": self.search_message(data={"query": "fail"})})
        task = response["result"]["task"]
        self.assertEqual(task["status"]["state"], "TASK_STATE_FAILED")
        self.assertIn("FAILED", task["status"]["message"]["parts"][0]["text"])
        self.assertEqual(task["artifacts"], [])

    def test_json_rpc_protocol_errors(self):
        status, _, body = request(self.base + "/a2a", "POST", raw="{not json")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["error"]["code"], -32700)
        status, _, body = request(self.base + "/a2a", "POST", {"jsonrpc": "1.0", "id": 1, "method": "ListTasks"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["error"]["code"], -32600)
        status, _, body = request(self.base + "/a2a", "POST", [])
        self.assertEqual(json.loads(body)["error"]["code"], -32600)

    def test_batch_requests(self):
        batch = [
            {"jsonrpc": "2.0", "id": 1, "method": "ListTasks", "params": {"pageSize": 5}},
            {"jsonrpc": "2.0", "id": 2, "method": "GetTask", "params": {"id": "missing"}},
        ]
        status, _, body = request(self.base + "/a2a", "POST", batch)
        self.assertEqual(status, 200)
        results = json.loads(body)
        self.assertEqual(len(results), 2)
        self.assertIn("result", results[0])
        self.assertEqual(results[1]["error"]["code"], -32001)

    def test_notification_returns_no_content(self):
        status, _, body = request(
            self.base + "/a2a",
            "POST",
            {"jsonrpc": "2.0", "method": "ListTasks", "params": {}},
        )
        self.assertEqual(status, 204)
        self.assertEqual(body, b"")

    def test_task_history_length_and_pagination(self):
        context_id = "ctx-page-1"
        ids = []
        for idx in range(3):
            sent = self.rpc(
                "SendMessage",
                {"message": self.search_message(data={"maxResults": idx + 1}, context_id=context_id)},
            )
            ids.append(sent["result"]["task"]["id"])
        page1 = self.rpc("ListTasks", {"contextId": context_id, "pageSize": 2})
        self.assertEqual(len(page1["result"]["tasks"]), 2)
        self.assertEqual(page1["result"]["totalSize"], 3)
        self.assertTrue(page1["result"]["nextPageToken"])
        page2 = self.rpc("ListTasks", {"contextId": context_id, "pageSize": 2, "pageToken": page1["result"]["nextPageToken"]})
        self.assertEqual(len(page2["result"]["tasks"]), 1)
        self.assertEqual(page2["result"]["nextPageToken"], "")
        got = self.rpc("GetTask", {"id": ids[0], "historyLength": 1})
        self.assertEqual(len(got["result"]["history"]), 1)
        got = self.rpc("GetTask", {"id": ids[0], "historyLength": 0})
        self.assertNotIn("history", got["result"])


class AuthAndConfigTests(unittest.TestCase):
    def setUp(self):
        self.mock = MockApify(("127.0.0.1", 0))
        self.mock_thread = threading.Thread(target=self.mock.serve_forever, daemon=True)
        self.mock_thread.start()
        self.mock_url = f"http://127.0.0.1:{self.mock.server_address[1]}"
        self.httpds = []

    def tearDown(self):
        for httpd in self.httpds:
            httpd.shutdown()
            httpd.server_close()
        self.mock.shutdown()
        self.mock.server_close()

    def make_server(self, token="test-token", bearer_token=""):
        client = server.ApifyClient(
            token=token,
            base_url=self.mock_url,
            actor="benthepythondev~slovenia-open-data-scraper",
            timeout=5,
            poll_interval=0.01,
        )
        httpd = server.create_server("127.0.0.1", 0, client=client, public_url="", bearer_token=bearer_token)
        self.httpds.append(httpd)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"

    def test_bearer_token_protects_rpc_and_card_declares_scheme(self):
        httpd, base = self.make_server(bearer_token="s3cret")
        message = {"messageId": "m1", "role": "ROLE_USER", "parts": [{"data": {"maxResults": 1}}]}
        payload = {"jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {"message": message}}
        status, _, _ = request(base + "/a2a", "POST", payload)
        self.assertEqual(status, 401)
        status, _, _ = request(base + "/a2a", "POST", payload, {"Authorization": "Bearer wrong"})
        self.assertEqual(status, 401)
        status, _, body = request(base + "/a2a", "POST", payload, {"Authorization": "Bearer s3cret"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["result"]["task"]["status"]["state"], "TASK_STATE_COMPLETED")
        status, _, card_body = request(base + "/.well-known/agent-card.json")
        self.assertEqual(status, 200)
        card = json.loads(card_body)
        self.assertIn("bearerAuth", card["securitySchemes"])
        self.assertEqual(card["securitySchemes"]["bearerAuth"]["httpAuthSecurityScheme"]["scheme"], "Bearer")
        self.assertEqual(card["securityRequirements"], [{"schemes": {"bearerAuth": {"list": []}}}])

    def test_missing_apify_token_fails_task_with_actionable_message(self):
        _, base = self.make_server(token="")
        message = {"messageId": "m1", "role": "ROLE_USER", "parts": [{"data": {"maxResults": 1}}]}
        status, _, body = request(
            base + "/a2a", "POST", {"jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {"message": message}}
        )
        self.assertEqual(status, 200)
        task = json.loads(body)["result"]["task"]
        self.assertEqual(task["status"]["state"], "TASK_STATE_FAILED")
        self.assertIn("APIFY_TOKEN", task["status"]["message"]["parts"][0]["text"])

    def test_bad_apify_token_is_failed_not_crash(self):
        _, base = self.make_server(token="wrong-token")
        message = {"messageId": "m1", "role": "ROLE_USER", "parts": [{"data": {"maxResults": 1}}]}
        status, _, body = request(
            base + "/a2a", "POST", {"jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {"message": message}}
        )
        self.assertEqual(status, 200)
        task = json.loads(body)["result"]["task"]
        self.assertEqual(task["status"]["state"], "TASK_STATE_FAILED")
        self.assertIn("401", task["status"]["message"]["parts"][0]["text"])


class HelperTests(unittest.TestCase):
    def test_build_actor_input_defaults_and_parsing(self):
        self.assertEqual(server.build_actor_input({}), {"query": "", "maxResults": 3})
        self.assertEqual(
            server.build_actor_input({"query": "  Javna   naročila "}),
            {"query": "Javna naročila", "maxResults": 3},
        )
        self.assertEqual(
            server.build_actor_input({"query": None, "maxResults": 1000}),
            {"query": "", "maxResults": 1000},
        )

    def test_parse_text_handles_slovenian_and_english(self):
        parsed = server._parse_text("Find health datasets in podatki.gov.si, 25 results")
        self.assertEqual(parsed, {"maxResults": 25, "query": "health"})
        parsed = server._parse_text("Search podatki.gov.si for zdravje, 40 results")
        self.assertEqual(parsed, {"maxResults": 40, "query": "zdravje"})
        parsed = server._parse_text("maxResults=12")
        self.assertEqual(parsed, {"maxResults": 12})
        parsed = server._parse_text("List 10 recent datasets")
        self.assertEqual(parsed, {"maxResults": 10})
        parsed = server._parse_text("Povzemi katalog po organizaciji")
        self.assertEqual(parsed, {})
        parsed = server._parse_text("Povzemi podatke o energiji")
        self.assertEqual(parsed, {"query": "energiji"})
        parsed = server._parse_text("Poišči podatke o prometu, 5 rezultatov")
        self.assertEqual(parsed, {"maxResults": 5, "query": "prometu"})
        parsed = server._parse_text("Summarize health datasets in podatki.gov.si by organization")
        self.assertEqual(parsed, {"query": "health"})

    def test_summarize_catalog_empty(self):
        summary = server.summarize_catalog([])
        self.assertEqual(summary["dataset_count"], 0)
        self.assertEqual(summary["by_organization"], {})
        self.assertEqual(summary["by_tag"], {})
        self.assertEqual(summary["top_organizations"], [])
        self.assertEqual(summary["resource_field_counts"], {"resources": 0, "additional_resources": 0, "individual_resources": 0})
        self.assertIsNone(summary["with_resources_share"])
        self.assertIsNone(summary["with_extras_share"])
        self.assertIsNone(summary["title_share"])

    def test_summarize_catalog_edge_values(self):
        rows = [
            {
                "organization_name": "  ",
                "tags_name": "",
                "extras_id": " ",
                "resources_id": "",
                "resources_name": None,
                "additional_resources_name": "Dodatni vir",
                "individual_resources_name": None,
                "title": " ",
            },
            {
                "organization_name": None,
                "tags_name": None,
                "extras_id": "e1",
                "resources_id": "r1",
                "resources_name": None,
                "additional_resources_name": None,
                "individual_resources_name": "Posamezni vir",
                "title": "Ok",
            },
        ]
        summary = server.summarize_catalog(rows)
        self.assertEqual(summary["dataset_count"], 2)
        self.assertEqual(summary["by_organization"], {"unknown": 2})
        self.assertEqual(summary["by_tag"], {"uncategorized": 2})
        self.assertEqual(
            summary["resource_field_counts"],
            {"resources": 1, "additional_resources": 1, "individual_resources": 1},
        )
        self.assertEqual(summary["with_resources_count"], 2)
        self.assertEqual(summary["with_resources_share"], 1.0)
        self.assertEqual(summary["with_extras_count"], 1)
        self.assertEqual(summary["with_extras_share"], 0.5)
        self.assertEqual(summary["titled_count"], 1)
        self.assertEqual(summary["title_share"], 0.5)
        self.assertEqual(summary["top_organizations"], [])


if __name__ == "__main__":
    unittest.main()

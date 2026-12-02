from contextlib import ExitStack
import http.client
import io
import json
import os
from pathlib import Path
import tempfile
import sys
from unittest import TestCase, mock

import fetcher
import local_data
import mac_server
import oauth_import
import setup_monitor
import web_ui


class StorageTests(TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.data = self.root / "user data"
        self.secrets = self.data / "secrets"
        self.keys = self.secrets / "keys.json"
        stack.enter_context(mock.patch.multiple(
            local_data, DATA_DIR=self.data, SECRETS_DIR=self.secrets,
            CONFIG_PATH=self.data / "config.json", LIMITS_PATH=self.data / "limits.json",
        ))
        stack.enter_context(mock.patch.multiple(
            fetcher, KEYS_PATH=self.keys, _session_keys={},
            CLAUDE_CRED_PATH=self.secrets / "claude_credentials.json",
            CODEX_AUTH_PATH=self.secrets / "codex_auth.json",
            CODEX_WORK_AUTH_PATH=self.secrets / "codex_work_auth.json",
            GEMINI_CRED_PATH=self.secrets / "gemini_oauth.json",
            KIMI_CRED_PATH=self.secrets / "kimi_credentials.json",
            GROK_AUTH_PATH=self.secrets / "grok_auth.json",
        ))
        stack.enter_context(mock.patch.dict(os.environ, {}, clear=True))

    def test_session_keys_leave_no_file_and_environment_takes_precedence(self):
        fetcher.save_api_keys({"z_ai_key": "browser-value"})
        self.assertEqual(fetcher._keys()["z_ai_key"], "browser-value")
        self.assertFalse(self.data.exists())
        with mock.patch.dict(os.environ, {"AI_LIMITS_Z_AI_KEY": "environment-value"}):
            self.assertEqual(fetcher._keys()["z_ai_key"], "environment-value")
        with mock.patch.object(fetcher, "_session_keys", {}):
            self.assertNotIn("z_ai_key", fetcher._keys())

    def test_forget_removes_legacy_keys_but_keeps_upstream(self):
        local_data.write_json(self.keys, {"z_ai_key": "old-value", "mac_upstream_url": "https://monitor.home.arpa"})
        fetcher.save_api_keys({"z_ai_key": ""})
        self.assertEqual(local_data.read_json(self.keys), {"mac_upstream_url": "https://monitor.home.arpa"})
        local_data.forget_credentials()
        self.assertFalse(self.keys.exists())

    def test_migration_moves_known_files_and_never_overwrites(self):
        source = self.root / "old checkout"
        (source / "secrets").mkdir(parents=True)
        old_key_file = source / "secrets" / "keys.json"
        old_key_file.write_text('{"z_ai_key":"old-value"}', encoding="utf-8")
        (source / "secrets" / "notes.json").write_text("{}", encoding="utf-8")
        (source / "config.json").write_text('{"demo_mode":false}', encoding="utf-8")
        local_data.write_json(local_data.CONFIG_PATH, {"demo_mode": True})
        with mock.patch("sys.stdout", new=io.StringIO()), mock.patch("sys.stderr", new=io.StringIO()):
            self.assertEqual(local_data.migrate(source), 1)
        self.assertFalse(old_key_file.exists())
        self.assertTrue((source / "secrets" / "notes.json").exists())
        self.assertTrue((source / "config.json").exists())
        self.assertEqual(local_data.read_json(local_data.CONFIG_PATH), {"demo_mode": True})
        self.assertEqual(local_data.read_json(self.keys), {"z_ai_key": "old-value"})
        if os.name == "posix":
            self.assertEqual(self.secrets.stat().st_mode & 0o777, 0o700)
            self.assertEqual(self.keys.stat().st_mode & 0o777, 0o600)

    def test_claude_refresh_reuses_the_rotated_token_for_old_snapshots(self):
        path = fetcher.CLAUDE_CRED_PATH
        local_data.write_json(path, {"claudeAiOauth": {"accessToken": "old", "refreshToken": "old-refresh"}})
        first, second = local_data.read_json(path), local_data.read_json(path)
        with mock.patch.object(fetcher, "_http_json", return_value={"access_token": "new", "refresh_token": "new-refresh"}) as refresh:
            self.assertTrue(fetcher._refresh_claude_token(first))
            self.assertTrue(fetcher._refresh_claude_token(second))
        refresh.assert_called_once()
        self.assertEqual(second["claudeAiOauth"]["refreshToken"], "new-refresh")

    def test_setup_detects_local_logins_and_reads_rotated_access_without_copying_refresh(self):
        target = fetcher.CLAUDE_CRED_PATH
        home = self.root / "home"
        profile = home / ".claude"
        profile.mkdir(parents=True)
        source = profile / ".credentials.json"
        original = {"claudeAiOauth": {"accessToken": "access-value", "refreshToken": "private-value"}, "other": "discard"}
        source.write_text(json.dumps(original), encoding="utf-8")
        out = io.StringIO()
        for arguments in (["--dry-run"], ["--yes"]):
            with mock.patch.object(sys, "argv", ["setup_monitor.py", *arguments]):
                with mock.patch.object(Path, "home", return_value=home), mock.patch("sys.stdout", new=out):
                    self.assertEqual(setup_monitor.main(), 0)
            if "--dry-run" in arguments:
                self.assertFalse(self.data.exists())
        self.assertEqual(local_data.read_json(local_data.CONFIG_PATH)["enabled_providers"], ["claude"])
        self.assertEqual(local_data.read_json(target)["claudeAiOauth"], {"accessToken": "access-value"})
        self.assertNotIn("access-value", out.getvalue())
        self.assertNotIn("private-value", out.getvalue())
        self.assertEqual(local_data.read_json(source), original)
        original["claudeAiOauth"]["accessToken"] = "rotated-value"
        source.write_text(json.dumps(original), encoding="utf-8")
        self.assertEqual(
            oauth_import.read_credential(target),
            {"claudeAiOauth": {"accessToken": "rotated-value"}, oauth_import.SOURCE_FIELD: str(source.resolve())},
        )
        source.unlink()
        self.assertIsNone(oauth_import.read_credential(target))

    def test_setup_preserves_existing_copy_and_separates_codex_profiles(self):
        primary = self.root / "primary" / "auth.json"
        work = self.root / "work" / "auth.json"
        for path, account in ((primary, "personal"), (work, "workspace")):
            path.parent.mkdir()
            path.write_text(json.dumps({"tokens": {"account_id": account, "access_token": account, "id_token": "discard"}}))
        local_data.write_json(fetcher.CODEX_AUTH_PATH, {"tokens": {"access_token": "existing"}})
        arguments = [
            "setup_monitor.py", "--yes", "--only", "gpt", "--oauth", f"codex={primary}",
            "--oauth", f"codex-work={work}",
        ]
        with mock.patch.object(sys, "argv", arguments), mock.patch.object(Path, "home", return_value=self.root):
            with mock.patch("sys.stdout", new=io.StringIO()):
                self.assertEqual(setup_monitor.main(), 0)
        self.assertEqual(local_data.read_json(fetcher.CODEX_AUTH_PATH)["tokens"], {"access_token": "existing"})
        self.assertEqual(local_data.read_json(fetcher.CODEX_WORK_AUTH_PATH)["tokens"],
                         {"account_id": "workspace", "access_token": "workspace"})


    def test_cli_linked_credential_preserves_source_and_skips_refresh(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "cli_creds.json"
            mon = Path(td) / "claude_credentials.json"
            src.write_text(json.dumps({"claudeAiOauth": {"accessToken": "tok-live", "refreshToken": "rt-secret"}}), encoding="utf-8")
            mon.write_text(json.dumps({"claudeAiOauth": {"accessToken": "old"}, fetcher.SOURCE_FIELD: str(src)}), encoding="utf-8")
            loaded = fetcher.read_credential(mon)
            self.assertEqual(loaded["claudeAiOauth"]["accessToken"], "tok-live")
            self.assertEqual(loaded.get(fetcher.SOURCE_FIELD), str(src))
            # Even if a refresh token were injected into a CLI-linked dict, refresh must refuse to run
            loaded["claudeAiOauth"]["refreshToken"] = "rt-injected"
            with mock.patch.object(fetcher, "_http_json") as http_mock:
                self.assertFalse(fetcher._refresh_claude_token_locked(loaded, mon))
                http_mock.assert_not_called()


class LimitsTests(TestCase):
    def test_reset_timestamp_survives_repeated_reads_and_upstream(self):
        provider = {"id": "claude", "limit_5h": 0, "reset_5h_sec": 120}
        sampled = fetcher.parse_limits([provider], sampled_at=1000)
        self.assertEqual(sampled[0]["reset_5h_at"], 1120)
        with mock.patch.object(fetcher.time, "time", return_value=1060):
            reloaded = fetcher.parse_limits(sampled)
            self.assertEqual(fetcher.current_limits(reloaded)[0]["reset_5h_sec"], 60)
        self.assertEqual(reloaded[0]["reset_5h_at"], 1120)
        self.assertEqual(reloaded[0]["limit_5h"], 0)

    def test_failed_provider_stays_unavailable_during_live_fetch(self):
        results = {provider[0]: mock.Mock(return_value=(None, "Keine Daten")) for provider in fetcher.PROVIDER_META}
        results["claude"].return_value = ({"limit_5h": 0.0, "reset_5h_sec": 300}, "OK")
        with mock.patch.object(fetcher, "_keys", return_value={}), mock.patch.object(fetcher, "FETCHERS", results):
            with mock.patch.dict(os.environ, {}, clear=True):
                providers, _, live = fetcher.fetch_all_live()
        self.assertTrue(live)
        self.assertTrue(providers[0]["configured"])
        self.assertTrue(all(not p["configured"] for p in providers[1:]))

    def test_selection_only_polls_selected_providers_and_filters_manual_limits(self):
        chosen = mock.Mock(return_value=(None, "Keine Daten"))
        omitted = mock.Mock()
        with mock.patch.object(fetcher, "upstream_url", return_value=""):
            with mock.patch.object(fetcher, "FETCHERS", {"claude": chosen, "gpt": omitted}):
                providers, _, _ = fetcher.fetch_all_live(["claude"])
        self.assertEqual([p["id"] for p in providers], ["claude"])
        chosen.assert_called_once()
        omitted.assert_not_called()
        manually_imported = fetcher.parse_limits([{"id": "gpt", "limit_5h": 42}])
        self.assertEqual(fetcher.select_limits(providers, manually_imported, False, ["claude"])[1], "offline")
        self.assertEqual(fetcher.select_limits(providers, manually_imported, False, ["gpt"])[1], "manual")


class WebTests(TestCase):
    def setUp(self):
        self.update_config = mock.Mock()
        with mock.patch.dict(os.environ, {"AI_LIMITS_PUBLIC_ORIGIN": "https://monitor.home.arpa"}):
            self.server = web_ui.start_web_server(
                mac_server.web_get_state, self.update_config, mock.Mock(), mock.Mock(), mock.Mock(),
                port=0,
            )
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_desktop_routes_are_local_and_state_is_not_cached(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        for path in ("/", "/settings", "/leitstand", "/manifest.json", "/i18n.js", "/sw.js", "/apple-touch-icon.png", "/api/state"):
            with self.subTest(path=path):
                self.assertEqual(self.request("GET", path)[0], 200)
        status, headers, body = self.request("GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertFalse(json.loads(body)["pi_display"])

    def test_settings_request_from_expected_https_proxy(self):
        headers = {
            "Host": "monitor.home.arpa",
            "Origin": "https://monitor.home.arpa",
            "Content-Type": "application/json",
        }
        self.assertEqual(self.request("POST", "/api/config", '{"demo_mode":true}', headers)[0], 200)
        self.update_config.assert_called_once_with({"demo_mode": True})

    def test_api_rejects_wrong_content_type_and_non_object_config(self):
        self.assertEqual(self.request("POST", "/api/config", "{}")[0], 415)
        self.assertEqual(self.request("POST", "/api/config", "[]", {"Content-Type": "application/json"})[0], 400)
        self.update_config.assert_not_called()

    def test_docker_port_mapping_and_ipv6_loopback_hosts(self):
        for host in ("localhost:9000", "127.0.0.1:9000", "[::1]:9000"):
            with self.subTest(host=host):
                self.assertEqual(self.request("GET", "/api/state", headers={"Host": host})[0], 200)
        self.assertEqual(self.request("GET", "/api/state", headers={"Host": "evil.example:9000"})[0], 403)
        self.assertEqual(
            self.request("POST", "/api/config", '{"demo_mode":true}', {
                "Host": "localhost:9000",
                "Origin": "http://evil.example",
                "Content-Type": "application/json",
            })[0],
            403,
        )


class MultiAccountTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.data_dir = self.root / "data"
        self.secrets = self.data_dir / "secrets"
        self.home.mkdir()

    def test_private_directory_auto_repairs_user_owned_0755(self):
        """Existing user-owned 0755 secrets/ dirs (e.g. from v1.1.0) must be tightened to 0700 automatically."""
        self.data_dir.mkdir(mode=0o755, parents=True, exist_ok=True)
        self.secrets.mkdir(mode=0o755, parents=True, exist_ok=True)
        if os.name == "posix":
            os.chmod(self.data_dir, 0o755)
            os.chmod(self.secrets, 0o755)
        with mock.patch.object(local_data, "DATA_DIR", self.data_dir), \
             mock.patch.object(local_data, "SECRETS_DIR", self.secrets), \
             mock.patch.object(fetcher, "SECRETS_DIR", self.secrets), \
             mock.patch.object(fetcher, "ACCOUNTS_PATH", self.secrets / "accounts.json"):
            entry = fetcher.add_extra_account("glm", "Repaired", api_key="k-rep")
            self.assertEqual(entry["label"], "Repaired")
            if os.name == "posix":
                self.assertEqual(self.data_dir.stat().st_mode & 0o077, 0)
                self.assertEqual(self.secrets.stat().st_mode & 0o077, 0)

    def test_discover_on_fresh_dir_then_add_extra_account(self):
        """Regression test: running auto-discover on a brand-new DATA_DIR must create 0700 secrets/ and allow saving accounts."""
        import setup_monitor
        self.assertFalse(self.data_dir.exists())
        self.assertFalse(self.secrets.exists())
        with mock.patch.object(local_data, "DATA_DIR", self.data_dir), \
             mock.patch.object(local_data, "SECRETS_DIR", self.secrets), \
             mock.patch.object(fetcher, "SECRETS_DIR", self.secrets), \
             mock.patch.object(fetcher, "ACCOUNTS_PATH", self.secrets / "accounts.json"):
            res = setup_monitor.auto_discover_and_import(home=self.home)
            self.assertEqual(res, [])
            self.assertTrue(self.secrets.is_dir())
            if os.name == "posix":
                self.assertEqual(self.secrets.stat().st_mode & 0o077, 0)
            entry = fetcher.add_extra_account("glm", "Fresh Client", api_key="k-fresh")
            self.assertEqual(entry["label"], "Fresh Client")
            self.assertEqual(len(fetcher.load_extra_accounts("glm")), 1)

    def test_auto_discovery_finds_many_profiles_and_deduplicates(self):
        import setup_monitor
        for dname, tok in (
            (".claude", "tok-c1"),
            (".claude-work", "tok-c2"),
            (".claude-clientA", "tok-c3"),
            (".claude-dup", "tok-c3"),  # duplicate token must be skipped
        ):
            d = self.home / dname
            d.mkdir()
            (d / ".credentials.json").write_text(json.dumps({
                "claudeAiOauth": {"accessToken": tok, "expiresAt": 9999999999999}
            }), encoding="utf-8")
        for dname, tok in ((".gemini", "tok-g1"), (".gemini-team", "tok-g2")):
            d = self.home / dname
            d.mkdir()
            (d / "oauth_creds.json").write_text(json.dumps({
                "access_token": tok, "expiry_date": 9999999999999
            }), encoding="utf-8")

        with mock.patch.object(local_data, "DATA_DIR", self.data_dir), \
             mock.patch.object(local_data, "SECRETS_DIR", self.secrets), \
             mock.patch.object(fetcher, "SECRETS_DIR", self.secrets), \
             mock.patch.object(fetcher, "ACCOUNTS_PATH", self.secrets / "accounts.json"):
            res = setup_monitor.auto_discover_and_import(home=self.home)
            added = [r for r in res if r["status"] == "added"]
            self.assertEqual(len(added), 5)  # 3 unique Claude + 2 unique Gemini
            # Second run should report all as existing and add 0 new
            res2 = setup_monitor.auto_discover_and_import(home=self.home)
            self.assertEqual([r for r in res2 if r["status"] == "added"], [])
            extras = fetcher.load_extra_accounts()
            self.assertEqual(len(extras), 2)  # 3rd Claude + 2nd Gemini in accounts.json

    def test_add_remove_extra_accounts_and_multi_glm_fetch(self):
        self.data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.secrets.mkdir(mode=0o700, parents=True, exist_ok=True)
        with mock.patch.object(local_data, "DATA_DIR", self.data_dir), \
             mock.patch.object(local_data, "SECRETS_DIR", self.secrets), \
             mock.patch.object(fetcher, "SECRETS_DIR", self.secrets), \
             mock.patch.object(fetcher, "ACCOUNTS_PATH", self.secrets / "accounts.json"), \
             mock.patch.object(fetcher, "KEYS_PATH", str(self.secrets / "keys.json")):
            e1 = fetcher.add_extra_account("glm", "Client A", api_key="k1")
            e2 = fetcher.add_extra_account("glm", "Client B", api_key="k2")
            self.assertEqual(len(fetcher.load_extra_accounts("glm")), 2)

            fake_resp = {"data": {"limits": [
                {"type": "TOKENS_LIMIT", "unit": 3, "percentage": 42, "nextResetTime": "2099-01-01T00:00:00Z"},
                {"type": "TOKENS_LIMIT", "unit": 6, "percentage": 18, "nextResetTime": "2099-01-05T00:00:00Z"},
            ]}}
            with mock.patch.object(fetcher, "_http_json", return_value=fake_resp):
                res, st = fetcher.fetch_glm()
            self.assertEqual(st, "OK")
            self.assertEqual(len(res["accounts"]), 2)
            self.assertEqual([a["label"] for a in res["accounts"]], ["Client A", "Client B"])

            self.assertTrue(fetcher.remove_extra_account(e1["id"]))
            self.assertEqual(len(fetcher.load_extra_accounts("glm")), 1)
            self.assertTrue(fetcher.remove_extra_account(e2["id"]))
            self.assertEqual(len(fetcher.load_extra_accounts("glm")), 0)

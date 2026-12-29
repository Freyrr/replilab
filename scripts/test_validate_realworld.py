"""Test unitari delle parti pure della validazione real-world."""

import unittest
from unittest.mock import patch

from validate_realworld import (
    TARGETS,
    approve_reads,
    evidence_ratio_of,
    load_target,
    login_values,
    measure,
    scorecard,
    secret_hits,
    seed_user,
    threshold_failures,
)


class ValidationScorecardTest(unittest.TestCase):
    def test_measure_recall_and_missing(self) -> None:
        result = measure(["/", "/login", "/missing"], {"/", "/login", "/extra"})
        self.assertEqual(result["recall"], 0.667)
        self.assertEqual(result["matched"], ["/", "/login"])
        self.assertEqual(result["missing"], ["/missing"])

    def test_scorecard_uses_templates_and_finding_names(self) -> None:
        target = {
            "expectations": {
                "core": {"pages": ["/"], "api_endpoints": ["POST /login"], "entities": []},
                "extended": {"pages": [], "api_endpoints": [], "entities": ["Product"]},
            }
        }
        pages = [{"template": "/", "status_code": 200}]
        findings = [
            {"kind": "api_endpoint", "name": "POST /login"},
            {"kind": "entity", "name": "Product"},
        ]
        score = scorecard(target, pages, findings)
        self.assertEqual(score["core"]["pages"]["recall"], 1.0)
        self.assertEqual(score["core"]["api_endpoints"]["recall"], 1.0)
        self.assertEqual(score["extended"]["entities"]["recall"], 1.0)

    def test_threshold_failure_names_match_target_file(self) -> None:
        target = {"thresholds": {"core_page_recall": 1.0, "extended_entity_recall": 0.5}}
        score = {
            "core": {
                "pages": {"recall": 0.5},
                "api_endpoints": {"recall": 1.0},
                "entities": {"recall": None},
            },
            "extended": {
                "pages": {"recall": 1.0},
                "api_endpoints": {"recall": 1.0},
                "entities": {"recall": 0.25},
            },
        }
        failures = threshold_failures(target, score, 1.0)
        self.assertIn("core_page_recall: 0.5 < 1.0", failures)
        self.assertIn("extended_entity_recall: 0.25 < 0.5", failures)

    def test_juice_shop_target_is_valid_and_write_provisioning_is_deferred(self) -> None:
        target = load_target("juice-shop")
        extended_api = target["expectations"]["extended"]["api_endpoints"]
        self.assertIn("POST /rest/user/login", extended_api)
        self.assertNotIn("POST /api/Users/", extended_api)
        self.assertIn("POST /api/Users/", target["deferred_expectations"]["write_api_endpoints"])

    def test_every_target_is_pinned_and_local(self) -> None:
        for path in TARGETS.glob("*.json"):
            target = load_target(path.stem)
            compose = (TARGETS.parents[1] / target["compose_file"]).read_text(encoding="utf-8")
            self.assertRegex(compose, r"image: \S+:\S+@sha256:[0-9a-f]{64}")
            self.assertTrue(target["local_url"].startswith("http://127.0.0.1:"))

    def test_provisioning_keeps_the_password_out_of_the_command(self) -> None:
        target = load_target("gitea")
        with (
            patch("validate_realworld.run_command") as run,
            patch("validate_realworld.post_json") as post,
        ):
            user = seed_user(target, ["docker", "compose"], {})
        command, env = run.call_args.args
        self.assertNotIn(user["password"], " ".join(command))
        self.assertEqual(env["SEED_PASSWORD"], user["password"])
        self.assertEqual(post.call_count, len(target["provisioning"]["requests"]))

    def test_only_declared_reads_are_approved(self) -> None:
        class Client:
            posts: list[str] = []

            def get(self, path: str) -> list[dict[str, object]]:
                paths = ("/letto", "/altro", "/letto/tutto")
                return [{"id": p, "url": "http://app" + p, "approved": False} for p in paths] + [
                    {"id": "gia", "url": "http://app/gia", "approved": True}
                ]

            def post(self, path: str, body: object) -> None:
                self.posts.append(path)

        target = {"origin": "http://app", "declared_reads": ["/letto", "/gia"]}
        with patch("builtins.print"):
            self.assertEqual(approve_reads(Client(), "p", target), 1)
        self.assertEqual(Client.posts, ["/projects/p/read-requests//letto/approve"])

    def test_secret_scan_finds_only_exact_values(self) -> None:
        hits = secret_hits({"a": "contiene valore-segreto"}, {"password": "valore-segreto"})
        self.assertEqual(hits, ["password"])
        self.assertEqual(secret_hits({"a": "altro"}, {"password": "valore-segreto"}), [])

    def test_only_declared_hypotheses_may_lack_evidence(self) -> None:
        observed = {"status": "observed", "evidence": ["1"]}
        hypothesis = {"status": "hypothesis", "evidence": []}
        self.assertEqual(evidence_ratio_of([observed, hypothesis]), 1.0)
        self.assertEqual(evidence_ratio_of([observed, {"status": "inferred", "evidence": []}]), 0.5)

    def test_login_values_maps_email_and_password_fields(self) -> None:
        request = {
            "fields": [
                {"name": "user", "type": "email", "label": "Email"},
                {"name": "secret", "type": "password", "label": "Password"},
            ]
        }
        self.assertEqual(
            login_values(request, {"email": "v@example.com", "password": "generata"}),
            {"user": "v@example.com", "secret": "generata"},
        )


if __name__ == "__main__":
    unittest.main()

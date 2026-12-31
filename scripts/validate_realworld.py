"""Validazione manuale contro un'applicazione reale self-hosted.

Esecuzione: `python scripts/validate_realworld.py --target juice-shop`.
Il bersaglio resta locale e resettabile; lo script non usa siti pubblici.
Se l'amministratore non è configurato, usa una password temporanea che resta in
memoria e non viene scritta in `.env`, nei report o nei log.
"""

import argparse
import base64
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Any

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ROOT / "validation" / "targets"
REPORTS = ROOT / "validation" / "reports"
TERMINAL = {"completed", "completed_with_gaps", "failed", "cancelled"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
DEFAULT_PROJECT = "replilab-validation"


class ValidationError(Exception):
    pass


def read_dotenv() -> dict[str, str]:
    values: dict[str, str] = {}
    path = ROOT / ".env"
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def load_target(name: str) -> dict[str, Any]:
    path = TARGETS / f"{name}.json"
    if not path.exists():
        available = ", ".join(sorted(item.stem for item in TARGETS.glob("*.json"))) or "nessuno"
        raise ValidationError(f"Target sconosciuto {name!r}. Disponibili: {available}")
    return json.loads(path.read_text(encoding="utf-8"))


def git_state() -> dict[str, Any]:
    def git(*args: str) -> str:
        done = subprocess.run(
            ["git", *args],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        return done.stdout.strip() if done.returncode == 0 else ""

    status = git("status", "--porcelain").splitlines()
    return {
        "head": git("rev-parse", "HEAD"),
        "dirty": bool(status),
        "dirty_paths": len(status),
    }


def run_command(
    command: list[str], env: dict[str, str] | None = None, timeout: int = 180
) -> subprocess.CompletedProcess[str]:
    done = subprocess.run(
        command,
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if done.returncode:
        raise ValidationError(
            f"Comando fallito ({done.returncode}): {' '.join(command)}\n{done.stdout[-2500:]}"
        )
    return done


def compose_command(target: dict[str, Any], project_name: str) -> list[str]:
    return [
        "docker",
        "compose",
        "--project-name",
        project_name,
        "-f",
        "compose.yaml",
        "-f",
        target["compose_file"],
    ]


def private_origins(target: dict[str, Any]) -> str:
    """Solo il bersaglio e i servizi dichiarati: non si ereditano eccezioni locali."""
    origins = [target["origin"], *target.get("related_private_origins", [])]
    return ",".join(dict.fromkeys(origins))


def start_services(
    target: dict[str, Any],
    project_name: str,
    admin_username: str,
    admin_password: str,
    api_port: int,
    target_port: int,
) -> tuple[list[str], dict[str, str]]:
    env = os.environ.copy()
    env["REPLILAB_PRIVATE_ORIGINS"] = private_origins(target)
    env["REPLILAB_ADMIN_USERNAME"] = admin_username
    env["REPLILAB_ADMIN_PASSWORD"] = admin_password
    env["VALIDATION_API_PORT"] = str(api_port)
    env["VALIDATION_TARGET_PORT"] = str(target_port)
    compose = compose_command(target, project_name)
    service = target["service"]
    if supporting := target.get("supporting_services"):
        run_command(
            [*compose, "up", "--detach", "--wait", "--no-deps", "--force-recreate", *supporting],
            env,
            timeout=240,
        )
    run_command(
        [*compose, "up", "--detach", "--wait", "--no-deps", "--force-recreate", service],
        env,
        timeout=target.get("start_timeout", 240),
    )
    # Il progetto è isolato, ma deve comunque contenere il codice dell'albero corrente.
    run_command([*compose, "build", "--quiet", "backend", "worker"], env, timeout=600)
    run_command([*compose, "up", "--detach", "--wait", "backend", "worker"], env, timeout=240)
    return compose, env


def stop_stack(compose: list[str], env: dict[str, str]) -> None:
    subprocess.run(
        [*compose, "stop"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
        timeout=90,
    )


class ApiClient:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(self.jar)
        )
        self.csrf_token = ""

    def request(self, method: str, path: str, payload: Any = None) -> Any:
        data = None if payload is None else json.dumps(payload).encode()
        headers = {"Accept": "application/json"}
        if payload is not None:
            headers["Content-Type"] = "application/json"
        if method.upper() not in SAFE_METHODS and self.csrf_token:
            headers["x-csrf-token"] = self.csrf_token
        request = urllib.request.Request(
            self.base_url + path, data=data, headers=headers, method=method.upper()
        )
        try:
            with self.opener.open(request, timeout=120) as response:
                body = response.read()
        except urllib.error.HTTPError as error:
            body = error.read().decode(errors="replace")[:800]
            raise ValidationError(f"API {method} {path}: HTTP {error.code}: {body}") from error
        except OSError as error:
            raise ValidationError(f"API {method} {path}: {error}") from error
        if not body:
            return None
        return json.loads(body)

    def get(self, path: str) -> Any:
        return self.request("GET", path)

    def post(self, path: str, payload: Any = None) -> Any:
        return self.request("POST", path, payload)

    def put(self, path: str, payload: Any) -> Any:
        return self.request("PUT", path, payload)

    def login(self, username: str, password: str) -> None:
        answer = self.post("/auth/login", {"username": username, "password": password})
        self.csrf_token = answer["csrf_token"]

    def session_secrets(self) -> dict[str, str]:
        cookies = {
            cookie.name: cookie.value for cookie in self.jar if cookie.name == "replilab_session"
        }
        return {"session_cookie": next(iter(cookies.values()), ""), "csrf_token": self.csrf_token}


def post_json(
    url: str, payload: dict[str, Any], login: tuple[str, str] | None = None
) -> tuple[int, Any]:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if login:
        headers["Authorization"] = "Basic " + base64.b64encode(":".join(login).encode()).decode()
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers=headers,
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=15) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        body = error.read().decode(errors="replace")[:800]
        raise ValidationError(f"POST {url}: HTTP {error.code}: {body}") from error
    except OSError as error:
        raise ValidationError(f"POST {url}: {error}") from error


def provision(
    target: dict[str, Any], compose: list[str], env: dict[str, str], user: dict[str, str]
) -> None:
    """Crea l'utente con il comando del bersaglio e i dati sintetici con la sua API."""
    steps = target["provisioning"]
    seed = {
        "SEED_USERNAME": steps["username"],
        "SEED_EMAIL": user["email"],
        "SEED_PASSWORD": user["password"],
    }
    # Solo i nomi delle variabili: i valori non compaiono nel comando né negli errori.
    names = [part for name in seed for part in ("--env", name)]
    command = [*compose, "exec", "-T", *names, target["service"], *steps["command"]]
    run_command(command, {**env, **seed}, timeout=60)
    login = (steps["username"], user["password"])
    for request in steps.get("requests", []):
        post_json(target["local_url"] + request["path"], request["payload"], login)


def seed_user(target: dict[str, Any], compose: list[str], env: dict[str, str]) -> dict[str, str]:
    email = f"replilab-{secrets.token_hex(5)}@example.com"
    password = secrets.token_urlsafe(24)
    if "provisioning" in target:
        user = {"email": email, "password": password}
        provision(target, compose, env, user)
        return user
    url = target["local_url"] + target["registration_path"]
    status, _ = post_json(url, {"email": email, "password": password, "passwordRepeat": password})
    if status not in (200, 201):
        raise ValidationError(f"Registrazione dell'utente di prova fallita: HTTP {status}")
    return {"email": email, "password": password}


def login_values(request: dict[str, Any], user: dict[str, str]) -> dict[str, str]:
    values: dict[str, str] = {}
    for field in request.get("fields", []):
        marker = " ".join(str(field.get(part, "")) for part in ("name", "type", "label")).lower()
        if "pass" in marker:
            values[field["name"]] = user["password"]
        elif "mail" in marker or "user" in marker or "login" in marker:
            values[field["name"]] = user["email"]
    return values


def wait_for_run(
    client: ApiClient, run_id: str, user: dict[str, str], timeout: int
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    login_answered = False
    skipped: list[str] = []
    last_status = ""
    last_print = 0.0
    while time.monotonic() < deadline:
        run = client.get(f"/discovery-runs/{run_id}")
        status = run["status"]
        now = time.monotonic()
        if status != last_status or now - last_print > 30:
            progress = run.get("progress", {})
            print(
                f"Discovery {status}: {progress.get('done', 0)} fatte, "
                f"{progress.get('pending', 0)} in coda, {progress.get('failed', 0)} errori",
                flush=True,
            )
            last_status, last_print = status, now
        if status in TERMINAL:
            run["validation_skipped_requests"] = skipped
            return run
        if status == "waiting_for_human" and run.get("human_request"):
            request = run["human_request"]
            if request["kind"] == "login" and not login_answered:
                values = login_values(request, user)
                if not values or len(values) != len(request.get("fields", [])):
                    client.post(f"/discovery-runs/{run_id}/human-input", {"skip": True})
                    skipped.append("login con campi non riconosciuti")
                else:
                    print("Invio le credenziali sintetiche richieste dalla discovery", flush=True)
                    client.post(f"/discovery-runs/{run_id}/human-input", {"values": values})
                    login_answered = True
            else:
                client.post(f"/discovery-runs/{run_id}/human-input", {"skip": True})
                skipped.append(request["kind"])
        time.sleep(4)
    client.post(f"/discovery-runs/{run_id}/cancel")
    raise ValidationError(f"Discovery non terminata entro {timeout} secondi")


def measure(expected: list[str], found: set[str]) -> dict[str, Any]:
    matched = sorted(set(expected) & found)
    missing = sorted(set(expected) - found)
    return {
        "expected": len(expected),
        "matched": matched,
        "missing": missing,
        "recall": round(len(matched) / len(expected), 3) if expected else None,
    }


def scorecard(
    target: dict[str, Any], pages: list[dict[str, Any]], findings: list[dict[str, Any]]
) -> dict[str, Any]:
    page_templates = {page["template"] for page in pages if page.get("status_code", 500) < 400}
    endpoints = {item["name"] for item in findings if item["kind"] == "api_endpoint"}
    entities = {item["name"] for item in findings if item["kind"] == "entity"}
    result: dict[str, Any] = {}
    for tier, groups in target["expectations"].items():
        result[tier] = {
            "pages": measure(groups.get("pages", []), page_templates),
            "api_endpoints": measure(groups.get("api_endpoints", []), endpoints),
            "entities": measure(groups.get("entities", []), entities),
        }
    return result


def threshold_failures(
    target: dict[str, Any], score: dict[str, Any], evidence_ratio: float
) -> list[str]:
    thresholds = target.get("thresholds", {})
    failures: list[str] = []
    for tier in ("core", "extended"):
        for group in ("pages", "api_endpoints", "entities"):
            key = f"{tier}_{'api' if group == 'api_endpoints' else group[:-1]}_recall"
            key = key.replace("entitie_recall", "entity_recall")
            required = thresholds.get(key)
            actual = score[tier][group]["recall"]
            if required is not None and actual is not None and actual < required:
                failures.append(f"{key}: {actual} < {required}")
    required_evidence = thresholds.get("evidence_coverage")
    if required_evidence is not None and evidence_ratio < required_evidence:
        failures.append(f"evidence_coverage: {evidence_ratio} < {required_evidence}")
    return failures


def evidence_ratio_of(findings: list[dict[str, Any]]) -> float:
    """Osservazioni e deduzioni devono avere prove; un'ipotesi dichiarata può non averne."""
    claims = [item for item in findings if item.get("status") != "hypothesis"]
    supported = sum(bool(item.get("evidence")) for item in claims)
    return round(supported / len(claims), 3) if claims else 1.0


def secret_hits(material: Any, secrets_to_check: dict[str, str]) -> list[str]:
    encoded = json.dumps(material, ensure_ascii=False)
    return sorted(name for name, value in secrets_to_check.items() if value and value in encoded)


def approve_reads(client: ApiClient, project_id: str, target: dict[str, Any]) -> int:
    """Approva solo le POST che il bersaglio dichiara di sola lettura, tra quelle viste."""
    declared = {target["origin"] + path for path in target.get("declared_reads", [])}
    path = f"/projects/{project_id}/read-requests"
    found = [r for r in client.get(path) if r["url"] in declared and not r["approved"]]
    for request in found:
        client.post(f"{path}/{request['id']}/approve", {"read_only_confirmed": True})
        print(f"Lettura approvata: POST {request['url']}", flush=True)
    return len(found)


def collect_validation(
    client: ApiClient, target: dict[str, Any], user: dict[str, str]
) -> dict[str, Any]:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    name = f"Validazione {target['title']} {stamp}"
    description = "Validazione controllata su applicazione self-hosted; dati sintetici."
    project = client.post("/projects", {"name": name, "description": description})
    project_id = project["id"]
    client.put(
        f"/projects/{project_id}",
        {
            "name": name,
            "description": description,
            "writes_enabled": False,
            "retention_days": 7,
        },
    )
    target_read = client.post(
        f"/projects/{project_id}/targets",
        {
            "start_url": target["origin"] + target.get("start_path", ""),
            "authorization_note": target["authorization_note"],
            "authorization_confirmed": True,
            "purpose": "source",
        },
    )

    def discover(limits: dict[str, int]) -> dict[str, Any]:
        body = {
            "target_id": target_read["id"],
            "role_label": "cliente di validazione",
            "limits": limits,
        }
        started = client.post(f"/projects/{project_id}/discovery-runs", body)
        return wait_for_run(client, started["id"], user, int(limits["max_minutes"]) * 60 + 240)

    # Una lettura approvata ne fa comparire altre: si ripete finché non ce ne sono di nuove.
    for _ in range(target.get("approval_rounds", 0)):
        discover({**target["limits"], **target.get("approval_limits", {})})
        if not approve_reads(client, project_id, target):
            break
    run = discover(target["limits"])

    query = urllib.parse.urlencode({"run_id": run["id"]})
    pages = client.get(f"/projects/{project_id}/pages?{query}")
    actions = client.get(f"/projects/{project_id}/actions?{query}")
    evidence = client.get(f"/projects/{project_id}/evidence?{query}")
    findings = client.get(f"/projects/{project_id}/findings")
    coverage = client.get(f"/projects/{project_id}/coverage")
    blueprint = client.post(f"/projects/{project_id}/blueprints")

    material = {
        "run": run,
        "pages": pages,
        "actions": actions,
        "evidence": evidence,
        "findings": findings,
        "coverage": coverage,
    }
    secrets_to_check = {
        "password_utente_target": user["password"],
        "email_utente_target": user["email"],
        **client.session_secrets(),
    }
    hits = secret_hits(material, secrets_to_check)
    score = scorecard(target, pages, findings)
    evidence_ratio = evidence_ratio_of(findings)
    strict = threshold_failures(target, score, evidence_ratio)
    checks = {
        "discovery_completed": run["status"] in ("completed", "completed_with_gaps"),
        "pages_acquired": bool(pages),
        "evidence_acquired": bool(evidence),
        "blueprint_valid": bool(blueprint.get("valid")),
        "secrets_absent_from_api_data": not hits,
    }
    return {
        "created_at": stamp,
        "target": {key: target[key] for key in ("name", "title", "origin")},
        "project_id": project_id,
        "run": {
            "id": run["id"],
            "status": run["status"],
            "error": run.get("error"),
            "gaps": run.get("gaps", []),
            "progress": run.get("progress", {}),
            "skipped_requests": run.get("validation_skipped_requests", []),
        },
        "counts": {
            "pages": len(pages),
            "actions": len(actions),
            "evidence": len(evidence),
            "http_observations": sum(item["evidence_type"] == "http_response" for item in evidence),
            "findings": len(findings),
            "hypotheses": sum(item.get("status") == "hypothesis" for item in findings),
            "api_endpoints": sum(item["kind"] == "api_endpoint" for item in findings),
            "entities": sum(item["kind"] == "entity" for item in findings),
        },
        "read_requests": {
            item["url"]: item["approved"]
            for item in client.get(f"/projects/{project_id}/read-requests")
        },
        "scorecard": score,
        "evidence_coverage": evidence_ratio,
        "coverage": coverage,
        "blueprint": {
            "id": blueprint.get("id"),
            "valid": blueprint.get("valid"),
            "problems": blueprint.get("problems", []),
        },
        "secret_scan": {"passed": not hits, "hits": sorted(hits)},
        "operational_checks": checks,
        "threshold_failures": strict,
        "observed_page_templates": sorted({page["template"] for page in pages}),
        "observed_api_endpoints": sorted(
            item["name"] for item in findings if item["kind"] == "api_endpoint"
        ),
        "observed_entities": sorted(item["name"] for item in findings if item["kind"] == "entity"),
    }


def write_report(report: dict[str, Any], target_name: str) -> Path:
    REPORTS.mkdir(parents=True, exist_ok=True)
    path = REPORTS / f"{target_name}-{report['created_at']}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def print_summary(report: dict[str, Any], report_path: Path) -> None:
    counts = report["counts"]
    print(f"Run: {report['run']['status']} ({report['run']['id']})")
    print(
        "Conteggi: "
        f"{counts['pages']} pagine, {counts['api_endpoints']} endpoint, "
        f"{counts['entities']} entità, {counts['evidence']} evidenze"
    )
    for tier in ("core", "extended"):
        score = report["scorecard"][tier]
        print(
            f"Recall {tier}: pagine {score['pages']['recall']}, "
            f"API {score['api_endpoints']['recall']}, entità {score['entities']['recall']}"
        )
    print(f"Blueprint valido: {report['blueprint']['valid']}")
    print(f"Scan segreti nei dati API: {'PASS' if report['secret_scan']['passed'] else 'FAIL'}")
    if report["run"]["gaps"]:
        print("Gap principali:")
        for gap in report["run"]["gaps"][:8]:
            print(f"- {gap}")
    if report["threshold_failures"]:
        print("Soglie non raggiunte:")
        for failure in report["threshold_failures"]:
            print(f"- {failure}")
    print(f"Report: {report_path}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target", default="juice-shop", help="nome del file in validation/targets"
    )
    parser.add_argument(
        "--strict", action="store_true", help="fallisci anche sotto le soglie di qualità"
    )
    parser.add_argument(
        "--keep-stack", action="store_true", help="lascia attivo lo stack isolato alla fine"
    )
    parser.add_argument("--project-name", default=DEFAULT_PROJECT)
    parser.add_argument("--api-port", type=int, default=18000)
    parser.add_argument("--target-port", type=int, default=3100)
    parser.add_argument("--api-base", help="predefinito dalla porta isolata scelta")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    compose: list[str] | None = None
    env: dict[str, str] | None = None
    target: dict[str, Any] | None = None
    try:
        target = load_target(args.target)
        dotenv = read_dotenv()
        # Password persistente se già configurata; altrimenti temporanea e mai mostrata.
        admin_password = (
            os.environ.get("REPLILAB_ADMIN_PASSWORD")
            or dotenv.get("REPLILAB_ADMIN_PASSWORD")
            or secrets.token_urlsafe(24)
        )
        admin_username = (
            os.environ.get("REPLILAB_ADMIN_USERNAME")
            or dotenv.get("REPLILAB_ADMIN_USERNAME")
            or "admin"
        )
        target["local_url"] = f"http://127.0.0.1:{args.target_port}"
        repository_state = git_state()
        print(f"Avvio stack isolato {args.project_name}...", flush=True)
        compose, env = start_services(
            target,
            args.project_name,
            admin_username,
            admin_password,
            args.api_port,
            args.target_port,
        )
        print("Stack pronto; registro un utente sintetico nel bersaglio...", flush=True)
        user = seed_user(target, compose, env)
        api_base = args.api_base or f"http://127.0.0.1:{args.api_port}/api/v1"
        client = ApiClient(api_base)
        client.login(admin_username, admin_password)
        print("Accesso a Replilab riuscito; avvio discovery...", flush=True)
        report = collect_validation(client, target, user)
        report["project_name"] = args.project_name
        report["api_base"] = api_base
        report["repository"] = repository_state
        path = write_report(report, args.target)
        print_summary(report, path)
        operational = all(report["operational_checks"].values())
        quality = not report["threshold_failures"]
        return 0 if operational and (quality or not args.strict) else 1
    except (ValidationError, KeyError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"ERRORE validazione: {error}", file=sys.stderr)
        return 1
    finally:
        if compose is not None and env is not None and target is not None and not args.keep_stack:
            stop_stack(compose, env)


if __name__ == "__main__":
    sys.exit(main())

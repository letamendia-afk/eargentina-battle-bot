"""Renew the single bot workflow and recover it if no run is active."""
import json
import os
import sys
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def github_request(repository, token, path, method="GET", body=None):
    request = Request(
        f"https://api.github.com/repos/{repository}/actions/workflows/bot.yml{path}",
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "eargentina-workflow-lifecycle",
        },
    )
    with urlopen(request, timeout=15) as response:
        data = response.read()
        return json.loads(data) if data else None


def ensure_replacement(request, current_run_id=None):
    """Dispatch only if the workflow is enabled and has no other active run."""
    if request("")["state"] != "active":
        print("Workflow del bot deshabilitado; no se solicita un arranque.", flush=True)
        return False
    runs = request("/runs?" + urlencode({"branch": "main", "per_page": 100}))["workflow_runs"]
    if any(
        run["status"] != "completed" and str(run["id"]) != str(current_run_id)
        for run in runs
    ):
        print("Ya hay una ejecución activa o pendiente; no se crea otra.", flush=True)
        return True
    request("/dispatches", method="POST", body={"ref": "main"})
    print("GitHub aceptó la solicitud de reemplazo del bot.", flush=True)
    return True


def make_request(repository, token):
    def request(path, **kwargs):
        return github_request(repository, token, path, **kwargs)
    return request


if __name__ == "__main__":
    # Only the independent watchdog uses this entry point. It never receives
    # Telegram credentials and does not start a bot process directly.
    try:
        ensure_replacement(make_request(os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"]))
    except Exception as exc:
        print(f"Error verificando arranque: {type(exc).__name__}", flush=True)
        sys.exit(1)

"""Keep one bot process running inside the current GitHub Actions job."""
import os
import signal
import subprocess
import sys
import time


CONFIG_ERROR = 78


def supervise(command, retry_delays=(10, 30, 60), stable_after=300, *,
              renew=None, renew_after=5 * 60 * 60, renew_retry=60):
    stop_signal = None

    def stop(signum, _frame):
        nonlocal stop_signal
        stop_signal = signum

    next_renewal = time.monotonic() + renew_after if renew else None

    def check_renewal():
        nonlocal next_renewal
        if stop_signal is not None or next_renewal is None or time.monotonic() < next_renewal:
            return
        try:
            if renew():
                # Do not dispatch again. Keep serving until GitHub cancels
                # this job to start the replacement (same concurrency group).
                next_renewal = None
                return
        except Exception as exc:
            print(f"Error solicitando reemplazo: {type(exc).__name__}", flush=True)
        next_renewal = time.monotonic() + renew_retry

    signals = (signal.SIGINT, signal.SIGTERM)
    previous = {signum: signal.signal(signum, stop) for signum in signals}
    try:
        next_retry = 0
        while stop_signal is None:
            check_renewal()
            if stop_signal is not None:
                break
            started = time.monotonic()
            # Only this supervisor receives the runner's signal and forwards it.
            child = subprocess.Popen(command, start_new_session=True)
            while stop_signal is None:
                try:
                    exit_code = child.wait(timeout=0.25)
                    break
                except subprocess.TimeoutExpired:
                    check_renewal()
                    continue

            if stop_signal is not None:
                child.send_signal(stop_signal)
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
                return 0

            if exit_code == CONFIG_ERROR:
                return exit_code
            if time.monotonic() - started >= stable_after:
                next_retry = 0
            if next_retry >= len(retry_delays):
                print(f"El bot terminó (código {exit_code}); se agotaron los reintentos.", flush=True)
                return (128 - exit_code if exit_code < 0 else exit_code) or 1

            delay = retry_delays[next_retry]
            next_retry += 1
            print(
                f"El bot se detuvo (código {exit_code}). "
                f"Reinicio {next_retry}/{len(retry_delays)} en {delay} segundos.",
                flush=True,
            )
            deadline = time.monotonic() + delay
            while stop_signal is None:
                check_renewal()
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                time.sleep(min(remaining, 0.25))
        return 0
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)


if __name__ == "__main__":
    # The per-job token may dispatch Actions; never pass it to bot.py.
    token = os.environ.pop("GH_TOKEN", None)
    renew = None
    if token:
        from github_lifecycle import ensure_replacement, make_request
        request = make_request(os.environ["GITHUB_REPOSITORY"], token)
        run_id = os.environ["GITHUB_RUN_ID"]
        renew = lambda: ensure_replacement(request, current_run_id=run_id)
    sys.exit(supervise([sys.executable, "-u", "bot.py"], renew=renew))

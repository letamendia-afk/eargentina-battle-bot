"""Keep one bot process running inside the current GitHub Actions job."""
import signal
import subprocess
import sys
import time


CONFIG_ERROR = 78


def supervise(command, retry_delays=(10, 30, 60), stable_after=300):
    stop_signal = None

    def stop(signum, _frame):
        nonlocal stop_signal
        stop_signal = signum

    signals = (signal.SIGINT, signal.SIGTERM)
    previous = {signum: signal.signal(signum, stop) for signum in signals}
    try:
        next_retry = 0
        while stop_signal is None:
            started = time.monotonic()
            # Only this supervisor receives the runner's signal and forwards it.
            child = subprocess.Popen(command, start_new_session=True)
            while stop_signal is None:
                try:
                    exit_code = child.wait(timeout=0.25)
                    break
                except subprocess.TimeoutExpired:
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
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                time.sleep(min(remaining, 0.25))
        return 0
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)


if __name__ == "__main__":
    sys.exit(supervise([sys.executable, "-u", "bot.py"]))

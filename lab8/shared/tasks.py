import time

from prometheus_client import Counter, Histogram


TASKS_COMPLETED = Counter("app_tasks_completed_total", "Completed tasks", ["mode"])
TASK_DURATION = Histogram(
    "app_task_duration_seconds", "Task processing time", ["mode"],
    buckets=(0.1, 0.25, 0.5, 0.501, 0.505, 0.51, 0.55, 0.6, 1, 2, 5),
)
TASK_END_TO_END = Histogram(
    "app_task_end_to_end_seconds", "Time from task creation to completion", ["mode"],
    buckets=(
        0.25, 0.5, 0.505, 0.51, 0.55, 0.6, 1, 2, 5, 10, 30, 60, 120,
        300, 600, 1200, 2400, 4800, 9600,
    ),
)


def perform_task():
    time.sleep(0.5)


def run_task(mode, created_at):
    start = time.monotonic()
    perform_task()
    TASK_DURATION.labels(mode).observe(time.monotonic() - start)
    TASKS_COMPLETED.labels(mode).inc()
    if isinstance(created_at, (int, float)) and 0 < created_at <= time.time():
        TASK_END_TO_END.labels(mode).observe(time.time() - created_at)

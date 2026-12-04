import logging


def configure_logging() -> None:
    """Send our own `app.*` loggers to stderr at INFO.

    Uvicorn configures only its own loggers, so without this our INFO lines would be
    dropped (Python's fallback handler prints WARNING and above only).
    """
    app_logger = logging.getLogger("app")
    if app_logger.handlers:  # idempotent: create_app() runs once per test
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s [%(name)s] %(message)s"))
    app_logger.addHandler(handler)
    app_logger.setLevel(logging.INFO)
    # Don't also bubble up to the root logger: Celery puts its own handler there, which
    # would print every line twice.
    app_logger.propagate = False

import logging

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

try:
    from celery import Celery  # type: ignore
    from celery.signals import worker_process_init  # type: ignore

    celery_app = Celery(
        "hireiq",
        broker=settings.celery_broker_url,
        backend=settings.celery_result_backend,
        include=["app.workers.tasks"],
    )
    celery_app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        task_track_started=True,
        task_always_eager=settings.celery_task_always_eager,
        result_expires=3600,
    )

    @worker_process_init.connect
    def _preload_worker_models(**_kwargs) -> None:
        """
        Load Whisper and spaCy + VADER once per Celery worker process
        (never per HTTP request or per task invocation).
        """
        logger.info("Preloading AI models in Celery worker process...")
        try:
            from app.services.nlp_analyzer import load_nlp_models

            load_nlp_models()
        except Exception as exc:
            logger.warning("NLP preload warning: %s", type(exc).__name__)
        try:
            from app.services.transcriber import load_whisper_model

            load_whisper_model()
        except Exception as exc:
            logger.warning("Whisper preload deferred/unavailable: %s", type(exc).__name__)

except ImportError:  # pragma: no cover - local dev without celery installed
    celery_app = None  # type: ignore

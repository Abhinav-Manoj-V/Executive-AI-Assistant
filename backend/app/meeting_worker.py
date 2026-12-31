import argparse
import logging
import time
from functools import lru_cache

from celery import Celery
from sqlalchemy import create_engine

from app.integration_providers import Providers
from app.knowledge_service import KnowledgeProcessor, KnowledgeService
from app.meeting_processing import MeetingProcessor
from app.settings import Settings
from app.workflow_service import WorkflowProcessor

settings = Settings()
app = Celery("meetings", broker=settings.meeting_broker_url)
app.conf.update(
    task_default_queue=settings.meeting_queue,
    accept_content=["json"],
    task_serializer="json",
    task_ignore_result=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "process-meeting-uploads": {
            "task": "meetings.sweep",
            "schedule": 10.0,
            "options": {"expires": 10},
        },
        "process-workflows": {
            "task": "workflows.sweep",
            "schedule": 10.0,
            "options": {"expires": 10},
        },
        "index-knowledge": {
            "task": "knowledge.sweep",
            "schedule": 10.0,
            "options": {"expires": 10},
        },
    },
)


@lru_cache(maxsize=1)
def processor() -> MeetingProcessor:
    if settings.database_url is None:
        raise RuntimeError("Configure the meeting worker database.")
    return MeetingProcessor(
        create_engine(str(settings.database_url), pool_pre_ping=True, hide_parameters=True),
        settings,
    )


@app.task(name="meetings.sweep")
def sweep() -> int:
    return processor().pending()


@lru_cache(maxsize=1)
def knowledge_processor() -> KnowledgeProcessor:
    return KnowledgeProcessor(processor().engine, KnowledgeService(settings))


@app.task(name="knowledge.sweep")
def sweep_knowledge() -> None:
    knowledge_processor().pending()


@lru_cache(maxsize=1)
def workflow_processor() -> WorkflowProcessor:
    return WorkflowProcessor(processor().engine, knowledge_processor().service, Providers(settings))


@app.task(name="workflows.sweep")
def sweep_workflows() -> None:
    workflow_processor().pending()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Process the local PostgreSQL meeting, knowledge and workflow queues."
    )
    parser.add_argument("--once", action="store_true", help="Process one batch and exit.")
    args = parser.parse_args()
    if args.once:
        sweep()
        sweep_knowledge()
        sweep_workflows()
        return
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            sweep()
            sweep_knowledge()
            sweep_workflows()
        except Exception as exc:
            logging.warning("Local job queues temporarily unavailable (%s)", type(exc).__name__)
        time.sleep(3)


if __name__ == "__main__":
    main()

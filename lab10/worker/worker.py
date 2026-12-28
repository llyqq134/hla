import json
import logging
import os

import pika

from prometheus_client import start_http_server
from shared.tasks import run_task


TASK_QUEUE = "tasks"


def handle_task(channel, method, properties, body):
    try:
        message = json.loads(body)
        task_id = message["task_id"]
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("Invalid task_id")
    except (ValueError, KeyError, TypeError):
        logging.warning("Rejected invalid task message")
        channel.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
        return

    try:
        run_task("async", message.get("created_at"))
    except Exception:
        logging.exception("Task %s failed", task_id)
        channel.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
        return

    channel.basic_ack(delivery_tag=method.delivery_tag)
    logging.info("Completed task %s", task_id)


def main():
    logging.basicConfig(level=logging.INFO)
    start_http_server(8001)
    parameters = pika.ConnectionParameters(
        host=os.environ.get("RABBITMQ_HOST", "rabbitmq-service"),
        credentials=pika.PlainCredentials(
            os.environ["RABBITMQ_USER"],
            os.environ["RABBITMQ_PASSWORD"],
        ),
        connection_attempts=5,
        retry_delay=3,
    )
    with pika.BlockingConnection(parameters) as connection:
        channel = connection.channel()
        channel.queue_declare(queue=TASK_QUEUE, durable=True)
        channel.basic_qos(prefetch_count=1)
        channel.basic_consume(
            queue=TASK_QUEUE, on_message_callback=handle_task, auto_ack=False
        )
        logging.info("Listening on queue %s", TASK_QUEUE)
        channel.start_consuming()


if __name__ == "__main__":
    main()

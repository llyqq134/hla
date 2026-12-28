#!/usr/bin/env bash
set -e

kubectl exec deployment/redis -- redis-cli FLUSHDB
kubectl exec deployment/rabbitmq -- rabbitmqctl purge_queue tasks

kubectl exec deployment/redis -- redis-cli DBSIZE
kubectl exec deployment/rabbitmq -- rabbitmqctl list_queues name messages_ready messages_unacknowledged

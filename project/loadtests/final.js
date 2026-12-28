import http from 'k6/http';
import exec from 'k6/execution';
import { check } from 'k6';
import { Counter, Rate, Trend } from 'k6/metrics';

const base = (__ENV.TARGET_URL || 'http://localhost:8080').replace(/\/+$/, '');
const rate = Number(__ENV.RATE || 10);
if (!Number.isInteger(rate) || rate < 1) {
  throw new Error('RATE must be a positive integer');
}

const readDuration = new Trend('read_duration_ms', true);
const goodput = new Counter('read_goodput');
const accepted = new Counter('tasks_accepted');
const errors = new Rate('unexpected_error_rate');
const rejects = new Rate('reject_rate');
const rejected429 = new Counter('rejected_429');
const rejected503 = new Counter('rejected_503');

export const options = {
  noConnectionReuse: true,
  scenarios: {
    mixed: {
      executor: 'constant-arrival-rate',
      rate,
      timeUnit: '1s',
      duration: __ENV.DURATION || '60s',
      preAllocatedVUs: Math.max(50, rate),
      maxVUs: Math.max(1000, rate),
      gracefulStop: '65s',
    },
  },
  summaryTrendStats: ['avg', 'p(95)', 'p(99)', 'max'],
  thresholds: {
    read_duration_ms: ['p(95)<=500'],
    read_goodput: ['count>0'],
    unexpected_error_rate: ['rate<0.01'],
  },
};

const expected200 = http.expectedStatuses(200);
const expected202 = http.expectedStatuses(202);

export default function () {
  const i = exec.scenario.iterationInTest;
  const slot = (i * 67) % 100;
  const block = Math.floor(i / 100);
  let name, path, validBody;
  const asyncTask = slot >= 85;

  if (slot < 60) {
    const item = 1 + (block * 60 + slot) % 100;
    name = 'GET /data/:item_id';
    path = `/data/${item}?cache=on`;
    validBody = b => String(b.id) === String(item) && b.mode === 'on' && b.value != null;
  } else if (!asyncTask) {
    const customer = 1 + (block * 25 + slot - 60) % 10000;
    name = 'GET /orders';
    path = `/orders?customer_id=${customer}`;
    validBody = b => Array.isArray(b.orders) && b.orders.length > 0 &&
      b.orders.every(order => order && order.customer_id === customer);
  } else {
    name = 'POST /task/async';
    path = '/task/async';
    validBody = b => b.status === 'accepted' && typeof b.task_id === 'string' && b.task_id.length > 0;
  }

  const params = {
    tags: { name },
    redirects: 0,
    timeout: '60s',
    responseCallback: asyncTask ? expected202 : expected200,
  };

  const res = asyncTask ? http.post(base + path, null, params) : http.get(base + path, params);
  let body = null;
  if (res.body) {
    try {
      body = res.json();
    } catch {
    }
  }

  const ok = res.status === (asyncTask ? 202 : 200) && body !== null && validBody(body);
  const limited = res.status === 429;
  const busy = res.status === 503 && body?.error === 'Service unavailable';
  const rejected = limited || busy;

  check(res, { [name]: () => ok });
  rejected429.add(limited ? 1 : 0);
  rejected503.add(busy ? 1 : 0);
  rejects.add(rejected);
  errors.add(!ok && !rejected);
  goodput.add(ok && !asyncTask ? 1 : 0);
  accepted.add(ok && asyncTask ? 1 : 0);

  if (ok && !asyncTask) readDuration.add(res.timings.duration);
}

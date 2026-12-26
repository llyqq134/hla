import http from 'k6/http';
import { Counter, Rate, Trend } from 'k6/metrics';

const baseUrl = __ENV.TARGET_URL || 'http://localhost:8080';
const rate = Number(__ENV.RATE || 20);
if (!Number.isInteger(rate) || rate < 1) {
  throw new Error('RATE must be a positive integer');
}

const goodput = new Counter('goodput');
const duration200 = new Trend('http_duration_200', true);
const rejected = new Rate('reject_rate');
const count429 = new Counter('http_429');
const count503 = new Counter('http_503');
const otherErrors = new Rate('other_error_rate');

export const options = {
  discardResponseBodies: true,
  scenarios: {
    overload: {
      executor: 'constant-arrival-rate',
      rate,
      timeUnit: '1s',
      duration: __ENV.DURATION || '60s',
      preAllocatedVUs: Math.max(50, rate),
      maxVUs: 1000,
      gracefulStop: '65s',
    },
  },
  summaryTrendStats: ['p(95)', 'p(99)'],
};

export default function () {
  const response = http.post(`${baseUrl}/task/sync`, null, {
    redirects: 0,
    timeout: '60s',
  });
  const status = response.status;
  const isRejected = status === 429 || status === 503;
  goodput.add(status === 200 ? 1 : 0);
  if (status === 200) duration200.add(response.timings.duration);
  count429.add(status === 429 ? 1 : 0);
  count503.add(status === 503 ? 1 : 0);
  rejected.add(isRejected);
  otherErrors.add(status !== 200 && !isRejected);
}

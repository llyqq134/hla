import http from 'k6/http';
import { check } from 'k6';

const baseUrl = (__ENV.TARGET_URL || 'http://localhost:8080').replace(/\/+$/, '');
const rate = Number(__ENV.RATE || 10);
const method = __ENV.METHOD || 'compute';
const size = Number(__ENV.SIZE || 1000);
const delay = Number(__ENV.DELAY || 1);

if (!Number.isInteger(rate) || rate < 1) {
  throw new Error('RATE must be a positive integer');
}
if (method !== 'compute' && method !== 'io') {
  throw new Error('METHOD must be compute or io');
}
if (method === 'compute' && (!Number.isInteger(size) || size < 1 || size > 10000)) {
  throw new Error('SIZE must be an integer between 1 and 10000');
}
if (method === 'io' && (!Number.isFinite(delay) || delay < 0 || delay > 10)) {
  throw new Error('DELAY must be between 0 and 10 seconds');
}

const query = method === 'compute' ? `size=${size}` : `delay=${delay}`;
const url = `${baseUrl}/${method}?${query}`;
http.setResponseCallback(http.expectedStatuses(200));

export const options = {
  discardResponseBodies: true,
  scenarios: {
    [method]: {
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
  const response = http.get(url, { redirects: 0, timeout: '60s' });
  check(response, { 'HTTP 200': (r) => r.status === 200 });
}

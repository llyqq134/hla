import http from 'k6/http';
import { check } from 'k6';

const BASE_URL = __ENV.TARGET_URL || 'http://localhost:8080';
const CACHE = __ENV.CACHE || 'on';
const ITEM_COUNT = Number(__ENV.ITEM_COUNT || 100);

export const options = {
  scenarios: {
    scaling: {
      executor: 'constant-arrival-rate',
      rate: Number(__ENV.RATE || 10),
      timeUnit: '1s',
      duration: '180s',
      preAllocatedVUs: 50,
      maxVUs: 1000,
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<500'],
    dropped_iterations: ['count==0'],
  },
  summaryTrendStats: ['avg', 'p(50)', 'p(95)', 'p(99)'],
};

export default function () {
  const itemId = Math.floor(Math.random() * ITEM_COUNT);
  const url = `${BASE_URL}/data/${itemId}?cache=${CACHE}`;
  const response = http.get(url);

  check(response, {
    'status is 200': (r) => r.status === 200,
  });
}

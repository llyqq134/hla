import http from 'k6/http';
import { check } from 'k6';

const BASE_URL = __ENV.TARGET_URL || 'http://localhost:8080';
const CUSTOMER_COUNT = 10000; 

http.setResponseCallback(http.expectedStatuses(200));

export const options = {
  scenarios: {
    orders: {
      executor: 'constant-arrival-rate',
      rate: Number(__ENV.RATE || 20),
      timeUnit: '1s',
      duration: __ENV.DURATION || '120s',
      preAllocatedVUs: 50,
      maxVUs: 1000,
    },
  },
  summaryTrendStats: ['p(95)', 'p(99)'],
};

export default function () {
  const customerId = 1 + Math.floor(Math.random() * CUSTOMER_COUNT);
  const response = http.get(`${BASE_URL}/orders?customer_id=${customerId}`, {
    tags: { name: 'GET /orders' },
  });

  check(response, {
    'orders status is 200': (r) => r.status === 200,
  });
}

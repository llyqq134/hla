import http from 'k6/http';
import { check } from 'k6';
import { Counter, Rate } from 'k6/metrics';

const baseUrl = (__ENV.TARGET_URL || 'http://localhost:8080').replace(/\/+$/, '');
const rate = Number(__ENV.RATE || 20);
if (!Number.isInteger(rate) || rate < 1) {
  throw new Error('RATE must be a positive integer');
}

const primary = new Counter('primary_responses');
const fallback = new Counter('fallback_responses');
const fallbackRate = new Rate('fallback_rate');
const invalid = new Counter('invalid_responses');
http.setResponseCallback(http.expectedStatuses(200));

export const options = {
  scenarios: {
    recommendations: {
      executor: 'constant-arrival-rate',
      rate,
      timeUnit: '1s',
      duration: __ENV.DURATION || '60s',
      preAllocatedVUs: Math.max(100, rate * 2),
      maxVUs: 1000,
      gracefulStop: '65s',
    },
  },
  summaryTrendStats: ['p(95)', 'p(99)'],
};

export default function () {
  const response = http.get(`${baseUrl}/recommendations`, {
    redirects: 0,
    timeout: '60s',
  });
  let body = null;
  if (response.status === 200) {
    try {
      body = response.json();
    } catch {
    }
  }
  const valid = body !== null && Array.isArray(body.recommendations)
    && typeof body.fallback === 'boolean';
  check(response, { 'HTTP 200 with recommendations and fallback flag': () => valid });
  primary.add(valid && !body.fallback ? 1 : 0);
  fallback.add(valid && body.fallback ? 1 : 0);
  invalid.add(response.status === 200 && !valid ? 1 : 0);
  fallbackRate.add(valid && body.fallback);
}

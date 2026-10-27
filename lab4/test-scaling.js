import http from 'k6/http';
import { check } from 'k6';

const URL = __ENV.TARGET_URL || 'http://192.168.49.2:31485/compute'

export const options = {
  scenarios: {
    scaling: {
      executor: 'constant-arrival-rate',
      rate: Number(__ENV.RATE || 10),
      timeUnit: '1s',
      duration: '60s',
      preAllocatedVUs: 50,
      maxVUs: 1000,
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<500'],
  },
};

export default function () {
  const response = http.get(URL);

  check(response, {
    'status is 200': (r) => r.status === 200,
  });
}

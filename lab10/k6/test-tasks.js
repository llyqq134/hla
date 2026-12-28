import http from 'k6/http';
import { check } from 'k6';
import { Counter } from 'k6/metrics';

const BASE_URL = __ENV.TARGET_URL || 'http://localhost:8080';
const MODE = __ENV.MODE || 'sync';
const RATE = Number(__ENV.RATE || 10);
const tasksAccepted = new Counter('tasks_accepted');

if (MODE !== 'sync' && MODE !== 'async') {
  throw new Error('MODE must be sync or async');
}
if (!Number.isInteger(RATE) || RATE < 1) {
  throw new Error('RATE must be a positive integer');
}

const expectedCode = MODE === 'sync' ? 200 : 202;
const expectedStatus = MODE === 'sync' ? 'completed' : 'accepted';
http.setResponseCallback(http.expectedStatuses(expectedCode));

export const options = {
  scenarios: {
    tasks: {
      executor: 'constant-arrival-rate',
      rate: RATE,
      timeUnit: '1s',
      duration: __ENV.DURATION || '120s',
      preAllocatedVUs: 50,
      maxVUs: 1000,
      gracefulStop: '65s',
    },
  },
  summaryTrendStats: ['p(95)', 'p(99)'],
};

export default function () {
  const response = http.post(`${BASE_URL}/task/${MODE}`, null, {
    tags: { mode: MODE },
    redirects: 0,
  });

  if (MODE === 'async') {
    tasksAccepted.add(response.status === 202 ? 1 : 0);
  }

  check(response, {
    [`HTTP ${expectedCode}`]: (r) => r.status === expectedCode,
    [`task ${expectedStatus} with ID`]: (r) => {
      if (r.status !== expectedCode) return false;
      try {
        const task = r.json();
        return task.status === expectedStatus &&
          typeof task.task_id === 'string' && task.task_id.length > 0;
      } catch {
        return false;
      }
    },
  });
}

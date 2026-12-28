import mixedRequest, { options as baseOptions } from './final.js';

function phase(startTime, duration, rate) {
  return {
    ...baseOptions.scenarios.mixed,
    startTime,
    duration,
    rate,
    preAllocatedVUs: Math.max(50, rate),
  };
}

const scenarios = {
  baseline: phase('0s', '30s', 20),
  spike: phase('30s', '15s', 100),
  recovery: phase('45s', '30s', 20),
};

const thresholds = { ...baseOptions.thresholds };
for (const name of Object.keys(scenarios)) {
  thresholds[`read_duration_ms{scenario:${name}}`] = ['p(95)<=500'];
  thresholds[`unexpected_error_rate{scenario:${name}}`] = ['rate<0.01'];
  thresholds[`read_goodput{scenario:${name}}`] = ['count>0'];
}

export const options = { ...baseOptions, scenarios, thresholds };
export default mixedRequest;

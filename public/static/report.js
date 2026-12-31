// Explains a failed sample run from its evidence. These are fixed rules, not an AI model.

export function explain(evidence) {
  if (evidence.kind === 'total' && evidence.sum === evidence.price && evidence.count > 1) {
    return {
      severity: 'Critical',
      wrong: `The shopper ordered ${evidence.count} but the checkout charges for 1.`,
      cause: `The total shown is exactly the price of one item, so the quantity is most likely left out when the order is added up.`,
      fix: 'Multiply each price by its quantity in the order total, then test with quantities of 1, 2 and 9.',
    };
  }
  if (evidence.kind === 'heading' && evidence.actual.includes('Page not found')) {
    return {
      severity: 'High',
      wrong: `The “${evidence.linkName}” link leads to a page that doesn’t exist.`,
      cause: `The link goes to ${evidence.page}, and the store has no page there. The address in the link is most likely wrong.`,
      fix: 'Correct the link’s address, or add a redirect from the old one.',
    };
  }
  return {
    severity: 'Medium',
    wrong: `“${evidence.step}” didn’t work.`,
    cause: 'The evidence doesn’t show the cause.',
    fix: 'Open the page at this step and repeat it by hand.',
  };
}

// The same shape that sentry/init_sentry.py sends for a live run.
export function sentryEvent({ url, scenario, evidence, analysis }) {
  return {
    level: 'error',
    message: `QA test failed: ${evidence.actual}`,
    tags: { source: 'ai-qa-engineer', status: 'completed' },
    contexts: {
      qa_test: { url, scenario, step: evidence.step, expected: evidence.expected, actual: evidence.actual, run_id: null, analysis },
    },
  };
}

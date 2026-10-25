import { analytics } from '@heycatch/sdk';

// HeyCatch analytics, set up per https://heycatch.ai/agents.md (2026-10-25). Runs beside Amplitude
// (analytics.js). Autocapture covers pageviews and clicks, so nothing here tracks UI events by hand.
// Every page loads the bundle in <head>: rebuild with `npm run build:heycatch`, then bump
// heycatch.bundled.js?v= on every page.
analytics.init({
  projectKey: 'hck_pk_KaqVUd5cmpVHLuDXDdYviKqYP9EmebQY',
  install: {
    framework: 'web',
    agent: 'claude-code',
  },
  // Each navigation is a full page load, so a batch held for a few seconds would be lost.
  requestBatching: false,
});

# Technical Concerns mapped Contextually

## Dependency on Mock Simulations
Every route across 35 independent dashboard pages relies upon standard internal Promise delays to simulate network activity. While structurally sound and proving the UI geometries correctly...
- **Concern:** We need to replace `lib/mock-data/*` immediately with an Axios-intercepted logic hook hitting `POST /auth/x` and `GET /api/v1/x`.
- **Limitation:** Implementing this properly forces a complete migration of token caching mechanics into something like Zustand or Redux to capture the single-source-of-truth Auth Token defined by `.pdf` integrations.

## Shadcn Complexities
The raw weight of injecting entire Shadcn primitive components limits long-term maintainability if the core Radix UI changes syntax. Current setup favors speed over component decoupling.

## Local Storage Warnings
Integration PDF strictly forbids `localStorage`. All memory parsing MUST reside securely in HttpOnly structures or functional React state boundaries. The forthcoming implementation of Authentication must heed this.

# Testing Capabilities

## Unit Tests
No explicit unit-testing suite (Jest, Vitest) has been structured onto the project yet. Basic logic tests are pending.

## E2E / Integration Checks
The development server ensures hot-reloading boundaries function perfectly. 
Hydration mismatch checking is strictly obeyed (we recently decoupled a Radix Dropdown triggering internal Next Server logic collisions).

## Future Directives
- Eventually implement `Playwright` to simulate massive login iterations and Role mapping based on the Supabase/FastAPI documentation limits context.

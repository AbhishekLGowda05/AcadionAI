# System Architecture

## Routing Paradigm
The application employs Next.js **App Router** (`src/app/`). 
All pages are designed primarily as Server Components mapping to nested routes. 

## Suspense & Loading Boundaries
Instead of triggering blanket loading spinners, every major module (e.g. `/academics/`, `/hr/`, `/finance/`) features a local `loading.tsx` component.
These `loading.tsx` components contain specialized `shadcn` skeleton geometries that intercept network requests gracefully and return instantaneous perceived performance.

## Component Boundaries
1. **Server Components (Default):** Responsible for fetching data from the internal mock mechanisms and injecting standard UI templates.
2. **Client Components (`'use client';`):** Isolated strictly to interactive leaves of the tree (e.g., `AppSidebar` toggles, `Dialog` prompts, and `Recharts` data rendering).

## Data Isolation 
All domain logic is heavily abstracted:
- Core UI structures live in `src/components/ui/`.
- Domain data fetching strategies live in `src/lib/mock-data/[domain].ts`.
- Sub-layouts govern navigation wrappers extending beyond the `Header`.

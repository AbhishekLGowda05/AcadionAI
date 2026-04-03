# Tech Stack

## Core Technologies
- **Framework:** Next.js 16 (React 19) utilizing the App Router architecture.
- **Language:** TypeScript for strict typing of network simulations, UI props, and data modeling.
- **Styling:** Tailwind CSS v4 featuring native CSS `--primary` Oklch color integrations, heavily customized via `src/app/globals.css`.
- **UI Architecture:** `shadcn/ui` components built upon Radix UI primitives. Fully mapped to custom dark/light modes.
- **Visualizations:** `recharts` for embedded analytical charting graphs, exclusively wrapped in Client Components inside the Server environments.

## State & Data
- **State Management:** Currently relying heavily on local React hooks (`useState`, `useEffect`) layered behind asynchronous Server Components that fetch from a Mock Data simulation envelope (`lib/mock-data/`).
- **Data Fetching:** Native fetch API wrapped in `Promise` delays simulating backend performance characteristics.

## Tooling
- **Package Manager:** `pnpm`
- **Build Tool:** Turbopack (Next.js default)
- **Formatting:** Prettier / ESLint (Standard Next.js preset).

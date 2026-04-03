# Directory Structure

```
d:\acoaco\AcadionAI\frontend\web-app\
├── src/
│   ├── app/                    # Next.js App Router core
│   │   ├── (auth)/             # [Pending] Auth loop structure
│   │   ├── dashboard/          # Global entry dashboard logic
│   │   ├── academics/          # 14 distinct academic tracker pages
│   │   ├── finance/            # 11 complex ledger tracking arrays
│   │   ├── hr/                 # 5 staff management tables
│   │   ├── media/              # 2 gallery & product viewers
│   │   ├── events/             # Shared announcement logic
│   │   ├── globals.css         # Global design tokens and Oklch theme
│   │   └── layout.tsx          # Root HTML skeleton + Sidebar hook
│   ├── components/
│   │   ├── layout/             # Global Header component
│   │   └── ui/                 # Massive Shadcn internal tree (Cards, Buttons, Tables)
│   ├── lib/
│   │   ├── utils.ts            # Tailwind generic merge wrappers
│   │   └── mock-data/          # Network simulations for isolated domains
│   │       ├── academics.ts
│   │       ├── communication.ts
│   │       ├── dashboard.ts
│   │       ├── finance.ts
│   │       ├── hr.ts
│   │       └── media.ts
```

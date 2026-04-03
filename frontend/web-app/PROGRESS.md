# AcadionAI Frontend Progress

## Product UI Baseline (Complete)
- ✅ Full route scaffold across dashboard, academics, HR, finance, media, announcements, and messages.
- ✅ Shared layout primitives (sidebar, header, cards, table patterns, route groups) implemented.
- ✅ Theme foundation and responsive shell behavior stabilized for App Router.


## Authentication and Session Layer (Complete)
- ✅ Centralized API client and typed auth contracts in `src/lib/api/*`.
- ✅ Redux auth store with memory access token + refresh token rotation handling in `src/store/*`.
- ✅ Axios interceptors: bearer attachment, 401 refresh queue, retry flow.
- ✅ Middleware route gate with redirect handling.
- ✅ Login + forgot-password flow wired to backend contract.
- ✅ Header profile/logout actions implemented and visible.
- ✅ Profile page connected to authenticated Redux user state.
- ✅ Sonner toast system integrated globally (bottom-right, 3s auto-dismiss).
- ✅ Migrated to strict Cookie-based architecture for tokens & persistent sessions preventing hydration issues.
- ✅ Refactored `AuthBootstrap` mapping auto `/auth/me` to refresh logic keeping sidebar/header roles perfectly aligned.

## Core Domain Modules (In Progress)
- ✅ **Schools Management** (`/schools`): Complete API hooks, Shadcn Table mapping, fallback simulations, and Role-protect creation dialogs.
- ✅ **Academics / Subjects** (`/academics/subjects`): Active Curriculum blueprint view with code/category schemas.
- ✅ **Academics / Attendance** (`/academics/attendance`): Dual Role-Based Rendering (RBR). Interactive Teacher gradebook mapping mutations alongside passive Student History logs.
- ✅ **Academics / Marks** (`/academics/marks`): Dual Role-Based Rendering (RBR). Teacher input grid bindings + highly graphical read-only "Report Cards" featuring progress bars for students.
- ✅ **AI Timetable Generator** (`/ai-timetable`): Dual-pane Engine visualizer. Natural Language Prompt parameter inputs rendering dynamically mapped 5-day / 8-period grids instantly.
- ✅ **Finance** (`/finance/*`): Invoices and Discounts grid. Role-protected structures enabling simulated payments and discount policy scaffolding mapping to real APIs.
- ✅ **HR Management** (`/teachers` & `/students`): Full institution directory logic for Staff and Pupils. Connects status life-cycles (Active/On-Leave/Graduated) dynamically to `/v1/hr/*` endpoints.

## Next Critical Milestones
- ⏳ Replace remaining mock data modules (Media) with real backend integrations per domain.
- ⏳ Add Request state patterns (loading/error/empty) to remaining un-implemented dashboard nodes.

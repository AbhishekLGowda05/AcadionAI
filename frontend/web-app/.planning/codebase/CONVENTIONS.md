# Design & Code Conventions

## Theming
- Avoid raw generic hex colors (`text-red-500`, `bg-blue-500`); heavily rely upon mapped layout configurations (`bg-primary`, `text-destructive`).
- Utilize the `Oklch` specific mapping established in `globals.css` ensuring colors scale properly across Light/Dark modes perfectly.
- Stick strictly to geometric radii: `--radius: 1rem` logic forces a soft, modern curvature across all standard geometry (Cards, buttons, grids).

## Suspense Modeling
- Never block a native thread awaiting external servers. Always default the containing `.tsx` block as an `async` function. 
- Map `await someMockFetch()` directly into the functional Component tree. Local `.app/[domain]/loading.tsx` schemas intercept latency globally simulating the best UX.

## React Code Layout
- Components should favor pure functional mapping. Avoid sprawling effect hooks (`useEffect`) unless required strictly for chart mounting loops or heavy DOM listeners. 
- All standard views return semantic grids: `<div className="flex flex-col gap-6 w-full">` wrapper containing standard Shadcn `<Table>` or `<Card>` mapped matrices.

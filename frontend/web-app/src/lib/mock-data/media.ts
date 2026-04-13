const DELAY_MS = 600;

function simulateNetwork<T>(data: T): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(data), DELAY_MS));
}

// ----------------------------------------------------------------------
// ALBUMS
// ----------------------------------------------------------------------
export type Album = { id: string; title: string; eventDate: string; imageCount: number; coverUrl?: string };

const ALBUMS: Album[] = [
  { id: "ALB-01", title: "Annual Sports Meet 2026", eventDate: "2026-11-20", imageCount: 145 },
  { id: "ALB-02", title: "Science Fair Project Expos", eventDate: "2026-09-15", imageCount: 84 },
  { id: "ALB-03", title: "Graduation Ceremony Class of '25", eventDate: "2025-06-10", imageCount: 230 },
  { id: "ALB-04", title: "Campus Development Phase 2", eventDate: "2026-02-01", imageCount: 42 },
];

export const getAlbums = () => simulateNetwork(ALBUMS);

// ----------------------------------------------------------------------
// PRODUCTS (STORE)
// ----------------------------------------------------------------------
export type Product = { id: string; name: string; category: "Uniform" | "Stationery" | "Accessories" | "Textbook"; price: number; stock: number };

const PRODUCTS: Product[] = [
  { id: "PRD-U01", name: "Winter Jacket (Navy Blue) - Size M", category: "Uniform", price: 45.00, stock: 120 },
  { id: "PRD-U02", name: "Sports T-Shirt (House Colors)", category: "Uniform", price: 15.00, stock: 450 },
  { id: "PRD-S01", name: "Scientific Calculator FX-991EX", category: "Stationery", price: 25.50, stock: 32 },
  { id: "PRD-T01", name: "Physics Volume 2 - HC Verma", category: "Textbook", price: 12.00, stock: 5 },
  { id: "PRD-A01", name: "School Crest Backpack", category: "Accessories", price: 30.00, stock: 64 },
];

export const getProducts = () => simulateNetwork(PRODUCTS);

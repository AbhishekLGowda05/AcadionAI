const DELAY_MS = 600;

function simulateNetwork<T>(data: T): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(data), DELAY_MS));
}

// ----------------------------------------------------------------------
// LEDGER (INVOICES, PAYMENTS, VOUCHERS)
// ----------------------------------------------------------------------
export type LedgerEntry = { id: string; reference: string; date: string; amount: number; target: string; status: "Paid" | "Pending" | "Overdue" | "Cancelled" };

const INVOICES: LedgerEntry[] = [
  { id: "INV-26-001", reference: "Term 1 Tuition", date: "2026-09-01", amount: 4500.00, target: "Aarav Sharma", status: "Paid" },
  { id: "INV-26-002", reference: "Term 1 Tuition", date: "2026-09-01", amount: 4500.00, target: "Priya Patel", status: "Paid" },
  { id: "INV-26-003", reference: "Term 1 Hostel", date: "2026-09-05", amount: 1200.00, target: "Rahul Verma", status: "Pending" },
  { id: "INV-26-004", reference: "Term 1 Tuition", date: "2026-09-01", amount: 4500.00, target: "Sneha Iyer", status: "Overdue" },
];

export const getInvoices = () => simulateNetwork(INVOICES);

const PAYMENTS: LedgerEntry[] = [
  { id: "PAY-26-441", reference: "INV-26-001", date: "2026-09-02", amount: 4500.00, target: "Aarav Sharma", status: "Paid" },
  { id: "PAY-26-442", reference: "INV-26-002", date: "2026-09-04", amount: 4500.00, target: "Priya Patel", status: "Paid" },
  { id: "PAY-26-443", reference: "Late Fee - Library", date: "2026-09-15", amount: 50.00, target: "Kabir Singh", status: "Paid" },
];

export const getPayments = () => simulateNetwork(PAYMENTS);

const VOUCHERS: LedgerEntry[] = [
  { id: "VOU-26-A1", reference: "Lab Equipment", date: "2026-10-01", amount: 15400.00, target: "Acme Scientific Inc.", status: "Pending" },
  { id: "VOU-26-A2", reference: "Stationery Supplies", date: "2026-10-05", amount: 3200.00, target: "OfficePro", status: "Paid" },
  { id: "VOU-26-A3", reference: "Transport Maintenance", date: "2026-10-12", amount: 8500.00, target: "AutoCare Services", status: "Paid" },
];

export const getVouchers = () => simulateNetwork(VOUCHERS);


// ----------------------------------------------------------------------
// CONFIGURATION (FEE COMPONENTS, TEMPLATES, ASSIGNMENTS)
// ----------------------------------------------------------------------
export type FeeComponent = { id: string; name: string; type: "Academic" | "Transport" | "Hostel" | "Misc"; defaultAmount: number; isMandatory: boolean };

const COMPONENTS: FeeComponent[] = [
  { id: "FC-01", name: "Tuition Fee", type: "Academic", defaultAmount: 4000, isMandatory: true },
  { id: "FC-02", name: "Lab Fee", type: "Academic", defaultAmount: 500, isMandatory: true },
  { id: "FC-03", name: "Library Fee", type: "Academic", defaultAmount: 200, isMandatory: true },
  { id: "FC-04", name: "Transport (Route A)", type: "Transport", defaultAmount: 1500, isMandatory: false },
  { id: "FC-05", name: "Hostel (Shared)", type: "Hostel", defaultAmount: 3000, isMandatory: false },
];

export const getFeeComponents = () => simulateNetwork(COMPONENTS);

export type FeeTemplate = { id: string; name: string; frequency: string; totalAmount: number; includedComponents: string[] };

const TEMPLATES: FeeTemplate[] = [
  { id: "FT-10", name: "Grade 10 Annual (No Transport)", frequency: "Annual", totalAmount: 4700, includedComponents: ["Tuition Fee", "Lab Fee", "Library"] },
  { id: "FT-11", name: "Grade 11 Science", frequency: "Term-wise", totalAmount: 5200, includedComponents: ["Tuition Fee", "Lab Fee", "Library"] },
  { id: "FT-12", name: "Grade 12 Commerce", frequency: "Term-wise", totalAmount: 4500, includedComponents: ["Tuition Fee", "Library"] }
];

export const getFeeTemplates = () => simulateNetwork(TEMPLATES);

export type Assignment = { id: string; targetGroup: string; template: string; validTerm: string; totalAssigned: number };

const ASSIGNMENTS: Assignment[] = [
  { id: "ASG-01", targetGroup: "Grade 10 - All Sections", template: "Grade 10 Annual", validTerm: "Fall 2026", totalAssigned: 120 },
  { id: "ASG-02", targetGroup: "Grade 11 - Science", template: "Grade 11 Science", validTerm: "Fall 2026", totalAssigned: 45 },
];

export const getClassAssignments = () => simulateNetwork(ASSIGNMENTS);

// ----------------------------------------------------------------------
// EXCEPTIONS (DISCOUNTS, REFUNDS, OVERRIDES)
// ----------------------------------------------------------------------
export type ExceptionRecord = { id: string; student: string; templateRule: string; impactedAmount: number; reason: string; status: "Active" | "Processed" | "Rejected" | "Pending" };

const DISCOUNTS: ExceptionRecord[] = [
  { id: "DIS-01", student: "Aarav Sharma", templateRule: "Merit Scholarship", impactedAmount: -1000, reason: "Rank 1 Holder", status: "Active" },
  { id: "DIS-02", student: "Priya Patel", templateRule: "Sibling Discount", impactedAmount: -500, reason: "Brother in Grade 8", status: "Active" },
];

export const getDiscounts = () => simulateNetwork(DISCOUNTS);

const ORERRIDES: ExceptionRecord[] = [
  { id: "OVR-01", student: "Sneha Iyer", templateRule: "Hostel Fee", impactedAmount: 0, reason: "Opted out late", status: "Processed" },
];

export const getStudentOverrides = () => simulateNetwork(ORERRIDES);

const REFUNDS: ExceptionRecord[] = [
  { id: "REF-01", student: "Kabir Singh", templateRule: "Library Caution Deposit", impactedAmount: 500, reason: "Graduation clear", status: "Pending" },
];

export const getRefunds = () => simulateNetwork(REFUNDS);

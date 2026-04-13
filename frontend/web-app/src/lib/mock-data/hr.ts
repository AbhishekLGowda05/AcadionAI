// Mock data configurations for HR Module simulating network latency

const DELAY_MS = 600;

function simulateNetwork<T>(data: T): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(data), DELAY_MS));
}

// ----------------------------------------------------------------------
// STAFF & DEPARTMENTS
// ----------------------------------------------------------------------
export type Staff = { id: string; name: string; department: string; role: string; email: string; joinDate: string; status: "Active" | "On Leave" | "Exited" };

const STAFF_DATA: Staff[] = [
  { id: "EMP-001", name: "Dr. Arvind Patel", department: "Academics", role: "HOD - Science", email: "apatel@acadion.ai", joinDate: "2020-05-12", status: "Active" },
  { id: "EMP-002", name: "Sarah Smith", department: "Administration", role: "Principal", email: "ssmith@acadion.ai", joinDate: "2018-08-01", status: "Active" },
  { id: "EMP-003", name: "Michael Johnson", department: "IT Support", role: "SysAdmin", email: "mjohnson@acadion.ai", joinDate: "2023-01-15", status: "On Leave" },
  { id: "EMP-004", name: "Emily Davis", department: "Finance", role: "Bursar", email: "edavis@acadion.ai", joinDate: "2021-11-20", status: "Active" },
  { id: "EMP-005", name: "Prof. Richard Lee", department: "Academics", role: "Teacher", email: "rlee@acadion.ai", joinDate: "2022-03-10", status: "Active" },
  { id: "EMP-006", name: "John Clark", department: "Transport", role: "Fleet Manager", email: "jclark@acadion.ai", joinDate: "2019-09-05", status: "Active" },
];

export const getStaff = () => simulateNetwork(STAFF_DATA);

export type Department = { id: string; name: string; headName: string; employeeCount: number; budgetCode: string };

const DEPARTMENTS: Department[] = [
  { id: "D1", name: "Academics", headName: "Dr. Arvind Patel", employeeCount: 145, budgetCode: "B-ACA-01" },
  { id: "D2", name: "Administration", headName: "Sarah Smith", employeeCount: 24, budgetCode: "B-ADM-01" },
  { id: "D3", name: "IT Support", headName: "Vikram Tech", employeeCount: 12, budgetCode: "B-ITS-01" },
  { id: "D4", name: "Finance", headName: "Emily Davis", employeeCount: 8, budgetCode: "B-FIN-01" },
  { id: "D5", name: "Transport", headName: "John Clark", employeeCount: 42, budgetCode: "B-TRN-01" },
];

export const getDepartments = () => simulateNetwork(DEPARTMENTS);

// ----------------------------------------------------------------------
// ATTENDANCE & STAFF WALL
// ----------------------------------------------------------------------
export type AttendanceLog = { id: string; date: string; timeIn: string; timeOut: string; status: "Present" | "Late" | "Absent" };

const ATTENDANCE: AttendanceLog[] = [
  { id: "EMP-001", date: "2026-10-15", timeIn: "07:45 AM", timeOut: "04:30 PM", status: "Present" },
  { id: "EMP-004", date: "2026-10-15", timeIn: "08:15 AM", timeOut: "05:00 PM", status: "Late" },
  { id: "EMP-003", date: "2026-10-15", timeIn: "--", timeOut: "--", status: "Absent" },
  { id: "EMP-005", date: "2026-10-15", timeIn: "07:50 AM", timeOut: "03:45 PM", status: "Present" },
];

export const getStaffAttendance = () => simulateNetwork(ATTENDANCE);

export type WallMemo = { id: string; author: string; role: string; content: string; time: string; department: string };

const MEMOS: WallMemo[] = [
  { id: "M1", author: "Sarah Smith", role: "Principal", content: "Reminder: Tomorrow's assembly will be held in the auditorium instead of the main ground due to expected rain.", time: "2 hours ago", department: "All Staff" },
  { id: "M2", author: "Emily Davis", role: "Bursar", content: "Please submit all expense claim vouchers for Q3 by this Friday.", time: "5 hours ago", department: "Administration" },
  { id: "M3", author: "Michael Johnson", role: "SysAdmin", content: "The wifi network 'Acadion-Staff' will undergo brief maintenance at 8PM tonight.", time: "Yesterday", department: "All Staff" },
];

export const getWallMemos = () => simulateNetwork(MEMOS);

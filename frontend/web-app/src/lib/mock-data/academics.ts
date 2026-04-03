// This file contains all mock data constructs for the Academics Module.
// Best Practice: We simulate network latency to enforce decoupled, Suspense-based Page architectures.

const DELAY_MS = 800; // Simulated network delay

function simulateNetwork<T>(data: T): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(data), DELAY_MS));
}

// ----------------------------------------------------------------------
// SUBJECTS
// ----------------------------------------------------------------------
export type Subject = { id: string; code: string; name: string; department: string; credits: number; status: "Active" | "Inactive" };
const SUBJECTS: Subject[] = [
  { id: "S1", code: "CS101", name: "Introduction to Computer Science", department: "Computer Science", credits: 4, status: "Active" },
  { id: "S2", code: "MAT201", name: "Linear Algebra", department: "Mathematics", credits: 3, status: "Active" },
  { id: "S3", code: "PHY102", name: "Engineering Physics", department: "Science", credits: 4, status: "Active" },
  { id: "S4", code: "ENG101", name: "Technical Communication", department: "Humanities", credits: 2, status: "Active" },
  { id: "S5", code: "CS202", name: "Data Structures", department: "Computer Science", credits: 4, status: "Active" },
  { id: "S6", code: "CIV301", name: "Structural Analysis", department: "Civil Engineering", credits: 3, status: "Inactive" },
];

export const getSubjects = () => simulateNetwork(SUBJECTS);

// ----------------------------------------------------------------------
// CLASSES
// ----------------------------------------------------------------------
export type ClassRecord = { id: string; grade: string; section: string; classTeacher: string; strength: number; room: string };
const CLASSES: ClassRecord[] = [
  { id: "C1", grade: "Grade 10", section: "A", classTeacher: "Mrs. Smith", strength: 34, room: "R-101" },
  { id: "C2", grade: "Grade 10", section: "B", classTeacher: "Mr. Johnson", strength: 32, room: "R-102" },
  { id: "C3", grade: "Grade 11", section: "Sci", classTeacher: "Dr. Patel", strength: 40, room: "R-201" },
  { id: "C4", grade: "Grade 11", section: "Com", classTeacher: "Ms. Davis", strength: 28, room: "R-205" },
  { id: "C5", grade: "Grade 12", section: "Sci", classTeacher: "Prof. Lee", strength: 38, room: "R-301" },
];

export const getClasses = () => simulateNetwork(CLASSES);

// ----------------------------------------------------------------------
// TEACHERS
// ----------------------------------------------------------------------
export type Teacher = { id: string; name: string; department: string; designation: string; subjects: string[]; email: string };
const TEACHERS: Teacher[] = [
  { id: "T1", name: "Dr. Arvind Patel", department: "Science", designation: "HOD", subjects: ["Physics", "Chemistry"], email: "apatel@acadion.ai" },
  { id: "T2", name: "Mrs. Sarah Smith", department: "Humanities", designation: "Senior Teacher", subjects: ["English", "History"], email: "ssmith@acadion.ai" },
  { id: "T3", name: "Mr. Michael Johnson", department: "Mathematics", designation: "Teacher", subjects: ["Algebra", "Calculus"], email: "mjohnson@acadion.ai" },
  { id: "T4", name: "Ms. Emily Davis", department: "Commerce", designation: "Teacher", subjects: ["Accounts", "Economics"], email: "edavis@acadion.ai" },
  { id: "T5", name: "Prof. Richard Lee", department: "Computer Science", designation: "HOD", subjects: ["CS101", "CS202"], email: "rlee@acadion.ai" },
];

export const getTeachers = () => simulateNetwork(TEACHERS);

// ----------------------------------------------------------------------
// STUDENTS
// ----------------------------------------------------------------------
export type Student = { id: string; rollNo: string; name: string; grade: string; section: string; status: "Enrolled" | "Suspended" | "Graduated" };
const STUDENTS: Student[] = [
  { id: "ST1", rollNo: "10A01", name: "Aarav Sharma", grade: "Grade 10", section: "A", status: "Enrolled" },
  { id: "ST2", rollNo: "10A02", name: "Priya Patel", grade: "Grade 10", section: "A", status: "Enrolled" },
  { id: "ST3", rollNo: "11S01", name: "Rahul Verma", grade: "Grade 11", section: "Sci", status: "Enrolled" },
  { id: "ST4", rollNo: "11C01", name: "Sneha Iyer", grade: "Grade 11", section: "Com", status: "Enrolled" },
  { id: "ST5", rollNo: "12S05", name: "Kabir Singh", grade: "Grade 12", section: "Sci", status: "Suspended" },
  { id: "ST6", rollNo: "10B14", name: "Ananya Gupta", grade: "Grade 10", section: "B", status: "Enrolled" },
];

export const getStudents = () => simulateNetwork(STUDENTS);

// ----------------------------------------------------------------------
// EXAMS & GRADES
// ----------------------------------------------------------------------
export type Exam = { id: string; name: string; term: string; startDate: string; endDate: string; status: "Scheduled" | "Ongoing" | "Completed" };
const EXAMS: Exam[] = [
  { id: "E1", name: "Mid-Term Examination", term: "Fall 2026", startDate: "2026-10-15", endDate: "2026-10-25", status: "Completed" },
  { id: "E2", name: "End-Term Examination", term: "Fall 2026", startDate: "2026-12-10", endDate: "2026-12-20", status: "Scheduled" },
  { id: "E3", name: "Unit Test 1", term: "Spring 2027", startDate: "2027-02-05", endDate: "2027-02-07", status: "Scheduled" },
];

export const getExams = () => simulateNetwork(EXAMS);

export type Grade = { id: string; studentId: string; subject: string; score: number; maxScore: number; grade: string };
const GRADES: Grade[] = [
  { id: "G1", studentId: "ST1", subject: "Mathematics", score: 85, maxScore: 100, grade: "A" },
  { id: "G2", studentId: "ST1", subject: "Physics", score: 78, maxScore: 100, grade: "B+" },
  { id: "G3", studentId: "ST2", subject: "English", score: 92, maxScore: 100, grade: "A+" },
  { id: "G4", studentId: "ST3", subject: "Computer Science", score: 88, maxScore: 100, grade: "A" },
];

export const getGrades = () => simulateNetwork(GRADES);

// ----------------------------------------------------------------------
// ANALYTICS & CO ATTAINMENT
// ----------------------------------------------------------------------
export type AnalyticsData = { name: string; value: number }[];
const CO_ATTAINMENT: AnalyticsData = [
  { name: "CO1", value: 85 }, { name: "CO2", value: 72 }, { name: "CO3", value: 90 }, { name: "CO4", value: 65 }, { name: "CO5", value: 88 }
];

export const getCOAttainment = () => simulateNetwork(CO_ATTAINMENT);


export const OVERVIEW_STATS = [
  {
    title: "Total Students",
    value: "2,450",
    description: "+180 from last year",
    trend: "up"
  },
  {
    title: "Average Attendance",
    value: "92.4%",
    description: "+2.1% from last month",
    trend: "up"
  },
  {
    title: "Upcoming Exams",
    value: "14",
    description: "Next 30 days",
    trend: "neutral"
  },
  {
    title: "Active Staff",
    value: "156",
    description: "Teachers & Admin",
    trend: "neutral"
  }
];

export const ATTENDANCE_CHART_DATA = [
  { name: "Mon", attendance: 94 },
  { name: "Tue", attendance: 92 },
  { name: "Wed", attendance: 90 },
  { name: "Thu", attendance: 95 },
  { name: "Fri", attendance: 91 },
];

export const RECENT_ACTIVITIES = [
  {
    id: 1,
    title: "Mid-Term Grades Published",
    time: "2 hours ago",
    department: "Academics",
    type: "report"
  },
  {
    id: 2,
    title: "Staff Meeting Scheduled",
    time: "4 hours ago",
    department: "HR",
    type: "event"
  },
  {
    id: 3,
    title: "Fee Collection (Term 2)",
    time: "1 day ago",
    department: "Finance",
    type: "payment"
  },
  {
    id: 4,
    title: "New Course Syllabus Approved",
    time: "2 days ago",
    department: "Academics",
    type: "approval"
  }
];

export const QUICK_LINKS = [
  { title: "Manage Classes", href: "/academics/classes", icon: "Users" },
  { title: "Review Invoices", href: "/finance/invoices", icon: "FileText" },
  { title: "Approve Leaves", href: "/academics/leave-management", icon: "CalendarDays" },
  { title: "Timetable Gen", href: "/ai-timetable-generator", icon: "Settings" }
];

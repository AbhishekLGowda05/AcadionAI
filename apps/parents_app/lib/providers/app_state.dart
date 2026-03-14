import 'package:flutter/foundation.dart';
import '../models/student.dart';
import '../models/subject.dart';
import '../models/homework.dart';
import '../models/fee.dart';
import '../models/achievement.dart';

class AppState extends ChangeNotifier {
  // Selected student index
  int _selectedStudentIndex = 0;

  // Multiple students
  List<Student> get students => [
        Student(
          name: 'Emma Johnson',
          className: 'Grade 8-B',
          rollNo: '24',
          session: '2024-2025',
          avatar: '👧',
          gpa: 87.0,
          attendancePercentage: 94.5,
          totalPoints: 450,
          schoolName: 'AcadionAI School',
          studentId: 'STU-001',
        ),
        Student(
          name: 'Alex Johnson',
          className: 'Grade 10-A',
          rollNo: '15',
          session: '2024-2025',
          avatar: '👦',
          gpa: 91.0,
          attendancePercentage: 96.2,
          totalPoints: 520,
          schoolName: 'AcadionAI School',
          studentId: 'STU-002',
        ),
      ];

  // Current student
  Student get student => students[_selectedStudentIndex];

  // Get selected student index
  int get selectedStudentIndex => _selectedStudentIndex;

  // Switch student
  void switchStudent(int index) {
    if (index >= 0 && index < students.length) {
      _selectedStudentIndex = index;
      notifyListeners();
    }
  }

  // Subjects Data
  List<Subject> get subjects => [
        Subject(
          name: 'Mathematics',
          marks: 89,
          total: 100,
          grade: 'A',
          trend: 'up',
          color: 'blue',
          breakdown: SubjectBreakdown(
            ia1: Assessment(marks: 42, total: 50, date: '2025-03-15'),
            ia2: Assessment(marks: 47, total: 50, date: '2025-05-10'),
            assignment: Assessment(marks: 18, total: 20, date: '2025-04-20'),
            project: Assessment(marks: 28, total: 30, date: '2025-06-05'),
          ),
        ),
        Subject(
          name: 'Science',
          marks: 92,
          total: 100,
          grade: 'A+',
          trend: 'up',
          color: 'green',
        ),
        Subject(
          name: 'English',
          marks: 85,
          total: 100,
          grade: 'A',
          trend: 'same',
          color: 'purple',
        ),
        Subject(
          name: 'History',
          marks: 78,
          total: 100,
          grade: 'B+',
          trend: 'down',
          color: 'orange',
        ),
        Subject(
          name: 'Geography',
          marks: 88,
          total: 100,
          grade: 'A',
          trend: 'up',
          color: 'cyan',
        ),
        Subject(
          name: 'Computer Science',
          marks: 95,
          total: 100,
          grade: 'A+',
          trend: 'up',
          color: 'violet',
        ),
      ];

  // Homework Data
  List<Homework> get homework => [
        Homework(
          id: 1,
          subject: 'Mathematics',
          title: 'Chapter 5 Exercise 5.3',
          description: 'Complete questions 1-15 from the textbook.',
          assignedDate: DateTime(2025, 6, 18),
          dueDate: DateTime(2025, 6, 22),
          status: 'pending',
          priority: 'high',
          icon: '📐',
          color: 'blue',
        ),
        Homework(
          id: 2,
          subject: 'Science',
          title: 'Photosynthesis Diagram',
          description: 'Draw and label the complete process.',
          assignedDate: DateTime(2025, 6, 19),
          dueDate: DateTime(2025, 6, 23),
          status: 'pending',
          priority: 'medium',
          icon: '🔬',
          color: 'green',
        ),
        Homework(
          id: 3,
          subject: 'English',
          title: 'Essay: My Summer Vacation',
          description: 'Write a 500-word essay.',
          assignedDate: DateTime(2025, 6, 17),
          dueDate: DateTime(2025, 6, 21),
          status: 'pending',
          priority: 'high',
          icon: '✏️',
          color: 'purple',
        ),
      ];

  // Fees Data
  List<Fee> get fees => [
        Fee(
          id: 1,
          category: 'Tuition Fee',
          description: 'Annual Fee - Academic Year 2025-26',
          amount: 85000,
          dueDate: DateTime(2025, 7, 1),
          status: 'pending',
          icon: '📚',
          color: 'blue',
        ),
        Fee(
          id: 2,
          category: 'Development Fee',
          description: 'Infrastructure & Facility Development',
          amount: 25000,
          dueDate: DateTime(2025, 6, 25),
          status: 'pending',
          icon: '🏢',
          color: 'orange',
        ),
        Fee(
          id: 3,
          category: 'Transport Fee',
          description: 'Annual Bus Service - Route 3',
          amount: 18000,
          dueDate: DateTime(2025, 6, 30),
          status: 'pending',
          icon: '🚌',
          color: 'green',
        ),
        Fee(
          id: 4,
          category: 'Lab Fee',
          description: 'Science & Computer Lab - Annual',
          amount: 8000,
          dueDate: DateTime(2025, 7, 5),
          status: 'pending',
          icon: '🔬',
          color: 'purple',
        ),
        Fee(
          id: 5,
          category: 'Sports Fee',
          description: 'Sports Equipment & Activities',
          amount: 5000,
          dueDate: DateTime(2025, 6, 28),
          status: 'pending',
          icon: '⚽',
          color: 'red',
        ),
        Fee(
          id: 6,
          category: 'Library Fee',
          description: 'Library Access & Books',
          amount: 3500,
          dueDate: DateTime(2025, 7, 1),
          status: 'pending',
          icon: '📖',
          color: 'indigo',
        ),
        Fee(
          id: 7,
          category: 'Activity Fee',
          description: 'Co-curricular & Extra-curricular',
          amount: 4000,
          dueDate: DateTime(2025, 6, 30),
          status: 'pending',
          icon: '🎨',
          color: 'pink',
        ),
        Fee(
          id: 8,
          category: 'Examination Fee',
          description: 'Annual & Mid-term Examinations',
          amount: 1500,
          dueDate: DateTime(2025, 7, 10),
          status: 'pending',
          icon: '📝',
          color: 'teal',
        ),
      ];

  // Achievements Data
  List<Achievement> get achievements => [
        Achievement(
          id: 1,
          title: 'Perfect Attendance',
          description: 'No absences for 3 months straight',
          date: DateTime(2025, 6, 15),
          icon: '🎯',
          color: 'green',
          points: 100,
        ),
        Achievement(
          id: 2,
          title: 'Math Champion',
          description: 'Scored 100% in Mathematics test',
          date: DateTime(2025, 6, 10),
          icon: '🏆',
          color: 'yellow',
          points: 150,
        ),
        Achievement(
          id: 3,
          title: 'Science Star',
          description: 'Won Inter-school Science Fair',
          date: DateTime(2025, 5, 28),
          icon: '⭐',
          color: 'blue',
          points: 200,
        ),
      ];

  // Attendance percentage
  double get attendancePercentage => 94.5;

  // GPA
  double get gpa => 8.7;

  // Total pending fees
  double get totalPendingFees {
    return fees
        .where((fee) => fee.status == 'pending')
        .fold(0.0, (sum, fee) => sum + fee.amount);
  }

  // Total achievement points
  int get totalAchievementPoints {
    return achievements.fold(0, (sum, achievement) => sum + achievement.points);
  }
}

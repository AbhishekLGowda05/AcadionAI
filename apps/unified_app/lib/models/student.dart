// models/student.dart
class Student {
  final String name;
  final String className;
  final String rollNo;
  final String session;
  final String avatar;
  final double gpa;
  final double attendancePercentage;
  final int totalPoints;
  final String schoolName;
  final String studentId;

  Student({
    required this.name,
    required this.className,
    required this.rollNo,
    required this.session,
    this.avatar = '👧',
    this.gpa = 8.7,
    this.attendancePercentage = 94.5,
    this.totalPoints = 450,
    this.schoolName = 'AcadionAI School',
    this.studentId = '24',
  });
}

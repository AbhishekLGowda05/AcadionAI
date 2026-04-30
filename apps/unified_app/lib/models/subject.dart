// models/subject.dart
class Subject {
  final String name;
  final int marks;
  final int total;
  final String grade;
  final String trend;
  final String color;
  final SubjectBreakdown? breakdown;

  Subject({
    required this.name,
    required this.marks,
    required this.total,
    required this.grade,
    required this.trend,
    required this.color,
    this.breakdown,
  });

  double get percentage => (marks / total) * 100;
}

class SubjectBreakdown {
  final Assessment ia1;
  final Assessment ia2;
  final Assessment assignment;
  final Assessment project;

  SubjectBreakdown({
    required this.ia1,
    required this.ia2,
    required this.assignment,
    required this.project,
  });
}

class Assessment {
  final int marks;
  final int total;
  final String date;

  Assessment({required this.marks, required this.total, required this.date});

  double get percentage => (marks / total) * 100;
}

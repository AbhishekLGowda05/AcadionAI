// models/homework.dart
class Homework {
  final int id;
  final String subject;
  final String title;
  final String description;
  final DateTime assignedDate;
  final DateTime dueDate;
  final String status;
  final String priority;
  final String icon;
  final String color;

  Homework({
    required this.id,
    required this.subject,
    required this.title,
    required this.description,
    required this.assignedDate,
    required this.dueDate,
    required this.status,
    required this.priority,
    required this.icon,
    required this.color,
  });

  int get daysLeft {
    final now = DateTime.now();
    return dueDate.difference(now).inDays;
  }
}

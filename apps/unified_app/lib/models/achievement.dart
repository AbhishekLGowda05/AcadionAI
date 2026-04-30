// models/achievement.dart
class Achievement {
  final int id;
  final String title;
  final String description;
  final DateTime date;
  final String icon;
  final String color;
  final int points;

  Achievement({
    required this.id,
    required this.title,
    required this.description,
    required this.date,
    required this.icon,
    required this.color,
    required this.points,
  });
}

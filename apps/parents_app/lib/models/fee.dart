// models/fee.dart
class Fee {
  final int id;
  final String category;
  final String description;
  final double amount;
  final DateTime dueDate;
  final String status;
  final String icon;
  final String color;

  Fee({
    required this.id,
    required this.category,
    required this.description,
    required this.amount,
    required this.dueDate,
    required this.status,
    required this.icon,
    required this.color,
  });
}

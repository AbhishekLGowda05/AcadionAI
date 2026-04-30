import 'package:flutter/material.dart';
import 'package:lucide_icons/lucide_icons.dart';

class EnhancedAttendanceCalendar extends StatefulWidget {
  final double attendancePercentage;

  const EnhancedAttendanceCalendar({
    required this.attendancePercentage,
  });

  @override
  State<EnhancedAttendanceCalendar> createState() =>
      _EnhancedAttendanceCalendarState();
}

class _EnhancedAttendanceCalendarState
    extends State<EnhancedAttendanceCalendar> {
  late DateTime _currentDate;
  late Map<DateTime, String> _attendanceMap;

  @override
  void initState() {
    super.initState();
    _currentDate = DateTime(2025, 6, 1); // Set to June 2025
    _attendanceMap = {
      // June 2025 attendance data matching the mockup
      DateTime(2025, 6, 2): 'present',
      DateTime(2025, 6, 3): 'present',
      DateTime(2025, 6, 4): 'present',
      DateTime(2025, 6, 5): 'late',
      DateTime(2025, 6, 6): 'present',
      DateTime(2025, 6, 9): 'present',
      DateTime(2025, 6, 10): 'present',
      DateTime(2025, 6, 11): 'absent',
      DateTime(2025, 6, 12): 'present',
      DateTime(2025, 6, 13): 'present',
      DateTime(2025, 6, 16): 'present',
      DateTime(2025, 6, 17): 'present',
      DateTime(2025, 6, 18): 'present',
      DateTime(2025, 6, 19): 'present',
      DateTime(2025, 6, 20): 'present',
    };
  }

  String _getMonthYear() {
    const months = [
      'January',
      'February',
      'March',
      'April',
      'May',
      'June',
      'July',
      'August',
      'September',
      'October',
      'November',
      'December'
    ];
    return '${months[_currentDate.month - 1]} ${_currentDate.year}';
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(24),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: Colors.grey.shade200),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withOpacity(0.05),
            blurRadius: 20,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(
                _getMonthYear(),
                style: const TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.bold,
                  color: Color(0xFF1F2937),
                ),
              ),
              Row(
                children: [
                  GestureDetector(
                    onTap: () {
                      setState(() {
                        _currentDate =
                            DateTime(_currentDate.year, _currentDate.month - 1);
                      });
                    },
                    child: Container(
                      padding: const EdgeInsets.all(4),
                      child: Icon(
                        LucideIcons.chevronLeft,
                        color: Colors.grey.shade700,
                        size: 20,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  GestureDetector(
                    onTap: () {
                      setState(() {
                        _currentDate =
                            DateTime(_currentDate.year, _currentDate.month + 1);
                      });
                    },
                    child: Container(
                      padding: const EdgeInsets.all(4),
                      child: Icon(
                        LucideIcons.chevronRight,
                        color: Colors.grey.shade700,
                        size: 20,
                      ),
                    ),
                  ),
                ],
              ),
            ],
          ),
          const SizedBox(height: 20),
          _buildCalendar(),
          const SizedBox(height: 20),
          _buildLegend(),
        ],
      ),
    );
  }

  Widget _buildCalendar() {
    const weekDays = ['S', 'M', 'T', 'W', 'T', 'F', 'S'];
    final firstDay = DateTime(_currentDate.year, _currentDate.month, 1);
    final lastDay = DateTime(_currentDate.year, _currentDate.month + 1, 0);
    final previousMonthDays = firstDay.weekday % 7;

    return Column(
      children: [
        // Week days header
        Row(
          children: weekDays
              .map((day) => Expanded(
                    child: Center(
                      child: Text(
                        day,
                        style: TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w600,
                          color: Colors.grey.shade600,
                        ),
                      ),
                    ),
                  ))
              .toList(),
        ),
        const SizedBox(height: 16),
        // Calendar grid
        GridView.builder(
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
            crossAxisCount: 7,
            childAspectRatio: 1.0,
            mainAxisSpacing: 10,
            crossAxisSpacing: 10,
          ),
          itemCount: previousMonthDays + lastDay.day,
          itemBuilder: (context, index) {
            if (index < previousMonthDays) {
              return const SizedBox.shrink();
            }

            final dayNumber = index - previousMonthDays + 1;
            final date =
                DateTime(_currentDate.year, _currentDate.month, dayNumber);
            final status = _attendanceMap[date];

            return _buildDayCell(dayNumber, status, date);
          },
        ),
      ],
    );
  }

  Widget _buildDayCell(int day, String? status, DateTime date) {
    Color backgroundColor = Colors.transparent;
    Color textColor = Colors.grey.shade800;
    bool isToday = date.day == 20 && date.month == 6 && date.year == 2025;

    if (status != null) {
      switch (status) {
        case 'present':
          backgroundColor = Colors.green.shade500;
          textColor = Colors.white;
          break;
        case 'absent':
          backgroundColor = Colors.pink.shade400;
          textColor = Colors.white;
          break;
        case 'late':
          backgroundColor = Colors.orange.shade500;
          textColor = Colors.white;
          break;
      }
    }

    return Container(
      decoration: BoxDecoration(
        color: backgroundColor,
        borderRadius: BorderRadius.circular(16),
      ),
      child: Stack(
        children: [
          Center(
            child: Text(
              day.toString(),
              style: TextStyle(
                fontSize: 15,
                fontWeight: FontWeight.bold,
                color: textColor,
              ),
            ),
          ),
          if (isToday)
            Positioned(
              top: 4,
              right: 4,
              child: Container(
                width: 6,
                height: 6,
                decoration: BoxDecoration(
                  color: status != null ? Colors.white : Colors.purple,
                  shape: BoxShape.circle,
                ),
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildLegend() {
    return Row(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        _buildLegendItem('Present', Colors.green.shade500),
        const SizedBox(width: 24),
        _buildLegendItem('Absent', Colors.pink.shade400),
        const SizedBox(width: 24),
        _buildLegendItem('Late', Colors.orange.shade500),
      ],
    );
  }

  Widget _buildLegendItem(String label, Color color) {
    return Row(
      children: [
        Container(
          width: 10,
          height: 10,
          decoration: BoxDecoration(
            color: color,
            shape: BoxShape.circle,
          ),
        ),
        const SizedBox(width: 8),
        Text(
          label,
          style: TextStyle(
            fontSize: 13,
            color: Colors.grey.shade700,
            fontWeight: FontWeight.w500,
          ),
        ),
      ],
    );
  }
}

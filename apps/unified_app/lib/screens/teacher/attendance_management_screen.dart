import 'package:flutter/material.dart';
import '../../theme/app_colors.dart';
import '../../theme/app_theme.dart';
import '../../widgets/teacher/gradient_card.dart';

class AttendanceManagementScreen extends StatefulWidget {
  final Function(String) onNavigate;

  const AttendanceManagementScreen({super.key, required this.onNavigate});

  @override
  State<AttendanceManagementScreen> createState() => _AttendanceManagementScreenState();
}

class _AttendanceManagementScreenState extends State<AttendanceManagementScreen> {
  String _view = 'main'; // main, mark, history
  Map<int, bool> _attendance = {
    1: true, 2: true, 3: false, 4: true, 5: true, 6: false, 7: true, 8: true
  };

  final _students = [
    {'id': 1, 'name': 'Aarav Kumar', 'rollNo': '24', 'avatar': '👨‍🎓'},
    {'id': 2, 'name': 'Ananya Sharma', 'rollNo': '12', 'avatar': '👩‍🎓'},
    {'id': 3, 'name': 'Rohan Patel', 'rollNo': '18', 'avatar': '👨‍🎓'},
    {'id': 4, 'name': 'Diya Singh', 'rollNo': '05', 'avatar': '👩‍🎓'},
    {'id': 5, 'name': 'Arjun Reddy', 'rollNo': '22', 'avatar': '👨‍🎓'},
    {'id': 6, 'name': 'Priya Gupta', 'rollNo': '15', 'avatar': '👩‍🎓'},
    {'id': 7, 'name': 'Kabir Mehta', 'rollNo': '09', 'avatar': '👨‍🎓'},
    {'id': 8, 'name': 'Ishita Verma', 'rollNo': '03', 'avatar': '👩‍🎓'},
  ];

  int get _presentCount => _attendance.values.where((v) => v).length;
  int get _absentCount => _students.length - _presentCount;

  @override
  Widget build(BuildContext context) {
    if (_view == 'mark') {
      return _buildMarkView();
    } else if (_view == 'history') {
      return _buildHistoryView();
    }
    return _buildMainView();
  }

  Widget _buildMainView() {
    return Scaffold(
      backgroundColor: AppColors.gray50,
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.only(bottom: 96),
          child: Padding(
            padding: const EdgeInsets.all(AppTheme.spacing6),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const SizedBox(height: AppTheme.spacing6),
                const Text(
                  'Attendance Management',
                  style: TextStyle(fontSize: 24, fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: AppTheme.spacing6),

                // Today's Overview
                GradientCard(
                  gradientColors: const [AppColors.blue600, AppColors.blue500],
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        "Today's Overall Attendance",
                        style: TextStyle(color: AppColors.blue100, fontSize: 14),
                      ),
                      const SizedBox(height: AppTheme.spacing2),
                      const Text(
                        '92.5%',
                        style: TextStyle(
                          color: AppColors.white,
                          fontSize: 32,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                      const SizedBox(height: AppTheme.spacing4),
                      Row(
                        children: [
                          _buildStatBox('138', 'Present'),
                          const SizedBox(width: AppTheme.spacing3),
                          _buildStatBox('7', 'Absent'),
                          const SizedBox(width: AppTheme.spacing3),
                          _buildStatBox('5', 'Classes'),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: AppTheme.spacing6),

                // Quick Actions
                Row(
                  children: [
                    Expanded(
                      child: _buildQuickAction(
                        icon: Icons.check,
                        label: 'Mark Attendance',
                        subtitle: 'Quick entry',
                        color: AppColors.blue100,
                        iconColor: AppColors.blue600,
                        onTap: () => setState(() => _view = 'mark'),
                      ),
                    ),
                    const SizedBox(width: AppTheme.spacing3),
                    Expanded(
                      child: _buildQuickAction(
                        icon: Icons.calendar_today,
                        label: 'View History',
                        subtitle: 'Past records',
                        color: AppColors.purple100,
                        iconColor: AppColors.purple600,
                        onTap: () => setState(() => _view = 'history'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: AppTheme.spacing6),

                // Today's Classes
                const Text(
                  "Today's Classes",
                  style: TextStyle(fontSize: 20, fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: AppTheme.spacing4),
                ...[
                  {'period': 1, 'subject': 'Mathematics', 'class': '8-A', 'time': '09:00 AM', 'status': 'pending'},
                  {'period': 2, 'subject': 'Science', 'class': '9-A', 'time': '10:00 AM', 'status': 'completed'},
                  {'period': 3, 'subject': 'Mathematics', 'class': '8-B', 'time': '11:00 AM', 'status': 'pending'},
                ].map((cls) => _buildClassCard(cls)),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildMarkView() {
    return Scaffold(
      backgroundColor: AppColors.gray50,
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.only(bottom: 96),
          child: Padding(
            padding: const EdgeInsets.all(AppTheme.spacing6),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const SizedBox(height: AppTheme.spacing6),
                Row(
                  children: [
                    IconButton(
                      onPressed: () => setState(() => _view = 'main'),
                      icon: const Icon(Icons.arrow_back),
                    ),
                    const Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Mark Attendance',
                          style: TextStyle(fontSize: 20, fontWeight: FontWeight.w600),
                        ),
                        Text(
                          'Class 8-A • Period 1 • Mathematics',
                          style: TextStyle(color: AppColors.gray600),
                        ),
                      ],
                    ),
                  ],
                ),
                const SizedBox(height: AppTheme.spacing6),

                // Summary Card
                GradientCard(
                  gradientColors: const [AppColors.blue600, AppColors.blue500],
                  child: Column(
                    children: [
                      const Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text(
                            "Today's Date\nNovember 23, 2024",
                            style: TextStyle(color: AppColors.white),
                          ),
                          Text(
                            'Time\n09:00 AM',
                            style: TextStyle(color: AppColors.white),
                            textAlign: TextAlign.right,
                          ),
                        ],
                      ),
                      const SizedBox(height: AppTheme.spacing4),
                      Row(
                        children: [
                          _buildStatBox('$_presentCount', 'Present'),
                          const SizedBox(width: AppTheme.spacing3),
                          _buildStatBox('$_absentCount', 'Absent'),
                          const SizedBox(width: AppTheme.spacing3),
                          _buildStatBox('${(_presentCount / _students.length * 100).toStringAsFixed(1)}%', 'Rate'),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: AppTheme.spacing6),

                // Quick Actions
                Row(
                  children: [
                    Expanded(
                      child: ElevatedButton(
                        onPressed: () {
                          setState(() {
                            _attendance = {for (var s in _students) s['id'] as int: true};
                          });
                        },
                        style: ElevatedButton.styleFrom(
                          backgroundColor: AppColors.green100,
                          foregroundColor: AppColors.green600,
                          padding: const EdgeInsets.all(AppTheme.spacing3),
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(AppTheme.radiusLg),
                          ),
                        ),
                        child: const Text('Mark All Present'),
                      ),
                    ),
                    const SizedBox(width: AppTheme.spacing3),
                    Expanded(
                      child: ElevatedButton(
                        onPressed: () {
                          setState(() {
                            _attendance = {for (var s in _students) s['id'] as int: false};
                          });
                        },
                        style: ElevatedButton.styleFrom(
                          backgroundColor: AppColors.red100,
                          foregroundColor: AppColors.red600,
                          padding: const EdgeInsets.all(AppTheme.spacing3),
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(AppTheme.radiusLg),
                          ),
                        ),
                        child: const Text('Mark All Absent'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: AppTheme.spacing6),

                // Student List
                ..._students.map((student) {
                  final id = student['id'] as int;
                  final isPresent = _attendance[id] ?? false;
                  return Container(
                    margin: const EdgeInsets.only(bottom: AppTheme.spacing3),
                    padding: const EdgeInsets.all(AppTheme.spacing4),
                    decoration: BoxDecoration(
                      color: AppColors.white,
                      borderRadius: BorderRadius.circular(AppTheme.radius2Xl),
                      boxShadow: AppTheme.shadowSm,
                    ),
                    child: Row(
                      children: [
                        Container(
                          padding: const EdgeInsets.all(AppTheme.spacing3),
                          decoration: BoxDecoration(
                            color: AppColors.blue50,
                            borderRadius: BorderRadius.circular(AppTheme.radiusLg),
                          ),
                          child: Text(
                            student['avatar'] as String,
                            style: const TextStyle(fontSize: 24),
                          ),
                        ),
                        const SizedBox(width: AppTheme.spacing4),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                student['name'] as String,
                                style: const TextStyle(
                                  fontSize: 16,
                                  fontWeight: FontWeight.w500,
                                ),
                              ),
                              Text(
                                'Roll No. ${student['rollNo']}',
                                style: const TextStyle(color: AppColors.gray600),
                              ),
                            ],
                          ),
                        ),
                        Row(
                          children: [
                            _buildAttendanceButton(
                              icon: Icons.check,
                              isSelected: isPresent,
                              onTap: () => setState(() => _attendance[id] = true),
                              selectedColor: AppColors.green600,
                            ),
                            const SizedBox(width: AppTheme.spacing2),
                            _buildAttendanceButton(
                              icon: Icons.close,
                              isSelected: !isPresent,
                              onTap: () => setState(() => _attendance[id] = false),
                              selectedColor: AppColors.red600,
                            ),
                          ],
                        ),
                      ],
                    ),
                  );
                }),
                const SizedBox(height: AppTheme.spacing4),

                // Submit Button
                SizedBox(
                  width: double.infinity,
                  child: ElevatedButton(
                    onPressed: () {},
                    style: ElevatedButton.styleFrom(
                      backgroundColor: AppColors.blue600,
                      foregroundColor: AppColors.white,
                      padding: const EdgeInsets.all(AppTheme.spacing4),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(AppTheme.radiusLg),
                      ),
                    ),
                    child: const Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Icon(Icons.send),
                        SizedBox(width: AppTheme.spacing2),
                        Text('Submit Attendance'),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildHistoryView() {
    return Scaffold(
      backgroundColor: AppColors.gray50,
      appBar: AppBar(
        leading: IconButton(
          onPressed: () => setState(() => _view = 'main'),
          icon: const Icon(Icons.arrow_back),
        ),
        title: const Text('Attendance History'),
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.only(bottom: 96),
        child: Padding(
          padding: const EdgeInsets.all(AppTheme.spacing6),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Recent Records',
                style: TextStyle(fontSize: 20, fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: AppTheme.spacing4),
              ...[
                {'date': 'Nov 23, 2024', 'present': 30, 'absent': 2, 'percentage': 93.7},
                {'date': 'Nov 22, 2024', 'present': 32, 'absent': 0, 'percentage': 100.0},
                {'date': 'Nov 21, 2024', 'present': 29, 'absent': 3, 'percentage': 90.6},
              ].map((record) => Container(
                    margin: const EdgeInsets.only(bottom: AppTheme.spacing3),
                    padding: const EdgeInsets.all(AppTheme.spacing4),
                    decoration: BoxDecoration(
                      color: AppColors.white,
                      borderRadius: BorderRadius.circular(AppTheme.radius2Xl),
                      boxShadow: AppTheme.shadowSm,
                    ),
                    child: Column(
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text(
                              record['date'] as String,
                              style: const TextStyle(
                                fontSize: 16,
                                fontWeight: FontWeight.w500,
                              ),
                            ),
                            Container(
                              padding: const EdgeInsets.symmetric(
                                horizontal: AppTheme.spacing3,
                                vertical: 4,
                              ),
                              decoration: BoxDecoration(
                                color: AppColors.green100,
                                borderRadius: BorderRadius.circular(100),
                              ),
                              child: Text(
                                '${record['percentage']}%',
                                style: const TextStyle(color: AppColors.green600),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: AppTheme.spacing3),
                        Row(
                          children: [
                            Expanded(
                              child: Container(
                                padding: const EdgeInsets.all(AppTheme.spacing3),
                                decoration: BoxDecoration(
                                  color: AppColors.green50,
                                  borderRadius: BorderRadius.circular(AppTheme.radiusLg),
                                ),
                                child: Column(
                                  children: [
                                    Text(
                                      '${record['present']}',
                                      style: const TextStyle(
                                        color: AppColors.green600,
                                        fontSize: 20,
                                        fontWeight: FontWeight.w600,
                                      ),
                                    ),
                                    const Text(
                                      'Present',
                                      style: TextStyle(color: AppColors.gray600),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                            const SizedBox(width: AppTheme.spacing3),
                            Expanded(
                              child: Container(
                                padding: const EdgeInsets.all(AppTheme.spacing3),
                                decoration: BoxDecoration(
                                  color: AppColors.red50,
                                  borderRadius: BorderRadius.circular(AppTheme.radiusLg),
                                ),
                                child: Column(
                                  children: [
                                    Text(
                                      '${record['absent']}',
                                      style: const TextStyle(
                                        color: AppColors.red600,
                                        fontSize: 20,
                                        fontWeight: FontWeight.w600,
                                      ),
                                    ),
                                    const Text(
                                      'Absent',
                                      style: TextStyle(color: AppColors.gray600),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                  )),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildStatBox(String value, String label) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.all(AppTheme.spacing3),
        decoration: BoxDecoration(
          color: Colors.white.withOpacity(0.2),
          borderRadius: BorderRadius.circular(AppTheme.radiusLg),
        ),
        child: Column(
          children: [
            Text(
              value,
              style: const TextStyle(
                color: AppColors.white,
                fontSize: 20,
                fontWeight: FontWeight.w600,
              ),
            ),
            const SizedBox(height: 4),
            Text(
              label,
              style: const TextStyle(
                color: AppColors.blue100,
                fontSize: 14,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildQuickAction({
    required IconData icon,
    required String label,
    required String subtitle,
    required Color color,
    required Color iconColor,
    required VoidCallback onTap,
  }) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(AppTheme.radius2Xl),
      child: Container(
        padding: const EdgeInsets.all(AppTheme.spacing5),
        decoration: BoxDecoration(
          color: AppColors.white,
          borderRadius: BorderRadius.circular(AppTheme.radius2Xl),
          boxShadow: AppTheme.shadowSm,
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              padding: const EdgeInsets.all(AppTheme.spacing3),
              decoration: BoxDecoration(
                color: color,
                borderRadius: BorderRadius.circular(AppTheme.radiusLg),
              ),
              child: Icon(icon, size: 24, color: iconColor),
            ),
            const SizedBox(height: AppTheme.spacing3),
            Text(
              label,
              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w500),
            ),
            const SizedBox(height: 2),
            Text(
              subtitle,
              style: const TextStyle(color: AppColors.gray600, fontSize: 14),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildClassCard(Map<String, dynamic> cls) {
    final isCompleted = cls['status'] == 'completed';
    return Container(
      margin: const EdgeInsets.only(bottom: AppTheme.spacing3),
      padding: const EdgeInsets.all(AppTheme.spacing4),
      decoration: BoxDecoration(
        color: AppColors.white,
        borderRadius: BorderRadius.circular(AppTheme.radius2Xl),
        boxShadow: AppTheme.shadowSm,
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(AppTheme.spacing3),
            decoration: BoxDecoration(
              color: isCompleted ? AppColors.green100 : AppColors.blue100,
              borderRadius: BorderRadius.circular(AppTheme.radiusLg),
            ),
            child: Text(
              'P${cls['period']}',
              style: TextStyle(
                color: isCompleted ? AppColors.green600 : AppColors.blue600,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
          const SizedBox(width: AppTheme.spacing4),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  cls['subject'],
                  style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w500),
                ),
                Text(
                  'Class ${cls['class']} • ${cls['time']}',
                  style: const TextStyle(color: AppColors.gray600),
                ),
              ],
            ),
          ),
          Container(
            padding: const EdgeInsets.symmetric(
              horizontal: AppTheme.spacing3,
              vertical: 4,
            ),
            decoration: BoxDecoration(
              color: isCompleted ? AppColors.green100 : AppColors.orange100,
              borderRadius: BorderRadius.circular(100),
            ),
            child: Text(
              isCompleted ? 'Marked' : 'Pending',
              style: TextStyle(
                color: isCompleted ? AppColors.green600 : AppColors.orange600,
                fontSize: 12,
              ),
            ),
          ),
          const SizedBox(width: AppTheme.spacing2),
          const Icon(Icons.chevron_right, color: AppColors.gray400),
        ],
      ),
    );
  }

  Widget _buildAttendanceButton({
    required IconData icon,
    required bool isSelected,
    required VoidCallback onTap,
    required Color selectedColor,
  }) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(AppTheme.radiusLg),
      child: Container(
        padding: const EdgeInsets.all(AppTheme.spacing3),
        decoration: BoxDecoration(
          color: isSelected ? selectedColor : AppColors.gray100,
          borderRadius: BorderRadius.circular(AppTheme.radiusLg),
        ),
        child: Icon(
          icon,
          size: 20,
          color: isSelected ? AppColors.white : AppColors.gray400,
        ),
      ),
    );
  }
}

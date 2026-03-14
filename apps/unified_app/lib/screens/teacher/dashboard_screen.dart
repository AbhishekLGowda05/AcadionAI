import 'package:flutter/material.dart';
import '../../theme/app_colors.dart';
import '../../theme/app_theme.dart';
import '../../widgets/teacher/gradient_card.dart';
import '../../widgets/teacher/module_card.dart';

class DashboardScreen extends StatelessWidget {
  final Function(String) onNavigate;

  const DashboardScreen({super.key, required this.onNavigate});

  @override
  Widget build(BuildContext context) {
    const isClassTeacher = true;

    final todayClasses = [
      {
        'time': '09:00 AM',
        'subject': 'Mathematics',
        'class': '8-A',
        'room': 'Room 101'
      },
      {
        'time': '10:30 AM',
        'subject': 'Mathematics',
        'class': '8-B',
        'room': 'Room 102'
      },
      {
        'time': '12:00 PM',
        'subject': 'Mathematics',
        'class': '9-A',
        'room': 'Room 103'
      },
    ];

    final modules = [
      {
        'name': 'My Classes',
        'icon': Icons.people,
        'colors': [AppColors.blue500, AppColors.blue600],
        'screen': 'classes'
      },
      {
        'name': 'Attendance',
        'icon': Icons.check_circle,
        'colors': [AppColors.green500, AppColors.green600],
        'screen': 'attendance'
      },
      {
        'name': 'Timetable',
        'icon': Icons.calendar_today,
        'colors': [AppColors.purple500, AppColors.purple600],
        'screen': 'timetable'
      },
      {
        'name': 'Homework',
        'icon': Icons.book,
        'colors': [AppColors.orange500, AppColors.orange600],
        'screen': 'homework'
      },
      {
        'name': 'Daily Diary',
        'icon': Icons.edit_note,
        'colors': [AppColors.emerald500, AppColors.emerald600],
        'screen': 'diary'
      },
      {
        'name': 'Gradebook',
        'icon': Icons.assignment,
        'colors': [AppColors.indigo500, AppColors.indigo600],
        'screen': 'gradebook'
      },
      {
        'name': 'Task Manager',
        'icon': Icons.task_alt,
        'colors': [AppColors.pink500, AppColors.pink600],
        'screen': 'communication'
      },
      {
        'name': 'Achievements',
        'icon': Icons.emoji_events,
        'colors': [AppColors.yellow500, AppColors.yellow600],
        'screen': 'achievements'
      },
      {
        'name': 'Behaviour Notes',
        'icon': Icons.person_pin,
        'colors': [AppColors.red500, AppColors.red600],
        'screen': 'behaviour'
      },
      {
        'name': 'Supervisor Comments',
        'icon': Icons.visibility,
        'colors': [AppColors.cyan500, AppColors.cyan600],
        'screen': 'supervisor'
      },
      {
        'name': 'Salary Tracker',
        'icon': Icons.attach_money,
        'colors': [AppColors.teal500, AppColors.teal600],
        'screen': 'salary'
      },
      {
        'name': 'Leave Management',
        'icon': Icons.calendar_month,
        'colors': [AppColors.violet500, AppColors.violet600],
        'screen': 'leave'
      },
      {
        'name': 'Resources',
        'icon': Icons.library_books,
        'colors': [AppColors.lime500, AppColors.lime600],
        'screen': 'resources'
      },
      {
        'name': 'Events',
        'icon': Icons.celebration,
        'colors': [AppColors.rose500, AppColors.rose600],
        'screen': 'events'
      },
      {
        'name': 'Analytics',
        'icon': Icons.trending_up,
        'colors': [AppColors.amber500, AppColors.amber600],
        'screen': 'analytics'
      },
      {
        'name': 'Support',
        'icon': Icons.help_outline,
        'colors': [AppColors.slate500, AppColors.slate600],
        'screen': 'support'
      },
    ];

    return Scaffold(
      backgroundColor: AppColors.gray50,
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.only(bottom: 96),
          child: Padding(
            padding: const EdgeInsets.fromLTRB(
              AppTheme.spacing6,
              AppTheme.spacing12,
              AppTheme.spacing6,
              AppTheme.spacing6,
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Header
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'ACADON AI',
                            style: TextStyle(
                              color: AppColors.gray600,
                              fontSize: 14,
                            ),
                          ),
                          const SizedBox(height: 4),
                          const Text(
                            'Mr. Rajesh Kumar',
                            style: TextStyle(
                              fontSize: 24,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                          const SizedBox(height: 4),
                          if (isClassTeacher)
                            const Text(
                              'Class Teacher - 8-A',
                              style: TextStyle(
                                color: AppColors.blue600,
                                fontSize: 16,
                              ),
                            ),
                        ],
                      ),
                    ),
                    InkWell(
                      onTap: () => onNavigate('notifications'),
                      borderRadius: BorderRadius.circular(AppTheme.radiusLg),
                      child: Container(
                        padding: const EdgeInsets.all(AppTheme.spacing3),
                        decoration: BoxDecoration(
                          color: AppColors.blue100,
                          borderRadius:
                              BorderRadius.circular(AppTheme.radiusLg),
                        ),
                        child: Stack(
                          children: [
                            const Icon(
                              Icons.notifications,
                              size: 24,
                              color: AppColors.blue600,
                            ),
                            Positioned(
                              top: 0,
                              right: 0,
                              child: Container(
                                width: 8,
                                height: 8,
                                decoration: const BoxDecoration(
                                  color: AppColors.red500,
                                  shape: BoxShape.circle,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: AppTheme.spacing6),

                // Today's Classes
                const Text(
                  "Today's Classes",
                  style: TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: AppTheme.spacing4),
                ...todayClasses.map((classItem) => Container(
                      margin: const EdgeInsets.only(bottom: AppTheme.spacing3),
                      padding: const EdgeInsets.all(AppTheme.spacing5),
                      decoration: BoxDecoration(
                        color: AppColors.white,
                        borderRadius: BorderRadius.circular(AppTheme.radius2Xl),
                        boxShadow: AppTheme.shadowSm,
                      ),
                      child: Row(
                        children: [
                          Expanded(
                            child: Row(
                              children: [
                                Container(
                                  padding:
                                      const EdgeInsets.all(AppTheme.spacing2),
                                  decoration: BoxDecoration(
                                    color: AppColors.blue100,
                                    borderRadius: BorderRadius.circular(
                                        AppTheme.radiusMd),
                                  ),
                                  child: const Icon(
                                    Icons.book,
                                    size: 20,
                                    color: AppColors.blue600,
                                  ),
                                ),
                                const SizedBox(width: AppTheme.spacing3),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Text(
                                        classItem['subject']!,
                                        style: const TextStyle(
                                          fontSize: 16,
                                          fontWeight: FontWeight.w500,
                                        ),
                                      ),
                                      const SizedBox(height: 2),
                                      Text(
                                        'Class ${classItem['class']} • ${classItem['room']}',
                                        style: const TextStyle(
                                          color: AppColors.gray600,
                                          fontSize: 14,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ],
                            ),
                          ),
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.end,
                            children: [
                              Text(
                                classItem['time']!,
                                style: const TextStyle(
                                  fontSize: 16,
                                  fontWeight: FontWeight.w500,
                                ),
                              ),
                              const SizedBox(height: 4),
                              Container(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: AppTheme.spacing3,
                                  vertical: 4,
                                ),
                                decoration: BoxDecoration(
                                  color: AppColors.green100,
                                  borderRadius: BorderRadius.circular(100),
                                ),
                                child: const Text(
                                  'Upcoming',
                                  style: TextStyle(
                                    color: AppColors.green600,
                                    fontSize: 12,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    )),
                const SizedBox(height: AppTheme.spacing6),

                // Attendance Summary
                GradientCard(
                  gradientColors: const [AppColors.blue600, AppColors.blue500],
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Container(
                            padding: const EdgeInsets.all(AppTheme.spacing2),
                            decoration: BoxDecoration(
                              color: Colors.white.withOpacity(0.2),
                              borderRadius:
                                  BorderRadius.circular(AppTheme.radiusMd),
                            ),
                            child: const Icon(
                              Icons.check_circle,
                              size: 24,
                              color: AppColors.white,
                            ),
                          ),
                          const SizedBox(width: AppTheme.spacing3),
                          const Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  'Attendance Summary',
                                  style: TextStyle(
                                    color: AppColors.white,
                                    fontSize: 20,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                                SizedBox(height: 4),
                                Text(
                                  "Today's status",
                                  style: TextStyle(
                                    color: AppColors.blue100,
                                    fontSize: 14,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: AppTheme.spacing4),
                      Row(
                        children: [
                          Expanded(
                            child: Container(
                              padding: const EdgeInsets.all(AppTheme.spacing3),
                              decoration: BoxDecoration(
                                color: Colors.white.withOpacity(0.2),
                                borderRadius:
                                    BorderRadius.circular(AppTheme.radiusLg),
                              ),
                              child: const Column(
                                children: [
                                  Text(
                                    '95%',
                                    style: TextStyle(
                                      color: AppColors.white,
                                      fontSize: 20,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                  SizedBox(height: 4),
                                  Text(
                                    '8-A',
                                    style: TextStyle(
                                      color: AppColors.blue100,
                                      fontSize: 14,
                                    ),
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
                                color: Colors.white.withOpacity(0.2),
                                borderRadius:
                                    BorderRadius.circular(AppTheme.radiusLg),
                              ),
                              child: const Column(
                                children: [
                                  Text(
                                    '92%',
                                    style: TextStyle(
                                      color: AppColors.white,
                                      fontSize: 20,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                  SizedBox(height: 4),
                                  Text(
                                    '8-B',
                                    style: TextStyle(
                                      color: AppColors.blue100,
                                      fontSize: 14,
                                    ),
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
                                color: Colors.white.withOpacity(0.2),
                                borderRadius:
                                    BorderRadius.circular(AppTheme.radiusLg),
                              ),
                              child: const Column(
                                children: [
                                  Text(
                                    '98%',
                                    style: TextStyle(
                                      color: AppColors.white,
                                      fontSize: 20,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                  SizedBox(height: 4),
                                  Text(
                                    '9-A',
                                    style: TextStyle(
                                      color: AppColors.blue100,
                                      fontSize: 14,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: AppTheme.spacing6),

                // Pending Tasks
                const Text(
                  'Pending Tasks',
                  style: TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: AppTheme.spacing4),
                _buildPendingTask(
                  icon: Icons.book,
                  iconColor: AppColors.orange600,
                  backgroundColor: AppColors.orange50,
                  borderColor: AppColors.orange200,
                  title: 'Review Homework',
                  subtitle: '12 submissions pending',
                  onTap: () => onNavigate('homework'),
                ),
                const SizedBox(height: AppTheme.spacing3),
                _buildPendingTask(
                  icon: Icons.edit_note,
                  iconColor: AppColors.green600,
                  backgroundColor: AppColors.green50,
                  borderColor: AppColors.green200,
                  title: 'Add Diary Entry',
                  subtitle: '2 classes pending today',
                  onTap: () => onNavigate('diary'),
                ),
                const SizedBox(height: AppTheme.spacing6),

                // All Modules
                const Text(
                  'All Modules',
                  style: TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: AppTheme.spacing4),
                GridView.builder(
                  shrinkWrap: true,
                  physics: const NeverScrollableScrollPhysics(),
                  gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                    crossAxisCount: 2,
                    crossAxisSpacing: AppTheme.spacing3,
                    mainAxisSpacing: AppTheme.spacing3,
                    childAspectRatio: 1.1,
                  ),
                  itemCount: modules.length,
                  itemBuilder: (context, index) {
                    final module = modules[index];
                    return ModuleCard(
                      name: module['name'] as String,
                      icon: module['icon'] as IconData,
                      gradientColors: module['colors'] as List<Color>,
                      onTap: () => onNavigate(module['screen'] as String),
                    );
                  },
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildPendingTask({
    required IconData icon,
    required Color iconColor,
    required Color backgroundColor,
    required Color borderColor,
    required String title,
    required String subtitle,
    required VoidCallback onTap,
  }) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(AppTheme.radius2Xl),
      child: Container(
        padding: const EdgeInsets.all(AppTheme.spacing4),
        decoration: BoxDecoration(
          color: backgroundColor,
          borderRadius: BorderRadius.circular(AppTheme.radius2Xl),
          border: Border.all(color: borderColor),
        ),
        child: Row(
          children: [
            Container(
              padding: const EdgeInsets.all(AppTheme.spacing2),
              decoration: BoxDecoration(
                color: backgroundColor,
                borderRadius: BorderRadius.circular(AppTheme.radiusMd),
              ),
              child: Icon(
                icon,
                size: 20,
                color: iconColor,
              ),
            ),
            const SizedBox(width: AppTheme.spacing3),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: const TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    subtitle,
                    style: const TextStyle(
                      color: AppColors.gray600,
                      fontSize: 14,
                    ),
                  ),
                ],
              ),
            ),
            const Icon(
              Icons.chevron_right,
              color: AppColors.gray400,
            ),
          ],
        ),
      ),
    );
  }
}

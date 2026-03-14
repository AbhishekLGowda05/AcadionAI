import 'package:flutter/material.dart';
import '../screens/teacher/dashboard_screen.dart';
import '../screens/teacher/class_management_screen.dart';
import '../screens/teacher/attendance_management_screen.dart';
import '../screens/teacher/timetable_scheduling_screen.dart';
import '../screens/teacher/homework_assignments_screen.dart';
import '../screens/teacher/gradebook_screen.dart';
import '../screens/teacher/task_manager_screen.dart';
import '../screens/teacher/salary_tracker_screen.dart';
import '../screens/teacher/leave_management_screen.dart';
import '../screens/teacher/resource_library_screen.dart';
import '../screens/teacher/event_management_screen.dart';
import '../screens/teacher/feedback_surveys_screen.dart';
import '../screens/teacher/profile_settings_screen.dart';
import '../screens/teacher/analytics_screen.dart';
import '../screens/teacher/support_screen.dart';
import '../screens/teacher/daily_diary_screen.dart';
import '../screens/teacher/achievements_screen.dart';
import '../screens/teacher/behaviour_notes_screen.dart';
import '../screens/teacher/announcements_screen.dart';
import '../screens/teacher/supervisor_comments_screen.dart';
import '../theme/app_colors.dart';
import '../theme/app_theme.dart';

class TeacherShell extends StatefulWidget {
  const TeacherShell({super.key});

  @override
  State<TeacherShell> createState() => _TeacherShellState();
}

class _TeacherShellState extends State<TeacherShell> {
  String _activeScreen = 'dashboard';

  void _navigateToScreen(String screen) {
    setState(() {
      _activeScreen = screen;
    });
  }

  Widget _renderScreen() {
    switch (_activeScreen) {
      case 'dashboard':
        return DashboardScreen(onNavigate: _navigateToScreen);
      case 'classes':
        return UclassUmanagementScreen(onNavigate: _navigateToScreen);
      case 'attendance':
        return AttendanceManagementScreen(onNavigate: _navigateToScreen);
      case 'timetable':
        return UtimetableUschedulingScreen(onNavigate: _navigateToScreen);
      case 'homework':
        return UhomeworkUassignmentsScreen(onNavigate: _navigateToScreen);
      case 'gradebook':
        return UgradebookScreen(onNavigate: _navigateToScreen);
      case 'communication':
        return UtaskUmanagerScreen(onNavigate: _navigateToScreen);
      case 'salary':
        return UsalaryUtrackerScreen(onNavigate: _navigateToScreen);
      case 'leave':
        return UleaveUmanagementScreen(onNavigate: _navigateToScreen);
      case 'resources':
        return UresourceUlibraryScreen(onNavigate: _navigateToScreen);
      case 'events':
        return UeventUmanagementScreen(onNavigate: _navigateToScreen);
      case 'feedback':
        return UfeedbackUsurveysScreen(onNavigate: _navigateToScreen);
      case 'profile':
        return UprofileUsettingsScreen(onNavigate: _navigateToScreen);
      case 'analytics':
        return UanalyticsScreen(onNavigate: _navigateToScreen);
      case 'support':
        return UsupportScreen(onNavigate: _navigateToScreen);
      case 'diary':
        return UdailyUdiaryScreen(onNavigate: _navigateToScreen);
      case 'achievements':
        return AchievementsScreen(onNavigate: _navigateToScreen);
      case 'behaviour':
        return UbehaviourUnotesScreen(onNavigate: _navigateToScreen);
      case 'announcements':
        return UannouncementsScreen(onNavigate: _navigateToScreen);
      case 'supervisor':
        return UsupervisorUcommentsScreen(onNavigate: _navigateToScreen);
      case 'notifications':
        return DashboardScreen(onNavigate: _navigateToScreen); // Placeholder
      default:
        return DashboardScreen(onNavigate: _navigateToScreen);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: _renderScreen(),
      bottomNavigationBar: Container(
        decoration: BoxDecoration(
          color: AppColors.white,
          border: Border(
            top: BorderSide(color: AppColors.gray200, width: 1),
          ),
        ),
        child: SafeArea(
          child: Padding(
            padding: const EdgeInsets.symmetric(
              horizontal: AppTheme.spacing6,
              vertical: AppTheme.spacing3,
            ),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceAround,
              children: [
                _buildNavItem(
                  icon: Icons.home,
                  label: 'Home',
                  screen: 'dashboard',
                ),
                _buildNavItem(
                  icon: Icons.people,
                  label: 'Classes',
                  screen: 'classes',
                ),
                _buildNavItem(
                  icon: Icons.calendar_today,
                  label: 'Timetable',
                  screen: 'timetable',
                ),
                _buildNavItem(
                  icon: Icons.notifications,
                  label: 'Announce',
                  screen: 'announcements',
                ),
                _buildNavItem(
                  icon: Icons.settings,
                  label: 'Profile',
                  screen: 'profile',
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildNavItem({
    required IconData icon,
    required String label,
    required String screen,
  }) {
    final isActive = _activeScreen == screen;
    final color = isActive ? AppColors.blue600 : AppColors.gray400;

    return InkWell(
      onTap: () => _navigateToScreen(screen),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(
            icon,
            size: 24,
            color: color,
          ),
          const SizedBox(height: 4),
          Text(
            label,
            style: TextStyle(
              fontSize: 12,
              color: color,
            ),
          ),
        ],
      ),
    );
  }
}

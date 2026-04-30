import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../screens/parent/dashboard_screen.dart';
import '../screens/parent/marks_screen.dart';
import '../screens/parent/attendence_screen.dart';
import '../screens/parent/dairy_screen.dart';
import '../theme/app_theme.dart';
import '../providers/app_state.dart';
import '../widgets/parent/bottom_navigation.dart';

class ParentShell extends StatefulWidget {
  const ParentShell({super.key});

  @override
  State<ParentShell> createState() => _ParentShellState();
}

class _ParentShellState extends State<ParentShell> {
  int _currentIndex = 0;

  final List<Widget> _screens = [
    const DashboardScreen(),
    const MarksScreen(),
    const AttendanceScreen(),
    const DiaryScreen(),
  ];

  void _onTabTapped(int index) {
    setState(() {
      _currentIndex = index;
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      extendBody: true,
      body: Container(
        decoration: AppTheme.gradientBackground(),
        child: Stack(
          children: [
            SafeArea(child: _screens[_currentIndex]),
          ],
        ),
      ),
      bottomNavigationBar: CustomBottomNavigation(
        currentIndex: _currentIndex,
        onTap: _onTabTapped,
      ),
    );
  }
}

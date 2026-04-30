import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:lucide_icons/lucide_icons.dart';
import '../../providers/app_state.dart';
import '../../theme/app_theme.dart';
import '../../widgets/parent/student_card.dart';
import 'report_card_screen.dart';
import 'fees_screen.dart';
import 'transport_screen.dart';
import 'achievements_screen.dart';
import 'community_screen.dart';
import 'store_screen.dart';

class DashboardScreen extends StatelessWidget {
  const DashboardScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final appState = Provider.of<AppState>(context);

    return SingleChildScrollView(
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Header
          _buildHeader(context),
          const SizedBox(height: 24),

          // Child Profile Card
          _buildProfileCard(context, appState),
          const SizedBox(height: 24),

          // Quick Stats
          _buildQuickStats(context, appState),
          const SizedBox(height: 24),

          // Quick Actions
          _buildQuickActions(context),
          const SizedBox(height: 24),

          // Recent Updates
          _buildRecentUpdates(context, appState),
          const SizedBox(height: 100),
        ],
      ),
    );
  }

  Widget _buildHeader(BuildContext context) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ShaderMask(
              shaderCallback: (bounds) =>
                  AppTheme.purpleGradient().createShader(bounds),
              child: const Text(
                'AcadionAI',
                style: TextStyle(
                  fontSize: 32,
                  fontWeight: FontWeight.bold,
                  color: Colors.white,
                ),
              ),
            ),
            const SizedBox(height: 4),
            Text(
              'Welcome back, Sarah!',
              style: TextStyle(
                fontSize: 14,
                color: Colors.grey.shade600,
              ),
            ),
          ],
        ),
        GestureDetector(
          onTap: () {
            _showNotificationsDialog(context);
          },
          child: Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: Colors.white.withOpacity(0.8),
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: Colors.grey.withOpacity(0.2)),
              boxShadow: [
                BoxShadow(
                  color: Colors.black.withOpacity(0.1),
                  blurRadius: 20,
                  offset: const Offset(0, 4),
                ),
              ],
            ),
            child: Stack(
              children: [
                const Icon(LucideIcons.bell,
                    color: AppTheme.purple600, size: 24),
                Positioned(
                  top: 0,
                  right: 0,
                  child: Container(
                    width: 8,
                    height: 8,
                    decoration: const BoxDecoration(
                      color: AppTheme.pink500,
                      shape: BoxShape.circle,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildProfileCard(BuildContext context, AppState appState) {
    return StudentCardWidget(
      student: appState.student,
      allStudents: appState.students,
      currentIndex: appState.selectedStudentIndex,
      onStudentChanged: () {
        // Refresh UI when student is changed
        Provider.of<AppState>(context, listen: false);
      },
    );
  }

  Widget _buildQuickStats(BuildContext context, AppState appState) {
    return Row(
      children: [
        Expanded(
          child: _QuickStatCard(
            icon: LucideIcons.calendar,
            value: '${appState.attendancePercentage}%',
            label: 'Attendance',
            trend: '+2.3%',
            colors: [Colors.green.shade500, Colors.green.shade600],
          ),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: _QuickStatCard(
            icon: LucideIcons.bookOpen,
            value: '${appState.gpa.toStringAsFixed(1)}%',
            label: 'Percentage',
            trend: '+3.4%',
            colors: [Colors.blue.shade500, AppTheme.indigo600],
          ),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: _QuickStatCard(
            icon: LucideIcons.dollarSign,
            value: '₹${appState.totalPendingFees.toInt()}',
            label: 'Pending Fees',
            trend: 'Due Soon',
            colors: [Colors.orange.shade500, Colors.red.shade600],
          ),
        ),
      ],
    );
  }

  Widget _buildQuickActions(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              child: _QuickActionCard(
                icon: LucideIcons.dollarSign,
                label: 'Fees',
                gradient: LinearGradient(
                  colors: [Colors.orange.shade500, AppTheme.pink600],
                ),
                onTap: () {
                  Navigator.push(
                    context,
                    MaterialPageRoute(builder: (context) => const FeesScreen()),
                  );
                },
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: _QuickActionCard(
                icon: LucideIcons.bus,
                label: 'Transport',
                gradient: LinearGradient(
                  colors: [Colors.blue.shade500, Colors.cyan.shade600],
                ),
                onTap: () {
                  Navigator.push(
                    context,
                    MaterialPageRoute(
                        builder: (context) => const TransportScreen()),
                  );
                },
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              child: _QuickActionCard(
                icon: LucideIcons.trophy,
                label: 'Achievements',
                gradient: LinearGradient(
                  colors: [Colors.amber.shade500, Colors.orange.shade600],
                ),
                onTap: () {
                  Navigator.push(
                    context,
                    MaterialPageRoute(
                        builder: (context) => const AchievementsScreen()),
                  );
                },
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: _QuickActionCard(
                icon: LucideIcons.users,
                label: 'Community',
                gradient: LinearGradient(
                  colors: [Colors.pink.shade500, Colors.red.shade600],
                ),
                onTap: () {
                  Navigator.push(
                    context,
                    MaterialPageRoute(
                        builder: (context) => const CommunityScreen()),
                  );
                },
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              child: _QuickActionCard(
                icon: LucideIcons.shoppingBag,
                label: 'Merch Store',
                gradient: LinearGradient(
                  colors: [Colors.purple.shade500, Colors.indigo.shade600],
                ),
                onTap: () {
                  Navigator.push(
                    context,
                    MaterialPageRoute(
                        builder: (context) => const StoreScreen()),
                  );
                },
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Container(), // Empty space for symmetry
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildRecentUpdates(BuildContext context, AppState appState) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            const Text(
              'Recent Updates',
              style: TextStyle(
                fontSize: 20,
                fontWeight: FontWeight.bold,
                color: Color(0xFF1F2937),
              ),
            ),
            TextButton(
              onPressed: () {},
              child: const Text('View All'),
            ),
          ],
        ),
        const SizedBox(height: 16),
        _UpdateCard(
          icon: LucideIcons.bookOpen,
          iconGradient: const LinearGradient(
            colors: [Colors.blue, AppTheme.indigo600],
          ),
          title: 'Math Test Results',
          description: 'Scored 89/100 in Chapter 5 test',
          time: '2 hours ago',
          onTap: () {
            Navigator.push(
              context,
              MaterialPageRoute(
                builder: (context) => const ReportCardScreen(),
              ),
            );
          },
        ),
        const SizedBox(height: 12),
        _UpdateCard(
          icon: LucideIcons.calendar,
          iconGradient: LinearGradient(
            colors: [Colors.green.shade500, Colors.teal.shade600],
          ),
          title: 'Perfect Attendance',
          description: 'No absences this week!',
          time: '1 day ago',
          onTap: () {},
        ),
        const SizedBox(height: 12),
        _UpdateCard(
          icon: Icons.menu_book,
          iconGradient: LinearGradient(
            colors: [Colors.orange.shade500, Colors.red.shade600],
          ),
          title: 'Homework Due Soon',
          description: 'English Essay due tomorrow',
          time: 'Urgent',
          isUrgent: true,
          onTap: () {},
        ),
      ],
    );
  }
}

void _showNotificationsDialog(BuildContext context) {
  showDialog(
    context: context,
    builder: (context) => Dialog(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
      child: Container(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Text(
                  'Notifications',
                  style: TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                GestureDetector(
                  onTap: () => Navigator.pop(context),
                  child: const Icon(Icons.close),
                ),
              ],
            ),
            const SizedBox(height: 20),
            _buildNotificationItem(
              icon: LucideIcons.alertCircle,
              title: 'Pending Fees Due Soon',
              description: 'Your child has pending fees due on Nov 30, 2025',
              color: Colors.red,
            ),
            const SizedBox(height: 12),
            _buildNotificationItem(
              icon: LucideIcons.trophy,
              title: 'New Achievement Unlocked',
              description: 'Your child earned a badge for academic excellence',
              color: Colors.amber,
            ),
            const SizedBox(height: 12),
            _buildNotificationItem(
              icon: LucideIcons.bookOpen,
              title: 'Test Results Published',
              description: 'Math test results are now available',
              color: Colors.blue,
            ),
            const SizedBox(height: 20),
            SizedBox(
              width: double.infinity,
              child: ElevatedButton(
                onPressed: () => Navigator.pop(context),
                style: ElevatedButton.styleFrom(
                  backgroundColor: AppTheme.purple600,
                  padding: const EdgeInsets.symmetric(vertical: 12),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(12),
                  ),
                ),
                child: const Text(
                  'Close',
                  style: TextStyle(
                      color: Colors.white, fontWeight: FontWeight.bold),
                ),
              ),
            ),
          ],
        ),
      ),
    ),
  );
}

Widget _buildNotificationItem({
  required IconData icon,
  required String title,
  required String description,
  required Color color,
}) {
  return Container(
    padding: const EdgeInsets.all(12),
    decoration: BoxDecoration(
      color: color.withOpacity(0.1),
      borderRadius: BorderRadius.circular(12),
      border: Border.all(color: color.withOpacity(0.3)),
    ),
    child: Row(
      children: [
        Container(
          padding: const EdgeInsets.all(8),
          decoration: BoxDecoration(
            color: color.withOpacity(0.2),
            borderRadius: BorderRadius.circular(8),
          ),
          child: Icon(icon, color: color, size: 20),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                title,
                style: const TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                description,
                style: TextStyle(
                  fontSize: 12,
                  color: Colors.grey.shade600,
                ),
              ),
            ],
          ),
        ),
      ],
    ),
  );
}

class _QuickStatCard extends StatelessWidget {
  final IconData icon;
  final String value;
  final String label;
  final String trend;
  final List<Color> colors;

  const _QuickStatCard({
    required this.icon,
    required this.value,
    required this.label,
    required this.trend,
    required this.colors,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      height: 140,
      padding: const EdgeInsets.all(16),
      decoration: AppTheme.cardDecoration(),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Icon(icon, color: Colors.grey.shade600, size: 20),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                value,
                style: const TextStyle(
                  fontSize: 22,
                  fontWeight: FontWeight.bold,
                ),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
              const SizedBox(height: 4),
              Text(
                label,
                style: TextStyle(
                  fontSize: 12,
                  color: Colors.grey.shade600,
                ),
              ),
            ],
          ),
          Row(
            children: [
              Icon(
                trend == 'Due Soon'
                    ? LucideIcons.alertCircle
                    : LucideIcons.trendingUp,
                size: 12,
                color: trend == 'Due Soon'
                    ? Colors.red.shade500
                    : Colors.green.shade500,
              ),
              const SizedBox(width: 4),
              Flexible(
                child: Text(
                  trend,
                  style: TextStyle(
                    fontSize: 11,
                    color: trend == 'Due Soon'
                        ? Colors.red.shade600
                        : Colors.green.shade600,
                    fontWeight: trend == 'Due Soon'
                        ? FontWeight.bold
                        : FontWeight.normal,
                  ),
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _QuickActionCard extends StatelessWidget {
  final IconData icon;
  final String label;
  final Gradient gradient;
  final VoidCallback onTap;

  const _QuickActionCard({
    required this.icon,
    required this.label,
    required this.gradient,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: Container(
        padding: const EdgeInsets.all(20),
        decoration: AppTheme.cardDecoration(),
        child: Column(
          children: [
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                gradient: gradient,
                borderRadius: BorderRadius.circular(16),
                boxShadow: [
                  BoxShadow(
                    color: Colors.black.withOpacity(0.1),
                    blurRadius: 8,
                  ),
                ],
              ),
              child: Icon(icon, color: Colors.white, size: 24),
            ),
            const SizedBox(height: 12),
            Text(
              label,
              style: TextStyle(
                fontSize: 13,
                color: Colors.grey.shade700,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _UpdateCard extends StatelessWidget {
  final IconData icon;
  final Gradient iconGradient;
  final String title;
  final String description;
  final String time;
  final bool isUrgent;
  final VoidCallback onTap;

  const _UpdateCard({
    required this.icon,
    required this.iconGradient,
    required this.title,
    required this.description,
    required this.time,
    this.isUrgent = false,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: Colors.white.withOpacity(0.8),
          borderRadius: BorderRadius.circular(16),
          border: Border.all(
            color: isUrgent
                ? Colors.orange.withOpacity(0.5)
                : Colors.grey.withOpacity(0.2),
            width: isUrgent ? 2 : 1,
          ),
          boxShadow: [
            BoxShadow(
              color: Colors.black.withOpacity(0.05),
              blurRadius: 10,
              offset: const Offset(0, 2),
            ),
          ],
        ),
        child: Row(
          children: [
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                gradient: iconGradient,
                borderRadius: BorderRadius.circular(12),
                boxShadow: [
                  BoxShadow(
                    color: Colors.black.withOpacity(0.1),
                    blurRadius: 8,
                  ),
                ],
              ),
              child: Icon(icon, color: Colors.white, size: 20),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: const TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w600,
                      color: Color(0xFF1F2937),
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    description,
                    style: TextStyle(
                      fontSize: 12,
                      color: Colors.grey.shade600,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    time,
                    style: TextStyle(
                      fontSize: 11,
                      color: isUrgent
                          ? Colors.orange.shade600
                          : Colors.grey.shade500,
                    ),
                  ),
                ],
              ),
            ),
            if (!isUrgent)
              TextButton(
                onPressed: onTap,
                child: const Text('View', style: TextStyle(fontSize: 12)),
              ),
          ],
        ),
      ),
    );
  }
}

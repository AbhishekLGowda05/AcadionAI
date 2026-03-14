import 'package:flutter/material.dart';

class NotificationsScreen extends StatefulWidget {
  final Function(String) onNavigate;

  const NotificationsScreen({super.key, required this.onNavigate});

  @override
  State<NotificationsScreen> createState() => _NotificationsScreenState();
}

class _NotificationsScreenState extends State<NotificationsScreen> {
  String _selectedFilter = 'All';

  final List<Map<String, dynamic>> notifications = [
    {
      'id': 1,
      'type': 'reminder',
      'icon': Icons.warning_amber_rounded,
      'color': 'orange',
      'title': 'Homework Review Pending',
      'message': '12 homework submissions from Class 8-A need to be reviewed',
      'time': '10 mins ago',
      'read': false
    },
    {
      'id': 2,
      'type': 'info',
      'icon': Icons.info_outline,
      'color': 'blue',
      'title': 'Staff Meeting Tomorrow',
      'message': 'All teachers meeting scheduled at 2:00 PM in the staff room',
      'time': '1 hour ago',
      'read': false
    },
    {
      'id': 3,
      'type': 'success',
      'icon': Icons.check_circle_outline,
      'color': 'green',
      'title': 'Attendance Submitted',
      'message': 'Attendance for Class 8-A has been successfully submitted',
      'time': '2 hours ago',
      'read': true
    },
    {
      'id': 4,
      'type': 'message',
      'icon': Icons.message_outlined,
      'color': 'purple',
      'title': 'New Message from Parent',
      'message':
          'Mrs. Sharma sent you a message regarding Ananya\'s performance',
      'time': '3 hours ago',
      'read': false
    },
    {
      'id': 5,
      'type': 'reminder',
      'icon': Icons.calendar_today,
      'color': 'pink',
      'title': 'PTM on Nov 30',
      'message': 'Parent-Teacher Meeting scheduled for next week',
      'time': '1 day ago',
      'read': true
    },
  ];

  Map<String, Map<String, Color>> get colorMap => {
        'orange': {
          'bg': Colors.orange[50]!,
          'border': Colors.orange[200]!,
          'icon': Colors.orange[600]!,
          'iconBg': Colors.orange[100]!,
        },
        'blue': {
          'bg': Colors.blue[50]!,
          'border': Colors.blue[200]!,
          'icon': Colors.blue[600]!,
          'iconBg': Colors.blue[100]!,
        },
        'green': {
          'bg': Colors.green[50]!,
          'border': Colors.green[200]!,
          'icon': Colors.green[600]!,
          'iconBg': Colors.green[100]!,
        },
        'purple': {
          'bg': Colors.purple[50]!,
          'border': Colors.purple[200]!,
          'icon': Colors.purple[600]!,
          'iconBg': Colors.purple[100]!,
        },
        'pink': {
          'bg': Colors.pink[50]!,
          'border': Colors.pink[200]!,
          'icon': Colors.pink[600]!,
          'iconBg': Colors.pink[100]!,
        },
      };

  int get unreadCount =>
      notifications.where((n) => n['read'] == false).length;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.grey[50],
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.only(bottom: 96),
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Header
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Notifications',
                      style: TextStyle(
                        fontSize: 24,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    TextButton(
                      onPressed: () {
                        setState(() {
                          for (var notification in notifications) {
                            notification['read'] = true;
                          }
                        });
                      },
                      child: Text(
                        'Mark all read',
                        style: TextStyle(
                          color: Colors.blue[600],
                          fontSize: 16,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 24),

                // Summary Card
                Container(
                  decoration: BoxDecoration(
                    gradient: const LinearGradient(
                      colors: [Color(0xFF2563EB), Color(0xFF3B82F6)],
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                    ),
                    borderRadius: BorderRadius.circular(24),
                    boxShadow: [
                      BoxShadow(
                        color: Colors.blue.withOpacity(0.3),
                        blurRadius: 20,
                        offset: const Offset(0, 10),
                      ),
                    ],
                  ),
                  padding: const EdgeInsets.all(24),
                  child: Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.all(8),
                        decoration: BoxDecoration(
                          color: Colors.white.withOpacity(0.2),
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: const Icon(
                          Icons.notifications,
                          color: Colors.white,
                          size: 24,
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              '$unreadCount Unread Notifications',
                              style: const TextStyle(
                                color: Colors.white,
                                fontSize: 18,
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                            const SizedBox(height: 4),
                            Text(
                              'Stay updated with important alerts',
                              style: TextStyle(
                                color: Colors.blue[100],
                                fontSize: 14,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 24),

                // Filter Tabs
                SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: Row(
                    children: ['All', 'Unread', 'Reminders', 'Messages']
                        .map((filter) {
                      final isSelected = filter == _selectedFilter;
                      return Padding(
                        padding: const EdgeInsets.only(right: 8),
                        child: FilterChip(
                          label: Text(filter),
                          selected: isSelected,
                          onSelected: (selected) {
                            setState(() {
                              _selectedFilter = filter;
                            });
                          },
                          backgroundColor: Colors.white,
                          selectedColor: Colors.blue[600],
                          labelStyle: TextStyle(
                            color: isSelected ? Colors.white : Colors.grey[600],
                            fontWeight: FontWeight.w600,
                          ),
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(20),
                          ),
                          showCheckmark: false,
                          elevation: isSelected ? 0 : 1,
                          padding: const EdgeInsets.symmetric(
                            horizontal: 12,
                            vertical: 8,
                          ),
                        ),
                      );
                    }).toList(),
                  ),
                ),
                const SizedBox(height: 24),

                // Notifications List
                ...notifications.map((notification) {
                  final colors = colorMap[notification['color'] as String]!;
                  final isRead = notification['read'] as bool;

                  return Container(
                    margin: const EdgeInsets.only(bottom: 12),
                    decoration: BoxDecoration(
                      color: colors['bg'],
                      border: Border.all(
                        color: isRead ? Colors.grey[200]! : colors['border']!,
                        width: isRead ? 1 : 2,
                      ),
                      borderRadius: BorderRadius.circular(24),
                    ),
                    child: Material(
                      color: Colors.transparent,
                      child: InkWell(
                        onTap: () {
                          setState(() {
                            notification['read'] = true;
                          });
                        },
                        borderRadius: BorderRadius.circular(24),
                        child: Padding(
                          padding: const EdgeInsets.all(20),
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Container(
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: colors['iconBg'],
                                  borderRadius: BorderRadius.circular(16),
                                ),
                                child: Icon(
                                  notification['icon'] as IconData,
                                  color: colors['icon'],
                                  size: 24,
                                ),
                              ),
                              const SizedBox(width: 16),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Row(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: [
                                        Expanded(
                                          child: Text(
                                            notification['title'] as String,
                                            style: const TextStyle(
                                              fontSize: 16,
                                              fontWeight: FontWeight.w600,
                                            ),
                                          ),
                                        ),
                                        if (!isRead) ...[
                                          const SizedBox(width: 8),
                                          Container(
                                            width: 8,
                                            height: 8,
                                            margin: const EdgeInsets.only(top: 6),
                                            decoration: BoxDecoration(
                                              color: Colors.blue[600],
                                              shape: BoxShape.circle,
                                            ),
                                          ),
                                        ],
                                      ],
                                    ),
                                    const SizedBox(height: 8),
                                    Text(
                                      notification['message'] as String,
                                      style: TextStyle(
                                        color: Colors.grey[600],
                                        fontSize: 14,
                                      ),
                                    ),
                                    const SizedBox(height: 8),
                                    Text(
                                      notification['time'] as String,
                                      style: TextStyle(
                                        color: Colors.grey[600],
                                        fontSize: 14,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  );
                }),

                // Empty State (shown when no notifications)
                if (notifications.isEmpty)
                  Center(
                    child: Padding(
                      padding: const EdgeInsets.symmetric(vertical: 48),
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Container(
                            width: 80,
                            height: 80,
                            decoration: BoxDecoration(
                              color: Colors.grey[100],
                              shape: BoxShape.circle,
                            ),
                            child: Icon(
                              Icons.notifications_outlined,
                              size: 40,
                              color: Colors.grey[400],
                            ),
                          ),
                          const SizedBox(height: 16),
                          const Text(
                            'No Notifications',
                            style: TextStyle(
                              fontSize: 18,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                          const SizedBox(height: 8),
                          Text(
                            'You\'re all caught up!',
                            style: TextStyle(
                              color: Colors.grey[600],
                              fontSize: 14,
                            ),
                          ),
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
}

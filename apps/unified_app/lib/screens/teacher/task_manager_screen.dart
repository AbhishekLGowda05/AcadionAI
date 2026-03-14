import 'package:flutter/material.dart';
import '../../theme/app_colors.dart';

class UtaskUmanagerScreen extends StatefulWidget {
  final Function(String) onNavigate;

  const UtaskUmanagerScreen({super.key, required this.onNavigate});

  @override
  State<UtaskUmanagerScreen> createState() => _UtaskUmanagerScreenState();
}

class _UtaskUmanagerScreenState extends State<UtaskUmanagerScreen> {
  String _view = 'main';
  int _selectedTaskId = 0;
  final TextEditingController _commentController = TextEditingController();

  final List<Map<String, dynamic>> _tasks = [
    {
      'id': 1,
      'title': 'Make announcement about Sports Day',
      'description':
          'Inform all students about Sports Day on Dec 5th. Practice sessions start from Nov 28th.',
      'assignedBy': 'Principal - Mrs. Gupta',
      'date': '2 hours ago',
      'priority': 'high',
      'status': 'pending',
      'dueDate': 'Nov 26, 2025',
      'comments': [
        {
          'by': 'You',
          'text': 'Will announce in tomorrow morning assembly',
          'time': '1 hour ago'
        },
      ],
    },
    {
      'id': 2,
      'title': 'Collect ₹5 from each student for Teacher\'s Day stamp',
      'description':
          'Please collect ₹5 from each student for the Teacher\'s Day celebration. Keep a record of who has paid.',
      'assignedBy': 'Admin - Mr. Sharma',
      'date': '5 hours ago',
      'priority': 'medium',
      'status': 'in_progress',
      'dueDate': 'Nov 27, 2025',
      'comments': [
        {
          'by': 'You',
          'text': 'Collected from 20 out of 32 students so far',
          'time': '3 hours ago'
        },
      ],
    },
    {
      'id': 3,
      'title': 'Submit mid-term exam question papers',
      'description':
          'Prepare and submit question papers for Mathematics mid-term exam. Follow the syllabus guidelines.',
      'assignedBy': 'HOD - Dr. Verma',
      'date': 'Yesterday',
      'priority': 'high',
      'status': 'completed',
      'dueDate': 'Nov 25, 2025',
      'comments': [
        {
          'by': 'You',
          'text': 'Question papers submitted for review',
          'time': 'Yesterday'
        },
        {
          'by': 'Dr. Verma',
          'text': 'Approved. Thank you!',
          'time': '5 hours ago'
        },
      ],
    },
    {
      'id': 4,
      'title': 'Update student attendance records',
      'description':
          'Please ensure all attendance records for November are updated in the system before month end.',
      'assignedBy': 'Admin - Mr. Sharma',
      'date': '2 days ago',
      'priority': 'low',
      'status': 'in_progress',
      'dueDate': 'Nov 30, 2025',
      'comments': [],
    },
  ];

  @override
  void dispose() {
    _commentController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.gray50,
      body: SafeArea(
        child: _view == 'main' ? _buildMainView() : _buildTaskDetailView(),
      ),
    );
  }

  Widget _buildMainView() {
    final pendingTasks = _tasks.where((t) => t['status'] == 'pending').toList();
    final inProgressTasks =
        _tasks.where((t) => t['status'] == 'in_progress').toList();
    final completedTasks =
        _tasks.where((t) => t['status'] == 'completed').toList();

    return SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(24, 48, 24, 96),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Header
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text(
                'Task Manager',
                style: TextStyle(
                  fontSize: 24,
                  fontWeight: FontWeight.w600,
                  color: Color(0xFF1F2937),
                ),
              ),
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                decoration: BoxDecoration(
                  color: AppColors.blue600.withOpacity(0.1),
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Text(
                  '${_tasks.length} Tasks',
                  style: TextStyle(
                    color: AppColors.blue600,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 24),

          // Summary Cards
          Row(
            children: [
              Expanded(
                child: _buildSummaryCard(
                  'Pending',
                  pendingTasks.length.toString(),
                  Colors.orange,
                  Icons.pending_actions,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: _buildSummaryCard(
                  'In Progress',
                  inProgressTasks.length.toString(),
                  Colors.blue,
                  Icons.access_time,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: _buildSummaryCard(
                  'Completed',
                  completedTasks.length.toString(),
                  Colors.green,
                  Icons.check_circle,
                ),
              ),
            ],
          ),
          const SizedBox(height: 24),

          // Pending Tasks
          if (pendingTasks.isNotEmpty) ...[
            const Text(
              'Pending Tasks',
              style: TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.w600,
                color: Color(0xFF1F2937),
              ),
            ),
            const SizedBox(height: 12),
            ...pendingTasks.map((task) => _buildTaskCard(task)),
            const SizedBox(height: 24),
          ],

          // In Progress Tasks
          if (inProgressTasks.isNotEmpty) ...[
            const Text(
              'In Progress',
              style: TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.w600,
                color: Color(0xFF1F2937),
              ),
            ),
            const SizedBox(height: 12),
            ...inProgressTasks.map((task) => _buildTaskCard(task)),
            const SizedBox(height: 24),
          ],

          // Completed Tasks
          if (completedTasks.isNotEmpty) ...[
            const Text(
              'Completed',
              style: TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.w600,
                color: Color(0xFF1F2937),
              ),
            ),
            const SizedBox(height: 12),
            ...completedTasks.map((task) => _buildTaskCard(task)),
          ],
        ],
      ),
    );
  }

  Widget _buildSummaryCard(
      String label, String count, Color color, IconData icon) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withOpacity(0.05),
            blurRadius: 10,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: Column(
        children: [
          Icon(icon, color: color, size: 28),
          const SizedBox(height: 8),
          Text(
            count,
            style: TextStyle(
              fontSize: 24,
              fontWeight: FontWeight.bold,
              color: color,
            ),
          ),
          const SizedBox(height: 4),
          Text(
            label,
            style: TextStyle(
              fontSize: 12,
              color: Colors.grey.shade600,
            ),
            textAlign: TextAlign.center,
          ),
        ],
      ),
    );
  }

  Widget _buildTaskCard(Map<String, dynamic> task) {
    final isHigh = task['priority'] == 'high';
    final isPending = task['status'] == 'pending';
    final isInProgress = task['status'] == 'in_progress';
    final isCompleted = task['status'] == 'completed';

    Color statusColor = isPending
        ? Colors.orange
        : isInProgress
            ? Colors.blue
            : Colors.green;

    return GestureDetector(
      onTap: () {
        setState(() {
          _selectedTaskId = task['id'];
          _view = 'detail';
        });
      },
      child: Container(
        margin: const EdgeInsets.only(bottom: 12),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(24),
          border: Border(
            left: BorderSide(
              color: isHigh ? Colors.red.shade500 : statusColor,
              width: 4,
            ),
          ),
          boxShadow: [
            BoxShadow(
              color: Colors.black.withOpacity(0.05),
              blurRadius: 10,
              offset: const Offset(0, 2),
            ),
          ],
        ),
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Expanded(
                  child: Text(
                    task['title'],
                    style: TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.w600,
                      decoration:
                          isCompleted ? TextDecoration.lineThrough : null,
                    ),
                  ),
                ),
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                  decoration: BoxDecoration(
                    color: statusColor.withOpacity(0.1),
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Text(
                    isPending
                        ? 'Pending'
                        : isInProgress
                            ? 'In Progress'
                            : 'Completed',
                    style: TextStyle(
                      fontSize: 12,
                      color: statusColor,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Text(
              task['description'],
              style: TextStyle(
                fontSize: 14,
                color: Colors.grey.shade600,
              ),
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Icon(Icons.person_outline,
                    size: 16, color: Colors.grey.shade600),
                const SizedBox(width: 4),
                Expanded(
                  child: Text(
                    task['assignedBy'],
                    style: TextStyle(
                      fontSize: 12,
                      color: Colors.grey.shade600,
                    ),
                  ),
                ),
                Icon(Icons.calendar_today,
                    size: 16, color: Colors.grey.shade600),
                const SizedBox(width: 4),
                Text(
                  task['dueDate'],
                  style: TextStyle(
                    fontSize: 12,
                    color: Colors.grey.shade600,
                  ),
                ),
              ],
            ),
            if (task['comments'].isNotEmpty) ...[
              const SizedBox(height: 8),
              Row(
                children: [
                  Icon(Icons.comment_outlined,
                      size: 16, color: Colors.blue.shade600),
                  const SizedBox(width: 4),
                  Text(
                    '${task['comments'].length} comment${task['comments'].length > 1 ? 's' : ''}',
                    style: TextStyle(
                      fontSize: 12,
                      color: Colors.blue.shade600,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildTaskDetailView() {
    final task = _tasks.firstWhere((t) => t['id'] == _selectedTaskId);
    final isPending = task['status'] == 'pending';
    final isInProgress = task['status'] == 'in_progress';
    final isCompleted = task['status'] == 'completed';

    return Column(
      children: [
        // Header
        Padding(
          padding: const EdgeInsets.fromLTRB(24, 48, 24, 16),
          child: Row(
            children: [
              IconButton(
                onPressed: () {
                  setState(() {
                    _view = 'main';
                  });
                },
                icon: const Icon(Icons.arrow_back),
              ),
              const Expanded(
                child: Text(
                  'Task Details',
                  style: TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            ],
          ),
        ),

        Expanded(
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(24, 0, 24, 96),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Task Info Card
                Container(
                  padding: const EdgeInsets.all(20),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(24),
                    boxShadow: [
                      BoxShadow(
                        color: Colors.black.withOpacity(0.05),
                        blurRadius: 10,
                        offset: const Offset(0, 2),
                      ),
                    ],
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Expanded(
                            child: Text(
                              task['title'],
                              style: const TextStyle(
                                fontSize: 18,
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                          ),
                          if (task['priority'] == 'high')
                            Container(
                              padding: const EdgeInsets.symmetric(
                                  horizontal: 12, vertical: 4),
                              decoration: BoxDecoration(
                                color: Colors.red.shade100,
                                borderRadius: BorderRadius.circular(12),
                              ),
                              child: Text(
                                'High Priority',
                                style: TextStyle(
                                  fontSize: 12,
                                  color: Colors.red.shade700,
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                            ),
                        ],
                      ),
                      const SizedBox(height: 16),
                      Text(
                        task['description'],
                        style: TextStyle(
                          fontSize: 15,
                          color: Colors.grey.shade700,
                          height: 1.5,
                        ),
                      ),
                      const SizedBox(height: 16),
                      Divider(color: Colors.grey.shade200),
                      const SizedBox(height: 16),
                      Row(
                        children: [
                          Icon(Icons.person,
                              size: 20, color: Colors.grey.shade600),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  'Assigned By',
                                  style: TextStyle(
                                    fontSize: 12,
                                    color: Colors.grey.shade600,
                                  ),
                                ),
                                Text(
                                  task['assignedBy'],
                                  style: const TextStyle(
                                    fontSize: 14,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      Row(
                        children: [
                          Icon(Icons.calendar_today,
                              size: 20, color: Colors.grey.shade600),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  'Due Date',
                                  style: TextStyle(
                                    fontSize: 12,
                                    color: Colors.grey.shade600,
                                  ),
                                ),
                                Text(
                                  task['dueDate'],
                                  style: const TextStyle(
                                    fontSize: 14,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 24),

                // Status Update Section
                const Text(
                  'Update Status',
                  style: TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: _buildStatusButton(
                        'Pending',
                        Icons.pending_actions,
                        Colors.orange,
                        isPending,
                        () {
                          setState(() {
                            task['status'] = 'pending';
                          });
                        },
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: _buildStatusButton(
                        'In Progress',
                        Icons.access_time,
                        Colors.blue,
                        isInProgress,
                        () {
                          setState(() {
                            task['status'] = 'in_progress';
                          });
                        },
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: _buildStatusButton(
                        'Completed',
                        Icons.check_circle,
                        Colors.green,
                        isCompleted,
                        () {
                          setState(() {
                            task['status'] = 'completed';
                          });
                        },
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 24),

                // Comments Section
                const Text(
                  'Comments & Updates',
                  style: TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 12),

                // Existing Comments
                if (task['comments'].isNotEmpty)
                  ...task['comments'].map<Widget>((comment) {
                    final isYou = comment['by'] == 'You';
                    return Container(
                      margin: const EdgeInsets.only(bottom: 12),
                      padding: const EdgeInsets.all(16),
                      decoration: BoxDecoration(
                        color: isYou
                            ? AppColors.blue600.withOpacity(0.05)
                            : Colors.white,
                        borderRadius: BorderRadius.circular(16),
                        border: Border.all(
                          color: isYou
                              ? AppColors.blue600.withOpacity(0.2)
                              : Colors.grey.shade200,
                        ),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Icon(
                                isYou
                                    ? Icons.person
                                    : Icons.admin_panel_settings,
                                size: 16,
                                color: isYou
                                    ? AppColors.blue600
                                    : Colors.grey.shade600,
                              ),
                              const SizedBox(width: 6),
                              Text(
                                comment['by'],
                                style: TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.w600,
                                  color: isYou
                                      ? AppColors.blue600
                                      : Colors.grey.shade700,
                                ),
                              ),
                              const Spacer(),
                              Text(
                                comment['time'],
                                style: TextStyle(
                                  fontSize: 12,
                                  color: Colors.grey.shade600,
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 8),
                          Text(
                            comment['text'],
                            style: TextStyle(
                              fontSize: 14,
                              color: Colors.grey.shade700,
                            ),
                          ),
                        ],
                      ),
                    );
                  }).toList(),

                // Add Comment
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: Colors.grey.shade200),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      TextField(
                        controller: _commentController,
                        maxLines: 3,
                        decoration: InputDecoration(
                          hintText: 'Add a comment or progress update...',
                          border: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(12),
                            borderSide: BorderSide(color: Colors.grey.shade300),
                          ),
                          contentPadding: const EdgeInsets.all(12),
                        ),
                      ),
                      const SizedBox(height: 12),
                      SizedBox(
                        width: double.infinity,
                        child: ElevatedButton(
                          onPressed: () {
                            if (_commentController.text.isNotEmpty) {
                              setState(() {
                                task['comments'].add({
                                  'by': 'You',
                                  'text': _commentController.text,
                                  'time': 'Just now',
                                });
                                _commentController.clear();
                              });
                            }
                          },
                          style: ElevatedButton.styleFrom(
                            backgroundColor: AppColors.blue600,
                            padding: const EdgeInsets.symmetric(vertical: 14),
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(12),
                            ),
                          ),
                          child: const Text(
                            'Add Comment',
                            style: TextStyle(
                              color: Colors.white,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildStatusButton(
    String label,
    IconData icon,
    Color color,
    bool isSelected,
    VoidCallback onTap,
  ) {
    return GestureDetector(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 12),
        decoration: BoxDecoration(
          color: isSelected ? color.withOpacity(0.1) : Colors.white,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(
            color: isSelected ? color : Colors.grey.shade300,
            width: isSelected ? 2 : 1,
          ),
        ),
        child: Column(
          children: [
            Icon(
              icon,
              color: isSelected ? color : Colors.grey.shade600,
              size: 24,
            ),
            const SizedBox(height: 4),
            Text(
              label,
              style: TextStyle(
                fontSize: 11,
                fontWeight: isSelected ? FontWeight.w600 : FontWeight.normal,
                color: isSelected ? color : Colors.grey.shade600,
              ),
              textAlign: TextAlign.center,
            ),
          ],
        ),
      ),
    );
  }
}

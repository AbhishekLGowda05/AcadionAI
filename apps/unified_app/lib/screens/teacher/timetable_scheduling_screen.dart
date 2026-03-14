import 'package:flutter/material.dart';

class UtimetableUschedulingScreen extends StatefulWidget {
  final Function(String) onNavigate;

  const UtimetableUschedulingScreen({super.key, required this.onNavigate});

  @override
  State<UtimetableUschedulingScreen> createState() =>
      _UtimetableUschedulingScreenState();
}

class _UtimetableUschedulingScreenState
    extends State<UtimetableUschedulingScreen> {
  String _currentDay = 'Monday';
  final List<String> _days = [
    'Monday',
    'Tuesday',
    'Wednesday',
    'Thursday',
    'Friday'
  ];

  // Mock Data
  final List<Map<String, String>> _todaySchedule = [
    {
      'period': 'Period 1',
      'time': '09:00 - 09:40',
      'subject': 'Mathematics',
      'class': '8-A',
      'room': 'Room 101'
    },
    {
      'period': 'Period 2',
      'time': '09:40 - 10:20',
      'subject': 'Free Period',
      'class': '-',
      'room': '-',
      'isProxy': 'true',
      'proxyFor': 'Science 7-B',
      'proxyTeacher': 'Mr. Sharma'
    },
    {
      'period': 'Period 3',
      'time': '10:40 - 11:20',
      'subject': 'Mathematics',
      'class': '8-B',
      'room': 'Room 102'
    },
    {
      'period': 'Period 4',
      'time': '11:20 - 12:00',
      'subject': 'Mathematics',
      'class': '9-A',
      'room': 'Room 103'
    },
    {
      'period': 'Lunch Break',
      'time': '12:00 - 01:00',
      'subject': 'Break',
      'class': '-',
      'room': '-'
    },
    {
      'period': 'Period 5',
      'time': '01:00 - 01:40',
      'subject': 'Mathematics',
      'class': '8-A',
      'room': 'Room 101'
    },
    {
      'period': 'Period 6',
      'time': '01:40 - 02:20',
      'subject': 'Free Period',
      'class': '-',
      'room': '-'
    },
  ];

  final Map<String, List<Map<String, String>>> _weekSchedule = {
    'Monday': [
      {'period': '1', 'time': '09:00', 'subject': 'Math 8-A', 'room': '101'},
      {
        'period': '2',
        'time': '09:40',
        'subject': 'Free',
        'room': '-',
        'isProxy': 'true',
        'proxyFor': 'Science 7-B'
      },
      {'period': '3', 'time': '10:40', 'subject': 'Math 8-B', 'room': '102'},
      {'period': '4', 'time': '11:20', 'subject': 'Math 9-A', 'room': '103'},
      {'period': '5', 'time': '13:00', 'subject': 'Math 8-A', 'room': '101'},
      {'period': '6', 'time': '13:40', 'subject': 'Free', 'room': '-'},
    ],
    'Tuesday': [
      {'period': '1', 'time': '09:00', 'subject': 'Math 9-A', 'room': '103'},
      {'period': '2', 'time': '09:40', 'subject': 'Math 8-A', 'room': '101'},
      {'period': '3', 'time': '10:40', 'subject': 'Free', 'room': '-'},
      {'period': '4', 'time': '11:20', 'subject': 'Math 8-B', 'room': '102'},
      {'period': '5', 'time': '13:00', 'subject': 'Math 8-A', 'room': '101'},
      {'period': '6', 'time': '13:40', 'subject': 'Math 9-A', 'room': '103'},
    ],
    'Wednesday': [
      {'period': '1', 'time': '09:00', 'subject': 'Math 8-A', 'room': '101'},
      {'period': '2', 'time': '09:40', 'subject': 'Math 8-B', 'room': '102'},
      {'period': '3', 'time': '10:40', 'subject': 'Math 9-A', 'room': '103'},
      {'period': '4', 'time': '11:20', 'subject': 'Free', 'room': '-'},
      {'period': '5', 'time': '13:00', 'subject': 'Math 8-A', 'room': '101'},
      {'period': '6', 'time': '13:40', 'subject': 'Free', 'room': '-'},
    ],
    'Thursday': [
      {'period': '1', 'time': '09:00', 'subject': 'Math 8-B', 'room': '102'},
      {'period': '2', 'time': '09:40', 'subject': 'Math 9-A', 'room': '103'},
      {'period': '3', 'time': '10:40', 'subject': 'Math 8-A', 'room': '101'},
      {'period': '4', 'time': '11:20', 'subject': 'Free', 'room': '-'},
      {'period': '5', 'time': '13:00', 'subject': 'Math 8-B', 'room': '102'},
      {'period': '6', 'time': '13:40', 'subject': 'Math 9-A', 'room': '103'},
    ],
    'Friday': [
      {'period': '1', 'time': '09:00', 'subject': 'Math 9-A', 'room': '103'},
      {'period': '2', 'time': '09:40', 'subject': 'Math 8-A', 'room': '101'},
      {'period': '3', 'time': '10:40', 'subject': 'Math 8-B', 'room': '102'},
      {'period': '4', 'time': '11:20', 'subject': 'Math 8-A', 'room': '101'},
      {'period': '5', 'time': '13:00', 'subject': 'Free', 'room': '-'},
      {'period': '6', 'time': '13:40', 'subject': 'Free', 'room': '-'},
    ],
  };

  void _changeDay(int offset) {
    int currentIndex = _days.indexOf(_currentDay);
    int newIndex = currentIndex + offset;
    if (newIndex >= 0 && newIndex < _days.length) {
      setState(() {
        _currentDay = _days[newIndex];
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.white,
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(24, 24, 24, 96),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'My Timetable',
                style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 24),

              // Today's Schedule Section
              _buildTodaySection(),

              const SizedBox(height: 32),

              // Weekly Timetable Section
              _buildWeeklySection(),

              const SizedBox(height: 24),

              // Summary Stats
              _buildSummaryStats(),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildTodaySection() {
    return Column(
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            const Text(
              "Today's Schedule",
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
            ),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
              child: Row(
                children: [
                  Icon(Icons.calendar_today,
                      size: 18, color: Colors.blue.shade600),
                  const SizedBox(width: 8),
                  Text(
                    '$_currentDay, Nov 25',
                    style: TextStyle(
                        color: Colors.blue.shade600,
                        fontWeight: FontWeight.w600),
                  ),
                ],
              ),
            )
          ],
        ),
        const SizedBox(height: 16),
        ..._todaySchedule.map((slot) => _buildTodayCard(slot)),
      ],
    );
  }

  Widget _buildTodayCard(Map<String, String> slot) {
    bool isBreak = slot['subject'] == 'Break';
    bool isFree = slot['subject'] == 'Free Period';
    bool isProxy = slot['isProxy'] == 'true';

    Color bgColor = isBreak
        ? Colors.grey.shade100
        : isProxy
            ? Colors.orange.shade50
            : isFree
                ? Colors.blue.shade50
                : Colors.white;

    Color? borderColor = isProxy
        ? Colors.orange.shade300
        : (isFree ? Colors.blue.shade200 : null);

    // Icon Logic
    Color iconBg = isBreak
        ? Colors.grey.shade200
        : isProxy
            ? Colors.orange.shade100
            : Colors.blue.shade100;
    Color iconColor = isBreak
        ? Colors.grey.shade600
        : isProxy
            ? Colors.orange.shade700
            : (isFree ? Colors.grey.shade600 : Colors.blue.shade600);

    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: bgColor,
        borderRadius: BorderRadius.circular(24),
        border: borderColor != null ? Border.all(color: borderColor) : null,
        boxShadow: isBreak
            ? null
            : [
                BoxShadow(
                  color: Colors.grey.withOpacity(0.05),
                  blurRadius: 10,
                  offset: const Offset(0, 4),
                )
              ],
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Row(
              children: [
                Container(
                  padding: const EdgeInsets.all(8),
                  decoration: BoxDecoration(
                    color: iconBg,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Icon(Icons.access_time, size: 20, color: iconColor),
                ),
                const SizedBox(width: 12),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      slot['period']!,
                      style: const TextStyle(fontWeight: FontWeight.w600),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      slot['time']!,
                      style:
                          TextStyle(color: Colors.grey.shade600, fontSize: 13),
                    ),
                  ],
                ),
              ],
            ),
          ),
          if (!isBreak && !isFree)
            Column(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Text(
                  slot['subject']!,
                  style: const TextStyle(fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 4),
                Row(
                  children: [
                    Icon(Icons.location_on_outlined,
                        size: 16, color: Colors.grey.shade600),
                    const SizedBox(width: 4),
                    Text(
                      slot['room']!,
                      style:
                          TextStyle(color: Colors.grey.shade600, fontSize: 13),
                    ),
                  ],
                ),
              ],
            ),
          if (isFree && !isProxy)
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
              decoration: BoxDecoration(
                color: Colors.blue.shade100,
                borderRadius: BorderRadius.circular(20),
              ),
              child: Text(
                'Free',
                style: TextStyle(
                    color: Colors.blue.shade600,
                    fontSize: 12,
                    fontWeight: FontWeight.bold),
              ),
            ),
          if (isProxy)
            Column(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                  decoration: BoxDecoration(
                    color: Colors.orange.shade100,
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Text(
                    'Proxy Assigned',
                    style: TextStyle(
                        color: Colors.orange.shade700,
                        fontSize: 12,
                        fontWeight: FontWeight.bold),
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  slot['proxyFor'] ?? '',
                  style: TextStyle(
                      color: Colors.grey.shade700,
                      fontSize: 12,
                      fontWeight: FontWeight.w500),
                ),
              ],
            ),
          if (isBreak)
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
              decoration: BoxDecoration(
                color: Colors.grey.shade200,
                borderRadius: BorderRadius.circular(20),
              ),
              child: Text(
                'Lunch',
                style: TextStyle(
                    color: Colors.grey.shade600,
                    fontSize: 12,
                    fontWeight: FontWeight.bold),
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildWeeklySection() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Weekly Timetable',
          style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
        ),
        const SizedBox(height: 16),

        // Day Selector
        Row(
          children: [
            _NavButton(
              icon: Icons.chevron_left,
              onTap: () => _changeDay(-1),
              enabled: _currentDay != 'Monday',
            ),
            Expanded(
              child: SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.symmetric(horizontal: 8),
                child: Row(
                  children: _days
                      .map((day) => Padding(
                            padding: const EdgeInsets.symmetric(horizontal: 4),
                            child: InkWell(
                              onTap: () => setState(() => _currentDay = day),
                              borderRadius: BorderRadius.circular(24),
                              child: Container(
                                padding: const EdgeInsets.symmetric(
                                    horizontal: 16, vertical: 8),
                                decoration: BoxDecoration(
                                  color: _currentDay == day
                                      ? Colors.blue.shade600
                                      : Colors.white,
                                  borderRadius: BorderRadius.circular(24),
                                  boxShadow: _currentDay == day
                                      ? null
                                      : [
                                          BoxShadow(
                                              color:
                                                  Colors.grey.withOpacity(0.1),
                                              blurRadius: 4,
                                              offset: const Offset(0, 2))
                                        ],
                                ),
                                child: Text(
                                  day,
                                  style: TextStyle(
                                    color: _currentDay == day
                                        ? Colors.white
                                        : Colors.grey.shade600,
                                    fontWeight: FontWeight.w500,
                                  ),
                                ),
                              ),
                            ),
                          ))
                      .toList(),
                ),
              ),
            ),
            _NavButton(
              icon: Icons.chevron_right,
              onTap: () => _changeDay(1),
              enabled: _currentDay != 'Friday',
            ),
          ],
        ),

        const SizedBox(height: 16),

        // Table
        Container(
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(24),
            boxShadow: [
              BoxShadow(
                  color: Colors.grey.withOpacity(0.1),
                  blurRadius: 10,
                  offset: const Offset(0, 4))
            ],
          ),
          clipBehavior: Clip.antiAlias,
          child: Column(
            children: [
              // Table Header
              Container(
                color: Colors.blue.shade600,
                padding:
                    const EdgeInsets.symmetric(vertical: 12, horizontal: 16),
                child: const Row(
                  children: [
                    Expanded(
                        flex: 1,
                        child: Text('Period',
                            style: TextStyle(
                                color: Colors.white,
                                fontWeight: FontWeight.bold))),
                    Expanded(
                        flex: 2,
                        child: Text('Time',
                            style: TextStyle(
                                color: Colors.white,
                                fontWeight: FontWeight.bold))),
                    Expanded(
                        flex: 2,
                        child: Text('Subject',
                            style: TextStyle(
                                color: Colors.white,
                                fontWeight: FontWeight.bold))),
                    Expanded(
                        flex: 1,
                        child: Text('Room',
                            style: TextStyle(
                                color: Colors.white,
                                fontWeight: FontWeight.bold))),
                  ],
                ),
              ),
              // Table Rows
              ..._weekSchedule[_currentDay]!.asMap().entries.map((entry) {
                final slot = entry.value;
                final isFree = slot['subject'] == 'Free';
                final isProxy = slot['isProxy'] == 'true';
                return Container(
                  color: isProxy
                      ? Colors.orange.shade50
                      : (isFree ? Colors.blue.shade50 : Colors.white),
                  padding:
                      const EdgeInsets.symmetric(vertical: 16, horizontal: 16),
                  child: Row(
                    children: [
                      Expanded(flex: 1, child: Text(slot['period']!)),
                      Expanded(
                          flex: 2,
                          child: Text(slot['time']!,
                              style: TextStyle(color: Colors.grey.shade600))),
                      Expanded(
                          flex: 2,
                          child: isProxy
                              ? Align(
                                  alignment: Alignment.centerLeft,
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Container(
                                        padding: const EdgeInsets.symmetric(
                                            horizontal: 10, vertical: 4),
                                        decoration: BoxDecoration(
                                          color: Colors.orange.shade100,
                                          borderRadius:
                                              BorderRadius.circular(12),
                                        ),
                                        child: Text('Proxy Assigned',
                                            style: TextStyle(
                                                fontSize: 12,
                                                color: Colors.orange.shade700,
                                                fontWeight: FontWeight.bold)),
                                      ),
                                      const SizedBox(height: 4),
                                      Text(slot['proxyFor'] ?? '',
                                          style: TextStyle(
                                              fontSize: 11,
                                              color: Colors.grey.shade600)),
                                    ],
                                  ),
                                )
                              : isFree
                                  ? Align(
                                      alignment: Alignment.centerLeft,
                                      child: Container(
                                        padding: const EdgeInsets.symmetric(
                                            horizontal: 10, vertical: 4),
                                        decoration: BoxDecoration(
                                          color: Colors.blue.shade100,
                                          borderRadius:
                                              BorderRadius.circular(12),
                                        ),
                                        child: Text('Free Period',
                                            style: TextStyle(
                                                fontSize: 12,
                                                color: Colors.blue.shade600,
                                                fontWeight: FontWeight.bold)),
                                      ),
                                    )
                                  : Text(slot['subject']!)),
                      Expanded(
                          flex: 1,
                          child: Text(slot['room']!,
                              style: TextStyle(color: Colors.grey.shade600))),
                    ],
                  ),
                );
              }),
              // Lunch Row (Hardcoded footer)
              Container(
                width: double.infinity,
                color: Colors.grey.shade50,
                padding: const EdgeInsets.all(16),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Icon(Icons.access_time,
                        size: 16, color: Colors.grey.shade600),
                    const SizedBox(width: 8),
                    Text('12:00 - 01:00 PM: Lunch Break',
                        style: TextStyle(color: Colors.grey.shade600)),
                  ],
                ),
              ),
            ],
          ),
        ),

        // Legend
        const SizedBox(height: 16),
        Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: Colors.grey.shade50,
            borderRadius: BorderRadius.circular(16),
          ),
          child: Row(
            children: [
              _buildLegendItem(
                  color: Colors.blue.shade100, text: 'Free Period'),
              const SizedBox(width: 16),
              _buildLegendItem(
                  color: Colors.orange.shade100, text: 'Proxy Assigned'),
              const SizedBox(width: 16),
              _buildLegendItem(
                  color: Colors.white, text: 'Class', hasBorder: true),
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildLegendItem(
      {required Color color, required String text, bool hasBorder = false}) {
    return Row(
      children: [
        Container(
          width: 16,
          height: 16,
          decoration: BoxDecoration(
            color: color,
            borderRadius: BorderRadius.circular(4),
            border: hasBorder ? Border.all(color: Colors.grey.shade200) : null,
          ),
        ),
        const SizedBox(width: 8),
        Text(text, style: TextStyle(color: Colors.grey.shade600)),
      ],
    );
  }

  Widget _buildSummaryStats() {
    // Calculate proxy count from today's schedule
    int proxyCount =
        _todaySchedule.where((slot) => slot['isProxy'] == 'true').length;

    return Column(
      children: [
        Row(
          children: [
            _buildStatCard(
                count: '28',
                label: 'Classes/Week',
                colors: [Colors.blue.shade500, Colors.blue.shade600],
                textColor: Colors.blue.shade100),
            const SizedBox(width: 12),
            _buildStatCard(
                count: '3',
                label: 'Classes',
                colors: [Colors.green.shade500, Colors.green.shade600],
                textColor: Colors.green.shade100),
            const SizedBox(width: 12),
            _buildStatCard(
                count: '6',
                label: 'Today',
                colors: [Colors.purple.shade500, Colors.purple.shade600],
                textColor: Colors.purple.shade100),
          ],
        ),
        const SizedBox(height: 16),
        Container(
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(
            gradient: LinearGradient(
              colors: [Colors.orange.shade500, Colors.orange.shade600],
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
            ),
            borderRadius: BorderRadius.circular(24),
            boxShadow: [
              BoxShadow(
                color: Colors.orange.shade300.withOpacity(0.4),
                blurRadius: 12,
                offset: const Offset(0, 4),
              )
            ],
          ),
          child: Row(
            children: [
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: Colors.white.withOpacity(0.2),
                  borderRadius: BorderRadius.circular(16),
                ),
                child:
                    const Icon(Icons.swap_horiz, color: Colors.white, size: 28),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '$proxyCount Proxy Classes Taken',
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 18,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      'This week',
                      style: TextStyle(
                        color: Colors.white.withOpacity(0.8),
                        fontSize: 13,
                      ),
                    ),
                  ],
                ),
              ),
              const Icon(Icons.chevron_right, color: Colors.white, size: 24),
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildStatCard(
      {required String count,
      required String label,
      required List<Color> colors,
      required Color textColor}) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          gradient: LinearGradient(
            colors: colors,
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
          ),
          borderRadius: BorderRadius.circular(24),
          boxShadow: [
            BoxShadow(
              color: colors[0].withOpacity(0.3),
              blurRadius: 8,
              offset: const Offset(0, 4),
            )
          ],
        ),
        child: Column(
          children: [
            Text(
              count,
              style: const TextStyle(
                  color: Colors.white,
                  fontSize: 20,
                  fontWeight: FontWeight.bold),
            ),
            Text(
              label,
              style: TextStyle(color: textColor, fontSize: 12),
              textAlign: TextAlign.center,
            ),
          ],
        ),
      ),
    );
  }
}

class _NavButton extends StatelessWidget {
  final IconData icon;
  final VoidCallback onTap;
  final bool enabled;

  const _NavButton(
      {required this.icon, required this.onTap, required this.enabled});

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: enabled ? onTap : null,
      borderRadius: BorderRadius.circular(12),
      child: Opacity(
        opacity: enabled ? 1.0 : 0.5,
        child: Container(
          padding: const EdgeInsets.all(8),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(12),
            boxShadow: [
              BoxShadow(
                  color: Colors.grey.withOpacity(0.1),
                  blurRadius: 4,
                  offset: const Offset(0, 2))
            ],
          ),
          child: Icon(icon, size: 20, color: Colors.grey.shade700),
        ),
      ),
    );
  }
}

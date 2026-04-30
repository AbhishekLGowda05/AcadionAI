import 'package:flutter/material.dart';
import '../../theme/app_colors.dart';
import '../../theme/app_theme.dart';
import '../../widgets/teacher/gradient_card.dart';

class AchievementsScreen extends StatefulWidget {
  final Function(String) onNavigate;

  const AchievementsScreen({super.key, required this.onNavigate});

  @override
  State<AchievementsScreen> createState() => _AchievementsScreenState();
}

class _AchievementsScreenState extends State<AchievementsScreen> {
  String _view = 'main'; // main, add

  final _achievements = [
    {
      'id': 1,
      'student': 'Ananya Sharma',
      'class': '8-A',
      'rollNo': '12',
      'title': 'First Prize in Mathematics Olympiad',
      'category': 'Academic',
      'date': 'Nov 20, 2024',
      'description': 'Secured 1st position in district level Mathematics Olympiad',
      'avatar': '👩‍🎓'
    },
    {
      'id': 2,
      'student': 'Aarav Kumar',
      'class': '8-A',
      'rollNo': '24',
      'title': 'Best Speaker Award',
      'category': 'Extra-Curricular',
      'date': 'Nov 18, 2024',
      'description': 'Won best speaker award in inter-school debate competition',
      'avatar': '👨‍🎓'
    },
  ];

  final _categories = [
    {'name': 'Academic', 'icon': '📚', 'color': AppColors.blue100, 'count': 12},
    {'name': 'Sports', 'icon': '🏆', 'color': AppColors.green100, 'count': 8},
    {'name': 'Extra-Curricular', 'icon': '🎭', 'color': AppColors.purple100, 'count': 6},
    {'name': 'Discipline', 'icon': '⭐', 'color': AppColors.yellow100, 'count': 4},
  ];

  @override
  Widget build(BuildContext context) {
    if (_view == 'add') {
      return _buildAddView();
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
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Achievements & Awards',
                      style: TextStyle(fontSize: 24, fontWeight: FontWeight.w600),
                    ),
                    FloatingActionButton(
                      onPressed: () => setState(() => _view = 'add'),
                      backgroundColor: AppColors.blue600,
                      child: const Icon(Icons.add, color: AppColors.white),
                    ),
                  ],
                ),
                const SizedBox(height: AppTheme.spacing6),

                // Summary Card
                GradientCard(
                  gradientColors: const [AppColors.yellow600, AppColors.yellow500],
                  child: Column(
                    children: [
                      Row(
                        children: [
                          Container(
                            padding: const EdgeInsets.all(AppTheme.spacing2),
                            decoration: BoxDecoration(
                              color: Colors.white.withOpacity(0.2),
                              borderRadius: BorderRadius.circular(AppTheme.radiusMd),
                            ),
                            child: const Icon(
                              Icons.emoji_events,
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
                                  'Student Achievements',
                                  style: TextStyle(
                                    color: AppColors.white,
                                    fontSize: 20,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                                SizedBox(height: 4),
                                Text(
                                  'Record and celebrate student accomplishments',
                                  style: TextStyle(
                                    color: AppColors.yellow100,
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
                                borderRadius: BorderRadius.circular(AppTheme.radiusLg),
                              ),
                              child: const Column(
                                children: [
                                  Text(
                                    '30',
                                    style: TextStyle(
                                      color: AppColors.white,
                                      fontSize: 20,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                  SizedBox(height: 4),
                                  Text(
                                    'This Month',
                                    style: TextStyle(
                                      color: AppColors.yellow100,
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
                                borderRadius: BorderRadius.circular(AppTheme.radiusLg),
                              ),
                              child: const Column(
                                children: [
                                  Text(
                                    '185',
                                    style: TextStyle(
                                      color: AppColors.white,
                                      fontSize: 20,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                  SizedBox(height: 4),
                                  Text(
                                    'Total',
                                    style: TextStyle(
                                      color: AppColors.yellow100,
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

                // Search
                TextField(
                  decoration: InputDecoration(
                    hintText: 'Search students or achievements...',
                    prefixIcon: const Icon(Icons.search, color: AppColors.gray400),
                    filled: true,
                    fillColor: AppColors.white,
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(AppTheme.radiusLg),
                      borderSide: BorderSide.none,
                    ),
                  ),
                ),
                const SizedBox(height: AppTheme.spacing6),

                // Categories
                const Text(
                  'Categories',
                  style: TextStyle(fontSize: 20, fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: AppTheme.spacing4),
                GridView.builder(
                  shrinkWrap: true,
                  physics: const NeverScrollableScrollPhysics(),
                  gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                    crossAxisCount: 2,
                    crossAxisSpacing: AppTheme.spacing3,
                    mainAxisSpacing: AppTheme.spacing3,
                    childAspectRatio: 2,
                  ),
                  itemCount: _categories.length,
                  itemBuilder: (context, index) {
                    final cat = _categories[index];
                    return Container(
                      padding: const EdgeInsets.all(AppTheme.spacing5),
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
                              color: cat['color'] as Color,
                              borderRadius: BorderRadius.circular(AppTheme.radiusLg),
                            ),
                            child: Text(
                              cat['icon'] as String,
                              style: const TextStyle(fontSize: 24),
                            ),
                          ),
                          const SizedBox(width: AppTheme.spacing3),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: [
                                Text(
                                  cat['name'] as String,
                                  style: const TextStyle(
                                    fontSize: 14,
                                    fontWeight: FontWeight.w500,
                                  ),
                                ),
                                Text(
                                  '${cat['count']} awards',
                                  style: const TextStyle(
                                    color: AppColors.gray600,
                                    fontSize: 12,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    );
                  },
                ),
                const SizedBox(height: AppTheme.spacing6),

                // Recent Achievements
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Recent Achievements',
                      style: TextStyle(fontSize: 20, fontWeight: FontWeight.w600),
                    ),
                    TextButton(
                      onPressed: () {},
                      child: const Text('View All'),
                    ),
                  ],
                ),
                const SizedBox(height: AppTheme.spacing4),
                ..._achievements.map((achievement) => Container(
                      margin: const EdgeInsets.only(bottom: AppTheme.spacing3),
                      padding: const EdgeInsets.all(AppTheme.spacing5),
                      decoration: BoxDecoration(
                        color: AppColors.white,
                        borderRadius: BorderRadius.circular(AppTheme.radius2Xl),
                        boxShadow: AppTheme.shadowSm,
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Container(
                                padding: const EdgeInsets.all(AppTheme.spacing3),
                                decoration: BoxDecoration(
                                  color: AppColors.blue50,
                                  borderRadius: BorderRadius.circular(AppTheme.radiusLg),
                                ),
                                child: Text(
                                  achievement['avatar'] as String,
                                  style: const TextStyle(fontSize: 24),
                                ),
                              ),
                              const SizedBox(width: AppTheme.spacing4),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      achievement['student'] as String,
                                      style: const TextStyle(
                                        fontSize: 16,
                                        fontWeight: FontWeight.w500,
                                      ),
                                    ),
                                    Text(
                                      'Class ${achievement['class']} • Roll No. ${achievement['rollNo']}',
                                      style: const TextStyle(color: AppColors.gray600),
                                    ),
                                  ],
                                ),
                              ),
                              IconButton(
                                onPressed: () {},
                                icon: const Icon(Icons.edit, color: AppColors.blue600),
                              ),
                              IconButton(
                                onPressed: () {},
                                icon: const Icon(Icons.delete, color: AppColors.red600),
                              ),
                            ],
                          ),
                          const SizedBox(height: AppTheme.spacing3),
                          Container(
                            padding: const EdgeInsets.all(AppTheme.spacing4),
                            decoration: BoxDecoration(
                              gradient: const LinearGradient(
                                colors: [AppColors.yellow50, Colors.transparent],
                              ),
                              borderRadius: BorderRadius.circular(AppTheme.radiusLg),
                            ),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Row(
                                  children: [
                                    const Icon(
                                      Icons.emoji_events,
                                      color: AppColors.yellow600,
                                      size: 20,
                                    ),
                                    const SizedBox(width: AppTheme.spacing2),
                                    Expanded(
                                      child: Text(
                                        achievement['title'] as String,
                                        style: const TextStyle(
                                          fontSize: 16,
                                          fontWeight: FontWeight.w500,
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                                const SizedBox(height: AppTheme.spacing2),
                                Text(
                                  achievement['description'] as String,
                                  style: const TextStyle(color: AppColors.gray600),
                                ),
                                const SizedBox(height: AppTheme.spacing2),
                                Row(
                                  children: [
                                    const Icon(
                                      Icons.calendar_today,
                                      size: 16,
                                      color: AppColors.gray600,
                                    ),
                                    const SizedBox(width: 4),
                                    Text(
                                      achievement['date'] as String,
                                      style: const TextStyle(color: AppColors.gray600),
                                    ),
                                    const Text(' • ', style: TextStyle(color: AppColors.gray600)),
                                    Container(
                                      padding: const EdgeInsets.symmetric(
                                        horizontal: AppTheme.spacing3,
                                        vertical: 4,
                                      ),
                                      decoration: BoxDecoration(
                                        color: AppColors.blue100,
                                        borderRadius: BorderRadius.circular(100),
                                      ),
                                      child: Text(
                                        achievement['category'] as String,
                                        style: const TextStyle(
                                          color: AppColors.blue600,
                                          fontSize: 12,
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(height: AppTheme.spacing2),
                          const Row(
                            children: [
                              Icon(
                                Icons.check_circle,
                                size: 16,
                                color: AppColors.green600,
                              ),
                              SizedBox(width: 4),
                              Text(
                                'Synced to Parent App',
                                style: TextStyle(
                                  color: AppColors.green600,
                                  fontSize: 12,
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
      ),
    );
  }

  Widget _buildAddView() {
    return Scaffold(
      backgroundColor: AppColors.gray50,
      appBar: AppBar(
        leading: IconButton(
          onPressed: () => setState(() => _view = 'main'),
          icon: const Icon(Icons.arrow_back),
        ),
        title: const Text('Add Achievement'),
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.only(bottom: 96),
        child: Padding(
          padding: const EdgeInsets.all(AppTheme.spacing6),
          child: Column(
            children: [
              Container(
                padding: const EdgeInsets.all(AppTheme.spacing4),
                decoration: BoxDecoration(
                  color: AppColors.green50,
                  borderRadius: BorderRadius.circular(AppTheme.radius2Xl),
                  border: Border.all(color: AppColors.green200),
                ),
                child: const Row(
                  children: [
                    Icon(Icons.info_outline, color: AppColors.green600),
                    SizedBox(width: AppTheme.spacing3),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Syncs to Parent App',
                            style: TextStyle(fontSize: 16, fontWeight: FontWeight.w500),
                          ),
                          Text(
                            'This achievement will be visible in student profile and parent app',
                            style: TextStyle(color: AppColors.gray600),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: AppTheme.spacing4),
              _buildFormField('Select Student', 'Search and select student...'),
              _buildFormField('Achievement Title', 'e.g., First Prize in Science Fair'),
              _buildFormField('Date', 'Select date'),
              _buildFormField('Description', 'Add details about the achievement...', maxLines: 5),
              const SizedBox(height: AppTheme.spacing4),
              SizedBox(
                width: double.infinity,
                child: ElevatedButton(
                  onPressed: () => setState(() => _view = 'main'),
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
                      Icon(Icons.emoji_events),
                      SizedBox(width: AppTheme.spacing2),
                      Text('Add Achievement'),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildFormField(String label, String hint, {int maxLines = 1}) {
    return Container(
      margin: const EdgeInsets.only(bottom: AppTheme.spacing4),
      padding: const EdgeInsets.all(AppTheme.spacing5),
      decoration: BoxDecoration(
        color: AppColors.white,
        borderRadius: BorderRadius.circular(AppTheme.radius2Xl),
        boxShadow: AppTheme.shadowSm,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w500),
          ),
          const SizedBox(height: AppTheme.spacing2),
          TextField(
            maxLines: maxLines,
            decoration: InputDecoration(
              hintText: hint,
              filled: true,
              fillColor: AppColors.gray50,
              border: OutlineInputBorder(
                borderRadius: BorderRadius.circular(AppTheme.radiusLg),
                borderSide: BorderSide.none,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

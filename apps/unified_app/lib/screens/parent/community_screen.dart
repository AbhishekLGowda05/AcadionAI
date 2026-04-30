import 'package:flutter/material.dart';
import 'package:lucide_icons/lucide_icons.dart';
import '../../theme/app_theme.dart';

class CommunityScreen extends StatefulWidget {
  const CommunityScreen({super.key});

  @override
  State<CommunityScreen> createState() => _CommunityScreenState();
}

class _CommunityScreenState extends State<CommunityScreen> {
  int _selectedTab = 0;
  final TextEditingController _commentController = TextEditingController();
  final FocusNode _commentFocusNode = FocusNode();

  final List<CommunityPost> _classPosts = [
    CommunityPost(
      author: 'Sarah\'s Mom',
      content: 'Great job on the math test! 🎉',
      avatar: '👩',
      likes: 24,
      comments: [
        Comment(
            author: 'Mike\'s Dad',
            avatar: '👨',
            content: 'Congrats! Well done Sarah!',
            timestamp: '1 hour ago'),
        Comment(
            author: 'Emma\'s Mom',
            avatar: '👩‍🦰',
            content: 'Amazing work! Keep it up 🌟',
            timestamp: '45 mins ago'),
        Comment(
            author: 'Teacher Ms. Johnson',
            avatar: '👩‍🏫',
            content: 'Sarah has been working really hard!',
            timestamp: '30 mins ago'),
      ],
      shares: 2,
      timestamp: '2 hours ago',
    ),
    CommunityPost(
      author: 'Mike\'s Dad',
      content:
          'Anyone else\'s kid doing the science project? Looking for ideas!',
      avatar: '👨',
      likes: 12,
      comments: [
        Comment(
            author: 'Lisa\'s Mom',
            avatar: '👩‍🦱',
            content: 'We\'re doing a volcano experiment! Kids love it 🌋',
            timestamp: '2 hours ago'),
        Comment(
            author: 'Tom\'s Dad',
            avatar: '👨‍🦲',
            content: 'Solar system model is always a hit!',
            timestamp: '1 hour ago'),
        Comment(
            author: 'Sarah\'s Mom',
            avatar: '👩',
            content: 'Check out the school library, they have great resources',
            timestamp: '30 mins ago'),
        Comment(
            author: 'Science Teacher',
            avatar: '👨‍🔬',
            content: 'Happy to help! Come see me after class',
            timestamp: '15 mins ago'),
      ],
      shares: 1,
      timestamp: '4 hours ago',
    ),
    CommunityPost(
      author: 'Emma\'s Mom',
      content:
          'School play rehearsals are going great! So proud of all the kids! 🎭',
      avatar: '👩‍🦰',
      likes: 31,
      comments: [
        Comment(
            author: 'Mike\'s Dad',
            avatar: '👨',
            content: 'Can\'t wait to see the performance!',
            timestamp: '3 hours ago'),
        Comment(
            author: 'Drama Teacher',
            avatar: '🎭',
            content: 'They\'re all doing wonderfully!',
            timestamp: '2 hours ago'),
      ],
      shares: 5,
      timestamp: '6 hours ago',
    ),
  ];

  final List<CommunityPost> _schoolPosts = [
    CommunityPost(
      author: 'School Admin',
      content: 'Parent-Teacher Conference is on November 30th. Sign up now!',
      avatar: '🏫',
      likes: 156,
      comments: [
        Comment(
            author: 'Sarah\'s Mom',
            avatar: '👩',
            content: 'Already signed up! Looking forward to it',
            timestamp: '1 day ago'),
        Comment(
            author: 'Mike\'s Dad',
            avatar: '👨',
            content: 'What time slots are available?',
            timestamp: '20 hours ago'),
        Comment(
            author: 'School Admin',
            avatar: '🏫',
            content: 'Check the portal for available slots!',
            timestamp: '19 hours ago'),
      ],
      shares: 38,
      timestamp: '1 day ago',
    ),
    CommunityPost(
      author: 'Sports Coach',
      content: 'Basketball tournament this weekend! Register your child today.',
      avatar: '🏀',
      likes: 89,
      comments: [
        Comment(
            author: 'Tom\'s Dad',
            avatar: '👨‍🦲',
            content: 'Registered! Go team! 🏆',
            timestamp: '1 day ago'),
        Comment(
            author: 'Emma\'s Mom',
            avatar: '👩‍🦰',
            content: 'What time does it start?',
            timestamp: '18 hours ago'),
      ],
      shares: 15,
      timestamp: '1 day ago',
    ),
  ];

  final List<CommunityPost> _generalPosts = [
    CommunityPost(
      author: 'Lisa\'s Mom',
      content:
          'Looking for carpooling partners for after-school activities. Anyone interested?',
      avatar: '👩‍🦱',
      likes: 18,
      comments: [
        Comment(
            author: 'Sarah\'s Mom',
            avatar: '👩',
            content: 'I\'m interested! DM me please',
            timestamp: '3 hours ago'),
        Comment(
            author: 'Tom\'s Dad',
            avatar: '👨‍🦲',
            content: 'Which area are you in?',
            timestamp: '2 hours ago'),
        Comment(
            author: 'Lisa\'s Mom',
            avatar: '👩‍🦱',
            content: 'North sector, near Green Valley',
            timestamp: '1 hour ago'),
      ],
      shares: 4,
      timestamp: '5 hours ago',
    ),
    CommunityPost(
      author: 'Tom\'s Dad',
      content: 'Best lunch box ideas for picky eaters? Need help! 🍱',
      avatar: '👨‍🦲',
      likes: 42,
      comments: [
        Comment(
            author: 'Emma\'s Mom',
            avatar: '👩‍🦰',
            content: 'Try bento boxes with fun shapes!',
            timestamp: '4 hours ago'),
        Comment(
            author: 'Sarah\'s Mom',
            avatar: '👩',
            content: 'My daughter loves when I add fruit kabobs 🍓',
            timestamp: '3 hours ago'),
        Comment(
            author: 'Mike\'s Dad',
            avatar: '👨',
            content: 'Hidden veggies in pasta sauce works for us!',
            timestamp: '2 hours ago'),
        Comment(
            author: 'Nutritionist',
            avatar: '🥗',
            content: 'Happy to share some recipes! Contact me',
            timestamp: '1 hour ago'),
      ],
      shares: 12,
      timestamp: '8 hours ago',
    ),
    CommunityPost(
      author: 'Mike\'s Dad',
      content:
          'Organizing a weekend playdate at the park. Who wants to join? 🎈',
      avatar: '👨',
      likes: 27,
      comments: [
        Comment(
            author: 'Sarah\'s Mom',
            avatar: '👩',
            content: 'Count us in! Which park?',
            timestamp: '5 hours ago'),
        Comment(
            author: 'Lisa\'s Mom',
            avatar: '👩‍🦱',
            content: 'Sounds fun! What time?',
            timestamp: '4 hours ago'),
        Comment(
            author: 'Mike\'s Dad',
            avatar: '👨',
            content: 'Central Park, Saturday 3pm!',
            timestamp: '3 hours ago'),
      ],
      shares: 8,
      timestamp: '10 hours ago',
    ),
  ];

  @override
  void dispose() {
    _commentController.dispose();
    _commentFocusNode.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Container(
        decoration: AppTheme.gradientBackground(),
        child: SafeArea(
          child: Column(
            children: [
              Padding(
                padding: const EdgeInsets.all(20),
                child: Column(
                  children: [
                    Row(
                      children: [
                        IconButton(
                          onPressed: () => Navigator.pop(context),
                          icon: const Icon(LucideIcons.arrowLeft),
                        ),
                        const Text(
                          'Community',
                          style: TextStyle(
                            fontSize: 24,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 20),
                    // Tab buttons
                    Row(
                      children: [
                        Expanded(
                          child: _buildTabButton('Class', 0),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: _buildTabButton('School', 1),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: _buildTabButton('General', 2),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              Expanded(
                child: SingleChildScrollView(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  child: Column(
                    children: [
                      const SizedBox(height: 20),
                      // Posts
                      ...((_selectedTab == 0
                              ? _classPosts
                              : _selectedTab == 1
                                  ? _schoolPosts
                                  : _generalPosts)
                          .map((post) => _buildPostCard(post))),
                      const SizedBox(height: 100),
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

  Widget _buildTabButton(String label, int index) {
    final isSelected = _selectedTab == index;
    return GestureDetector(
      onTap: () => setState(() => _selectedTab = index),
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 12),
        decoration: BoxDecoration(
          color: isSelected ? Colors.white : Colors.transparent,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(
            color: isSelected ? Colors.transparent : Colors.grey.shade300,
          ),
          boxShadow: isSelected
              ? [
                  BoxShadow(
                    color: Colors.black.withOpacity(0.1),
                    blurRadius: 8,
                    offset: const Offset(0, 2),
                  ),
                ]
              : null,
        ),
        child: Center(
          child: Text(
            label,
            style: TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.bold,
              color: isSelected ? AppTheme.purple600 : Colors.grey.shade600,
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildPostCard(CommunityPost post) {
    return Container(
      margin: const EdgeInsets.only(bottom: 16),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withOpacity(0.1),
            blurRadius: 8,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Post Header
          Row(
            children: [
              Text(post.avatar, style: const TextStyle(fontSize: 32)),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      post.author,
                      style: const TextStyle(
                        fontSize: 14,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    Text(
                      post.timestamp,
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
          const SizedBox(height: 12),
          // Post Content
          Text(
            post.content,
            style: const TextStyle(
              fontSize: 14,
              height: 1.5,
            ),
          ),
          const SizedBox(height: 16),
          // Engagement Buttons
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceAround,
            children: [
              _buildEngagementButton(
                  LucideIcons.heart, '${post.likes}', Colors.red),
              _buildEngagementButton(LucideIcons.messageCircle,
                  '${post.comments.length}', Colors.blue),
              _buildEngagementButton(
                  LucideIcons.share2, '${post.shares}', Colors.green),
            ],
          ),
          // Comments Section
          if (post.comments.isNotEmpty) ...[
            const SizedBox(height: 16),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.grey.shade50,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Comments',
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.bold,
                      color: Colors.grey.shade700,
                    ),
                  ),
                  const SizedBox(height: 8),
                  ...post.comments.map((comment) => _buildComment(comment)),
                ],
              ),
            ),
          ],
          // Add Comment Box
          const SizedBox(height: 12),
          Row(
            children: [
              const Text('👤', style: TextStyle(fontSize: 24)),
              const SizedBox(width: 8),
              Expanded(
                child: TextField(
                  controller: _commentController,
                  focusNode: _commentFocusNode,
                  decoration: InputDecoration(
                    hintText: 'Add a comment...',
                    hintStyle: TextStyle(
                      fontSize: 13,
                      color: Colors.grey.shade500,
                    ),
                    filled: true,
                    fillColor: Colors.grey.shade100,
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(20),
                      borderSide: BorderSide.none,
                    ),
                    contentPadding: const EdgeInsets.symmetric(
                      horizontal: 16,
                      vertical: 10,
                    ),
                    suffixIcon: IconButton(
                      onPressed: () {
                        if (_commentController.text.trim().isNotEmpty) {
                          setState(() {
                            post.comments.insert(
                              0,
                              Comment(
                                author: 'You',
                                avatar: '👤',
                                content: _commentController.text,
                                timestamp: 'Just now',
                              ),
                            );
                            _commentController.clear();
                            _commentFocusNode.unfocus();
                          });
                        }
                      },
                      icon: Container(
                        padding: const EdgeInsets.all(6),
                        decoration: BoxDecoration(
                          gradient: AppTheme.purpleGradient(),
                          shape: BoxShape.circle,
                        ),
                        child: const Icon(
                          LucideIcons.send,
                          color: Colors.white,
                          size: 16,
                        ),
                      ),
                    ),
                  ),
                  style: const TextStyle(fontSize: 13),
                  maxLines: 1,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildComment(Comment comment) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(comment.avatar, style: const TextStyle(fontSize: 20)),
          const SizedBox(width: 8),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Text(
                      comment.author,
                      style: const TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(width: 6),
                    Text(
                      comment.timestamp,
                      style: TextStyle(
                        fontSize: 10,
                        color: Colors.grey.shade500,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 2),
                Text(
                  comment.content,
                  style: const TextStyle(
                    fontSize: 12,
                    height: 1.3,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildEngagementButton(IconData icon, String count, Color color) {
    return Row(
      children: [
        Icon(icon, size: 18, color: color),
        const SizedBox(width: 4),
        Text(
          count,
          style: TextStyle(
            fontSize: 12,
            color: Colors.grey.shade600,
          ),
        ),
      ],
    );
  }
}

class CommunityPost {
  final String author;
  final String content;
  final String avatar;
  final int likes;
  final List<Comment> comments;
  final int shares;
  final String timestamp;

  CommunityPost({
    required this.author,
    required this.content,
    required this.avatar,
    required this.likes,
    required this.comments,
    required this.shares,
    required this.timestamp,
  });
}

class Comment {
  final String author;
  final String avatar;
  final String content;
  final String timestamp;

  Comment({
    required this.author,
    required this.avatar,
    required this.content,
    required this.timestamp,
  });
}

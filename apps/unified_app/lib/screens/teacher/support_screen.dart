import 'package:flutter/material.dart';

class UsupportScreen extends StatefulWidget {
  final Function(String) onNavigate;

  const UsupportScreen({super.key, required this.onNavigate});

  @override
  State<UsupportScreen> createState() => _UsupportScreenState();
}

class _UsupportScreenState extends State<UsupportScreen> {
  // State to manage current view: 'main', 'create', 'ticket'
  String _view = 'main';

  // Mock Data
  final List<Map<String, dynamic>> tickets = [
    {
      'id': 1,
      'title': 'Grade entry not saving',
      'status': 'open',
      'priority': 'high',
      'date': 'Nov 22, 2024',
      'category': 'Technical'
    },
    {
      'id': 2,
      'title': 'Unable to upload resources',
      'status': 'in-progress',
      'priority': 'medium',
      'date': 'Nov 20, 2024',
      'category': 'Technical'
    },
    {
      'id': 3,
      'title': 'Question about attendance marking',
      'status': 'resolved',
      'priority': 'low',
      'date': 'Nov 18, 2024',
      'category': 'General'
    },
  ];

  final List<Map<String, String>> faqs = [
    {
      'q': 'How do I mark attendance for multiple classes?',
      'a':
          'Go to Attendance Management and select the class. You can use bulk marking options.'
    },
    {
      'q': 'How to create and assign homework?',
      'a':
          'Navigate to Homework & Assignments, click the + button, fill in details and submit.'
    },
    {
      'q': 'Can I edit grades after submission?',
      'a':
          'Yes, you can edit grades within 24 hours of submission. After that, contact admin.'
    },
    {
      'q': 'How do I communicate with parents?',
      'a':
          'Use the Task Manager module to track and manage tasks assigned by the admin.'
    },
  ];

  // Helper for Colors
  Color _getPriorityColorBg(String priority) {
    switch (priority) {
      case 'high':
        return Colors.red.shade100;
      case 'medium':
        return Colors.orange.shade100;
      default:
        return Colors.grey.shade100;
    }
  }

  Color _getPriorityColorText(String priority) {
    switch (priority) {
      case 'high':
        return Colors.red.shade700;
      case 'medium':
        return Colors.orange.shade700;
      default:
        return Colors.grey.shade700;
    }
  }

  Color _getStatusColorBg(String status) {
    switch (status) {
      case 'open':
        return Colors.orange.shade100;
      case 'in-progress':
        return Colors.blue.shade100;
      default:
        return Colors.green.shade100;
    }
  }

  Color _getStatusColorText(String status) {
    switch (status) {
      case 'open':
        return Colors.orange.shade700;
      case 'in-progress':
        return Colors.blue.shade700;
      default:
        return Colors.green.shade700;
    }
  }

  @override
  Widget build(BuildContext context) {
    // WillPopScope handles Android back button to navigate views internally first
    return PopScope(
      canPop: _view == 'main',
      onPopInvoked: (didPop) {
        if (!didPop && _view != 'main') {
          setState(() => _view = 'main');
        }
      },
      child: Scaffold(
        backgroundColor: Colors.white,
        body: SafeArea(
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(24, 24, 24, 96),
            child: _buildCurrentView(),
          ),
        ),
      ),
    );
  }

  Widget _buildCurrentView() {
    if (_view == 'create') return _buildCreateView();
    if (_view == 'ticket') return _buildTicketView();
    return _buildMainView();
  }

  // --- View: Main ---
  Widget _buildMainView() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // Header
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            const Text(
              'Support & Help',
              style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
            ),
            InkWell(
              onTap: () => setState(() => _view = 'create'),
              borderRadius: BorderRadius.circular(16),
              child: Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: Colors.blue.shade600,
                  borderRadius: BorderRadius.circular(16),
                  boxShadow: [
                    BoxShadow(
                        color: Colors.blue.withOpacity(0.3),
                        blurRadius: 8,
                        offset: const Offset(0, 4))
                  ],
                ),
                child: const Icon(Icons.add, color: Colors.white),
              ),
            ),
          ],
        ),
        const SizedBox(height: 24),

        // Quick Help Banner
        Container(
          padding: const EdgeInsets.all(24),
          decoration: BoxDecoration(
            gradient: LinearGradient(
              colors: [Colors.blue.shade600, Colors.blue.shade500],
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
            ),
            borderRadius: BorderRadius.circular(24),
            boxShadow: [
              BoxShadow(
                  color: Colors.blue.withOpacity(0.3),
                  blurRadius: 10,
                  offset: const Offset(0, 4))
            ],
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('Need Help?',
                  style: TextStyle(
                      color: Colors.white,
                      fontSize: 18,
                      fontWeight: FontWeight.bold)),
              const SizedBox(height: 8),
              Text('Browse FAQs or raise a support ticket',
                  style: TextStyle(color: Colors.blue.shade100)),
              const SizedBox(height: 16),
              Row(
                children: [
                  Expanded(
                    child: _GlassButton(
                      text: 'New Ticket',
                      onTap: () => setState(() => _view = 'create'),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: _GlassButton(text: 'Chat Support', onTap: () {}),
                  ),
                ],
              ),
            ],
          ),
        ),

        const SizedBox(height: 24),

        // Search Bar
        Container(
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(16),
            boxShadow: [
              BoxShadow(
                  color: Colors.grey.withOpacity(0.1),
                  blurRadius: 4,
                  offset: const Offset(0, 2))
            ],
            border: Border.all(color: Colors.grey.shade100),
          ),
          child: TextField(
            decoration: InputDecoration(
              hintText: 'Search for help...',
              prefixIcon: Icon(Icons.search, color: Colors.grey.shade400),
              border: InputBorder.none,
              contentPadding: const EdgeInsets.symmetric(vertical: 16),
            ),
          ),
        ),

        const SizedBox(height: 24),

        // Your Tickets
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            const Text('Your Tickets',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
            TextButton(
              onPressed: () {},
              child:
                  const Text('View All', style: TextStyle(color: Colors.blue)),
            )
          ],
        ),
        const SizedBox(height: 8),
        ...tickets.map((ticket) => _TicketCard(
              ticket: ticket,
              onTap: () => setState(() => _view = 'ticket'),
              bg: _getPriorityColorBg,
              text: _getPriorityColorText,
              statusBg: _getStatusColorBg,
              statusText: _getStatusColorText,
            )),

        const SizedBox(height: 24),

        // FAQs
        const Text('Frequently Asked Questions',
            style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
        const SizedBox(height: 16),
        ...faqs.map((faq) => _FaqItem(faq: faq)),

        const SizedBox(height: 24),

        // Contact Info
        Container(
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(
            color: Colors.blue.shade50,
            borderRadius: BorderRadius.circular(24),
            border: Border.all(color: Colors.blue.shade200),
          ),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(Icons.error_outline, color: Colors.blue.shade600),
              const SizedBox(width: 12),
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Need Immediate Help?',
                      style: TextStyle(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 4),
                  Text('Contact our support team',
                      style: TextStyle(color: Colors.grey.shade600)),
                  const SizedBox(height: 8),
                  Text('📧 support@acadonai.com',
                      style: TextStyle(color: Colors.blue.shade600)),
                  Text('📞 +91 1800-123-456',
                      style: TextStyle(color: Colors.blue.shade600)),
                ],
              )
            ],
          ),
        ),
      ],
    );
  }

  // --- View: Create Ticket ---
  Widget _buildCreateView() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _buildNavHeader('Raise Support Ticket'),
        const SizedBox(height: 24),
        _FormContainer(
          label: 'Category',
          child: DropdownButtonFormField<String>(
            value: 'Technical Issue',
            decoration: _inputDecoration(),
            items: [
              'Technical Issue',
              'General Query',
              'Feature Request',
              'Bug Report',
              'Other'
            ].map((e) => DropdownMenuItem(value: e, child: Text(e))).toList(),
            onChanged: (val) {},
          ),
        ),
        _FormContainer(
          label: 'Priority',
          child: Row(
            children: [
              Expanded(
                  child: _PriorityButton(
                      label: 'High',
                      color: Colors.red.shade100,
                      textColor: Colors.red.shade600)),
              const SizedBox(width: 8),
              Expanded(
                  child: _PriorityButton(
                      label: 'Medium',
                      color: Colors.grey.shade100,
                      textColor: Colors.grey.shade600)),
              const SizedBox(width: 8),
              Expanded(
                  child: _PriorityButton(
                      label: 'Low',
                      color: Colors.grey.shade100,
                      textColor: Colors.grey.shade600)),
            ],
          ),
        ),
        _FormContainer(
          label: 'Subject',
          child: TextField(
            decoration:
                _inputDecoration(hint: 'Brief description of the issue...'),
          ),
        ),
        _FormContainer(
          label: 'Description',
          child: TextField(
            maxLines: 6,
            decoration:
                _inputDecoration(hint: 'Provide detailed information...'),
          ),
        ),
        _FormContainer(
          label: 'Attach Screenshot (optional)',
          child: Container(
            padding: const EdgeInsets.all(32),
            decoration: BoxDecoration(
              border: Border.all(
                  color: Colors.grey.shade300,
                  style: BorderStyle
                      .solid), // Dashed border requires custom painter in Flutter, solid for simplicity
              borderRadius: BorderRadius.circular(16),
            ),
            child: Center(
              child: Column(
                children: [
                  Icon(Icons.image_outlined,
                      size: 48, color: Colors.grey.shade400),
                  const SizedBox(height: 12),
                  Text('Tap to upload image',
                      style: TextStyle(color: Colors.grey.shade600)),
                ],
              ),
            ),
          ),
        ),
        const SizedBox(height: 12),
        SizedBox(
          width: double.infinity,
          child: ElevatedButton(
            onPressed: () {},
            style: ElevatedButton.styleFrom(
              backgroundColor: Colors.blue.shade600,
              foregroundColor: Colors.white,
              padding: const EdgeInsets.all(16),
              shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(16)),
              elevation: 4,
            ),
            child: const Text('Submit Ticket',
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
          ),
        ),
      ],
    );
  }

  // --- View: Ticket Details ---
  Widget _buildTicketView() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            IconButton(
              onPressed: () => setState(() => _view = 'main'),
              icon: const Icon(Icons.arrow_back),
              padding: EdgeInsets.zero,
              constraints: const BoxConstraints(),
            ),
            const SizedBox(width: 16),
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Ticket Details',
                    style:
                        TextStyle(fontSize: 20, fontWeight: FontWeight.bold)),
                Text('Ticket #TKT-001',
                    style: TextStyle(color: Colors.grey.shade600)),
              ],
            ),
          ],
        ),
        const SizedBox(height: 24),

        // Ticket Info Card
        Container(
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(24),
            boxShadow: [
              BoxShadow(
                  color: Colors.grey.withOpacity(0.1),
                  blurRadius: 4,
                  offset: const Offset(0, 2))
            ],
            border: Border.all(color: Colors.grey.shade100),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text('Grade entry not saving',
                            style: TextStyle(
                                fontSize: 18, fontWeight: FontWeight.bold)),
                        const SizedBox(height: 4),
                        Text('Category: Technical Issue',
                            style: TextStyle(
                                color: Colors.grey.shade600, fontSize: 13)),
                        Text('Created: Nov 22, 2024 at 10:30 AM',
                            style: TextStyle(
                                color: Colors.grey.shade600, fontSize: 13)),
                      ],
                    ),
                  ),
                  Column(
                    children: [
                      _Badge(
                          text: 'High',
                          bgColor: Colors.red.shade100,
                          textColor: Colors.red.shade600),
                      const SizedBox(height: 4),
                      _Badge(
                          text: 'Open',
                          bgColor: Colors.orange.shade100,
                          textColor: Colors.orange.shade600),
                    ],
                  )
                ],
              ),
              const SizedBox(height: 16),
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: Colors.grey.shade50,
                  borderRadius: BorderRadius.circular(16),
                ),
                child: Text(
                  'When I try to save marks for Class 8-A Mathematics exam, the system shows a loading spinner but doesn\'t save the data. This has been happening since yesterday.',
                  style: TextStyle(color: Colors.grey.shade600),
                ),
              )
            ],
          ),
        ),

        const SizedBox(height: 24),

        // Response Card
        Container(
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(
            color: Colors.blue.shade50,
            borderRadius: BorderRadius.circular(24),
            border: Border.all(color: Colors.blue.shade200),
          ),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                padding: const EdgeInsets.all(8),
                decoration: BoxDecoration(
                  color: Colors.blue.shade100,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Icon(Icons.chat_bubble_outline,
                    color: Colors.blue.shade600, size: 20),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Support Team Response',
                        style: TextStyle(fontWeight: FontWeight.bold)),
                    const SizedBox(height: 8),
                    Text(
                      'Thank you for reporting this issue. Our technical team is investigating the problem. We\'ll update you within 24 hours with a solution.',
                      style: TextStyle(color: Colors.grey.shade600),
                    ),
                    const SizedBox(height: 8),
                    Text('Nov 22, 2024 at 2:15 PM',
                        style: TextStyle(
                            color: Colors.grey.shade600, fontSize: 12)),
                  ],
                ),
              ),
            ],
          ),
        ),

        const SizedBox(height: 24),

        // Add Comment
        Container(
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(24),
            boxShadow: [
              BoxShadow(
                  color: Colors.grey.withOpacity(0.1),
                  blurRadius: 4,
                  offset: const Offset(0, 2))
            ],
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('Add Comment',
                  style: TextStyle(fontWeight: FontWeight.bold)),
              const SizedBox(height: 8),
              TextField(
                maxLines: 4,
                decoration:
                    _inputDecoration(hint: 'Add additional information...'),
              ),
              const SizedBox(height: 16),
              SizedBox(
                width: double.infinity,
                child: ElevatedButton(
                  onPressed: () {},
                  style: ElevatedButton.styleFrom(
                    backgroundColor: Colors.blue.shade600,
                    foregroundColor: Colors.white,
                    padding: const EdgeInsets.all(12),
                    shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(16)),
                  ),
                  child: const Text('Send Comment',
                      style: TextStyle(fontWeight: FontWeight.bold)),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  // --- Shared Components ---

  Widget _buildNavHeader(String title) {
    return Row(
      children: [
        IconButton(
          onPressed: () => setState(() => _view = 'main'),
          icon: const Icon(Icons.arrow_back),
        ),
        const SizedBox(width: 8),
        Text(title,
            style: const TextStyle(fontSize: 20, fontWeight: FontWeight.bold)),
      ],
    );
  }

  InputDecoration _inputDecoration({String? hint}) {
    return InputDecoration(
      hintText: hint,
      filled: true,
      fillColor: Colors.grey.shade50,
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: BorderSide.none,
      ),
      contentPadding: const EdgeInsets.all(16),
    );
  }
}

// --- Micro Widgets ---

class _GlassButton extends StatelessWidget {
  final String text;
  final VoidCallback onTap;

  const _GlassButton({required this.text, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 12),
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: Colors.white.withOpacity(0.2),
          borderRadius: BorderRadius.circular(16),
        ),
        child: Text(text,
            style: const TextStyle(
                color: Colors.white, fontWeight: FontWeight.w600)),
      ),
    );
  }
}

class _TicketCard extends StatelessWidget {
  final Map<String, dynamic> ticket;
  final VoidCallback onTap;
  final Function(String) bg;
  final Function(String) text;
  final Function(String) statusBg;
  final Function(String) statusText;

  const _TicketCard({
    required this.ticket,
    required this.onTap,
    required this.bg,
    required this.text,
    required this.statusBg,
    required this.statusText,
  });

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onTap,
      child: Container(
        margin: const EdgeInsets.only(bottom: 12),
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(24),
          boxShadow: [
            BoxShadow(
                color: Colors.grey.withOpacity(0.1),
                blurRadius: 4,
                offset: const Offset(0, 2))
          ],
          border: Border.all(color: Colors.grey.shade100),
        ),
        child: Column(
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(ticket['title'],
                          style: const TextStyle(fontWeight: FontWeight.w600)),
                      const SizedBox(height: 4),
                      Text(
                        '${ticket['category']} • ${ticket['date']}',
                        style: TextStyle(
                            color: Colors.grey.shade600, fontSize: 13),
                      ),
                    ],
                  ),
                ),
                Icon(Icons.chevron_right, color: Colors.grey.shade400),
              ],
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                _Badge(
                  text: ticket['priority'].toString().toUpperCase(),
                  bgColor: bg(ticket['priority']),
                  textColor: text(ticket['priority']),
                ),
                const SizedBox(width: 8),
                _Badge(
                  text: ticket['status'].toString().toUpperCase(),
                  bgColor: statusBg(ticket['status']),
                  textColor: statusText(ticket['status']),
                ),
              ],
            )
          ],
        ),
      ),
    );
  }
}

class _Badge extends StatelessWidget {
  final String text;
  final Color bgColor;
  final Color textColor;

  const _Badge(
      {required this.text, required this.bgColor, required this.textColor});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
      decoration: BoxDecoration(
        color: bgColor,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Text(
        text,
        style: TextStyle(
            color: textColor, fontSize: 12, fontWeight: FontWeight.bold),
      ),
    );
  }
}

class _FaqItem extends StatelessWidget {
  final Map<String, String> faq;

  const _FaqItem({required this.faq});

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(24),
        boxShadow: [
          BoxShadow(
              color: Colors.grey.withOpacity(0.1),
              blurRadius: 4,
              offset: const Offset(0, 2))
        ],
        border: Border.all(color: Colors.grey.shade100),
      ),
      child: Theme(
        data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
        child: ExpansionTile(
          tilePadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 8),
          leading: Icon(Icons.help_outline, color: Colors.blue.shade600),
          title: Text(faq['q']!,
              style:
                  const TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
          childrenPadding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
          children: [
            Align(
              alignment: Alignment.centerLeft,
              child: Text(faq['a']!,
                  style: TextStyle(color: Colors.grey.shade600)),
            ),
          ],
        ),
      ),
    );
  }
}

class _FormContainer extends StatelessWidget {
  final String label;
  final Widget child;

  const _FormContainer({required this.label, required this.child});

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 16),
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(24),
        boxShadow: [
          BoxShadow(
              color: Colors.grey.withOpacity(0.1),
              blurRadius: 4,
              offset: const Offset(0, 2))
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: const TextStyle(fontWeight: FontWeight.w500)),
          const SizedBox(height: 8),
          child,
        ],
      ),
    );
  }
}

class _PriorityButton extends StatelessWidget {
  final String label;
  final Color color;
  final Color textColor;

  const _PriorityButton(
      {required this.label, required this.color, required this.textColor});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(12),
      alignment: Alignment.center,
      decoration: BoxDecoration(
        color: color,
        borderRadius: BorderRadius.circular(16),
      ),
      child: Text(label,
          style: TextStyle(color: textColor, fontWeight: FontWeight.w600)),
    );
  }
}

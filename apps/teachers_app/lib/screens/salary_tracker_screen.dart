import 'package:flutter/material.dart';

class UsalaryUtrackerScreen extends StatefulWidget {
  final Function(String) onNavigate;

  const UsalaryUtrackerScreen({super.key, required this.onNavigate});

  @override
  State<UsalaryUtrackerScreen> createState() => _UsalaryUtrackerScreenState();
}

class _UsalaryUtrackerScreenState extends State<UsalaryUtrackerScreen> {
  // ignore: unused_field
  final String _selectedMonth = 'November 2024';

  // Mock Data
  final List<Map<String, String>> salaryHistory = [
    {
      'month': 'November 2024',
      'amount': '₹65,000',
      'status': 'Credited',
      'date': 'Nov 1, 2024',
      'deductions': '₹5,000'
    },
    {
      'month': 'October 2024',
      'amount': '₹65,000',
      'status': 'Credited',
      'date': 'Oct 1, 2024',
      'deductions': '₹5,000'
    },
    {
      'month': 'September 2024',
      'amount': '₹65,000',
      'status': 'Credited',
      'date': 'Sep 1, 2024',
      'deductions': '₹5,000'
    },
  ];

  final Map<String, String> currentSalary = {
    'gross': '₹70,000',
    'deductions': '₹5,000',
    'net': '₹65,000',
    'basicPay': '₹50,000',
    'allowances': '₹20,000',
  };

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
                'Salary Tracker',
                style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 24),

              // Current Salary Card
              _buildCurrentSalaryCard(),

              const SizedBox(height: 24),

              // Salary Breakdown
              _buildSalaryBreakdown(),

              const SizedBox(height: 24),

              // Download Payslip Button
              _buildDownloadPayslipButton(),

              const SizedBox(height: 24),

              // Salary History
              const Text(
                'Salary History',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 16),
              ...salaryHistory.map((record) => _buildHistoryItem(record)),

              const SizedBox(height: 24),

              // Summary Stats Grid
              Row(
                children: [
                  Expanded(
                    child: _buildGradientStatCard(
                      icon: Icons.trending_up,
                      value: '₹7,80,000',
                      label: 'YTD Income',
                      colors: [Colors.blue.shade500, Colors.blue.shade600],
                      textColor: Colors.blue.shade100,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: _buildGradientStatCard(
                      icon: Icons.description,
                      value: '12',
                      label: 'Payslips',
                      colors: [Colors.purple.shade500, Colors.purple.shade600],
                      textColor: Colors.purple.shade100,
                    ),
                  ),
                ],
              ),

              const SizedBox(height: 24),

              // Tax Information
              _buildTaxInfoCard(),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildCurrentSalaryCard() {
    return Container(
      padding: const EdgeInsets.all(24),
      decoration: BoxDecoration(
        gradient: LinearGradient(
          colors: [Colors.green.shade600, Colors.green.shade500],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(24),
        boxShadow: [
          BoxShadow(
            color: Colors.green.withOpacity(0.3),
            blurRadius: 10,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: Column(
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                padding: const EdgeInsets.all(8),
                decoration: BoxDecoration(
                  color: Colors.white.withOpacity(0.2),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: const Icon(Icons.attach_money,
                    color: Colors.white, size: 24),
              ),
              const SizedBox(width: 12),
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Net Salary (November 2024)',
                      style: TextStyle(color: Colors.green.shade100)),
                  const SizedBox(height: 4),
                  Text(
                    currentSalary['net']!,
                    style: const TextStyle(
                        color: Colors.white,
                        fontSize: 32,
                        fontWeight: FontWeight.bold,
                        height: 1.0),
                  ),
                ],
              ),
            ],
          ),
          const SizedBox(height: 24),
          Row(
            children: [
              Expanded(
                child: Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: Colors.white.withOpacity(0.2),
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('Gross Pay',
                          style: TextStyle(
                              color: Colors.green.shade100, fontSize: 13)),
                      const SizedBox(height: 4),
                      Text(currentSalary['gross']!,
                          style: const TextStyle(
                              color: Colors.white,
                              fontWeight: FontWeight.bold)),
                    ],
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: Colors.white.withOpacity(0.2),
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('Deductions',
                          style: TextStyle(
                              color: Colors.green.shade100, fontSize: 13)),
                      const SizedBox(height: 4),
                      Text(currentSalary['deductions']!,
                          style: const TextStyle(
                              color: Colors.white,
                              fontWeight: FontWeight.bold)),
                    ],
                  ),
                ),
              ),
            ],
          )
        ],
      ),
    );
  }

  Widget _buildSalaryBreakdown() {
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(24),
        boxShadow: [
          BoxShadow(
              color: Colors.grey.withOpacity(0.1),
              blurRadius: 4,
              offset: const Offset(0, 2)),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Salary Breakdown',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
          const SizedBox(height: 16),
          _buildBreakdownRow('Basic Pay', currentSalary['basicPay']!,
              Colors.grey.shade50, null),
          const SizedBox(height: 12),
          _buildBreakdownRow('Allowances (HRA, DA, TA)',
              currentSalary['allowances']!, Colors.grey.shade50, null),
          const SizedBox(height: 12),
          _buildBreakdownRow('Gross Salary', currentSalary['gross']!,
              Colors.blue.shade50, Colors.blue.shade200,
              isBold: true),
          const SizedBox(height: 12),
          _buildBreakdownRow('Deductions (PF, Tax)',
              '-${currentSalary['deductions']}', Colors.red.shade50, null,
              valueColor: Colors.red.shade600),
          const SizedBox(height: 12),
          _buildBreakdownRow('Net Salary', currentSalary['net']!,
              Colors.green.shade100, Colors.green.shade300,
              valueColor: Colors.green.shade700, isBold: true),
        ],
      ),
    );
  }

  Widget _buildBreakdownRow(String label, String value, Color bg, Color? border,
      {Color? valueColor, bool isBold = false}) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(16),
        border: border != null ? Border.all(color: border, width: 2) : null,
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label,
              style: TextStyle(
                  color: Colors.grey.shade700,
                  fontWeight: isBold ? FontWeight.bold : FontWeight.normal)),
          Text(value,
              style: TextStyle(
                  color: valueColor ?? Colors.black,
                  fontWeight: isBold ? FontWeight.bold : FontWeight.normal)),
        ],
      ),
    );
  }

  Widget _buildDownloadPayslipButton() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text('Download Payslip',
            style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
        const SizedBox(height: 16),
        InkWell(
          onTap: () {},
          borderRadius: BorderRadius.circular(24),
          child: Container(
            padding: const EdgeInsets.all(20),
            decoration: BoxDecoration(
              color: Colors.blue.shade600,
              borderRadius: BorderRadius.circular(24),
              boxShadow: [
                BoxShadow(
                    color: Colors.blue.withOpacity(0.3),
                    blurRadius: 10,
                    offset: const Offset(0, 4)),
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
                  child: const Icon(Icons.description, color: Colors.white),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text('November 2024 Payslip',
                          style: TextStyle(
                              color: Colors.white,
                              fontWeight: FontWeight.bold)),
                      const SizedBox(height: 2),
                      Text('Download PDF',
                          style: TextStyle(
                              color: Colors.blue.shade100, fontSize: 13)),
                    ],
                  ),
                ),
                const Icon(Icons.download, color: Colors.white),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildHistoryItem(Map<String, String> record) {
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      child: InkWell(
        onTap: () {},
        borderRadius: BorderRadius.circular(24),
        child: Container(
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(24),
            boxShadow: [
              BoxShadow(
                  color: Colors.grey.withOpacity(0.1),
                  blurRadius: 4,
                  offset: const Offset(0, 2)),
            ],
          ),
          child: Row(
            children: [
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: Colors.green.shade100,
                  borderRadius: BorderRadius.circular(16),
                ),
                child: Icon(Icons.calendar_today,
                    color: Colors.green.shade700, size: 24),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(record['month']!,
                        style: const TextStyle(fontWeight: FontWeight.bold)),
                    const SizedBox(height: 2),
                    Text(record['date']!,
                        style: TextStyle(
                            color: Colors.grey.shade600, fontSize: 13)),
                  ],
                ),
              ),
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(record['amount']!,
                      style: const TextStyle(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 4),
                  Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(
                            horizontal: 10, vertical: 4),
                        decoration: BoxDecoration(
                          color: Colors.green.shade100,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Text(
                          record['status']!,
                          style: TextStyle(
                              color: Colors.green.shade700,
                              fontSize: 12,
                              fontWeight: FontWeight.bold),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Icon(Icons.download,
                          color: Colors.blue.shade600, size: 20),
                    ],
                  )
                ],
              )
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildGradientStatCard({
    required IconData icon,
    required String value,
    required String label,
    required List<Color> colors,
    required Color textColor,
  }) {
    return Container(
      padding: const EdgeInsets.all(20),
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
              offset: const Offset(0, 4)),
        ],
      ),
      child: Column(
        children: [
          Icon(icon, color: Colors.white, size: 24),
          const SizedBox(height: 8),
          Text(value,
              style: const TextStyle(
                  color: Colors.white,
                  fontSize: 18,
                  fontWeight: FontWeight.bold)),
          Text(label, style: TextStyle(color: textColor, fontSize: 13)),
        ],
      ),
    );
  }

  Widget _buildTaxInfoCard() {
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: Colors.yellow.shade50,
        borderRadius: BorderRadius.circular(24),
        border: Border.all(color: Colors.yellow.shade200),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Tax Information',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
          const SizedBox(height: 12),
          _buildTaxRow('Total TDS Deducted (YTD)', '₹45,000'),
          const SizedBox(height: 8),
          _buildTaxRow('PF Contribution (YTD)', '₹15,000'),
          const SizedBox(height: 16),
          InkWell(
            onTap: () {},
            borderRadius: BorderRadius.circular(16),
            child: Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.yellow.shade100,
                borderRadius: BorderRadius.circular(16),
              ),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Text('Download Form 16',
                      style: TextStyle(
                          color: Colors.yellow.shade900,
                          fontWeight: FontWeight.w600)),
                  Icon(Icons.chevron_right, color: Colors.yellow.shade900),
                ],
              ),
            ),
          )
        ],
      ),
    );
  }

  Widget _buildTaxRow(String label, String value) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Text(label, style: TextStyle(color: Colors.grey.shade700)),
        Text(value, style: const TextStyle(fontWeight: FontWeight.bold)),
      ],
    );
  }
}

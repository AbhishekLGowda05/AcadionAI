import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';
import 'screens/dashboard_screen.dart';
import 'screens/marks_screen.dart';
import 'screens/attendence_screen.dart';
import 'screens/dairy_screen.dart';
import 'theme/app_theme.dart';
import 'providers/app_state.dart';
import 'widgets/bottom_navigation.dart';
// import 'widgets/ai_assistant.dart'; // COMMENTED OUT FOR CLIENT MEETING - StudyPal feature

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  SystemChrome.setSystemUIOverlayStyle(
    const SystemUiOverlayStyle(
      statusBarColor: Colors.transparent,
      statusBarIconBrightness: Brightness.dark,
    ),
  );

  runApp(
    ChangeNotifierProvider(
      create: (_) => AppState(),
      child: const AcadionAIApp(),
    ),
  );
}

class AcadionAIApp extends StatelessWidget {
  const AcadionAIApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'AcadionAI',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.lightTheme,
      home: const MainScreen(),
    );
  }
}

class MainScreen extends StatefulWidget {
  const MainScreen({super.key});

  @override
  State<MainScreen> createState() => _MainScreenState();
}

class _MainScreenState extends State<MainScreen> {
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
            // Main content
            SafeArea(child: _screens[_currentIndex]),
          ],
        ),
      ),
      bottomNavigationBar: CustomBottomNavigation(
        currentIndex: _currentIndex,
        onTap: _onTabTapped,
      ),
      // COMMENTED OUT FOR CLIENT MEETING - StudyPal feature
      // floatingActionButton: const AIAssistantButton(),
      // floatingActionButtonLocation: FloatingActionButtonLocation.endFloat,
    );
  }
}

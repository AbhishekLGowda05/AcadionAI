import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:provider/provider.dart';
import 'theme/app_theme.dart';
import 'providers/app_state.dart';
import 'services/fcm_service.dart';
import 'screens/role_selection_screen.dart';
import 'screens/teacher/voice_announcement_call_screen.dart';

// Global navigator key for FCM navigation
final GlobalKey<NavigatorState> navigatorKey = GlobalKey<NavigatorState>();

void main() async {
  WidgetsFlutterBinding.ensureInitialized();

  // Initialize Firebase
  await Firebase.initializeApp();

  // Set background message handler
  FirebaseMessaging.onBackgroundMessage(firebaseMessagingBackgroundHandler);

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
      navigatorKey: navigatorKey,
      home: const RoleSelectionScreen(),
      routes: {
        '/voice-call': (context) {
          final args = ModalRoute.of(context)!.settings.arguments
              as Map<String, dynamic>?;
          if (args == null) return const Scaffold();
          return VoiceAnnouncementCallScreen(
            announcementId: args['announcement_id'] ?? '',
            title: args['title'] ?? 'Voice Announcement',
            audioUrl: args['audio_url'] ?? '',
            priority: args['priority'] ?? 'medium',
            teacherName: args['teacher_name'],
          );
        },
      },
    );
  }
}

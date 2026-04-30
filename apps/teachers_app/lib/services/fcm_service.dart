import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'dart:developer' as developer;
import '../services/api_service.dart';
import '../main.dart';

/// Background FCM handler - must be top-level function
@pragma('vm:entry-point')
Future<void> firebaseMessagingBackgroundHandler(RemoteMessage message) async {
  developer.log('Background message: ${message.messageId}');

  // Handle voice announcement in background
  if (message.data['type'] == 'voice_announcement') {
    // Show full-screen notification when app is in background
    await _showFullScreenNotification(message);
  }
}

Future<void> _showFullScreenNotification(RemoteMessage message) async {
  final FlutterLocalNotificationsPlugin notifications =
      FlutterLocalNotificationsPlugin();

  const AndroidNotificationDetails androidDetails = AndroidNotificationDetails(
    'voice_announcements',
    'Voice Announcements',
    channelDescription: 'Full-screen voice call notifications',
    importance: Importance.max,
    priority: Priority.high,
    fullScreenIntent: true,
    category: AndroidNotificationCategory.call,
  );

  const DarwinNotificationDetails iosDetails = DarwinNotificationDetails(
    presentAlert: true,
    presentBadge: true,
    presentSound: true,
    interruptionLevel: InterruptionLevel.critical,
  );

  const NotificationDetails details = NotificationDetails(
    android: androidDetails,
    iOS: iosDetails,
  );

  await notifications.show(
    message.hashCode,
    message.notification?.title ?? 'Voice Announcement',
    message.notification?.body ?? 'Tap to listen',
    details,
    payload: message.data['announcement_id'],
  );
}

class FCMService {
  static final FCMService _instance = FCMService._internal();
  factory FCMService() => _instance;
  FCMService._internal();

  final FirebaseMessaging _messaging = FirebaseMessaging.instance;
  final FlutterLocalNotificationsPlugin _notifications =
      FlutterLocalNotificationsPlugin();

  String? _fcmToken;
  String? get fcmToken => _fcmToken;

  /// Initialize FCM and request permissions
  Future<void> initialize() async {
    print('🔔 FCMService: Starting initialization...');
    developer.log('FCMService: Initializing...');

    // Request permissions
    print('📋 Requesting FCM permissions...');
    NotificationSettings settings = await _messaging.requestPermission(
      alert: true,
      badge: true,
      sound: true,
      criticalAlert: true,
    );

    print('📋 Permission status: ${settings.authorizationStatus}');
    if (settings.authorizationStatus != AuthorizationStatus.authorized) {
      print('❌ FCM: User declined permissions');
      developer.log('FCM: User declined permissions');
      return;
    }

    // Initialize local notifications
    print('📱 Initializing local notifications...');
    await _initializeLocalNotifications();
    print('✅ Local notifications initialized');

    // Get FCM token
    print('🔑 Getting FCM token...');
    _fcmToken = await _messaging.getToken();
    print('🔑 FCM Token obtained: $_fcmToken');
    developer.log('FCM Token: $_fcmToken');

    if (_fcmToken != null) {
      // Save token locally
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString('fcm_token', _fcmToken!);
      print('💾 FCM token saved locally');

      // Register token with backend
      print('🌐 Registering token with backend...');
      await _registerTokenWithBackend();
      print('✅ Token registration attempt complete');
    } else {
      print('❌ Failed to get FCM token!');
    }

    // Listen for token refresh
    _messaging.onTokenRefresh.listen((newToken) async {
      _fcmToken = newToken;
      developer.log('FCM Token refreshed: $newToken');
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString('fcm_token', newToken);
      await _registerTokenWithBackend();
    });

    // Handle foreground messages
    FirebaseMessaging.onMessage.listen(_handleForegroundMessage);

    // Handle notification taps (when app is in background/terminated)
    FirebaseMessaging.onMessageOpenedApp.listen(_handleNotificationTap);

    // Check for initial message (app opened from terminated state)
    RemoteMessage? initialMessage = await _messaging.getInitialMessage();
    if (initialMessage != null) {
      _handleNotificationTap(initialMessage);
    }

    developer.log('FCMService: Initialization complete');
  }

  /// Initialize local notifications for Android/iOS
  Future<void> _initializeLocalNotifications() async {
    const AndroidInitializationSettings androidSettings =
        AndroidInitializationSettings('@mipmap/ic_launcher');

    const DarwinInitializationSettings iosSettings =
        DarwinInitializationSettings(
      requestAlertPermission: true,
      requestBadgePermission: true,
      requestSoundPermission: true,
      requestCriticalPermission: true,
    );

    const InitializationSettings settings = InitializationSettings(
      android: androidSettings,
      iOS: iosSettings,
    );

    await _notifications.initialize(
      settings,
      onDidReceiveNotificationResponse: (NotificationResponse response) {
        if (response.payload != null) {
          // Handle notification tap - navigate to voice call screen
          developer.log('Notification tapped: ${response.payload}');
        }
      },
    );

    // Create Android notification channel
    const AndroidNotificationChannel channel = AndroidNotificationChannel(
      'voice_announcements',
      'Voice Announcements',
      description: 'Full-screen voice call notifications',
      importance: Importance.max,
      playSound: true,
    );

    await _notifications
        .resolvePlatformSpecificImplementation<
            AndroidFlutterLocalNotificationsPlugin>()
        ?.createNotificationChannel(channel);
  }

  /// Register FCM token with backend
  Future<void> _registerTokenWithBackend() async {
    if (_fcmToken == null) {
      print('⚠️ Cannot register: FCM token is null');
      return;
    }

    try {
      final prefs = await SharedPreferences.getInstance();
      final token = prefs.getString('auth_token');

      print('🔐 Auth token: ${token != null ? "Found" : "Not found"}');
      if (token == null) {
        print('❌ No auth token found, cannot register FCM token');
        developer.log('No auth token found, cannot register FCM token');
        return;
      }

      print('📤 Calling API to register token...');
      final apiService = APIService();
      await apiService.registerDeviceToken(_fcmToken!);
      print('✅ FCM token registered with backend successfully!');
      developer.log('FCM token registered with backend');
    } catch (e) {
      print('💥 Failed to register FCM token: $e');
      developer.log('Failed to register FCM token: $e');
    }
  }

  /// Handle foreground messages (app is open)
  void _handleForegroundMessage(RemoteMessage message) {
    print('📞 Foreground message received: ${message.messageId}');
    print('📦 Message data: ${message.data}');

    developer.log('Foreground message: ${message.messageId}');

    if (message.data['type'] == 'voice_announcement') {
      print('🔔 Voice announcement detected - showing full screen call');
      // Immediately navigate to voice call screen
      navigatorKey.currentState?.pushNamed(
        '/voice-call',
        arguments: {
          'announcement_id': message.data['announcement_id'],
          'title': message.notification?.title ?? 'Voice Announcement',
          'audio_url': message.data['audio_url'],
          'priority': message.data['priority'] ?? 'medium',
          'teacher_name': message.data['teacher_name'],
        },
      );
    }
  }

  /// Handle notification tap (navigate to appropriate screen)
  void _handleNotificationTap(RemoteMessage message) {
    print('👆 Notification tapped: ${message.data}');
    developer.log('Notification tapped: ${message.data}');

    if (message.data['type'] == 'voice_announcement') {
      print('📞 Opening voice call screen');
      // Navigate to voice call screen using global navigator key
      navigatorKey.currentState?.pushNamed(
        '/voice-call',
        arguments: {
          'announcement_id': message.data['announcement_id'],
          'title': message.notification?.title ?? 'Voice Announcement',
          'audio_url': message.data['audio_url'],
          'priority': message.data['priority'] ?? 'medium',
          'teacher_name': message.data['teacher_name'],
        },
      );
    }
  }

  /// Manually refresh and re-register token
  Future<void> refreshToken() async {
    await _messaging.deleteToken();
    _fcmToken = await _messaging.getToken();
    if (_fcmToken != null) {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString('fcm_token', _fcmToken!);
      await _registerTokenWithBackend();
    }
  }
}

import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';
import 'dart:developer' as developer;

class APIService {
  static final APIService _instance = APIService._internal();
  factory APIService() => _instance;
  APIService._internal();

  // Backend API base URL
  static const String baseUrl = 'http://10.174.220.12:8000/api/v1';

  // Get auth token from SharedPreferences
  Future<String?> _getAuthToken() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString('auth_token');
  }

  // Register device FCM token with backend
  Future<void> registerDeviceToken(String fcmToken) async {
    try {
      print(
          '🔧 API: registerDeviceToken called with token: ${fcmToken.substring(0, 20)}...');
      final token = await _getAuthToken();

      print('🔐 API: Auth token ${token != null ? "exists" : "missing"}');
      if (token == null) {
        print('⚠️ API: No auth token, skipping FCM registration');
        developer.log('No auth token, skipping FCM registration');
        return;
      }

      final url = '$baseUrl/voice-announcements/device-tokens';
      print('🌐 API: POST to $url');

      final response = await http.post(
        Uri.parse(url),
        headers: {
          'Content-Type': 'application/json',
          'Authorization': 'Bearer $token',
        },
        body: jsonEncode({
          'fcm_token': fcmToken,
          'platform': 'android', // TODO: Detect platform dynamically
        }),
      );

      print('📦 API: Response status: ${response.statusCode}');
      print('📦 API: Response body: ${response.body}');

      if (response.statusCode == 200 || response.statusCode == 201) {
        print('✅ API: Device token registered successfully');
        developer.log('Device token registered successfully');
      } else {
        print('❌ API: Failed to register device token: ${response.statusCode}');
        developer
            .log('Failed to register device token: ${response.statusCode}');
        developer.log('Response: ${response.body}');
      }
    } catch (e) {
      print('💥 API: Error registering device token: $e');
      developer.log('Error registering device token: $e');
    }
  }

  // Update delivery status
  Future<void> updateDeliveryStatus({
    required String announcementId,
    required String status, // 'delivered', 'read', 'failed'
  }) async {
    try {
      final token = await _getAuthToken();
      if (token == null) return;

      final response = await http.put(
        Uri.parse(
            '$baseUrl/voice-announcements/$announcementId/delivery-status'),
        headers: {
          'Content-Type': 'application/json',
          'Authorization': 'Bearer $token',
        },
        body: jsonEncode({
          'status': status,
        }),
      );

      if (response.statusCode == 200) {
        developer.log('Delivery status updated: $status');
      }
    } catch (e) {
      developer.log('Error updating delivery status: $e');
    }
  }
}

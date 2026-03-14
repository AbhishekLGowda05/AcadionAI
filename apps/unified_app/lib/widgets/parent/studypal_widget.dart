import 'package:flutter/material.dart';
import 'package:lucide_icons/lucide_icons.dart';
// import '../../theme/app_theme.dart'; // DISABLED FOR CLIENT MEETING

// StudyPal screen temporarily DISABLED for client meeting.
// The original implementation is preserved in history; this placeholder
// prevents accidental access while keeping a clear visible message.
class StudyPalScreen extends StatelessWidget {
  const StudyPalScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        backgroundColor: Colors.white,
        elevation: 0,
        leading: IconButton(
          icon: const Icon(LucideIcons.chevronLeft, color: Colors.black),
          onPressed: () => Navigator.pop(context),
        ),
        title: const Text('StudyPal (Disabled)',
            style: TextStyle(color: Colors.black)),
      ),
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24.0),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(LucideIcons.bookOpen, size: 64, color: Colors.grey[400]),
              const SizedBox(height: 16),
              const Text(
                'StudyPal is temporarily disabled for the client demo.',
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 8),
              Text(
                'The feature will be re-enabled after the meeting.',
                textAlign: TextAlign.center,
                style: TextStyle(color: Colors.grey[600]),
              ),
              const SizedBox(height: 24),
              ElevatedButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('Back'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class ChatMessage {
  final String text;
  final bool isBot;
  final DateTime timestamp;

  ChatMessage({
    required this.text,
    required this.isBot,
    required this.timestamp,
  });
}

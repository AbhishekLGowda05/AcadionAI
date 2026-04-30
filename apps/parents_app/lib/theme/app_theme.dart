import 'package:flutter/material.dart';

class AppTheme {
  // Royal Blue - Primary Colors
  static const Color royalBlue = Color(0xFF1E3A8A); // Deep royal blue
  static const Color royalBlue700 = Color(0xFF1E40AF); // Rich blue
  static const Color royalBlue600 = Color(0xFF2563EB); // Standard royal blue
  static const Color royalBlue500 = Color(0xFF3B82F6); // Bright blue
  static const Color royalBlue400 = Color(0xFF60A5FA); // Light blue
  static const Color royalBlue200 = Color(0xFFBFDBFE); // Very light blue
  static const Color royalBlue100 = Color(0xFFDCEEFF); // Pale blue

  // Gold - Accent Colors (minimal use for borders/highlights)
  static const Color gold = Color(0xFFD4AF37); // Classic gold
  static const Color goldLight = Color(0xFFFFD700); // Bright gold
  static const Color goldBorder = Color(0xFFB8960F); // Darker gold for borders

  // Legacy colors for backwards compatibility (mapped to new scheme)
  static const Color purple600 = royalBlue600;
  static const Color purple500 = royalBlue500;
  static const Color purple200 = royalBlue200;
  static const Color purple700 = royalBlue700;
  static const Color indigo600 = royalBlue;
  static const Color pink500 = royalBlue500;
  static const Color pink600 = royalBlue600;

  static ThemeData get lightTheme {
    return ThemeData(
      useMaterial3: true,
      colorScheme: ColorScheme.fromSeed(
        seedColor: royalBlue600,
        brightness: Brightness.light,
        primary: royalBlue600,
        secondary: gold,
      ),
      scaffoldBackgroundColor: const Color(0xFFF8FAFC), // Clean white-blue
      fontFamily: 'Inter',

      // AppBar Theme
      appBarTheme: const AppBarTheme(
        elevation: 0,
        centerTitle: false,
        backgroundColor: Colors.transparent,
        foregroundColor: Color(0xFF1F2937),
      ),

      // Card Theme
      cardTheme: CardThemeData(
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(24),
        ),
        color: Colors.white.withOpacity(0.8),
      ),

      // Button Theme
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          elevation: 0,
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 16),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
          ),
        ),
      ),
    );
  }

  static BoxDecoration gradientBackground() {
    return const BoxDecoration(
      gradient: LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [
          Color(0xFFEFF6FF), // Blue-50
          Color(0xFFF8FAFC), // Slate-50 (white)
          Color(0xFFFFFBEB), // Amber-50 (subtle gold hint)
        ],
      ),
    );
  }

  static BoxDecoration cardDecoration() {
    return BoxDecoration(
      color: Colors.white.withOpacity(0.95),
      borderRadius: BorderRadius.circular(24),
      border: Border.all(
        color: royalBlue100.withOpacity(0.3),
        width: 1,
      ),
      boxShadow: [
        BoxShadow(
          color: royalBlue.withOpacity(0.08),
          blurRadius: 20,
          offset: const Offset(0, 4),
        ),
      ],
    );
  }

  static BoxDecoration cardDecorationWithGoldBorder() {
    return BoxDecoration(
      color: Colors.white.withOpacity(0.95),
      borderRadius: BorderRadius.circular(24),
      border: Border.all(
        color: goldBorder.withOpacity(0.4),
        width: 1.5,
      ),
      boxShadow: [
        BoxShadow(
          color: royalBlue.withOpacity(0.08),
          blurRadius: 20,
          offset: const Offset(0, 4),
        ),
      ],
    );
  }

  static LinearGradient purpleGradient() {
    return const LinearGradient(
      colors: [royalBlue600, royalBlue],
      begin: Alignment.topLeft,
      end: Alignment.bottomRight,
    );
  }

  static LinearGradient pinkGradient() {
    return const LinearGradient(
      colors: [royalBlue500, royalBlue600],
      begin: Alignment.topLeft,
      end: Alignment.bottomRight,
    );
  }

  static LinearGradient royalBlueGradient() {
    return const LinearGradient(
      colors: [royalBlue600, royalBlue],
      begin: Alignment.topLeft,
      end: Alignment.bottomRight,
    );
  }

  static LinearGradient blueGoldGradient() {
    return const LinearGradient(
      colors: [royalBlue600, royalBlue700],
      begin: Alignment.topLeft,
      end: Alignment.bottomRight,
    );
  }

  static LinearGradient goldAccentGradient() {
    return const LinearGradient(
      colors: [gold, goldLight],
      begin: Alignment.topLeft,
      end: Alignment.bottomRight,
    );
  }
}

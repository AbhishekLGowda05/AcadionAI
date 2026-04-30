import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';
import 'app_colors.dart';

class AppTheme {
  // ── Parent-side theme (Royal Blue + Gold) ──────────────────────────

  // Legacy color aliases used by parent screens
  static const Color royalBlue = AppColors.royalBlue;
  static const Color royalBlue700 = AppColors.royalBlue700;
  static const Color royalBlue600 = AppColors.royalBlue600;
  static const Color royalBlue500 = AppColors.royalBlue500;
  static const Color royalBlue400 = AppColors.royalBlue400;
  static const Color royalBlue200 = AppColors.royalBlue200;
  static const Color royalBlue100 = AppColors.royalBlue100;
  static const Color gold = AppColors.gold;
  static const Color goldLight = AppColors.goldLight;
  static const Color goldBorder = AppColors.goldBorder;

  // Legacy aliases for parent code that references purple/pink/indigo
  static const Color purple600 = royalBlue600;
  static const Color purple500 = royalBlue500;
  static const Color purple200 = royalBlue200;
  static const Color purple700 = royalBlue700;
  static const Color indigo600 = royalBlue;
  static const Color pink500 = royalBlue500;
  static const Color pink600 = royalBlue600;

  // ── Theme Data ─────────────────────────────────────────────────────

  static ThemeData get lightTheme {
    return ThemeData(
      useMaterial3: true,
      colorScheme: ColorScheme.fromSeed(
        seedColor: AppColors.royalBlue600,
        brightness: Brightness.light,
        primary: AppColors.royalBlue600,
        secondary: AppColors.gold,
      ),
      scaffoldBackgroundColor: const Color(0xFFF8FAFC),
      textTheme: GoogleFonts.interTextTheme(),
      appBarTheme: const AppBarTheme(
        elevation: 0,
        centerTitle: false,
        backgroundColor: Colors.transparent,
        foregroundColor: Color(0xFF1F2937),
      ),
      cardTheme: CardThemeData(
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(24),
        ),
        color: Colors.white.withOpacity(0.8),
      ),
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

  // ── Border radius constants (from teacher app) ────────────────────

  static const double radiusSm = 8.0;
  static const double radiusMd = 12.0;
  static const double radiusLg = 16.0;
  static const double radiusXl = 20.0;
  static const double radius2Xl = 24.0;

  // ── Spacing constants (from teacher app) ──────────────────────────

  static const double spacing1 = 4.0;
  static const double spacing2 = 8.0;
  static const double spacing3 = 12.0;
  static const double spacing4 = 16.0;
  static const double spacing5 = 20.0;
  static const double spacing6 = 24.0;
  static const double spacing8 = 32.0;
  static const double spacing10 = 40.0;
  static const double spacing12 = 48.0;
  static const double spacing16 = 64.0;
  static const double spacing20 = 80.0;
  static const double spacing24 = 96.0;

  // ── Shadows (from teacher app) ────────────────────────────────────

  static List<BoxShadow> get shadowSm => [
        BoxShadow(
          color: Colors.black.withOpacity(0.05),
          blurRadius: 2,
          offset: const Offset(0, 1),
        ),
      ];

  static List<BoxShadow> get shadowMd => [
        BoxShadow(
          color: Colors.black.withOpacity(0.1),
          blurRadius: 6,
          offset: const Offset(0, 2),
        ),
      ];

  static List<BoxShadow> get shadowLg => [
        BoxShadow(
          color: Colors.black.withOpacity(0.15),
          blurRadius: 15,
          offset: const Offset(0, 4),
        ),
      ];

  // ── Decorations (from parent app) ─────────────────────────────────

  static BoxDecoration gradientBackground() {
    return const BoxDecoration(
      gradient: LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [
          Color(0xFFEFF6FF),
          Color(0xFFF8FAFC),
          Color(0xFFFFFBEB),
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

  // ── Gradients (from parent app) ───────────────────────────────────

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
      colors: [AppColors.gold, AppColors.goldLight],
      begin: Alignment.topLeft,
      end: Alignment.bottomRight,
    );
  }
}

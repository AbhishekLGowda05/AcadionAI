import 'package:flutter/material.dart';
import '../../theme/app_theme.dart';

/// Reusable gradient card widget matching the React gradient cards
class GradientCard extends StatelessWidget {
  final List<Color> gradientColors;
  final Widget child;
  final EdgeInsetsGeometry? padding;
  final double borderRadius;
  final List<BoxShadow>? shadows;

  const GradientCard({
    super.key,
    required this.gradientColors,
    required this.child,
    this.padding,
    this.borderRadius = AppTheme.radius2Xl,
    this.shadows,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: padding ?? const EdgeInsets.all(AppTheme.spacing6),
      decoration: BoxDecoration(
        gradient: LinearGradient(
          colors: gradientColors,
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(borderRadius),
        boxShadow: shadows ?? AppTheme.shadowLg,
      ),
      child: child,
    );
  }
}

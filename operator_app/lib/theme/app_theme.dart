import 'package:flutter/material.dart';

/// Smart Dzimbabwe design tokens, copied from the website's stylesheet
/// (`:root` in the Django site) so the apps and the site read as one product.
/// The traveler and operator apps carry identical copies of this file.
///
/// The original names (ink, cream, card…) are kept so every screen picks up
/// the new palette without edits; the website's own names are added below.
class AppColors {
  AppColors._();

  // Website names.
  static const night = Color(0xFF0B2A20);      // --night: headers, hero, dark panels
  static const night2 = Color(0xFF103629);     // --night-2
  static const msasa = Color(0xFF14513A);      // --msasa: primary green actions
  static const msasa600 = Color(0xFF1C6B4C);   // --msasa-600
  static const msasa100 = Color(0xFFDCEBE2);   // --msasa-100: soft green fills
  static const mist = Color(0xFFF1F4F0);       // --mist: page background
  static const spray = Color(0xFFFFFFFF);      // --spray: cards
  static const granite100 = Color(0xFFE6E2D8); // --granite-100: hairlines
  static const granite300 = Color(0xFFCBC3B3);
  static const granite500 = Color(0xFF8C8374);
  static const granite700 = Color(0xFF59524A); // --granite-700: secondary text
  static const inkText = Color(0xFF15201B);    // --ink: body text
  static const gold300 = Color(0xFFF5CF74);
  static const gold700 = Color(0xFF9A6A07);
  static const gold50 = Color(0xFFFDF5E1);
  static const red = Color(0xFFC8102E);
  static const red50 = Color(0xFFFBE9EB);
  static const falls = Color(0xFF4C7A93);      // --falls: water blue
  static const falls50 = Color(0xFFE8F0F4);
  static const crowdQuiet = Color(0xFF1C6B4C);
  static const crowdSteady = Color(0xFF4C7A93);
  static const crowdBusy = Color(0xFFC98A0C);
  static const crowdSaturated = Color(0xFFC8102E);

  // Names the screens already use, mapped onto the website palette.
  static const ink = night;
  static const inkDeep = Color(0xFF071E17);
  static const inkPanel = night2;
  static const cream = mist;
  static const card = spray;
  static const gold = Color(0xFFE9A81E);       // --gold
  static const goldDeep = gold700;
  static const goldSoft = gold50;
  static const textOnDark = Color(0xFFFFFFFF);
  static const textOnDarkMuted = Color(0xFFB4C6BB);
  static const textOnLight = inkText;
  static const textOnLightMuted = granite700;
  static const line = granite100;
  static const lineOnDark = Color(0xFF21483A);
  static const success = msasa600;
  static const danger = red;
}

/// Radii and shadows from the website (--radius, --radius-sm, --shadow-1/2).
class AppShape {
  AppShape._();
  static const radius = 18.0;
  static const radiusSm = 10.0;
  static const pill = 999.0;
  static const shadow1 = [
    BoxShadow(color: Color(0x0F0B2A20), blurRadius: 2, offset: Offset(0, 1)),
    BoxShadow(color: Color(0x240B2A20), blurRadius: 14, spreadRadius: -6, offset: Offset(0, 4)),
  ];
  static const shadow2 = [
    BoxShadow(color: Color(0x140B2A20), blurRadius: 6, offset: Offset(0, 2)),
    BoxShadow(color: Color(0x610B2A20), blurRadius: 48, spreadRadius: -22, offset: Offset(0, 22)),
  ];
}

/// Font families bundled under assets/fonts (see pubspec.yaml), so text looks
/// right offline and on first launch. Young Serif ships in one weight (400),
/// as on the website; Hanken Grotesk carries the UI.
class AppFonts {
  AppFonts._();
  static const display = 'YoungSerif';
  static const body = 'HankenGrotesk';
  static const mono = 'JetBrainsMono';
}

class AppTheme {
  AppTheme._();

  static TextStyle _serif(double size, Color color, {double height = 1.12, double spacing = -0.01}) => TextStyle(
      fontFamily: AppFonts.display,
      fontWeight: FontWeight.w400,
      fontSize: size,
      color: color,
      height: height,
      letterSpacing: size * spacing);

  static TextStyle _sans(double size, FontWeight weight, Color color, {double? height, double spacing = 0}) => TextStyle(
      fontFamily: AppFonts.body, fontWeight: weight, fontSize: size, color: color, height: height, letterSpacing: spacing);

  static TextTheme _textTheme(Color base, Color muted) {
    return TextTheme(
      displayLarge: _serif(38, base, height: 1.04, spacing: -0.02),
      displayMedium: _serif(30, base, height: 1.08, spacing: -0.015),
      headlineMedium: _serif(23, base),
      headlineSmall: _serif(20, base),
      titleLarge: _serif(18, base, height: 1.18),
      titleMedium: _sans(15, FontWeight.w800, base, spacing: -0.15),
      titleSmall: _sans(12.5, FontWeight.w700, muted),
      bodyLarge: _sans(15.5, FontWeight.w400, base, height: 1.55),
      bodyMedium: _sans(14, FontWeight.w400, muted, height: 1.5),
      bodySmall: _sans(12.5, FontWeight.w500, muted, height: 1.35),
      labelLarge: _sans(14, FontWeight.w700, base),
      labelSmall: _sans(11, FontWeight.w700, AppColors.gold, spacing: 1.5),
    );
  }

  static ThemeData get light {
    final base = ThemeData(useMaterial3: true, brightness: Brightness.light, fontFamily: AppFonts.body);
    return base.copyWith(
      scaffoldBackgroundColor: AppColors.mist,
      colorScheme: base.colorScheme.copyWith(
        primary: AppColors.msasa,
        onPrimary: Colors.white,
        secondary: AppColors.gold,
        onSecondary: AppColors.night,
        surface: AppColors.spray,
        onSurface: AppColors.inkText,
        error: AppColors.red,
      ),
      textTheme: _textTheme(AppColors.inkText, AppColors.granite700),
      splashFactory: InkRipple.splashFactory,
      highlightColor: Colors.transparent,
      dividerColor: AppColors.granite100,
      dividerTheme: const DividerThemeData(color: AppColors.granite100, thickness: 1, space: 1),
      appBarTheme: AppBarTheme(
        backgroundColor: AppColors.night,
        foregroundColor: Colors.white,
        elevation: 0,
        centerTitle: false,
        titleTextStyle: _serif(19, Colors.white),
      ),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: AppColors.night,
        contentTextStyle: _sans(14, FontWeight.w600, Colors.white),
        behavior: SnackBarBehavior.floating,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppShape.radiusSm)),
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: AppColors.spray,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppShape.radius)),
      ),
      checkboxTheme: CheckboxThemeData(
        fillColor: WidgetStateProperty.resolveWith((s) => s.contains(WidgetState.selected) ? AppColors.msasa : null),
        side: const BorderSide(color: AppColors.granite300, width: 1.4),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(4)),
      ),
      progressIndicatorTheme: const ProgressIndicatorThemeData(color: AppColors.msasa),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: AppColors.spray,
        contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 15),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppShape.radiusSm),
          borderSide: const BorderSide(color: AppColors.granite300),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppShape.radiusSm),
          borderSide: const BorderSide(color: AppColors.granite300),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppShape.radiusSm),
          borderSide: const BorderSide(color: AppColors.gold, width: 2),
        ),
        hintStyle: _sans(14, FontWeight.w400, AppColors.granite500),
        labelStyle: _sans(13.5, FontWeight.w700, AppColors.inkText),
        floatingLabelStyle: _sans(13.5, FontWeight.w700, AppColors.msasa),
      ),
    );
  }

  /// Text theme to use for content painted directly onto a night-green panel.
  static TextTheme get onDarkTextTheme => _textTheme(AppColors.textOnDark, AppColors.textOnDarkMuted);
}

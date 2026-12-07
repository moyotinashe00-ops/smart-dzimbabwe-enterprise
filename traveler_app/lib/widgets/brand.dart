import 'package:flutter/material.dart';
import '../theme/app_theme.dart';

/// The Zimbabwe Bird on a white rounded square, as in the website's header.
class BrandMark extends StatelessWidget {
  final double size;
  const BrandMark({super.key, this.size = 34});

  @override
  Widget build(BuildContext context) {
    return Container(
      width: size,
      height: size,
      padding: EdgeInsets.all(size * 0.08),
      decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(size * 0.24)),
      child: Image.asset(
        'assets/images/icon.png',
        fit: BoxFit.contain,
        errorBuilder: (context, error, stackTrace) => Icon(Icons.flutter_dash, color: AppColors.gold, size: size * 0.6),
      ),
    );
  }
}

/// "Smart Dzimbabwe" in the serif with the gold line underneath, like the
/// website's header. [tagline] is "COMMUNITY TOURISM" on the traveler app.
class BrandWordmark extends StatelessWidget {
  final Color color;
  final String tagline;
  final double size;
  const BrandWordmark({super.key, this.color = AppColors.textOnDark, this.tagline = 'Community tourism', this.size = 17});

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        BrandMark(size: size * 1.9),
        const SizedBox(width: 9),
        Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Smart Dzimbabwe', style: frauncesStyle(color, FontWeight.w400, size)),
            const SizedBox(height: 1),
            Text(tagline.toUpperCase(),
                style: TextStyle(
                    fontFamily: AppFonts.body,
                    fontSize: size * 0.56,
                    fontWeight: FontWeight.w600,
                    letterSpacing: size * 0.08,
                    color: AppColors.gold)),
          ],
        ),
      ],
    );
  }
}

/// Serif style helper (the name is kept from the first version of the app).
/// Young Serif has a single weight, so [weight] is ignored to avoid faux bold.
TextStyle frauncesStyle(Color color, FontWeight weight, double size) {
  return TextStyle(color: color, fontWeight: FontWeight.w400, fontSize: size, fontFamily: AppFonts.display);
}

/// The website's gold zigzag band (its `--frieze` pattern).
class Frieze extends StatelessWidget {
  final Color color;
  final double height;
  const Frieze({super.key, this.color = AppColors.gold, this.height = 12});

  @override
  Widget build(BuildContext context) {
    return SizedBox(height: height, width: double.infinity, child: CustomPaint(painter: ZigzagPainter(color: color)));
  }
}

class ZigzagPainter extends CustomPainter {
  final Color color;
  final double period;
  final double stroke;
  const ZigzagPainter({required this.color, this.period = 14, this.stroke = 2.2});

  @override
  void paint(Canvas canvas, Size size) {
    final top = stroke;
    final bottom = size.height - stroke;
    final path = Path()..moveTo(0, bottom);
    var x = 0.0;
    var up = true;
    while (x < size.width) {
      x += period / 2;
      path.lineTo(x, up ? top : bottom);
      up = !up;
    }
    canvas.drawPath(
      path,
      Paint()
        ..color = color
        ..style = PaintingStyle.stroke
        ..strokeWidth = stroke
        ..strokeJoin = StrokeJoin.round,
    );
  }

  @override
  bool shouldRepaint(ZigzagPainter old) => old.color != color || old.period != period;
}

/// Faint brick courses, the texture behind the website's photo placeholders.
class BrickPainter extends CustomPainter {
  const BrickPainter();

  @override
  void paint(Canvas canvas, Size size) {
    final p = Paint()
      ..color = Colors.white.withValues(alpha: 0.07)
      ..strokeWidth = 1;
    const course = 13.0;
    const brick = 30.0;
    var row = 0;
    for (double y = course; y < size.height; y += course) {
      canvas.drawLine(Offset(0, y), Offset(size.width, y), p);
      final offset = row.isEven ? 0.0 : brick / 2;
      for (double x = offset; x < size.width; x += brick) {
        canvas.drawLine(Offset(x, y - course), Offset(x, y), p);
      }
      row++;
    }
  }

  @override
  bool shouldRepaint(BrickPainter old) => false;
}

/// The small label above section headings ("WHERE THERE'S ROOM"), with the
/// three-peak mark in front of it, as on the website.
class Eyebrow extends StatelessWidget {
  final String text;
  final bool onDark;
  const Eyebrow(this.text, {super.key, this.onDark = false});

  @override
  Widget build(BuildContext context) {
    final color = onDark ? AppColors.gold : AppColors.gold700;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        SizedBox(width: 15, height: 7, child: CustomPaint(painter: ZigzagPainter(color: color, period: 5, stroke: 1.4))),
        const SizedBox(width: 6),
        Flexible(
          child: Text(
            text.toUpperCase(),
            style: TextStyle(
                fontFamily: AppFonts.body, fontSize: 11.5, fontWeight: FontWeight.w700, letterSpacing: 1.6, color: color),
          ),
        ),
      ],
    );
  }
}

/// Night-green panel with the gold frieze along its bottom edge: the
/// website's header band. Use as a Container's decoration; leave about 20px of
/// bottom padding so content clears the zigzag.
class FriezeDecoration extends Decoration {
  final Color color;
  const FriezeDecoration({this.color = AppColors.night});

  @override
  BoxPainter createBoxPainter([VoidCallback? onChanged]) => _FriezeBoxPainter(color);
}

class _FriezeBoxPainter extends BoxPainter {
  final Color color;
  _FriezeBoxPainter(this.color);

  @override
  void paint(Canvas canvas, Offset offset, ImageConfiguration configuration) {
    final size = configuration.size;
    if (size == null) return;
    final rect = offset & size;
    canvas.drawRect(
      rect,
      Paint()
        ..shader = const RadialGradient(
          center: Alignment(-0.7, -1),
          radius: 1.5,
          colors: [Color(0xFF244A3F), AppColors.night2, AppColors.night],
          stops: [0, 0.4, 1],
        ).createShader(rect),
    );
    canvas.save();
    canvas.translate(rect.left, rect.bottom - 12);
    const ZigzagPainter(color: AppColors.gold).paint(canvas, Size(size.width, 12));
    canvas.restore();
  }
}

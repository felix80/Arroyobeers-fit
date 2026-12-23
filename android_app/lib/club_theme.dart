import 'package:flutter/material.dart';

/// Colours sampled visually from the club's dark green, white and amber kit.
/// The small tower-mug emblem is a provisional original simplification.
abstract final class ClubColours {
  static const forest = Color(0xff103b32);
  static const deep = Color(0xff071f1b);
  static const green = Color(0xff17604e);
  static const amber = Color(0xffd49b29);
  static const paper = Color(0xfff6f7f4);
  static const ink = Color(0xff182c26);
}

ThemeData clubTheme({Brightness brightness = Brightness.light}) {
  final dark = brightness == Brightness.dark;
  final scheme = ColorScheme.fromSeed(
    seedColor: ClubColours.forest,
    brightness: brightness,
  ).copyWith(
    primary: dark ? const Color(0xff9ed7bd) : ClubColours.forest,
    onPrimary: dark ? ClubColours.deep : Colors.white,
    primaryContainer: dark ? const Color(0xff244d40) : const Color(0xffdcebe3),
    onPrimaryContainer: dark ? const Color(0xffdcebe3) : ClubColours.deep,
    secondary: dark ? const Color(0xffffce7b) : const Color(0xff805700),
    onSecondary: dark ? const Color(0xff352300) : Colors.white,
    secondaryContainer: dark ? const Color(0xff5e400c) : const Color(0xffffebc1),
    onSecondaryContainer: dark ? const Color(0xffffebc1) : const Color(0xff352300),
    surface: dark ? const Color(0xff10241f) : Colors.white,
    onSurface: dark ? const Color(0xffedf5f0) : ClubColours.ink,
    outlineVariant: dark ? const Color(0xff3d5149) : const Color(0xffdce4df),
  );
  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: dark ? const Color(0xff081713) : ClubColours.paper,
    appBarTheme: const AppBarTheme(
      backgroundColor: ClubColours.deep,
      foregroundColor: Colors.white,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
    ),
    cardTheme: CardThemeData(
      color: scheme.surface,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      margin: const EdgeInsets.symmetric(vertical: 5),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: scheme.outlineVariant),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: scheme.surface,
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: scheme.surface,
      indicatorColor: scheme.primaryContainer,
      surfaceTintColor: Colors.transparent,
      labelTextStyle: WidgetStateProperty.resolveWith((states) => TextStyle(
        fontSize: 11,
        fontWeight: states.contains(WidgetState.selected) ? FontWeight.w700 : FontWeight.w500,
        color: states.contains(WidgetState.selected)
          ? scheme.onPrimaryContainer
          : scheme.onSurfaceVariant,
      )),
    ),
    filledButtonTheme: FilledButtonThemeData(style: FilledButton.styleFrom(
      minimumSize: const Size(48, 48),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    )),
    outlinedButtonTheme: OutlinedButtonThemeData(style: OutlinedButton.styleFrom(
      minimumSize: const Size(48, 48),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    )),
    dividerTheme: DividerThemeData(color: scheme.outlineVariant),
  );
}

/// Compact, scalable club-inspired symbol. No external artwork or network load.
/// It intentionally does not claim to be the original official logo file.
class ClubMark extends StatelessWidget {
  const ClubMark({super.key, this.size = 38});
  final double size;
  @override
  Widget build(BuildContext context) => ExcludeSemantics(child: SizedBox(
    width: size, height: size,
    child: DecoratedBox(
      decoration: BoxDecoration(color: ClubColours.deep,
        borderRadius: BorderRadius.circular(size * .24),
        border: Border.all(color: ClubColours.amber.withValues(alpha: .75))),
      child: CustomPaint(painter: _TowerMugPainter()),
    ),
  ));
}

class _TowerMugPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    canvas.save();
    canvas.scale(size.width / 80, size.height / 80);
    final fill = Paint()..color = ClubColours.amber;
    final outline = Paint()
      ..color = ClubColours.deep
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.4
      ..strokeJoin = StrokeJoin.round
      ..strokeCap = StrokeCap.round;
    final handle = Paint()..color = const Color(0xfff7f8f5)
      ..style = PaintingStyle.stroke..strokeWidth = 5..strokeCap = StrokeCap.round;
    canvas.drawRRect(RRect.fromRectAndRadius(const Rect.fromLTWH(50, 32, 16, 25), const Radius.circular(7)), handle);
    final body = Path()
      ..moveTo(18, 27)..lineTo(18, 36)..lineTo(22, 38)
      ..lineTo(22, 62)..quadraticBezierTo(36, 69, 53, 62)
      ..lineTo(53, 38)..lineTo(57, 36)..lineTo(57, 27)..close();
    canvas.drawPath(body, fill);
    canvas.drawPath(body, outline);
    canvas.drawLine(const Offset(22, 43), const Offset(53, 43), outline);
    canvas.drawLine(const Offset(22, 53), const Offset(53, 53), outline);
    canvas.drawLine(const Offset(29, 43), const Offset(29, 53), outline);
    canvas.drawLine(const Offset(45, 53), const Offset(45, 64), outline);
    final door = Path()..moveTo(34, 59)..lineTo(34, 54)
      ..quadraticBezierTo(38, 48, 42, 54)..lineTo(42, 59)..close();
    canvas.drawPath(door, outline);
    final foam = Path()..moveTo(17, 29)
      ..cubicTo(9, 28, 12, 18, 20, 19)
      ..cubicTo(20, 9, 32, 8, 36, 17)
      ..cubicTo(42, 11, 51, 15, 52, 20)
      ..cubicTo(64, 16, 67, 29, 57, 30)
      ..lineTo(54, 33)..lineTo(48, 30)..lineTo(42, 35)
      ..lineTo(36, 30)..lineTo(30, 34)..lineTo(24, 30)..close();
    canvas.drawPath(foam, Paint()..color=const Color(0xfff7f8f5));
    canvas.drawPath(foam, outline);
    canvas.restore();
  }

  @override bool shouldRepaint(covariant _TowerMugPainter oldDelegate) => false;
}

class ClubSectionTitle extends StatelessWidget {
  const ClubSectionTitle(this.title, {super.key, this.subtitle});
  final String title;
  final String? subtitle;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 6, bottom: 10),
    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(title, style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w700)),
      if (subtitle != null) ...[
        const SizedBox(height: 4),
        Text(subtitle!, style: Theme.of(context).textTheme.bodyMedium),
      ],
    ]),
  );
}

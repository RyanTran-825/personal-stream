import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:media_kit/media_kit.dart';

import 'screens/home_screen.dart';
import 'services/auth.dart';

/// URL tới catalog.json trên R2. Truyền lúc build:
///   flutter run --dart-define=CATALOG_URL=https://pub-xxxx.r2.dev/catalog.json
const catalogUrl = String.fromEnvironment(
  'CATALOG_URL',
  defaultValue: 'https://pub-xxxxxxxx.r2.dev/catalog.json',
);

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  MediaKit.ensureInitialized();
  await Auth.load();
  runApp(const PersonalStreamApp());
}

class PersonalStreamApp extends StatelessWidget {
  const PersonalStreamApp({super.key});

  @override
  Widget build(BuildContext context) {
    const seed = Color(0xFFE85D4A);
    return MaterialApp(
      title: 'Personal Stream',
      debugShowCheckedModeBanner: false,
      themeMode: ThemeMode.dark,
      darkTheme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(seedColor: seed, brightness: Brightness.dark),
        scaffoldBackgroundColor: const Color(0xFF0E0E10),
      ),
      // Nút OK/Enter trên remote TV kích hoạt widget đang được chọn
      shortcuts: {
        ...WidgetsApp.defaultShortcuts,
        const SingleActivator(LogicalKeyboardKey.select): const ActivateIntent(),
        const SingleActivator(LogicalKeyboardKey.gameButtonA): const ActivateIntent(),
      },
      home: const HomeScreen(catalogUrl: catalogUrl),
    );
  }
}

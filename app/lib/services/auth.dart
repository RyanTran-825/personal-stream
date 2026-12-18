import 'package:shared_preferences/shared_preferences.dart';

/// Mã truy cập gửi kèm mọi yêu cầu tới Cloudflare Worker.
/// Lấy từ bộ nhớ máy (người dùng nhập trong app) hoặc từ --dart-define=ACCESS_TOKEN=...
class Auth {
  static const _key = 'access_token';
  static String token = const String.fromEnvironment('ACCESS_TOKEN');

  static Future<void> load() async {
    final prefs = await SharedPreferences.getInstance();
    token = prefs.getString(_key) ?? token;
  }

  static Future<void> save(String value) async {
    token = value.trim();
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_key, token);
  }

  static Map<String, String> get headers =>
      token.isEmpty ? const {} : {'Authorization': 'Bearer $token'};
}

class UnauthorizedException implements Exception {
  @override
  String toString() => 'Mã truy cập không đúng hoặc đã bị thu hồi';
}

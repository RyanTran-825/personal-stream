import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../models/video.dart';
import 'auth.dart';

class CatalogService {
  final Uri url;
  CatalogService(String catalogUrl) : url = Uri.parse(catalogUrl);

  static const _cacheKey = 'catalog_cache';

  /// Tải catalog mới; nếu mất mạng thì dùng bản lưu lần trước.
  Future<Catalog> load() async {
    final prefs = await SharedPreferences.getInstance();
    try {
      final res = await http
          .get(
            url.replace(queryParameters: {
              't': '${DateTime.now().millisecondsSinceEpoch ~/ 60000}'
            }),
            headers: Auth.headers,
          )
          .timeout(const Duration(seconds: 15));
      if (res.statusCode == 401) throw UnauthorizedException();
      if (res.statusCode != 200) throw Exception('HTTP ${res.statusCode}');
      final body = utf8.decode(res.bodyBytes);
      await prefs.setString(_cacheKey, body);
      return _parse(body);
    } on UnauthorizedException {
      rethrow;
    } catch (e) {
      final cached = prefs.getString(_cacheKey);
      if (cached != null) return _parse(cached);
      rethrow;
    }
  }

  Catalog _parse(String body) {
    final j = jsonDecode(body) as Map<String, dynamic>;
    final videos = (j['videos'] as List)
        .map((v) => Video.fromJson(v as Map<String, dynamic>, url))
        .toList();
    return Catalog(j['title'] as String? ?? 'Kho video', videos);
  }
}

/// Lưu vị trí đang xem để lần sau "Xem tiếp".
class ProgressStore {
  static String _key(String id) => 'pos_$id';

  static Future<Duration> get(String id) async {
    final prefs = await SharedPreferences.getInstance();
    return Duration(seconds: prefs.getInt(_key(id)) ?? 0);
  }

  static Future<void> save(String id, Duration pos, Duration total) async {
    final prefs = await SharedPreferences.getInstance();
    // Xem gần hết (còn < 30s) coi như đã xong, xoá vị trí
    if (total > Duration.zero && total - pos < const Duration(seconds: 30)) {
      await prefs.remove(_key(id));
    } else {
      await prefs.setInt(_key(id), pos.inSeconds);
    }
  }

  static Future<Map<String, Duration>> all(Iterable<String> ids) async {
    final prefs = await SharedPreferences.getInstance();
    return {
      for (final id in ids)
        if (prefs.getInt(_key(id)) case final s?) id: Duration(seconds: s),
    };
  }
}

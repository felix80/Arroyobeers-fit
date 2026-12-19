import 'dart:convert';
import 'package:flutter/services.dart';

const clubServer = 'https://arroyobeers-fit.duckdns.org';

String? serverOrigin(String value, {bool allowHttp = false}) {
  final uri = Uri.tryParse(value.trim());
  if (uri == null || uri.host.isEmpty || uri.userInfo.isNotEmpty ||
      uri.hasQuery || uri.hasFragment || (uri.path.isNotEmpty && uri.path != '/') ||
      !(uri.scheme == 'https' || (allowHttp && uri.scheme == 'http'))) {
    return null;
  }
  return uri.origin;
}

class SavedSession {
  final String base, username, token;
  const SavedSession(this.base, this.username, this.token);

  factory SavedSession.decode(String raw) {
    final data = jsonDecode(raw) as Map<String, dynamic>;
    final base = serverOrigin(data['base'] as String);
    final username = data['username'] as String;
    final token = data['token'] as String;
    if (base == null || username.isEmpty || !RegExp(r'^[a-f0-9]{40}$').hasMatch(token)) {
      throw const FormatException('Sesión guardada inválida.');
    }
    return SavedSession(base, username, token);
  }

  String encode() => jsonEncode({'base': base, 'username': username, 'token': token});
}

class SessionStore {
  static const channel = MethodChannel('arroyobeers/session');
  Future<SavedSession?> read() async {
    final raw = await channel.invokeMethod<String>('read').timeout(const Duration(seconds: 5));
    return raw == null ? null : SavedSession.decode(raw);
  }
  Future<void> write(SavedSession value) => channel.invokeMethod<void>('write', value.encode());
  Future<void> clear() => channel.invokeMethod<void>('clear');
}

class SessionExpired implements Exception {
  const SessionExpired();
  @override String toString() => 'La sesión ha caducado o ya no es válida. Vuelve a entrar.';
}

import 'package:ciclismo_ia/fit_integrity.dart';
import 'package:flutter_test/flutter_test.dart';

void main(){
  test('CRC known vector and length/corruption checks',(){
    expect(fitCrc('123456789'.codeUnits),0xbb3d);
    final header=[14,32,0,0,1,0,0,0,46,70,73,84];
    final h=fitCrc(header);
    final body=[...header,h&255,h>>8,1];
    final crc=fitCrc(body);
    final raw=[...body,crc&255,crc>>8];
    expect(validWorkoutFit(raw),isTrue);
    expect(validWorkoutFit(raw.sublist(0,raw.length-1)),isFalse);
    raw[14]=2;
    expect(validWorkoutFit(raw),isFalse);
  });
}

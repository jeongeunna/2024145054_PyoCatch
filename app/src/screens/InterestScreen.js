// 표 찾기 화면: "무슨 표를, 몇 명이" 두 가지만 묻는다.
// 질문을 줄여야 처음 쓰는 사람도 헤매지 않는다.
import React from 'react';
import { View, Text, TouchableOpacity, ScrollView, StyleSheet } from 'react-native';
import { Button } from '../components';
import { colors } from '../theme';

const ROUTES = ['KTX 서울-부산', '프로야구 잠실', '인기 공연'];
const PARTY_OPTIONS = [
  { label: '혼자', value: '1인석' },
  { label: '2명 이상', value: '2인 이상 연석' },
];

function Option({ label, selected, onPress }) {
  return (
    <TouchableOpacity style={[styles.option, selected && styles.optionSelected]} onPress={onPress} activeOpacity={0.7}>
      <View style={[styles.radio, selected && styles.radioOn]} />
      <Text style={styles.optionText}>{label}</Text>
    </TouchableOpacity>
  );
}

export default function InterestScreen({ settings, setSettings, onNext }) {
  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.title}>어떤 표를 찾을까요?</Text>
      {!!settings.eventTitle && (
        <Text style={styles.desc}>'{settings.eventTitle}' 일정에 맞춰 골라 두었어요.</Text>
      )}

      <Text style={styles.section}>종류</Text>
      {ROUTES.map((route) => (
        <Option key={route} label={route} selected={settings.route === route}
          onPress={() => setSettings({ ...settings, route })} />
      ))}

      <Text style={styles.section}>몇 명이 가요?</Text>
      <View style={styles.row}>
        {PARTY_OPTIONS.map((p) => (
          <View key={p.value} style={{ flex: 1 }}>
            <Option label={p.label} selected={settings.partySize === p.value}
              onPress={() => setSettings({ ...settings, partySize: p.value })} />
          </View>
        ))}
      </View>

      <View style={{ height: 8 }} />
      <Button title="다음" onPress={onNext} />
      <Text style={styles.note}>시연에서는 실제 예매처 대신 연습용 가상 예매처를 사용해요.</Text>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 24, paddingBottom: 40, gap: 12 },
  title: { color: colors.text, fontSize: 28, fontWeight: '800' },
  desc: { color: colors.sub, fontSize: 15, lineHeight: 22 },
  section: { color: colors.text, fontSize: 16, fontWeight: '700', marginTop: 12 },
  row: { flexDirection: 'row', gap: 10 },
  option: {
    flexDirection: 'row', alignItems: 'center', gap: 12, padding: 16,
    borderRadius: 14, borderWidth: 1.5, borderColor: colors.border, backgroundColor: colors.bg,
  },
  optionSelected: { borderColor: colors.accent, backgroundColor: colors.accentSoft },
  radio: { width: 20, height: 20, borderRadius: 10, borderWidth: 2, borderColor: colors.border },
  radioOn: { borderColor: colors.accent, backgroundColor: colors.accent },
  optionText: { color: colors.text, fontSize: 16, fontWeight: '600' },
  note: { color: colors.sub, fontSize: 13, textAlign: 'center', marginTop: 4 },
});

// 여러 화면에서 같이 쓰는 작은 부품들. 화면 파일이 길어지지 않도록 분리했다.
import React from 'react';
import { View, Text, TouchableOpacity, ActivityIndicator, StyleSheet } from 'react-native';
import { colors } from './theme';

export function Button({ title, onPress, kind = 'primary', loading = false, disabled = false }) {
  const isPrimary = kind === 'primary';
  return (
    <TouchableOpacity
      style={[styles.btn, isPrimary ? styles.btnPrimary : styles.btnSecondary, disabled && { opacity: 0.4 }]}
      onPress={onPress}
      disabled={disabled || loading}
      activeOpacity={0.7}
    >
      {loading ? (
        <ActivityIndicator color={colors.text} />
      ) : (
        <Text style={[styles.btnText, isPrimary && { color: colors.onAccent }]}>{title}</Text>
      )}
    </TouchableOpacity>
  );
}

export function Tag({ text, tone = 'gray' }) {
  const green = tone === 'green';
  return (
    <View style={[styles.tag, { backgroundColor: green ? colors.accentSoft : colors.surface }]}>
      <Text style={[styles.tagText, { color: green ? colors.accentText : colors.sub }]}>{text}</Text>
    </View>
  );
}

// 처음 쓰는 사람이 "지금 어디쯤인지" 알 수 있도록 3단계 진행 표시를 항상 보여준다.
export function StepBar({ step }) {
  const labels = ['표 찾는 중', '자리 확보', '결제 승인'];
  return (
    <View style={styles.stepRow}>
      {labels.map((label, i) => {
        const active = i + 1 <= step;
        return (
          <View key={label} style={styles.stepItem}>
            <View style={[styles.stepBar, { backgroundColor: active ? colors.accent : colors.border }]} />
            <Text style={[styles.stepLabel, { color: active ? colors.text : colors.sub }]}>{label}</Text>
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  btn: { height: 54, borderRadius: 14, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 16 },
  btnPrimary: { backgroundColor: colors.accent },
  btnSecondary: { backgroundColor: colors.surface },
  btnText: { color: colors.text, fontSize: 16, fontWeight: '700' },
  tag: { paddingHorizontal: 10, paddingVertical: 5, borderRadius: 8 },
  tagText: { fontSize: 12, fontWeight: '600' },
  stepRow: { flexDirection: 'row', gap: 8 },
  stepItem: { flex: 1, gap: 6 },
  stepBar: { height: 4, borderRadius: 2 },
  stepLabel: { fontSize: 12, fontWeight: '600' },
});


// 결제 수단 입력 폼. 값/오류는 부모(SettingsSheet)가 들고 있고, 여기서는 입력 화면만 담당한다.
import React from 'react';
import { View, Text, TextInput, StyleSheet } from 'react-native';
import { colors } from '../theme';
import { formatCardNumber, formatExpiry, looksLikeRealCard, onlyDigits } from '../payment';

function Field({ label, error, children }) {
  return (
    <View style={styles.field}>
      <Text style={styles.label}>{label}</Text>
      {children}
      {!!error && <Text style={styles.error}>{error}</Text>}
    </View>
  );
}

export default function PaymentForm({ value, onChange, errors }) {
  const set = (key) => (text) => onChange({ ...value, [key]: text });
  const inputStyle = (key) => [styles.input, !!errors[key] && styles.inputError];

  return (
    <View style={styles.wrap}>
      <Field label="예매자 이름" error={errors.name}>
        <TextInput style={inputStyle('name')} value={value.name} onChangeText={set('name')}
          placeholder="홍길동" maxLength={20} autoCorrect={false} />
      </Field>

      <Field label="생년월일 6자리" error={errors.birth}>
        <TextInput style={inputStyle('birth')} value={value.birth}
          onChangeText={(t) => onChange({ ...value, birth: onlyDigits(t).slice(0, 6) })}
          placeholder="010101" keyboardType="number-pad" maxLength={6} />
      </Field>

      <Field label="카드 번호 16자리" error={errors.cardNumber}>
        <TextInput style={inputStyle('cardNumber')} value={formatCardNumber(value.cardNumber)}
          onChangeText={(t) => onChange({ ...value, cardNumber: onlyDigits(t).slice(0, 16) })}
          placeholder="0000-0000-0000-0000" keyboardType="number-pad" maxLength={19} />
        {looksLikeRealCard(value.cardNumber) && (
          <Text style={styles.warn}>실제 카드 번호처럼 보여요. 시연에는 가짜 번호를 사용해 주세요.</Text>
        )}
      </Field>

      <View style={styles.row}>
        <View style={{ flex: 1 }}>
          <Field label="유효기간 (월/연)" error={errors.cardExpiry}>
            <TextInput style={inputStyle('cardExpiry')} value={value.cardExpiry}
              onChangeText={(t) => onChange({ ...value, cardExpiry: formatExpiry(t) })}
              placeholder="MM/YY" keyboardType="number-pad" maxLength={5} />
          </Field>
        </View>
        <View style={{ flex: 1 }}>
          <Field label="비밀번호 앞 2자리" error={errors.cardPw}>
            <TextInput style={inputStyle('cardPw')} value={value.cardPw}
              onChangeText={(t) => onChange({ ...value, cardPw: onlyDigits(t).slice(0, 2) })}
              placeholder="••" keyboardType="number-pad" secureTextEntry maxLength={2} />
          </Field>
        </View>
      </View>

      <Text style={styles.safety}>
        시연용 화면이며 실제 결제/외부 저장되지 않습니다. 가짜 번호를 입력하세요.
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: 12 },
  row: { flexDirection: 'row', gap: 10 },
  field: { gap: 6 },
  label: { color: colors.sub, fontSize: 13, fontWeight: '600' },
  input: { backgroundColor: colors.surface, borderRadius: 12, padding: 14, fontSize: 16, color: colors.text, borderWidth: 1.5, borderColor: 'transparent' },
  inputError: { borderColor: colors.danger },
  error: { color: colors.danger, fontSize: 12 },
  warn: { color: '#B45309', fontSize: 12 },
  safety: { color: colors.sub, fontSize: 12, lineHeight: 18, backgroundColor: colors.surface, padding: 12, borderRadius: 10 },
});


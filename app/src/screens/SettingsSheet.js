// 설정 창: (1) 서버 주소, (2) 시연용 결제 수단 등록.
// 서버 주소는 학교처럼 와이파이(=PC의 IP)가 바뀌는 곳에서 코드를 열지 않고 바꾸기 위함이고,
// 결제 수단은 에이전트가 결제창에 대신 입력해 줄 값이다. (저장은 앱 실행 중 메모리에만)
import React, { useEffect, useState } from 'react';
import {
  Modal, View, Text, TextInput, ScrollView, StyleSheet, KeyboardAvoidingView, Platform,
} from 'react-native';
import { Button } from '../components';
import { config } from '../config';
import { colors } from '../theme';
import { validatePayment } from '../payment';
import PaymentForm from './PaymentForm';

export default function SettingsSheet({ visible, onClose }) {
  const [url, setUrl] = useState(config.serverUrl);
  const [payment, setPayment] = useState({ ...config.payment });
  const [errors, setErrors] = useState({});
  const [urlError, setUrlError] = useState('');

  // 창을 다시 열 때 저장된 값으로 되돌려, 저장하지 않고 닫은 입력이 남지 않게 한다.
  useEffect(() => {
    if (visible) {
      setUrl(config.serverUrl);
      setPayment({ ...config.payment });
      setErrors({});
      setUrlError('');
    }
  }, [visible]);

  const save = () => {
    // 끝의 슬래시/공백 때문에 주소가 깨지는 것을 막는다.
    const cleanedUrl = url.trim().replace(/\/+$/, '');
    const urlOk = /^https?:\/\/.+/.test(cleanedUrl);
    const result = validatePayment(payment);

    setUrlError(urlOk ? '' : '주소는 http:// 로 시작해야 해요.');
    setErrors(result.errors);
    if (!urlOk || !result.ok) return;  // 오류가 있으면 닫지 않고 그 자리에서 고치게 한다.

    config.serverUrl = cleanedUrl;
    config.payment = { ...payment, name: payment.name.trim() };
    onClose();
  };

  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <KeyboardAvoidingView style={styles.backdrop} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <View style={styles.sheet}>
          <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
            <Text style={styles.title}>설정</Text>

            <Text style={styles.section}>서버 주소</Text>
            <Text style={styles.desc}>서버를 켠 컴퓨터의 주소를 적어 주세요. 예) http://192.168.0.10:8000</Text>
            <TextInput
              style={[styles.input, !!urlError && styles.inputError]}
              value={url}
              onChangeText={setUrl}
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType="url"
            />
            {!!urlError && <Text style={styles.error}>{urlError}</Text>}

            <Text style={[styles.section, { marginTop: 12 }]}>결제 수단 등록</Text>
            <Text style={styles.desc}>자리를 잡으면 에이전트가 이 정보를 결제창에 대신 입력해 줘요.</Text>
            <PaymentForm value={payment} onChange={setPayment} errors={errors} />
          </ScrollView>

          <View style={styles.actions}>
            <Button title="저장" onPress={save} />
            <Button title="닫기" kind="secondary" onPress={onClose} />
          </View>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(0,0,0,0.4)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: colors.bg, borderTopLeftRadius: 24, borderTopRightRadius: 24, maxHeight: '90%', paddingTop: 24 },
  content: { paddingHorizontal: 24, paddingBottom: 12, gap: 8 },
  actions: { paddingHorizontal: 24, paddingTop: 8, paddingBottom: 36, gap: 10 },
  title: { color: colors.text, fontSize: 24, fontWeight: '800', marginBottom: 4 },
  section: { color: colors.text, fontSize: 17, fontWeight: '800' },
  desc: { color: colors.sub, fontSize: 13, lineHeight: 19 },
  input: { backgroundColor: colors.surface, borderRadius: 12, padding: 14, fontSize: 16, color: colors.text, borderWidth: 1.5, borderColor: 'transparent' },
  inputError: { borderColor: colors.danger },
  error: { color: colors.danger, fontSize: 12 },
});

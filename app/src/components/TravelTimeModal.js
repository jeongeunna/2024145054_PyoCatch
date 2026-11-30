// 기차 예매 시작 시 현재 위치로 이동 시간을 계산하고, 넉넉한 출발 시각을 '자동으로' 골라 예매를 진행한다.
// 사용자가 시각을 고르는 단계는 없다. 위치를 못 얻은 경우에만 선택 팝업(재시도/이동 시간 없이 예매)이 뜬다.
// iOS에서 숨겨진 부모 안의 native <Modal>이 터치를 막는 문제가 있어 절대 위치 View 오버레이로 만든다.
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, TouchableOpacity, ActivityIndicator, StyleSheet } from 'react-native';
import { estimateTravel } from '../api';
import { getCurrentCoords } from '../location';
import { Button } from '../components.js';
import { colors } from '../theme';

const FAIL_MESSAGES = {
  denied: '위치 권한이 거절되어 이동 시간을 계산할 수 없어요.',
  timeout: '위치를 가져오는 데 시간이 너무 오래 걸렸어요.',
  error: '현재 위치를 가져오지 못했어요.',
};

// 제목에 "평택역에서 수원역" 형태가 있으면 그 출발역을, 없으면 일정 장소를 출발지로 본다.
function pickDepartureHint(event) {
  const m = /([가-힣]+)역에서/.exec(event?.title || '');
  return m ? m[1] : event?.location || '';
}

// 일정 시작 시각을 희망 시각으로 쓴다. 이미 오전/오후가 보정된 값이라 제목의 '1시'를 다시 읽는 것보다 정확하다.
function pickDesiredTime(event) {
  if (event?.startDate) {
    const d = new Date(event.startDate);
    if (!Number.isNaN(d.getTime())) {
      return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
    }
  }
  const m = /(\d{1,2})\s*시/.exec(event?.title || '');
  return m ? `${String(Number(m[1])).padStart(2, '0')}:00` : null;
}

export default function TravelTimeModal({ flow, onConfirm, onCancel }) {
  const [step, setStep] = useState('loading'); // loading | failed
  const [failReason, setFailReason] = useState('');

  const runEstimate = useCallback(async () => {
    if (!flow) return;
    setStep('loading');
    const coords = await getCurrentCoords();
    if (!coords.ok) {
      setFailReason(FAIL_MESSAGES[coords.reason] || FAIL_MESSAGES.error);
      setStep('failed');
      return;
    }
    try {
      const plan = await estimateTravel({
        lat: coords.lat,
        lng: coords.lng,
        depStation: pickDepartureHint(flow.event),
        desiredTime: pickDesiredTime(flow.event),
        eventStart: flow.event?.startDate,
      });
      // 서버가 표시한 추천 시각(원하는 시각이 가능하면 그것, 아니면 가장 빠른 시각)을 그대로 쓴다.
      const chosen = plan.options.find((o) => o.recommended) || plan.options[0];
      onConfirm({
        depStation: plan.dep_station,
        depTime: chosen.time,
        travel: {
          dep_station: plan.dep_station,
          distance_km: plan.distance_km,
          travel_min: plan.travel_min,
          buffer_min: plan.buffer_min,
          margin_min: plan.margin_min,
          origin_address: coords.address || plan.origin_address || '',
          leave_by: chosen.leave_by,
        },
      });
    } catch (e) {
      setFailReason(e.message || '이동 시간을 계산하지 못했어요.');
      setStep('failed');
    }
  }, [flow, onConfirm]);

  // 기차 예매가 시작되면(flow 설정) 즉시 자동 계산을 시작한다.
  useEffect(() => {
    if (flow) runEstimate();
    // flow가 바뀔 때만 실행: runEstimate를 의존성에 넣으면 부모 리렌더마다 재호출될 수 있다.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [flow]);

  if (!flow) return null;

  return (
    <View style={styles.backdrop}>
      <View style={styles.card}>
        {step === 'loading' && (
          <View style={styles.center}>
            <ActivityIndicator color={colors.text} />
            <Text style={styles.title}>📍 이동 시간을 계산하고 있어요</Text>
            <Text style={styles.desc}>
              현재 위치에서 출발역까지 걸리는 시간을 반영해{'\n'}넉넉한 열차 시각을 자동으로 고를게요.
            </Text>
          </View>
        )}

        {step === 'failed' && (
          <>
            <Text style={styles.title}>이동 시간을 계산하지 못했어요</Text>
            <Text style={styles.desc}>{failReason}</Text>
            <Button title="다시 시도" onPress={runEstimate} />
            <Button title="이동 시간 없이 예매" kind="secondary" onPress={() => onConfirm(null)} />
            <TouchableOpacity onPress={onCancel}><Text style={styles.cancel}>취소</Text></TouchableOpacity>
          </>
        )}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, zIndex: 50,
    backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'center', padding: 24,
  },
  card: { backgroundColor: colors.bg, borderRadius: 24, padding: 22, gap: 12 },
  title: { color: colors.text, fontSize: 18, fontWeight: '800', textAlign: 'center' },
  desc: { color: colors.sub, fontSize: 14, lineHeight: 21, textAlign: 'center' },
  center: { alignItems: 'center', gap: 12, paddingVertical: 16 },
  cancel: { color: colors.sub, textAlign: 'center', fontSize: 13, paddingTop: 4 },
});

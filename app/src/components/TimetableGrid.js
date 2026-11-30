// 에브리타임 스타일의 가로 7열(일~토) × 세로 4행(아침·점심·저녁·밤) 매트릭스 타임테이블 컴포넌트.
// 기존 일정은 차분한 무채색으로 통일하고, AI 추천(파란 점선)·탐색 중(주황 펄스)·완료(초록)에만 신호등 색상을 부여해 즉시 구분한다.
import React, { useEffect, useRef } from 'react';
import { View, Text, TouchableOpacity, Animated, StyleSheet } from 'react-native';
import { colors } from '../theme';

const DAYS = ['일', '월', '화', '수', '목', '금', '토'];
const AnimatedTouchable = Animated.createAnimatedComponent(TouchableOpacity);
const TIME_SLOTS = [
  { key: 'morning', label: '아침', range: '06~12', defaultHour: 9 },
  { key: 'afternoon', label: '점심', range: '12~17', defaultHour: 14 },
  { key: 'evening', label: '저녁', range: '17~22', defaultHour: 18 },
  { key: 'night', label: '밤', range: '22~06', defaultHour: 22 },
];

/**
 * 기준 주(일요일 00:00 ~ 토요일 23:59)의 시작과 끝 날짜를 반환한다.
 */
export function getWeekBounds(weekOffset = 0) {
  const now = new Date();
  const sunday = new Date(now);
  sunday.setDate(now.getDate() - now.getDay() + weekOffset * 7);
  sunday.setHours(0, 0, 0, 0);

  const saturday = new Date(sunday);
  saturday.setDate(sunday.getDate() + 6);
  saturday.setHours(23, 59, 59, 999);

  const dayDates = Array.from({ length: 7 }, (_, idx) => {
    const d = new Date(sunday);
    d.setDate(sunday.getDate() + idx);
    return d;
  });

  return { sunday, saturday, dayDates };
}

function getSlotIndex(hour) {
  if (hour >= 6 && hour < 12) return 0; // 아침
  if (hour >= 12 && hour < 17) return 1; // 점심
  if (hour >= 17 && hour < 22) return 2; // 저녁
  return 3; // 밤(새벽)
}

function formatShortPax(partySize) {
  if (!partySize) return '';
  return partySize === '1인석' ? '1인' : '2인+';
}

function formatShortLocation(loc) {
  if (!loc) return '';
  return loc
    .replace('올림픽체조경기장 ', '')
    .replace(' 신한카드홀', '')
    .replace(' 스페이스', '')
    .trim();
}

export default function TimetableGrid({
  weekOffset = 0,
  items = [],
  onPressItem,
  onPressEmptySlot,
}) {
  const { sunday, saturday, dayDates } = getWeekBounds(weekOffset);
  const todayStr = new Date().toDateString();

  // '찾는 중' 상태 카드만 부드럽게 깜빡이는(Pulse) 애니메이션
  const pulseAnim = useRef(new Animated.Value(1)).current;
  useEffect(() => {
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulseAnim, { toValue: 0.45, duration: 750, useNativeDriver: true }),
        Animated.timing(pulseAnim, { toValue: 1, duration: 750, useNativeDriver: true }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [pulseAnim]);

  // 4행(시간대) × 7열(요일) 매트릭스 버킷 생성
  const matrix = Array.from({ length: 4 }, () => Array.from({ length: 7 }, () => []));

  items.forEach((item, idx) => {
    const start = new Date(item.startDate);
    if (Number.isNaN(start.getTime())) return;
    if (start < sunday || start > saturday) return;

    const dayIdx = start.getDay();
    const slotIdx = getSlotIndex(start.getHours());
    matrix[slotIdx][dayIdx].push({ ...item, _idx: idx });
  });

  return (
    <View style={styles.wrapper}>
      {/* 범례 */}
      <View style={styles.legendRow}>
        <View style={styles.legendItem}>
          <View style={[styles.legendDot, { backgroundColor: '#f1f5f9', borderWidth: 1, borderColor: '#cbd5e1' }]} />
          <Text style={styles.legendText}>내 일정</Text>
        </View>
        <View style={styles.legendItem}>
          <View style={[styles.legendDot, styles.legendDashed]} />
          <Text style={[styles.legendText, { color: '#1d4ed8', fontWeight: '700' }]}>💡 추천</Text>
        </View>
        <View style={styles.legendItem}>
          <View style={[styles.legendDot, { backgroundColor: '#fff7ed', borderWidth: 1.5, borderColor: '#f97316' }]} />
          <Text style={[styles.legendText, { color: '#ea580c', fontWeight: '700' }]}>🔍 찾는중</Text>
        </View>
        <View style={styles.legendItem}>
          <View style={[styles.legendDot, { backgroundColor: '#10b981' }]} />
          <Text style={[styles.legendText, { color: '#047857', fontWeight: '700' }]}>✓ 완료</Text>
        </View>
      </View>

      {/* 가로 7열 헤더 (일 ~ 토) */}
      <View style={styles.headerRow}>
        <View style={styles.cornerCell} />
        {dayDates.map((d, dayIdx) => {
          const isToday = d.toDateString() === todayStr;
          const isSunday = dayIdx === 0;
          const isSaturday = dayIdx === 6;
          return (
            <View key={dayIdx} style={styles.dayHeaderCell}>
              <Text
                style={[
                  styles.dayLabel,
                  isSunday && { color: '#ef4444' },
                  isSaturday && { color: '#2563eb' },
                  isToday && { color: colors.text, fontWeight: '800' },
                ]}
              >
                {DAYS[dayIdx]}
              </Text>
              <Text style={[styles.dateNum, isToday && styles.todayBadge]}>
                {d.getDate()}
              </Text>
            </View>
          );
        })}
      </View>

      {/* 세로 4행 (아침 / 점심 / 저녁 / 밤) */}
      {TIME_SLOTS.map((slot, slotIdx) => (
        <View key={slot.key} style={[styles.slotRow, slotIdx === 3 && { borderBottomWidth: 0 }]}>
          {/* 좌측 시간대 축 */}
          <View style={styles.slotAxisCell}>
            <Text style={styles.slotTitle}>{slot.label}</Text>
            <Text style={styles.slotRange}>{slot.range}</Text>
          </View>

          {/* 7개 요일 셀 */}
          {DAYS.map((_, dayIdx) => {
            const cellItems = matrix[slotIdx][dayIdx];
            return (
              <View key={dayIdx} style={[styles.cell, dayIdx === 6 && { borderRightWidth: 0 }]}>
                {cellItems.length === 0 && onPressEmptySlot ? (
                  <TouchableOpacity
                    style={styles.emptySlotBtn}
                    activeOpacity={0.6}
                    onPress={() => onPressEmptySlot({ date: dayDates[dayIdx], dayName: DAYS[dayIdx], slot })}
                  >
                    <Text style={styles.emptySlotPlus}>+</Text>
                  </TouchableOpacity>
                ) : null}
                {cellItems.map((block) => {
                  const status = block.uiStatus || 'existing';

                  let cardStyle = styles.cardExisting;
                  let titleColor = '#334155';
                  let subColor = '#64748b';
                  let prefix = '';

                  if (status === 'recommended') {
                    cardStyle = styles.cardRecommended;
                    titleColor = '#1e3a8a';
                    subColor = '#2563eb';
                    prefix = '💡 추천';
                  } else if (status === 'searching') {
                    cardStyle = styles.cardSearching;
                    titleColor = '#9a3412';
                    subColor = '#ea580c';
                    prefix = '🔍 찾는중';
                  } else if (status === 'completed') {
                    cardStyle = styles.cardCompleted;
                    titleColor = '#ffffff';
                    subColor = '#ecfdf5';
                    prefix = '✓ 완료';
                  }

                  const isGeneral = !block.analysis?.category_key || block.analysis.category_key === 'GENERAL';
                  const mainLabel = isGeneral ? block.title : block.analysis.category_name;
                  const shortLoc = formatShortLocation(block.location);
                  const shortPax = isGeneral ? '' : formatShortPax(block.analysis?.party_size);

                  const cardContent = (
                    <>
                      {!!prefix && (
                        <Text style={[styles.cardPrefix, { color: titleColor }]}>{prefix}</Text>
                      )}
                      <Text style={[styles.cardTitle, { color: titleColor }]} numberOfLines={2}>
                        {mainLabel}
                      </Text>
                      {!!shortLoc && (
                        <Text style={[styles.cardSub, { color: subColor }]} numberOfLines={2}>
                          {shortLoc}
                        </Text>
                      )}
                      {!!shortPax && (
                        <Text style={[styles.cardPax, { color: subColor }]} numberOfLines={1}>
                          {shortPax}
                        </Text>
                      )}
                    </>
                  );

                  if (status === 'searching') {
                    return (
                      <AnimatedTouchable
                        key={(block.id || block.title) + block._idx}
                        activeOpacity={0.8}
                        onPress={() => onPressItem?.(block)}
                        style={[styles.card, cardStyle, { opacity: pulseAnim }]}
                      >
                        {cardContent}
                      </AnimatedTouchable>
                    );
                  }

                  return (
                    <TouchableOpacity
                      key={(block.id || block.title) + block._idx}
                      activeOpacity={0.8}
                      onPress={() => onPressItem?.(block)}
                      style={[styles.card, cardStyle]}
                    >
                      {cardContent}
                    </TouchableOpacity>
                  );
                })}
              </View>
            );
          })}
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: {
    backgroundColor: colors.bg,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 16,
    overflow: 'hidden',
  },
  legendRow: {
    flexDirection: 'row',
    justifyContent: 'space-around',
    paddingVertical: 9,
    paddingHorizontal: 8,
    backgroundColor: colors.surface,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  legendItem: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  legendDot: { width: 10, height: 10, borderRadius: 3 },
  legendDashed: {
    backgroundColor: 'rgba(219, 234, 254, 0.9)',
    borderWidth: 1.5,
    borderStyle: 'dashed',
    borderColor: '#2563eb',
  },
  legendText: { fontSize: 11, color: colors.sub, fontWeight: '600' },
  headerRow: {
    flexDirection: 'row',
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    backgroundColor: '#f8fafc',
    paddingVertical: 7,
  },
  cornerCell: {
    width: 34,
    borderRightWidth: 1,
    borderRightColor: colors.border,
  },
  dayHeaderCell: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 2,
  },
  dayLabel: { fontSize: 11.5, fontWeight: '700', color: colors.sub },
  dateNum: { fontSize: 11, fontWeight: '600', color: colors.sub, paddingHorizontal: 5, paddingVertical: 1 },
  todayBadge: {
    backgroundColor: colors.text,
    color: '#ffffff',
    borderRadius: 7,
    overflow: 'hidden',
    fontWeight: '800',
  },
  slotRow: {
    flexDirection: 'row',
    minHeight: 112,
    borderBottomWidth: 1,
    borderBottomColor: '#f1f5f9',
  },
  slotAxisCell: {
    width: 34,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 2,
    borderRightWidth: 1,
    borderRightColor: colors.border,
    backgroundColor: '#fafafa',
    paddingHorizontal: 2,
  },
  slotTitle: { fontSize: 11, fontWeight: '800', color: colors.text },
  slotRange: { fontSize: 8.5, fontWeight: '500', color: colors.sub },
  cell: {
    flex: 1,
    padding: 2,
    gap: 3,
    justifyContent: 'center',
    borderRightWidth: 0.5,
    borderRightColor: '#f1f5f9',
  },
  card: {
    flex: 1,
    borderRadius: 6,
    paddingHorizontal: 3,
    paddingVertical: 5,
    justifyContent: 'center',
    alignItems: 'center',
    gap: 2,
  },
  cardExisting: {
    backgroundColor: '#f1f5f9',
    borderWidth: 1,
    borderColor: '#cbd5e1',
  },
  cardRecommended: {
    backgroundColor: '#eff6ff',
    borderWidth: 1.5,
    borderStyle: 'dashed',
    borderColor: '#2563eb',
  },
  cardSearching: {
    backgroundColor: '#fff7ed',
    borderWidth: 2,
    borderColor: '#f97316',
  },
  cardCompleted: {
    backgroundColor: '#10b981',
    borderWidth: 1,
    borderColor: '#059669',
  },
  cardPrefix: { fontSize: 10, fontWeight: '800' },
  cardTitle: { fontSize: 10.5, fontWeight: '800', textAlign: 'center', lineHeight: 13 },
  cardSub: { fontSize: 9, fontWeight: '600', textAlign: 'center', lineHeight: 11 },
  cardPax: { fontSize: 9, fontWeight: '700', opacity: 0.9, textAlign: 'center' },
  emptySlotBtn: { flex: 1, justifyContent: 'center', alignItems: 'center', borderRadius: 6 },
  emptySlotPlus: { fontSize: 16, fontWeight: '400', color: '#e2e8f0' },
});

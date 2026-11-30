// 메인 홈(일정) 화면: 에브리타임 스타일 7일(일~토) × 24시간 타임테이블을 메인으로 구성한다.
// 기존 캘린더 일정, AI 빈 시간 맞춤 추천 일정, 현재 예매 진행 중 일정, 예매 완료 일정을 육안으로 구분해 표시한다.
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  View,
  Text,
  ScrollView,
  ActivityIndicator,
  TouchableOpacity,
  TextInput,
  KeyboardAvoidingView,
  Keyboard,
  Platform,
  Alert,
  StyleSheet,
} from 'react-native';
import { analyzeEvents, correctCategory, syncCalendar, getRecommendations, sendRecommendationFeedback } from '../api';
import {
  fetchDeviceCalendarEvents,
  seedVirtualEventsToPhoneCalendar,
  clearVirtualEventsFromPhoneCalendar,
} from '../calendarSync';
import { Button, Tag } from '../components';
import TimetableGrid, { getWeekBounds } from '../components/TimetableGrid';
import { colors } from '../theme';
import { parseHourFromText } from '../timeParse';

const CATEGORY_OPTIONS = [
  { key: 'TRAIN', name: '기차(KTX)' },
  { key: 'BASEBALL', name: '프로야구' },
  { key: 'CONCERT', name: '콘서트' },
  { key: 'MUSICAL', name: '뮤지컬/연극' },
  { key: 'POPUP', name: '팝업/전시' },
  { key: 'CAMPING', name: '캠핑/글램핑' },
  { key: 'GENERAL', name: '일반 일정' },
];

function formatDateTimeLabel(isoStr) {
  if (!isoStr) return '';
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return '';
  const days = ['일', '월', '화', '수', '목', '금', '토'];
  return `${d.getMonth() + 1}/${d.getDate()} (${days[d.getDay()]}) ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

export default function CalendarScreen({
  onPickEvent,
  completedTitles = [],
  activeTitles = [],
}) {
  const [weekOffset, setWeekOffset] = useState(0); // 0: 이번 주, 1: 다음 주
  const [events, setEvents] = useState([]);
  const [results, setResults] = useState([]);
  const [recommendations, setRecommendations] = useState([]);
  const [customRecommendations, setCustomRecommendations] = useState([]);
  const [selectedItem, setSelectedItem] = useState(null);
  const [editingCategory, setEditingCategory] = useState(false);
  const [correctedNotice, setCorrectedNotice] = useState(false);
  const [visionBackend, setVisionBackend] = useState('gemini'); // 'gemini' | 'local'
  const [emptySlot, setEmptySlot] = useState(null);
  const [promptText, setPromptText] = useState('');
  const [submittingPrompt, setSubmittingPrompt] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    setEditingCategory(false);
    setCorrectedNotice(false);
  }, [selectedItem?.id]);

  const handleCorrectCategory = useCallback(async (opt) => {
    if (!selectedItem) return;
    const nextAnalysis = {
      ...(selectedItem.analysis || {}),
      category_key: opt.key,
      category_name: opt.name,
    };

    // 1) 팝업 내부 즉시 갱신
    setSelectedItem((prev) => (prev ? { ...prev, analysis: nextAnalysis } : null));
    setEditingCategory(false);
    setCorrectedNotice(true);

    // 2) 시간표 그리드 상태도 즉시 반영
    if (selectedItem.isCustomPrompt) {
      setCustomRecommendations((prev) =>
        prev.map((r) => (r.id === selectedItem.id ? { ...r, category_key: opt.key, category_name: opt.name } : r)),
      );
    } else if (selectedItem.isRecommendation) {
      setRecommendations((prev) =>
        prev.map((r) => (r.title === selectedItem.title ? { ...r, category_key: opt.key, category_name: opt.name } : r)),
      );
    } else {
      const idx = events.findIndex((ev) => ev.id === selectedItem.id || (ev.title === selectedItem.title && ev.startDate === selectedItem.startDate));
      if (idx >= 0) {
        setResults((prev) => prev.map((res, i) => (i === idx ? { ...res, category_key: opt.key, category_name: opt.name } : res)));
      }
    }

    // 3) 서버에 Active Learning 오답 교정 피드백 전송 (verified_corrections.csv 저장 + 백그라운드 재학습)
    try {
      await correctCategory({
        text: selectedItem.title,
        categoryKey: opt.key,
        partySize: selectedItem.analysis?.party_size || '1인석',
      });
    } catch {
      // 서버 일시 오류 시에도 UI 변경은 유지
    }
  }, [selectedItem, events]);

  const refreshRecommendations = useCallback(async () => {
    try {
      const recData = await getRecommendations();
      setRecommendations(recData.recommendations || []);
    } catch {
      // 추천 조회 실패 시 메인 타임테이블 표시는 유지한다.
    }
  }, []);

  const analyzeAndSet = useCallback(async (targetEvents) => {
    setEvents(targetEvents);
    if (targetEvents.length === 0) {
      setResults([]);
      setLoading(false);
      return;
    }
    try {
      const data = await analyzeEvents(targetEvents);
      setResults(data.results || []);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  const loadDeviceCalendar = useCallback(async () => {
    setLoading(true);
    setError('');
    setResults([]);
    try {
      // 과거 60일(취향 학습) + 미래 21일(타임테이블 표시 & 빈 시간 탐지)
      const allDeviceEvents = await fetchDeviceCalendarEvents(60, 21);

      if (allDeviceEvents.length > 0) {
        const syncPayload = allDeviceEvents.map((ev) => ({
          id: String(ev.id),
          title: ev.title,
          location: ev.location || '',
          memo: ev.memo || '',
          start_time: new Date(ev.startDate).toISOString(),
          end_time: new Date(ev.endDate || ev.startDate).toISOString(),
          all_day: !!ev.allDay,
        }));
        const syncRes = await syncCalendar(syncPayload);
        setRecommendations(syncRes.recommendations || []);
      } else {
        await refreshRecommendations();
      }

      // 타임테이블에는 이번 주 + 향후 3주 이내 일정을 전달한다.
      const { sunday } = getWeekBounds(0);
      const visibleEvents = allDeviceEvents.filter(
        (ev) => !ev.allDay && new Date(ev.endDate || ev.startDate) >= sunday,
      );
      await analyzeAndSet(visibleEvents);
    } catch (e) {
      setError(e.message || '폰 캘린더를 불러오지 못했습니다.');
      setLoading(false);
    }
  }, [analyzeAndSet, refreshRecommendations]);

  const handleSeedPhoneCalendar = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const count = await seedVirtualEventsToPhoneCalendar();
      Alert.alert(
        '가상 과거 일정 기입 완료',
        `스마트폰 기본 캘린더에 지난 60일 치 가상 일정 ${count}개를 입력했습니다.\n이제 폰 캘린더를 읽어와 취향을 학습합니다.`,
      );
      await loadDeviceCalendar();
    } catch (e) {
      setError(e.message || '폰 캘린더에 일정을 기입하지 못했습니다.');
      setLoading(false);
    }
  }, [loadDeviceCalendar]);

  const handleClearPhoneCalendar = useCallback(async () => {
    try {
      const deleted = await clearVirtualEventsFromPhoneCalendar();
      Alert.alert('정리 완료', `스마트폰 캘린더에서 테스트 일정 ${deleted}개를 삭제했습니다.`);
      await loadDeviceCalendar();
    } catch (e) {
      setError(e.message);
    }
  }, [loadDeviceCalendar]);

  useEffect(() => {
    loadDeviceCalendar();
  }, [loadDeviceCalendar]);

  const handleRecommendationFeedback = useCallback(async (item, action) => {
    try {
      if (item.isCustomPrompt) {
        if (action === 'dismiss') {
          setCustomRecommendations((prev) =>
            prev.filter((r) => r.id !== item.id && !(r.title === item.title && r.start_time === item.startDate)),
          );
          setSelectedItem(null);
          return;
        }
        // 사용자가 직접 추가한 일정에서 '다른 일정 추천'을 누른 경우, 우선 같은(또는 유사한) 카테고리 내에서 대안을 추천한다.
        await sendRecommendationFeedback(item.title, 'dislike').catch(() => {});

        const SAME_CAT_ALTS = {
          TRAIN: [
            { title: 'KTX 107호 특가 승차권', category_key: 'TRAIN', category_name: '기차(KTX)', location: '서울역' },
            { title: '수서역 SRT 빠른 열차', category_key: 'TRAIN', category_name: '기차(KTX)', location: '수서역' },
            { title: '강릉 바다 힐링 KTX 당일치기', category_key: 'TRAIN', category_name: '기차(KTX)', location: '서울역' },
          ],
          BASEBALL: [
            { title: '프로야구 잠실 더비 (두산 vs LG)', category_key: 'BASEBALL', category_name: '프로야구', location: '잠실야구장' },
            { title: '고척 스카이돔 주말 야구 직관', category_key: 'BASEBALL', category_name: '프로야구', location: '고척스카이돔' },
            { title: '인천 문학 야구장 저녁 경기', category_key: 'BASEBALL', category_name: '프로야구', location: '인천SSG랜더스필드' },
          ],
          CONCERT: [
            { title: '주말 라이브 아레나 콘서트', category_key: 'CONCERT', category_name: '콘서트', location: '올림픽체조경기장 KSPO DOME' },
            { title: '퇴근 후 어쿠스틱 라이브 공연', category_key: 'CONCERT', category_name: '콘서트', location: '예스24 라이브홀' },
            { title: '밴드 단독 스탠딩 콘서트', category_key: 'CONCERT', category_name: '콘서트', location: '잠실실내체육관' },
          ],
          MUSICAL: [
            { title: '대극장 뮤지컬 VIP 관람', category_key: 'MUSICAL', category_name: '뮤지컬/연극', location: '샤롯데씨어터' },
            { title: '주말 마티네 뮤지컬 공연', category_key: 'MUSICAL', category_name: '뮤지컬/연극', location: '블루스퀘어 신한카드홀' },
            { title: '오페라극장 갈라 콘서트', category_key: 'MUSICAL', category_name: '뮤지컬/연극', location: '예술의전당 오페라극장' },
          ],
          POPUP: [
            { title: '성수동 인기 캐릭터 팝업스토어', category_key: 'POPUP', category_name: '팝업/전시', location: '성수동 스페이스' },
            { title: '더현대 서울 특별 전시 사전예약', category_key: 'POPUP', category_name: '팝업/전시', location: '더현대 서울' },
            { title: '한남동 현대 갤러리 기획전', category_key: 'POPUP', category_name: '팝업/전시', location: '한남동 갤러리' },
          ],
          CAMPING: [
            { title: '가평 숲속 프리미엄 글램핑', category_key: 'CAMPING', category_name: '캠핑/글램핑', location: '가평 자연휴양림' },
            { title: '강릉 오션뷰 풀빌라 숙소', category_key: 'CAMPING', category_name: '캠핑/글램핑', location: '강릉 스파 펜션' },
            { title: '홍천 럭셔리 글램핑 1박', category_key: 'CAMPING', category_name: '캠핑/글램핑', location: '홍천 휴양림' },
          ],
        };

        const currentCat = item.analysis?.category_key || 'BASEBALL';
        const sameCatList = (SAME_CAT_ALTS[currentCat] || SAME_CAT_ALTS.BASEBALL).filter(
          (a) => a.title !== item.title,
        );
        const alt = sameCatList[Math.floor(Math.random() * sameCatList.length)] || SAME_CAT_ALTS.BASEBALL[0];

        const nextRec = {
          id: `custom_${Date.now()}`,
          title: alt.title,
          location: alt.location,
          memo: `'${alt.category_name}' 유사 카테고리 대안 추천`,
          start_time: item.startDate,
          end_time: item.endDate,
          category_key: alt.category_key,
          category_name: alt.category_name,
          party_size: item.analysis?.party_size || '2인 이상 연석',
          isCustomPrompt: true,
        };

        setCustomRecommendations((prev) => [
          ...prev.filter((r) => r.id !== item.id && !(r.title === item.title && r.start_time === item.startDate)),
          nextRec,
        ]);
        setSelectedItem({
          id: nextRec.id,
          title: nextRec.title,
          location: nextRec.location,
          memo: nextRec.memo,
          startDate: nextRec.start_time,
          endDate: nextRec.end_time,
          isRecommendation: true,
          isCustomPrompt: true,
          analysis: {
            category_key: nextRec.category_key,
            category_name: nextRec.category_name,
            party_size: nextRec.party_size,
            can_swap: true,
          },
          uiStatus: 'recommended',
        });
        return;
      }

      const res = await sendRecommendationFeedback(item.title, action);
      const nextRecs = res.recommendations || [];
      setRecommendations(nextRecs);

      if (action === 'dislike' && nextRecs.length > 0) {
        const next = nextRecs[0];
        setSelectedItem({
          id: `rec_${next.title}_${next.start_time}`,
          title: next.title,
          location: next.location,
          memo: next.reason,
          startDate: next.start_time,
          endDate: next.end_time,
          isRecommendation: true,
          analysis: {
            category_key: next.category_key,
            category_name: next.category_name,
            party_size: next.party_size,
            can_swap: true,
          },
          uiStatus: 'recommended',
        });
      } else {
        setSelectedItem(null);
      }
    } catch (e) {
      setError(e.message);
      setSelectedItem(null);
    }
  }, []);

  const handleSubmitPrompt = useCallback(async () => {
    const trimmed = promptText.trim();
    if (!trimmed || !emptySlot) return;
    setSubmittingPrompt(true);
    try {
      const res = await analyzeEvents([{ title: trimmed, memo: '', location: '' }]);
      const r = res.results?.[0] || {};
      const start = new Date(emptySlot.date);
      // 문장의 시각은 오전/오후 단어와 누른 시간대 칸을 반영해 24시간제로 보정한다.
      const parsedHour = parseHourFromText(trimmed, emptySlot.slot);
      start.setHours(parsedHour, 0, 0, 0);
      const end = new Date(start.getTime() + 2.5 * 3600 * 1000);

      const newRec = {
        id: `custom_${Date.now()}`,
        title: trimmed,
        location: r.category_name || '',
        memo: `직접 입력 프롬프트 분석 (신뢰도 ${Math.round((r.confidence || 0.99) * 100)}%)`,
        start_time: start.toISOString(),
        end_time: end.toISOString(),
        category_key: r.category_key || 'GENERAL',
        category_name: r.category_name || '일반 일정',
        party_size: r.party_size || '1인석',
        isCustomPrompt: true,
      };

      setCustomRecommendations((prev) => [...prev, newRec]);
      setEmptySlot(null);
      setPromptText('');

      // 생성된 카드를 바로 상세 팝업으로 띄워 원클릭 예매로 이어지도록 한다.
      setSelectedItem({
        id: newRec.id,
        title: newRec.title,
        location: newRec.location,
        memo: newRec.memo,
        startDate: newRec.start_time,
        endDate: newRec.end_time,
        isRecommendation: true,
        isCustomPrompt: true,
        analysis: {
          category_key: newRec.category_key,
          category_name: newRec.category_name,
          party_size: newRec.party_size,
          can_swap: true,
        },
        uiStatus: 'recommended',
      });
    } catch (e) {
      Alert.alert('분석 실패', e.message);
    } finally {
      setSubmittingPrompt(false);
    }
  }, [promptText, emptySlot]);

  // 기존 일정 + AI 추천 일정 + 사용자 직접 프롬프트 일정을 타임테이블 단일 배열로 결합한다.
  const timetableItems = useMemo(() => {
    const merged = events.map((ev, i) => {
      const analysis = results[i] || {};
      let uiStatus = 'existing';
      if (completedTitles.includes(ev.title)) {
        uiStatus = 'completed';
      } else if (activeTitles.includes(ev.title)) {
        uiStatus = 'searching';
      }
      return {
        ...ev,
        analysis,
        uiStatus,
      };
    });

    [...recommendations, ...customRecommendations].forEach((rec) => {
      if (!rec.start_time) return;
      let uiStatus = 'recommended';
      if (completedTitles.includes(rec.title)) {
        uiStatus = 'completed';
      } else if (activeTitles.includes(rec.title)) {
        uiStatus = 'searching';
      }
      merged.push({
        id: rec.id || `rec_${rec.title}_${rec.start_time}`,
        title: rec.title,
        location: rec.location,
        memo: rec.reason || rec.memo,
        startDate: rec.start_time,
        endDate: rec.end_time,
        isRecommendation: true,
        isCustomPrompt: !!rec.isCustomPrompt,
        analysis: {
          category_key: rec.category_key,
          category_name: rec.category_name,
          party_size: rec.party_size,
          can_swap: true,
        },
        uiStatus,
      });
    });

    return merged;
  }, [events, results, recommendations, customRecommendations, completedTitles, activeTitles]);

  const weekLabel = weekOffset === 0 ? '이번 주' : weekOffset === 1 ? '다음 주' : `${weekOffset}주 후`;

  return (
    <View style={{ flex: 1, position: 'relative' }}>
      <ScrollView style={{ flex: 1 }} contentContainerStyle={styles.container}>
      {/* 상단 타이틀, 주간 이동 및 폰 동기화 */}
      <View style={styles.topRow}>
        <Text style={styles.title}>내 시간표</Text>
        <View style={styles.topActions}>
          <View style={styles.weekNav}>
            <TouchableOpacity
              style={styles.weekNavBtn}
              onPress={() => setWeekOffset((w) => Math.max(0, w - 1))}
              disabled={weekOffset === 0}
            >
              <Text style={[styles.weekNavArrow, weekOffset === 0 && { opacity: 0.3 }]}>◀</Text>
            </TouchableOpacity>
            <Text style={styles.weekNavLabel}>{weekLabel}</Text>
            <TouchableOpacity
              style={styles.weekNavBtn}
              onPress={() => setWeekOffset((w) => Math.min(2, w + 1))}
            >
              <Text style={styles.weekNavArrow}>▶</Text>
            </TouchableOpacity>
          </View>
          <TouchableOpacity style={styles.syncBtn} onPress={loadDeviceCalendar}>
            <Text style={styles.syncBtnText}>↻ 동기화</Text>
          </TouchableOpacity>
        </View>
      </View>

      {loading && <ActivityIndicator style={{ marginVertical: 24 }} color={colors.text} />}

      {!!error && (
        <View style={styles.errorBox}>
          <Text style={styles.errorText}>{error}</Text>
          <Button
            title="다시 시도"
            kind="secondary"
            onPress={loadDeviceCalendar}
          />
        </View>
      )}

      {/* 에브리타임 스타일 7일 타임테이블 */}
      {!loading && !error && (
        <TimetableGrid
          weekOffset={weekOffset}
          items={timetableItems}
          onPressItem={(item) => setSelectedItem(item)}
          onPressEmptySlot={(slotInfo) => {
            setEmptySlot(slotInfo);
            setPromptText('');
          }}
        />
      )}

      {/* 테스트용 가상 과거 일정 30개 심기 / 지우기 */}
      {!loading && !error && (
        <View style={styles.seedRow}>
          <TouchableOpacity style={styles.seedBtn} onPress={handleSeedPhoneCalendar}>
            <Text style={styles.seedBtnText}>📅 폰 캘린더에 과거 일정 30개 심기</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.clearBtn} onPress={handleClearPhoneCalendar}>
            <Text style={styles.clearBtnText}>지우기</Text>
          </TouchableOpacity>
        </View>
      )}

      </ScrollView>

      {/* 빈 칸 터치 시 자연어 프롬프트 입력 모달 */}
      {!!emptySlot && (
        <KeyboardAvoidingView
          behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
          style={styles.modalBackdrop}
        >
          <TouchableOpacity
            activeOpacity={1}
            style={StyleSheet.absoluteFill}
            onPress={() => {
              Keyboard.dismiss();
              if (!submittingPrompt) setEmptySlot(null);
            }}
          />
          <View style={styles.modalCard}>
            <View style={styles.modalHeader}>
              <Tag text="✨ AI 자연어 일정 추가" tone="green" />
              <TouchableOpacity onPress={() => !submittingPrompt && setEmptySlot(null)}>
                <Text style={styles.modalClose}>✕</Text>
              </TouchableOpacity>
            </View>
            <Text style={styles.modalTitle}>
              {emptySlot.date.getMonth() + 1}/{emptySlot.date.getDate()} ({emptySlot.dayName}) {emptySlot.slot.label} ({emptySlot.slot.range}시)
            </Text>
            <Text style={styles.promptGuide}>
              하고 싶은 활동을 편하게 적어주시면 딥러닝이 자동으로 예매 종류와 인원수를 분석해 추천해 드려요.
            </Text>
            <TextInput
              style={styles.promptInput}
              placeholder="예: 친구랑 잠실에서 야구 직관하고 싶어"
              placeholderTextColor="#94a3b8"
              value={promptText}
              onChangeText={setPromptText}
              returnKeyType="done"
              onSubmitEditing={handleSubmitPrompt}
              autoFocus
            />
            <Button
              title={submittingPrompt ? '딥러닝 분석 중...' : 'AI 분석 및 추천받기'}
              disabled={submittingPrompt || !promptText.trim()}
              onPress={() => {
                Keyboard.dismiss();
                handleSubmitPrompt();
              }}
            />
          </View>
        </KeyboardAvoidingView>
      )}

      {/* iOS display:none 전환 시 네이티브 Modal 충돌을 막기 위한 순수 View 오버레이 팝업 */}
      {!!selectedItem && (
        <View style={styles.modalBackdrop}>
          <TouchableOpacity
            activeOpacity={1}
            style={StyleSheet.absoluteFill}
            onPress={() => setSelectedItem(null)}
          />
          <View style={styles.modalCard}>
            <View style={styles.modalHeader}>
              <Tag
                text={
                  selectedItem.uiStatus === 'recommended'
                    ? '💡 AI 맞춤 추천'
                    : selectedItem.uiStatus === 'searching'
                    ? '🔍 티켓 찾는 중'
                    : selectedItem.uiStatus === 'completed'
                    ? '✓ 예매 완료'
                    : '내 일정'
                }
                tone={selectedItem.uiStatus === 'completed' || selectedItem.uiStatus === 'recommended' ? 'green' : 'gray'}
              />
              <TouchableOpacity onPress={() => setSelectedItem(null)}>
                <Text style={styles.modalClose}>✕</Text>
              </TouchableOpacity>
            </View>

            <Text style={styles.modalTitle}>{selectedItem.title}</Text>
            <Text style={styles.modalMeta}>🗓 {formatDateTimeLabel(selectedItem.startDate)}</Text>
            {!!selectedItem.location && <Text style={styles.modalMeta}>📍 {selectedItem.location}</Text>}
            {!!selectedItem.memo && <Text style={styles.modalMemo}>{selectedItem.memo}</Text>}

            <View style={styles.tags}>
              <Tag text={selectedItem.analysis?.category_name || '일반'} tone="green" />
              <Tag text={selectedItem.analysis?.party_size || '1인석'} />
              <TouchableOpacity
                style={styles.editCatBtn}
                onPress={() => setEditingCategory((v) => !v)}
              >
                <Text style={styles.editCatBtnText}>
                  {editingCategory ? '닫기' : '✎ 종류 변경'}
                </Text>
              </TouchableOpacity>
            </View>

            {correctedNotice && !editingCategory && (
              <Text style={styles.correctedText}>✓ AI에 교정 피드백이 반영되어 다음 학습에 우선 적용됩니다.</Text>
            )}

            {editingCategory && (
              <View style={styles.catGrid}>
                {CATEGORY_OPTIONS.map((opt) => {
                  const isCurrent = selectedItem.analysis?.category_key === opt.key;
                  return (
                    <TouchableOpacity
                      key={opt.key}
                      style={[styles.catChip, isCurrent && styles.catChipActive]}
                      onPress={() => handleCorrectCategory(opt)}
                    >
                      <Text style={[styles.catChipText, isCurrent && styles.catChipTextActive]}>
                        {opt.name}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>
            )}

            {(() => {
              const isPastEvent = selectedItem.startDate
                ? new Date(selectedItem.startDate).getTime() < Date.now()
                : false;

              if (isPastEvent) {
                return (
                  <View style={{ marginTop: 8, gap: 8 }}>
                    <View style={styles.pastNoticeBox}>
                      <Text style={styles.pastNoticeText}>⏰ 이미 지난 일정이라 자동 예매가 비활성화되었어요.</Text>
                    </View>
                    {selectedItem.isCustomPrompt && (
                      <TouchableOpacity
                        style={styles.recDismissBtn}
                        onPress={() => handleRecommendationFeedback(selectedItem, 'dismiss')}
                      >
                        <Text style={styles.recDismissText}>✕ 이 일정 삭제</Text>
                      </TouchableOpacity>
                    )}
                  </View>
                );
              }

              if (selectedItem.analysis?.category_key && selectedItem.analysis.category_key !== 'GENERAL') {
                return (
                  <View style={{ marginTop: 8, gap: 8 }}>
                    <View style={styles.visionPickerWrap}>
                      <Text style={styles.visionPickerLabel}>탐색 AI 모델 선택</Text>
                      <View style={styles.visionPickerRow}>
                        <TouchableOpacity
                          style={[styles.visionChip, visionBackend === 'gemini' && styles.visionChipActive]}
                          onPress={() => setVisionBackend('gemini')}
                        >
                          <Text style={[styles.visionChipText, visionBackend === 'gemini' && styles.visionChipTextActive]}>
                            🧠 Gemini VLM
                          </Text>
                        </TouchableOpacity>
                        <TouchableOpacity
                          style={[styles.visionChip, visionBackend === 'local' && styles.visionChipActive]}
                          onPress={() => setVisionBackend('local')}
                        >
                          <Text style={[styles.visionChipText, visionBackend === 'local' && styles.visionChipTextActive]}>
                            ⚡ 자체 Vision CNN
                          </Text>
                        </TouchableOpacity>
                      </View>
                    </View>
                    <Button
                      title={
                        selectedItem.uiStatus === 'completed'
                          ? '이미 예매 완료됨 (다시 예매)'
                          : `${selectedItem.analysis.category_name} 자동 예매 시작`
                      }
                      kind={selectedItem.uiStatus === 'completed' ? 'secondary' : 'primary'}
                      onPress={() => {
                        const picked = selectedItem;
                        setSelectedItem(null);
                        onPickEvent(picked, picked.analysis, visionBackend);
                      }}
                    />
                    {selectedItem.isRecommendation && (
                      <View style={styles.recFeedbackRow}>
                        <TouchableOpacity
                          style={styles.recFeedbackBtn}
                          onPress={() => handleRecommendationFeedback(selectedItem, 'dislike')}
                        >
                          <Text style={styles.recFeedbackText}>🔄 다른 일정 추천</Text>
                        </TouchableOpacity>
                        <TouchableOpacity
                          style={styles.recDismissBtn}
                          onPress={() => handleRecommendationFeedback(selectedItem, 'dismiss')}
                        >
                          <Text style={styles.recDismissText}>{selectedItem.isCustomPrompt ? '✕ 삭제' : '✕ 추천 취소'}</Text>
                        </TouchableOpacity>
                      </View>
                    )}
                  </View>
                );
              }

              if (selectedItem.isCustomPrompt) {
                return (
                  <View style={{ marginTop: 8, gap: 8 }}>
                    <Text style={styles.promptGuide}>예매가 필요한 일정이라면 종류를 선택해 바로 시작할 수 있어요:</Text>
                    <View style={styles.recFeedbackRow}>
                      <TouchableOpacity
                        style={styles.recFeedbackBtn}
                        onPress={() => {
                          const picked = selectedItem;
                          setSelectedItem(null);
                          onPickEvent(picked, { ...picked.analysis, category_key: 'TRAIN', category_name: '기차(KTX)' }, visionBackend);
                        }}
                      >
                        <Text style={styles.recFeedbackText}>🚆 기차(KTX)</Text>
                      </TouchableOpacity>
                      <TouchableOpacity
                        style={styles.recFeedbackBtn}
                        onPress={() => {
                          const picked = selectedItem;
                          setSelectedItem(null);
                          onPickEvent(picked, { ...picked.analysis, category_key: 'BASEBALL', category_name: '프로야구' }, visionBackend);
                        }}
                      >
                        <Text style={styles.recFeedbackText}>⚾ 프로야구</Text>
                      </TouchableOpacity>
                      <TouchableOpacity
                        style={styles.recFeedbackBtn}
                        onPress={() => {
                          const picked = selectedItem;
                          setSelectedItem(null);
                          onPickEvent(picked, { ...picked.analysis, category_key: 'CONCERT', category_name: '콘서트' }, visionBackend);
                        }}
                      >
                        <Text style={styles.recFeedbackText}>🎤 콘서트</Text>
                      </TouchableOpacity>
                    </View>
                    <TouchableOpacity
                      style={styles.recDismissBtn}
                      onPress={() => handleRecommendationFeedback(selectedItem, 'dismiss')}
                    >
                      <Text style={styles.recDismissText}>✕ 이 일정 삭제</Text>
                    </TouchableOpacity>
                  </View>
                );
              }
              return null;
            })()}
          </View>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { padding: 18, paddingBottom: 32, gap: 12 },
  topRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingRight: 42 },
  title: { color: colors.text, fontSize: 24, fontWeight: '800' },
  topActions: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  weekNav: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: colors.surface, borderRadius: 10, paddingHorizontal: 6, paddingVertical: 4 },
  weekNavBtn: { paddingHorizontal: 5, paddingVertical: 2 },
  weekNavArrow: { fontSize: 12, fontWeight: '700', color: colors.text },
  weekNavLabel: { fontSize: 12, fontWeight: '700', color: colors.text, minWidth: 40, textAlign: 'center' },
  syncBtn: { backgroundColor: colors.text, borderRadius: 10, paddingHorizontal: 9, paddingVertical: 6 },
  syncBtnText: { color: '#ffffff', fontSize: 11, fontWeight: '700' },
  errorBox: { backgroundColor: colors.surface, borderRadius: 16, padding: 18, gap: 12 },
  errorText: { color: colors.danger, fontSize: 14, lineHeight: 20 },
  seedRow: { flexDirection: 'row', gap: 8, marginTop: 4 },
  seedBtn: { flex: 1, backgroundColor: colors.surface, borderRadius: 12, padding: 11, borderWidth: 1, borderColor: colors.border, alignItems: 'center' },
  seedBtnText: { fontSize: 12, fontWeight: '700', color: colors.text },
  clearBtn: { backgroundColor: colors.surface, borderRadius: 12, paddingHorizontal: 14, justifyContent: 'center', borderWidth: 1, borderColor: colors.border },
  clearBtnText: { fontSize: 12, fontWeight: '600', color: colors.sub },
  modalBackdrop: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, zIndex: 999, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'center', padding: 24 },
  modalCard: { backgroundColor: colors.bg, borderRadius: 20, padding: 20, gap: 10 },
  modalHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  modalClose: { fontSize: 18, color: colors.sub, padding: 4 },
  modalTitle: { fontSize: 19, fontWeight: '800', color: colors.text, marginTop: 4 },
  modalMeta: { fontSize: 14, color: colors.sub, fontWeight: '600' },
  modalMemo: { fontSize: 13, color: '#1e40af', backgroundColor: '#eff6ff', padding: 10, borderRadius: 10, lineHeight: 19 },
  tags: { flexDirection: 'row', gap: 6, flexWrap: 'wrap', marginTop: 2 },
  recFeedbackRow: { flexDirection: 'row', gap: 8 },
  recFeedbackBtn: { flex: 1, backgroundColor: '#eff6ff', borderWidth: 1, borderColor: '#bfdbfe', borderRadius: 12, paddingVertical: 11, alignItems: 'center' },
  recFeedbackText: { color: '#1d4ed8', fontSize: 13, fontWeight: '700' },
  recDismissBtn: { flex: 1, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, borderRadius: 12, paddingVertical: 11, alignItems: 'center' },
  recDismissText: { color: colors.sub, fontSize: 13, fontWeight: '600' },
  pastNoticeBox: { backgroundColor: '#f8fafc', borderWidth: 1, borderColor: '#e2e8f0', borderRadius: 12, padding: 12, alignItems: 'center' },
  pastNoticeText: { color: colors.sub, fontSize: 13, fontWeight: '600' },
  editCatBtn: { paddingHorizontal: 10, paddingVertical: 5, borderRadius: 99, borderWidth: 1, borderColor: '#cbd5e1', backgroundColor: '#f8fafc' },
  editCatBtnText: { fontSize: 12, fontWeight: '600', color: '#475569' },
  correctedText: { fontSize: 12, color: '#059669', fontWeight: '600', marginTop: 2 },
  catGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, backgroundColor: '#f8fafc', padding: 10, borderRadius: 12, borderWidth: 1, borderColor: '#e2e8f0' },
  catChip: { paddingHorizontal: 10, paddingVertical: 7, borderRadius: 8, backgroundColor: '#ffffff', borderWidth: 1, borderColor: '#cbd5e1' },
  catChipActive: { backgroundColor: '#dcfce7', borderColor: '#16a34a' },
  catChipText: { fontSize: 12, fontWeight: '600', color: '#475569' },
  catChipTextActive: { color: '#15803d', fontWeight: '700' },
  visionPickerWrap: { gap: 6, marginBottom: 2 },
  visionPickerLabel: { fontSize: 12, fontWeight: '700', color: colors.sub },
  visionPickerRow: { flexDirection: 'row', gap: 8 },
  visionChip: {
    flex: 1, paddingVertical: 9, borderRadius: 10, alignItems: 'center',
    backgroundColor: '#f8fafc', borderWidth: 1, borderColor: '#cbd5e1',
  },
  visionChipActive: { backgroundColor: '#eff6ff', borderColor: '#2563eb' },
  visionChipText: { fontSize: 12, fontWeight: '600', color: '#475569' },
  visionChipTextActive: { color: '#1d4ed8', fontWeight: '800' },
  promptGuide: { fontSize: 13, color: colors.sub, lineHeight: 19 },
  promptInput: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 12,
    padding: 12,
    fontSize: 15,
    color: colors.text,
    backgroundColor: colors.surface,
    minHeight: 48,
  },
});

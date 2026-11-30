// 내 예매 화면: 2개 이상의 티켓 예매 작업을 동시에 추적하고 독립적으로 결제 승인한다.
// 포털 타일 시각 탐색 -> 좌석 선점 -> 카드 정보 자동 입력까지는 에이전트가 병렬 수행하고,
// 최종 결제는 반드시 사용자가 각 카드의 버튼을 직접 눌러 승인한다.
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { View, Text, ScrollView, ActivityIndicator, Image, TouchableOpacity, StyleSheet } from 'react-native';
import { startWatch, getJob, payJob, cancelJob } from '../api';
import { addConfirmedTicketToPhoneCalendar } from '../calendarSync';
import { notifyTicketHeld } from '../notifications';
import { Button, StepBar, Tag } from '../components';
import { config } from '../config';
import { maskCard } from '../payment';
import { colors } from '../theme';

const POLL_INTERVAL_MS = 1000;

export default function AlertScreen({
  pendingRequest,
  onConsumedRequest,
  onCompleteEvent,
  onJobsSummaryChange,
}) {
  // 각 원소: { localId, settings, job, ticket, calendarEvent, error }
  const [items, setItems] = useState([]);
  const itemsRef = useRef(items);
  itemsRef.current = items;
  const notifiedHeldIds = useRef(new Set());
  // 결제 승인 직후 "이동 시간을 반영해 예매했어요" 안내 팝업 내용
  const [travelNotice, setTravelNotice] = useState(null);
  // AI 실시간 시선 미리보기 확대 모달 상태 ({ uri, caption })
  const [zoomPreview, setZoomPreview] = useState(null);

  // 새 예매 요청이 들어오면 목록 최상단에 추가하고 즉시 감시 시작
  const launchWatch = useCallback(async (reqSettings) => {
    const localId = `${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
    const newItem = {
      localId,
      settings: reqSettings,
      job: { status: 'watching', message: '서버에 예매 작업을 등록하고 있어요...' },
      ticket: null,
      calendarEvent: null,
      error: '',
    };
    setItems((prev) => [newItem, ...prev]);

    try {
      const created = await startWatch(reqSettings);
      setItems((prev) =>
        prev.map((it) => (it.localId === localId ? { ...it, job: created } : it)),
      );
    } catch (e) {
      setItems((prev) =>
        prev.map((it) =>
          it.localId === localId
            ? { ...it, job: { status: 'failed', message: e.message }, error: e.message }
            : it,
        ),
      );
    }
  }, []);

  useEffect(() => {
    if (pendingRequest) {
      onConsumedRequest?.();
      launchWatch(pendingRequest);
    }
  }, [pendingRequest, onConsumedRequest, launchWatch]);

  // 진행 중(watching / held)인 모든 작업을 1초마다 병렬 폴링
  useEffect(() => {
    const timer = setInterval(async () => {
      const activeList = itemsRef.current.filter(
        (it) => it.job?.id && (it.job.status === 'watching' || it.job.status === 'held'),
      );
      if (activeList.length === 0) return;

      await Promise.all(
        activeList.map(async (it) => {
          try {
            const latest = await getJob(it.job.id);
            if (latest.status === 'held' && !notifiedHeldIds.current.has(it.job.id)) {
              notifiedHeldIds.current.add(it.job.id);
              notifyTicketHeld(
                it.settings?.eventTitle || it.settings?.categoryName,
                latest.reaction_sec,
              );
            }
            setItems((prev) =>
              prev.map((row) => (row.localId === it.localId ? { ...row, job: latest } : row)),
            );
          } catch (e) {
            setItems((prev) =>
              prev.map((row) =>
                row.localId === it.localId
                  ? { ...row, error: e.message }
                  : row,
              ),
            );
          }
        }),
      );
    }, POLL_INTERVAL_MS);

    return () => clearInterval(timer);
  }, []);

  // 현재 진행 중인 일정 제목들과 전체 상태 요약을 App.js로 동기화
  useEffect(() => {
    const searchingTitles = [];
    let hasHeld = false;
    let hasWatching = false;

    items.forEach((it) => {
      const st = it.job?.status;
      if (st === 'watching' || st === 'held') {
        if (it.settings?.eventTitle) searchingTitles.push(it.settings.eventTitle);
        if (st === 'held') hasHeld = true;
        if (st === 'watching') hasWatching = true;
      }
    });

    const overallStatus = hasHeld ? 'held' : hasWatching ? 'watching' : 'idle';
    onJobsSummaryChange?.({ searchingTitles, overallStatus, count: searchingTitles.length });
  }, [items, onJobsSummaryChange]);

  const approve = async (item) => {
    try {
      const result = await payJob(item.job.id);
      const syncedToPhone = await addConfirmedTicketToPhoneCalendar(result.ticket, item.settings);
      setItems((prev) =>
        prev.map((row) =>
          row.localId === item.localId
            ? {
                ...row,
                job: result.job,
                ticket: result.ticket,
                calendarEvent: result.calendar_event,
                syncedToPhone,
              }
            : row,
        ),
      );
      if (item.settings?.eventTitle && onCompleteEvent) {
        onCompleteEvent(item.settings.eventTitle);
      }
      if (result.ticket?.travel) {
        setTravelNotice({ head: result.ticket.head, ...result.ticket.travel });
      }
    } catch (e) {
      setItems((prev) =>
        prev.map((row) => (row.localId === item.localId ? { ...row, error: e.message } : row)),
      );
    }
  };

  const cancelItem = async (item) => {
    try {
      if (item.job?.id) {
        const res = await cancelJob(item.job.id);
        setItems((prev) =>
          prev.map((row) => (row.localId === item.localId ? { ...row, job: res.job } : row)),
        );
      } else {
        setItems((prev) =>
          prev.map((row) =>
            row.localId === item.localId
              ? { ...row, job: { status: 'cancelled', message: '사용자가 예매를 취소했습니다.' } }
              : row,
          ),
        );
      }
    } catch (e) {
      setItems((prev) =>
        prev.map((row) => (row.localId === item.localId ? { ...row, error: e.message } : row)),
      );
    }
  };

  const removeItem = (localId) => {
    setItems((prev) => prev.filter((row) => row.localId !== localId));
  };

  return (
    <View style={{ flex: 1 }}>
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.title}>내 예매</Text>

      {items.length === 0 && (
        <View style={styles.emptyBox}>
          <Text style={styles.emptyTitle}>진행 중인 예매가 없어요</Text>
          <Text style={styles.desc}>
            [일정] 시간표에서 원하는 일정을 누르면 여러 표를 동시에 찾고, 자리 확보 후 결제 승인만 직접 누르실 수 있어요.
          </Text>
        </View>
      )}

      {items.map((item) => {
        const { localId, settings, job, ticket, calendarEvent, error } = item;
        const step = !job ? 0 : job.status === 'watching' ? 1 : job.status === 'held' ? 2 : job.status === 'paid' ? 3 : 0;
        const remain = Math.max(0, job?.remaining_sec ?? 0);
        const mm = String(Math.floor(remain / 60)).padStart(2, '0');
        const ss = String(remain % 60).padStart(2, '0');

        return (
          <View key={localId} style={styles.jobCard}>
            <View style={styles.jobHeader}>
              <Text style={styles.jobTitle} numberOfLines={1}>
                {settings.eventTitle || settings.categoryName || settings.route}
              </Text>
              <Tag
                text={
                  job?.status === 'watching'
                    ? '🔍 찾는 중'
                    : job?.status === 'held'
                    ? '선점 완료'
                    : job?.status === 'paid'
                    ? '✓ 예매 완료'
                    : job?.status === 'cancelled'
                    ? '취소됨'
                    : '종료'
                }
                tone={job?.status === 'paid' || job?.status === 'held' ? 'green' : 'gray'}
              />
            </View>

            <StepBar step={step} />

            <View style={styles.summary}>
              <Text style={styles.summaryValue}>
                {settings.categoryName || settings.route} · {settings.partySize === '1인석' ? '혼자(1매)' : '2명 이상(연석)'}
              </Text>
              <Text style={styles.summarySub}>
                결제 수단: {config.payment.name} · 카드 {maskCard(config.payment.cardNumber)}
              </Text>
              <Text style={styles.summarySub}>
                탐색 AI: {settings.backend === 'local' ? '⚡ 자체 Vision CNN (로컬 초고속)' : '🧠 Gemini VLM (클라우드)'}
              </Text>
            </View>

            {(job?.status === 'watching' || job?.status === 'held') && (job?.preview_image || (job?.logs && job.logs.length > 0)) && (
              <View style={styles.aiLiveBox}>
                {!!job?.preview_image && (
                  <TouchableOpacity
                    activeOpacity={0.88}
                    style={styles.previewWrap}
                    onPress={() => setZoomPreview({ uri: job.preview_image, caption: job.preview_caption })}
                  >
                    <View style={styles.previewHeader}>
                      <Text style={styles.previewBadge}>👁 AI 실시간 시선 · 터치해 확대</Text>
                      {!!job?.preview_caption && (
                        <Text style={styles.previewCaption} numberOfLines={1}>{job.preview_caption}</Text>
                      )}
                    </View>
                    <Image
                      source={{ uri: job.preview_image }}
                      style={styles.previewImg}
                      resizeMode="contain"
                    />
                  </TouchableOpacity>
                )}
                {job?.logs && job.logs.length > 0 && (
                  <View style={styles.logBox}>
                    <Text style={styles.logTitle}>🤖 실시간 AI 행동 로그</Text>
                    {job.logs.slice(-5).map((entry, idx) => (
                      <Text key={`${entry.time}_${idx}`} style={styles.logLine} numberOfLines={2}>
                        <Text style={styles.logTime}>{entry.time}</Text> · {entry.text}
                      </Text>
                    ))}
                  </View>
                )}
              </View>
            )}

            {job?.status === 'watching' && (
              <View style={styles.centerBox}>
                <ActivityIndicator color={colors.text} />
                <Text style={styles.bigText}>표를 찾고 있어요</Text>
                <Text style={styles.desc}>{job.message || '포털에서 사이트를 찾아 취소표를 감시하고 있어요.'}</Text>
                <Button title="예매 취소하기" kind="secondary" onPress={() => cancelItem(item)} />
              </View>
            )}

            {job?.status === 'held' && (
              <View style={styles.centerBox}>
                <Text style={styles.bigText}>자리를 잡고 카드 정보까지 채웠어요</Text>
                <Text style={styles.timer}>{mm}:{ss}</Text>
                <Text style={styles.desc}>
                  반응 속도 {job.reaction_sec}초 · 카드 번호 자동 입력 완료{'\n'}시간 안에 아래 버튼만 누르면 예매가 확정돼요.
                </Text>
                <Button title="결제 승인하기" onPress={() => approve(item)} />
                <Button title="선점 취소하기" kind="secondary" onPress={() => cancelItem(item)} />
                <Text style={styles.caption}>최종 결제는 내가 직접 눌러야만 진행돼요.</Text>
              </View>
            )}

            {job?.status === 'paid' && (
              <>
                <Text style={styles.bigText}>예매가 완료됐어요</Text>
                <View style={styles.ticket}>
                  <Text style={styles.ticketHead}>{ticket?.head || '예매 완료 티켓'}</Text>
                  <View style={styles.ticketRow}>
                    <View><Text style={styles.ticketLabel}>장소/출발</Text><Text style={styles.ticketValue}>{ticket?.dep || '-'}</Text></View>
                    <View><Text style={styles.ticketLabel}>일시/도착</Text><Text style={styles.ticketValue}>{ticket?.arr || '-'}</Text></View>
                    <View><Text style={styles.ticketLabel}>좌석</Text><Text style={styles.ticketValue}>{ticket?.seat || '-'}</Text></View>
                  </View>
                  <View style={styles.ticketDivider} />
                  <Text style={styles.ticketFoot}>
                    {item.syncedToPhone
                      ? '📱 내 폰 기본 캘린더에 일정 및 2시간 전 알람을 자동 등록했어요!'
                      : calendarEvent
                      ? `일정 등록 완료 · ${calendarEvent.alarm_minutes_before / 60}시간 전에 알려 드릴게요.`
                      : ''}
                  </Text>
                </View>
                <Button title="완료 목록에서 닫기" kind="secondary" onPress={() => removeItem(localId)} />
              </>
            )}

            {(job?.status === 'failed' || job?.status === 'cancelled') && (
              <View style={styles.centerBox}>
                <Text style={styles.bigText}>
                  {job?.status === 'cancelled' ? '예매가 취소되었어요' : '표를 잡지 못했어요'}
                </Text>
                <Text style={job?.status === 'cancelled' ? styles.desc : styles.errorText}>{job.message}</Text>
                <Button title="닫기" kind="secondary" onPress={() => removeItem(localId)} />
              </View>
            )}

            {!!error && <Text style={styles.errorText}>{error}</Text>}
          </View>
        );
      })}
    </ScrollView>

    {travelNotice && (
      <View style={styles.noticeBackdrop}>
        <View style={styles.noticeCard}>
          <Text style={styles.noticeTitle}>🚆 이동 시간을 고려해 예매했어요</Text>
          <Text style={styles.noticeHead}>{travelNotice.head}</Text>
          <View style={styles.noticeBox}>
            {!!travelNotice.origin_address && (
              <Text style={styles.noticeLine}>🏠 현재 위치: {travelNotice.origin_address}</Text>
            )}
            <Text style={styles.noticeLine}>📍 {travelNotice.dep_station}역까지 약 {travelNotice.distance_km}km</Text>
            <Text style={styles.noticeLine}>⏱ 이동 {travelNotice.travel_min}분 + 승차 준비 {travelNotice.buffer_min}분 + 여유 {travelNotice.margin_min || 0}분</Text>
            <Text style={styles.noticeLine}>🕒 {travelNotice.dep_time} 열차 · {travelNotice.leave_by}까지 출발</Text>
          </View>
          <Text style={styles.noticeDesc}>{travelNotice.explanation}</Text>
          <Button title="확인" onPress={() => setTravelNotice(null)} />
        </View>
      </View>
    )}

    {zoomPreview && (
      <View style={styles.zoomBackdrop}>
        <TouchableOpacity
          activeOpacity={1}
          style={StyleSheet.absoluteFill}
          onPress={() => setZoomPreview(null)}
        />
        <View style={styles.zoomCard}>
          <View style={styles.zoomHeader}>
            <Text style={styles.zoomTitle}>👁 AI 실시간 시선 확대</Text>
            <TouchableOpacity onPress={() => setZoomPreview(null)} style={styles.zoomCloseBtn}>
              <Text style={styles.zoomCloseText}>✕ 닫기</Text>
            </TouchableOpacity>
          </View>
          {!!zoomPreview.caption && <Text style={styles.zoomCaption}>{zoomPreview.caption}</Text>}
          <Image
            source={{ uri: zoomPreview.uri }}
            style={styles.zoomImg}
            resizeMode="contain"
          />
        </View>
      </View>
    )}
    </View>
  );
}

const styles = StyleSheet.create({
  noticeBackdrop: {
    position: 'absolute', top: 0, left: 0, right: 0, bottom: 0,
    backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'center', padding: 24,
  },
  noticeCard: { backgroundColor: colors.bg, borderRadius: 24, padding: 22, gap: 12 },
  noticeTitle: { color: colors.text, fontSize: 19, fontWeight: '800' },
  noticeHead: { color: colors.accentText, fontSize: 14, fontWeight: '700' },
  noticeBox: { backgroundColor: colors.surface, borderRadius: 12, padding: 12, gap: 4 },
  noticeLine: { color: colors.text, fontSize: 14, fontWeight: '600' },
  noticeDesc: { color: colors.sub, fontSize: 13, lineHeight: 20 },
  aiLiveBox: { gap: 10 },
  previewWrap: { backgroundColor: '#0f172a', borderRadius: 14, padding: 10, gap: 8 },
  previewHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  previewBadge: { color: '#4ade80', fontSize: 11, fontWeight: '800' },
  previewCaption: { color: '#cbd5e1', fontSize: 11, flex: 1, textAlign: 'right' },
  previewImg: { width: '100%', height: 185, borderRadius: 8, backgroundColor: '#1e293b' },
  logBox: { backgroundColor: '#f8fafc', borderWidth: 1, borderColor: '#e2e8f0', borderRadius: 12, padding: 10, gap: 4 },
  logTitle: { color: '#334155', fontSize: 11, fontWeight: '800', marginBottom: 2 },
  logLine: { color: '#475569', fontSize: 11, lineHeight: 16 },
  logTime: { color: '#0f172a', fontWeight: '700', fontVariant: ['tabular-nums'] },
  zoomBackdrop: {
    position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, zIndex: 60,
    backgroundColor: 'rgba(15,23,42,0.88)', justifyContent: 'center', padding: 16,
  },
  zoomCard: {
    backgroundColor: '#0f172a', borderRadius: 20, padding: 14, gap: 10,
    borderWidth: 1, borderColor: '#334155',
  },
  zoomHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  zoomTitle: { color: '#4ade80', fontSize: 15, fontWeight: '800' },
  zoomCloseBtn: { backgroundColor: '#1e293b', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8 },
  zoomCloseText: { color: '#f8fafc', fontSize: 12, fontWeight: '700' },
  zoomCaption: { color: '#cbd5e1', fontSize: 12 },
  zoomImg: { width: '100%', height: 380, borderRadius: 10, backgroundColor: '#1e293b' },
  container: { padding: 20, paddingBottom: 40, gap: 16 },
  title: { color: colors.text, fontSize: 28, fontWeight: '800' },
  emptyBox: { backgroundColor: colors.surface, borderRadius: 16, padding: 20, gap: 8 },
  emptyTitle: { color: colors.text, fontSize: 17, fontWeight: '700' },
  jobCard: { backgroundColor: colors.bg, borderWidth: 1, borderColor: colors.border, borderRadius: 20, padding: 16, gap: 14 },
  jobHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  jobTitle: { color: colors.text, fontSize: 17, fontWeight: '800', flex: 1 },
  summary: { backgroundColor: colors.surface, borderRadius: 12, padding: 12, gap: 3 },
  summaryValue: { color: colors.text, fontSize: 14, fontWeight: '700' },
  summarySub: { color: colors.sub, fontSize: 12 },
  desc: { color: colors.sub, fontSize: 13, lineHeight: 19, textAlign: 'center' },
  centerBox: { backgroundColor: colors.surface, borderRadius: 14, padding: 18, alignItems: 'center', gap: 10 },
  bigText: { color: colors.text, fontSize: 18, fontWeight: '800', textAlign: 'center' },
  timer: { color: colors.accent, fontSize: 40, fontWeight: '800', fontVariant: ['tabular-nums'] },
  caption: { color: colors.sub, fontSize: 12 },
  ticket: { backgroundColor: colors.surface, borderRadius: 16, padding: 16, gap: 12 },
  ticketHead: { fontSize: 16, fontWeight: '800', color: colors.text, backgroundColor: colors.accent, padding: 10, borderRadius: 10, overflow: 'hidden' },
  ticketRow: { flexDirection: 'row', justifyContent: 'space-between' },
  ticketLabel: { color: colors.sub, fontSize: 11, marginBottom: 2 },
  ticketValue: { color: colors.text, fontSize: 14, fontWeight: '700' },
  ticketDivider: { height: 1, backgroundColor: colors.border },
  ticketFoot: { color: colors.sub, fontSize: 12 },
  errorText: { color: colors.danger, fontSize: 13, textAlign: 'center' },
});

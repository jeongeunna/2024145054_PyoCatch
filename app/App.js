// 앱 진입점: 불필요한 중간 질문 탭('표 찾기')을 없애고
// [일정] -> 원클릭 -> [내 예매(자동 시작)] 2탭 구조로 단순화했다.
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet } from 'react-native';
import { StatusBar } from 'expo-status-bar';
import * as Notifications from 'expo-notifications';
import CalendarScreen from './src/screens/CalendarScreen';
import AlertScreen from './src/screens/AlertScreen';
import SettingsSheet from './src/screens/SettingsSheet';
import TravelTimeModal from './src/components/TravelTimeModal';
import { requestNotificationPermission } from './src/notifications';
import { colors } from './src/theme';

const TABS = [
  { key: 'calendar', label: '일정' },
  { key: 'alert', label: '내 예매' },
];

export default function App() {
  const [tab, setTab] = useState('calendar');
  const [showSettings, setShowSettings] = useState(false);
  const [pendingRequest, setPendingRequest] = useState(null);
  const [completedTitles, setCompletedTitles] = useState([]);
  const [activeTitles, setActiveTitles] = useState([]);
  const [jobStatus, setJobStatus] = useState('idle');
  const [travelFlow, setTravelFlow] = useState(null);
  const travelFlowRef = useRef(null);
  travelFlowRef.current = travelFlow;

  useEffect(() => {
    requestNotificationPermission();
    const sub = Notifications.addNotificationResponseReceivedListener((response) => {
      const targetTab = response.notification.request.content.data?.targetTab;
      if (targetTab === 'alert') {
        setTab('alert');
      }
    });
    return () => sub.remove();
  }, []);

  const handleJobsSummaryChange = useCallback(({ searchingTitles, overallStatus }) => {
    setActiveTitles(searchingTitles);
    setJobStatus(overallStatus);
  }, []);

  const handleConsumedRequest = useCallback(() => {
    setPendingRequest(null);
  }, []);

  const handleCompleteEvent = useCallback((title) => {
    if (!title) return;
    setCompletedTitles((prev) => (prev.includes(title) ? prev : [...prev, title]));
  }, []);

  // 일정을 고르면 딥러닝이 분류한 카테고리와 인원수를 그대로 세팅하고 즉시 감시를 추가한다.
  // 기차는 먼저 현재 위치 기반 이동 시간 팝업을 거쳐 출발 시각을 정한다.
  const launchRequest = (event, analysis, travelChoice, backendOverride) => {
    setPendingRequest({
      categoryKey: analysis.category_key || 'TRAIN',
      categoryName: analysis.category_name || '기차(KTX)',
      route: analysis.category_name || '기차(KTX)',
      partySize: analysis.party_size,
      eventTitle: event.title,
      location: event.location || '',
      startDate: event.startDate || null,
      endDate: event.endDate || null,
      depStation: travelChoice?.depStation || null,
      depTime: travelChoice?.depTime || null,
      travel: travelChoice?.travel || null,
      backend: backendOverride || analysis?.backend || null,
    });
    setTab('alert');
  };

  const handlePickEvent = (event, analysis, backendOverride = null) => {
    if ((analysis.category_key || 'TRAIN') === 'TRAIN') {
      setTravelFlow({ event, analysis, backendOverride });
      return;
    }
    launchRequest(event, analysis, null, backendOverride);
  };

  const handleTravelConfirm = useCallback((choice) => {
    const flow = travelFlowRef.current;
    setTravelFlow(null);
    if (flow) launchRequest(flow.event, flow.analysis, choice, flow.backendOverride);
  }, []);

  return (
    <View style={styles.root}>
      <StatusBar style="dark" />
      <TouchableOpacity style={styles.gear} onPress={() => setShowSettings(true)}>
        <Text style={styles.gearText}>설정</Text>
      </TouchableOpacity>

      {/* 두 탭을 조건부 언마운트하지 않고 display 토글로 유지해 다중 탐색/결제 상태가 초기화되지 않게 한다. */}
      <View style={styles.body}>
        <View style={{ flex: 1, display: tab === 'calendar' ? 'flex' : 'none' }}>
          <CalendarScreen
            onPickEvent={handlePickEvent}
            completedTitles={completedTitles}
            activeTitles={activeTitles}
          />
        </View>
        <View style={{ flex: 1, display: tab === 'alert' ? 'flex' : 'none' }}>
          <AlertScreen
            pendingRequest={pendingRequest}
            onConsumedRequest={handleConsumedRequest}
            onCompleteEvent={handleCompleteEvent}
            onJobsSummaryChange={handleJobsSummaryChange}
          />
        </View>
      </View>

      <View style={styles.tabBar}>
        {TABS.map((t) => {
          const active = tab === t.key;
          const showDot = t.key === 'alert' && (jobStatus === 'watching' || jobStatus === 'held');
          const dotColor = jobStatus === 'held' ? '#10b981' : '#f97316';
          return (
            <TouchableOpacity key={t.key} style={styles.tab} onPress={() => setTab(t.key)}>
              <View style={[styles.indicator, active && { backgroundColor: colors.accent }]} />
              <View style={styles.tabLabelRow}>
                <Text style={[styles.tabText, active && styles.tabActive]}>{t.label}</Text>
                {showDot && <View style={[styles.statusDot, { backgroundColor: dotColor }]} />}
              </View>
            </TouchableOpacity>
          );
        })}
      </View>

      <SettingsSheet visible={showSettings} onClose={() => setShowSettings(false)} />
      <TravelTimeModal flow={travelFlow} onConfirm={handleTravelConfirm} onCancel={() => setTravelFlow(null)} />
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.bg, paddingTop: 56 },
  body: { flex: 1 },
  gear: { position: 'absolute', top: 60, right: 24, zIndex: 10, padding: 6 },
  gearText: { color: colors.sub, fontSize: 14, fontWeight: '600' },
  tabBar: { flexDirection: 'row', borderTopWidth: 1, borderTopColor: colors.border, paddingBottom: 24, backgroundColor: colors.bg },
  tab: { flex: 1, alignItems: 'center', paddingBottom: 12 },
  indicator: { height: 3, width: 28, borderRadius: 2, backgroundColor: 'transparent', marginBottom: 11 },
  tabText: { color: colors.sub, fontSize: 14, fontWeight: '600' },
  tabActive: { color: colors.text, fontWeight: '800' },
  tabLabelRow: { flexDirection: 'row', alignItems: 'center', gap: 5 },
  statusDot: { width: 7, height: 7, borderRadius: 4 },
});

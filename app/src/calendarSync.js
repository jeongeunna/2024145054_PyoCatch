// 스마트폰 기본 캘린더(iOS EventKit / Android CalendarProvider)에서
// 일정을 1회성(On-demand)으로 읽어오고, 테스트용 가상 일정을 기입하는 모듈.
import * as Calendar from 'expo-calendar/legacy';
import { Platform } from 'react-native';

const TEST_MARKER = '[PyoCatch_Test]';

// 지난 60일간 실제 사용자 패턴을 모사한 30개 가상 일정
const VIRTUAL_PAST_30_EVENTS = [
  { title: '두산 vs LG 잠실 더비 직관', location: '잠실야구장', memo: '민수랑 같이 2매', daysAgo: 58, hour: 18, min: 30, dur: 3.5 },
  { title: '팀 주간 정기 회의', location: '회사 대회의실', memo: '필수 참석', daysAgo: 56, hour: 10, min: 0, dur: 1.5 },
  { title: '친구와 고척 스카이돔 야구 관람', location: '고척스카이돔', memo: '연석 예매', daysAgo: 53, hour: 14, min: 0, dur: 3.5 },
  { title: '치과 스케일링 예약', location: '강남 연세치과', memo: '혼자 방문', daysAgo: 51, hour: 11, min: 0, dur: 1.0 },
  { title: '강릉 당일치기 KTX 여행', location: '서울역', memo: '2명 함께', daysAgo: 49, hour: 9, min: 0, dur: 6.0 },
  { title: '아이유 단독 콘서트 관람', location: '올림픽체조경기장 KSPO DOME', memo: '친구와 2매', daysAgo: 46, hour: 18, min: 0, dur: 3.0 },
  { title: '오전 개발 스탠드업 미팅', location: '판교 오피스', memo: '고정 일정', daysAgo: 44, hour: 9, min: 30, dur: 1.0 },
  { title: '잠실 야구장 테이블석 응원', location: '잠실야구장', memo: '2명 함께', daysAgo: 42, hour: 18, min: 30, dur: 3.5 },
  { title: '성수동 캐릭터 팝업스토어', location: '성수동 스페이스', memo: '주말 데이트', daysAgo: 39, hour: 14, min: 0, dur: 2.0 },
  { title: '대전 본사 출장 KTX', location: '서울역', memo: '혼자 출장', daysAgo: 37, hour: 8, min: 0, dur: 4.0 },
  { title: '프로야구 문학 원정 직관', location: '인천SSG랜더스필드', memo: '민수랑 2매', daysAgo: 35, hour: 17, min: 0, dur: 3.5 },
  { title: '오페라의 유령 뮤지컬 관람', location: '샤롯데씨어터', memo: '커플석 예매', daysAgo: 32, hour: 19, min: 0, dur: 3.0 },
  { title: '종합 건강검진 예약', location: '강남 세브란스병원', memo: '금식 필수', daysAgo: 30, hour: 8, min: 30, dur: 2.5 },
  { title: '데이식스 DAY6 콘서트', location: '잠실실내체육관', memo: '친구와 연석', daysAgo: 28, hour: 18, min: 0, dur: 3.0 },
  { title: '가평 숲속 글램핑 1박', location: '가평 자연휴양림', memo: '가족과 함께', daysAgo: 25, hour: 15, min: 0, dur: 6.0 },
  { title: '전공 세미나 발표', location: '학생회관 301호', memo: '시간 엄수', daysAgo: 23, hour: 14, min: 0, dur: 2.0 },
  { title: '수원 KT위즈파크 야구 직관', location: '수원KT위즈파크', memo: '2명 함께', daysAgo: 21, hour: 18, min: 30, dur: 3.5 },
  { title: '더현대 서울 팝업 사전예약', location: '더현대 서울 지하2층', memo: '혼자 방문', daysAgo: 19, hour: 15, min: 0, dur: 1.5 },
  { title: '잠실 야구장 주말 더비 관람', location: '잠실야구장', memo: '연석 예약 필요', daysAgo: 17, hour: 14, min: 0, dur: 3.5 },
  { title: '미용실 커트 예약', location: '홍대 헤어샵', memo: '혼자 감', daysAgo: 15, hour: 19, min: 0, dur: 1.5 },
  { title: '부산행 KTX 기차여행', location: '서울역', memo: '여친이랑 2매', daysAgo: 13, hour: 10, min: 0, dur: 5.0 },
  { title: '팀 프로젝트 중간 점검', location: '회사 대회의실', memo: '필수 참석', daysAgo: 11, hour: 15, min: 0, dur: 1.5 },
  { title: '프로야구 포스트시즌 직관', location: '잠실야구장', memo: '민수랑 같이 2매', daysAgo: 9, hour: 18, min: 30, dur: 3.5 },
  { title: '지킬앤하이드 뮤지컬 예매', location: '블루스퀘어 신한카드홀', memo: '2명 함께', daysAgo: 7, hour: 19, min: 0, dur: 3.0 },
  { title: '정형외과 물리치료', location: '강남 정형외과', memo: '혼자 방문', daysAgo: 6, hour: 18, min: 0, dur: 1.0 },
  { title: '한화 vs KIA 잠실 경기 직관', location: '잠실야구장', memo: '연석 2매', daysAgo: 4, hour: 18, min: 30, dur: 3.5 },
  { title: '카페 자격증 스터디', location: '강남역 스타벅스', memo: '개인 공부', daysAgo: 3, hour: 19, min: 30, dur: 2.0 },
  { title: '서울재즈페스티벌 라이브', location: '올림픽공원 잔디마당', memo: '친구와 2매', daysAgo: 2, hour: 17, min: 0, dur: 4.0 },
  { title: '수서역 SRT 대구 출장', location: '수서역', memo: '1인 출장', daysAgo: 1, hour: 9, min: 0, dur: 4.0 },
  { title: '잠실 야구장 코시 5차전 관람', location: '잠실야구장', memo: '2명 연석', daysAgo: 1, hour: 18, min: 30, dur: 3.5 },
];

/**
 * 기기 캘린더 권한을 요청하고 지정된 기간의 일정을 정제해 반환한다.
 * @param {number} daysPast 과거 며칠 전부터 조회할지 (기본 7일)
 * @param {number} daysFuture 앞으로 며칠 후까지 조회할지 (기본 21일)
 */
export async function fetchDeviceCalendarEvents(daysPast = 0, daysFuture = 21) {
  // 1. OS 캘린더 접근 권한 요청
  const { status } = await Calendar.requestCalendarPermissionsAsync();
  if (status !== 'granted') {
    throw new Error('캘린더 접근 권한이 필요합니다. 스마트폰 설정에서 권한을 허용해 주세요.');
  }

  // 2. 기기에 등록된 모든 이벤트 캘린더 조회
  const calendars = await Calendar.getCalendarsAsync(Calendar.EntityTypes.EVENT);
  if (!calendars || calendars.length === 0) {
    return [];
  }

  // 공휴일/생일 등 시스템 전용 캘린더를 제외하여 실제 개인 일정 위주로 추출
  const targetCalendars = calendars.filter((cal) => {
    const title = (cal.title || '').toLowerCase();
    const isSystemHoliday = title.includes('공휴일') || title.includes('holiday') || title.includes('생일') || title.includes('birthday');
    return !isSystemHoliday;
  });

  const calendarIds = (targetCalendars.length > 0 ? targetCalendars : calendars).map((c) => c.id);

  // 3. 조회 기간 설정 (오늘 00:00 기준 ~ 향후 N일)
  const now = new Date();
  const startDate = new Date(now);
  startDate.setDate(now.getDate() - daysPast);
  startDate.setHours(0, 0, 0, 0);

  const endDate = new Date(now);
  endDate.setDate(now.getDate() + daysFuture);
  endDate.setHours(23, 59, 59, 999);

  // 4. OS 로컬 DB에서 일정 조회 후 앱 표준 포맷으로 변환
  const rawEvents = await Calendar.getEventsAsync(calendarIds, startDate, endDate);

  // 시작 시간 순 정렬 및 빈 제목 필터링
  return rawEvents
    .filter((ev) => ev.title && ev.title.trim().length > 0)
    .sort((a, b) => new Date(a.startDate) - new Date(b.startDate))
    .map((ev) => ({
      id: ev.id,
      title: ev.title.trim(),
      location: (ev.location || '').trim(),
      memo: (ev.notes || '').replace(TEST_MARKER, '').trim(),
      startDate: ev.startDate,
      endDate: ev.endDate,
      allDay: !!ev.allDay,
    }));
}

async function getWritableCalendarId() {
  const { status } = await Calendar.requestCalendarPermissionsAsync();
  if (status !== 'granted') {
    throw new Error('캘린더 접근 권한이 필요합니다.');
  }
  if (Platform.OS === 'ios') {
    try {
      const def = await Calendar.getDefaultCalendarAsync();
      if (def?.id && def.allowsModifications) return def.id;
    } catch {
      // 기본 캘린더 조회 실패 시 전체 목록에서 탐색
    }
  }
  const calendars = await Calendar.getCalendarsAsync(Calendar.EntityTypes.EVENT);
  const writable = calendars.find((c) => c.allowsModifications);
  if (!writable) {
    throw new Error('수정 가능한 스마트폰 기본 캘린더를 찾지 못했습니다.');
  }
  return writable.id;
}

/**
 * 실제 스마트폰 기본 캘린더 앱에 지난 60일간 가상 과거 일정 30개를 직접 기입한다.
 * 아이폰 '캘린더' 앱을 열면 실제로 일정이 추가된 것을 눈으로 확인할 수 있다.
 */
export async function seedVirtualEventsToPhoneCalendar() {
  const calendarId = await getWritableCalendarId();
  // 중복 삽입 방지를 위해 기존 테스트 마커 일정을 먼저 정리한다.
  await clearVirtualEventsFromPhoneCalendar();

  const now = new Date();
  let created = 0;
  for (const item of VIRTUAL_PAST_30_EVENTS) {
    const start = new Date(now);
    start.setDate(now.getDate() - item.daysAgo);
    start.setHours(item.hour, item.min, 0, 0);
    const end = new Date(start.getTime() + item.dur * 3600 * 1000);

    await Calendar.createEventAsync(calendarId, {
      title: item.title,
      location: item.location,
      notes: `${item.memo} ${TEST_MARKER}`.trim(),
      startDate: start,
      endDate: end,
      timeZone: 'Asia/Seoul',
    });
    created += 1;
  }
  return created;
}

/**
 * 테스트를 마친 뒤 스마트폰 캘린더에 심었던 가상 일정([PyoCatch_Test])만 깔끔히 삭제한다.
 */
export async function clearVirtualEventsFromPhoneCalendar() {
  const { status } = await Calendar.requestCalendarPermissionsAsync();
  if (status !== 'granted') return 0;

  const calendars = await Calendar.getCalendarsAsync(Calendar.EntityTypes.EVENT);
  const calendarIds = calendars.filter((c) => c.allowsModifications).map((c) => c.id);
  if (calendarIds.length === 0) return 0;

  const now = new Date();
  const start = new Date(now);
  start.setDate(now.getDate() - 90);
  const end = new Date(now);
  end.setDate(now.getDate() + 30);

  const events = await Calendar.getEventsAsync(calendarIds, start, end);
  let deleted = 0;
  for (const ev of events) {
    if ((ev.notes || '').includes(TEST_MARKER)) {
      await Calendar.deleteEventAsync(ev.id);
      deleted += 1;
    }
  }
  return deleted;
}

/**
 * 결제가 최종 확정된 티켓을 실제 스마트폰 기본 캘린더에 자동 등록하고 2시간 전 알람을 설정한다.
 */
export async function addConfirmedTicketToPhoneCalendar(ticket, settings) {
  try {
    const calendarId = await getWritableCalendarId();
    const now = new Date();
    let start = settings?.startDate ? new Date(settings.startDate) : null;
    if (!start || Number.isNaN(start.getTime())) {
      start = new Date(now);
      start.setDate(now.getDate() + 1);
      start.setHours(18, 30, 0, 0);
    }
    const end = settings?.endDate
      ? new Date(settings.endDate)
      : new Date(start.getTime() + 2.5 * 3600 * 1000);

    const title = `[예매완료] ${ticket?.head || settings?.eventTitle || '티켓 예매'}`;
    const location = ticket?.dep || settings?.location || '';
    const notes = [
      ticket?.seat ? `좌석: ${ticket.seat}` : '',
      ticket?.arr ? `일시/도착: ${ticket.arr}` : '',
      'PyoCatch AI 자동 예매 확정 일정',
    ]
      .filter(Boolean)
      .join(' · ');

    await Calendar.createEventAsync(calendarId, {
      title,
      location,
      notes,
      startDate: start,
      endDate: end,
      timeZone: 'Asia/Seoul',
      alarms: [{ relativeOffset: -120 }],
    });
    return true;
  } catch {
    return false;
  }
}

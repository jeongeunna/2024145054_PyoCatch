// 서버 통신 모듈. 화면 코드가 fetch 세부사항을 몰라도 되도록 분리했다.
import { config } from './config';

const TIMEOUT_MS = 8000;

async function request(path, options = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(`${config.serverUrl}${path}`, {
      headers: { 'Content-Type': 'application/json' },
      signal: controller.signal,
      ...options,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      // 서버 입력 검증 오류(422)는 detail이 목록 형태라 그대로 보여주면 읽을 수 없다.
      const detail = Array.isArray(data.detail) ? '입력한 정보 형식이 올바르지 않아요. 설정에서 다시 확인해 주세요.' : data.detail;
      throw new Error(detail || `서버 오류 (${res.status})`);
    }
    return data;
  } catch (e) {
    const msg = String(e.message || '').toLowerCase();
    const isTimeout = e.name === 'AbortError' || msg.includes('cancel') || msg.includes('abort');
    if (isTimeout) {
      throw new Error(`서버에 연결하지 못했어요.\n주소: ${config.serverUrl}\n같은 와이파이인지, 서버가 켜져 있는지 확인해 주세요.`);
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
}

export const analyzeEvents = (events) =>
  request('/analyze', { method: 'POST', body: JSON.stringify({ events }) });

export const correctCategory = ({ text, categoryKey, partySize = '1인석' }) =>
  request('/analyze/correct', {
    method: 'POST',
    body: JSON.stringify({ text, category_key: categoryKey, party_size: partySize }),
  });

export const syncCalendar = (events) =>
  request('/calendar/sync', { method: 'POST', body: JSON.stringify({ events }) });

export const getRecommendations = () => request('/recommendations');

export const sendRecommendationFeedback = (title, action = 'dislike') =>
  request('/recommendations/feedback', {
    method: 'POST',
    body: JSON.stringify({ title, action }),
  });

export const seedPersona = (persona = 'baseball_fan') =>
  request('/calendar/seed', { method: 'POST', body: JSON.stringify({ persona }) });

export const estimateTravel = ({ lat, lng, depStation, desiredTime, eventStart }) =>
  request('/travel/estimate', {
    method: 'POST',
    body: JSON.stringify({
      lat,
      lng,
      dep_station: depStation || null,
      desired_time: desiredTime || null,
      event_start: eventStart || null,
    }),
  });

export const startWatch = ({ categoryKey, categoryName, partySize, route, eventTitle, startDate, depStation, depTime, travel, backend }) =>
  request('/watch', {
    method: 'POST',
    body: JSON.stringify({
      category_key: categoryKey || 'TRAIN',
      dep_station: depStation || null,
      dep_time: depTime || null,
      event_date: startDate || null,
      travel: travel || null,
      category_name: categoryName || route || '기차(KTX)',
      party_size: partySize,
      route: route || categoryName || '기차(KTX)',
      event_title: eventTitle || '',
      backend: backend || config.detector,
      // 설정에서 등록한 시연용 결제 정보. 서버는 이 값을 작업 상태에 저장하지 않는다.
      payment: {
        name: config.payment.name,
        birth: config.payment.birth,
        card_number: config.payment.cardNumber,
        card_expiry: config.payment.cardExpiry,
        card_pw: config.payment.cardPw,
      },
    }),
  });

export const getJob = (id) => request(`/jobs/${id}`);

export const payJob = (id) => request(`/jobs/${id}/pay`, { method: 'POST' });

export const cancelJob = (id) => request(`/jobs/${id}/cancel`, { method: 'POST' });

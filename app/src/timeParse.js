// 자연어 문장에서 시각(시)을 뽑는 유틸.
// 기존에는 '1시'를 무조건 01시로 해석해, 점심 칸에 "1시에 뭐하자"를 적어도 새벽 칸에 일정이 생겼다.
// 그래서 오전/오후 단어와 사용자가 누른 시간대 칸을 함께 보고 12시간제를 24시간제로 보정한다.

const PM_WORDS = /(오후|저녁|밤|pm)/i;
const AM_WORDS = /(오전|아침|새벽|am)/i;

/**
 * @param {string} text 사용자가 입력한 문장
 * @param {{key: string, defaultHour: number}} slot 사용자가 누른 시간대 칸
 * @returns {number} 0~23 시각
 */
export function parseHourFromText(text, slot) {
  const m = /(\d{1,2})\s*시/.exec(text || '');
  if (!m) return slot.defaultHour;

  let hour = Math.min(24, Math.max(0, parseInt(m[1], 10)));
  if (hour >= 13) return hour % 24; // 이미 24시간제로 쓴 경우("13시", "19시")

  if (PM_WORDS.test(text)) {
    if (hour < 12) hour += 12;
  } else if (AM_WORDS.test(text)) {
    if (hour === 12) hour = 0;
  } else if (hour >= 1 && hour <= 11) {
    // 단어가 없으면 누른 칸으로 추정: 점심·저녁 칸의 '1~11시'는 오후, 밤 칸의 10~11시는 밤
    const afternoonLike = slot.key === 'afternoon' || slot.key === 'evening';
    const lateNight = slot.key === 'night' && hour >= 10;
    if (afternoonLike || lateNight) hour += 12;
  }
  return hour % 24;
}

// 현재 위치 조회 모듈. 권한 요청·타임아웃·실패 처리를 화면 코드에서 분리했다.
import * as Location from 'expo-location';

const LOCATION_TIMEOUT_MS = 10000;

// 좌표 → "경기도 수원시 팔달구 중부대로 123" 형태의 주소 문자열.
// 기기 내장 지오코더를 쓰므로 API 키가 필요 없고, 실패해도 예매 흐름은 막지 않도록 빈 문자열을 돌려준다.
async function reverseGeocodeToAddress(lat, lng) {
  try {
    const [place] = await Location.reverseGeocodeAsync({ latitude: lat, longitude: lng });
    if (!place) return '';
    const parts = [
      place.region,
      place.city || place.subregion,
      place.district,
      place.street || place.name,
      place.streetNumber,
    ].filter(Boolean);
    // 같은 단어가 연속으로 들어오는 경우(예: 서울특별시 서울특별시)를 제거
    return parts.filter((p, i) => p !== parts[i - 1]).join(' ');
  } catch (e) {
    return '';
  }
}

// 위치를 못 얻어도 예매 자체는 막지 않아야 하므로, 실패는 예외 대신 { ok:false, reason }으로 돌려준다.
export async function getCurrentCoords() {
  try {
    const { status } = await Location.requestForegroundPermissionsAsync();
    if (status !== 'granted') {
      return { ok: false, reason: 'denied' };
    }
    // 배터리·속도를 위해 정밀 GPS 대신 균형 정확도로 충분(역까지 거리 추정용)
    const position = await Promise.race([
      Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced }),
      new Promise((_, reject) => setTimeout(() => reject(new Error('timeout')), LOCATION_TIMEOUT_MS)),
    ]);
    const { latitude, longitude } = position.coords;
    const address = await reverseGeocodeToAddress(latitude, longitude);
    return { ok: true, lat: latitude, lng: longitude, address };
  } catch (e) {
    return { ok: false, reason: e.message === 'timeout' ? 'timeout' : 'error' };
  }
}

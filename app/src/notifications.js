// 티켓 좌석 선점(held) 시 앱 밖(백그라운드)에서도 즉시 결제 승인 알림을 띄우는 로컬 알림 모듈.
import * as Notifications from 'expo-notifications';
import { Platform } from 'react-native';

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: true,
    shouldSetBadge: true,
  }),
});

export async function requestNotificationPermission() {
  try {
    if (Platform.OS === 'android') {
      await Notifications.setNotificationChannelAsync('pyocatch-alerts', {
        name: '티켓 선점 알림',
        importance: Notifications.AndroidImportance.MAX,
        vibrationPattern: [0, 250, 250, 250],
      });
    }
    const { status: existingStatus } = await Notifications.getPermissionsAsync();
    if (existingStatus === 'granted') return true;
    const { status } = await Notifications.requestPermissionsAsync();
    return status === 'granted';
  } catch {
    return false;
  }
}

export async function notifyTicketHeld(eventTitle, reactionSec) {
  try {
    const granted = await requestNotificationPermission();
    if (!granted) return;

    await Notifications.scheduleNotificationAsync({
      content: {
        title: '🎟 자리 확보 완료! 지금 결제하세요',
        body: `${eventTitle || '요청하신 티켓'} 좌석을 잡았어요 (${reactionSec ?? '-'}초). 5분 내에 앱에서 결제 승인을 눌러주세요!`,
        sound: true,
        data: { targetTab: 'alert' },
      },
      trigger: null, // 즉시 발송
    });
  } catch {
    // 알림 발송 실패가 예매 흐름에 영향을 주지 않도록 무시한다.
  }
}

// 서버 주소 설정 + 시연용 결제 정보.
// 왜 localhost가 아닌가? 폰에서 localhost는 '폰 자신'을 가리키므로,
// 서버가 돌고 있는 PC의 같은 와이파이 IP를 적어야 한다.
// 앱의 '설정' 화면에서 바꿀 수 있도록 값을 객체로 두어 실행 중에도 수정 가능하게 했다.
// (앱을 완전히 껐다 켜면 아래 기본값으로 돌아간다. 결제 정보를 디스크에 남기지 않기 위해 의도한 동작.)
import { DEMO_PAYMENT } from './payment';

export const config = {
  serverUrl: 'http://192.168.219.101:8000',
  // 에이전트가 쓸 인식기: 'auto'(.env의 LLM_PROVIDER 따름) | 'color' | 'gemini'
  detector: 'auto',
  // 시연용 결제 수단. 반드시 가짜 값만 쓴다. (메모리에만 존재)
  payment: { ...DEMO_PAYMENT },
};

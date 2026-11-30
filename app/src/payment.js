// 결제 정보 입력 보조 함수 모음: 자동 서식, 검증, 실제 카드 의심 경고.
// 화면 파일에서 분리해 두면 입력 규칙을 한 곳에서만 고치면 된다.

// 시연용 기본값. 카드번호는 일부러 카드 번호 검사(Luhn)를 통과하지 않는 가짜 값이다.
export const DEMO_PAYMENT = {
  name: '홍길동',
  birth: '990101',
  cardNumber: '9411000000000000',
  cardExpiry: '12/29',
  cardPw: '12',
};

export const onlyDigits = (text) => String(text || '').replace(/\D/g, '');

// 입력 중에 4자리마다 하이픈을 붙여 보여준다.
export const formatCardNumber = (text) =>
  onlyDigits(text).slice(0, 16).replace(/(\d{4})(?=\d)/g, '$1-');

export const formatExpiry = (text) => {
  const digits = onlyDigits(text).slice(0, 4);
  return digits.length > 2 ? `${digits.slice(0, 2)}/${digits.slice(2)}` : digits;
};

// 생년월일 6자리가 실제 존재하는 월/일인지 대략 확인한다. (연도는 2자리라 월/일만 본다)
function isValidBirth(birth) {
  if (!/^\d{6}$/.test(birth)) return false;
  const month = Number(birth.slice(2, 4));
  const day = Number(birth.slice(4, 6));
  return month >= 1 && month <= 12 && day >= 1 && day <= 31;
}

function isValidExpiry(expiry) {
  if (!/^\d{2}\/\d{2}$/.test(expiry)) return false;
  const month = Number(expiry.slice(0, 2));
  return month >= 1 && month <= 12;
}

// 반환: { ok, errors: { 필드명: 메시지 } }
export function validatePayment(p) {
  const errors = {};
  if (!p.name.trim()) errors.name = '이름을 입력해 주세요.';
  if (!isValidBirth(p.birth)) errors.birth = '생년월일 6자리를 입력해 주세요. (예: 010101)';
  if (onlyDigits(p.cardNumber).length !== 16) errors.cardNumber = '카드번호 16자리를 입력해 주세요.';
  if (!isValidExpiry(p.cardExpiry)) errors.cardExpiry = '유효기간을 월/연 형식으로 입력해 주세요. (예: 12/29)';
  if (!/^\d{2}$/.test(p.cardPw)) errors.cardPw = '비밀번호 앞 2자리를 입력해 주세요.';
  return { ok: Object.keys(errors).length === 0, errors };
}

// Luhn 검사: 진짜 카드 번호는 이 검사를 통과하도록 만들어져 있다.
// 통과하면 실제 카드일 수 있으니 시연용 가짜 번호를 쓰라고 경고하기 위한 용도다.
export function looksLikeRealCard(cardNumber) {
  const digits = onlyDigits(cardNumber);
  if (digits.length !== 16) return false;
  let sum = 0;
  for (let i = 0; i < 16; i += 1) {
    let d = Number(digits[15 - i]);
    if (i % 2 === 1) {
      d *= 2;
      if (d > 9) d -= 9;
    }
    sum += d;
  }
  return sum % 10 === 0;
}

// 카드 뒷 4자리만 보여주기 위한 마스킹. 화면 어디에도 전체 번호를 다시 띄우지 않는다.
export const maskCard = (cardNumber) => {
  const digits = onlyDigits(cardNumber);
  return digits.length >= 4 ? `****-${digits.slice(-4)}` : '미등록';
};


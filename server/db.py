"""
db.py
스마트폰 캘린더 일정과 딥러닝 NLU 분석 결과를 로컬 SQLite DB에 저장/관리하는 모듈.
외부 클라우드 없이 개인 PC 로컬 환경에만 데이터를 보관하여 프라이버시를 지킨다.
"""
import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

DB_PATH = Path(__file__).resolve().parent / "pyocatch.db"


def _compute_hash(ev: Dict[str, Any]) -> str:
    """일정 내용(제목·장소·메모·시간)의 변경 여부를 판별하기 위한 해시를 생성한다."""
    raw = f"{ev.get('title', '')}|{ev.get('location', '')}|{ev.get('memo', '')}|{ev.get('start_time', '')}|{ev.get('end_time', '')}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


class CalendarDB:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self) -> None:
        """일정 및 사용자 취향 프로필 테이블을 초기화한다."""
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS calendar_events (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    location TEXT DEFAULT '',
                    memo TEXT DEFAULT '',
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    all_day INTEGER DEFAULT 0,
                    category_key TEXT DEFAULT 'GENERAL',
                    category_name TEXT DEFAULT '일반 일정',
                    is_hobby INTEGER DEFAULT 0,
                    party_size TEXT DEFAULT '1인석',
                    can_swap INTEGER DEFAULT 1,
                    is_completed INTEGER DEFAULT 0,
                    content_hash TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_profile (
                    category_key TEXT PRIMARY KEY,
                    event_count INTEGER DEFAULT 0,
                    preference_score REAL DEFAULT 0.0,
                    updated_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS recommendation_feedback (
                    title TEXT PRIMARY KEY,
                    action TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            conn.commit()

    def needs_analysis(self, event_id: str, ev: Dict[str, Any]) -> bool:
        """이미 DB에 저장되어 있고 내용 해시가 동일하면 딥러닝 재분석을 건너뛴다."""
        new_hash = _compute_hash(ev)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT content_hash FROM calendar_events WHERE id = ?",
                (event_id,),
            ).fetchone()
        return row is None or row["content_hash"] != new_hash

    def upsert_events(self, analyzed_events: List[Dict[str, Any]]) -> Dict[str, int]:
        """
        분석이 완료된 일정들을 DB에 적재(신규 삽입 또는 변경분 업데이트)한다.
        기존에 기록된 예매 완료 상태(is_completed)는 덮어쓰지 않고 보존한다.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        inserted = 0
        updated = 0
        skipped = 0

        with self._connect() as conn:
            for item in analyzed_events:
                ev_id = str(item["id"])
                content_hash = _compute_hash(item)

                existing = conn.execute(
                    "SELECT content_hash, is_completed FROM calendar_events WHERE id = ?",
                    (ev_id,),
                ).fetchone()

                if existing and existing["content_hash"] == content_hash:
                    skipped += 1
                    continue

                is_completed = existing["is_completed"] if existing else int(item.get("is_completed", 0))

                conn.execute(
                    """
                    INSERT OR REPLACE INTO calendar_events (
                        id, title, location, memo, start_time, end_time, all_day,
                        category_key, category_name, is_hobby, party_size, can_swap,
                        is_completed, content_hash, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ev_id,
                        item["title"],
                        item.get("location", ""),
                        item.get("memo", ""),
                        item["start_time"],
                        item["end_time"],
                        int(bool(item.get("all_day", False))),
                        item.get("category_key", "GENERAL"),
                        item.get("category_name", "일반 일정"),
                        int(bool(item.get("is_hobby", False))),
                        item.get("party_size", "1인석"),
                        int(bool(item.get("can_swap", True))),
                        is_completed,
                        content_hash,
                        now_iso,
                    ),
                )
                if existing:
                    updated += 1
                else:
                    inserted += 1

            conn.commit()

        # 일정이 추가/변경되었을 때만 취향 프로필 점수를 재집계한다.
        if inserted > 0 or updated > 0:
            self.rebuild_user_profile()

        return {"inserted": inserted, "updated": updated, "skipped": skipped}

    def rebuild_user_profile(self) -> List[Dict[str, Any]]:
        """
        DB에 누적된 취미/여가 일정(is_hobby=1, GENERAL 제외)을 집계하여
        카테고리별 선호도 비율(0.0 ~ 1.0)을 user_profile 테이블에 갱신한다.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT category_key, COUNT(*) AS cnt
                FROM calendar_events
                WHERE is_hobby = 1 AND category_key != 'GENERAL'
                GROUP BY category_key
            """).fetchall()

            total = sum(r["cnt"] for r in rows)
            conn.execute("DELETE FROM user_profile")

            profile = []
            for r in rows:
                score = round(r["cnt"] / total, 4) if total > 0 else 0.0
                conn.execute(
                    """
                    INSERT INTO user_profile (category_key, event_count, preference_score, updated_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (r["category_key"], r["cnt"], score, now_iso),
                )
                profile.append({
                    "category_key": r["category_key"],
                    "event_count": r["cnt"],
                    "preference_score": score,
                })

            conn.commit()
        return sorted(profile, key=lambda x: x["preference_score"], reverse=True)

    def get_user_profile(self) -> List[Dict[str, Any]]:
        """저장된 사용자 취향 프로필을 선호도 내림차순으로 반환한다."""
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT category_key, event_count, preference_score, updated_at
                FROM user_profile
                ORDER BY preference_score DESC, event_count DESC
            """).fetchall()
        return [dict(r) for r in rows]

    def get_events(
        self,
        start_after: Optional[str] = None,
        end_before: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """기간 조건에 맞는 일정을 시작 시간 순으로 조회한다."""
        query = "SELECT * FROM calendar_events WHERE 1=1"
        params: List[Any] = []
        if start_after:
            query += " AND end_time >= ?"
            params.append(start_after)
        if end_before:
            query += " AND start_time <= ?"
            params.append(end_before)
        query += " ORDER BY start_time ASC"

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def mark_completed(self, title: str) -> int:
        """예매가 완료된 일정의 상태를 DB에 영구 기록한다."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE calendar_events SET is_completed = 1, updated_at = ? WHERE title = ?",
                (now_iso, title),
            )
            conn.commit()
            return cur.rowcount

    def clear_seed_events(self) -> int:
        """테스트용 가상 데이터(id가 'seed_'로 시작)만 선택적으로 초기화한다."""
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM calendar_events WHERE id LIKE 'seed_%'")
            conn.commit()
        self.rebuild_user_profile()
        return cur.rowcount

    def add_feedback(self, title: str, action: str = "dislike") -> None:
        """사용자의 추천 피드백(dislike / dismiss)을 저장하여 다음 추천에서 제외한다."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO recommendation_feedback (title, action, created_at)
                VALUES (?, ?, ?)
                """,
                (title, action, now_iso),
            )
            conn.commit()

    def get_excluded_titles(self) -> set:
        """사용자가 싫다/취소로 피드백한 티켓 제목 집합을 반환한다."""
        with self._connect() as conn:
            rows = conn.execute("SELECT title FROM recommendation_feedback").fetchall()
        return {r["title"] for r in rows}

    def clear_feedback(self) -> int:
        """저장된 추천 피드백 이력을 초기화한다."""
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM recommendation_feedback")
            conn.commit()
            return cur.rowcount

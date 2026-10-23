# 검토 기록 (Claude ↔ Codex 협업 모드)

AGENTS.md "협업 모드" 절차의 기록. 단계마다 회차별로 남긴다.
결정된 값·배운 것은 `PROGRESS.md`, 검토 과정(누가 무엇을 지적했고 어떻게 반영했는지)은 여기에 쓴다.

형식:
- **회차 N — 초안 검토 / diff 검토** · 판정: APPROVE | REQUEST_CHANGES
  - 지적: …
  - 반영: …(반영함 / 반영 안 함 + 이유)
- 실험 결과, 커밋 해시, 사용자에게 넘긴 사항

---

## 6-2. 만료 처리 (sha 변경 감지 + 캐시 정리)

- 사용자 결정(정책 값): `CACHE_MAX_AGE_DAYS = 7` (2026-10-23, 선택지 중 추천안)

### 회차 1 — 초안 검토 · 판정: REQUEST_CHANGES (Codex, 2026-10-23)
| # | 심각도 | 지적 | 반영 계획 (Claude) |
|---|---|---|---|
| 1 | 상 | delete → upsert 중 upsert 실패 시 기존 청크가 사라짐 (raw만 새 버전) | 순서 변경: 새 청크 upsert → 새 id에 없는 옛 청크만 삭제 → 성공 후 save_raw. 실패 시 옛 데이터 보존 |
| 2 | 상 | 전체 검색 캐시(model_key="")는 갱신된 문서를 인용해도 지워지지 않음 | 캐시에 인용한 모델 목록(`source_models`)을 함께 저장, 무효화 시 model_key 또는 source_models로 판단 |
| 3 | 상 | invalidate 실패 후엔 sha가 같아져 재시도 불가 | 순서 변경: 캐시 무효화를 문서 저장 **전**에 실행 (캐시 삭제는 항상 안전). 문서 저장이 실패하면 sha가 그대로라 다음 실행에서 재시도 |
| 4 | 중 | 카드 본문과 sha가 다른 버전일 수 있음 | 확인 결과 `ModelCard.load()`에 revision 인자 없음 → `hf_hub_download(repo, "README.md", revision=sha)`로 받은 파일을 `ModelCard.load(path)`로 읽어 sha 고정 |
| 5 | 중 | 기존 데이터 이행 계획 부족 (6-1 이전 캐시) | 6-1 이전 캐시는 커밋 4917289 직후 사용자 요청으로 이미 비움(7→0). sha 없는 문서는 "변경됨"으로 보고 재수집 — 전체 재수집은 사용자 확인 후 |
| 6 | 중 | 7일이 승인되지 않은 정책값 / created_at 형식 오류 시 예외 | 7일은 사용자가 AskUserQuestion으로 결정(위 기록) — Codex에 근거 전달 누락이었음. created_at 파싱 실패는 만료로 처리 |
| 7 | 중 | 실험이 정상 경로뿐 | 임시 Chroma 경로에서 실험: 청크 수 감소, sha 없는 문서, 전체 검색 캐시 무효화, 만료 경계, upsert·invalidate 실패 주입 |

- 상태: 반영 계획 작성까지 완료, 코드 미수정. 다음: 수정 초안으로 회차 2 검토

### 회차 2 — 초안 v2 검토 · 판정: REQUEST_CHANGES (Codex)
회차 1 해결 여부: 1 미해결 · 2 미해결 · 3 해결 · 4 해결 · 5 미해결 · 6 해결 · 7 해결(실제 통과는 diff 검토 때 확인)

| # | 심각도 | 지적 | 반영 계획 (Claude) |
|---|---|---|---|
| 1 | 상 | `save_raw()`가 인덱싱보다 먼저 → upsert 실패 시 raw만 새 버전 | 순서: 캐시 삭제 → 카드 받기 → index → **save_raw는 마지막** |
| 2·5 | 상 | `source_models` 없는 기존 캐시는 무효화에서 누락 | 현재 캐시 0개 확인(Claude 실행). 그래도 `source_models` 없는 캐시는 무효화 때 보수적으로 삭제 |
| 새 | 상 | upsert 후 잔여 조각 삭제가 실패하면 summary sha가 이미 새 값 → 다음 실행에서 unchanged로 건너뛰어 옛 조각이 영구히 남음 | "갱신 완료"를 3조건으로: ① 그 모델 모든 조각의 sha가 현재 sha ② 요약 조각 존재 ③ raw 원본 sha도 같음. 어디서 실패해도 불일치가 남아 재시도 |
| 권고 | 하 | 만료 경계 실험의 시각이 흔들림 | `is_expired(meta, now=None)`로 시각 주입, 정확히 7일 경계 검증 |

- Claude 의견: 지적 모두 동의 (의견 충돌 아님 → 사용자 확인 불필요)

### 회차 3 — 초안 v3 검토 · 판정: REQUEST_CHANGES (Codex)
회차 2 해결 여부: 1 해결 · 2·5 해결 · 새 상 해결 · 하 권고 해결

| # | 심각도 | 지적 | 반영 (v4) |
|---|---|---|---|
| 새 | 중 | `save_raw()`가 쓰다 실패하면 깨진 JSON이 남고, 다음 실행은 `raw_sha()` 파싱 실패로 매번 중단 → 복구 불가 | ① 원자적 쓰기: 임시 파일에 다 쓴 뒤 `os.replace` ② `raw_sha()`가 파일 없음·깨진 JSON이면 None → 갱신 필요로 처리. 실험 9(깨진 JSON 복구)·10(replace 실패 시 기존 파일 유지) 추가 |

### 회차 4 — 초안 v4 검토 · 판정: APPROVE (Codex)
- 회차 3 지적 해결: 임시 파일에 쓴 뒤 `os.replace` → 쓰기·교체 실패 시 기존 raw 보존 / 깨진 JSON은 `raw_sha()`가 None → 재수집
- 권고(하): 같은 모델을 동시에 저장하면 고정 임시 파일명이 충돌 → **반영함** (임시 파일명에 프로세스 번호)
- 참고: 1차 실행은 Claude가 건 10분 제한(`timeout 600`)에 걸려 종료(코드 143) → 검토 범위를 v4 변경분으로 좁혀 재실행

### 구현 + 실험 (Claude)
- 반영 파일: config.py(`CACHE_MAX_AGE_DAYS`), ingest/loaders.py(sha 고정 카드 받기, `raw_path`, 원자적 `save_raw`), ingest/indexer.py(upsert → 잔여 조각 삭제), rag/generator.py(출처에 `model_id`), rag/cache.py(`source_models`, `invalidate`, `is_expired`, 조회 시 만료 삭제), ingest/refresh.py(새), scripts/refresh_models.py(새), scripts/refresh_experiment.py(새)
- `scripts/refresh_experiment.py` (임시 DB·raw, HF 호출은 가짜, 임베딩만 실제): **10/10 PASS**
  1 조각 수 감소 5→2 · 2 upsert 실패 시 보존→재시도 · 3 sha 없는 문서 · 4 전체 검색·옛 형식 캐시 삭제(다른 모델 유지) · 5 만료 경계 5/5 · 6 invalidate 실패 · 7 잔여 조각 삭제 실패 · 8 save_raw 실패 · 9 깨진 JSON 복구 · 10 os.replace 실패 시 기존 raw 유지
- 실제 경로 확인: `fetch_model_card('openai/gpt-oss-20b')` sha 고정으로 본문 6,978자 / 실제 DB 조각 1,734·캐시 0 그대로 / sha 기록 없는 기존 모델은 `is_current=False`(첫 refresh 때 재수집 대상)

### 회차 5 — diff + 실험 결과 검토 · 판정: APPROVE (Codex)
- 승인 초안 v4의 갱신 순서·sha 고정·잔여 조각 삭제·raw 복구·캐시 무효화가 실제 코드에 반영됨
- collect_models·index_raw.py·answer()·Streamlit 출처 표시 호환성에 중대한 문제 없음 (정적 검토, 실험은 직접 재실행하지 않음)
- 7일 정책값의 사용자 결정 기록 확인
- 권고(하) 3개 → **후속 작업으로 남김** (승인된 diff를 바꾸지 않고 커밋한 뒤 별도로 반영·검토)
  1. 같은 프로세스 안 동시 저장까지 막으려면 PID 대신 `tempfile`로 고유 임시 파일
  2. 실험 10을 refresh의 failed 기록 → 다음 실행 복구까지 확장
  3. 실험의 HF URL·임베딩 차원 3072 하드코딩 → `config.HF_BASE_URL`·실제 임베딩 길이 사용
- 커밋: 이 기록과 같은 커밋 (`feat: HF sha로 바뀐 모델만 다시 받고…`). 규칙 변경(AGENTS.md 협업 모드)은 바로 앞 docs 커밋
- 사용자에게 넘긴 사항: **전체 재수집**(sha 기록 없는 기존 모델 약 110개, 모델당 약 3초) 실행 여부

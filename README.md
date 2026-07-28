# 냉장고 레시피 추천

냉장고 사진을 업로드하면 재료를 인식하고, 그 재료로 만들 수 있는 레시피를 추천해주는 웹 앱. OpenRouter의 무료 모델(`:free`)과 Supabase(Auth + Postgres)로 구현했다.

PRD: [PRD_step1.md](PRD_step1.md) · [PRD_step2.md](PRD_step2.md) · [PRD_step3.md](PRD_step3.md)

## 아키텍처

```
이미지 업로드
   │  google/gemma-4-26b-a4b-it:free (OpenRouter, vision)
   ▼
재료 목록 (JSON)
   │  openai/gpt-oss-20b:free (OpenRouter, text)
   ▼
레시피 후보 3개 → 상세 레시피 (조리법/보유·필요 재료)
   │  Supabase Auth + Postgres (RLS)
   ▼
사용자별 레시피 저장/조회/삭제
```

## 기술 스택

| 영역 | 사용 기술 |
|---|---|
| 백엔드 | Python, Flask |
| LLM 호출 | OpenAI SDK(`openai` 패키지)로 OpenRouter API 호출 (`base_url=https://openrouter.ai/api/v1`) |
| 이미지 인식 모델 | `google/gemma-4-26b-a4b-it:free` |
| 레시피 생성 모델 | `openai/gpt-oss-20b:free` |
| 인증/DB | Supabase Auth(이메일/비밀번호) + Postgres, Row Level Security |
| 프론트엔드 | Flask `render_template` + 순수 HTML/CSS/JS (프레임워크 없음) |
| 환경변수 | `python-dotenv` |

## 폴더 구조

```
app.py            Flask 라우트 (전체 API 엔드포인트)
config.py         .env에서 환경변수 로드
recognition.py    Step 1: 이미지 → 재료 인식 (OpenRouter 호출 + JSON 파싱/폴백)
recipe.py         Step 2: 재료 → 레시피 후보/상세 생성 (OpenRouter 호출 + JSON 파싱/폴백)
supa.py           Step 3: Supabase 클라이언트 생성 헬퍼
templates/
  index.html      전체 플로우를 테스트할 수 있는 단일 페이지 UI
.env              실제 비밀 값 (git에 커밋되지 않음)
.env.example      .env 템플릿
requirements.txt  Python 의존성
```

## 단계별 구현

### Step 1 — 이미지 재료 인식 (`recognition.py`)

- 업로드된 이미지를 base64 data URI로 인코딩해 `google/gemma-4-26b-a4b-it:free`에 전달
- 프롬프트로 `{"ingredients": [...]}` 형태의 JSON 응답을 강제
- 모델이 JSON을 지키지 않을 경우를 대비해 bullet-list(`-`, `*`, `•`) 텍스트에서 재료를 추출하는 폴백 파서(`_fallback_parse`) 포함
- 재료명에 붙은 괄호 병기(예: `Milk (우유)`)를 제거하고 중복을 제거하는 정규화(`_clean`) 처리
- JPEG/PNG, 5MB 이하만 허용, 모델 호출 실패 시 최대 1회 재시도

### Step 2 — 레시피 생성 (`recipe.py`)

- Step 1의 재료 목록을 받아 `openai/gpt-oss-20b:free`로 두 번 호출:
  1. `suggest_recipes()` — 보유 재료를 최대한 활용하는 요리 후보 3개 (제목 + 한 줄 설명)
  2. `get_recipe_detail()` — 후보 중 하나를 선택하면 보유(`have`)/추가 필요(`need`) 재료, 조리 시간, 난이도, 단계별 조리법을 포함한 상세 레시피
- 두 함수 모두 JSON 강제 프롬프트 + 실패 시 번호/bullet 목록에서 텍스트를 추출하는 폴백 파서를 갖고 있으며, 완전히 파싱이 실패해도 `raw_text`를 함께 반환해 화면이 비지 않도록 함

### Step 3 — 사용자 인증 및 레시피 저장 (`supa.py`, Supabase)

- 커스텀 `User` 테이블과 비밀번호 해싱을 직접 구현하지 않고 **Supabase Auth**(이메일/비밀번호)를 그대로 사용
- 로그인 시 발급되는 `access_token`/`refresh_token`/`user_id`를 Flask 서버 세션 쿠키(`FLASK_SECRET_KEY`로 서명)에 저장
- 요청마다 `get_client_for_session()`으로 해당 사용자의 세션이 적용된 Supabase 클라이언트를 새로 만들어 사용 → Postgres의 **Row Level Security**가 `user_id = auth.uid()` 조건으로 본인 데이터만 접근하도록 강제 (애플리케이션 로직 버그와 무관하게 DB 레벨에서 격리)
- `saved_recipes` 테이블: `user_id`, `title`, `ingredients_snapshot`(저장 시점 재료), `recipe_detail`(Step 2 응답 전체), `memo`, `created_at`
- `/api/recipes/save`, `/api/recipes/saved`, `/api/recipes/saved/<id>` (삭제)는 모두 `auth_required` 데코레이터로 보호되어 미인증 요청은 401 반환

## API 엔드포인트

| Method | Path | 설명 | 인증 |
|---|---|---|---|
| GET | `/` | 테스트용 웹 UI | - |
| POST | `/api/recognize` | 이미지 업로드 → 재료 목록 인식 | - |
| POST | `/api/recipes/suggest` | 재료 목록 → 요리 후보 3개 | - |
| POST | `/api/recipes/detail` | 요리 제목 → 상세 레시피 | - |
| POST | `/api/auth/signup` | 회원가입 | - |
| POST | `/api/auth/login` | 로그인 (세션 쿠키 발급) | - |
| POST | `/api/auth/logout` | 로그아웃 | - |
| POST | `/api/recipes/save` | 레시피 저장 | ✅ |
| GET | `/api/recipes/saved` | 저장된 레시피 목록 | ✅ |
| DELETE | `/api/recipes/saved/<id>` | 레시피 삭제 | ✅ |

## 프론트엔드 (`templates/index.html`)

- 프레임워크 없는 순수 HTML/CSS/JS, `fetch`로 위 API를 직접 호출
- 로그인 → 이미지 업로드(미리보기 포함) → 재료 인식(수동 추가/삭제 가능) → 레시피 추천 → 상세보기 → 저장 → 저장 목록 조회/삭제까지 전체 플로우를 한 페이지에서 테스트 가능
- 모든 비동기 요청에 로딩바 표시, 성공/실패 상태 메시지 색상 구분
- `:free` 모델 특성상 응답이 느릴 수 있어 각 단계에 예상 대기 시간 안내 문구 포함

## 실행 방법

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # Windows
# source .venv/bin/activate && pip install -r requirements.txt  (macOS/Linux)

cp .env.example .env   # 값 채우기: OPENROUTER_API_KEY, SUPABASE_URL, SUPABASE_ANON_KEY, FLASK_SECRET_KEY
python app.py
```

브라우저에서 `http://127.0.0.1:5000` 접속.

## 환경 변수 (`.env`)

| 변수 | 설명 |
|---|---|
| `OPENROUTER_API_KEY` | OpenRouter API 키 |
| `SUPABASE_URL` | Supabase 프로젝트 URL |
| `SUPABASE_ANON_KEY` | Supabase anon(publishable) 키 |
| `FLASK_SECRET_KEY` | Flask 세션 서명용 랜덤 키 (`python -c "import secrets; print(secrets.token_hex(32))"`) |

## 알려진 한계

- `google/gemma-4-26b-a4b-it:free`, `openai/gpt-oss-20b:free`는 무료 티어라 응답 지연/레이트리밋이 발생할 수 있음 (재시도 1회로 완화)
- 실제 냉장고 사진(조명/각도/겹침)에 대한 인식률은 별도 검증 필요 — 현재까지는 텍스트 재료명을 적은 테스트 이미지로만 검증됨
- 인증은 세션 쿠키 기반이라 다중 서버로 스케일아웃 시 세션 스토리지 이슈 발생 가능

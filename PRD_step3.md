# PRD - Step 3: 사용자 프로필 및 레시피 저장

## 개요
사용자 프로필을 만들고, Step 2에서 생성된 레시피를 프로필에 저장/조회/삭제할 수 있는 기능. 이 단계부터 서비스가 1회성 도구가 아닌 재방문 가능한 개인화 서비스가 된다.

## 목표
- 사용자가 계정을 만들고 로그인할 수 있다.
- 마음에 든 레시피를 저장하고, 나중에 다시 볼 수 있다.

## 범위
**포함**
- 최소 기능의 사용자 계정 (가입/로그인/로그아웃)
- 레시피 저장/목록 조회/삭제
- 저장된 레시피에 사용자가 별도 메모를 남기는 기능(선택)

**제외**
- 소셜 로그인, 비밀번호 재설정 이메일 발송 등 부가 인증 기능 (후속 과제)
- 다른 사용자와 레시피 공유/커뮤니티 기능

## 사용자 스토리
- 사용자로서, 계정을 만들어 내가 만든 레시피 추천 기록을 남기고 싶다.
- 사용자로서, 예전에 저장한 레시피를 다시 찾아보고 싶다.

## 기능 요구사항
1. 회원가입 / 로그인
   - 이메일 + 비밀번호 기반
   - 비밀번호는 해시(bcrypt 등)로 저장, 평문 저장 금지
   - 세션 기반 인증 (Flask session 또는 JWT 중 택1 — 초기 구현은 Flask session으로 단순화 권장)
2. 레시피 저장
   - Step 2에서 생성된 레시피 상세(JSON)를 그대로 저장
   - 저장 시점의 재료 목록도 함께 보관 (나중에 "이 재료로 다시 추천받기" 기능의 기반)
3. 레시피 목록/조회/삭제
   - 로그인한 사용자만 자신의 저장 목록에 접근 가능 (다른 사용자 데이터 접근 차단)

## 데이터 모델

**User** (Supabase Auth 제공 `auth.users` — 별도 테이블을 만들지 않고 그대로 사용)

| 필드 | 타입 | 설명 |
|---|---|---|
| id | uuid (PK) | 사용자 고유 ID |
| email | text (unique) | 로그인 이메일 |
| encrypted_password | text | Supabase Auth가 관리하는 비밀번호 해시 (앱에서 직접 다루지 않음) |
| created_at | timestamptz | 가입 일시 |

**SavedRecipe** (`public.saved_recipes`)

| 필드 | 타입 | 설명 |
|---|---|---|
| id | uuid (PK) | 저장 레코드 고유 ID |
| user_id | uuid (FK → `auth.users.id`) | 소유자, RLS 정책의 기준 컬럼 |
| title | text | 요리명 |
| ingredients_snapshot | jsonb | 저장 시점의 보유 재료 목록 |
| recipe_detail | jsonb | Step 2 상세 레시피 응답 전체 |
| memo | text (nullable) | 사용자 메모 |
| created_at | timestamptz | 저장 일시 |

## 기술 요구사항 (API 스펙)
- `POST /api/auth/signup` — `{ "email": "...", "password": "..." }`
- `POST /api/auth/login` — `{ "email": "...", "password": "..." }` → 세션 쿠키 발급
- `POST /api/auth/logout`
- `POST /api/recipes/save` (인증 필요) — Step 2의 상세 레시피 JSON을 그대로 전달
- `GET /api/recipes/saved` (인증 필요) — 저장된 레시피 목록 반환
- `DELETE /api/recipes/saved/{id}` (인증 필요)

## 비기능 요구사항
- 인증되지 않은 사용자가 `/api/recipes/save`, `/api/recipes/saved` 등에 접근 시 401 반환
- 비밀번호는 절대 응답 본문/로그에 노출하지 않음
- 초기 저장소는 SQLite로 시작 (별도 DB 서버 불필요), 이후 규모 확장 시 PostgreSQL 등으로 교체 가능하도록 ORM(SQLAlchemy) 사용 권장

## 수용 기준
- [ ] 이메일/비밀번호로 가입 및 로그인이 가능하다.
- [ ] 로그인한 사용자만 자신의 레시피를 저장/조회/삭제할 수 있다.
- [ ] 다른 사용자의 저장 목록에는 접근할 수 없다(권한 검증).
- [ ] 저장된 레시피는 로그아웃 후 다시 로그인해도 유지된다.

## 리스크
- 인증을 단순화(세션 기반)했기 때문에, 다중 서버/스케일아웃 환경에서는 세션 스토리지 이슈가 생길 수 있음 → 향후 JWT 또는 중앙 세션 스토어로 전환 여지를 남겨둠.
- 비밀번호 저장/해싱 등 보안 관련 구현은 반드시 검증된 라이브러리(예: `werkzeug.security`, `bcrypt`)를 사용하고 직접 구현하지 않는다.

## 기술 스텍 
supabase이용
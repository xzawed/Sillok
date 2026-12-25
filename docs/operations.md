---
title: Sillok 운영 절차
doc_type: runbook
status: current
module: null
---

# Sillok 운영 절차

상위: [plan.md](plan.md) · [README](../README.md)

> 이 파일은 **절차**의 정본이다 (D54). 값의 정본은 [adr/0001-v1-stack-decisions.md](../adr/0001-v1-stack-decisions.md)다.
> 무엇을 만드는가는 [plan.md](plan.md)가, 어떻게 관리하는가는 [conventions.md](conventions.md)가 소유한다.

**절차를 적어 두지 않으면 사고 난 날에 발명하게 된다.** 네 문서가 `이벤트는 백업 대상`이라고
적고, 그 말을 실행하는 명령이 여기 있다.

## 무엇을 백업하는가

| 대상 | 백업 | 이유 |
|---|---|---|
| `kb_events` | **한다** | Git에 원본이 없는 유일한 데이터다 (D54) |
| `kb_documents` · `kb_chunks` | 하지 않는다 | Git이 원본이고 `sillok ingest`가 언제든 다시 만든다 |
| `kb_ingest_runs` | 하지 않는다 | 색인 이력이지 지식이 아니다 |
| `kb_query_logs` | 하지 않는다 | `plan.md` §9 의 마지막 완료 조건의 *측정*이다 (D51). 잃으면 측정을 잃지 지식을 잃지 않는다 |

**이벤트만 뜬다.** 전체 덤프는 재생성 가능한 것을 함께 나르고, 복원 때 문서 인덱스가
그 시점의 Git과 어긋나게 만든다.

## 이벤트 백업

**셸은 POSIX 다.** 이 절부터 아래 셸 블록들은 `bash` 이고, Windows 에서는 Git Bash 로 돌린다 —
PowerShell 에는 `test` 도, 그 뜻의 `<` 리다이렉션도 없다. macOS 의 기본 셸은 zsh 라 `bash` 를 먼저 친다 —
대화형 zsh 는 줄 끝의 `# …` 를 주석으로 읽지 않는다. Git Bash 의 `$HOME` 은 `C:\Users\<사용자>` 다.

`5432`는 호스트에 게시되지 않는다 (D16). 그래서 컨테이너 안에서 뜬다.

**덤프는 저장소 밖에 둔다** (D37). `api` 는 저장소 전체를 `/workspace` 로 읽는다. 원장은 `DATABASE_URL` 로도
닿지만, 덤프에는 원장에서 이미 지운 행이 남을 수 있다. `.gitignore` 는 커밋만 막지 마운트는 막지 않는다.

**자리는 스택마다 다르다.** 기본은 저장소 디렉터리 이름이다. 한 자리를 나눠 쓰면 한 스택의 백업이
다른 스택의 것을 덮고, 복원 가드는 그것이 누구의 덤프인지 모른다.
D66 의 복제 스택은 **둘을 함께** 내보내고 같은 블록을 돌린다 — `COMPOSE_PROJECT_NAME` 은 그 스택의 `-p`,
`COMPOSE_FILE` 은 그 스택을 띄운 `-f` 목록이다(구분자는 Windows 가 `;`, 그 밖은 `:` — Windows 에서 실측).
이름만 내보내면 복원 절의 `up` 은 저장소에 든 설정으로 그 스택을 다시 만든다 — 포트가 겹쳐 멈추거나,
비어 있으면 이 저장소를 그 스택에 색인한다(실측).

```bash
DUMP="$HOME/sillok-backup/${COMPOSE_PROJECT_NAME:-$(basename "$PWD")}/kb_events.sql"   # 저장소 밖, 스택마다. 덤프를 읽고 쓰는 아래 절마다 같은 줄을 둔다
mkdir -p "$(dirname "$DUMP")"
docker compose exec -T db pg_dump -U sillok -d sillok --data-only --table=kb_events \
  > "$DUMP.new" \
  && grep -q '^[0-9]' "$DUMP.new" \
  && grep -q '^-- PostgreSQL database dump complete' "$DUMP.new" \
  && { test ! -e "$DUMP" || mv "$DUMP" "$DUMP.$(date +%Y%m%d-%H%M%S)"; } \
  && mv "$DUMP.new" "$DUMP" \
  && grep -cH '^[0-9]' "$DUMP"*   # 세대마다 행 수 — 맨 윗줄이 방금 뜬 것이다. 행 수가 안 나오면 뜨지 못한 것이다
```

새 파일에 뜨고, 성공했고 **행이 하나라도 있고 끝맺음 줄까지 있을 때만** 옮긴다 — 닿지 못하거나 거절되거나 도중에 끊긴 덤프도, 빈 원장의 덤프도 지난 덤프를 덮지 않는다.
빈 원장의 덤프는 빈 파일이 아니다(머리만 있다) — 크기로는 가리지 못한다. `COPY` 는 행 하나를 `id` 로 시작하는 한 줄로 적으므로 숫자로 시작하는 줄을 센다.
지난 덤프는 지우지 않고 밀려난 시각을 이름 끝에 붙여 남긴다. **마지막에 나오는 줄이 이 절차의 증거다** — 맨 윗줄이 방금 뜬 것의 행 수다.
행 수 줄이 나오지 않으면 이번 것은 옮겨지지 않았고 종료 코드도 0 이 아니다. 까닭은 남은 `$DUMP.new` 와 stderr 에 있다. 행 수가 지난 세대보다 적으면 까닭을 알기 전에는 지난 것을 지우지 않는다 — Service 는 원장의 행을 지우지 못한다 (D80).
지난 세대를 부으려면 지금 것의 이름을 바꿔 두고 그 세대를 `$DUMP` 이름으로 복사한 뒤 아래 복원을 돌린다.

`--data-only`인 이유는 스키마를 마이그레이션이 세우기 때문이다 — 정본 DDL은 [data-model.md](data-model.md)다 (D17).
DDL을 함께 뜨면 그 사본이 정본·마이그레이션과 갈라진다.
덤프의 `COPY` 열 목록에는 늘 NULL 인 `embedding` 이 실린다 — 스키마가 그 컬럼을 지우지 않는 까닭이 이것이다 (D87).

**공유 DB(Supabase)의 원장은 주인의 DSN 으로 뜬다.** 위 명령은 Compose 스택의 것이라 거기에 닿지 않는다.
Service 의 역할로는 뜨지 못한다 — 시퀀스를 읽을 권한이 없어 `pg_dump` 가 거절된다(2026-12-23 실측).
`pg_dump` 는 서버보다 낮은 판이면 거절하므로 서버와 같은 17 을 쓴다.
이미지는 `postgres:17-alpine` 이다 — Docker Desktop 의 이름풀이가 풀러의 긴 답을 돌려줄 때 데비안판(`postgres:17`)은 `could not translate host name` 으로 죽는 PC 가 있다(2026-12-23 실측).
Sillok 을 클론한 폴더에서 돌린다 — 주인의 암호가 오가므로 동봉한 루트로 인증서를 끝까지 검증한다 (D95 와 같은 까닭).

```bash
(
  COMPOSE_PROJECT_NAME=shared
  DUMP="$HOME/sillok-backup/${COMPOSE_PROJECT_NAME:-$(basename "$PWD")}/kb_events.sql"
  mkdir -p "$(dirname "$DUMP")"
  export CA="$(cat src/sillok/certs/supabase-root-2021.crt)" PGSSLMODE=verify-full PGSSLROOTCERT=ca.crt OWNER
  printf '주인의 DSN: '; read -rs OWNER; echo
  docker run --rm -e CA -e PGSSLMODE -e PGSSLROOTCERT -e OWNER postgres:17-alpine \
    sh -c 'echo "$CA" > ca.crt && pg_dump "$OWNER" --data-only --table=public.kb_events' \
    > "$DUMP.new" \
    && grep -q '^[0-9]' "$DUMP.new" \
    && grep -q '^-- PostgreSQL database dump complete' "$DUMP.new" \
    && { test ! -e "$DUMP" || mv "$DUMP" "$DUMP.$(date +%Y%m%d-%H%M%S)"; } \
    && mv "$DUMP.new" "$DUMP" \
    && grep -cH '^[0-9]' "$DUMP"*   # 세대마다 행 수 — 맨 윗줄이 방금 뜬 것이다. 행 수가 안 나오면 뜨지 못한 것이다
)
```

`shared` 는 스택이 아니라 공유 DB 의 자리다. 괄호는 셸 하나를 따로 띄운다 — 비밀이 그 안에서 끝나고, 붙여넣은 다음 줄을 `read` 가 삼키지 않는다.

## 복원

**이 순서는 실제로 돌려 확인한 것이다** — 이벤트가 그대로 돌아오고 시퀀스도 따라온다.

```bash
PROJECT=sillok                                # ingest 가 다시 만들 project. 기본값이 없다 (D19)
DUMP="$HOME/sillok-backup/${COMPOSE_PROJECT_NAME:-$(basename "$PWD")}/kb_events.sql"   # 위 백업 절이 둔 곳 (D37)

docker compose up -d --wait                   # 마이그레이션이 bind 전에 적용된다 (D17)
docker compose stop api                       # 붓는 동안 쓰는 쪽이 없어야 한다

# `-U sillok` 은 db 의 주인이다 — `api` 의 역할(`sillok_api`)은 원장을 비우지도 고치지도 못한다 (D80).
# 아래는 **한 덩어리다.** 앞의 두 줄(행이 있고 끝까지 떠진 덤프인가)을 따로 두면 그 종료 코드를 아무도 보지 않고
# 다음 줄이 그냥 돈다 — 빈 덤프에도 TRUNCATE 가 돌아 원장이 사라진다 (아래 실측).
grep -q '^[0-9]' "$DUMP" \
  && grep -q '^-- PostgreSQL database dump complete' "$DUMP" \
  && docker compose exec -T db psql -U sillok -d sillok -v ON_ERROR_STOP=1 -c "TRUNCATE kb_events;" \
  && docker compose exec -T db psql -U sillok -d sillok -v ON_ERROR_STOP=1 < "$DUMP" \
  && docker compose exec -T db psql -U sillok -d sillok -c "SELECT count(*) FROM kb_events;"

docker compose start api
docker compose exec -T api sillok ingest --project "$PROJECT"   # 문서 인덱스를 다시 만든다
```

**이 블록은 그대로 붙여넣을 수 있다.** `<name>` 같은 자리표시자를 두면 `<` 가 리다이렉션으로
파싱돼 셸이 그 줄에서 죽는다 — 그래서 project 를 변수로 둔다. 펜스 전체가 `bash -n` 을 통과한다.

**마지막 `count(*)` 가 이 절차의 증거다.** 체인이 끊기면 그 수가 아예 안 찍힌다 —
행 수를 눈으로 보기 전에는 복원됐다고 하지 않는다.

**아래가 없으면 조용히 실패한다. 전부 실측으로 확인했다.**
수를 적지 않는다 — 하나가 늘 때마다 낡는다 (실제로 `세 가지` 인 채로 넷이 됐었다).

- **`TRUNCATE`** — 행이 남아 있으면 `COPY` 가 기본 키에서 걸린다
- **`ON_ERROR_STOP=1`** — 없으면 `psql` 이 그 오류를 찍고 **계속 간 뒤 종료 코드 0 으로 끝난다.**
  실측: 기존 행 셋이 있는 채로 그냥 부었더니 행 수는 그대로인데 종료 코드가 0 이었다
- **`stop api`** — 붓는 사이에 들어온 `save_event` 하나가 시퀀스를 앞질러 간다
- **`grep -q '^[0-9]'` 와 그것을 잇는 `&&`** — 빈 파일은 SQL 오류가 아니라 **문장이 0개인 실행**이라
  `ON_ERROR_STOP` 이 잡지 못한다. `pg_dump` 가 실패해 리다이렉트만 남긴 파일이면
  `TRUNCATE` 뒤에 아무것도 부어지지 않는다. 행이 없는 덤프도 같다 — 전에 쓰던 `test -s` 는 빈 원장의 덤프를 통과시켰다(2026-12-23 실측).
  둘째 줄은 잘린 덤프를 막는다 — `psql` 은 `COPY` 도중에 끝난 파일을 정상으로 읽어, 앞의 몇 행만 붓고 종료 코드 0 으로 끝난다(2026-12-23 실측).
  **가드를 따로 한 줄에 두면 아무 일도 하지 않는다.** 종료 코드를 소비하는 것이
  없어서다 — 실측: 0바이트 덤프에 대고 이 절이 적어 두었던 옛 블록을 그대로 돌리니
  `test -s` 가 `1` 을 냈는데도 `TRUNCATE` 가 이어서 돌아 **이벤트 셋이 0 이 됐다.**
  **가드가 `1` 을 냈는데 아무도 그것을 보지 않았다** — 뒤의 둘(`TRUNCATE`·붓기)이 `0` 으로 끝나
  전체가 성공처럼 보였다. 고친 블록은 같은 빈 덤프에서 `TRUNCATE` 를 아예 실행하지 않고
  종료 코드 `1` 로 멈추고, 진짜 덤프에서는 `COPY 3` 과 `setval` 뒤에 행 수를 찍는다

**시퀀스를 손으로 맞추지 않는다.** `pg_dump --data-only --table=kb_events` 는 그 테이블이 소유한
시퀀스의 `setval` 을 **덤프 안에 함께 넣는다** (실측: 복원 뒤 `last_value` 가 따라왔다).
따로 `setval` 을 돌리면 덤프가 정한 값을 사람이 다시 정하는 것이 된다.

`-T` 는 셋 다 필요하다 — TTY 를 붙이면 `COPY` 의 표준입력이 막히고, 스크립트에서
`the input device is not a TTY` 로 죽는다.

## 공유 DB 의 원장 복원

위 `복원` 절은 Compose 스택의 것이다. 두 덤프를 바꿔 붓지 않는다 —
17 의 `pg_dump` 는 16 이 모르는 설정을 머리에 적는다. 그 절은 비우기와 붓기가 따로라 비운 뒤에 멈춘다.
**모든 PC 의 세션을 닫고** 돌린다. 붓는 사이에 들어온 `save_event` 가 시퀀스를 앞질러 간다.

```bash
(
  COMPOSE_PROJECT_NAME=shared
  DUMP="$HOME/sillok-backup/${COMPOSE_PROJECT_NAME:-$(basename "$PWD")}/kb_events.sql"
  export CA="$(cat src/sillok/certs/supabase-root-2021.crt)" PGSSLMODE=verify-full PGSSLROOTCERT=ca.crt OWNER
  printf '주인의 DSN: '; read -rs OWNER; echo
  grep -q '^[0-9]' "$DUMP" \
    && grep -q '^-- PostgreSQL database dump complete' "$DUMP" \
    && docker run --rm -i -e CA -e PGSSLMODE -e PGSSLROOTCERT -e OWNER postgres:17-alpine sh -c 'echo "$CA" > ca.crt \
    && psql "$OWNER" -v ON_ERROR_STOP=1 --single-transaction -c "TRUNCATE public.kb_events" -f - -c "SELECT count(*) FROM public.kb_events"' < "$DUMP"
)
```

비우기와 붓기가 **한 트랜잭션**이다 — 도중에 멈추면 원장은 그대로다. 마지막 `count(*)` 가 이 절차의 증거다.

## 새 머신에서 같은 상태 만들기

**옮겨야 하는 것은 `kb_events` 덤프 하나다.** 나머지는 Git 과 이 절차가 다시 만든다 —
스키마는 마이그레이션이 (D17), 문서 인덱스는 `sillok ingest` 가 만든다.
**덤프를 가져가지 않으면 이벤트가 없는 채로 뜬다.** 문서가 이벤트 id 를 인용하는 자리는
그 머신에서만 끊긴다 — `kb_events` 는 Git 에 원본이 없는 유일한 데이터다 (D54).
질의 로그와 색인 이력은 옮기지 않는다 (위 표) — `같은 상태`는 **문서 인덱스와 원장**을 말한다.

셸은 위 `이벤트 백업` 절과 같다 — POSIX 이고 Windows 에서는 Git Bash 다.

```bash
git clone https://github.com/xzawed/Sillok.git
cd Sillok
cp .env.example .env          # 토큰을 쓰면 SILLOK_BEARER_TOKEN 을 채운다. 비우면 로컬 무인증이다 (D7)
docker compose up -d --wait   # 마이그레이션이 bind 전에 적용된다 (D17)
DUMP="$HOME/sillok-backup/${COMPOSE_PROJECT_NAME:-$(basename "$PWD")}/kb_events.sql"   # 가져온 덤프를 여기에 둔다
mkdir -p "$(dirname "$DUMP")"
```

가져온 덤프를 **`$DUMP` 자리**에 두고 위 `복원` 절을 그대로 돌린다 —
그 절이 같은 줄로 경로를 정하므로 다른 곳이면 가드가 0 이 아닌 값을 내고 거기서 멈춘다(원장은 안전하다).
그 절이 색인까지 다시 만들고 끝난다.
**저장소 안에 두지 않는다** — `api` 가 읽는다 (D37). `kb_events*.sql*` 이 `.gitignore` 에 있는 것은
실수로 둔 덤프가 커밋되지 않게 하려는 것이다. 그것을 커밋하면 이 저장소가 첫 줄에서 금지한 것이
다른 이름으로 들어온다.

**판정은 `count(*)` 와 현황이다.** 복원 절의 마지막 `count(*)` 가 원장의 증거이고,
전체는 현황 하나로 본다.

```bash
curl -s "http://127.0.0.1:8080/v1/status?project=sillok"
```

`events` 가 덤프의 **그 project 행 수**와 같고 `documents`·`chunks` 가 차 있으면 같은 상태다.
**복원 절의 `count(*)` 와 다른 수일 수 있다** — 그쪽은 테이블 전체이고 여기는 project 필터라,
검사가 남긴 `t_` 행이 덤프에 들어 있으면 갈라진다. 둘이 다르다고 복원이 실패한 것은 아니다.

**증거 스크립트는 이 판정이 아니다.** `node scripts/evidence.mjs` 는 **PR 한 장의 증거**이고
([AGENTS.md](../AGENTS.md) 가 소유한다) 원장이 비어도 초록일 수 있다.
그것을 돌리려면 Docker 말고 Node 와 uv 가 더 있어야 한다 (D18). 저장소를 고칠 때 쓴다.

## 다른 저장소를 섬기는 스택

두 번째 저장소나 PC 는 같은 DSN 을 같이 써도 된다 (D89) — 저장소마다 자기 라벨(D90)로 색인하고,
순서 가드가 뒤로 가는 run 과 라벨이 같은 다른 저장소의 run(`other-origin`, D102)을 건너뛴다.
`other-origin` 이 나오면 그 저장소의 라벨을 `SILLOK_PROJECT` 로 가르고, 그 라벨을 그 저장소의 `CLAUDE.md` 에도 적는다 — 찾을 때와 사건을 남길 때의 `project` 는 모델이 적고, 이름이 같은 저장소의 사건은 이 가드가 막지 않는다 (D109 · D110). 같은 저장소의 주소가 바뀐 것이면 모든 PC 의 `origin` 을 고치고, 한 PC 에서 `git fetch` 한 뒤 `sillok ingest --force` 를 한 번 돌린다.
**같이 쓰기 전에 모든 PC 를 그 가드가 있는 같은 판으로 올린다** — 가드가 없는 옛 판은
fetch 하지 못한 옛 커밋으로 공유 색인을 되돌린다(D89 의 운영 규칙). 아래는 그 대신 저장소를 **완전히 떼어 두는** 길이다 — 스택 전체를 복제한다(자체 DB·나무·포트).

커밋된 Compose 파일은 고치지 않는다. 로컬 오버라이드로 다른 나무를 가리킨다.

```yaml
services:
  api:
    ports: !override
      - "127.0.0.1:8090:8080"
    volumes:
      - /다른/저장소/절대경로:/workspace:ro
```

```bash
docker compose -p other-repo \
  -f /경로/sillok/docker-compose.yml \
  -f other-repo.override.yml \
  up -d --wait
docker compose -p other-repo \
  -f /경로/sillok/docker-compose.yml \
  -f other-repo.override.yml \
  exec api sillok ingest --project other-repo
```

**`!override` 가 무게를 진다.** Compose 는 두 번째 파일의 `ports` 를 바꿔치지 않고 **이어 붙인다** —
없으면 커밋된 `127.0.0.1:8080` 이 살아남아 포트가 이미 잡혀 있다.
`volumes` 는 마운트 경로로 합쳐지므로 그것 없이도 새 나무가 `/workspace` 를 대신한다.
같은 명령에서 `up -d --wait` 대신 `config` 를 주면 합쳐진 결과를 먼저 본다.

`-f` 를 하나라도 적으면 `compose.override.yml` 의 자동 로드도 꺼진다.
그 파일은 이 절차의 일부가 아니라 머신별 예외다 —
체인에 넣으면 `db` 를 포함한 스택 전체에 적용되고, 없는 경로를 적으면 Compose 가 기동을 거절한다.

`-p` 가 그 스택에 자체 네트워크·볼륨·DB 를 준다. 둘을 갈라 두는 것은 라벨이 아니라 그 분리다.
그 스택의 ingest run 이 끝나면 검색·파일·통계·MCP 입구가 그 나무에 대해 답하고, 첫 스택은 그대로 돈다.

그 스택을 백업·복원하려면 위 `이벤트 백업` 절이 적은 대로 `COMPOSE_PROJECT_NAME` 과 `COMPOSE_FILE` 을
먼저 내보낸다 — 그러면 이 파일의 `docker compose` 줄이 그 스택을 따른다.
**따라오지 않는 값이 있다** — 복원 블록의 `PROJECT`, 판정 `curl` 의 포트와 `project` 는 그 스택의 것(`other-repo` · `8090`)으로 바꾼다.
그대로 두면 다른 나무를 `sillok` 으로 색인하고, 판정은 첫 스택의 수를 읽는다.

## 재기동

```bash
docker compose up -d --wait   # 두 컨테이너. 마이그레이션은 멱등이다 (D17)
docker compose restart api    # 코드는 그대로, 프로세스만
```

- `down -v`는 **`db_data` 볼륨을 지운다.** 이벤트가 사라진다. 백업 없이 쓰지 않는다
- `restart: unless-stopped`라 호스트를 껐다 켜면 스스로 돌아온다

## 마이그레이션을 더한 뒤

**`api` 이미지에는 `migrations/`가 구워져 있다.** `test` 서비스만 그것을 마운트한다.
그래서 `.sql`을 더하고 `up -d`만 하면 **api는 옛 목록을 들고 조용히 돈다** (D28이 예고한 자리).

```bash
docker compose build api
docker compose up -d --wait
```

프록시가 필요한 환경이면 `--build-arg HTTP_PROXY=… --build-arg HTTPS_PROXY=…`를 붙인다.

## 공유 DB 를 처음 세울 때

PC 여럿이 한 원장을 쓰려면 어디서나 닿는 Postgres 16 이상과 확장 `vector` 가 있어야 한다. 아래는 Supabase 무료 프로젝트에서 돈 순서다.

1. 프로젝트를 만들고 **Data API 를 끈다** — 원장은 Service 로만 읽고 쓴다
2. 연결 문자열은 **세션 풀러**(포트 `5432`)의 것을 쓴다. `6543` 에는 붙지 않는다 (D93)
3. DSN 은 둘이다. 주인은 `postgres.<프로젝트 ref>`, Service 는 `sillok_api.<프로젝트 ref>` 이고 호스트 · 포트 · DB 이름은 같다.
   Service 의 역할과 암호는 아래 명령이 만든다 — 암호는 주인의 것과 다르게 새로 정한다.
   암호에 영문과 숫자 밖의 글자가 있으면 DSN 에는 URL 인코딩해 적는다(`@` 는 `%40`)
4. Sillok 을 클론한 폴더에서 한 번 적용한다. 셸은 `이벤트 백업` 절과 같다(Windows 에서는 Git Bash).
   비밀이 셸 기록에 남지 않게 `read` 로 받는다

```bash
(
  export SILLOK_MIGRATION_DATABASE_URL DATABASE_URL
  printf '주인의 DSN: '; read -rs SILLOK_MIGRATION_DATABASE_URL; echo
  printf 'Service 의 DSN: '; read -rs DATABASE_URL; echo
  test -n "$SILLOK_MIGRATION_DATABASE_URL" && uv run --frozen sillok migrate
)
```

끝에 `스키마 도장 N` 이 찍힌다. 그다음부터 PC 에는 **Service 의 DSN 만** 둔다 (D92) — 플러그인은 그것을 `SILLOK_DATABASE_URL` 로 받는다 (D97).

## 공유 DB 를 올릴 때 (Service 전용 PC)

공유 DB(Supabase)를 쓰는 PC 는 Service 의 DSN 하나만 든다 — 플러그인이면 `SILLOK_DATABASE_URL`, 아니면 `DATABASE_URL` 이다.
그 PC 의 `serve`·`mcp` 는 적용하지 않고 스키마 도장(`kb_schema.version`)만 읽는다 (D92).
새 판이 마이그레이션을 더했으면 **한 PC 에서 한 번** 주인의 DSN 으로 올린다. 새 판을 받은 클론에서 돌린다(`git pull`) —
적용할 파일이 거기 있다.

```bash
(
  export SILLOK_MIGRATION_DATABASE_URL DATABASE_URL
  printf '주인의 DSN: '; read -rs SILLOK_MIGRATION_DATABASE_URL; echo
  printf 'Service 의 DSN: '; read -rs DATABASE_URL; echo
  test -n "$SILLOK_MIGRATION_DATABASE_URL" && uv run --frozen sillok migrate
)
```

주인의 DSN 은 파일에도 다른 PC 에도 남기지 않는다. 둘 다 준다 — `DATABASE_URL` 이 없으면 러너가 멈춘다 (D97).
끝에 `스키마 도장 N` 이 찍힌다. 다른 PC 는 업그레이드한 뒤 그대로 뜬다.
플러그인으로 깐 PC 는 `claude plugin update sillok@sillok` 이 업그레이드다 (D97). **적용이 먼저다** — 먼저 올린 PC 는 적용할 때까지 뜨지 않는다.
어느 PC 가 옛 판인지는 그 PC 의 `kb_status` 의 `software` 나 `sillok --version` 이 말한다 (D104).
도장보다 오래된 판의 PC 는 로그 한 줄을 남기고 뜨고, 도장보다 새 판의 PC 는 `sillok migrate` 를 하라며 종료 코드 1 이다.
기동이 권한 문구로 멈추면(남의 권한 · 선언 밖의 권한 · `public` 밖의 `kb_` 표 · 묶음을 남에게 줄 권리) 같은 명령이 남의 권한을 걷는다 (D94) —
묶음에 더 준 권한과 바깥의 표, 줄 권리는 사람이 거둔다. 무엇을 거둘지는 문구가 적는다.
문구가 "원장 밖의 표" 에 더 준 권한을 짚으면 다른 PC 가 새 판을 적용하는 중이거나 도장을 찍기 전에 멈췄을 수 있다 —
그 권한은 거두지 않고, 끝난 뒤 다시 띄운다. 멈췄으면 위 명령을 다시 돌린다(도장은 적용 뒤에 찍힌다).

도장은 올라가기만 한다(D92 ②). 작업 트리에 둔 미완성 파일로 `migrate` 를 돌려 도장이 너무 높게 찍혔으면 러너로는 내리지 못한다 —
그 PC 들이 나머지 `kb_` 표의 대조를 건너뛰고 뜬다. 주인의 DSN 으로 한 번 내린다(N 은 배포한 판 — 미완성 파일이 없는 체크아웃 — 의 `migrations/` 마지막 번호).

```sql
UPDATE public.kb_schema SET version = N;
```

## Dockerfile·compose 를 바꾼 커밋을 받은 뒤

`up` 은 이미지가 있으면 **다시 굽지 않는다.** 그대로 두면 `api` 는 옛 판으로 돈다.
compose 가 `api` 의 `command` 를 적어 두므로 옛 이미지로도 뜨기는 한다(D18) — 뜬다는 것이 새 판이라는 뜻은 아니다.

```bash
docker compose up -d --build --wait
```

## 의존성을 바꾼 뒤

`test` 이미지에도 `.venv`가 구워져 있다. 다시 굽지 않으면 **검사가 옛 라이브러리로 돈다.**

```bash
docker compose build test
```

잊어도 조용하지 않다 — `tests/test_dependencies.py`가 **설치된 것 전부**를 `uv.lock`과 대조한다.
**호스트에서는 그 검사가 갈라짐을 볼 수 없다.** `uv run`은 돌기 전에 잠금과 환경을 맞추므로
손으로 고친 잠금 파일이 그 과정에서 다시 풀려 되돌아온다(실측).
컨테이너는 `--no-sync`로 돌기 때문에 그 자리가 진짜다.

## 자동 색인이 `fetch 하지 않았다` 고 할 때

`sillok mcp` 가 뜰 때의 stderr 한 줄이다. 저장소 설정(`.git/config`)에 Sillok 이 모르는 키가 있어 받아 오지 않고 있는 커밋으로 색인했다는 뜻이다 (D99) —
받아 온 폴더의 설정이 사용자의 권한으로 명령을 돌리는 길을 막는다. 줄에 키의 이름이 있다. 가운데가 `*` 면 가린 것이라 `git config --show-origin --show-scope --includes --name-only --list` 에서 온전한 이름을 찾는다.
내가 적은 설정이면 셋 중 하나다 — 그때그때 `git fetch` 를 치거나, 필요 없으면 지우거나(`git config --local --unset <키>`),
전역 설정으로 옮긴다(`~/.gitconfig` 의 `[includeIf "gitdir:<저장소>/"]` 가 여는 파일). 내가 적지 않은 설정이면 그 저장소를 준 사람을 의심한다.
`origin` 이 네트워크 공유(Windows)이거나 전송 도우미를 지목하는 `이름::주소` 꼴이어도 같은 줄이 나온다 — 이때는 키 대신 그 까닭이 있고, 손으로 fetch 한다. 평문 `http://` 원격은 `fetch 실패` 로 나온다 — 믿는 망이면 `GIT_ALLOW_PROTOCOL=http:https:ssh` 를 셸에 둔다.

## ingest 가 `partial` 이나 `failed` 로 끝날 때

`docker compose exec api sillok ingest --project <name>` 은 `ok` 가 아니면 종료 코드 `1` 이고(순서 가드의 건너뜀은 `0`, D89),
**stderr 마지막 줄이 사유다** (D32) — 첫 문서 실패이고, run 이 따로 멈췄으면 그 까닭이다.
`partial` 은 문서 몇이 빠졌다는 뜻이고 나머지는 색인됐다 (D98). 빠진 문서는 `못 실음 <경로> (<사유>)` 줄에 하나씩 있다 —
사유 코드의 뜻은 [service-and-mcp.md](service-and-mcp.md) 의 색인 절이 갖는다. UTF-8 이 아니거나 NUL 이 든 문서는 고칠 때까지 검색에서 빠지고, 나머지는 전에 색인된 옛 내용이 있으면 그것이 남는다.
예상 밖 실패(`error`)와 DB 의 한도를 넘은 `too-large` 는 트레이스백이 그 위에 먼저 찍힌다. 문서의 상한을 넘은 `too-large` 는 트레이스백 없이 한 줄씩 크기를 말한다 (D105) — 문서를 나눈다. 그 문서를 고쳐 커밋하고 다시 돌리면 된다.
`failed` 는 run 자체가 멈췄거나 읽은 문서가 하나도 없는 것이고 삭제를 반영하지 않는다 — 색인에서 문서가 사라지지 않는다.
CLI 를 돌리지 않은 PC 에서는 `GET /v1/status` 나 도구 `kb_status` 의 `last_run` 이 같은 것을 말한다.
마지막 줄이 스키마 도장이 낮거나 없다고 하면 색인은 시작되지 않았고 `last_run` 에도 남지 않는다 — DB 의 스키마가 이 판보다 옛것이다. 그 줄이 말하는 `sillok migrate` 를 돌리고 다시 색인한다.
공유 DB 면 [공유 DB 를 올릴 때](#공유-db-를-올릴-때-service-전용-pc) 의 명령이다.
원천은 원격 기본값 브랜치의 커밋이다 (D88) — 커밋하지 않았거나 푸시하지 않은 수정은 색인되지 않는다. git 이 없거나 저장소가 아니거나
`origin` 을 받아 온 적이 없으면 그 사유로 `failed` 다 — 사유 줄이 고칠 길(`git fetch origin` · `git remote set-head origin -a`)을 싣는다.
사유에 `safe.directory` 가 있으면 저장소의 주인이 이 계정인지 git 이 확인하지 못한 것이다 (D103) — 다른 계정이 만든 폴더나, 주인을 기록하지 않는 외장 드라이브(exFAT)에서 난다. 믿는 저장소면 그 줄의 명령을 저장소 뿌리의 경로로 돌린다.
사유에는 git 이 찍은 줄이 없다 — 디스크 경로가 있어 공유 DB 에 적지 않고, 그 run 을 돈 PC 의 stderr 에 먼저 찍는다 (D103).
`건너뜀 (behind)` 이 받아 오기에 성공한 세션마다 나오면 이 클론이 옛 브랜치에 머물렀거나, 원격이 뒤에 있는 브랜치를 기본값으로 바꾼 것이다 (D103).
까닭을 가리지 말고 아래를 한 줄씩 돌린다 — 모든 브랜치를 받게 하고 원격의 지금 기본값 브랜치로 옮긴다. 첫 줄은 `remote.origin.fetch` 에 손으로 더한 줄도 지운다
(`git config --get-all remote.origin.fetch` 로 먼저 본다). 따옴표는 겹따옴표여야 한다 — `cmd` 는 홑따옴표를 벗기지 않아 아무 브랜치도 받지 않는 설정이 된다.

```bash
git remote set-branches origin "*"
git fetch origin
git remote set-head origin -a
git ls-remote origin HEAD
git rev-parse origin/HEAD
```

마지막 줄의 SHA 가 그 위 출력에서 이름이 `HEAD` 뿐인 줄의 SHA 와 같으면 이 클론은 원격과 맞다. 그래도 `sillok ingest` 가 `behind` 이면 색인이 이 원격보다 앞서 있다 —
원격이 뒤에 있는 브랜치를 기본값으로 바꿨거나(`develop` 에서 `main` 으로), 이 PC 의 `insteadOf` 가 뒤처진 미러를 가리킨다. 저장소의 웹에서 기본값 브랜치의 커밋을 본다.
원격이 정말 뒤로 갔고 의도한 것이면 `sillok ingest --force` 를 한 번 돌린다 (D89 ④). 그 뒤에 또 `behind` 이면 되풀이하지 않는다 — 옛 브랜치에 머문 다른 PC 가 색인을 다시 앞세운 것이다. 그 PC 에서 위를 돌린다.
SHA 가 다르거나 견주지 않은 PC 에서는 `--force` 를 쓰지 않는다 — 공유 색인이 되돌아간다. 다르면 그 사이의 push 일 수 있으니 한 번 더 돌리고, fetch 가 `cannot lock ref` 로 멈추면 `git remote prune origin` 뒤에 다시 돌린다.

`sillok ingest` 는 세 OS 의 호스트에서 그대로 돈다.
사유를 보려고 `5432` 를 열지 않는다 (D16).

**`바뀐 0` 인데 `청크` 가 문서 전체만큼이면** 실패가 아니다 — 청크·제목을 만드는 규칙의 판(`RULES_VERSION`)이
올라 본문이 같은 문서를 다시 만든 run 이다 (D71). 할 일은 없다 — 판마다 한 번이고 다음 run 은 아무것도 쓰지 않는다.

**이미지를 D71 앞의 판으로 되돌렸다가 다시 올렸다면** 판이 거짓일 수 있다 — 옛 코드가 옛 규칙으로 쓴 행에
새 판의 번호가 남는다 (D71). 다시 올린 뒤 한 번 판을 내리고 ingest 한다. `<name>` 은 소문자 라벨이다 (D108). 색인은 Git 에서 다시 만들 수 있는 데이터다.

```bash
docker compose exec -T db psql -U sillok -d sillok -c "UPDATE kb_documents SET rules_version = 0 WHERE project = '<name>'"
docker compose exec api sillok ingest --project <name>
```

## 라벨 하나의 색인을 지울 때

`건너뜀 (too-big)` 은 색인에 실리는 크기의 합계가 자동 색인의 상한을 넘었거나, 문서 파일만 더해도 넘었다는 뜻이다 (D105). 정말 색인할 저장소면 DB 의 남은 용량을 보고 `sillok ingest` 를 손으로 돌린다 — DB 는 글의 모양에 따라 실리는 크기의 한 배에서 일곱 배쯤 는다(실측). 줄이 «문서 파일만» 이라고 하면 실리는 크기는 재지 않은 것이고, 절이 짧은 글이면 파일의 몇 배일 수 있다.
받아 보기만 한 저장소가 색인을 채웠으면 그 라벨의 색인만 지운다. 색인은 Git 에서 다시 만들 수 있다. **`kb_events` 는 지우지 않는다** — 원본이 여기뿐이다.
주인의 DSN 으로 `psql` 을 열거나 Supabase 의 SQL 편집기에서 먼저 어느 라벨이 큰지 본다:

```sql
SELECT d.project, count(DISTINCT d.id) AS documents, count(c.id) AS chunks,
       pg_size_pretty(sum(pg_column_size(c.*))::bigint) AS chunk_rows
FROM kb_documents d LEFT JOIN kb_chunks c ON c.document_id = d.id
GROUP BY d.project ORDER BY count(c.id) DESC;
```

그 라벨만 지운다. 청크는 같이 지워진다. 라벨은 위에서 나온 글자 그대로 적는다 — SQL 은 도구와 달리 대소문자를 가린다(D108). 되돌리는 길은 그 저장소에서 `sillok ingest` 를 손으로 돌리는 것이다. 자동 색인은 새 커밋이 올 때까지 `up-to-date` 로 건너뛸 수 있다:

```sql
DELETE FROM kb_documents WHERE project = 'some-label';
```

지운 자리는 새 행이 다시 쓴다. 크기의 수치까지 줄이려면 아무도 쓰지 않을 때 `VACUUM FULL kb_documents;` 와 `VACUUM FULL kb_chunks;` 를 돌린다 — 도는 동안 검색이 기다린다.
Supabase 가 읽기 전용으로 바꾼 뒤면 같은 창에서 `SET SESSION CHARACTERISTICS AS TRANSACTION READ WRITE;` 를 먼저 친다.
그 저장소를 다시 열면 또 색인된다 — 마지막 run 이 `ok` 였으면 새 커밋이 왔을 때, 아니면 바로다. 원하지 않으면 지우기 전에 그 저장소에서는 `SILLOK_AUTO_INGEST=0` 으로 띄운다.

## 대문자 라벨의 행을 옮길 때

라벨은 소문자로 접힌다 (D108). 그 전의 판이 대문자가 든 라벨로 쌓은 행은 지워지지 않지만 아무 도구도 찾지 못한다.
옮길 것이 있는지 주인의 DSN 으로 본다:

```sql
SELECT 'kb_events' AS source, project, count(*) FROM kb_events WHERE project <> lower(project) GROUP BY project
UNION ALL
SELECT 'kb_query_logs', project, count(*) FROM kb_query_logs WHERE project <> lower(project) GROUP BY project
UNION ALL
SELECT 'kb_documents', project, count(*) FROM kb_documents WHERE project <> lower(project) GROUP BY project;
```

영어 밖의 대문자(`İ` · 그리스 글자 따위)는 DB 의 로캘에 따라 위의 SQL 이 빠뜨린다. 아래는 영어 밖의 글자가 든 라벨을 모두 보인다:

```sql
SELECT 'kb_events' AS source, project, count(*) FROM kb_events WHERE octet_length(project) <> length(project) GROUP BY project
UNION ALL
SELECT 'kb_query_logs', project, count(*) FROM kb_query_logs WHERE octet_length(project) <> length(project) GROUP BY project
UNION ALL
SELECT 'kb_documents', project, count(*) FROM kb_documents WHERE octet_length(project) <> length(project) GROUP BY project;
```

영어 밖의 대문자가 든 라벨이 있으면 이 절의 맨 끝을 먼저 읽는다. 그런 라벨이 없고 첫 SQL 에도 행이 없으면 할 일이 없다.

첫 SQL 은 소문자 라벨을 보이지 않는다. 나온 라벨마다 접은 이름으로 아래를 돌려, 그 이름을 쓰는 것이 **모두 한 저장소인지** 가린다.
`clue` 는 색인한 저장소, 그리고 이벤트의 수와 제목 둘이다. 저장소가 비었거나 제목으로 모자라면 그 라벨의 이벤트를 읽는다:

```sql
SELECT DISTINCT 'kb_ingest_runs' AS source, project, origin AS clue FROM kb_ingest_runs WHERE lower(project) = 'myapp'
UNION ALL
SELECT 'kb_events', project, count(*) || ': ' || min(title) || ' / ' || max(title) FROM kb_events
WHERE lower(project) = 'myapp' GROUP BY project;
```

1. 나온 라벨마다 새 이름을 정한다. **소문자로만** 적는다
   - **모두 한 저장소면** 접은 이름이다. 질의 원장에만 있는 라벨도 그렇다
   - **다른 저장소가 하나라도 있거나 가리지 못하면** 접은 이름으로 옮기지 않는다 — 한 라벨에 섞인 이벤트는 가를 수 없다.
     대문자 라벨을 쓰던 저장소마다 아무도 쓰지 않는 이름을 하나씩 정하고, 위의 SQL 을 그 이름으로 돌려 행이 없는지 본다. 소문자 라벨은 그대로 둔다.
     다만 소문자 라벨을 쓰는 것이 한 저장소뿐임이 분명하면, 그 저장소의 이름은 새로 정하지 않고 그 소문자 라벨이다.
     한 저장소의 대문자 라벨이 여럿이면 그 한 이름으로 모은다. 한 대문자 라벨을 두 저장소가 함께 썼거나 가리지 못하면 이미 섞인 것으로 본다 —
     그 라벨은 어느 저장소의 이름으로도 옮기지 않고, 아무도 쓰지 않는 이름을 그 라벨에만 따로 정해 통째로 옮긴다. 저장소들의 이름은 앞으로의 것에 쓰고, 옛 이벤트는 그 따로 정한 이름으로 찾는다.
     새 이름을 받은 저장소는 저마다 그 이름을 두 곳에 둔다. 하나는 그 저장소를 여는 세션의 `SILLOK_PROJECT` 다(모든 PC 에서. PC 전체의 환경변수로 두면 다른 저장소까지 그 라벨이 된다).
     다른 하나는 그 저장소를 가리켜 `project` 를 적는 모든 곳이다(`CLAUDE.md` · 스크립트 · HTTP 를 부르는 쪽) — `save_event` 는 `SILLOK_PROJECT` 를 보지 않고 부르는 쪽이 준 이름에 저장한다
2. 같은 DB 를 쓰는 PC 를 **모두 올리고, 열려 있던 세션을 닫았다 다시 연다.** 옛 판으로 도는 세션이 하나라도 있으면 대문자 라벨을 다시 만든다
3. [이벤트 백업](#이벤트-백업)을 뜬다. 이벤트는 원본이 여기뿐이다
4. 라벨 **하나씩** 옮긴다. 옛 라벨은 위에서 나온 글자 그대로, 새 이름은 1 에서 정한 것을 적는다:

```sql
BEGIN;
UPDATE kb_events SET project = 'myapp' WHERE project = 'MyApp';
UPDATE kb_query_logs SET project = 'myapp' WHERE project = 'MyApp';
DELETE FROM kb_documents WHERE project = 'MyApp';
COMMIT;
```

5. 문서의 색인은 옮기지 않고 지웠다. 위에서 가린 저장소 가운데 문서를 색인할 것마다(소문자 라벨에 남은 저장소도) `sillok ingest --project <그 저장소의 라벨>` 을 손으로 한 번 돌린다.
   세션이 뜰 때의 자동 색인에 맡기지 않는다 — 그 라벨의 옛 run 이 있으면 `up-to-date` 로 건너뛸 수 있다.
   `project is not this instance's label` 로 거절되면 그 셸의 `SILLOK_PROJECT` 가 그 라벨이 아닌 것이다.
   `other-origin` 으로 건너뛰면 그 라벨의 색인이 다른 저장소나 포크의 것이다(D102). 이 저장소가 그 라벨을 가질 것이 맞으면 `git fetch` 한 뒤 `--force` 로 한 번 돌린다
6. 맨 위의 두 SQL 을 다시 돌려 남은 대문자 라벨이 없는지 본다. 있으면 4 에서 빠뜨렸거나 잘못 적은 라벨이거나, 옛 판의 세션이 새로 쓴 것이다 — 앞의 것은 1 부터, 뒤의 것은 2 부터 그 라벨만 다시 한다
7. 백업을 다시 뜬다. 3 의 덤프에는 옛 라벨이 들어 있다 — 그것을 부은 뒤에는 4 를 다시 돌린다

영어 밖의 대문자가 든 라벨은 DB 의 `lower()` 와 프로그램의 접기가 다를 수 있어, 가리는 SQL 이 이름이 겹치는 다른 저장소를 빠뜨릴 수 있다. 그런 라벨이 있으면:

- 그 라벨은 가린 결과와 상관없이, 아무도 쓰지 않는 영어 소문자 이름을 그 라벨에만 따로 정해 통째로 옮긴다
- 그 라벨을 쓰던 저장소마다 앞으로 쓸 이름은 1 의 규칙으로 고르지 않는다. 아무도 쓰지 않는 영어 소문자 이름을 하나씩 새로 정해 1 의 두 곳에 두고, 5 의 색인도 그 이름으로 돌린다
- 그 전에 새 판으로 저장한 이벤트는 그 라벨을 프로그램이 접은 이름에 있다. 옮기지 않고 그 이름으로 찾는다

## `search_docs` 가 `INTERNAL` 일 때

D86 이후로 `search_docs` 는 외부 제공자를 부르지 않는다 — `INTERNAL` 은 DB 가 문장을 거절했거나 예상 밖 예외다 (D21).
응답은 고정 문구뿐이라 원인은 로그에만 있다.

- HTTP 로 부른 것은 `docker compose logs api` 에서 `처리되지 않은 예외: POST /v1/search/docs` 줄과 그 아래 예외를 찾는다.
  `POST /mcp` 로 부른 것은 같은 자리의 `MCP 도구에서 처리되지 않은 예외` 줄이다
- stdio(`sillok mcp`)는 별도 프로세스라 그 줄이 `api` 로그가 아니라 그 프로세스의 stderr,
  곧 MCP 클라이언트가 보여 주는 서버 로그로 간다
- 자리가 없어 거절된 것은 `INTERNAL` 이 아니라 `BUSY` 503 이다 (D82)
- DB 에 붙지 못했거나 연결이 끊긴 것은 `UNAVAILABLE` 503 이다. 사유는 같은 로그의 `D100` 이 든 줄에 있다.
  stdio 가 뜰 때부터 닿지 못했으면 사유는 `DB 에 붙을 수 없다` 나 `붙어 … 재지 못했다` 가 든 줄이고, 모든 도구가 그 답이다 (D104). 망이면 돌아온 뒤 그대로 다시 부르고, 암호면 고치고 다시 띄운다.
  망이 끊겼다 돌아온 뒤 색인이 계속 `ingest already running` 으로 거절되면 끊긴 연결의 백엔드가 서버에 남았을 수 있다(다른 PC 의 색인이 도는 중일 수도 있다).
  서버가 알아챌 때까지 기다리거나, 주인의 DSN 으로 **그 라벨의** 락을 쥔 백엔드만 찾아 끊는다. `advisory` 락 전체를 보면 다른 저장소의 색인과 러너가 섞인다:

  ```sql
  SELECT pid FROM pg_locks WHERE locktype = 'advisory'
    AND database = (SELECT oid FROM pg_database WHERE datname = current_database())
    AND classid = hashtext('sillok:ingest')::oid AND objid = hashtext('sillok')::oid;  -- 뒤의 'sillok' 이 라벨이다. 소문자로 적는다 (D108)
  SELECT pg_terminate_backend(12345);  -- 위에서 나온 pid
  ```

## 마이그레이션이 실패할 때

`serve`는 bind 전에 적용하고 실패하면 **뜨지 않는다** (D17). 그것이 맞는 동작이다 —
스키마 없이 포트를 열면 첫 요청까지 결함이 숨는다.

- `restart: unless-stopped`라 실패가 계속되면 **재시작 루프**가 된다.
  루프를 멈추려면 `docker compose stop api`로 세우고 원인을 고친 뒤 다시 올린다
- 로그는 `docker compose logs api`. DSN은 메시지에서 가려진다 (D21)

**러너의 천장을 안다.** 적용 이력을 두지 않고 적용할 때마다 모든 `.sql`을 다시 돌리며(Service 전용 PC 는 적용하지 않는다 — D92),
결과의 멱등은 `IF NOT EXISTS`가 지킨다. **같은 이름의 객체가 다른 모양으로 이미 있으면
고치지 않고 넘어가면서 성공을 보고한다.** 컬럼·인덱스 정의를 바꾸는 변경이 필요해지면
멱등만으로는 부족하다 — 먼저 결정하고 ADR에 적는다.

**재기동은 이미 있는 인덱스·컬럼에 표 락을 청하지 않는다 (D81).** 그것들을 더하는 문장은 카탈로그를 보고 없을 때만 돈다 —
`IF NOT EXISTS` 만으로는 이미 있어도 락을 청해, 열린 트랜잭션 하나 뒤에서 그 표의 질의가 줄을 섰다.
락이 정말 필요한 **처음 적용**은 시한(`src/sillok/migrations.py` 의 `LOCK_TIMEOUT_MS`)만 기다리고 파일 이름과 함께 멈춘다.
compose 의 `api` 는 `restart: unless-stopped` 가 다시 시도하므로 붐비는 순간을 지나면 저절로 붙는다 — stdio(`sillok mcp`)·`sillok migrate` 는 다시 실행한다. 러너끼리는 여전히 시한 없이 줄을 선다 (D80).

## 검사가 쓰는 DB

`--profile test`는 **제품과 같은 Postgres, 같은 볼륨**을 쓴다 (D55).
격리는 이름으로 한다 — 검사는 `t_`로 시작하는 `project` 밖을 건드리지 않는다.
`tests/test_conventions.py`가 그것을 **파이썬 소스에서** 지킨다 — 어느 모양을 보는지는 그 파일의
`PROJECT_SHAPES` 가 소유하고, 무엇이 그 그물 밖인지는 ADR D55 `닫지 않는 것` 이 적는다.
**계산해서 만든 project 는 그 그물 밖이다.** 그런 것을 쓰려면 이 검사를 함께 넓힌다.

**손으로 재는 실측도 같은 접두사를 쓴다.** 살아 있는 스택에 `curl` 이나 MCP 로 이벤트를 남기거나 검색해 볼 때
`project` 를 `t_` 로 시작하게 하면 아래 정리 한 번으로 지워진다. 다른 이름을 쓰면 이 레시피가 남긴다 —
2026-09-26 감사의 손 실측이 생산 원장에 `target` 질의 로그를 그렇게 남겼다 (감사 F117).

지우려면 그 접두사만 지운다:

```bash
docker compose exec -T db psql -U sillok -d sillok -v ON_ERROR_STOP=1 -c \
  "DELETE FROM kb_query_logs  WHERE left(project, 2) = 't_'; \
   DELETE FROM kb_documents   WHERE left(project, 2) = 't_'; \
   DELETE FROM kb_ingest_runs WHERE left(project, 2) = 't_'; \
   DELETE FROM kb_events      WHERE left(project, 2) = 't_';"
```

`LIKE` 의 이스케이프를 쓰지 않는 것은 **셸마다 백슬래시가 다르게 먹히기 때문**이다 —
같은 문자열이 PowerShell 에서는 아무것도 지우지 않는 무해한 no-op 이 된다.
`left()` 에는 이스케이프가 없다. `kb_chunks` 는 `ON DELETE CASCADE` 로 따라온다.

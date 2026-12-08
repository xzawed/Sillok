// evidence.mjs 가 돌리는 단계와 그 결과의 판정. 실행은 하지 않는다.
//
// 왜 따로 있나: `scripts/evidence.test.mjs` 가 판정에 고장을 주입하려면 이것을 임포트해야 한다.
// 한 파일에 두고 "직접 실행일 때만 돈다" 로 가르면 그 판별이 틀리는 경로에서 **증거가 아무것도 돌리지 않고
// 종료 코드 0 으로 끝난다** — 디렉터리 정션을 거쳐 부르면 `import.meta.url`(실제 경로)과 `argv[1]`(부른 경로)이
// 갈라져 실제로 그랬다 (2026-12-08 리뷰 실측). 그래서 판별을 없앴다 — evidence.mjs 는 언제나 돈다.

// 마지막 요약 줄만 뽑는다. 통과 개수와 skip 개수가 함께 보여야 한다 (AGENTS).
// `db: true` 는 아래 Q26 판정이 볼 단계다. 이름으로 찾지 않는다 — 이름을 바꾸면 판정이 조용히 죽었다 (리뷰 실측).
// `evidence.test.mjs` 가 그 단계가 꼭 하나이고 `-rs` 를 주는지 본다.
export const STEPS = [
  {
    name: '문서 게이트',
    cmd: ['node', ['scripts/check-layout.mjs']],
    summary: (out) => lastMatch(out, /배치 검증 통과|실패 \d+건/),
  },
  {
    name: '게이트 자체 (고장 주입)',
    cmd: ['node', ['scripts/check-layout.test.mjs']],
    // 대조군에서 중단되면 "불일치" 줄이 없다. 그 경로도 잡아야 요약이 비지 않는다.
    // 건너뛴 케이스가 있으면 요약은 `전부` 없이 `기대와 일치 — SKIP …` 이다 (감사 F113).
    summary: (out) => lastMatch(out, /기대와 일치|불일치 \d+건|무손상 복사본이 이미 실패한다/),
  },
  {
    name: '호스트 테스트',
    cmd: ['uv', ['run', 'pytest', '-q']],
    // 전부 skip 된 실행은 "N passed" 줄이 없다. skipped 만 있는 줄도 잡아야
    // 요약이 비지 않는다 — 요약이 비면 아래에서 실패로 본다.
    summary: (out) => lastMatch(out, /\d+ (passed|failed|skipped|error)[^\n]*/),
    note: 'DB 검사는 skip 된다. skip 0 이면 5432 가 게시된 것이다 (D16)',
  },
  {
    name: 'DB 포함 테스트 (D22)',
    db: true,
    // `-rs` 로 skip **사유**를 찍게 한다. 개수로는 판정할 수 없다 — 아래 주석 참고.
    cmd: [
      'docker',
      ['compose', '--profile', 'test', 'run', '--rm', 'test',
       'uv', 'run', '--no-sync', 'pytest', '-q', '-rs'],
    ],
    summary: (out) => lastMatch(out, /\d+ (passed|failed|skipped|error)[^\n]*/),
  },
  {
    // 아래 `judge` 가 무는지 (감사 F113). 판정이 조용해지면 SKIP·skip 사유를 지운 요약이 PASS 로 나간다.
    name: '증거 판정 주입',
    cmd: ['node', ['scripts/evidence.test.mjs']],
    summary: (out) => lastMatch(out, /전부 기대와 일치|불일치 \d+건/),
  },
  {
    // 스모크 자신은 살아 있는 api 를 요구하므로 여기 없다 (D53).
    // **그 스모크가 무는지 보는 주입은 여기 있다** — DB 도 도커도 필요 없다.
    name: '스모크 주입 (D53)',
    cmd: ['node', ['scripts/smoke.test.mjs']],
    summary: (out) => lastMatch(out, /전부 기대와 일치|불일치 \d+건/),
  },
  {
    // 게이트와 ingest 가 같은 집합을 보는가 (D30). 규칙이 두 언어에 있어
    // 단위 검사로는 대조할 수 없다 — 둘 다 실제로 돌려 맞춘다.
    name: '색인 목록 대조 (D30)',
    cmd: ['node', ['scripts/check-index-parity.mjs']],
    summary: (out) => lastMatch(out, /색인 대상 \d+개가 게이트와 같다|색인 목록 불일치/),
    note: '저장소 자신에 ingest 의 스캔만 돌린다 — DB 쓰기도 CLI 도 지나지 않는다 (자기 색인)',
  },
]

export function lastMatch(text, pattern) {
  const hits = text.split('\n').filter((l) => pattern.test(l))
  return hits.length ? hits[hits.length - 1].trim() : null
}

// Q26 이 막으려던 실패 모드: **DB 검사가 전부 skip 됐는데 통과로 적히는 것.**
// 종료 코드만 보면 그 상태가 PASS 다.
//
// **개수로는 판정할 수 없다.** 처음에는 두 단계의 passed/skipped 를 비교했는데,
// 증거를 Windows 호스트에서 모으고 `test` 는 리눅스 이미지다.
// 그래서 DB 에 못 붙어도 posix 전용 검사들이 컨테이너에서 살아나 passed 가 오르고 skipped 가 내린다 —
// **잡으려던 상태가 그 부등식을 만족한다** (Grok 적대 리뷰가 이 자리를 깼다).
// 반대로 리눅스 호스트 + 5432 오버라이드에서는 두 쪽이 같아져 거짓 실패가 난다.
//
// **사유로 본다.** `dbcheck` 의 그 문구는 DB 에 못 붙었을 때만 나온다. 수치가 아니라 원인이다.
// **이 판정은 두 가지에 기댄다** — 그 단계가 `-rs` 를 주는 것과, pytest 가 그 사유를
// stdout 에 적는 것. 앞의 것은 `evidence.test.mjs` 가 STEPS 를 읽어 잠근다.
// **판정이 보는 것은 성공 경로의 stdout 뿐이다** (evidence.mjs 의 execFileSync). stderr 에만 찍힌 SKIP·사유는 못 본다 —
// 지금 SKIP 줄을 찍는 단계(하네스)와 사유를 찍는 pytest 는 둘 다 stdout 이다. 바꿀 때 이 줄을 함께 본다.
export const DB_SKIP_REASON = 'Postgres 에 붙을 수 없다'

// 엄격 모드 (D74). CI 의 워크플로가 `1` 로 켜고, 손에서는 꺼져 있다. `1` 일 때만 켜진다.
// CI 는 손(Windows)이 못 돌리는 케이스를 돌리려고 있다 — 거기서도 건너뛰면 그 케이스는 어디서도 돌지 않는다.
// evidence.mjs 는 인자를 넘기지 않으므로 이 기본값이 곧 그 스위치다. `evidence.test.mjs` 가 기본값과 워크플로를 함께 본다.
export const STRICT_ENV = 'SILLOK_EVIDENCE_STRICT'

// SKIP 줄의 모양. 줄 머리의 공백·탭은 허용한다. pytest `-rs` 의 `SKIPPED [n] …` 은 `\b` 에서 갈린다 — SKIP 줄이 아니다.
const SKIP_LINE = /^[ \t]*SKIP\b/m

// 단계들의 결과를 증거로 받을지 판정한다. **받은 배열을 그 자리에서 고친다** — `ok` 를 내리고 `line` 에 이유를 붙인다.
export function judge(results, strict = process.env[STRICT_ENV] === '1') {
  // 아래 판정 셋은 모두 단계의 출력(`out`)을 읽는다. 통과한 단계가 출력을 싣지 않으면 셋이 한꺼번에 조용해진다 —
  // evidence.mjs 의 성공 경로에서 `out` 을 빼니 엄격 모드에서 SKIP 줄이 있어도 PASS 였다 (8b 리뷰 4판 N-2, 실측).
  for (const r of results) {
    if (r.ok && typeof r.out !== 'string') {
      r.ok = false
      r.line = `${r.line} — 통과한 단계가 출력을 싣지 않았다. 판정이 볼 것이 없다.`
    }
  }
  // **요약 줄이 SKIP 을 지우면 증거가 아니다** (감사 F113). evidence.mjs 가 옮기는 것은 마지막 줄 하나라,
  // 단계가 `SKIP …` 줄을 찍고도 요약에 그것을 싣지 않으면 PR 본문에서 건너뛴 케이스가 사라진다 — 실제로 그랬다.
  // 요약에 `SKIP <수>` 가 있는지 본다 — `SKIP` 이라는 글자만 보면 `(SKIPPED 없음)` 같은 다른 말이 통과한다 (리뷰 실측).
  // 몇 개인지 다시 세지 않는다 — 세는 것은 그 단계의 몫이다. 줄 머리의 공백·탭은 허용한다.
  for (const r of results) {
    if (r.ok && SKIP_LINE.test(r.out || '') && !/SKIP\s*\d/.test(r.line)) {
      r.ok = false
      r.line = `${r.line} — 출력에 SKIP 줄이 있는데 요약이 그것을 싣지 않는다 (F113).`
    }
  }
  // 엄격 모드에서는 요약이 SKIP 을 실었어도 내린다. 싣는 것은 돌리는 것이 아니다 (D74).
  if (strict) {
    for (const r of results) {
      if (r.ok && SKIP_LINE.test(r.out || '')) {
        r.ok = false
        r.line = `${r.line} — 엄격 모드(CI)에서는 건너뛴 케이스가 실패다 (D74).`
      }
    }
  }
  for (const r of results) {
    if (r.step.db && r.ok && (r.out || '').includes(DB_SKIP_REASON)) {
      r.ok = false
      r.line = `${r.line} — DB 검사가 skip 됐다. 그 실행은 D22 의 증거가 아니다 (Q26).`
    }
  }
  return results
}

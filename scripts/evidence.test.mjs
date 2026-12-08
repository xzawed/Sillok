#!/usr/bin/env node
// evidence.mjs 의 판정(`judge`)이 실제로 무는지 확인한다.
//
// 왜 있나: 그 판정은 둘이다 — DB 검사가 skip 사유를 남겼는데 PASS 로 적히는 것(Q26)과, 단계가 SKIP 줄을 찍고도
// 요약이 그것을 지우는 것(감사 F113). 둘 다 **조용해지는** 실패라 통과 출력으로는 살아 있는지 알 수 없다.
// 2026-12-08 까지 어느 쪽에도 커밋된 주입이 없었다. 판정은 `evidence-lib.mjs` 에 있고 여기서 때린다.
// 셋째는 CI 의 엄격 모드다 (D74) — CI 에서는 SKIP 줄 하나가 그 단계를 내린다.
// 그리고 CI 가 이 증거를 **그대로** 부르는지 워크플로를 읽어 본다 (D74). 판정을 삼키는 워크플로는 초록인 채 아무것도 증명하지 않는다.
//
// 메타: 판정을 끈 사본을 임포트해 같은 주입이 **통과하는지** 본다. 통과하지 않으면 그 케이스는
// 다른 이유로 붉었던 것이다 (check-layout.test.mjs 의 META 와 같은 이유).
//
// 사용: node scripts/evidence.test.mjs

import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))
const SOURCE = resolve(HERE, 'evidence-lib.mjs')

const lib = await import(pathToFileURL(SOURCE).href)
const { judge, DB_SKIP_REASON, STRICT_ENV } = lib

const HARNESS = '게이트 자체 (고장 주입)'
const step = (name, ok, line, out, extra = {}) => ({ step: { name, ...extra }, ok, line, out })
const dbStep = (name, ok, line, out) => step(name, ok, line, out, { db: true })

// 여러 케이스가 같이 쓰는 결과들.
const CLEAN = () => [
  step(HARNESS, true, '고장 주입 3종 + 메타 1종 전부 기대와 일치', 'OK   00\n\n고장 주입 3종 + 메타 1종 전부 기대와 일치\n'),
  dbStep('DB 포함 테스트 (D22)', true, '9 passed', '.........\n9 passed\n'),
]
const SKIP_CARRIED = () => [
  step(
    HARNESS, true,
    '고장 주입 3종 중 2종 + 메타 1종 기대와 일치 — SKIP 1종 (51): 이 머신에서 주입할 수 없어 돌지 않았다',
    'SKIP 51 링크\n\n고장 주입 3종 중 2종 + 메타 1종 기대와 일치 — SKIP 1종 (51): 이 머신에서 주입할 수 없어 돌지 않았다\n'
  ),
]
const PYTEST_SKIPPED = () => [dbStep('DB 포함 테스트 (D22)', true, '9 passed, 1 skipped', 'SKIPPED [1] tests/x.py:3: 이 DB 의 기본 정렬이 C\n9 passed, 1 skipped\n')]

// 기대: 판정 뒤 `ok` 와, 내려갔다면 `line` 에 실려야 할 표식.
// `strict` 는 엄격 모드(D74)다. **케이스는 모드를 늘 명시해서 넘긴다** — 이 파일도 CI 에서는 그 환경 변수가 켜진 채 돈다.
const CASES = [
  {
    id: '00 대조군 — 깨끗한 결과는 그대로 PASS',
    results: CLEAN,
    expect: [true, true],
  },
  {
    id: '01 SKIP 줄이 있는데 요약이 그것을 지우면 FAIL (F113)',
    results: () => [
      step(HARNESS, true, '고장 주입 3종 + 메타 1종 전부 기대와 일치', 'SKIP 51 링크\nOK   00\n\n고장 주입 3종 + 메타 1종 전부 기대와 일치\n'),
    ],
    expect: [false],
    mark: 'F113',
  },
  {
    id: '02 요약이 SKIP 을 실으면 PASS',
    results: SKIP_CARRIED,
    expect: [true],
  },
  {
    // pytest `-rs` 의 사유 줄은 `SKIPPED [n] …` 이다. 그것까지 SKIP 줄로 보면 DB 단계가 늘 붉다.
    id: '03 pytest 의 SKIPPED 줄은 SKIP 줄이 아니다',
    results: PYTEST_SKIPPED,
    expect: [true],
  },
  {
    // 리뷰가 지나가게 만든 모양 둘. 들여쓴 SKIP 줄과, `SKIP` 이라는 글자만 든 요약.
    id: '04 들여쓴 SKIP 줄도 SKIP 줄이다',
    results: () => [step(HARNESS, true, '고장 주입 3종 + 메타 1종 전부 기대와 일치', '  SKIP\t51 링크\n\n고장 주입 3종 + 메타 1종 전부 기대와 일치\n')],
    expect: [false],
    mark: 'F113',
  },
  {
    id: '05 요약에 SKIP 이라는 글자만 있으면 싣지 않은 것이다',
    results: () => [step(HARNESS, true, '고장 주입 3종 + 메타 1종 전부 기대와 일치 (SKIPPED 없음)', 'SKIP 51 링크\n\n고장 주입 3종 + 메타 1종 전부 기대와 일치 (SKIPPED 없음)\n')],
    expect: [false],
    mark: 'F113',
  },
  {
    id: '06 DB 검사가 접속 실패로 skip 됐으면 FAIL (Q26)',
    results: () => [dbStep('DB 포함 테스트 (D22)', true, '3 passed, 6 skipped', `SKIPPED [6] tests/x.py:1: ${DB_SKIP_REASON}: postgresql://…\n3 passed, 6 skipped\n`)],
    expect: [false],
    mark: 'Q26',
  },
  {
    // 판정은 이름이 아니라 `db` 표식으로 단계를 찾는다. 이름을 바꿔도 판정이 산다 (리뷰 실측: 예전에는 죽었다).
    id: '07 이름이 달라도 db 단계면 Q26 판정이 문다',
    results: () => [dbStep('DB 검사', true, '3 passed, 6 skipped', `SKIPPED [6] tests/x.py:1: ${DB_SKIP_REASON}\n3 passed, 6 skipped\n`)],
    expect: [false],
    mark: 'Q26',
  },
  {
    id: '08 이미 실패한 단계는 판정이 올리지 않는다',
    results: () => [step(HARNESS, false, '불일치 1건', 'BAD  94\n\n불일치 1건\n')],
    expect: [false],
  },
  {
    // CI 는 손(Windows)이 못 돌리는 케이스를 돌리려고 있다. 거기서도 건너뛰면 그 케이스는 어디서도 돌지 않는다 (D74).
    id: '09 엄격 모드에서는 요약이 SKIP 을 실어도 FAIL (D74)',
    strict: true,
    results: SKIP_CARRIED,
    expect: [false],
    mark: 'D74',
  },
  {
    id: '10 엄격 모드라도 SKIP 줄이 없으면 PASS',
    strict: true,
    results: CLEAN,
    expect: [true, true],
  },
  {
    // CI 의 DB 단계는 `-rs` 로 사유 줄을 찍는다. 그것을 SKIP 줄로 보면 CI 가 늘 붉다.
    id: '11 엄격 모드라도 pytest 의 SKIPPED 줄은 SKIP 줄이 아니다',
    strict: true,
    results: PYTEST_SKIPPED,
    expect: [true],
  },
]

// 판정을 하나씩 끈 사본. 치환이 빗나가면 사본이 원본과 같아 메타가 공허해진다 — 그 자체를 실패로 본다.
const META = [
  {
    id: 'M1 F113 판정을 끄면 01 이 통과한다',
    disable: (s) => s.replace('&& !/SKIP\\s*\\d/.test(r.line)) {', '&& false) {'),
    case: '01',
  },
  {
    id: 'M2 Q26 판정을 끄면 06 이 통과한다',
    disable: (s) => s.replace('.includes(DB_SKIP_REASON)) {', ".includes('\\u0000꺼짐')) {"),
    case: '06',
  },
  {
    id: 'M9 엄격 판정을 끄면 09 가 통과한다',
    disable: (s) => s.replace('if (strict) {', 'if (false) {'),
    case: '09',
  },
]

// Q26 판정은 STEPS 에 기댄다 — `db` 단계가 꼭 하나이고 그 단계가 `-rs` 로 사유를 찍어야 한다.
// 표식이 빠지거나 `-rs` 가 빠지면 판정은 붉어지지 않고 **조용해진다** (리뷰 실측). 진짜 STEPS 를 읽어 본다.
function stepsProblems(steps) {
  const problems = []
  const db = steps.filter((s) => s.db)
  if (db.length !== 1) problems.push(`db 단계가 ${db.length}개다 (하나여야 한다)`)
  for (const s of db) if (!s.cmd[1].includes('-rs')) problems.push(`${s.name} 이 -rs 를 주지 않는다`)
  return problems
}

let failures = 0
// 줄마다 종류를 붙여 센다. 요약의 수를 손으로 더하면 검사를 빼도 요약이 그대로였다 (재검토 실측).
const tally = { 판정: 0, 구조: 0, 메타: 0 }
const report = (kind, ok, label, detail = '') => {
  tally[kind]++
  if (!ok) failures++
  console.log(`${ok ? 'OK  ' : 'BAD '} ${label}${detail}`)
}
const check = (judgeFn, c) => {
  const results = judgeFn(c.results(), c.strict === true)
  const got = results.map((r) => r.ok)
  let ok = JSON.stringify(got) === JSON.stringify(c.expect)
  if (ok && c.mark) ok = results.some((r) => !r.ok && r.line.includes(c.mark))
  return { ok, got }
}

for (const c of CASES) {
  const { ok, got } = check(judge, c)
  report('판정', ok, c.id, `  기대=${JSON.stringify(c.expect)} 실제=${JSON.stringify(got)}`)
}
// 엄격 모드의 기본값은 환경 변수다 — evidence.mjs 는 인자를 넘기지 않는다. 손에서는 꺼져 있고 워크플로가 켠다 (D74).
// `1` 일 때만 켜진다. 기본값이 그 변수를 읽지 않으면 CI 는 켰다고 적고 끈 채로 돈다 — 초록이라 조용하다.
const envDefault = (judgeFn) => {
  const saved = process.env[STRICT_ENV]
  const set = (v) => (v === undefined ? delete process.env[STRICT_ENV] : (process.env[STRICT_ENV] = v))
  try {
    const passes = (v) => {
      set(v)
      return judgeFn(SKIP_CARRIED()).every((r) => r.ok)
    }
    return passes('1') === false && passes(undefined) === true && passes('0') === true
  } finally {
    set(saved)
  }
}
report('판정', envDefault(judge), `E1 엄격 모드의 기본값은 ${STRICT_ENV}=1 이다`)

// --- 구조: 판정이 기대는 바깥 사실 ---
{
  const problems = stepsProblems(lib.STEPS)
  report('구조', !problems.length, 'S1 STEPS 의 db 단계가 하나이고 -rs 를 준다', problems.length ? '  ' + problems.join(', ') : '')
}
// evidence.mjs 는 **조건 없이** 단계를 돌린다. "직접 실행일 때만" 으로 감싸면 그 판별이 틀리는 경로(디렉터리 정션)에서
// 아무것도 돌리지 않고 종료 코드 0 으로 끝났다 (2026-12-08 리뷰 실측). 감싸는 것만이 아니라 **그 앞에서 빠져나가는 것**도
// 같은 회귀다 — 재검토가 `if (…argv…) process.exit(0)` 한 줄로 글자만 보던 이 검사를 통과시켰다.
// 그래서 실행 줄이 줄 머리에 있고, 그 앞에 `process.exit` 가 없고, 파일 어디에도 실행 판별 재료(`process.argv`·`import.meta.main`)가 없어야 한다.
const RUNNER = readFileSync(resolve(HERE, 'evidence.mjs'), 'utf8')
const RUN_LINE = /^const results = judge\(STEPS\.map\(/m
const runsUnconditionally = (src) => {
  const at = src.search(RUN_LINE)
  return at >= 0 && !/process\.argv|import\.meta\.main/.test(src) && !/process\.exit/.test(src.slice(0, at))
}
report('구조', runsUnconditionally(RUNNER), 'S2 evidence.mjs 가 단계를 조건 없이 돌린다')
// Q26 판정은 pytest 가 찍는 사유의 **글자**에 기댄다. 그 사유는 파이썬(`tests/dbcheck.py`)이 만들고 판정은 여기 있다 —
// 한쪽만 바꾸면 판정이 붉어지지 않고 조용해진다. `scripts/` 는 test 컨테이너에 없어 파이썬 쪽에서는 잠글 수 없다.
const DBCHECK = readFileSync(resolve(HERE, '..', 'tests', 'dbcheck.py'), 'utf8')
const reasonMatches = (py, reason) => py.includes(`f"${reason}: `)
report('구조', reasonMatches(DBCHECK, DB_SKIP_REASON), 'S3 tests/dbcheck.py 의 skip 사유가 DB_SKIP_REASON 으로 시작한다')

// CI 는 이 증거를 **그대로** 불러야 한다 (D74). D56 이 CI 를 버린 이유는 목록이 두 벌로 갈라지는 것이었고,
// 워크플로가 명령 하나만 부르면 그 이유가 성립하지 않는다. 아래 하나라도 어기면 CI 는 초록인 채 아무것도 증명하지 않거나
// (명령을 더하거나 바꾸거나, 실패를 삼키거나, 건너뛰거나, 엄격 모드를 끄거나) 권한·공급망 쪽으로 넓어진다.
// YAML 파서 없이 글자로 본다 — 주석은 지우고 본다. 주석에 금지어를 적어 이유를 설명할 수 있어야 한다.
// 키는 줄 머리만이 아니라 **어디서든** 찾는다 — 따옴표 키(`'if':`)와 흐름 표기(`- {run: …}`)도 같은 키다.
// 줄 머리만 보면 그 둘이 지나간다. 아래 메타에 합성 꼴로 잠근다 (8a 의 교훈: 넓힌 그물은 합성 꼴로 잠근다).
const WORKFLOW_PATH = resolve(HERE, '..', '.github', 'workflows', 'evidence.yml')
const EVIDENCE_COMMAND = 'node scripts/evidence.mjs'
const readOrNull = (p) => {
  try {
    return readFileSync(p, 'utf8')
  } catch {
    return null
  }
}
const keyValues = (src, name) =>
  [...src.matchAll(new RegExp(`(?:^|[\\s{,])['"]?${name}['"]?[ \\t]*:(?:[ \\t]+|$)([^,}\\n]*)`, 'gm'))].map((m) => m[1].trim())
function workflowProblems(text) {
  if (text === null) return ['워크플로가 없다']
  const src = text.replace(/\r\n/g, '\n').replace(/(^|[ \t])#.*$/gm, '$1')
  const problems = []
  const runs = keyValues(src, 'run')
  if (runs.length !== 1 || runs[0] !== EVIDENCE_COMMAND) {
    problems.push(`run: 이 \`${EVIDENCE_COMMAND}\` 하나가 아니다 — ${JSON.stringify(runs)}`)
  }
  const strict = keyValues(src, STRICT_ENV)
  if (!strict.length || strict.some((v) => !/^(['"]?)1\1$/.test(v))) {
    problems.push(`${STRICT_ENV} 가 '1' 하나로 켜져 있지 않다 — ${JSON.stringify(strict)}`)
  }
  if (/continue-on-error/.test(src)) problems.push('continue-on-error 가 있다 — 실패를 삼킨다')
  if (keyValues(src, 'if').length) problems.push('if: 가 있다 — 작업이나 단계를 건너뛸 수 있다')
  if (!/^permissions:[ \t]*\n[ \t]+contents:[ \t]*read[ \t]*$/m.test(src) || /:[ \t]*write\b|write-all|read-all/.test(src)) {
    problems.push('권한이 contents: read 하나가 아니다')
  }
  if (!keyValues(src, 'pull_request').length || /pull_request_target/.test(src)) {
    problems.push('트리거에 pull_request 가 없거나 pull_request_target 이 있다')
  }
  const uses = keyValues(src, 'uses').map((u) => u.replace(/^(['"])(.*)\1$/, '$2'))
  const loose = uses.filter((u) => !/^[\w.-]+\/[\w.\/-]+@[0-9a-f]{40}$/.test(u))
  if (!uses.length || loose.length) problems.push(`SHA 로 고정되지 않은 액션 — ${loose.join(', ') || '(액션이 하나도 없다)'}`)
  return problems
}
const WORKFLOW = readOrNull(WORKFLOW_PATH)
{
  const problems = workflowProblems(WORKFLOW)
  report('구조', !problems.length, 'S4 워크플로가 증거 명령 하나를 엄격 모드로, 삼키지 않고 부른다 (D74)', problems.length ? '\n       ' + problems.join('\n       ') : '')
}

// --- 메타: 끄거나 비틀면 위 검사가 정말 우는가 ---
const original = readFileSync(SOURCE, 'utf8')
const withCopy = async (text, fn) => {
  const dir = mkdtempSync(join(tmpdir(), 'sillok-evidence-'))
  try {
    const copy = join(dir, 'evidence-lib.mjs')
    writeFileSync(copy, text, 'utf8')
    return await fn(await import(pathToFileURL(copy).href))
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
}
for (const m of META) {
  const after = m.disable(original)
  if (after === original) {
    report('메타', false, m.id, '  판정을 끄지 못했다 — 치환이 빗나갔다')
    continue
  }
  const ok = await withCopy(after, ({ judge: off }) => {
    const c = CASES.find((x) => x.id.startsWith(m.case + ' '))
    return off(c.results(), c.strict === true).every((r) => r.ok)
  })
  report('메타', ok, m.id, ok ? '' : '\n       판정을 껐는데도 내려간다 — 그 케이스는 다른 이유로 붉었다.')
}
// S1 의 반대 방향. 표식이나 `-rs` 를 뺀 STEPS 에서는 S1 이 울어야 한다.
for (const [id, a, b] of [
  ['M3 db 표식을 빼면 S1 이 운다', '    db: true,\n', ''],
  ['M4 -rs 를 빼면 S1 이 운다', "'pytest', '-q', '-rs'],", "'pytest', '-q'],"],
]) {
  const after = original.replace(a, b)
  if (after === original) {
    report('메타', false, id, '  주입이 아무것도 바꾸지 못했다')
    continue
  }
  report('메타', await withCopy(after, (copy) => stepsProblems(copy.STEPS).length > 0), id)
}
// S2 의 반대 방향. 실행을 감싸거나, 그 앞에서 빠져나가거나, 판별 재료를 들이면 S2 가 울어야 한다.
for (const [id, inject] of [
  ['M5 실행을 조건으로 감싸면 S2 가 운다', (t) => t.replace('const results = judge(STEPS.map(', 'if (isMain) {\n  const results = judge(STEPS.map(')],
  [
    'M6 실행 앞에서 빠져나가면 S2 가 운다 (재검토의 주입)',
    (t) => t.replace(
      'const results = judge(STEPS.map(',
      'if (process.argv[1] && import.meta.url !== pathToFileURL(resolve(process.argv[1])).href) process.exit(0)\nconst results = judge(STEPS.map('
    ),
  ],
  ['M7 import.meta.main 으로 가르면 S2 가 운다', (t) => t.replace('const results = judge(STEPS.map(', 'const results = !import.meta.main ? [] : judge(STEPS.map(')],
]) {
  const after = inject(RUNNER)
  report('메타', after !== RUNNER && !runsUnconditionally(after), id)
}
{
  // S3 의 반대 방향. 파이썬 쪽 사유의 글자를 바꾸면 S3 이 울어야 한다.
  const changed = DBCHECK.replace(`f"${DB_SKIP_REASON}: `, 'f"DB 에 붙을 수 없다: ')
  report('메타', changed !== DBCHECK && !reasonMatches(changed, DB_SKIP_REASON), 'M8 dbcheck 의 사유 글자를 바꾸면 S3 이 운다')
}
{
  // E1 의 반대 방향. 기본값이 환경 변수를 읽지 않으면 E1 이 울어야 한다.
  const after = original.replace(`strict = process.env[STRICT_ENV] === '1'`, 'strict = false')
  const ok = after !== original && !(await withCopy(after, (copy) => envDefault(copy.judge)))
  report('메타', ok, 'M10 엄격 모드의 기본값이 환경 변수를 읽지 않으면 E1 이 운다')
}
// S4 의 반대 방향. 워크플로를 하나씩 비틀면 S4 가 **그 이유로** 울어야 한다 — 셋째 칸은 문제 문장에 실려야 할 표식이다.
// 원본은 문제가 0 이라(S4) 생긴 문제는 주입 탓이지만, 표식까지 봐야 엉뚱한 검사가 대신 운 것을 가린다.
// `b` 가 붙은 것은 줄 머리가 아닌 꼴(따옴표 키·흐름 표기)이다. 마지막은 대조군이다 — 주석의 금지어는 문제가 아니다.
const W = WORKFLOW ?? ''
const RUN = `      - run: ${EVIDENCE_COMMAND}`
const RUNS_ON = '    runs-on:'
for (const [id, inject, mark] of [
  ['M11 run: 에 `|| true` 를 붙이면 S4 가 운다', (t) => t.replace(RUN, `${RUN} || true`), 'run:'],
  ['M12 run: 을 하나 더하면 S4 가 운다', (t) => t.replace(RUN, `${RUN}\n      - run: uv run pytest -q`), 'run:'],
  ['M12b 흐름 표기로 run: 을 더해도 S4 가 운다', (t) => t.replace(RUN, `${RUN}\n      - {name: x, run: uv run pytest -q}`), 'run:'],
  ['M13 엄격 모드를 끄면 S4 가 운다', (t) => t.replace(`${STRICT_ENV}: '1'`, `${STRICT_ENV}: '0'`), STRICT_ENV],
  ['M14 단계에서 엄격 모드를 덮어쓰면 S4 가 운다', (t) => t.replace(RUN, `${RUN}\n        env:\n          ${STRICT_ENV}: ''`), STRICT_ENV],
  ['M14b 흐름 표기로 덮어써도 S4 가 운다', (t) => t.replace(RUN, `${RUN}\n        env: {${STRICT_ENV}: '0'}`), STRICT_ENV],
  ['M15 continue-on-error 를 더하면 S4 가 운다', (t) => t.replace(RUNS_ON, `    continue-on-error: true\n${RUNS_ON}`), 'continue-on-error'],
  ['M16 if: 를 더하면 S4 가 운다', (t) => t.replace(RUNS_ON, `    if: github.event_name == 'push'\n${RUNS_ON}`), 'if:'],
  ['M16b 따옴표 키 \'if\': 도 S4 가 운다', (t) => t.replace(RUNS_ON, `    'if': false\n${RUNS_ON}`), 'if:'],
  ['M17 권한을 넓히면 S4 가 운다', (t) => t.replace('  contents: read', '  contents: write'), '권한'],
  ['M18 액션을 태그로 고정하면 S4 가 운다', (t) => t.replace(/@[0-9a-f]{40}/, '@v7'), 'SHA'],
  ['M18b 흐름 표기의 액션도 S4 가 본다', (t) => t.replace(RUN, `      - {uses: actions/cache@v4}\n${RUN}`), 'SHA'],
  ['M19 pull_request_target 으로 바꾸면 S4 가 운다', (t) => t.replace('  pull_request:', '  pull_request_target:'), '트리거'],
  ['M20 대조군 — 주석에 쓴 금지어는 문제가 아니다', (t) => t.replace(RUN, `      # continue-on-error 도 if: 도 쓰지 않는다\n${RUN}`), null],
]) {
  const after = inject(W)
  const problems = workflowProblems(after)
  const ok = WORKFLOW !== null && after !== W && (mark === null ? problems.length === 0 : problems.some((p) => p.includes(mark)))
  report('메타', ok, id, ok ? '' : after === W ? '  주입이 아무것도 바꾸지 못했다' : `  ${JSON.stringify(problems)}`)
}

console.log(
  failures === 0
    ? `\n판정 주입 ${tally.판정}종 + 구조 ${tally.구조}종 + 메타 ${tally.메타}종 전부 기대와 일치`
    : `\n불일치 ${failures}건`
)
process.exit(failures === 0 ? 0 : 1)

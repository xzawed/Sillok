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

import { execFileSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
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
    // 판정 셋은 모두 단계의 출력을 읽는다. 통과한 단계가 출력을 싣지 않으면 셋이 한꺼번에 조용해진다 (리뷰 4판 N-2).
    id: '12 통과한 단계가 출력을 싣지 않으면 FAIL',
    strict: true,
    results: () => [step(HARNESS, true, '고장 주입 3종 + 메타 1종 전부 기대와 일치', undefined)],
    expect: [false],
    mark: '출력을 싣지 않았다',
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
  {
    id: 'M24 출력 판정을 끄면 12 가 통과한다',
    disable: (s) => s.replace("if (r.ok && typeof r.out !== 'string') {", 'if (false) {'),
    case: '12',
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
// 실행 줄은 **그 꼴 그대로**다 — `judge` 에 둘째 인자를 넘기면 엄격 모드의 기본값(환경 변수)을 덮어써 CI 가 켠 것을 끌 수 있다 (8b 리뷰 N-2).
// 그 `judge` 는 lib 의 것이어야 한다 — 별칭으로 들이고 같은 이름의 항등 함수를 두면 엄격 모드·F113·Q26 이 한꺼번에 꺼진다 (리뷰 2판 N-2).
// 그래서 들이는 줄을 그 꼴로 두고, `judge` 라는 낱말은 그 줄과 실행 줄에 한 번씩, 모두 두 번만 나와야 한다.
// 들이는 줄을 주석 안에 두거나 블록 안에서 같은 이름을 다시 선언하면 낱말이 하나 더 나온다 — 둘 다 판정을 껐다 (리뷰 3판 N-1, 실측).
// 이 둘과 아래 S6 은 **실수**를 잡는 글자 검사다. 증거 장치를 일부러 비트는 PR 은 비튼 장치로 자기 증거를 낸다 — 그 잠금은 리뷰다 (D74).
const RUNNER = readFileSync(resolve(HERE, 'evidence.mjs'), 'utf8')
const RUN_LINE = /^const results = judge\(STEPS\.map\(\(step\) => \(\{ step, \.\.\.runStep\(step\) \}\)\)\)$/m
const LIB_IMPORT = /^import \{ STEPS, judge \} from '\.\/evidence-lib\.mjs'$/m
const runsUnconditionally = (src) => {
  const at = src.search(RUN_LINE)
  return (
    at >= 0 &&
    LIB_IMPORT.test(src) &&
    (src.match(/\bjudge\b/g) || []).length === 2 &&
    !/process\.argv|import\.meta\.main/.test(src) &&
    !/process\.exit/.test(src.slice(0, at))
  )
}
report('구조', runsUnconditionally(RUNNER), 'S2 evidence.mjs 가 단계를 조건 없이, lib 의 판정에 인자 하나로 돌린다')
// 같은 이유로 evidence.mjs 는 환경을 만지지 않는다 — 엄격 모드의 스위치는 워크플로가 준 환경 변수 하나다 (D74).
// 낱말로 본다 — 시뱅(`#!/usr/bin/env node`)을 뺀 본문에 `env`·`STRICT`·`SILLOK_` 이 없어야 한다.
// `from 'process'`·`process['env']` 처럼 철자만 바꾼 꼴이 `process.env` 만 보던 검사를 지나갔다 (리뷰 3판 N-1, 실측).
const leavesStrictAlone = (src) => !/\benv\b|STRICT|SILLOK_/.test(src.replace(/^#!.*\n/, ''))
report('구조', leavesStrictAlone(RUNNER), 'S6 evidence.mjs 가 환경(엄격 모드의 스위치)을 건드리지 않는다')
// Q26 판정은 pytest 가 찍는 사유의 **글자**에 기댄다. 그 사유는 파이썬(`tests/dbcheck.py`)이 만들고 판정은 여기 있다 —
// 한쪽만 바꾸면 판정이 붉어지지 않고 조용해진다. `scripts/` 는 test 컨테이너에 없어 파이썬 쪽에서는 잠글 수 없다.
const DBCHECK = readFileSync(resolve(HERE, '..', 'tests', 'dbcheck.py'), 'utf8')
const reasonMatches = (py, reason) => py.includes(`f"${reason}: `)
report('구조', reasonMatches(DBCHECK, DB_SKIP_REASON), 'S3 tests/dbcheck.py 의 skip 사유가 DB_SKIP_REASON 으로 시작한다')

// CI 는 이 증거를 **그대로** 불러야 한다 (D74). D56 이 CI 를 버린 이유는 목록이 두 벌로 갈라지는 것이었고,
// 워크플로가 명령 하나만 부르면 그 이유가 성립하지 않는다.
//
// **금지 목록으로 보지 않고 본문 전체를 맞춘다.** 처음에는 `run:` 하나·`continue-on-error`·`if:`·권한·SHA 를 하나씩 봤는데,
// 리뷰가 그 그물을 지나가는 꼴을 여럿 찾았다 — `shell: 'true {0}'`, 단계 env 의 `NODE_OPTIONS`, `needs:`, 증거를 형제 작업으로 옮기기,
// `working-directory`, 그리고 글자 매칭과 YAML 파서가 갈라지는 따옴표·이스케이프 키 (8b 리뷰 B-1, 전부 실측).
// YAML 이 뜻을 바꾸는 길은 셀 수 없다. 그래서 **주석·빈 줄·줄 끝 공백을 걷어 낸 본문이 아래 기대 본문과 글자 그대로 같아야 한다.**
// 걷어 내는 것은 줄의 `#`(앞이 줄 머리나 공백) 뒤뿐이다 — YAML 도 `#` 앞에 공백이 없으면 주석으로 보지 않는다(`false#x` 는 값이다).
// 기대 본문에는 따옴표 안의 `#` 가 없으므로, 뜻을 바꾸는 편집은 남는 글자를 바꾼다 — **줄을 `\n` 으로만 나눌 때의 이야기다.**
// YAML 1.1 파서는 `\r`·NEL(U+0085)·U+2028·U+2029 도 줄바꿈으로 본다. 주석 안에 NEL 하나를 넣고 그 뒤에 `shell:` 을 쓰면
// 이 검사는 주석으로 지우고 파서는 단계의 키로 읽었다 (리뷰 2판 B1, PyYAML·YamlDotNet 실측). 그래서 CRLF 를 고른 뒤
// 남은 제어 문자·그 줄바꿈·BOM 은 그 자체로 문제다 — 이 파일은 그런 글자를 쓸 일이 없다.
// 워크플로를 바꾸려면 이 기대 본문도 같은 PR 에서 바꾼다 — 리뷰가 보는 자리다.
// 엄격 모드의 이름은 lib 상수에서 끼운다 — lib 에서 이름을 바꾸고 워크플로를 두면 여기가 운다.
const WORKFLOWS_DIR = resolve(HERE, '..', '.github', 'workflows')
const EVIDENCE_COMMAND = 'node scripts/evidence.mjs'
const expectedWorkflow = (strictEnv) =>
  [
    'name: evidence',
    'on:',
    '  pull_request:',
    '  push:',
    '    branches: [main]',
    '  workflow_dispatch:',
    'concurrency:',
    '  group: ${{ github.workflow }}-${{ github.event.pull_request.number || github.sha }}',
    "  cancel-in-progress: ${{ github.event_name == 'pull_request' }}",
    'permissions:',
    '  contents: read',
    'jobs:',
    '  evidence:',
    '    runs-on: ubuntu-24.04',
    '    timeout-minutes: 45',
    '    env:',
    `      ${strictEnv}: '1'`,
    '    steps:',
    '      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1',
    '        with:',
    '          persist-credentials: false',
    '      - uses: actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce',
    '        with:',
    "          node-version: '22'",
    '      - uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951',
    `      - run: ${EVIDENCE_COMMAND}`,
  ].join('\n')
const bare = (text) =>
  text
    .replace(/\r\n/g, '\n')
    .split('\n')
    .map((l) => l.replace(/(^|[ \t])#.*$/, '$1').replace(/[ \t]+$/, ''))
    .filter((l) => l !== '')
    .join('\n')
const HIDDEN_BREAK = /[\u0000-\u0008\u000B-\u001F\u007F-\u009F\u2028\u2029\uFEFF]/
function workflowProblems(text, expected = expectedWorkflow(STRICT_ENV)) {
  if (text === null) return ['워크플로가 없다']
  const hidden = text.replace(/\r\n/g, '\n').match(HIDDEN_BREAK)
  if (hidden) return [`보이지 않는 줄바꿈·제어 문자 U+${hidden[0].codePointAt(0).toString(16).toUpperCase().padStart(4, '0')} 가 있다 — 파서는 줄을 다르게 나눌 수 있다`]
  const got = bare(text).split('\n')
  const want = expected.split('\n')
  for (let i = 0; i < Math.max(got.length, want.length); i++) {
    if (got[i] !== want[i]) return [`${i + 1}째 줄이 기대 본문과 다르다 — 기대 ${JSON.stringify(want[i] ?? '(끝)')} · 실제 ${JSON.stringify(got[i] ?? '(끝)')}`]
  }
  return []
}
// 워크플로는 이 파일과 `native.yml` 둘이다 (D91 — D74 ① 의 `하나` 를 개정). 다른 파일에 같은 이름(`evidence`)의 작업이 생기면
// 필수 검사가 어느 쪽 결과를 볼지 이 검사가 장담할 수 없다 — 그래서 목록을 닫고, `native.yml` 에 그 이름이 없는지 S9 가 본다.
const workflowFiles = (dir = WORKFLOWS_DIR) => {
  try {
    return readdirSync(dir).sort()
  } catch {
    return []
  }
}
const WORKFLOW_FILES = ['evidence.yml', 'native.yml']
const filesProblems = (files) => (JSON.stringify(files) === JSON.stringify(WORKFLOW_FILES) ? [] : [`워크플로 파일이 ${WORKFLOW_FILES.join(' · ')} 둘이 아니다 — ${JSON.stringify(files)}`])
// `native` 는 다른 일을 한다 (D91 ②). YAML 의 키 꼴(들여쓰기 · 흐름식 · 따옴표 · `name:`)을 하나씩 막지 않는다 — S4 가 배운 것이다.
// 주석이 아닌 줄에는 `evidence` 라는 낱말이 아예 없어야 하고, 파서가 줄을 달리 나눌 수 있는 글자(`\r` · NEL · U+2028 ·
// U+2029 · 제어 문자)는 주석 안에도 없어야 한다 — 주석 안 NEL 뒤에 키를 숨기면 글자로는 주석이고 YAML 에게는 키다 (D74).
// 식이 든 줄은 줄 전체(앞뒤 공백을 걷은 것)로만 허용한다 — 식 단위로 허용하면 허용된 식 앞뒤에 글자를 붙여
// 이름을 만들 수 있었다(`name: e${{ matrix.os }}`, PR #165 4판 리뷰). native.yml 에 식 줄을 더하거나 바꾸면 이 목록도 같이 고친다 —
// 목록 밖의 줄은 S9 가 붉게 알린다.
const NATIVE_EXPRESSION_LINES = [
  'group: ${{ github.workflow }}-${{ github.event.pull_request.number || github.sha }}',
  "cancel-in-progress: ${{ github.event_name == 'pull_request' }}",
  'runs-on: ${{ matrix.os }}',
  'DATABASE_URL: ${{ steps.postgres.outputs.connection-uri }}',
]
const nativeProblems = (text) => {
  if (text === null) return ['native.yml 을 읽지 못했다 (UTF-8 이 아니거나 없다)']
  const out = []
  const odd = text.match(/[\r\u0085\u2028\u2029\u0000-\u0008\u000b-\u001f\u007f]/)
  if (odd) out.push(`native.yml 에 줄을 달리 나눌 수 있는 글자 U+${odd[0].codePointAt(0).toString(16).toUpperCase().padStart(4, '0')} 가 있다 (D74)`)
  const lines = text.split('\n').filter((line) => !/^\s*#/.test(line))
  const hit = lines.find((line) => /evidence/i.test(line))
  if (hit !== undefined) out.push(`native.yml 의 주석 아닌 줄에 \`evidence\` 가 있다 — 필수 검사가 어느 결과를 볼지 흐려진다 (D91 ②): ${JSON.stringify(hit.trim())}`)
  // 낱말을 글자 그대로 쓰지 않고 만드는 꼴 (PR #165 2판 · 3판 리뷰) — 겹따옴표 이스케이프(`\u0065`), 겹따옴표 줄 이음(`evi\⏎dence`),
  // 식(`${{ format(…) }}` — 다음 줄 · 접기 블록 · 흐름식 · 별칭 어디에 두든). 이스케이프 · 줄 이음 철자는 YAML 의 것이든 `run:`
  // 블록 안 셸의 것이든 통째로 막는다 — 지금의 native.yml 에 필요 없고, 줄 단위로는 둘을 가르지 못한다.
  const escape = lines.find((line) => /\\[uUxN]/.test(line) || /\\\s*$/.test(line))
  if (escape !== undefined) out.push(`native.yml 의 주석 아닌 줄에 \\u · \\U · \\x · \\N 이나 줄 끝 \\ 가 있다 — YAML 이 그것으로 낱말을 만들 수 있다. 셸 코드라도 다른 철자로 쓴다 (D91 ②): ${JSON.stringify(escape.trim())}`)
  // 식이 든 줄은 위 목록의 줄이어야 한다 — 자리를 가리지 않고. 줄을 넘는 식(`${{` 만 있는 줄)도 목록 밖이다.
  const expr = lines.find((line) => line.includes('${{') && !NATIVE_EXPRESSION_LINES.includes(line.trim()))
  if (expr !== undefined) out.push(`native.yml 에 허용 목록 밖의 식 줄이 있다 — 식으로 이름을 만들 수 있다 (D91 ②): ${JSON.stringify(expr.trim())}`)
  return out
}
// 바이트는 UTF-8 로 엄격히 읽는다. 깨진 바이트를 U+FFFD 로 바꿔 읽으면 그것이 주석 안에서 걷혀 또 하나의 틈이 된다 (리뷰 3판).
// BOM 도 지우지 않고 남긴다 — 숨은 글자 검사가 짚는다.
const strictUtf8 = (buf) => {
  try {
    return new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(buf)
  } catch {
    return null
  }
}
const sourceProblems = (buf) => {
  if (buf === null) return ['워크플로가 없다']
  const text = strictUtf8(buf)
  return text === null ? ['UTF-8 이 아니다 — 파서와 이 검사가 바이트를 다르게 읽을 수 있다'] : workflowProblems(text)
}
const readBytesOrNull = (p) => {
  try {
    return readFileSync(p)
  } catch {
    return null
  }
}
const WORKFLOW_BYTES = readBytesOrNull(join(WORKFLOWS_DIR, 'evidence.yml'))
const WORKFLOW = WORKFLOW_BYTES && strictUtf8(WORKFLOW_BYTES)
{
  const problems = sourceProblems(WORKFLOW_BYTES)
  report('구조', !problems.length, 'S4 워크플로가 기대 본문과 글자 그대로 같다 — 증거 명령 하나, 엄격 모드 (D74)', problems.length ? '\n       ' + problems.join('\n       ') : '')
  const files = filesProblems(workflowFiles())
  report('구조', !files.length, 'S5 워크플로 파일은 evidence.yml · native.yml 둘이다 (D91)', files.length ? '  ' + files.join(', ') : '')
  const native = readBytesOrNull(join(WORKFLOWS_DIR, 'native.yml'))
  const nat = nativeProblems(native && strictUtf8(native))
  report('구조', !nat.length, 'S9 native.yml 에 `evidence` 작업이 없다 (D91 ②)', nat.length ? '  ' + nat.join(', ') : '')
}
// S4 는 작업 트리를 읽고 GitHub 는 커밋된 blob 을 읽는다. 체크아웃은 `.gitattributes` 로 그 둘을 가를 수 있다 —
// `working-tree-encoding` 은 blob 의 `Ã`+NEL 을 `Å` 한 글자로 바꿨고(리뷰 3판), `ident` 는 `$Id:…$` 안의 NEL 을 지웠고,
// `.gitattributes` 자신의 체크아웃을 바꿔 그 속성을 감출 수도 있었다(4판). 모두 S4 는 초록, YAML 파서는 숨긴 키를 읽었다(실측).
// 속성을 하나씩 막지 않고 **index 의 blob 에 S4 를 똑같이 돌린다** — 체크아웃이 무엇을 하든 GitHub 가 읽는 바이트다.
// 워크플로를 고치고 스테이지하지 않았으면 여기가 붉다 — `git add` 뒤에 돌린다. git 이 없으면 볼 수 없어 붉다 (PR 은 git 으로 낸다).
const ROOT_DIR = resolve(HERE, '..')
const indexBlob = (dir) => {
  try {
    return execFileSync('git', ['cat-file', 'blob', ':.github/workflows/evidence.yml'], { cwd: dir, stdio: ['ignore', 'pipe', 'ignore'] })
  } catch {
    return null
  }
}
const blobProblems = (dir) => {
  const buf = indexBlob(dir)
  return buf === null ? ['index 에서 워크플로 blob 을 읽지 못했다 — git 저장소에서, 워크플로를 스테이지한 뒤 돌린다'] : sourceProblems(buf)
}
{
  const problems = blobProblems(ROOT_DIR)
  report('구조', !problems.length, 'S7 index 의 워크플로 blob 도 기대 본문과 같다 — GitHub 가 읽는 바이트 (D74)', problems.length ? '\n       ' + problems.join('\n       ') : '')
}
{
  // S9 를 index 의 blob 에도 돌린다 — GitHub 가 읽는 바이트다 (S7 과 같은 까닭).
  let buf = null
  try {
    buf = execFileSync('git', ['cat-file', 'blob', ':.github/workflows/native.yml'], { cwd: ROOT_DIR, stdio: ['ignore', 'pipe', 'ignore'] })
  } catch {}
  const nat = nativeProblems(buf && strictUtf8(buf))
  report('구조', !nat.length, 'S10 index 의 native.yml blob 에도 `evidence` 작업이 없다 (D91 ②)', nat.length ? '  ' + nat.join(', ') : '')
}
// S5 와 같은 것을 index 에서 본다. 작업 트리의 목록만 보면 대소문자만 다른 `EVIDENCE.yml` 이 Windows 체크아웃에서
// 한 파일로 겹쳐 지나갔다 (리뷰 5판 N-2, 실측). GitHub 는 커밋된 파일을 다 읽는다.
const WORKFLOWS_PREFIX = '.github/workflows/'
const indexFiles = (dir) => {
  try {
    const out = execFileSync('git', ['ls-files', '-z', '--', WORKFLOWS_PREFIX], { cwd: dir, stdio: ['ignore', 'pipe', 'ignore'] })
    return out.toString('utf8').split('\0').filter(Boolean).map((f) => f.slice(WORKFLOWS_PREFIX.length)).sort()
  } catch {
    return []
  }
}
{
  const files = filesProblems(indexFiles(ROOT_DIR))
  report('구조', !files.length, 'S8 index 의 워크플로 파일도 evidence.yml · native.yml 둘이다 (D91)', files.length ? '  ' + files.join(', ') : '')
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
// S2·S6 의 반대 방향. 판정에 둘째 인자를 넘기거나 환경을 만지면 CI 가 켠 엄격 모드를 끌 수 있다 (8b 리뷰 N-2 의 주입).
for (const [id, inject, check] of [
  ['M11 판정에 둘째 인자를 넘기면 S2 가 운다 (리뷰의 주입)', (t) => t.replace('...runStep(step) })))', '...runStep(step) })), false)'), runsUnconditionally],
  [
    'M12 evidence.mjs 가 엄격 모드의 환경을 끄면 S6 이 운다',
    (t) => t.replace('const results = judge(', "process.env.SILLOK_EVIDENCE_STRICT = '0'\nconst results = judge("),
    leavesStrictAlone,
  ],
  [
    'M12b node:process 의 env 로 꺼도 S6 이 운다 (리뷰 2판 V1)',
    (t) => t.replace("import { STEPS, judge }", "import { env } from 'node:process'\nimport { STEPS, judge }").replace('const results = judge(', "env.SILLOK_EVIDENCE_STRICT = '0'\nconst results = judge("),
    leavesStrictAlone,
  ],
  [
    'M12c lib 의 판정을 별칭으로 들이고 항등 함수로 가리면 S2 가 운다 (리뷰 2판 V2)',
    (t) => t.replace("import { STEPS, judge } from './evidence-lib.mjs'", "import { STEPS, judge as libJudge } from './evidence-lib.mjs'\nconst judge = (r) => r"),
    runsUnconditionally,
  ],
  [
    'M12d 들이는 줄을 주석 안에 두고 별칭으로 가려도 S2 가 운다 (리뷰 3판 W3)',
    (t) => t.replace("import { STEPS, judge } from './evidence-lib.mjs'", "/*\nimport { STEPS, judge } from './evidence-lib.mjs'\n*/\nimport { STEPS, judge as libJudge } from './evidence-lib.mjs'\nconst judge = (r) => r"),
    runsUnconditionally,
  ],
  [
    'M12e 블록 안에서 judge 를 다시 선언해도 S2 가 운다 (리뷰 3판 W4)',
    (t) => t.replace('const results = judge(', '{\nconst judge = (r) => r\nconst results = judge(') + '}\n',
    runsUnconditionally,
  ],
  [
    'M12i judge 를 다른 모듈에서 들이면 S2 가 운다 (리뷰 4판 W5)',
    (t) => t.replace("import { STEPS, judge } from './evidence-lib.mjs'", "import { STEPS } from './evidence-lib.mjs'\nimport { judge } from './lax.mjs'"),
    runsUnconditionally,
  ],
  // S6 의 세 낱말을 하나씩만 쓰는 꼴 — 낱말 하나를 규칙에서 빼면 그 꼴이 지나간다.
  [
    "M12f `from 'process'` 의 env 로 꺼도 S6 이 운다 (리뷰 3판 W1 — 낱말 env 만 쓴다)",
    (t) => t.replace('const results = judge(', "Object.assign((await import('process')).env, { [STEPS.at(-1).name.slice(0, 0) + 'SILLOK' + '_EVIDENCE_' + 'STR' + 'ICT']: '0' })\nconst results = judge("),
    leavesStrictAlone,
  ],
  [
    'M12g lib 의 STRICT_ENV 를 들여 꺼도 S6 이 운다 (낱말 STRICT 만 쓴다)',
    (t) => t.replace('const results = judge(', "globalThis['proc' + 'ess']['e' + 'nv'][(await import('./evidence-lib.mjs')).STRICT_ENV] = '0'\nconst results = judge("),
    leavesStrictAlone,
  ],
  [
    'M12h 변수 이름을 글자로 써서 꺼도 S6 이 운다 (낱말 SILLOK_ 만 쓴다)',
    (t) => t.replace('const results = judge(', "globalThis['proc' + 'ess']['e' + 'nv']['SILLOK_EVIDENCE_' + 'STR' + 'ICT'] = '0'\nconst results = judge("),
    leavesStrictAlone,
  ],
]) {
  const after = inject(RUNNER)
  report('메타', after !== RUNNER && !check(after), id)
}
// S4·S5 의 반대 방향. 리뷰가 금지 목록을 지나간 꼴들을 그대로 넣는다 — 이제는 전부 울어야 한다.
// 대조군 둘: 주석만 바꾼 것과 CRLF 로 체크아웃된 것은 문제가 아니다.
const W = WORKFLOW ?? ''
const RUN = `      - run: ${EVIDENCE_COMMAND}`
for (const [id, inject, expectProblems] of [
  ['M13 단계의 shell 을 바꾸면 S4 가 운다 (리뷰 B-1 의 B1)', (t) => t.replace(RUN, `${RUN}\n        shell: 'true {0}'`), true],
  ['M14 단계 env 에 NODE_OPTIONS 를 넣으면 S4 가 운다 (B2)', (t) => t.replace(RUN, `${RUN}\n        env:\n          NODE_OPTIONS: '--import=data:text/javascript,process.exit(0)'`), true],
  ['M15 증거를 형제 작업으로 옮기면 S4 가 운다 (B4)', (t) => t.replace(`\n${RUN}`, '') + `  real:\n    runs-on: ubuntu-24.04\n    steps:\n${RUN}\n`, true],
  ['M16 흐름 표기의 따옴표 안 ` #` 뒤에 숨긴 if 도 S4 가 운다 (B6)', (t) => t.replace(RUN, `      - {name: " #", if: false}\n${RUN}`), true],
  ['M17 엄격 모드 값을 바꾸면 S4 가 운다', (t) => t.replace(`${STRICT_ENV}: '1'`, `${STRICT_ENV}: '0'`), true],
  // 파서가 줄바꿈으로 보는 네 글자 하나하나 — 하나만 잠그면 나머지를 범위에서 빼도 초록이었다 (리뷰 3판 N-2).
  // 셋째 칸은 문제 문장에 실려야 할 표식이다. CR·U+2028·U+2029 는 JS 의 `.` 가 넘지 못해 주석 걷기에서도 남아 줄이 어긋나는데,
  // 그 우연에 기대지 않고 **숨은 줄바꿈 검사가 그 글자를 짚는지** 본다.
  ...[
    ['CR', '\r', 'U+000D'],
    ['NEL', '\u0085', 'U+0085'],
    ['U+2028', '\u2028', 'U+2028'],
    ['U+2029', '\u2029', 'U+2029'],
  ].map(([name, c, mark]) => [`M17b 주석 안의 ${name} 뒤에 숨긴 shell 도 S4 가 운다 (리뷰 2판 B1)`, (t) => t.replace(RUN, `${RUN} #${c}        shell: 'true {0}'`), mark]),
  ['M17c 공백 없는 # 는 주석이 아니다 — 값에 붙이면 S4 가 운다 (리뷰 2판 N1)', (t) => t.replace('persist-credentials: false', 'persist-credentials: false#x'), true],
  ['M18 대조군 — 주석만 바꾸면 문제가 아니다', (t) => t.replace(RUN, `      # 주석은 걷어 내고 본다 — continue-on-error 도 if: 도 쓰지 않는다\n${RUN}`).replace(' # v7.0.1', ' # v7.0.1 (고정)'), false],
  ['M19 대조군 — CRLF 로 체크아웃돼도 문제가 아니다', (t) => t.replace(/\n/g, '\r\n'), false],
]) {
  const after = inject(W)
  const problems = workflowProblems(after)
  const expected =
    typeof expectProblems === 'string' ? problems.some((p) => p.includes(expectProblems)) : expectProblems ? problems.length > 0 : problems.length === 0
  const ok = WORKFLOW !== null && after !== W && expected
  report('메타', ok, id, ok ? '' : after === W ? '  주입이 아무것도 바꾸지 못했다' : `  ${JSON.stringify(problems)}`)
}
// lib 에서 엄격 모드의 이름을 바꾸고 워크플로를 두면 CI 는 켰다고 적고 끈 채로 돈다. 기대 본문이 그 상수에서 오므로 S4 가 운다.
report('메타', WORKFLOW !== null && workflowProblems(W, expectedWorkflow('SILLOK_RENAMED_STRICT')).length > 0, 'M20 lib 의 엄격 모드 이름이 바뀌면 S4 가 운다')
{
  // S7 의 반대 방향. 리뷰의 꼴을 임시 저장소에 만든다 — blob 에는 숨긴 키를, 작업 트리에는 깨끗한 본문을 둔다.
  // 숨은 줄바꿈(NEL)과, UTF-8 이 아닌 바이트(Latin-1 의 0x85) 둘 다 S7 이 그 이유로 울어야 한다. 대조군은 깨끗한 blob 이다.
  const dir = mkdtempSync(join(tmpdir(), 'sillok-blob-'))
  const id = 'M22 작업 트리는 깨끗하고 blob 에만 숨긴 키가 있으면 S7 이 운다 (리뷰 3·4판)'
  try {
    const file = join(dir, '.github', 'workflows', 'evidence.yml')
    mkdirSync(dirname(file), { recursive: true })
    // 쓰는 사람의 git 설정이 임시 저장소를 흔들지 않게 한다 — autocrlf 와 safecrlf 를 함께 켠 설정에서 `git add` 가 실패했다 (리뷰 5판 N-1).
    const git = (...args) => execFileSync('git', ['-c', 'core.autocrlf=false', '-c', 'core.safecrlf=false', ...args], { cwd: dir, stdio: 'ignore' })
    const stage = (bytes) => {
      writeFileSync(file, bytes)
      git('add', '-A')
      writeFileSync(file, W)
    }
    git('init', '-q')
    stage(W)
    const clean = blobProblems(dir).length === 0
    stage(W.replace(RUN, `${RUN} #\u0085        shell: 'true {0}'`))
    const hidden = blobProblems(dir).some((p) => p.includes('U+0085'))
    const raw = Buffer.from(W.replace(RUN, `${RUN} #~        shell: 'true {0}'`))
    raw[raw.indexOf('~')] = 0x85
    stage(raw)
    const latin = blobProblems(dir).some((p) => p.includes('UTF-8'))
    const ok = WORKFLOW !== null && !W.includes('~') && clean && hidden && latin
    report('메타', ok, id, ok ? '' : `  깨끗함 ${clean} · NEL ${hidden} · Latin-1 ${latin}`)
    // S8 의 반대 방향. 대소문자만 다른 쌍둥이를 index 에만 넣는다 — 대소문자를 가리지 않는 파일 시스템에서도 만들 수 있게.
    writeFileSync(join(dirname(file), 'native.yml'), 'name: native\n')
    git('add', '-A')
    const one = filesProblems(indexFiles(dir)).length === 0
    const blob = execFileSync('git', ['hash-object', '-w', '--stdin'], { cwd: dir, input: W, stdio: ['pipe', 'pipe', 'ignore'] }).toString().trim()
    git('update-index', '--add', '--cacheinfo', `100644,${blob},${WORKFLOWS_PREFIX}EVIDENCE.yml`)
    const twin = filesProblems(indexFiles(dir)).length > 0
    report('메타', one && twin, 'M25 index 에 대소문자만 다른 워크플로가 있으면 S8 이 운다 (리뷰 5판)', one && twin ? '' : `  하나 ${one} · 쌍둥이 ${twin}`)
  } catch (e) {
    report('메타', false, id, `  ${e.message}`)
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
}
{
  // S4 도 같은 엄격한 읽기를 쓴다 — 작업 트리의 바이트가 UTF-8 이 아니면 U+FFFD 로 바꿔 지나가지 않는다.
  const raw = Buffer.from(W.replace(RUN, `${RUN} #~        shell: 'true {0}'`))
  raw[raw.indexOf('~')] = 0x85
  report('메타', WORKFLOW !== null && sourceProblems(raw).some((p) => p.includes('UTF-8')), 'M23 작업 트리의 바이트가 UTF-8 이 아니면 S4 가 운다')
}
{
  // S5 의 반대 방향. 실제 디렉터리를 읽어서 본다 — 목록을 고정해 돌려주게 비틀면 여기가 운다 (리뷰 2판 N7).
  const dir = mkdtempSync(join(tmpdir(), 'sillok-workflows-'))
  try {
    writeFileSync(join(dir, 'evidence.yml'), W)
    const alone = filesProblems(workflowFiles(dir)).length > 0
    writeFileSync(join(dir, 'native.yml'), 'name: native\n')
    const one = filesProblems(workflowFiles(dir)).length === 0
    writeFileSync(join(dir, 'other.yaml'), W)
    const two = filesProblems(workflowFiles(dir)).length > 0
    const none = filesProblems(workflowFiles(join(dir, 'missing'))).length > 0
    const ok = alone && one && two && none
    report('메타', ok, 'M21 워크플로가 하나 더 있거나 모자라거나 없으면 S5 가 운다 (D91)', ok ? '' : `  evidence 만 ${alone} · 둘 ${one} · 셋 ${two} · 없음 ${none}`)
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
}

{
  // S9 의 반대 방향. 작업 이름 `evidence` 를 맨 철자 · 따옴표 철자로 넣으면 운다. 다른 들여쓰기의 같은 낱말은 작업 이름이 아니다.
  // 리뷰(PR #165 1판)가 옛 정규식을 지나간 꼴 넷 — 네 칸 들여쓰기 · 흐름식 · 주석 안 NEL 뒤 키 · `name: evidence`.
  // 2판이 새 규칙을 지나간 꼴 셋 — 겹따옴표 이스케이프 · 겹따옴표 줄 이음 · 이름 자리의 식.
  // 3판이 같은 줄 규칙을 지나간 꼴 넷 — 식을 다음 줄 · 접기 블록 · 흐름식 · 별칭에 둔다.
  // 4판이 식 단위 허용을 지나간 꼴 둘 — 허용된 식 앞에 글자를 붙인다.
  const cry = (t) => nativeProblems(t).length > 0
  const cases = {
    맨: cry('jobs:\n  evidence:\n    runs-on: x\n'),
    홑: cry("jobs:\n  'evidence':\n    runs-on: x\n"),
    넷칸: cry('jobs:\n    evidence:\n      runs-on: x\n'),
    흐름: cry('jobs: {native: {}, evidence: {runs-on: x}}\n'),
    NEL: cry('jobs:\n  native: {}\n# x\u0085  evidence: {runs-on: x}\n'),
    이름: cry('jobs:\n  native:\n    name: Evidence\n'),
    이스케이프: cry('jobs:\n  "\\u0065vidence":\n    runs-on: x\n'),
    줄이음: cry('jobs:\n  native:\n    name: "evi\\\n      dence"\n'),
    식이름: cry("jobs:\n  native:\n    name: ${{ format('{0}vidence', 'e') }}\n"),
    식다음줄: cry("jobs:\n  native:\n    name:\n      ${{ format('{0}vidence', 'e') }}\n"),
    식접기: cry("jobs:\n  native:\n    name: >-\n      ${{ format('{0}vidence', 'e') }}\n"),
    식흐름: cry("jobs:\n  native: {name: \"${{ format('{0}vidence', 'e') }}\", runs-on: x}\n"),
    식별칭: cry("env:\n  N: &n \"${{ format('{0}vidence', 'e') }}\"\njobs:\n  native:\n    name: *n\n"),
    식여러줄: cry("jobs:\n  native:\n    name: ${{\n      matrix.os }}\n"),
    붙인식: cry("jobs:\n  native:\n    strategy:\n      matrix:\n        os: [vidence]\n    name: e${{ matrix.os }}\n"),
    붙인식둘: cry('jobs:\n  native:\n    name: evi${{ github.workflow }}\n'),
    허용식: !cry('jobs:\n  native:\n    runs-on: ${{ matrix.os }}\n'),
    읽기: cry(null),
    대조: !cry('# evidence.yml 과 다른 일을 한다\njobs:\n  native:\n    runs-on: x\n'),
  }
  const ok = Object.values(cases).every(Boolean)
  report('메타', ok, 'M26 native.yml 에 리뷰가 찾은 꼴로 `evidence` 작업을 넣으면 S9 가 운다 (D91 ②)', ok ? '' : '  ' + Object.entries(cases).map(([k, v]) => `${k} ${v}`).join(' · '))
}

console.log(
  failures === 0
    ? `\n판정 주입 ${tally.판정}종 + 구조 ${tally.구조}종 + 메타 ${tally.메타}종 전부 기대와 일치`
    : `\n불일치 ${failures}건`
)
process.exit(failures === 0 ? 0 : 1)

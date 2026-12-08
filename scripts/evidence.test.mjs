#!/usr/bin/env node
// evidence.mjs 의 판정(`judge`)이 실제로 무는지 확인한다.
//
// 왜 있나: 그 판정은 둘이다 — DB 검사가 skip 사유를 남겼는데 PASS 로 적히는 것(Q26)과, 단계가 SKIP 줄을 찍고도
// 요약이 그것을 지우는 것(감사 F113). 둘 다 **조용해지는** 실패라 통과 출력으로는 살아 있는지 알 수 없다.
// 2026-12-08 까지 어느 쪽에도 커밋된 주입이 없었다. 판정은 `evidence-lib.mjs` 에 있고 여기서 때린다.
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
const { judge, DB_SKIP_REASON } = lib

const HARNESS = '게이트 자체 (고장 주입)'
const step = (name, ok, line, out, extra = {}) => ({ step: { name, ...extra }, ok, line, out })
const dbStep = (name, ok, line, out) => step(name, ok, line, out, { db: true })

// 기대: 판정 뒤 `ok` 와, 내려갔다면 `line` 에 실려야 할 표식.
const CASES = [
  {
    id: '00 대조군 — 깨끗한 결과는 그대로 PASS',
    results: () => [
      step(HARNESS, true, '고장 주입 3종 + 메타 1종 전부 기대와 일치', 'OK   00\n\n고장 주입 3종 + 메타 1종 전부 기대와 일치\n'),
      dbStep('DB 포함 테스트 (D22)', true, '9 passed', '.........\n9 passed\n'),
    ],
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
    results: () => [
      step(
        HARNESS, true,
        '고장 주입 3종 중 2종 + 메타 1종 기대와 일치 — SKIP 1종 (51): 이 머신에서 주입할 수 없어 돌지 않았다',
        'SKIP 51 링크\n\n고장 주입 3종 중 2종 + 메타 1종 기대와 일치 — SKIP 1종 (51): 이 머신에서 주입할 수 없어 돌지 않았다\n'
      ),
    ],
    expect: [true],
  },
  {
    // pytest `-rs` 의 사유 줄은 `SKIPPED [n] …` 이다. 그것까지 SKIP 줄로 보면 DB 단계가 늘 붉다.
    id: '03 pytest 의 SKIPPED 줄은 SKIP 줄이 아니다',
    results: () => [dbStep('DB 포함 테스트 (D22)', true, '9 passed, 1 skipped', 'SKIPPED [1] tests/x.py:3: 이 DB 의 기본 정렬이 C\n9 passed, 1 skipped\n')],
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
]

// 판정을 하나씩 끈 사본. 치환이 빗나가면 사본이 원본과 같아 메타가 공허해진다 — 그 자체를 실패로 본다.
const META = [
  {
    id: 'M1 F113 판정을 끄면 01 이 통과한다',
    disable: (s) => s.replace("/^[ \\t]*SKIP\\b/m.test(r.out || '')", 'false'),
    case: '01',
  },
  {
    id: 'M2 Q26 판정을 끄면 06 이 통과한다',
    disable: (s) => s.replace('.includes(DB_SKIP_REASON)) {', ".includes('\\u0000꺼짐')) {"),
    case: '06',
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
const check = (judgeFn, c) => {
  const results = judgeFn(c.results())
  const got = results.map((r) => r.ok)
  let ok = JSON.stringify(got) === JSON.stringify(c.expect)
  if (ok && c.mark) ok = results.some((r) => !r.ok && r.line.includes(c.mark))
  return { ok, got }
}

for (const c of CASES) {
  const { ok, got } = check(judge, c)
  if (!ok) failures++
  console.log(`${ok ? 'OK  ' : 'BAD '} ${c.id}  기대=${JSON.stringify(c.expect)} 실제=${JSON.stringify(got)}`)
}
{
  const problems = stepsProblems(lib.STEPS)
  if (problems.length) failures++
  console.log(`${problems.length ? 'BAD ' : 'OK  '} S1 STEPS 의 db 단계가 하나이고 -rs 를 준다${problems.length ? '  ' + problems.join(', ') : ''}`)
}
// evidence.mjs 는 **조건 없이** 단계를 돌린다. "직접 실행일 때만" 으로 감싸면 그 판별이 틀리는 경로(디렉터리 정션)에서
// 아무것도 돌리지 않고 종료 코드 0 으로 끝났다 (2026-12-08 리뷰 실측). 줄 머리의 그 문장이 감싸이지 않았는지 본다.
// Q26 판정은 pytest 가 찍는 사유의 **글자**에 기댄다. 그 사유는 파이썬(`tests/dbcheck.py`)이 만들고 판정은 여기 있다 —
// 한쪽만 바꾸면 판정이 붉어지지 않고 조용해진다. `scripts/` 는 test 컨테이너에 없어 파이썬 쪽에서는 잠글 수 없다.
const DBCHECK = readFileSync(resolve(HERE, '..', 'tests', 'dbcheck.py'), 'utf8')
const reasonMatches = (py, reason) => py.includes(`f"${reason}: `)
{
  const ok = reasonMatches(DBCHECK, DB_SKIP_REASON)
  if (!ok) failures++
  console.log(`${ok ? 'OK  ' : 'BAD '} S3 tests/dbcheck.py 의 skip 사유가 DB_SKIP_REASON 으로 시작한다`)
}
const RUNNER = readFileSync(resolve(HERE, 'evidence.mjs'), 'utf8')
const runsUnconditionally = (src) => /^const results = judge\(STEPS\.map\(/m.test(src)
{
  const ok = runsUnconditionally(RUNNER)
  if (!ok) failures++
  console.log(`${ok ? 'OK  ' : 'BAD '} S2 evidence.mjs 가 단계를 조건 없이 돌린다`)
}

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
    failures++
    console.log(`BAD  ${m.id}  판정을 끄지 못했다 — 치환이 빗나갔다`)
    continue
  }
  const ok = await withCopy(after, ({ judge: off }) => {
    const c = CASES.find((x) => x.id.startsWith(m.case + ' '))
    return off(c.results()).every((r) => r.ok)
  })
  if (!ok) failures++
  console.log(`${ok ? 'OK  ' : 'BAD '} ${m.id}`)
  if (!ok) console.log('       판정을 껐는데도 내려간다 — 그 케이스는 다른 이유로 붉었다.')
}
// S1 의 반대 방향. 표식이나 `-rs` 를 뺀 STEPS 에서는 S1 이 울어야 한다.
for (const [id, a, b] of [
  ['M3 db 표식을 빼면 S1 이 운다', '    db: true,\n', ''],
  ['M4 -rs 를 빼면 S1 이 운다', "'pytest', '-q', '-rs'],", "'pytest', '-q'],"],
]) {
  const after = original.replace(a, b)
  if (after === original) {
    failures++
    console.log(`BAD  ${id}  주입이 아무것도 바꾸지 못했다`)
    continue
  }
  const bites = await withCopy(after, (copy) => stepsProblems(copy.STEPS).length > 0)
  if (!bites) failures++
  console.log(`${bites ? 'OK  ' : 'BAD '} ${id}`)
}
{
  // S2 의 반대 방향. 실행을 함수 안으로 넣어 조건을 걸면 S2 가 울어야 한다.
  const wrapped = RUNNER.replace('const results = judge(STEPS.map(', 'if (isMain) {\n  const results = judge(STEPS.map(')
  const bites = wrapped !== RUNNER && !runsUnconditionally(wrapped)
  if (!bites) failures++
  console.log(`${bites ? 'OK  ' : 'BAD '} M5 실행을 조건으로 감싸면 S2 가 운다`)
}
{
  // S3 의 반대 방향. 파이썬 쪽 사유의 글자를 바꾸면 S3 이 울어야 한다.
  const changed = DBCHECK.replace(`f"${DB_SKIP_REASON}: `, 'f"DB 에 붙을 수 없다: ')
  const bites = changed !== DBCHECK && !reasonMatches(changed, DB_SKIP_REASON)
  if (!bites) failures++
  console.log(`${bites ? 'OK  ' : 'BAD '} M6 dbcheck 의 사유 글자를 바꾸면 S3 이 운다`)
}

console.log(
  failures === 0
    ? `\n판정 주입 ${CASES.length + 3}종 + 메타 ${META.length + 4}종 전부 기대와 일치`
    : `\n불일치 ${failures}건`
)
process.exit(failures === 0 ? 0 : 1)

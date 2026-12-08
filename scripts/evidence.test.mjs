#!/usr/bin/env node
// evidence.mjs 의 판정(`judge`)이 실제로 무는지 확인한다.
//
// 왜 있나: 그 판정은 둘이다 — DB 검사가 skip 사유를 남겼는데 PASS 로 적히는 것(Q26)과, 단계가 SKIP 줄을 찍고도
// 요약이 그것을 지우는 것(감사 F113). 둘 다 **조용해지는** 실패라 통과 출력으로는 살아 있는지 알 수 없다.
// 2026-12-08 까지 어느 쪽에도 커밋된 주입이 없었다. 판정을 순수 함수로 꺼내 여기서 때린다.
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
const SOURCE = resolve(HERE, 'evidence.mjs')

const { judge, DB_SKIP_REASON } = await import(pathToFileURL(SOURCE).href)

const HARNESS = '게이트 자체 (고장 주입)'
const DB = 'DB 포함 테스트 (D22)'
const step = (name, ok, line, out) => ({ step: { name }, ok, line, out })

// 기대: 판정 뒤 `ok` 와, 내려갔다면 `line` 에 실려야 할 표식.
const CASES = [
  {
    id: '00 대조군 — 깨끗한 결과는 그대로 PASS',
    results: () => [
      step(HARNESS, true, '고장 주입 3종 + 메타 1종 전부 기대와 일치', 'OK   00\n\n고장 주입 3종 + 메타 1종 전부 기대와 일치\n'),
      step(DB, true, '9 passed', '.........\n9 passed\n'),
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
    results: () => [step(DB, true, '9 passed, 1 skipped', 'SKIPPED [1] tests/x.py:3: 이 DB 의 기본 정렬이 C\n9 passed, 1 skipped\n')],
    expect: [true],
  },
  {
    id: '04 DB 검사가 접속 실패로 skip 됐으면 FAIL (Q26)',
    results: () => [step(DB, true, '3 passed, 6 skipped', `SKIPPED [6] tests/x.py:1: ${DB_SKIP_REASON}: postgresql://…\n3 passed, 6 skipped\n`)],
    expect: [false],
    mark: 'Q26',
  },
  {
    id: '05 이미 실패한 단계는 판정이 올리지 않는다',
    results: () => [step(HARNESS, false, '불일치 1건', 'BAD  94\n\n불일치 1건\n')],
    expect: [false],
  },
]

// 판정을 하나씩 끈 사본. 치환이 빗나가면 사본이 원본과 같아 메타가 공허해진다 — 그 자체를 실패로 본다.
const META = [
  {
    id: 'M1 F113 판정을 끄면 01 이 통과한다',
    disable: (s) => s.replace("/^SKIP /m.test(r.out || '')", 'false'),
    case: '01',
  },
  {
    id: 'M2 Q26 판정을 끄면 04 가 통과한다',
    disable: (s) => s.replace(".includes(DB_SKIP_REASON)) {", ".includes('\\u0000꺼짐')) {"),
    case: '04',
  },
]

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

const original = readFileSync(SOURCE, 'utf8')
for (const m of META) {
  const after = m.disable(original)
  if (after === original) {
    failures++
    console.log(`BAD  ${m.id}  판정을 끄지 못했다 — 치환이 빗나갔다`)
    continue
  }
  const dir = mkdtempSync(join(tmpdir(), 'sillok-evidence-'))
  try {
    const copy = join(dir, 'evidence.mjs')
    writeFileSync(copy, after, 'utf8')
    const { judge: off } = await import(pathToFileURL(copy).href)
    const c = CASES.find((x) => x.id.startsWith(m.case + ' '))
    const results = off(c.results())
    const ok = results.every((r) => r.ok)
    if (!ok) failures++
    console.log(`${ok ? 'OK  ' : 'BAD '} ${m.id}`)
    if (!ok) console.log('       판정을 껐는데도 내려간다 — 그 케이스는 다른 이유로 붉었다.')
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
}

console.log(
  failures === 0
    ? `\n판정 주입 ${CASES.length}종 + 메타 ${META.length}종 전부 기대와 일치`
    : `\n불일치 ${failures}건`
)
process.exit(failures === 0 ? 0 : 1)

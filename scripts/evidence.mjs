#!/usr/bin/env node
// PR 하나의 증거를 한 번에 만든다 (AGENTS.md `PR 하나의 증거`).
//
// 왜 있나: 2026-08-31 감사에서 PR #5~#10 이 요구된 증거 4종 중 1~3종만 싣고 머지됐다.
// 그 뒤로 항목이 늘었다 — 개수를 여기 적지 않는다. 늘 때마다 낡는다.
// 빠뜨린 것을 아무도 알아채지 못한 이유는 명령을 손으로 따로 돌렸기 때문이다.
// 하나라도 못 돌리면 **여기서 실패한다.** 조용히 빠지는 길을 남기지 않는다.
//
// 단계 목록과 판정은 `evidence-lib.mjs` 에 있다. 이 파일은 **언제나** 돌린다 — 직접 실행인지 가리지 않는다.
//
// 사용: node scripts/evidence.mjs
// 출력: PR 본문에 그대로 붙이는 블록.

import { execFileSync } from 'node:child_process'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { STEPS, judge } from './evidence-lib.mjs'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')

function runStep(step) {
  const [bin, args] = step.cmd
  try {
    const out = execFileSync(bin, args, {
      cwd: ROOT,
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'pipe'],
    })
    const line = step.summary(out)
    // 명령이 0 으로 끝나도 **요약을 못 뽑으면 증거가 아니다.** 통과로 적지 않는다.
    if (!line) {
      return { ok: false, line: '종료 코드 0 이지만 요약 줄을 찾지 못했다 — 증거로 쓸 수 없다', out }
    }
    return { ok: true, line, out }
  } catch (e) {
    if (e.code === 'ENOENT') {
      return { ok: false, line: `실행 불가 — \`${bin}\` 을 찾을 수 없다`, missing: true }
    }
    const out = (e.stdout || '') + (e.stderr || '')
    return { ok: false, line: step.summary(out) || `종료 코드 ${e.status}`, out }
  }
}

const results = judge(STEPS.map((step) => ({ step, ...runStep(step) })))

console.log('## 검증 (실측)\n')
console.log('```text')
for (const { step, ok, line } of results) {
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${step.name.padEnd(22)} ${line}`)
}
console.log('```')
for (const { step, ok } of results) {
  if (ok && step.note) console.log(`\n> ${step.name}: ${step.note}`)
}

const failed = results.filter((r) => !r.ok)
if (failed.length) {
  console.error(`\n증거 ${failed.length}종이 빠졌다. PR 본문에 위 목록이 다 있어야 한다 (AGENTS).`)
  for (const f of failed) {
    if (f.missing) {
      console.error(`  - ${f.step.name}: 도구가 없다. 빠뜨린 채 머지하지 않는다.`)
    }
  }
  // 요약 한 줄로는 **어느 케이스가** 깨졌는지 모른다. CI 에서는 다시 돌려 볼 손이 없으므로 그 단계 출력의 끝을 남긴다 (8b 리뷰 N-7).
  // stderr 로만 낸다 — PR 본문에 붙이는 위 블록은 그대로다.
  for (const f of failed) {
    if (!f.out) continue
    const tail = f.out.trimEnd().split('\n').slice(-40).join('\n')
    console.error(`\n--- ${f.step.name}: 출력의 끝 40줄 ---\n${tail}`)
  }
  process.exit(1)
}

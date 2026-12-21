#!/usr/bin/env node
// 게이트가 세는 색인 대상과 ingest 가 실제로 먹는 것이 같은가 (D30).
//
// 왜 따로 있나: D30 의 `어겨지면 무엇이 비명을 지르는가` 표에서 확장자 필터 줄이
// `없다` 였다. 규칙이 두 언어에 있어(게이트는 node, ingest 는 python) 단위 검사로는
// 대조할 수 없고, 갈라지면 **게이트는 초록인데 색인은 비어 있는** 부류가 생긴다.
// 그래서 둘 다 실제로 돌려 목록을 맞춘다.
//
// 저장소 자신에 ingest 의 **스캔**(ingest.scan_tree)만 돌린다 — DB 에도 CLI 에도 닿지 않는다.
// 그래서 ingest 스모크가 아니다. 저장소 자신을 실제로 색인하는 것은 plan.md §9 의 `sillok ingest` 줄이다.
//
// ingest 의 원천은 커밋 트리다 (D88). 여기서는 대상 커밋(origin/HEAD …) 대신 **체크아웃한 HEAD** 를 스캔 함수에 넘긴다 —
// 게이트는 작업 트리를 읽으므로 둘이 같은 나무를 보려면 HEAD 여야 한다. 커밋하지 않은 수정이 있으면 먼저 커밋한다.
// 검증 도구의 일이다 — CLI · HTTP 에는 커밋을 고르는 손잡이가 없다 (D88 ②).
// 커밋 트리를 읽으므로 Docker 가 필요 없다 — 호스트의 uv 로 세 OS 에서 돈다.
//
// 사용: node scripts/check-index-parity.mjs

import { execFileSync } from 'node:child_process'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')

// 게이트의 출력에서 색인 대상 목록만 뽑는다. 두 칸 들여쓴 줄이 그것이다.
function gateList() {
  const out = execFileSync('node', ['scripts/check-layout.mjs'], {
    cwd: ROOT,
    encoding: 'utf8',
  })
  const lines = out.split('\n')
  const start = lines.findIndex((l) => l.startsWith('색인 대상 '))
  if (start < 0) throw new Error('게이트 출력에서 색인 대상 줄을 찾지 못했다')
  const found = []
  for (const line of lines.slice(start + 1)) {
    if (!line.startsWith('  ')) break
    found.push(line.trim())
  }
  if (!found.length) throw new Error('게이트가 색인 대상을 하나도 내놓지 않았다')
  return found.sort()
}

const PROBE = [
  'import subprocess',
  'from sillok import gitsource, ingest',
  'root = gitsource.toplevel(".")',
  'head = subprocess.run(["git", "-C", root, "rev-parse", "--verify", "HEAD^{commit}"], capture_output=True, text=True, check=True).stdout.strip()',
  'files, skipped = ingest.scan_tree(gitsource.list_entries(root, head))',
  'print("\\n".join(f.path for f in files))',
].join('\n')

function ingestList() {
  const out = execFileSync('uv', ['run', '--no-sync', 'python', '-c', PROBE], { cwd: ROOT, encoding: 'utf8' })
  return out
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean)
    .sort()
}

let gate
let mine
try {
  gate = gateList()
  mine = ingestList()
} catch (e) {
  console.error(`색인 목록 대조를 돌리지 못했다: ${e.message}`)
  process.exit(1)
}

if (!mine.length) {
  console.error('색인 목록 불일치')
  console.error('  ingest 가 아무것도 돌려주지 않았다 — 마운트나 프로브가 깨졌다')
  process.exit(1)
}

const onlyGate = gate.filter((p) => !mine.includes(p))
const onlyIngest = mine.filter((p) => !gate.includes(p))

if (onlyGate.length || onlyIngest.length) {
  console.error('색인 목록 불일치')
  for (const p of onlyGate) console.error(`  게이트만: ${p}`)
  for (const p of onlyIngest) console.error(`  ingest 만: ${p}`)
  process.exit(1)
}

console.log(`색인 대상 ${gate.length}개가 게이트와 같다`)

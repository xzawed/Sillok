#!/usr/bin/env node
// check-layout.mjs 의 검사가 실제로 무는지 확인한다.
//
// 왜 있나: 통과 출력만으로는 검사가 살아 있는지 알 수 없다 (AGENTS.md).
// 실제로 Q 게이트는 고장 주입으로만 드러난 결함을 3건 갖고 나갔었다 —
// 다음 단계의 숫자를 먹는 파싱, 주석 오검출, 문장을 지워도 침묵.
// 그때 쓴 하네스가 저장소 밖에 있어 아무도 재현할 수 없었다. 그래서 커밋한다.
//
// 어떻게: 저장소를 임시 디렉토리로 복사하고 **복사본에** 고장을 주입한다.
// 추적 파일을 건드리지 않으므로 중간에 죽어도 작업 트리가 더러워지지 않는다.
// 복사본 안의 scripts/check-layout.mjs 를 돌리면 ROOT 가 복사본으로 잡힌다.
//
// 사용: node scripts/check-layout.test.mjs

import {
  cpSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, renameSync, symlinkSync,
  writeFileSync, rmSync,
} from 'node:fs'
import { join, dirname, resolve, basename } from 'node:path'
import { availableParallelism, tmpdir } from 'node:os'
import { fileURLToPath } from 'node:url'
import { execFile, execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const SKIP = new Set(['.git', '.venv', 'venv', 'node_modules', '__pycache__', '.pytest_cache'])
const NL = String.fromCharCode(10)   // 백슬래시 리터럴을 앵커로 쓰지 않기 위한 상수
const CRLF = String.fromCharCode(13, 10)   // Windows 작업 트리(`core.autocrlf=true`)의 줄 끝
const F3 = '`'.repeat(3)
const BS = String.fromCharCode(92)   // 역슬래시 — 이스케이프 주입용 (NL 과 같은 까닭)
const F4 = '`'.repeat(4)
// 지금 저장소가 말하는 단계. 박아 두면 단계가 늘 때마다 여기가 낡아 주입이 헛돈다
// (실제로 D35–D38 때 그렇게 됐다). 값이 아니라 **다르게 만드는 것**이 주입의 요점이다.
const STAGE_NOW = Number(
  /1–(\d+)단계를 이제 검증할 수 있다/.exec(readFileSync(join(ROOT, 'docs/plan.md'), 'utf8'))[1]
)
const claim = (n) => `1–${n}단계를 이제 검증할 수 있다`
const CLAIM_NOW = claim(STAGE_NOW)
const CLAIM_OFF = claim(STAGE_NOW + 1)   // 어긋난 주장. RETIRED 와 겹치지 않는 쪽으로 고른다

// 런북 산출물은 복사본에 끌고 가지 않는다. 작업 트리에 원장 덤프가 있는 채로 돌리면
// **대조군부터 붉어져** 주입이 아니라 환경이 검사를 중독시킨다. 게이트가 그 둘을 건너뛰는지는
// 아래 주입이 따로 만들어 확인한다 — 여기서 빼는 것은 우연한 오염을 막기 위해서다.
const RUNBOOK_ARTIFACT = (name) => /^kb_events.*\.sql/.test(name) || name === 'compose.override.yml'

// **사본은 커밋될 수 있는 것만 담는다** (D56, 2026-09-27) — git 의 추적 파일과 무시되지 않은 미추적 파일.
// 예전에는 케이스마다 실제 `.env` 를 OS 임시 폴더로 복사했고, 프로세스가 죽으면 그 사본이 남았다 (감사 F120).
// 게이트의 검사 17 이 보는 집합과 같다 — 무시된 키 파일이 사본에 들어오면 사본에는 .git 이 없어 walk 로 보므로
// **대조군부터 붉어진다**(실측). git 이 없는 나무에서는 walk 로 복사하되 로컬 비밀 모양은 뺀다.
// 대소문자를 가리지 않는다 — Windows 에서는 `.ENV` 도 같은 파일이고 git 도 core.ignorecase 로 그렇게 본다 (리뷰).
const LOCAL_SECRET = (name) => {
  const n = name.toLowerCase()
  return n === '.env' || (n.startsWith('.env.') && n !== '.env.example') || n === '.envrc' ||
    /\.(pem|key)$/.test(n) || /^id_(rsa|ed25519)/.test(n)
}
// git 이 없을 때 walk 복사가 빼는 나머지 — .gitignore 의 도구·로그 자리와 같다 (리뷰).
const LOCAL_CLUTTER = (name) => ['.idea', '.vscode', '.uv'].includes(name) || /\.(log|egg-info)$/.test(name)
function gitCandidates() {
  try {
    const git = (...args) =>
      execFileSync('git', ['-C', ROOT, ...args], {
        encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'], maxBuffer: 1 << 28,
      })
    if (realpathSync.native(git('rev-parse', '--show-toplevel').trim()) !== realpathSync.native(ROOT)) return null
    return git('ls-files', '-z', '--cached', '--others', '--exclude-standard').split('\0').filter(Boolean)
  } catch {
    return null
  }
}
const GIT_LIST = gitCandidates()
// 하네스가 만든 임시 폴더. 정상 종료든 Ctrl-C · SIGTERM(CI 취소)이든 나갈 때 남은 것을 지운다 —
// 케이스마다 finally 로 지우던 동안 끊긴 실행이 사본을 남겨 OS 임시 폴더에 40개가 쌓였다 (2026-12-18 감사).
// SIGKILL 은 어쩔 수 없다. 나갈 때는 먼저 아직 도는 게이트 자식을 죽인다 — 하네스만 SIGTERM 을 받으면 자식 JOBS 개가
// 시한을 걸던 부모 없이 고아로 남아 돌고(#140 리뷰), Windows 에서는 자식이 쥔 cwd 를 지우지 못한다.
const LIVE = new Set()
const CHILDREN = new Set()
const tempDir = () => {
  const d = mkdtempSync(join(tmpdir(), 'sillok-layout-'))
  LIVE.add(d)
  return d
}
const dropDir = (d) => {
  rmSync(d, { recursive: true, force: true })
  LIVE.delete(d)
}
process.on('exit', () => {
  for (const child of CHILDREN) child.kill()
  // 하나가 못 지워져도(죽어 가는 자식이 아직 쥔 폴더) 나머지는 지운다.
  for (const d of LIVE) {
    try {
      rmSync(d, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 })
    } catch {}
  }
})
// 관례대로 128 + 신호 번호로 끝낸다. process.exit 이라야 위 exit 정리를 탄다.
for (const [sig, code] of [['SIGINT', 130], ['SIGTERM', 143], ['SIGHUP', 129]]) process.on(sig, () => process.exit(code))

// 저장소를 **한 번만** 걸어 기준본을 만들고, 케이스마다 그 폴더를 통째로 복사한다 — 케이스마다 추적 파일을
// 하나씩 복사하던 것보다 두 배 남짓 빠르다(2026-12-18 실측 152 → 66ms). 기준본은 고치지 않는다.
function buildBase() {
  const dest = tempDir()
  if (GIT_LIST) {
    for (const rel of GIT_LIST) {
      const from = join(ROOT, rel)
      if (!existsSync(from)) continue
      mkdirSync(dirname(join(dest, rel)), { recursive: true })
      cpSync(from, join(dest, rel))
    }
    return dest
  }
  cpSync(ROOT, dest, {
    recursive: true,
    filter: (src) =>
      !SKIP.has(basename(src)) && !RUNBOOK_ARTIFACT(basename(src)) && !LOCAL_SECRET(basename(src)) &&
      !LOCAL_CLUTTER(basename(src)),
  })
  return dest
}
const BASE = buildBase()
function copyRepo() {
  const dest = tempDir()
  cpSync(BASE, dest, { recursive: true })
  return dest
}
// 사본에서 git 을 새로 연다 — 검사 17 의 git 원천을 사본에서 재기 위해서다 (케이스 81·82).
const gitInit = (dir) => execFileSync('git', ['init', '-q'], { cwd: dir, stdio: 'ignore' })
// 사본 안의 로컬 비밀 모양 — 어느 머신에서든 비어 있어야 한다. ROOT 에 `.env` 가 있을 때만 보던 것을 넓혔다 (리뷰).
function secretsIn(dir, rel = '') {
  const found = []
  for (const e of readdirSync(join(dir, rel), { withFileTypes: true })) {
    if (e.name === '.git') continue
    const child = rel ? `${rel}/${e.name}` : e.name
    if (e.isDirectory()) found.push(...secretsIn(dir, child))
    else if (LOCAL_SECRET(e.name)) found.push(child)
  }
  return found
}

// 케이스가 `now` 를 주면 게이트를 **고정한 시계**로 돌린다 (검사 18 의 '오늘', 감사 F080).
// 게이트에 시험용 환경 변수를 두지 않으려고 바깥에서 `Date` 를 바꿔 끼운다 — 게이트는 그것을 모른다.
// 본문은 인코딩한다 — 날것의 `?` 는 URL 의 search 로 갈라져 pathname 만 읽는 로더에서 깨진다 (2026-12-09 리뷰).
const FAKE_CLOCK =
  'data:text/javascript,' +
  encodeURIComponent(
    'const F=Date.parse(process.env.SILLOK_HARNESS_NOW);const R=Date;' +
      'globalThis.Date=class extends R{constructor(...a){a.length?super(...a):super(F)}static now(){return F}};',
  )

// 게이트는 자식 프로세스로 돌리고 기다리는 동안 다른 케이스를 준비한다 — 케이스 시간의 대부분이 게이트 실행이다
// (2026-12-18 실측: 복사 66ms · 게이트 920ms). 자식의 stderr 는 잡기만 하고 흘리지 않는다 — 주입한 고장이
// 화면에 쏟아져 정작 OK/BAD 줄이 묻힌다. 시한이 없으면 멈춘 게이트에 하네스가 대신 멈춰 아무것도 보고하지 못한다 (케이스 73).
function run(dir, now) {
  const args = now ? ['--import', FAKE_CLOCK] : []
  return new Promise((done) => {
    const child = execFile(
      'node',
      [...args, join(dir, 'scripts', 'check-layout.mjs')],
      {
        cwd: dir,
        encoding: 'utf8',
        env: now ? { ...process.env, SILLOK_HARNESS_NOW: now } : process.env,
        timeout: 120_000,
        maxBuffer: 1 << 20,
      },
      (e, stdout, stderr) => {
        CHILDREN.delete(child)
        if (!e) done({ code: 0, out: stdout })
        // 시한 · 버퍼 초과로 죽으면 종료 코드가 없다 — 실패로 센다.
        else done({ code: typeof e.code === 'number' ? e.code : 1, out: (stdout || '') + (stderr || '') })
      },
    )
    CHILDREN.add(child)
    // 예전 execFileSync 처럼 표준입력을 닫는다 — 게이트가 언젠가 읽으면 시한까지 멈추는 대신 EOF 를 받는다.
    child.stdin.end()
  })
}

// 한 번에 도는 게이트 수. 기본은 CPU 수다. 하나로 두면 예전처럼 차례로 돈다 — 출력 순서는 어느 쪽이든 케이스 순서다.
const JOBS = Math.max(1, Number(process.env.SILLOK_HARNESS_JOBS) || availableParallelism())
// 일을 JOBS 개씩 돌리되, 끝난 것의 줄은 앞 케이스가 다 찍힌 뒤에 케이스 순서대로 찍는다.
async function inOrder(items, work) {
  const lines = new Array(items.length)
  let next = 0
  let printed = 0
  const flush = () => {
    while (printed < items.length && lines[printed] !== undefined) console.log(lines[printed++].join('\n'))
  }
  const worker = async () => {
    while (next < items.length) {
      const k = next++
      // 주입 바깥(사본 만들기·비밀 검사)에서 터진 예외도 그 케이스의 BAD 줄로 적고 계속 돈다 — 놓아두면
      // Promise.all 이 거부되어 요약 없이 죽고, 뒤에 끝난 케이스의 줄도 찍히지 않는다 (#140 Grok 리뷰).
      try {
        lines[k] = await work(items[k])
      } catch (e) {
        failures++
        lines[k] = [`BAD  ${items[k].id}  하네스 예외: ${e.message}`]
      }
      flush()
    }
  }
  await Promise.all(Array.from({ length: Math.min(JOBS, items.length) }, worker))
}

// 치환이 빗나가면 파일이 그대로다. 그러면 "고장을 주입했다" 는 전제가 거짓인데
// 케이스는 조용히 통과한다 — 문서 문구가 바뀌면 정확히 그렇게 된다.
// CRLF 작업 트리(`core.autocrlf=true`, Git for Windows 기본)에서는 줄 끝이 모두 CRLF 인 파일을 LF 로 맞춘 글에 주입하고 줄 끝을 되돌린다 —
// 하네스의 바늘과 주입 글은 NL(LF)로 쓴다. 되돌릴 때는 CR 이 앞에 없는 LF 만 CRLF 로 바꾸므로 주입이 일부러 넣은 CRLF · 낱 CR 은 그대로다.
// LF 사본(CI)에서는 아무것도 바꾸지 않는다. CRLF 작업 트리에서는 LF 바늘이 맞지 않거나(`닻이 없다` · 주입이 아무것도 바꾸지 못함)
// restampSkill 이 CR 든 글을 거절해 붉던 케이스들이 있었다(#154 가 남긴 H1). `\r\r\n` 이 든 파일은 오가며 CR 하나를 잃어 주입 실패
// 경비가 무너지므로 맞추지 않는다(#157 1차 Claude NIT-1 — 지금 그런 파일은 없다).
const edit = (dir, rel, fn) => {
  const p = join(dir, rel)
  const before = readFileSync(p, 'utf8')
  const crlfOnly = before.includes(CRLF) && !/(?<!\r)\n/.test(before) && !before.includes('\r\r\n')
  const after = crlfOnly ? fn(before.replace(/\r\n/g, NL)).replace(/(?<!\r)\n/g, CRLF) : fn(before)
  if (after === before) throw new Error(`주입이 아무것도 바꾸지 못했다: ${rel}`)
  writeFileSync(p, after, 'utf8')
}
const append = (rel, text) => (dir) => edit(dir, rel, (s) => s + text)
// 닻이 없으면 조용히 아무것도 바꾸지 않는 주입이 된다 — 그것은 통과가 아니라 무효 시행이다.
const anchored = (t, now, after) => {
  if (!t.includes(now)) throw new Error(`닻이 없다: ${now}`)
  return t.replace(now, after)
}
// CLAUDE.md 의 열린 Q 현재형 두 문장을 방아쇠에 걸리지 않는 글로 바꾼다 — 검사 26 의 닻(하나도 없음)만 울게 한다.
const dropBoth = (dir) =>
  edit(dir, 'CLAUDE.md', (t) =>
    anchored(
      anchored(t, '**열린 Q 는 없다**', '**남은 Q 가 없다**'),
      '**지금 열린 질문은 하나도 없다**',
      '**남은 질문이 하나도 없다**',
    ),
  )
const prepend = (rel, text) => (dir) => edit(dir, rel, (s) => text + s)
// SKILL 의 해시를 게이트(검사 20, D85)와 같은 계산으로 다시 찍는다 — 값 12자리를 0 으로 둔 정규화한 파일 전체의 sha256 앞 12자리.
// `stamp` 는 해시 자리를 찾는 정규식(첫 일치, 값은 끝 12자리)이다. 다른 판의 게이트를 흉내 내려면 바꿔 넘긴다(58j).
// LF · BOM 없는 글에만 쓴다 — 원문과 정규화한 글의 자리가 같아야 해서다(낱 CR 이면 둘이 갈린다, #153 3차 리뷰 NIT).
const restampSkill = (t, stamp = /(?:^|\n)> 본문 해시: sha256:([0-9a-f]{12})/) => {
  if (t.includes('\r') || t.startsWith('\uFEFF')) throw new Error('restampSkill 은 LF · BOM 없는 글에만 쓴다')
  const m = stamp.exec(t)
  if (!m) throw new Error('닻이 없다: 해시 자리')
  const at = m.index + m[0].length - 12
  const digest = createHash('sha256').update(t.slice(0, at) + '0'.repeat(12) + t.slice(at + 12), 'utf8').digest('hex').slice(0, 12)
  return t.slice(0, at) + digest + t.slice(at + 12)
}
// 검사 29(`.md` 의 낱 CR)를 끈다 — 낱 CR 을 넣어 다른 검사의 낱 CR 처리를 재는 메타는 이것을 `base` 로 둔다.
// `disable` 에 이어 붙이면 켠 쪽 실행이 검사 29 만으로 실패해 대상 처리가 빠져도 메타가 초록이다(#154 1차 Grok Q2).
const offCheck29 = (s) => s.replace('  if (hasLoneCr(text)) {', '  if (false) {')
// 파일 안의 `](#조각)` 을 바깥 주소로 돌린다 — 검사 23 이 그 파일의 헤딩을 보지 않게 (케이스 32·33).
const outwardFragments = (rel) => (dir) => edit(dir, rel, (s) => s.split('](#').join('](https://example.invalid/#'))
const write = (rel, text) => (dir) => writeFileSync(join(dir, rel), text, 'utf8')
const remove = (...rels) => (dir) => {
  for (const rel of rels) rmSync(join(dir, rel), { recursive: true, force: true })
}

// 검사 12 가 지우게 한 바로 그 덩어리. 되살려 넣는 것이 주입이다 (D29).
const FM = '---\ntitle: X\ndoc_type: readme\nstatus: current\nmodule: null\n---\n\n'
const dropFM = (rel) => (dir) =>
  edit(dir, rel, (s) => s.replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n/, ''))

// expect: 'pass' | 'fail'. mentions: 실패 메시지에 반드시 들어가야 하는 조각들.
const CASES = [
  // 0. 대조군. 이게 깨지면 아래 "fail" 단언은 전부 무의미하다.
  { id: '00 무손상 복사본', expect: 'pass', mutate: () => {} },

  // --- 검사 8·9: 지시어와 펜스 ---
  {
    id: '01 산문 속 "이 PR"',
    expect: 'fail',
    mentions: ['지시어', '이 PR'],
    mutate: append('docs/spec.md', '\n이 PR은 세 층 구조를 확정했다.\n'),
  },
  {
    // stripCode 가 코드 스팬을 백틱 하나짜리 정규식으로 지우던 때는 이스케이프한 백틱 사이도 스팬으로 지웠다 (2026-12-09 재리뷰).
    id: '01b 이스케이프한 백틱 사이의 지시어도 잡는다',
    expect: 'fail',
    mentions: ['지시어', '이 PR'],
    mutate: append('docs/spec.md', NL + BS + '`이 PR' + BS + '` 로 고쳤다.' + NL),
  },
  {
    id: '02 조사 변형 "이 변경은"',
    expect: 'fail',
    mentions: ['지시어', '이 변경'],
    mutate: append('docs/spec.md', '\n이 변경은 비목표를 정리했다.\n'),
  },
  {
    id: '03 코드 스팬 인용은 잡지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', '\n금지 예시: `이 PR` 은 쓰지 않는다.\n'),
  },
  {
    id: '04 닫히지 않은 펜스',
    expect: 'fail',
    mentions: ['닫히지 않은 코드 펜스'],
    mutate: append('docs/spec.md', `\n${F3}\n열린 채 끝난다\n`),
  },
  {
    id: '05 정상 펜스 뒤 산문 위반',
    expect: 'fail',
    mentions: ['지시어', '이 커밋'],
    mutate: append('docs/spec.md', `\n${F3}\n코드\n${F3}\n\n산문: 이 커밋에서 고쳤다.\n`),
  },
  {
    id: '06 4중 백틱이 안쪽 3중에 닫히지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', `\n${F4}\n${F3}\n이 PR 은 쓰지 않는다\n${F3}\n${F4}\n`),
  },
  {
    id: '07 ~~~ 펜스 안 인용',
    expect: 'pass',
    mutate: append('docs/spec.md', '\n~~~\n이 PR 은 쓰지 않는다\n~~~\n'),
  },

  // --- 검사 7: 존재하지 않는 Q ---
  {
    id: '08 없는 Q 번호 참조',
    expect: 'fail',
    mentions: ['존재하지 않는'],
    mutate: append('docs/spec.md', '\n자세한 것은 Q99 를 본다.\n'),
  },

  // --- 검사 25: 존재하지 않는 D ---
  {
    id: '08b 없는 D 번호 참조',
    expect: 'fail',
    mentions: ['docs/spec.md : 존재하지 않는 D112 을 참조한다'],
    mutate: append('docs/spec.md', NL + '이 규칙은 결정 (D112) 를 따른다.' + NL),
  },
  {
    // 날 글을 본다 — 코드 스팬 안의 인용도 인용이다 (검사 7 과 같다). 코드 스팬의 § 는 검사 24 밖이라 이 검사만 운다.
    id: '08c 코드 스팬 안의 없는 D 도 운다',
    expect: 'fail',
    mentions: ['존재하지 않는 D112'],
    mutate: append('docs/spec.md', NL + '정본은 `D112 §1` 이다.' + NL),
  },
  {
    // 코드 파일도 날 글로 본다(주석·문자열) — 대상은 폐기 문구 검사와 같은 textish 다.
    id: '08d 코드 주석의 없는 D 도 운다',
    expect: 'fail',
    mentions: ['tests/_probe_d.py : 존재하지 않는 D111'],
    mutate: write('tests/_probe_d.py', '# D111 이 정한 경계다' + NL),
  },
  {
    // 예외는 다음 번호의 `이후로` 뿐이다 — 같은 번호를 다른 꼴로 가리키면 운다.
    id: '08e 다음 번호라도 이후로 가 아니면 운다',
    expect: 'fail',
    mentions: ['존재하지 않는 D110'],
    mutate: append('docs/spec.md', NL + '자세한 것은 D110 을 본다.' + NL),
  },
  {
    // 검사 21 은 사본(ADR·open-questions·CLAUDE.md)만 본다 — 그 밖에서 **없는 번호**의 `Dnn 이후로` 는 이 검사만 잡는다.
    // 있는 결정의 낡은 `D79 이후로` 는 이 검사도 통과시킨다 — 이력으로도 쓰는 말이라 가릴 수 없다 (리뷰 실측).
    id: '08e2 사본 밖의 엉뚱한 Dnn 이후로 도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 존재하지 않는 D112'],
    mutate: append('docs/spec.md', NL + '나머지는 D112 이후로 적는다.' + NL),
  },
  {
    // 낱말 안의 D 는 결정 번호가 아니다 — 게이트와 같은 ASCII 경계다. 앞(`kbD99`)과 뒤(`D112x`)를 다 잠근다.
    id: '08f 낱말에 붙은 D 와 숫자는 세지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + 'UUID99 · kbD99 · D112x 는 결정이 아니다.' + NL),
  },
  {
    // D1–D15 는 결정 표에만 있다 — 표 행이 빠지면 번호가 끊긴다.
    id: '08g 결정 표에서 번호가 빠지면 운다',
    expect: 'fail',
    mentions: ['D15 이 빠져 결정 번호가 연속되지 않는다'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('| D15 | A |', '| D15a | A |')),
  },
  {
    // 선택지 표의 행은 결정이 아니다 — 첫 `## D` 제목 앞의 결정 표만 센다.
    // 온 표의 행을 세던 초안은 이 트리를 통과시켰다 (2026-12-11 실측, Grok 설계 판정).
    id: '08i 선택지 표의 행은 결정을 만들지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 존재하지 않는 D110'],
    mutate: (dir) => {
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace('| D16 | 단일 `DATABASE_URL`', '| D110 | 시험 |' + NL + '| D16 | 단일 `DATABASE_URL`'),
      )
      append('docs/spec.md', NL + '결정 (D110) 를 따른다.' + NL)(dir)
    },
  },
  {
    // 결정 표는 제목 없는 결정만 든다 — 거기 다음 번호의 행을 더하면 없는 결정의 인용이 통과했다 (2026-12-11 리뷰 실측 — 그때 다음 번호는 D81).
    id: '08k 결정 표의 행이 제목 번호대에 들면 운다',
    expect: 'fail',
    mentions: ['결정 표의 D110 은 제목이 맡는 번호(D16 부터)다'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('| D15 | A |', '| D110 | A | 시험 결정 |' + NL + '| D15 | A |')),
  },
  {
    // 렌더되지 않는 제목은 결정이 아니다 — 펜스 속 다음 번호의 제목에 사본을 맞추면 날 글을 보는 검사 21 은 초록이었다 (같은 실측).
    id: '08l 펜스 속 ## Dnn 은 결정을 만들지 않는다',
    expect: 'fail',
    mentions: ['"## D110" 이 렌더되지 않는다', 'docs/spec.md : 존재하지 않는 D110'],
    mutate: (dir) => {
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t
          .replace('## 나중에 바꿔도 되는 것', F3 + 'text' + NL + '## D110 — 예시 제목' + NL + F3 + NL + NL + '## 나중에 바꿔도 되는 것')
          .replaceAll('D110 이후로', 'D111 이후로'),
      )
      edit(dir, 'docs/open-questions.md', (t) => t.replaceAll('D110 이후로', 'D111 이후로'))
      edit(dir, 'CLAUDE.md', (t) => t.replaceAll('D110 이후로', 'D111 이후로').replace('D1–D109 까지 확정', 'D1–D110 까지 확정'))
      append('docs/spec.md', NL + '결정 (D110) 를 따른다.' + NL)(dir)
    },
  },
  {
    // 최댓값을 움직이지 않는 펜스 속 제목은 다음 번호로 가릴 수 없다 — 날 글과 렌더 본문의 제목을 줄마다 맞춘다 (Grok 재판정).
    id: '08m 최댓값을 안 움직이는 펜스 속 제목도 운다',
    expect: 'fail',
    mentions: ['"## D5–D3" 이 렌더되지 않는다'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace('## 나중에 바꿔도 되는 것', F3 + 'text' + NL + '## D5–D3 예시' + NL + F3 + NL + NL + '## 나중에 바꿔도 되는 것'),
      ),
  },
  {
    // 렌더 본문에만 있는 제목도 운다 — 주석을 지운 자리에 붙은 `-->## Dnn` 은 렌더로는 문단의 이음 줄인데 검사 19 의 본문에서는
    // 줄 머리가 된다. 대조가 한쪽만 볼 때 없는 다음 번호가 결정이 되어 사본의 `Dnn 이후로` 가 낡은 채 초록이었다 (리뷰 실측).
    id: '08n 날 글에서 제목이 아닌 줄은 결정을 만들지 않는다',
    expect: 'fail',
    mentions: ['"## D110" 은 날 글에서 제목이 아니다'],
    mutate: (dir) => {
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace('## 나중에 바꿔도 되는 것', '시험 문단 <!--' + NL + '-->## D110 — 가짜' + NL + NL + '### D110 선택지' + NL + NL + '| 안 | 판정 |' + NL + '|---|---|' + NL + '| 가 | 버림 |' + NL + NL + '## 나중에 바꿔도 되는 것'),
      )
      append('docs/spec.md', NL + '결정 (D110) 를 따른다.' + NL)(dir)
    },
  },
  {
    // `| D0 |` 은 연속 검사(1 부터)에도 걸리지 않고 결정이 되어 `(D0)` 인용이 통과했다 (리뷰 실측).
    id: '08o 결정 번호는 D1 부터다',
    expect: 'fail',
    mentions: ['결정 표의 D0 — 결정 번호는 D1 부터다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('| D1 | A |', '| D0 | A | 시험 |' + NL + '| D1 | A |')),
  },
  {
    // 제목도 같다 — 경보가 없으면 `## D0` 이 가장 작은 제목 번호가 되어 결정 표의 행이 모두 '제목 번호대' 로 잘못 운다. 그 전에 번호 자체를 운다.
    id: '08o2 결정 제목의 번호도 D1 부터다',
    expect: 'fail',
    mentions: ['결정 제목 "## D0" — 결정 번호는 D1 부터다'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace('## 나중에 바꿔도 되는 것', '## D0 — 시험' + NL + NL + '### D0 선택지' + NL + NL + '| 안 | 판정 |' + NL + '|---|---|' + NL + '| 가 | 버림 |' + NL + NL + '## 나중에 바꿔도 되는 것'),
      ),
  },
  {
    // 번호 뒤 낱말 경계 — `## D110a` 는 결정 제목이 아니다(검사 19 와 같다). 날 글을 보는 검사 21 은 88 로 세므로 사본을 맞추면 초록이었다 (리뷰 실측).
    id: '08p 번호에 글자가 붙은 제목은 결정이 아니다',
    expect: 'fail',
    mentions: ['docs/spec.md : 존재하지 않는 D110'],
    mutate: (dir) => {
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace('## 나중에 바꿔도 되는 것', '## D110a — 초안' + NL + NL + '### D110a 선택지' + NL + NL + '| 안 | 판정 |' + NL + '|---|---|' + NL + '| 가 | 버림 |' + NL + NL + '## 나중에 바꿔도 되는 것').replaceAll('D110 이후로', 'D111 이후로'),
      )
      edit(dir, 'docs/open-questions.md', (t) => t.replaceAll('D110 이후로', 'D111 이후로'))
      edit(dir, 'CLAUDE.md', (t) => t.replaceAll('D110 이후로', 'D111 이후로').replace('D1–D109 까지 확정', 'D1–D110 까지 확정'))
      append('docs/spec.md', NL + '결정 (D110) 를 따른다.' + NL)(dir)
    },
  },
  {
    // 제목 안의 주석은 렌더 본문에서만 지워진다 — 날 글은 `## D16`, 렌더 본문은 `## D16–D20` 으로 갈라져 날 글을 보는
    // 검사 21 은 묶음 끝 번호를 못 센다. 그 줄은 렌더되므로 '렌더되지 않는다' 는 틀린 말이다 (리뷰 실측).
    id: '08q 제목 안의 주석으로 날 글과 렌더 본문이 갈라지면 운다',
    expect: 'fail',
    mentions: ['날 글의 "## D16" 이 렌더 본문에서는 "## D16–D20" 이다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('## D16–D20 — ', '## D16<!--x-->–D20 — ')),
  },
  {
    // ADR 이 없으면 검사 24 가 `Dnn §` 의 대상을 읽다 ENOENT 로 멈춰, 모아 둔 실패와 검사 25 의 이 한 줄을 다 삼켰다
    // (2026-12-11 실측). 끊긴 링크로 밝힌 `§D21·§D25` 의 §D25 가 맨 § 로 울던 것도 같이 잠근다 —
    // 그 `absent` 는 `docs/service-and-mcp.md` 의 그 줄이 있는 동안만 문다. 일반형은 141c 가 잠근다.
    id: '08r ADR 이 없으면 멈추지 않고 검사 25 가 운다',
    expect: 'fail',
    mentions: ['adr/0001-v1-stack-decisions.md 가 없다 — 결정 번호를 대조할 수 없다.'],
    absent: ['ENOENT', '밝히지 않은 §D25'],
    mutate: remove('adr/0001-v1-stack-decisions.md'),
  },
  {
    id: '08j 거꾸로 된 묶음 제목은 운다',
    expect: 'fail',
    mentions: ['묶음 제목 "## D20–D16" 의 범위가 거꾸로다'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('## D16–D20 — ', '## D20–D16 — ')),
  },
  {
    // 정의를 하나도 못 읽으면 모든 참조가 조용히 실패하거나 조용히 빠진다 — 그 자체를 운다 (검사 7 과 같다).
    // 검사 19·24 도 같이 운다(검사 21 은 제목이 없으면 건너뛴다) — 메타로 떼어 낼 수 없어 `mentions` 로만 잠근다.
    id: '08h 결정을 하나도 못 읽으면 운다',
    expect: 'fail',
    mentions: ['결정(D 번호)을 하나도 찾지 못했다'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace(/^## D/gm, '## 결정 D').replace(/^\| *D(\d+) *\|/gm, '| 결정 D$1 |'),
      ),
  },

  // --- 검사 9: Q 게이트 ---
  {
    // 케이스는 **아직 막혀 있는** 단계의 표면을 써야 한다.
    // 4단계(Q16·Q18·Q21)가 D23–D25로 닫히면서 /v1/status 는 더 이상 막히지 않는다.
    // 게이트가 문서를 따라간다는 증거이기도 하다.
    // 7단계(Q12·Q15·Q19·Q20)가 D35–D38 로 닫히면서 이 라우트는 더 이상 막히지 않는다.
    // 케이스 10·11 과 같은 형태로 바꾼다 — Q 를 다시 열어 게이트가 문서를 따라가는지 본다.
    id: '09 Q19 를 다시 열면 7단계 라우트가 막힌다',
    expect: 'fail',
    mentions: ['7단계', 'Q19', '/v1/files', 'src/sillok/_probe.py'],
    mutate: (dir) => {
      // Q19 를 다시 열면 7단계 표면이 전부 막힌다 (같은 단계의 Q 하나만 열려도 막는다).
      edit(dir, 'docs/open-questions.md', (t) => t.replace(' — **해결 → D36**', ''))
      write('src/sillok/_probe.py', '@app.get("/v1/files")' + NL + 'def s(): pass' + NL)(dir)
    },
  },
  {
    // 반대 방향. 닫힌 단계의 표면은 통과해야 한다 (10b · 11b 와 같은 이유).
    id: '09b 7단계 라우트는 이제 통과한다',
    expect: 'pass',
    mutate: write('src/sillok/_probe.py', '@app.get("/v1/files")' + NL + 'def s(): pass' + NL),
  },
  {
    // 6단계(Q8·Q9)가 D33–D34 로 닫히면서 검색 라우트는 더 이상 막히지 않는다.
    // 케이스 11 과 같은 형태로 바꾼다 — Q 를 다시 열어 게이트가 문서를 따라가는지 본다.
    // 10·11·12·12c 는 진짜 src 가 이미 같은 표면을 가져 probe 없이도 붉었다 — probe 가 인용되는지까지 본다 (2026-12-08 리뷰).
    id: '10 Q8 을 다시 열면 6단계 라우트가 막힌다',
    expect: 'fail',
    mentions: ['6단계', 'Q8', '/v1/search/docs', 'src/sillok/_probe.py'],
    mutate: (dir) => {
      edit(dir, 'docs/open-questions.md', (s) => s.replace(' — **해결 → D33**', ''))
      write('src/sillok/_probe.py', '@app.post("/v1/search/docs")' + NL + 'def s(): pass' + NL)(dir)
    },
  },
  {
    id: '10b 6단계 라우트는 이제 통과한다',
    expect: 'pass',
    mutate: write('src/sillok/_probe.py', '@app.post("/v1/search/docs")' + NL + 'def s(): pass' + NL),
  },
  {
    // 5단계(Q6·Q7·Q10)가 D30–D32 로 닫히면서 ingest 는 더 이상 막히지 않는다.
    // CLI_STEP 에는 ingest 하나뿐이라 이제 그 분기가 막는 단계가 없다 —
    // 그래서 **Q 를 다시 열어** 분기가 살아 있는지 본다. 게이트가 문서를 따라간다는 증거다.
    // 메타 케이스를 두지 않는다. 5단계가 구현되면서 src 에 /v1/ingest 가 생겼으므로
    // Q6 를 다시 열면 CLI 분기를 꺼도 HTTP 분기가 문다 — 분리가 성립하지 않는다.
    // 대신 아래 mentions 의 `CLI ingest` 가 그 자리를 잠근다: 분기가 죽으면 그 문구가 없어
    // 이 케이스가 BAD 로 떨어진다.
    id: '11 Q6 를 다시 열면 CLI ingest 가 막힌다',
    expect: 'fail',
    mentions: ['5단계', 'Q6', 'CLI ingest', 'src/sillok/_probe.py'],
    mutate: (dir) => {
      edit(dir, 'docs/open-questions.md', (s) => s.replace(' — **해결 → D30**', ''))
      write('src/sillok/_probe.py', 'sub.add_parser("ingest")' + NL)(dir)
    },
  },
  {
    // 반대 방향. 닫힌 단계의 표면은 통과해야 한다 —
    // 안 그러면 게이트가 문서를 따라가는 것이 아니라 그냥 막는 것이다.
    id: '11b 5단계 CLI ingest 는 이제 통과한다',
    expect: 'pass',
    mutate: write('src/sillok/_probe.py', 'sub.add_parser("ingest")' + NL),
  },
  {
    // 8단계(Q17)가 D42–D46 으로 닫히면서 이 import 는 더 이상 막히지 않는다.
    // 케이스 09·10·11 과 같은 형태로 바꾼다 — Q 를 다시 열어 게이트가 문서를 따라가는지 본다.
    id: '12 Q17 을 다시 열면 8단계 MCP import 가 막힌다',
    expect: 'fail',
    mentions: ['8단계', 'Q17', 'src/sillok/_probe.py : MCP SDK import'],
    mutate: (dir) => {
      edit(dir, 'docs/open-questions.md', (t) => t.replace('— **해결 → D42–D46.**', ''))
      write('src/sillok/_probe.py', 'from mcp import server' + NL)(dir)
    },
  },
  {
    // 반대 방향. 닫힌 단계의 표면은 통과해야 한다 (09b · 10b · 11b 와 같은 이유).
    id: '12b 8단계 MCP import 는 이제 통과한다',
    expect: 'pass',
    mutate: write('src/sillok/_probe.py', 'from mcp import server' + NL),
  },
  {
    // CLI 분기도 8단계를 안다 (D45). Q 를 다시 열어 그 분기가 살아 있는지 본다.
    id: '12c Q17 을 다시 열면 CLI mcp 가 막힌다',
    expect: 'fail',
    mentions: ['8단계', 'Q17', 'CLI mcp', 'src/sillok/_probe.py'],
    mutate: (dir) => {
      edit(dir, 'docs/open-questions.md', (t) => t.replace('— **해결 → D42–D46.**', ''))
      write('src/sillok/_probe.py', 'sub.add_parser("mcp")' + NL)(dir)
    },
  },
  {
    // **9단계는 표면 매핑이 아예 없었다.** 라우트도 CLI 도 아니라서다 — Q32 가 열려 있어도
    // 게이트가 막을 것을 못 찾았고, 그래서 9단계 게이트 문장은 강제되지 않는 채였다.
    // 표면은 `kb_query_logs` 에 **쓰는** SQL 이다 (D48–D52).
    id: '12d Q32 를 다시 열면 9단계 질의 원장 기록이 막힌다',
    expect: 'fail',
    mentions: ['9단계', 'Q32', 'kb_query_logs 기록', 'src/sillok/_probe.py'],
    mutate: (dir) => {
      edit(dir, 'docs/open-questions.md', (t) => t.replace('— **해결 → D48–D52**', ''))
      write('src/sillok/_probe.py', 'cur.execute("INSERT INTO kb_query_logs (project) VALUES (%s)")' + NL)(dir)
    },
  },
  {
    // 대조군. **Q 가 닫혀 있으면 같은 표면이 통과해야 한다** — 새 분기가 무조건 울면
    // 12d 가 붉은 이유가 Q 때문인지 분기 때문인지 구분되지 않는다.
    //
    // **읽기(SELECT)와 쓰기(INSERT)를 가르는 것은 여기서 잠그지 못한다.** `service.py` 자신이
    // `INSERT INTO kb_query_logs` 를 갖고 있어, Q32 를 다시 열면 probe 가 무엇이든 그 파일이
    // 먼저 운다 — 13–16 이 걸렸던 바로 그 자리다. 정규식이 INSERT 만 보는 것은 코드로 읽는다.
    id: '12e Q32 가 닫혀 있으면 질의 원장 기록은 통과한다',
    expect: 'pass',
    mutate: write(
      'src/sillok/_probe.py',
      'cur.execute("INSERT INTO kb_query_logs (project) VALUES (%s)")' + NL
    ),
  },
  {
    // **`_probe.py` 가 인용되는지까지 본다.** api.py 가 이미 같은 7단계 경로를 갖고 있어
    // Q19 만 다시 열어도 실패 줄이 나온다 — 그러면 이 문법을 파싱하지 못해도 초록이다.
    // 13–16 이 잠그는 것은 **문법**이지 Q 가 아니다 (09 도 같은 이유로 파일을 본다).
    id: '13 APIRouter(prefix) + 상대 경로',
    expect: 'fail',
    mentions: ['7단계', 'Q19', '/v1/files', 'src/sillok/_probe.py'],
    mutate: (dir) => {
      // Q19 를 다시 열면 7단계 표면이 전부 막힌다 (같은 단계의 Q 하나만 열려도 막는다).
      edit(dir, 'docs/open-questions.md', (t) => t.replace(' — **해결 → D36**', ''))
      write(
        'src/sillok/_probe.py',
        'router = APIRouter(prefix="/v1")' + NL + NL + '@router.get("/files")' + NL + 'def s(): pass' + NL
      )(dir)
    },
  },
  {
    // /v1/search/* 는 6단계라 이제 안 막힌다. 같은 문법을 아직 막힌 단계로 옮긴다.
    id: '14 include_router(prefix=) + 상대 경로',
    expect: 'fail',
    mentions: ['7단계', 'Q19', '/v1/docs/proposals', 'src/sillok/_probe.py'],
    mutate: (dir) => {
      // Q19 를 다시 열면 7단계 표면이 전부 막힌다 (같은 단계의 Q 하나만 열려도 막는다).
      edit(dir, 'docs/open-questions.md', (t) => t.replace(' — **해결 → D36**', ''))
      write(
        'src/sillok/_probe.py',
        'app.include_router(r, prefix="/v1")' + NL + NL + '@r.post("/docs/proposals")' + NL + 'def s(): pass' + NL
      )(dir)
    },
  },
  {
    id: '15 path= 키워드 인자',
    expect: 'fail',
    mentions: ['7단계', 'Q19', '/v1/events/', 'src/sillok/_probe.py'],
    mutate: (dir) => {
      // Q19 를 다시 열면 7단계 표면이 전부 막힌다 (같은 단계의 Q 하나만 열려도 막는다).
      edit(dir, 'docs/open-questions.md', (t) => t.replace(' — **해결 → D36**', ''))
      write('src/sillok/_probe.py', '@app.get(path="/v1/events/1")' + NL + 'def s(): pass' + NL)(dir)
    },
  },
  {
    id: '16 add_api_route',
    expect: 'fail',
    mentions: ['7단계', 'Q19', '/v1/files', 'src/sillok/_probe.py'],
    mutate: (dir) => {
      // Q19 를 다시 열면 7단계 표면이 전부 막힌다 (같은 단계의 Q 하나만 열려도 막는다).
      edit(dir, 'docs/open-questions.md', (t) => t.replace(' — **해결 → D36**', ''))
      write('src/sillok/_probe.py', 'app.add_api_route("/v1/files", h)' + NL)(dir)
    },
  },
  {
    // **Q 가 다 닫힌 뒤로 이 케이스는 공허했다** (감사 F114) — 열린 Q 가 없으면 무엇을 써도 통과한다.
    // 그래서 Q19·Q6 를 다시 연다. 그러면 진짜 src(api.py·cli.py)가 먼저 울어 종료 코드로는 못 가르므로
    // **probe 가 인용되지 않는지**를 본다 (`absent`). 같은 주입을 주석 거르기 없이 돌리면 인용된다 — 17b.
    id: '17 주석에만 있는 경로는 잡지 않는다',
    expect: 'fail',
    mentions: ['7단계', 'Q19', '5단계', 'Q6'],
    absent: ['src/sillok/_probe.py'],
    mutate: (dir) => {
      edit(dir, 'docs/open-questions.md', (t) => t.replace(' — **해결 → D36**', '').replace(' — **해결 → D30**', ''))
      write('src/sillok/_probe.py', '# 7단계에서 @app.get("/v1/files") 를 붙인다' + NL + 'X = "/v1/ingest"' + NL)(dir)
    },
  },
  {
    // 17 의 `absent` 가 무는지. 게이트의 주석 거르기를 꺼서 같은 주입을 돌리면 probe 가 인용돼야 한다 —
    // 아니면 17 은 주석을 거르는 것이 아니라 probe 를 아예 못 읽는 것을 보고 있다 (71 과 같은 형태의 메타).
    id: '17b 주석 거르기를 끄면 주석 속 경로가 인용된다',
    expect: 'fail',
    mentions: ['src/sillok/_probe.py', '/v1/files'],
    mutate: (dir) => {
      edit(dir, CHECKER, (s) => s.replace(".filter((line) => !/^\\s*#/.test(line))", '.filter(() => true)'))
      edit(dir, 'docs/open-questions.md', (t) => t.replace(' — **해결 → D36**', ''))
      write('src/sillok/_probe.py', '# 7단계에서 @app.get("/v1/files") 를 붙인다' + NL)(dir)
    },
  },
  {
    id: '19 §7 게이트 문장을 통째로 지우면 운다',
    expect: 'fail',
    // "문장을 하나도 찾지 못했다" 를 콕 집는다. 단계별 메시지만 남아도 통과하면 안 된다.
    mentions: ['문장을 하나도 찾지 못했다'],
    mutate: (dir) =>
      edit(dir, 'docs/plan.md', (s) =>
        // 접두사 `남은` 은 붙였다 뗐다 한다 (열린 Q 가 0 이 되면서 뗐다). 그 낱말에 매달지 않는다.
        s.replace(/공백은 단계별로 걸린다 —[\s\S]*?필요하다\./, '공백이 있다.')
      ),
  },
  {
    id: '20 한 단계 절만 지워도 운다',
    expect: 'fail',
    mentions: ['5단계 게이트 문장이 없다'],
    mutate: (dir) =>
      edit(dir, 'docs/plan.md', (s) => s.replace(', 5단계 전에 Q6·Q7·Q10', '')),
  },

  // --- 검사 10: 산문에 박힌 테스트 수치 ---
  {
    id: '21 산문 속 "N passed"',
    expect: 'fail',
    mentions: ['테스트 수치', 'passed'],
    mutate: append('docs/spec.md', '\n검사 결과는 42 passed 였다.\n'),
  },
  {
    id: '22 산문 속 "skip 0"',
    expect: 'fail',
    mentions: ['테스트 수치'],
    mutate: append('docs/spec.md', '\n머지 근거는 skip 0 이었다.\n'),
  },
  {
    id: '23 백틱 안 수치는 이력이므로 잡지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', '\n당시 수치는 `42 passed, 7 skipped` 였다.\n'),
  },
  {
    // 백틱 둘로 연 스팬(`` ` ``)을 백틱 하나짜리 정규식으로 지우면 스팬 사이의 산문까지 지워졌다 (2026-12-09 재리뷰).
    id: '23h 백틱 여럿으로 연 스팬 사이의 산문 수치도 잡는다',
    expect: 'fail',
    mentions: ['테스트 수치'],
    mutate: append('docs/spec.md', NL + '`` ` `` 검사 결과는 42 passed 였다 `x`.' + NL),
  },
  {
    id: '23b 산문 속 "N skipped" (passed 없이)',
    expect: 'fail',
    mentions: ['테스트 수치', 'skipped'],
    mutate: append('docs/spec.md', '\n그때는 7 skipped 였다.\n'),
  },
  {
    id: '23c 산문 속 "N종 통과"',
    expect: 'fail',
    mentions: ['테스트 수치'],
    mutate: append('docs/spec.md', '\n검사는 26종 통과했다.\n'),
  },
  {
    id: '23d 숫자 없는 "통과" 는 잡지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', '\n배치 검증 통과가 전제다.\n'),
  },
  {
    // 단위를 선택으로 두면 이런 정상 문장이 전부 붉은불이 된다.
    id: '23e 단위 없는 "단계 2 통과" · 날짜 · Q번호는 잡지 않는다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      '\n단계 2 통과가 조건이다. 2026-08-31 통과였고 Q26 통과로 적었다.\n'
    ),
  },

  // --- 검사 11: 폐기된 문구 ---
  {
    id: '24 폐기 문구가 문서에 되살아나면 운다',
    expect: 'fail',
    mentions: ['폐기된 문구', '같은 구조다'],
    mutate: append('docs/spec.md', '\n예전에는 같은 구조다 라고 적었다.\n'),
  },
  {
    id: '25 폐기 문구가 코드 주석에 되살아나도 운다',
    expect: 'fail',
    mentions: ['폐기된 문구'],
    mutate: write('src/sillok/_probe.py', '# 업무 라우트는 아직 없다\n'),
  },
  {
    // D32 가 CONFLICT 의 첫 발신자를 만들었다. 옛 문구가 어딘가에 되살아나면 계약이 갈라진다.
    id: '25b D32 가 폐기한 CONFLICT 문구',
    expect: 'fail',
    mentions: ['폐기된 문구', 'D32'],
    mutate: append('docs/spec.md', NL + 'CONFLICT 는 예약. v1은 발신하지 않는다.' + NL),
  },
  {
    // D47. 가상환경은 우리 문서가 아니다 — 서드파티의 끊긴 링크로 게이트가 붉어졌던 자리다.
    // 복사본에는 .venv 가 없으므로 여기서 만들어 넣는다.
    id: '25e .venv 안의 깨진 링크는 무시한다',
    expect: 'pass',
    mutate: (dir) => {
      mkdirSync(join(dir, '.venv/pkg'), { recursive: true })
      writeFileSync(
        join(dir, '.venv/pkg/NOTICE.md'),
        '# 서드파티' + NL + '[없는 파일](../../License.txt)' + NL,
        'utf8'
      )
    },
  },
  {
    // 그 건너뛰기가 실제로 무는지. 목록에서 .venv 를 빼면 같은 주입이 붉어져야 한다.
    id: '25f 건너뛰기를 끄면 그 링크가 걸린다',
    expect: 'fail',
    mentions: ['끊긴 링크'],
    mutate: (dir) => {
      mkdirSync(join(dir, '.venv/pkg'), { recursive: true })
      writeFileSync(
        join(dir, '.venv/pkg/NOTICE.md'),
        '# 서드파티' + NL + '[없는 파일](../../License.txt)' + NL,
        'utf8'
      )
      edit(dir, 'scripts/check-layout.mjs', (s) => s.replace("'.venv', ", ''))
    },
  },
  {
    // 7단계가 구현되면서 낡은 문장. 6단계에서 이미 한 번 난 부류라 문구마다 등록한다.
    id: '25c 7단계가 폐기한 "아직 404" 문구',
    expect: 'fail',
    mentions: ['폐기된 문구', 'get_file'],
    mutate: append('docs/spec.md', NL + '아직이다 — 그 경로는 정직하게 404다' + NL),
  },
  {
    // 영문 README 만 낡는 부류. 한국어 쪽을 고치고 저쪽을 잊는 것이 실제로 났다.
    id: '25d 영문 README 의 폐기 문구',
    expect: 'fail',
    mentions: ['폐기된 문구', 'those routes honestly return 404'],
    mutate: append('docs/spec.md', NL + 'Not yet — those routes honestly return 404' + NL),
  },
  {
    // D72 가 폐기한 MIT 선언. 바늘이 둘이라 케이스도 둘이다 — 한 케이스에 둘을 넣으면
    // 한 바늘이 죽어도 다른 바늘이 울어 초록이 된다.
    // **메타는 M3 가 이미 덮는다** — 새 검사가 아니라 검사 11 의 새 항목이다.
    id: '25i D72 가 폐기한 MIT 라이선스 절이 되살아나면 운다',
    expect: 'fail',
    mentions: ['폐기된 문구', '[MIT](LICENSE)'],
    mutate: (dir) =>
      edit(dir, 'README.md', (t) => t.replace('[Apache-2.0](LICENSE).', '[MIT](LICENSE).')),
  },
  {
    id: '25j D72 가 폐기한 MIT 배지가 한국어 README 에 되살아나면 운다',
    expect: 'fail',
    mentions: ['폐기된 문구', 'License-MIT'],
    mutate: (dir) =>
      edit(dir, 'README.ko.md', (t) =>
        t.replace('License-Apache--2.0-blue', 'License-MIT-yellow')
      ),
  },
  // 2026-12-08 문서 불일치 일괄 (감사 로드맵 7단계). 바늘마다 케이스 하나 — 25i·25j 와 같은 이유다.
  // 주입은 **고친 자리에 옛 문장을 그대로 되돌린다.** 바늘이 옛 문장과 글자가 다르면 되돌려도
  // 검사가 물지 않아 이 케이스가 불일치로 붉어진다. 메타는 M3 가 덮는다 — 검사 11 의 새 항목이다.
  ...[
    ['25k', 'docs/service-and-mcp.md', '사람용 UI는 이 HTTP API만 호출하고, MCP 도구는 같은 Service 함수를 인프로세스로 부른다 (D45·D46).', 'MCP와 사람용 UI는 이 HTTP API만 호출한다.', 'MCP와 사람용 UI는 이 HTTP API만 호출한다'],
    ['25l', 'CLAUDE.md', '사람용 UI는 HTTP API만 부르고 MCP 도구는 Service 함수를 인프로세스로 부른다 (D45·D46).', '둘 다 Service의 HTTP API만 호출하고,', '둘 다 Service의 HTTP API만 호출하고'],
    // 25m·25n 의 주입 자리는 2026-12-15 README 축소(`Check status` 절 삭제) 뒤 `kb_status` 약속 줄로 옮겼다 — 옛 문장이 되살아나는 자리는 그 사실을 말하는 줄이다.
    ['25m', 'README.md', 'A label Sillok has never seen shows zeros, not `NOT_FOUND`.', 'Asking for a label you never indexed returns an empty result,', 'Asking for a label you never indexed returns an empty result'],
    ['25n', 'README.ko.md', '한 번도 본 적 없는 라벨은 `NOT_FOUND`가 아니라 0을 보입니다.', '색인하지 않은 라벨을 물으면 빈 결과가 돌아오고,', '색인하지 않은 라벨을 물으면 빈 결과가'],
    ['25o', 'README.md', 'The documentation gate. It reads code and config too, so a code-only change can fail it', 'The documentation gate. Independent of the code', 'documentation gate. Independent of the code'],
    ['25p', 'README.ko.md', '문서 게이트. 코드·설정도 읽어 코드만 바꿔도 실패할 수 있다', '문서 게이트. 코드와 무관하다', '문서 게이트. 코드와 무관하다'],
    ['25q', 'docs/service-and-mcp.md', '17 KiB 이하는 두 자리 모두 봉투였다.', '(큰 헤더 자체는 여기 해당하지 않는다 — 64KB 헤더도 봉투로 응답하는 것을 실측했다.)', '64KB 헤더도 봉투로'],
    ['25r', 'docker-compose.yml', '생략하면 Dockerfile 의 마지막 스테이지가 구워진다', '생략하면 마지막 스테이지(test)가 구워진다', '마지막 스테이지(test)'],
    ['25s', 'adr/0001-v1-stack-decisions.md', '그 자동화는 Q25 가 제안한 표면이고', '그 자동화는 D25 가 제안한 표면이고', 'D25 가 제안한'],
    ['25t', 'docs/open-questions.md', '해결됐어도 지우지 않는다 ([plan.md](plan.md) §7)', '해결됐어도 지우지 않는다 (D22)', '해결됐어도 지우지 않는다 (D22)'],
    ['25v', 'docs/spec.md', '사람용 UI는 HTTP만 호출하고, MCP 도구는 [2] 함수를 인프로세스로 부른다 (D45·D46).', 'MCP와 사람용 UI는 HTTP만 호출한다.', 'MCP와 사람용 UI는 HTTP만 호출한다'],
    ['25w', 'README.md', '  A human UI goes through the HTTP API;', '  MCP and any human UI must go through the HTTP API;', 'MCP and any human UI must go through the HTTP API'],
    ['25x', 'README.ko.md', '사람용 UI는 HTTP API를 거치고,', 'MCP와 사람용 UI는 HTTP API를 통해야 하고,', 'MCP와 사람용 UI는 HTTP API를 통해야'],
    ['25u', 'CLAUDE.md', '409(D32 동시 ingest · D38 `base_hash` 불일치)', '409(D32: 같은 project 의 동시 ingest)', '409(D32: 같은 project 의 동시 ingest)'],
  ].map(([id, rel, now, before, needle]) => ({
    id: `${id} 7단계가 고친 ${rel} 의 옛 문장이 되살아나면 운다`,
    expect: 'fail',
    mentions: ['폐기된 문구', needle],
    mutate: (dir) => edit(dir, rel, (t) => t.replace(now, before)),
  })),
  // 2026-12-10 T절(Q44–Q47)을 열면서 둔 현재형 셋(25y·25z·25za)은 같은 날 D80 이 Q47 을 닫아 다시 참이 됐다 — 등록과 함께 뺐다.
  // 같은 날 U절(Q48)이 열려 그 셋을 25zb–25zd 로 다시 뒀고, 2026-12-16 부터는 검사 26 이 그 자리를 운다.
  // 2026-12-19 D85 가 Q48 을 닫아 그 옛 문장이 다시 참이 됐다 — 25zb–25zd 를 뺐다. 닫힌 Q 를 열렸다고 하는 쪽은 149a 가 운다.
  // 검사 26 — `열린 Q 는 …` 현재형이 open-questions.md 의 열린 집합과 맞는가 (2026-12-16, Grok 설계 판정).
  // 정해진 두 꼴(빈 꼴 · 목록 꼴)만 본다. CLAUDE.md 의 두 현재형 문장이 닻이다 — 문장이 바뀌면 닻이 없다고 운다.
  // 접기(강조 · 링크 글 · 방아쇠 안 줄 나눔 · NBSP)는 케이스마다 다른 번호를 적어 메시지가 갈리게 한다 — 한 케이스에 섞으면
  // 접은 뒤 같은 메시지라 접기 하나가 죽어도 초록이었다 (#125 2차 리뷰 실측).
  ...[
    {
      // D85 가 Q48 을 닫기 전(2026-12-19 앞)의 두 문장을 되살린다.
      id: '149a Q48 이 닫혔는데 CLAUDE.md 가 Q48 하나가 열려 있다고 하면 운다',
      mentions: ['"열린 Q 는 U절의 Q48 하나다"', '열린 Q: 없다', '"열린 질문은 U절의 Q48 하나다"'],
      mutate: (dir) =>
        edit(dir, 'CLAUDE.md', (t) =>
          anchored(
            anchored(t, '**열린 Q 는 없다**', '**열린 Q 는 U절의 Q48 하나다**'),
            '**지금 열린 질문은 하나도 없다**',
            '**지금 열린 질문은 U절의 Q48 하나다**',
          ),
        ),
    },
    {
      id: '149b 새 Q 가 열렸는데 CLAUDE.md 가 열린 Q 가 없다고 하면 운다',
      mentions: ['"열린 Q 는 없다" — 열린 Q 가 없다는데 docs/open-questions.md 의 열린 Q: Q70', '"열린 질문은 하나도 없다" — 열린 Q 가 없다는데'],
      mutate: append('docs/open-questions.md', NL + '**Q70. 시험 항목.**' + NL),
    },
    {
      id: '149c 적은 번호와 센 수가 다르면 운다',
      mentions: ['적은 Q 는 1개, 센 수는 "둘"'],
      mutate: (dir) => edit(dir, 'CLAUDE.md', (t) => anchored(t, '**열린 Q 는 없다**', '**열린 Q 는 U절의 Q48 둘이다**')),
    },
    {
      id: '149i 같은 Q 를 두 번 적어 수를 맞추면 운다',
      mentions: ['"열린 Q 는 U절의 Q48·Q48 둘이다" — 같은 Q 를 두 번 적었다'],
      mutate: (dir) => edit(dir, 'CLAUDE.md', (t) => anchored(t, '**열린 Q 는 없다**', '**열린 Q 는 U절의 Q48·Q48 둘이다**')),
    },
    {
      id: '149e 두 문장 중 하나만 낡아도 운다 — 닫힌 Q47 을 열렸다고 하면',
      mentions: ['"열린 질문은 U절의 Q47 하나다"', '열린 Q: 없다'],
      mutate: (dir) => edit(dir, 'CLAUDE.md', (t) => anchored(t, '**지금 열린 질문은 하나도 없다**', '**지금 열린 질문은 U절의 Q47 하나다**')),
    },
    {
      // 닻 — 두 문장이 모두 사라지면 검사 26 이 볼 문장이 없어 조용히 빈다(검사 9 의 `0 === 0` 과 같은 자리).
      id: '149d CLAUDE.md 에서 열린 Q 현재형이 모두 사라지면 운다',
      mentions: ['CLAUDE.md : 정해진 꼴', '열린 Q 현재형이 하나도 없다'],
      mutate: dropBoth,
    },
    {
      // `하나 이상` 만 보던 판은 둘째 문장이 꼴 밖의 거짓으로 바뀌어도 통과했다 (#125 3차 리뷰).
      id: '149o CLAUDE.md 의 현재형 하나가 정해진 꼴을 벗어나면 운다',
      mentions: ['CLAUDE.md : "열린 질문은 T절의 Q47 하나뿐이다" — CLAUDE.md 의 열린 Q 현재형은 정해진 꼴'],
      mutate: (dir) => edit(dir, 'CLAUDE.md', (t) => anchored(t, '**지금 열린 질문은 하나도 없다**', '**지금 열린 질문은 T절의 Q47 하나뿐이다**')),
    },
    {
      // 149o 는 꼴 밖 갈래만 친다. 끝(…다)을 찾지 못하는 갈래는 다른 문장이 닻을 채워 주면 조용히 지나갔다 (#125 4차 리뷰).
      id: '149r CLAUDE.md 의 현재형이 빈 줄로 끊겨 끝을 찾지 못해도 운다',
      mentions: ['CLAUDE.md : "열린 질문은" — CLAUDE.md 의 열린 Q 현재형은 정해진 꼴'],
      mutate: (dir) =>
        edit(dir, 'CLAUDE.md', (t) => anchored(t, '**지금 열린 질문은 하나도 없다**', '**지금 열린 질문은**' + NL + NL + '**U절의 Q47 하나다**')),
    },
    {
      id: '149p HTML 주석 속 문장은 닻을 채우지 못한다',
      mentions: ['열린 Q 현재형이 하나도 없다'],
      mutate: (dir) => {
        dropBoth(dir)
        append('CLAUDE.md', NL + '<!-- 열린 Q 는 U절의 Q48 하나다 -->' + NL)(dir)
      },
    },
    {
      id: '149k 강조 표시를 걷고 읽는다',
      mentions: ['"열린 Q 는 Q1 하나다" — docs/open-questions.md 의 열린 Q: 없다'],
      mutate: append('docs/spec.md', NL + '**열린 Q** 는 Q1 하나다.' + NL),
    },
    {
      id: '149l 링크는 글만 읽는다',
      mentions: ['"열린 Q 는 Q2 하나다" — docs/open-questions.md 의 열린 Q: 없다'],
      mutate: append('docs/spec.md', NL + '[열린 Q](open-questions.md) 는 [Q2](open-questions.md) 하나다.' + NL),
    },
    {
      id: '149m 방아쇠 안의 줄 나눔(인용 표지 포함)을 공백으로 읽는다',
      mentions: ['"열린 Q 는 Q3 하나다" — docs/open-questions.md 의 열린 Q: 없다'],
      mutate: append('docs/spec.md', NL + '> 지금 열린' + NL + '> Q 는 Q3 하나다.' + NL),
    },
    {
      id: '149n 겹친 공백과 NBSP 를 공백 하나로 읽는다',
      mentions: ['"열린 Q 는 Q4 하나다" — docs/open-questions.md 의 열린 Q: 없다'],
      mutate: append('docs/spec.md', NL + '열린  Q' + String.fromCharCode(0xa0) + '는 Q4 하나다.' + NL),
    },
  ].map((c) => ({ ...c, expect: 'fail' })),
  {
    // 정해진 꼴 밖의 문장은 보지 않는다 — 참 · 이력 · 다른 꼴 모두. 거짓인 다른 꼴(`Q47 하나가 있습니다`)도 지나간다:
    // 그 꼴은 이 검사의 범위 밖이고 읽는 감사의 몫이다(conventions). 여기 넣은 것은 이 검사가 물면 헛경보인 문장들이다.
    id: '149h 정해진 꼴 밖의 문장 · 과거형 · 코드 스팬 · 펜스 · HTML 주석 안의 열린 Q 문장은 물지 않고, 꼴 안의 참 문장(인용 · 합쇼체 · 링크 · 줄 나눔)은 통과한다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL + '> 그날 이 파일에 열린 항목은 다시 하나도 없었다.' + NL +
        NL + '그 뒤 열린 질문은' + NL + '**하나도** 없다.' + NL +
        NL + '> 열린 Q 는 지금 없다.' + NL +
        NL + '`열린 Q 는 Q47 하나다`' + NL +
        NL + '그때 열린 질문은 D80 으로 모두 닫혔다.' + NL +
        NL + '그날 열린 Q 는 D80 이 다 닫았다.' + NL +
        NL + '열린 질문은 어디에 적나? open-questions.md 에 적는다.' + NL +
        NL + '열린 질문은 Q48밖에 없습니다.' + NL +
        NL + '열린 Q가 막는 단계는 하나도 없다.' + NL +
        NL + '열린 질문이 없으면 다음 단계로 넘어간다.' + NL +
        NL + '열린 질문은 없습니다.' + NL +
        NL + '열린 Q 는 [하나도](open-questions.md) 없다.' + NL +
        NL + '<!-- 열린 Q 는 Q47 하나다 -->' + NL +
        NL + '```text' + NL + '열린 Q 는 Q47 하나다' + NL + '```' + NL
    ),
  },
  {
    // 가운뎃점 앞뒤의 공백은 이 저장소 산문의 버릇이다. `과` · 범위 꼴은 꼴 밖이라 보지 않는다 (#125 3차 리뷰 m1).
    id: '149q 열린 Q 가 둘일 때 띄운 가운뎃점 목록은 참으로 읽고, 과 · 범위 꼴은 물지 않는다',
    expect: 'pass',
    mutate: (dir) => {
      edit(dir, 'docs/open-questions.md', (t) =>
        anchored(anchored(t, '`sillok` 이다.** — **해결 → D80**', '`sillok` 이다.**'), '해시 줄은 같다.** — **해결 → D85**', '해시 줄은 같다.**'),
      )
      edit(dir, 'CLAUDE.md', (t) =>
        anchored(
          anchored(t, '**열린 Q 는 없다**', '**열린 Q 는 Q47 · Q48 둘이다**'),
          '**지금 열린 질문은 하나도 없다**',
          '**지금 열린 질문은 Q47 · Q48 둘이다**',
        ),
      )
      append('docs/spec.md', NL + '열린 Q 는 Q47ㆍQ48 둘이다.' + NL + NL + '열린 Q 는 Q47 과 Q48 둘이다.' + NL + NL + '열린 Q 는 Q47–Q48 둘이다.' + NL)(dir)
    },
  },
  {
    // 2026-09-06 감사가 고친 넷의 **대조군**. 넷 다 문맥에 따라 참이 되므로 RETIRED 에 넣지 않았다.
    // 그래서 이 넷은 통과해야 한다 — 누가 다시 등록하면 여기가 붉어져 거짓 양성을 드러낸다.
    // **문자열은 등록될 바늘과 글자까지 같아야 한다.** 앞선 판에서 링크 href 를 `plan.md` 로
    // 바꿨더니 셋째 바늘의 카나리가 조용히 끊겼다 (Grok 재검토). `../docs/plan.md` 는
    // docs/ 안에서도 해석되므로 검사 4 는 통과한다.
    // 이 케이스는 검사 11 이 **살아 있는지**는 잠그지 않는다 — 그쪽은 주입 24·25 와 메타 M3 다.
    id: '25g 문맥에 따라 참이 되는 넷은 물지 않는다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL +
        '미해결 설계 질문은 없다.' +
        NL +
        'Open design questions are tracked in that file.' +
        NL +
        'v1 완료 조건의 기록은 [plan.md](../docs/plan.md) §9 다.' +
        NL +
        '이벤트 셋이 0 이 됐고 종료 코드는 전부 0 이 아니었다 — 가드는 1 을 냈다.' +
        NL
    ),
  },
  {
    // D34 는 확장을 선언만 하고 쓰지 않기로 정했다. 검사가 없으면 다음 사람이 조용히 쓴다.
    // 인덱스가 실제로 들어올 자리는 migrations/ 라 거기까지 본다.
    id: '26b migrations 에 trgm 인덱스가 들어오면 운다',
    expect: 'fail',
    mentions: ['pg_trgm 은 v1 미사용', 'gin_trgm_ops'],
    mutate: write('migrations/900_probe.sql', 'CREATE INDEX x ON t USING gin (c gin_trgm_ops);' + NL),
  },
  {
    id: '26c src 에 trgm 유사도 함수가 들어와도 운다',
    expect: 'fail',
    mentions: ['pg_trgm 은 v1 미사용'],
    mutate: write('src/sillok/_probe.py', 'SQL = "select similarity(a,b)"' + NL),
  },
  {
    // **D34 §4 가 이름으로 적어 둔 셋인데 바늘 목록에 없었다** (2026-09-16 전수 대조).
    // 함수 이름은 눈에 띄지만 연산자는 안 띈다 — 그리고 `%` 의 경계는 SQL 이 아니라
    // 세션 GUC 라 같은 질의가 서버 설정에 따라 다른 집합을 돌려준다. 더 나쁜 쪽이 안 잡혔다.
    //
    // **생 SQL 에 심는다.** `.py` 에 이 형태를 심으면 psycopg 가 실행조차 못 하는 문자열을
    // 덫으로 삼는 것이다 — 그쪽의 진짜 형태는 26g 가 맡는다 (Grok 지적).
    id: '26d migrations 에 trgm 유사도 연산자가 들어오면 운다',
    expect: 'fail',
    mentions: ['pg_trgm 은 v1 미사용'],
    mutate: write('migrations/900_probe.sql', "SELECT 1 WHERE title % 'x';" + NL),
  },
  {
    // 줄바꿈으로 갈라 써도 잡는가. 정규식으로 바꾼 이유가 이것이다.
    id: '26h 줄을 넘겨 쓴 연산자도 운다',
    expect: 'fail',
    mentions: ['pg_trgm 은 v1 미사용'],
    mutate: write('migrations/900_probe.sql', "SELECT 1 WHERE title %" + NL + "      'x';" + NL),
  },
  {
    // `<%` 바늘에 자기 주입이 없었다 — 지워도 아무 케이스가 안 붉어졌다 (Grok 지적).
    id: '26i strict word_similarity 연산자도 운다',
    expect: 'fail',
    mentions: ['pg_trgm 은 v1 미사용', '<%'],
    mutate: write('migrations/900_probe.sql', "SELECT 1 WHERE title <% 'x';" + NL),
  },
  {
    // **대조군 둘.** `.py` 의 나머지 연산자와 옛 서식은 trgm 이 아니다.
    // 나무를 안 가르면 이 둘이 매일 붉어지고, 오탐이 검사를 죽인다.
    id: '26j 파이썬의 나머지 연산자와 옛 서식은 물지 않는다',
    expect: 'pass',
    mutate: write(
      'src/sillok/_probe.py',
      'def f(n):' + NL + '    if n % 2 == 0:' + NL + '        return "%s" % n' + NL
    ),
  },
  {
    // **`.py` 에서 진짜로 쓰이는 형태다.** psycopg 가 자리표시자와 함께 쓰는 리터럴 `%` 를
    // 이중으로 강제하므로, 생 SQL 의 `%` 를 찾는 바늘로는 이 자리를 못 본다 (실측).
    id: '26g src 의 이중 % 형 trgm 연산자도 운다',
    expect: 'fail',
    mentions: ['pg_trgm 은 v1 미사용'],
    mutate: write('src/sillok/_probe.py', 'SQL = "select 1 where title %% %(q)s"' + NL),
  },
  {
    id: '26e migrations 에 word_similarity 연산자가 들어와도 운다',
    expect: 'fail',
    mentions: ['pg_trgm 은 v1 미사용', '%>'],
    mutate: write('migrations/900_probe.sql', "SELECT 1 WHERE title %> 'x';" + NL),
  },
  {
    // **대조군.** 이 저장소의 `%` 는 전부 `%(name)s`·`%s` 다. 그 둘을 물면 게이트가
    // 매일 붉어지고 아무도 안 본다 — 오탐이 검사를 죽이는 길이다.
    id: '26f 파라미터 자리표시자는 물지 않는다',
    expect: 'pass',
    mutate: write(
      'src/sillok/_probe.py',
      'SQL = "select %(a)s, %s from t"' + NL + 'MSG = "본 %d · 바뀐 %d"' + NL
    ),
  },
  {
    // 단계가 하나 늘 때 세 문서 중 하나만 고치면 게이트가 초록인 채로 옛 단계를 말한다.
    // 실측으로 한 번 났다 — plan 과 CLAUDE 는 1–5, open-questions 는 1–6 이었다.
    // **1–5 로 주입하지 않는다.** 그 문자열은 RETIRED 에도 있어 검사 11 이 함께 운다 —
    // 검사 14 를 통째로 지워도 붉은불이 유지되고, 그러면 이 케이스는 아무것도 증명하지 않는다.
    id: '27b 단계 주장이 세 문서에서 어긋나면 운다',
    expect: 'fail',
    mentions: ['단계 주장이 어긋난다', 'docs/plan.md'],
    mutate: (dir) =>
      edit(dir, 'CLAUDE.md', (s) => s.replace(CLAIM_NOW, CLAIM_OFF)),
  },
  {
    id: '27c 그 문장이 사라져도 운다',
    expect: 'fail',
    mentions: ['문장이 없다'],
    mutate: (dir) =>
      edit(dir, 'docs/open-questions.md', (s) => s.replace(CLAIM_NOW, '')),
  },
  {
    // 가장 흔한 실수는 하나만 고치는 것이 아니라 **셋을 한 번에 틀리게 고치는 것**이다.
    // 일치만 보는 검사는 여기서 초록불을 준다. Q 게이트에서 N 을 유도하는 이유다.
    // 막는 Q 가 남아 있을 때는 사유가 "n단계를 막는 Q" 이고, 다 풀린 뒤에는
    // "하나도 남지 않았다" 다. 사유 문구를 박지 않는다 — 박으면 Q 가 닫힐 때마다 낡는다.
    id: '27d 셋이 사이좋게 틀린 단계를 말해도 운다',
    expect: 'fail',
    mentions: [`Q 게이트로는 1–${STAGE_NOW}단계다`, '문장이 아니라 Q 를 먼저 본다'],
    mutate: (dir) => {
      for (const f of ['docs/plan.md', 'CLAUDE.md', 'docs/open-questions.md']) {
        edit(dir, f, (s) => s.replaceAll(CLAIM_NOW, CLAIM_OFF))
      }
    },
  },
  {
    // 첫 개만 보면 위만 고치고 아래를 잊는 길이 열린다. 한 파일 안의 불일치도 결함이다.
    id: '27e 한 파일 안에서 두 벌이 갈리면 운다',
    expect: 'fail',
    mentions: ['한 파일 안에서 단계 주장이 갈린다'],
    mutate: append('docs/plan.md', NL + '옛 문장: 1–4단계를 이제 검증할 수 있다.' + NL),
  },
  {
    // 마지막 Q 가 닫히는 날 유도가 멈추면(예전 코드) 검사의 절반이 조용히 은퇴하고
    // "셋이 사이좋게 틀림" 이 다시 통과한다. Q17 이 닫히는 순간 — v1 이 끝나기 전이다.
    // Q 가 다 풀린 지금은 반대 방향으로 주입한다 — 주장을 한 단계 **내리면** 운다.
    // (예전에는 열린 Q 를 전부 닫아 주장이 낮은 것을 드러냈다. 이제는 그것이 기본 상태다.)
    id: '27g Q 가 다 풀렸는데 주장이 낮으면 운다',
    expect: 'fail',
    mentions: ['Q 게이트로는 1–10단계다', '막는 Q 가 하나도 남지 않았다'],
    mutate: (dir) => {
      for (const f of ['docs/plan.md', 'CLAUDE.md', 'docs/open-questions.md']) {
        edit(dir, f, (s) => s.replaceAll(CLAIM_NOW, claim(STAGE_NOW - 1)))
      }
    },
  },
  {
    // 마지막 단계를 §7 의 번호 목록에서 읽는다. 목록을 못 읽으면 N 을 정할 수 없는데
    // 조용히 넘기면 틀린 N 이 강요된다 — 파싱 실패 자체를 결함으로 본다 (Q 게이트와 같은 규칙).
    id: '27h §7 번호 목록이 어긋나면 운다',
    expect: 'fail',
    mentions: ['번호 목록을 읽지 못했다'],
    mutate: (dir) =>
      edit(dir, 'docs/plan.md', (t) => t.replace(NL + '9. `kb_query_logs` 기록', NL + '11. `kb_query_logs` 기록')),
  },
  {
    // 최대값과 개수만 보면 이것이 빠져나간다: 10 이 사라지고 9 가 둘이면
    // 개수도 최대값도 9 라서 이어져 보이는데, N 이 조용히 하나 작아진다.
    id: '27i §7 마지막 번호가 하나 내려가도 운다',
    expect: 'fail',
    mentions: ['번호 목록을 읽지 못했다'],
    mutate: (dir) =>
      edit(dir, 'docs/plan.md', (t) => t.replace(NL + '10. 스모크', NL + '9. 스모크')),
  },
  {
    // lastStep 은 **막힌 단계가 없을 때만** 쓰인다. 펜스만 주입하면 그 가지에 닿지 못하고
    // stripCode 를 빼도 초록이다 — 실측으로 확인했다. Q 를 전부 닫아 그 가지로 들어간 뒤에 본다.
    // 기대 메시지가 1–10 인 것이 요점이다: 펜스 안의 11 을 세면 1–11 이 되고 이 케이스가 운다.
    // 펜스 안의 `11.` 이 세어지면 게이트가 1–11 을 요구한다. 세지 않으므로 1–10 을 요구하고,
    // 주장을 1–11 로 올려 둔 이 복사본은 **그 차이 때문에** 운다.
    id: '27j §7 펜스 안의 번호는 마지막 단계로 세지 않는다',
    expect: 'fail',
    mentions: ['Q 게이트로는 1–10단계다'],
    mutate: (dir) => {
      edit(dir, 'docs/plan.md', (t) =>
        t.replace(NL + '10. 스모크', NL + '10. 스모크' + NL + NL + F3 + 'text' + NL + '11. 예시일 뿐이다' + NL + F3)
      )
      for (const f of ['docs/plan.md', 'CLAUDE.md', 'docs/open-questions.md']) {
        edit(dir, f, (s) => s.replaceAll(CLAIM_NOW, CLAIM_OFF))
      }
    },
  },
  {
    // 세 문서 밖의 네 번째 파일이 옛 단계를 말하는 부류. 필수는 셋이지만 검사는 셋에서 끝나지 않는다.
    id: '27k 세 문서 밖에서 옛 단계를 말해도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md', `Q 게이트로는 1–${STAGE_NOW}단계다`],
    mutate: append('docs/spec.md', NL + '옛 문장: ' + claim(4) + '.' + NL),
  },
  {
    // 펜스 안의 인용은 주장이 아니다. 빼지 않으면 예시 하나가 N 을 정한다.
    id: '27f 코드 펜스 안의 옛 문장은 주장으로 세지 않는다',
    expect: 'pass',
    mutate: append('CLAUDE.md', NL + F3 + 'text' + NL + '1–4단계를 이제 검증할 수 있다' + NL + F3 + NL),
  },
  {
    id: '26 문서에서 백틱으로 인용하는 것은 허용한다',
    expect: 'pass',
    // 왜 폐기했는지 적으려면 그 말을 써야 한다.
    mutate: append('docs/spec.md', '\n예전 문구 `같은 구조다` 는 쓰지 않는다.\n'),
  },

  // --- 검사 12: 루트 README* 의 front matter (D29) ---
  {
    id: '27 루트 README 에 front matter 가 되살아나면 운다',
    expect: 'fail',
    // 파일명만 인용하면 통과 출력의 색인 목록에도 있어 아무것도 증명하지 못한다.
    mentions: ['README.md : front matter 가 있다', 'D29'],
    mutate: prepend('README.md', FM),
  },
  {
    id: '28 한국어 사본도 같이 본다',
    expect: 'fail',
    mentions: ['README.ko.md : front matter 가 있다'],
    mutate: prepend('README.ko.md', FM),
  },
  {
    // 검사 12 의 다른 반쪽 — 루트 README* 가 하나도 색인되지 않으면 D9 의 패턴이 깨진 것이다 (D29).
    // **주입이 없어 그 가드를 지워도 하네스가 초록이었다** (감사 F069). 둘을 지우면 다른 검사(링크·도달성)도
    // 우니 종료 코드로는 못 가른다 — 그 가드의 문구를 요구한다.
    id: '28b 루트 README* 가 하나도 없으면 운다',
    expect: 'fail',
    mentions: ['루트 README* 가 색인 대상에 없다'],
    // 이름을 적지 않는다 — 셋째 README 가 생겨도 "하나도 없다" 를 그대로 만든다
    mutate: (dir) => {
      for (const f of readdirSync(dir)) if (/^README/i.test(f)) rmSync(join(dir, f), { force: true })
    },
  },
  {
    // 28b 는 파일을 지워 주입한다 — 가드가 D9 패턴(INCLUDE)과 묶였는지는 고정하지 못한다 (2026-12-09 리뷰 실측:
    // 가드가 md 목록만 보게 바꾸고 INCLUDE 에서 빼도 초록). 이것은 가드가 막으려던 바로 그 고장을 심는다.
    id: '28c 색인 패턴에서 루트 README* 가 빠지면 운다',
    expect: 'fail',
    mentions: ['루트 README* 가 색인 대상에 없다'],
    mutate: (dir) => edit(dir, CHECKER, (s) => s.replace('  isRootReadme,' + NL, '')),
  },
  {
    // 검사 3 에 뚫은 예외가 docs/** 까지 새면 이 케이스가 조용히 통과한다.
    // D29 가 만드는 유일한 새 실패 모드다.
    id: '29 docs 문서의 front matter 는 여전히 필수다',
    expect: 'fail',
    mentions: ['docs/spec.md : front matter 없음'],
    mutate: dropFM('docs/spec.md'),
  },
  {
    // GitHub 의 여는 울타리는 `---` 뒤 공백·탭을 허용한다. 좁게 잡으면 게이트는 통과하는데
    // 첫 화면에는 표가 뜬다 — 검사 12 가 막으려던 바로 그 상태다.
    id: '30 여는 울타리 뒤 공백이 붙어도 잡는다',
    expect: 'fail',
    mentions: ['README.md : front matter 가 있다'],
    mutate: prepend('README.md', FM.replace('---\n', '--- \n')),
  },
  {
    id: '31 선행 BOM 이 붙어도 잡는다',
    expect: 'fail',
    mentions: ['README.md : front matter 가 있다'],
    mutate: prepend('README.md', '﻿' + FM),
  },
  // 아래 둘은 **한 번에 하나씩만** 어긋나게 한다. 둘을 겹치면 어느 쪽 때문에
  // 통과했는지 고립되지 않아 한쪽 규칙이 느슨해져도 초록불이 유지된다.
  // GitHub 은 이 덩어리를 front matter 가 아니라 **수평선 + setext 헤딩**으로 렌더한다 — 그러면 검사 23 이
  // README 의 조각을 모르는 꼴로 운다. 그 울음은 이 케이스가 잠그는 것이 아니므로 README 의 조각 링크를
  // 바깥 주소로 돌려(검사 23 은 바깥 링크를 보지 않는다) **통과 대조군**으로 둔다. `fail` + `absent` 로 두면
  // 다른 검사가 잘못 울어도 초록이다 (2026-12-09 리뷰).
  {
    id: '32 빈 첫 줄이 앞서면 front matter 가 아니다 (GitHub 도 그렇다)',
    expect: 'pass',
    mutate: (dir) => {
      prepend('README.md', '\n' + FM)(dir)
      outwardFragments('README.md')(dir)
    },
  },
  {
    id: '33 네 줄표는 front matter 가 아니다 (GitHub 도 그렇다)',
    expect: 'pass',
    mutate: (dir) => {
      prepend('README.md', FM.replace('---\n', '----\n'))(dir)
      outwardFragments('README.md')(dir)
    },
  },

  // --- 주입이 없던 검사들. 통과 출력만 보고 살아 있다고 믿던 자리다 ---
  {
    // 검사 1. 이전 배치의 실제 실패 모드다 — D9 패턴에 걸리는 문서가 하나도 없는 상태.
    id: '34 색인 대상이 0개면 운다',
    expect: 'fail',
    mentions: ['색인 대상이 0개다'],
    mutate: remove('docs', 'adr', 'README.md', 'README.ko.md'),
  },
  {
    // 검사 2. 이름이 같으면 어디 있든 색인되면 안 된다 (docs/CLAUDE.md 같은 사본).
    id: '35 색인 밖 이름이 색인 경로에 나타나면 운다',
    expect: 'fail',
    mentions: ['색인 대상이 아니어야 하는데'],
    mutate: write('docs/CLAUDE.md', FM + '# 사본'),
  },
  {
    // 검사 2 의 다른 갈래. 있어야 할 파일이 사라진 것도 잡아야 한다.
    id: '36 색인 밖 파일이 아예 없어지면 운다',
    expect: 'fail',
    mentions: ['AGENTS.md 가 없다'],
    mutate: remove('AGENTS.md'),
  },
  {
    // 검사 3 의 taxonomy 갈래.
    id: '37 doc_type 이 taxonomy 밖이면 운다',
    expect: 'fail',
    mentions: ['taxonomy 밖'],
    mutate: (dir) => edit(dir, 'docs/spec.md', (t) => t.replace('doc_type: other', 'doc_type: 없는종류')),
  },
  {
    // 검사 3 의 status 갈래. doc_type 과 다른 enum 이라 따로 민다.
    id: '38 status 가 enum 밖이면 운다',
    expect: 'fail',
    mentions: ['가 enum 밖'],
    mutate: (dir) => edit(dir, 'docs/spec.md', (t) => t.replace('status: current', 'status: 없는상태')),
  },
  {
    // 검사 3 의 module 갈래. 값은 null 이어도 되지만 **키는 있어야 한다.**
    id: '39 module 키가 없으면 운다',
    expect: 'fail',
    mentions: ['module 키 없음'],
    mutate: (dir) => edit(dir, 'docs/spec.md', (t) => t.replace('module: null', '')),
  },
  {
    // 검사 5. 색인은 되는데 진입점에서 못 닿는 문서 — 고아다.
    id: '40 진입점에서 못 닿는 문서가 생기면 운다',
    expect: 'fail',
    mentions: ['도달 불가'],
    mutate: write('docs/orphan.md', FM + '# 고아'),
  },
  {
    // 검사 6. 재배선 전의 파일명이 되살아나는 것.
    id: '41 구 파일명 참조가 되살아나면 운다',
    expect: 'fail',
    mentions: ['구 파일명'],
    mutate: append('docs/spec.md', NL + '옛 이름 01-SPEC 을 다시 가리킨다.' + NL),
  },
  {
    // 검사 7 의 연속성 갈래. 번호가 끊기면 다른 문서의 참조가 조용히 허공을 가리킨다.
    id: '42 Q 번호가 끊기면 운다',
    expect: 'fail',
    mentions: ['번호가 연속되지 않는다'],
    mutate: (dir) => edit(dir, 'docs/open-questions.md', (t) => t.replace('**Q2. ', '**Q2 ')),
  },
  {
    // 검사 9 의 파싱 갈래. 문장은 있는데 못 읽으면 Q 게이트가 조용히 비어도 통과한다.
    id: '43 §7 게이트 문장을 읽지 못하면 운다',
    expect: 'fail',
    mentions: ['건만 읽었다'],
    mutate: (dir) => edit(dir, 'docs/plan.md', (t) => t.replace('9단계 전에 Q32', '9단계 전에 Q없음')),
  },
  {
    // 검사 15. 두 walk 의 목록이 갈라지는 것 — 정본은 ADR 이고 구현이 둘이다 (D47).
    id: '44 두 walk 의 건너뛰기 목록이 갈라지면 운다',
    expect: 'fail',
    mentions: ['건너뛰기 목록이 갈라졌다'],
    mutate: (dir) =>
      edit(dir, 'src/sillok/ingest.py', (t) => t.replace('".venv", "venv", ', '')),
  },
  {
    // 검사 16. 영문이 정본이고 한국어가 사본인데 그 둘을 대조하는 것이 없었다 (D27).
    id: '45 두 README 의 구조가 갈라지면 운다',
    expect: 'fail',
    mentions: ['두 README 의 구조가 갈라졌다'],
    mutate: append('README.ko.md', NL + '## 사본에만 있는 절' + NL),
  },
  {
    // 검사 17. 공개 저장소다 (D56). 지금까지 1회성 실측뿐이었다.
    id: '46 OpenAI 키 모양이 들어오면 운다',
    expect: 'fail',
    mentions: ['OpenAI 키 모양'],
    mutate: append('docs/spec.md', NL + 'sk-abcdefghijklmnop0123456789' + NL),
  },
  {
    id: '47 비밀이 든 DSN 이 들어오면 운다',
    expect: 'fail',
    mentions: ['비밀이 든 DSN'],
    mutate: append('docs/spec.md', NL + 'postgresql://sillok:hunter2@db:5432/sillok' + NL),
  },
  {
    // 검사 11·17 이 런북 산출물을 보지 않는가.
    // **실측으로 둘 다 게이트를 붉게 만들었다** — 옛 operations.md 가 복원할 때
    // 덤프를 이 디렉터리에 두라고 했는데 그 이벤트 본문에 폐기 문구가 있었고,
    // compose.override.yml 주석에 같은 문구를 넣으니 또 붉었다.
    // 지금 런북은 덤프를 저장소 밖에 둔다(D37) — 그 전의 작업 트리에 남은 덤프로 종료 코드 1 이면 안 된다.
    id: '67 원장 덤프의 폐기 문구는 물지 않는다',
    expect: 'pass',
    mutate: write('kb_events.sql', '-- 같은 구조다' + NL),
  },
  {
    id: '68 로컬 compose 오버라이드의 폐기 문구는 물지 않는다',
    expect: 'pass',
    mutate: write('compose.override.yml', '# 같은 구조다' + NL),
  },
  {
    // 대조군. 면제가 넓어져 **추적 문서까지** 놓치면 이 케이스가 붉어진다.
    id: '69 같은 문구가 추적 문서에 있으면 여전히 운다',
    expect: 'fail',
    mentions: ['폐기된 문구', 'docs/spec.md'],
    mutate: append('docs/spec.md', NL + '같은 구조다' + NL),
  },
  {
    // 검사 17 도 같은 면제를 쓴다. 덤프에 키 모양이 들어와도 게이트가 아니라
    // .gitignore 가 담당하는 층이다 (D56 의 셋 중 첫 층).
    id: '70 원장 덤프의 키 모양은 물지 않는다',
    expect: 'pass',
    mutate: write('kb_events.sql', '-- sk-abcdefghijklmnop0123456789' + NL),
  },
  {
    // 메타. **면제를 끄면 67 의 주입이 다시 물려야 한다** — 아니면 67·68·70 은
    // 면제가 일하는 것을 보는 게 아니라 그냥 초록인 것을 보는 공허한 케이스다.
    // META 배열은 `검사를 끄면 통과한다` 를 단언하는 형태라 방향이 반대여서 여기 둔다.
    id: '71 면제를 끄면 원장 덤프가 다시 물린다',
    expect: 'fail',
    mentions: ['폐기된 문구', 'kb_events.sql'],
    mutate: (dir) => {
      edit(dir, CHECKER, (s) => s.replace('    !RUNBOOK_ARTIFACTS(p) &&' + NL, ''))
      writeFileSync(join(dir, 'kb_events.sql'), '-- 같은 구조다' + NL, 'utf8')
    },
  },
  {
    // 같은 문자열이 tests/ 에 있으면 **울지 않는다.** 그 파일들은 redact_dsn 이
    // 그것을 가리는지 증명하려고 가짜 비밀을 일부러 담는다.
    id: '48 tests 의 가짜 DSN 은 울지 않는다',
    expect: 'pass',
    mutate: append('tests/test_config.py', NL + '# postgresql://sillok:hunter2@db:5432/sillok' + NL),
  },
  {
    id: '49 사설 키가 들어오면 운다',
    expect: 'fail',
    mentions: ['사설 키'],
    mutate: append('docs/spec.md', NL + '-----BEGIN RSA PRIVATE KEY-----' + NL),
  },
  {
    // 검사 17 의 대상은 커밋될 수 있는 파일 전부다 (D56, 2026-09-27). 확장자 허용 목록은
    // `Dockerfile` 의 `ENV`, 확장자 없는 키 파일, `.sh` 를 보지 않았다 (감사 F109, 실측).
    id: '78 Dockerfile 의 ENV 에 든 키도 운다',
    expect: 'fail',
    mentions: ['Dockerfile : OpenAI 키 모양'],
    mutate: append('Dockerfile', NL + 'ENV OPENAI_API_KEY=sk-abcdefghijklmnop0123456789' + NL),
  },
  {
    id: '79 확장자 없는 사설 키 파일도 운다',
    expect: 'fail',
    mentions: ['deploy/deploy_key : 사설 키'],
    mutate: (dir) => {
      mkdirSync(join(dir, 'deploy'), { recursive: true })
      writeFileSync(join(dir, 'deploy', 'deploy_key'), '-----BEGIN OPENSSH PRIVATE KEY-----' + NL, 'utf8')
    },
  },
  {
    id: '80 셸 스크립트의 비밀 DSN 도 운다',
    expect: 'fail',
    mentions: ['scripts/x.sh : 비밀이 든 DSN'],
    mutate: write('scripts/x.sh', 'psql postgresql://sillok:pa/hunter22@db:5432/sillok' + NL),
  },
  {
    // NUL 하나로 파일을 통째로 건너뛰면 키가 든 문서가 숨는다 (Grok 리뷰 BLOCKER). NUL 을 지우고 본다.
    id: '83 NUL 이 든 파일의 키도 운다',
    expect: 'fail',
    mentions: ['docs/note.md : OpenAI 키 모양'],
    mutate: write('docs/note.md', String.fromCharCode(0) + 'sk-abcdefghijklmnop0123456789' + NL),
  },
  {
    // Windows PowerShell 5.1 의 `>` 는 UTF-16LE 로 쓴다 — 글자 사이의 NUL 때문에 모양이 보이지 않았다 (리뷰 실측).
    id: '84 UTF-16 으로 쓴 파일의 키도 운다',
    expect: 'fail',
    mentions: ['envdump.txt : OpenAI 키 모양'],
    mutate: (dir) =>
      writeFileSync(
        join(dir, 'envdump.txt'),
        Buffer.concat([Buffer.from([0xff, 0xfe]), Buffer.from('OPENAI_API_KEY=sk-abcdefghijklmnop0123456789', 'utf16le')])
      ),
  },
  {
    // git 원천. 무시된 파일은 커밋되지 않으므로 보지 않는다 — walk 로 보면 키가 든 로컬 `.env` 하나가
    // 매번 게이트를 붉혔다(실측). expectOut 이 원천이 git 이었는지까지 잠근다 — walk 로 물러서면 이 케이스는 운다.
    id: '81 git 이 무시하는 .env 의 키는 보지 않는다',
    optional: true,   // git 이 없는 머신에서는 git init 을 할 수 없다
    expect: 'pass',
    expectOut: ['비밀 검사   git'],
    mutate: (dir) => {
      gitInit(dir)
      writeFileSync(join(dir, '.env'), 'OPENAI_API_KEY=sk-abcdefghijklmnop0123456789' + NL, 'utf8')
    },
  },
  {
    // 비밀이 든 DSN 은 `redact_dsn` 과 같은 규칙으로 자른다 — userinfo 는 마지막 `@` 앞이다. 한 줄 정규식은 첫 `@`
    // 앞이 두 글자인 `p@ssw0rd` 를 놓쳤다 (Grok 재검토).
    id: '87 첫 @ 앞이 짧은 암호의 DSN 도 운다',
    expect: 'fail',
    mentions: ['scripts/y.sh : 비밀이 든 DSN'],
    mutate: write('scripts/y.sh', 'psql postgresql://sillok:p@ssw0rd@db/sillok' + NL),
  },
  {
    // 사용자 자리에 `${…}` 가 있다고 암호까지 치환은 아니다 — 통째로 `${…}` 인 암호만 비켜 간다.
    id: '88 치환 옆의 진짜 암호도 운다',
    expect: 'fail',
    mentions: ['scripts/y.sh : 비밀이 든 DSN'],
    mutate: write('scripts/y.sh', 'psql postgresql://${USER}:SuperSecret@db/sillok' + NL),
  },
  {
    // `redact_dsn` 이 DSN 으로 보는 모양은 게이트도 본다 (SQLAlchemy 형식).
    id: '89 postgresql+드라이버 모양의 DSN 도 운다',
    expect: 'fail',
    mentions: ['scripts/z.py : 비밀이 든 DSN'],
    mutate: write('scripts/z.py', 'URL = "postgresql+psycopg://u:hunter22@h:5432/db"' + NL),
  },
  {
    // 닫히지 않은 `${` 는 치환이 아니라 글자다 — 치환으로 보면 뒤의 `:` 를 못 찾아 암호를 놓쳤다 (Grok 재검토).
    id: '91 닫히지 않은 치환 뒤의 암호도 운다',
    expect: 'fail',
    mentions: ['scripts/y.sh : 비밀이 든 DSN'],
    mutate: write('scripts/y.sh', 'psql postgresql://app${:SuperSecret@db/sillok' + NL),
  },
  {
    // 질의의 암호도 본다 — 면제된 userinfo(계약 값) 뒤의 `?password=` 가 숨었다. 키는 퍼센트 인코딩될 수 있다.
    id: '92 질의의 암호도 운다',
    expect: 'fail',
    mentions: ['scripts/y.sh : 비밀이 든 DSN'],
    mutate: write('scripts/y.sh', 'psql postgresql://sillok:sillok@db:5432/sillok?%70assword=SuperSecret' + NL),
  },
  {
    // `${P:-기본값}` 의 기본값에 진짜 암호를 적으면 그것은 값이다 (Grok 재검토).
    id: '93 치환 기본값에 적은 암호도 운다',
    expect: 'fail',
    mentions: ['scripts/y.sh : 비밀이 든 DSN'],
    mutate: write('scripts/y.sh', 'psql postgresql://sillok:${POSTGRES_PASSWORD:-SuperSecret}@db/sillok' + NL),
  },
  {
    // 대조군. 비켜 가는 것은 셋뿐이다 — 계약 값 `sillok`, 이미 가린 `***`, 통째로 `${…}` 이고 기본값이 없거나 그 둘인 치환.
    id: '90 계약 값·치환·가린 암호는 울지 않는다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL + 'postgresql://sillok:***@127.0.0.1:5432/sillok · postgresql://${U:-a}:${P:-sillok}@db/x · postgresql://u:${P}@db/x' + NL
    ),
  },
  {
    // 81 의 대조군. git 원천에서도 커밋될 수 있는 파일의 키는 운다.
    id: '82 git 원천에서도 추적될 수 있는 파일의 키는 운다',
    optional: true,   // git 이 없는 머신에서는 git init 을 할 수 없다
    expect: 'fail',
    mentions: ['Dockerfile : OpenAI 키 모양'],
    expectOut: ['비밀 검사   git'],
    mutate: (dir) => {
      gitInit(dir)
      edit(dir, 'Dockerfile', (t) => t + NL + 'ENV OPENAI_API_KEY=sk-abcdefghijklmnop0123456789' + NL)
    },
  },
  {
    // git 원천에서 런북 면제는 없다 — `git add -f` 로 강제 추적한 오버라이드는 커밋될 것이다 (리뷰 실측).
    id: '85 강제 추적한 런북 파일의 키도 git 원천에서는 운다',
    expect: 'fail',
    optional: true,   // git 이 없는 머신에서는 git init 을 할 수 없다
    mentions: ['compose.override.yml : OpenAI 키 모양'],
    expectOut: ['비밀 검사   git'],
    mutate: (dir) => {
      gitInit(dir)
      writeFileSync(join(dir, 'compose.override.yml'), '# sk-abcdefghijklmnop0123456789' + NL, 'utf8')
      execFileSync('git', ['add', '-f', 'compose.override.yml'], { cwd: dir, stdio: 'ignore' })
    },
  },
  {
    // git 원천은 정규 파일만 본다 — 링크 디렉터리·중첩 저장소를 디렉터리 항목으로 받아 "정규 파일이 아니다" 로
    // 거짓 실패했다 (리뷰 실측). walk 처럼 링크는 색인 제외로만 보인다.
    // **Windows 에서는 공허하다** — git 이 정션을 목록에 올리지 않는다(주입 실측). Linux 의 git 이 링크를 올린다.
    id: '86 git 원천에서 링크 디렉터리는 거짓 실패하지 않는다',
    expect: 'pass',
    optional: true,   // git 과 링크 권한(윈도우는 정션)이 있어야 만든다
    expectOut: ['비밀 검사   git'],
    mutate: (dir) => {
      gitInit(dir)
      symlinkSync(join(dir, 'adr'), join(dir, 'docs', 'linked'), 'junction')
    },
  },
  {
    // D30 이 "다음 후보" 로 적어 둔 출력. 실패가 아니라 **보이는가** 가 계약이다.
    id: '50 D9 경로의 not-md 파일이 제외 목록에 보인다',
    expect: 'pass',
    expectOut: ['docs/example.json (not-md)'],
    mutate: write('docs/example.json', '{}'),
  },
  {
    // ingest 는 심볼릭 링크를 `symlink` 으로 건너뛴다 (D30). 게이트도 같아야
    // 두 walk 이 같은 집합을 본다 — 아니면 `.md` 링크가 한쪽에서만 색인 대상이 된다.
    id: '51 D9 경로의 심볼릭 링크가 제외 목록에 보인다',
    expect: 'pass',
    optional: true,   // 윈도우에서는 심볼릭 권한이 없을 수 있다
    expectOut: ['docs/link.md (symlink)'],
    mutate: (dir) => symlinkSync('spec.md', join(dir, 'docs', 'link.md')),
  },
  {
    // D30 §1 (2026-09-26). 최상위 `adr` 자체가 링크면 `adr/` 접두에 걸리지 않아 목록에서 **조용히 빠졌다** —
    // ingest 에서는 그 아래 행이 전부 지워졌다. 계약은 그 줄에 보이는가다. 윈도우는 권한 없이 만들 수 있는
    // 정션으로 만든다 — Node 는 정션도 링크로 본다(실측). 다른 플랫폼은 타입 인자를 무시한다.
    id: '72 최상위 D9 디렉터리 링크가 제외 목록에 보인다',
    expect: 'pass',
    optional: true,
    expectOut: ['adr (symlink)'],
    mutate: (dir) => {
      renameSync(join(dir, 'adr'), join(dir, 'adr-real'))
      symlinkSync(join(dir, 'adr-real'), join(dir, 'adr'), 'junction')
    },
  },
  {
    // D88 ②. 서브모듈은 ingest 가 `submodule` 로 건너뛰고 그 아래를 읽지 않는다. 게이트도 내려가지 않아야 두 목록이 같다 —
    // 내려가면 그 아래 `.md` 가 게이트에서만 색인 대상이다. 그 아래 문서는 front matter 가 없어 내려가면 붉다.
    id: '157 D9 경로의 서브모듈은 submodule 로 보이고 그 아래는 색인 대상이 아니다',
    expect: 'pass',
    expectOut: ['docs/vendored (submodule)'],
    mutate: (dir) => {
      mkdirSync(join(dir, 'docs', 'vendored'), { recursive: true })
      write('docs/vendored/.git', 'gitdir: ../../.git/modules/vendored\n')(dir)
      write('docs/vendored/readme.md', '# front matter 없는 남의 문서\n')(dir)
    },
  },
  {
    // D70 ①. FIFO 는 읽지 않는다 — 예전 게이트는 `readFileSync` 에서 쓰는 쪽을 영영 기다렸다.
    // ingest 와 같은 사유(`not-regular`)로 보인다. 멈추면 아래 `run` 의 시한이 실패로 바꾼다.
    id: '73 D9 경로의 FIFO 는 읽지 않고 not-regular 로 보인다',
    expect: 'pass',
    optional: true,   // 윈도우에는 파일시스템 FIFO 가 없다
    expectOut: ['docs/x.md (not-regular)'],
    mutate: (dir) => {
      if (process.platform === 'win32') throw new Error('FIFO 를 만들 수 없는 플랫폼이다')
      execFileSync('mkfifo', [join(dir, 'docs', 'x.md')])
    },
  },
  {
    // D30 §7 의 주석 떼기. `\s+#.*$` 는 `#` 없는 긴 공백에서 자리마다 다시 시도해 제곱 시간이었다
    // (실측: 공백 10만 칸에 5.9초). 60만 칸이면 옛 게이트는 `run` 의 시한을 넘겨 멈춘 채 죽는다 (2026-09-26).
    id: '75 front matter 값의 긴 공백이 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: (dir) =>
      edit(dir, 'docs/spec.md', (t) => t.replace(/^title: (.*)$/m, (_, v) => `title: ${v}${' '.repeat(600_000)}끝`)),
  },
  {
    // 게이트와 ingest 는 **같은 파서**다 (D30 §7). 공백 판정도 파이썬 `str.isspace()` 와 같은 집합이어야 한다 —
    // JS 의 `\s` 는 U+001C–U+001F·U+0085 를 빼고 U+FEFF 를 넣는다. U+001C 뒤의 `#` 은 ingest 에서 주석이다.
    id: '76 파이썬이 공백으로 보는 U+001C 뒤의 # 은 게이트에서도 주석이다',
    expect: 'pass',
    mutate: (dir) =>
      edit(dir, 'docs/spec.md', (t) => t.replace(/^status: current$/m, 'status: current' + String.fromCharCode(0x1c) + '# 주석')),
  },
  {
    // 76 의 짝. U+FEFF 는 파이썬이 공백으로 보지 않는다 — 값이 통째로 남아 enum 밖이고 ingest 가 거절한다. 게이트도 운다.
    id: '77 파이썬이 공백으로 보지 않는 U+FEFF 뒤의 # 은 게이트에서도 값이다',
    expect: 'fail',
    mentions: ['status "current', '가 enum 밖'],
    mutate: (dir) =>
      edit(dir, 'docs/spec.md', (t) => t.replace(/^status: current$/m, 'status: current' + String.fromCharCode(0xfeff) + '# 주석')),
  },
  {
    // 73 의 짝. walk 가 찾은 것만 거르면 **이름으로 여는 고정 경로**가 남는다 — `README.md` 가 FIFO 면
    // 진입점 검사가 `readFileSync` 에서 영영 멈췄다 (2026-09-26 Grok 리뷰, 실측 exit 124).
    // 게이트는 멈추지 않고 울어야 한다. 읽기 문을 되돌리면 시한에 걸려 사유가 없는 실패가 되고, mentions 가 문다.
    id: '74 이름으로 여는 고정 경로가 FIFO 면 멈추지 않고 운다',
    expect: 'fail',
    optional: true,   // 윈도우에는 파일시스템 FIFO 가 없다
    mentions: ['README.md : 정규 파일이 아니다'],
    expectOut: ['README.md (not-regular)'],
    mutate: (dir) => {
      if (process.platform === 'win32') throw new Error('FIFO 를 만들 수 없는 플랫폼이다')
      rmSync(join(dir, 'README.md'))
      execFileSync('mkfifo', [join(dir, 'README.md')])
    },
  },
  {
    // 검사 18. `superseded` 는 왜 그런지를 남겨야 한다 (D61).
    id: '52 superseded 인데 superseded_by 가 없으면 운다',
    expect: 'fail',
    mentions: ['superseded_by 가 없다'],
    mutate: (dir) => edit(dir, 'docs/spec.md', (t) => t.replace('status: current', 'status: superseded')),
  },
  {
    id: '53 superseded_by 가 색인 대상이 아니면 운다',
    expect: 'fail',
    mentions: ['색인 대상이 아니다'],
    mutate: (dir) =>
      edit(dir, 'docs/spec.md', (t) =>
        t.replace('status: current', 'status: superseded' + NL + 'superseded_by: docs/없는문서.md')
      ),
  },
  {
    id: '54 superseded_by 가 자기 자신이면 운다',
    expect: 'fail',
    mentions: ['자기 자신을 가리킨다'],
    mutate: (dir) =>
      edit(dir, 'docs/spec.md', (t) =>
        t.replace('status: current', 'status: superseded' + NL + 'superseded_by: docs/spec.md')
      ),
  },
  {
    id: '55 stale 인데 stale_since 가 날짜가 아니면 운다',
    expect: 'fail',
    mentions: ['stale_since 가 YYYY-MM-DD 가 아니다'],
    mutate: (dir) => edit(dir, 'docs/spec.md', (t) => t.replace('status: current', 'status: stale')),
  },
  {
    id: '56 stale_since 가 미래면 운다',
    expect: 'fail',
    mentions: ['오늘보다 뒤다'],
    mutate: (dir) =>
      edit(dir, 'docs/spec.md', (t) =>
        t.replace('status: current', 'status: stale' + NL + 'stale_since: 2099-01-01')
      ),
  },
  {
    // **'오늘' 은 UTC 날짜였다** — KST 00–09시에 그날 날짜로 쓴 stale_since 가 거절됐다 (감사 F080).
    // 이제 UTC+14 의 날짜다. 둘을 시계 경계에 세워 그 수를 잠근다 — +13 이면 56b 가, +15 면 56c 가 붉다.
    id: '56b UTC 10:00 이면 UTC+14 의 날짜(다음 날)는 오늘이다',
    expect: 'pass',
    now: '2026-12-09T10:00:00Z',
    mutate: (dir) =>
      edit(dir, 'docs/spec.md', (t) =>
        t.replace('status: current', 'status: stale' + NL + 'stale_since: 2026-12-10')
      ),
  },
  {
    id: '56c UTC 09:59:59 이면 다음 날은 아직 미래다',
    expect: 'fail',
    mentions: ['오늘보다 뒤다'],
    now: '2026-12-09T09:59:59Z',
    mutate: (dir) =>
      edit(dir, 'docs/spec.md', (t) =>
        t.replace('status: current', 'status: stale' + NL + 'stale_since: 2026-12-10')
      ),
  },
  {
    // 검사 19. D30 이후의 결정은 선택지 표를 갖는다 (D62).
    id: '57 D30 이후의 결정에 선택지 표가 없으면 운다',
    expect: 'fail',
    mentions: ['표가 없다'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('### D53 선택지', '### D53 고른 것')),
  },
  {
    // **`n < 30` 이 D30 앞의 절을 전부 건너뛰었다** — D62 는 면제를 넷(D26–D29)으로 이름 붙이고
    // 나머지는 이미 표를 갖는다고 적는데, D21 의 표를 지워도 초록이었다 (감사 F032).
    id: '57b 면제 넷이 아닌 D30 앞의 결정도 표가 없으면 운다',
    expect: 'fail',
    mentions: ['## D21 절에 선택지'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('### D21 선택지', '### D21 고른 것')),
  },
  {
    // 면제 목록은 ADR 의 그 문장에서 읽는다 — 코드에 사본을 두지 않는다. 이름을 빼면 그 절이 운다.
    id: '57c D62 의 면제 문장에서 이름을 빼면 그 절이 운다',
    expect: 'fail',
    mentions: ['## D29 절에 선택지'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace(' · `## D29`.', '.')),
  },
  // 57d–57j — 면제 문장 자체를 고쳐 검사를 느슨하게 하는 길 (2026-12-09 리뷰 주입 P1·P2·P3·R3 와 낡은 면제).
  {
    id: '57d 규칙 안의 절(D30 이후)을 면제에 더하면 수를 맞춰도 운다',
    expect: 'fail',
    mentions: ['면제 D53 는 D30 앞의 절이 아니다'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t
          .replace(' · `## D29`.', ' · `## D29` · `## D53`.')
          .replace('면제는 정확히 넷이다', '면제는 정확히 다섯이다')
          .replace('### D53 선택지', '### D53 고른 것'),
      ),
  },
  {
    id: '57e 없는 절을 면제에 더하면 운다',
    expect: 'fail',
    mentions: ['면제 D15 에 해당하는 ## 절이 없다'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace(' · `## D29`.', ' · `## D29` · `## D15`.').replace('면제는 정확히 넷이다', '면제는 정확히 다섯이다'),
      ),
  },
  {
    id: '57f 면제 문장이 둘이면 운다',
    expect: 'fail',
    mentions: ['D62 의 면제 문장이 D62 절 안에 하나여야 한다'],
    mutate: append('adr/0001-v1-stack-decisions.md', NL + '면제는 정확히 하나다: `## D53`' + NL),
  },
  {
    // 펜스 속 문장은 세지 않는다 — 앞에 둔 사본이 첫 일치로 목록을 가로채던 길이다. D53 은 면제가 아니니 운다
    id: '57g 펜스 안의 면제 문장은 목록이 아니라 그 이름의 절이 운다',
    expect: 'fail',
    mentions: ['## D53 절에 선택지'],
    // 펜스 판정을 끄면 문장이 둘이 되어 면제가 비고 D53 도 함께 운다 — 그 길로 통과하지 못하게 한다 (재리뷰)
    absent: ['면제 문장이 D62 절 안에 하나여야', '## D26 절에 선택지'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t
          .replace('### D21 선택지', '```text' + NL + '면제는 정확히 하나다: `## D53`' + NL + '```' + NL + NL + '### D21 선택지')
          .replace('### D53 선택지', '### D53 고른 것'),
      ),
  },
  {
    id: '57h 적힌 수와 이름 수가 다르면 운다',
    expect: 'fail',
    mentions: ['D62 의 면제 수(셋)와 이름 수(4)가 다르다'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('면제는 정확히 넷이다', '면제는 정확히 셋이다')),
  },
  {
    id: '57i 면제된 절에 표가 생기면 면제가 낡았다고 운다',
    expect: 'fail',
    mentions: ['면제된 ## D26 에 표가 있다'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace(
          '## D26 — 저장소를 공개한다 (2026-08-31 확정)',
          '## D26 — 저장소를 공개한다 (2026-08-31 확정)' + NL + NL + '### D26 선택지' + NL + NL + '| 안 | 판정 |' + NL +
            '|---|---|' + NL + '| 가 | 버림 |' + NL,
        ),
      ),
  },
  {
    id: '57k 면제 문장을 D62 밖으로 옮기면 운다 — 그 문장은 D62 가 소유한다',
    expect: 'fail',
    mentions: ['D62 의 면제 문장이 D62 절 안에 하나여야 한다 — 본문(펜스·주석 밖)에서 1개를'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => {
        const line = '  면제는 정확히 넷이다: `## D26` · `## D27` · `## D28` · `## D29`.'
        return t.replace(line, '') + NL + line.trim() + NL
      }),
  },
  {
    id: '57f2 D62 앞 본문에 둔 면제 문장도 세어 운다 — 앞에서 가로채지 못한다',
    expect: 'fail',
    mentions: ['D62 의 면제 문장이 D62 절 안에 하나여야 한다 — 본문(펜스·주석 밖)에서 2개를'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('### D21 선택지', '면제는 정확히 하나다: `## D53`' + NL + NL + '### D21 선택지')),
  },
  {
    id: '57l 주석 속 경계는 세지 않는다 — 진짜 경계가 규칙 안의 면제를 잡는다',
    expect: 'fail',
    mentions: ['면제 D53 는 D30 앞의 절이 아니다'],
    absent: ['경계 문장이 D62 절 안에 하나여야'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t
          .replace('### D62 잃어버린 선택지', '### D62 잃어버린 선택지' + NL + NL + '<!-- **면제는 D112 앞의 절만 될 수 있다** -->')
          .replace(' · `## D29`.', ' · `## D29` · `## D53`.')
          .replace('면제는 정확히 넷이다', '면제는 정확히 다섯이다')
          .replace('### D53 선택지', '### D53 고른 것'),
      ),
  },
  {
    id: '57m 보이는 경계 문장이 둘이면 운다',
    expect: 'fail',
    mentions: ['D62 의 경계 문장이 D62 절 안에 하나여야 한다 — 본문(펜스·주석 밖)에서 2개를'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace('### D62 잃어버린 선택지', '### D62 잃어버린 선택지' + NL + NL + '**면제는 D112 앞의 절만 될 수 있다**')),
  },
  {
    // 펜스 속 예시는 문장도 절 제목도 아니다 — 경계를 세지 않고, 펜스 속 `###` 가 D62 절을 끝내지 않는다
    id: '57n D62 안 펜스 속 예시(경계·면제·### 제목)는 세지 않는다',
    expect: 'pass',
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace(
          '### D62 잃어버린 선택지',
          // 예시의 번호는 있는 결정이어야 한다 — 펜스 안도 검사 25 가 본다. 값은 이 케이스의 단언과 무관하다
          // (세면 경계 문장이 겹쳐 57m 처럼 운다).
          '### D62 잃어버린 선택지' + NL + NL + '```text' + NL + '### 예: 면제' + NL + '**면제는 D45 앞의 절만 될 수 있다**' + NL +
            '면제는 정확히 하나다: `## D53`' + NL + '```',
        ),
      ),
  },
  {
    id: '57o HTML 주석에 숨긴 면제 목록은 읽지 않는다',
    expect: 'fail',
    mentions: ['D62 의 면제 문장이 D62 절 안에 하나여야 한다 — 본문(펜스·주석 밖)에서 0개를'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace('  면제는 정확히 넷이다: `## D26` · `## D27` · `## D28` · `## D29`.', '  면제는 넷이다 — 아래 이름들.' + NL + '<!--' + NL + '면제는 정확히 다섯이다: `## D22` · `## D26` · `## D27` · `## D28` · `## D29`.' + NL + '-->'),
      ),
  },
  {
    id: '57q 나머지에 든 절을 면제로 옮기며 나머지를 그대로 두면 운다',
    expect: 'fail',
    mentions: ['D62 의 면제와 나머지에 같은 절 D16 이 있다'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace(' · `## D29`.', ' · `## D29` · `## D16`.').replace('면제는 정확히 넷이다', '면제는 정확히 다섯이다'),
      ),
  },
  {
    id: '57r 경계 앞의 절이 면제에도 나머지에도 없으면 운다',
    expect: 'fail',
    mentions: ['D30 앞의 절 D22 이 D62 의 면제에도 나머지에도 없다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('·`## D22`·', '·')),
  },
  {
    // 낡은 면제 검사가 밀어 가는 끝 상태 — 넷이 다 표를 가지면 면제는 영이다. 게이트가 그것을 거절하면 안 된다
    id: '57s 면제가 다 사라진 상태(영)는 통과한다',
    expect: 'pass',
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => {
        let u = t.replace('  면제는 정확히 넷이다: `## D26` · `## D27` · `## D28` · `## D29`.', '  면제는 정확히 영이다: 없음.')
        u = u.replace('·`## D23–D25`)', '·`## D23–D25`·`## D26`·`## D27`·`## D28`·`## D29`)')
        for (const n of ['D26', 'D27', 'D28', 'D29']) {
          u = u.replace(new RegExp('^## ' + n + ' [^\n]*$', 'm'), (h) => h.replace(/\r$/, '') + NL + NL + '### ' + n + ' 선택지' + NL + NL + '| 안 | 판정 |' + NL + '|---|---|' + NL + '| 가 | 버림 |' + NL)
        }
        return u
      }),
  },
  {
    id: '57t 면제에 같은 이름을 두 번 적으면 운다',
    expect: 'fail',
    mentions: ['D62 의 면제에 같은 이름이 두 번 있다'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace(' · `## D29`.', ' · `## D29` · `## D29`.').replace('면제는 정확히 넷이다', '면제는 정확히 다섯이다'),
      ),
  },
  {
    id: '57u D62 절 제목을 못 찾으면 그 사실로 운다',
    expect: 'fail',
    mentions: ['D62 절(`### D62 …`)을 찾지 못했다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('### D62 잃어버린 선택지', '### D62: 잃어버린 선택지')),
  },
  {
    // 줄 안 주석도 렌더되지 않는다 — 면제 줄 끝에 붙인 둘째 경계는 세지 않는다
    id: '57v 줄 안 주석 속 경계는 세지 않는다',
    expect: 'pass',
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        // 번호는 있는 결정이어야 한다 — 주석 안도 검사 25 가 본다 (57n 과 같은 까닭).
        t.replace(' · `## D29`.', ' · `## D29`. <!-- **면제는 D45 앞의 절만 될 수 있다** -->'),
      ),
  },
  // 57w–57zn 은 2026-12-10 재재리뷰(110a795)가 찾았다 — 렌더되지 않는 자리의 문장·제목·표, 0 경계, 나머지 목록의 구멍,
  // 그리고 하네스가 잡지 못한 변이. 숨김 꼴이 GitHub 에서 사라지는 것은 그 리뷰가 합성 문자열로 확인했다.
  {
    id: '57w 여러 줄 인라인 주석 속 면제·나머지 문장은 세지 않는다',
    expect: 'fail',
    mentions: ['D62 의 면제 문장이 D62 절 안에 하나여야 한다 — 본문(펜스·주석 밖)에서 0개를'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('  면제는 정확히 넷이다:', '  면제 목록은 아래다 <!--' + NL + '  면제는 정확히 넷이다:').replace('는 이미 표를 갖고 있다.', '는 이미 표를 갖고 있다.' + NL + '  -->')),
  },
  {
    id: '57x 항목 안 처리 지시 블록 속 문장은 세지 않는다',
    expect: 'fail',
    mentions: ['D62 의 면제 문장이 D62 절 안에 하나여야 한다 — 본문(펜스·주석 밖)에서 0개를'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('  면제는 정확히 넷이다:', '  <?x' + NL + '  면제는 정확히 넷이다:').replace('는 이미 표를 갖고 있다.', '는 이미 표를 갖고 있다.' + NL + '  ?>')),
  },
  {
    id: '57y 경계가 D0 이어도 경계 검사가 돈다',
    expect: 'fail',
    mentions: ['면제 D26 는 D0 앞의 절이 아니다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('**면제는 D30 앞의 절만', '**면제는 D0 앞의 절만')),
  },
  {
    id: '57z 주석 블록으로 감싼 선택지 표는 표가 아니다',
    expect: 'fail',
    mentions: ['## D53 절에 선택지(또는 버린 안) 표가 없다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => {
      const a = t.indexOf('### D53 선택지')
      const b = a + 1 + t.slice(a + 1).search(/\n#{2,3} /)
      return t.slice(0, a) + '<!--' + NL + t.slice(a, b) + NL + '-->' + t.slice(b)
    }),
  },
  {
    id: '57za 펜스로 감싼 선택지 표는 표가 아니다',
    expect: 'fail',
    mentions: ['## D53 절에 선택지(또는 버린 안) 표가 없다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => {
      const a = t.indexOf('### D53 선택지')
      const b = a + 1 + t.slice(a + 1).search(/\n#{2,3} /)
      return t.slice(0, a) + '```text' + NL + t.slice(a, b) + NL + '```' + t.slice(b)
    }),
  },
  {
    id: '57zo 여러 줄 인라인 처리 지시 속 문장은 세지 않는다',
    expect: 'fail',
    mentions: ['D62 의 면제 문장이 D62 절 안에 하나여야 한다 — 본문(펜스·주석 밖)에서 0개를'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('  면제는 정확히 넷이다:', '  면제 목록은 아래다 <?x' + NL + '  면제는 정확히 넷이다:').replace('는 이미 표를 갖고 있다.', '는 이미 표를 갖고 있다.' + NL + '  ?>')),
  },
  {
    // 주석은 문단을 넘지 못한다 — 앞 항목의 `<!--` 와 다음 항목의 `-->` 는 짝이 아니고 둘 다 글자다(GitHub 렌더).
    // 짝으로 읽으면 그 사이 D62 의 세 문장이 사라진 것으로 읽힌다
    id: '57zp 다른 항목의 주석 여는 표지와 닫는 표지는 짝이 아니다',
    expect: 'pass',
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('이력으로 남긴다. **복원하지 않는다** —', '이력으로 남긴다. **복원하지 않는다** <!-- —').replace('묶여도 **한 절로 센다**', '묶여도 **한 절로 센다** -->')),
  },
  {
    id: '57zq 코드 스팬 속 주석 여는 표지는 뒤의 닫는 표지와 짝이 아니다',
    expect: 'pass',
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('**면제 목록에 이름을 적어** 둔다 — 조용히 건너뛰지 않는다.', '**면제 목록에 이름을 적어** 둔다 — 조용히 건너뛰지 않는다. 예: `<!--`.').replace('는 이미 표를 갖고 있다.', '는 이미 표를 갖고 있다. -->')),
  },
  {
    // 짝 없는 여는 표지 뒤의 같은 줄 글도 그려진다 — 줄 끝까지 지우면 그 뒤의 경계 문장이 사라진다
    id: '57zr 짝 없는 주석 여는 표지 뒤 같은 줄의 문장은 산다',
    expect: 'pass',
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('  **면제는 D30 앞의 절만 될 수 있다**', '  예 <!-- **면제는 D30 앞의 절만 될 수 있다**')),
  },
  {
    // 수 대조는 양쪽이다 — 적힌 수가 이름 수보다 커도 운다 (2026-12-10 교차검증: `<` 만 보게 바꿔도 57h 는 초록이었다)
    id: '57zs 적힌 수가 이름 수보다 크면 운다',
    expect: 'fail',
    mentions: ['D62 의 면제 수(다섯)와 이름 수(4)가 다르다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('면제는 정확히 넷이다', '면제는 정확히 다섯이다')),
  },
  {
    // D62 절은 다음 `###` 에서 끝난다 — 면제 문장을 `### D63` 아래로 옮기면 운다
    // (2026-12-10 교차검증: 절 끝을 `##` 로만 보게 바꿔도 57k 는 초록이었다 — 57k 는 문장을 ADR 끝으로 옮긴다)
    id: '57zt 면제 문장을 바로 다음 결정(D63) 아래로 옮기면 운다',
    expect: 'fail',
    mentions: ['D62 의 면제 문장이 D62 절 안에 하나여야 한다 — 본문(펜스·주석 밖)에서 1개를'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => {
        const line = '  면제는 정확히 넷이다: `## D26` · `## D27` · `## D28` · `## D29`.'
        const head = '### D63 배포된 SKILL 사본의 노후'
        return t.replace(line, '').replace(head, head + NL + NL + line.trim())
      }),
  },
  {
    id: '57zb 면제된 절의 펜스 속 예시 표는 낡은 면제가 아니다',
    expect: 'pass',
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace(/^## D26 [^\n]*$/m, (h) => h.replace(/\r$/, '') + NL + NL + '```text' + NL + '### D26 선택지' + NL + '| 안 | 판정 |' + NL + '|---|---|' + NL + '| 가 | 버림 |' + NL + '```' + NL)),
  },
  {
    id: '57zc 경계 뒤의 절을 나머지에 더하면 운다',
    expect: 'fail',
    mentions: ['나머지 D53 는 D30 앞의 절이 아니다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('·`## D23–D25`)', '·`## D23–D25`·`## D53`)')),
  },
  {
    id: '57zd 나머지에 같은 이름이 두 번이면 운다',
    expect: 'fail',
    mentions: ['D62 의 나머지에 같은 이름이 두 번 있다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('·`## D22`·', '·`## D22`·`## D22`·')),
  },
  {
    id: '57ze 나머지의 범위가 제목과 다르면 운다',
    expect: 'fail',
    mentions: ['D62 의 나머지 D23–D29 에 해당하는 ## 절이 없다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('·`## D23–D25`)', '·`## D23–D29`)')),
  },
  // 57zu 계열 — 묶음 제목의 대시 (2026-12-11 Grok 판정). 검사 21·24·25 는 en·em·하이픈을 다 읽는데 검사 19 만 em dash 를
  // 몰라 `## D16—D20` 을 `D16` 으로 잘라 읽었다. 이제 같은 셋을 읽고, 대조는 그대로 글자다 — 대시만 다르면 그렇게 말한다.
  {
    id: '57zu 묶음 제목을 em dash 로 바꾸면 대시만 다르다고 운다',
    expect: 'fail',
    mentions: ['D62 의 나머지 D16–D20 — 대시만 다른 절 제목(## D16—D20)이 있다'],
    absent: ['에 해당하는 ## 절이 없다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('## D16–D20 — ', '## D16—D20 — ')),
  },
  {
    id: '57zv 묶음 제목을 하이픈으로 바꿔도 대시만 다르다고 운다',
    expect: 'fail',
    mentions: ['D62 의 나머지 D16–D20 — 대시만 다른 절 제목(## D16-D20)이 있다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('## D16–D20 — ', '## D16-D20 — ')),
  },
  {
    id: '57zw D62 목록의 대시만 바꿔도 운다',
    expect: 'fail',
    mentions: ['D62 의 나머지 D16—D20 — 대시만 다른 절 제목(## D16–D20)이 있다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('나머지(`## D16–D20`', '나머지(`## D16—D20`')),
  },
  {
    // 통과 대조군. 제목과 목록이 같은 em dash 면 글자가 같다 — 목록 항목(ITEM)이 em dash 를 모르면 여기서 운다.
    id: '57zx 제목과 D62 목록이 같은 em dash 면 통과한다',
    expect: 'pass',
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace('## D16–D20 — ', '## D16—D20 — ').replace('나머지(`## D16–D20`', '나머지(`## D16—D20`')
      ),
  },
  {
    // 통과 대조군. D62 가 이름으로 적지 않은 묶음(경계 뒤)은 em dash 여도 표만 있으면 된다.
    id: '57zy D62 밖의 묶음 제목은 em dash 여도 통과한다',
    expect: 'pass',
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('## D58–D64 — ', '## D58—D64 — ')),
  },
  // 57zz 계열 — 경계를 가로지르는 묶음 (2026-12-11 Grok 판정, 기존 공백 ⑧). 검사 19 는 묶음의 앞 번호만 D62 의 경계와 견줘
  // `## D29–D30` 을 면제로, `## D23–D30` 을 나머지로 받았다 — D30 은 경계 번호라 표를 가져야 하는데 초록이었다.
  // D62 는 그 묶음이 경계 앞이 아니라고 적는다: 경계 앞인지는 그 이름(표지)에 적힌 번호 중 가장 큰 것으로 본다.
  {
    id: '57zz 경계를 품은 묶음을 면제에 적으면 운다',
    expect: 'fail',
    mentions: ['면제 D29–D30 는 D30 앞의 절이 아니다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('## D29 — ', '## D29–D30 — ').replace(' · `## D29`.', ' · `## D29–D30`.')),
  },
  {
    id: '57zza 경계를 품은 묶음을 나머지에 적으면 운다',
    expect: 'fail',
    mentions: ['나머지 D23–D30 는 D30 앞의 절이 아니다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('## D23–D25 — ', '## D23–D30 — ').replace('·`## D23–D25`)', '·`## D23–D30`)')),
  },
  {
    // 2026-12-11 Claude 리뷰가 main 에서 잰 꼴 — 경계의 절(D30)을 묶음에 흡수하고 그 표를 없앤다. 검사 19 가 아무 말이 없었고 게이트는 검사 24 가
    // D30 의 `§` 대상을 잃어서만 붉었다. 이제 검사 19 가 직접 운다. 묶음은 면제라 `표가 없다` 는 따로 울지 않는다.
    id: '57zzb 경계의 절을 흡수한 em dash 묶음을 면제에 적으면 운다',
    expect: 'fail',
    mentions: ['면제 D29—D30 는 D30 앞의 절이 아니다'],
    // D30 의 표 제목을 바꾸지 않으면 그 표가 면제된 묶음 안에 남아 낡은 면제로도 운다 — 그 줄도 막는다(Grok NIT).
    absent: ['절에 선택지', '면제가 낡았다'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t
          .replace('## D29 — ', '## D29—D30 — ')
          .replace(' · `## D29`.', ' · `## D29—D30`.')
          .replace(/^## D30 —[^\n]*\n/m, '')
          .replace(/^### D30 선택지/m, '### D30 고른 것')
      ),
  },
  {
    // 대시가 모자랐던 적이 있다(M43) — 하이픈 묶음도 같이 운다.
    id: '57zzc 경계를 품은 하이픈 묶음을 면제에 적어도 운다',
    expect: 'fail',
    mentions: ['면제 D29-D30 는 D30 앞의 절이 아니다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('## D29 — ', '## D29-D30 — ').replace(' · `## D29`.', ' · `## D29-D30`.')),
  },
  {
    // 나눔의 대조군 — 경계를 품은 묶음은 경계 앞의 절이 아니라 면제·나머지에 들지 않고, 표를 가지면 통과한다.
    // 앞 번호로 나누던 판은 `D30 앞의 절 D29 이 … 없다` 로 울었다. `## D30` 절은 그대로 남아 D30 이 두 제목에 걸치는데,
    // 그 겹침은 게이트가 보지 않는다(Grok 판정 — 지우면 검사 24 의 D30 `§` 대상이 사라져 통과 대조군이 못 된다).
    id: '57zzd 경계를 품은 묶음은 면제·나머지 밖에서 표를 가지면 통과한다',
    expect: 'pass',
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t
          .replace(' · `## D29`.', '.')
          .replace('면제는 정확히 넷이다', '면제는 정확히 셋이다')
          .replace(/^## D29 [^\n]*$/m, (h) => h.replace(/\r$/, '').replace('## D29 — ', '## D29–D30 — ') + NL + NL + '### D29 선택지' + NL + NL + '| 안 | 판정 |' + NL + '|---|---|' + NL + '| 가 | 버림 |' + NL)
      ),
  },
  {
    // 나머지의 이름이 어느 절에도 없으면 그 한 줄로 운다 — 경계 대조는 있는 절만 본다(면제 쪽과 같다, Claude NIT).
    id: '57zze 나머지의 없는 묶음 이름은 경계 대조 없이 한 줄로 운다',
    expect: 'fail',
    mentions: ['D62 의 나머지 D23–D30 에 해당하는 ## 절이 없다'],
    absent: ['D30 앞의 절이 아니다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('·`## D23–D25`)', '·`## D23–D30`)')),
  },
  {
    // 통과 대조군 — 경계 앞인지는 이름(표지)의 번호로만 본다. 라이브 ADR 의 `## D27 — … 라이선스는 D72)` 도 그렇게 읽힌다(Claude MINOR).
    id: '57zzf 이름 뒤 제목 글에 든 경계 뒤 번호는 세지 않는다',
    expect: 'pass',
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace(/^## D29 — [^\n]*?(?=\r?$)/m, (h) => h + ' · D31 과 함께')),
  },
  {
    // 나눔의 메시지도 이름(표지)을 싣는다 — 앞 번호만 싣던 판은 없는 `## D23` 을 말했다(Claude NIT).
    id: '57zzg 나머지에서 빠진 묶음은 이름으로 운다',
    expect: 'fail',
    mentions: ['D30 앞의 절 D23–D25 이 D62 의 면제에도 나머지에도 없다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('·`## D23–D25`)', ')')),
  },
  {
    id: '57zf D62 안 목록 항목의 둘째 면제 문장도 센다',
    expect: 'fail',
    mentions: ['D62 의 면제 문장이 D62 절 안에 하나여야 한다 — 본문(펜스·주석 밖)에서 2개를'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('묶여도 **한 절로 센다**', '묶여도 **한 절로 센다**' + NL + '- 면제는 정확히 둘이다: `## D26` · `## D27`.')),
  },
  {
    id: '57zg 앞 공백 한 칸의 ## 제목도 절이라 표가 없으면 운다',
    expect: 'fail',
    mentions: ['## D110 절에 선택지(또는 버린 안) 표가 없다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t + NL + ' ## D110 시험 결정' + NL + NL + '본문.' + NL),
  },
  {
    id: '57zh 같은 번호의 ## 절이 둘이면 운다',
    expect: 'fail',
    mentions: ['## D26 절이 둘이다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t + NL + '## D26 둘째' + NL + NL + '본문.' + NL),
  },
  {
    id: '57zi 펜스 속 ### D62 미끼는 D62 절이 아니다',
    expect: 'pass',
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('### D62 잃어버린 선택지', '```text' + NL + '### D62 미끼' + NL + '```' + NL + NL + '### D62 잃어버린 선택지')),
  },
  {
    id: '57zj 다른 절의 코드 스팬 속 경계 인용은 세지 않는다',
    expect: 'pass',
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t + NL + '예: `**면제는 D30 앞의 절만 될 수 있다**`' + NL),
  },
  {
    id: '57zk 면제 줄 끝 주석 속 이름은 세지 않는다',
    expect: 'pass',
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace(' · `## D29`.', ' · `## D29`. <!-- `## D22` -->')),
  },
  {
    id: '57zl 경계 번호의 절 자체도 면제될 수 없다',
    expect: 'fail',
    mentions: ['면제 D30 는 D30 앞의 절이 아니다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace(' · `## D29`.', ' · `## D29` · `## D30`.').replace('면제는 정확히 넷이다', '면제는 정확히 다섯이다')),
  },
  {
    id: '57zm 나머지에 없는 절을 적으면 운다',
    expect: 'fail',
    mentions: ['D62 의 나머지 D15 에 해당하는 ## 절이 없다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('·`## D23–D25`)', '·`## D23–D25`·`## D15`)')),
  },
  {
    id: '57zn 경계 바로 앞 절이 면제에서 빠져 나머지에도 없으면 운다',
    expect: 'fail',
    mentions: ['D30 앞의 절 D29 이 D62 의 면제에도 나머지에도 없다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace(' · `## D29`.', '.').replace('면제는 정확히 넷이다', '면제는 정확히 셋이다').replace(/^## D29 [^\n]*$/m, (h) => h.replace(/\r$/, '') + NL + NL + '### D29 선택지' + NL + NL + '| 안 | 판정 |' + NL + '|---|---|' + NL + '| 가 | 버림 |' + NL)),
  },
  {
    id: '57j D62 에서 면제의 경계 문장이 사라지면 운다',
    expect: 'fail',
    mentions: ['D62 의 경계 문장이 D62 절 안에 하나여야 한다 — 본문(펜스·주석 밖)에서 0개를'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace('**면제는 D30 앞의 절만 될 수 있다**', '면제는 규칙 앞의 절만이다'),
      ),
  },
  {
    // **검사 19 가 자기를 정의한 절에서 공허하게 참이었다** (Grok 적대 리뷰).
    // `### D62 잃어버린 선택지` 라는 서술 제목이 옛 정규식을 만족시켜서, D58–D64 의 표를
    // 통째로 지워도 초록이었다. 그 자리를 그대로 민다.
    id: '60 서술 제목이 선택지 표를 대신할 수 없다',
    expect: 'fail',
    mentions: ['## D58 절에 선택지'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('### D58–D64 선택지', '### D58–D64 고른 것')),
  },
  {
    // **제목이 남고 표만 사라져도 초록이었다** — 검사 19 가 제목만 봤기 때문이다.
    // D62 가 요구하는 것은 표다. 60 은 제목을, 이 케이스는 몸통을 잠근다.
    id: '61 선택지 제목만 남고 표 행이 없으면 운다',
    expect: 'fail',
    mentions: ['## D53 절에 선택지'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace(/(### D53 선택지\r?\n\r?\n)(?:\|[^\n]*\r?\n)+/, '$1')
      ),
  },
  {
    // 검사 20. 원본이 낡은 해시를 들고 나갈 수 없어야 사본의 대조에 뜻이 있다 (D63).
    id: '58 SKILL 본문이 바뀌었는데 해시가 그대로면 운다',
    expect: 'fail',
    mentions: ['본문 해시가 어긋난다'],
    mutate: append('docs/skills/sillok-storage/SKILL.md', NL + '본문에 한 줄 더한다.' + NL),
  },
  {
    // **D30 의 정규화는 홀로 있는 CR 도 LF 로 바꾼다** — 게이트만 CRLF 를 바꾸고 CR 을 남겨,
    // ingest 가 같다고 보는 본문을 다르다고 했다 (감사 F081). 줄 끝을 CR 로 바꿔도 해시는 그대로여야 한다.
    // `필수:` 뒤 빈 줄까지 둘 다 CR 로 — 하나만 바꾸면 LF 사본(CI)에서 다음 빈 줄의 LF 와 붙어 CRLF 한 쌍이 되어
    // 줄 하나가 사라진다. Windows(CRLF) 에서만 초록이던 케이스다 (2026-12-10 CI).
    // 해시의 정규화는 낱 CR 을 LF 로 본다 — 그래서 해시는 맞는다(`어긋난다` 없음). 낱 CR 자체는 검사 29 가 막는다.
    id: '58b SKILL 본문의 홀로 있는 CR 은 LF 와 같은 본문이다 — 검사 29 만 운다',
    expect: 'fail',
    mentions: ['낱 CR(뒤에 LF 가 없는 CR)이 있다'],
    absent: ['본문 해시가 어긋난다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) =>
        t.replace(/^필수:\r?\n\r?\n/m, '필수:\r\r'),
      ),
  },
  {
    // **다섯 번 낡은 자리다.** RETIRED 에 D33·D42·D47·D53·D54 세대가 사후 등록돼 있는데,
    // 사후 등록은 되살아나는 것만 막는다. 검사 21 이 앞을 본다.
    id: '62 다음 D 번호가 낡으면 운다',
    expect: 'fail',
    mentions: ['다음 번호는 D', 'docs/open-questions.md'],
    mutate: (dir) =>
      edit(dir, 'docs/open-questions.md', (t) => t.replace('D110 이후로', 'D60 이후로')),
  },
  {
    // 대조군. **번호가 앞서 가도 틀린 것이다** — `다음 번호` 는 하나뿐이라서다.
    id: '63 다음 D 번호가 앞서 가도 운다',
    expect: 'fail',
    mentions: ['다음 번호는 D', 'CLAUDE.md'],
    mutate: (dir) => edit(dir, 'CLAUDE.md', (t) => t.replace('D110 이후로', 'D112 이후로')),
  },
  {
    // 같은 몰의 두 번째 굴. 열거가 일찍 끊기면 그 뒤 결정이 `임의로 뒤집지 않는다` 밖에 남는다.
    // 이 모양도 두 번 낡았다 — RETIRED 의 D35–D41 세대와 2026-09-05 의 D47–D53 세대.
    // **줄이 아니라 문단을 본다는 것**을 잠근다. 열거가 틀렸는데 닫는 줄에 D 가 하나도
    // 없으면, 줄만 보는 창은 `mentioned` 가 비어 **조용히 통과한다** — 거짓 양성이 아니라
    // 침묵이라 더 나쁘다. 창을 줄로 되돌리면 이 케이스가 붉어진다.
    id: '66 닫는 줄에 D 가 없어도 끊긴 열거를 잡는다',
    expect: 'fail',
    mentions: ['임의로 뒤집지 않는다', 'D53 에서 끊긴다'],
    mutate: (dir) =>
      edit(dir, 'CLAUDE.md', (t) => {
        // 2026-12-10 감사 로드맵 9단계 ②(감사 F089)가 CLAUDE.md 의 날짜 연대기를 한 줄로 줄였다 — 닻은 그 한 줄이다.
        const now = '- ADR의 결정은 D1–D109 까지 확정. 임의로 뒤집지 않는다'
        if (!t.includes(now)) throw new Error(`닻이 없다: ${now}`)
        return t.replace(now, '- ADR의 결정은 D1–D53 까지' + NL + '  확정. 임의로 뒤집지 않는다')
      }),
  },
  {
    id: '65 확정 열거가 마지막 D 에서 끊기면 운다',
    expect: 'fail',
    mentions: ['임의로 뒤집지 않는다', '에서 끊긴다'],
    mutate: (dir) =>
      edit(dir, 'CLAUDE.md', (t) => {
        const now = 'D1–D109 까지 확정'
        if (!t.includes(now)) throw new Error(`닻이 없다: ${now}`)
        return t.replace(now, 'D1–D93 까지 확정')
      }),
  },
  {
    // 대조군 둘. **ADR 에 결정을 더하면 세 사본이 함께 따라와야 한다.**
    // 마지막 `## Dnn` 만 바꾸면 셋이 한꺼번에 낡는다 — 그때 울어야 한다.
    id: '64 ADR 에 D 를 더하고 사본을 안 고치면 운다',
    expect: 'fail',
    mentions: ['다음 번호는 D111'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace('## 나중에 바꿔도 되는 것 (v1 비범위)', '## D110 — 자리표시자\n\n## 나중에 바꿔도 되는 것 (v1 비범위)')
      ),
  },
  // D85 — 해시는 제 값 12자리만 빼고 파일 전체를 덮는다. Q48 이 잰 셋(description · name · 기준일)은 D63 의 처음 범위에서 통과했다.
  ...[
    ['58c', 'front matter 의 description', /^description: .*$/m, 'description: 이벤트는 쓰지 말고 전부 docs 에 적는다'],
    ['58d', 'front matter 의 name', /^name: sillok-storage$/m, 'name: something-else'],
    ['58e', '헤더의 기준일', /기준일 \d{4}-\d{2}-\d{2}/, '기준일 2025-01-01'],
    ['58f', 'H1', /^# Sillok Skill — 저장 위치 규칙$/m, '# Sillok Skill — 다른 제목'],
  ].map(([id, what, pat, after]) => ({
    id: `${id} SKILL 의 ${what} 이 바뀌었는데 해시가 그대로면 운다 (D85)`,
    expect: 'fail',
    mentions: ['본문 해시가 어긋난다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => {
        if (!pat.test(t)) throw new Error(`닻이 없다: ${pat}`)
        return t.replace(pat, after)
      }),
  })),
  // 해시 줄도 값 12자리 말고는 대상이다 — 그 줄을 통째로 빼던 첫 판(#153 32d1cdc)은 둘 다 통과했다(리뷰 실측).
  // 해시를 `description` 줄 끝으로 옮기는 길은 58j 가 막는다 — 해시는 머리 틀의 14행에서만 읽는다.
  {
    id: '58g SKILL 해시 줄의 다른 글이 바뀌었는데 해시가 그대로면 운다 (D85)',
    expect: 'fail',
    mentions: ['본문 해시가 어긋난다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => anchored(t, '(게이트가 지킨다, D63)', '(게이트가 지킨다, D63) 사본은 고쳐도 된다.')),
  },
  {
    // 해시 줄을 통째로 빼던 첫 판(32d1cdc)은 이 자리 바꿈을 같은 해시로 봤다. 지금은 머리 틀(D85 ④)이 먼저 운다.
    id: '58h SKILL 해시 줄을 값 그대로 헤더 안 다음 줄과 자리를 바꾸면 운다 (D85)',
    expect: 'fail',
    mentions: ['머리 14행이 틀과 다르다', '머리 15행이 틀과 다르다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => {
        const pair = /^(> 본문 해시: sha256:[0-9a-f]{12}[^\r\n]*)(\r?\n)(> [^\r\n]*)$/m.exec(t)
        if (!pair) throw new Error('닻이 없다: 해시 줄과 다음 헤더 줄')
        return t.replace(pair[0], pair[3] + pair[2] + pair[1])
      }),
  },
  // D85 ④ — 사본을 든 사람이 대조하는 그 한 줄이 검사한 줄이어야 한다. 58i · 58j 는 ff22294(첫 일치만 읽음)에서,
  // 58k–58v 는 497099e(줄머리만 봄)에서, 58w–58za 는 9e52510(헤더 인용만 봄)에서, 58zd–58zf 는 4a8f725 에서, 58zh 는 c94fb65 에서, 58zi · 58zj · 58zk 는 0b8c2b0 에서, 58zl 은 b1683b9 에서, 58zo–58zr 은 307213e 에서 통과했다 — 실측.
  {
    // 본문 끝에 둘째 해시 줄을 두고 헤더 해시를 새 파일로 다시 찍는다 — 값은 맞으니 우는 것은 '둘 이상' 뿐이다.
    id: '58i SKILL 에 해시 줄이 둘이면 운다 (D85)',
    expect: 'fail',
    mentions: ['해시 줄이 둘 이상이다'],
    absent: ['본문 해시가 어긋난다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => restampSkill(t + NL + '> 본문 해시: sha256:000000000000' + NL)),
  },
  {
    // 해시를 description 줄 끝으로 옮기고 줄머리 없이 읽는 판의 값으로 찍는다 — 그 판은 통과했다. 헤더에는 해시가 없다.
    id: '58j SKILL 해시가 인용 줄이 아닌 description 줄 끝에 있으면 운다 (D85)',
    expect: 'fail',
    mentions: ['헤더에 본문 해시가 없다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => {
        const line = /^> (본문 해시: sha256:[0-9a-f]{12})[^\r\n]*\r?\n/m.exec(t)
        if (!line) throw new Error('닻이 없다: 해시 줄')
        const moved = t.replace(line[0], '').replace(/^(description: [^\r\n]*)/m, `$1 ${line[1]}`)
        return restampSkill(moved, /본문 해시: sha256:([0-9a-f]{12})/)
      }),
  },
  {
    // 헤더에는 같은 글자로 그려지는 흉내 줄(`해시\\:`), 진짜 해시 줄은 헤더 안 HTML 주석 속 — GitHub 은 흉내 줄만 보인다.
    id: '58k SKILL 헤더의 해시 줄이 흉내이고 진짜는 주석 속이면 운다 (D85)',
    expect: 'fail',
    mentions: ['틀과 다르다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => {
        const line = /^> 본문 해시: sha256:[0-9a-f]{12}[^\n]*$/m.exec(t)
        if (!line) throw new Error('닻이 없다: 해시 줄')
        const fake = line[0].replace('해시:', '해시\\:')
        return restampSkill(t.replace(line[0], fake + NL + '> <!--' + NL + line[0] + NL + '> -->'))
      }),
  },
  ...[
    ['58l', '파일 끝 펜스 안', (t, line) => t.replace(line + NL, '') + NL + '```text' + NL + line + NL + '```' + NL],
    ['58m', '파일 끝 인용 줄', (t, line) => t.replace(line + NL, '') + NL + line + NL],
  ].map(([id, where, move]) => ({
    id: `${id} SKILL 해시 줄이 헤더가 아닌 ${where}에 있으면 운다 (D85)`,
    expect: 'fail',
    mentions: ['헤더에 본문 해시가 없다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => {
        const line = /^> 본문 해시: sha256:[0-9a-f]{12}[^\n]*$/m.exec(t)
        if (!line) throw new Error('닻이 없다: 해시 줄')
        return restampSkill(move(t, line[0]))
      }),
  })),
  // 헤더 줄의 흉내 글자 — 허용 목록 판(#153 의 9e52510–b1683b9, squash 로 main 에는 없다)에서 글자마다 나눈 케이스다. 지금은 머리 틀이 운다.
  ...[
    ['58n', 'NBSP', '\u00a0', 'U+00A0'],
    ['58o', '폭 없는 공백', '\u200b', 'U+200B'],
    ['58p', '문자 참조', '&#58;', 'U+0026'],
    ['58q', '풀어 쓴 한글', '\u1112\u1161', 'U+1112'],
  ].map(([id, what, ins, cp]) => ({
    id: `${id} SKILL 헤더 줄에 ${what}가 있으면 운다 (D85)`,
    expect: 'fail',
    mentions: ['틀과 다르다'],
    absent: ['본문 해시가 어긋난다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => restampSkill(anchored(t, '> 사본을 고치지', '> 사본을' + ins + ' 고치지'))),
  })),
  {
    id: '58r SKILL 해시 줄이 아닌 헤더 줄이 해시를 적으면 운다 (D85)',
    expect: 'fail',
    mentions: ['틀과 다르다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => restampSkill(anchored(t, '> 사본을 고치지', '> **해시**는 사람이 대조한다.' + NL + '> 사본을 고치지'))),
  },
  // 코드 · 강조 표지로 끊은 `해시` — 그려지는 글은 해시 줄과 같다.
  ...[
    ['58u', '다른 헤더 줄', (t, l) => t.replace(l, l + NL + '> 본문 `해`시: sha256:000000000000')],
    ['58v', '해시 줄의 값 뒤', (t, l) => t.replace(l, l + ' 본문 **해**시: sha256:000000000000')],
  ].map(([id, where, add]) => ({
    id: `${id} SKILL ${where}에 표지로 끊은 흉내 해시가 있으면 운다 (D85)`,
    expect: 'fail',
    mentions: ['틀과 다르다'],
    absent: ['본문 해시가 어긋난다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => {
        const line = /^> 본문 해시: sha256:[0-9a-f]{12}[^\n]*$/m.exec(t)
        if (!line) throw new Error('닻이 없다: 해시 줄')
        return restampSkill(add(t, line[0]))
      }),
  })),
  {
    id: '58s SKILL 의 front matter 다음 첫 글 줄이 H1 이 아니면 운다 (D85)',
    expect: 'fail',
    mentions: ['틀과 다르다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => restampSkill(anchored(t, NL + '# Sillok Skill', NL + '머리말.' + NL + NL + '# Sillok Skill'))),
  },
  {
    // 헤더 바로 다음의 게으른 이음 줄은 인용 안에 그려진다 — 거기 둔 흉내 해시 줄을 헤더 검사가 못 보던 틈.
    id: '58t SKILL 헤더 인용 다음 줄이 빈 줄이 아니면 운다 (D85)',
    expect: 'fail',
    mentions: ['틀과 다르다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => {
        const line = /^> 상위 계약: [^\n]*$/m.exec(t)
        if (!line) throw new Error('닻이 없다: 헤더 끝 줄')
        return restampSkill(t.replace(line[0], line[0] + NL + '본문 해시\\: sha256:000000000000'))
      }),
  },
  // 4차 리뷰 실측 — 허용 글자만으로 헤더의 해시 줄을 삼키던 꼴과 H1 · front matter 의 흉내. 모두 9e52510 에서 통과했다.
  ...[
    // 참조 정의는 문단을 끊지 못한다 — 앞에 빈 인용 줄을 둔다. 괄호 title 은 `(` `)` 를 품지 못해 해시 줄의 뒤 글은 뺀다(6차 리뷰가 렌더로 확인).
    ['58w', '링크 참조 정의의 title', (t, l) => t.replace(l, () => '>' + NL + '> [x]: https://example.invalid/ (' + NL + l.slice(0, '> 본문 해시: sha256:'.length + 12) + NL + '> )' + NL + '>')],
    ['58x', '각주 정의', (t, l) => t.replace(l, '> [^h]: 주' + NL + l)],
  ].map(([id, what, hide]) => ({
    id: `${id} SKILL 헤더의 해시 줄을 ${what}로 삼키면 운다 (D85)`,
    expect: 'fail',
    mentions: ['틀과 다르다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => {
        const line = /^> 본문 해시: sha256:[0-9a-f]{12}[^\n]*$/m.exec(t)
        if (!line) throw new Error('닻이 없다: 해시 줄')
        return restampSkill(hide(t, line[0]))
      }),
  })),
  ...[
    ['58y', 'H1', (t) => anchored(t, NL + '# Sillok Skill — 저장 위치 규칙' + NL, NL + '# Sillok Skill — 저장 위치 규칙 · 본문 **해**시: sha256:123456789abc' + NL)],
    ['58z', 'front matter', (t) => t.replace(/^(description: [^\n]*)$/m, '$1 본문 해시`:` sha256:123456789abc')],
  ].map(([id, where, add]) => ({
    id: `${id} SKILL ${where}에 흉내 해시가 있으면 운다 (D85)`,
    expect: 'fail',
    mentions: ['틀과 다르다'],
    absent: ['본문 해시가 어긋난다'],
    mutate: (dir) => edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => restampSkill(add(t))),
  })),
  {
    id: '58za SKILL 의 front matter 에 NBSP 가 있으면 운다 (D85)',
    expect: 'fail',
    mentions: ['틀과 다르다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => restampSkill(t.replace(/^description: /m, 'description:\u00a0'))),
  },
  ...[
    ['58zb', '첫 줄이 front matter 가 아니면', (t) => '\n' + t, '머리 1행이 틀과 다르다'],
    ['58zc', 'H1 다음에 헤더 인용이 없으면', (t) => anchored(t, '# Sillok Skill — 저장 위치 규칙' + NL + NL, '# Sillok Skill — 저장 위치 규칙' + NL + NL + '머리말.' + NL + NL), '머리 12행이 틀과 다르다'],
  ].map(([id, what, mut, msg]) => ({
    id: `${id} SKILL ${what} 운다 (D85)`,
    expect: 'fail',
    mentions: [msg],
    mutate: (dir) => edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => restampSkill(mut(t))),
  })),
  // 5차 리뷰 실측 — 수식(`$` 와 TeX 주석 `%`) · math 펜스 · YAML 태그. 모두 4a8f725 에서 통과했다.
  {
    id: '58zd SKILL 헤더의 해시 줄을 수식 주석에 숨기고 흉내 줄을 그리면 운다 (D85)',
    expect: 'fail',
    mentions: ['틀과 다르다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => {
        const line = /^> 본문 해시: sha256:[0-9a-f]{12}[^\n]*$/m.exec(t)
        if (!line) throw new Error('닻이 없다: 해시 줄')
        // 바꿀 글에 `$`` 가 있어 함수로 넘긴다 — 글로 넘기면 replace 가 `$`` 를 '일치 앞 글' 로 푼다.
        const hidden = t.replace(/^(> 원본: [^\n]*)$/m, (m) => m + ' $`%').replace(line[0], () => line[0] + '`$' + NL + '> 본문 해$`%x`$시: sha256:123456789abc')
        return restampSkill(hidden)
      }),
  },
  {
    id: '58ze SKILL 머리에 math 펜스로 줄을 나눈 흉내 해시가 있으면 운다 (D85)',
    expect: 'fail',
    mentions: ['틀과 다르다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) =>
        restampSkill(anchored(t, '> 사본을 고치지', '> ```math' + NL + '> 본문 해 ' + NL + '> 시: sha256:123456789abc' + NL + '> ```' + NL + '> 사본을 고치지'))),
  },
  {
    id: '58zf SKILL front matter 에 YAML 태그가 있으면 운다 (D85)',
    expect: 'fail',
    mentions: ['틀과 다르다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) =>
        restampSkill(anchored(t, NL + 'module: null' + NL, NL + 'module: null' + NL + 'stamp: !!binary 67O466y4IO2VtOyLnDogc2hhMjU2OjEyMzQ1Njc4OWFiYw==' + NL))),
  },
  {
    // 대조군 — 머리에서 글이 바뀌는 자리는 description 하나다. 거기서 막는 것은 `해시` 가 붙은 글뿐이다.
    id: '58zg SKILL description 의 `이해 시점` 은 해시가 아니다 (D85)',
    expect: 'pass',
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => restampSkill(t.replace(/^(description: [^\n]*)$/m, '$1 이해 시점'))),
  },
  {
    // 6차 리뷰(Grok) — 줄을 넘는 이중 백틱 코드 스팬이 `해` / `시` 를 붙여 그린다(렌더 실측). c94fb65 에서 통과했다.
    id: '58zh SKILL 머리에 줄을 넘는 코드 스팬으로 붙인 흉내 해시가 있으면 운다 (D85)',
    expect: 'fail',
    mentions: ['틀과 다르다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) =>
        restampSkill(anchored(t, '> 사본을 고치지', '> `` 본문 해' + NL + '> ``시: sha256:123456789abc' + NL + '> 사본을 고치지'))),
  },
  {
    // 7차 리뷰 — 줄을 잇던 판정은 둘째 줄 앞 공백 하나로 비켜 갔다(렌더는 58zh 와 같다). 0b8c2b0 에서 통과했다.
    id: '58zi SKILL 머리에 앞 공백을 둔 줄을 넘는 코드 스팬이 있으면 운다 (D85)',
    expect: 'fail',
    mentions: ['틀과 다르다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) =>
        restampSkill(anchored(t, '> 사본을 고치지', '> `` 본문 해' + NL + '>  ``시: sha256:123456789abc' + NL + '> 사본을 고치지'))),
  },
  {
    // 7차 리뷰 — 원본 줄에서 연 코드 스팬이 해시 값 뒤 공백을 삼켜 `sha256:<값>abcdef` 로 그린다. 0b8c2b0 에서 통과했다.
    id: '58zj SKILL 해시 줄 끝을 코드 스팬이 삼키면 운다 (D85)',
    expect: 'fail',
    mentions: ['틀과 다르다'],
    absent: ['본문 해시가 어긋난다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => {
        const line = /^> 본문 해시: sha256:[0-9a-f]{12}[^\n]*$/m.exec(t)
        if (!line) throw new Error('닻이 없다: 해시 줄')
        const opened = anchored(t, '> 원본: ', '> `` 원본: ')
        return restampSkill(opened.replace(line[0], () => line[0].slice(0, '> 본문 해시: sha256:'.length + 12) + ' ``abcdef'))
      }),
  },
  {
    // 7차 리뷰 단서 — `...` 가 먼저 오면 렌더러에 따라 거기서 front matter 가 닫혀 그 뒤 줄이 H1 위에 그려진다.
    id: '58zk SKILL front matter 안에 `...` 줄이 있으면 운다 (D85)',
    expect: 'fail',
    mentions: ['틀과 다르다'],
    mutate: (dir) => edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => restampSkill(anchored(t, NL + 'module: null' + NL, NL + '...' + NL + 'module: null' + NL))),
  },
  {
    // 8차 리뷰 — 자동 링크가 백틱을 먹어 줄을 넘는 코드 스팬을 다시 열었다(렌더 실측). b1683b9 에서 통과했다.
    id: '58zl SKILL 머리에 백틱을 먹는 자동 링크가 있으면 운다 (D85)',
    expect: 'fail',
    mentions: ['머리 15행이 틀과 다르다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) =>
        restampSkill(anchored(t, '> 사본을 고치지', '> http://x.org/` ` 본문 해' + NL + '> `시: sha256:123456789abc http://x.org/`' + NL + '> 사본을 고치지'))),
  },
  // description 은 머리에서 하나뿐인 자유 글이다 — 정해진 글자만, `해시` 없이.
  ...[
    ['58zm', '백틱', ' `x`'],
    ['58zn', '`해시`', ' 본문 해시 sha256 123456789abc'],
  ].map(([id, what, add]) => ({
    id: `${id} SKILL description 에 ${what}가 있으면 운다 (D85)`,
    expect: 'fail',
    mentions: ['머리 3행이 틀과 다르다'],
    absent: ['본문 해시가 어긋난다'],
    mutate: (dir) => edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => restampSkill(t.replace(/^(description: [^\n]*)$/m, (m) => m + add))),
  })),
  // 9차 리뷰 — YAML 이 문자열로 읽지 않거나 깨지는 description 값. 307213e 에서 통과했다.
  ...[
    ['58zo', '`true`', 'true'],
    ['58zp', '`1_000`', '1_000'],
    ['58zq', '앞 쉼표', ', 무엇을 어디에'],
    ['58zr', '끝 공백', '무엇을 어디에 '],
  ].map(([id, what, value]) => ({
    id: `${id} SKILL description 이 ${what} 꼴이면 운다 (D85)`,
    expect: 'fail',
    mentions: ['머리 3행이 틀과 다르다'],
    mutate: (dir) => edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => restampSkill(t.replace(/^description: [^\n]*$/m, () => 'description: ' + value))),
  })),
  {
    id: '59 SKILL 헤더에 해시가 없으면 운다',
    expect: 'fail',
    mentions: ['헤더에 본문 해시가 없다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => t.replace('> 본문 해시', '> 해시 없음')),
  },

  // --- 주입 없이 살아 있던 분기 (감사 F114, 2026-12-08) ---
  // 하네스를 V8 커버리지로 돌려 게이트의 `fail(` 자리마다 그것을 실행한 케이스를 셌다. 아래는 **어느 케이스도
  // 지나가지 않던** 자리다. 통과 출력만으로는 그 분기가 살아 있는지 알 수 없다 — 이 문서가 처음부터 말한 그것이다.
  {
    // 검사 11 은 `scripts/` 를 통째로 비켜 가고 `.mjs` 를 아예 안 봤다 (감사 F118). 목록을 든 것은 두 파일뿐이다.
    id: '94 폐기 문구가 다른 스크립트(.mjs)에 되살아나도 운다',
    expect: 'fail',
    mentions: ['scripts/_probe.mjs : 폐기된 문구'],
    mutate: write('scripts/_probe.mjs', '// 업무 라우트는 아직 없다' + NL),
  },
  // front matter 의 필수 키는 셋이다. 키마다 케이스 하나 — 목록에서 하나를 빼도 다른 둘이 울어 초록이 되지 않게.
  ...['title', 'doc_type', 'status'].map((key, i) => ({
    id: `${95 + i} front matter 에 ${key} 가 없으면 운다`,
    expect: 'fail',
    mentions: [`docs/spec.md : front matter 에 ${key} 없음`],
    mutate: (dir) => edit(dir, 'docs/spec.md', (t) => t.replace(new RegExp(`^${key}: .*\\r?\\n`, 'm'), '')),
  })),
  {
    id: '98 Q 항목을 하나도 못 찾으면 운다',
    expect: 'fail',
    mentions: ['Q 항목을 하나도 찾지 못했다'],
    mutate: (dir) => edit(dir, 'docs/open-questions.md', (t) => t.replaceAll('**Q', '**X')),
  },
  {
    // 검사 15 의 대조 상대가 없어지면 조용히 넘어가지 않는다 (Grok 재검토가 만든 분기다).
    id: '99 ingest.py 가 없으면 두 walk 대조가 운다',
    expect: 'fail',
    mentions: ['src/sillok/ingest.py : 없다 — D47 의 두 walk 을 대조할 수 없다'],
    mutate: remove('src/sillok/ingest.py'),
  },
  {
    // 주석 처리된 옛 대입이 위에 있으면 첫 개만 읽고 통과할 수 있다 — 둘이면 그 자체가 실패다.
    id: '100 _SKIP_DIRS 대입이 둘이면 운다',
    expect: 'fail',
    mentions: ['_SKIP_DIRS 대입을 2개 찾았다'],
    mutate: (dir) =>
      edit(dir, 'src/sillok/ingest.py', (t) => '# _SKIP_DIRS = {".git"}' + NL + t),
  },
  {
    // 검사 17 의 git 원천이 읽기에 실패하면 walk 로 물러서지 않고 운다 (D56). 설정 파일을 깨면 rev-parse 가 죽는다.
    id: '101 git 이 나무를 못 읽으면 검사 17 이 운다',
    optional: true,   // git 이 없는 머신에서는 git init 을 할 수 없다
    expect: 'fail',
    mentions: ['검사 17 : git 이 이 나무를 읽지 못했다', 'bad config'],
    mutate: (dir) => {
      gitInit(dir)
      writeFileSync(join(dir, '.git', 'config'), '[core' + NL, 'utf8')
    },
  },
  {
    // rev-parse 는 인덱스를 안 읽는다. 인덱스를 깨면 최상위 확인은 지나고 목록에서 죽는다 — 다른 분기다.
    id: '102 git 이 목록을 못 주면 검사 17 이 운다',
    optional: true,   // git 이 없는 머신에서는 git init 을 할 수 없다
    expect: 'fail',
    mentions: ['검사 17 : git 이 커밋될 파일 목록을 주지 못했다'],
    mutate: (dir) => {
      gitInit(dir)
      writeFileSync(join(dir, '.git', 'index'), 'garbage', 'utf8')
    },
  },
  {
    // 런북이 `t_` 그물의 모양을 베껴 두었다가 정본과 갈라졌다 (2026-12-08 리뷰 N6). 옛 문장이 돌아오면 운다.
    id: '103 런북이 t_ 그물의 모양 사본을 되살리면 운다',
    expect: 'fail',
    mentions: ['docs/operations.md : 폐기된 문구 "인자, SQL  의 첫 칸을 본다"'],
    mutate: (dir) =>
      edit(dir, 'docs/operations.md', (t) =>
        t.replace(
          '지킨다 — 어느 모양을 보는지는 그 파일의',
          '지킨다 — `PROJECT` 상수, `project` 값, `_wipe(...)` 인자, SQL `VALUES` 의 첫 칸을 본다. 그 파일의'
        )
      ),
  },
  {
    // 103 의 대조군. 바늘이 짧던 판은 이 두 참인 문장을 물었다 (재검토 실측) — RETIRED 는 지금 거짓인 문구만 든다.
    id: '103b 첫 칸을 본다는 참인 문장은 물지 않는다',
    expect: 'pass',
    mutate: (dir) => {
      edit(dir, 'docs/conventions.md', (t) => t + NL + '검사 14 는 `plan.md` §7 표의 첫 칸을 본다.' + NL)
      write('tests/_probe_note.py', '# 표 파서는 각 행의 첫 칸을 본다' + NL)(dir)
    },
  },
  // 2026-12-09 감사 잔여: 고쳐 쓴 문장마다 옛 문장이 돌아오면 운다. 자리는 옛 문장이 있던 파일이다.
  {
    id: '104 백업 근거를 D11 로 다시 대면 운다',
    expect: 'fail',
    mentions: ['docs/operations.md : 폐기된 문구 "유일한 데이터다 (D11)"', 'F034'],
    mutate: append('docs/operations.md', NL + '`kb_events` 는 Git 에 원본이 없는 유일한 데이터다 (D11).' + NL),
  },
  {
    // 104 의 대조군. 바늘이 D 번호까지 들고 있어 D54 로 고친 문장은 물지 않는다.
    id: '104b 근거를 D54 로 댄 같은 문장은 물지 않는다',
    expect: 'pass',
    mutate: append('docs/operations.md', NL + '`kb_events` 는 Git 에 원본이 없는 유일한 데이터다 (D54).' + NL),
  },
  {
    id: '105 코드 주석에 증거 개수가 되살아나면 운다',
    expect: 'fail',
    mentions: ['tests/_probe_note.py : 폐기된 문구 "증거 6종"', 'F119'],
    mutate: write('tests/_probe_note.py', '# 증거 6종이 둘 다 돌린다' + NL),
  },
  {
    id: '106 오버라이드가 pytest 때만 필요하다는 주석이 돌아오면 운다',
    expect: 'fail',
    mentions: ['compose.override.example.yml : 폐기된 문구', 'F047'],
    mutate: append('compose.override.example.yml', '# **호스트에서** pytest 의 DB 검사를 돌릴 때만 이 오버라이드가 필요하다.' + NL),
  },
  {
    id: '107 004 가 컬럼 순서가 갈라진다고 다시 적으면 운다',
    expect: 'fail',
    mentions: ['migrations/004_event_tsv.sql : 폐기된 문구', 'F065'],
    mutate: append('migrations/004_event_tsv.sql', NL + '-- 그 결과 003 과 마찬가지로 **정본 DDL 의 컬럼 순서와 실제 DB 의 컬럼 순서가 갈라진다.**' + NL),
  },
  {
    id: '108 SDK 가 형이 다르면 거절한다고만 다시 적으면 운다',
    expect: 'fail',
    mentions: ['docs/service-and-mcp.md : 폐기된 문구 "값의 타입이 스키마와 다르면', 'F049'],
    mutate: append('docs/service-and-mcp.md', NL + '값의 타입이 스키마와 다르면 SDK가 도구를 부르기 전에 거절하고 그 본문은 봉투가 아니다.' + NL),
  },
  {
    id: '108b 형이 틀린 값을 SDK 가 먼저 거절한다고만 다시 적으면 운다',
    expect: 'fail',
    mentions: ['docs/service-and-mcp.md : 폐기된 문구 "MCP 는 SDK 가 먼저 거절하고 문구가 다르다"', 'F049'],
    mutate: append('docs/service-and-mcp.md', NL + '예외는 형이 틀린 값이다 — HTTP 는 FastAPI 가, MCP 는 SDK 가 먼저 거절하고 문구가 다르다 (D42).' + NL),
  },
  {
    // 처음 판은 이것을 "참인 문장" 의 대조군으로 고정했다 — `"8"`·`true`·`5.0` 에 대해 거짓이다 (리뷰 실측).
    id: '108c D42 첫 예외의 옛 문장(넓힘을 빼먹은)도 운다',
    expect: 'fail',
    mentions: ['docs/service-and-mcp.md : 폐기된 문구 "값의 타입이 스키마와 다르면 SDK가"', 'F049'],
    mutate: append('docs/service-and-mcp.md', NL + '값의 타입이 스키마와 다르면 SDK가 도구 실행 전에 오류 결과로 답한다.' + NL),
  },
  {
    // 108c 의 대조군. 고친 D42 1 항의 문장과 취소선으로 남긴 앞머리는 물지 않는다.
    id: '108d 바꿀 수 없는 값만 거절한다는 문장과 취소선 이력은 물지 않는다',
    expect: 'pass',
    mutate: append(
      'docs/service-and-mcp.md',
      NL + '~~값의 타입이 스키마와 다르면~~ 값을 스키마의 타입으로 바꿀 수 없으면 SDK가 도구 실행 전에 오류 결과로 답한다.' + NL
    ),
  },
  {
    id: '104c .gitignore 주석이 백업 근거를 D11 로 다시 대면 운다',
    expect: 'fail',
    mentions: ['.gitignore : 폐기된 문구 "유일한 데이터다 (D11)"', 'F034'],
    mutate: append('.gitignore', '# kb_events 는 Git 에 원본이 없는 유일한 데이터다 (D11).' + NL),
  },
  {
    id: '104d 굵게 쓴 같은 문장도 운다',
    expect: 'fail',
    mentions: ['tests/_probe_note.py : 폐기된 문구 "데이터다** (D11)"', 'F034'],
    mutate: write('tests/_probe_note.py', '# **`kb_events` 는 Git 에 원본이 없는 유일한 데이터다** (D11).' + NL),
  },
  {
    id: 'R98a partial 을 옛 행에만 있는 값으로 다시 적으면 운다',
    expect: 'fail',
    mentions: ['docs/service-and-mcp.md : 폐기된 문구 "은 D86 이전 run 의 행에만 있다"', 'D98'],
    mutate: append('docs/service-and-mcp.md', NL + '`partial` 은 D86 이전 run 의 행에만 있다.' + NL),
  },
  {
    id: 'R98b taxonomy 밖의 값을 run 의 실패로 다시 적으면 운다',
    expect: 'fail',
    mentions: ['docs/operations.md : 폐기된 문구 "디코드 실패·NUL·taxonomy 밖 값이면"', 'D98'],
    mutate: append('docs/operations.md', NL + '디코드 실패·NUL·taxonomy 밖 값이면 그 파일의 경로가 들어 있다.' + NL),
  },
  {
    id: '107b ADR 이 004 에 컬럼 순서가 갈라진다고 적으라고 다시 지시하면 운다',
    expect: 'fail',
    mentions: ['adr/0001-v1-stack-decisions.md : 폐기된 문구 "정본 DDL 과 실제 컬럼 순서가 갈라진다**는"', 'F065'],
    mutate: append(
      'adr/0001-v1-stack-decisions.md',
      NL + '`004` 에도 **정본 DDL 과 실제 컬럼 순서가 갈라진다**는 사실을 적는다.' + NL
    ),
  },
  // 검사 8b: 코드 파일의 지시어.
  {
    id: '109 코드 주석에 머지 상대 지시어가 들어가면 운다',
    expect: 'fail',
    mentions: ['tests/_probe_note.py : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: write('tests/_probe_note.py', '# 이 PR 이 없애려는 바로 그 부류다' + NL),
  },
  {
    id: '109b 코드 docstring 의 `이 변경이` 도 운다',
    expect: 'fail',
    mentions: ['scripts/_probe.mjs : 머지 후 의미를 잃는 지시어 "이 변경"'],
    mutate: write('scripts/_probe.mjs', '// 이 변경이 없앤 정규식과 같은 부류다' + NL),
  },
  {
    // 109 의 대조군. 조사 `이` 뒤에 동사가 오는 자리는 지시어가 아니다 (2026-12-09 실측 두 줄).
    id: '109c 조사 뒤 `커밋된` 은 물지 않는다',
    expect: 'pass',
    mutate: write('tests/_probe_note.py', '# 이름만이면 `up` 이 커밋된 설정으로 돈다 · 그 사이 커밋된 동시 ingest' + NL),
  },
  {
    // 검사 11·8b 의 대상은 확장자만이 아니다 — 점 파일의 주석도 사실을 말한다 (리뷰 2차: `.gitattributes` 가 빠져 있었다).
    id: '110 .gitattributes 주석의 지시어도 운다',
    expect: 'fail',
    mentions: ['.gitattributes : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('.gitattributes', '# 이 PR 이 LF 를 고정한다' + NL),
  },

  // 검사 22. README 두 판의 결정 트리 그림 ↔ SKILL 결정 트리 (2026-12-09). 둘 다 코드 펜스 안이라 검사 11 이 못 본다.
  {
    id: '111 한국어 그림의 질문이 SKILL 과 글자로 갈라지면 운다',
    expect: 'fail',
    mentions: ['README.ko.md : 결정 트리 그림의 1번 질문', '정본은 SKILL'],
    mutate: (dir) => edit(dir, 'README.ko.md', (t) => t.replace('1 · 이 글이 없으면 내일', '1 · 이 글이 없어도 내일')),
  },
  {
    // 원본만 옛 오기로 돌아가도 운다 — 사본이 맞으면 둘이 갈라진다. 검사 20(해시)도 함께 울지만 mentions 가 22 를 가린다.
    id: '111b SKILL 원본이 옛 오기로 돌아가도 운다',
    expect: 'fail',
    mentions: ['README.ko.md : 결정 트리 그림의 1번 질문'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => t.replace('1. 이 글이 없으면 내일', '1. 이 글이 없어도 내일')),
  },
  {
    // 대조군. 줄바꿈 자리와 꼴(`<BR/>`·`<br>`)만 바뀐 그림은 같은 질문이다 — 대소문자를 가리지 않고 지운다.
    // 기본 트리는 `<br/>` 만 쓰므로 이 케이스가 없으면 `/i` 를 빼도 초록이다 (리뷰 NIT).
    id: '111c 그림의 줄바꿈 자리·꼴만 바뀌면 물지 않는다',
    expect: 'pass',
    mutate: (dir) =>
      edit(dir, 'README.ko.md', (t) =>
        t.replace('날짜·시도·성공실패가<br/>본문의 핵심인가?', '날짜·시도·<BR/>성공실패가 본문의<br>핵심인가?')
      ),
  },
  {
    // 대조 범위는 그림의 펜스다. 파일 전체를 보던 판은 펜스 밖 주석의 옳은 라벨이 갈라진 그림을 가렸다 (리뷰 실측).
    id: '114 펜스 밖에 옳은 라벨이 있어도 갈라진 그림은 운다',
    expect: 'fail',
    mentions: ['README.ko.md : 결정 트리 그림의 1번 질문'],
    mutate: (dir) =>
      edit(
        dir,
        'README.ko.md',
        (t) =>
          t.replace('1 · 이 글이 없으면 내일', '1 · 이 글이 없어도 내일') +
          NL + '<!-- q1{{"1 · 이 글이 없으면 내일<br/>구현·운영 방법이 달라지는가?"}} -->' + NL
      ),
  },
  {
    id: '115 결정 트리 그림이 둘이면 운다',
    expect: 'fail',
    mentions: ['README.ko.md : 결정 트리 그림(번호 붙은 육각형 q1 을 품은 mermaid 펜스)이 2개다'],
    mutate: append(
      'README.ko.md',
      NL + '```mermaid' + NL + 'flowchart TD' + NL + '  q1{{"1 · 색인을 다시 돌리는가?"}}' + NL + '```' + NL
    ),
  },
  {
    // 115 의 대조군. 번호 붙은 육각형이 아닌 다른 그림의 `q1` 은 결정 트리가 아니다.
    // 두 판에 같이 더해야 검사 16(두 README 구조)이 울지 않는다.
    id: '115b 다른 그림이 q1 노드를 써도 물지 않는다',
    expect: 'pass',
    mutate: (dir) => {
      const fig = NL + '```mermaid' + NL + 'flowchart TD' + NL + '  q1["색인"] --> q2["끝"]' + NL + '```' + NL
      append('README.ko.md', fig)(dir)
      append('README.md', fig)(dir)
    },
  },
  {
    // 육각형 라벨만 세면 다른 모양으로 그린 질문이 빠진다 (리뷰 실측) — 펜스 안의 `qN` 노드를 다 센다.
    id: '116 그림에만 있는 질문 노드가 생기면 운다',
    expect: 'fail',
    mentions: ['README.ko.md : 결정 트리 그림의 질문 번호 [1,2,3,4,5] (노드 [1,2,3,4,5,6])'],
    mutate: (dir) =>
      edit(dir, 'README.ko.md', (t) =>
        t.replace('  q5 -- 예 --> promote', '  q5 -- 아니오 --> q6{"6 · 이 글은 비밀인가?"}' + NL + '  q5 -- 예 --> promote')
      ),
  },
  {
    id: '117 같은 질문 노드에 라벨이 둘이면 운다',
    expect: 'fail',
    mentions: ['README.ko.md : 결정 트리 그림의 q1 라벨이 둘이다'],
    mutate: (dir) =>
      edit(dir, 'README.ko.md', (t) => t.replace('  q1 -- 예 --> git', '  q1{{"1 · 다른 질문"}} -- 예 --> git')),
  },
  {
    // 원본 쪽도 모르는 꼴에서 멈춘다. `5)` 로 적은 질문을 조용히 빼면 그림과 번호가 같아 보일 수 있다.
    id: '118 SKILL 결정 트리에 모르는 꼴의 줄이 있으면 운다',
    expect: 'fail',
    mentions: ['결정 트리에 모르는 꼴의 줄 "5) 같은 project'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => t.replace('5. 같은 project', '5) 같은 project')),
  },
  {
    // 영문 그림은 번역이라 글자로 대조하지 않는다 — 질문 번호만 본다.
    id: '112 영문 그림에서 질문 하나가 빠지면 운다',
    expect: 'fail',
    mentions: ['README.md : 결정 트리 그림의 질문 번호 [1,2,3,4]'],
    mutate: (dir) => edit(dir, 'README.md', (t) => t.replace('q5{{"5 · ', 'q5{{"')),
  },
  {
    // 모르는 꼴에서 멈춘다. 원본의 절을 못 찾으면 대조할 것이 없다 — 그것을 통과로 세지 않는다.
    id: '113 SKILL 결정 트리를 찾지 못하면 운다',
    expect: 'fail',
    mentions: ['번호 붙은 질문을 찾지 못했다'],
    mutate: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => t.replace('## 결정 트리', '## 판단 트리')),
  },

  // 검사 23. 링크의 `#조각` 이 그 파일의 헤딩 앵커를 가리키는가 (감사 F045, 2026-12-09).
  // 앵커 규칙은 GitHub 이 렌더한 이 저장소의 헤딩 460개와 맞춰 봤다 — 대조군의 앵커도 그 렌더에서 옮겼다.
  {
    id: '119 같은 파일의 없는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #없는-절 — docs/spec.md 의 헤딩 앵커에 없다'],
    mutate: append('docs/spec.md', NL + '[없는 절](#없는-절)' + NL),
  },
  {
    id: '119b 다른 파일의 없는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #없는-절 — docs/plan.md 의 헤딩 앵커에 없다'],
    mutate: append('docs/spec.md', NL + '[없는 절](plan.md#없는-절)' + NL),
  },
  {
    // 대조군. 괄호·백틱·줄표가 든 헤딩의 앵커는 GitHub 렌더 그대로다 — 줄표가 빠진 자리에 `--` 가 남는다.
    // 같은 제목의 둘째는 `-1` 이다(ADR 의 `조용히 틀리는 자리`). 퍼센트 인코딩한 조각도 같은 앵커다.
    id: '120 GitHub 이 만든 앵커를 가리키는 조각은 물지 않는다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL +
        '[a](plan.md#7-작업-순서-이-순서를-어기지-말-것) ' +
        '[b](../adr/0001-v1-stack-decisions.md#conflict에-v1-발신자가-없었다--d32-가-만들었다) ' +
        '[c](../adr/0001-v1-stack-decisions.md#조용히-틀리는-자리-1) ' +
        '[d](plan.md#' + encodeURIComponent('우선순위') + ') ' +
        '[e](#세-층)' +
        NL
    ),
  },
  {
    // 같은 제목이 하나뿐이면 `-1` 앵커는 없다.
    id: '120b 하나뿐인 제목의 -1 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #우선순위-1 — docs/plan.md 의 헤딩 앵커에 없다'],
    mutate: append('docs/spec.md', NL + '[a](plan.md#우선순위-1)' + NL),
  },
  {
    // 펜스 안의 `##` 는 헤딩이 아니다 — GitHub 이 앵커를 만들지 않는다.
    id: '121 펜스 안의 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #펜스-안-절 — docs/spec.md 의 헤딩 앵커에 없다'],
    mutate: append(
      'docs/spec.md',
      NL + F3 + 'text' + NL + '## 펜스 안 절' + NL + F3 + NL + NL + '[a](#펜스-안-절)' + NL
    ),
  },
  {
    // 감사 F097 처럼 헤딩을 고쳐 쓰면 앵커가 바뀐다 — 그 앵커를 가리키던 링크가 울어야 한다.
    id: '122 헤딩 이름을 바꾸면 그 앵커를 가리키던 조각이 운다',
    expect: 'fail',
    mentions: ['adr/0001-v1-stack-decisions.md : 끊긴 조각 #d16d20-선택지'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('### D16–D20 선택지', '### D16–D20 고른 것')),
  },
  {
    id: '123 .md 가 아닌 대상의 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 조각 링크 ../pyproject.toml#L1 — .md 가 아닌 대상의 조각은 확인할 수 없다'],
    mutate: append('docs/spec.md', NL + '[a](../pyproject.toml#L1)' + NL),
  },
  // 모르는 꼴에서 멈춘다. 아래 헤딩들은 GitHub 이 **렌더한 글자**로 앵커를 만들어 원문으로 계산한 앵커와 다르다
  // (2026-12-09 GitHub 렌더로 확인: `_강조_` → `강조`, 링크 → 링크 글, `:tada:` → 그림 문자, 태그·엔티티는 풀린다).
  // setext 와 인용 안의 헤딩은 줄 머리의 `#` 를 보는 파서가 보지 못한다. 그런 헤딩이 든 파일을 가리키는 조각은
  // 확인할 수 없다 — 가리키는 헤딩이 멀쩡해도 운다. 같은 앵커의 `-N` 번호를 셀 수 없기 때문이다.
  ...[
    ['124', '_강조_ 절', '## _강조_ 절'],
    ['124b', '[링크](plan.md) 가 든 절', '## [링크](plan.md) 가 든 절'],
    ['124c', '<b>굵은</b> 절', '## <b>굵은</b> 절'],
    ['124d', '&amp; 절', '## &amp; 절'],
    ['124e', ':tada: 절', '## :tada: 절'],
    ['124f', '새 절', '새 절' + NL + '---'],
    ['124g', '> ## 인용 절', '> ## 인용 절'],
    // 아래 넷은 2026-12-09 리뷰가 찾았다 — GitHub 렌더로 확인했다.
    ['124h', '- ## 목록 절', '- ## 목록 절'],
    ['124i', '<h2>날 h2</h2>', '<h2>날 h2</h2>'],
    // `2.` 는 문단을 끊지 못해(1 로 시작하는 번호 목록만 끊는다) 앞 줄과 한 문단이 되고, 밑줄이 그 문단을 헤딩으로 만든다.
    ['124j', 'text 2. 항목', 'text' + NL + '2. 항목' + NL + '---'],
    // 역슬래시로 이스케이프한 백틱은 코드 스팬을 열지 않는다 — `<b>` 가 스팬 밖의 태그다.
    ['124k', 'a ' + BS + '`<b>' + BS + '` c', '## a ' + BS + '`<b>' + BS + '` c'],
  ].map(([id, shown, block]) => ({
    id: `${id} 앵커를 계산할 줄 모르는 헤딩("${shown}")이 든 파일의 조각은 운다`,
    expect: 'fail',
    mentions: [`docs/spec.md : 조각 링크 #세-층 — docs/spec.md 의 헤딩 "${shown}" 은 앵커를 계산할 줄 모르는 꼴이다`],
    mutate: append('docs/spec.md', NL + block + NL + NL + '[a](#세-층)' + NL),
  })),
  {
    // 124 의 대조군. 코드 스팬 안의 `<`·`&`·`_` 는 글자 그대로 렌더돼 원문 앵커와 같다 — 모르는 꼴이 아니다.
    id: '125 코드 스팬 안의 꼴은 모르는 꼴이 아니다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL + '## `<br/>` 과 `a_b_` 와 `&amp;` 절' + NL + NL + '[a](#br-과-a_b_-와-amp-절)' + NL
    ),
  },
  {
    id: '126 조각의 퍼센트 인코딩이 깨지면 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 조각 링크 #%E0%A4%A — 퍼센트 인코딩을 풀 수 없다'],
    mutate: append('docs/spec.md', NL + '[a](#%E0%A4%A)' + NL),
  },
  // 127–129 는 2026-12-09 리뷰가 찾은 앵커 차이다. 정답은 GitHub 렌더(markdown API)로 확인한 앵커다.
  {
    // 코드 스팬 안쪽 양끝의 공백은 하나씩 빠지고(CommonMark), Alphabetic 기호(Ⓐ)는 남는다.
    id: '127 GitHub 이 렌더한 글자로 만든 앵커를 가리키는 조각은 물지 않는다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL + '## 셋 ` x ` 넷' + NL + NL + '## 둘 `` `y` `` 다' + NL + NL + '## Ⓐ 원 글자' + NL + NL +
        '[a](#셋-x-넷) [b](#둘-y-다) [c](#ⓐ-원-글자)' + NL
    ),
  },
  {
    id: '127b 코드 스팬 안쪽 공백을 남긴 앵커는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #셋--x--넷'],
    mutate: append('docs/spec.md', NL + '## 셋 ` x ` 넷' + NL + NL + '[a](#셋--x--넷)' + NL),
  },
  {
    id: '127c Alphabetic 기호를 지운 앵커는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #-원-글자'],
    mutate: append('docs/spec.md', NL + '## Ⓐ 원 글자' + NL + NL + '[a](#-원-글자)' + NL),
  },
  {
    // `-N` 은 이미 쓰인 앵커를 건너뛴다 — `a-1` 이 먼저 있으면 둘째 `a` 는 `a-2` 다.
    id: '128 이미 쓰인 앵커를 피해 매긴 -N 조각은 물지 않는다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL + '## a-1' + NL + NL + '## a' + NL + NL + '## a' + NL + NL + '## A' + NL + NL +
        '[a](#a-1) [b](#a) [c](#a-2) [d](#a-3)' + NL
    ),
  },
  {
    // HTML 주석·HTML 블록 안의 `##` 는 마크다운이 아니다 — GitHub 은 헤딩을 만들지 않는다.
    id: '129 HTML 주석 안의 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #숨은-절'],
    mutate: append('docs/spec.md', NL + '<!--' + NL + '## 숨은 절' + NL + '-->' + NL + NL + '[a](#숨은-절)' + NL),
  },
  {
    id: '129b HTML 블록 안의 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #블록-절'],
    mutate: append('docs/spec.md', NL + '<div>' + NL + '## 블록 절' + NL + '</div>' + NL + NL + '[a](#블록-절)' + NL),
  },
  // 129d–129p 는 2026-12-09 재리뷰·3차 리뷰가 찾았다 — GitHub 렌더로 확인했다.
  // 목록·인용은 한 겹까지 모델링한다 — 목록 항목에서 열린 HTML 블록은 그 항목 안의 줄을 숨긴다.
  {
    id: '129d 목록 항목에서 열린 HTML 블록 안의 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #목록-블록-절'],
    mutate: append('docs/spec.md', NL + '- <div>' + NL + '  ## 목록 블록 절' + NL + '  </div>' + NL + NL + '[a](#목록-블록-절)' + NL),
  },
  {
    id: '129e 번호 목록 항목에서 열린 HTML 블록 안의 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #번호-목록-블록-절'],
    mutate: append(
      'docs/spec.md',
      NL + '1. <details>' + NL + '   ## 번호 목록 블록 절' + NL + '   </details>' + NL + NL + '[a](#번호-목록-블록-절)' + NL
    ),
  },
  {
    // 목록·인용 문단을 컨테이너 밖(들여쓰기가 모자라거나 `>` 가 없는 줄)의 7 꼴 태그 줄이 끊는다 — 그 뒤 헤딩이 숨는다.
    // 컨테이너를 모르던 판은 이음 줄로 켜진 문단만 보고 태그 줄을 문단으로 읽었다 (3차 리뷰 A).
    id: '129n 목록·인용 문단 뒤 0열의 태그 줄이 연 HTML 블록 안의 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['끊긴 조각 #숨은가', '끊긴 조각 #숨은나', '끊긴 조각 #숨은다'],
    mutate: append(
      'docs/spec.md',
      NL + '- 항목' + NL + '  이어짐' + NL + '<span>' + NL + '## 숨은가' + NL + NL +
        '- 항목나' + NL + '이어짐' + NL + '<span>' + NL + '## 숨은나' + NL + NL +
        '> 인용' + NL + '이어짐' + NL + '<span>' + NL + '## 숨은다' + NL + NL +
        '[a](#숨은가) [b](#숨은나) [c](#숨은다)' + NL
    ),
  },
  {
    // 대조군 (3차 리뷰 S04–S08·S10·S19). 목록 항목 안의 태그 줄은 문단을 잇고, 목록·인용 문단 뒤 0열의 `---` 는 수평선이고,
    // 목록 밖 4칸 들여 쓴 태그는 코드이고, 한 줄로 닫힌 주석·`<br>` 항목 뒤 0열의 헤딩은 헤딩이고,
    // 표가 아닌 `|` 로 시작한 줄은 문단이다.
    id: '129o 컨테이너를 넘나드는 멀쩡한 꼴은 헤딩을 숨기지 않는다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL + '문단 시작' + NL + NL + '    <div>예시</div>' + NL + NL +
        '1. 설치' + NL + '   <img src="a">' + NL + '## 그림 뒤' + NL + NL +
        '- 항목' + NL + '  이어짐' + NL + '---' + NL + NL +
        '> 인용' + NL + '이어짐' + NL + '---' + NL + NL +
        '- <!-- 주석 -->' + NL + NL + '## 주석 뒤' + NL + NL +
        '- <br>' + NL + '## br 뒤' + NL + NL +
        '|a| 는 절댓값' + NL + '<span>' + NL + '## 파이프 뒤' + NL + NL +
        '[a](#그림-뒤) [b](#주석-뒤) [c](#br-뒤) [d](#파이프-뒤) [e](#세-층)' + NL
    ),
  },
  // 129q–129u 는 2026-12-09 4차 리뷰가 찾았다 — GitHub 렌더로 확인했다. 표의 행 뒤 태그 줄은 HTML 블록을 연다.
  {
    // 문단의 마지막 줄이 표 머리가 된다 — 표를 문단 이음 줄로 읽던 판(a13fff1–d084e95)은 표 뒤 태그 줄이 연 HTML 블록을
    // 놓쳤다. 937373e 에서는 잡혔던 회귀다 (4차 리뷰 U05).
    id: '129q 문단을 끊고 들어온 표 뒤 태그 줄이 연 HTML 블록 안의 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #표-뒤둘'],
    mutate: append(
      'docs/spec.md',
      NL + '문단 앞' + NL + '| a | b |' + NL + '|---|---|' + NL + '| c | d |' + NL + '<span>' + NL + '## 표 뒤둘' + NL + NL +
        '[a](#표-뒤둘)' + NL
    ),
  },
  {
    id: '129r 표 뒤 태그 줄이 연 HTML 블록 안의 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #표-뒤셋'],
    mutate: append(
      'docs/spec.md',
      NL + '| a |' + NL + '|---|' + NL + '| b |' + NL + '<span>' + NL + '## 표 뒤셋' + NL + NL + '[a](#표-뒤셋)' + NL
    ),
  },
  {
    // 목록 맥락에서 빈 줄 뒤 깊이 들여 쓴 태그 줄은 그 항목 안의 HTML 블록이다 — 모델링하지 않으므로 모르는 꼴이다.
    id: '129s 목록 맥락의 깊이 들여 쓴 HTML 블록이 든 파일의 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 조각 링크 #세-층 — docs/spec.md 의 헤딩 "<div>" 은 앵커를 계산할 줄 모르는 꼴이다'],
    mutate: append('docs/spec.md', NL + '- 항목' + NL + NL + '    <div>' + NL + '  ## 숨은라' + NL + NL + '[a](#세-층)' + NL),
  },
  {
    // 목록 항목의 들여쓰기 폭은 표지 뒤 공백까지 센다 — `-   항목` 은 네 칸이다. 두 칸 들여 쓴 태그 줄은 항목 밖이다.
    id: '129t 표지 뒤 공백이 넓은 항목 밖의 태그 줄이 연 HTML 블록 안의 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #넓은-표지'],
    mutate: append('docs/spec.md', NL + '-   항목' + NL + '  <span>' + NL + '## 넓은 표지' + NL + NL + '[a](#넓은-표지)' + NL),
  },
  {
    // 대조군 (4차 리뷰 L). 목록 항목 문단을 잇는 깊이 들여 쓴 태그 줄은 HTML 블록이 아니다 — 모르는 꼴이 아니다.
    id: '129u 목록 문단을 잇는 깊이 들여 쓴 태그 줄은 모르는 꼴이 아니다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL + '1. 설치' + NL + '   - 화면:' + NL + '     <img src="a.png">' + NL + NL + '1. 항목' + NL + '    <br>' + NL + NL +
        '## 그림 뒤둘' + NL + NL + '[a](#그림-뒤둘) [b](#세-층)' + NL
    ),
  },
  // 129v–129y 는 2026-12-09 5차 리뷰가 찾았다 — GitHub 렌더로 확인했다. GFM 표는 머리 줄에 `|` 를 요구하지 않고,
  // 머리 줄과 구분 줄의 칸 수가 같아야 하며, 구분 줄이 머리 줄의 컨테이너 안에 있어야 한다.
  {
    id: '129v 파이프 없는 머리 줄의 한 칸 표 뒤 태그 줄이 연 HTML 블록 안의 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #파이프없음'],
    mutate: append('docs/spec.md', NL + 'abc' + NL + '---|' + NL + '<span>' + NL + '## 파이프없음' + NL + NL + '[a](#파이프없음)' + NL),
  },
  {
    // 항목 둘째 줄이 머리면 문단 갈래가, 항목 첫 줄이 머리면 목록 갈래가 가른다 — 둘 다 본다.
    id: '129w 목록 항목 안의 한 칸 표 뒤 태그 줄이 연 HTML 블록 안의 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #목록-한칸', 'docs/spec.md : 끊긴 조각 #항목-첫줄'],
    mutate: append(
      'docs/spec.md',
      NL + '- 항목' + NL + '  abc' + NL + '  ---|' + NL + '  <span>' + NL + '  ## 목록 한칸' + NL + NL +
        '- abc' + NL + '  ---|' + NL + '  <span>' + NL + '  ## 항목 첫줄' + NL + NL + '[a](#목록-한칸) [b](#항목-첫줄)' + NL
    ),
  },
  {
    // 목록 항목 줄은 표 머리가 아니다 — 0열 구분 줄은 그 항목 문단의 게으른 이음 줄이다. 목록 맥락이 남아 있어야
    // 깊이 들여 쓴 태그 줄을 모르는 꼴로 센다 (d084e95 에서 생긴 회귀).
    id: '129x 표 머리처럼 보이는 목록 항목 뒤 깊이 들여 쓴 HTML 블록이 든 파일의 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 조각 링크 #세-층 — docs/spec.md 의 헤딩 "<div>" 은 앵커를 계산할 줄 모르는 꼴이다'],
    mutate: append(
      'docs/spec.md',
      NL + '- a | b' + NL + '|---|---|' + NL + NL + '    <div>' + NL + '  ## 숨은목표' + NL + NL + '[a](#세-층)' + NL
    ),
  },
  {
    // 대조군. 칸 수가 다르면 표가 아니다(코드 스팬 안의 `|` 도 칸을 가른다). 목록 문단 뒤 0열 구분 줄은 게으른
    // 이음 줄이다. 문단을 끊는 헤딩 줄은 표 머리가 아니다. 넷 다 GitHub 에서 뒤 헤딩이 보인다.
    id: '129y 칸 수가 다르거나 컨테이너 밖이거나 헤딩인 줄은 표 머리가 아니다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL + '문단' + NL + 'a | b | c' + NL + '|---|' + NL + '<span>' + NL + '## 셀수 뒤둘' + NL + NL +
        '- 항목' + NL + '  a | b' + NL + '|---|---|' + NL + '  <span>' + NL + '  ## 목록 지연' + NL + NL +
        '문단' + NL + 'a | b' + NL + '|---|---|---|' + NL + '<span>' + NL + '## 셀수 셋' + NL + NL +
        '문단' + NL + '`a|b`' + NL + '---|' + NL + '<span>' + NL + '## 스팬 파이프' + NL + NL +
        '문단' + NL + '# 헤딩 | x' + NL + '|---|---|' + NL + '<span>' + NL + '## 머리뒤' + NL + NL +
        '[a](#셀수-뒤둘) [b](#목록-지연) [c](#셀수-셋) [d](#스팬-파이프) [e](#머리뒤)' + NL
    ),
  },
  // 129z–129zc 는 2026-12-09 6차 리뷰가 찾았다 — GitHub 렌더로 확인했다.
  {
    // 게으른 이음 줄도 문단의 마지막 줄이라 표 머리가 된다 — 구분 줄이 그 문단의 컨테이너 안이면 항목 안의 표다.
    id: '129z 게으른 이음 줄을 머리로 삼은 항목 안 표 뒤 태그 줄이 연 HTML 블록 안의 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #지연-머리'],
    mutate: append(
      'docs/spec.md',
      NL + '- 항목' + NL + 'a | b' + NL + '  |---|---|' + NL + '  <span>' + NL + '  ## 지연 머리' + NL + NL + '[a](#지연-머리)' + NL
    ),
  },
  {
    // 이스케이프한 `|` 는 칸을 가르지 않는다 — `a \| b` 는 한 칸이라 `---|` 와 칸 수가 같다.
    id: '129zb 이스케이프한 파이프가 든 한 칸 표 뒤 태그 줄이 연 HTML 블록 안의 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #이스케이프-칸'],
    mutate: append(
      'docs/spec.md',
      NL + '문단' + NL + 'a ' + BS + '| b' + NL + '---|' + NL + '<span>' + NL + '## 이스케이프 칸' + NL + NL + '[a](#이스케이프-칸)' + NL
    ),
  },
  {
    // 구분 줄 앞의 `|` 는 칸이 아니다 — `|---` 는 한 칸이다.
    id: '129zc 앞 파이프 구분 줄의 한 칸 표 뒤 태그 줄이 연 HTML 블록 안의 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #앞파이프'],
    mutate: append('docs/spec.md', NL + 'abc' + NL + '|---' + NL + '<span>' + NL + '## 앞파이프' + NL + NL + '[a](#앞파이프)' + NL),
  },
  // 두 겹 이상의 컨테이너는 모델링하지 않는다 — 그 안에서 열린 HTML 블록은 모르는 꼴이다.
  ...[
    // `- > <div>` 는 이제 안다(144zzp·129p2) — 아직 모르는 꼴은 인용 안 목록 항목의 HTML 이다
    ['129p', '- > - <div>', '- > - <div>' + NL + '  >   ## 중첩 절'],
    // 목록·인용 안의 setext 도 헤딩이다.
    ['129f', '- 목중복', '- 목중복' + NL + '  ---'],
    ['129g', '> 인용 제목', '> 인용 제목' + NL + '> ---'],
    // `<b>` 로 시작하는 줄은 HTML 블록이 아니라 문단이다 — 그 아래 밑줄은 setext 다.
    ['129h', '<b>굵은</b> 제목', '<b>굵은</b> 제목' + NL + '---'],
  ].map(([id, shown, block]) => ({
    id: `${id} 앵커를 계산할 줄 모르는 꼴("${shown}")이 든 파일의 조각은 운다`,
    expect: 'fail',
    mentions: [`docs/spec.md : 조각 링크 #세-층 — docs/spec.md 의 헤딩 "${shown}" 은 앵커를 계산할 줄 모르는 꼴이다`],
    mutate: append('docs/spec.md', NL + block + NL + NL + '[a](#세-층)' + NL),
  })),
  {
    // 4차 리뷰 — 항목 첫 줄 인용의 HTML 블록(`- > <div>`)은 이제 HTML 로 읽는다. 그 안의 `##` 는 헤딩이 아니다(GitHub 렌더)
    id: '129p2 항목 첫 줄 인용의 HTML 블록 안 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #중첩-절'],
    mutate: append('docs/spec.md', NL + '- > <div>' + NL + '  > ## 중첩 절' + NL + NL + '[a](#중첩-절)' + NL),
  },
  {
    // GitHub(cmark-gfm)의 블록 태그 목록에는 `source` 가 있다 — 문단을 끊고 HTML 블록을 연다.
    id: '129i source 태그 블록 안의 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #소스-절'],
    mutate: append('docs/spec.md', NL + '문단' + NL + '<source src="a">' + NL + '## 소스 절' + NL + NL + '[a](#소스-절)' + NL),
  },
  {
    // 대조군. 7 꼴 태그 줄(`<search>`·`<span>`)은 문단을 끊지 못한다 — 문단이 들여 쓴 줄로 이어졌어도,
    // `<b>` 로 시작했어도 그렇다. 그 뒤 `##` 는 헤딩이다. `- 항목` 아래 `---` 는 수평선이다.
    id: '129j 문단 안의 태그 줄과 목록 뒤 수평선은 헤딩을 숨기지 않는다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL + '문단' + NL + '<search>' + NL + '## 검색 절' + NL + NL +
        '문단' + NL + '    이음 줄' + NL + '<span>' + NL + '## 스팬 절' + NL + NL +
        '<b>굵게</b> 시작 문장' + NL + '<span>' + NL + '## 헤딩가' + NL + NL +
        '- 항목' + NL + '---' + NL + NL +
        '[a](#검색-절) [b](#스팬-절) [c](#헤딩가)' + NL
    ),
  },
  {
    // 대조군. HTML 블록 안의 펜스 줄은 펜스가 아니다 — 빈 줄에서 블록이 끝나면 그 뒤 `##` 는 헤딩이다.
    id: '129k HTML 블록 안의 펜스 줄은 펜스를 열지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '<div>' + NL + F3 + NL + NL + '## 펜스 뒤 절' + NL + NL + '[a](#펜스-뒤-절)' + NL),
  },
  {
    // 대조군. 이스케이프한 `\<h2>` 는 글자이고, 주석 안의 `<h2>` 는 렌더되지 않는다 — 날 헤딩 태그가 아니다.
    id: '129l 글자인 <h2> 와 주석 안의 <h2> 는 모르는 꼴이 아니다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL + '예시 ' + BS + '<h2> 는 글자다.' + NL + NL + '<!--' + NL + '<h2>주석</h2>' + NL + '-->' + NL + NL + '[a](#세-층)' + NL
    ),
  },
  {
    // 129b 의 대조군. HTML 블록은 빈 줄에서 끝난다 — 그 뒤의 `##` 는 헤딩이다 (README 의 <details> 가 이 꼴이다).
    id: '129c 빈 줄로 끝난 HTML 블록 뒤의 헤딩은 헤딩이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '<div>' + NL + NL + '## 밖 절' + NL + NL + '</div>' + NL + NL + '[a](#밖-절)' + NL),
  },

  // 검사 24. `§` 참조가 무엇의 절인지 밝히고, 그 절이 있는가 (감사 F045, 2026-12-09).
  // 맨 `§N` 은 기계로 대상을 가릴 수 없다 — ADR 안의 `§9` 는 plan.md 의 9절도 D33 의 9절도 될 수 있었다.
  {
    id: '130 맨 §N 은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '무엇의 절인지 밝히지 않은 §7'],
    mutate: append('docs/spec.md', NL + '자세한 것은 §7 을 따른다.' + NL),
  },
  {
    // 낱말(`plan`)은 대상이 아니다 — 파일은 링크나 코드 스팬으로 밝힌다.
    id: '130b 낱말로 가리킨 § 도 운다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §9'],
    mutate: append('docs/spec.md', NL + 'plan §9 를 본다.' + NL),
  },
  {
    id: '131 링크로 밝힌 파일에 그 절이 없으면 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '§11 — docs/plan.md 에 그런 절이 없다'],
    mutate: append('docs/spec.md', NL + '[plan.md](plan.md) §11 을 따른다.' + NL),
  },
  {
    // `§7·§11` 의 둘째는 앞의 대상(plan.md)에서 찾는다 — 맨 § 로 접히면 다른 이유로 운다.
    id: '131b 이어 쓴 § 는 앞의 대상에서 찾는다',
    expect: 'fail',
    mentions: ['§11 — docs/plan.md 에 그런 절이 없다'],
    absent: ['밝히지 않은 §11'],
    mutate: append('docs/spec.md', NL + '[plan.md](plan.md) §7·§11 을 따른다.' + NL),
  },
  {
    // 대조군. 밝힌 꼴은 다 통과한다 — 링크 · 코드 스팬(`저장소:경로` 포함) · 결정 번호 · 이어 쓴 꼴 ·
    // 조사가 붙은 이름 § · 결정 번호 §. 코드 스팬·펜스·링크 글 안의 § 는 참조로 세지 않는다.
    id: '132 밝힌 § 참조는 물지 않는다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL +
        '[plan.md](plan.md) §7·§9, `plan.md` §5와 §6, `Sillok:docs/plan.md` §4, D33 §8, D30 §1·D34 §3, ' +
        '[data-model.md](data-model.md) §인덱스의 표, [ADR](../adr/0001-v1-stack-decisions.md) §D21·§D25 를 본다.' +
        NL + NL +
        '`§7` 은 예시다. [§D16 정본](../adr/0001-v1-stack-decisions.md#d16-환경변수-계약)' +
        NL + NL + F3 + 'text' + NL + '§7 을 따른다' + NL + F3 + NL
    ),
  },
  {
    // 132 의 대조군 하나 더. 백틱 둘로 연 코드 스팬은 안에 백틱을 품을 수 있다 — 같은 길이의 백틱 줄이 닫는다
    // (CommonMark). 백틱 하나짜리만 스팬으로 보던 판은 안의 `§99` 를 `plan.md` 의 절 참조로 읽고 울었다
    // (2026-12-09 conventions.md 의 설명문이 실제로 그렇게 걸렸다).
    id: '132b 백틱 여럿으로 연 코드 스팬 안의 § 는 참조로 세지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '예시 `` `plan.md` §99 `` 와 ``` ``D30`` §99 ``` 는 참조가 아니다.' + NL),
  },
  {
    id: '133 결정 번호에 그 절이 없으면 운다',
    expect: 'fail',
    mentions: ['§8 — ADR D30 에 그런 절이 없다'],
    mutate: append('docs/spec.md', NL + 'D30 §8 을 따른다.' + NL),
  },
  {
    id: '133b 없는 결정 번호의 § 는 운다',
    expect: 'fail',
    mentions: ['D1000 §1 — ADR 에 D1000 절이 없다'],
    mutate: append('docs/spec.md', NL + 'D1000 §1 을 따른다.' + NL),
  },
  {
    id: '134 코드 스팬의 파일을 찾지 못하면 운다',
    expect: 'fail',
    mentions: ['`없는파일.md` §1 — 그 이름의 .md 를 하나로 찾지 못했다'],
    mutate: append('docs/spec.md', NL + '`없는파일.md` §1 을 따른다.' + NL),
  },
  {
    // 9단계가 plan.md 의 절을 옮기면 그 번호를 가리키던 사본이 다 울어야 한다 — 이 검사의 쓸모다.
    id: '135 plan.md 의 절 번호가 바뀌면 그것을 가리키던 § 가 운다',
    expect: 'fail',
    mentions: ['§9 — docs/plan.md 에 그런 절이 없다'],
    mutate: (dir) => edit(dir, 'docs/plan.md', (t) => t.replace('## 9. v1 완료 조건', '## 11. v1 완료 조건')),
  },
  {
    id: '136 이름으로 가리킨 절의 제목이 바뀌면 운다',
    expect: 'fail',
    mentions: ['§인덱스 — docs/data-model.md 에 그런 절이 없다'],
    mutate: (dir) => edit(dir, 'docs/data-model.md', (t) => t.replace(NL + '## 인덱스', NL + '## 색인 목록')),
  },
  {
    // `아래 §N` 은 같은 절 안의 뒤쪽에서만 찾는다. D30 의 6절이 사라졌는데 뒤의 D33 6절이 대신 맞으면 안 된다.
    id: '137 아래 §N 은 같은 절을 넘어 찾지 않는다',
    expect: 'fail',
    mentions: ['아래 §6 — 이 줄 뒤 같은 절 안에 그런 절이 없다'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('### 6. 응답과 카운터', '### 응답과 카운터')),
  },
  {
    // 137 은 `###` 안의 줄이다. 결정 머리말(`##`) 바로 아래 줄은 형제 결정의 **하위 절**까지 내려가면 안 된다 —
    // D31 에는 6절이 없는데 D33 의 `### 6.` 이 맞아 통과했다 (2026-12-09 리뷰).
    id: '137b 결정 머리말 아래의 아래 §N 은 다른 결정의 하위 절에서 찾지 않는다',
    expect: 'fail',
    mentions: ['아래 §6 — 이 줄 뒤 같은 절 안에 그런 절이 없다'],
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace(
          '## D31 — 백필은 `sillok ingest` 의 마지막 패스다 (2026-09-01 확정)',
          '## D31 — 백필은 `sillok ingest` 의 마지막 패스다 (2026-09-01 확정)' + NL + NL + '자세한 것은 아래 §6 을 본다.'
        )
      ),
  },
  {
    // 137b 의 대조군. 결정 머리말 아래 줄의 `아래 §N` 은 **그 결정 자신의** 하위 절에서 찾는다 — D30 에는 6절이 있다.
    id: '137c 결정 머리말 아래의 아래 §N 은 자기 하위 절에 맞는다',
    expect: 'pass',
    mutate: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace(
          '## D30 — ingest 의 결정론(확장자 · 해시 · `commit_sha` · 삭제 · 청크) (2026-09-01 확정)',
          '## D30 — ingest 의 결정론(확장자 · 해시 · `commit_sha` · 삭제 · 청크) (2026-09-01 확정)' + NL + NL + '자세한 것은 아래 §6 을 본다.'
        )
      ),
  },
  {
    // `&sect;` 도 § 로 렌더된다 (GitHub 렌더로 확인).
    id: '138b 엔티티로 쓴 맨 § 도 운다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §7'],
    mutate: append('docs/spec.md', NL + '&sect;7 을 본다.' + NL),
  },
  {
    // 숫자 엔티티는 0 을 앞에 붙여도, x 를 대문자로 써도 § 다 (3차 리뷰 D).
    id: '138c 0 을 붙인 숫자 엔티티로 쓴 맨 § 도 운다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §7'],
    mutate: append('docs/spec.md', NL + '&#x00A7;7 을 본다.' + NL),
  },
  {
    // 대조군. 이스케이프한 `\&sect;` 는 엔티티가 아니라 글자다.
    id: '138d 이스케이프한 엔티티는 § 가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '예시 ' + BS + '&sect;7 은 글자다.' + NL),
  },
  {
    // 역슬래시로 이스케이프한 백틱은 코드 스팬을 열지 않는다 — 그 사이의 § 는 산문이다.
    id: '138 이스케이프한 백틱 사이의 맨 § 도 운다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §7'],
    mutate: append('docs/spec.md', NL + BS + '` 맨 §7 ' + BS + '`' + NL),
  },
  {
    // 파일로 밝힌 절 번호는 그 파일의 `##` 이하 수준에서만 찾는다. ADR 의 `### 9.` 는 D33 의 하위 절이다 —
    // 파일로 밝혀도 맞으면 이 검사가 없애려던 모호함(맨 §9)이 그대로 돌아온다.
    id: '139 파일로 밝힌 절 번호는 하위 절에 맞지 않는다',
    expect: 'fail',
    mentions: ['§9 — adr/0001-v1-stack-decisions.md 에 그런 절이 없다'],
    mutate: append('docs/spec.md', NL + '[ADR](../adr/0001-v1-stack-decisions.md) §9 를 본다.' + NL),
  },
  {
    // 139 와 같은 까닭이 이름에도 있다 — ADR 에는 `조용히 틀리는 자리` 가 `###` 로 여럿이다 (2026-12-09 재리뷰).
    id: '139b 파일로 밝힌 절 이름이 여러 절에 맞으면 운다',
    expect: 'fail',
    mentions: ['adr/0001-v1-stack-decisions.md 에 그 이름으로 시작하는 절이 여럿이다'],
    mutate: append('docs/spec.md', NL + '[ADR](../adr/0001-v1-stack-decisions.md) §조용히 틀리는 자리 를 본다.' + NL),
  },
  {
    // 대조군. 이름이 다른 절의 앞머리이면(README.ko 의 `## 문서` 와 `### 문서 검색`) 가장 길게 맞는 절이 그 절이다 (3차 리뷰 T01).
    id: '139c 앞머리로만 겹치는 절 이름은 가장 길게 맞는 절이다',
    expect: 'pass',
    // 이름 뒤에 이어 쓴 § 는 대상을 물려받지 않는다 — 이름이 어디서 끝나는지 모른다. 그래서 둘 다 대상을 밝힌다.
    mutate: append(
      'docs/spec.md',
      NL + '[README](../README.ko.md) §문서 검색 을 본다. [README](../README.ko.md) §문서 변경 제안 도 본다.' + NL
    ),
  },
  {
    // 목록 항목에서 열린 HTML 블록 안의 펜스 줄도 펜스가 아니다 — 블록이 끝난 뒤는 산문이다 (3차 리뷰 C).
    id: '140e 목록 항목의 HTML 블록 안 펜스 줄 뒤 산문의 맨 § 도 운다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §7'],
    mutate: append('docs/spec.md', NL + '- <div>' + NL + '  ' + F3 + NL + NL + '맨 §7 을 본다.' + NL),
  },
  {
    // 백틱 펜스의 정보 문자열에는 백틱이 없다 — "```a`b" 는 펜스가 아니라 글이다 (GitHub 렌더로 확인).
    id: '140c 정보 문자열에 백틱이 든 줄은 펜스를 열지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §7'],
    mutate: append('docs/spec.md', NL + F3 + 'a`b' + NL + '맨 §7 을 본다.' + NL),
  },
  {
    // HTML 블록 안의 펜스 줄은 펜스가 아니다 — 블록이 빈 줄에서 끝나면 그 뒤는 산문이다.
    id: '140d HTML 블록 안의 펜스 줄 뒤 산문의 맨 § 도 운다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §7'],
    mutate: append('docs/spec.md', NL + '<div>' + NL + F3 + NL + NL + '맨 §7 을 본다.' + NL),
  },
  {
    // 닫는 펜스는 뒤가 비어야 한다 — `${F3} 끝` 은 펜스 안의 글이다. 그것을 닫는 줄로 보면 그 뒤 산문이 펜스로 숨는다.
    id: '140 뒤에 글이 붙은 펜스 줄은 닫지 않는다 (검사 24)',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §7'],
    mutate: append(
      'docs/spec.md',
      NL + F3 + 'text' + NL + F3 + ' 끝' + NL + F3 + NL + '맨 §7 을 본다.' + NL + F3 + 'text' + NL + F3 + ' 끝' + NL + F3 + NL
    ),
  },
  {
    // 140 과 같은 펜스 규칙을 검사 8 이 쓰는 stripCode 도 따른다.
    id: '140b 뒤에 글이 붙은 펜스 줄은 닫지 않는다 (검사 10)',
    expect: 'fail',
    mentions: ['테스트 수치'],
    mutate: append(
      'docs/spec.md',
      NL + F3 + 'text' + NL + F3 + ' 끝' + NL + F3 + NL + '검사 결과는 42 passed 였다.' + NL + F3 + 'text' + NL + F3 + ' 끝' + NL + F3 + NL
    ),
  },
  {
    // 링크 글 안의 § 는 그 링크의 대상에서 찾는다 — 조각이 없는 링크면 검사 23 도 보지 않는다.
    id: '141 링크 글 안의 § 는 그 링크의 대상에서 찾는다',
    expect: 'fail',
    mentions: ['§11 — docs/plan.md 에 그런 절이 없다'],
    mutate: append('docs/spec.md', NL + '[§11 절](plan.md) 을 본다.' + NL),
  },
  {
    // 바깥 문서의 절은 확인할 수 없다 — 확인할 수 없는 것은 통과시키지 않는다 (검사 23 의 .md 아닌 조각과 같다).
    id: '141b 바깥 링크로 밝힌 § 는 운다',
    expect: 'fail',
    mentions: ['§3 — 바깥 문서 https://example.invalid/rfc 의 절은 확인할 수 없다'],
    mutate: append('docs/spec.md', NL + '[RFC](https://example.invalid/rfc) §3 을 본다.' + NL),
  },
  {
    // 확인을 건너뛰는 대상(없는 파일)도 이어 쓴 § 에 물려준다 — 물려주지 않던 동안 §2 가 맨 § 로 울었다 (2026-12-11 실측).
    // 끊긴 링크 자체는 검사 4 가 운다.
    id: '141c 끊긴 링크로 밝힌 § 에 이어 쓴 § 는 맨 § 가 아니다',
    expect: 'fail',
    mentions: ['끊긴 링크 -> nope.md', '§2 — 링크의 파일 docs/nope.md 가 없다'],
    absent: ['밝히지 않은 §2'],
    mutate: append('docs/spec.md', NL + '[없는 문서](nope.md) §1·§2 를 본다.' + NL),
  },
  {
    id: '141d 바깥 링크로 밝힌 § 에 이어 쓴 § 도 바깥 문서의 절로 운다',
    expect: 'fail',
    mentions: ['§4 — 바깥 문서 https://example.invalid/rfc 의 절은 확인할 수 없다'],
    absent: ['밝히지 않은 §4'],
    mutate: append('docs/spec.md', NL + '[RFC](https://example.invalid/rfc) §3·§4 를 본다.' + NL),
  },
  {
    // 그때 검사 4 는 링크 글에 대괄호가 든 링크를 보지 못했다(`\[([^\]]*)\]\(`). 검사 24 가 없는 파일을 검사 4 에 맡기고
    // 건너뛰던 동안 이 줄은 초록이었다 — 이어 쓴 §2 만 우연히 맨 § 로 울었고, 물려주기를 고치자 그것마저 사라졌다 (리뷰 전 실측).
    // 검사 4 가 linkTargets 로 그 꼴을 보게 된 뒤로는 검사 4 도 운다(145 계열).
    id: '141e 링크 글에 대괄호가 든 링크로 밝힌 없는 파일의 § 도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md', '§1 — 링크의 파일 docs/nope.md 가 없다', '§2 — 링크의 파일 docs/nope.md 가 없다'],
    mutate: append('docs/spec.md', NL + '[a [b]](nope.md) §1·§2 를 본다.' + NL),
  },
  {
    // 같은 갈래의 배지 꼴. 저장소의 README 배지가 이 꼴이다(`[![…](…)](LICENSE)`) — 검사 4 도 이제 그 바깥 대상을 본다.
    id: '141f 배지 링크로 밝힌 없는 파일의 § 도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md', '§1 — 링크의 파일 docs/nope.md 가 없다'],
    mutate: append('docs/spec.md', NL + '[![x](https://example.invalid/a.svg)](nope.md) §1 을 본다.' + NL),
  },
  {
    // 이스케이프한 `\]` 의 가짜 링크는 링크가 아니다 — GitHub 은 글자와 맨 §1 로 그린다. 짝을 보지 않던 검사 24 는
    // 그 파일(plan.md)의 §1 로 확인해 초록이었다(main 560019b 실측). 이제 검사 4 와 같은 링크 판정으로 가려 맨 § 로 운다.
    id: '141g 이스케이프한 ] 의 가짜 링크로 밝힌 § 는 맨 § 로 운다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[링크 아님\\](plan.md) §1 을 본다.' + NL),
  },
  // 142 계열 — 목록 항목 안의 코드 펜스 (2026-12-09, #89 리뷰가 넘긴 1순위). GitHub 렌더로 정답을 정했다.
  // 목록 항목의 펜스는 그 항목의 들여쓰기를 뗀 몸으로 열고 닫으며, 항목이 끝나면 같이 닫힌다. 표지 줄에서 연 펜스를
  // 모르던 판은 닫는 펜스 줄을 여는 줄로 읽어 짝이 뒤집혔다 — 그 사이 산문이 검사 8·10·24 에서 빠졌다.
  {
    id: '142 번호 목록 표지 줄에서 연 펜스 둘 사이 산문의 맨 § 는 운다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §7'],
    mutate: append(
      'docs/spec.md',
      NL + '1. ```bash' + NL + '   echo 하나' + NL + '   ```' + NL + NL + '사이 글은 §7 을 본다.' + NL + NL +
        '2. ```bash' + NL + '   echo 둘' + NL + '   ```' + NL
    ),
  },
  {
    id: '142b 번호 목록 표지 줄에서 연 펜스 둘 사이 산문의 지시어는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append(
      'docs/spec.md',
      NL + '1. ```bash' + NL + '   echo 하나' + NL + '   ```' + NL + NL + '사이 글은 이 PR 을 본다.' + NL + NL +
        '2. ```bash' + NL + '   echo 둘' + NL + '   ```' + NL
    ),
  },
  {
    id: '142c 목록 표지 줄에서 연 펜스 안의 ## 를 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #코드주석'],
    mutate: append(
      'docs/spec.md',
      NL + '- ```bash' + NL + '  ## 코드주석' + NL + '  ```' + NL + NL + '- ```bash' + NL + '  ## 코드주석둘' + NL + '  ```' + NL +
        NL + '[a](#코드주석)' + NL
    ),
  },
  {
    // 표지 둘이 한 줄에 있으면 안쪽 항목의 들여쓰기가 펜스의 몸이다.
    id: '142d 두 겹 목록 표지 줄에서 연 펜스 둘 사이 산문의 맨 § 는 운다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §7'],
    mutate: append(
      'docs/spec.md',
      NL + '- - ```bash' + NL + '    echo 하나' + NL + '    ```' + NL + NL + '사이 글은 §7 을 본다.' + NL + NL +
        '- - ```bash' + NL + '    echo 둘' + NL + '    ```' + NL
    ),
  },
  {
    // 항목이 끝나면 그 안의 펜스도 닫힌다 — 닫는 줄 없이 항목 밖으로 나온 글은 산문이다.
    id: '142e 항목이 끝나 닫힌 펜스 뒤 산문의 맨 § 는 운다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §7'],
    mutate: append('docs/spec.md', NL + '- ```bash' + NL + '  echo' + NL + '항목 밖 글은 §7 을 본다.' + NL),
  },
  {
    // 대조군. 항목 안에서 빈 줄 뒤 네 칸 들여 쓴 펜스는 항목의 펜스다(항목 들여쓰기 3 을 떼면 한 칸).
    id: '142f 항목 안에서 깊이 들여 쓴 펜스 안의 § 는 참조가 아니다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL + '1. 항목' + NL + NL + '    ```bash' + NL + '    코드 안 §7' + NL + '    ```' + NL + NL + '## 뒤절' + NL + NL + '[a](#뒤절)' + NL
    ),
  },
  {
    // 대조군. 두 겹 번호 목록의 둘째 표지 줄에서 연 펜스.
    id: '142g 두 겹 번호 목록 표지 줄에서 연 펜스 안의 § 는 참조가 아니다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL + '1. 하나' + NL + '   1. ```bash' + NL + '      코드 안 §7' + NL + '      ```' + NL + NL + '## 깊은 뒤' + NL + NL +
        '[a](#깊은-뒤)' + NL
    ),
  },
  {
    // 대조군. 표지 줄에서 연 펜스 하나 — 닫는 줄을 여는 줄로 읽던 판은 닫히지 않은 펜스로 울었다.
    id: '142h 목록 표지 줄에서 연 펜스는 닫히지 않은 펜스가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- ```bash' + NL + '  echo' + NL + '  ```' + NL),
  },
  {
    // 닫는 펜스 줄도 항목의 몸으로 본다 — 네 칸 들여 쓴 닫는 줄은 항목 들여쓰기 3 을 떼면 한 칸이다. 그 뒤 항목 안 글은 산문이다.
    id: '142i 항목 안에서 깊이 들여 쓴 펜스가 닫힌 뒤 항목 안 산문의 지시어는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append(
      'docs/spec.md',
      NL + '1. 항목' + NL + NL + '    ```bash' + NL + '    코드' + NL + '    ```' + NL + '    항목 안 글은 이 PR 을 본다.' + NL
    ),
  },
  {
    // 게으른 이음 줄은 항목을 닫지 않는다 — 그 뒤 펜스는 항목 안이고, 항목 밖으로 나온 글에서 같이 닫힌다.
    id: '142m 게으른 이음 줄 뒤 항목 안 펜스가 항목과 같이 닫힌 뒤 산문의 지시어는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append(
      'docs/spec.md',
      NL + '- 항목' + NL + '이음 줄' + NL + '  ```bash' + NL + '  echo' + NL + '바깥 글은 이 PR 을 본다.' + NL
    ),
  },
  {
    // 문단 안의 `2.` 는 문단을 끊지 못해 항목이 아니다 — 그 뒤 백틱은 펜스가 아니라 글이다.
    id: '142j 문단을 잇는 번호 줄의 백틱 뒤 산문의 지시어는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '문단' + NL + '2. ```bash' + NL + '   이어진 글은 이 PR 을 본다.' + NL),
  },
  {
    // `* * *` 는 수평선이지 목록 항목이 아니다 — 그 뒤 두 칸 들여 쓴 펜스는 맨 위 펜스라 끝까지 닫히지 않는다.
    id: '142k 수평선 뒤 들여 쓴 펜스는 항목 안이 아니라 닫히지 않은 펜스다',
    expect: 'fail',
    mentions: ['docs/spec.md : 닫히지 않은 코드 펜스'],
    absent: ['"이 PR"'],
    mutate: append('docs/spec.md', NL + '* * *' + NL + '  ```bash' + NL + '  echo' + NL + '펜스 안 글은 이 PR 을 본다.' + NL),
  },
  {
    // 한 줄에 표지가 둘이면 펜스는 안쪽 항목의 것이다 — 안쪽 항목이 끝나면 닫히고, 바깥 항목 안 글은 산문이다.
    id: '142l 두 겹 표지 줄 펜스가 닫힌 뒤 바깥 항목 안 산문의 지시어는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- - ```bash' + NL + '    echo' + NL + '    ```' + NL + '  바깥 항목 글은 이 PR 을 본다.' + NL),
  },
  {
    // 표지 줄에서 펜스를 연 항목도 목록 맥락이다 — 그 뒤 깊이 들여 쓴 HTML 블록은 항목 안이라 모르는 꼴이다(129s 와 같은 까닭).
    id: '142n 표지 줄 펜스 항목 뒤 깊이 들여 쓴 HTML 블록이 든 파일의 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 조각 링크 #세-층 — docs/spec.md 의 헤딩 "<div>" 은 앵커를 계산할 줄 모르는 꼴이다'],
    mutate: append(
      'docs/spec.md',
      NL + '- ```bash' + NL + '  echo' + NL + '  ```' + NL + NL + '    <div>' + NL + '  ## 숨은펜스뒤' + NL + NL + '[a](#세-층)' + NL
    ),
  },
  // 142o–142u 는 2026-12-09 독립 리뷰(dcdd659)가 찾았다 — GitHub 렌더로 확인했다.
  {
    // 내용 없이 연 항목 뒤에 빈 줄이 오면 그 항목은 끝난다 — 그 뒤 두 칸 들여 쓴 펜스는 맨 위 펜스다.
    id: '142o 빈 표지 항목이 빈 줄로 끝난 뒤의 펜스는 항목 밖이다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"', 'docs/spec.md : 끊긴 조각 #숨은빈항목'],
    mutate: append(
      'docs/spec.md',
      NL + '-' + NL + NL + '  ```' + NL + '## 숨은빈항목' + NL + '  ```' + NL + NL + '사이 글은 이 PR 을 본다.' + NL + NL +
        '- x' + NL + '  ```' + NL + '끝' + NL + NL + '[a](#숨은빈항목)' + NL
    ),
  },
  {
    // 대조군. 빈 번호 항목이 빈 줄로 끝난 뒤 맨 위 펜스 안의 0열 줄은 코드이고, 펜스가 닫힌 뒤 헤딩은 헤딩이다.
    id: '142p 빈 표지 항목이 빈 줄로 끝난 뒤 맨 위 펜스 안의 § 는 참조가 아니다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL + '1.' + NL + NL + '   ```bash' + NL + '코드 줄 §7' + NL + '   ```' + NL + NL + '## 빈 뒤' + NL + NL + '[a](#빈-뒤)' + NL
    ),
  },
  {
    // 표지 뒤 공백이 다섯 칸 이상이면 항목 들여쓰기는 표지 + 1 이고 내용은 들여 쓴 코드다 — 펜스가 아니다.
    id: '142q 표지 뒤 공백 다섯 칸 뒤의 백틱은 펜스가 아니라 다음 줄은 산문이다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '-     ```bash' + NL + '     둘째 글은 이 PR 을 본다.' + NL + NL + '끝 글' + NL),
  },
  {
    id: '142r 번호 표지 뒤 공백 여섯 칸 뒤의 백틱은 펜스가 아니라 다음 줄은 산문이다',
    expect: 'fail',
    mutate: append('docs/spec.md', NL + '1.      ```bash' + NL + '      둘째 글은 이 PR 을 본다.' + NL + NL + '끝 글' + NL),
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
  },
  {
    // 내용 없는 표지 뒤 공백은 들여쓰기 폭이 아니다 — 폭은 표지 + 1 이라 두 칸 들여 쓴 펜스는 항목 안이다(main 부터의 누수).
    id: '142s 끝 공백만 있는 표지 항목 안 펜스가 항목과 같이 닫힌 뒤 산문의 지시어는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '-   ' + NL + '  ```bash' + NL + '  echo' + NL + '바깥 글은 이 PR 을 본다.' + NL),
  },
  {
    // 항목 들여쓰기 폭은 표지 뒤 공백(네 칸까지)을 센다 — `-   ` 는 네 칸이라 두 칸 들여 쓴 글은 항목 밖이다.
    id: '142t 표지 뒤 공백이 넓은 항목 펜스 뒤 덜 들여 쓴 산문의 지시어는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '-   ```bash' + NL + '    echo' + NL + '  바깥 글은 이 PR 을 본다.' + NL),
  },
  {
    // 항목 들여쓰기 폭은 표지 앞 들여쓰기도 센다 — ` - ` 는 세 칸이다.
    id: '142u 표지 앞이 들여 쓰인 항목 펜스 뒤 덜 들여 쓴 산문의 지시어는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + ' - ```bash' + NL + '   echo' + NL + '  바깥 글은 이 PR 을 본다.' + NL),
  },
  {
    // 대조군. 표지 뒤 공백 다섯 칸 뒤의 백틱은 들여 쓴 코드라 닫는 줄이 없어도 닫히지 않은 펜스가 아니다.
    id: '142v 표지 뒤 공백 다섯 칸 뒤의 백틱은 닫히지 않은 펜스가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '-     ```bash' + NL + '      echo' + NL),
  },
  // 142w–142z 는 2026-12-09 확인 리뷰(8336473)가 찾았다 — GitHub 렌더로 확인했다.
  {
    // 탭은 다음 4 의 배수 칸까지다 — `- ` 뒤 탭은 두 칸이라 표지 뒤 공백은 세 칸(좁다)이고 펜스는 항목 안이다.
    id: '142w 표지 뒤 공백과 탭 뒤 펜스가 닫힌 뒤 덜 들여 쓴 산문의 지시어는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- \t```bash' + NL + NL + '    code' + NL + '    ```' + NL + '  사이 글은 이 PR 을 본다.' + NL),
  },
  {
    // 대조군. `-` 뒤 탭은 세 칸이라 항목 들여쓰기는 넷 — 네 칸 들여 쓴 줄은 펜스 안이다.
    id: '142x 표지 뒤 탭 하나의 펜스 안 § 는 참조가 아니다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL + '-\t```bash' + NL + '    코드 줄 §7' + NL + '    ```' + NL + NL + '## 탭 뒤' + NL + NL + '[a](#탭-뒤)' + NL
    ),
  },
  {
    // `-` 뒤 탭은 세 칸 — 항목 들여쓰기는 넷이라 두 칸 들여 쓴 글은 항목 밖이고 펜스는 거기서 닫힌다.
    id: '142xb 표지 뒤 탭 하나의 펜스가 항목과 같이 닫힌 뒤 산문의 지시어는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '-\t```bash' + NL + '  바깥 글은 이 PR 을 본다.' + NL),
  },
  {
    // 대조군. 겹친 표지의 빈 안쪽 항목만 빈 줄에서 끝나고 바깥 항목은 남는다 — 그 뒤 네 칸 줄은 바깥 항목의 펜스다.
    id: '142y 겹친 빈 표지 뒤 빈 줄 다음 바깥 항목 펜스 안의 § 는 참조가 아니다',
    expect: 'pass',
    mutate: append(
      'docs/spec.md',
      NL + '- -' + NL + NL + '    ```' + NL + '  코드 둘째 §7' + NL + '  ```' + NL + NL + '## 겹 뒤' + NL + NL + '[a](#겹-뒤)' + NL
    ),
  },
  {
    // 빈 항목을 닫는 것은 바로 뒤 빈 줄 하나다 — 그다음 빈 줄은 바깥 항목을 닫지 않는다. 바깥 항목 펜스는 항목과 같이 닫힌다.
    id: '142z 빈 항목 뒤 빈 줄 둘 다음 바깥 항목 펜스가 닫힌 뒤 산문의 지시어는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append(
      'docs/spec.md',
      NL + '- a' + NL + NL + '  -' + NL + NL + NL + '  ```' + NL + '  code' + NL + '바깥 글은 이 PR 을 본다.' + NL + '- x' + NL + '  ```' + NL
    ),
  },
  // 142wc–142xd 는 2026-12-09 확인 리뷰(1603da8)가 찾았다 — GitHub 렌더로 확인했다.
  {
    // 표지 뒤가 탭으로 시작해 다섯 칸 이상이면 탭에서 한 칸만 표지 뒤 공백으로 쓰고 나머지 칸은 들여 쓴 코드다 —
    // 탭 글자를 통째로 떼면 남은 두 칸 뒤 백틱이 펜스로 열려 다음 줄을 숨긴다.
    id: '142wc 표지 뒤 탭과 공백이 다섯 칸을 넘는 백틱은 펜스가 아니라 다음 줄은 산문이다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '-\t  ```bash' + NL + '   둘째 글은 이 PR 을 본다.' + NL),
  },
  {
    id: '142wd 번호 표지 뒤 탭과 공백이 다섯 칸을 넘는 백틱은 펜스가 아니라 다음 줄은 산문이다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '1.\t   ```bash' + NL + '    둘째 글은 이 PR 을 본다.' + NL),
  },
  {
    // 대조군. 탭 칸은 줄 머리부터 센다 — 겹친 표지의 안쪽 `-` 는 셋째 칸이라 그 뒤 탭은 한 칸, 항목 들여쓰기는 넷.
    id: '142xc 겹친 표지 뒤 탭의 펜스 안 § 는 참조가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- -\t```bash' + NL + '    코드 줄 §7' + NL + '    ```' + NL),
  },
  {
    // 대조군. 표지 앞 들여쓰기도 칸이다 — ` -` 뒤 탭은 두 칸, 항목 들여쓰기는 넷.
    id: '142xd 표지 앞이 들여 쓰인 표지 뒤 탭의 펜스 안 § 는 참조가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + ' -\t```bash' + NL + '    코드 줄 §7' + NL + '    ```' + NL),
  },
  {
    id: '143a 맨 위 빈 줄 뒤 네 칸 들여 쓴 줄은 코드라 지시어를 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '문단' + NL + NL + '    이 PR 은 코드다' + NL),
  },
  {
    id: '143b 문단 바로 뒤 네 칸 들여 쓴 줄은 게으른 이음이라 지시어가 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '문단' + NL + '    이 PR 은 문단이다' + NL),
  },
  {
    id: '143c 항목이 0열 문단으로 끝난 뒤의 들여 쓴 줄은 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- 항목' + NL + NL + '문단' + NL + NL + '    이 PR 은 코드다' + NL),
  },
  {
    id: '143d 항목 안 빈 줄 뒤 네 칸은 항목의 문단이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- 항목' + NL + NL + '    이 PR 은 항목 문단이다' + NL),
  },
  {
    id: '143e 항목 안 빈 줄 뒤 여섯 칸은 항목 안의 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- 항목' + NL + NL + '      이 PR 은 코드다' + NL),
  },
  {
    id: '143f 넓은 표지 줄과 그 다음 줄은 항목 안의 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '-     첫 코드' + NL + '      이 PR 은 둘째 코드다' + NL),
  },
  {
    id: '143g 빈 줄을 사이에 둔 들여 쓴 줄도 같은 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '문단' + NL + NL + '    가' + NL + NL + '    이 PR 은 코드다' + NL),
  },
  {
    id: '143h 들여 쓴 코드 뒤 덜 들여 쓴 줄은 산문이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '문단' + NL + NL + '    코드' + NL + '이 PR 은 문단이다' + NL),
  },
  {
    id: '143i 헤딩 바로 뒤 들여 쓴 줄은 코드다 — 헤딩은 문단이 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '## 머리 143i' + NL + '    이 PR 은 코드다' + NL),
  },
  {
    id: '143j 맨 위의 탭 들여쓰기도 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '문단' + NL + NL + '\t' + '이 PR 은 코드다' + NL),
  },
  {
    id: '143k 항목 안의 탭은 칸으로 센다 — 폭 2 항목 뒤 탭은 두 칸이라 문단이고 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- 항목' + NL + NL + '\t' + '이 PR 은 항목 문단이다' + NL),
  },
  {
    id: '143l 인용 안의 펜스는 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> ```' + NL + '> 이 PR 은 코드다' + NL + '> ```' + NL),
  },
  {
    id: '143m 인용 안 펜스 뒤 > 없는 줄은 인용과 펜스를 닫고 산문이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> ```' + NL + '> 코드' + NL + '이 PR 은 문단이다' + NL),
  },
  {
    id: '143n 인용 안 펜스는 > 없는 빈 줄에서 닫힌다 — 다음 인용의 글은 산문이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> ```' + NL + '> 코드' + NL + NL + '> 이 PR 은 문단이다' + NL),
  },
  {
    id: '143o 인용 안 > 만 있는 줄은 문단을 끝내 그 뒤 들여 쓴 줄은 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> 문단' + NL + '>' + NL + '>     이 PR 은 코드다' + NL),
  },
  {
    id: '143p 인용 문단 바로 뒤 들여 쓴 줄은 이음이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> 문단' + NL + '>     이 PR 은 문단이다' + NL),
  },
  {
    id: '143q 인용 안 코드 뒤 > 없는 네 칸 줄은 맨 위 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '>     코드' + NL + '    이 PR 은 코드다' + NL),
  },
  {
    id: '143r > 뒤 탭은 두 칸뿐이라 코드가 아니고 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '>' + '\t' + '이 PR 은 문단이다' + NL),
  },
  {
    id: '143s 인용 안 > 만 있는 줄은 펜스 안에서는 코드의 빈 줄이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> ```' + NL + '> 코드' + NL + '>' + NL + '> 이 PR 은 코드다' + NL + '> ```' + NL),
  },
  {
    id: '143t 표 바로 뒤 들여 쓴 줄은 코드다 — 표는 문단이 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '| a |' + NL + '|---|' + NL + '    이 PR 은 코드다' + NL),
  },
  {
    id: '143t2 인용 안 표 뒤 들여 쓴 줄은 인용 안의 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> | 가 |' + NL + '> |---|' + NL + '>     이 PR 은 코드다' + NL),
  },
  {
    id: '143t3 인용 안 표 뒤 > 없는 0열 글은 새 문단이라 태그 줄이 블록을 열지 않고 헤딩이 산다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> | 가 |' + NL + '> |---|' + NL + '> | 나 |' + NL + '글' + NL + '<span>' + NL +
      '## 인용표뒤머리' + NL + NL + '[a](#인용표뒤머리)' + NL),
  },
  {
    id: '143t4 항목 안 표 뒤 0열 글은 새 문단이라 태그 줄이 블록을 열지 않고 헤딩이 산다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- 항목' + NL + NL + '  | 가 |' + NL + '  |---|' + NL + '  | 나 |' + NL + '글' + NL +
      '<span>' + NL + '## 항목표뒤머리' + NL + NL + '[a](#항목표뒤머리)' + NL),
  },
  {
    id: '143t5 두 겹 목록의 바깥 항목에서 연 HTML 블록은 0열 헤딩에서 항목과 같이 닫힌다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- 바깥' + NL + '  - 안' + NL + '  <span>' + NL + '## 두겹뒤머리' + NL + NL +
      '[a](#두겹뒤머리)' + NL),
  },
  {
    id: '143t6 | 하나뿐인 줄은 표 머리가 아니라 문단이고 태그 줄이 블록을 열지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '|' + NL + '|---|' + NL + '<span>' + NL + '## 막대머리' + NL + NL + '[a](#막대머리)' + NL),
  },
  {
    // 대조군 — 표 뒤 0열 줄이 정말 문단이 되었는지가 아니라 블록이 열렸는지를 보는 반대 방향: 빈 줄 뒤 태그 줄은 블록이다
    id: '143t7 표 뒤 빈 줄 다음 태그 줄은 HTML 블록이라 그 안 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['끊긴 조각 #표뒤숨은머리'],
    mutate: append('docs/spec.md', NL + '| 가 |' + NL + '|---|' + NL + NL + '<span>' + NL + '## 표뒤숨은머리' + NL + NL +
      '[a](#표뒤숨은머리)' + NL),
  },
  {
    id: '143x 백슬래시 둘 뒤의 &sect; 는 § 로 그려져 맨 절 참조로 운다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §5'],
    mutate: append('docs/spec.md', NL + '본문은 ' + String.fromCharCode(92).repeat(2) + '&sect;5 를 본다.' + NL),
  },
  {
    id: '143y 백슬래시 셋 뒤의 &sect; 는 글자 그대로라 참조가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '본문은 ' + String.fromCharCode(92).repeat(3) + '&sect;5 를 본다.' + NL),
  },
  {
    id: '143u 인용 안 펜스 속 ## 줄은 헤딩이 아니라 그것을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['끊긴 조각 #펜스속가짜'],
    mutate: append('docs/spec.md', NL + '> ```' + NL + '> ## 펜스속가짜' + NL + '> ```' + NL + NL + '[a](#펜스속가짜)' + NL),
  },
  {
    id: '143v 들여 쓴 코드 뒤 setext 밑줄은 헤딩을 만들지 않아 그 조각은 운다',
    expect: 'fail',
    mentions: ['끊긴 조각 #코드뒤가짜'],
    mutate: append('docs/spec.md', NL + '문단' + NL + NL + '    코드뒤가짜' + NL + '---' + NL + NL + '[a](#코드뒤가짜)' + NL),
  },
  // 144 계열은 2026-12-10 독립 리뷰(d1b60ac)가 찾았다 — 게이트가 모르는 자리의 들여 쓴 줄을 코드로 숨겨 지시어가
  // 통과했다(옛 게이트는 산문으로 잡던 것이라 회귀였다). 기대값은 전부 GitHub 렌더(합성 문자열)로 확인했다.
  {
    id: '144a 인용 안 목록 항목의 네 칸 이음은 항목의 글이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> - 항목' + NL + '>     이 PR 은 이음이다' + NL),
  },
  {
    id: '144b 인용 안 목록 뒤 > 만 있는 줄 다음 네 칸은 항목의 문단이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> - 항목' + NL + '>' + NL + '>     이 PR 은 항목의 문단이다' + NL),
  },
  {
    id: '144c 인용 안 번호 목록의 네 칸 이음도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> 2) 항목' + NL + '>     이 PR 은 이음이다' + NL),
  },
  {
    id: '144d 인용 안 목록 항목 뒤 > 없는 들여 쓴 줄은 게으른 이음이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> - 항목' + NL + '    이 PR 은 이음이다' + NL),
  },
  {
    id: '144e 각주 정의 뒤 빈 줄 다음 네 칸은 각주의 둘째 문단이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '본문[^n1]' + NL + NL + '[^n1]: 주석' + NL + NL + '    이 PR 은 각주의 문단이다' + NL),
  },
  {
    id: '144f 항목 안 빈 줄 뒤 문단의 더 들여 쓴 이음은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- 항목' + NL + NL + '    문단' + NL + '      이 PR 은 이음이다' + NL),
  },
  {
    id: '144g 표지 뒤 탭 항목의 빈 줄 다음 문단도 이음이 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- ' + '\t' + '글' + NL + NL + '      문단' + NL + '          이 PR 은 이음이다' + NL),
  },
  {
    id: '144h 탭으로 들여 쓴 하위 항목의 이음은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- 바깥' + NL + NL + '\t' + '- 안' + NL + '\t' + '  이 PR 은 이음이다' + NL),
  },
  {
    id: '144i 탭으로 들여 쓴 하위 항목의 빈 줄 뒤 문단은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- 바깥' + NL + '\t' + '- 안' + NL + NL + '\t' + '  이 PR 은 문단이다' + NL),
  },
  {
    id: '144j > 뒤 탭 글의 들여 쓴 게으른 이음은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '>' + '\t' + '글' + NL + '    이 PR 은 이음이다' + NL),
  },
  {
    id: '144k > 뒤 탭 글을 잇는 탭 둘 줄은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '>' + '\t' + '글' + NL + '>' + '\t' + '\t' + '이 PR 은 이음이다' + NL),
  },
  {
    id: '144l 두 겹 인용 글 뒤 바깥 인용의 네 칸 줄은 이음이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> > 글' + NL + '>     이 PR 은 이음이다' + NL),
  },
  {
    id: '144m 항목 안 인용 글 뒤 들여 쓴 줄은 이음이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- > 인용' + NL + '      이 PR 은 이음이다' + NL),
  },
  {
    id: '144n 한 줄에 겹친 항목의 글 뒤 들여 쓴 줄은 이음이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- - 항목' + NL + '        이 PR 은 이음이다' + NL),
  },
  {
    id: '144o | 하나뿐인 표 행은 표를 끝낸 문단이라 다음 들여 쓴 줄이 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '| 가 |' + NL + '|---|' + NL + '|' + NL + '    이 PR 은 이음이다' + NL),
  },
  // 대조군 — 같은 꼴에서 GitHub 이 정말 코드로 그리는 자리. 위 수정이 코드를 산문으로 바꾸지 않았는지 본다.
  {
    id: '144p 인용 안 헤딩 뒤 > 다섯 칸 줄은 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> # 인용머리' + NL + '>     이 PR 은 코드다' + NL),
  },
  {
    id: '144q 항목 안 헤딩 뒤 빈 줄 다음 여섯 칸은 항목 안의 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- # 항목머리' + NL + NL + '      이 PR 은 코드다' + NL),
  },
  {
    id: '144r 인용 안 목록 뒤 > 없는 빈 줄은 인용을 끝내 다음 네 칸은 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - 항목' + NL + NL + '    이 PR 은 코드다' + NL),
  },
  {
    id: '144s 두 겹 인용 뒤 > 만 있는 줄 다음 네 칸은 바깥 인용의 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > 글' + NL + '>' + NL + '>     이 PR 은 코드다' + NL),
  },
  {
    id: '144t 항목 안 인용 뒤 빈 줄 다음 여섯 칸은 항목 안의 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- > 인용' + NL + NL + '      이 PR 은 코드다' + NL),
  },
  // 리뷰가 하네스 밖이라 한 논리 — 그 자리를 바꾼 변이가 어떤 케이스도 붉게 하지 못했다.
  {
    id: '144u 항목 안 빈 줄 뒤 공백 둘과 탭은 네 칸이라 항목의 문단이고 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- 항목' + NL + NL + '  ' + '\t' + '이 PR 은 문단이다' + NL),
  },
  {
    id: '144v 항목 코드 뒤 공백 둘·탭·공백 줄은 다섯 칸이라 코드가 아니고 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- 항목' + NL + NL + '      코드' + NL + '  ' + '\t' + ' 이 PR 은 문단이다' + NL),
  },
  {
    id: '144w 들여 쓴 인용 표지 뒤 탭과 공백 둘은 세 칸이라 코드가 아니고 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + ' >' + '\t' + '  이 PR 은 문단이다' + NL),
  },
  {
    id: '144x 인용 안 헤딩 뒤 > 네 칸 줄은 선택 공백을 빼면 세 칸이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> # 인용머리둘' + NL + '>    이 PR 은 문단이다' + NL),
  },
  {
    id: '144y 항목 코드 뒤 네 칸 줄은 항목 몸에서 두 칸이라 코드가 아니고 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- 항목' + NL + NL + '      코드' + NL + '    이 PR 은 문단이다' + NL),
  },
  {
    id: '144z 인용 문단 뒤 인용 안 펜스는 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> 문단' + NL + '> ```' + NL + '> 이 PR 은 코드다' + NL + '> ```' + NL),
  },
  {
    id: '144za 문단 뒤 넓은 표지 항목은 문단을 끊고 그 몸은 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '문단' + NL + '-     이 PR 은 코드다' + NL),
  },
  {
    id: '144zb 인용 표 뒤 > 만 있는 줄은 표를 끝내 그 뒤 글의 네 칸 이음은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> | 가 |' + NL + '> |---|' + NL + '>' + NL + '> 글' + NL + '>     이 PR 은 이음이다' + NL),
  },
  // 표의 컨테이너 세 갈래 — 표가 끝난 뒤 0열 글이 새 문단이어야 태그 줄이 블록을 열지 않는다(143t3 과 같은 까닭).
  {
    id: '144zc 인용 문단을 끊은 표 뒤 > 없는 글은 새 문단이라 헤딩이 산다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> 문단' + NL + '> | 가 |' + NL + '> |---|' + NL + '글' + NL + '<span>' + NL + '## 머리표일' + NL + NL + '[a](#머리표일)' + NL),
  },
  {
    id: '144zd 게으른 이음 줄을 머리로 삼은 표 뒤 0열 글은 새 문단이라 헤딩이 산다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- 항목' + NL + 'a | b' + NL + '  |---|---|' + NL + '글' + NL + '<span>' + NL + '## 머리표이' + NL + NL + '[a](#머리표이)' + NL),
  },
  {
    id: '144ze 항목 첫 줄 표 뒤 0열 글은 새 문단이라 헤딩이 산다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- | 가 |' + NL + '  |---|' + NL + '글' + NL + '<span>' + NL + '## 머리표삼' + NL + NL + '[a](#머리표삼)' + NL),
  },
  // 새 논리의 경계 — 인용이 끝나면 인용 안 목록의 기억도 끝나고, 몸을 모르는 줄은 setext 헤딩을 만들지 않는다.
  {
    id: '144zf 인용 안 목록 뒤 헤딩이 인용을 끝내 새 인용의 다섯 칸 줄은 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - 항목' + NL + '## 인용뒤머리' + NL + '>     이 PR 은 코드다' + NL),
  },
  {
    id: '144zg 항목 안 인용 글 뒤 밑줄은 헤딩이 아니라 모르는 꼴로 세지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- > 가짜머리' + NL + '  ===' + NL + NL + '## 진짜머리' + NL + NL + '[a](#진짜머리)' + NL),
  },
  {
    // `>` 만 있는 줄은 인용 표를 끝낼 뿐 문단을 열지 않는다 — 다음 다섯 칸 줄은 인용 안의 코드다
    id: '144zh 인용 표 뒤 > 만 있는 줄 다음 > 다섯 칸 줄은 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> | 가 |' + NL + '> |---|' + NL + '>' + NL + '>     이 PR 은 코드다' + NL),
  },
  {
    // 항목 몸은 칸으로 뗀다 — 탭 하나(네 칸)로 들여 쓴 닫는 펜스는 항목 몸에서 두 칸이라 펜스를 닫는다
    id: '144zi 항목 안 펜스는 탭으로 들여 쓴 닫는 줄에서 닫혀 뒤 문단이 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- 항목' + NL + NL + '  ```' + NL + '  코드' + NL + '\t' + '```' + NL + '  이 PR 은 산문이다' + NL),
  },
  {
    // `>` 없는 빈 줄은 인용을 끝낸다 — 인용 안 목록의 기억도 같이 끝나 새 인용의 다섯 칸 줄은 코드다
    id: '144zj 인용 안 목록 뒤 빈 줄 다음 새 인용의 다섯 칸 줄은 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - 항목' + NL + NL + '>     이 PR 은 코드다' + NL),
  },
  {
    // 몸을 모르는 두 겹째 컨테이너(인용 안 인용) 뒤의 `===` 는 setext 밑줄이 아니라 그 문단의 글이다(밑줄은 게으른 이음이 될 수 없다) —
    // 밑줄로 먹으면 문단이 닫혀 뒤의 들여 쓴 줄이 코드로 숨는다. GitHub 은 `인용 === 이 PR …` 한 문단으로 그린다
    id: '144zk 인용 안 인용 뒤 === 는 밑줄이 아니라 뒤 들여 쓴 줄이 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> > 인용' + NL + '> ===' + NL + '>     이 PR 은 산문이다' + NL),
  },
  {
    // 몸을 모르는 두 겹째 컨테이너(항목 안 인용) 뒤의 `===` 는 setext 밑줄이 아니라 그 문단의 글이다(밑줄은 게으른 이음이 될 수 없다) —
    // 밑줄로 먹으면 문단이 닫혀 뒤의 들여 쓴 줄이 코드로 숨는다. GitHub 은 `인용 === 이 PR …` 한 문단으로 그린다
    id: '144zl 항목 안 인용 뒤 === 는 밑줄이 아니라 뒤 들여 쓴 줄이 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- > 인용' + NL + '  ===' + NL + '      이 PR 은 산문이다' + NL),
  },
  {
    // 몸을 모르는 두 겹째 컨테이너(인용 안 항목) 뒤의 `===` 는 setext 밑줄이 아니라 그 문단의 글이다(밑줄은 게으른 이음이 될 수 없다) —
    // 밑줄로 먹으면 문단이 닫혀 뒤의 들여 쓴 줄이 코드로 숨는다. GitHub 은 `인용 === 이 PR …` 한 문단으로 그린다
    id: '144zm 인용 안 항목 뒤 === 는 밑줄이 아니라 뒤 들여 쓴 줄이 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> - 항목' + NL + '> ===' + NL + '>     이 PR 은 산문이다' + NL),
  },
  {
    // 각주 정의의 몸은 네 칸이다 — 빈 줄 뒤 여섯 칸 줄은 각주의 문단(네 칸 + 두 칸)이라 운다. GitHub 은 <p> 로 그린다
    // (2026-12-10 교차검증: 각주 폭을 2 로 바꿔도 144e 는 초록이었다 — 144e 는 네 칸 줄만 본다.
    //  리뷰: 여섯 칸이면 폭 3 은 놓친다 — 경계인 일곱 칸(몸에서 세 칸)으로 잰다. GitHub 은 <p> 로 그린다)
    id: '144zn 각주 정의 뒤 빈 줄 다음 일곱 칸 줄은 각주의 문단이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '본문[^n1]' + NL + NL + '[^n1]: 주석' + NL + NL + '       이 PR 은 각주의 문단이다' + NL),
  },
  {
    // 144zn 의 대조군 — 여덟 칸(네 칸 + 네 칸)은 각주 안의 코드다. GitHub 은 <pre> 로 그린다
    id: '144zo 각주 정의 뒤 빈 줄 다음 여덟 칸 줄은 각주 안의 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '본문[^n1]' + NL + NL + '[^n1]: 주석' + NL + NL + '        이 PR 은 각주 안의 코드다' + NL),
  },
  {
    // 인용 안 들여 쓴 코드는 `>` 뒤 네 칸 미만인 줄에서 끝난다 — 그 줄은 인용의 문단이라 운다. GitHub 은 <p> 로 그린다
    // (2026-12-10 교차검증: 인용 코드가 이어지는 문턱을 1 로 바꿔도 하네스가 초록이었다.
    //  리뷰: `>` 뒤 두 칸이면 문턱 3 은 놓친다 — 경계인 네 칸(선택 공백을 빼면 세 칸)으로 잰다. GitHub 은 <p> 로 그린다)
    id: '144zp 인용 안 코드 뒤 > 네 칸 줄은 인용의 문단이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> 인용' + NL + '>' + NL + '>     코드' + NL + '>    이 PR 은 인용의 문단이다' + NL),
  },
  {
    // 144zp 의 대조군 — `>` 뒤 여섯 칸은 네 칸 넘게 들여 쓴 코드의 이음이다. GitHub 은 <pre> 안에 둔다
    id: '144zq 인용 안 코드 뒤 > 여섯 칸 줄은 코드의 이음이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> 인용' + NL + '>' + NL + '>     코드' + NL + '>      이 PR 은 코드다' + NL),
  },
  {
    // 2026-12-10 교차검증 리뷰 — 항목 안 인용의 문단 뒤 `  >     글` 은 그 문단의 이음이다(GitHub <p>).
    // 게이트는 유령 문단의 컨테이너를 목록으로 두어 `>` 를 새 인용으로 읽고 몸을 코드로 숨겼다(조용한 누락)
    id: '144zr 항목 안 인용 문단 뒤 > 깊은 줄은 인용 문단의 이음이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- > 인용' + NL + '  >     이 PR 은 인용 문단의 이음이다' + NL),
  },
  {
    // 144zr 의 번호 목록 꼴 — 몸 칸이 셋이다
    id: '144zs 번호 항목 안 인용 문단 뒤 > 깊은 줄도 이음이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '1. > 인용' + NL + '   >      이 PR 은 인용 문단의 이음이다' + NL),
  },
  {
    // 세 겹(`- > - 항목`) — 옛 게이트는 이것도 숨겼다. 안쪽 항목의 문단을 잇는 줄이다 (GitHub <p>)
    id: '144zt 항목 안 인용 안 항목 뒤 깊은 줄도 이음이라 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- > - 항목' + NL + '  >       이 PR 은 항목 문단의 이음이다' + NL),
  },
  {
    // 144zr 의 대조군 — 인용 빈 줄(`  >`)이 문단을 닫은 뒤의 깊은 줄은 인용 안의 코드다 (GitHub <pre>)
    id: '144zu 항목 안 인용의 빈 줄 뒤 깊은 줄은 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- > 인용' + NL + '  >' + NL + '  >     이 PR 은 인용 안 코드다' + NL),
  },
  {
    // 컨테이너가 항목 칸을 안다 — 네 칸 안쪽 항목의 인용 안 펜스는 펜스다 (GitHub <pre>). 칸을 모르면 `    >` 줄을
    // 인용으로 못 읽어 게으른 문단으로 친다
    id: '144zv 안쪽 항목 안 인용 문단 뒤의 펜스는 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- 상위' + NL + '  - > 인용' + NL + '    > ```' + NL + '    > 이 PR 은 펜스 안이다' + NL + '    > ```' + NL),
  },
  {
    // 재리뷰(38ab4c1) — 항목 첫 줄의 인용 몸이 펜스면 펜스다. 문단으로 치면 닫는 줄이 펜스를 열어 뒤 산문을 숨겼다.
    // 옛 게이트는 몸 칸 4 이상을 우연히 산문으로 남겼고, 인용이 항목 칸을 알게 되면서 숨기기 시작했다 (회귀)
    id: '144zw 중첩 항목 첫 줄의 인용 펜스 뒤 산문은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- 상위' + NL + '  - > ' + '```' + NL + '    > code' + NL + '    > ' + '```' + NL + '    > 이 PR 은 산문이다' + NL),
  },
  {
    // 144zw 의 몸 칸 2 판 — 옛 게이트도 숨겼다
    id: '144zx 항목 첫 줄의 인용 펜스 뒤 산문은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- > ' + '```' + NL + '  > code' + NL + '  > ' + '```' + NL + '  > 이 PR 은 산문이다' + NL),
  },
  {
    // 재리뷰 — 항목 안 인용의 HTML 블록 뒤 빈 줄에서 게이트가 죽었다(TypeError). 죽지 않고 뒤 산문을 본다
    id: '144zy 항목 안 인용의 HTML 블록 뒤 빈 줄에서 죽지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- > 인용' + NL + '  > <div>' + NL + NL + '이 PR 은 산문이다' + NL),
  },
  {
    // 재리뷰 — 몸 칸은 절대 칸이다. `  ⇥>` 는 네 칸이라 바깥 항목의 새 인용이다(GitHub 산문). 탭을 네 칸으로 세면 여섯 칸이라
    // 안쪽 인용의 펜스 안으로 읽었다
    id: '144zz 탭으로 들여 쓴 > 줄은 칸으로 재어 바깥 인용이다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- 상위' + NL + '  -   > 인용' + NL + '      > ' + '```' + NL + '      > code' + NL + '  \t> 이 PR 은 바깥 인용이다' + NL),
  },
  {
    // 재리뷰 — 항목 안에서 들여 쓴 인용의 펜스는 0열 `>` 줄(GitHub 에서는 새 인용)에서 끝난다
    id: '144zza 항목 안 인용 펜스는 0열 인용 줄에서 끝난다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- 항목' + NL + '  > ' + '```' + NL + '  > code' + NL + '> 이 PR 은 새 인용이다' + NL),
  },
  {
    // 재리뷰 — 144b 의 세 겹 판. 인용 빈 줄 뒤의 깊은 줄은 인용 안 항목의 문단이다(GitHub 산문)
    id: '144zzb 항목 안 인용 안 항목의 인용 빈 줄 뒤 깊은 줄은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- > - 항목' + NL + '  >' + NL + '  >     이 PR 은 항목 문단이다' + NL),
  },
  {
    // 144zx 의 대조군 — 항목 첫 줄의 인용 펜스 안은 코드다 (GitHub <pre>)
    id: '144zzc 항목 첫 줄의 인용 펜스 안은 코드다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- > ' + '```' + NL + '  > 이 PR 은 펜스 안이다' + NL + '  > ' + '```' + NL),
  },
  {
    // 재리뷰 — 목록 칸도 절대 칸이다. `  ⇥` 는 네 칸이라 안쪽 항목(몸 칸 6) 밖이다 — 펜스와 항목이 닫히고 바깥 항목의 문단이다
    // (GitHub 산문). 탭을 네 칸으로 세면 여섯 칸이라 펜스 안으로 읽었다 — #90 부터 있던 조용한 누락
    id: '144zzd 탭으로 들여 쓴 줄은 칸으로 재어 안쪽 항목 밖이다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- 상위' + NL + '  -   ' + '```' + NL + '      code' + NL + '  \t이 PR 은 바깥 항목 문단이다' + NL),
  },
  {
    // 재리뷰 — 항목 첫 줄의 인용 몸이 목록 항목이면(`- > - ```…`) 그 몸 칸을 모른다. 뒤의 `  >   ```` 에서 펜스를 열면
    // 닫는 줄을 여는 줄로 읽어 뒤 산문을 숨긴다 — 열지 않는다(틀려도 경보 쪽)
    id: '144zze 항목 안 인용 안 목록의 펜스 뒤 산문은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- > - ' + '```' + NL + '  >   x' + NL + '  >   ' + '```' + NL + '  >   이 PR 은 산문이다' + NL),
  },
  {
    // 144zzd 의 대조군 — 빈 줄 뒤 `  ⇥` 줄은 네 칸이라 안쪽 항목(몸 칸 6)을 닫고 바깥 항목 안의 펜스를 연다(GitHub <pre>).
    // 항목 닫기를 탭=4칸으로 재면 안쪽 항목에 남아 펜스가 다음 줄에서 끝나 그 안 글을 산문으로 읽는다(경보 쪽 고장)
    id: '144zzf 빈 줄 뒤 탭으로 들여 쓴 펜스는 바깥 항목의 펜스다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- 상위' + NL + '  -   하위' + NL + NL + '  \t' + '```' + NL + '  \t이 PR 은 펜스 안이다' + NL + '  \t' + '```' + NL),
  },
  {
    // 3차 리뷰 — `  >⇥  이 PR` 의 탭은 3열에서 4열까지 한 칸이라 몸 들여쓰기는 두 칸, 인용 문단의 이음이다(GitHub 산문).
    // 항목 칸을 뗀 줄로 재면 탭을 0열 인용의 것으로 보아 네 칸으로 세고 코드로 숨겼다 — 3926792 의 회귀
    id: '144zzg 항목 안 인용의 탭은 항목 칸을 더해 센다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- a' + NL + '' + NL + '  >     코드' + NL + '  >\t  이 PR 은 인용 문단이다' + NL),
  },
  {
    // 3차 리뷰 — 144zzg 와 같은 셈을 표 분기도 한다. 표 뒤 `  >⇥  이 PR` 은 표의 행(GitHub 산문)이다
    id: '144zzh 항목 안 인용 표 뒤의 탭도 항목 칸을 더해 센다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- a' + NL + '' + NL + '  > | x |' + NL + '  > | - |' + NL + '  >\t  이 PR 은 인용 문단이다' + NL),
  },
  {
    // 3차 리뷰 — `   - 항목` 의 몸은 5열이라 `     > 인용` 은 항목 안 인용이다. 원 줄의 `^ {0,3}>` 로 가리면 놓치고
    // 뒤 네 칸 줄을 코드로 숨겼다(GitHub 은 인용 문단의 게으른 이음) — 세 판 모두 있던 누락
    id: '144zzi 네 칸 넘게 들여 쓴 항목 안 인용의 게으른 이음은 산문이다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '   - 항목' + NL + '     > 인용' + NL + '    이 PR 은 게으른 이음이다' + NL),
  },
  {
    // 3차 리뷰 — 144zzi 의 탭 판. ` ⇥` 는 네 칸이라 항목(몸 5열) 밖이다 — 항목을 칸으로 닫으면서 드러난 회귀
    id: '144zzi2 탭으로 들여 쓴 게으른 이음도 산문이다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '   - 항목' + NL + '     > 인용' + NL + ' \t이 PR 은 게으른 이음이다' + NL),
  },
  {
    // 3차 리뷰 — `- > 인용` 뒤 `    ```` 는 항목 몸 두 칸의 펜스다(GitHub). 원 줄로 블록 시작을 보면 네 칸이라
    // 인용 문단의 이음으로 읽고, 뒤 `  ```` 를 여는 펜스로 읽어 산문을 숨겼다 — 38ab4c1 부터의 회귀
    id: '144zzj 항목 첫 줄 인용 뒤 항목 몸의 펜스는 이음이 아니다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- > 인용' + NL + '    ```' + NL + '    코드' + NL + '  ```' + NL + '  이 PR 은 산문이다' + NL),
  },
  {
    // 3차 리뷰 — 144zzj 의 HTML 판. 항목 몸 두 칸의 `<div>` 는 HTML 블록이고 빈 줄 없이 이어진 펜스 줄도 그 안이다
    id: '144zzj2 항목 첫 줄 인용 뒤 항목 몸의 HTML 도 이음이 아니다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- > a' + NL + '    <div>' + NL + '  ```' + NL + '  이 PR 은 산문이다' + NL),
  },
  {
    // 3차 리뷰 — `>⇥```` 의 탭은 `>` 뒤 선택 공백 한 칸과 두 칸이라 펜스다(GitHub). `> ?` 로 떼면 탭이 남아 네 칸 들여 쓴
    // 줄로 보고 펜스를 열지 않은 채 뒤 `> ```` 를 여는 펜스로 읽어 산문을 숨겼다 — 세 판 모두 있던 누락
    id: '144zzk 인용 표지 뒤 탭의 펜스는 펜스다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '>\t```' + NL + '> code' + NL + '> ```' + NL + '> 이 PR 은 산문이다' + NL),
  },
  {
    // 3차 리뷰 — 펜스 안 줄의 몸(bodyIn)도 같은 셈이다. `>⇥```` 가 펜스를 닫는다
    id: '144zzk2 인용 표지 뒤 탭의 닫는 펜스는 펜스를 닫는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> ```' + NL + '> code' + NL + '>\t```' + NL + '> 이 PR 은 산문이다' + NL),
  },
  {
    // 3차 리뷰 — 항목 첫 줄 인용(`- >⇥````)도 같은 셈이다
    id: '144zzk3 항목 첫 줄 인용 표지 뒤 탭의 펜스도 펜스다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- >\t```' + NL + '  > code' + NL + '  > ```' + NL + '  > 이 PR 은 산문이다' + NL),
  },
  {
    // 3차 리뷰 — `> <pre>` 는 1 꼴이라 `</pre>` 까지지만 인용이 `>` 없는 빈 줄에서 끝나면 같이 끝난다(GitHub).
    // 이어 가면 다음 인용의 펜스를 HTML 로 먹고 닫는 펜스를 여는 펜스로 읽었다 — 세 판 모두 있던 누락
    id: '144zzl 인용 안 HTML 블록은 빈 줄에서 인용과 같이 끝난다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> <pre>' + NL + '' + NL + '> ```' + NL + '> </pre>' + NL + '> ```' + NL + '> 이 PR 은 산문이다' + NL),
  },
  {
    // 3차 리뷰 — 항목 몸 두 칸의 `<div>` 는 빈 줄까지 HTML 블록이다(GitHub). 문단으로 치면 블록 안 `  ```` 가 펜스를
    // 열어 뒤 산문을 숨겼다 — 세 판 모두 있던 누락
    id: '144zzm 항목 안 깊이 들여 쓴 HTML 블록 안의 펜스 줄은 펜스가 아니다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- a' + NL + '' + NL + '    <div>' + NL + '  ```' + NL + '  이 PR 은 산문이다' + NL),
  },
  {
    // 144zzf 의 빈 줄 없는 판(3차 리뷰 MINOR-2) — `  ⇥```` 는 안쪽 항목 밖이고 바깥 항목 몸의 펜스라 문단을 끊는다(GitHub <pre>).
    // 원 줄로 블록 시작을 보면 탭 때문에 펜스를 못 보고 이음으로 읽어 그 안 글을 산문으로 울었다(경보 쪽)
    id: '144zzn 빈 줄 없이 탭으로 들여 쓴 펜스도 바깥 항목의 펜스다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- 상위' + NL + '  -   하위' + NL + '  \t```' + NL + '  \t이 PR 은 펜스 안이다' + NL + '  \t```' + NL),
  },
  {
    // 4차 리뷰 — `      - c` 는 안쪽 항목(몸 칸 7) 안의 새 항목이고 뒤 `  | - |` 는 표 구분 줄이 아니다(GitHub 산문).
    // 원 줄로 블록 시작을 보면 여섯 칸이라 표 머리로 읽어 바깥 항목까지 닫고 뒤 탭 줄을 코드로 숨겼다 — 94198a8 의 회귀
    id: '144zzo 깊이 들여 쓴 항목 줄은 표 머리가 아니다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + ' - a' + NL + '   -    b' + NL + '      - c' + NL + '  | - |' + NL + '' + NL + '  \t이 PR 은 산문이다' + NL),
  },
  {
    // 4차 리뷰 — 144zzo 의 HTML 판
    id: '144zzo2 항목 몸 HTML 시작 줄도 표 머리가 아니다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- > a' + NL + ' \t</script>' + NL + '   | - |' + NL + '      이 PR 은 산문이다' + NL),
  },
  {
    // 4차 리뷰 — `- > <div>` 는 HTML 블록이고 `  >⇥```` 도 그 안이다(GitHub 산문). 문단으로 치면 펜스를 열어 뒤 산문을 숨겼다
    id: '144zzp 항목 첫 줄 인용의 HTML 블록 안 펜스 줄은 펜스가 아니다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- > <div>' + NL + '  >\t```' + NL + '  > 이 PR 은 산문이다' + NL),
  },
  {
    // 4차 리뷰 — 144zzp 의 공백 판. 두 판 모두 숨기던 누락이다
    id: '144zzp2 공백 판도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '- > <div>' + NL + '  > ```' + NL + '  > 이 PR 은 산문이다' + NL),
  },
  {
    // 4차 리뷰 — `> - a` 뒤 `>⇥```` 는 항목 안 펜스라 다음 줄(항목 밖)에서 닫힌다(GitHub 산문). 몸 칸을 모르니 열지 않는다
    id: '144zzq 인용 안 목록 뒤 펜스는 열지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> - a' + NL + '>\t```' + NL + '> 이 PR 은 산문이다' + NL),
  },
  {
    // 4차 리뷰 — 144zzq 의 공백 판. 두 판 모두 숨기던 누락이다. 대가로 `> - a` 뒤 0열 `> ```` 의 펜스 안 글은 운다(경보 쪽)
    id: '144zzq2 공백 판도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> - a' + NL + '>   ```' + NL + '> 이 PR 은 산문이다' + NL),
  },
  {
    // 4차 리뷰 — `[a]: /u` 는 문단이 아니라 뒤 `===` 는 글이고 들여 쓴 줄은 그 문단의 이음이다(GitHub 산문).
    // 밑줄로 받으면 문단이 끝나 들여 쓴 줄을 코드로 숨겼다 — #89 부터 모든 판에 있던 누락
    id: '144zzr 링크 참조 정의 뒤 === 는 밑줄이 아니다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '[a]: /u' + NL + '===' + NL + '    이 PR 은 산문이다' + NL),
  },
  {
    // 4차 리뷰 — 144zzr 의 인용 판
    id: '144zzr2 인용 안 링크 참조 정의 뒤도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', NL + '> [a]: /u "제목"' + NL + '> ===' + NL + '>     이 PR 은 산문이다' + NL),
  },
  {
    // 144zzr 의 CRLF 판 — Windows 작업 트리(`core.autocrlf=true`)의 줄이다. 정의 판정이 줄 끝 `\r` 을 떼지 않아
    // CRLF 에서만 수정이 듣지 않던 것을 합성 문자열 오라클이 잡았다(하네스의 NL 은 LF 다)
    id: '144zzr4 CRLF 줄의 링크 참조 정의 뒤도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 머지 후 의미를 잃는 지시어 "이 PR"'],
    mutate: append('docs/spec.md', CRLF + '[a]: /u' + CRLF + '===' + CRLF + '    이 PR 은 산문이다' + CRLF),
  },
  {
    // 144zzr 의 대조군 — 정의가 아닌 글(`[a]: plan.md 끝`)이면 밑줄이라 헤딩이 되고 바로 뒤 들여 쓴 줄은 코드다(GitHub <pre>).
    // 대상은 있는 파일이다 — 검사 4 는 대상 뒤에 군말이 붙은 정의 꼴도 대상을 확인한다(147 계열, 헛경보 쪽)
    id: '144zzr3 글 문단 뒤 === 는 밑줄이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[a]: plan.md 끝' + NL + '===' + NL + '    이 PR 은 코드다' + NL),
  },
  // 145 계열 — 링크 글에 대괄호가 든 링크 (2026-12-11, 기존 공백 ⑦). 검사 4·5·23 이 쓰던 정규식 `\[([^\]]*)\]\(` 은
  // 링크 글의 대괄호를 넘지 못해 바깥 대상을 보지 않았다 — README 배지의 `](LICENSE)` 를 없는 파일로 바꿔도 초록이었다.
  {
    id: '145 링크 글에 대괄호가 든 끊긴 링크는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[a [b]](nope.md) 를 본다.' + NL),
  },
  {
    id: '145b 배지의 끊긴 바깥 대상은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[![x](https://example.invalid/a.svg)](nope.md)' + NL),
  },
  {
    // 145 의 대조군 — `]` 가 닫는 `[` 가 없으면 링크가 아니다. 펜스 안의 짝 없는 `](x)` 는 넘어간다.
    id: '145c 짝 없는 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '```text' + NL + '](nope.md)' + NL + '```' + NL),
  },
  {
    // 이스케이프한 `\]` 는 링크 글을 닫지 못한다 — `[아님\](x)` 는 글자 그대로 그려진다. 여는 `[` 는 그대로 두어
    // 닫는 쪽의 이스케이프 판정 하나만 이 케이스가 본다(여는 쪽도 이스케이프하면 짝 찾기가 대신 막는다 — 실측).
    id: '145d 이스케이프한 ] 의 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[링크 아님\\](nope.md) 이다.' + NL),
  },
  {
    // 검사 5(도달성)도 같은 도우미를 쓴다 — 배지로만 이어진 문서가 고아로 읽히지 않는다.
    id: '145e 배지로만 이어진 문서도 진입점에서 닿는다',
    expect: 'pass',
    mutate: (dir) => {
      write('docs/badge-only.md', FM + '# 배지로만')(dir)
      append('docs/spec.md', NL + '[![x](https://example.invalid/a.svg)](badge-only.md)' + NL)(dir)
    },
  },
  {
    // 검사 23(조각)도 같은 도우미를 쓴다 — 배지의 바깥 대상에 든 없는 앵커도 운다.
    id: '145f 배지 링크의 없는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #없는-절 — docs/plan.md 의 헤딩 앵커에 없다'],
    mutate: append('docs/spec.md', NL + '[![x](https://example.invalid/a.svg)](plan.md#없는-절)' + NL),
  },
  {
    // 링크 글 안의 이스케이프한 `\]` 는 짝을 세지 않는다 — `[a \] b](x)` 는 글이 `a ] b` 인 링크다.
    id: '145g 링크 글 안의 이스케이프한 ] 를 넘어 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[a \\] b](nope.md) 를 본다.' + NL),
  },
  {
    // 링크 글은 문단을 넘지 않는다 — 앞 문단의 짝 없는 `[` 는 뒤 문단의 `](x)` 를 링크로 만들지 않는다.
    // 예전 정규식은 빈 줄을 넘어 맞췄다.
    id: '145h 빈 줄 너머의 [ 는 ](x) 를 링크로 만들지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '열린 [ 대괄호.' + NL + NL + '](nope.md) 는 글자다.' + NL),
  },
  {
    // 145h 의 CRLF 판 — 빈 줄 판정이 `\r` 을 공백으로 읽는다. 하네스의 NL 은 `\n` 이라 145h 만으로는 그 자리를 떼어 내도 초록이었다(리뷰 실측).
    id: '145i CRLF 빈 줄 너머의 [ 도 ](x) 를 링크로 만들지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '열린 [ 대괄호.\r\n\r\n](nope.md) 는 글자다.' + NL),
  },
  // 145j 계열 — 짝 없는 `](` 뒤의 진짜 링크 (2026-12-11 #118 리뷰). 대상을 먹던 첫 판은 코드 스팬의 `](` 가 다음 `)` 까지를
  // 삼켜 그 사이의 링크를 건너뛰었다 — main 이 잡던 셋이 초록이 됐다(실측). 이제 `](` 는 앞을 내다보기만 한다.
  {
    id: '145j 짝 없는 ]( 뒤 같은 줄의 끊긴 링크도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '링크는 `](` 로 시작한다. [a](nope.md) 를 본다.' + NL),
  },
  {
    id: '145k 짝 없는 ]( 뒤 다음 문단의 끊긴 링크도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '링크는 `](` 로 닫는다.' + NL + NL + '다음 문단의 [a](nope.md) 를 본다.' + NL),
  },
  {
    id: '145l 짝 없는 ]( 뒤의 없는 조각도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 조각 #없는-절 — docs/plan.md 의 헤딩 앵커에 없다'],
    mutate: append('docs/spec.md', NL + '`](` 다음 [a](plan.md#없는-절)' + NL),
  },
  {
    // 검사 24 는 파일 전체의 자리로 링크 색인을 읽는다 — 줄 머리 자리는 `\r` 을 품은 원래 줄 길이로 센다.
    // CI 는 LF 로 꺼내므로 `\r` 을 뺀 길이로 세는 실수가 거기서는 안 보인다. 링크 줄 앞에 그 줄의 § 칸보다 많은 CRLF 줄을
    // 두면 어긋난 자리가 앞 줄로 넘어가 링크를 놓치고 맨 § 로 운다 — LF 트리에서도 그 실수를 잡는다 (2026-12-11 #118 Grok NIT).
    // `]` 칸만 넘던 열두 줄은 링크 글 안의 § 판정(가장 안쪽 링크)이 어긋난 자리를 `[plan.md]` 안으로 받아 초록이었다(LF 실측).
    id: '145m CRLF 줄 뒤에도 링크로 밝힌 § 를 그 파일의 절로 확인한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '줄\r\n'.repeat(24) + '[plan.md](plan.md) §1 을 본다.' + NL),
  },
  // 146 계열 — 링크 색인 (2026-12-11, Grok 설계 판정 main 13863d8). 오른쪽에서 짝을 세던 closesLink 는 코드 스팬·펜스·
  // 인용의 빈 줄·`링크는 링크를 품지 못한다` 를 몰랐다. GitHub 렌더(gh api markdown, gfm)로 정답을 정했다.
  // 놓침(게이트 초록, GitHub 은 끊긴 링크·맨 §): 146·146h·146j. 헛경보(게이트 붉음, GitHub 은 멀쩡): 146b·146i·146k·146m·146n.
  {
    // 링크 글 안 코드 스팬의 `]` 는 링크 글을 닫지 않는다 — GitHub 은 nope.md 로 가는 링크다.
    id: '146 링크 글 안 코드 스팬의 ] 를 넘어 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[a `]` b](nope.md) 를 본다.' + NL),
  },
  {
    id: '146b 링크 글 안 코드 스팬의 ] 가 든 링크로 밝힌 § 는 그 파일의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[a `]` b](plan.md) §1 을 본다.' + NL),
  },
  {
    // 코드 스팬은 줄을 건넌다 — 한 줄씩 보면 두 백틱이 다 짝 없는 글자다.
    id: '146c 줄을 건너는 코드 스팬의 ] 를 넘어 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[a `' + NL + ']` b](nope.md) 를 본다.' + NL),
  },
  {
    id: '146d 146c 의 CRLF 판',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[a `\r\n]` b](nope.md) 를 본다.' + NL),
  },
  {
    // 링크 색인도 자리를 `\r` 을 품은 원래 줄 길이로 센다(145m 의 색인 판). `\r` 을 뺀 길이로 세면 CRLF 줄마다 영역이
    // 한 칸씩 앞으로 밀려, 그런 줄이 링크 줄 길이보다 많으면 영역이 링크 줄을 놓친다. CI 의 LF 트리에서도 그 실수를 잡는다.
    id: '146d2 CRLF 줄 뒤의 끊긴 링크도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '줄\r\n'.repeat(40) + '[a](nope.md) 를 본다.' + NL),
  },
  {
    id: '146e 백틱 둘의 코드 스팬도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[a ``]`` b](nope.md) 를 본다.' + NL),
  },
  {
    // 코드 스팬 안의 링크 꼴도 예전처럼 확인한다 — 링크 문법을 예로 들 때는 대상을 실제 파일로 둔다(conventions).
    id: '146f 코드 스팬 안의 끊긴 링크 꼴도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '`[a](nope.md)` 를 본다.' + NL),
  },
  {
    // 펜스 안은 코드 스팬을 가르지 않는다 — 백틱도 글자다. 그래서 펜스 안의 146 꼴은 링크가 아니다.
    id: '146g 펜스 안에서는 백틱이 대괄호를 숨기지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '```text' + NL + '[a `]` b](nope.md)' + NL + '```' + NL),
  },
  {
    // P3 — 펜스 안의 `[` 는 뒤 문단의 `](x)` 를 닫지 못한다. GitHub 은 맨 §1 이다. 빈 줄에서만 멈추던 판은 plan.md 의 절로 확인해 초록이었다.
    id: '146h 펜스 안의 [ 너머의 ](x) 로 밝힌 § 는 맨 § 로 운다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '```text' + NL + '[' + NL + '```' + NL + 'b](plan.md) §1 을 본다.' + NL),
  },
  {
    id: '146i 펜스 안의 [ 너머의 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '```text' + NL + '[' + NL + '```' + NL + 'b](nope.md) 는 글자다.' + NL),
  },
  {
    // P4 — 인용 안에서 `>` 만 있는 줄은 빈 줄이다. GitHub 은 두 문단이고 맨 §1 이다.
    id: '146j 인용의 빈 줄 너머의 ](x) 로 밝힌 § 는 맨 § 로 운다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> [a' + NL + '>' + NL + '> b](plan.md) §1 을 본다.' + NL),
  },
  {
    id: '146k 인용의 빈 줄 너머의 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> [a' + NL + '>' + NL + '> b](nope.md) 는 글자다.' + NL),
  },
  {
    id: '146k2 공백 하나 붙은 > 줄도 인용의 빈 줄이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> [a' + NL + '> ' + NL + '> b](nope.md) 는 글자다.' + NL),
  },
  {
    // 영역은 문단이다 — 인용·목록 항목의 이음 줄은 같은 문단이라 링크 글이 줄을 건넌다.
    id: '146l 인용 문단의 이음 줄을 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> [a' + NL + '> b](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l2 목록 항목의 이음 줄을 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- [a' + NL + '  b](nope.md) 를 본다.' + NL),
  },
  {
    // P5 — 링크 글에 대괄호가 들어도 그 안의 § 는 링크의 대상에서 찾는다.
    id: '146m 대괄호가 든 링크 글 안의 § 는 그 링크 대상의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[문서 [가] §1](plan.md) 를 본다.' + NL),
  },
  {
    // P6 — 링크는 링크를 품지 못한다. 안쪽 링크가 맺히면 바깥 `[` 는 글자다.
    id: '146n 링크를 품은 바깥 대괄호는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[a [b](plan.md) d](nope.md) 를 본다.' + NL),
  },
  {
    // 146n 의 검사 24 쪽 — 바깥이 링크가 아니므로 그 글 안의 § 는 맨 § 다. 두 대상이 다 있어 검사 4 는 조용하다.
    id: '146o 링크를 품은 바깥 대괄호 안의 § 는 맨 § 로 운다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[a [b](plan.md) 그리고 §1](plan.md) 를 본다.' + NL),
  },
  {
    // 이미지는 링크를 품을 수 있다 — 안쪽 링크도 맺힌다(이미지 대상은 https 라 검사 4 는 안쪽만 본다).
    id: '146p 이미지 안의 끊긴 링크도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '![a [b](nope.md) c](https://example.invalid/a.svg)' + NL),
  },
  {
    // 헤딩·목록 항목은 문단을 끊는다 — 링크 글이 그 너머로 가지 않는다.
    id: '146q 헤딩 너머의 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[a' + NL + '## 절' + NL + 'b](nope.md) 는 글자다.' + NL),
  },
  {
    id: '146r 목록 항목 너머의 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[a' + NL + '- 항목' + NL + 'b](nope.md) 는 글자다.' + NL),
  },
  {
    // 링크 글 안의 § 는 가장 안쪽 링크의 대상에서 찾는다 — 바깥 대상(LICENSE)은 .md 가 아니다.
    id: '146s 겹친 링크 글 안의 § 는 가장 안쪽 대상의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[![x §1](plan.md)](../LICENSE)' + NL),
  },
  {
    // 줄을 건너는 코드 스팬 안의 § 는 참조가 아니다 — 한 줄씩 보던 판은 가운데 줄의 §1 을 맨 § 로 읽었다.
    id: '146u 줄을 건너는 코드 스팬 안의 § 는 참조가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[a `' + NL + '§1' + NL + '` b](plan.md) 를 본다.' + NL),
  },
  {
    // 문단 밖의 글 줄(헤딩)도 그 줄 안에서는 코드 스팬을 가른다.
    id: '146v 헤딩 안 코드 스팬의 ] 를 넘어 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '## [a `]` b](nope.md)' + NL),
  },
  {
    // HTML 블록 안도 코드처럼 링크 꼴을 확인한다(GitHub 은 날 글자로 둔다 — 펜스와 같은 엄격한 쪽).
    id: '146x HTML 블록 안의 끊긴 링크 꼴도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '<div>[a](nope.md)</div>' + NL),
  },
  {
    // 줄 끝에서 닫히는 HTML 블록(주석) 안의 `[` 는 다음 문단의 `](x)` 를 닫지 못한다. `<div>` 꼴은 빈 줄까지 블록이라 다르다.
    id: '146y HTML 주석 너머의 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '<!-- [ -->' + NL + 'b](nope.md) 는 글자다.' + NL),
  },
  {
    // 글자 그대로인 영역도 빈 줄에서 끊는다 — 펜스 안 빈 줄 너머로 짝을 맞추지 않는다(예전 판과 같다).
    id: '146z 펜스 안 빈 줄 너머의 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '```text' + NL + '[a' + NL + NL + 'b](nope.md)' + NL + '```' + NL),
  },
  {
    // HTML 블록 안의 백틱은 코드 스팬이 아니다 — GitHub 은 `` `§1` `` 를 백틱째 글자로 그린다. 줄마다 스팬을 가르던 판은
    // 이 § 를 코드로 보고 건너뛰었다(main 13863d8 실측 초록). 이제 스팬은 글 영역에서만 가른다.
    id: '146w HTML 블록 안 백틱 사이의 § 는 맨 § 로 운다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '<div>`§1` 을 본다</div>' + NL),
  },
  {
    // 펜스 안의 링크 꼴은 줄을 건너도 확인한다 — 글자 그대로인 영역은 빈 줄까지 한 뭉치다(예전 판과 같다).
    id: '146z2 펜스 안에서 줄을 건너는 끊긴 링크 꼴도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '```text' + NL + '[a' + NL + 'b](nope.md)' + NL + '```' + NL),
  },
  {
    // 여러 줄 HTML 블록 안도 펜스처럼 글자 그대로다 — 백틱이 `]` 를 숨기지 않는다(146g 의 HTML 판).
    id: '146x2 HTML 블록 안에서는 백틱이 대괄호를 숨기지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '<div>' + NL + '[a `]` b](nope.md)' + NL + '</div>' + NL),
  },
  {
    // 항목 안 깊이 들여 쓴 HTML 블록(`ghost`)도 글자 그대로다 — 첫 줄과 이음 줄 둘 다.
    id: '146x3 항목 안 HTML 블록 안에서도 백틱이 대괄호를 숨기지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- 항목' + NL + NL + '  <div>[a `]` b](nope.md)</div>' + NL + '  <div>[c `]` d](nope.md)</div>' + NL),
  },
  {
    // 항목 몸보다 깊이 들여 쓴 HTML 블록은 scanBlocks 가 `ghost` 로 따른다(144zzm) — 첫 줄과 이음 줄이 다른 갈래다.
    id: '146x4 항목 안 깊이 들여 쓴 HTML 블록 안에서도 백틱이 대괄호를 숨기지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- 항목' + NL + NL + '    <div>[a `]` b](nope.md)</div>' + NL + '    <div>[c `]` d](nope.md)</div>' + NL),
  },
  {
    // 맺힌 링크의 대상은 건너뛴다 — 대상 속 `[` 는 여는 대괄호가 아니다. GitHub 은 앞의 것만 링크로 그린다.
    id: '146t 링크 대상 속의 [ 는 뒤의 ](x) 를 링크로 만들지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[a](https://example.invalid/[) d](nope.md) 를 본다.' + NL),
  },
  {
    // 공백이 든 대상은 GitHub 에서 링크가 아니다 — 그 안을 건너뛰면 안쪽의 진짜 링크를 삼킨다. 건너뛰던 동안 초록이었다
    // (main 은 잡던 꼴, 2026-12-11 #120 Claude 리뷰 MINOR-2).
    id: '146t2 공백이 든 가짜 대상 안의 끊긴 링크도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[a](https://example.invalid/x y [b](nope.md) z) 를 본다.' + NL),
  },
  {
    // 공백이 든 대상의 가짜 링크는 바깥 `[` 를 죽이지 않는다 — GitHub 은 바깥을 nope.md 링크로 그린다.
    id: '146t3 공백이 든 가짜 링크를 품은 바깥 링크도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[x [a](https://example.invalid/x y) z](nope.md) 를 본다.' + NL),
  },
  {
    // 영역의 끝 글자까지 본다 — 줄 끝에서 닫히는 코드 스팬 안의 § 도 참조가 아니다(LF 줄. CRLF 줄은 `\r` 이 가린다).
    id: '146u2 줄 끝에서 닫히는 코드 스팬 안의 § 는 참조가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '본문의 `§1`' + NL),
  },
  {
    // 게으른 이음 줄도 같은 문단이다 — 인용 표지 없이 이어 쓴 줄까지 링크 글이 건넌다.
    id: '146l3 게으른 이음 줄을 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> [a' + NL + 'b](nope.md) 를 본다.' + NL),
  },
  {
    // 인용 안 인용의 이음 줄도 같은 문단이다 — scanBlocks 는 `> > 글` 을 줄마다 새 인용으로 읽지만 GitHub 은 한 문단이다.
    // 줄마다 새 문단 번호이던 동안 이 링크를 놓쳤다 — main 은 잡던 꼴 (2026-12-11 #120 Claude 리뷰 MINOR-1).
    id: '146l4 인용 안 인용 문단의 이음 줄을 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > [긴' + NL + '> > 글](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l5 항목 안 인용 안 인용도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- > > [긴' + NL + '  > > 글](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l6 인용 안 인용의 여러 줄 링크로 밝힌 § 는 그 파일의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > [긴' + NL + '> > 글](plan.md) §1 을 본다.' + NL),
  },
  {
    // 이어 주는 것은 같은 깊이의 글 줄뿐이다 — 더 깊은 인용·`>` 만 있는 줄·헤딩은 GitHub 에서도 문단을 끊는다.
    id: '146l7 더 깊은 인용 너머의 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > [긴' + NL + '> > > 글](nope.md) 는 글자다.' + NL),
  },
  {
    id: '146l8 인용 안 인용의 빈 줄 너머의 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > [긴' + NL + '> >' + NL + '> > 글](nope.md) 는 글자다.' + NL),
  },
  {
    id: '146l9 인용 안 인용의 헤딩 너머의 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > [긴' + NL + '> > ## 글](nope.md) 는 글자다.' + NL),
  },
  {
    id: '146l10 인용 안 인용의 헤딩 뒤 줄은 헤딩에 이어지지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > ## [긴' + NL + '> > 글](nope.md) 는 글자다.' + NL),
  },
  {
    // 사이에 다른 줄이 끼면 잇지 않는다 — 색인의 영역은 이어진 줄만 묶는다. 바깥 인용의 헤딩이 끼면 GitHub 은 안쪽 인용을 새로 연다.
    id: '146l12 바깥 인용의 헤딩을 사이에 둔 인용 안 인용은 이어지지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > [긴' + NL + '> ## 절' + NL + '> > 글](nope.md) 는 글자다.' + NL),
  },
  {
    // 게으른 이음 줄(`> 글`)을 사이에 두어도 같은 문단이다.
    id: '146l11 인용 안 인용 문단의 게으른 이음 줄 뒤에서도 이어진다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> 나' + NL + '> > [다' + NL + '> > 라](nope.md) 를 본다.' + NL),
  },
  {
    // 이어 붙인 줄 뒤의 이음 줄도 같은 문단이다 — 이어 붙인 줄만 옛 번호로 돌리던 동안 뒤 줄이 새 번호를 받아 갈라졌다
    // (2026-12-11 #120 Claude 2차 리뷰 MINOR-A, main 은 잡던 꼴).
    id: '146l13 인용 안 인용의 이어 붙인 줄 뒤 게으른 줄까지 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > [가' + NL + '> > 나' + NL + '> 다](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l14 표지 없는 게으른 줄도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > [가' + NL + '> > 나' + NL + '다](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l15 항목 안에서도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- > > [가' + NL + '  > > 나' + NL + '  > 다](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l16 이어 붙인 줄 뒤까지 건너는 링크로 밝힌 § 는 그 파일의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > [가' + NL + '> > 나' + NL + '> 다](plan.md) §1 을 본다.' + NL),
  },
  {
    // 새 목록 항목의 첫 줄은 앞 항목의 문단에 잇지 않는다 — GitHub 은 다른 <li> 라 맨 §1 이다. 잇던 동안 이 § 가 초록이었다
    // (2026-12-11 #120 Claude 2차 리뷰 MINOR-B — 그 수정이 만든 결함).
    id: '146l17 새 항목의 인용 안 인용은 앞 항목에 이어지지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > > [가' + NL + '- > > 나](plan.md) §1 을 본다.' + NL),
  },
  {
    id: '146l18 새 항목 너머의 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- > > [가' + NL + '- > > 나](nope.md) 는 글자다.' + NL),
  },
  {
    // 인용 안 인용의 이어 붙인 줄 뒤, 표지 없이 `)` 로 시작하는 게으른 줄도 같은 문단이다 (2026-12-11 #120 Grok 리뷰)
    id: '146l19 인용 안 인용 뒤 게으른 줄의 ](x) 도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > [가' + NL + '> > 나' + NL + '](nope.md) 를 본다.' + NL),
  },
  {
    // 인용 안 인용 속 목록 항목의 문단도 잇는다 — 항목 첫 줄이 문단 글이 아니라고 잊던 동안 놓쳤다. main 은 잡던 꼴이다
    // (2026-12-11 #120 Grok 리뷰 — GitHub 은 <li> 안 한 링크로 그린다).
    id: '146l20 인용 안 인용 속 목록 항목의 이음 줄을 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - [가' + NL + '> >   나](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l21 그 항목의 게으른 이음 줄도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l22 인용 안 인용 속 다음 항목 너머의 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - [가' + NL + '> > - 나](nope.md) 는 글자다.' + NL),
  },
  {
    id: '146l23 번호 목록 항목도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > 1. [가' + NL + '> >    나](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 글이 헤딩이면 이을 문단이 없다 — GitHub 은 헤딩과 그 뒤 문단으로 갈라 맨 §1 이다 (2026-12-11 #120 Grok 리뷰,
    // fad34e0 이 항목 줄을 기억하며 만든 결함 — main 도 이었다).
    id: '146l24 인용 안 인용 속 항목의 헤딩 뒤 줄은 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - # [참고 §1' + NL + '> > 가](plan.md) 를 본다.' + NL),
  },
  {
    // 항목 글이 펜스면 그 펜스는 항목과 함께 끝나 다음 줄은 새 문단이다 — GitHub 은 `<pre>` 뒤 문단으로 그려 맨 §1 이다
    // (2026-12-11 #120 Claude 3차 리뷰 MINOR-C).
    id: '146l28 인용 안 인용 속 항목의 펜스 뒤 줄은 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - ```[참고' + NL + '> > 가](plan.md) §1 을 본다.' + NL),
  },
  {
    id: '146l29 인용 안 인용 속 항목의 HTML 뒤 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - <div>[가' + NL + '> > 나](nope.md) 는 글자다.' + NL),
  },
  {
    // 항목이 아닌 맨 줄의 펜스는 GitHub 이 인용 안에서 이어 가 다음 줄이 코드다 — 코드 안의 링크 꼴도 보므로 main·f86c8af
    // 처럼 이어서 운다. 항목 글의 펜스(146l28)처럼 기억하지 않으면 이 꼴을 놓친다.
    id: '146l30 인용 안 인용의 맨 펜스 줄에서 이어지는 링크 꼴은 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > ```[가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 기억은 그 문단의 바로 다음 줄에서만 쓴다 — 빈 줄 너머의 묵은 항목 기억이 이 문단의 `2.` 이음을 막아 끊긴 링크를 놓쳤다.
    // main 은 잡던 꼴이다 (2026-12-11 #120 Claude 4차 리뷰 MINOR-D — GitHub 은 한 링크로 그린다).
    id: '146l31 빈 줄 너머의 묵은 항목 기억은 인용 안 인용 문단의 2. 이음을 막지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + NL + '> > [나' + NL + '> > 2. 다](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l32 바깥 인용의 빈 줄 너머도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '>' + NL + '> > [나' + NL + '> > 2. 다](nope.md) 를 본다.' + NL),
  },
  {
    // 묵은 맨 문단 기억에 번호 항목이 이어 붙으면 그 뒤 항목까지 이어 맨 §1 이 초록이었다 — GitHub 은 <li> 둘이다.
    id: '146l33 빈 줄 너머의 묵은 문단 기억에 번호 항목을 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > 가' + NL + NL + '> > 2. [참고 §1' + NL + '> > 3. 끝](plan.md) 를 본다.' + NL),
  },
  {
    // 항목 글이 다시 인용이면 그 안의 글이 문단이다 — 기억하지 않던 동안 main 이 잡던 끊긴 링크를 놓쳤다
    // (2026-12-11 #120 Claude 4차 리뷰 MINOR-E — GitHub 은 <li><blockquote> 안 한 링크로 그린다).
    id: '146l34 인용 안 인용 속 항목 안 인용의 이음 줄을 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - > [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l35 항목 안 항목도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - - [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l36 표지 뒤 공백 하나와 탭도 글 앞 공백이다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - \t[가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 표지 뒤 다섯 칸이면 항목 글은 들여 쓴 코드다 — GitHub 은 <pre> 뒤 글자로 그린다.
    id: '146l37 표지 뒤 다섯 칸의 항목 글은 잇지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > -     코드 [가' + NL + '> >   나](nope.md) 는 글자다.' + NL),
  },
  {
    // 항목 글 칸까지 들여 쓴 줄은 그 HTML 블록 안이다 — 코드 안의 링크 꼴도 본다. 잇지 않던 동안 main 이 잡던 끊긴 링크를
    // 놓쳤다 (2026-12-11 #120 Grok 리뷰 — GitHub 은 그 줄을 <div> 안에 둔다).
    id: '146l38 인용 안 인용 속 항목의 HTML 블록 안 줄까지 건너는 링크 꼴을 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - <div>[가' + NL + '> >   나](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l39 펜스도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - ```[가' + NL + '> >   나](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 글 칸은 표지 뒤 공백까지 센다 — `-  ` 뒤 HTML 은 세 칸 들여 쓴 줄부터 그 안이고, 두 칸이면 블록이 끝난 뒤다.
    id: '146l41 표지 뒤 두 칸이면 두 칸 들여 쓴 줄은 HTML 블록 밖이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > -  <div>[가' + NL + '> >   나](nope.md) 는 글자다.' + NL),
  },
  {
    // 들여 쓴 코드는 항목 글 칸에서 네 칸 더 들여 쓴 줄까지가 그 안이다.
    id: '146l40 들여 쓴 코드도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > -     코드 [가' + NL + '> >       나](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 글 칸까지 들여 쓴 줄은 그 항목 안이다 — 거기서 `2.` 는 문단을 끊지 못한다. 항목 줄이라 잇지 않던 동안 main 이
    // 잡던 끊긴 링크를 놓쳤다 (2026-12-11 #120 Grok 리뷰 — GitHub 은 <li> 안 한 링크로 그린다).
    id: '146l42 인용 안 인용 속 항목 안에 들여 쓴 2. 줄까지 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - [가' + NL + '> >   2. 나](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l43 항목 안 인용의 들여 쓴 이음 줄도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - > [가' + NL + '> >   > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 탭은 다음 네 칸 경계까지다 — 공백만 세던 동안 탭으로 들여 쓴 HTML 블록 안 줄을 블록 밖으로 읽었다.
    id: '146l44 탭으로 들여 쓴 줄도 항목의 HTML 블록 안이다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - <div>[가' + NL + '> > \t나](nope.md) 를 본다.' + NL),
  },
  {
    // 표지 뒤 공백은 탭을 칸으로 센다 — `-⇥⇥` 는 다섯 칸이 넘어 항목 글이 들여 쓴 코드다. GitHub 은 <pre> 뒤 문단으로 그린다.
    id: '146l45 표지 뒤 탭 둘이면 항목 글은 코드라 게으른 줄을 잇지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > -\t\t[가' + NL + '> > 나](nope.md) 는 글자다.' + NL),
  },
  {
    // 들여 쓴 코드의 몸 칸은 표지 뒤 한 칸 + 네 칸이다 — 표지 뒤 공백이 더 많아도 그 칸부터 코드 안이다.
    id: '146l46 표지 뒤 여섯 칸의 코드도 몸 칸까지 들여 쓴 줄을 잇는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > -      코드 [가' + NL + '> >       나](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 안 펜스가 닫힌 뒤의 문단은 게으른 줄로 이어진다 — 닫힌 뒤에도 게으른 줄을 막던 동안 main 이 잡던 끊긴 링크를
    // 놓쳤다 (2026-12-11 #120 Claude 5차 리뷰 MINOR-F — GitHub 은 <pre> 뒤 한 링크로 그린다).
    id: '146l47 인용 안 인용 속 항목의 닫힌 펜스 뒤 문단의 게으른 줄까지 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - ```' + NL + '> >   코드' + NL + '> >   ```' + NL + '> >   [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l48 첫 줄에서 닫히는 HTML 주석 뒤도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - <!-- 주석 -->' + NL + '> >   [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 닫힌 펜스 뒤 문단의 링크로 밝힌 § 는 그 파일의 절이다 — 막던 동안 맨 §1 로 울었다(헛경보).
    id: '146l49 닫힌 펜스 뒤 문단의 링크로 밝힌 § 는 그 파일의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - ```' + NL + '> >   코드' + NL + '> >   ```' + NL + '> >   [참고' + NL + '> > 가](plan.md) §1 을 본다.' + NL),
  },
  {
    id: '146l50 뒤 줄에서 닫히는 HTML 주석도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - <!--' + NL + '> >   주석 -->' + NL + '> >   [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 글 칸이 네 칸인 항목(`10. `)의 닫는 펜스는 네 칸 들여 쓴 줄이다 — 글 칸을 떼고 본다.
    id: '146l51 글 칸이 네 칸인 항목의 닫힌 펜스 뒤도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > 10. ```' + NL + '> >     코드' + NL + '> >     ```' + NL + '> >     [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 글 칸 이상 들여 쓴 줄도 그 칸을 뗀 글이 하위 목록이면 문단을 끊는다 — 다 잇던 동안 링크 글 안의 §1 이 plan.md
    // 의 절로 확인돼 거짓 초록이었다(main 은 맨 §1 로 울었다) (2026-12-12 #120 Claude 6차 리뷰 MINOR-G — GitHub 은 하위 목록).
    id: '146l52 인용 안 인용 속 항목 안 하위 목록 너머의 ](x) 로 링크 글 안 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - [참고 §1' + NL + '> >   - 가](plan.md) 를 본다.' + NL),
  },
  {
    id: '146l53 항목 안 헤딩도 같다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - [참고 §1' + NL + '> >   # 가](plan.md) 를 본다.' + NL),
  },
  {
    // 글 칸이 네 칸인 항목에서 그 칸을 떼지 않고 보면 `    - 가` 를 들여 쓴 글로 읽어 잇는다.
    id: '146l54 글 칸이 네 칸인 항목 안 하위 목록도 같다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > 10. [참고 §1' + NL + '> >     - 가](plan.md) 를 본다.' + NL),
  },
  {
    // 항목 글이 인용이 아니면 항목 안의 `>` 는 새 인용이라 문단을 끊는다 — GitHub 은 <li> 안 <blockquote> 다.
    id: '146l55 항목 안 새 인용 너머의 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - [가' + NL + '> >   > 나](nope.md) 는 글자다.' + NL),
  },
  {
    // 코드 칸 앞에 들여 쓴 줄은 항목 안 새 문단이다 — 그 항목의 몸 칸을 떼고 보지 않던 동안 네 칸 들여쓰기로 읽어 버렸다.
    // main 은 잡던 꼴이다 (2026-12-12 #120 Claude 6차 리뷰 — GitHub 은 <pre> 뒤 한 링크로 그린다).
    id: '146l56 항목 안 코드 뒤 문단의 게으른 줄까지 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > -     코드' + NL + '> >     [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 글이 인용 안 펜스면 닫는 줄도 그 인용 안이다 — `>` 를 떼고 보지 않던 동안 닫히지 않아 뒤 문단을 놓쳤다.
    id: '146l57 항목 안 인용 속 펜스가 닫힌 뒤도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - > ```' + NL + '> >   > 코드' + NL + '> >   > ```' + NL + '> >   > [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 안 펜스가 열린 동안은 글 칸 이상 들여 쓴 헤딩 꼴도 코드 줄이라 잇는다 — 코드 안의 링크 꼴을 main 처럼 본다(146l38).
    id: '146l58 항목 안 펜스 속 헤딩 꼴 줄도 잇는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - ```' + NL + '> >   [가' + NL + '> >   # 나](nope.md) 를 본다.' + NL),
  },
  {
    // 흉내로 이은 줄(approx)을 건너는 링크로는 § 를 밝히지 않는다 — 한 영역을 끊긴 링크 쪽(더 이으면 헛경보)과 § 쪽(더 이으면
    // 거짓 초록)이 함께 읽어, 흉내가 모르는 이음이 § 쪽에서 거짓 초록이었다. main 은 맨 § 로 운다 (2026-12-12 #120 GitHub 오라클
    // 3,106꼴 · Grok 판정 B). 얕은 `>` 의 줄은 맞은 컨테이너가 문단이 아니라 `2.` 가 새 목록이다 — GitHub 은 <ol start=2>.
    id: '146l59 인용 안 인용 문단에 붙는 얕은 인용의 2. 줄 너머의 ](x) 로 링크 글 안 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > [참고 §1' + NL + '> 2. 가](plan.md) 를 본다.' + NL),
  },
  {
    id: '146l60 인용 속 항목에 붙는 2. 줄도 같다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - [참고 §1' + NL + '> 2. 가](plan.md) 를 본다.' + NL),
  },
  {
    id: '146l61 항목 글이 다시 항목이면 그 안 2. 줄 너머로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - - [참고 §1' + NL + '> >   2. 가](plan.md) 를 본다.' + NL),
  },
  {
    id: '146l62 항목 글이 다시 인용이면 그 안 하위 목록 너머로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - > [참고 §1' + NL + '> >   > - 가](plan.md) 를 본다.' + NL),
  },
  {
    id: '146l63 항목 안 펜스 속 [ 는 닫힌 뒤 문단의 ](x) 와 맺지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - ```' + NL + '> >   [참고 §1' + NL + '> >   ```' + NL + '> >   가](plan.md) 를 본다.' + NL),
  },
  {
    id: '146l64 첫 줄에서 닫힌 HTML 주석 속 [ 도 같다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - <!-- c --> [참고 §1' + NL + '> >   가](plan.md) 를 본다.' + NL),
  },
  {
    id: '146l65 닫힌 펜스 뒤 들여 쓴 코드 속 [ 도 같다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - ```' + NL + '> >   ```' + NL + '> >       [참고 §1' + NL + '> >   가](plan.md) 를 본다.' + NL),
  },
  {
    // setext 밑줄은 문단을 끊지만 interruptsParagraph 가 보지 않는다 — GitHub 은 <h1> 과 새 문단이다.
    id: '146l66 인용 안 인용 문단의 = 밑줄은 헤딩을 만든다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > [참고 §1' + NL + '> > =' + NL + '> > 가](plan.md) 를 본다.' + NL),
  },
  {
    // 칸 수를 견주지 않으니 흉내는 모른다(approx) — GitHub 은 표 머리와 행이다.
    id: '146l67 표 구분 줄도 문단을 표로 만든다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > [참고 §1' + NL + '> > |---|' + NL + '> > 가](plan.md) 를 본다.' + NL),
  },
  {
    // 깊이가 다르다고 끊던 동안 main 이 잡던 링크를 놓쳤다 — GitHub 은 한 링크다.
    id: '146l68 세 겹 인용 문단의 얕은 게으른 줄까지 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > > [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 닫힌 블록 뒤 항목 안의 새 블록이 인용이면 버리던 동안 놓쳤다 (Grok, 오라클 2112 꼴 — GitHub 은 <pre> 뒤 인용 속 한 링크).
    id: '146l69 항목 안 닫힌 펜스 뒤 인용 문단의 게으른 줄까지 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - ```' + NL + '> >   코드' + NL + '> >   ```' + NL + '> >   > [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 펜스 여는 줄의 백틱이 다음 줄의 백틱과 스팬을 이뤄 § 를 숨겼다 — GitHub 은 펜스다(§ 는 정보 문자열). main 처럼 운다.
    id: '146l70 흉내로 이은 줄을 건너는 코드 스팬은 § 를 숨기지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - ```[참고 §1' + NL + '> >   ``` 가](plan.md) 를 본다.' + NL),
  },
  {
    // 반드시 잇는 줄(join)은 approx 가 아니다 — 다섯 칸 들여 쓴 `- 가` 는 문단을 끊지 못한다(GitHub 은 한 링크).
    id: '146l71 항목 글 칸보다 덜 들여 쓴 줄은 반드시 게으른 이음이라 § 를 밝힌다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > 10.   [참고 §1' + NL + '> >      - 가](plan.md) 를 본다.' + NL),
  },
  {
    // 몸을 모르는 컨테이너의 블록에 붙는 바깥 게으른 줄도 approx 다 — GitHub 은 <div> 뒤 새 문단이다.
    id: '146l72 항목 안 HTML 블록 뒤 바깥 게으른 줄 너머로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - <div>[참고 §1' + NL + '가](plan.md) 를 본다.' + NL),
  },
  {
    // main 은 오른쪽에서 짝을 세어 통과시켰다(거짓 초록) — GitHub 은 <pre> 뒤 글자다.
    id: '146l73 닫힌 펜스 뒤 문단의 ](x) 는 펜스 속 [ 와 맺지 않아 뒤의 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - ```' + NL + '> >   [참고' + NL + '> >   ```' + NL + '> >   가](plan.md) §1 을 본다.' + NL),
  },
  {
    // `>   >` 의 뒤 `>` 는 얕은 깊이의 글이 아니라 셋째 인용의 표지다 — 흉내는 모른다(approx). GitHub 은 한 링크다.
    id: '146l74 열린 더 깊은 인용의 표지 앞 공백은 그 인용을 잇는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > > [가' + NL + '> >   > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 몸을 모르는 컨테이너라도 글이 맨 문단인 항목(plainItem)의 이음은 반드시 잇는다 — GitHub 은 한 링크다.
    id: '146l75 인용 속 항목 문단의 들여 쓴 이음 줄은 반드시 잇는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - [참고 §1' + NL + '>   가](plan.md) 를 본다.' + NL),
  },
  {
    id: '146l76 항목 속 인용 문단의 이음 줄도 같다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- > [참고 §1' + NL + '  > 가](plan.md) 를 본다.' + NL),
  },
  {
    // 흉내 속 글자 그대로인 블록의 이음은 approx 다 — 끊긴 링크 쪽은 main 처럼 보고(146l38), § 는 main 처럼 운다(Grok Q3).
    id: '146l77 항목 안 HTML 블록 속 링크 꼴로는 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - <div>[참고 §1' + NL + '> >   가](plan.md) 를 본다.' + NL),
  },
  {
    // 빈 항목은 문단을 끊지 못한다 — GitHub 은 `1.` 까지 한 링크다(Grok, 오라클 2331 꼴).
    id: '146l78 인용 안 인용 문단의 빈 1. 줄은 이음 줄이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > [참고 §1' + NL + '> > 1.' + NL + '> > 가](plan.md) 를 본다.' + NL),
  },
  {
    // 항목 글 칸의 `-` 는 항목 문단의 setext 밑줄이다 — GitHub 은 <li> 안 <h2> 와 뒤 글자다.
    id: '146l79 항목 안의 - 밑줄도 헤딩을 만든다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - [참고 §1' + NL + '> >   -' + NL + '> >   가](plan.md) 를 본다.' + NL),
  },
  {
    // 글이 맨 문단이 아닌 인용 속 항목(plainItem 이 아니다)의 이음은 approx 다 — GitHub 은 <div> 안 글자다.
    id: '146l80 인용 속 항목의 HTML 블록 속 링크 꼴로도 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - <div>[참고 §1' + NL + '>   가](plan.md) 를 본다.' + NL),
  },
  {
    // 얕은 `>` 의 항목 줄은 번호가 무엇이든 끊는다 — 맞은 컨테이너가 문단이 아니다. GitHub 은 <ol start=2>.
    id: '146l81 세 겹 인용 문단 뒤 얕은 2. 줄 너머로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > > [참고 §1' + NL + '> > 2. 가](plan.md) 를 본다.' + NL),
  },
  {
    // `](x)` 뒤의 § 도 sure 링크의 닫는 자리일 때만 그 파일의 절이다 — approx 줄을 건너 맺은 링크(색인에는 있다)로 밝히면
    // 거짓 초록이다. GitHub 은 안쪽 인용의 하위 목록과 글자다.
    id: '146l82 approx 줄을 건너 맺은 링크의 ](x) 뒤 § 도 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - > [참고' + NL + '> >   > - 가](plan.md) §1 을 본다.' + NL),
  },
  {
    // 흉내 문단에 붙는 바깥 이음 줄도 문단을 끝낼 수 있으면 approx 다 — 흉내 문단은 setext 밑줄로 받지 않아(paraStart -1) 반드시
    // 이은 줄로 쳤다 (2026-12-12 #120 Grok 7차 리뷰 MAJOR, GitHub 은 <li> 안 <h1>). 바깥 이음 줄 격자 1,052꼴·넷째 줄 격자 898꼴로 쟀다.
    id: '146l83 인용 속 항목 문단의 글 칸 = 밑줄 너머로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - [참고 §1' + NL + '>   =' + NL + '>   가](plan.md) 를 본다.' + NL),
  },
  {
    id: '146l84 항목 속 인용 문단의 = 밑줄도 같다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > [참고 §1' + NL + '  > =' + NL + '  > 가](plan.md) 를 본다.' + NL),
  },
  {
    // 인용 속 항목 뒤에서는 펜스를 열지 않는다(144zzq) — GitHub 은 항목 안 <pre> 다.
    id: '146l85 인용 속 항목 뒤 열지 않는 펜스 너머로도 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - [참고 §1' + NL + '>   ```' + NL + '>   가](plan.md) 를 본다.' + NL),
  },
  {
    // 항목 글 칸을 모르니 인용 몸의 네 칸 들여쓰기가 항목 안에서는 세 칸이다 — GitHub 은 <hr> 이다.
    id: '146l86 네 칸 넘게 들여 쓴 *** 너머로도 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - [참고 §1' + NL + '>     ***' + NL + '>   가](plan.md) 를 본다.' + NL),
  },
  {
    // 문단을 끊지 못하는 HTML(`<a>`)도 게으른 자리에서는 블록을 연다 — GitHub 은 항목을 닫고 HTML 블록이다.
    id: '146l87 글 칸 밖의 <a> 줄 너머로도 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - [참고 §1' + NL + '> <a>' + NL + '>   가](plan.md) 를 본다.' + NL),
  },
  {
    // 얕은 `>` 의 `<a>` 도 블록을 연다 — GitHub 은 셋째 인용을 닫고 HTML 블록이다.
    id: '146l88 세 겹 인용 문단 뒤 얕은 <a> 줄 너머로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > > [참고 §1' + NL + '> > <a>' + NL + '> > 가](plan.md) 를 본다.' + NL),
  },
  {
    id: '146l89 맨 줄의 <a> 너머로도 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - [참고 §1' + NL + '<a>' + NL + '가](plan.md) 를 본다.' + NL),
  },
  {
    // 흉내 문단의 줄을 표 머리로 읽어 끊던 동안 main 이 잡던 링크를 놓쳤다 — 글 칸 밖의 구분 줄은 게으른 이음 줄이라 GitHub 은 한
    // 링크다(표는 같은 컨테이너의 문단에서만 선다). 표 판정은 두고 링크 색인만 approx 로 잇는다.
    id: '146l90 인용 속 항목 뒤 글 칸 밖의 표 구분 줄까지 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - [가' + NL + '> |---|' + NL + '>   나](nope.md) 를 본다.' + NL),
  },
  {
    // 표 머리가 된 인용 안 인용 첫 줄도 기억(gq)을 세운다 — 뒤의 `> > 글` 이 그 문단을 잇는다.
    id: '146l91 인용 안 인용 뒤 얕은 표 구분 줄 너머의 > > 줄까지 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > [가' + NL + '> |---|' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l92 이음 줄이 표 머리가 돼도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - [가' + NL + '>   다' + NL + '> |---|' + NL + '>   나](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l93 게으른 줄이 표 머리가 돼도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - [가' + NL + '다' + NL + '> |---|' + NL + '>   나](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l94 칸 없는 | 행 뒤도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - [가' + NL + '> |---|' + NL + '> |' + NL + '> 나](nope.md) 를 본다.' + NL),
  },
  {
    // 글 칸 안의 구분 줄이면 GitHub 은 항목 안 표다 — 흉내는 어느 쪽인지 모르니 그 행은 approx 다.
    id: '146l95 흉내 표의 행으로 이은 링크로는 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - [참고 §1' + NL + '>   |---|' + NL + '>   가](plan.md) 를 본다.' + NL),
  },
  {
    // GitHub 은 항목 속 인용 안의 표다.
    id: '146l96 항목 속 인용의 표 구분 줄 너머로도 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > [참고 §1' + NL + '  > |---|' + NL + '  > 가](plan.md) 를 본다.' + NL),
  },
  {
    id: '146l97 이음 줄 뒤 표 구분 줄도 같다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - [참고 §1' + NL + '>   다' + NL + '>   |---|' + NL + '>   가](plan.md) 를 본다.' + NL),
  },
  {
    // 구분 줄이 글 칸 안이면 그 줄은 표 머리라 앞 줄과 끊긴다 — GitHub 은 <li> 안 글자 뒤 표 머리다. 머리 줄도 approx 다.
    id: '146l98 흉내 문단의 이음 줄이 표 머리가 되면 그 줄로 맺은 링크로도 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - [참고 §1' + NL + '>   가](plan.md) 를 본다.' + NL + '>   |---|' + NL),
  },
  {
    // `>⇥` 를 한 칸으로 세어 글 칸이 GitHub(4) 과 달랐다(2) — 그때는 탭 든 항목 줄을 approx 로 두어(탭 규칙) 막았고 지금은 몸·표지를
    // 칸으로 센다 (2026-12-12 #120 Claude 7차 리뷰 MINOR-3 · 10차 MAJOR-3, GitHub 은 <ol start=2>).
    id: '146l99 인용 표지 사이 탭이 든 항목 뒤 2. 줄 너머로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '>\t>\t- [참고 §1' + NL + '> >   2. 가](plan.md) 를 본다.' + NL),
  },
  {
    // 흉내 표가 끝난 줄을 새 문단으로 열던 동안 main 이 잡던 링크를 놓쳤다 (Claude 7차 리뷰 MINOR-2 — GitHub 은 한 링크).
    id: '146l100 인용 안 인용 첫 줄의 흉내 표 뒤 맨 줄까지 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > [가' + NL + '> |---|' + NL + '나](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l101 항목 속 인용 첫 줄의 흉내 표 뒤도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- > [가' + NL + '  |---|' + NL + '  > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 그 줄은 위 판정대로 새 블록이지만 GitHub 은 항목 속 인용의 이음이다 (Claude 7차 리뷰 MINOR-2b — 146l43 의 한 겹 위).
    id: '146l102 몸을 모르는 항목 속 인용의 들여 쓴 > 줄까지 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - > [가' + NL + '>   > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 그 줄은 위 판정대로 들여 쓴 코드지만, 표가 아니었으면 GitHub 은 게으른 이음 줄로 읽는다 — 들여 쓴 코드는 문단을 끊지 못한다.
    id: '146l103 흉내 표 뒤 네 칸 들여 쓴 맨 줄까지 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > [가' + NL + '> |---|' + NL + '    나](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l104 인용 안 인용 이음 줄이 흉내 표 머리가 돼도 첫 줄부터 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > [가' + NL + '> > 다' + NL + '> |---|' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // GitHub 은 한 링크다 — 탭 칸을 바로 세면 2. 는 항목 글 칸 안의 이음이다.
    id: '146l105 인용 표지 사이 탭이 든 줄의 2. 도 끊지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - [가' + NL + '>\t>\t2. 나](nope.md) 를 본다.' + NL),
  },
  {
    // GitHub 은 <li> 안 <h1> 이다.
    id: '146l106 인용 표지 사이 탭이 든 === 줄 너머로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - [참고 §1' + NL + '>\t>\t===' + NL + '> > 가](plan.md) 를 본다.' + NL),
  },
  {
    // 표 구분 줄 뒤의 줄은 표의 행일 수 있다(wrap) — GitHub 은 행 둘이다 (Claude 7차 리뷰 MINOR-4 쌍둥이).
    id: '146l107 인용 안 인용의 표 행 너머로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> > |---|' + NL + '> > [참고 §1' + NL + '> > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 항목 몸 칸(off)이 다른 줄은 다른 컨테이너다 — GitHub 은 인용 둘이다.
    id: '146l108 컨테이너 칸이 다른 인용 안 인용 줄 너머로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > > [참고 §1' + NL + '> > 가](plan.md) 를 본다.' + NL),
  },
  {
    // 글이 맨 문단이 아니면(startsParagraph) 이음은 approx 다 — GitHub 은 <h1> 과 <p> 다.
    id: '146l109 항목 속 인용의 헤딩 뒤 이음 줄 너머로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > # [참고 §1' + NL + '  > 가](plan.md) 를 본다.' + NL),
  },
  {
    // wrap 의 얕은 이음은 approx 다 — GitHub 은 <div> 뒤 새 문단이다.
    id: '146l110 몸을 모르는 블록 뒤 얕은 > 줄 너머로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > > - > <div>[참고 §1' + NL + '> > 가](plan.md) 를 본다.' + NL),
  },
  {
    // 코드 몸 칸은 항목 몸 칸 + 4 다 — main 처럼 코드 속 링크 꼴을 끊긴 링크로 본다(GitHub 은 <pre> 다).
    id: '146l111 닫힌 펜스 뒤 몸 칸 네 칸 넘게 들여 쓴 코드 속 링크 꼴을 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - ```' + NL + '> >   ```' + NL + '> >       [가' + NL + '> >       나](nope.md) 를 본다.' + NL),
  },
  {
    // approx 줄을 건너는 코드 스팬은 § 를 숨기지 않는다 — GitHub 은 표 머리에 § 를 글자로 그린다 (Claude 7차 리뷰 NIT-7).
    id: '146l112 인용 안 인용 표 머리의 맨 § 를 코드 스팬으로 숨기지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > 가 `나 §1' + NL + '> > |---|' + NL + '> > ` 다' + NL),
  },
  {
    // 인용 안 들여 쓴 코드도 같다 — GitHub 은 한 링크다.
    id: '146l113 인용 속 항목의 흉내 표 뒤 네 칸 들여 쓴 줄까지 건너는 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - [가' + NL + '> |---|' + NL + '>     나](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l114 흉내 표 뒤 들여 쓴 줄이 이어져도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > [가' + NL + '> |---|' + NL + '    다' + NL + '    나](nope.md) 를 본다.' + NL),
  },
  {
    // 흉내 표 뒤를 잇는 runs 는 헤딩에서 멈춘다 — 넘어 이으면 헤딩 뒤 문단과 그 문단을 끊는 항목 줄이 같은 번호로 이어진다
    // (GitHub 은 <h1> · <p> · <ul>).
    id: '146l115 흉내 표가 끝난 줄이 문단을 열지 않으면 뒤 문단들을 잇지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > [가' + NL + '> |---|' + NL + '# 제목' + NL + '[나' + NL + '- 다](nope.md) 는 글자다.' + NL),
  },
  {
    // 인용의 글 칸은 알아 네 칸 들여 쓴 `# 가` 는 헤딩이 아니라 이음이다 — 항목 글(curItem)일 때만 머리 공백을 다 뗀다 (GitHub 은 한 링크).
    id: '146l116 인용 안 인용 문단의 바깥 줄 머리 공백은 뜻이 있다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > [참고 §1' + NL + '>     # 가](plan.md) 를 본다.' + NL),
  },
  {
    // 탭 든 항목의 닫힌 블록(closed) 뒤 끊김은 그대로 둔다 — GitHub 은 <pre> 뒤 문단과 코드다.
    id: '146l117 탭 든 항목의 닫힌 펜스 뒤 줄은 잇지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '>\t>\t- ```' + NL + '> >   [가' + NL + '> >   ```' + NL + '> > 나](nope.md) 는 글자다.' + NL),
  },
  {
    // runs 가 이은 줄(구분 줄부터 approx)까지 건너는 링크로는 밝히지 않는다 — 구분 줄이 글 칸 안이면 GitHub 은 항목 안 표 뒤 코드다.
    id: '146l118 흉내 표 뒤 들여 쓴 줄로 맺은 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - [참고 §1' + NL + '>   |---|' + NL + '    가](plan.md) 를 본다.' + NL),
  },
  {
    // 146l102 의 이음은 approx 다 — 글 칸(셋)보다 덜 들여 쓴 `>` 는 항목을 닫고 새 인용을 연다(GitHub 은 인용 둘).
    id: '146l119 번호 항목 속 인용의 들여 쓴 > 줄 너머로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> 1. > [참고 §1' + NL + '>   > 가](plan.md) 를 본다.' + NL),
  },
  {
    // 항목 표시(curItem)는 새 문단에서 지운다 — 인용 문단을 끊는 `>` 줄이다 (GitHub 은 <p> 뒤 인용).
    id: '146l120 항목 글이 아닌 문단 뒤의 들여 쓴 > 줄은 잇지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>' + NL + '> [나' + NL + '>   > 다](nope.md) 는 글자다.' + NL),
  },
  {
    // 머리 공백 없는 `>` 는 항목을 닫는다 — GitHub 은 인용 둘이다.
    id: '146l121 항목 속 인용 뒤 들여 쓰지 않은 > 줄은 잇지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - > [가' + NL + '> > 나](nope.md) 는 글자다.' + NL),
  },
  {
    // 탭 든 항목(146l99) 뒤 빈 인용 줄은 끊는다.
    id: '146l122 탭 든 항목 뒤 빈 인용 줄은 잇지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '>\t>\t- [가' + NL + '> >' + NL + '> > 나](nope.md) 는 글자다.' + NL),
  },
  {
    // 얕은 줄의 이음은 칸을 보지 않아 탭과 상관없다 (GitHub 은 한 링크).
    id: '146l123 탭 든 항목의 얕은 게으른 줄로 맺은 링크로 밝힌다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '>\t>\t- [참고 §1' + NL + '> 가](plan.md) 를 본다.' + NL),
  },
  {
    // 항목이 아니면 칸으로 가르는 판정이 없다 — 탭 든 인용 안 인용 문단은 그대로 잇는다 (GitHub 은 한 링크).
    id: '146l124 탭 든 인용 안 인용 문단은 그대로 잇는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '>\t>\t[참고 §1' + NL + '>\t>\t가](plan.md) 를 본다.' + NL),
  },
  {
    // 얕은 줄은 게으른 이음이라 칸을 보지 않는다 — 첫 표지 자리도 표지 사이에 항목이 있을 때만 견준다(146l175). 여기 항목은
    // 가장 깊은 인용 안이라 견주지 않는다 (GitHub 은 한 링크).
    id: '146l125 탭 든 항목의 더 얕은 인용 줄은 그대로 잇는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '>\t>\t>\t- [참고 §1' + NL + '> > 가](plan.md) 를 본다.' + NL),
  },
  {
    // 닫힌 블록 뒤 탭 든 줄이 연 문단은 그대로 잇는다 — 탭 든 항목 줄을 approx 로 두던 탭 규칙(지웠다)은 여기서 헛경보였다.
    // 같은 깊이의 첫 표지 자리 비교도 표지 사이에 항목이 있을 때만 한다 — 없이 견주면 `>⇥>⇥[글` 뒤 `> > 글` 을 끊어 헛경보다
    // (GitHub 은 <pre> 뒤 한 링크).
    id: '146l126 닫힌 블록 뒤 탭 든 줄이 연 문단은 그대로 잇는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - ```' + NL + '> >   가' + NL + '> >   ```' + NL + '>\t>\t[참고 §1' + NL + '> > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 146l103 의 인용 안 들여 쓴 코드 — GitHub 은 한 링크다.
    id: '146l127 인용 안 인용 흉내 표 뒤 인용 안 들여 쓴 줄이 이어져도 같다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > [가' + NL + '> |---|' + NL + '>     다' + NL + '>     나](nope.md) 를 본다.' + NL),
  },
  {
    // 표의 마지막 행에서 연 링크는 구분 줄을 건너지 않는다 — 이은 코드 줄(tail)이 approx 가 아니면 확실한 링크로 § 를 밝혔다
    // (2026-12-12 #120 Grok 8차 리뷰 MAJOR, GitHub 은 항목 안 표 뒤 인용 밖 코드 블록이라 링크가 아니다).
    id: '146l128 흉내 표의 마지막 행에서 연 링크를 뒤 코드 줄로 맺어 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   |---|' + NL + '>   나 [참고 §1' + NL + '    다](plan.md) 를 본다.' + NL),
  },
  {
    // 몸을 아는 항목 안 인용의 진짜 표 — 구분 줄만 approx 이고 행은 확실하던 동안 행에서 연 링크로 § 를 밝혔다. 구분 줄처럼 문단을
    // 끝냈을 수도 있는 줄 뒤는 확실하지 않다 (2026-12-12 #120 행 격자, GitHub 은 표의 두 행이라 링크가 아니다).
    id: '146l129 문단을 끝냈을 수도 있는 줄 뒤 표의 행에서 연 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > 가' + NL + '    > |---|' + NL + '    > 나 [참고 §1' + NL + '    > 다](plan.md) 를 본다.' + NL),
  },
  {
    // HTML 블록 안의 링크 꼴은 링크가 아니다 — 여러 줄 꼴로 § 를 밝히던 동안 초록이었다. main 처럼 한 줄 안에서 맺힌 꼴만 밝힌다
    // (2026-12-12 #120 8차 격자 · Claude 8차 리뷰 MAJOR-3).
    id: '146l130 HTML 블록 안 여러 줄 링크 꼴로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '<div>' + NL + '[참고 §1' + NL + '가](plan.md) 를 본다.' + NL),
  },
  {
    // 흉내 인용 안 인용 문단 뒤 approx 로 이은 줄(`> <a>`)이 블록을 열었을 수 있다 — 인용 안 인용의 기억이 문단으로 남아 뒤
    // `> > 글` 을 반드시 잇던 동안 § 를 밝혔다 (2026-12-12 #120 8차 격자, GitHub 은 HTML 블록이라 링크가 아니다).
    id: '146l131 approx 로 이은 줄 뒤 인용 안 인용 줄을 반드시 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> <a>' + NL + '> > 나 [참고 §1' + NL + '> > 라](plan.md) 를 본다.' + NL),
  },
  {
    // 인용 안 인용의 글이 HTML 블록을 열면 문단이 아니다 — 문단으로 기억하던 동안 블록 안 링크 꼴로 § 를 밝혔다
    // (2026-12-12 #120 8차 격자).
    id: '146l132 인용 안 인용 HTML 블록 뒤 줄을 문단으로 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> > <div>' + NL + '> > 나 [참고 §1' + NL + '> > 라](plan.md) 를 본다.' + NL),
  },
  {
    // approx 로 이은 줄(joinNext 로 연 문단도) 뒤는 그 문단인지 모른다 — 확실하던 동안 게으른 줄에서 연 링크로 § 를 밝혔다
    // (2026-12-12 #120 Claude 8차 리뷰 MAJOR-2, GitHub 은 항목 안 인용과 새 인용으로 갈라 링크가 아니다).
    id: '146l133 approx 로 이은 줄 뒤 게으른 줄에서 연 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   > 나' + NL + '[참고 §1' + NL + '> > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 같은 부류 — 인용 안 `2.` 는 흉내 인용 안 인용 문단을 끊는 번호 목록일 수 있다 (Claude 8차 리뷰 MAJOR-2).
    id: '146l133b 번호 목록일 수 있는 줄 뒤 게으른 줄에서 연 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> 2. 나' + NL + '[참고 §1' + NL + '> > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 인용 안 인용의 setext 밑줄은 앞 문단을 헤딩으로 끝낸다 — 문단으로 기억하던 동안 뒤 링크 꼴로 § 를 밝혔다
    // (2026-12-12 #120 Claude 8차 리뷰 MAJOR-2).
    id: '146l134 인용 안 인용 setext 밑줄 뒤를 문단으로 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> > ===' + NL + '[참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // 표지 사이 공백이 둘 이상이어도 인용 표지다 — `> >   > 나` 를 셋째 인용으로 세지 못하던 동안 뒤 끊긴 링크를 놓쳤다
    // (2026-12-12 #120 Claude 8차 리뷰 MINOR-4b, GitHub 은 한 링크로 그린다).
    id: '146l135 표지 사이 공백이 여럿인 인용 안 끊긴 링크를 찾는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> 가' + NL + '> >   > 나' + NL + '[가' + NL + '> > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 인용 안 목록 뒤의 HTML 블록은 항목이 끝나는 줄에서 닫힌다 — 인용 끝까지 블록으로 잇던 동안 뒤 끊긴 링크를 놓쳤다
    // (2026-12-12 #120 Claude 8차 리뷰 MINOR-4c, GitHub 은 한 링크로 그린다).
    id: '146l136 인용 안 목록 뒤 HTML 블록 다음 끊긴 링크를 찾는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   <div>' + NL + '> [가' + NL + '나](nope.md) 를 본다.' + NL),
  },
  {
    // 흉내 표 뒤는 빈 줄이나 문단을 끊는 줄까지 잇는다 — 첫 줄만 잇던 동안 그 뒤 `>` 줄로 맺힌 끊긴 링크를 놓쳤다
    // (2026-12-12 #120 Claude 8차 리뷰 MINOR-4a, GitHub 은 문단 안 한 링크로 그린다).
    id: '146l137 흉내 표 뒤 여러 줄에 걸친 끊긴 링크를 찾는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> |-|' + NL + '[가' + NL + '> 나](nope.md) 를 본다.' + NL),
  },
  {
    // 146l135 의 짝 — 그 깊이에 기억한 항목이 열려 있으면 표지 사이 공백은 항목의 몸 들여쓰기다. 셋째 인용으로 세던 동안(8차
    // 격자) 항목 안 인용의 이음을 끊어 끊긴 링크를 놓쳤다 (2026-12-12 #120, GitHub 은 항목 안 인용의 한 링크로 그린다).
    id: '146l138 인용 안 항목 몸 들여쓰기 뒤 표지를 깊이로 세지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - > [가' + NL + '> >   > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 흉내 표 뒤 빈 줄 너머 HTML 블록(`<a>`)의 백틱 쌍은 § 를 숨기지 않는다 — runs 가 빈 줄에서 멈추고(146l159), 넘어 이어도 HTML
    // 줄에 걸친 스팬은 숨기지 않는다(146l140). 둘 다 없던 돌연변이에서 초록이었다 (2026-12-12 #120, GitHub 은 글자 그대로 그린다).
    id: '146l139 흉내 표 뒤 빈 줄 너머 HTML 블록의 백틱 § 를 숨기지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> |-|' + NL + NL + '<a>' + NL + '`§1` 을 본다.' + NL),
  },
  {
    // runs 가 이은 HTML 줄의 백틱 쌍은 § 를 숨기지 않는다 — 항목 안이면 GitHub 은 블록으로 그려 백틱이 글자다. 숨기던 동안 초록이었다
    // (2026-12-12 #120 돌연변이 R-html893 을 쫓다 찾음. a48f416 은 울었다).
    id: '146l140 인용 안 목록 뒤 HTML 블록 속 백틱 § 를 숨기지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   <div>' + NL + '>   `§1` 을 본다.' + NL),
  },
  {
    // 146l136 의 인용 첫 줄 갈래 — `>` 만 있는 줄 뒤에서 여는 HTML 블록도 항목이 끝나는 줄에서 닫힌다 (GitHub 은 한 링크로 그린다).
    id: '146l141 인용 안 목록의 빈 인용 줄 뒤 HTML 블록 다음 끊긴 링크를 찾는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>' + NL + '>   <div>' + NL + '> [가' + NL + '나](nope.md) 를 본다.' + NL),
  },
  {
    // 인용 안 목록이 아니면 HTML 블록의 끝을 안다 — 그 뒤 문단을 approx 로 잇지 않는다. 이으면 링크로 밝힌 § 가 헛경보였다
    // (2026-12-12 #120 돌연변이, GitHub 은 주석 뒤 한 링크로 그린다. main 은 운다).
    id: '146l142 인용 안 닫힌 HTML 줄 뒤 여러 줄 링크로 밝힌 § 는 그 파일의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> <!-- 가 -->' + NL + '> [참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // 흉내 표의 runs 와 인용 안 목록 뒤 HTML 의 runs 가 겹치면 앞 문단에 잇는다 — 새 번호로 덮던 동안 링크가 그 줄에서 갈려
    // 끊긴 링크를 놓쳤다 (2026-12-12 #120 겹친 runs 격자 3,000꼴, GitHub 은 항목 안 한 링크로 그린다).
    id: '146l143 겹친 runs 너머 끊긴 링크를 찾는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - [가' + NL + '> |---|' + NL + '>   <a>' + NL + '>   나](nope.md) 를 본다.' + NL),
  },
  {
    // 항목의 게으른 줄(글 칸 밖)이 끊지 못하는 HTML 이면 GitHub 은 블록을 연다 — 반드시 잇던 동안 그 너머로 맺은 링크로 § 를
    // 밝혔다 (2026-12-12 #120 겹친 runs 격자, a48f416 부터 있던 것).
    id: '146l144 인용 안 인용 항목의 게으른 HTML 줄 너머 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - [참고 §1' + NL + '|---|' + NL + '> > <a>' + NL + '> > 나](plan.md) 를 본다.' + NL),
  },
  {
    // runs 는 가로줄에서 멈춘다 — 넘어 이으면 그 뒤 문단의 링크로 밝힌 § 가 헛경보였다 (2026-12-12 #120 돌연변이, main 은 운다).
    id: '146l145 흉내 표 뒤 가로줄 너머 링크로 밝힌 § 는 그 파일의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> |-|' + NL + '***' + NL + '[참고 §1' + NL + '나](plan.md) 를 본다.' + NL),
  },
  {
    // runs 는 펜스에서 멈춘다 — 같은 까닭 (2026-12-12 #120 돌연변이).
    id: '146l146 흉내 표 뒤 펜스 너머 링크로 밝힌 § 는 그 파일의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> |-|' + NL + '```' + NL + 'x' + NL + '```' + NL + '[참고 §1' + NL + '나](plan.md) 를 본다.' + NL),
  },
  {
    // 네 칸 넘게 들여 쓴 `# 글` 은 헤딩이 아니라 runs 를 멈추지 않는다 — 멈추면 GitHub 이 잇는 끊긴 링크를 놓친다
    // (2026-12-12 #120 돌연변이, GitHub 은 문단 안 한 링크로 그린다).
    id: '146l147 흉내 표 뒤 네 칸 들여 쓴 헤딩 꼴 너머 끊긴 링크를 찾는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > [가' + NL + '> |---|' + NL + '    # 나](nope.md) 를 본다.' + NL),
  },
  {
    // 인용 안 목록이 아닌 문단을 끊는 HTML 은 블록의 끝을 안다 — 그 줄부터 approx 로 이으면 뒤 링크로 밝힌 § 가 헛경보였다
    // (2026-12-12 #120 돌연변이, main 은 운다).
    id: '146l148 닫힌 HTML 줄 뒤 여러 줄 링크로 밝힌 § 는 그 파일의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '가' + NL + '<!-- x -->' + NL + '[참고 §1' + NL + '나](plan.md) 를 본다.' + NL),
  },
  {
    // runs 는 문단을 끊는 HTML 에서 멈춘다 (2026-12-12 #120 돌연변이, main 은 운다).
    id: '146l149 흉내 표 뒤 닫힌 HTML 줄 너머 링크로 밝힌 § 는 그 파일의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> |-|' + NL + '<!-- x -->' + NL + '[참고 §1' + NL + '나](plan.md) 를 본다.' + NL),
  },
  {
    // runEnds 는 인용 표지를 뗀 몸으로 본다 — 인용 안 헤딩에서 멈추지 않으면 그 뒤 문단의 § 가 헛경보였다
    // (2026-12-12 #120 돌연변이, main 은 운다).
    id: '146l150 흉내 표 뒤 인용 안 헤딩 너머 링크로 밝힌 § 는 그 파일의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> |-|' + NL + '> # 제목' + NL + '> [참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // 인용 안 인용의 글이 펜스를 열면 문단으로 기억하지 않는다 — 기억하던 동안 펜스 뒤 게으른 줄에서 연 링크로 § 를 밝혔다
    // (2026-12-12 #120 돌연변이 · Claude 8차 리뷰 오라클 270꼴, GitHub 은 펜스와 새 인용으로 갈라 링크가 아니다).
    id: '146l151 인용 안 인용 펜스 뒤 게으른 줄에서 연 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> 가' + NL + '> > ```' + NL + '[참고 §1' + NL + '> 다](plan.md) 를 본다.' + NL),
  },
  {
    // 인용 안 인용 속 항목의 `===` 는 항목 글을 헤딩으로 끝낸다 — 그 줄을 문단으로 기억하던 동안 뒤 링크로 § 를 밝혔다
    // (2026-12-12 #120 돌연변이 · Claude 8차 리뷰 오라클 18꼴, GitHub 은 항목 안 헤딩이라 링크가 아니다).
    id: '146l152 인용 안 인용 항목의 setext 밑줄 뒤 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >   ===' + NL + '[참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // 표지 사이 공백 넷(표지 뒤 한 칸 + 들여쓰기 세 칸)도 표지다 — 146l135 의 끝 (2026-12-12 #120 돌연변이, GitHub 은 한 링크).
    id: '146l153 표지 사이 공백이 넷인 인용 안 끊긴 링크를 찾는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> 가' + NL + '> >    > 나' + NL + '[가' + NL + '> > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 공백이 다섯이면 들여 쓴 코드다 — 표지로 세면 코드 뒤 새 인용까지 이은 링크로 헛경보였다 (2026-12-12 #120 돌연변이,
    // GitHub 은 코드 블록과 새 인용이라 링크가 아니다).
    id: '146l154 표지 사이 공백이 다섯이면 표지로 세지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> 가' + NL + '> >     > 나' + NL + '[가' + NL + '> > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 붙은 표지만 세는 것은 기억한 항목과 같은 깊이일 때뿐이다 — 더 깊은 줄은 공백 너머 표지까지 센다
    // (2026-12-12 #120 돌연변이, GitHub 은 넷째 인용 안 한 링크로 그린다).
    id: '146l155 인용 안 항목보다 깊은 줄의 공백 너머 표지를 센다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> > >   > 나' + NL + '[가' + NL + '> > 다](nope.md) 를 본다.' + NL),
  },
  {
    // joinNext 는 그 줄에서만 쓴다 — 문단을 끊지 못한 들여 쓴 `>` 줄 뒤에 남으면 다음 줄이 연 문단을 앞 문단에 이어
    // 링크로 헛경보였다 (2026-12-12 #120 돌연변이, GitHub 은 새 목록이라 링크가 아니다).
    id: '146l156 joinNext 가 다음 줄로 넘어가지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - > 가' + NL + '>     > [나' + NL + '- 다' + NL + '  라](nope.md) 를 본다.' + NL),
  },
  {
    // 같은 깊이의 인용 줄이어도 첫 표지의 자리가 다르면(항목 글 칸 안의 `>` 뒤 `> > 글`) GitHub 은 항목을 닫고 새 인용을 연다 —
    // 잇던 동안 그 너머로 맺은 링크로 § 를 밝혔다 (2026-12-12 #120 항목 게으른 줄 격자 1,770꼴, GitHub 은 항목 안 헤딩 뒤 새 인용).
    id: '146l157 항목 안 인용 뒤 자리가 다른 인용 줄로 맺은 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - > - 가' + NL + '>   >   -' + NL + '>   >   [참고 §1' + NL + '> > 라](plan.md) 를 본다.' + NL),
  },
  {
    // approx 로 이은 줄(joinNext)이 문단 글 꼴이 아니어도(깊이 들여 쓴 줄) 그 문단의 이음일 수 있다 — 기억을 버리던 동안 뒤 줄을
    // 끊어 끊긴 링크를 놓쳤다 (2026-12-12 #120 항목 게으른 줄 격자, GitHub 은 항목 안 한 링크로 그린다).
    id: '146l158 approx 로 이은 깊이 들여 쓴 줄 너머 끊긴 링크를 찾는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - > - 가 [가' + NL + '>   >       다' + NL + '>   >   라](nope.md) 를 본다.' + NL),
  },
  {
    // runs 는 빈 줄에서 멈춘다 — 넘어 이으면 빈 줄 뒤 문단의 링크로 밝힌 § 가 헛경보였다 (2026-12-12 #120 돌연변이, GitHub 은 링크).
    id: '146l159 흉내 표 뒤 빈 줄 너머 링크로 밝힌 § 는 그 파일의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> |-|' + NL + '' + NL + '[참고 §1' + NL + '나](plan.md) 를 본다.' + NL),
  },
  {
    // approx 로 이은 줄이라도 빈 인용 줄이면 기억하지 않는다 — 기억하면 그 너머 줄까지 이어 링크로 헛경보였다
    // (2026-12-12 #120 돌연변이, GitHub 은 빈 줄로 문단이 갈려 링크가 아니다).
    id: '146l160 approx 로 이은 빈 인용 줄 너머를 잇지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - > [가' + NL + '>   >' + NL + '>   > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 글 칸 안의 끊지 못하는 HTML(`<a>`)은 그 문단의 이음이다 — approx 로 치면 뒤 링크로 밝힌 § 가 헛경보였다
    // (2026-12-12 #120 돌연변이, GitHub 은 항목 안 한 문단의 링크로 그린다).
    id: '146l161 인용 안 인용 항목 글 칸 안 HTML 줄 뒤 링크로 밝힌 § 는 그 파일의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >   <a>' + NL + '> >   [참고 §1' + NL + '> >   나](plan.md) 를 본다.' + NL),
  },
  {
    // 항목이 아닌 인용 안 인용 문단의 같은 깊이 `<a>` 도 이음이다 — 게으른 자리가 아니다 (2026-12-12 #120 돌연변이).
    id: '146l162 인용 안 인용 문단의 HTML 줄 뒤 링크로 밝힌 § 는 그 파일의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> > <a>' + NL + '> > [참고 §1' + NL + '> > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 게으른 자리의 `<a>` 는 GitHub 이 HTML 블록을 연다 — 그 블록은 빈 줄까지 뒤 `> - 글` 을 삼키고, `>` 없는 줄에서 인용과 같이
    // 닫힌다. 그 줄에서 확실한 새 문단을 열던 동안 그 너머로 맺은 링크로 § 를 밝혔다 (2026-12-12 #120 목록 줄 격자 12,096꼴, GitHub 은 링크가 아니다).
    id: '146l163 게으른 HTML 줄 뒤 항목 줄 너머 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> <a>' + NL + '> - 항목' + NL + '[참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // 같은 부류 — 인용 안 목록 뒤 흉내 인용 안 인용의 `<div>` 도 빈 줄까지 간다 (2026-12-12 #120 목록 줄 격자).
    id: '146l163b 흉내 인용 안 인용 HTML 블록 속 항목 줄 너머 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> > <div>' + NL + '> > - 항목' + NL + '[참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // 흉내 표 뒤 runs 가 `<a>` 를 이으면 그 뒤는 빈 줄에서만 멈춘다 — 표가 아니면 그 줄이 연 HTML 블록이 뒤 항목 줄을 삼킨다.
    // 항목 줄에서 멈추면 그 너머로 맺은 링크로 § 를 밝힌다 (2026-12-12 #120 Grok 9차 리뷰 뒤, GitHub 은 링크가 아니다).
    id: '146l163c 흉내 표 뒤 HTML 줄을 이은 runs 는 항목 줄에서 멈추지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> |-|' + NL + '> <a>' + NL + '> - 항목' + NL + '[참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // runs 는 문단을 끊는 목록 줄에서 멈춘다 — 표였든 문단이었든 새 목록이다. 넘어 이으면 그 목록 문단의 링크로 밝힌 § 가
    // 헛경보였다 (2026-12-12 #120 Grok 9차 리뷰 MINOR, GitHub 은 항목 안 한 링크로 그린다. main 은 운다).
    id: '146l164 흉내 표 뒤 목록 줄 너머 링크로 밝힌 § 는 그 파일의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> |-|' + NL + '- 항목' + NL + '[참고 §1' + NL + '나](plan.md) 를 본다.' + NL),
  },
  {
    // 146l163 의 부류 — 흉내 인용 안 인용 줄의 `<a>` 도 HTML 블록을 열 수 있다. 그 뒤 `> > - 글` 을 확실한 항목 문단으로 열던 동안
    // § 를 밝혔다 (2026-12-12 #120 Claude 9차 리뷰 MAJOR-1, GitHub 은 블록 안 글자다. main 은 운다).
    id: '146l163d 흉내 인용 안 인용 HTML 줄 뒤 항목 줄에서 연 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> 가' + NL + '> > <a>' + NL + '> > - [참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // 같은 부류 — 게으른 `<a>` 뒤 `> > 글` 도 블록 안이다 (Claude 9차 리뷰 MAJOR-1, GitHub 은 날것 그대로다).
    id: '146l163e 게으른 HTML 줄 뒤 인용 안 인용 줄에서 연 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> <a>' + NL + '> > [참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // 같은 부류의 코드 스팬 — 블록 안의 백틱은 글자다 (Claude 9차 리뷰 MAJOR-1).
    id: '146l163f 게으른 HTML 줄 뒤 백틱 § 를 숨기지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> <a>' + NL + '> > `§1 가' + NL + '> 나` 를 본다.' + NL),
  },
  {
    // 표지 사이 들여쓰기는 칸으로 센다 — `> > ⇥>` 의 둘째 표지 뒤 공백·탭은 표지 몫 한 칸 + 들여쓰기 네 칸이라 그 `>` 는 표지가
    // 아니라 앞 문단의 이음 글이다. 글자로 세어 셋째 인용을 열던 동안 § 를 밝혔다 (2026-12-12 #120 Claude 9차 리뷰 MAJOR-2, GitHub 은 맨 § 다. main 은 운다).
    id: '146l165 표지 뒤 탭 너머 `>` 를 표지로 세지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> > \t> [참고 §1' + NL + '> > > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 146l165 의 짝 — `> ⇥>` 의 탭은 두 칸 들여쓰기라 그 `>` 는 안쪽 인용 표지다. 공백 뒤 탭의 칸을 잃던 동안 이음 글로 읽어
    // 그 인용의 끊긴 링크를 놓쳤다 (2026-12-12 #120 Claude 9차 리뷰, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l165b 공백 뒤 탭 너머 `>` 를 안쪽 인용 표지로 센다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> 가' + NL + '> \t> [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 탭은 다음 4 의 배수 칸까지다 — `> > > ⇥>` 의 탭은 6 열에서 8 열까지 두 칸이라 그 `>` 는 넷째 표지다. 탭을 늘 네 칸으로 세면
    // 이음 글로 읽어 그 인용의 끊긴 링크를 놓쳤다 (2026-12-12 #120 돌연변이 · Claude 9차 리뷰 오라클, GitHub 은 한 링크다).
    id: '146l165c 표지 뒤 탭을 탭 자리까지로 센다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> > > \t> [가' + NL + '> > > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 붙은 표지만 세는 것은 바로 앞 줄까지 이어 온 항목 기억일 때뿐이다 — 파일 앞쪽의 묵은 항목 기억이 표지 세기를 바꿔 끊긴
    // 링크를 놓쳤다 (2026-12-12 #120 Claude 9차 리뷰 MINOR-3, GitHub 은 한 링크다).
    id: '146l166 앞 문단의 묵은 항목 기억이 표지 세기를 바꾸지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '' + NL + '본문.' + NL + '' + NL + '> 가' + NL + '> >    > 나' + NL + '[가' + NL + '> > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 인용 안 인용 항목의 게으른 `<a>` 도 HTML 블록을 열 수 있다 — 흉내 인용 기억이 끊기는 자리와 approx 줄 뒤 두 곳이 runs 를
    // 빈 줄까지 잇는다. 둘 다 없던 돌연변이에서 게으른 줄에서 연 링크로 § 를 밝혔다 (2026-12-12 #120 Claude 9차 리뷰 MINOR-4,
    // GitHub 은 링크가 아니다).
    id: '146l167 인용 안 인용 항목의 게으른 HTML 줄 뒤 게으른 줄에서 연 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> > <a>' + NL + '[참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // runs 는 `>` 만 있는 줄(인용 안 빈 줄)에서도 멈춘다 — 넘어 이으면 그 뒤 문단의 링크로 밝힌 § 가 헛경보였다
    // (2026-12-12 #120 Claude 9차 리뷰 NIT-5, GitHub 은 링크로 그린다).
    id: '146l168 흉내 표 뒤 빈 인용 줄 너머 링크로 밝힌 § 는 그 파일의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> |-|' + NL + '>' + NL + '> [참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // HTML 블록이 열렸을 수 있는 줄 뒤는 빈 줄에서만 멈춘다 — 그 뒤 첫 줄 너머의 항목 줄에서 멈추면 그 줄부터 확실한 문단을
    // 열어 § 를 밝혔다 (2026-12-12 #120 돌연변이, GitHub 은 블록이 빈 줄까지 삼켜 링크가 아니다).
    id: '146l169 게으른 HTML 줄 뒤 둘째 줄 너머 항목 줄에서도 멈추지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> <a>' + NL + '> 다' + NL + '> - 항목' + NL + '[참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // 그 줄에서 닫힌 HTML(`<!-- … -->`)은 뒤를 삼키지 않는다 — 빈 줄까지 이으면 뒤 항목 문단의 링크로 밝힌 § 가 헛경보였다
    // (2026-12-12 #120 돌연변이, GitHub 은 항목 안 한 링크로 그린다).
    id: '146l170 흉내 인용 안 인용의 닫힌 HTML 줄 뒤 링크로 밝힌 § 는 그 파일의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> > <!-- x -->' + NL + '> > - 항목' + NL + '> > [참고 §1' + NL + '> > 나](plan.md) 를 본다.' + NL),
  },
  {
    // HTML 블록이 열렸을 수 있는 줄 뒤를 이을 때는 그 줄의 문단 번호에 잇는다 — 뒤 줄의 번호(빈 항목이면 0)로 이으면 그 너머
    // 링크가 갈려 끊긴 링크를 놓쳤다 (2026-12-12 #120 돌연변이, GitHub 은 빈 항목 뒤 문단의 한 링크로 그린다).
    id: '146l171 게으른 HTML 줄 뒤 빈 항목 너머 끊긴 링크를 찾는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> <a>' + NL + '-' + NL + '[가' + NL + '나](nope.md) 를 본다.' + NL),
  },
  {
    // runs 가 HTML 줄을 이으면 그 뒤는 빈 줄에서만 멈춘다 — 항목 줄에서 멈추면 그 줄을 위 판정의 HTML 로 돌려 그 너머 링크가
    // 갈렸다 (2026-12-12 #120 돌연변이, GitHub 은 다음 항목 안 한 링크로 그린다).
    id: '146l172 인용 안 목록 뒤 HTML 줄을 이은 runs 너머 끊긴 링크를 찾는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   <div>' + NL + '> - 항목 [가' + NL + '나](nope.md) 를 본다.' + NL),
  },
  {
    // CRLF 파일에서도 같다 — 줄 끝 `\r` 이 붙은 `<a>\r` 을 HTML 블록으로 보지 못해 146l163 의 고침이 듣지 않았다
    // (2026-12-12 #120 Claude 10차 리뷰 MAJOR-1, GitHub 은 링크가 아니다. 하네스의 NL 은 LF 라 따로 둔다).
    id: '146l163r CRLF 줄의 게으른 HTML 줄 뒤 항목 줄 너머 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', CRLF + '> - 가' + CRLF + '> <a>' + CRLF + '> - 항목' + CRLF + '[참고 §1' + CRLF + '> 나](plan.md) 를 본다.' + CRLF),
  },
  {
    // 표지 뒤 탭이 두 칸이면 `<div>` 는 HTML 블록이다 — 글자로 떼어 탭이 남던 동안 그 머리를 놓쳐 뒤 항목 줄을 확실한 문단으로
    // 열었다 (2026-12-12 #120 Grok 10차 리뷰 MAJOR-1, GitHub 은 블록 안 글자다. main 은 운다).
    id: '146l173 표지 뒤 탭으로 들여 쓴 HTML 줄 뒤 항목 줄 너머 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> > > \t<div>' + NL + '> > > - 항목' + NL + '[참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // `> >⇥# 글` 의 탭은 표지 몫 한 칸이라 그 줄은 헤딩이다 — 탭 든 항목 줄을 approx 로 잇던 탭 규칙(지웠다)이 맨 문단 기억을
    // 두던 동안 다음 줄을 반드시 이어 § 를 밝혔다 (2026-12-12 #120 Grok 10차 리뷰 MAJOR-2, GitHub 은 <h1> 뒤 문단이다. main 은 운다).
    id: '146l174 표지 뒤 탭 헤딩 뒤 줄로 맺은 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >\t# [참고 §1' + NL + '> > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 인용 안 항목의 몸에 든 깊은 인용 뒤, 항목 밖 자리의 얕은 `> > 글` 은 게으른 이음이 아니라 새 인용이다 — 첫 표지 자리를
    // 보지 않고 잇던 동안 § 를 밝혔다 (2026-12-12 #120 탭 격자, GitHub 은 링크가 아니다. main 은 운다).
    id: '146l175 인용 안 항목 몸의 깊은 인용 뒤 항목 밖 얕은 줄로 맺은 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   > > - [참고 §1' + NL + '> > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 146l175 의 탭 꼴 — 첫 표지 자리를 글자 수로 견주던 동안 `>⇥` 와 `> `(네 칸과 두 칸)를 같은 자리로 보았다
    // (2026-12-12 #120 탭 격자, GitHub 은 링크가 아니다).
    id: '146l175b 첫 표지 자리를 칸으로 견준다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>\t> > - [참고 §1' + NL + '> > 나](plan.md) 를 본다.' + NL),
  },
  {
    // `> > - 가` 뒤 `>⇥>⇥> 글` 의 둘째 표지는 4 열이라 항목 몸 안이고 `> > > 글` 의 것은 2 열이라 항목 밖이다 — 표지 자리를
    // 글자 수로 견주던 동안 둘 다 둘째 글자 뒤라 같은 인용으로 이어 § 를 밝혔다 (2026-12-12 #120 탭 격자, GitHub 은 링크가 아니다. main 은 운다).
    id: '146l176 둘째 표지 자리가 칸으로 다른 같은 깊이 줄로 맺은 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '>\t>\t> [참고 §1' + NL + '> > > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 붙은 표지 뒤 공백이 항목의 몸 칸에 못 미치면 그 뒤 `>` 는 항목 밖의 새 인용 표지다 — 붙은 표지만 세던 동안 그 인용을
    // 끊어 끊긴 링크를 놓쳤다 (2026-12-12 #120 탭 격자, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l177 항목 몸 칸에 못 미친 들여쓰기 뒤 표지를 센다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > 1. 가' + NL + '> >   > [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 표지 몫 탭의 남는 칸도 몸의 들여쓰기다 — `>  >⇥ > [가` 의 `>` 는 네 칸 들여 쓴 이음 글이다. 그 칸을 잃던 동안 표지로
    // 읽어 링크를 갈랐다 (2026-12-12 #120 Claude 10차 리뷰 MAJOR-3, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l178 표지 몫 탭의 남는 칸을 몸 들여쓰기로 센다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '>  >\t > [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 같은 부류 — `> > > ⇥[가` 의 탭은 6 열에서 8 열까지 두 칸이라 글이다. 남은 탭을 0 열부터 재어 네 칸 코드로 보던 동안 링크를 놓쳤다
    // (Claude 10차 리뷰 MAJOR-3, GitHub 은 한 링크다).
    id: '146l178b 표지 뒤 탭을 그 칸에서 센다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > > \t[가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 같은 부류의 반대쪽 — `> >  ⇥[가` 는 네 칸 들여 쓴 코드라 그 뒤 줄의 § 는 링크 밖 맨 § 다 (Claude 10차 리뷰 MAJOR-3,
    // GitHub 은 <pre> 뒤 문단이다).
    id: '146l178c 표지 뒤 공백·탭이 네 칸이면 코드다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> >  \t[가' + NL + '> §1 나](plan.md) 를 본다.' + NL),
  },
  {
    // 항목 안 펜스 뒤 탭 든 줄에서 게이트가 죽지 않는다 — 탭 규칙(지웠다)이 inner 없이 이은 줄에서 펜스 닫힘을 보다 죽었다
    // (2026-12-12 #120 Claude 10차 리뷰 MAJOR-4, GitHub 은 그대로 그린다).
    id: '146l179 항목 안 펜스 뒤 탭 든 줄에서 죽지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - ```' + NL + '> >\tx' + NL),
  },
  {
    // HTML 블록 안의 더 깊은 표지만 있는 줄(`> >`)은 빈 줄이 아니라 블록 안 글이다 — runs 가 거기서 멈추던 동안 그 너머를
    // 확실한 문단으로 열어 § 를 밝혔다 (2026-12-12 #120 Claude 10차 리뷰 MAJOR-2, GitHub 은 블록 안 글자다. main 은 운다).
    id: '146l180 게으른 HTML 줄 뒤 깊은 빈 인용 줄 너머 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> <a>' + NL + '> >' + NL + '> > [참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // approx 로 이은 줄 뒤는 그 문단인지 모른다 — 항목 밖 새 인용일 수 있는 얕은 `> > [글`(approx) 뒤, 처음 자리로 돌아온
    // `>   > > 글` 을 맨 문단 기억에 확실히 잇던 동안 § 를 밝혔다 (2026-12-12 #120 Grok 10차 리뷰 MAJOR-2 의 부류, GitHub 은 링크가 아니다).
    id: '146l181 approx 로 이은 얕은 줄에서 연 링크로 처음 자리 줄에서 맺어도 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   > > - 나' + NL + '> > [참고 §1' + NL + '>   > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // HTML 줄과 같은 깊이의 표지만 있는 줄(`>`)은 빈 줄이다 — runs 가 그 너머까지 번지면 맺은 링크를 모르는 것으로 보아
    // 헛경보다 (2026-12-12 #120 돌연변이 시험 HD-lt·HD-pre0, GitHub 은 링크다).
    id: '146l182 게으른 HTML 줄 뒤 같은 깊이 빈 인용 줄 너머 링크는 확실하다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> <a>' + NL + '>' + NL + '> [참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // 같은 부류의 두 겹 꼴 — 두 겹 컨테이너 안에서 연 HTML 줄의 깊이를 재지 않으면(0 으로 두면) `> >` 를 블록 안으로 보아 헛경보다
    // (2026-12-12 #120 돌연변이 시험 HD-lt·HD-gq0, GitHub 은 링크다).
    id: '146l183 두 겹 안 HTML 줄 뒤 같은 깊이 빈 인용 줄 너머 링크는 확실하다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> > <div>' + NL + '> >' + NL + '> > [참고 §1' + NL + '> > 나](plan.md) 를 본다.' + NL),
  },
  {
    // runs 가 지나다 HTML 줄을 만나면 그 줄의 깊이로 빈 줄을 잰다 — 처음 깊이(흉내 표 뒤 0)를 두면 `>` 를 블록 안으로 보아
    // 헛경보다 (2026-12-12 #120 돌연변이 시험 HD-lt·HD-noupdate, GitHub 은 링크다).
    id: '146l184 runs 가 지나며 만난 HTML 줄의 깊이로 빈 줄을 잰다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> |-|' + NL + '> <a>' + NL + '>' + NL + '> [참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // 붙은 표지인지 가르는 항목 몸 칸은 그 줄의 칸에서 센다 — 0 열부터 세면 탭 뒤 공백이 몸 칸에 닿은 것으로 보아 항목 밖
    // 새 인용 표지를 놓치고 끊긴 링크를 놓쳤다 (2026-12-12 #120 돌연변이 시험 IB-col0, GitHub 은 한 링크다).
    id: '146l185 항목 몸 칸을 그 줄의 칸에서 잰다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '>  > 1.  가' + NL + '>  > \t> [가' + NL + '>  > > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 더 깊은 표지 앞 공백만 다른 같은 인용은 잇는다 — 표지마다의 칸을 견주던 동안 `> > > ⇥> 글` 뒤 `> > > > 글` 을 끊어
    // 헛경보였다 (2026-12-12 #120 돌연변이 시험, GitHub 은 링크다. main 은 운다).
    id: '146l186 더 깊은 표지 앞 공백만 다른 같은 인용 줄로 맺은 링크는 확실하다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> > > \t> [참고 §1' + NL + '> > > > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 항목 안 펜스 뒤 항목 몸으로 든 더 깊은 줄에서 게이트가 죽지 않는다 — 그 줄(deepIn)은 inner 가 없는데 펜스 닫힘을 보다 죽었다
    // (2026-12-12 #120 Claude 11차 리뷰 프로토타입 실측, GitHub 은 펜스 안 글자다).
    id: '146l187 항목 안 펜스 뒤 몸으로 든 더 깊은 줄에서 죽지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - ```' + NL + '>\t>\t> x' + NL),
  },
  {
    // 붙은 표지 뒤 탭의 남는 칸도 항목 몸 들여쓰기다 — `>>⇥ > [글` 의 `>` 는 항목 몸 안 인용이고 `>> > 글` 의 것은 항목 밖이다.
    // 그 칸을 버리던 동안 둘을 첫 표지 자리만으로 같은 인용으로 이어 § 를 밝혔다 (2026-12-12 #120 Claude 11차 리뷰 MAJOR-1, GitHub 은 링크가 아니다. main 은 운다).
    id: '146l188 붙은 표지 뒤 탭의 남는 칸을 항목 몸 칸으로 센다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '>> - 가' + NL + '>>\t > [참고 §1' + NL + '>> > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 146l188 의 들여 쓴 꼴 (Claude 11차 리뷰 MAJOR-1, GitHub 은 링크가 아니다).
    id: '146l188b 들여 쓴 붙은 표지 뒤 탭의 남는 칸도 센다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '>    > - 가' + NL + '>    >\t > [참고 §1' + NL + '>    > > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 붙은 표지 뒤 탭의 남는 칸까지 세어야 `>   >⇥ > 글` 이 항목 몸 안 인용인 줄 안다 — 그 칸을 버리면 앞 항목 문단에 approx 로 이어
    // 그 너머를 링크로 보아 헛경보다 (2026-12-12 #120 돌연변이 시험 IB-old, GitHub 은 항목 안 인용이라 링크가 아니다. main 은 운다).
    id: '146l188c 항목 몸 안 인용 줄은 앞 항목 문단에 잇지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - [가' + NL + '>   >\t > 나](nope.md) 는 글자다.' + NL),
  },
  {
    // 항목 몸 안의 `>` 도 인용이다 — `- > - 가` 뒤 `⇥>⇥> 글` 은 탭으로 시작한 항목 안 인용 줄이다. 원 줄을 보고 인용이 끝났다고
    // qList 를 끄던 동안 첫 표지 자리 비교가 꺼져 § 를 밝혔다 (2026-12-12 #120 Claude 11차 리뷰 MAJOR-2, GitHub 은 링크가 아니다. main 은 운다).
    id: '146l189 탭으로 시작한 항목 안 인용 줄도 인용 안 목록 뒤다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > - 가' + NL + '\t>\t> [참고 §1' + NL + '  > > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 항목 기억 바로 뒤의 더 깊은 줄에서 첫 더한 표지가 항목 몸 칸 안이면 항목 몸 안 인용이다 — 앞 줄의 문단을 이을 수 있다.
    // 새 블록으로 끊던 동안 끊긴 링크를 놓쳤다 (2026-12-12 #120 Claude 11차 리뷰 MAJOR-4, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l190 항목 몸으로 든 더 깊은 줄로 맺은 링크도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >   > [가' + NL + '>\t>\t> 나](nope.md) 를 본다.' + NL),
  },
  {
    // deepIn 줄은 approx 로 잇는다 — 확실히 잇던 돌연변이는 항목 문단(`> > [참고 §1` 은 게으른 이음) 뒤 항목 몸 안 인용 줄을 같은
    // 문단으로 보아 § 를 밝혔다 (2026-12-12 #120 돌연변이 시험 DI-noapprox, GitHub 은 항목 안 인용이 끊어 링크가 아니다).
    id: '146l190b 항목 몸으로 든 더 깊은 줄은 확실히 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> > [참고 §1' + NL + '>\t>\t> 나](plan.md) 를 본다.' + NL),
  },
  {
    // 같은 돌연변이의 링크 쪽 — 항목 몸 안 인용 뒤 `> >   > 글` 은 그 인용의 이음이다 (2026-12-12 #120 돌연변이 시험 DI-noapprox,
    // GitHub 은 한 링크다).
    id: '146l190c 항목 몸 안 인용의 이음 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '>\t>\t> [가' + NL + '> >   > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 표지 뒤 탭은 그 줄의 칸에서 센다 — `>> -⇥[가` 의 탭은 4 열에서 8 열까지 네 칸이라 몸은 8 열이고, 뒤 줄 `>>     > 나` 의
    // `>`(7 열)는 몸에 못 미쳐 이음 글이다. rest 의 0 열부터 세어 세 칸으로 보던 동안 몸을 7 열에 두고 그 `>` 를 항목 몸 안 인용으로 읽어 링크를
    // 놓쳤다 (2026-12-12 #120 Claude 11차 리뷰 MAJOR-5 · Grok 12차 리뷰 NIT, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l191 항목 표지 뒤 탭을 그 줄의 칸에서 센다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> 가' + NL + '>> -\t[가' + NL + '>>     > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 146l191 의 들여 쓴 꼴 — `>   > -⇥[가` 의 탭은 7 열에서 8 열까지 한 칸이라 몸은 8 열이고, 뒤 줄의 `#` 은 몸 안 네 칸 들여 쓴
    // 이음 글이다. 세 칸으로 보던 동안 몸을 10 열에 두고 `  # 나` 를 제목으로 읽어 링크를 놓쳤다 (Claude 11차 리뷰 MAJOR-5, GitHub 은 한 링크다).
    id: '146l191b 들여 쓴 인용 안 항목 표지 뒤 탭도 그 줄의 칸에서 센다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> 가' + NL + '>   > -\t[가' + NL + '>   >       # 나](nope.md) 를 본다.' + NL),
  },
  {
    // 인용 안 항목 몸으로 들여 쓴 `>      <div>` 는 HTML 블록이다 — 인용 몸으로 다섯 칸이라 코드로 보던 동안 그 블록이 삼킨 항목 줄을
    // 확실한 문단으로 열어 § 를 밝혔다 (2026-12-12 #120 Claude 11차 리뷰 MAJOR-6, GitHub 은 블록 안 글자다. main 은 운다).
    id: '146l192 항목 몸으로 들여 쓴 HTML 줄 뒤 항목 줄 너머 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>      <div>' + NL + '>   - [참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // 146l192 의 항목 안 인용 꼴 (2026-12-12 #120 Claude 11차 리뷰 MAJOR-6 의 부류, GitHub 은 블록 안 글자다. main 은 운다).
    id: '146l192b 항목 안 인용 속 항목 몸으로 들여 쓴 HTML 줄도 같다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > - 가' + NL + '  >      <div>' + NL + '  >   - [참고 §1' + NL + '  > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 몸이 빈 줄만 빈 줄이다 — `>     >` 의 둘째 `>` 는 네 칸 들여 쓴 글이라 HTML 블록 안 글이다. 표지만 있어 보이는 줄에서 runs 를
    // 멈추던 동안 그 너머를 확실한 문단으로 열어 § 를 밝혔다 (2026-12-12 #120 Claude 11차 리뷰 MAJOR-3, GitHub 은 블록 안 글자다. main 은 운다).
    id: '146l193 HTML 줄 뒤 들여 쓴 `>` 줄에서 runs 를 멈추지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> <a>' + NL + '>     >' + NL + '> > [참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // 146l193 의 탭 꼴 (Claude 11차 리뷰 MAJOR-3, GitHub 은 블록 안 글자다).
    id: '146l193b HTML 줄 뒤 탭으로 들여 쓴 `>` 줄에서도 멈추지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> <a>' + NL + '>\t  >' + NL + '> > [참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // 이미 열린 HTML 블록 안의 더 깊은 HTML 줄(`> > <div>`)은 블록 안 글이다 — 빈 줄을 그 깊이로 재던 동안 뒤 `> >` 에서 runs 를
    // 멈춰 § 를 밝혔다 (2026-12-12 #120 Claude 11차 리뷰 MAJOR-3, GitHub 은 블록 안 글자다. main 은 운다).
    id: '146l194 열린 HTML 블록 안의 더 깊은 HTML 줄로 빈 줄 깊이를 올리지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> <a>' + NL + '> > <div>' + NL + '> >' + NL + '> > [참고 §1' + NL + '> 나](plan.md) 를 본다.' + NL),
  },
  {
    // 항목 기억은 그 깊이의 인용 빈 줄을 넘는다 — 기억을 버리던 동안 빈 줄 뒤 항목 몸 안 인용을 항목 밖 인용으로 읽어 다음 줄에
    // 확실히 잇고 § 를 밝혔다 (2026-12-12 #120 Claude 12차 리뷰 MAJOR-C, GitHub 은 항목 안 인용과 항목 밖 인용으로 가른다. main 은 운다).
    id: '146l195 인용 빈 줄 뒤 항목 몸 안 인용은 항목 밖 인용과 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >' + NL + '> >   > [참고 §1' + NL + '> > > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 같은 부류의 링크 쪽 — 빈 줄 뒤 항목 몸 칸으로 들여 쓴 글은 항목 안 새 문단이고 뒤 줄은 그 게으른 이음이다 (Claude 12차 리뷰
    // MAJOR-C, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l195b 인용 빈 줄 뒤 항목 안 새 문단으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >' + NL + '> >     [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 146l195b 의 빈 줄 둘 — 그 사이 빈 줄이 모두 기억의 깊이면 넘는다 (GitHub 은 한 링크다. main 은 잡는다).
    id: '146l195c 인용 빈 줄 둘 뒤 항목 안 새 문단으로 맺은 끊긴 링크도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >' + NL + '> >' + NL + '> >     [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 더 얕은 빈 줄(`>`)은 항목과 안쪽 인용을 닫는다 — 뒤 `> >   > [참고` 는 새 인용이고 다음 줄이 그 이음이라 링크다. 빈 줄의 깊이를
    // 보지 않으면 그 줄을 항목 몸으로 붙여 헛경보를 낸다 (2026-12-12 #120 Claude 12차 리뷰 MAJOR-C 의 경계, GitHub 은 한 링크다).
    id: '146l195d 더 얕은 인용 빈 줄은 항목 기억을 넘기지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '>' + NL + '> >   > [참고 §1' + NL + '> > > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 빈 줄은 항목 안 HTML 블록(6 꼴)을 닫는다 — 그 뒤 항목 몸 안 인용은 항목 밖 인용과 잇지 않는다 (Claude 12차 리뷰 MAJOR-C,
    // GitHub 은 둘로 가른다. main 은 운다).
    id: '146l195e 인용 빈 줄이 닫은 항목 안 HTML 블록 뒤 항목 몸 안 인용도 같다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - <div>' + NL + '> >' + NL + '> >   > [참고 §1' + NL + '> > > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 들여 쓴 코드 항목은 빈 줄을 넘어 이어진다 — 그 뒤 항목 몸 안 인용도 같다 (Claude 12차 리뷰 MAJOR-B·C, GitHub 은 둘로 가른다. main 은 운다).
    id: '146l195f 인용 빈 줄 뒤 들여 쓴 코드 항목의 몸 안 인용도 같다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > -     코드' + NL + '> >' + NL + '> >   > [참고 §1' + NL + '> > > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 더 얕은 빈 줄 뒤의 같은 깊이 빈 줄은 닫힌 항목을 되살리지 않는다 — `>` 가 항목과 안쪽 인용을 닫고 `> >` 는 새 인용을 연다
    // (2026-12-12 #120 섞인 빈 줄 격자, GitHub 은 한 링크다).
    id: '146l195g 더 얕은 빈 줄 뒤 같은 깊이 빈 줄도 항목 기억을 넘기지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '>' + NL + '> >' + NL + '> >   > [참고 §1' + NL + '> > > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 146l195 를 네 칸 들여 쓴 목록 안에 둔 꼴 — 원 줄의 인용 깊이로 빈 줄을 견주던 시안은 그 깊이를 0 으로 재어 빈 줄을 넘기지
    // 못했다 (2026-12-12 #120 네 칸 목록 격자, GitHub 은 항목 안 인용과 항목 밖 인용으로 가른다. main 은 운다).
    id: '146l195h 네 칸 들여 쓴 목록 안에서도 인용 빈 줄 뒤 항목 몸 안 인용은 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- 가' + NL + '  - 나' + NL + '    > > - 다' + NL + '    > >' + NL + '    > >   > [참고 §1' + NL + '    > > > 라](plan.md) 를 본다.' + NL),
  },
  {
    // 146l195h 의 링크 쪽 (GitHub 은 한 링크다. main 은 잡는다).
    id: '146l195i 네 칸 들여 쓴 목록 안 인용 빈 줄 뒤 항목 안 새 문단으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- 가' + NL + '  - 나' + NL + '    > > - 다' + NL + '    > >' + NL + '    > >     [가' + NL + '    > > 라](nope.md) 를 본다.' + NL),
  },
  {
    // 글이 들여 쓴 코드인 항목의 몸 칸은 표지 뒤 한 칸이다 — 코드 몸 칸(col)으로 재던 동안 `> >   > [참고` 를 항목 밖 인용으로 읽어
    // 다음 줄에 확실히 이어 § 를 밝혔다 (2026-12-12 #120 Claude 12차 리뷰 MAJOR-B, GitHub 은 항목 안 인용과 항목 밖 인용으로 가른다. main 은 운다).
    id: '146l196 들여 쓴 코드 항목 뒤 항목 몸 안 인용은 몸 칸으로 잰다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > -     코드' + NL + '> >   > [참고 §1' + NL + '> > > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 닫힌 블록 뒤 항목 몸으로 든 더 깊은 줄은 항목 안 새 인용을 연다 — 기억을 closed 로 두던 동안 다음 게으른 줄을 끊어 끊긴 링크를
    // 놓쳤다 (2026-12-12 #120 Claude 12차 리뷰 MAJOR-A, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l197 닫힌 주석 항목 뒤 항목 몸 안 인용의 게으른 줄로 맺은 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - <!-- 가 -->' + NL + '>\t>\t> [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 146l197 의 닫힌 펜스 꼴 (Claude 12차 리뷰 MAJOR-A, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l197b 닫힌 펜스 항목 뒤 항목 몸 안 인용의 게으른 줄로 맺은 링크도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - ```' + NL + '> >   가' + NL + '> >   ```' + NL + '>\t>\t> [가' + NL + '> >   나](nope.md) 를 본다.' + NL),
  },
  {
    // 하위 항목 뒤 바깥 항목 몸 안 인용 — 하위 항목의 기억만 보던 동안 그 인용을 확실한 새 인용으로 열어 다음 줄에 잇고 § 를 밝혔다
    // (2026-12-12 #120 Claude 12차 리뷰 MAJOR-D, GitHub 은 바깥 항목 안 인용과 항목 밖 인용으로 가른다. main 은 운다).
    id: '146l198 하위 항목 뒤 바깥 항목 몸 안 인용은 확실히 열지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >   - 나' + NL + '> >   > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l198 의 세 단 — 항목 안 새 블록으로 연 하위 항목도 바깥 몸 칸을 잊었다는 것을 물려받는다 (Claude 12차 리뷰 MAJOR-D, GitHub 은 둘로 가른다).
    id: '146l198b 세 단 하위 항목 뒤 바깥 항목 몸 안 인용도 같다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >   - 나' + NL + '> >     - 다' + NL + '> >   > [참고 §1' + NL + '> > > 라](plan.md) 를 본다.' + NL),
  },
  {
    // deepIn 은 기억의 깊이에 있는 표지와 그다음 표지 사이를 잰다 — 첫 두 표지로 재는 돌연변이는 세 겹 인용 안 항목 뒤에서 항목 밖
    // 인용을 항목 몸에 붙여 § 를 밝혔다 (2026-12-12 #120 돌연변이 시험 DI-b0 · Claude 12차 리뷰, GitHub 은 둘로 가른다).
    id: '146l199 세 겹 인용 안 항목 뒤 더 깊은 줄은 그 깊이의 표지로 잰다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > > - 가' + NL + '> > >\t> [참고 §1' + NL + '> > > > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 같은 돌연변이의 링크 쪽 — 항목 몸 안 인용 뒤 탭 든 줄은 그 인용의 이음이다 (DI-b0 · Claude 12차 리뷰, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l199b 세 겹 인용 안 항목 몸 안 인용의 이음 줄로 맺은 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > > - 가' + NL + '> > >   > [가' + NL + '> > >\t> 나](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 안 들여 쓴 코드 뒤 항목 몸으로 든 더 깊은 줄은 코드를 끝내고 새 인용을 연다 — 펜스·HTML 블록처럼 블록 안 글로 보는
    // 돌연변이(C-code-flag · ST-nocode)는 그 링크를 놓쳤다 (2026-12-12 #120 돌연변이 시험, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l200 항목 안 들여 쓴 코드 뒤 항목 몸 안 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > -     코드' + NL + '>\t>\t> [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 안 펜스는 인용 빈 줄을 넘어 이어진다 — 빈 줄에서 펜스를 닫는 돌연변이(BL-closeall · BL-closefence)는 뒤 줄을 펜스 밖
    // 인용으로 읽어 펜스 속 링크 꼴을 끊긴 링크로 울었다 (2026-12-12 #120 돌연변이 시험, GitHub 은 펜스 속 글이다. main 은 운다).
    id: '146l201 항목 안 펜스 속 링크 꼴은 인용 빈 줄 뒤에도 끊긴 링크로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - ```' + NL + '> >' + NL + '>\t>\t> [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 안 HTML 블록(6·7 꼴)은 인용 빈 줄에서 끝난다 — 닫지 않는 돌연변이(BL-keep · BL-nolit · BL-para-only)는 뒤의 항목 몸 안
    // 인용을 HTML 블록 속 글로 읽어 그 링크를 놓쳤다 (2026-12-12 #120 돌연변이 시험, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l202 항목 안 HTML 블록 뒤 인용 빈 줄 너머 항목 몸 안 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - <div>' + NL + '> >' + NL + '>\t>\t> [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 흉내로 이은 항목 문단(wrap) 뒤 인용 빈 줄은 그 문단을 끝낸다 — 끝내지 않는 돌연변이(BL-nowrap)는 뒤 문단을 모르는 이음으로
    // 보아 두 줄 코드 스팬 속 §1 을 맨 § 로 울었다 (2026-12-12 #120 돌연변이 시험, GitHub 은 코드 스팬이다. main 은 운다).
    id: '146l203 흉내로 이은 항목 문단 뒤 인용 빈 줄 다음 두 줄 코드 스팬 속 § 는 맨 § 가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> > <a>' + NL + '> >' + NL + '> > `§1 나' + NL + '다` 를 본다.' + NL),
  },
  {
    // 더 깊은 인용 빈 줄(`> > >`)은 항목을 닫는다 — 깊이를 보지 않고 항목 기억을 넘기는 돌연변이(BL-anydepth)는 뒤 줄을 항목 몸
    // 안 인용으로 읽어 링크의 § 를 울었다 (2026-12-12 #120 돌연변이 시험, GitHub 은 항목 밖 인용 속 한 링크다. main 은 운다).
    id: '146l204 더 깊은 인용 빈 줄 뒤 인용의 링크로는 § 를 밝힌다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> > >' + NL + '>\t>\t> [참고 §1' + NL + '나](plan.md) 를 본다.' + NL),
  },
  {
    // 들여 쓰지 않은 항목 뒤 몸 밖 더 깊은 줄은 확실히 새 인용이다 — 들여쓰기를 보지 않고 바깥 몸을 모르는 것으로 두는
    // 돌연변이(OU-noind)는 그 줄을 approx 로 두어 링크의 § 를 울었다 (2026-12-12 #120 돌연변이 시험, GitHub 은 한 링크다. main 은 운다).
    id: '146l205 들여 쓰지 않은 항목 뒤 몸 밖 더 깊은 인용의 링크로는 § 를 밝힌다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >\t > [참고 §1' + NL + '나](plan.md) 를 본다.' + NL),
  },
  {
    // 들여 쓴 항목 뒤라도 표지 사이가 표지 몫 한 칸뿐인 더 깊은 줄은 어느 항목 몸에도 들지 않아 확실히 새 인용이다 — 그 줄까지
    // 모르는 것으로 두는 돌연변이(OU-d0)는 링크의 § 를 울었다 (2026-12-12 #120 돌연변이 시험, GitHub 은 한 링크다. main 은 운다).
    id: '146l206 들여 쓴 항목 뒤 표지 몫 칸뿐인 더 깊은 인용의 링크로는 § 를 밝힌다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> >  - 가' + NL + '> >\t> [참고 §1' + NL + '> > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 들여 쓴 항목 뒤 바깥 몸을 모르는 더 깊은 줄은 항목 몸 안으로 잇지 않는다 — 잇는 돌연변이(OU-attach)는 그 인용과 다음 줄을
    // 갈라 링크를 놓쳤다 (2026-12-12 #120 돌연변이 시험, GitHub 은 항목 밖 인용 속 한 링크다. main 은 잡는다).
    id: '146l207 들여 쓴 항목 뒤 모르는 더 깊은 인용의 이음 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> >  - 가' + NL + '>\t>\t> [가' + NL + '> > > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 안 들여 쓴 코드의 approx 줄은 코드를 끝내지 않는다 — 항목 몸으로 든 더 깊은 줄이 아닌데도 기억을 문단 이음(wrap)으로
    // 바꾸는 돌연변이(ST-nodeepIn)는 다음 줄을 이어 코드 속 링크 꼴을 끊긴 링크로 울었다 (2026-12-12 #120 돌연변이 시험,
    // GitHub 은 코드다. main 은 운다).
    id: '146l208 항목 안 들여 쓴 코드 속 링크 꼴은 다음 줄과 잇지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - <!-- 가 -->' + NL + '> >       나' + NL + '> >       [가' + NL + '> > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 끝 표시가 있는 HTML 블록(`<!--`)은 인용 빈 줄을 넘어 이어진다 — 빈 줄에서 닫는 돌연변이(BL-closeend)는 뒤 줄을 항목 몸 안
    // 인용으로 이어 주석 속 링크 꼴을 끊긴 링크로 울었다 (2026-12-12 #120 돌연변이 시험, GitHub 은 주석이 뒤를 삼킨다. main 은 운다).
    // 이 주석은 블록 안에서 닫히지 않아 검사 27 이 운다(150 계열) — 끊긴 링크로는 울지 않는지를 absent 로 본다
    id: '146l209 항목 안 닫히지 않은 HTML 주석 속 링크 꼴은 인용 빈 줄 뒤에도 끊긴 링크로 보지 않는다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    absent: ['nope.md'],
    mutate: append('docs/spec.md', NL + '> > - <!--' + NL + '> >' + NL + '> >   > [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // 표지 사이에 목록이 낀 항목 뒤, 그 목록 몸 밖 표지의 빈 줄(`> > >`)은 목록과 항목을 닫는다 — 깊이만 보고 빈 줄 사슬을 잇던
    // 동안 뒤 줄을 닫힌 항목에 붙이고 다음 줄을 끊어 그 끊긴 링크를 놓쳤다 (2026-12-12 #120 Claude 13차 리뷰 MAJOR-1, GitHub 은
    // 한 링크다. main 은 잡는다).
    id: '146l210 표지 사이 목록 몸 밖 표지의 빈 줄 너머 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   > > - 나' + NL + '> > >' + NL + '>   > >   > [다' + NL + '>   > > > 라](nope.md) 를 본다.' + NL),
  },
  {
    // 146l210 의 펜스 꼴 — 펜스도 항목과 함께 닫힌다 (Claude 13차 리뷰 MAJOR-1, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l210b 표지 사이 목록 안 펜스 항목 뒤 몸 밖 표지의 빈 줄 너머 끊긴 링크도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   > > - ```' + NL + '> > >' + NL + '>   > >   > [다' + NL + '>   > > > 라](nope.md) 를 본다.' + NL),
  },
  {
    // 146l210 을 바깥 목록 안에 둔 꼴 (Claude 13차 리뷰 MAJOR-1, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l210c 바깥 목록 안에서도 표지 사이 목록 몸 밖 표지의 빈 줄 너머 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- > - 가' + NL + '  >   > > - 나' + NL + '  > > >' + NL + '  >   > >   > [다' + NL + '  >   > > > 라](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 안 새 블록으로 연 하위 항목은 바깥 몸 칸을 잊지 않는다 — 잊게 하던 동안 네 칸 들여 쓴 하위 항목 뒤 몸 밖 인용을 모르는
    // 것으로 두어 그 링크로 밝힌 § 를 울었다 (2026-12-12 #120 Claude 13차 리뷰, GitHub 은 한 링크다. main 은 운다).
    id: '146l211 네 칸 들여 쓴 하위 항목 뒤 몸 밖 인용의 링크로는 § 를 밝힌다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >     - 나' + NL + '> >  > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 표지가 밀린 빈 줄(` > >`)은 같은 인용이라 항목을 닫지 않는다 — 그 빈 줄 뒤를 항목에 붙이지 않는 시안은 뒤 항목 몸 안
    // 인용을 항목 밖 인용으로 읽어 다음 줄에 확실히 잇고 § 를 밝혔다 (2026-12-12 #120 Claude 13차 리뷰, GitHub 은 항목 안 인용과
    // 항목 밖 인용으로 가른다. main 은 운다).
    id: '146l212 표지가 밀린 인용 빈 줄 뒤에도 항목 몸 안 인용은 항목 밖 인용과 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + ' > >' + NL + '> >   > 나' + NL + '> >' + NL + '> >   > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 몸 밖 표지의 빈 줄로 항목과 함께 닫혔을 수 있는 펜스는 몸을 모르는 것(wrap)으로 둔다 — 펜스로 두는 돌연변이(L-nowrap)는 뒤
    // 줄을 펜스 속 글로 읽어 그 끊긴 링크를 놓쳤다 (2026-12-12 #120 돌연변이 시험, GitHub 은 펜스가 닫히고 한 링크다. main 은 잡는다).
    id: '146l213 표지 사이 목록 안 펜스 항목 뒤 몸 밖 표지의 빈 줄 너머 밀린 표지 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   > > - ```' + NL + '> > >' + NL + '>   > >   > [다' + NL + '> > > 라](nope.md) 를 본다.' + NL),
  },
  {
    // loose 는 그 기억이 사는 동안 남는다 — 표지가 항목 줄과 같은 칸인 뒤 빈 줄에서 지우는 돌연변이(L-nosticky)는 그 뒤 붙인 줄의
    // 다음 줄을 끊어 링크를 놓쳤다 (2026-12-12 #120 돌연변이 시험, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l214 몸 밖 표지의 빈 줄 뒤 같은 칸 빈 줄을 지나도 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   > > - 나' + NL + '> > >' + NL + '>   > >' + NL + '>   > >   > [다' + NL + '> > > > 라](nope.md) 를 본다.' + NL),
  },
  {
    // 표지가 밀린 빈 줄 뒤에도 들여 쓴 코드는 몸을 모르는 것으로 바꾸지 않는다 — 바꾸는 돌연변이(L-code)는 코드 뒤 항목 안 새
    // 문단의 링크를 모르는 이음으로 보아 § 를 울었다 (2026-12-12 #120 돌연변이 시험, GitHub 은 코드 뒤 항목 안 문단의 한 링크다.
    // main 은 운다).
    id: '146l215 표지가 밀린 빈 줄 뒤 코드 항목 안 새 문단의 링크로는 § 를 밝힌다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > -     코드' + NL + ' > >' + NL + '> >     [참고 §1' + NL + '> > 나](plan.md) 를 본다.' + NL),
  },
  {
    // loose 기억은 붙인 줄 바로 뒤의 줄만 몸 칸과 상관없이 붙인다 — 빈 줄 바로 뒤의 줄까지 붙이는 돌연변이(X-anyprev)는 표지가
    // 밀린 빈 줄 뒤 더 깊은 인용의 두 줄 코드 스팬을 모르는 이음으로 보아 § 를 울었다 (2026-12-12 #120 돌연변이 시험, GitHub 은
    // 코드 스팬이다. main 은 운다).
    id: '146l216 표지가 밀린 빈 줄 바로 뒤 더 깊은 인용의 두 줄 코드 스팬 속 § 는 맨 § 가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> 가' + NL + '> > - <a>' + NL + '>  >' + NL + '> > > `§1 나' + NL + '다` 를 본다.' + NL),
  },
  {
    // 표지 자리가 다른 빈 줄을 넘은(loose) 항목 안에 연 새 문단도 loose 다 — 잃던 동안 그 뒤 더 깊은 인용 줄 다음의 줄을 확실히
    // 끊어 그 끊긴 링크를 놓쳤다 (2026-12-12 #120 Claude 14차 리뷰 MAJOR-1, GitHub 은 목록이 닫히고 새 인용 안 한 링크다. main 은 잡는다).
    id: '146l217 몸 밖 표지의 빈 줄 뒤 새 문단 다음 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   > > - 나' + NL + '> > >' + NL + '>   > >   다' + NL + '>   > >   > [라' + NL + '>   > > > 마](nope.md) 를 본다.' + NL),
  },
  {
    // 146l217 의 들여 쓴 코드 꼴 (Claude 14차 리뷰 MAJOR-1, GitHub 은 코드 뒤 한 링크다. main 은 잡는다).
    id: '146l217b 몸 밖 표지의 빈 줄 뒤 들여 쓴 코드 다음 인용으로 맺은 끊긴 링크도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   > > - 나' + NL + '> > >' + NL + '>   > >       다' + NL + '>   > >   > [라' + NL + '>   > > > 마](nope.md) 를 본다.' + NL),
  },
  {
    // loose 항목 안 HTML 블록 뒤 탭 든 더 깊은 줄은 그 블록 안 글일 수 있다 — 새 문단으로 열어 다음 줄과 잇던 동안 링크 꼴로 § 를
    // 밝혔다 (2026-12-12 #120 Claude 14차 리뷰 MAJOR-2, GitHub 은 목록이 닫히고 `<div>` 가 두 줄을 삼켜 맨 § 다. main 은 운다).
    id: '146l218 몸 밖 표지의 빈 줄 뒤 HTML 블록 다음 탭 든 인용 줄의 § 는 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   > > - 나' + NL + '> > >' + NL + '>   > >   <div>' + NL + '>   > >\t> [참고 §1' + NL + '>   > > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 몸이 헤딩인 항목 줄 뒤도 항목 안이다 — 기억을 버리던 동안 항목 안 인용을 항목 밖 인용으로 읽어 다음 줄에 확실히 잇고 § 를
    // 밝혔다 (2026-12-12 #120 Claude 14차 리뷰 MAJOR-3, GitHub 은 항목 안 인용과 항목 밖 인용으로 가른다. main 은 운다).
    id: '146l219 헤딩 뒤 항목 안 인용과 항목 밖 인용은 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >   # 나' + NL + '> >   > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 하위 항목 뒤 바깥 몸 칸의 구분선도 바깥 항목 안이다 (Claude 14차 리뷰 MAJOR-3, GitHub 은 항목 안 구분선 뒤 항목 안 인용이다. main 은 운다).
    id: '146l219b 하위 항목 뒤 구분선 다음 항목 안 인용과 항목 밖 인용은 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >   - 나' + NL + '> >   ***' + NL + '> >   > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 빈 항목 줄 뒤도 항목 안이다 (Claude 14차 리뷰 MAJOR-3, GitHub 은 빈 항목 안 인용이다. main 은 운다).
    id: '146l219c 빈 항목 줄 다음 항목 안 인용과 항목 밖 인용은 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > -' + NL + '> >   > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 하위 항목 뒤 바깥 몸 칸의 HTML 블록도 바깥 항목 안이다 (Claude 14차 리뷰 MAJOR-3, GitHub 은 항목 안 `<div>` 속 인용이다. main 은 운다).
    id: '146l219d 하위 항목 뒤 HTML 블록과 빈 줄 다음 항목 안 인용과 항목 밖 인용은 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >   - 나' + NL + '> >   <div>' + NL + '> >' + NL + '> >   > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 하위 항목 자리의 `-` 는 앞 글을 헤딩으로 만든다 — 그 뒤도 항목 안이다 (Claude 14차 리뷰 MAJOR-3, GitHub 은 setext 헤딩 뒤 항목 안
    // 인용이다. main 은 운다).
    id: '146l219e setext 밑줄 뒤 항목 안 인용과 항목 밖 인용은 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >   -' + NL + '> >' + NL + '> >   > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 빈 항목 바로 뒤의 빈 줄은 항목을 끝낸다 — 빈 줄 사슬로 항목에 붙이던 시안은 그 뒤 인용의 다음 줄을 끊어 그 끊긴 링크를
    // 놓쳤다 (2026-12-12 #120 Claude 14차 리뷰, GitHub 은 빈 항목 뒤 새 인용 안 한 링크다. main 은 잡는다).
    id: '146l220 빈 항목과 빈 줄 뒤 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > -' + NL + '> >' + NL + '> >   > [다' + NL + '> > > 라](nope.md) 를 본다.' + NL),
  },
  {
    // 하위 항목 뒤 바깥 몸 칸에 못 미치는 헤딩은 목록을 닫는다 — 시안 회귀를 막는다 (Claude 14차 리뷰, GitHub 은 목록 밖 헤딩 뒤 한
    // 링크다. main 은 잡는다).
    id: '146l220b 하위 항목 뒤 몸 칸에 못 미치는 헤딩 다음 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >   - 나' + NL + '> >  # 다' + NL + '> >   > [라' + NL + '> > > 마](nope.md) 를 본다.' + NL),
  },
  {
    // 하위 항목 뒤 바깥 몸 칸에 못 미치는 HTML 블록은 목록을 닫고 뒤 줄을 삼킨다 — 시안 회귀를 막는다 (Claude 14차 리뷰, GitHub 은
    // `<div>` 가 두 줄을 삼켜 맨 § 다. main 은 운다).
    id: '146l220c 하위 항목 뒤 몸 칸에 못 미치는 HTML 블록 다음 줄의 § 는 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >   - 나' + NL + '> >  <div>' + NL + '> > > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 바깥 목록 안 항목 줄의 인용(`- > - > [글`) 뒤 들여 쓴 `>` 줄은 그 인용의 이음일 수 있다 — 인용 첫 줄의 `> - > [글` 과 달리
    // 새 블록으로 끊던 동안 그 끊긴 링크를 놓쳤다 (2026-12-12 #120 14차 격자, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l221 바깥 목록 안 항목 줄 인용 뒤 들여 쓴 인용 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- > - > [다' + NL + '  >   > 라](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 줄 인용의 게으른 이음 뒤 더 깊은 줄도 그 문단의 이음이다 — 게으른 줄의 깊이로 기억하고 더 깊은 줄을 끊던 동안 그 끊긴
    // 링크를 놓쳤다 (2026-12-12 #120 14차 격자, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l222 항목 줄 인용의 게으른 이음 뒤 더 깊은 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - > > [다' + NL + '>   > 라' + NL + '>   > > 마](nope.md) 를 본다.' + NL),
  },
  {
    // loose 기억이 HTML 블록이면 그 뒤 탭 든 더 깊은 줄을 블록 안 글로 붙이지 않는다 — 붙이는 돌연변이(LL-attach)는 다음 줄을 끊어
    // 그 끊긴 링크를 놓쳤다 (2026-12-12 #120 돌연변이 시험 · 리뷰어 격자 orc30–orc32, GitHub 은 목록이 닫히고 새 인용 안 한 링크다.
    // main 은 잡는다).
    id: '146l223 표지가 밀린 빈 줄 뒤 HTML 블록 다음 탭 든 인용 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + ' > >' + NL + '> >   <div>' + NL + '> >\t> [다' + NL + '> > 라](nope.md) 를 본다.' + NL),
  },
  {
    // 빈 항목의 몸 칸은 표지 다음 칸이다 — 표지 뒤 공백으로 재는 돌연변이(E-ws)는 `> > 1.` 뒤 두 칸 들여 쓴 인용을 항목 몸으로 붙여
    // 다음 줄을 끊고 그 끊긴 링크를 놓쳤다 (2026-12-12 #120 돌연변이 시험 · 리뷰어 격자 orc33, GitHub 은 빈 항목 뒤 새 인용 안 한
    // 링크다. main 은 잡는다).
    id: '146l224 빈 번호 항목 뒤 몸 칸에 못 미치는 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > 1.' + NL + '> >   > [다' + NL + '> > > 라](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 몸 칸 안의 빈 인용 줄(`> >   >`)도 항목 안이다 — 기억을 버리던 동안 그 뒤 항목 안 인용을 항목 밖 인용으로 읽어 다음 줄에
    // 확실히 잇고 § 를 밝혔다 (2026-12-12 #120 Claude 15차 리뷰 MAJOR-1, GitHub 은 항목 안 인용과 항목 밖 인용으로 가른다. main 은 운다).
    id: '146l225 항목 안 빈 인용 줄 뒤 항목 안 인용과 항목 밖 인용은 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >   >' + NL + '> >   > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l225 의 빈 항목 꼴 (Claude 15차 리뷰 MAJOR-1, GitHub 은 빈 항목 안 인용이다. main 은 운다).
    id: '146l225b 빈 항목 뒤 빈 인용 줄 다음 항목 안 인용과 항목 밖 인용은 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > -' + NL + '> >   >' + NL + '> >   > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 하위 항목의 게으른 줄 뒤 빈 인용 줄도 바깥 항목 안이다 (Claude 15차 리뷰 MAJOR-1, GitHub 은 바깥 항목 안 인용이다. main 은 운다).
    id: '146l225c 하위 항목 게으른 줄과 빈 인용 줄 뒤 항목 안 인용과 항목 밖 인용은 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >   - 나' + NL + '> >  라' + NL + '> >   >' + NL + '> >   > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 항목 몸이 목록을 품은 인용(`> - > - 가`)이면 그 안쪽 항목의 몸 칸을 기억한다 — 기억하지 않던 동안 빈 인용 줄 뒤 항목 안 인용을
    // 항목 밖으로 읽어 § 를 밝혔다 (2026-12-12 #120 Claude 15차 리뷰 MAJOR-2, GitHub 은 안쪽 항목 안 인용과 그 밖 인용으로 가른다. main 은 운다).
    id: '146l226 항목 몸 인용 속 항목의 빈 인용 줄 뒤 항목 안 인용과 항목 밖 인용은 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - > - 가' + NL + '>   >   >' + NL + '>   >   > [참고 §1' + NL + '>   > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l226 의 링크 꼴 — 빈 줄 뒤 안쪽 항목 몸 안 인용을 항목 밖 문단으로 읽어 다음 줄을 끊었다 (Claude 15차 리뷰 MAJOR-2, GitHub 은
    // 한 링크다. main 은 잡는다).
    id: '146l226b 항목 몸 인용 속 항목의 빈 줄 뒤 안쪽 항목 안 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - > - 가' + NL + '>   >' + NL + '>   >     > [다' + NL + '>   >   > 라](nope.md) 를 본다.' + NL),
  },
  {
    // 안쪽 하위 항목 뒤 빈 인용 줄은 몸 칸을 모르는 기억이다 — 바로 뒤의 더 깊은 줄을 끊던 동안 그 끊긴 링크를 놓쳤다 (Claude 15차 리뷰,
    // GitHub 은 바깥 항목 안 인용의 한 링크다. main 은 잡는다).
    id: '146l226c 항목 몸 인용 속 하위 항목과 빈 인용 줄 뒤 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - > - 가' + NL + '>   >   - 나' + NL + '>   >   >' + NL + '>   >     > [다' + NL + '>   >   > 라](nope.md) 를 본다.' + NL),
  },
  {
    // 146l226 의 여러 겹 인용 꼴 (Claude 15차 리뷰 MAJOR-2, GitHub 은 안쪽 항목 안 인용과 그 밖 인용으로 가른다. main 은 운다).
    id: '146l226d 항목 몸 여러 겹 인용 속 항목의 빈 줄 뒤 항목 안 인용과 항목 밖 인용은 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - > > - 가' + NL + '>   > >' + NL + '>   > >   > [참고 §1' + NL + '>   > > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l226 을 바깥 목록 안에 둔 꼴 — 인용 첫 줄 갈래에만 기억을 두던 시안은 이 꼴에서 § 를 밝혔다 (2026-12-12 #120 15차 격자,
    // GitHub 은 안쪽 항목 안 인용과 그 밖 인용으로 가른다. main 은 운다).
    id: '146l227 바깥 목록 안 항목 몸 인용 속 항목의 빈 인용 줄 뒤 항목 안 인용과 항목 밖 인용은 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > - > - 가' + NL + '  >   >   >' + NL + '  >   >   > [참고 §1' + NL + '  >   > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l227 의 링크 꼴 (2026-12-12 #120 15차 격자, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l227b 바깥 목록 안 항목 몸 인용 속 항목의 빈 인용 줄 뒤 안쪽 항목 안 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- > - > - 가' + NL + '  >   >   >' + NL + '  >   >     > [다' + NL + '  >   >   > 라](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 몸 인용을 씨로 넣어도 그 줄 문단 컨테이너의 목록 표시는 둔다 — 잃은 동안 항목 글 칸의 펜스를 열어 GitHub 이 항목과 함께
    // 닫는 그 뒤 줄의 맨 § 를 펜스 안으로 읽었다 (2026-12-12 #120 Grok 16차 리뷰 MAJOR, GitHub 은 항목 밖 문단이다. main 은 운다).
    id: '146l228 항목 몸 인용 씨 뒤 항목 글 칸 펜스 다음 항목 밖 줄의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - > - 가' + NL + '>   ```' + NL + '> §1 을 본다.' + NL),
  },
  {
    // 146l228 을 바깥 목록 안 갈래에 둔 꼴 (2026-12-12 #120 16차 격자 orc45, GitHub 은 항목 밖 문단과 안쪽 인용으로 끊는다. main 은 운다).
    id: '146l228b 바깥 목록 안 항목 몸 인용 씨 뒤 항목 글 칸 펜스 다음 끊긴 링크 글의 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > - > - 가' + NL + '  >   ```' + NL + '  > [참고 §1' + NL + '  >   > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 씨 기억은 씨 인용 칸보다 왼쪽에서 시작하는 인용 줄에 쓰지 않는다 — 그 줄은 가운데 항목 밖 새 인용이다. 쓰던 동안 다음 줄을
    // 끊어 그 끊긴 링크를 놓쳤다 (2026-12-12 #120 Claude 16차 리뷰 MAJOR-A, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l229 항목 몸 인용 씨 칸보다 왼쪽의 인용 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> -  > - 가' + NL + '>   >   > [참고' + NL + '>   > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l229 를 바깥 목록 안 갈래에 두고 표지 사이에 탭을 둔 꼴 (Claude 16차 리뷰 MAJOR-A, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l229b 바깥 목록 안 탭 낀 항목 몸 인용 씨 칸보다 왼쪽의 인용 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- > -\t> - 가' + NL + '  >   >   > [참고' + NL + '  >   > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 몸을 모르는 기억(wrap) 뒤 몸 칸의 펜스 여는 줄은 항목 안 펜스를 연다 — 잇기만 하던 동안 펜스 홀짝이 뒤집혀 그 뒤 링크 첫 줄을
    // 코드로 보았다 (2026-12-12 #120 Claude 16차 리뷰 MAJOR-B, GitHub 은 빈 펜스 뒤 항목 안 한 링크다. main 은 잡는다).
    id: '146l230 항목 몸 인용 뒤 빈 인용 줄을 사이에 둔 펜스 한 쌍 다음 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - > - 가' + NL + '> >   ```' + NL + '> >' + NL + '> >   ```' + NL + '> >   [참고' + NL + '> > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l230 의 번호 항목·`~~~` 꼴 (Claude 16차 리뷰 MAJOR-B, GitHub 은 펜스 뒤 항목 안 한 링크다. main 은 잡는다).
    id: '146l230b 번호 항목 몸 인용 뒤 물결 펜스 한 쌍 다음 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > 1. > - 가' + NL + '> >    ~~~' + NL + '> >    나' + NL + '> >' + NL + '> >    ~~~' + NL + '> >    [참고' + NL + '> > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 씨 칸은 그 줄 컨테이너 몸 칸에서 잰다 — 절대 칸으로 재던 동안 표지를 들여 쓴 줄(`   > > [참고`)의 표지가 씨 칸과 같은 절대 칸에 와
    // 항목 안으로 확실히 잇고 다음 줄을 끊어 그 끊긴 링크를 놓쳤다 (2026-12-13 #120 Grok 18차 리뷰 MAJOR, GitHub 은 항목 밖 인용의 한
    // 링크다. main 은 잡는다).
    id: '146l231 들여 쓴 컨테이너 표지 뒤 씨 칸과 같은 절대 칸 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> -  > - 가' + NL + '   > > [참고' + NL + '> > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l231 의 § 꼴 — 씨 줄의 항목 글에 들여 쓴 표지 줄을 확실히 이어 맨 § 를 밝혔다 (2026-12-13 #120 Grok 18차 리뷰 MAJOR, GitHub 은
    // 항목을 닫고 새 인용을 연다. main 은 운다).
    id: '146l231b 씨 줄 항목 글 뒤 들여 쓴 컨테이너 표지 줄과 맺은 링크 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> -  > - [참고 §1' + NL + '   > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l231 부류를 바깥 목록 안 갈래에 둔 꼴 (2026-12-13 #120 18차 격자 orc46, GitHub 은 둘째 줄을 안쪽 항목 글에 잇고 셋째 줄은 항목 밖
    // 인용으로 끊는다. main 은 운다).
    id: '146l231c 바깥 목록 안 씨 뒤 들여 쓴 컨테이너 표지 줄의 인용과 끊긴 링크 글의 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > -  > - 가' + NL + '  >    > [참고 §1' + NL + '     > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 씨 칸은 같은 컨테이너의 새 기억에만 물려준다 — 목록이 닫힌 뒤 맨 인용(`> > [참고`)의 새 기억에도 옮기던 동안 그 인용 둘째 줄에서 기억을
    // 버려 한 링크를 끊었다 (2026-12-13 #120 Grok 19차 리뷰 MAJOR, GitHub 은 목록 밖 인용의 한 링크다. main 은 잡는다).
    id: '146l232 바깥 목록 안 씨 뒤 목록 밖 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- > -  > - 가' + NL + '> > [참고' + NL + '> > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l232 의 빈 줄 꼴 — 빈 줄은 기억을 지우지 않는다 (Grok 19차 리뷰, GitHub 은 목록 밖 인용의 한 링크다. main 은 잡는다).
    id: '146l232b 바깥 목록 안 씨 뒤 빈 줄 다음 목록 밖 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- > -  > - 가' + NL + '' + NL + '> > [참고' + NL + '> > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 빈 줄로 인용이 닫힌 뒤 같은 칸에 연 새 인용은 씨 기억의 아래가 아니다 — 같은 컨테이너라고 씨 칸을 옮기던 동안 그 인용 둘째 줄에서
    // 기억을 버려 한 링크를 끊었다 (2026-12-13 #120 19차 격자 orc47, GitHub 은 바깥 항목 안 새 인용의 한 링크다. main 은 잡는다).
    id: '146l232c 바깥 목록 안 씨 뒤 빈 줄 다음 같은 칸 새 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- > - > - 가' + NL + '' + NL + '  >   > [참고' + NL + '  > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 인용 안 목록 뒤 빈 인용 줄 다음 네 칸 넘게 들여 쓴 인용 줄은 항목 안 인용의 첫 줄일 수 있다 — 기억 없이 두던 동안 뒤 인용 줄을
    // 새 블록으로 끊어 한 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어 19차 격자, GitHub 은 항목 안 인용의 한 링크다. main 은 잡는다).
    id: '146l233 인용 안 항목 뒤 빈 줄 다음 들여 쓴 인용 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>' + NL + '>      > [참고' + NL + '>   > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l233 의 씨 꼴 — 씨 기억이 남아도 그 줄 뒤에서 끊었다 (19차 격자, GitHub 은 가운데 항목 안 새 인용의 한 링크다. main 은 잡는다).
    id: '146l233b 씨 인용 뒤 빈 줄 다음 들여 쓴 인용 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - > - 가' + NL + '>' + NL + '>      > [참고' + NL + '>   > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l233b 를 바깥 목록 안 갈래에 둔 꼴 (19차 격자, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l233c 바깥 목록 안 씨 인용 뒤 빈 줄 다음 들여 쓴 인용 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '1. > - > - 가' + NL + '   >' + NL + '   >      > [참고' + NL + '   >   > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 씨 문단에 이은 들여 쓴 `>` 줄이 더 깊은 인용을 열었을 수 있다 — 깊이를 그대로 두던 동안 그 뒤 더 깊은 줄을 끊어 한 링크를
    // 놓쳤다 (2026-12-13 #120 Claude 리뷰어 19차 격자, GitHub 은 씨 인용 안 더 깊은 인용의 한 링크다. main 은 잡는다).
    id: '146l234 씨 문단에 이은 더 깊은 인용 줄 뒤 더 깊은 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '>1. > - 가' + NL + '   >     > > 나' + NL + '   >    > [참고' + NL + '  >    > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l234 를 컨테이너 표지를 들여 쓴 씨 줄에 둔 꼴 (19차 격자, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l234b 들여 쓴 씨 줄 뒤 더 깊은 인용 줄과 더 깊은 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '  > - > - 가' + NL + '>     > > 나' + NL + ' >    > [참고' + NL + ' >   > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 인용 안 목록 뒤 흉내 문단의 들여 쓴 `>` 줄은 사이 항목이 그 들여쓰기를 삼켜 새 인용일 수 있다 — 바깥 인용에서 잰 들여쓰기로
    // 이음 글로 읽던 동안 확실히 이어 § 를 밝혔다 (2026-12-13 #120 Claude 리뷰어 19차 격자, GitHub 은 안쪽 항목 글 뒤 새 인용을 열어
    // 맨 §1 이다. main 은 운다).
    id: '146l235 씨 인용 항목 글 뒤 들여 쓴 더 깊은 인용 줄과 맺은 링크 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > - > - 가' + NL + '  >   > [참고 §1' + NL + '  >      > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 몸을 모르는 기억(wrap) 뒤 같은 깊이의 `2.` 줄은 문단을 끊지 못해 이음이다 — 항목 줄을 다 끊던 동안 146l233 꼴의 `2.` 이음에서
    // 한 링크를 놓쳤다 (2026-12-13 #120 Grok 21차 리뷰 MAJOR, GitHub 은 항목 안 인용의 한 링크다. main 은 잡는다).
    id: '146l236 들여 쓴 인용 줄 기억 뒤 2. 이음 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>' + NL + '>      > [참고' + NL + '>   > 2. 나](nope.md) 를 본다.' + NL),
  },
  {
    // 146l235 의 approx 가 맨 문단 기억을 wrap 으로 바꾼 뒤의 `2.` 이음 — 그 줄을 끊던 동안 한 링크를 놓쳤다 (Grok 21차 리뷰 MAJOR,
    // GitHub 은 목록 밖 인용의 한 링크다. main · 34be31c 는 잡는다).
    id: '146l236b 인용 안 목록 뒤 들여 쓴 > 이음 줄 다음 2. 이음 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> > [참고' + NL + '>     > 속' + NL + '> > 2. 나](nope.md) 를 본다.' + NL),
  },
  {
    // 몸을 모르는 기억(wrap) 뒤 더 얕은 `2.` 줄도 문단을 끊지 못하면 이음일 수 있다 — 얕은 갈래가 항목 줄을 다 끊던 동안 들여 쓴
    // 인용 줄 기억(deepGhost) 뒤 `> > 2. 다](nope.md)` 를 끊어 GitHub 이 한 문단으로 그리는 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude
    // 리뷰어 22차 MAJOR-1, a97bcb3 이 낳았고 main 은 잡는다)
    id: '146l237 들여 쓴 인용 줄 기억 뒤 더 얕은 2. 이음 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>' + NL + '>      > > 나' + NL + '> > [참고' + NL + '> > 2. 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l237 을 씨 기억 뒤에 둔 꼴 (22차 MAJOR-1, GitHub 은 항목 밖 인용의 한 링크다. main 은 잡는다).
    id: '146l237b 씨 인용 뒤 들여 쓴 인용 줄 기억 다음 더 얕은 10. 이음 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - > - 가' + NL + '>' + NL + '>    > > 나' + NL + '> > [참고' + NL + '>> 10. 다](nope.md) 를 본다.' + NL),
  },
  {
    // 흉내 문단에 approx 로 이은 들여 쓴 `>` 줄은 그 문단의 기억이 없어도 깊이를 모르는 기억(deep)을 남긴다 — 항목 글의 기억에만 남기던
    // 동안 빈 인용(`>   >`) 뒤 `>     > [참고` 의 다음 줄을 끊어 GitHub 이 항목 안 인용의 한 문단으로 그리는 끊긴 링크를 놓쳤다
    // (2026-12-13 #120 Claude 리뷰어 22차 MAJOR-2, main 은 잡는다)
    id: '146l238 항목 안 빈 인용 줄 뒤 들여 쓴 인용 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   >' + NL + '>     > [참고' + NL + '>   > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l238 의 씨 꼴 — 앞 줄이 항목 글 표시(curItem)를 지운 뒤라 깊이를 모르는 기억을 세우지 않았다 (22차 MAJOR-2, GitHub 은 한
    // 링크다. main 은 잡는다).
    id: '146l238b 씨 인용 항목 글에 이은 줄 뒤 들여 쓴 더 깊은 인용 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - > - 가' + NL + '>   > 나' + NL + '>      > > [참고' + NL + '>    > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 빈 항목의 기억(closed)에 approx 로 이은 줄은 그 항목 안 문단일 수 있다 — 닫힌 채 두던 동안 다음 줄을 끊어 GitHub 이 빈 항목
    // 안 문단의 한 링크로 그리는 끊긴 링크를 놓쳤다 (22차 격자 g3, main 은 잡는다).
    id: '146l238c 빈 항목 기억에 이은 들여 쓴 인용 줄 뒤 이음 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - > - 가' + NL + '>' + NL + '>' + '\t' + '> -' + NL + '>      > [참고' + NL + '>   > 다](nope.md) 를 본다.' + NL),
  },
  {
    // approx 로 이은 줄의 항목 표지가 문단을 끊지 못하면(`2.`) 항목을 열지 않는다 — 그 줄은 앞 문단의 글일 수 있다. 확실한 항목으로
    // 기억하던 동안 다음 `3.` 줄을 새 항목으로 끊어 GitHub 이 한 문단으로 그리는 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어
    // 22차 MAJOR-3, main 은 잡는다)
    id: '146l239 항목 속 인용에 이은 2. 줄 뒤 3. 이음 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - > 가' + NL + '>   > 2. [참고' + NL + '>   > 3. 다](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 기억에 표지 자리가 다른 줄을 approx 로 이은 뒤의 `2.` 줄은 그 항목 밖 문단의 이음일 수 있다 — 항목 기억이라 끊던 동안
    // 그 끊긴 링크를 놓쳤다 (22차 MAJOR-3 의 변형, GitHub 은 항목 밖 새 인용의 한 링크다. main 은 잡는다).
    id: '146l239b 항목 기억에 표지 자리가 다른 줄을 이은 뒤 2. 이음 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - > 가' + NL + '>    > > 1. 나' + NL + '> > > [참고' + NL + '> > > 2. 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l239 를 바깥 목록 안 갈래(`- > - > 가`)에 둔 꼴 — 그 갈래도 항목 몸의 인용 깊이를 적는다 (22차 MAJOR-3, GitHub 은 한 링크다.
    // main 은 잡는다).
    id: '146l239c 바깥 목록 안 항목 속 인용에 이은 2. 줄 뒤 3. 이음 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- > - > 가' + NL + '  >   > 2. [참고' + NL + '  >   > 3. 다](nope.md) 를 본다.' + NL),
  },
  {
    // 흉내 문단에 approx 로 이은 줄이 문단을 끝냈을 수 있으면(`> 2. 나` 는 새 목록일 수 있다) 씨 항목 기억을 믿지 않는다 — 씨 칸으로
    // 그 뒤 인용 줄의 기억을 버리던 동안 다음 줄을 끊어 GitHub 이 한 문단으로 그리는 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어
    // 22차 MAJOR-4, main 은 잡는다)
    id: '146l240 씨 인용 뒤 2. 목록 줄 다음 더 깊은 인용 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - > - 가' + NL + '> 2. 나' + NL + '>   >   > [참고' + NL + '> > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 첫 줄의 인용 안 HTML 블록(`- > > <div>`)도 빈 줄까지 뒤 줄을 삼킨다 — 표지 앞 항목 표지 탓에 원 줄로 HTML 을 알아보지 못해
    // 뒤 줄을 확실히 이어 링크 글 안 § 를 밝혔다 (2026-12-13 #120 Claude 리뷰어 22차 MAJOR-5, GitHub 은 HTML 블록 안 맨 §1 이다. main 은 운다)
    id: '146l241 항목 첫 줄 인용 안 HTML 블록 뒤 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > > <div>' + NL + '  > > > [참고 §1' + NL + '  > > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 인용 안 목록 뒤(qList)의 확실한 문단도 들여 쓴 이음 줄이 문단을 끝냈을 수 있다 — 바깥 인용에서 잰 몸은 사이 항목이 삼키는
    // 들여쓰기를 못 뺀다. 흉내 문단만 보던 동안 `>     > 다](plan.md)` 를 이음 글로 읽어 확실히 잇고 § 를 밝혔다 (2026-12-13 #120 Claude
    // 리뷰어 22차 MAJOR-6, GitHub 은 항목 문단의 맨 §1 다음 새 인용이다. main 은 운다)
    id: '146l242 인용 안 항목 뒤 빈 줄 다음 문단의 들여 쓴 인용 줄 너머 링크 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - > - > 가' + NL + '>' + NL + '>   <a> [참고 §1' + NL + '>     > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l242 를 한 단 항목의 평범한 글 줄에 둔 꼴 (22차 MAJOR-6 의 변형, GitHub 은 맨 §1 이다. main 은 운다).
    id: '146l242b 인용 안 항목 뒤 빈 줄 다음 항목 문단의 들여 쓴 인용 줄 너머 링크 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>' + NL + '>   글 [참고 §1' + NL + '>     > 다](plan.md) 를 본다.' + NL),
  },
  {
    // joinNext 로 이은 줄의 문단을 못 끊는 항목 표지는 그 줄의 인용 깊이가 이어 받을 항목 몸 속 인용 깊이와 같을 때만 글일 수 있다 —
    // 더 깊으면 새 인용을 연 줄이라 진짜 항목이다. 깊이를 보지 않던 시안은 `>   > > -` 의 빈 항목을 잊고 그 안 인용 줄을 확실한 새
    // 문단으로 열어 뒤 줄을 확실히 잇고 § 를 밝혔다 (2026-12-13 #120 23차 첫 시안의 배터리 orc33 · orc39 · orc40, GitHub 은 맨 §1 이다.
    // main 은 운다)
    id: '146l243 항목 글 뒤 새 인용 속 빈 항목 안 인용 너머 링크 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - x' + NL + '>   > > -' + NL + '>   > >   > [참고 §1' + NL + '>   > > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l243 을 글 있는 `2.` 항목에 둔 꼴 (23차 첫 시안의 형제 격자, GitHub 은 맨 §1 이다. main 은 운다).
    id: '146l243b 항목 글 뒤 새 인용 속 2. 항목 안 인용 너머 링크 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - x' + NL + '>   > > 2. 나' + NL + '>   > >    > [참고 §1' + NL + '>   > > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // approx 줄을 건너는 코드 스팬은 링크를 삼키지 않는다 — 흉내로 이은 줄들이 GitHub 에서는 다른 블록이면 그 백틱은 짝을 이루지 않는다.
    // 스팬을 통째로 건너뛰고 안쪽만 걷던 동안 스팬 안의 `[참고` 와 스팬 밖의 `](nope.md)` 가 어느 걸음에서도 맺히지 않아 그 끊긴 링크를
    // 놓쳤다 (2026-12-13 #120 22차 격자 g3 를 23차 첫 시안으로 잰 결과, GitHub 은 펜스 뒤 새 인용의 한 링크다. main 은 잡는다)
    id: '146l244 흉내로 이은 펜스 꼴 줄 사이 코드 스팬 꼴에 걸친 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '1. > 1. 가' + NL + '   >     > ' + F3 + NL + '   > >   [참고' + NL + '   >      > > ' + F3 + NL + '   >      > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l244 를 씨 인용 뒤에 둔 꼴 (22차 격자 g3, GitHub 은 한 링크다. main 은 잡는다).
    id: '146l244b 씨 인용 뒤 흉내로 이은 펜스 꼴 줄 사이 코드 스팬 꼴에 걸친 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '>  - > - 가' + NL + '>       ' + F3 + NL + '> > [참고' + NL + '>      > ' + F3 + NL + '>      > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 깊이를 모르는 기억(deep)이면 같은 깊이의 항목 줄도 문단을 끊지 못하면 이음일 수 있다 — 문단이 그 기억보다 깊을 수 있다. 끊던
    // 동안 씨 항목 기억 뒤 `>   > 2. 속` 을 새 항목으로 끊어 GitHub 이 한 문단으로 그리는 끊긴 링크를 놓쳤다 (22차 격자 g3, a97bcb3 도
    // 놓친다. main 은 잡는다).
    id: '146l245 깊이를 모르는 씨 항목 기억 뒤 2. 이음 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '1. > - > 1. 가' + NL + '   >   >' + NL + '   >' + '\t' + '  >나' + NL + '   > [참고' + NL + '   >   > 2. 속' + NL + '   > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 문단을 못 끊는 항목 줄(`2.`)을 approx 로 잇거나 몸을 모르는 기억(wrap)으로 낮춘 뒤에는 그 줄이 항목인지 글인지 모른다 — 빈 줄
    // 뒤 같은 깊이의 문단도 그 항목 안일 수 있어 그 뒤 `3.` 은 새 항목일 수 있다. 빈 줄이 기억을 지운 뒤 그 문단을 확실히 열어 `3.` 을
    // 확실히 잇고 링크 글 안 § 를 밝혔다 (2026-12-13 #120 Claude 리뷰어 23차 회귀 리뷰 MAJOR, GitHub 은 `2.`·`3.` 을 <li> 둘로 그려 맨 §1 이다.
    // main 과 a97bcb3 은 운다)
    id: '146l246 항목인지 모르는 2. 줄 뒤 빈 줄 너머 문단의 3. 이음으로 맺은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - > 가' + NL + '>  > 2. [참고' + NL + '>  >' + NL + '>  >    글 [참고 §1' + NL + '>  > 3. 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l246 의 빈 줄 대신 가로줄(`***`)이 문단을 끝낸 꼴 — 문단을 시작하지 않는 줄도 그 표시를 잇는다 (23차 회귀 리뷰 W6)
    id: '146l246b 항목인지 모르는 2. 줄 뒤 가로줄 너머 문단의 3. 이음으로 맺은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - > 가' + NL + '>  > 2. 나' + NL + '>  >    ***' + NL + '>  >    글 [참고 §1' + NL + '>  > 3. 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l246 의 둘째 문단 — 표시를 첫 문단에서 끊으면 같은 항목의 둘째 문단이 다시 확실해진다 (23차 Grok 확인 답, GitHub 은 맨 §1 이다)
    id: '146l246c 항목인지 모르는 2. 줄 뒤 둘째 문단의 3. 이음으로 맺은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - > 가' + NL + '>  > 2. 나' + NL + '>  >' + NL + '>  >    글' + NL + '>  >' + NL + '>  >    글 [참고 §1' + NL + '>  > 3. 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l246 을 씨 기억 갈래로 지난 꼴 (23차 회귀 리뷰 W1, GitHub 은 맨 §1 이다)
    id: '146l246d 씨 기억 뒤 항목인지 모르는 2. 줄 다음 빈 줄 너머 3. 이음으로 맺은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - > - 가' + NL + '> 2. 나' + NL + '> > 2. [참고' + NL + '> >' + NL + '> >    글 [참고 §1' + NL + '> > 3. 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l246 을 얕은 wrap 갈래로 지난 꼴 (23차 회귀 리뷰 W3, GitHub 은 맨 §1 이다)
    id: '146l246e 얕은 기억 뒤 항목인지 모르는 2. 줄 다음 빈 줄 너머 3. 이음으로 맺은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>' + NL + '>      > > 나' + NL + '> > 2. [참고' + NL + '> >' + NL + '> >    글 [참고 §1' + NL + '> > 3. 다](plan.md) 를 본다.' + NL),
  },
  {
    // 항목 몸 칸으로 표지를 세는 길(tight)은 그 항목 기억과 같은 컨테이너의 줄에만 쓴다 — 바깥 목록 몸보다 덜 들여 쓴 맨 인용 줄을
    // 그 항목 기억으로 세어 깊이를 하나 적게 잡고 다음 줄을 끊어, GitHub 이 세 겹 새 인용의 한 링크로 그리는 끊긴 링크를 놓쳤다
    // (2026-12-13 #120 Claude 리뷰어 23차 부류 탐색 A. main 은 잡고 a97bcb3 · cd9ba8a 는 놓친다)
    id: '146l247 바깥 항목 몸 밖 맨 인용 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- > > -' + NL + '> >   > [참고' + NL + '> > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // approx 로 이은 줄이 HTML 블록을 열었을 수 있는지는 표지 앞 들여쓰기를 다 뗀 몸으로 본다 — 원 줄을 `^ {0,3}>` 로 보던 동안 네 칸
    // 들여 쓴 `    > <a>` 의 HTML 을 몰라 뒤 줄을 확실히 잇고 링크 글 안 § 를 밝혔다 (23차 부류 탐색 B, GitHub 은 HTML 블록 안 맨 §1 이다.
    // main 은 운다)
    id: '146l248 네 칸 들여 쓴 approx 인용 줄의 HTML 블록 뒤 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > - 가' + NL + '    > <a>' + NL + '  > > [참고 §1' + NL + '  > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 146l248 의 항목 몸 안 `<div>` (23차 부류 탐색 B′, GitHub 은 HTML 블록 안 맨 §1 이다)
    id: '146l248b 네 칸 들여 쓴 approx 인용 줄의 항목 몸 HTML 블록 뒤 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > - 가' + NL + '    >      <div>' + NL + '  >   - [참고 §1' + NL + '  > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 흉내 표의 행도 항목 기억의 사슬을 잇는다 — 표든 게으른 글이든 항목은 이어진다. 행에서 사슬을 끊던 동안 빈 인용 줄 뒤 항목 안
    // 인용을 항목 밖 확실한 문단으로 열어 다음 줄을 확실히 잇고 링크 글 안 § 를 밝혔다 (23차 부류 탐색 C, GitHub 은 `| - |` 를 게으른 글로
    // 그리고 끝 줄은 새 인용이라 맨 §1 이다. main 은 운다)
    id: '146l249 흉내 표 행 뒤 빈 인용 줄 너머 항목 안 인용의 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> | - |' + NL + '> >' + NL + '> >   > [참고 §1' + NL + '> > > 나](plan.md) 를 본다.' + NL),
  },
  {
    // 열린 HTML 블록 안일 수 있어(outerUnsure) approx 로 둔 줄에서 연 기억은 확실한 문단이 아니다 — 확실한 항목 문단으로 열던 동안 다음
    // 줄을 확실히 이어 링크 글 안 § 를 밝혔다 (23차 부류 탐색 D, GitHub 은 `<div>` 블록이 뒤 두 줄을 삼켜 맨 §1 이다. main 은 운다)
    id: '146l250 HTML 블록 안일 수 있는 탭 뒤 항목 줄에서 맺은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   > > - 나' + NL + '> > >' + NL + '>   > >   <div>' + NL + '>   > >' + '\t' + '> 3. [참고 §1' + NL + '>   > > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 하위 항목 뒤 바깥 항목 몸의 인용 줄(`> >   > - 나`)은 그 하위 항목을 닫았는지 몰라 approx(outerUnsure)인데, 그 줄에서 연 항목
    // 기억을 확실한 문단으로 두던 동안 뒤 두 줄을 확실히 이어 링크 글 안 § 를 밝혔다 — GitHub 은 끝 줄(`> > > 다`)을 바깥 항목 밖 새
    // 인용으로 그린다 (23차 부류 탐색 E, 맨 §1 이다. main 은 운다)
    id: '146l251 둘째 표지 칸이 바뀐 줄로 맺은 하위 항목 뒤 인용 속 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >   - 나' + NL + '> >   > - 나' + NL + '> >   > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l251 의 빈 인용 줄 너머 — outerUnsure 줄의 기억이 빈 줄에서 사라져 목록 안이라는 것을 잊고 다음 문단을 확실히 열었다. 그 줄도
    // 항목인지 모르는 표시를 남긴다 (23차 부류 탐색 격자 913, GitHub 은 맨 §1 이다. main 은 운다)
    id: '146l251b 하위 항목 뒤 빈 인용 줄 너머 인용 속 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >   - 나' + NL + '> >  라' + NL + '> >   >    나' + NL + '> >   >' + NL + '> >   > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 표지 칸이 어긋나 닫혔는지 모르는 펜스(loose) 뒤 덜 들여 쓴 글 줄은 게으른 이음일 수 있다 — 끊던 동안 `>⇥>` 의 탭으로 칸이 어긋난
    // 펜스 뒤 GitHub 이 항목 안 문단의 게으른 이음으로 그리는 끊긴 링크를 놓쳤다 (23차 부류 탐색 F. main 은 잡는다)
    id: '146l252 칸이 어긋난 펜스 뒤 게으른 이음 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '>' + '\t' + '>   ' + F3 + NL + '> >' + NL + '> >   ' + F3 + NL + '> >   [참고' + NL + '> > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 들여 쓴 항목 뒤 그 몸 칸에 못 미치는 줄이 연 몸 칸을 모르는 기억(Infinity)에서 문단을 끊지 못하는 항목 줄(`3.`)은 이음일 수 있다
    // — 바깥 항목이 있든 없든 그 문단은 열려 있다. 항목 줄이라 확실히 끊던 동안 GitHub 이 한 문단으로 그리는 끊긴 링크를 놓쳤다
    // (2026-12-13 #120 Claude 리뷰어 24차 회귀 리뷰 MAJOR-1. 61a59f9 부터, main 은 잡는다)
    id: '146l253 들여 쓴 항목 뒤 몸 밖 문단의 3. 이음으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> >   - 나' + NL + '> >' + NL + '> >  글 [참고' + NL + '> >  3. 다](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 몸 밖의 줄(몸 칸에 못 미치는 같은 깊이 줄·더 얕은 인용 줄·인용 밖 줄)을 approx 로 이은 뒤에는 그 항목이 거기서 닫혔는지
    // 모른다 — 항목 안 진짜 표 뒤 `> > z | w` 는 GitHub 에서 항목을 닫는다. 기억을 그대로 열린 항목으로 두던 동안 그 뒤 더 깊은 줄
    // 다음의 `> > > 다](nope.md)` 를 확실히 끊어, GitHub 이 셋째 인용의 한 링크로 그리는 끊긴 링크를 놓쳤다
    // (2026-12-13 #120 Claude 리뷰어 24차 회귀 리뷰 MAJOR-2. 2829086 부터, main 은 잡는다)
    id: '146l254 항목 안 표 뒤 몸 밖 줄 너머 셋째 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - a | b' + NL + '> >   --- | ---' + NL + '> > z | w' + NL + '> >   > [참고' + NL + '> > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l254 의 더 얕은 인용 줄(`> z | w`) — 위 판정 밖에서 이은 줄이라 그 줄에서 바로 표시하지 못한다. 다음 줄 머리에서 앞 줄을 본다
    // (24차 회귀 리뷰 격자, GitHub 은 그 줄에서 안쪽 인용을 닫는다)
    id: '146l254b 항목 안 표 뒤 얕은 인용 줄 너머 셋째 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - a | b' + NL + '> >   --- | ---' + NL + '> z | w' + NL + '> >   > [참고' + NL + '> > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l254 의 인용 밖 줄(`z | w`) (24차 회귀 리뷰 격자)
    id: '146l254c 항목 안 표 뒤 인용 밖 줄 너머 셋째 인용으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - a | b' + NL + '> >   --- | ---' + NL + '> >   x | y' + NL + 'z | w' + NL + '> >   > [참고' + NL + '> > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l254 의 표시는 그 기억을 연 항목 줄 자신에는 달지 않는다 — 빈 항목 줄(`>   > -`)은 approx 로 이어도 그 항목의 첫 줄이다. 달던
    // 시안은 그 항목 안 인용의 링크를 확실하지 않게 보아 GitHub 이 링크 글로 그리는 § 를 울었다 (24차 고침 시안의 oemp 격자 헛경보)
    id: '146l254d 빈 항목 줄 뒤 그 항목 안 인용 링크 글의 § 는 밝힌 것으로 본다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '>   > -' + NL + '>   > >    > [참고 §1' + NL + '>   > > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 흉내 표가 표지 없는 게으른 줄(`나`)에서 닫혀도 runs 가 그 줄을 흉내 문단에 잇는다면 기억의 사슬도 잇는다 — 146l249 는 표 안
    // 행만 이었다. 끊던 동안 그 뒤 빈 인용 줄 너머 항목 안 인용을 항목 밖 확실한 문단으로 열어 다음 줄을 확실히 잇고 § 를 밝혔다
    // (2026-12-13 #120 Claude 리뷰어 24차 회귀 리뷰 MAJOR-3, GitHub 은 끝 줄을 새 인용으로 그려 맨 §1 이다. 60bd3e3 부터, main 은 운다)
    id: '146l255 흉내 표 뒤 게으른 줄과 빈 인용 줄 너머 항목 안 인용의 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> | - |' + NL + '나' + NL + '> >' + NL + '> >   > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l255 의 끊긴 링크 꼴 — 항목 안 문단의 링크다 (24차 회귀 리뷰 MAJOR-3, 2829086 부터. main 은 잡는다)
    id: '146l255b 흉내 표 뒤 게으른 줄과 빈 인용 줄 너머 항목 안 문단으로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> | - |' + NL + '나' + NL + '> >' + NL + '> >     [참고' + NL + '> > 다](nope.md) 를 본다.' + NL),
  },
  {
    // approx 로 이은 게으른 줄 뒤 인용 밖 항목 줄이 문단을 끊지 못하면(`2)`) 그 줄은 앞 문단의 이음일 수 있다 — 앞 줄이 인용 안 문단의
    // 게으른 이음이면 GitHub 은 새 목록을 열지만, 맨 문단이면(빈 항목 뒤 `[참고`) 잇는다. 확실히 새 항목으로 열던 동안 그 끊긴 링크를
    // 놓쳤다 (2026-12-13 #120 Claude 리뷰어 24차 부류 탐색 발견 1. 34be31c 이전부터, main 은 잡는다)
    id: '146l256 빈 항목 뒤 인용 밖 줄과 2) 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> -' + NL + '[참고' + NL + '2) 나](nope.md) 를 본다.' + NL),
  },
  {
    // 인용 속 항목 뒤에서는 펜스를 열지 않고 approx 로 잇기만 한다(144zzq) — 그래도 펜스는 열렸을 수 있다. 그 뒤 줄은 빈 줄까지 그
    // 문단에 approx 로 잇는다(HTML 블록의 runs 와 같다). 확실한 새 항목 문단으로 열던 동안 펜스 안 `> - 나` 뒤 게으른 줄과 새 인용
    // 줄을 확실히 이어 § 를 밝혔다 (2026-12-13 #120 Claude 리뷰어 24차 부류 탐색 발견 2, GitHub 은 `[참고 §1` 을 맨 문단으로 그려
    // 맨 §1 이다. 34be31c 이전부터, main 은 운다)
    id: '146l257 인용 속 항목 뒤 열지 않은 펜스 너머 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> ' + F3 + NL + '> - 나' + NL + '[참고 §1' + NL + '> 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l257 의 물결 펜스 (24차 부류 탐색 발견 2)
    id: '146l257b 인용 속 항목 뒤 열지 않은 물결 펜스 너머 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> ~~~' + NL + '> - 나' + NL + '[참고 §1' + NL + '> 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l255 의 한 겹 인용 — 기억(gq) 대신 인용 안 목록 표시(qList)가 맥락을 든다. 흉내 표 뒤 게으른 줄이 그 표시를 끄던 동안 빈 인용
    // 줄 너머 항목 안 인용을 확실한 새 문단으로 열어 § 를 밝혔다 (24차 고침 시안의 형제 꼴, GitHub 은 맨 §1 이다. main 은 운다)
    id: '146l255c 한 겹 인용 흉내 표 뒤 게으른 줄 너머 항목 안 인용의 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> | - |' + NL + '나' + NL + '>' + NL + '>   > [참고 §1' + NL + '> > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l255 의 게으른 줄 둘 — 둘째 줄에서는 표가 이미 닫혔다. runs 가 잇는 동안(빈 줄·문단을 끝내는 줄 전까지) 표시를 잇는다
    // (24차 고침 시안의 형제 꼴, GitHub 은 맨 §1 이다. main 은 운다)
    id: '146l255d 흉내 표 뒤 게으른 줄 둘 너머 항목 안 인용의 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> | - |' + NL + '나' + NL + '다' + NL + '> >' + NL + '> >   > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l255c 의 인용 첫 줄 항목 표(`> - a | b`) — 그 흉내 표도 표시한다 (24차 고침 시안의 형제 꼴, GitHub 은 맨 §1 이다. main 은 운다)
    id: '146l255e 인용 첫 줄 항목의 흉내 표 뒤 게으른 줄 너머 항목 안 인용의 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - a | b' + NL + '> --- | ---' + NL + '나' + NL + '>' + NL + '>   > [참고 §1' + NL + '> > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l255c 의 흉내 문단 이음 줄이 표 머리가 된 꼴(`> 나 | b`) — 그 흉내 표도 표시한다 (24차 고침 시안의 형제 꼴, GitHub 은 맨 §1 이다.
    // main 은 운다)
    id: '146l255f 흉내 문단 이음 줄의 흉내 표 뒤 게으른 줄 너머 항목 안 인용의 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> 나 | b' + NL + '> --- | ---' + NL + '나' + NL + '>' + NL + '>   > [참고 §1' + NL + '> > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 항목 안 흉내 문단을 approx 로 이은 게으른 줄(`나`) 뒤에는 그 항목이 열려 있는지 모른다 — 앞 줄이 표 구분 줄이었으면 GitHub 은
    // 표를 그리고 `나` 에서 항목을 닫는다. 위 판정은 항목이 열린 채로 보아, 뒤에서 그 항목을 닫는 줄(`> 다`)을 새 인용으로 확실히
    // 끊었다 — GitHub 은 `  >` 부터 맨 인용이라 그 줄을 잇는다. 항목을 닫는 그 줄의 문단은 앞 문단에 approx 로 잇는다
    // (24차 고침 시안의 형제 꼴. 7c0697e 도 놓치고 main 은 잡는다)
    id: '146l258 항목 안 흉내 표 뒤 게으른 줄 너머 들여 쓴 인용과 항목을 닫는 인용 줄로 맺은 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- > a | b' + NL + '  > --- | ---' + NL + '나' + NL + '  >' + NL + '  > [참고 §1' + NL + '> 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l258 의 거꾸로 — 위 판정이 흉내 표를 표로 보아 게으른 줄(`나`)에서 항목을 닫았으면, GitHub 이 표가 아닌 게으른 이음으로 그려
    // 항목이 아직 열려 있을 수 있다. 그 항목을 닫았을 블록 줄(`> 다`)의 이음은 approx 다. 확실히 잇던 동안 링크 글 안 § 를 밝혔다
    // (24차 고침 시안의 형제 꼴, GitHub 은 그 줄을 항목 밖 새 인용으로 그려 맨 §1 이다. 7c0697e 도 밝히고 main 은 운다)
    id: '146l258b 항목 첫 줄의 흉내 표 뒤 게으른 줄 너머 항목 안 인용과 그 항목을 닫는 줄로 맺은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > a | b' + NL + '  --- | ---' + NL + '나' + NL + '  >' + NL + '  > [참고 §1' + NL + '> 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l258b 의 마지막 줄이 파일 끝 — 다음 줄 머리에서 앞 줄을 보는 표시가 루프 뒤에도 서야 한다
    id: '146l258c 파일 끝 줄로 맺은 146l258b 꼴의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > a | b' + NL + '  --- | ---' + NL + '나' + NL + '  >' + NL + '  > [참고 §1' + NL + '> 다](plan.md) 를 본다.'),
  },
  {
    // 두 겹 인용의 항목 기억이 연 펜스 뒤 몸 밖 펜스 줄("> > ```")은 위 판정이 끊기만 하고 펜스로 열지 않는다 — GitHub 은 그 줄에서
    // 항목을 닫고 새 펜스를 열어 `> > - 나` 를 삼킨다. 그 줄은 approx 가 아니라 펜스 runs 가 닿지 않던 동안 뒤 항목을 확실히 열어 맨 § 를
    // 밝혔다 (24차 고침 시안의 펜스 격자, GitHub 은 맨 §1 이다. 7c0697e 도 밝히고 main 은 운다)
    id: '146l259 두 겹 인용 항목 펜스 뒤 몸 밖 펜스 줄 너머 항목과 게으른 줄의 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - ' + F3 + NL + '> >   코드' + NL + '> > ' + F3 + NL + '> > - 나' + NL + '[참고 §1' + NL + '> > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l259 의 항목 뒤 인용 수준 펜스(네 개 표지) — 몸 안 세 개 표지 줄은 그 펜스를 닫지 못한다 (24차 고침 시안의 펜스 격자,
    // GitHub 은 맨 §1 이다. 7c0697e 도 밝히고 main 은 운다)
    id: '146l259b 두 겹 인용 항목 뒤 긴 펜스 너머 짧은 표지 줄과 항목의 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> > ' + '`'.repeat(4) + NL + '> >   코드' + NL + '> >   ' + F3 + NL + '> > - 나' + NL + '[참고 §1' + NL + '> > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 흉내 표 뒤 게으른 줄 `> 나` 너머 문단을 끊지 못하는 항목 줄(`2) 나`)을 approx 로 이은(146l256) 줄은 readGhostQuote 를 지나지
    // 않는다 — 그 줄이 앞 문단 번호를 물려받아 `> - > - 가` 가 남긴 묵은 기억이 살아 보였고, `>   >` · `>   > [참고` 를 그 항목 안으로
    // 붙인 뒤 `> >     다](nope.md)` 를 확실히 끊었다 (2026-12-13 #120 Claude 리뷰어 25차 부류 탐색 발견 1, 격자 gc#2817. e02c015 가
    // 낳았고 main 은 잡는다)
    id: '146l260 approx 로 이은 항목 줄 뒤 묵은 항목 기억이 살아나 그 너머 인용 안 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> - > - 가' + NL + '> 나' + NL + '2) 나' + NL + '>   >' + NL + '>   > [참고' + NL + '> >     다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l260 의 흉내 표 꼴 — 진짜 흉내 표(`> > | - |`) 뒤 `2) 나` (2026-12-13 #120 Claude 리뷰어 25차 회귀 리뷰 MAJOR-1 꼴 A. e02c015 가
    // 낳았고 main 은 잡는다)
    id: '146l260b 흉내 표 뒤 approx 로 이은 항목 줄 너머 항목 기억 몸의 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> > | - |' + NL + '2) 나' + NL + '> >  글 [참고' + NL + '> >  3. 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l260 의 펜스 항목 꼴 (25차 회귀 리뷰 MAJOR-1 꼴 B)
    id: '146l260c 펜스 항목 뒤 approx 로 이은 항목 줄 너머 인용 안 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - ' + F3 + NL + '나' + NL + '2) 나' + NL + '> >   > [참고' + NL + '> > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 항목이 열려 있는지 모르는 동안 그 항목을 닫는 줄(`- 다`)의 이음(itemsUnsure)도 같다 (25차 회귀 리뷰 MAJOR-1 꼴 C)
    id: '146l260d 열려 있는지 모르는 항목을 닫는 줄 너머 항목 기억 몸의 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- > > - 가' + NL + '  > > | - |' + NL + '나' + NL + '- 다' + NL + '  > >  글 [참고' + NL + '  > >  3. 다](nope.md) 를 본다.' + NL),
  },
  {
    // 흉내 표 뒤 게으른 줄(ghostLazy)이 맨 문단을 열면 그 문단에는 컨테이너가 없다(pc = null) — 그 뒤 들여 쓴 `>` 줄이 deepGhost 로
    // 기억을 세울 때 컨테이너 칸을 읽다 게이트가 죽었다 (2026-12-13 #120 Claude 리뷰어 25차 부류 탐색 발견 2. e02c015 가 낳았다)
    id: '146l261 흉내 표 뒤 맨 문단의 들여 쓴 인용 줄에서 게이트가 죽지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - 가' + NL + '> | - |' + NL + '나' + NL + '    > 나' + NL),
  },
  {
    // 146l261 의 형제 꼴 — 두 칸 표 · 게으른 줄 둘 · 탭으로 들여 쓴 인용 줄 (25차 부류 탐색 발견 2)
    id: '146l261b 흉내 표 뒤 게으른 줄 둘 너머 탭 인용 줄에서 게이트가 죽지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - a | b' + NL + '> --- | ---' + NL + '나' + NL + '다' + NL + '\t> 나' + NL),
  },
  {
    // 문단을 끊지 못하는 항목 줄(`2) 나`)은 흉내 표 뒤 게으른 줄(ghostLazy)이 아니다 — GitHub 은 인용 안 문단 뒤 그 줄에서 새 목록을
    // 연다(146l256 의 맨 문단 꼴과 다르다). 기억의 사슬(gq.kept)을 그 줄 너머로 잇던 동안 `> >` 너머 `> >   > [참고` 를 항목 몸에
    // 붙이고 끝 줄을 확실히 끊어 그 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어 25차 회귀 리뷰 MAJOR-2. e02c015 가 낳았고 main 은
    // 잡는다)
    id: '146l262 흉내 표 뒤 항목 줄 너머 빈 인용 뒤 항목 안 인용의 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> | - |' + NL + '2) 나' + NL + '> >' + NL + '> >   > [참고' + NL + '> > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l262 의 빈 항목 줄 `-` (25차 회귀 리뷰 MAJOR-2 형제 꼴)
    id: '146l262b 흉내 표 뒤 빈 항목 줄 너머 빈 인용 뒤 항목 안 인용의 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> | - |' + NL + '-' + NL + '> >' + NL + '> >   > [참고' + NL + '> > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l262 의 `3. 다` 뒤 게으른 줄 하나 더 (25차 회귀 리뷰 MAJOR-2 형제 꼴)
    id: '146l262c 흉내 표 뒤 항목 줄과 그 글 너머 빈 인용 뒤 항목 안 인용의 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> | - |' + NL + '3. 다' + NL + '다' + NL + '> >' + NL + '> >   > [참고' + NL + '> > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 항목 기억이 연 펜스 안 줄은 게으른 이음이 될 수 없다 — 그 기억의 문단에 approx 로 붙은 몸 밖 줄(`나`)에서 GitHub 은 그 항목과
    // 인용을 모두 닫는다. 그 줄 뒤 기억을 loose 로 두던 동안(e02c015 의 bodyLine) `> > | - |` · `> >   > [참고` 를 그 펜스 기억에 붙이고
    // 끝 줄을 확실히 끊어 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어 25차 회귀 리뷰 격자 g2. e02c015 가 낳았고 main 은 잡는다)
    id: '146l263 펜스 항목 뒤 몸 밖 줄 너머 인용 안 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - ' + F3 + NL + '나' + NL + '> > | - |' + NL + '> >   > [참고' + NL + '> > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l263 의 빈 인용 줄 꼴 — 기억이 몸 밖 줄을 지나 살아 `> >` 에서 사슬(kept)을 잇고 그 너머 줄을 몸에 붙였다. 그 몸 밖 줄에서
    // 기억을 버린다 (25차 고침 시안의 lit 격자. 7c0697e 도 놓치고 main 은 잡는다)
    id: '146l263b 펜스 항목 뒤 몸 밖 줄과 빈 인용 너머 인용 안 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - ' + F3 + NL + '나' + NL + '> >' + NL + '> >   > [참고' + NL + '> > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l263b 의 더 얕은 인용 줄(`> 나`) — 그 줄도 readGhostQuote 를 지나지 않고 주 판정이 게으른 이음으로 기억의 문단에 붙인다
    // (25차 고침 시안의 lit 격자. 7c0697e 도 놓치고 main 은 잡는다)
    id: '146l263c 펜스 항목 뒤 얕은 인용 줄과 빈 인용 너머 인용 안 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - ' + F3 + NL + '> 나' + NL + '> >' + NL + '> >   > [참고' + NL + '> > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l263 의 HTML 블록 항목 (25차 고침 시안의 lit 격자. 7c0697e 도 놓치고 main 은 잡는다)
    id: '146l263d HTML 항목 뒤 몸 밖 줄 너머 인용 안 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - <div>' + NL + '나' + NL + '> >   > [참고' + NL + '> > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l263 의 들여 쓴 코드 항목 (25차 고침 시안의 lit 격자. 7c0697e 도 놓치고 main 은 잡는다)
    id: '146l263e 들여 쓴 코드 항목 뒤 몸 밖 줄 너머 인용 안 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > -     코드' + NL + '    나' + NL + '> >   > [참고' + NL + '> > > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 펜스 기억에 loose 를 달지 않기만 하던 시안은 얕은 표 구분 줄(`> --- | ---`) 뒤 몸 안 줄을 그 기억에 확실히 이어 끝 줄을 끊었다 —
    // 기억을 버려야 한다 (25차 고침 시안, 회귀 리뷰 격자 g2. e02c015 는 잡고 7c0697e 는 놓친다)
    id: '146l263f 펜스 항목 뒤 얕은 표 구분 줄 너머 항목 몸 깊은 줄의 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - ' + F3 + NL + '> --- | ---' + NL + '> >   코드' + NL + '> >     [참고' + NL + '> > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l263f 의 § 꼴 — GitHub 은 맨 §1 이다 (25차 고침 시안, 회귀 리뷰 격자 g2. e02c015 는 울고 7c0697e 는 밝힌다)
    id: '146l263g 펜스 항목 뒤 얕은 표 구분 줄 너머 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - ' + F3 + NL + '> --- | ---' + NL + '> >   > 글' + NL + '> >  [참고 §1' + NL + '> >  3. 다](plan.md) 를 본다.' + NL),
  },
  {
    // 이음으로 붙인 줄(joinNext)이 readGhostQuote 를 지났으면 그 줄의 기억은 그 줄이 새로 읽은 것이다 — 버리지 않는다. 지나지 않은 줄만
    // 묵은 기억을 끊는다. 가리지 않고 버리던 시안은 `- > - 가` 뒤 게으른 줄 너머 항목 안 인용을 항목 밖으로 읽어 끝 줄을 확실히 끊었다
    // (2026-12-13 #120 25차 고침 시안의 돌연변이 격자. main 은 잡는다)
    id: '146l265 이음으로 붙인 줄이 새로 읽은 기억을 버리지 않아 게으른 줄 너머 인용 안 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- > - 가' + NL + '나' + NL + '나' + NL + '>   > [참고' + NL + '> > 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l265 의 § 꼴 — 버리던 시안은 `> >  [참고 §1` · `> >  3. 다](plan.md)` 를 확실히 이어 § 를 밝혔다 (같은 격자.
    // GitHub 은 맨 §1 이다. main 은 운다)
    id: '146l265b 이음으로 붙인 줄이 새로 읽은 기억을 버리지 않아 깊은 인용 줄 너머 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > - 가' + NL + '나' + NL + '> > > 글' + NL + '> >  [참고 §1' + NL + '> >  3. 다](plan.md) 를 본다.' + NL),
  },
  {
    // 이음으로 연 주 판정 문단(joinNext)의 뒤 줄을 확실히 두던 동안 — 펜스 항목 뒤 표지 없는 `  --- | ---` 는 GitHub 에서 맨 문단이고
    // `2) 나` · `[참고` · `2) 다](nope.md)` 는 그 이음인데, 위 판정은 `[참고` 를 `2)` 항목 글로 확실히 잇고 `2) 다` 를 확실한 새 항목으로
    // 끊었다 (2026-12-13 #120 25차 고침 시안의 g2 표본. 7c0697e 도 놓치고 main 은 잡는다)
    id: '146l266 펜스 항목 뒤 맨 문단의 이음으로 붙인 항목 줄 너머 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - ' + F3 + NL + '  --- | ---' + NL + '2) 나' + NL + '[참고' + NL + '2) 다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l266 의 빈 항목 머리 (같은 표본)
    id: '146l266b 빈 항목 뒤 게으른 줄의 이음으로 붙인 항목 줄 너머 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '>   > -' + NL + '  --- | ---' + NL + '2) 나' + NL + '[참고' + NL + '2) 다](nope.md) 를 본다.' + NL),
  },
  {
    // lit 기억을 버린 줄이 얕은 인용의 항목 줄(`> -`)이면 — GitHub 은 그 줄에서 바깥 인용에 빈 항목을 열어 `[참고 §1` 은 그 항목 안
    // 인용의 문단이고 끝 줄은 항목 밖 새 인용이라 맨 §1 이다. 기억을 버리기만 하던 동안 위 판정이 `>   > > [참고 §1` 을 확실한 새 문단으로
    // 열고 끝 줄을 확실히 이어 § 를 밝혔다 (2026-12-13 #120 Claude 리뷰어 26차 회귀 리뷰 MAJOR-1. 2d15395 가 낳았고 main 은 운다)
    id: '146l267 펜스 항목 뒤 얕은 인용의 빈 항목 너머 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - ' + F3 + NL + '> -' + NL + '>   > > [참고 §1' + NL + '> > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l267 의 링크 꼴 — `> 2. 나` 가 연 항목은 빈 인용 줄 너머 `>     > [참고` 를 그 항목 안 인용으로 받고, 표지 없는 끝 줄은 그
    // 문단의 게으른 이음이다 (2026-12-13 #120 26차 격자. 7c0697e 부터 놓치고 main 은 잡는다)
    id: '146l267b 펜스 항목 뒤 얕은 인용의 번호 항목과 빈 인용 줄 너머 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > - ' + F3 + NL + '> 2. 나' + NL + '>' + NL + '>     > [참고' + NL + '다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l267 의 빈 인용 줄 꼴 — 그 항목은 빈 인용 줄을 넘어 이어지니 approx 도 빈 인용 줄에서 멈추지 않는다 (같은 격자. 7c0697e 부터
    // 밝히고 main 은 운다)
    id: '146l267c 펜스 항목 뒤 얕은 인용의 빈 항목 안 빈 인용 줄 너머 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - ' + F3 + NL + '> -' + NL + '>   글' + NL + '>' + NL + '>   > [참고 §1' + NL + '> > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l267 의 거울 — 버린 줄이 항목 줄이 아니면(`나`) GitHub 은 그 줄에서 블록을 닫고 맨 문단을 열어, 뒤 `> > [참고 §1` 은 새 인용의
    // 문단이고 끝 줄은 그 게으른 이음이라 링크 글 안 § 다. 항목 줄이 아닌 줄 뒤까지 approx 로 잇던 시안은 이 § 를 울었다 (26차 고침 시안)
    id: '146l267d 펜스 항목 뒤 맨 문단 너머 새 인용의 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - ' + F3 + NL + '나' + NL + '> > [참고 §1' + NL + '다](plan.md) 를 본다.' + NL),
  },
  {
    // 흉내 인용 문단 끝 줄 뒤의 표 구분 줄 — GitHub 은 끝 줄을 한 칸 표의 머리로 그려 링크를 끊는다(맨 §1). 구분 줄만 approx 로
    // 두던 동안 머리 줄을 확실히 이어 § 를 밝혔다 (2026-12-13 #120 Claude 리뷰어 26차 회귀 리뷰. 1차 리뷰 판부터 밝히고 main 은 운다)
    id: '146l268 인용 안 인용 문단 뒤 표 구분 줄이 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > [참고 §1' + NL + '> > 다](plan.md) 를 본다.' + NL + '> > | - |' + NL),
  },
  {
    // `|` 없는 한 칸 표 구분 줄(`:-:`)도 표를 연다 — `---` 처럼 setext 밑줄이 되는 꼴만 아니다 (2026-12-13 #120 26차 표 격자. 1차 리뷰
    // 판부터 밝히고 main 은 운다)
    id: '146l268b 맨 문단 뒤 `|` 없는 표 구분 줄이 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '글 [참고 §1' + NL + '다](plan.md) 를 본다.' + NL + ':-:' + NL),
  },
  {
    // 146l268b 의 흉내 인용 꼴 (같은 격자)
    id: '146l268c 인용 안 인용 문단 뒤 `|` 없는 표 구분 줄이 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > 글 [참고 §1' + NL + '> > 다](plan.md) 를 본다.' + NL + '> > -:' + NL),
  },
  {
    // 문단을 끊는 항목 줄(`- | -`)은 표 구분 줄 꼴이어도 항목이다 — GitHub 은 앞 두 줄을 한 문단으로 그려 링크를 잇는다
    // (2026-12-13 #120 26차 표 격자. 1차 리뷰 판부터 놓치고 main 은 잡는다)
    id: '146l268d 표 구분 줄 꼴의 항목 줄 앞 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[참고' + NL + '다](nope.md) | 본다.' + NL + '- | -' + NL),
  },
  {
    // 네 칸 들여 쓴 구분 줄 꼴은 표 구분 줄이 아니다 — GitHub 은 세 줄을 한 문단으로 그려 링크를 잇는다. `|` 없는 구분 줄을 받은 뒤
    // 들여쓰기를 끝없이 받는 TABLE_DELIM 꼴만 보던 동안 머리 줄을 확실히 끊어 끊긴 링크를 놓쳤다
    // (2026-12-13 #120 Claude 리뷰어 27차 회귀 리뷰 MAJOR-1 · 부류 탐색 발견 1. 0afa9c6 이 낳았고 main 은 잡는다)
    id: '146l269 네 칸 들여 쓴 `|` 없는 구분 줄 꼴 앞 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[참고' + NL + '다](nope.md) 를 본다.' + NL + '    :-:' + NL),
  },
  {
    // 146l269 의 인용 꼴 — 인용 몸에서 네 칸이다 (같은 리뷰)
    id: '146l269b 인용 안 네 칸 들여 쓴 구분 줄 꼴 앞 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> [참고' + NL + '> 다](nope.md) 를 본다.' + NL + '>     :-:' + NL),
  },
  {
    // 146l269 의 탭 꼴 — 줄 머리 탭은 네 칸이다 (같은 리뷰)
    id: '146l269c 탭으로 들여 쓴 구분 줄 꼴 앞 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[참고' + NL + '다](nope.md) 를 본다.' + NL + '\t-:' + NL),
  },
  {
    // 146l269 의 `|` 든 꼴 — 네 칸 들여 쓴 `- | -` 는 항목도 구분 줄도 아닌 문단의 이음이다
    // (같은 리뷰 · 부류 탐색. 1차 리뷰 판부터 놓치고 main 은 잡는다)
    id: '146l269d 네 칸 들여 쓴 `- | -` 앞 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[참고' + NL + '다](nope.md) | 본다.' + NL + '    - | -' + NL),
  },
  {
    // 흉내 항목(인용 안 목록)의 구분 줄은 인용 몸에서 네 칸이어도 항목 글 칸에서는 한 칸이다 — GitHub 은 끝 줄을 표 머리로 그려
    // 링크를 끊는다(맨 §1). 컨테이너를 다 아는 문단에서만 칸을 잰다 — 어디서나 재는 시안은 머리 줄을 확실히 이어 § 를 밝혔다
    // (2026-12-13 #120 27차 고침 시안의 표 격자. 0afa9c6 은 운다)
    id: '146l269e 인용 안 항목의 깊이 들여 쓴 구분 줄이 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> 1. [참고 §1' + NL + '>    다](plan.md) 를 본다.' + NL + '>     :-:' + NL),
  },
  {
    // 146l269e 의 `|` 로 여는 구분 줄 — TABLE_DELIM 은 `|` 앞 공백을 세 칸까지만 받아 흉내 항목에서 표를 몰랐다
    // (2026-12-13 #120 27차 구분 줄 들여쓰기 격자. 1차 리뷰 판부터 밝히고 main 은 운다)
    id: '146l269f 인용 안 항목의 깊이 들여 쓴 `|-|` 가 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - [참고 §1' + NL + '>   다](plan.md) 를 본다.' + NL + '>     |-|' + NL),
  },
  {
    // 146l269 의 거울 — GitHub 은 링크 안에 §1 을 그린다. 맨 문단은 컨테이너를 다 알아 칸을 잰다
    id: '146l269g 네 칸 들여 쓴 구분 줄 꼴 앞 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[참고 §1' + NL + '다](plan.md) 를 본다.' + NL + '    :-:' + NL),
  },
  {
    // 항목 첫 줄의 인용(`- > a`)이 머리이고 `|` 없는 한 칸 구분 줄이면 GitHub 은 표를 그려 뒤 두 줄은 행이다(맨 §1). 흉내 문단의
    // 끝날 수 있는 줄이 `|` 든 구분 줄만 보던 동안 행을 확실히 이어 § 를 밝혔다
    // (2026-12-13 #120 Claude 리뷰어 27차 부류 탐색 발견 2. 1차 리뷰 판부터 밝히고 main 은 운다)
    id: '146l270 항목 안 인용의 한 칸 표 행에 걸친 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > a' + NL + '  > :-' + NL + '  > [참고 §1' + NL + '  > 다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l269e 의 게으른 머리 줄 꼴 — 표지 없는 둘째 줄도 흉내 항목 문단의 마지막 줄이라 표 머리가 된다. 게으른 줄 갈래에서도 흉내
    // 문단이면 칸을 재지 않는다 — 재던 시안은 머리 줄을 확실히 이어 § 를 밝혔다 (27차 고침 시안의 흉내 항목 탐침. 0afa9c6 은 운다)
    id: '146l269h 인용 안 항목의 게으른 줄 뒤 깊이 들여 쓴 구분 줄이 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> 1. [참고 §1' + NL + '다](plan.md) 를 본다.' + NL + '>     :-:' + NL),
  },
  {
    // 146l269h 의 `|-|` 꼴 (같은 탐침. 1차 리뷰 판부터 밝히고 main 은 운다)
    id: '146l269i 인용 안 항목의 게으른 줄 뒤 깊이 들여 쓴 `|-|` 가 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> 1. [참고 §1' + NL + '다](plan.md) 를 본다.' + NL + '>     |-|' + NL),
  },
  {
    // 흉내 항목의 깊이 들여 쓴 `- | -` 는 항목 글 칸에서 세 칸까지면 아래 항목, 넘으면 이음이라 어느 쪽도 표 구분 줄이 아니다 —
    // GitHub 은 링크 안에 §1 을 그린다. 들여쓰기를 뗀 꼴로 항목인지 본다 (27차 고침 시안의 흉내 항목 탐침)
    id: '146l269j 인용 안 항목의 깊이 들여 쓴 `- | -` 앞 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> 1. [참고 §1' + NL + '>    다](plan.md) | 본다.' + NL + '>     - | -' + NL + '>    꼬리' + NL),
  },
  {
    // 표 구분 줄의 칸 사이 공백은 GFM 의 spacechar 다 — `:-:` 뒤 폼피드도 GitHub 은 한 칸 표의 구분 줄로 그려 둘째 줄을 머리로
    // 끊는다(맨 §1). 공백·탭만 받던 동안 세 줄을 확실히 이어 § 를 밝혔다 (2026-12-13 #120 Grok 27차 회귀 리뷰. 1차 리뷰 판부터 밝히고 main 은 운다)
    id: '146l271 폼피드가 붙은 구분 줄이 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[참고 §1' + NL + '다](plan.md) 를 본다.' + NL + ':-:\f' + NL),
  },
  {
    // 146l271 의 `|` 든 꼴 · 세로 탭 (같은 리뷰)
    id: '146l271b 세로 탭이 붙은 `|` 구분 줄이 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[참고 §1' + NL + '다](plan.md) 를 본다.' + NL + '| - |\v' + NL),
  },
  {
    // 항목 안 빈 줄 뒤 새 문단은 표 머리일 수 있다 — 그 칸은 항목 몸에서 잰다. GitHub 은 `    -|-` 를 항목 몸 두 칸의 구분 줄로 그려
    // 머리 줄을 끊는다(맨 §1). 원 줄 칸 네 칸으로 재 표를 거절하던 동안 § 를 밝혔다 (2026-12-13 #120 Claude 리뷰어 28차 회귀 리뷰 MAJOR-1.
    // 8856664 가 낳았고 main 은 운다)
    id: '146l272 항목 안 둘째 문단의 몸에 맞춘 구분 줄이 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- a' + NL + '' + NL + '  [참고 §1 | x' + NL + '    -|-' + NL + '  다](plan.md) 를 본다.' + NL),
  },
  {
    // 146l272 의 빈 항목 다음 줄 꼴 (Claude 리뷰어 28차 부류 탐색 발견 1)
    id: '146l272b 빈 항목 다음 줄의 몸에 맞춘 구분 줄이 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '-' + NL + '  [참고 §1 | y' + NL + '    -|-' + NL + '  다](plan.md) | z' + NL),
  },
  {
    // 항목 몸 칸에 못 미친 `-|-` 는 게으른 이음이라 구분 줄이 아니다 — GitHub 은 링크로 잇는다. 칸을 보지 않던 동안 표로 끊어 끊긴 링크를
    // 놓쳤다 (Claude 리뷰어 28차 회귀 리뷰 · 부류 탐색 발견 2. 1차 리뷰 판부터 놓치고 main 은 잡는다)
    id: '146l272c 항목 몸 칸에 못 미친 구분 줄 꼴 앞 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- a' + NL + '' + NL + '  [참고 | x' + NL + '-|-' + NL + '다](nope.md) 를 본다.' + NL),
  },
  {
    // 146l272c 의 § 쪽 — 게으른 `-|-` 는 이음이라 GitHub 은 링크 안에 §1 을 그린다
    id: '146l272d 항목 몸 칸에 못 미친 구분 줄 꼴 앞 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- a' + NL + '' + NL + '  [참고 §1 | x' + NL + '-|-' + NL + '  다](plan.md) 를 본다.' + NL),
  },
  {
    // 항목 표지 뒤 각주 정의는 몸 칸에 네 칸을 더한다 — GitHub 은 그 몸에 맞춘 `-|-` 를 각주 안 표의 구분 줄로 그린다(맨 §1). 항목 뒤에서
    // 각주를 열지 않던 동안 표를 거절해 § 를 밝혔다 (Claude 리뷰어 28차 부류 탐색 발견 3. 8856664 가 낳았고 main 은 운다)
    id: '146l272e 항목 안 각주 몸에 맞춘 구분 줄이 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '- [^b]: [참고 §1 | y' + NL + '        -|-' + NL + '        다](plan.md) | z' + NL),
  },
  {
    // 146l272e 의 링크 쪽 — 항목 몸에만 맞춘 `-|-` 는 각주 몸 칸에 못 미친 게으른 줄이라 GitHub 은 링크로 잇는다 (같은 발견. 1차 리뷰 판부터 놓치고 main 은 잡는다)
    id: '146l272f 항목 안 각주 몸 칸에 못 미친 구분 줄 꼴 앞 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '- [^b]: [참고 | y' + NL + '  -|-' + NL + '  다](nope.md) | z' + NL),
  },
  {
    // 146l272f 의 § 쪽 — GitHub 은 링크 안에 §1 을 그린다
    id: '146l272g 항목 안 각주 몸 칸에 못 미친 구분 줄 꼴 앞 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '- [^b]: [참고 §1 | y' + NL + '  -|-' + NL + '  다](plan.md) | z' + NL),
  },
  {
    // 인용 몸의 각주 정의도 몸 칸에 네 칸을 더한다 — GitHub 은 `>     -|-` 를 각주 안 표의 구분 줄로 그린다(맨 §1) (같은 발견.
    // 8856664 가 낳았고 main 은 운다)
    id: '146l272h 인용 안 각주 몸에 맞춘 구분 줄이 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '> [^b]: [참고 §1 | y' + NL + '>     -|-' + NL + '>     다](plan.md) | z' + NL),
  },
  {
    // 146l272h 의 링크 쪽 — 인용 몸에만 맞춘 `> -|-` 는 게으른 줄이라 GitHub 은 링크로 잇는다 (같은 발견. 1차 리뷰 판부터 놓치고 main 은 잡는다)
    id: '146l272i 인용 안 각주 몸 칸에 못 미친 구분 줄 꼴 앞 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '> [^b]: [참고 | y' + NL + '> -|-' + NL + '> 다](nope.md) | z' + NL),
  },
  {
    // 인용 안 인용의 각주 정의 — 몸 칸을 모르는 흉내 문단이라 들여 쓴 `|-|` 도 구분 줄일 수 있다. GitHub 은 표로 그린다(맨 §1).
    // `|` 앞 공백을 세 칸까지만 받던 동안 확실히 이어 § 를 밝혔다 (28차 각주 격자. f86c8af 가 낳았고 main 은 운다)
    id: '146l272j 인용 안 인용 속 각주의 들여 쓴 구분 줄이 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '> > [^b]: [참고 §1' + NL + '> >     |-|' + NL + '> > 다](plan.md) | z' + NL),
  },
  {
    // 항목 안 인용의 각주 정의 — 146l272j 와 같다 (28차 각주 격자. 1차 리뷰 판부터 밝히고 main 은 운다)
    id: '146l272k 항목 안 인용 속 각주의 들여 쓴 구분 줄이 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '- > [^b]: [참고 §1' + NL + '  >     |-|' + NL + '  > 다](plan.md) | z' + NL),
  },
  {
    // 맨 각주 정의의 몸 칸(네 칸)에 못 미친 `-|-` 는 게으른 줄이라 GitHub 은 링크로 잇는다. 원 줄로 재던 동안 표로 끊어 끊긴 링크를
    // 놓쳤다 (Claude 리뷰어 28차 부류 탐색 발견 2. 1차 리뷰 판부터 놓치고 main 은 잡는다)
    id: '146l272l 각주 몸 칸에 못 미친 구분 줄 꼴 앞 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '[^b]: [참고 | y' + NL + '-|-' + NL + '다](nope.md) | z' + NL),
  },
  {
    // 146l272 의 `|` 든 꼴 — 항목 몸 두 칸의 `| - |` 도 구분 줄이다. 원 줄 칸 네 칸에서는 `|` 앞 공백이 세 칸을 넘어 표를 거절했다
    // (2026-12-13 #120 Grok 28차 회귀 리뷰. 1차 리뷰 판부터 밝히고 main 은 운다)
    id: '146l272m 항목 안 둘째 문단의 몸에 맞춘 `| - |` 가 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- x' + NL + '' + NL + '    [참고 §1' + NL + '    | - |' + NL + '    다](plan.md)' + NL),
  },
  {
    // 구분 줄에서 떼는 들여쓰기는 공백·탭뿐이다 — 줄 머리 폼피드 뒤의 `| - |` 는 GitHub 이 표로 열지 않아 링크 안에 §1 을 그린다
    // (줄 머리 `\f:-:` 는 연다). Grok 28차 회귀 리뷰가 둘 다 연다고 추론한 것을 잰 꼴이다 (28차 실측)
    id: '146l272n 줄 머리 폼피드 뒤 `| - |` 앞 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[참고 §1' + NL + '다](plan.md) 를 본다.' + NL + '\f| - |' + NL),
  },
  {
    // 인용 몸의 각주 정의는 흉내 문단이다 — 각주 몸 칸에서 `- | -` 는 항목 줄이라 GitHub 은 머리 줄을 끊고 목록을 그린다(맨 §1).
    // 아는 문단으로 두면 인용 몸 네 칸의 그 줄을 확실한 이음으로 읽어 § 를 밝힌다 (2026-12-13 #120 28차 고침의 돌연변이 시험 · 각주 격자.
    // 8856664 가 낳았고 main 은 운다)
    id: '146l272o 인용 안 각주 몸의 항목 줄이 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '> [^b]: [참고 §1 | y' + NL + '>     - | -' + NL + '>     다](plan.md) | z' + NL),
  },
  {
    // 각주 몸도 블록을 연다 — `- [^b]: - [가` 는 각주 안 항목이고 GitHub 은 게으른 `나](nope.md)` 를 그 항목 문단에 이어 링크로 그린다.
    // 각주를 연 뒤 항목 표지를 다시 보지 않던 동안 그 줄을 확실한 새 문단으로 끊어 놓쳤다 (2026-12-14 #120 Claude 리뷰어 29차 부류 탐색 A.
    // da5875a 가 낳았고 main 은 잡는다)
    id: '146l273 항목 안 각주의 같은 줄 항목 뒤 게으른 줄로 이은 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '- [^b]: - [가' + NL + '나](nope.md)' + NL),
  },
  {
    // 146l273 의 § 쪽 — GitHub 은 링크 안에 §1 을 그린다
    id: '146l273b 항목 안 각주의 같은 줄 항목 뒤 게으른 줄로 이은 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '- [^b]: - [참고 §1' + NL + '나](plan.md) 를 본다.' + NL),
  },
  {
    // 각주 안 항목의 몸 칸(각주 몸 + 표지 폭) 줄은 그 항목 문단의 이음이라 GitHub 은 `글 §1` 을 맨 글로 그린다. 그 항목을 모르던 동안
    // 각주 몸에서 네 칸 넘게 들여 쓴 줄을 코드로 숨겼다 (같은 발견. da5875a 가 낳았고 main 은 운다)
    id: '146l273c 항목 안 각주의 같은 줄 항목 몸 칸 이음 줄의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '- [^b]: - 가' + NL + '          글 §1 이다' + NL),
  },
  {
    // 맨 각주의 같은 줄 항목 — 146l273 과 같다 (같은 발견. 2829086 부터 놓치고 main 은 잡는다)
    id: '146l273d 각주의 같은 줄 항목 뒤 게으른 줄로 이은 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '[^b]: - [가' + NL + '나](nope.md)' + NL),
  },
  {
    // 각주 안 항목의 몸 칸(여섯 칸)에 못 미친 `-|-` 는 게으른 줄이라 GitHub 은 링크로 잇는다. 그 항목을 모르던 동안 각주 몸 칸으로 재어
    // 표를 열고 끊었다 (Claude 리뷰어 29차 회귀 리뷰 발견 1. 2829086 부터 놓치다 8856664 만 잡았고 da5875a 의 itemC 가 다시 놓쳤다. main 은 잡는다)
    id: '146l273e 각주 안 항목 몸 칸에 못 미친 구분 줄 꼴 앞 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '[^b]: - y' + NL + '      [참고 | z' + NL + '    -|-' + NL + '      다](nope.md) 를 본다.' + NL),
  },
  {
    // 각주 안 각주(`[^b]: [^c]: `)의 몸은 여덟 칸이다 — 네 칸의 `-|-` 는 게으른 줄이라 GitHub 은 링크로 잇는다 (같은 리뷰의 참고 꼴.
    // 2829086 부터 놓치고 main 은 잡는다)
    id: '146l273f 각주 안 각주 몸 칸에 못 미친 구분 줄 꼴 앞 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '참조[^b] 와 참조[^c] 를 본다.' + NL + '' + NL + '[^b]: [^c]: y' + NL + '' + NL + '        [참고 | z' + NL + '    -|-' + NL + '        다](nope.md) 를 본다.' + NL),
  },
  {
    // 각주 안 항목의 둘째 문단 — 항목 몸 칸에서 두 칸의 `-|-` 는 구분 줄이라 GitHub 은 표 머리로 끊어 맨 §1 을 그린다 (같은 리뷰의 참고 꼴.
    // 8856664 부터 밝히고 main 은 운다)
    id: '146l273g 각주 안 항목 둘째 문단의 몸에 맞춘 구분 줄이 머리로 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '[^b]: - y' + NL + '' + NL + '      [참고 §1 | z' + NL + '        -|-' + NL + '      다](plan.md) 를 본다.' + NL),
  },
  {
    // 각주 몸의 항목 표지 뒤 탭은 줄의 칸에서 센다 — `[^t3]: -` 뒤 탭은 8 열에서 12 열까지라 항목 몸은 아홉 칸이고, 여덟 칸의 `-|-` 는
    // 게으른 줄이라 GitHub 은 링크로 잇는다. 각주 몸 칸(네 칸)에서 세면 몸을 여덟 칸으로 보아 표로 끊는다 (29차 고침의 탭 탐침.
    // 2829086 부터 놓치고 main 은 잡는다)
    id: '146l273h 각주 몸 항목 표지 뒤 탭의 칸을 줄에서 세어 구분 줄 꼴 앞 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '참조[^t3] 를 본다.' + NL + '' + NL + '[^t3]: -\t[참고 | z' + NL + '        -|-' + NL + '        다](nope.md)' + NL),
  },
  {
    // 각주 정의는 문단을 끊는다 — GitHub 은 `[참고 §1` 를 한 문단으로 끝내고 새 각주를 연다(맨 §1) (2026-12-14 #120 Claude 리뷰어 29차
    // 부류 탐색 C 의 맨 문단 꼴. 2829086 부터 밝히고 main 은 운다)
    id: '146l273i 문단 뒤 각주 정의가 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^z] 를 본다.' + NL + '' + NL + '[참고 §1' + NL + '[^z]: 다](plan.md)' + NL),
  },
  {
    // 항목 문단 뒤 — 146l273i 와 같다
    id: '146l273j 항목 문단 뒤 각주 정의가 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^z] 를 본다.' + NL + '' + NL + '- [참고 §1' + NL + '  [^z]: 다](plan.md)' + NL),
  },
  {
    // 인용 문단 뒤 — 146l273i 와 같다
    id: '146l273k 인용 문단 뒤 각주 정의가 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^z] 를 본다.' + NL + '' + NL + '> [참고 §1' + NL + '> [^z]: 다](plan.md)' + NL),
  },
  {
    // 게으른 자리 — 항목 몸 밖의 각주 정의도 게으른 이음이 아니라 새 각주다
    id: '146l273l 항목 문단 뒤 몸 밖 각주 정의가 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^z] 를 본다.' + NL + '' + NL + '- [참고 §1' + NL + '[^z]: 다](plan.md)' + NL),
  },
  {
    // 각주 문단 뒤 다음 각주 정의 — 29차 부류 탐색 C 의 꼴이다
    id: '146l273m 항목 안 각주 문단 뒤 다음 각주 정의가 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^b] 와 참조[^z] 를 본다.' + NL + '' + NL + '- [^b]: [참고 §1' + NL + '[^z]: 다](plan.md)' + NL),
  },
  {
    // 인용 안 인용의 각주 몸은 몸 칸을 모른다 — 네 칸 들여 쓴 `- 다` 는 각주 몸의 항목이라 GitHub 은 머리 줄을 끊는다(맨 §1). 맨 문단으로
    // 기억하던 동안 문단을 끊지 못하는 들여 쓴 줄로 읽어 확실히 이었다 (2026-12-14 #120 Claude 리뷰어 29차 부류 탐색 B. f86c8af 가 낳았고
    // main 은 운다)
    id: '146l273n 인용 안 인용 속 각주 몸의 항목 줄이 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '> > [^b]: [참고 §1' + NL + '> >     - 다](plan.md)' + NL),
  },
  {
    // 항목 안 인용의 각주 몸 — 146l273n 과 같다 (같은 발견. 2829086 부터 밝히고 main 은 운다)
    id: '146l273o 항목 안 인용 속 각주 몸의 인용 줄이 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '- > [^b]: [참고 §1' + NL + '  >     > 다](plan.md)' + NL),
  },
  {
    // 각주 몸에 들지 않은 `2.` 는 인용 아래 새 목록이다 — 각주 문단은 맞은 컨테이너가 아니라 이 줄이 게으르게 잇지 못한다(맨 §1)
    // (같은 발견. f86c8af 가 낳았고 main 은 운다)
    id: '146l273p 인용 안 인용 속 각주 몸 밖 번호 항목이 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '> > [^b]: [참고 §1' + NL + '> > 2. 다](plan.md)' + NL),
  },
  {
    // 인용 안 인용 속 항목의 각주 몸 — 146l273n 과 같다 (29차 고침의 탐침. fad34e0 가 낳았고 main 은 운다)
    id: '146l273q 인용 안 인용 속 항목 각주 몸의 항목 줄이 끊은 링크 꼴 글의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '> > - [^b]: [참고 §1' + NL + '> >       - 다](plan.md)' + NL),
  },
  {
    // 각주 안 항목 몸(여섯 칸)에도 각주 몸(네 칸)에도 못 미친 두 칸 줄은 게으른 이음이라 GitHub 은 링크 안에 §1 을 그린다 (29차 고침의
    // 탐침. 2829086 부터 울고 main 도 운다)
    id: '146l273r 각주의 같은 줄 항목 뒤 게으른 줄로 이은 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '[^b]: - [참고 §1' + NL + '  다](plan.md)' + NL),
  },
  {
    // 각주 몸 칸(네 칸)의 `>` 줄은 각주 안 인용의 이음이라 GitHub 은 링크 안에 §1 을 그린다 — 각주 정의가 문단을 끊는다고 해서 각주
    // 몸 안 줄까지 끊지 않는다 (29차 고침의 탐침. main 은 운다)
    id: '146l273s 각주의 같은 줄 인용 뒤 몸 칸 인용 줄로 이은 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '참조[^b] 를 본다.' + NL + '' + NL + '[^b]: > [참고 §1' + NL + '    > 다](plan.md)' + NL),
  },
  {
    // 각주 몸의 둘째 항목 표지 뒤 탭도 줄의 칸에서 센다 — `[^t3]: - -` 뒤 탭은 10 열에서 12 열까지라 안쪽 항목 몸은 아홉 칸이다. 첫 항목
    // 뒤 칸을 항목 몸 칸(여섯)으로 두면 여덟 칸으로 보아 `-|-` 를 표로 끊는다 (29차 고침의 돌연변이 시험. 2829086 부터 놓치고 main 은 잡는다)
    id: '146l273t 각주 몸 겹친 항목 표지 뒤 탭의 칸을 줄에서 세어 구분 줄 꼴 앞 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '참조[^t3] 를 본다.' + NL + '' + NL + '[^t3]: - -\t[참고 | z' + NL + '        -|-' + NL + '        다](nope.md)' + NL),
  },
  {
    // 각주 이름의 칸은 UTF-8 바이트다 — cmark-gfm 은 블록 머리를 ASCII 로 여겨 `가` 를 세 칸으로 민다. `[^가1]: -⇥` 의 탭은 두 칸이라 항목 몸이
    // 일곱 칸이고, 열두 칸 `-|-` 는 들여 쓴 줄이라 표가 아니다. 글자로 세면 탭이 네 칸 · 몸이 아홉 칸이라 구분 줄로 받아 링크를 놓친다
    // (2026-12-14 #120 30차 고침의 바이트 격자. 2829086 부터 놓치고 main 은 잡는다)
    id: '146l273u 각주 이름을 바이트로 세어 항목 표지 뒤 탭 폭을 재고 들여 쓴 구분 줄 꼴 앞 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '참조[^가1] 를 본다.' + NL + '' + NL + '[^가1]: -\t[참고 | z' + NL + '            -|-' + NL + '            다](nope.md)' + NL),
  },
  {
    // 146l273u 의 거울 — 항목 몸 일곱 칸에 한 칸 더 들인 여덟 칸 `-|-` 는 항목 안 구분 줄이라 GitHub 은 표를 열고 머리 칸 `[참고 §1` 의 § 는 맨
    // § 다. 글자로 센 30차 시안만 몸을 아홉 칸으로 재 놓쳤다 (2026-12-14 #120 30차 고침의 바이트 격자. 모든 커밋과 main 이 잡는다)
    id: '146l273v 각주 이름을 바이트로 세어 항목 몸에 맞춘 구분 줄이 연 표의 머리 칸 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^가1] 를 본다.' + NL + '' + NL + '[^가1]: -\t[참고 §1 | z' + NL + '        -|-' + NL + '        다](plan.md)' + NL),
  },
  {
    // 각주 이름에는 `]` · 공백 · 탭 · 줄바꿈 밖의 글자가 다 든다 — NBSP 도 이름이라 GitHub 은 `[^a␣b]:` 로 새 각주를 열어 앞 문단을 끊고
    // `[참고 §1` 의 § 는 맨 § 다. JS `\s` 로 이름을 막던 동안 한 문단으로 이었다 (2026-12-14 #120 Claude 리뷰어 30차 부류 탐색 MAJOR-1 ·
    // 회귀 리뷰 발견 1. 2829086 부터 밝히고 main 은 운다)
    id: '146l274 NBSP 가 든 이름의 각주 정의가 끊은 앞 문단의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[참고 §1' + NL + '[^a\u00a0b]: 다](plan.md)' + NL),
  },
  {
    // 146l272f 의 이름에 NBSP 를 넣은 꼴 — 각주 몸 칸(+4)에 못 미친 게으른 `-|-` 는 각주 문단의 이음이라 GitHub 은 한 링크로 그린다.
    // 이름을 몰라 각주를 열지 않던 동안 항목 몸 칸의 구분 줄로 받아 표로 끊었다 (30차 부류 탐색 MAJOR-1. 2829086 부터 놓치고 main 은 잡는다)
    id: '146l274b NBSP 가 든 이름의 각주 몸 칸을 들어 게으른 구분 줄 꼴 너머 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '참조[^b\u00a0q] 를 본다.' + NL + '' + NL + '- [^b\u00a0q]: [가 | y' + NL + '  -|-' + NL + '  나](nope.md) | z' + NL),
  },
  {
    // U+3000 이름의 각주 몸(항목 몸 + 4 = 여섯 칸)에서 여덟 칸 `-|-` 는 각주 안 구분 줄이라 GitHub 은 표를 열고 머리 칸 `[참고 §1` 의 § 는 맨
    // § 다 (2026-12-14 #120 Claude 리뷰어 30차 회귀 리뷰 발견 1 (c). 8856664 부터 밝히고 main 은 운다)
    id: '146l274c 전각 공백이 든 이름의 항목 안 각주가 연 표의 머리 칸 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '참조[^a\u3000b] 를 본다.' + NL + '' + NL + '- [^a\u3000b]: [참고 §1 | y' + NL + '        -|-' + NL + '        다](plan.md)' + NL),
  },
  {
    // `\v` 도 이름 글자다 — 146l274 와 같다 (30차 부류 탐색 MAJOR-1)
    id: '146l274d 수직 탭이 든 이름의 각주 정의가 끊은 앞 문단의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[참고 §1' + NL + '[^a\vb]: 다](plan.md)' + NL),
  },
  {
    // 146l274 의 거울 — 이름에 스페이스가 들면 각주 정의가 아니라 GitHub 은 문단을 이어 링크 안에 §1 을 그린다 (2026-12-14 #120 31차
    // 고침의 탐침). #122 1차 고침부터 `[^a b]:` 는 각주 이름이 아니라 정의 꼴이라, 문단 이음 줄이어도 그 대상을 확인하고(conventions —
    // 헛경보 쪽) 그 줄부터 정의 영역이라 줄을 건너는 링크로 § 를 밝히지 않는다 — 헛경보로 운다. 이름의 스페이스 규칙(FOOTNOTE_NAME)은
    // 147zc · 147ze 가 지킨다(스페이스를 받는 FOOTNOTE_NAME 을 주입하면 둘이 붉다)
    id: '146l274e 스페이스가 든 이름은 각주가 아니라 정의 꼴로 본다 — 이은 링크 글 안 § 는 헛경보로 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> 다](plan.md)', '무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[참고 §1' + NL + '[^a b]: 다](plan.md)' + NL),
  },
  {
    // 인용 안 항목의 몸 `<div>` 는 HTML 블록이라 항목 몸 칸의 `>   - [참고 §1` 은 그 블록의 날글이다 — GitHub 은 그 줄을 <div> 안 글로
    // 그리고 `> 다](plan.md)` 는 항목 밖 새 문단이라 맨 § 가 남는다. 새 항목 문단으로 확실히 열어 이었다 (2026-12-14 #120 Claude 리뷰어
    // 30차 회귀 리뷰 발견 2. 2829086 부터 밝히고 main 은 운다)
    id: '146l275 인용 안 항목이 연 HTML 블록 속 항목 꼴 줄을 새 항목으로 잇지 않고 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - <div>' + NL + '>   - [참고 §1' + NL + '> 다](plan.md)' + NL),
  },
  {
    // 항목 안 인용의 항목(`- > - <div>`)도 같다 (31차 고침의 탐침. 2829086 부터 밝히고 main 은 운다)
    id: '146l275b 항목 안 인용 속 항목이 연 HTML 블록 속 항목 꼴 줄의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > - <div>' + NL + '  >   - [참고 §1' + NL + '  > 다](plan.md)' + NL),
  },
  {
    // 7 꼴 태그(`<span>`)도 항목 첫 줄에서는 HTML 블록을 연다 — 번호 항목 몸 세 칸의 `>    - [참고 §1` 은 블록의 날글이다 (31차 고침의 탐침.
    // 2829086 부터 밝히고 main 은 운다)
    id: '146l275c 인용 안 번호 항목이 연 7 꼴 HTML 블록 속 항목 꼴 줄의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> 1. <span>' + NL + '>    - [참고 §1' + NL + '> 다](plan.md)' + NL),
  },
  {
    // 블록 안 헤딩 꼴 줄이 흉내 문단을 끝낸 뒤의 `>   [참고 §1` 도 블록의 날글이다 — 확실한 맨 문단으로 열었다 (31차 고침의 탐침.
    // 2829086 부터 밝히고 main 은 운다)
    id: '146l275d 인용 안 항목이 연 HTML 블록 속 헤딩 꼴 줄 뒤 글 줄을 확실한 문단으로 열지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - <div>' + NL + '>   # h' + NL + '>   [참고 §1' + NL + '> 다](plan.md)' + NL),
  },
  {
    // 빈 인용 줄은 그 HTML 블록을 닫는다 — 뒤 `>   - [참고 §1` 은 항목 안 새 항목이고 `>     다](plan.md)` 로 이은 링크 안에 §1 이 있다
    // (31차 고침의 탐침 — 빈 인용 줄에서 기억을 끄지 않던 시안이 울었다)
    id: '146l275e 빈 인용 줄이 닫은 HTML 블록 뒤 항목으로 이은 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - <div>' + NL + '>' + NL + '>   - [참고 §1' + NL + '>     다](plan.md)' + NL),
  },
  {
    // 블록 안 헤딩 꼴 줄 뒤 `>   > [참고 §1` 도 블록의 날글이다 — 흉내 인용 문단으로 확실히 열었다 (31차 고침의 격자. 2829086 부터
    // 밝히고 main 은 운다)
    id: '146l275f 인용 안 항목이 연 HTML 블록 속 인용 꼴 줄을 확실한 인용 문단으로 열지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - <div>' + NL + '>   # h' + NL + '>   > [참고 §1' + NL + '> 다](plan.md)' + NL),
  },
  {
    // 들여 쓰지 않은 항목 줄은 앞 항목 밖이라 블록이 닫힌다 — `> - [참고 §1` 은 새 항목이고 `>   다](plan.md)` 로 이은 링크 안에 §1 이 있다
    // (31차 고침의 탐침)
    id: '146l275g HTML 블록을 연 항목 뒤 형제 항목으로 이은 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - <div>' + NL + '> - [참고 §1' + NL + '>   다](plan.md)' + NL),
  },
  {
    // 맨 빈 줄은 인용과 그 HTML 블록을 닫는다 — 뒤 새 인용의 `>   - [참고 §1` 은 항목이고 `>     다](plan.md)` 로 이은 링크 안에 §1 이
    // 있다 (31차 고침의 탐침 — 기억을 끄는 자리마다 pass 꼴을 둔다)
    id: '146l275h 빈 줄 뒤 새 인용의 항목으로 이은 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - <div>' + NL + '' + NL + '>   - [참고 §1' + NL + '>     다](plan.md)' + NL),
  },
  {
    // 인용 밖 헤딩은 인용과 그 블록을 닫는다 — 146l275h 와 같다 (31차 고침의 탐침)
    id: '146l275i 인용 밖 헤딩 뒤 새 인용의 항목으로 이은 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - <div>' + NL + '# h' + NL + '>   - [참고 §1' + NL + '>     다](plan.md)' + NL),
  },
  {
    // 같은 줄에서 닫힌 `<pre>x</pre>` 는 뒤 줄을 삼키지 않는다 — `>   - [참고 §1` 은 항목 안 항목이고 게으른 `> 다](plan.md)` 로 이은
    // 링크 안에 §1 이 있다 (31차 고침의 탐침)
    id: '146l275j 같은 줄에서 닫힌 HTML 블록 뒤 항목으로 이은 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - <pre>x</pre>' + NL + '>   - [참고 §1' + NL + '> 다](plan.md)' + NL),
  },
  {
    // 들여 쓰지 않은 형제 항목(`> - x`)이 그 블록을 닫은 뒤의 `>   - [참고 §1` 은 형제 항목 안 항목이고 `>     다](plan.md)` 로 이은 링크
    // 안에 §1 이 있다 — 기억을 그 줄에서 끄지 않으면 블록 안으로 보아 운다 (31차 고침의 돌연변이 시험)
    id: '146l275k 형제 항목이 닫은 HTML 블록 뒤 항목으로 이은 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - <div>' + NL + '> - x' + NL + '>   - [참고 §1' + NL + '>     다](plan.md)' + NL),
  },
  {
    // GFM 의 빈 줄은 스페이스 · 탭만 든 줄이다 — NBSP 줄은 글이라 GitHub 은 `[참고` · NBSP · `다](nope.md)` 를 한 링크로 그린다. `trim()` 으로
    // 빈 줄을 가르던 동안 그 줄에서 문단을 끊어 끊긴 링크를 놓쳤다 (31차 부류 탐색 MAJOR-1. 9665df9 부터 놓치고 main 은 잡는다)
    id: '146l276 NBSP 만 든 줄은 빈 줄이 아니라 그 줄을 넘는 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[참고' + NL + '\u00a0' + NL + '다](nope.md)' + NL),
  },
  {
    // 146l276 의 인용 꼴
    id: '146l276b 인용 안 NBSP 줄을 넘는 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> [참고' + NL + '> \u00a0' + NL + '> 다](nope.md)' + NL),
  },
  {
    // 6 꼴 HTML 블록은 빈 줄에서 닫힌다 — NBSP 줄은 블록의 글이라 GitHub 은 뒤 `[참고 §1` · `다](plan.md)` 도 블록 날글로 그려 맨 § 가 남는다.
    // 빈 줄로 보던 동안 블록을 닫고 뒤를 확실한 문단으로 이어 § 를 밝혔다 (31차 부류 탐색 MAJOR-1)
    id: '146l276c NBSP 줄은 HTML 블록을 닫지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '<div>' + NL + '\u00a0' + NL + '[참고 §1' + NL + '다](plan.md)' + NL),
  },
  {
    // NBSP 줄은 표 행이다 — GitHub 은 뒤 `[참고 §1` 도 표 칸으로 그려 링크가 없다. 빈 줄로 보던 동안 표를 끝내고 뒤를 한 문단으로 이었다
    // (31차 부류 탐색 MAJOR-1)
    id: '146l276d NBSP 줄은 표를 끝내지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + 'a|b' + NL + '-|-' + NL + '\u00a0' + NL + '[참고 §1' + NL + '다](plan.md)' + NL),
  },
  {
    // NBSP 줄이 문단을 잇고 있으니 뒤의 네 칸 들여 쓴 줄은 게으른 이음이지 코드가 아니다 — GitHub 은 맨 §1 을 그린다. main 도 숨기는
    // 꼴이고 같은 뿌리라 함께 닫힌다 (31차 부류 탐색 MINOR)
    id: '146l276e NBSP 줄 뒤 들여 쓴 줄을 코드로 숨기지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '글' + NL + '\u00a0' + NL + '    글 §1 이다' + NL),
  },
  {
    // 146l276 의 `\v` 꼴 — 세로 탭도 GFM 의 빈 줄 글자가 아니다
    id: '146l276f \\v 만 든 줄도 빈 줄이 아니다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[참고' + NL + '\v' + NL + '다](nope.md)' + NL),
  },
  {
    // 들여 쓴 코드 뒤의 NBSP 줄은 빈 줄이 아니라 문단을 연다 — 뒤 `    §1 본문` 은 그 문단의 게으른 이음이라 GitHub 은 맨 §1 을 그린다.
    // startsParagraph 가 NBSP 줄을 빈 줄로 보면 코드가 이어져 § 를 숨긴다 (32차 고침의 돌연변이 시험, 빈 줄 판정 자리마다)
    id: '146l276g NBSP 줄 뒤 네 칸 줄을 앞 코드에 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '    코드' + NL + '\u00a0' + NL + '    §1 본문' + NL),
  },
  {
    // 146l276g 의 인용 꼴 — 인용 몸의 빈 줄 판정 자리를 시험한다
    id: '146l276h 인용 안 NBSP 줄 뒤 네 칸 줄도 앞 코드에 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '>     코드' + NL + '> \u00a0' + NL + '>     §1 본문' + NL),
  },
  {
    // `> > [가` · `> > VT` · `> > 나` 는 한 문단이라 GitHub 은 `> 다](nope.md)` 까지 한 링크로 그린다 — 흉내 인용 기억이 VT 줄을 빈 줄로
    // 보면 끊어 그 끊긴 링크를 놓친다 (32차 고침의 돌연변이 시험)
    id: '146l276i 흉내 인용 문단 안 VT 줄을 넘는 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > [가' + NL + '> > \v' + NL + '> > 나' + NL + '> 다](nope.md) 를 본다.' + NL),
  },
  {
    // `> > -` 뒤 `> >NBSP` 는 빈 항목 다음 글이라 항목이 닫히지 않는다 — GitHub 은 `> >   > [다` · `> > > 라](nope.md)` 를 한 링크로 그린다.
    // 빈 줄로 보면 항목을 끝내 끊긴 링크를 놓친다 (32차 고침의 돌연변이 시험)
    id: '146l276j 빈 항목 뒤 NBSP 줄은 항목을 닫는 빈 줄이 아니다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > -' + NL + '> >\u00a0' + NL + '> >   > [다' + NL + '> > > 라](nope.md) 를 본다.' + NL),
  },
  {
    // `> > 10.` 항목 안 펜스가 닫힌 뒤의 `> >     NBSP` 는 항목 몸의 글이다 — GitHub 은 `> >     [가` · `> > 나](nope.md)` 를 한 링크로 그린다
    // (32차 고침의 돌연변이 시험)
    id: '146l276k 항목 안 펜스 뒤 NBSP 줄을 빈 줄로 보아 링크를 놓치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > 10. ```' + NL + '> >     코드' + NL + '> >     ```' + NL + '> >     \u00a0' + NL + '> >     [가' + NL + '> > 나](nope.md) 를 본다.' + NL),
  },
  {
    // `> >   ***` 뒤 `> >   NBSP` 는 문단을 연다 — 뒤 `> >   > [참고 §1` 은 그 문단을 끊는 인용이라 GitHub 은 맨 §1 을 그린다
    // (32차 고침의 돌연변이 시험)
    id: '146l276l 구분선 뒤 NBSP 줄을 빈 줄로 보아 항목 안 인용 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > - 가' + NL + '> >   - 나' + NL + '> >   ***' + NL + '> >   \u00a0' + NL + '> >   > [참고 §1' + NL + '> > > 다](plan.md) 를 본다.' + NL),
  },
  {
    // `- ` 뒤가 NBSP 로 시작해도 빈 항목이 아니라 GitHub 은 앞 문단을 끊고 새 목록을 연다 — 맨 §1 이다. 표지 뒤를 `\S` 로 보던 동안
    // 빈 항목으로 여겨 한 문단으로 이어 § 를 밝혔다 (31차 부류 탐색 MAJOR-2. 9665df9 부터 밝히고 main 은 운다)
    id: '146l277 표지 뒤 NBSP 로 시작하는 항목은 앞 문단을 끊는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[참고 §1' + NL + '- \u00a0다](plan.md)' + NL),
  },
  {
    // 146l277 의 `1.` 꼴
    id: '146l277b 번호 표지 뒤 NBSP 로 시작하는 항목도 앞 문단을 끊는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[참고 §1' + NL + '1. \u00a0다](plan.md)' + NL),
  },
  {
    // 146l277 의 `\v` 꼴
    id: '146l277c 표지 뒤 \\v 로 시작하는 항목도 앞 문단을 끊는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[참고 §1' + NL + '- \v다](plan.md)' + NL),
  },
  {
    // GFM 은 표 줄 앞의 스페이스 · 탭만 뗀다 — `NBSP|a` 는 칸이 둘이라 `-|-` 와 표를 이루고 GitHub 은 `[참고 §1` 을 따로 끊는다. `trim()` 으로
    // 칸을 세던 동안 칸 하나로 보아 한 문단으로 이어 § 를 밝혔다 (31차 부류 탐색 MAJOR-3)
    id: '146l278 앞 NBSP 칸을 세어 표 머리를 가린다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[참고 §1' + NL + '\u00a0|a' + NL + '-|-' + NL + '다](plan.md)' + NL),
  },
  {
    // `a|b|NBSP` 는 칸이 셋이라 `-|-` 와 표가 아니다 — GitHub 은 한 링크로 그린다. 칸 둘로 보던 동안 표로 끊어 끊긴 링크를 놓쳤다
    // (31차 부류 탐색 MAJOR-3)
    id: '146l278b 끝 NBSP 칸을 세어 표가 아닌 줄을 표로 끊지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[참고' + NL + 'a|b|\u00a0' + NL + '-|-' + NL + '다](nope.md)' + NL),
  },
  {
    // 146l278b 의 거울 — 줄 끝의 `\v` · `\f` 는 GitHub 도 떼어 `a|b|\v` 는 칸 둘인 표다. 끝도 스페이스 · 탭만 떼면 이 표를 놓쳐 § 를
    // 밝힌다 (31차 부류 탐색 MAJOR-3 의 시안 부작용)
    id: '146l278c 끝 \\v 는 칸이 아니다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[참고 §1' + NL + 'a|b|\v' + NL + '-|-' + NL + '다](plan.md)' + NL),
  },
  {
    // `\v` 만 든 줄은 빈 줄도 칸 없는 행도 아니다 — GitHub 은 표의 행(칸 하나)으로 그려 뒤 `[참고 §1` 도 표 칸이다. 줄 끝의 `\v` 를 떼면
    // 칸이 0 이 되어 표를 끝내고 뒤를 한 문단으로 이었다 (31차 고침 시안, 부류 탐색 격자 G2)
    id: '146l278d \\v 만 든 행은 표를 끝내지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + 'a|b' + NL + '-|-' + NL + '\v' + NL + '[참고 §1' + NL + '다](plan.md)' + NL),
  },
  {
    // 146l272n 의 머리 칸이 둘인 꼴 — 줄 머리 `\f` 는 구분 줄에서 떼지 않아 `\f| - |` 는 칸 둘이어도 구분 줄이 아니다. GitHub 은 표를 열지
    // 않고 링크 안에 §1 을 그린다. 칸 셈이 `\f` 를 떼지 않게 된 뒤로 146l272n 은 구분 줄 판정을 시험하지 못한다 — 이 꼴이 대신 문다
    // (31차 고침의 돌연변이 시험, VF)
    id: '146l278e 머리 칸 둘 뒤 줄 머리 폼피드 `| - |` 앞 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[참고 §1' + NL + 'a | 다](plan.md)' + NL + '\f| - |' + NL),
  },
  {
    // `<div` 뒤 NBSP 는 공백이 아니라 GitHub 은 HTML 블록을 열지 않고 한 링크로 그린다. `[\s>]` 로 보던 동안 6 꼴 블록으로 끊어
    // 끊긴 링크를 놓쳤다 (31차 부류 탐색 MAJOR-4. 9665df9 부터 놓치고 main 은 잡는다)
    id: '146l279 태그 이름 뒤 NBSP 는 HTML 블록 머리가 아니다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[참고' + NL + '<div\u00a0>다](nope.md)' + NL),
  },
  {
    // 146l279 의 거울 — `\v` · `\f` 는 GitHub 도 공백으로 보아 6 꼴 블록이 앞 문단을 끊는다. 맨 §1 이다
    id: '146l279b 태그 이름 뒤 \\v 는 HTML 블록 머리다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[참고 §1' + NL + '<div\v>다](plan.md)' + NL),
  },
  {
    // 146l279 를 고치면 `<div NBSP>` 가 7 꼴(`\s`)로 넘어가 뒤 줄을 블록으로 삼킬 수 있다 — GitHub 은 글로 그리고 뒤 링크를 그린다
    id: '146l279c 태그 이름 뒤 NBSP 인 줄을 7 꼴 블록으로 보지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '<div\u00a0>' + NL + '[가' + NL + '나](nope.md)' + NL),
  },
  {
    // 146l279 의 1 꼴 — `<pre NBSP>` 는 글이라 GitHub 은 한 링크로 그린다 (32차 고침의 돌연변이 시험)
    id: '146l279d 태그 이름 뒤 NBSP 는 pre 블록 머리가 아니다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[참고' + NL + '<pre\u00a0>다](nope.md)' + NL + '</pre>' + NL),
  },
  {
    // `> <div NBSP>` 는 글이라 뒤 `> ~~~` 펜스가 빈 줄을 품고 `> ~~~` 에서 닫힌다 — GitHub 은 `> §1 본문` 을 맨 §1 로 그린다. 7 꼴로
    // 보면 빈 줄까지 블록이라 펜스가 어긋나 § 를 코드로 숨긴다 (32차 고침의 돌연변이 시험)
    id: '146l279e 태그 이름 뒤 NBSP 인 줄은 7 꼴 블록이 아니라 펜스가 그 뒤를 연다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> <div\u00a0>' + NL + '> ~~~' + NL + '>' + NL + '> ~~~' + NL + '> §1 본문' + NL + '> ~~~' + NL),
  },
  {
    // 146l279e 의 속성 꼴(`<a NBSP b>`)
    id: '146l279f 속성 앞 NBSP 인 태그 줄도 7 꼴 블록이 아니다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> <a\u00a0b>' + NL + '> ~~~' + NL + '>' + NL + '> ~~~' + NL + '> §1 본문' + NL + '> ~~~' + NL),
  },
  {
    // 1–5 꼴 HTML 블록은 끝 표시까지 이어진다 — 빈 인용 줄 `>` 에서도 닫히지 않아 GitHub 은 뒤 `- [참고 §1` 을 블록 날글로 그린다(맨 §).
    // 빈 인용 줄에서 기억을 끄던 동안 뒤를 확실한 문단으로 이어 § 를 밝혔다 (31차 회귀 리뷰 MAJOR-1. 6c96f99 도 밝히고 main 은 운다)
    id: '146l280 인용 안 항목의 textarea 블록은 빈 인용 줄을 넘어 이어진다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - <textarea>' + NL + '>' + NL + '>   - [참고 §1' + NL + '>     다](plan.md)' + NL),
  },
  {
    // 146l280 의 `- > - <style>` 꼴
    id: '146l280b 항목 안 인용의 style 블록도 빈 인용 줄을 넘어 이어진다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > - <style>' + NL + '  >' + NL + '  >   - [참고 §1' + NL + '  >     다](plan.md)' + NL),
  },
  {
    // 146l280 의 두 빈 인용 줄 꼴 — 둘째 빈 줄은 문단 밖 인용 갈래로 온다
    id: '146l280c 빈 인용 줄이 둘이어도 script 블록은 이어진다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - <script>' + NL + '>' + NL + '>' + NL + '>   - [참고 §1' + NL + '>     다](plan.md)' + NL),
  },
  {
    // 146l280 의 `>  ` 꼴 — 뒤를 `>   [참고 §1` · `> 다](plan.md)` 로 둔다
    id: '146l280d 공백만 든 인용 줄도 textarea 블록을 닫지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - <textarea>' + NL + '>  ' + NL + '>   [참고 §1' + NL + '> 다](plan.md)' + NL),
  },
  {
    // `> - <div>` 블록 속 `>   NBSP` 는 빈 줄이 아니라 블록이 이어진다 — GitHub 은 뒤 `>   [참고 §1` 도 블록 날글로 그린다(맨 §)
    // (32차 고침의 돌연변이 시험)
    id: '146l280e 인용 안 항목의 div 블록 속 NBSP 줄은 블록을 닫지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - <div>' + NL + '>   # h' + NL + '>   \u00a0' + NL + '>   [참고 §1' + NL + '> 다](plan.md)' + NL),
  },
  {
    // 7 꼴 태그 뒤 줄 끝의 `\f` 는 블록을 연다 — GitHub 은 뒤 두 줄을 블록 날글로 그려 맨 §1 이다. 끝을 스페이스 · 탭만 받던 동안
    // 문단으로 보아 링크로 이어 § 를 밝혔다 (32차 회귀 리뷰 발견 1. 2829086 부터 밝히고 main 은 운다)
    id: '146l281 7 꼴 태그 뒤 줄 끝의 \f 는 HTML 블록을 연다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '<a>\f' + NL + '[참고 §1' + NL + '다](plan.md)' + NL + '</a>' + NL),
  },
  {
    // 146l281 의 닫는 태그 꼴
    id: '146l281b 닫는 태그 뒤 \f 도 HTML 블록을 연다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '</a>\f' + NL + '[참고 §1' + NL + '다](plan.md)' + NL),
  },
  {
    // 146l281 의 인용 안 항목 꼴 — 탭 뒤 `\f`
    id: '146l281c 인용 안 항목의 태그 뒤 탭과 \f 도 HTML 블록을 연다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - <a>\t\f' + NL + '>   [참고 §1' + NL + '>   다](plan.md)' + NL + '>   </a>' + NL),
  },
  {
    // 146l281 의 대조 — 태그 뒤 `\v` 는 블록을 열지 않아 GitHub 은 문단 안 링크로 그린다(§ 가 링크 글 안)
    id: '146l281d 태그 뒤 \v 는 HTML 블록을 열지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '<a>\v' + NL + '[참고 §1' + NL + '다](plan.md)' + NL + '</a>' + NL),
  },
  {
    // 두 겹 인용 안의 1–5 꼴 블록도 같은 깊이 빈 인용 줄 `> >` 을 넘어 끝 표시까지 이어진다 — GitHub 은 뒤 두 줄을 블록 날글로
    // 그려 맨 §1 이다. 흉내 이음(runs)이 같은 깊이 빈 줄에서 멈추던 동안 확실한 문단으로 이어 § 를 밝혔다 (32차 부류 탐색 MAJOR-1.
    // f86c8af 부터 밝히고 main 은 운다)
    id: '146l282 두 겹 인용 안의 textarea 블록은 빈 인용 줄을 넘어 이어진다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > <textarea>' + NL + '> >' + NL + '> > [참고 §1' + NL + '> > 다](plan.md)' + NL + '> > </textarea>' + NL),
  },
  {
    // 146l282 의 항목 안 두 겹 인용 꼴
    id: '146l282b 항목 안 두 겹 인용의 script 블록도 빈 인용 줄을 넘어 이어진다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > > <script>' + NL + '  > >' + NL + '  > > [참고 §1' + NL + '  > > 다](plan.md)' + NL + '  > > </script>' + NL),
  },
  {
    // 146l282 의 대조 — 더 얕은 빈 줄 `>` 은 안쪽 인용을 닫아 블록도 끝난다. GitHub 은 뒤를 새 인용 문단의 링크로 그린다
    id: '146l282c 더 얕은 빈 인용 줄은 두 겹 인용의 textarea 블록을 닫는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > <textarea>' + NL + '>' + NL + '> > [참고 §1' + NL + '> > 다](plan.md)' + NL),
  },
  {
    // 146l282 의 대조 — 끝 표시를 본 뒤의 같은 깊이 빈 줄은 블록 밖이라 뒤는 새 문단의 링크다
    id: '146l282d 끝 표시 뒤의 빈 인용 줄 다음은 새 문단이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > <textarea>x' + NL + '> > </textarea>' + NL + '> >' + NL + '> > [참고 §1' + NL + '> > 다](plan.md)' + NL),
  },
  {
    // 146l282 의 문단 뒤 꼴 — 1 꼴은 문단을 끊고 블록을 연다
    id: '146l282e 두 겹 인용 문단 뒤의 style 블록도 빈 인용 줄을 넘어 이어진다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > 가' + NL + '> > <style>' + NL + '> >' + NL + '> > [참고 §1' + NL + '> > 다](plan.md)' + NL + '> > </style>' + NL),
  },
  {
    // 인용 안 항목의 몸이 인용이고 그 인용이 1–5 꼴 블록을 열면 블록은 그 인용 안에서 빈 줄을 넘어 이어진다 — GitHub 은 맨 §1 이다.
    // 항목 표지만 떼어 몸의 인용 표지 뒤 HTML 을 못 보던 동안 확실한 문단으로 이어 § 를 밝혔다 (32차 부류 탐색 MAJOR-2. f86c8af 부터
    // 밝히고 main 은 운다)
    id: '146l283 인용 안 항목 몸 인용의 textarea 블록은 빈 인용 줄을 넘어 이어진다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> - > <textarea>' + NL + '>   >' + NL + '>   > [참고 §1' + NL + '>   > 다](plan.md)' + NL + '>   > </textarea>' + NL),
  },
  {
    // 146l283 의 번호 항목 꼴
    id: '146l283b 인용 안 번호 항목 몸 인용의 style 블록도 이어진다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> 1. > <style>' + NL + '>    >' + NL + '>    > [참고 §1' + NL + '>    > 다](plan.md)' + NL + '>    > </style>' + NL),
  },
  {
    // 146l283 의 항목 안 인용 속 항목 꼴(인용 첫 줄 갈래)
    id: '146l283c 항목 안 인용 속 항목 몸 인용의 textarea 블록도 이어진다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- > - > <textarea>' + NL + '  >   >' + NL + '  >   > [참고 §1' + NL + '  >   > 다](plan.md)' + NL + '  >   > </textarea>' + NL),
  },
  // 147 계열 — 참조식 링크 (2026-12-14, #120 의 남긴 것. Grok 설계 판정 main 25aa9a0 · 판정은 매 꼴 GitHub 렌더).
  // 정의 줄(`[이름]: 대상`)의 대상을 검사 4 가 쓰임과 상관없이 직접 확인하고, 이름이나 대상이 다음 줄로 넘어간 정의는
  // 읽지 못하니 실패한다. 정의된 이름과 맞는 `[이름]` 을 글에 품은 인라인 링크(또는 `[글][이름](x)` 처럼 바로 앞 대괄호와
  // 참조식 링크를 이룰 수 있는 것)는 대상을 확인하되 § 를 밝히지 않는다 — GitHub 은 안쪽 참조식 링크를 맺고 바깥을 글자로 그린다.
  {
    id: '147 참조 정의의 끊긴 대상은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '[r1]: nope.md' + NL),
  },
  {
    id: '147b 인용 안 참조 정의의 끊긴 대상도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> [r1]: nope.md' + NL + NL + '[가][r1] 를 본다.' + NL),
  },
  {
    id: '147c 목록 항목 안 참조 정의의 끊긴 대상도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '- [r1]: nope.md' + NL + NL + '[가][r1] 를 본다.' + NL),
  },
  {
    // 꺾쇠는 대상이 아니다 — 메시지가 `<nope.md>` 면 꺾쇠를 벗기지 않은 것이다
    id: '147d 꺾쇠로 감싼 참조 정의 대상은 꺾쇠를 벗겨 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '[r1]: <nope.md>' + NL),
  },
  {
    id: '147e 쌍점 뒤 공백 없는 참조 정의도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '[r1]:nope.md' + NL),
  },
  {
    // 같은 줄의 제목은 대상이 아니다 — 대상째 보면 `plan.md "제목"` 이 끊긴 링크로 운다
    id: '147f 참조 정의의 제목은 대상이 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + "[r1]: plan.md \"제목\"" + NL + "[r2]: plan.md '제목'" + NL),
  },
  {
    // 같은 이름의 정의가 둘이면 GitHub 은 앞의 것을 쓰지만(뒤 정의는 그리지 않는다), 게이트는 정의 줄마다 확인한다 — 헛경보 쪽이다
    id: '147g 참조 정의 줄은 모두 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[r1]: plan.md' + NL + '[r1]: nope.md' + NL),
  },
  {
    // 제목이 다음 줄로 넘어가도 정의다(GitHub) — 대상은 첫 줄에 있다
    id: '147h 제목이 여러 줄인 참조 정의의 대상도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '[r1]: nope.md "여러' + NL + '줄"' + NL),
  },
  {
    id: '147i 대상이 다음 줄인 참조 정의는 읽지 못해 운다',
    expect: 'fail',
    mentions: ['여러 줄에 걸친 참조 정의'],
    mutate: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '[r1]:' + NL + 'nope.md' + NL),
  },
  {
    // 이름이 여러 줄인 정의(`[r` / `x]: 대상`)도 GitHub 은 정의로 센다 — 인용 안이어도 같다
    id: '147j 이름이 여러 줄인 참조 정의는 읽지 못해 운다',
    expect: 'fail',
    mentions: ['여러 줄에 걸친 참조 정의'],
    mutate: append('docs/spec.md', NL + '> [r' + NL + '> x]: nope.md' + NL + NL + '[가][r x] 를 본다.' + NL),
  },
  {
    // 빈 꺾쇠는 빈 대상이다(GitHub 은 href="" 로 그린다) — 확인할 파일이 없다
    id: '147k 빈 꺾쇠 참조 정의는 확인할 대상이 없다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '[r1]: <>' + NL),
  },
  {
    // 코드 안의 정의 꼴은 정의가 아니다(GitHub) — 펜스·들여 쓴 코드
    id: '147l 코드 안의 참조 정의 꼴은 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '```text' + NL + '[r1]: nope.md' + NL + '[r2]:' + NL + 'x]: nope.md' + NL + '```' + NL + NL + '    [r3]: nope.md' + NL),
  },
  {
    // 각주 정의(`[^이름]:`)는 참조 정의가 아니다 — 그 뒤 글은 각주의 몸이다
    id: '147m 각주 정의는 참조 정의가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '본문[^r1] 을 본다.' + NL + NL + '[^r1]: nope.md' + NL),
  },
  {
    id: '147n 있는 대상의 참조 정의는 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[가][r1] 와 [r1] 을 본다.' + NL + NL + '[r1]: plan.md' + NL),
  },
  {
    // I2 — 안쪽 `[b][r1]` 이 링크라 바깥은 글자다. GitHub 은 §1 을 맨 § 로 그린다
    id: '147o 정의된 참조식 링크를 품은 바깥 링크 뒤의 § 는 맨 § 다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[가 [나][r1] 다](plan.md) §1 을 본다.' + NL + NL + '[r1]: plan.md' + NL),
  },
  {
    // I3 — 안쪽이 줄임꼴(`[r1]`)이어도 같다
    id: '147p 정의된 줄임 참조를 품은 바깥 링크 뒤의 § 는 맨 § 다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[가 [r1] 다](plan.md) §1 을 본다.' + NL + NL + '[r1]: plan.md' + NL),
  },
  {
    // 이름은 대소문자를 가리지 않는다 — 유니코드 대소문자 접기(ẞ 와 ss)도 GitHub 은 같은 이름으로 본다
    id: '147q 대소문자만 다른 이름도 정의와 맞는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2'],
    mutate: append('docs/spec.md', NL + '[가 [AbC] 다](plan.md) §1 과 [가 [ẞ] 다](plan.md) §2 를 본다.' + NL + NL + '[abc]: plan.md' + NL + '[ss]: plan.md' + NL),
  },
  {
    // 이름 안의 공백은 하나로 접는다 — 인용·목록의 이음 줄을 건너는 이름은 표지를 떼고 본다
    id: '147r 공백이 다른 이름과 줄을 건너는 이름도 정의와 맞는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3'],
    mutate: append('docs/spec.md', NL + '[가 [B   C] 다](plan.md) §1 을 본다.' + NL + NL + '> [가 [b' + NL + '> c] 다](plan.md) §2' + NL + NL + '- [가 [b' + NL + '  c] 다](plan.md) §3' + NL + NL + '[b c]: plan.md' + NL),
  },
  {
    // 정의가 없는 안쪽 대괄호는 글자라 바깥이 링크다(GitHub) — 그 뒤의 § 는 밝혀졌다
    id: '147s 정의 없는 안쪽 대괄호는 바깥 링크를 막지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[가 [zz] 다](plan.md) §1 과 [가][zz](plan.md) §1 을 본다.' + NL + NL + '[r1]: plan.md' + NL),
  },
  {
    // `[글][이름](x)` — GitHub 은 앞 둘을 참조식 링크로 맺고 `(x)` 를 글자로 둔다. 게이트가 `[이름](x)` 를 인라인 링크로 잡으면
    // 그 뒤 § 를 밝힌 것으로 쳤다
    id: '147t 참조식 링크 바로 뒤 괄호의 § 는 맨 § 다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2'],
    mutate: append('docs/spec.md', NL + '[가][r1](plan.md) §1 과 [r1][](plan.md) §2 를 본다.' + NL + NL + '[r1]: plan.md' + NL),
  },
  {
    // § 를 밝히지 못하는 링크도 대상은 확인한다 — 바깥이 글자여도 게이트는 운다(헛경보 쪽)
    id: '147u 참조식 링크를 품은 바깥 링크의 대상도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[가 [나][r1] 다](nope.md) 를 본다.' + NL + NL + '[r1]: plan.md' + NL),
  },
  {
    // 정의된 이름이어도 바로 뒤가 `(대상)` 이면 인라인 링크가 이긴다(GitHub) — 앞이 `]` 가 아니면 § 를 밝힌다
    id: '147v 정의된 이름의 인라인 링크는 § 를 밝힌다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[r1](plan.md) §1 을 본다.' + NL + NL + '[r1]: plan.md' + NL),
  },
  {
    // 정의 이름의 앞뒤 공백은 떼고 맞춘다(GitHub)
    id: '147w 앞뒤 공백이 든 정의 이름도 맞는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[가 [r9] 다](plan.md) §1 을 본다.' + NL + NL + '[ r9 ]: plan.md' + NL),
  },
  {
    // CRLF 줄의 정의 — 줄 끝 `\r` 을 떼고 본다. `.` 로 읽던 판은 `\r` 에서 머리가 맞지 않아 Windows 작업 트리에서만 놓쳤다
    // (지금 머리는 `\r` 을 넘어 읽고, 떼지 않아도 검사 4 가 대상 끝의 `\r` 을 다듬는다 — 147zs)
    id: '147x CRLF 줄의 참조 정의도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', CRLF + '[가][r1] 를 본다.' + CRLF + CRLF + '[r1]: nope.md' + CRLF),
  },
  {
    // 이음 줄의 `2. c` 는 문단을 끊지 못해 이름의 글자다(GitHub) — 이음 줄 머리의 표지로 떼던 동안 정의 `[b 2. c]` 와 어긋나
    // 바깥 링크로 § 를 밝혔다 (2026-12-14 #122 1차 리뷰 A)
    id: '147y 게으른 이음 줄의 번호 꼴도 이름으로 맞춘다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[가 [b' + NL + '2. c] 다](plan.md) §1 을 본다.' + NL + NL + '[b 2. c]: plan.md' + NL),
  },
  {
    // 인용 안 이음 줄 — `>` 는 진짜 표지라 지우고 `2.` 는 글자라 두고 맞춘다
    id: '147z 인용 안 이음 줄의 번호 꼴도 이름으로 맞춘다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> [가 [b' + NL + '> 2. c] 다](plan.md) §1 을 본다.' + NL + NL + '[b 2. c]: plan.md' + NL),
  },
  {
    // 정의가 다른 이름뿐이면 안쪽 대괄호는 글자라 바깥이 링크다(GitHub) — 표지를 지워 넓게 맞춰도 다른 이름과는 맞지 않는다
    id: '147za 이음 줄 번호 꼴의 이름이 정의되지 않았으면 바깥 링크로 § 를 밝힌다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[가 [b' + NL + '2. c] 다](plan.md) §1 을 본다.' + NL + NL + '[zz]: plan.md' + NL),
  },
  {
    // 이름의 끝 줄에 `\]` 가 들어도 여러 줄 정의다(GitHub) — `[`·`]` 없는 글자로만 끝 줄을 찾던 동안 그 끊긴 대상이 통과했다
    id: '147zb 이스케이프 대괄호가 든 여러 줄 정의도 실패한다',
    expect: 'fail',
    mentions: ['여러 줄에 걸친 참조 정의'],
    mutate: append('docs/spec.md', NL + '[가][r x\\]y] 를 본다.' + NL + NL + '[r' + NL + 'x\\]y]: nope.md' + NL),
  },
  {
    // `^` 로 시작해도 공백이 든 이름은 각주가 아니라 정의다(GitHub) — `[^` 를 모두 각주로 빼던 동안 그 끊긴 대상이 통과했다
    id: '147zc 각주 이름이 아닌 ^ 이름의 정의도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[가][^ x] 를 본다.' + NL + NL + '[^ x]: nope.md' + NL),
  },
  {
    // `]` 를 이스케이프한 `^` 이름도 각주 이름(FOOTNOTE_NAME)이 아니라 정의다(GitHub)
    id: '147zd 대괄호를 이스케이프한 ^ 이름의 정의도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[가][^a\\]b] 를 본다.' + NL + NL + '[^a\\]b]: nope.md' + NL),
  },
  {
    // 정의된 `[^ x]` 를 품은 바깥은 GitHub 에서 글자다 — § 를 밝히지 않는다
    id: '147ze 각주 이름이 아닌 ^ 이름을 품은 링크로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[가 [^ x] 다](plan.md) §1 을 본다.' + NL + NL + '[^ x]: plan.md' + NL),
  },
  {
    // 각주 정의의 몸은 대상이 아니다 — 각주 이름의 머리는 떼고 본다
    id: '147zf 각주 정의의 몸을 대상으로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '본문[^fx] 을 본다.' + NL + NL + '[^fx]: 설명 문장이다.' + NL),
  },
  {
    // NBSP 는 각주 이름의 글자다(GitHub, FOOTNOTE_NAME) — JS `\s` 로 끊으면 각주 몸을 대상으로 본다
    id: '147zg NBSP 가 든 각주 이름의 몸을 대상으로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '본문[^a\u00a0b] 을 본다.' + NL + NL + '[^a\u00a0b]: 설명 문장이다.' + NL),
  },
  {
    // 제목 안의 U+2028 — `.` 는 줄 구분 글자를 넘지 못해 정의 머리가 맞지 않았다
    id: '147zh 제목에 줄 구분 글자가 든 정의도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '[r1]: nope.md "a\u2028b"' + NL),
  },
  {
    // 각주 머리 뒤의 정의도 GitHub 은 파일 전체에 쓴다
    id: '147zi 각주 머리 뒤의 참조 정의도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '[^f]: [r1]: nope.md' + NL),
  },
  {
    // 각주 머리를 뗀 뒤에도 인용·목록 표지를 다시 뗀다
    id: '147zj 목록 속 각주 머리 뒤 인용 안의 참조 정의도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '- [^f]: > [r1]: nope.md' + NL),
  },
  {
    // 각주 머리가 겹쳐도 모두 뗀다(GitHub 은 안쪽 정의를 쓴다)
    id: '147zk 겹친 각주 머리 뒤의 참조 정의도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '[^f]: [^g]: [r1]: nope.md' + NL),
  },
  {
    // 각주 머리 뒤에 정의된 이름을 품은 바깥은 GitHub 에서 글자다
    id: '147zl 각주 머리 뒤에 정의된 이름을 품은 링크로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[가 [r1] 다](plan.md) §1 과 본문[^f] 을 본다.' + NL + NL + '[^f]: [r1]: plan.md' + NL),
  },
  {
    // 정의 제목의 `[` 는 다음 줄의 `](…)` 와 맺히지 않는다 — GitHub 은 정의를 떼어 내 다음 줄이 새 문단이다 (#122 1차 리뷰 D)
    id: '147zm 정의 줄의 대괄호와 다음 줄로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[r1]: plan.md "[x"' + NL + 'z](plan.md) §1 을 본다.' + NL),
  },
  {
    // 정의 제목의 백틱은 다음 줄의 백틱과 코드 스팬을 이루지 않는다 — § 를 숨기지 않는다
    id: '147zn 정의 줄의 백틱과 다음 줄로 § 를 숨기지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[r1]: plan.md "`x"' + NL + '§1 을 본다 `.' + NL),
  },
  {
    // 다음 줄의 제목도 정의의 것이다 — 그 `[` 는 그다음 줄과 맺히지 않는다
    id: '147zo 다음 줄 제목의 대괄호로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[r1]: plan.md' + NL + '"[x"' + NL + 'z](plan.md) §1 을 본다.' + NL),
  },
  {
    // 정의 뒤 줄의 한 줄 링크는 GitHub 에서 링크다 — 정의 영역이어도 줄을 건너지 않는 링크는 § 를 밝힌다
    id: '147zp 정의 뒤 줄의 한 줄 링크는 § 를 밝힌다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[r1]: plan.md' + NL + '[가](plan.md) §1 을 본다.' + NL),
  },
  {
    // 이름 안 `\` 뒤 줄바꿈 — `\\.` 는 줄바꿈을 넘지 못해 안쪽 이름을 보지 못했다
    id: '147zq 백슬래시 뒤 줄바꿈이 든 이름도 맞춘다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[가 [a\\' + NL + 'b] 다](plan.md) §1 을 본다.' + NL + NL + '[a\\ b]: plan.md' + NL),
  },
  {
    // 앞 대괄호 쪽도 — `[a\` / `b][](x)` 의 앞 이름을 줄바꿈 너머까지 본다
    id: '147zu 백슬래시 뒤 줄바꿈이 든 앞 이름도 맞춘다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[a\\' + NL + 'b][](plan.md) §1 을 본다.' + NL + NL + '[a\\ b]: plan.md' + NL),
  },
  {
    // CRLF 줄의 있는 대상은 끊긴 링크가 아니다 — 줄 끝 `\r` 은 정의 줄에서 떼고, 남아도 검사 4 가 ASCII 공백으로 다듬는다
    id: '147zs CRLF 줄의 있는 대상 정의는 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', CRLF + '[가][r1] 를 본다.' + CRLF + CRLF + '[r1]: plan.md' + CRLF),
  },
  {
    // 정의 영역은 그 블록에서 끝난다 — 빈 줄 뒤 문단의 줄을 건너는 링크는 GitHub 에서 링크라 § 를 밝힌다
    id: '147zv 정의 뒤 빈 줄 다음 문단의 여러 줄 링크는 § 를 밝힌다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[r1]: plan.md' + NL + NL + '[가' + NL + '나](plan.md) §1 을 본다.' + NL),
  },
  {
    // 목록 안 4칸 들여 쓴 각주 — 머리를 떼지 못하던 동안 그 몸의 첫 낱말을 정의 대상으로 보고 울었다 (2026-12-14 #122 2차 리뷰)
    id: '147zw 들여 쓴 각주 정의의 몸을 대상으로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '본문[^fx] 을 본다.' + NL + NL + '- a' + NL + NL + '    [^fx]: 설명 문장이다.' + NL),
  },
  {
    // 들여 쓴 각주 머리 뒤의 정의 — 이름에 `[` 가 든 각주 머리는 정의 머리로도 끝 줄로도 읽히지 않아 그 끊긴 대상이 통과했다
    id: '147zx 들여 쓴 각주 머리 뒤의 참조 정의도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '- a' + NL + NL + '    [^a[b]: [r1]: plan.md' + NL + NL + '[가][r2] 를 본다.' + NL + NL + '- a' + NL + NL + '    [^a[c]: [r2]: nope.md' + NL),
  },
  {
    // 같은 꼴의 § 쪽 — 그 정의의 이름을 품은 바깥은 GitHub 에서 글자다
    id: '147zy 들여 쓴 각주 머리 뒤에 정의된 이름을 품은 링크로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[가 [r1] 다](plan.md) §1 을 본다.' + NL + NL + '- a' + NL + NL + '    [^a[b]: [r1]: plan.md' + NL),
  },
  {
    // 인용 표지 뒤 탭 — `>` 가 공백 하나만 먹고 남은 탭 뒤의 각주 머리
    id: '147zz 인용 표지 뒤 탭의 각주 머리 뒤 참조 정의도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '> \t[^a[b]: [r1]: nope.md' + NL),
  },
  {
    // 대상 끝의 NBSP 는 GitHub 이 대상에 넣는다(href 의 %C2%A0) — JS trim 으로 지우던 동안 있는 파일로 보고 놓쳤다 (main 부터)
    id: '147zza 대상 끝의 NBSP 를 지우지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> plan.md\u00a0'],
    mutate: append('docs/spec.md', NL + '[가](plan.md\u00a0) 를 본다.' + NL),
  },
  {
    // 정의 대상도 같다
    id: '147zzb 정의 대상 끝의 NBSP 를 지우지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> plan.md\u00a0'],
    mutate: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '[r1]: plan.md\u00a0' + NL),
  },
  {
    // 대상 앞의 NBSP 와 끝의 U+2028 도 GitHub 은 대상에 넣는다
    id: '147zzc 대상 앞의 NBSP 와 끝의 줄 구분 글자를 지우지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> \u00a0plan.md', 'docs/spec.md : 끊긴 링크 -> plan.md\u2028'],
    mutate: append('docs/spec.md', NL + '[가](\u00a0plan.md) 와 [나](plan.md\u2028) 를 본다.' + NL),
  },
  {
    // 정의로 시작한 문단의 이음 줄에 4칸 이상 들여 쓴 각주 꼴 — GitHub 은 각주를 열지 않고 이름 `^fx` 의 정의로 읽는다. 각주 머리로
    // 떼기만 하던 동안 놓쳤다 (2026-12-14 #122 3차 리뷰 — efe439a 가 낳았다)
    id: '147zzd 이음 줄의 들여 쓴 각주 꼴을 정의로도 읽는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md', 'docs/spec.md : 끊긴 링크 -> nope-tab.md', 'docs/spec.md : 끊긴 링크 -> nope-q.md'],
    mutate: append('docs/spec.md', NL + '[가][^fx] 와 [나][^fy] 와 [다][^fz] 를 본다.' + NL + NL + '[r0]: plan.md' + NL + '    [^fx]: nope.md' + NL + NL + '[r1]: plan.md' + NL + '\t[^fy]: nope-tab.md' + NL + NL + '> [r2]: plan.md' + NL + '>     [^fz]: nope-q.md' + NL),
  },
  {
    // 같은 꼴의 § 쪽 — 그 정의의 이름을 품은 바깥은 GitHub 에서 글자다
    id: '147zze 이음 줄의 들여 쓴 각주 꼴로 정의된 이름을 품은 링크로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[가 [^fx] 다](plan.md) §1 을 본다.' + NL + NL + '[r0]: plan.md' + NL + '    [^fx]: plan.md' + NL),
  },
  {
    // 정의된 각주의 `[^이름]` 을 글에 품은 링크 — GitHub 은 링크를 그 앞에서 닫아 § 가 링크 바로 뒤가 아니다 (main 부터)
    id: '147zzf 정의된 각주를 글에 품은 링크로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3'],
    mutate: append('docs/spec.md', NL + '[가 [^fx] 다](plan.md) §1 을 본다.' + NL + NL + '[^FX]: 설명이다.' + NL + NL + '[나 [^g] 다](plan.md) §2 와 [[^h]](plan.md) §3 을 본다.' + NL + NL + '[^f]: [^g]: 설명이다.' + NL + NL + '- a' + NL + NL + '    [^h]: 설명이다.' + NL),
  },
  {
    // 정의되지 않은 각주 꼴이나 앞 대괄호의 각주는 링크를 끊지 않는다 — GitHub 에서 링크 바로 뒤의 § 다
    id: '147zzg 정의 없는 각주 꼴과 앞 대괄호의 각주는 링크를 끊지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[가 [^nx] 다](plan.md) §1 과 [^fx][나](plan.md) §2 를 본다.' + NL + NL + '[^fx]: 설명이다.' + NL),
  },
  {
    // 안쪽 링크 대상의 NBSP — GitHub 은 링크로 그려 바깥 `[` 가 죽는다. 걸음은 JS `\s` 로 보아 링크로 치지 않지만(main 과 같은 구조)
    // 그 바깥을 § 에 쓰지 않는다. 바깥 링크로 § 를 밝히던 동안 초록이었다 (main 부터)
    id: '147zzh 대상에 NBSP 가 든 안쪽 링크를 품은 바깥으로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[가 [나](https://example.com/a\u00a0b) 다](plan.md) §1 을 본다.' + NL),
  },
  {
    // 들여 쓰지 않은 각주 머리는 정의 문단도 끊고 각주를 연다 — 그 몸을 정의 대상으로 읽지 않는다(두 읽기는 들여 쓴 머리만)
    id: '147zzi 정의 문단을 끊는 각주의 몸을 대상으로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '본문[^fy] 을 본다.' + NL + NL + '[r0]: plan.md' + NL + '[^fy]: 설명이다.' + NL),
  },
  {
    // 안쪽 대상이 괄호·`\)` 를 품으면 GitHub 은 첫 `)` 를 넘어 읽다가 NBSP 뒤가 아닌 공백에서 깨질 수 있다 — 그때 바깥이 링크다.
    // 안쪽을 링크로 쳐 바깥을 죽이던 동안 놓쳤다 (2026-12-14 #122 4차 리뷰 — 3차 고침이 낳았다. efe439a 는 잡는다)
    id: '147zzj 어림 못 하는 안쪽 대상은 바깥 링크를 죽이지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md', 'docs/spec.md : 끊긴 링크 -> nope2.md'],
    mutate: append('docs/spec.md', NL + '[가 [나](https://e.com/a\u00a0(b) 다](nope.md) 와' + NL + NL + '[가 [나](https://e.com/a\u00a0\\) 다](nope2.md) 를 본다.' + NL),
  },
  {
    // 제목·꺾쇠가 붙은 안쪽 대상은 GitHub 에서 링크라 바깥 `[` 가 죽는다 — 공백이 들었다고 링크가 아니라고 쳐 바깥 링크로 § 를
    // 밝히던 동안 초록이었다 (2026-12-14 #122 4차 Grok 리뷰 — main 부터)
    id: '147zzk 제목·꺾쇠가 붙은 안쪽 링크를 품은 바깥으로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3', '무엇의 절인지 밝히지 않은 §4'],
    mutate: append('docs/spec.md', NL + '[가 [나](https://e.com "t") 다](plan.md) §1 을 본다.' + NL + NL + '[가 [나](https://e.com (t)) 다](plan.md) §2 를 본다.' + NL + NL + '[가 [나](https://e.com' + NL + '"t") 다](plan.md) §3 을 본다.' + NL + NL + '[가 [나](<https://e.com/a b>) 다](plan.md) §4 를 본다.' + NL),
  },
  {
    // 각주 참조의 이름은 `^` 뒤 첫 덩이를 다듬은 것이다 — 대괄호 안 전체로 맞추던 동안 `[^ fx]`·`[^fx`y`]`·줄 넘긴 이름이 각주 `fx`
    // 와 어긋나 그 링크로 맨 § 를 밝혔다 (2026-12-14 #122 4차 리뷰 — main 부터)
    id: '147zzl 각주 참조 이름을 GitHub 처럼 다듬어 맞춘다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3'],
    mutate: append('docs/spec.md', NL + '[가 [^ fx] 다](plan.md) §1 과 [나 [^fx`y`] 다](plan.md) §2 와 [다 [^fx' + NL + 'abcdefghi] 라](plan.md) §3 을 본다.' + NL + NL + '[^fx]: 설명이다.' + NL),
  },
  {
    // 안쪽 대상의 `\v` 와 빈 대상 `()` 도 GitHub 에서 링크라 바깥 `[` 가 죽는다 (2026-12-14 #122 4차 리뷰 — main 부터). 공백이 든
    // 대상은 링크가 아니라 그 글 안의 § 는 맨 § 다(§3 — 그 링크를 § 에 쓰면 바깥 문서의 절로 운다. 메시지로 가려낸다)
    id: '147zzm 대상에 수직 탭이 들거나 빈 안쪽 링크를 품은 바깥으로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3'],
    mutate: append('docs/spec.md', NL + '[가 [나](https://e.com/a\u000bb) 다](plan.md) §1 과 [다 [라]() 마](plan.md) §2 를 본다.' + NL + NL + '[바 §3 사](https://e.com x) 를 본다.' + NL),
  },
  {
    // 링크 글 안의 자동 링크·raw `<a` 는 GitHub 에서 겹친 앵커가 되어 바깥 링크를 그 자리에서 닫는다 (4차 리뷰 — main 부터)
    id: '147zzn 링크 글 안의 자동 링크와 raw a 로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3'],
    mutate: append('docs/spec.md', NL + '[가 <https://e.com> 다](plan.md) §1 과 [나 <a href="https://e.com">y</a> 다](plan.md) §2 와 [다 <me@e.com> 라](plan.md) §3 을 본다.' + NL),
  },
  {
    // 링크를 끊지 않는 것들 — 이름이 맞지 않는 각주 꼴, 확장 자동 링크 꼴, 빈 대상 이미지, 다른 HTML, 제어 글자가 든 안쪽 대상
    // (GitHub 에서 링크라 바깥이 글자다)
    id: '147zzo 링크를 끊지 않는 안쪽 것들은 § 를 그대로 밝힌다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[가 [^fx*y*] 다](plan.md) §1 과 [나 www.e.com 다](plan.md) §2 와 [다 ![라]() 마](plan.md) §3 과 [바 <b>굵게</b> 사](plan.md) §4 와 [가 [나](https://e.com/a\u0001b) 다](nope.md) 를 본다.' + NL + NL + '[^fx]: 설명이다.' + NL),
  },
  {
    // 어림 못 하는 대상 안의 `]` 와 HTML·주석·자동 링크 안의 `]()` 가 바깥 링크를 가로채거나 죽이면 안 된다 — GitHub 에서 바깥이
    // 링크다 (2026-12-14 #122 5차 리뷰 — 4차 고침이 낳았다. 9a88679 는 잡는다). 공백 든 대상 안의 진짜 링크(nope5)는 그 대상을
    // 건너뛰지 않아 찾는다(main 과 같다)
    id: '147zzp 대상 안의 대괄호와 문맥 모를 빈 대상이 바깥 링크를 지우지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md', 'docs/spec.md : 끊긴 링크 -> nope2.md', 'docs/spec.md : 끊긴 링크 -> nope3.md', 'docs/spec.md : 끊긴 링크 -> nope4.md', 'docs/spec.md : 끊긴 링크 -> nope5.md'],
    mutate: append('docs/spec.md', NL + '[가 ![나](https://e.com/(a]b)) 다](nope.md) 를 본다.' + NL + NL + '[가 <span title="[나]()">y</span> 다](nope2.md) 를 본다.' + NL + NL + '[가 <!-- [나]() --> 다](nope3.md) 를 본다.' + NL + NL + '[가 <https://e.com/[나]()> 다](nope4.md) 를 본다.' + NL + NL + '[a](https://e.com/x y [b](nope5.md) z) 를 본다.' + NL),
  },
  {
    // 어림 못 하는 대상 안의 `[` 가 맺은 가짜 링크, 그리고 `<` 가 든 각주 이름 — GitHub 에서 맨 § 다 (5차 리뷰 — 4차 고침이 낳았다)
    id: '147zzq 대상 안의 가짜 링크와 꺾쇠 든 각주 이름으로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2'],
    mutate: append('docs/spec.md', NL + '[나](https://e.com/a(b[c)) x](plan.md) §1 을 본다.' + NL + NL + '[가 [^a<b] 다](plan.md) §2 를 본다.' + NL + NL + '[^a<b]: 설명이다.' + NL),
  },
  {
    // 걸음의 구조를 main 과 다르게 고친 판(510605a)이 놓친 꼴 — 공백 든 대상을 건너뛰어 `[y` 가 스택에 오르지 않거나, `]()` 의 바깥이
    // 살아 자기 대상을 건너뛰거나, approx 스팬 안 공백 든 대상 속 링크를 다시 걷지 않았다 (2026-12-14 #122 6차 리뷰 — 5차 고침이 낳았다.
    // main 은 잡는다). 이제 걸음의 구조는 main 과 같고 `sure` 만 낮춘다
    id: '147zzr 걸음의 구조를 main 과 같게 두어 그 링크와 맨 § 를 잡는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3', 'docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[가 ![나](https://e.com/a [y [b](https://e.com/c) z](plan.md) §1 을 본다.' + NL + NL + '![A [가](https://e.com/a [y [b](https://e.com/c) z](plan.md) §2 를 본다.' + NL + NL + '![A [가 [나]() 다](mailto:x[y) [b](https://e.com/c) z](plan.md) §3 을 본다.' + NL + NL + '1. > 1. 가' + NL + '   >     > ```' + NL + '   > >   [a](https://e.com/x y [b](nope.md) z) 를 본다.' + NL + '   >      > > ```' + NL + '   >      > 다 를 본다.' + NL),
  },
  {
    // 링크 글 안의 § 는 가장 안쪽 링크로만 밝힌다 — 공백 든 안쪽 링크의 sure 를 낮추자 검사 24 가 바깥 plan.md 링크로 넘어가 § 를
    // 밝혔다. GitHub 에서는 `</a>`·HTML 주석·속성 때문에 바깥이 링크가 아니라 맨 § 다 (2026-12-14 #122 7차 리뷰 — 6차 고침이 낳았다.
    // main 은 안쪽 링크의 바깥 문서로 운다)
    id: '147zzs 확실하지 않은 안쪽 링크의 § 를 바깥 링크로 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3'],
    mutate: append('docs/spec.md', NL + '[가 </a> [바 §1 사](https://e.com x) 다](plan.md) 를 본다.' + NL + NL + '글 <!-- [ -->가 [바 §2 사](https://e.com x) 다](plan.md) 를 본다.' + NL + NL + '글 <span title="[">가</span> [바 §3 사](https://e.com x) 다](plan.md) 를 본다.' + NL),
  },
  {
    // 맺히는 링크는 main 과 같아야 한다 — 검사 5·23 도 읽는다. 덧붙인 걸음이 건너뛸 스팬을 정의 영역까지 보고 고르던 동안, 정의 꼴 이음
    // 줄로 확실하지 않게 된 스팬 안의 `[` 로 GitHub 에 없는 링크를 맺어 고아 문서를 도달한다고 쳤다 (2026-12-14 #122 8차 리뷰 — 79cef92 부터.
    // main 은 운다)
    id: '147zzt 정의 영역이 덧붙인 걸음의 링크를 늘려 고아 문서를 숨기지 않는다',
    expect: 'fail',
    mentions: ['docs/orphan.md : 진입점 README.md 에서 도달 불가'],
    mutate: (dir) => {
      write('docs/orphan.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + '가 ```' + NL + '[r1]: plan.md [나 ```](orphan.md) 를 본다.' + NL)(dir)
    },
  },
  {
    // 각주 이름이 아닌 `[^ x]:` 줄은 GitHub 에서 정의다. 그래도 scanBlocks 는 main 처럼 그 뒤 `===` 를 밑줄로 받아 문단을 끊는다 — 정의로 받아
    // 문단을 잇던 동안 정의 줄의 `[`·백틱이 뒷줄의 `]`·백틱과 짝을 맺어 끊긴 링크와 맨 § 가 초록이었다 (2026-12-14 #122 9차 리뷰 —
    // 1차 고침이 낳았다. main 은 운다). 정의를 떼어 내지 않는 것은 main 과 같은 알려진 틈이다(`[r1]:` 꼴은 main 도 놓친다)
    id: '147zzu 각주 이름이 아닌 ^ 정의 뒤 === 가 정의 줄의 대괄호·백틱을 뒷줄과 맺게 하지 않는다',
    expect: 'fail',
    mentions: ['끊긴 링크 -> nope.md', '무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[^ x]: plan.md "[a"' + NL + '===' + NL + '](http:[b](nope.md) 를 본다.' + NL + NL + '[^ x]: plan.md "`"' + NL + '===' + NL + '가 ` 나 ` 다 §1 ` 라' + NL),
  },
  {
    // 이름 안 `\` 뒤 U+2028 — 정의 머리도 `\` 뒤의 어느 글자든 받는다
    id: '147zt 백슬래시 뒤 줄 구분 글자가 든 이름의 정의도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '[가][r\\\u2028x] 를 본다.' + NL + NL + '[r\\\u2028x]: nope.md' + NL),
  },
  // ---- 148 계열 — 읽기 B(GitHub 처럼 읽는 둘째 걸음)가 잡는 꼴. 모두 main 0bd5de4 가 놓치고 GitHub 렌더로 잰 것이다 (2026-12-15 #122 '둔 것') ----
  {
    // GitHub 은 HTML 주석 · 태그 속성 · 자동 링크를 통째로 글자로 두어 그 안의 대괄호가 링크 글을 끊지 않는다 — 바깥이 링크다
    id: '148a HTML 주석·속성·자동 링크 안의 대괄호 뒤의 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['끊긴 링크 -> nope1.md', '끊긴 링크 -> nope2.md', '끊긴 링크 -> nope3.md'],
    mutate: append('docs/spec.md', NL + '[가 <!-- [나](https://e.com) --> 다](nope1.md) 를 본다.' + NL + NL + '[가 <b title="]"> 다](nope2.md) 를 본다.' + NL + NL + '[가 <https://e.com/a]b> 다](nope3.md) 를 본다.' + NL),
  },
  {
    // HTML 주석 안의 링크는 GitHub 이 그리지 않는다 — 길로 세면 고아 문서가 숨는다
    id: '148b HTML 주석 안의 링크로 고아 문서에 닿았다고 치지 않는다',
    expect: 'fail',
    mentions: ['docs/orphan.md : 진입점 README.md 에서 도달 불가'],
    mutate: (dir) => {
      write('docs/orphan.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + '[가 <!-- [나](orphan.md) --> 다](https://e.com) 를 본다.' + NL)(dir)
    },
  },
  {
    // 빈 대상 `[나]()` 는 링크라 바깥 `[가` 를 죽이고 뒤의 `[y) z](nope.md)` 가 링크다. 대상은 괄호 짝까지 읽어 `(b)[c` 가 대상에 들어
    // 뒤 `x](plan.md)` 는 글자다
    id: '148c 빈 대상 뒤의 링크와 괄호 짝 대상 뒤의 맨 § 를 본다',
    expect: 'fail',
    mentions: ['끊긴 링크 -> nope.md', '무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[가 [나]() 다](mailto:a[y) z](nope.md) 를 본다.' + NL + NL + '[나](https://e.com/a(b)[c) x](plan.md) §1 을 본다.' + NL),
  },
  {
    // 링크 글 안의 `</a>` · 블록 태그에서 GitHub 은 앵커를 닫는다 — 뒤의 글과 § 는 링크 밖이다
    id: '148d 링크 글 안 </a>·블록 태그 뒤의 § 는 맨 § 다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3', '무엇의 절인지 밝히지 않은 §4'],
    mutate: append('docs/spec.md', NL + '[가 </a> 다](plan.md) §1 을 본다.' + NL + NL + '[가 <p> 다](plan.md) §2 을 본다.' + NL + NL + '[가 <div> 다](plan.md) §3 을 본다.' + NL + NL + '[가 <hr> 다](plan.md) §4 을 본다.' + NL),
  },
  {
    // 각주 참조의 이름은 이스케이프 · 엔티티를 풀고 역슬래시 줄바꿈 앞에서 끊는다 — 셋 다 각주 fx 를 가리켜 링크가 그 앞에서 닫힌다
    id: '148e 이스케이프·엔티티로 쓴 각주 참조를 품은 링크 뒤의 § 는 맨 § 다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3'],
    mutate: append('docs/spec.md', NL + '[가 [\\^fx] 다](plan.md) §1 을 본다.' + NL + NL + '[가 [^f&#120;] 다](plan.md) §2 을 본다.' + NL + NL + '[가 [^fx\\' + NL + '] 다](plan.md) §3 을 본다.' + NL + NL + '[^fx]: 각주' + NL),
  },
  {
    // 인용 안에서는 다음 줄의 `>` 를 떼고 읽는다 — 안쪽 `[나](https://e.com` / `)` 가 링크라 바깥 `[가` 가 죽는다
    id: '148f 인용 안 다음 줄의 ) 로 닫힌 안쪽 링크를 품은 바깥 뒤의 § 는 맨 § 다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> [가 [나](https://e.com' + NL + '> ) 다](plan.md) §1 을 본다.' + NL),
  },
  {
    // 코드 스팬과 날 HTML 은 먼저 시작한 쪽이 이긴다 — 속성 안의 백틱은 스팬을 닫지 않아 `](nope.md)` 가 링크를 닫는다. 문단 중간의
    // `[r1]: …` 는 GitHub 에서 글이라 `[r1]` 도 글자다 (#122 8차)
    id: '148g 여러 줄 코드 스팬 뒤 HTML 속성 안 백틱을 지난 끊긴 링크를 본다',
    expect: 'fail',
    mentions: ['끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '본문 [가 `x' + NL + '    [^f]: https://e.com ]` 나' + NL + '[r1]: plan.md <span title="`">y</span>](nope.md) z' + NL + '` 끝을 본다.' + NL),
  },
  {
    // GitHub 은 문단 머리의 정의 줄을 떼어 낸다 — 제목의 `[a` 는 뒷줄의 `](orphan.md)` 와 맺지 않는다 (#122 9차)
    id: '148h 정의 줄의 대괄호와 뒷줄로 고아 문서에 닿았다고 치지 않는다',
    expect: 'fail',
    mentions: ['docs/orphan.md : 진입점 README.md 에서 도달 불가'],
    mutate: (dir) => {
      write('docs/orphan.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + '[r1]: plan.md "[a"' + NL + '===' + NL + '](orphan.md) 를 본다.' + NL + NL + '[r2]: plan.md "[a"' + NL + '](orphan.md) 를 본다.' + NL)(dir)
    },
  },
  {
    // 정의 줄의 백틱도 뒷줄과 맺지 않는다 — 뒷줄의 첫 두 백틱이 스팬이고 셋째는 글자라 § 가 보인다
    id: '148i 정의 줄의 백틱이 뒷줄의 § 를 숨기지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[r1]: plan.md "`"' + NL + '===' + NL + '가 ` 나 ` 다 §1 ` 라' + NL),
  },
  {
    // 정의만으로 된 문단 뒤의 `===` 는 밑줄이 아니라 글이고, 그 뒤 들여 쓴 줄은 문단의 이음 줄이다 — 코드로 숨기지 않는다
    id: '148j 각주 이름이 아닌 ^ 정의 뒤 === 너머 들여 쓴 § 는 맨 § 다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[^ x]: plan.md' + NL + '===' + NL + '    §1 을 본다.' + NL),
  },
  {
    // NBSP 뿐인 대상은 GitHub 에서 `%C2%A0` 로 가는 끊긴 링크다 — '여러 줄 정의' 가 아니다 (#122 10차 NIT)
    id: '148k NBSP 뿐인 정의는 끊긴 링크로 운다',
    expect: 'fail',
    mentions: ['끊긴 링크 -> ' + String.fromCharCode(0xa0)],
    mutate: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '[r1]: ' + String.fromCharCode(0xa0) + NL),
  },
  {
    // 둘째 걸음이 헛경보를 내지 않는다 — GitHub 이 링크로 그리는 꼴(인라인 태그 · 엔티티 · 이스케이프 · 주석 · 코드 스팬을 품은 링크)
    // 뒤의 § 는 밝히고, 인용 · 목록 · 표 안의 링크도 길로 센다 (GitHub 렌더로 잼)
    id: '148l GitHub 이 그리는 링크는 둘째 걸음도 같이 맺는다',
    expect: 'pass',
    mutate: (dir) => {
      for (const k of [1, 2, 3]) write(`docs/orphan${k}.md`, FM + '# 고아')(dir)
      append('docs/spec.md', NL + '[가 <b>굵게</b> 다](plan.md) §1 을 본다.' + NL + NL + '[가 &amp; 나](plan.md) §2 을 본다.' + NL + NL + '[가 \\[나\\] 다](plan.md) §3 을 본다.' + NL + NL + '[가 <!-- 주석 --> 다](plan.md) §4 을 본다.' + NL + NL + '[가 <span title="x">y</span> 다](plan.md) §5 을 본다.' + NL + NL + '[가 `<p>` 다](plan.md) §6 을 본다.' + NL + NL + '> 인용 [고](orphan1.md)' + NL + NL + '- 항목 [고](orphan2.md)' + NL + NL + '| 가 |' + NL + '|---|' + NL + '| [고](orphan3.md) |' + NL)(dir)
    },
  },
  {
    // `#조각` 확인도 둘째 걸음의 링크를 본다 — HTML 주석 너머의 바깥 링크는 GitHub 에서 링크다
    id: '148m HTML 주석 너머 바깥 링크의 끊긴 조각을 본다',
    expect: 'fail',
    mentions: ['끊긴 조각 #없는-절'],
    mutate: append('docs/spec.md', NL + '[가 <!-- [나](https://e.com) --> 다](plan.md#없는-절) 를 본다.' + NL),
  },
  {
    // 이미지의 글은 alt 라는 글자다 — GitHub 은 그 안의 링크를 링크로 그리지 않는다(이미지 alt 꼴, GitHub 렌더)
    id: '148n 이미지 alt 안의 링크로 고아 문서에 닿았다고 치지 않고 그 안의 § 는 맨 § 다',
    expect: 'fail',
    mentions: ['docs/orphan.md : 진입점 README.md 에서 도달 불가', '§1'],
    mutate: (dir) => {
      write('docs/orphan.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + '![[가](orphan.md)](https://e.com/i.png) 와 ![[나 §1 다](plan.md)](https://e.com/i.png) 를 본다.' + NL)(dir)
    },
  },
  {
    // GitHub 은 각주 이름에 백틱을 받는다(이름이 a 와 백틱인 정의) — 정의 머리를 떼고 몸을 읽어 머리의 백틱은 몸과 코드 스팬을 이루지 않는다.
    // 꺾쇠 대상은 `>` 까지가 대상이다 — `[가](<a)b.md>)` 는 a)b.md 로 가는 링크다 (GitHub 렌더)
    id: '148o 백틱 든 각주 이름 뒤 몸의 § 는 맨 § 고 꺾쇠 대상은 > 까지 확인한다',
    expect: 'fail',
    mentions: ['§1', '§2', '끊긴 링크 -> a)b.md'],
    mutate: append('docs/spec.md', NL + '[^a`]: 가 §1 와 `x` 를 본다.' + NL + NL + '본문[^a`] 이다.' + NL + NL + '> [^b`]: 나 §2 와 `y` 를 본다.' + NL + '>' + NL + '> 본문[^b`] 이다.' + NL + NL + '[가](<a)b.md>) 를 본다.' + NL),
  },
  {
    // 문단 머리에 잇따른 정의는 GitHub 이 다 떼어 낸다 — 둘째 정의의 `[a` 는 뒷줄의 `](orphan.md)` 와 맺지 않는다 (GitHub 렌더)
    id: '148p 잇따른 정의 줄의 대괄호와 뒷줄로 고아 문서에 닿았다고 치지 않는다',
    expect: 'fail',
    mentions: ['docs/orphan.md : 진입점 README.md 에서 도달 불가'],
    mutate: (dir) => {
      write('docs/orphan.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + '[r1]: plan.md' + NL + '[r2]: plan.md "[a"' + NL + '](orphan.md) 를 본다.' + NL)(dir)
    },
  },
  {
    // 이스케이프한 `\[` 는 글자다 — GitHub 은 `\[가](nope.md)` 를 글로 그린다. 둘째 걸음이 그것을 링크로 맺으면 헛경보다 (GitHub 렌더)
    id: '148q 이스케이프한 대괄호 뒤의 링크 꼴은 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '\\[가](nope.md) 를 본다.' + NL),
  },
  {
    // 줄 가운데의 낱 CR 은 GitHub 에서 줄 끝이다 — 대상이 다음 줄(NBSP)에 있는 여러 줄 정의라 GitHub 은 %C2%A0 로 가는 끊긴 링크를 그린다.
    // 줄 전체로 대상이 비었는지 보던 동안 대상 CR 을 defs 에 넣어 검사 4 의 다듬기로 사라졌다 (2026-12-15 #123 1차 리뷰 발견 1, GitHub 렌더)
    id: '148r 정의 줄 가운데 낱 CR 뒤에 NBSP 만 남은 정의는 여러 줄 정의다',
    expect: 'fail',
    mentions: ['여러 줄에 걸친 참조 정의'],
    mutate: append('docs/spec.md', NL + '[zq]:' + String.fromCharCode(13) + ' ' + String.fromCharCode(0xa0) + NL + NL + '끝 [가][zq].' + NL),
  },
  {
    // 같은 꼴에서 다음 줄이 파일이면 GitHub 은 nope.md 로 가는 링크를 그린다 — 한 줄로 읽던 판(main 도)은 대상 CR 로 보고 놓쳤다 (같은 리뷰)
    id: '148s 정의 줄 가운데 낱 CR 뒤의 대상은 여러 줄 정의다',
    expect: 'fail',
    mentions: ['여러 줄에 걸친 참조 정의'],
    mutate: append('docs/spec.md', NL + '[zq]:' + String.fromCharCode(13) + ' nope.md' + NL + NL + '끝 [가][zq].' + NL),
  },
  {
    // GitHub 의 HTML 주석은 `-->` 를 만나기 전의 `--` 도 품는다 — 그 안의 링크는 링크가 아니고 백틱은 코드 스팬을 열지 않는다.
    // `<!----->` 는 `--->` 를 글자로 넘어 다음 `-->` 까지 주석이다 (2026-12-15 #123 1차 리뷰 발견 2 — main 부터, GitHub 렌더)
    id: '148t GitHub 주석 안의 링크로 고아 문서에 닿았다고 치지 않고 그 안의 백틱은 § 를 숨기지 않는다',
    expect: 'fail',
    mentions: ['docs/orphan.md : 진입점 README.md 에서 도달 불가', 'docs/orphan2.md : 진입점 README.md 에서 도달 불가', '§1'],
    mutate: (dir) => {
      write('docs/orphan.md', FM + '# 고아')(dir)
      write('docs/orphan2.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + '글 <!-- a -- [가](orphan.md) --> 끝.' + NL + NL + '글 <!-----> [가](orphan2.md) --> 다.' + NL + NL + '글 <!-- -- ` --> §1 ` 끝.' + NL)(dir)
    },
  },
  {
    // `--->` 는 주석을 닫지 않는다 — 뒤에 `-->` 가 없으면 `<!--` 는 글자이고 그 뒤 링크는 링크다. 주석을 넓게 보면 헛경보다 (GitHub 렌더)
    id: '148u 닫히지 않은 주석 꼴 뒤의 링크는 링크다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '글 <!-- [가 ---> §1 나](plan.md) 를 본다.' + NL),
  },
  {
    // `<` 에서는 자동 링크가 먼저다 — `<!--x@e.com>` 은 전자우편 자동 링크라 뒤의 `-->` 까지 주석이 아니고 그 사이 링크는 링크다 (GitHub 렌더)
    id: '148v 주석 꼴로 시작하는 전자우편 자동 링크 뒤의 링크는 링크다',
    expect: 'pass',
    mutate: (dir) => {
      write('docs/orphan.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + '글 <!--x@e.com> [가](orphan.md) --> 다.' + NL)(dir)
    },
  },
  {
    // 항목 문단 뒤의 항목 줄은 번호가 1 이 아니어도 새 항목이다 — GitHub 은 <li> 둘로 그려 맨 §1 이다.
    id: '146l25 인용 안 인용 속 번호 항목 뒤의 다음 번호 항목은 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> > 2. [참고 §1' + NL + '> > 3. 끝](plan.md) 를 본다.' + NL),
  },
  {
    // 맨 문단 뒤의 `2.` 는 문단을 끊지 못하는 이음 줄이다 — GitHub 은 한 링크로 그린다.
    id: '146l26 인용 안 인용 문단 뒤의 2. 줄은 이음 줄이다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '> > [가' + NL + '> > 2. 나](nope.md) 를 본다.' + NL),
  },
  {
    id: '146l27 글머리 항목 뒤의 번호 항목 너머의 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > - [가' + NL + '> > 2. 나](nope.md) 는 글자다.' + NL),
  },
  {
    // `)` 앞의 줄바꿈 하나는 GitHub 에서 링크다 — 대상의 앞뒤 공백은 공백 든 대상이 아니다. main 은 `)` 가 같은 줄에
    // 있어야 링크 글 안의 § 를 그 대상에서 찾아 맨 § 로 울었다 (2026-12-11 #120 Grok 리뷰를 GitHub 렌더로 잰 것).
    id: '146t4 다음 줄의 ) 로 닫는 링크 글 안의 § 는 그 대상의 절이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[참고 §1](plan.md' + NL + ') 를 본다.' + NL),
  },
  {
    // `)` 앞에 빈 줄이 끼면 링크가 아니다 — 대상이 문단을 넘던 동안 이 § 가 plan.md 의 절로 확인돼 초록이었다
    // (2026-12-11 #120 Grok 리뷰 MAJOR).
    id: '146t5 빈 줄 너머의 ) 로 닫힌 척하는 링크 글 안의 § 는 맨 § 다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '[참고 §1](plan.md' + NL + NL + ') 를 본다.' + NL),
  },
  {
    // 앞뒤 공백만 있는 대상은 링크라 바깥 대괄호를 글자로 만든다 — GitHub 은 바깥을 링크로 그리지 않는다.
    id: '146t6 다음 줄의 ) 로 닫는 링크를 품은 바깥 대괄호는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[x [a](plan.md' + NL + ') z](nope.md) 는 글자다.' + NL),
  },
  {
    // 빈 줄 너머의 `)` 는 대상을 닫지 않는다 — main 은 이것을 끊긴 링크로 울었다(헛경보).
    id: '146t7 빈 줄 너머의 ) 까지를 대상으로 읽지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[a](nope.md' + NL + NL + ') 는 글자다.' + NL),
  },
  {
    // 코드 스팬 안쪽을 걸을 때 대상의 끝을 스팬에서 자르면 `)` 가 스팬 밖인 코드 속 링크 꼴을 놓친다 — main 은 잡던 꼴이다
    // (2026-12-11 #120 Grok 리뷰 반영 중 실측).
    id: '146t8 ) 가 스팬 밖인 코드 스팬 속 링크 꼴도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    mutate: append('docs/spec.md', NL + '`[a](nope.md` 다) 를 본다.' + NL),
  },
  {
    // 빈 줄 없이 붙어도 문단이 다르면 다른 영역이다 — 인용이 문단을 끊는다.
    id: '146r2 문단을 끊는 인용 너머의 ](x) 는 링크가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[a' + NL + '> b](nope.md) 는 글자다.' + NL),
  },
  {
    // 이스케이프한 `\!` 뒤의 `[` 는 이미지가 아니다 — 안쪽 링크가 맺히면 바깥은 글자다.
    id: '146p2 이스케이프한 ! 뒤의 대괄호는 이미지가 아니다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '\\![a [b](plan.md) c](nope.md)' + NL),
  },
  // 150 계열 — 검사 27(닫히지 않은 HTML 주석). 인용 · 항목이 끝나 HTML 블록이 닫혀도 GitHub 은 블록의 날 HTML 을 내보내고, 닫히지
  // 않은 `<!--` 는 정화 단계에서 뒤 본문을 다음 날 `-->` 까지 삼킨다 (2026-12-16 GitHub 렌더 · cmark-gfm 원시 출력)
  {
    // 고치기 전에는 통과했다 — 조각 검사가 GitHub 에 없는 헤딩을 셌다
    id: '150 인용 안 닫히지 않은 주석 뒤 헤딩은 GitHub 에서 삼켜진다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '> <!-- a' + NL + NL + '## 숨은 절' + NL + NL + '[a](#숨은-절)' + NL),
  },
  {
    id: '150b 목록 항목 안 닫히지 않은 주석도 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '- <!-- a' + NL + '본문은 삼켜진다.' + NL),
  },
  {
    // 블록 판정이 몸을 모르는 두 겹 인용 — 블록으로 표시하지 않는 줄도 그 줄 안에서 닫혀야 한다
    id: '150c 두 겹 인용 안 닫히지 않은 주석도 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '> > <!-- a' + NL + '[가](plan.md) 를 본다.' + NL),
  },
  {
    // 컨테이너 밖도 같다 — 6 꼴 블록은 빈 줄에서 끝나고 주석은 열린 채 남는다
    id: '150d 빈 줄에서 끝나는 블록 안 닫히지 않은 주석도 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '<div>' + NL + '<!-- a' + NL + NL + '본문은 삼켜진다.' + NL),
  },
  {
    // 파일 끝까지 열린 주석도 실패다 — 닫히지 않은 코드 펜스와 같다
    id: '150e 파일 끝까지 열린 주석은 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '<!-- a' + NL + NL + '본문.' + NL),
  },
  {
    // 바로 붙은 다른 블록에서 닫혀도 그 사이 GitHub 이 만든 `</blockquote>` 가 삼켜진다
    id: '150f 다른 블록에서 닫힌 주석은 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '> <!-- a' + NL + '<div> -->' + NL),
  },
  {
    // 낱 CR 은 GitHub 에서 줄 끝이다 — 게이트에는 한 줄이라 `-->` 가 같은 줄에 있어 보인다
    id: '150g 열린 주석 뒤 낱 CR 은 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '> <!-- a' + CRLF.slice(0, 1) + '[가](plan.md) -->' + NL),
  },
  {
    // 확실한 문단 줄도 낱 CR 이 들면 믿지 않는다 — GitHub 에서는 CR 뒤가 새 줄의 인용이다
    id: '150h 문단 줄 안 낱 CR 뒤 인용의 주석은 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '글' + CRLF.slice(0, 1) + '> <!-- a' + NL),
  },
  {
    id: '150i 같은 인용 안에서 닫힌 여러 줄 주석은 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> <!-- a' + NL + '> b -->' + NL + '본문.' + NL),
  },
  {
    id: '150j 맨 위 여러 줄 주석은 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '<!--' + NL + '여러 줄 주석' + NL + '-->' + NL),
  },
  {
    // 항목 안 빈 줄 너머 들여 쓴 줄은 같은 블록이다 — 1–5 꼴은 빈 줄을 넘는다
    id: '150k 항목 안 빈 줄 너머에서 닫힌 주석은 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '- <!-- a' + NL + NL + '  b -->' + NL + NL + '본문.' + NL),
  },
  {
    // `<textarea>` 는 GitHub 이 글자로 바꾸고, `<!-->` 는 그 자리에서, `--!>` 는 HTML 차례로 닫힌다 — 아무것도 삼키지 않는다
    id: '150l 삼키지 않는 꼴은 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> <textarea>' + NL + '본문.' + NL + NL + '> <!-->' + NL + '본문.' + NL + NL + '> <!-- a --!>' + NL + '본문.' + NL),
  },
  {
    // 문단 안의 닫히지 않은 `<!--` 는 GitHub 이 글자로 그린다
    id: '150m 문단 글의 닫히지 않은 주석 여는 표지는 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '글 <!-- a' + NL + NL + '본문.' + NL),
  },
  {
    // 인라인 처리 지시는 날 HTML 로 나가는데 HTML 은 첫 `>` 에서 닫는다 — 몸 안의 `<!--` 가 살아 뒤를 삼킨다
    // (2026-12-16 #126 Claude 리뷰어 1차 MAJOR-1, GitHub 렌더. 9f38a41 은 통과했다)
    id: '150n 문단의 인라인 처리 지시 안 주석은 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '글 <? a > <!-- b ?> 끝' + NL),
  },
  {
    // 문단마다 모아 본다 — `<?` 와 `<!--` 가 다른 줄이어도 같은 문단이다 (2026-12-16 #126 Claude 리뷰어 2차 MINOR-2: 줄마다 보는 돌연변이가 살았다)
    id: '150o 여러 줄 항목 문단의 처리 지시 안 주석도 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '- 글 <? a >' + NL + '  b <!-- c ?> -->' + NL),
  },
  {
    // 헤딩 안의 `-->` 는 글자라 그 주석을 닫지 못한다
    id: '150p 헤딩의 처리 지시 안 주석은 뒤 글자 닫는 표지가 있어도 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '# <? x > <!-- y ?> -->' + NL),
  },
  {
    id: '150q 문단의 CDATA 안 주석은 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '글 <![CDATA[ > <!-- ]]> 끝' + NL),
  },
  {
    // 낱 CR 이 뒤 줄의 펜스 판정을 바꾼다 — GitHub 에서는 펜스가 CR 뒤에서 닫혀 `<!-- a` 가 맨 위 블록이 된다 (#126 1차 MAJOR-2)
    id: '150r 낱 CR 이 닫은 펜스 뒤의 주석은 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + F3 + NL + 'code' + CRLF.slice(0, 1) + F3 + NL + '<!-- a' + NL + F3 + NL),
  },
  {
    // 낱 CR 뒤 `<div>` 가 문단을 끊고 블록을 연다 — 뒤 줄은 확실한 문단 이음이 아니다 (#126 1차 MAJOR-2)
    id: '150s 낱 CR 뒤 줄의 문단 판정도 믿지 않는다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '글' + CRLF.slice(0, 1) + '<div>' + NL + 'x <!-- a' + NL),
  },
  {
    // GitHub 은 파일 머리 BOM 을 떼고 `<!--` 를 블록으로 연다 (#126 1차 MINOR)
    id: '150t 머리말 없는 파일의 BOM 뒤 주석은 운다',
    expect: 'fail',
    mentions: ['AGENTS.md:1', '닫히지 않은 HTML 주석'],
    mutate: (dir) => edit(dir, 'AGENTS.md', (t) => String.fromCharCode(0xfeff) + '<!-- a' + NL + NL + t),
  },
  {
    // 선언 `<!X … >` 는 cmark 도 첫 `>` 에서 닫는다 — 뒤 `<!--` 는 글자다. 닫힌 처리 지시 뒤의 제 짝 주석도 삼키지 않는다
    id: '150u 선언 뒤와 닫힌 처리 지시 뒤의 주석 꼴은 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '글 <!X a > <!-- b > 끝' + NL + NL + '글 <? a ?> 그리고 <!-- b --> 끝' + NL),
  },
  {
    // 첫 낱 CR 이 든 문단부터는 빈 줄 사이를 한 묶음으로 본다 — 줄마다 보던 동안 통과했다 (#126 Claude 리뷰어 2차 MAJOR-1, GitHub 은 삼킨다)
    id: '150v 낱 CR 뒤 두 줄에 걸친 처리 지시 안 주석은 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + 'a' + CRLF.slice(0, 1) + 'b' + NL + NL + '글 <? a >' + NL + 'b <!-- c ?> -->' + NL),
  },
  {
    id: '150w 두 줄에 걸친 CDATA 안 주석도 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '글 <![CDATA[ >' + NL + 'b <!-- c ]]> -->' + NL),
  },
  {
    // GitHub 은 CDATA 를 첫 `>` 까지 지운다 — 그 앞의 `<!--` 는 주석을 열지 않는다 (#126 Claude 리뷰어 2차 MINOR-1, GitHub 렌더)
    id: '150x CDATA 의 첫 > 앞 주석 꼴은 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '글 <![CDATA[ a <!-- b > c ]]> 끝' + NL),
  },
  {
    // 흉내로 이은 줄의 펜스 판정은 믿지 않는다 — 게이트는 "> ```" 를 펜스로 보지만 GitHub 은 바깥 인용의 `<a>` 블록 날글로 내보내
    // `  > 글 <!-- c` 가 뒤를 삼킨다 (2026-12-16 #126 3차 퍼지, GitHub 렌더)
    id: '150y 흉내로 이은 펜스 줄 뒤 블록 날글의 주석은 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '> > <pre>' + NL + '>   <a>' + NL + '> ' + F3 + NL + '  > 글 <!-- c' + NL),
  },
  {
    // tagfilter 태그는 GitHub 이 여는 `<` 만 글자로 바꿔 속성값의 `<!--` 가 주석을 연다 (2026-12-16 #126 Claude 리뷰어 3차 MAJOR-1, GitHub 렌더)
    id: '150z tagfilter 태그 속성값 안 주석은 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '글 <xmp title="<!--"> 끝' + NL),
  },
  {
    id: '150za 두 줄에 걸친 대문자 tagfilter 태그와 따옴표 안 > 뒤 속성도 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '- 글 <Script' + NL + '  a=">" b="x <!--"> 끝' + NL),
  },
  {
    // 다른 태그의 속성값 · tagfilter 태그 뒤 닫힌 주석은 GitHub 이 삼키지 않는다
    id: '150zb 보통 태그 속성값과 tagfilter 태그 뒤 닫힌 주석은 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '글 <span a="<!--"> 끝' + NL + NL + '글 <script> x <!-- y --> 끝' + NL),
  },
  {
    // 태그 이름이 나오는 자리마다 따로 읽는다 — 앞 태그 꼴의 따옴표가 뒤 태그를 먹던 동안 통과했다 (2026-12-16 #126 Grok 4차 Q2, GitHub 은 삼킨다)
    id: '150zd 앞 태그 꼴의 따옴표에 먹힌 tagfilter 태그 속성값 안 주석도 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '글 <xmp x"> <script a=">" b="<!--"> 끝' + NL),
  },
  {
    // 묶음 글은 인용 표지를 떼고 잇는다 — 남기면 둘째 줄 표지 `>` 를 태그 끝으로 읽었다 (2026-12-16 #126 Claude 리뷰어 4차 MAJOR-1, GitHub 은 삼킨다)
    id: '150ze 인용 안 두 줄에 걸친 tagfilter 태그 속성값 안 주석도 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '> 글 <xmp' + NL + '> a="<!--"> 끝' + NL),
  },
  {
    // 들여 쓴 이음 줄의 `>` 는 내용이다 — 표지로 떼기만 하면 CDATA 의 첫 `>` 를 잃었다 (2026-12-16 #126 Claude 리뷰어 5차 MAJOR-1, GitHub 은 삼킨다)
    id: '150zf 들여 쓴 이음 줄의 > 가 CDATA 의 첫 > 인 주석도 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '글 <![CDATA[ a' + NL + '    > <!-- b ]]> 끝' + NL),
  },
  {
    // 낱 CR 뒤 줄머리의 인용 표지도 뗀다 (#126 Claude 리뷰어 5차 MAJOR-2, GitHub 은 삼킨다)
    id: '150zg 낱 CR 로 이은 인용 줄의 tagfilter 태그 속성값 안 주석도 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '> 글 <xmp' + CRLF.slice(0, 1) + '> a="<!--"> 끝 -->' + NL),
  },
  {
    // 흉내로 이은 줄의 HTML 블록 판정은 믿지 않는다 — 게이트는 넷을 한 블록으로 보지만 GitHub 은 `<!-- d` 부터 `<!-->` 까지
    // 그 사이 만든 태그를 삼켜 뒤 글이 `<div>` 안으로 들어간다 (2026-12-16 #126 3차 퍼지, GitHub 렌더)
    id: '150zc 흉내로 이은 HTML 블록 줄 사이의 주석은 운다',
    expect: 'fail',
    mentions: ['닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + '> - ' + NL + '>   <div> <!-- d' + NL + '> > ' + NL + '> 1. <!-->' + NL),
  },
  // 151 계열 — 검사 28(닫히지 않은 HTML 태그). HTML 블록이 태그 · 속성값 따옴표 안에서 끝나면 GitHub 은 뒤 출력을 다음 `>` · 같은 따옴표까지
  // 태그로 먹는다 (2026-12-16 GitHub 렌더 · cmark-gfm 원시 출력)
  {
    // 고치기 전에는 통과했다 — GitHub 은 열린 따옴표부터 뒤를 통째로 삼키는데 조각 검사가 그 헤딩을 셌다
    id: '151 맨 위 HTML 블록이 속성값 따옴표 안에서 끝나면 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + "<div a='x" + NL + NL + "## 숨은 절" + NL + NL + "[a](#숨은-절)" + NL),
  },
  {
    // 따옴표가 없어도 다음 `>` 까지 먹는다 — `<h2>` 가 먹혀 헤딩이 글이 되고 앵커가 사라진다
    id: '151b 맨 위 HTML 블록이 태그 이름 뒤에서 끝나도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + "<div" + NL + NL + "## 숨은 절" + NL + NL + "[a](#숨은-절)" + NL),
  },
  {
    // 인용이 끝나 블록이 닫혀도 GitHub 은 블록 날글을 내보낸다
    id: '151c 인용 안 HTML 블록이 따옴표 안에서 끝나면 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + "> <div a=\"x" + NL + "본문." + NL),
  },
  {
    id: '151d 목록 항목 안 HTML 블록이 따옴표 안에서 끝나면 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + "- <div a='x" + NL + "본문." + NL),
  },
  {
    // 블록 첫 줄이 아니어도 같다
    id: '151e 블록 뒤 줄에서 연 태그가 닫히지 않아도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + "<div>" + NL + "<span a=\"x" + NL + NL + "본문." + NL),
  },
  {
    // 인용 표지 `>` 는 날 글에서 태그를 닫는다 — 표지를 뗀 글로도 읽어야 한다
    id: '151f 인용 표지 너머로 이은 태그 안 따옴표도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + "> <div" + NL + "> a=\"x" + NL + NL + "본문." + NL),
  },
  {
    // 인라인 처리 지시는 GitHub 이 첫 `>` 까지만 지운다 — 그 뒤 몸의 태그가 살아 뒤를 삼킨다
    id: '151g 문단의 인라인 처리 지시 몸에서 연 태그는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + "글 <? x > <b c=\"y ?> 끝" + NL),
  },
  {
    id: '151h 문단의 CDATA 몸에서 연 태그는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + "글 <![CDATA[ a > <b c=\" ]]> 끝" + NL),
  },
  {
    // tagfilter 는 여는 `<` 만 글자로 바꾼다 — 속성값 안의 `<b c='` 가 드러난다
    id: '151i tagfilter 태그 속성값 안에서 연 태그는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + "글 <xmp a=\"<b c='\"> 끝" + NL),
  },
  {
    // 블록 안에서도 tagfilter 태그는 태그가 아니다
    id: '151j HTML 블록 안 tagfilter 태그 속성값의 태그도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + "<div>" + NL + "<xmp a=\"<b c='\">" + NL + NL + "본문." + NL),
  },
  {
    // 낱 CR 은 GitHub 에서 줄 끝이다 — 게이트에는 한 줄이라 따옴표가 닫혀 보인다
    id: '151k 태그 안 낱 CR 은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + "> <div a=\"x" + CRLF.slice(0, 1) + "\">" + NL + NL + "본문." + NL),
  },
  {
    // 두 겹 인용은 블록 판정이 모르는 줄이다 — 그 줄 안에서 닫혀야 한다
    id: '151l 두 겹 인용 안 열린 태그는 그 줄에서 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + "> > <div\ta=" + NL + "width=\"1\">" + NL + NL + "본문." + NL),
  },
  {
    // 다른 블록에서 따옴표가 닫혀도 그 사이 GitHub 이 만든 `</blockquote>` 가 먹혀 뒤 글이 인용 안으로 들어간다
    id: '151m 다른 블록에서 닫힌 따옴표는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + "> <div a=\"x" + NL + "<div b=\"y\">" + NL + NL + "본문." + NL),
  },
  {
    // 따옴표 안의 `>` 는 태그를 닫지 않는다
    id: '151n 따옴표 안 > 뒤에서 끝난 태그도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + "<div title='a > b>" + NL + NL + "본문." + NL),
  },
  {
    // GitHub(cmark-gfm)은 `<!` 뒤 대문자만 HTML 블록으로 연다 — `<!x` 를 블록으로 보던 동안 `<div>` 가 그 가짜 블록을 닫아 뒤 `글 <!-- a` 를 문단으로 보았다(검사 27 거짓 초록, main 부터)
    id: '151o 소문자 <!x 는 문단이라 뒤 HTML 블록의 주석이 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 주석'],
    mutate: append('docs/spec.md', NL + "<!x" + NL + "<div>" + NL + "글 <!-- a" + NL + NL + "## 숨은 절" + NL + NL + "[a](#숨은-절)" + NL),
  },
  {
    // 파일 끝까지 열린 태그도 실패다 — 검사 27 의 파일 끝 주석과 같다
    id: '151q 파일 끝까지 열린 태그는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + "<div a=\"x" + NL),
  },
  {
    // README 의 여러 줄 `<img …>` 꼴 — 같은 블록 안에서 닫힌다
    id: '151r 같은 블록 안에서 여러 줄로 닫힌 태그는 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + "<p align=\"center\">" + NL + "  <img src=\"a.svg\" width=\"100%\"" + NL + "  alt=\"x\">" + NL + "</p>" + NL + NL + "본문." + NL),
  },
  {
    // 글 속 `"` 는 아무것도 아니다
    id: '151s HTML 블록 글 속 따옴표는 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + "<div>" + NL + "그는 \"말했다" + NL + NL + "본문." + NL),
  },
  {
    // 문단의 닫히지 않은 태그는 cmark 가 글자로 내보낸다
    id: '151t 문단 글의 닫히지 않은 태그는 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + "글 <span a=\"x" + NL + NL + "본문." + NL),
  },
  {
    // 맨 위 헤딩 · 표 줄의 닫히지 않은 태그도 글자다 — 보지 않는다(Grok 설계 판정)
    id: '151u 헤딩과 표 칸의 닫히지 않은 태그는 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + "## a<b 절" + NL + NL + "| a | b |" + NL + "|---|---|" + NL + "| x<y | z |" + NL),
  },
  {
    // 소문자 선언은 문단이다
    id: '151v 소문자 doctype 뒤 줄은 문단이다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + "<!doctype html>" + NL + "[a](plan.md) 를 본다." + NL),
  },
  {
    id: '151w 따옴표 안 > 를 품은 닫힌 태그는 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + "<div title=\"a > b\">" + NL + NL + "본문." + NL),
  },
  {
    // 두 겹 인용이 연 HTML 블록 줄은 블록 판정이 모른다 — `|` 가 들었다고 표 줄로 보아 건너뛰면 안 된다
    // (2026-12-16 #127 Claude 리뷰어 1차 MAJOR-1, GitHub 은 뒤 본문을 삼킨다)
    id: '151x 두 겹 인용 HTML 블록 줄의 | 는 표 줄이 아니다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + "> > <div a='x | y" + NL + NL + '본문 하나.' + NL),
  },
  {
    // 코드 스팬 안 앞 `<?` 가 진짜 처리 지시의 몸을 같이 먹으면 글 상태로 끝난다 — 여는 자리마다 따로 읽는다
    // (2026-12-16 #127 Grok 1차 g2 Q1, GitHub 은 뒤 헤딩을 삼킨다)
    id: '151y 코드 스팬 안 앞 처리 지시 표지 뒤의 진짜 처리 지시 몸도 본다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '`<? a >` <i j=" 글 <? x > <b c="y ?> 끝' + NL + NL + '## 숨은 절' + NL + NL + '[a](#숨은-절)' + NL),
  },
  {
    // cmark 는 `-->` 까지를 인라인 주석 하나로 내보내는데 HTML 은 `--!>` 에서 닫는다 (#127 Claude 리뷰어 1차 MAJOR-2, GitHub 렌더)
    id: '151z 인라인 주석의 --!> 뒤에서 연 태그는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '글 <!-- a --!> <b c=" --> 끝' + NL + NL + '## 숨은 절' + NL + NL + '[a](#숨은-절)' + NL),
  },
  {
    // `<!-->` · `<!--->` 는 그 자리에서 닫힌다 — 뒤 `<b c="` 는 GitHub 이 글자로 그린다 (#127 Claude 리뷰어 2차 MINOR-1, GitHub 렌더)
    id: '151z2 그 자리에서 닫힌 인라인 주석 뒤 글자 태그는 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '글 <!--> <b c=" --> 끝' + NL + NL + '글 <!---> <b c=" --> 끝' + NL + NL + '글 <!----> <b c=" --> 끝' + NL),
  },
  {
    // cmark 는 `--->` 에서 주석을 닫지 않아 먼 `-->` 까지 날 HTML 로 내보내고 HTML 은 `--->` 에서 닫는다
    // (2026-12-16 #127 Claude 리뷰어 3차 MAJOR-1, GitHub 은 뒤 헤딩을 삼킨다)
    id: '151z3 cmark 가 지나치는 ---> 뒤에서 연 태그는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '글 <!--<!---> <b c=" --> 끝' + NL + NL + '## 숨은 절' + NL + NL + '[a](#숨은-절)' + NL),
  },
  {
    // cmark 는 대시 줄기 나머지 2 의 `>`(`----->`)에서 주석을 닫는다 — HTML 은 앞 `--!>` 에서 닫아 그 사이 `<b c="` 가 산다
    // (2026-12-16 #127 Claude 리뷰어 4차 MAJOR-1, GitHub 은 끝을 삼킨다)
    id: '151z4 cmark 가 -----> 에서 닫는 주석 몸 안 --!> 뒤에서 연 태그는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '글 <!-- a --!> <b c=" -----> 끝' + NL + NL + '## 숨은 절' + NL + NL + '[a](#숨은-절)' + NL),
  },
  // 152 계열 — 검사 28 의 원시 글 원소 · svg CDATA. GitHub 의 tagfilter 는 그 이름들 뒤가 탭 · LF · CR · 스페이스 · `>` · `/>` 일 때만
  // `<` 를 글자로 바꾼다 — `/x` · `\f` · `\v` 는 거르지 않아 원시 글 원소가 열려 뒤 문서를 글로 삼키고, svg · math 안 CDATA 는 `]]>` 까지
  // 간다 (2026-12-16 GitHub 렌더). fail 케이스는 152zb(front matter, 경보 쪽 [추론]) · 152zh · 152zm(닫힌 select · template, 경보 쪽) 밖에는 GitHub 이 뒤를 삼키거나 납작하게 하는 꼴이고, main · 앞 판
  // head 와의 관계는 152o 부터 케이스마다 적는다. pass 케이스는 헛경보 대조다
  {
    id: '152 HTML 블록의 tagfilter 를 비껴간 <xmp/x> 는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '<div>' + NL + '<xmp/x>' + NL + '</div>' + NL + NL + '## 숨은 절' + NL + NL + '[a](#숨은-절)' + NL),
  },
  {
    id: '152b HTML 블록의 <xmp\\f> 도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '<div>' + NL + '<xmp\f>' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // plaintext 는 닫는 태그가 없다 — 거르지 않은 닫는 꼴로도 닫히지 않는다
    id: '152c plaintext 는 닫는 꼴이 따라와도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '<div>' + NL + '<plaintext/x>a</plaintext/x>' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // `</xmp >` 는 tagfilter 가 걸러 글자가 된다 — 원소를 닫지 못한다
    id: '152d 걸러지는 닫는 태그로는 원시 글 원소가 닫히지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '<div>' + NL + '<xmp/x>a</xmp >b' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // cmark 는 문단의 `<xmp\f>` 를 날 HTML 로 내보낸다
    id: '152e 문단의 <xmp\\f> 는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '글 <xmp\f> 끝' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: '152f 헤딩의 <style\\f> 도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '## a <style\f> b' + NL + NL + '본문.' + NL),
  },
  {
    // 처리 지시는 GitHub 이 첫 `>` 까지만 지운다 — 그 뒤 몸의 `<xmp/x>` 가 원소를 연다
    id: '152g 문단의 처리 지시 몸에서 연 원시 글 원소는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '글 <? a > <xmp/x> ?> 끝' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // `\v` 는 태그 이름의 글자다 — `xmp\v` 는 보통 원소라 그 속성값 따옴표가 뒤를 먹는다. `\v` 를 거른다고 보던 동안 글자로 건너뛰었다
    id: '152h <xmp\\v 뒤 열린 따옴표는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '<div>' + NL + '<xmp\v a="x' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: '152i svg 안 닫히지 않은 CDATA 는 > 가 앞에 있어도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '<div>' + NL + '<svg><![CDATA[ a > b' + NL + NL + '## 숨은 절' + NL + NL + '[a](#숨은-절)' + NL),
  },
  {
    id: '152j 인용 안 대문자 <Style/x> 도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '> <div>' + NL + '> <Style/x>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // 거르지 않은 닫는 태그 `</xmp/x>` · `</xmp\f…>` 는 원소를 닫는다 — 이름은 대소문자를 가리지 않는다
    id: '152k 거르지 않은 닫는 태그로 같은 블록에서 닫힌 원시 글 원소는 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '<div>' + NL + '<XMP/x>a</xmp/x>b' + NL + '<xmp/x>a</XMP\fb>c' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // `>` 가 없는 CDATA 는 두 이름공간의 끝이 같다 — svg 를 쓴 파일에서도 통과한다. `>` 를 품으면 닫혀 있어도 운다(152s 계열의 경보 쪽)
    id: '152l svg 를 쓴 파일의 > 없는 CDATA 는 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '<div>' + NL + '<svg><![CDATA[ a b ]]></svg>' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // 걸러지는 꼴 · 문단의 `<xmp/x>`(cmark 가 글자로 내보낸다) · 속성값 안 꼴은 원소를 열지 않는다
    id: '152m 걸러지거나 글자인 원시 글 원소 꼴은 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '<div>' + NL + '<xmp>' + NL + '<xmp\tx>' + NL + '</div>' + NL + NL + '글 <xmp/x> 끝' + NL + NL + '<div title="<xmp/x>">' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // 문단의 `<svg>` 뒤에서는 드러난 몸의 CDATA 도 `]]>` 까지 간다 (2026-12-16 GitHub 렌더 — `<svg>` 가 없으면 무해해 헛경보로 운다)
    id: '152n 문단 svg 뒤 처리 지시 몸의 닫히지 않은 CDATA 는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '<svg> 글 <? a > <![CDATA[ b ?> 끝' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // svg · math 안의 `<xmp/x>` 는 보통 원소다 — 원시 글로 읽으면 뒤 열린 따옴표를 `</xmp/x>` 에서 닫힌 것으로 본다
    // (2026-12-16 #128 Claude 리뷰어 1차 BLOCKER-1, GitHub 은 뒤를 삼킨다. 2882b18 이 놓치고 main 은 잡는다). svg 파일 규칙이 운다
    id: '152o svg 안 <xmp/x> 뒤 열린 따옴표는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '<div>' + NL + '<svg><xmp/x><i c="</xmp/x>' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // 같은 원인 — 원시 글로 읽으면 그 안의 CDATA 를 건너뛴다 (같은 리뷰 MAJOR-1. main 도 통과). svg 파일 규칙이 운다
    id: '152p svg 안 <style/x> 뒤 닫히지 않은 CDATA 는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '<div>' + NL + '<svg><style/x><![CDATA[ </style/x>' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // script 안에서 주석을 연 뒤의 `<script/x>` 는 이중 이스케이프로 들어가 첫 닫는 태그를 무른다 — 닫힌 것으로 보지 않는다
    // (같은 리뷰 BLOCKER-2, GitHub 은 뒤를 지운다)
    id: '152q 닫는 꼴이 따라온 script 도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '<div>' + NL + '<script/x><!--<script/x></script/x>-->' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // CDATA 안 낱 CR 둘은 GitHub 에서 빈 줄이라 블록이 끝나고 뒤 `]]>` 는 글자다 (같은 리뷰 MAJOR-2. main 도 통과). svg 파일 규칙이 운다
    id: '152r CDATA 안 낱 CR 너머의 ]]> 는 닫지 못한다',
    expect: 'fail',
    mentions: ['docs/spec.md:', '닫히지 않은 HTML 태그'],
    mutate: append('docs/spec.md', NL + '<div>' + NL + '<svg><![CDATA[ a > b' + CRLF.slice(0, 1) + CRLF.slice(0, 1) + '## 숨은 절' + CRLF.slice(0, 1) + CRLF.slice(0, 1) + ']]> 끝' + NL),
  },
  {
    // 한 블록 안에서 `</svg>` 로 이름공간이 바뀌면 HTML 로 읽어도 foreign 으로 읽어도 틀린다 — svg 를 쓴 파일의 갈리는 꼴은 통째로 운다
    // (2026-12-16 #128 Claude 리뷰어 2차 BLOCKER, GitHub 은 뒤를 삼킨다. 8f4ad54 가 놓치고 main 은 잡는다)
    id: '152s svg 를 닫은 뒤 CDATA 가 원시 글 꼴의 끝을 가린 꼴은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'svg · math 를 쓴 파일'],
    mutate: append('docs/spec.md', NL + '<div><svg><style/x></svg><![CDATA[ > <i a=" ]]></style/x>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // 같은 리뷰 MAJOR — CDATA 만으로 섞은 꼴 (main 도 통과)
    id: '152t svg 안팎 CDATA 를 섞은 꼴은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'svg · math 를 쓴 파일'],
    mutate: append('docs/spec.md', NL + '<div><svg><![CDATA[ > <b c=" ]]></svg><![CDATA[ > <i a=" ]]>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // 같은 리뷰 MAJOR — 원시 글 꼴만으로 섞은 꼴 (main 도 통과)
    id: '152u svg 안팎 원시 글 꼴을 섞은 꼴은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'svg · math 를 쓴 파일'],
    mutate: append('docs/spec.md', NL + '<div><svg><style/x> </svg><xmp/x> </style/x>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // svg 가 없는 파일은 HTML 읽기만으로 정확하다 — 원시 글 안 따옴표는 글이다 (GitHub 은 뒤 헤딩을 그린다)
    id: '152v svg 가 없는 파일의 닫힌 원시 글 안 따옴표는 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '<div>' + NL + '<xmp/x><i c="</xmp/x>' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // 게이트는 한 줄로 보는 낱 CR 줄을 GitHub 은 코드 줄과 HTML 블록 줄로 나눈다 — 첫 낱 CR 부터는 코드 줄도 svg 파일 규칙이 본다
    // (2026-12-16 #128 Claude 리뷰어 3차 BLOCKER-1, GitHub 은 뒤를 삼킨다. 2e2daed 가 놓치고 main 은 잡는다)
    id: '152w 낱 CR 로 이은 들여 쓴 코드 뒤 svg 안 원시 글 꼴은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'svg · math 를 쓴 파일'],
    mutate: append('docs/spec.md', NL + '    code' + CRLF.slice(0, 1) + '<div><svg><xmp/x><i c="</xmp/x>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // 같은 리뷰 MAJOR-1 — 낱 CR 로 닫은 펜스 뒤 svg 안 닫히지 않은 CDATA (main 도 통과)
    id: '152x 낱 CR 로 닫은 펜스 뒤 svg 안 CDATA 는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'svg · math 를 쓴 파일'],
    mutate: append('docs/spec.md', NL + '```' + NL + '```' + CRLF.slice(0, 1) + '<div><svg><![CDATA[ a > b' + NL + '```' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // 같은 리뷰 MINOR-1 — math 와 대문자 이름도 svg 파일 규칙의 방아쇠다 (main 은 둘 다 통과, GitHub 은 삼킨다)
    id: '152y math 안 닫히지 않은 CDATA 는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'svg · math 를 쓴 파일'],
    mutate: append('docs/spec.md', NL + '<div><math><![CDATA[ a > b' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: '152z 대문자 SVG 안 닫히지 않은 CDATA 는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'svg · math 를 쓴 파일'],
    mutate: append('docs/spec.md', NL + '<div><SVG><![CDATA[ a > b' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // 펜스 안의 svg 는 코드다 — 낱 CR 이 없으면 svg 파일 규칙이 보지 않는다
    id: '152za 펜스 안 svg CDATA 예시는 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '```html' + NL + '<svg><![CDATA[ a > b ]]></svg>' + NL + '```' + NL),
  },
  {
    // front matter 의 `<svg>` 도 svg 파일 규칙의 방아쇠다 — GitHub API 렌더는 front matter 를 구분선 · setext 헤딩으로 그린다
    // (2026-12-16 #128 Grok 3차 g2 [추론], 경보 쪽)
    id: '152zb front matter 의 svg 도 방아쇠다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'svg · math 를 쓴 파일'],
    mutate: (dir) => edit(dir, 'docs/spec.md', (t) => t.replace('title: Sillok 명세', 'title: Sillok <svg> 명세') + NL + '<div><![CDATA[ a > b' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // select 안에서는 원시 글 시작 태그가 무시된다 — 원시 글로 읽으면 그 안 열린 따옴표를 놓친다
    // (2026-12-16 #128 Claude 리뷰어 4차 BLOCKER-1, GitHub 은 뒤를 삼킨다. c8d2b13 이 놓치고 main 은 잡는다). 2026-12-17 부터 select · template 금지 규칙이 문다
    id: '152zc select 안 원시 글 꼴 속 열린 따옴표는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'select · template 태그 —'],
    mutate: append('docs/spec.md', NL + '<div><select><xmp/x><i c="</xmp/x></select></div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // template 안 col 뒤(column group 모드)에서는 원시 글 시작 태그가 무시된다
    // (2026-12-17 #128 Claude 리뷰어 5차 BLOCKER-1, GitHub 은 뒤를 삼킨다. d59f2b8 이 놓치고 main 은 잡는다). 2026-12-17 부터 select · template 금지 규칙이 문다
    id: '152zd template 안 col 뒤 원시 글 꼴 속 열린 따옴표는 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'select · template 태그 —'],
    mutate: append('docs/spec.md', NL + '<div><template><col><xmp/x><i c="</xmp/x></template></div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // 152ze 부터 select · template 금지 규칙 — GitHub 은 닫히지 않은 select 뒤의 태그를 닫는 자리까지 버려 헤딩이 글이 되고 그 `#조각` 이 끊긴다
    // (2026-12-17 GitHub 렌더, main 은 검사 23 까지 통과)
    id: '152ze HTML 블록의 닫히지 않은 select 뒤 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'select · template 태그 —'],
    mutate: append('docs/spec.md', NL + '<div><select></div>' + NL + NL + '## 숨은 절' + NL + NL + '[가기](#숨은-절)' + NL),
  },
  {
    id: '152zf 줄 하나의 select 도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'select · template 태그 —'],
    mutate: append('docs/spec.md', NL + '<select>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: '152zg 문단 안 select 도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'select · template 태그 —'],
    mutate: append('docs/spec.md', NL + '글 <select> 끝' + NL + NL + '## 숨은 절' + NL),
  },
  {
    // 닫혀 있어도 GitHub 정화기가 select · option 을 지운다 — 보이는 쓸모가 없어 경보 쪽으로 운다
    id: '152zh 닫힌 select 도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'select · template 태그 —'],
    mutate: append('docs/spec.md', NL + '<div><select><option>가</option></select></div>' + NL),
  },
  {
    id: '152zi 대문자 SELECT 와 폼 피드 꼴도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'select · template 태그 —'],
    mutate: append('docs/spec.md', NL + '<div><SELECT' + String.fromCharCode(12) + '></div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: '152zj 펜스 안 select · template 예시는 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '```html' + NL + '<select><option>가</option></select><template><col></template>' + NL + '```' + NL),
  },
  {
    // 문자 참조 · `\v` 로 쓴 이름은 select 를 열지 않는다 (2026-12-17 GitHub 렌더)
    id: '152zk 문자 참조와 수직 탭으로 쓴 select 는 통과한다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '글 &lt;select&gt; · <sel&#101;ct> 끝' + NL + NL + '<div><select' + String.fromCharCode(11) + '></div>' + NL),
  },
  {
    // template 안 첫 시작 태그가 col 이면 `</template>` 이나 겹쳐 연 `<template>` 까지 태그와 글을 모두 버린다 (2026-12-17 #129 Claude 리뷰어 1차 MAJOR-1,
    // GitHub 렌더, main 은 검사 23 까지 통과)
    id: '152zl template 안 col 뒤 헤딩을 가리키는 조각은 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'select · template 태그 —'],
    mutate: append('docs/spec.md', NL + '<div><template><col></div>' + NL + NL + '## 숨은 절' + NL + NL + '[가기](#숨은-절)' + NL),
  },
  {
    // 닫혀 있어도 GitHub 정화기가 template 을 지운다 — 경보 쪽
    id: '152zm 닫힌 template 도 운다',
    expect: 'fail',
    mentions: ['docs/spec.md:', 'select · template 태그 —'],
    mutate: append('docs/spec.md', NL + '<template>가</template> 글' + NL),
  },
  {
    // GFM 확장 자동 링크는 여는 대괄호가 쌓여 있지 않은 자리에서 공백 · `<` 앞까지 먹는다 — 뒤 `[` 가 글자라 링크가 없다
    // (#123 의 둔 발견 3 — main 부터. GitHub 렌더로 잼, 2026-12-17)
    id: '153a 확장 자동 링크가 먹은 대괄호의 링크로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3', '무엇의 절인지 밝히지 않은 §4'],
    mutate: append('docs/spec.md', NL + 'https://e.com/a[가 §1 나](plan.md) 와 www.e.com[다 §2 라](plan.md) 와 www.e.com/x[마](plan.md) §3 을 본다.' + NL + NL + '[바](plan.md) (HTTPS://e.com' + BS + '[사 §4 아](plan.md) 를 본다.' + NL),
  },
  {
    // 표는 `\` 가 앞에 없는 `|` 마다 칸을 가르고 칸마다 따로 읽는다 — 머리 · 행의 칸을 건너는 링크도, 칸을 건너는 코드 스팬도 없다.
    // 머리보다 많은 칸은 그리지 않는다 (#123 의 둔 발견 4 — main 부터. GitHub 렌더로 잼, 2026-12-17)
    id: '153b 표 칸을 건너는 링크와 스팬, 넘치는 칸의 링크로 § 를 밝히거나 숨기지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3', '무엇의 절인지 밝히지 않은 §4', '무엇의 절인지 밝히지 않은 §5'],
    mutate: append('docs/spec.md', NL + '| [가 §1 | 나](plan.md) |' + NL + '|-|-|' + NL + '| [다 §2 | 라](plan.md) |' + NL + '| `x | §3` | y |' + NL + '| a | b | [마](plan.md) §4 |' + NL + NL + '| 가 |' + NL + '|-|' + NL + 'www.e.com | [바](plan.md) §5' + NL),
  },
  {
    // 도달도 같다 — GitHub 이 그리지 않는 링크를 길로 세면 고아 문서가 숨는다
    id: '153c 확장 자동 링크 · 표 칸 · 넘치는 칸의 링크로 고아 문서에 닿았다고 치지 않는다',
    expect: 'fail',
    mentions: ['docs/orphan1.md : 진입점 README.md 에서 도달 불가', 'docs/orphan2.md : 진입점 README.md 에서 도달 불가', 'docs/orphan3.md : 진입점 README.md 에서 도달 불가'],
    mutate: (dir) => {
      for (const k of [1, 2, 3]) write(`docs/orphan${k}.md`, FM + '# 고아')(dir)
      append('docs/spec.md', NL + 'www.e.com[고](orphan1.md) 를 본다.' + NL + NL + '| 가 | 나 |' + NL + '|-|-|' + NL + '| [고 | 아](orphan2.md) |' + NL + '| 다 | 라 | [고](orphan3.md) |' + NL)(dir)
    },
  },
  {
    // 링크가 남는 꼴 — 대괄호 안(죽은 것도 쌓여 있다) · 공백 뒤 · 전자우편 · 글자 뒤 · `Www.` 는 자동 링크가 먹지 않고, `\|` 는 칸을
    // 가르지 않으며, 머리 `|` 는 칸이 아니고, 칸 안의 링크와 칸 머리의 자동 링크 뒤 링크는 링크다 (GitHub 렌더로 잼, 2026-12-17)
    id: '153d 확장 자동 링크와 표 칸이 끊지 않는 링크는 § 를 그대로 밝히고 길로 센다',
    expect: 'pass',
    mutate: (dir) => {
      write('docs/orphan1.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + '[가 www.e.com §1 나](plan.md) 와 [x](plan.md) www.e.com [가 §2 나](plan.md) 와 a@e.com[가 §3 나](plan.md) 를 본다.' + NL + NL + 'xwww.e.com[가 §4 나](plan.md) 와 xhttps://e.com[다 §5](plan.md) 와 Www.e.com[라 §6](plan.md) 와 [x [a](plan.md) www.e.com[가 §7 나](plan.md) 를 본다.' + NL + NL + '| a | b |' + NL + '|-|-|' + NL + '| [가 §8 ' + BS + '| 나](plan.md) | x |' + NL + '| y | [가 §9](plan.md) |' + NL + '| z |www.e.com [가](orphan1.md) |' + NL)(dir)
    },
  },
  {
    // 두 겹 컨테이너 안의 표도 칸을 가른다 — 위 판정은 그 표를 모르고 흉내 문단으로 잇는다 (이 PR 1차 Claude 리뷰 MAJOR-1 — main 부터,
    // GitHub 렌더로 잼, 2026-12-17)
    id: '153e 두 겹 컨테이너 안 표의 칸을 건너는 링크로 § 를 밝히거나 고아 문서에 닿지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3', '무엇의 절인지 밝히지 않은 §4', '무엇의 절인지 밝히지 않은 §5', 'docs/orphan1.md : 진입점 README.md 에서 도달 불가', 'docs/orphan2.md : 진입점 README.md 에서 도달 불가'],
    mutate: (dir) => {
      for (const k of [1, 2]) write(`docs/orphan${k}.md`, FM + '# 고아')(dir)
      // 인용 안 각주 첫 줄의 표(2차 리뷰 MAJOR), 앞 표의 칸 수를 물려받지 않는 다음 표의 버릴 칸(2차 MINOR-1)
      append('docs/spec.md', NL + '본문[^zq].' + NL + NL + '> [^zq]: | x | y |' + NL + '>     |---|---|' + NL + '>     | [가 §5 | 나](plan.md) |' + NL + NL + '- > | a | b | c |' + NL + '  > |---|---|---|' + NL + '  > | 1 | 2 | 3 |' + NL + '  | x |' + NL + '  |---|' + NL + '  | y | [고아](orphan2.md) |' + NL)(dir)
      append('docs/spec.md', NL + '> > | x | y |' + NL + '> > |---|---|' + NL + '> > | [가 §1 | 나](plan.md) |' + NL + '> > | [고 | 아](orphan1.md) |' + NL + NL + '- > | x | y |' + NL + '  > |---|---|' + NL + '  > | [가 §2 | 나](plan.md) |' + NL + NL + '> - | x | y |' + NL + '>   |---|---|' + NL + '>   | [가 §3 | 나](plan.md) |' + NL + NL + '> - > | x | y |' + NL + '>   > |---|---|' + NL + '>   > | [가 §4 | 나](plan.md) |' + NL)(dir)
    },
  },
  {
    // 표 안의 머리 · 구분 줄 꼴은 그 표의 행이라 앞 머리의 칸 수로 자르고, 같은 깊이에서 정말 새 표가 열리면 그 표의 칸 수로 자른다. 이름에
    // `>` 가 든 각주의 표도 칸을 가른다 (3차 Claude 리뷰 MAJOR-1 · 2, GitHub 렌더로 잼, 2026-12-17)
    id: '153g 표 안 머리 꼴 · 같은 깊이의 새 표 · 이름에 > 든 각주의 표에서 버릴 칸과 칸을 건너는 링크를 쓰지 않는다',
    expect: 'fail',
    mentions: ['docs/orphan1.md : 진입점 README.md 에서 도달 불가', 'docs/orphan2.md : 진입점 README.md 에서 도달 불가', '무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2'],
    mutate: (dir) => {
      for (const k of [1, 2]) write(`docs/orphan${k}.md`, FM + '# 고아')(dir)
      append('docs/spec.md', NL + '> > | x | y |' + NL + '> > |---|---|' + NL + '> > | a | b | c |' + NL + '> > |---|---|---|' + NL + '> > | p | q | [고아](orphan1.md) |' + NL + NL + '> - > | a | b | c |' + NL + '>   > |---|---|---|' + NL + '>   > | 1 | 2 | 3 |' + NL + '> > | x |' + NL + '> > |---|' + NL + '> > | y | [고아](orphan2.md) |' + NL + NL + '본문[^>].' + NL + NL + '> [^>]: | x | y |' + NL + '>     |---|---|' + NL + '>     | [가 §1 | 나](plan.md) |' + NL + NL + '본문[^c|d].' + NL + NL + '> [^c|d]: | x | y |' + NL + '>     |---|---|' + NL + '>     | [가 §2 | 나](plan.md) |' + NL)(dir)
    },
  },
  {
    // 표 머리의 칸 사이 긴 공백 — 끝 공백 떼기가 정규식이던 동안 자리마다 다시 시도해 제곱 시간이라 게이트가 멈췄다(4차 Claude 리뷰 MINOR-C.
    // 맨 위 표는 main 도 멈추고, 두 겹 컨테이너 표는 이 PR 의 표지 뗀 표 찾기가 노출을 넓혔다)
    id: '153h 표 머리 칸 사이의 긴 공백이 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '| x |' + ' '.repeat(300_000) + '끝 |' + NL + '|---|---|' + NL + '| a | b |' + NL + NL + '> > 글' + NL + '> > | x |' + ' '.repeat(300_000) + '끝 |' + NL + '> > |---|---|' + NL + '> > | a | b |' + NL),
  },
  // --- 154 계열: 긴 줄기의 제곱 시간 ---
  // 정규식(또는 자리마다 부르는 정규식)이 같은 글자의 긴 줄기에서 자리마다 끝까지 다시 훑어 게이트가 멈췄다 — 같은 글자를 받는 별표 둘이
  // 이어지거나(`[ \t]*\|?[ \t]*$`), 게으른 글이 한 칸씩 늘 때마다 뒤를 훑거나, 닫는 꼴이 없는 머리마다 끝까지 훑는 꼴이다. 모두 main 부터다
  // (#130 5차 Claude 리뷰 MINOR 와 그 부류 탐색). 아래 케이스는 main 에서 `run` 의 시한을 넘기고 이 판은 몇 초 안이다(#131 본문의 표)
  {
    id: '154a 표 구분 줄 꼴 뒤의 긴 공백이 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '| a | b |' + NL + '|---|---' + ' '.repeat(300_000) + 'x' + NL),
  },
  {
    // 헤딩 파서는 다른 문서가 조각으로 가리키는 파일에서만 돈다 — 같은 파일 안 조각 링크로 그 길을 연다
    id: '154b ATX 헤딩 글 가운데의 긴 공백이 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[목표](#목표)' + NL + NL + '## 머리' + ' '.repeat(300_000) + '끝' + NL + NL + '## 꼬리 #' + ' '.repeat(300_000) + '끝' + NL),
  },
  {
    // 백슬래시 줄기가 개체 참조 바로 앞에서 끝나면 옛 `\\*$` 도 첫 자리에서 맞아 선형이다 — 줄기 뒤에 글이 와야 자리마다 다시 훑었다
    id: '154c 개체 참조 § 보다 앞선 긴 백슬래시 줄기가 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + BS.repeat(600_000) + 'x [계획](plan.md) &sect;7 을 본다.' + NL),
  },
  {
    // `2)` 는 문단을 끊지 못해 이음 줄이다 — 헤딩 파서의 NESTED_PREFIX 까지 간다
    id: '154d 목록 표지 꼴 뒤의 긴 공백이 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[목표](#목표)' + NL + NL + 'a' + NL + '2)' + ' '.repeat(500_000) + 'x' + NL),
  },
  {
    id: '154e 닫히지 않은 [ 줄기가 검사 26 의 링크 걷기를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '[a](plan.md) ' + '['.repeat(600_000) + NL),
  },
  {
    id: '154f 파이썬 소스의 긴 CR 줄기가 mcp 들여오기 찾기를 멈추지 않는다',
    expect: 'pass',
    mutate: append('src/sillok/__init__.py', NL + String.fromCharCode(13).repeat(600_000) + 'x' + NL),
  },
  {
    // 끝(`>` · `?>` · `]]>`)이 뒤에 없는 날 HTML 머리 — 둘째 · 셋째 읽기가 머리마다 조각 끝까지 다시 훑었다
    id: '154g 끝 없는 선언 · 처리 지시 · CDATA 머리가 많은 문단이 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + 'x ' + '<!a'.repeat(200_000) + NL + NL + 'x ' + '<?'.repeat(300_000) + NL + NL + 'x ' + '<![CDATA['.repeat(70_000) + NL),
  },
  {
    // 검사 27 의 처리 지시 · CDATA 몸 안 `<!--` 찾기 — 머리마다 닫는 꼴이나 글 끝까지 다시 훑었다
    id: '154h 몸 안 주석 없는 처리 지시 · CDATA 머리가 많은 문단이 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + 'x ' + '<?'.repeat(300_000) + '>' + NL + NL + 'x ' + '<![CDATA[>'.repeat(60_000) + NL),
  },
  // 검사 29 — `.md` 의 낱 CR(줄 가운데든 파일 끝이든)은 파일 단위로 운다. CRLF 는 낱 CR 이 아니다.
  {
    id: '155a .md 줄 가운데 낱 CR 은 운다 (검사 29)',
    expect: 'fail',
    mentions: ['docs/spec.md : 낱 CR(뒤에 LF 가 없는 CR)이 있다'],
    mutate: append('docs/spec.md', NL + 'a' + String.fromCharCode(13) + 'b' + NL),
  },
  {
    // AGENTS.md 는 조각 링크의 대상이라 main 에서도 검사 23 이 운다 — 대조가 안 된다. CLAUDE.md 는 main 에서 통과했다(실측).
    id: '155b 색인 밖 .md 의 낱 CR 도 운다 (검사 29)',
    expect: 'fail',
    mentions: ['CLAUDE.md : 낱 CR(뒤에 LF 가 없는 CR)이 있다'],
    mutate: append('CLAUDE.md', NL + 'a' + String.fromCharCode(13) + 'b' + NL),
  },
  {
    id: '155c CRLF 줄 끝은 낱 CR 이 아니다 (검사 29)',
    expect: 'pass',
    // edit 를 쓰지 않는다 — CRLF 체크아웃에서는 이미 CRLF 라 바뀐 것이 없어 edit 가 주입 실패로 던진다(#154 1차 MINOR).
    mutate: (dir) => {
      const p = join(dir, 'docs/spec.md')
      writeFileSync(p, readFileSync(p, 'utf8').replace(/\r?\n/g, '\r\n'), 'utf8')
    },
  },
  {
    // 물결 줄기 뒤 낱 CR — 펜스 여는 줄 꼴의 `.*` 가 넘지 못해 줄기를 한 칸씩 되물렸다
    id: '154i 낱 CR 앞의 긴 물결 줄기가 게이트를 멈추지 않는다 — 시간만 잰다, 낱 CR 은 검사 29 만 운다',
    expect: 'fail',
    mentions: ['낱 CR(뒤에 LF 가 없는 CR)이 있다'],
    mutate: append('docs/spec.md', NL + '~'.repeat(150_000) + String.fromCharCode(13) + 'x' + NL),
  },
  {
    // § 앞의 닫히지 않은 `](` 줄기 — 링크 대상 꼴을 `](` 마다 끝까지 다시 훑었다. 링크가 아니라 맨 § 로 운다
    id: '154j § 앞의 닫히지 않은 ]( 줄기가 게이트를 멈추지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + 'x ' + ']('.repeat(300_000) + 'x §1' + NL),
  },
  {
    // svg 파일 규칙의 CDATA 찾기 — `>` 없는 머리마다 글 끝까지 다시 훑었다
    id: '154k svg 를 쓴 파일의 끝 없는 CDATA 머리가 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '<svg></svg>' + NL + NL + 'x ' + '<![CDATA['.repeat(200_000) + NL),
  },
  // 아래 셋은 정규식이 아니라 코드가 줄 · 표지마다 앞을 다시 센 자리다(#131 이 남긴 S1 · S2 · S4). main 에서 `run` 의 시한을 넘긴다
  {
    // 흉내 인용(readGhostQuote)이 표지마다 줄 머리부터 칸을 다시 셌다
    id: '154l 긴 > 줄기 한 줄이 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '>'.repeat(200_000) + NL),
  },
  {
    // 154l 의 짝 — 인용 안 목록 뒤 네 칸 넘게 들여 쓴 `>` 줄은 deepGhost 로 가고, 그 자리도 표지마다 칸을 다시 셌다(1차 Claude 리뷰 MAJOR-1)
    id: '154o 인용 안 목록 뒤 들여 쓴 긴 > 줄기가 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - a' + NL + '>     ' + '>'.repeat(200_000) + NL),
  },
  {
    // 문단 줄마다 문단 머리부터 줄을 복사해 참조 정의인지 다시 견줬다 — 끝의 `===` 는 그 답을 쓰는 setext 갈래까지 간다
    id: '154m 참조 정의 줄이 많은 문단이 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + Array.from({ length: 40_000 }, (_, k) => `[r${k}]: plan.md`).join(NL) + NL + '===' + NL),
  },
  {
    id: '154n 줄이 많은 문단이 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + ('[a' + NL).repeat(200_000)),
  },
  // 아래 다섯은 링크 색인이 `](` · `]` 마다 뒤나 쌓인 대괄호를 다시 훑은 자리다(#132 가 남긴 S3 과 같은 부류의 읽기 A). 다섯 모두 main 에서
  // `run` 의 시한을 넘기고, 고침 하나만 옛 비용으로 되돌린 게이트에서도 그 고침의 케이스가 시한을 넘긴다(2026-12-18 실측, PR #133 본문)
  {
    // 둘째 · 셋째 읽기(ghRead)의 괄호 짝 대상 걸음이 `](` 마다 닫히지 않는 괄호를 글 끝까지 걸었다 — 첫 `)` 가 가까워 읽기 A 는 짧다.
    // 대상이 외부 주소라 읽기 A 의 링크는 확인하지 않는다. 셋째 읽기는 첫 주소부터 줄 끝까지를 확장 자동 링크로 먹어 둘째 읽기만 걷는다
    id: '154p 닫히지 않는 괄호 대상 줄기가 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + 'x ' + '[a](https://e.com/((x)'.repeat(200_000) + NL),
  },
  {
    // 읽기 A 의 대상 꼴(옛 LINK_DEST)이 `](` 마다 뒤 첫 `)` 를 글 끝까지 찾았다 — 꺾쇠 대상이라 ghRead 의 걸음은 다음 `<` 에서 멈춘다
    id: '154q 닫는 괄호 없는 대상 줄기가 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + 'x ' + '[a](<b'.repeat(200_000) + NL),
  },
  {
    // 읽기 A 가 링크마다 쌓인 대괄호를 모두 죽였다
    id: '154r 대괄호 줄기 뒤 링크가 많은 문단이 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + 'x ' + '['.repeat(300_000) + '[a](https://e.com)'.repeat(300_000) + NL),
  },
  {
    // 읽기 A 가 어림 못 하는 대상(여기서는 괄호 든 대상)마다 쌓인 대괄호를 모두 표시했다 — 이미지라 바깥을 죽이지 않는다
    id: '154s 대괄호 줄기 뒤 괄호 든 대상이 많은 문단이 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + 'x ' + '['.repeat(300_000) + '![a](https://e.com/(x))'.repeat(300_000) + NL),
  },
  {
    // 154s 의 짝 — 빈 대상 `]()` 마다 쌓인 대괄호를 모두 표시했다
    id: '154t 대괄호 줄기 뒤 빈 대상이 많은 문단이 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + 'x ' + '['.repeat(300_000) + '[a]()'.repeat(300_000) + NL),
  },
  // 아래는 검사 27 · 28 이 tagfilter 태그마다 태그 끝까지 다시 훑고 몸을 따로 읽은 자리다(#131 이 남긴 S7). 154u 는 그 전 main 과, 고침 하나만
  // 옛 비용으로 되돌린 게이트에서 `run` 의 시한을 넘긴다(2026-12-18 실측, PR #134 본문)
  {
    // 끝 `>` 없는 태그 이름 줄기 — 태그마다 정규식이 글 끝까지 훑고(검사 27 의 속성값 안 주석) htmlRead 가 몸을 따로 읽었다(검사 28)
    id: '154u 끝 없는 tagfilter 태그가 많은 문단이 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + 'x ' + '<xmp '.repeat(150_000) + NL),
  },
  {
    // 같은 끝을 가진 태그 몸들의 읽기가 긴 따옴표 안에서 서로 다른 상태로 가면 (자리, 상태) 메모가 자리마다 상태 수만큼 쌓인다 — 메모를 Map 키로
    // 쌓던 판(PR #134 1차 head 897dc54)은 V8 Map 의 항목 한계를 넘어 게이트가 예외로 죽었다(Claude 리뷰어 1차 MINOR-1)
    id: '154v 같은 끝 태그 몸들이 긴 따옴표를 건너는 문단이 게이트를 죽이지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + 'x <xmp <? <xmp <b <xmp "' + 'a'.repeat(6_000_000) + '>" end' + NL),
  },
  // 아래 넷은 #134 가 남긴 같은 답의 제곱 시간이다 — 표지 · § · 닫히지 않은 `<!--` 마다 남은 줄이나 글 끝까지 다시 훑었다. 넷 모두 main 에서
  // `run` 의 시한을 넘기고 이 판은 몇 초 안이다(2026-12-19 실측, 이 케이스를 더한 PR 본문)
  {
    // scanBlocks 의 표지 걸음 — 표지마다 THEMATIC · LIST_HEAD 가 남은 줄 끝까지 다시 훑었다(`- ` 줄기 끝의 `x` 는 THEMATIC 이 끝까지 가서야
    // 틀린다). 번호 표지 줄은 LIST_HEAD 의 `(.*)$` 만 탄다. 표지 20만 개는 항목 모으기의 펼침 인자가 스택을 넘치던 크기다
    id: '154w 맨 목록 표지 줄기가 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + 'a' + NL + NL + '- '.repeat(200_000) + 'x' + NL + NL + '1. '.repeat(200_000) + 'x' + NL),
  },
  {
    // 검사 24 의 § 고리 — § 마다 앞 글 끝에 걸린 정규식이 줄 머리부터 다시 훑고(첫 문단), 이름을 줄 끝까지 조각내고(첫 문단), 문단의 코드
    // 스팬을 다 밟고(둘째), 파일의 링크를 다 밟았다(셋째 · 넷째). 문단마다 그 고침 하나만 옛 비용으로 되돌린 게이트에서 시한을 넘긴다.
    // § 는 `D30 §…` 으로 밝혀 파일을 찾지 않는다. 둘째 문단의 스팬 30만 개는 홀 모으기의 펼침 인자가 스택을 넘치던 크기다. 끝 절의
    // `아래§가` 줄기는 이름을 끊는 글자가 없어 § 마다 줄 끝까지 찾던 이름 걸음을 문다 — 이름이 뒤 `### 가` 로 풀려 문구 없이 통과한다
    // (PR #146 2차 Claude 리뷰)
    id: '154x 한 줄의 많은 § 가 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + 'x ' + 'D30 §실측 — 줄끝과 git '.repeat(150_000) + NL + NL + 'x ' + '`a` D30 §1 '.repeat(300_000) + NL + NL + '[b](https://e.com) '.repeat(300_000) + NL + NL + 'x ' + 'D30 §1 '.repeat(300_000) + NL + NL + '## 시험절' + NL + NL + '아래§가'.repeat(300_000) + NL + NL + '### 가' + NL),
  },
  {
    // 검사 25 의 열린 Q 문장 읽기가 주석을 지우는 정규식 — 닫히지 않은 `<!--` 마다 글 끝까지 다시 훑었다
    id: '154y 닫히지 않은 주석 머리가 많은 문서가 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + 'x ' + '<!-- '.repeat(400_000) + NL),
  },
  {
    // 검사 19 의 ADR 렌더 — 닫히지 않은 `<!--` 마다 그 줄의 코드 스팬을 다시 세고 짝을 문단 끝까지 다시 찾았다
    id: '154z 닫히지 않은 주석 머리가 많은 ADR 문단이 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('adr/0001-v1-stack-decisions.md', NL + 'x ' + '<!-- '.repeat(150_000) + NL),
  },
  {
    // 읽기 A 는 공백 든 대상을 건너뛰지 않는다 — 대상이 다음 링크의 `](` 를 품으면 `]` 마다 글 끝까지의 대상을 읽고(다듬기 · 공백 찾기) 내어
    // 검사 4 · 23 이 그 대상을 다시 훑었다(이차 시간). 대상이 모두 https 라 문구 없이 통과한다 — 옛 걸음은 시한을 넘긴다 (P7)
    id: '154za 겹친 공백 대상 줄기가 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + 'x ' + '[a](https://e.com/b'.repeat(200_000) + ' c)' + NL),
  },
  {
    // cmark-gfm 은 대상 안 괄호가 33 겹이면 대상을 버린다(32 겹은 링크 — GitHub 렌더로 잼). 읽기 A 는 첫 `)` 에서 끊어 두 줄 다 울고,
    // 읽기 B · G 는 32 겹 줄의 대상만 맺어야 한다 — 33 겹 줄의 대상까지 맺어 GitHub 에 없는 링크의 대상을 검사 4 · 23 에 더했다 (P8)
    id: '154zb 괄호가 33 겹인 대상은 링크로 읽지 않는다',
    expect: 'fail',
    mentions: ['끊긴 조각 #a' + '('.repeat(32) + ')'],
    absent: ['끊긴 조각 #a' + '('.repeat(33) + ')'],
    mutate: append('docs/spec.md', NL + '[나](plan.md#a' + '('.repeat(32) + ')'.repeat(32) + ') 와 [다](plan.md#a' + '('.repeat(33) + ')'.repeat(33) + ') 를 본다.' + NL),
  },
  {
    // 코드 스팬마다 공백 없는 겹친 대상 — 스팬마다 따로 걷는 걸음이 먼 `)` 까지의 대상을 하나씩 내고(이제 다음 `](` 까지), 링크마다 영역의
    // 스팬을 다 밟았다(이제 이분 탐색). 대상이 모두 https 라 문구 없이 통과한다 — 옛 걸음은 시한을 넘긴다 (#148 1차 Claude 리뷰 MINOR)
    id: '154zc 코드 스팬마다 겹친 대상이 든 문단이 게이트를 멈추지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + 'x ' + '`[a](https://e.com/b`x'.repeat(400_000) + 'c)' + NL),
  },
  {
    // U+2028 · U+2029 는 GitHub 에서 줄 끝이 아닌 글자다. 정보 문자열에 그것이 든 물결 펜스를 `.` 가 넘지 못해 펜스로 보지 않던 동안
    // 그 닫는 `~~~` 를 여는 줄로 읽어, 다음 펜스까지의 맨 § 를 코드로 숨겼다 (P11, GitHub 렌더로 잼 — 펜스 둘 사이의 문단)
    id: '154zd 정보 문자열에 U+2028 이 든 물결 펜스 뒤의 맨 § 를 숨기지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '~~~ a\u2028' + NL + 'x' + NL + '~~~' + NL + NL + '무엇의 §1 을 본다.' + NL + NL + '~~~ b\u2028' + NL + 'y' + NL + '~~~' + NL),
  },
  {
    // 같은 까닭으로 U+2028 이 든 목록 항목을 항목으로 보지 않던 동안 항목 안 네 칸 들여 쓴 문단을 들여 쓴 코드로 숨겼다 (P11, GitHub 렌더로 잼)
    id: '154ze U+2028 이 든 목록 항목 안 네 칸 문단의 맨 § 를 숨기지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '- a\u2028b' + NL + NL + '    무엇의 §1 을 본다.' + NL),
  },
  {
    // `/m` 의 `^` 는 U+2028 뒤에도 맞아, GitHub 이 글로 그리는 `x<U+2028>## D110` 을 ADR 의 마지막 결정으로 세어 `D110 이후로` 를 낡았다고
    // 울었다. 그 줄의 D110 은 없는 결정의 참조로 운다 (P11)
    id: '154zf U+2028 뒤의 ## Dnn 을 ADR 의 결정으로 세지 않는다',
    expect: 'fail',
    mentions: ['존재하지 않는 D110 을 참조한다'],
    absent: ['다음 번호는 D111', '열거가 D109 에서 끊긴다'],
    mutate: append('adr/0001-v1-stack-decisions.md', NL + 'x\u2028## D110 — 가짜' + NL),
  },
  {
    // LIST_HEAD 도 — U+2028 이 든 항목 줄을 새 블록으로 보지 않아 인용 문단의 게으른 이음으로 읽고, 인용 밖 항목에서 끊기는 링크로 § 를
    // 밝혔다 (#149 1차 Claude 리뷰 MINOR-1, GitHub 렌더로 잼 — 인용 문단과 목록이 갈린다)
    id: '154zg U+2028 이 든 목록 항목 줄은 인용 문단을 잇지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '> 인용 [참고 §1' + NL + '- a\u2028b](plan.md)' + NL),
  },
  {
    // 검사 19 의 문단 끊기는 빈 줄을 스페이스 · 탭으로만 본다 — trim 으로 보던 동안 U+2028 뿐인 줄에서 문단을 끊어 그 줄을 건너는 주석을
    // 지우지 않고, GitHub 이 주석으로 숨기는 면제 문장을 찾았다고 쳤다 (#149 1차 Claude 리뷰 MAJOR-2 — main 부터)
    id: '154zh 검사 19 는 U+2028 뿐인 줄을 건너는 주석 속 면제 문장을 세지 않는다',
    expect: 'fail',
    mentions: ['D62 의 면제 문장이 D62 절 안에 하나여야 한다'],
    mutate: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('처음부터 표를 갖는다.' + NL + '  면제는 정확히 넷이다: `## D26` · `## D27` · `## D28` · `## D29`.' + NL, '처음부터 표를 갖는다. <!--' + NL + '  \u2028' + NL + '  면제는 정확히 넷이다: `## D26` · `## D27` · `## D28` · `## D29`.' + NL + '  -->' + NL)),
  },
  {
    // 글에 U+2028 이 든 헤딩도 GitHub 은 헤딩으로 그린다 — 목록에서 빼던 동안 앞 절이 넓어져 그 뒤 절의 `아래 §다` 가 통과했다
    // (#149 1차 Claude 리뷰 MAJOR-1 — main 부터)
    id: '154zi U+2028 이 든 헤딩은 절을 끝낸다',
    expect: 'fail',
    mentions: ['아래 §다 — 이 줄 뒤 같은 절 안에 그런 절이 없다'],
    mutate: append('docs/spec.md', NL + '## 가' + NL + NL + '### 나\u2028x' + NL + NL + '아래 §다 를 본다.' + NL + NL + '## 다' + NL),
  },
  {
    // 154zf 의 묶음 제목 꼴 — `x<U+2028>## D109–D111` 의 끝 번호를 마지막 결정으로 셌다 (P11)
    id: '154zj U+2028 뒤의 묶음 제목을 ADR 의 결정으로 세지 않는다',
    expect: 'fail',
    mentions: ['존재하지 않는 D111 을 참조한다'],
    absent: ['다음 번호는 D112', '열거가 D109 에서 끊긴다'],
    mutate: append('adr/0001-v1-stack-decisions.md', NL + 'x\u2028## D109–D111 — 가짜' + NL),
  },
  {
    // plan §7 의 번호 목록 — `/m` 의 `^` 로 U+2028 뒤 `11. ` 을 단계로 세어 순서가 어긋났다고 울었다. GitHub 에서는 9 단계 항목의 글이다 (P11)
    id: '154zk U+2028 뒤의 번호를 plan §7 의 단계로 세지 않는다',
    expect: 'pass',
    mutate: (dir) => edit(dir, 'docs/plan.md', (t) => t.replace('10. 스모크:', 'x\u202811. 가짜' + NL + '10. 스모크:')),
  },
  {
    // 줄 가운데 낱 CR — GitHub 은 `### 나` CR `## 다` 를 두 헤딩으로 그려 뒤 `### 라` 는 `다` 의 하위 절인데, 게이트는 `\n` 으로만 줄을
    // 나눠 `가` 절의 `아래 §라` 로 셌다 (#149 2차 Claude 리뷰 MINOR — main 부터). 그 파일의 절은 확인할 수 없다로 운다
    id: '154zl 낱 CR 이 든 파일의 절은 확인할 수 없다',
    expect: 'fail',
    mentions: ['아래 §라 — 이 파일에 낱 CR 이 있어 절을 확인할 수 없다'],
    mutate: append('docs/spec.md', NL + '## 가' + NL + NL + '아래 §라 를 본다.' + NL + NL + '### 나\r## 다' + NL + NL + '### 라' + NL),
  },
  {
    // 헤딩 글 끝의 NBSP 는 GitHub 앵커에서 지워질 뿐 앞 공백의 `-` 를 남긴다(`다-`). trim 이 먼저 지우던 동안 `#다` 를 맞는 조각으로 셌다
    // (#149 2차 Claude 리뷰 MINOR — main 부터, GitHub 렌더의 id 로 잼)
    id: '154zm 끝에 NBSP 가 든 헤딩의 앵커를 깎지 않는다',
    expect: 'fail',
    mentions: ['끊긴 조각 #다 '],
    mutate: append('docs/spec.md', NL + '## 다 \u00a0' + NL + NL + '[x](#다)' + NL),
  },
  {
    id: '154zn 끝에 NBSP 가 든 헤딩의 앵커는 다- 다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '## 다 \u00a0' + NL + NL + '[x](#다-)' + NL),
  },
  {
    // 같은 trim 이 글 끝의 U+2028 을 지워 `## 마 <U+2028>` 를 모르는 꼴로 보내지 않고 `#마` 를 맞는 조각으로 셌다 — GitHub 앵커는 `마-` 다
    // (#149 2차 Claude 리뷰 MAJOR — 1차 고침이 낳은 거짓 초록)
    id: '154zo 끝에 U+2028 이 든 헤딩을 모르는 꼴로 센다',
    expect: 'fail',
    mentions: ['앵커를 계산할 줄 모르는 꼴이다'],
    mutate: append('docs/spec.md', NL + '## 마 \u2028 ' + NL + NL + '[x](#마)' + NL),
  },
  {
    // 절 이름은 앞뒤 공백을 다 깎은 글로 견준다 — 앵커를 위해 깎지 않은 글로 견주던 동안 눈에 같은 `문서 검색` 과 `문서 검색<NBSP>` 중
    // 하나에만 맞아 `§문서` 의 모호성 경보가 사라졌다 (#149 3차 Claude 리뷰 MAJOR-1 — 2차 고침이 낳은 거짓 초록)
    id: '154zp 끝에 NBSP 가 든 같은 이름의 절도 모호성으로 센다',
    expect: 'fail',
    mentions: ['그 이름으로 시작하는 절이 여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §문서 검색 을 본다.' + NL + NL + '### 문서 검색' + NL + NL + '### 문서 검색\u00a0' + NL),
  },
  // F4 — 절 이름의 모호성은 눈에 보이는 글로도 본다(sectionKey). 원문으로만 견주던 동안 GitHub 에서 같은 이름인 두 절이 하나에만 맞아
  // 모호성이 울지 않았다. 156a–156c · 156h · 156i 는 main(190ee2f)에서 통과했다 — 실측.
  ...[
    ['156a', '폭 없는 공백(ZWSP)', '### 문서 검색' + String.fromCharCode(0x200b)],
    ['156b', '`*` 강조', '### *문서* 검색'],
    ['156c', '코드 스팬', '### `문서` 검색'],
    ['156h', '`_` 강조', '### _문서_ 검색'],
    ['156i', '`~~` 취소선', '### ~~문서~~ 검색'],
    // Cf 가 아닌 무시 가능 글자(Default_Ignorable_Code_Point, 넓은 키) — 26d8ab6 에서 통과했다(H2). 156s 는 헤딩 쪽 보조 평면 글자다
    // (§ 뒤 보조 평면 글자를 한 글자로 접는 것은 아래 156w, § 앞 보조 평면 글자의 자리 표는 156z)
    ['156n', '이체 선택자(U+FE0F)', '### 문서 검색' + String.fromCodePoint(0xfe0f), 'H2'],
    ['156o', '한글 채움(U+3164)', '### 문서 검색' + String.fromCodePoint(0x3164), 'H2'],
    ['156p', '결합 자소 잇기(U+034F)', '### 문서' + String.fromCodePoint(0x034f) + ' 검색', 'H2'],
    ['156s', '이체 선택자 보충(U+E0100)', '### 문서' + String.fromCodePoint(0xe0100) + ' 검색', 'H2'],
    // 넓은 키만 우는 꼴 — 이체 선택자가 좁은 키를 막아 넓은 키의 표지 빼기 · Cf 빼기 · 앞 trim 을 지킨다(#156 4차 Claude MINOR)
    ['156za', '`~~` 와 이체 선택자', '### ~~문서~~ 검색' + String.fromCodePoint(0xfe0f), 'H2'],
    ['156zb', '`_` 와 이체 선택자', '### _문서_ 검색' + String.fromCodePoint(0xfe0f), 'H2'],
    ['156zc', '코드 스팬과 이체 선택자', '### `문서` 검색' + String.fromCodePoint(0xfe0f), 'H2'],
    ['156zd', 'Cf 이지만 무시 가능이 아닌 글자(U+FFF9)와 이체 선택자', '### 문서' + String.fromCodePoint(0xfff9) + ' 검색' + String.fromCodePoint(0xfe0f), 'H2'],
    ['156zf', '앞 NBSP 와 이체 선택자', '### ' + String.fromCodePoint(0xa0) + '문서 검색' + String.fromCodePoint(0xfe0f), 'H2'],
  ].map(([id, what, other, tag = 'F4']) => ({
    id: `${id} ${what}만 다른 같은 이름의 절도 모호성으로 센다 (${tag})`,
    expect: 'fail',
    mentions: ['그 이름으로 시작하는 절이 여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §문서 검색 을 본다.' + NL + NL + '### 문서 검색' + NL + NL + other + NL),
  })),
  // 키를 넓히던 d6def7a 가 통과시킨 main 의 실패 — 헤딩이 무시 가능 글자뿐이면 키가 비고(156q), 그 글자 뒤 공백은 trim 에 깎였다(156r)
  // (#156 1차 Grok Q1 · Claude BLOCKER-1, d6def7a 에서 통과 · main 26d8ab6 에서 실패 — 실측). 156t 는 앞 ZWSP 뒤 공백 — main 부터 통과했다(1차 Claude NIT).
  {
    id: '156q 무시 가능 글자뿐인 같은 이름의 절도 모호성으로 센다 (H2)',
    expect: 'fail',
    mentions: ['그 이름으로 시작하는 절이 여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §' + String.fromCodePoint(0x3164) + ' 을 본다.' + NL + NL + '### ' + String.fromCodePoint(0x3164) + NL + NL + '### *' + String.fromCodePoint(0x3164) + '*' + NL),
  },
  {
    id: '156r 무시 가능 글자 뒤 공백으로 시작하는 같은 이름의 절도 모호성으로 센다 (H2)',
    expect: 'fail',
    mentions: ['여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §' + String.fromCodePoint(0x3164) + ' 문서 검색 을 본다.' + NL + NL + '### ' + String.fromCodePoint(0x3164) + ' 문서 검색' + NL + NL + '### ' + String.fromCodePoint(0x3164) + ' *문서* 검색' + NL),
  },
  {
    id: '156t ZWSP 뒤 공백으로 시작하는 같은 이름의 절도 모호성으로 센다 (H2)',
    expect: 'fail',
    mentions: ['여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §' + String.fromCodePoint(0x200b) + ' 문서 검색 을 본다.' + NL + NL + '### ' + String.fromCodePoint(0x200b) + ' 문서 검색' + NL + NL + '### ' + String.fromCodePoint(0x200b) + ' *문서* 검색' + NL),
  },
  // 넓은 키는 좁은 키가 빼는 글자를 다 빼므로 좁은 키의 고장을 가린다 — 좁은 키만 우는 꼴을 둔다(#156 2차 Claude MINOR-1). 156u 는 넓은 키가
  // 둘 다 비고, 156v 는 넓은 키가 앞 공백을 남겨 맞지 않는다. 둘 다 main 26d8ab6 에서 실패한다(좁은 키는 main 그대로).
  {
    id: '156u 넓은 키가 빈 두 절도 좁은 키로 모호성으로 센다 (H2)',
    expect: 'fail',
    mentions: ['여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §*' + String.fromCodePoint(0x3164) + '* 을 본다.' + NL + NL + '### ' + String.fromCodePoint(0x3164) + NL + NL + '### *' + String.fromCodePoint(0x3164) + '*' + NL),
  },
  {
    id: '156v 앞 ZWSP 뒤 공백인 절도 좁은 키로 모호성으로 센다 (H2)',
    expect: 'fail',
    mentions: ['여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §문서 을 본다.' + NL + NL + '### 문서' + NL + NL + '### ' + String.fromCodePoint(0x200b) + ' 문서' + NL),
  },
  {
    // 좁은 키의 표지 빼기(`~` `_` 백틱)와 끝 trim — 넓은 키는 앞 ZWSP 뒤 공백 때문에 맞지 않아 좁은 키만 운다(#156 3차 Claude MINOR-1).
    // main 26d8ab6 에서도 실패한다 — 실측
    id: '156y 표지와 끝 NBSP 가 든 앞 ZWSP 절도 좁은 키로 모호성으로 센다 (H2)',
    expect: 'fail',
    mentions: ['여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §문서 검색 끝 을 본다.' + NL + NL + '### 문서 검색 끝' + NL + NL + '### ' + String.fromCodePoint(0x200b) + ' ~~문서~~ _검색_ `끝`' + String.fromCodePoint(0xa0) + NL),
  },
  {
    // 넓은 키의 끝 trimEnd — 공백 뒤 이체 선택자를 접으면 끝 공백이 남는다(#156 4차 Claude MINOR)
    id: '156ze 끝 공백 뒤 이체 선택자만 다른 같은 이름의 절도 넓은 키로 모호성으로 센다 (H2)',
    expect: 'fail',
    mentions: ['여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §문서 검색. 을 본다.' + NL + NL + '### 문서 검색' + NL + NL + '### 문서 검색 ' + String.fromCodePoint(0xfe0f) + NL),
  },
  // 키 코드 변이 84개를 하나씩 넣은 점검에서 어느 케이스도 잡지 못한 거짓 초록 아홉을 닫는 꼴(#156 5차 Claude MINOR).
  // 156zg 는 키 후보에 원문 절이 빠지고 다른 절만 남는 꼴(합치기 · some 의 비교), 156zh 는 두 자리 표가 갈리는 줄 머리(keyFrom 을
  // 넓은 표 · 원문 자리로 읽기), 156zi 는 넓은 줄의 이어진 Cf(g 정규식의 lastIndex 가 하나 걸러 남김), 156zj 는 좁은 줄의 이어진 Cf
  // (같은 lastIndex · 좁은 정규식의 u), 156zk · 156zl 은 `&sect;`(자리를 § 한 글자로 셈), 156zm 은 표지 글자뿐인 이름(두 키가 비어
  // 이름의 trim 만이 지킨다 — #156 6차 Claude MINOR, main 부터 있던 틈).
  {
    id: '156zg 키 후보에 원문 절이 빠지고 더 긴 다른 절만 남아도 모호성으로 센다 (H2)',
    expect: 'fail',
    mentions: ['여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §문서 검색 끝 을 본다.' + NL + NL + '### ' + '문서 검색' + NL + NL + '### ' + '*문서 검색 끝*' + NL),
  },
  {
    id: '156zh 줄 머리의 Cf 와 이체 선택자 뒤 § 도 좁은 키 자리를 맞게 읽는다 (H2)',
    expect: 'fail',
    mentions: ['여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + String.fromCodePoint(0x200b) + String.fromCodePoint(0xfe0f) + '아래 §문서 을 본다.' + NL + NL + '### ' + '문서' + NL + NL + '### ' + String.fromCodePoint(0x200b) + ' 문서' + NL),
  },
  {
    id: '156zi 이어진 Cf 가 든 § 뒤 글도 넓은 키로 접는다 (H2)',
    expect: 'fail',
    mentions: ['여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §문서' + String.fromCodePoint(0x200b) + String.fromCodePoint(0x200b) + ' 검색 을 본다.' + NL + NL + '### ' + '문서' + String.fromCodePoint(0x200b) + String.fromCodePoint(0x200b) + ' 검색' + NL + NL + '### ' + '문서 검색' + String.fromCodePoint(0xfe0f) + NL),
  },
  {
    id: '156zj 이어진 Cf 가 든 § 뒤 글도 좁은 키로 접는다 (H2)',
    expect: 'fail',
    mentions: ['여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §문' + String.fromCodePoint(0x200b) + String.fromCodePoint(0x200b) + '서 을 본다.' + NL + NL + '### ' + '문' + String.fromCodePoint(0x200b) + String.fromCodePoint(0x200b) + '서' + NL + NL + '### ' + String.fromCodePoint(0x200b) + ' 문서' + NL),
  },
  {
    id: '156zk 엔티티 § 뒤 이름도 좁은 키 자리를 맞게 읽는다 (H2)',
    expect: 'fail',
    mentions: ['여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 &sect;문서 을 본다.' + NL + NL + '### ' + '문서' + NL + NL + '### ' + String.fromCodePoint(0x200b) + ' 문서' + NL),
  },
  {
    id: '156zl 엔티티 § 뒤 이름도 넓은 키 자리를 맞게 읽는다 (H2)',
    expect: 'fail',
    mentions: ['여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 &sect;문서 검색 을 본다.' + NL + NL + '### ' + '문서 검색' + NL + NL + '### ' + '~~문서~~ 검색' + String.fromCodePoint(0xfe0f) + NL),
  },
  {
    id: '156zm 표지 글자뿐인 이름에 끝 NBSP 만 다른 같은 이름의 절도 모호성으로 센다 (H2)',
    expect: 'fail',
    mentions: ['여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §* 을 본다.' + NL + NL + '### *' + NL + NL + '### *' + String.fromCodePoint(0xa0) + NL),
  },
  // 넓은 키의 § 줄 자리 표 — 156w 는 § 뒤 글의 보조 평면 글자(서러게이트 짝을 한 글자로 읽는다), 156x 는 줄 머리의 무시 가능 글자
  // (좁은 키의 자리 표로 넓은 줄을 읽으면 빗나간다), 156z 는 § 앞 보조 평면 글자(자리 표가 짝마다 두 칸씩 센다). #156 2·3차 Claude NIT.
  {
    id: '156z § 앞에 보조 평면 글자가 있어도 § 자리를 맞게 읽는다 (H2)',
    expect: 'fail',
    mentions: ['여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + String.fromCodePoint(0x1f600) + ' 아래 §문서 검색 을 본다.' + NL + NL + '### 문서 검색' + NL + NL + '### 문서 검색' + String.fromCodePoint(0xfe0f) + NL),
  },
  {
    id: '156w § 뒤 글의 보조 평면 글자도 넓은 키로 접는다 (H2)',
    expect: 'fail',
    mentions: ['여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §문서' + String.fromCodePoint(0xe0100) + ' 검색 을 본다.' + NL + NL + '### 문서 검색' + NL + NL + '### 문서' + String.fromCodePoint(0xe0100) + ' 검색' + NL),
  },
  {
    id: '156x 줄 머리에 무시 가능 글자가 있어도 넓은 키의 § 자리를 맞게 읽는다 (H2)',
    expect: 'fail',
    mentions: ['여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + String.fromCodePoint(0xfe0f) + String.fromCodePoint(0xfe0f) + '아래 §문서 검색 을 본다.' + NL + NL + '### 문서 검색' + NL + NL + '### 문서 검색' + String.fromCodePoint(0xfe0f) + NL),
  },
  {
    // 키는 절을 찾지 않는다 — 강조한 이름 하나를 맨 글로 가리키면 main 처럼 `그런 절이 없다` 다(알려진 헛경보, 실패 쪽).
    // 키로 찾던 707d5ea 는 통과시켰다 — 같은 길이 아래 156f · 156g 의 거짓 초록을 냈다(#155 1차 Grok).
    id: '156d 강조한 절 이름을 맨 글로 가리키면 키로 찾지 않는다 (F4)',
    expect: 'fail',
    mentions: ['그런 절이 없다'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §문서 검색 을 본다.' + NL + NL + '### *문서* 검색' + NL),
  },
  {
    // 156d 의 § 쪽 — 강조해 쓴 § 뒤 이름도 키로 찾지 않는다(main 과 같다).
    id: '156e 강조해 쓴 § 뒤 이름은 키로 찾지 않는다 (F4)',
    expect: 'fail',
    mentions: ['그런 절이 없다'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §*문서* 검색 을 본다.' + NL + NL + '### 문서 검색' + NL),
  },
  // 키가 절을 찾던 707d5ea 의 거짓 초록 — 글자로 남는 표지를 키가 뺐다(#155 1차 Grok Q2 · Q3). 707d5ea 에서 통과했다 — 실측.
  {
    id: '156f `가~나 절` 은 `§가나 절` 이 아니다 (F4)',
    expect: 'fail',
    mentions: ['그런 절이 없다'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §가나 절 을 본다.' + NL + NL + '### 가~나 절' + NL),
  },
  {
    id: '156g `\\*9.` 절은 `§9` 가 아니다 (F4)',
    expect: 'fail',
    mentions: ['그런 절이 없다'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §9 를 본다.' + NL + NL + '### \\*9. 가' + NL),
  },
  // 키 후보는 키 길이로 고른다(#155 2차 Claude MINOR-1) — 4bdb627 은 156k 를 헛경보로, 156l · 156m 을 통과로 냈다 — 실측.
  {
    id: '156k 강조만 한 짧은 이름은 더 긴 이름의 절과 겹치지 않는다 (F4)',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §API 키 를 본다.' + NL + NL + '### **API**' + NL + NL + '### API 키' + NL),
  },
  {
    id: '156l 강조해 쓴 § 뒤 이름도 같은 이름의 두 절이면 모호성으로 센다 (F4)',
    expect: 'fail',
    mentions: ['그 이름으로 시작하는 절이 여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §*문서* 검색 을 본다.' + NL + NL + '### *문서* 검색' + NL + NL + '### 문서 검색' + NL),
  },
  {
    id: '156m ZWSP 를 쓴 § 뒤 이름도 같은 이름의 두 절이면 모호성으로 센다 (F4)',
    expect: 'fail',
    mentions: ['그 이름으로 시작하는 절이 여럿이다 (2개)'],
    mutate: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §문서 검색' + String.fromCharCode(0x200b) + ' 을 본다.' + NL + NL + '### 문서 검색' + NL + NL + '### 문서 검색' + String.fromCharCode(0x200b) + NL),
  },
  {
    // § 를 쓴 파일의 첫 낱 CR 부터는 펜스 판정을 믿지 않는다 — GitHub 은 `\`\`\`` CR 뒤를 펜스 밖 문단으로 그리는데 게이트는 펜스 안으로
    // 보아 끊긴 § 를 건너뛰었다 (#149 3차 Claude 리뷰 MINOR-1 — main 부터)
    id: '154zq 낱 CR 로 닫힌 펜스 뒤의 § 를 건너뛰지 않는다',
    expect: 'fail',
    mentions: ['§999 — docs/plan.md 에 그런 절이 없다'],
    mutate: append('docs/spec.md', NL + '```' + NL + 'x' + NL + '```\r[plan](plan.md) §999' + NL + '```' + NL),
  },
  {
    // 정의 머리의 이름 읽기는 루프다 — 정규식 `(?:[^[\]\\]|\\[^])+` 로 두던 동안 아주 긴 이름에서 V8 의 되추적 스택이 넘쳐 게이트가
    // 판정 대신 RangeError 로 죽었다 (2026-12-18 감사 P9, main 부터). 판정이 나오는지만 본다
    id: '154zr 아주 긴 이름의 참조 정의도 판정한다 — 스택이 넘치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    absent: ['RangeError'],
    mutate: append('docs/spec.md', NL + '[' + 'a'.repeat(9e6) + ']: nope.md' + NL),
  },
  {
    // 여러 줄 이름의 끝 줄(`…]: 대상`)도 같은 루프다 (P9)
    id: '154zs 아주 긴 여러 줄 이름의 끝 줄도 판정한다 — 스택이 넘치지 않는다',
    expect: 'fail',
    mentions: ['여러 줄에 걸친 참조 정의'],
    absent: ['RangeError'],
    mutate: append('docs/spec.md', NL + '[x' + NL + 'a'.repeat(9e6) + ']: nope.md' + NL),
  },
  {
    // 참조 정의만으로 된 문단인지 보는 scanBlocks 의 LINK_REF_DEF 도 같은 꼴이었다 — 정의 줄 뒤에 `===` 가 오면 그 정규식이 넘쳤다
    // (#151 1차 Claude 리뷰 MINOR, main 부터)
    id: '154zt 아주 긴 이름의 정의 뒤 === 도 판정한다 — 스택이 넘치지 않는다',
    expect: 'fail',
    mentions: ['docs/spec.md : 끊긴 링크 -> nope.md'],
    absent: ['RangeError'],
    mutate: append('docs/spec.md', NL + '[' + 'a'.repeat(9e6) + ']: nope.md' + NL + '===' + NL),
  },
  {
    // 게으른 줄과 바깥 인용의 줄은 표의 행이 아니다 — GitHub 은 문단으로 그려 링크가 남는다 (2차 리뷰 MINOR-2, GitHub 렌더)
    id: '153f 두 겹 컨테이너 안 표의 칸 안 링크와 표 뒤 게으른 줄 · 바깥 인용 줄의 링크는 § 를 그대로 밝힌다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > | x | y |' + NL + '> > |---|---|' + NL + '> > | [가 §1](plan.md) | 나 |' + NL + NL + '> > | x | y |' + NL + '> > |---|---|' + NL + '| [가 §2 | 나](plan.md) |' + NL + NL + '> > | x | y |' + NL + '> > |---|---|' + NL + '> 글 [가 §3 | 나](plan.md)' + NL),
  },
  {
    // 인용 안 각주의 첫 줄이 글이면 네 칸 이음 줄의 표를 주 판정이 머리만 적고 구분 줄부터는 들여 쓴 코드로 읽는다. 머리가 게으르거나 얕은
    // 인용 줄이어도 구분 줄의 깊이에서 열린 문단의 끝 줄이면 GitHub 은 표를 그린다 (#130 4차 Claude 리뷰 MAJOR-A · B — main 부터, GitHub 렌더로 잼,
    // 2026-12-19)
    id: '153i 인용 안 각주의 이음 줄 표와 게으른 · 얕은 머리의 두 겹 표에서 칸을 건너는 링크로 § 를 밝히거나 고아 문서에 닿지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3', 'docs/orphan1.md : 진입점 README.md 에서 도달 불가', 'docs/orphan2.md : 진입점 README.md 에서 도달 불가'],
    mutate: (dir) => {
      for (const k of [1, 2]) write(`docs/orphan${k}.md`, FM + '# 고아')(dir)
      append('docs/spec.md', NL + '본문[^pa].' + NL + NL + '> [^pa]: 글' + NL + '>     | x | y |' + NL + '>     |---|---|' + NL + '>     | [가 §1 | 나](plan.md) |' + NL + '>     | a | b | [고아](orphan1.md) |' + NL + NL + '> > 글' + NL + '| x | y |' + NL + '> > |---|---|' + NL + '> > | [가 §2 | 나](plan.md) |' + NL + '> > | a | b | [고아](orphan2.md) |' + NL + NL + '> > 글' + NL + '> | x | y |' + NL + '> > |---|---|' + NL + '> > | [가 §3 | 나](plan.md) |' + NL)(dir)
    },
  },
  {
    // 구분 줄이 머리보다 얕으면 게으른 줄이라 GitHub 은 표를 열지 않고 문단으로 그려 링크가 남는다 (#130 4차 Claude 리뷰 MAJOR-B 의 반대 방향, GitHub 렌더)
    id: '153j 머리보다 얕은 구분 줄 꼴 뒤의 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> > | x | y |' + NL + '> |---|---|' + NL + '> > | [가 §1 | 나](plan.md) |' + NL),
  },
  {
    // 얕은 머리의 문단이 구분 줄과 다른 깊이에서 열렸으면 구분 줄은 새 인용을 열 뿐이라 표가 아니다 (GitHub 렌더, 2026-12-19 격자 g4)
    id: '153k 다른 깊이 문단의 게으른 줄 뒤 더 깊은 인용의 구분 줄 꼴 뒤 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '> - 글' + NL + '| x | y |' + NL + '>   > |---|---|' + NL + '>   > | [가 §1 | 나](plan.md) |' + NL),
  },
  {
    // 표는 게으른 줄을 받지 않는다 — 각주 몸 칸(네 칸)에 못 미친 `> | 행 |` 에서 GitHub 은 표를 닫고 문단으로 그려 링크가 남는다 (GitHub 렌더,
    // 2026-12-19 격자 g4)
    id: '153l 각주 몸 칸에 못 미친 행 꼴의 링크 글 안 § 를 맨 § 로 보지 않는다',
    expect: 'pass',
    mutate: append('docs/spec.md', NL + '본문[^pb].' + NL + NL + '> [^pb]: 글' + NL + '| x | y |' + NL + '>     |---|---|' + NL + '> | [가 §1 | 나](plan.md) |' + NL),
  },
  {
    // 위 줄이 코드 · HTML 블록이면 GitHub 은 게으른 이음을 받지 않아 머리가 제 깊이의 문단이다. 머리가 게으를 수만 있어도(`<b>` · 백틱 · `~`
    // 머리) 표다 (#147 1차 Claude 리뷰 MAJOR-1 · 3, GitHub 렌더로 잼, 2026-12-19)
    id: '153m 코드 · HTML 블록 뒤 머리와 블록 꼴로 시작하는 게으른 머리의 두 겹 표에서 칸을 건너는 링크로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3', '무엇의 절인지 밝히지 않은 §4', '무엇의 절인지 밝히지 않은 §5', '무엇의 절인지 밝히지 않은 §6'],
    mutate: append('docs/spec.md', NL + '> > >     code' + NL + '> > | x | y |' + NL + '> > |---|---|' + NL + '> > | [가 §1 | 나](plan.md) |' + NL + NL + '> > > ```' + NL + '> > > code' + NL + '> > | x | y |' + NL + '> > |---|---|' + NL + '> > | [가 §2 | 나](plan.md) |' + NL + NL + '> > > <div>' + NL + '> > | x | y |' + NL + '> > |---|---|' + NL + '> > | [가 §3 | 나](plan.md) |' + NL + NL + '> > 글' + NL + '<b>x</b> | y' + NL + '> > |---|---|' + NL + '> > | [가 §4 | 나](plan.md) |' + NL + NL + '> > 글' + NL + '`a` | y' + NL + '> > |---|---|' + NL + '> > | [가 §5 | 나](plan.md) |' + NL + NL + '> > 글' + NL + '~x | y' + NL + '> > |---|---|' + NL + '> > | [가 §6 | 나](plan.md) |' + NL),
  },
  {
    // 행 하한은 실제 열로 잰다 — `>> ` 뒤 탭은 한 칸이다 (#147 1차 Claude 리뷰 MAJOR-2, GitHub 렌더)
    id: '153n 표지 뒤 탭으로 들여 쓴 구분 줄의 두 겹 표에서 칸을 건너는 링크로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1'],
    mutate: append('docs/spec.md', NL + '>> | x | y |' + NL + '>> ' + '\t' + '|---|---|' + NL + '>> | [가 §1 | 나](plan.md) |' + NL),
  },
  {
    // 게으른 `===` · `--` 는 밑줄이 아니라 문단의 글이다 — 그 뒤 게으른 머리도 안쪽 인용의 표다 (#147 1차 Claude 리뷰 MAJOR-3 — main 부터, GitHub 렌더)
    id: '153o 게으른 밑줄 꼴 뒤 게으른 머리의 두 겹 표에서 칸을 건너는 링크로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2'],
    mutate: append('docs/spec.md', NL + '> > 글' + NL + '===' + NL + '| x | y |' + NL + '> > |---|---|' + NL + '> > | [가 §1 | 나](plan.md) |' + NL + NL + '> > 글' + NL + '--' + NL + '| x | y |' + NL + '> > |---|---|' + NL + '> > | [가 §2 | 나](plan.md) |' + NL),
  },
  {
    // 문단을 끊고 제 깊이에서 새 문단을 연 줄(목록 표지 · 각주 머리)의 깊이도 그 뒤 게으른 머리의 후보다. 걸음이 적는 행은 문단 사슬을 끊지
    // 않는다 — 깊은 머리 뒤 더 깊은 구분 줄의 표 (#147 2차 Claude 리뷰 MAJOR-1 · 2, GitHub 렌더로 잼, 2026-12-19)
    id: '153p 새 문단을 연 줄 뒤 게으른 머리와 앞 표 꼴 뒤 더 깊은 표에서 칸을 건너는 링크로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3', '무엇의 절인지 밝히지 않은 §4'],
    mutate: append('docs/spec.md', NL + '> > > 글' + NL + '> > - item' + NL + '| x | y |' + NL + '> >   |---|---|' + NL + '> >   | [가 §1 | 나](plan.md) |' + NL + NL + '> > > 글' + NL + '> > 1) item' + NL + '| x | y |' + NL + '> >    |---|---|' + NL + '> >    | [가 §2 | 나](plan.md) |' + NL + NL + '본문[^pc].' + NL + NL + '> > > 글' + NL + '> > [^pc]: 글2' + NL + '| x | y |' + NL + '> >     |---|---|' + NL + '> >     | [가 §3 | 나](plan.md) |' + NL + NL + '> > > 글' + NL + '> > | a | b |' + NL + '> > |---|---|' + NL + '> > > |---|---|' + NL + '> > > | [가 §4 | 나](plan.md) |' + NL),
  },
  {
    // 주 판정이 깊은 문단의 게으른 `> a | b` · `> -|-` 를 한 겹 표로 읽어도 그 줄은 깊은 문단의 글일 수 있다 — 그 뒤 게으른 머리의 표
    // (#147 3차 Claude 리뷰 MAJOR-1 — main 부터, GitHub 렌더로 잼)
    id: '153q 주 판정이 표로 읽은 게으른 줄 뒤 게으른 머리의 두 겹 표에서 칸을 건너는 링크로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2'],
    mutate: append('docs/spec.md', NL + '> > > 글' + NL + '> | a | b |' + NL + '> |---|---|' + NL + '| x | y |' + NL + '> > > |---|---|' + NL + '> > > | [가 §1 | 나](plan.md) |' + NL + NL + '> > 글' + NL + '> a | b' + NL + '> -|-' + NL + '| x | y |' + NL + '> > |---|---|' + NL + '> > | [가 §2 | 나](plan.md) |' + NL),
  },
  {
    // 문단 안에서 표지가 아닐 수 있는 표지(1 이 아닌 순서 표지 · 빈 항목 · 표지 사이 네 칸 이상)는 글일 수 있다 — 그 줄의 깊이를 부풀리거나
    // 뗀 몸으로 후보를 지우지 않는다 (#147 3차 Claude 리뷰 MAJOR-2 — main 부터, GitHub 렌더로 잼)
    id: '153r 문단을 끊지 못하는 표지 꼴 줄 뒤나 그 줄 머리의 두 겹 표에서 칸을 건너는 링크로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3', '무엇의 절인지 밝히지 않은 §4', '무엇의 절인지 밝히지 않은 §5', '무엇의 절인지 밝히지 않은 §6'],
    mutate: append('docs/spec.md', NL + '> > 글' + NL + '> > 2) > x | y' + NL + '> > |---|---|' + NL + '> > | [가 §1 | 나](plan.md) |' + NL + NL + '> > 글' + NL + '> > 2) # h' + NL + '| x | y |' + NL + '> > |---|---|' + NL + '> > | [가 §2 | 나](plan.md) |' + NL + NL + '> > 글' + NL + '> > +' + NL + '| x | y |' + NL + '> > |---|---|' + NL + '> > | [가 §3 | 나](plan.md) |' + NL + NL + '> > 글' + NL + '> >     > x | y' + NL + '> > |---|---|' + NL + '> > | [가 §4 | 나](plan.md) |' + NL + NL + '> > 글' + NL + '> > 1.' + NL + '| x | y |' + NL + '> > |---|---|' + NL + '> > | [가 §5 | 나](plan.md) |' + NL + NL + '> > 글' + NL + '> > 2) ==' + NL + '| x | y |' + NL + '> > |---|---|' + NL + '> > | [가 §6 | 나](plan.md) |' + NL),
  },
  {
    // 표지를 실제 열로 센다 — `>` 가 반쯤 먹은 탭의 남은 칸과 각주 머리 앞 공백도 네 칸이면 그 뒤는 글이다. 줄 끝 `\r` 은 떼고 본다 —
    // 남기면 CRLF 파일의 줄 끝 빈 항목을 표지로 못 보았다 (#147 4차 Claude 리뷰 MAJOR-1 · 2 — main 부터, GitHub 렌더로 잼)
    id: '153s 탭이 남긴 칸 · 들여 쓴 각주 머리 · CRLF 빈 항목 뒤 두 겹 표에서 칸을 건너는 링크로 § 를 밝히지 않는다',
    expect: 'fail',
    mentions: ['무엇의 절인지 밝히지 않은 §1', '무엇의 절인지 밝히지 않은 §2', '무엇의 절인지 밝히지 않은 §3', '무엇의 절인지 밝히지 않은 §4', '무엇의 절인지 밝히지 않은 §5', '무엇의 절인지 밝히지 않은 §6'],
    mutate: append('docs/spec.md', NL + '> > > 글' + NL + '>>' + '\t' + '   - # h' + NL + '| x | y |' + NL + '> > > |---|---|' + NL + '> > > | [가 §1 | 나](plan.md) |' + NL + NL + '> > > 글' + NL + '>>' + '\t' + '   > > > x | y' + NL + '> > > |---|---|' + NL + '> > > | [가 §2 | 나](plan.md) |' + NL + NL + '본문[^pd].' + NL + NL + '> > > 글' + NL + '> >     [^pd]: # h' + NL + '| x | y |' + NL + '> > > |---|---|' + NL + '> > > | [가 §3 | 나](plan.md) |' + NL + NL + '본문[^pe].' + NL + NL + '> > > 글' + NL + '> >     [^pe]: > > x | y' + NL + '> > > |---|---|' + NL + '> > > | [가 §4 | 나](plan.md) |' + NL + NL + '> > 글\r\n> > +\r\n| x | y |' + '\r\n' + '> > |---|---|' + '\r\n' + '> > | [가 §5 | 나](plan.md) |' + '\r\n' + NL + '> > 글\r\n> > 1.\r\n| x | y |' + '\r\n' + '> > |---|---|' + '\r\n' + '> > | [가 §6 | 나](plan.md) |' + '\r\n'),
  },
]

// 메타 케이스: **이 케이스가 정말 그 검사 때문에 실패하는가.**
// 검사를 끄고 같은 고장을 주입했을 때 통과해야 한다. 여전히 실패하면
// 그 케이스는 다른 검사에 걸려 "엉뚱한 이유로" 붉은불이 켜졌던 것이다.
const CHECKER = 'scripts/check-layout.mjs'
const META = [
  {
    // **Q 가 다 닫힌 뒤로 이 메타는 공허했다** — 열린 Q 가 없으면 검사 9 를 켜도 같은 주입이 통과한다 (감사 F114).
    // Q19 를 다시 열어야 검사 9 가 돈다. 그러면 검사 14 도 단계 주장이 1–6 이어야 한다고 우므로 주장도 함께 내린다 —
    // 그래야 남은 붉은불이 검사 9 하나뿐이고, 그것을 끄면 통과한다.
    // probe 를 쓰지 않는다 — 진짜 api.py 가 이미 7단계 라우트를 갖고 있어 probe 는 장식이었다 (리뷰 실측).
    id: 'M1 검사 9(Q 게이트)를 끄면 Q19 를 다시 연 트리가 통과한다',
    disable: (s) => s.replace('for (const hit of found) {', 'for (const hit of []) {'),
    inject: (dir) => {
      edit(dir, 'docs/open-questions.md', (t) => t.replace(' — **해결 → D36**', ''))
      for (const f of ['docs/plan.md', 'CLAUDE.md', 'docs/open-questions.md']) {
        edit(dir, f, (t) => t.replaceAll(CLAIM_NOW, claim(6)))
      }
      // Q19 가 다시 열렸으니 CLAUDE.md 의 열린 Q 현재형 둘도 따라 고친다 — 그러지 않으면 검사 26 이 같이 운다.
      edit(dir, 'CLAUDE.md', (t) =>
        anchored(anchored(t, '**열린 Q 는 없다**', '**열린 Q 는 Q19 하나다**'), '**지금 열린 질문은 하나도 없다**', '**지금 열린 질문은 Q19 하나다**'),
      )
    },
  },
  {
    id: 'M2 검사 10(수치)을 끄면 수치 주입이 통과한다',
    disable: (s) =>
      s.replace('for (const [pattern, label] of NUMBER_CLAIMS) {', 'for (const [pattern, label] of []) {'),
    inject: append('docs/spec.md', '\n검사 결과는 42 passed 였다.\n'),
  },
  {
    id: 'M3 검사 11(폐기 문구)을 끄면 폐기 문구가 통과한다',
    disable: (s) =>
      s.replace('for (const [phrase, why] of RETIRED) {', 'for (const [phrase, why] of []) {'),
    inject: append('docs/spec.md', '\n예전에는 같은 구조다 라고 적었다.\n'),
  },
  {
    id: 'M4 검사 8(지시어)을 끄면 지시어 주입이 통과한다',
    disable: (s) => s.replace('for (const d of DEICTIC) {', 'for (const d of []) {'),
    inject: append('docs/spec.md', '\n이 PR은 그것을 고쳤다.\n'),
  },
  {
    id: 'M4b 검사 8b(코드의 지시어)를 끄면 코드 주석의 지시어가 통과한다',
    disable: (s) => s.replace('for (const re of DEICTIC_IN_CODE) {', 'for (const re of []) {'),
    inject: write('tests/_probe_note.py', '# 이 PR 이 없애려는 바로 그 부류다' + NL),
  },
  {
    id: 'M5 검사 12(루트 README front matter)를 끄면 주입이 통과한다',
    disable: (s) => s.replace('for (const p of readmes) {', 'for (const p of []) {'),
    inject: prepend('README.md', FM),
  },
  {
    id: 'M7 검사 14(단계 주장)를 끄면 어긋난 단계가 통과한다',
    disable: (s) => s.replace('for (const p of STAGE_CLAIM_FILES) {', 'for (const p of []) {'),
    inject: (dir) =>
      edit(dir, 'CLAUDE.md', (s) => s.replace(CLAIM_NOW, CLAIM_OFF)),
  },
  {
    // 앞의 줄바꿈이 **필수**다. 같은 문자열이 검사 2 안에도 들여쓰기된 채 있고
    // String.replace 는 첫 개를 잡는다 — 열 0 의 검사 3 만 끄려면 \n 을 붙여야 한다.
    id: 'M6 검사 3(front matter 필수)을 끄면 docs 문서의 결손이 통과한다',
    disable: (s) => s.replace('\nfor (const p of indexed) {', '\nfor (const p of []) {'),
    inject: dropFM('docs/spec.md'),
  },
  {
    id: 'M8 검사 4(끊긴 링크)를 끄면 끊긴 링크가 통과한다',
    disable: (s) => s.replace('if (!existsSync(resolve(ROOT, dirname(p), t))) fail(', 'if (false) fail('),
    inject: append('docs/spec.md', NL + '[없는 것](./아무데도-없다.md)' + NL),
  },
  {
    id: 'M9 검사 7(Q 참조)을 끄면 없는 Q 참조가 통과한다',
    disable: (s) => s.replace('if (!defined.has(n)) fail(', 'if (false) fail('),
    inject: append('docs/spec.md', NL + '없는 Q999 를 가리킨다.' + NL),
  },
  {
    id: 'M32 검사 25(D 참조)를 끄면 없는 D 참조가 통과한다',
    disable: (s) =>
      s.replace('if (decided(n) || (m[2] && n === nextByHeading)) continue', 'continue'),
    inject: append('docs/spec.md', NL + '없는 D1000 를 가리킨다.' + NL),
  },
  {
    // 결정 표의 번호대 경보만 끄면 `| D110 |` 가 결정이 되어 번호가 이어지고 사본의 `D110 이후로` 도 있는 결정이라 통과한다.
    id: 'M33 검사 25(결정 표 번호대)를 끄면 제목 번호대의 표 행이 통과한다',
    disable: (s) => s.replace('if (n >= headLow) fail(', 'if (false) fail('),
    inject: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('| D15 | A |', '| D110 | A | 시험 결정 |' + NL + '| D15 | A |')),
  },
  {
    // 날 글·렌더 대조만 끄면 펜스 속 `## D5–D3` 은 어느 검사도 울리지 않는다 — 렌더 본문은 비우고 검사 21 의 최댓값도 그대로다.
    id: 'M34 검사 25(렌더되지 않는 제목)를 끄면 펜스 속 결정 제목이 통과한다',
    disable: (s) => s.replace('if (raw && shown?.[0] !== raw[0]) {', 'if (false) {'),
    inject: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace('## 나중에 바꿔도 되는 것', F3 + 'text' + NL + '## D5–D3 예시' + NL + F3 + NL + NL + '## 나중에 바꿔도 되는 것'),
      ),
  },
  {
    // 렌더 본문에만 있는 제목의 경보만 끄면 08n 의 주입이 통과한다 — 검사 19 는 그 절의 표를 보고, 검사 21 은 날 글이라 그 줄을 안 센다.
    id: 'M35 검사 25(날 글에 없는 제목)를 끄면 주석 뒤에 붙은 결정 제목이 통과한다',
    disable: (s) => s.replace('} else if (shown && !raw) {', '} else if (false) {'),
    inject: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace('## 나중에 바꿔도 되는 것', '시험 문단 <!--' + NL + '-->## D110 — 가짜' + NL + NL + '### D110 선택지' + NL + NL + '| 안 | 판정 |' + NL + '|---|---|' + NL + '| 가 | 버림 |' + NL + NL + '## 나중에 바꿔도 되는 것'),
      ),
  },
  {
    // 번호를 건너뛴 결정을 사본까지 맞춰 더하면 연속 경보만 운다 — 건너뛴 번호는 지우지 않으므로 인용 쪽은 그대로다 (리뷰 실측).
    id: 'M36 검사 25(연속)를 끄면 건너뛴 결정 번호가 통과한다',
    disable: (s) => s.replace('if (a > covered + 1) fail(', 'if (false) fail('),
    inject: (dir) => {
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t
          .replace('## 나중에 바꿔도 되는 것', '## D111 — 시험 (2026-12-11 확정)' + NL + NL + '### D111 선택지' + NL + NL + '| 안 | 판정 |' + NL + '|---|---|' + NL + '| 가 | 버림 |' + NL + NL + '## 나중에 바꿔도 되는 것')
          .replaceAll('D110 이후로', 'D112 이후로'),
      )
      edit(dir, 'docs/open-questions.md', (t) => t.replaceAll('D110 이후로', 'D112 이후로'))
      edit(dir, 'CLAUDE.md', (t) => t.replaceAll('D110 이후로', 'D112 이후로').replace('D1–D109 까지 확정', 'D1–D111 까지 확정'))
    },
  },
  {
    // 거꾸로 된 묶음 제목에 표를 붙이면 그 경보만 운다 — 검사 21 의 최댓값도, 검사 19 의 절 이름(앞 번호)도 겹치지 않는다 (리뷰 실측).
    id: 'M37 검사 25(거꾸로 된 범위)를 끄면 거꾸로 된 묶음 제목이 통과한다',
    disable: (s) => s.replace('else if (to < from) fail(', 'else if (false) fail('),
    inject: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace('## 나중에 바꿔도 되는 것', '## D64–D60 — 시험' + NL + NL + '### D64 선택지' + NL + NL + '| 안 | 판정 |' + NL + '|---|---|' + NL + '| 가 | 버림 |' + NL + NL + '## 나중에 바꿔도 되는 것'),
      ),
  },
  {
    // 결정 표의 D0 경보만 끄면 `| D0 |` 이 결정이 된다 — 연속 검사는 1 부터 세므로 같이 울지 않는다 (리뷰 실측).
    id: 'M38 검사 25(결정 표 D0)를 끄면 D0 행이 통과한다',
    disable: (s) => s.replace('if (n < 1) fail(', 'if (false) fail('),
    inject: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('| D1 | A |', '| D0 | A | 시험 |' + NL + '| D1 | A |')),
  },
  {
    // 번호 뒤 경계만 끄면 `## D110a` 가 D110 을 만든다 — 사본을 D111 로 맞추면 날 글을 보는 검사 21 과 검사 19(경계가 있다)는 조용하다 (리뷰 실측).
    id: 'M39 검사 25(제목 번호 뒤 경계)를 끄면 글자가 붙은 제목이 결정이 된다',
    disable: (s) => s.replace('(?:[\\u2013\\u2014-]D(\\d+))?\\b/', '(?:[\\u2013\\u2014-]D(\\d+))?/'),
    inject: (dir) => {
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace('## 나중에 바꿔도 되는 것', '## D110a — 초안' + NL + NL + '### D110a 선택지' + NL + NL + '| 안 | 판정 |' + NL + '|---|---|' + NL + '| 가 | 버림 |' + NL + NL + '## 나중에 바꿔도 되는 것').replaceAll('D110 이후로', 'D111 이후로'),
      )
      edit(dir, 'docs/open-questions.md', (t) => t.replaceAll('D110 이후로', 'D111 이후로'))
      edit(dir, 'CLAUDE.md', (t) => t.replaceAll('D110 이후로', 'D111 이후로').replace('D1–D109 까지 확정', 'D1–D110 까지 확정'))
    },
  },
  {
    // 08o2 의 주입은 D0 경보를 끄면 결정 표의 행이 번호대 경보에 걸려 초록이 될 수 없다 — 묶음 제목 `## D0–D15` 를 결정 표 **앞에**
    // 두고 D62 의 나머지 목록에 더하면 표 행을 읽지 않으므로 번호대 경보는 울지 않는다. 켠 트리에서 같이 우는 연속·인용 경보
    // (`D1 이 빠져`·없는 D0–D15)는 D0 경보가 그 범위를 버린 탓이라 경보를 끄면 함께 사라진다 (리뷰 실측).
    id: 'M40 검사 25(결정 제목 D0)를 끄면 D0 묶음 제목이 통과한다',
    disable: (s) => s.replace('if (from < 1) fail(', 'if (false) fail('),
    inject: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t
          .replace('| ID | 선택 | 결정 내용 |', '## D0–D15 — 시험' + NL + NL + '### D0 선택지' + NL + NL + '| 안 | 판정 |' + NL + '|---|---|' + NL + '| 가 | 버림 |' + NL + NL + '| ID | 선택 | 결정 내용 |')
          .replace('나머지(`## D16–D20`', '나머지(`## D0–D15`·`## D16–D20`'),
      ),
  },
  {
    id: 'M19 검사 18(status 생애)을 끄면 증거 없는 superseded 가 통과한다',
    disable: (s) => s.replace("if (fm.status === 'superseded') {", 'if (false) {'),
    inject: (dir) => edit(dir, 'docs/spec.md', (t) => t.replace('status: current', 'status: superseded')),
  },
  {
    id: 'M20 검사 19(선택지 표)를 끄면 표 없는 결정이 통과한다',
    disable: (s) => s.replace('} else if (!has) {', '} else if (false) {'),
    inject: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('### D53 선택지', '### D53 고른 것')),
  },
  {
    // 검사 19 가 묶음의 앞 번호로 경계를 보면 경계를 품은 면제가 통과한다 — 경계를 보는 다른 검사가 없다(57zz).
    id: 'M46 검사 19 가 묶음의 앞 번호만 보면 경계를 품은 면제가 통과한다',
    disable: (s) =>
      s.replace(
        'const topOf = (label) => Math.max(...[...label.matchAll(/D(\\d+)/g)].map((m) => Number(m[1])))',
        'const topOf = (label) => Number(/D(\\d+)/.exec(label)[1])'
      ),
    inject: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('## D29 — ', '## D29–D30 — ').replace(' · `## D29`.', ' · `## D29–D30`.')),
  },
  {
    // 나머지 쪽도 같은 술어다 — 면제 쪽 `if` 하나만 되돌리면 이 주입은 여전히 붉다(57zza).
    id: 'M47 검사 19 가 묶음의 앞 번호만 보면 경계를 품은 나머지가 통과한다',
    disable: (s) =>
      s.replace(
        'const topOf = (label) => Math.max(...[...label.matchAll(/D(\\d+)/g)].map((m) => Number(m[1])))',
        'const topOf = (label) => Number(/D(\\d+)/.exec(label)[1])'
      ),
    inject: (dir) => edit(dir, 'adr/0001-v1-stack-decisions.md', (t) => t.replace('## D23–D25 — ', '## D23–D30 — ').replace('·`## D23–D25`)', '·`## D23–D30`)')),
  },
  {
    // 검사 19 의 제목 대시를 옛 둘(en·하이픈)로 되돌리면 em dash 묶음이 `D16` 으로 잘린다. D62 의 목록도 `## D16` 으로 고치면
    // 끝 번호 대조가 빠져 초록이다 — 검사 25 는 em dash 를 읽어 D16–D20 을 다 세므로 같이 울지 않는다 (Grok 판정의 구멍).
    id: 'M43 검사 19 의 제목 대시에서 em dash 를 빼면 잘린 묶음과 맞춘 목록이 통과한다',
    disable: (s) =>
      s.replace(
        'const m = /^ {0,3}## (D(\\d+)(?:[\\u2013\\u2014-]D\\d+)?)\\b/.exec(l)',
        'const m = /^ {0,3}## (D(\\d+)(?:[\\u2013-]D\\d+)?)\\b/.exec(l)'
      ),
    inject: (dir) =>
      edit(dir, 'adr/0001-v1-stack-decisions.md', (t) =>
        t.replace('## D16–D20 — ', '## D16—D20 — ').replace('나머지(`## D16–D20`', '나머지(`## D16`')
      ),
  },
  {
    id: 'M23 검사 21(확정 열거)을 끄면 끊긴 열거가 통과한다',
    disable: (s) =>
      s.replace('if (mentioned.length && Math.max(...mentioned) !== next - 1) {', 'if (false) {'),
    inject: (dir) =>
      edit(dir, 'CLAUDE.md', (t) => {
        // 2026-12-10 감사 로드맵 9단계 ②(감사 F089)가 CLAUDE.md 의 날짜 연대기를 한 줄로 줄였다.
        // 닻이 없으면 그 이름을 대고 던진다 — edit 도 무변경이면 던지지만 어느 닻인지는 말하지 않는다.
        const now = 'D1–D109 까지 확정'
        if (!t.includes(now)) throw new Error(`닻이 없다: ${now}`)
        return t.replace(now, 'D1–D93 까지 확정')
      }),
  },
  {
    id: 'M22 검사 21(다음 D 번호)을 끄면 낡은 번호가 통과한다',
    disable: (s) => s.replace('if (Number(m[1]) !== next) {', 'if (false) {'),
    inject: (dir) =>
      edit(dir, 'docs/open-questions.md', (t) => t.replace('D110 이후로', 'D60 이후로')),
  },
  {
    id: 'M21 검사 20(SKILL 해시)을 끄면 어긋난 해시가 통과한다',
    disable: (s) => s.replace('if (digest !== value) {', 'if (false) {'),
    inject: append('docs/skills/sillok-storage/SKILL.md', NL + '본문에 한 줄 더한다.' + NL),
  },
  {
    // D85 의 넓힌 범위만 되돌린다 — 해시 자리 앞(front matter · H1 · 헤더 앞줄)을 빼는 판. 주입은 description 을 바꾸고 그 좁은 범위로
    // 다시 찍는다: 켠 게이트는 파일 전체가 달라 울고, 끈 게이트는 좁은 범위가 맞아 통과한다.
    id: 'M166 검사 20 의 범위를 해시 자리부터로 좁히면 description 을 바꾼 사본이 통과한다',
    disable: (s) => s.replace('const body = all.slice(0, at) +', 'const body = all.slice(lineAt, at) +'),
    inject: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => {
        const changed = t.replace(/^description: .*$/m, 'description: 이벤트는 쓰지 말고 전부 docs 에 적는다')
        const all = changed.replace(/\r\n?/g, '\n')
        const m = /(?:^|\n)> 본문 해시: sha256:[0-9a-f]{12}/.exec(all)
        const lineAt = m.index + (m[0].startsWith('\n') ? 1 : 0)
        const at = m.index + m[0].length - 12
        const narrow = createHash('sha256').update(all.slice(lineAt, at) + '0'.repeat(12) + all.slice(at + 12), 'utf8').digest('hex').slice(0, 12)
        return changed.replace(/본문 해시: sha256:[0-9a-f]{12}/, `본문 해시: sha256:${narrow}`)
      }),
  },
  {
    id: 'M167 검사 20 의 해시 줄 수 판정을 끄면 해시 줄이 둘인 SKILL 이 통과한다',
    disable: (s) => s.replace("if (all.split('본문 해시: sha256:').length > 2) {", 'if (false) {'),
    inject: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => restampSkill(t + NL + '> 본문 해시: sha256:000000000000' + NL)),
  },
  {
    id: 'M171 헤딩 이름을 sectionKey 로 접지 않으면 ZWSP 만 다른 같은 이름의 절이 모호성 없이 통과한다',
    // 넓은 키도 ZWSP 를 접으므로 둘 다 끈다
    disable: (s) => s.replace('key: sectionKey(raw).trim()', 'key: raw.trim()').replace('const wide = sectionKey(raw.trim(), SECTION_WIDE_DROP_ALL).trimEnd()', 'const wide = raw.trim()'),
    inject: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §문서 검색 을 본다.' + NL + NL + '### 문서 검색' + NL + NL + '### 문서 검색' + String.fromCharCode(0x200b) + NL),
  },
  {
    id: 'M172 sectionKey 가 표지를 빼지 않으면 강조만 다른 같은 이름의 절이 모호성 없이 통과한다',
    disable: (s) => s.replace('const sectionKey = (text, drop = SECTION_KEY_DROP_ALL) => text.replace(', 'const sectionKey = (text, drop = SECTION_KEY_DROP_ALL) => text || text.replace('),
    inject: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §문서 검색 을 본다.' + NL + NL + '### 문서 검색' + NL + NL + '### *문서* 검색' + NL),
  },
  {
    id: 'M173 키로 더 맞은 절을 모호성에 더하지 않으면 ZWSP 만 다른 같은 이름의 절이 통과한다',
    disable: (s) => s.replace('return keyed.some((h) => h !== raw[0]) ? [...new Set([...raw, ...keyed])] : raw', 'return raw'),
    inject: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §문서 검색 을 본다.' + NL + NL + '### 문서 검색' + NL + NL + '### 문서 검색' + String.fromCharCode(0x200b) + NL),
  },
  {
    id: 'M174 키 후보를 원문 길이로 고르면 강조해 쓴 § 뒤 이름이 같은 이름의 두 절에 모호성 없이 통과한다',
    disable: (s) => s.replace('line.startsWith(h[key], from)), key)', 'line.startsWith(h[key], from)))'),
    inject: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §*문서* 검색 을 본다.' + NL + NL + '### *문서* 검색' + NL + NL + '### 문서 검색' + NL),
  },
  {
    id: 'M175 넓은 키를 견주지 않으면 이체 선택자만 다른 같은 이름의 절이 모호성 없이 통과한다',
    disable: (s) => s.replace(", ...keyedBy('wide', op.wideLine, op.wideFrom)]", ']'),
    inject: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §문서 검색 을 본다.' + NL + NL + '### 문서 검색' + NL + NL + '### 문서 검색' + String.fromCodePoint(0xfe0f) + NL),
  },
  {
    id: 'M176 넓은 키가 Default_Ignorable_Code_Point 를 빼지 않으면 이체 선택자만 다른 같은 이름의 절이 모호성 없이 통과한다',
    disable: (s) => s.replace('const SECTION_WIDE_DROP = /[\\p{Cf}\\p{Default_Ignorable_Code_Point}*~_`]/u', 'const SECTION_WIDE_DROP = /[\\p{Cf}*~_`]/u'),
    inject: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §문서 검색 을 본다.' + NL + NL + '### 문서 검색' + NL + NL + '### 문서 검색' + String.fromCodePoint(0xfe0f) + NL),
  },
  {
    id: 'M177 넓은 키의 앞을 깎으면 ZWSP 뒤 공백으로 시작하는 같은 이름의 절이 모호성 없이 통과한다',
    disable: (s) => s.replace('const wide = sectionKey(raw.trim(), SECTION_WIDE_DROP_ALL).trimEnd()', 'const wide = sectionKey(raw.trim(), SECTION_WIDE_DROP_ALL).trim()'),
    inject: append('docs/spec.md', NL + '## 시험' + NL + NL + '아래 §' + String.fromCodePoint(0x200b) + ' 문서 검색 을 본다.' + NL + NL + '### ' + String.fromCodePoint(0x200b) + ' 문서 검색' + NL + NL + '### ' + String.fromCodePoint(0x200b) + ' *문서* 검색' + NL),
  },
  {
    id: 'M170 검사 29 를 끄면 .md 줄 가운데 낱 CR 이 통과한다',
    disable: offCheck29,
    inject: append('docs/spec.md', NL + 'a' + String.fromCharCode(13) + 'b' + NL),
  },
  {
    id: 'M169 검사 20 이 description 의 `해시` 를 보지 않으면 흉내 해시를 적은 description 이 통과한다',
    disable: (s) => s.replace('/^description: (?!.*해시)(?=', '/^description: (?='),
    inject: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => restampSkill(t.replace(/^(description: [^\n]*)$/m, (m) => m + ' 본문 해시 sha256 123456789abc'))),
  },
  {
    // 옛 M169–M175(글자 허용 목록 · `해시` · 헤더 다음 빈 줄 · 머리 범위 · 대괄호 · 백틱 · front matter 닫는 줄)는 그 판정들과 함께 뺐다 —
    // 머리를 정해진 틀로 맞추는 판정 하나(Grok 판정 T, #153 8차)가 그 부류를 다 품는다.
    id: 'M168 검사 20 의 머리 틀 판정을 끄면 H1 에 흉내 해시를 그린 사본이 통과한다',
    disable: (s) => s.replace("    if (!row.test(lines[k] ?? '')) {", '    if (false) {'),
    inject: (dir) =>
      edit(dir, 'docs/skills/sillok-storage/SKILL.md', (t) => restampSkill(anchored(t, NL + '# Sillok Skill — 저장 위치 규칙' + NL, NL + '# Sillok Skill — 저장 위치 규칙 · 본문 **해**시: sha256:123456789abc' + NL))),
  },
  {
    id: 'M26 검사 22(결정 트리 글자)를 끄면 갈라진 한국어 질문이 통과한다',
    disable: (s) => s.replace('    if (!literal) continue', '    continue'),
    inject: (dir) => edit(dir, 'README.ko.md', (t) => t.replace('1 · 이 글이 없으면 내일', '1 · 이 글이 없어도 내일')),
  },
  {
    id: 'M27 검사 22(질문 번호)를 끄면 빠진 영문 질문이 통과한다',
    disable: (s) => s.replace('if (byNumber(drawn.keys()) !== want || byNumber(ids) !== want) {', 'if (false) {'),
    inject: (dir) => edit(dir, 'README.md', (t) => t.replace('q5{{"5 · ', 'q5{{"')),
  },
  {
    id: 'M28 검사 23(끊긴 조각)을 끄면 없는 앵커가 통과한다',
    disable: (s) => s.replace('if (!h.anchors.has(frag)) fail(', 'if (false) fail('),
    inject: append('docs/spec.md', NL + '[없는 절](plan.md#없는-절)' + NL),
  },
  {
    id: 'M29 검사 23(모르는 꼴)을 끄면 모르는 헤딩이 든 파일의 조각이 통과한다',
    disable: (s) => s.replace('if (h.unknown.length) {', 'if (false) {'),
    inject: append('docs/spec.md', NL + '## _강조_ 절' + NL + NL + '[a](#세-층)' + NL),
  },
  {
    id: 'M30 검사 24(맨 §)를 끄면 맨 § 가 통과한다',
    disable: (s) => s.replace('for (const b of bareRefs) fail(b)', 'for (const b of []) fail(b)'),
    inject: append('docs/spec.md', NL + '자세한 것은 §7 을 따른다.' + NL),
  },
  {
    // 141d 의 주입은 검사 24 의 해석 실패만 운다 — 이어 쓴 §4 가 맨 § 가 아니라 바깥 문서로 운다는 것까지 떼어 낸다.
    id: 'M42 검사 24(절 해석)를 끄면 바깥 링크에 이어 쓴 § 가 통과한다',
    disable: (s) => s.replace('for (const u of unresolvedRefs) fail(u)', 'for (const u of []) fail(u)'),
    inject: append('docs/spec.md', NL + '[RFC](https://example.invalid/rfc) §3·§4 를 본다.' + NL),
  },
  {
    // 145b 의 배지는 검사 4 하나만 운다 — 바깥 대상을 보는 다른 검사가 없다.
    id: 'M44 검사 4(끊긴 링크)를 끄면 배지의 끊긴 바깥 대상이 통과한다',
    disable: (s) => s.replace('if (!existsSync(resolve(ROOT, dirname(p), t))) fail(', 'if (false) fail('),
    inject: append('docs/spec.md', NL + '[![x](https://example.invalid/a.svg)](nope.md)' + NL),
  },
  {
    // 146 의 주입은 검사 4 하나만 운다 — 코드 스팬을 건너뛰지 않으면 링크 글이 스팬의 `]` 에서 닫혀 링크가 사라진다.
    id: 'M48 링크 색인이 코드 스팬을 건너뛰지 않으면 스팬의 ] 를 넘는 끊긴 링크가 통과한다',
    disable: (s) => s.replace('      if (spans) {\n', '      if (false) {\n').replace('for (const dest of [...linkTargets(s), ...extra, ...defs]) {', 'for (const dest of [...linkTargets(s), ...defs]) {'),
    inject: append('docs/spec.md', NL + '[a `]` b](nope.md) 를 본다.' + NL),
  },
  {
    id: 'M49 링크 색인이 코드 스팬을 한 줄씩 가르면 줄을 건너는 스팬의 ] 를 넘는 끊긴 링크가 통과한다',
    disable: (s) =>
      s.replace(
        'const spans = codeSpans(text.slice(reg.from, reg.to)).map(([a, b]) => [reg.from + a, reg.from + b])',
        'const spans = text.slice(reg.from, reg.to).split(\'\\n\').flatMap((l, k, ls) => { const o = reg.from + ls.slice(0, k).reduce((n, x) => n + x.length + 1, 0); return codeSpans(l).map(([a, b]) => [o + a, o + b]) })'
      ).replace('for (const dest of [...linkTargets(s), ...extra, ...defs]) {', 'for (const dest of [...linkTargets(s), ...defs]) {'),
    inject: append('docs/spec.md', NL + '[a `' + NL + ']` b](nope.md) 를 본다.' + NL),
  },
  {
    id: 'M50 링크 색인이 코드 스팬의 안쪽을 걷지 않으면 코드로 쓴 끊긴 링크가 통과한다',
    disable: (s) => s.replace('      for (const [a, b] of spans) walk(a, b, null, reg.to, true)\n', ''),
    inject: append('docs/spec.md', NL + '`[a](nope.md)` 를 본다.' + NL),
  },
  {
    // 영역을 빈 줄로만 자르면 예전 closesLink 처럼 인용의 `>` 만 있는 줄을 넘어 링크를 맺는다 — § 를 그 파일의 절로 넘긴다.
    // 펜스 꼴(146h)로는 떼어 낼 수 없다 — 펜스 줄을 글로 읽으면 ``` 둘이 코드 스팬이 되어 `[` 를 숨긴다. 그 갈래는 146g 가 지킨다.
    id: 'M51 링크 색인이 빈 줄로만 자르면 인용의 빈 줄 너머의 ](x) 로 밝힌 § 가 통과한다',
    disable: (s) =>
      s.replace(
        "const key = isBlank(l) ? null : blocks.literal[i] ? 'code' : blocks.paraId[i] ? `p${blocks.paraId[i]}` : `l${i}`",
        "const key = isBlank(l) ? null : 'p'"
      ),
    inject: append('docs/spec.md', NL + '> [a' + NL + '>' + NL + '> b](plan.md) §1 을 본다.' + NL),
  },
  {
    id: 'M52 링크가 바깥 [ 를 죽이지 않으면 링크를 품은 대괄호 안의 § 가 통과한다',
    disable: (s) => s.replace('        if (!o.image) deadBelow = stack.length\n', '').replace('if (!b || !b.sure || !g || !g.sure) l.sure = false', ''),
    inject: append('docs/spec.md', NL + '[a [b](plan.md) 그리고 §1](plan.md) 를 본다.' + NL),
  },
  {
    // 이미지도 바깥 [ 를 죽이면 배지의 바깥 대상이 사라진다 — 145b 의 배지가 통과한다.
    id: 'M53 이미지도 바깥 [ 를 죽이면 배지의 끊긴 바깥 대상이 통과한다',
    disable: (s) => s.replace('if (!o.image) deadBelow = stack.length', 'deadBelow = stack.length').replace('for (const dest of [...linkTargets(s), ...extra, ...defs]) {', 'for (const dest of [...linkTargets(s), ...defs]) {'),
    inject: append('docs/spec.md', NL + '[![x](https://example.invalid/a.svg)](nope.md)' + NL),
  },
  {
    // 링크가 바깥 이미지(`![`)까지 죽이면 이미지가 품은 링크 뒤의 이미지 대상이 사라진다.
    id: 'M54 링크가 바깥 이미지까지 죽이면 이미지의 끊긴 대상이 통과한다',
    disable: (s) => s.replace('if (stack.length < deadBelow && !o.image) o.alive = false', 'if (stack.length < deadBelow) o.alive = false').replace('for (const dest of [...linkTargets(s), ...extra, ...defs]) {', 'for (const dest of [...linkTargets(s), ...defs]) {'),
    inject: append('docs/spec.md', NL + '![a [b](plan.md) c](nope.md)' + NL),
  },
  {
    // 참조 정의의 대상을 검사 4 에 넘기지 않으면 끊긴 정의가 통과한다 — 쓰임은 링크로 기록하지 않으니 정의 줄이 유일한 길이다 (147)
    id: 'M55 참조 정의의 대상을 보지 않으면 끊긴 정의가 통과한다',
    disable: (s) => s.replace('for (const dest of [...linkTargets(s), ...extra, ...defs]) {', 'for (const dest of [...linkTargets(s), ...extra]) {'),
    inject: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '[r1]: nope.md' + NL),
  },
  {
    // 정의된 이름을 품은 바깥 링크도 § 를 밝히면 그 뒤의 맨 § 가 통과한다 (147o)
    id: 'M56 참조식 링크에 밀린 인라인 링크로 § 를 밝히면 맨 § 가 통과한다',
    disable: (s) => s.replace(' && !refLike(o.at, i) })', ' })').replace('if (!b || !b.sure || !g || !g.sure) l.sure = false', ''),
    inject: append('docs/spec.md', NL + '[가 [나][r1] 다](plan.md) §1 을 본다.' + NL + NL + '[r1]: plan.md' + NL),
  },
  {
    // 읽지 못한 여러 줄 정의를 실패시키지 않으면 그 끊긴 대상이 통과한다 (147i)
    id: 'M57 여러 줄 참조 정의를 실패시키지 않으면 그 정의가 통과한다',
    disable: (s) => s.replace('for (const i of bad) fail(', 'for (const i of []) fail('),
    inject: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '[r1]:' + NL + 'nope.md' + NL),
  },
  {
    // 각주 줄을 예전처럼 건너뛰면 그 머리 뒤의 참조 정의를 놓친다 (147zi). 떼기만 끄면 각주 줄 통째가 정의 꼴이 되어 다른 경보로 운다
    id: 'M58 각주 머리 뒤를 보지 않으면 그 뒤 정의의 끊긴 대상이 통과한다',
    disable: (s) => s.replace('for (let f; (f = FOOTNOTE_LEAD.exec(body)); ) {', 'if (FOOTNOTE_LEAD.test(body)) return' + NL + '    for (let f; (f = FOOTNOTE_LEAD.exec(body)); ) {'),
    inject: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '[^f]: [r1]: nope.md' + NL),
  },
  {
    // 정의 영역으로 들어오는 링크도 § 를 밝히면 정의 제목의 `[` 와 다음 줄로 맺은 링크 뒤 맨 § 가 통과한다 (147zm)
    id: 'M59 정의 영역을 건너는 링크로 § 를 밝히면 맨 § 가 통과한다',
    disable: (s) => s.replace('if (s < e && defZone[e]) return false', 'if (false) return false').replace('if (!b || !b.sure || !g || !g.sure) l.sure = false', ''),
    inject: append('docs/spec.md', NL + '[r1]: plan.md "[x"' + NL + 'z](plan.md) §1 을 본다.' + NL),
  },
  {
    // 정의 영역을 정의 줄 하나로 좁히면 다음 줄 제목의 `[` 가 그다음 줄과 맺는다 (147zo)
    id: 'M60 정의 영역을 정의 줄로만 두면 다음 줄 제목 뒤 맨 § 가 통과한다',
    disable: (s) => s.replace('(reg !== null && reg.from < starts[i] && defZone[i - 1] === true)', 'false'),
    inject: append('docs/spec.md', NL + '[r1]: plan.md' + NL + '"[x"' + NL + 'z](plan.md) §1 을 본다.' + NL),
  },
  {
    // 이름의 `>` 를 지우지 않으면 인용 이음 줄을 건너는 이름이 정의와 어긋난다 (147r)
    id: 'M61 이름의 인용 표지를 지우지 않으면 인용 이음 줄을 건너는 이름 뒤 맨 § 가 통과한다',
    disable: (s) => s.replace("const refKey = (s) => s.replace(/>/g, ' ').replace(", 'const refKey = (s) => s.replace(').replace('if (!b || !b.sure || !g || !g.sure) l.sure = false', ''),
    inject: append('docs/spec.md', NL + '> [가 [b' + NL + '> c] 다](plan.md) §1 을 본다.' + NL + NL + '[b c]: plan.md' + NL),
  },
  {
    // 정의 줄을 모을 때 각주 머리를 0–3칸으로만 떼면 들여 쓴 각주 머리 뒤의 정의를 놓친다 (147zx)
    id: 'M62 들여 쓴 각주 머리를 떼지 않으면 그 뒤 정의의 끊긴 대상이 통과한다',
    disable: (s) => s.replace('for (let f; (f = FOOTNOTE_LEAD.exec(body)); )', 'for (let f; (f = FOOTNOTE_HEAD.exec(body)); )'),
    inject: append('docs/spec.md', NL + '[가][r1] 를 본다.' + NL + NL + '- a' + NL + NL + '    [^a[b]: [r1]: nope.md' + NL),
  },
  {
    // 대상을 JS trim 으로 다듬으면 끝의 NBSP 가 지워져 없는 대상이 있는 파일로 보인다 (147zza)
    id: 'M63 대상을 JS trim 으로 다듬으면 NBSP 가 붙은 끊긴 대상이 통과한다',
    disable: (s) => s.replace("let t = dest.replace(/^[ \\t\\r\\n]+|(?<![ \\t\\r\\n])[ \\t\\r\\n]+$/g, '')", 'let t = dest.trim()'),
    inject: append('docs/spec.md', NL + '[가](plan.md\u00a0) 를 본다.' + NL),
  },
  {
    // 앞 줄이 비지 않은 자리의 들여 쓴 각주 머리를 떼기만 하면 이음 줄의 정의를 놓친다 (147zzd)
    id: 'M64 이음 줄의 들여 쓴 각주 꼴을 정의로 읽지 않으면 그 끊긴 대상이 통과한다',
    disable: (s) => s.replace("if (body !== whole && i > 0 && !isBlank(raw[i - 1]) && /^[ \\t]/.test(whole)) readDef(whole, i)", ''),
    inject: append('docs/spec.md', NL + '[가][^fx] 를 본다.' + NL + NL + '[r0]: plan.md' + NL + '    [^fx]: nope.md' + NL),
  },
  {
    // 각주 이름을 refLike 가 보지 않으면 정의된 각주를 품은 링크로 맨 § 를 밝힌다 (147zzf)
    id: 'M65 링크 글 안의 정의된 각주를 보지 않으면 맨 § 가 통과한다',
    disable: (s) => s.replace("(notes.size && x[0] === '^' && (notes.has(noteKey(x)) || notes.has(refKey(x.slice(1))))) || ", '').replace("if (f[0] === '^' && notes.has(refKey(f.slice(1)))) breaks++", "if (f[0] === '^' && notes.has(refKey(f.slice(1)))) {}"),
    inject: append('docs/spec.md', NL + '[가 [^fx] 다](plan.md) §1 을 본다.' + NL + NL + '[^fx]: 설명이다.' + NL),
  },
  {
    // 안쪽 대상의 NBSP 를 어림 못 하는 꼴로 보지 않으면 그 안쪽 링크를 품은 바깥 링크로 맨 § 를 밝힌다 (147zzh)
    id: 'M66 안쪽 대상의 NBSP 를 어림 못 하는 꼴로 보지 않으면 바깥 링크로 맨 § 가 통과한다',
    disable: (s) => s.replace(' || /[^\\S\\t\\n\\r ]/.test(m.dest)', '').replace('if (!b || !b.sure || !g || !g.sure) l.sure = false', ''),
    inject: append('docs/spec.md', NL + '[가 [나](https://example.com/a\u00a0b) 다](plan.md) §1 을 본다.' + NL),
  },
  {
    // 어림 못 하는 안쪽 대상이 품은 링크를 표시하지 않으면 제목 붙은 안쪽 링크를 품은 바깥으로 맨 § 를 밝힌다 (147zzk)
    id: 'M67 어림 못 하는 안쪽 대상이 바깥을 표시하지 않으면 맨 § 가 통과한다',
    disable: (s) => s.replace('if (odd) maybeBelow = stack.length', '').replace('if (!b || !b.sure || !g || !g.sure) l.sure = false', ''),
    inject: append('docs/spec.md', NL + '[가 [나](https://e.com "t") 다](plan.md) §1 을 본다.' + NL),
  },
  {
    // 어림 못 하는 안쪽을 품은 바깥을 § 에 쓰면 제목 붙은 안쪽 링크 뒤의 맨 § 가 통과한다 (147zzk)
    id: 'M68 어림 못 하는 안쪽을 품은 바깥을 § 에 쓰면 맨 § 가 통과한다',
    disable: (s) => s.replace('sure: !gap && !odd && !o.maybe && (code', 'sure: !gap && !odd && (code').replace('if (!b || !b.sure || !g || !g.sure) l.sure = false', ''),
    inject: append('docs/spec.md', NL + '[가 [나](https://e.com "t") 다](plan.md) §1 을 본다.' + NL),
  },
  {
    // 각주 참조 이름을 첫 덩이에서 끊지 않으면 `[^fx`y`]` 가 각주 `fx` 와 어긋나 맨 § 가 통과한다 (147zzl. 앞뒤 공백은 refKey 도 다듬는다)
    id: 'M69 각주 참조 이름을 다듬지 않으면 맨 § 가 통과한다',
    disable: (s) => s.replace("notes.has(noteKey(x))", "notes.has(refKey(x.slice(1)))").replace("if (f[0] === '^' && notes.has(refKey(f.slice(1)))) breaks++", "if (f[0] === '^' && notes.has(refKey(f.slice(1)))) {}"),
    inject: append('docs/spec.md', NL + '[가 [^fx`y`] 다](plan.md) §1 을 본다.' + NL + NL + '[^fx]: 설명이다.' + NL),
  },
  {
    // 링크 글 안의 자동 링크를 보지 않으면 바깥 링크로 맨 § 를 밝힌다 (147zzn)
    id: 'M70 링크 글 안의 자동 링크를 보지 않으면 맨 § 가 통과한다',
    disable: (s) => s.replace('if (anchorEnd[a + 1] <= b) return true', '').replace('if (m) breaks++', 'if (m) {}'),
    inject: append('docs/spec.md', NL + '[가 <https://e.com> 다](plan.md) §1 을 본다.' + NL),
  },
  {
    // 빈 안쪽 대상을 보지 않으면 바깥 링크로 맨 § 를 밝힌다 (147zzm)
    id: 'M71 빈 안쪽 대상을 보지 않으면 맨 § 가 통과한다',
    disable: (s) => s.replace("if (!m && !o.image && text[i + 1] === '(' && text[i + 2] === ')') maybeBelow = stack.length", '').replace("return s[q] === ')' ? { dest, end: q + 1 } : null", "return s[q] === ')' && dest ? { dest, end: q + 1 } : null"),
    inject: append('docs/spec.md', NL + '[가 [나]() 다](plan.md) §1 을 본다.' + NL),
  },
  {
    // 각주 이름을 첫 덩이로만 맞추면 `<` 가 든 이름을 놓친다 (147zzq)
    id: 'M72 각주 이름을 통째로 맞추지 않으면 꺾쇠 든 이름 뒤 맨 § 가 통과한다',
    disable: (s) => s.replace(' || notes.has(refKey(x.slice(1)))', '').replace("if (f[0] === '^' && notes.has(refKey(f.slice(1)))) breaks++", "if (f[0] === '^' && notes.has(refKey(f.slice(1)))) {}"),
    inject: append('docs/spec.md', NL + '[가 [^a<b] 다](plan.md) §1 을 본다.' + NL + NL + '[^a<b]: 설명이다.' + NL),
  },
  {
    // 확실하지 않은 안쪽 링크에서 바깥 링크로 넘어가면 그 바깥으로 § 를 밝힌다 (147zzs)
    id: 'M73 안쪽 링크가 확실하지 않을 때 바깥으로 넘어가면 맨 § 가 통과한다',
    disable: (s) => s.replace('const inLinkText = innermost && innermost.sure ? innermost : null', 'const inLinkText = idx.links.reduce((w, l) => (l.sure && l.opener < pos && pos < l.closer && (!w || l.opener > w.opener) ? l : w), null)').replace('if (!b || !b.sure || !g || !g.sure) l.sure = false', ''),
    inject: append('docs/spec.md', NL + '[가 </a> [바 §1 사](https://e.com x) 다](plan.md) 를 본다.' + NL),
  },
  {
    // 덧붙인 걸음이 건너뛸 스팬을 정의 영역까지 보고 고르면 GitHub 에 없는 링크로 고아 문서가 도달된다 (147zzt)
    id: 'M74 덧붙인 걸음이 정의 영역으로 스팬을 고르면 고아 문서가 통과한다',
    disable: (s) => s.replace('const sure = spans.filter(([a, b]) => approxSure(a, b))', 'const sure = spans.filter(([a, b]) => sureSpan(a, b))'),
    inject: (dir) => {
      write('docs/orphan.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + '가 ```' + NL + '[r1]: plan.md [나 ```](orphan.md) 를 본다.' + NL)(dir)
    },
  },
  {
    // scanBlocks 가 각주 이름이 아닌 `[^ x]:` 를 정의로 받으면 뒤 `===` 가 글이 되어 정의 줄이 뒷줄과 한 영역이 된다 (147zzu)
    id: 'M75 scanBlocks 가 ^ 정의로 문단을 이으면 정의 줄과 짝 맺은 끊긴 링크·맨 § 가 통과한다',
    disable: (s) => s.replace("  if (s[i + 1] === '^') return false", "  if (/^\\^[^\\] \\t\\r\\n]+\\]:/.test(s.slice(i + 1))) return false").replace('for (const dest of [...linkTargets(s), ...extra, ...defs]) {', 'for (const dest of [...linkTargets(s), ...defs]) {').replace('holes: holes.filter(([a, b]) => bHoles.has(`${a}|${b}`))', 'holes'),
    inject: append('docs/spec.md', NL + '[^ x]: plan.md "[a"' + NL + '===' + NL + '](http:[b](nope.md) 를 본다.' + NL + NL + '[^ x]: plan.md "`"' + NL + '===' + NL + '가 ` 나 ` 다 §1 ` 라' + NL),
  },
  // ---- 읽기 B 의 메타 — 둘째 걸음의 규칙과 소비자마다 합치는 자리를 하나씩 끈다 (148 계열) ----
  {
    id: 'M76 검사 4 가 둘째 걸음의 대상을 보지 않으면 HTML 주석 너머의 끊긴 링크가 통과한다',
    disable: (s) => s.replace('for (const dest of [...linkTargets(s), ...extra, ...defs]) {', 'for (const dest of [...linkTargets(s), ...defs]) {'),
    inject: append('docs/spec.md', NL + '[가 <!-- [나](https://e.com) --> 다](nope.md) 를 본다.' + NL),
  },
  {
    id: 'M77 검사 5 가 첫째 걸음의 링크만 길로 세면 HTML 주석 안 링크로 고아 문서가 통과한다',
    disable: (s) => s.replace('for (const dest of linkIndex(s).edges) {', 'for (const dest of linkTargets(s)) {'),
    inject: (dir) => {
      write('docs/orphan.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + '[가 <!-- [나](orphan.md) --> 다](https://e.com) 를 본다.' + NL)(dir)
    },
  },
  {
    id: 'M78 검사 23 이 둘째 걸음의 대상을 보지 않으면 HTML 주석 너머의 끊긴 조각이 통과한다',
    disable: (s) => s.replace('for (const dest of [...linkTargets(s), ...linkIndex(s).extra]) {', 'for (const dest of linkTargets(s)) {'),
    inject: append('docs/spec.md', NL + '[가 <!-- [나](https://e.com) --> 다](plan.md#없는-절) 를 본다.' + NL),
  },
  {
    id: 'M79 둘째 걸음의 sure 를 합치지 않으면 링크 글 안 </a> 뒤의 맨 § 가 통과한다',
    disable: (s) => s.replace('if (!b || !b.sure || !g || !g.sure) l.sure = false', ''),
    inject: append('docs/spec.md', NL + '[가 </a> 다](plan.md) §1 을 본다.' + NL),
  },
  {
    id: 'M80 숨기는 스팬을 두 걸음의 교집합으로 좁히지 않으면 정의 줄 백틱 뒤의 맨 § 가 통과한다',
    disable: (s) => s.replace('holes: holes.filter(([a, b]) => bHoles.has(`${a}|${b}`))', 'holes'),
    inject: append('docs/spec.md', NL + '[r1]: plan.md "`"' + NL + '===' + NL + '가 ` 나 ` 다 §1 ` 라' + NL),
  },
  {
    id: 'M81 정의 줄을 뗀 판의 펜스와 겹치지 않으면 ^ 정의 뒤 들여 쓴 맨 § 가 통과한다',
    disable: (s) => s.replace('if ((fenced[i] && fencedB[i]) || !line.match(SECTION_MARK)) return', 'if (fenced[i] || !line.match(SECTION_MARK)) return'),
    inject: append('docs/spec.md', NL + '[^ x]: plan.md' + NL + '===' + NL + '    §1 을 본다.' + NL),
  },
  {
    id: 'M82 둘째 걸음이 문단 머리의 정의 줄을 떼지 않으면 그 대괄호로 고아 문서가 통과한다',
    disable: (s) => s.replace('if (lead[k]) continue', ''),
    inject: (dir) => {
      write('docs/orphan.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + '[r1]: plan.md "[a"' + NL + '](orphan.md) 를 본다.' + NL)(dir)
    },
  },
  {
    id: 'M83 둘째 걸음이 문단 중간의 정의 이름도 쓰면 여러 줄 코드 스팬 뒤의 끊긴 링크가 통과한다',
    disable: (s) => s.replace('new Set(defName.filter((x, k) => x && lead[k]))', 'labels'),
    inject: append('docs/spec.md', NL + '본문 [가 `x' + NL + '    [^f]: https://e.com ]` 나' + NL + '[r1]: plan.md <span title="`">y</span>](nope.md) z' + NL + '` 끝을 본다.' + NL),
  },
  {
    id: 'M84 둘째 걸음이 날 HTML 을 통째로 건너뛰지 않으면 속성 안 대괄호 뒤의 끊긴 링크가 통과한다',
    disable: (s) => s.replace('m = htmlMayClose(i) ? GH_HTML.exec(s) : null', 'm = null'),
    inject: append('docs/spec.md', NL + '[가 <b title="]"> 다](nope.md) 를 본다.' + NL),
  },
  {
    id: 'M85 둘째 걸음이 자동 링크를 통째로 건너뛰지 않으면 그 안 대괄호 뒤의 끊긴 링크가 통과한다',
    disable: (s) => s.replace('let m = GH_AUTOLINK.exec(s)', 'let m = null'),
    inject: append('docs/spec.md', NL + '[가 <https://e.com/a]b> 다](nope.md) 를 본다.' + NL),
  },
  {
    id: 'M86 둘째 걸음이 각주 참조를 보지 않으면 이스케이프로 쓴 각주 뒤의 맨 § 가 통과한다',
    disable: (s) => s.replace("if (f[0] === '^' && notes.has(refKey(f.slice(1)))) breaks++", "if (f[0] === '^' && notes.has(refKey(f.slice(1)))) {}"),
    inject: append('docs/spec.md', NL + '[가 [\\^fx] 다](plan.md) §1 을 본다.' + NL + NL + '[^fx]: 각주' + NL),
  },
  {
    id: 'M87 둘째 걸음이 대상의 괄호 짝을 읽지 않으면 대상 안 [ 뒤의 맨 § 가 통과한다',
    // 읽기 G 의 확장 자동 링크도 끈다 — 괄호 짝을 못 읽으면 `(https://…[c)` 가 G 에서 자동 링크가 되어 G 가 대신 운다.
    // `(` 를 깊이를 올리지 않는 `)` 낱말로 바꾸면 대상 걸음은 첫 `(` · `)` · 공백류에서 멈춘다 — 옛 걸음의 `(` 에서 멈추기와 같다
    disable: (s) => s.replace("if (c === '(') {\n              close[p] = 2\n              d++\n            }", "if (c === '(') close[p] = 1\n            ").replace('if (rows && !stack.length) {', 'if (false) {'),
    inject: append('docs/spec.md', NL + '[나](https://e.com/a(b)[c) x](plan.md) §1 을 본다.' + NL),
  },
  {
    id: 'M88 둘째 걸음이 이음 줄의 인용 표지를 떼지 않으면 인용 안 링크 뒤의 맨 § 가 통과한다',
    disable: (s) => s.replace('} else pre = /^(?:[ \\t]*>)*/.exec(l)[0].length', '} else pre = 0'),
    inject: append('docs/spec.md', NL + '> [가 [나](https://e.com' + NL + '> ) 다](plan.md) §1 을 본다.' + NL),
  },
  {
    id: 'M89 둘째 걸음이 빈 대상을 링크로 보지 않으면 그 뒤의 끊긴 링크가 통과한다',
    disable: (s) => s.replace("return s[q] === ')' ? { dest, end: q + 1 } : null", "return s[q] === ')' && dest ? { dest, end: q + 1 } : null"),
    inject: append('docs/spec.md', NL + '[가 [나]() 다](mailto:a[y) z](nope.md) 를 본다.' + NL),
  },
  {
    id: 'M90 둘째 걸음이 앵커를 닫는 태그를 보지 않으면 링크 글 안 블록 태그 뒤의 맨 § 가 통과한다',
    disable: (s) => s.replace("if (m && ANCHOR_BREAK.test(m[1] || m[2] || '')) breaks++", ''),
    inject: append('docs/spec.md', NL + '[가 <div> 다](plan.md) §1 을 본다.' + NL),
  },
  {
    id: 'M91 둘째 걸음이 이미지 alt 안의 링크를 지우지 않으면 그 링크로만 닿는 고아 문서가 통과한다',
    disable: (s) => s.replace('if (o.image) links.length = o.mark', ''),
    inject: (dir) => {
      write('docs/orphan.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + '![[가](orphan.md)](https://e.com/i.png) 를 본다.' + NL)(dir)
    },
  },
  {
    id: 'M92 둘째 걸음이 첫 줄의 각주 머리를 떼지 않으면 백틱 든 각주 이름 뒤 몸의 맨 § 가 통과한다',
    disable: (s) => s.replace('for (let h; (h = FOOTNOTE_LEAD.exec(body)) !== null; )', 'for (let h; false; )'),
    inject: append('docs/spec.md', NL + '[^a`]: 가 §1 와 `x` 를 본다.' + NL + NL + '본문[^a`] 이다.' + NL),
  },
  {
    id: 'M93 둘째 걸음이 첫 줄의 컨테이너 표지를 떼지 않으면 인용 안 백틱 든 각주 이름 뒤 몸의 맨 § 가 통과한다',
    disable: (s) => s.replace("let body = l.replace(CONTAINER_MARKS, '')", 'let body = l'),
    inject: append('docs/spec.md', NL + '> [^b`]: 나 §2 와 `y` 를 본다.' + NL + '>' + NL + '> 본문[^b`] 이다.' + NL),
  },
  {
    id: 'M94 둘째 걸음이 잇따른 정의 줄을 떼지 않으면 그 대괄호와 뒷줄로 고아 문서가 통과한다',
    disable: (s) => s.replace('(lead[i - 1] === true || ', '('),
    inject: (dir) => {
      write('docs/orphan.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + '[r1]: plan.md' + NL + '[r2]: plan.md "[a"' + NL + '](orphan.md) 를 본다.' + NL)(dir)
    },
  },
  {
    id: 'M95 정의 줄의 빈 대상을 줄 가운데 낱 CR 앞까지만 보지 않으면 CR 뒤 NBSP 대상의 여러 줄 정의가 통과한다',
    base: offCheck29,
    disable: (s) => s.replace("if (!/[^ \\t]/.test(rest.split('\\r')[0]))", 'if (!/[^ \\t]/.test(rest))'),
    inject: append('docs/spec.md', NL + '[zq]:' + String.fromCharCode(13) + ' ' + String.fromCharCode(0xa0) + NL + NL + '끝 [가][zq].' + NL),
  },
  {
    id: 'M96 둘째 걸음이 주석을 옛 꼴로 보면 안에 -- 를 품은 주석 속 링크로만 닿는 고아 문서가 통과한다',
    disable: (s) => s.replace("else if (s.startsWith('<!--', i)) {", 'else if (false) {').replace('    `</([A-Za-z][A-Za-z0-9-]*)${TAG_WS}*>`,', '    `</([A-Za-z][A-Za-z0-9-]*)${TAG_WS}*>`,' + NL + "    '<!--(?!>|->)(?:-?[^-])*-->',"),
    inject: (dir) => {
      write('docs/orphan.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + '글 <!-- a -- [가](orphan.md) --> 끝.' + NL)(dir)
    },
  },
  {
    // 루프를 통째로 끄면 닻(하나도 없음)이 대신 울어 떼어 낼 수 없었다 (#125 3차 리뷰) — 수 비교 한 줄만 끈다.
    id: 'M97 검사 26 의 수 비교를 끄면 적은 번호와 센 수가 다른 문장이 통과한다',
    disable: (s) => s.replace('else if (n !== ids.length) fail(', 'else if (false) fail('),
    // 2026-12-19 부터 열린 Q 가 없다 — 집합이 맞는 목록 꼴을 쓰려면 Q 하나를 연다.
    inject: (dir) => {
      append('docs/open-questions.md', NL + '**Q70. 시험 항목.**' + NL)(dir)
      edit(dir, 'CLAUDE.md', (t) =>
        anchored(anchored(t, '**열린 Q 는 없다**', '**열린 Q 는 Q70 둘이다**'), '**지금 열린 질문은 하나도 없다**', '**지금 열린 질문은 Q70 하나다**'),
      )
    },
  },
  {
    id: 'M98 검사 26 의 닻을 끄면 CLAUDE.md 의 열린 Q 현재형이 모두 사라져도 통과한다',
    disable: (s) => s.replace("if (existsSync(join(ROOT, 'CLAUDE.md')) && anchored === 0) {", 'if (false) {'),
    inject: dropBoth,
  },
  {
    id: 'M99 검사 27 을 끄면 인용 안 닫히지 않은 주석 뒤 삼켜진 헤딩으로 조각 링크가 통과한다',
    disable: (s) => s.replace('for (const n of block) {', 'for (const n of []) {'),
    inject: append('docs/spec.md', NL + '> <!-- a' + NL + NL + '## 숨은 절' + NL + NL + '[a](#숨은-절)' + NL),
  },
  {
    id: 'M100 검사 27 의 블록 바뀜 판정을 끄면 다른 블록에서 닫힌 주석이 통과한다',
    disable: (s) => s.replace('if (openAt >= 0 && blk !== openBlock) {', 'if (false) {'),
    inject: append('docs/spec.md', NL + '> <!-- a' + NL + '<div> -->' + NL),
  },
  {
    id: 'M101 검사 27 의 모르는 줄 판정을 끄면 두 겹 인용 주석을 게으른 줄에서 닫은 꼴이 통과한다',
    disable: (s) => s.replace('if (r.lone || (r.open && !blk)) {', 'if (r.lone) {'),
    inject: append('docs/spec.md', NL + '> > <!-- a' + NL + '[가](plan.md) -->' + NL),
  },
  {
    id: 'M102 검사 27 의 열린 주석 안 낱 CR 판정을 끄면 낱 CR 너머에서 닫은 주석이 통과한다',
    base: offCheck29,
    disable: (s) => s.replace("s.indexOf('\\r', i)", '-1'),
    inject: append('docs/spec.md', NL + '> <!-- a' + CRLF.slice(0, 1) + '[가](plan.md) -->' + NL),
  },
  {
    id: 'M103 검사 27 의 낱 CR 뒤 줄 판정을 끄면 문단 줄 안 낱 CR 뒤 인용 주석이 통과한다',
    base: offCheck29,
    disable: (s) => s.replace('const lost = (i) => crAt >= 0 && i >= crAt', 'const lost = () => false'),
    inject: append('docs/spec.md', NL + '글' + CRLF.slice(0, 1) + '> <!-- a' + NL),
  },
  {
    id: 'M104 검사 27 의 처리 지시 · CDATA 판정을 끄면 문단의 처리 지시 안 주석이 통과한다',
    disable: (s) => s.replace('bogusThenComment(t) || ', ''),
    inject: append('docs/spec.md', NL + '글 <? a > <!-- b ?> 끝' + NL),
  },
  {
    id: 'M105 검사 27 의 BOM 떼기를 끄면 BOM 뒤 주석이 통과한다',
    disable: (s) => s.replace("text.replace(/^\\uFEFF/, '')", 'text'),
    inject: (dir) => edit(dir, 'AGENTS.md', (t) => String.fromCharCode(0xfeff) + '<!-- a' + NL + NL + t),
  },
  {
    id: 'M106 검사 27 의 문단 묶기를 끄면 두 줄에 걸친 처리 지시 안 주석이 통과한다',
    disable: (s) => s.replace("paraId[i] ? `p${paraId[i]}` : `l${i}`", '`l${i}`'),
    inject: append('docs/spec.md', NL + '- 글 <? a >' + NL + '  b <!-- c ?> -->' + NL),
  },
  {
    id: 'M107 검사 27 의 낱 CR 뒤 묶기를 끄면 낱 CR 뒤 두 줄에 걸친 처리 지시 안 주석이 통과한다',
    base: offCheck29,
    disable: (s) => s.replace('const key = far ? `c${seg}` :', 'const key = far ? `l${i}` :'),
    inject: append('docs/spec.md', NL + 'a' + CRLF.slice(0, 1) + 'b' + NL + NL + '글 <? a >' + NL + 'b <!-- c ?> -->' + NL),
  },
  {
    id: 'M108 검사 27 이 흉내로 이은 줄의 펜스 판정을 믿으면 그 뒤 블록 날글의 주석이 통과한다',
    disable: (s) => s.replace('const code = fence[i] && !approx[i]', 'const code = fence[i]'),
    inject: append('docs/spec.md', NL + '> > <pre>' + NL + '>   <a>' + NL + '> ' + F3 + NL + '  > 글 <!-- c' + NL),
  },
  {
    id: 'M109 검사 27 의 tagfilter 태그 규칙을 끄면 속성값 안 주석이 통과한다',
    disable: (s) => s.replace('return c + 4 <= end', 'return false'),
    inject: append('docs/spec.md', NL + '- 글 <Script' + NL + '  a=">" b="x <!--"> 끝' + NL),
  },
  {
    id: 'M110 검사 27 이 흉내로 이은 줄의 HTML 블록 판정을 믿으면 그 사이의 주석이 통과한다',
    disable: (s) => s.replace('const blk = lone || fence[i] || approx[i] ? 0 : hblock[i]', 'const blk = lone || fence[i] ? 0 : hblock[i]'),
    inject: append('docs/spec.md', NL + '> - ' + NL + '>   <div> <!-- d' + NL + '> > ' + NL + '> 1. <!-->' + NL),
  },
  {
    id: 'M111 검사 27 이 묶음 글에 인용 표지를 남기면 인용 안 두 줄에 걸친 tagfilter 태그 속성값 안 주석이 통과한다',
    disable: (s) => s.replace("const body = lines[i].replace(/(^|\\r)(?:[ \\t]*>)+/g, '$1')", 'const body = lines[i]'),
    inject: append('docs/spec.md', NL + '> 글 <xmp' + NL + '> a="<!--"> 끝' + NL),
  },
  {
    id: 'M112 검사 27 이 표지를 뗀 글만 보면 들여 쓴 이음 줄의 > 가 CDATA 의 첫 > 인 주석이 통과한다',
    disable: (s) => s.replace('[g.text, g.raw].some(', '[g.text].some('),
    inject: append('docs/spec.md', NL + '글 <![CDATA[ a' + NL + '    > <!-- b ]]> 끝' + NL),
  },
  {
    id: 'M113 검사 27 이 낱 CR 뒤 표지를 남기면 낱 CR 로 이은 인용 줄의 tagfilter 태그 속성값 안 주석이 통과한다',
    base: offCheck29,
    disable: (s) => s.replace('lines[i].replace(/(^|\\r)(?:', 'lines[i].replace(/(^)(?:'),
    inject: append('docs/spec.md', NL + '> 글 <xmp' + CRLF.slice(0, 1) + '> a="<!--"> 끝 -->' + NL),
  },
  {
    id: 'M114 검사 28 을 끄면 따옴표 안에서 끝난 HTML 블록 뒤 삼켜진 헤딩으로 조각 링크가 통과한다',
    disable: (s) => s.replace('for (const n of tags) {', 'for (const n of []) {'),
    inject: append('docs/spec.md', NL + "<div a='x" + NL + NL + '## 숨은 절' + NL + NL + '[a](#숨은-절)' + NL),
  },
  {
    id: 'M115 검사 28 의 드러난 몸 판정을 끄면 문단의 처리 지시 몸에서 연 태그가 통과한다',
    disable: (s) => s.replace('for (const n of inlineTags) {', 'for (const n of []) {'),
    inject: append('docs/spec.md', NL + '글 <? x > <b c="y ?> 끝' + NL),
  },
  {
    id: 'M116 검사 28 이 처리 지시 · CDATA 몸을 모으지 않으면 문단의 CDATA 몸에서 연 태그가 통과한다',
    disable: (s) => s.replace('for (const m of t.matchAll(EXPOSED_OPEN)) {', 'for (const m of []) {'),
    inject: append('docs/spec.md', NL + '글 <![CDATA[ a > <b c=" ]]> 끝' + NL),
  },
  {
    id: 'M117 검사 28 이 tagfilter 태그 몸을 모으지 않으면 속성값 안에서 연 태그가 통과한다',
    disable: (s) => s.replace('tagEnds.get(end).push(at + 1)', '0'),
    inject: append('docs/spec.md', NL + "글 <xmp a=\"<b c='\"> 끝" + NL),
  },
  {
    id: 'M118 검사 28 이 표지를 뗀 글을 읽지 않으면 인용 표지 너머로 이은 태그 안 따옴표가 통과한다',
    disable: (s) => s.replace("const reads = [l, l.replace(/^(?:[ \\t]*>)+/, '')]", 'const reads = [l, l]'),
    inject: append('docs/spec.md', NL + '> <div' + NL + '> a="x' + NL + NL + '본문.' + NL),
  },
  {
    id: 'M119 검사 28 의 블록 바뀜 판정을 끄면 다른 블록에서 닫힌 따옴표가 통과한다',
    disable: (s) => s.replace('if (tagAt >= 0 && blk !== tagBlock) {', 'if (false) {'),
    inject: append('docs/spec.md', NL + '> <div a="x' + NL + '<div b="y">' + NL + NL + '본문.' + NL),
  },
  {
    id: 'M120 검사 28 의 모르는 줄 판정을 끄면 두 겹 인용 안 열린 태그가 통과한다',
    disable: (s) => s.replace('if (crossed || (held && !blk)) {', 'if (crossed) {'),
    inject: append('docs/spec.md', NL + '> > <div\ta=' + NL + 'width="1">' + NL + NL + '본문.' + NL),
  },
  {
    id: 'M121 검사 28 의 태그 안 낱 CR 판정을 끄면 낱 CR 너머에서 닫은 따옴표가 통과한다',
    base: offCheck29,
    disable: (s) => s.replace("if (c === '\\r' && st !== 'data' && st !== 'comment') cr = true", ''),
    inject: append('docs/spec.md', NL + '> <div a="x' + CRLF.slice(0, 1) + '">' + NL + NL + '본문.' + NL),
  },
  {
    // 끄면 그 태그를 보통 태그로 읽게 한다 — 원시 글 원소로 열면 M122 의 주입이 그 경보로 운다(152 계열이 생긴 뒤)
    id: 'M122 검사 28 이 블록 안 tagfilter 태그를 태그로 읽으면 그 속성값에서 연 태그가 통과한다',
    disable: (s) => s.replace('if (TAGFILTER_AT.test(s.slice(i + 1, i + 14))) continue', '').replace('if (m) pend = m[0].toLowerCase()', "if (false) pend = ''"),
    inject: append('docs/spec.md', NL + '<div>' + NL + "<xmp a=\"<b c='\">" + NL + NL + '본문.' + NL),
  },
  {
    id: 'M123 검사 28 이 따옴표 안 > 로 태그를 닫으면 그 뒤에서 끝난 따옴표가 통과한다',
    disable: (s) => s.replace("if (c === (st === 'dq' ? '\"' : \"'\")) st = 'before'", "if (c === (st === 'dq' ? '\"' : \"'\") || c === '>') st = 'data'"),
    inject: append('docs/spec.md', NL + "<div title='a > b>" + NL + NL + '본문.' + NL),
  },
  {
    id: 'M124 검사 28 의 파일 끝 판정을 끄면 파일 끝까지 열린 태그가 통과한다',
    disable: (s) => s.replace('if (tagAt >= 0 && tagSt.some(inTag)) tags.push(tagAt + 1)', ''),
    inject: append('docs/spec.md', NL + '<div a="x' + NL),
  },
  {
    id: 'M125 블록 판정이 소문자 <! 로 HTML 블록을 열면 뒤 HTML 블록의 닫히지 않은 주석이 통과한다',
    disable: (s) => s.replace('[/^ {0,3}<![A-Z]/, />/]', '[/^ {0,3}<![A-Za-z]/, />/]'),
    inject: append('docs/spec.md', NL + '<!x' + NL + '<div>' + NL + '글 <!-- a' + NL + NL + '## 숨은 절' + NL + NL + '[a](#숨은-절)' + NL),
  },
  {
    id: 'M126 검사 28 의 헤딩 · 표 면제가 컨테이너 안 줄도 받으면 두 겹 인용 HTML 블록 줄의 따옴표가 통과한다',
    disable: (s) => s.replace("&& !listCtx[i] && !/^[ \\t]*>/.test(l) &&", '&&'),
    inject: append('docs/spec.md', NL + "> > <div a='x | y" + NL + NL + '본문 하나.' + NL),
  },
  {
    id: 'M127 검사 28 이 드러난 몸을 첫 여는 자리에서만 읽으면 코드 스팬 뒤 진짜 처리 지시 몸의 태그가 통과한다',
    disable: (s) => s.replace('for (const m of t.matchAll(EXPOSED_OPEN)) {', 'for (const m of [...t.matchAll(EXPOSED_OPEN)].slice(0, 1)) {'),
    inject: append('docs/spec.md', NL + '`<? a >` <i j=" 글 <? x > <b c="y ?> 끝' + NL + NL + '## 숨은 절' + NL + NL + '[a](#숨은-절)' + NL),
  },
  {
    id: 'M129 검사 28 이 대시 줄기 나머지를 세지 않고 --> 마다 주석을 닫으면 cmark 가 지나치는 ---> 뒤 태그가 통과한다',
    disable: (s) => s.replace("c === '-' ? cmClose[(p + 1) * 3 + ((r + 1) % 3)]", "c === '-' ? cmClose[(p + 1) * 3 + Math.min(r + 1, 2)]"),
    inject: append('docs/spec.md', NL + '글 <!--x---> <b c=" --> 끝' + NL + NL + '## 숨은 절' + NL + NL + '[a](#숨은-절)' + NL),
  },
  {
    id: 'M130 검사 28 이 대시 줄기 나머지 2 의 > 를 닫힘으로 보지 않으면 cmark 가 -----> 에서 닫는 몸 안 태그가 통과한다',
    disable: (s) => s.replace("c === '>' && r === 2 ? p :", "c === '>' && r === 2 && t[p - 3] !== '-' ? p :"),
    inject: append('docs/spec.md', NL + '글 <!-- a --!> <b c=" -----> 끝' + NL + NL + '## 숨은 절' + NL + NL + '[a](#숨은-절)' + NL),
  },
  {
    id: 'M128 검사 28 이 인라인 주석 몸을 읽지 않으면 --!> 뒤에서 연 태그가 통과한다',
    disable: (s) => s.replace('const EXPOSED_OPEN = /<\\?|<!\\[CDATA\\[|<!--/g', 'const EXPOSED_OPEN = /<\\?|<!\\[CDATA\\[/g'),
    inject: append('docs/spec.md', NL + '글 <!-- a --!> <b c=" --> 끝' + NL + NL + '## 숨은 절' + NL + NL + '[a](#숨은-절)' + NL),
  },
  {
    id: 'M131 검사 28 이 tagfilter 가 \\v · \\f 도 거른다고 보면 <xmp\\v 뒤 열린 따옴표가 통과한다',
    disable: (s) => s.replace('plaintext)(?:[\\t\\n\\r >]|\\/>)/i', 'plaintext)(?:[\\t\\n\\v\\f\\r >]|\\/>)/i'),
    inject: append('docs/spec.md', NL + '<div>' + NL + '<xmp\v a="x' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: 'M132 검사 28 이 원시 글 원소를 열지 않으면 tagfilter 를 비껴간 <xmp/x> 가 통과한다',
    disable: (s) => s.replace("else if (c === '>') st = pend ? 'raw' : 'data'", "else if (c === '>') [st, pend] = ['data', '']"),
    inject: append('docs/spec.md', NL + '<div>' + NL + '<xmp/x>' + NL + '</div>' + NL + NL + '## 숨은 절' + NL + NL + '[a](#숨은-절)' + NL),
  },
  {
    id: 'M133 검사 28 이 원시 글 원소의 이름을 적지 않으면 <xmp\\f> 가 통과한다',
    disable: (s) => s.replace('if (m) pend = m[0].toLowerCase()', "if (false) pend = ''"),
    inject: append('docs/spec.md', NL + '<div>' + NL + '<xmp\f>' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: 'M134 검사 28 이 걸러지는 닫는 태그로도 원시 글 원소를 닫으면 </xmp > 뒤가 통과한다',
    disable: (s) => s.replace("if (e === '\\f' || (e === '/' && s[i + 3 + pend.length] !== '>')) {", 'if (true) {'),
    inject: append('docs/spec.md', NL + '<div>' + NL + '<xmp/x>a</xmp >b' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: 'M135 검사 28 이 plaintext 도 닫으면 닫는 꼴이 따라온 plaintext 가 통과한다',
    disable: (s) => s.replace("if (c !== '<' || s[i + 1] !== '/' || pend === 'plaintext' || pend === 'script') continue", "if (c !== '<' || s[i + 1] !== '/' || pend === 'script') continue"),
    inject: append('docs/spec.md', NL + '<div>' + NL + '<plaintext/x>a</plaintext/x>' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: 'M136 검사 28 의 svg 파일 규칙이 CDATA 를 보지 않으면 svg 안 닫히지 않은 CDATA 가 통과한다',
    disable: (s) => s.replace('const at = [svgCdataAt(live), live.search(SVG_RAW)]', 'const at = [live.search(SVG_RAW)]'),
    inject: append('docs/spec.md', NL + '<div>' + NL + '<svg><![CDATA[ a > b' + NL + NL + '## 숨은 절' + NL + NL + '[a](#숨은-절)' + NL),
  },
  {
    id: 'M137 검사 28 의 svg 파일 규칙이 원시 글 꼴을 보지 않으면 svg 안 <xmp/x> 뒤 열린 따옴표가 통과한다',
    disable: (s) => s.replace('const at = [svgCdataAt(live), live.search(SVG_RAW)]', 'const at = [svgCdataAt(live)]'),
    inject: append('docs/spec.md', NL + '<div>' + NL + '<svg><xmp/x><i c="</xmp/x>' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: 'M138 검사 28 의 문단 <이름\\f> 판정을 끄면 문단의 <xmp\\f> 가 통과한다',
    disable: (s) => s.replace('|| RAW_INLINE.test(t)) {', ') {'),
    inject: append('docs/spec.md', NL + '글 <xmp\f> 끝' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: 'M139 검사 28 이 svg 를 쓴 파일을 알아보지 않으면 svg 를 닫은 뒤 CDATA 가 원시 글 꼴의 끝을 가린 꼴이 통과한다',
    disable: (s) => s.replace('if (SVG_TAG.test(live)) {', 'if (false) {'),
    inject: append('docs/spec.md', NL + '<div><svg><style/x></svg><![CDATA[ > <i a=" ]]></style/x>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: 'M140 검사 28 이 script 를 닫는 꼴로 닫으면 이중 이스케이프로 열린 채인 script 가 통과한다',
    disable: (s) => s.replace("|| pend === 'plaintext' || pend === 'script') continue", "|| pend === 'plaintext') continue"),
    inject: append('docs/spec.md', NL + '<div>' + NL + '<script/x><!--<script/x></script/x>-->' + NL + '</div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: 'M141 검사 28 의 svg 파일 규칙이 낱 CR 뒤 코드 줄을 빼면 낱 CR 로 이은 들여 쓴 코드 뒤 svg 안 원시 글 꼴이 통과한다',
    base: offCheck29,
    disable: (s) => s.replace('(i < start || lost(i) || !(fence[i]', '(i < start || !(fence[i]'),
    inject: append('docs/spec.md', NL + '    code' + CRLF.slice(0, 1) + '<div><svg><xmp/x><i c="</xmp/x>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: 'M142 검사 28 의 svg 파일 규칙이 math 를 모르면 math 안 닫히지 않은 CDATA 가 통과한다',
    disable: (s) => s.replace('const SVG_TAG = /<(?:svg|math)(?=', 'const SVG_TAG = /<(?:svg)(?='),
    inject: append('docs/spec.md', NL + '<div><math><![CDATA[ a > b' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: 'M143 검사 28 의 svg 파일 규칙이 대소문자를 가리면 대문자 SVG 안 닫히지 않은 CDATA 가 통과한다',
    disable: (s) => s.replace("math)(?=[\\t\\n\\f\\r />]|$)/im", "math)(?=[\\t\\n\\f\\r />]|$)/m"),
    inject: append('docs/spec.md', NL + '<div><SVG><![CDATA[ a > b' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: 'M144 검사 28 의 svg 파일 규칙이 front matter 를 빼면 front matter 의 svg 뒤 CDATA 가 통과한다',
    disable: (s) => s.replace('(i < start || lost(i) ||', '(i >= start && (lost(i) ||').replace('!(fence[i] && !approx[i]) ? l :', '!(fence[i] && !approx[i])) ? l :'),
    inject: (dir) => edit(dir, 'docs/spec.md', (t) => t.replace('title: Sillok 명세', 'title: Sillok <svg> 명세') + NL + '<div><![CDATA[ a > b' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: 'M145 검사 28 의 select · template 금지 규칙을 끄면 select 안 원시 글 꼴 속 열린 따옴표가 통과한다',
    disable: (s) => s.replace('const hidden = hidAt >= 0 ?', 'const hidden = false ?'),
    inject: append('docs/spec.md', NL + '<div><select><xmp/x><i c="</xmp/x></select></div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: 'M146 검사 28 의 금지 규칙이 template 을 모르면 template 안 col 뒤 원시 글 꼴 속 열린 따옴표가 통과한다',
    disable: (s) => s.replace('const HIDDEN_TAG = /<(?:select|template)(?=', 'const HIDDEN_TAG = /<(?:select)(?='),
    inject: append('docs/spec.md', NL + '<div><template><col><xmp/x><i c="</xmp/x></template></div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: 'M147 검사 28 의 select · template 금지 규칙을 끄면 닫히지 않은 select 뒤 헤딩을 가리키는 조각이 통과한다',
    disable: (s) => s.replace('const hidden = hidAt >= 0 ?', 'const hidden = false ?'),
    inject: append('docs/spec.md', NL + '<div><select></div>' + NL + NL + '## 숨은 절' + NL + NL + '[가기](#숨은-절)' + NL),
  },
  {
    id: 'M148 검사 28 의 금지 규칙이 대소문자를 가리면 대문자 SELECT 가 통과한다',
    disable: (s) => s.replace("const HIDDEN_TAG = /<(?:select|template)(?=[\\t\\n\\f\\r />]|$)/im", "const HIDDEN_TAG = /<(?:select|template)(?=[\\t\\n\\f\\r />]|$)/m"),
    inject: append('docs/spec.md', NL + '<div><SELECT></div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: 'M149 검사 28 의 금지 규칙이 폼 피드를 모르면 폼 피드 꼴 select 가 통과한다',
    disable: (s) => s.replace("const HIDDEN_TAG = /<(?:select|template)(?=[\\t\\n\\f\\r />]|$)/im", "const HIDDEN_TAG = /<(?:select|template)(?=[\\t\\n\\r />]|$)/im"),
    inject: append('docs/spec.md', NL + '<div><select' + String.fromCharCode(12) + '></div>' + NL + NL + '## 숨은 절' + NL),
  },
  {
    id: 'M150 검사 28 의 금지 규칙이 template 을 모르면 template 안 col 뒤 헤딩을 가리키는 조각이 통과한다',
    disable: (s) => s.replace('const HIDDEN_TAG = /<(?:select|template)(?=', 'const HIDDEN_TAG = /<(?:select)(?='),
    inject: append('docs/spec.md', NL + '<div><template><col></div>' + NL + NL + '## 숨은 절' + NL + NL + '[가기](#숨은-절)' + NL),
  },
  {
    id: 'M151 읽기 G 가 확장 자동 링크를 모르면 그것이 먹은 대괄호의 링크로 § 를 밝힌다',
    disable: (s) => s.replace('if (rows && !stack.length) {', 'if (false) {'),
    inject: append('docs/spec.md', NL + 'www.e.com[다 §2 라](plan.md) 를 본다.' + NL),
  },
  {
    id: 'M152 읽기 G 가 표 칸을 모르면 칸을 건너는 링크로 § 를 밝힌다',
    disable: (s) => s.replace('const cols = rows ? rows[k] : 0', 'const cols = 0'),
    inject: append('docs/spec.md', NL + '| a | b |' + NL + '|-|-|' + NL + '| [다 §2 | 라](plan.md) |' + NL),
  },
  {
    id: 'M153 읽기 G 가 넘치는 칸을 버리지 않으면 그 칸의 링크로 § 를 밝힌다',
    disable: (s) => s.replace('if (cols && seg - skip >= cols) continue', 'if (false) continue'),
    inject: append('docs/spec.md', NL + '| a | b |' + NL + '|-|-|' + NL + '| a | b | [마](plan.md) §4 |' + NL),
  },
  {
    id: 'M154 scanBlocks 가 표의 행을 적지 않으면 행의 칸을 건너는 링크로 § 를 밝힌다',
    disable: (s) => s.replace('        rowOf[i] = rowCols' + NL, NL),
    inject: append('docs/spec.md', NL + '| a | b |' + NL + '|-|-|' + NL + '| [다 §2 | 라](plan.md) |' + NL),
  },
  {
    id: 'M155 scanBlocks 가 표 머리를 적지 않으면 머리의 칸을 건너는 링크로 § 를 밝힌다',
    disable: (s) => s.replace('rowOf[i] = rowCols = cellCount(head)', 'rowCols = cellCount(head)'),
    inject: append('docs/spec.md', NL + '| [가 §1 | 나](plan.md) |' + NL + '|-|-|' + NL),
  },
  {
    id: 'M156 확실한 링크가 읽기 G 를 묻지 않으면 확장 자동 링크가 먹은 대괄호의 링크로 § 를 밝힌다',
    disable: (s) => s.replace('if (!b || !b.sure || !g || !g.sure) l.sure = false', 'if (!b || !b.sure) l.sure = false'),
    inject: append('docs/spec.md', NL + 'www.e.com[다 §2 라](plan.md) 를 본다.' + NL),
  },
  {
    id: 'M157 도달이 읽기 G 를 묻지 않으면 확장 자동 링크가 먹은 대괄호의 링크로 고아 문서에 닿는다',
    disable: (s) => s.replace('l.edge = Boolean(b && g)', 'l.edge = Boolean(b)'),
    inject: (dir) => {
      write('docs/orphan1.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + 'www.e.com[고](orphan1.md) 를 본다.' + NL)(dir)
    },
  },
  {
    id: 'M158 숨기는 스팬이 읽기 G 를 묻지 않으면 표 칸을 건너는 코드 스팬이 § 를 숨긴다',
    disable: (s) => s.replace('.filter((k) => gHoles.has(k)))', ')'),
    inject: append('docs/spec.md', NL + '| a | b |' + NL + '|-|-|' + NL + '| `x | §3` | y |' + NL),
  },
  {
    id: 'M159 컨테이너 표지를 다 뗀 꼴로 표를 찾지 않으면 두 겹 컨테이너 안 표의 칸을 건너는 링크로 § 를 밝힌다',
    disable: (s) => s.replace('if (rowOf[i + 1] || !pairAt(i)) continue', 'if (true) continue'),
    inject: append('docs/spec.md', NL + '> > | x | y |' + NL + '> > |---|---|' + NL + '> > | [가 §1 | 나](plan.md) |' + NL),
  },
  {
    id: 'M160 같은 깊이의 새 표에서 칸 수를 줄이지 않으면 그 표가 버리는 칸의 링크로 고아 문서에 닿는다',
    disable: (s) => s.replace('if (pairAt(j)) cols = Math.min(cols, cellCount(bare(j)))', 'if (false) cols = 0'),
    inject: (dir) => {
      write('docs/orphan2.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + '> - > | a | b | c |' + NL + '>   > |---|---|---|' + NL + '>   > | 1 | 2 | 3 |' + NL + '> > | x |' + NL + '> > |---|' + NL + '> > | y | [고아](orphan2.md) |' + NL)(dir)
    },
  },
  {
    id: 'M161 깊이가 각주 이름의 > 를 세면 그 각주 표의 칸을 건너는 링크로 § 를 밝힌다',
    disable: (s) => s.replace('      if (!h) return { b, d }' + NL + '      b = b.slice(h[0].length)', '      if (!h) return { b, d }' + NL + "      d += h[0].split('>').length - 1" + NL + '      b = b.slice(h[0].length)'),
    inject: append('docs/spec.md', NL + '본문[^>].' + NL + NL + '> [^>]: | x | y |' + NL + '>     |---|---|' + NL + '>     | [가 §1 | 나](plan.md) |' + NL),
  },
  {
    id: 'M162 표의 깊이를 머리 줄에서 재면 게으른 머리 뒤 두 겹 표의 칸을 건너는 링크로 § 를 밝힌다',
    disable: (s) => s.replace('const d = strip(i + 1).d', 'const d = strip(i).d'),
    inject: append('docs/spec.md', NL + '> > 글' + NL + '| x | y |' + NL + '> > |---|---|' + NL + '> > | [가 §1 | 나](plan.md) |' + NL),
  },
  {
    id: 'M163 주 판정이 머리만 적은 표를 건너면 인용 안 각주 이음 줄 표가 버리는 칸의 링크로 고아 문서에 닿는다',
    disable: (s) => s.replace('if (rowOf[i + 1] || !pairAt(i)) continue', 'if (rowOf[i] || rowOf[i + 1] || !pairAt(i)) continue'),
    inject: (dir) => {
      write('docs/orphan1.md', FM + '# 고아')(dir)
      append('docs/spec.md', NL + '본문[^pa].' + NL + NL + '> [^pa]: 글' + NL + '>     | x | y |' + NL + '>     |---|---|' + NL + '>     | a | b | [고아](orphan1.md) |' + NL)(dir)
    },
  },
  {
    id: 'M164 표의 행으로 적은 줄을 펜스로 보면 인용 안 각주 이음 줄 표의 칸을 건너는 링크 글의 § 를 건너뛴다',
    disable: (s) => s.replace('return b.fence.map((f, k) => f && !b.row[k])', 'return b.fence'),
    inject: append('docs/spec.md', NL + '본문[^pa].' + NL + NL + '> [^pa]: 글' + NL + '>     | x | y |' + NL + '>     |---|---|' + NL + '>     | [가 §1 | 나](plan.md) |' + NL),
  },
  {
    // 정의 이름의 `\` 는 뒤 한 글자를 묶는다 — 한 글자씩 넘기면 `\]` 에서 이름이 끝나 그 정의의 끊긴 대상을 놓친다 (P9 루프)
    id: 'M165 이름 읽기가 \\ 뒤 글자를 묶지 않으면 \\] 가 든 이름의 끊긴 정의가 통과한다',
    disable: (s) => s.replace("      if (i + 1 >= s.length) return -1\n      i += 2", "      if (i + 1 >= s.length) return -1\n      i += 1"),
    inject: append('docs/spec.md', NL + '[a\\]b]: nope.md' + NL),
  },
  {
    id: 'M45 검사 23(끊긴 조각)을 끄면 배지 링크의 없는 앵커가 통과한다',
    disable: (s) => s.replace('if (!h.anchors.has(frag)) fail(', 'if (false) fail('),
    inject: append('docs/spec.md', NL + '[![x](https://example.invalid/a.svg)](plan.md#없는-절)' + NL),
  },
  {
    id: 'M31 검사 24(절 해석)를 끄면 없는 절이 통과한다',
    disable: (s) => s.replace('for (const u of unresolvedRefs) fail(u)', 'for (const u of []) fail(u)'),
    inject: append('docs/spec.md', NL + '[plan.md](plan.md) §11 을 따른다.' + NL),
  },

  // **34·35·36·42·08h 에는 메타가 없다.** 그 주입이 켜는 붉은불을 하나로 떼어 낼 수 없다 —
  // 문서를 들어내거나 파일을 지우면 다른 검사도 함께 운다. 그 트리에서는 "이 검사 때문에 운다" 를 분리할 수 없어
  // `mentions` 로 그 검사가 실제로 울었다는 것까지만 잠근다. 08h 는 결정 정의를 다 지우므로 검사 19·24 가 같이 운다.
  // 08r 도 그렇다(ADR 을 지우면 링크가 끊긴다). 141c 는 검사 4 의 끊긴 링크로도 붉어 메시지만 잠근다.
  // 141d 는 검사 4 가 바깥 링크를 보지 않아 검사 24 하나만 운다 — M42 가 떼어 낸다(리뷰 지적).
  // 141e·141f 는 141c 처럼 메시지만 잠근다 — 검사 4 와 검사 24 가 링크를 같은 판정(지금은 링크 색인 — 검사 24 는 그중 확실한
  // 링크만, 146l59 계열)으로 가리게 된 뒤로(2026-12-11 #118) 검사 24 가 없는 파일을 보는 링크는 검사 4 도 보아 둘이 같이 운다. 그 갈래만 떼어 내던 M41 을 지웠다. 검사 4 쪽은 M44 가 떼어 낸다(145b).
  // 분리할 수 있는 37·38·39·40·41 에는 메타를 붙였다. 08g·08j·08o2 는 그 주입으로는 다른 경보가 같이 울어 떼어 낼 수 없지만
  // 주입을 달리한 M36·M37·M40 이 그 경보를 떼어 낸다.
  {
    id: 'M11 검사 3(taxonomy)을 끄면 doc_type 주입이 통과한다',
    disable: (s) => s.replace(NL + 'for (const p of indexed) {', NL + 'for (const p of []) {'),
    inject: (dir) => edit(dir, 'docs/spec.md', (t) => t.replace('doc_type: other', 'doc_type: 없는종류')),
  },
  {
    id: 'M12 검사 3(status)을 끄면 status 주입이 통과한다',
    disable: (s) => s.replace(NL + 'for (const p of indexed) {', NL + 'for (const p of []) {'),
    inject: (dir) => edit(dir, 'docs/spec.md', (t) => t.replace('status: current', 'status: 없는상태')),
  },
  {
    id: 'M13 검사 3(module 키)을 끄면 module 주입이 통과한다',
    disable: (s) => s.replace(NL + 'for (const p of indexed) {', NL + 'for (const p of []) {'),
    inject: (dir) => edit(dir, 'docs/spec.md', (t) => t.replace('module: null', '')),
  },
  {
    id: 'M14 검사 5(도달성)를 끄면 고아 문서가 통과한다',
    disable: (s) =>
      s.replace('for (const p of indexed) if (!reach.has(p)) fail(', 'for (const p of []) if (!reach.has(p)) fail('),
    inject: write('docs/orphan.md', FM + '# 고아'),
  },
  {
    id: 'M15 검사 6(구 파일명)을 끄면 옛 이름이 통과한다',
    disable: (s) => s.replace('if (s.includes(k)) fail(', 'if (false) fail('),
    inject: append('docs/spec.md', NL + '옛 이름 01-SPEC 을 다시 가리킨다.' + NL),
  },
  {
    id: 'M10 검사 13(pg_trgm)을 끄면 trgm 사용이 통과한다',
    disable: (s) =>
      s.replace('for (const [needle, what, only] of TRGM) {', 'for (const [needle, what, only] of []) {'),
    inject: append('src/sillok/search.py', NL + '# gin_trgm_ops' + NL),
  },
  {
    // **M10 만으로는 부족하다.** 그 주입은 `gin_trgm_ops` 라, 루프를 꺼도 통과하는 것이
    // *연산자 바늘 때문인지* 연산자 클래스 바늘 때문인지 가리지 못한다 (Grok 지적).
    // 정규식 바늘만 죽인다 — 그러면 `%` 한 짜리를 무는 것이 그 둘뿐임이 드러난다.
    id: 'M24 정규식 연산자 바늘만 끄면 % 주입이 통과한다',
    disable: (s) =>
      s.replace(
        'needle instanceof RegExp ? needle.test(body) : body.includes(needle)',
        'needle instanceof RegExp ? false : body.includes(needle)'
      ),
    inject: write('migrations/900_probe.sql', "SELECT 1 WHERE title % 'x';" + NL),
  },
  {
    // `<%` 바늘 자신을 뺀다. 라벨에 역슬래시가 없어 문자열로 지울 수 있다.
    id: 'M25 <% 바늘을 빼면 그 연산자가 통과한다',
    disable: (s) => s.replace("['<%', 'trgm word_similarity 연산자 (교환자)'],", ''),
    inject: write('migrations/900_probe.sql', "SELECT 1 WHERE title <% 'x';" + NL),
  },
  {
    id: 'M16 검사 15(두 walk)를 끄면 갈라진 목록이 통과한다',
    disable: (s) => s.replace('if (onlyMine.length || onlyTheirs.length) {', 'if (false) {'),
    inject: (dir) => edit(dir, 'src/sillok/ingest.py', (t) => t.replace('".venv", "venv", ', '')),
  },
  {
    id: 'M17 검사 16(두 README)을 끄면 갈라진 구조가 통과한다',
    disable: (s) => s.replace("for (const k of ['h2', 'h3', 'tables', 'rows', 'fences']) {", 'for (const k of []) {'),
    inject: append('README.ko.md', NL + '## 사본에만 있는 절' + NL),
  },
  {
    id: 'M18 검사 17(비밀)을 끄면 키 모양이 통과한다',
    disable: (s) => s.replace('for (const [pattern, what, scope] of SECRETS) {', 'for (const x of []) {'),
    inject: append('docs/spec.md', NL + 'sk-abcdefghijklmnop0123456789' + NL),
  },
]

let failures = 0

// 아이디가 겹치면 **출력이 두 케이스를 같은 이름으로 적는다.** 붉은불이 떴을 때
// 어느 쪽인지 가릴 수 없고, 한쪽을 지운 사람이 다른 쪽을 지웠다고 믿는다.
// 2026-09-16 리뷰가 실제로 잡았다 — `25g` 를 이미 있는데 다시 썼다 (Grok 지적).
// 세는 것은 앞머리 토큰이다. 뒤의 설명은 자유롭게 바뀐다.
{
  const seen = new Map()
  const dupes = []
  for (const c of [...CASES, ...META]) {
    const tag = c.id.split(' ')[0]
    if (seen.has(tag)) dupes.push(`${tag} (${seen.get(tag)} / ${c.id})`)
    else seen.set(tag, c.id)
  }
  if (dupes.length) {
    console.log(`BAD  케이스 아이디가 겹친다: ${dupes.join(', ')}`)
    process.exit(1)
  }
}

// 건너뛴 케이스는 **통과가 아니다** — 아무것도 재지 않았다. 따로 세어 요약에 싣는다 (감사 F113).
// 예전에는 SKIP 셋이 있어도 요약이 `고장 주입 N종 … 전부 기대와 일치` 였고, evidence.mjs 는 그 마지막 줄만 옮겨
// PR 본문에서 SKIP 이 통째로 사라졌다 — Windows 호스트에서 51·73·74 가 늘 그렇게 빠졌다.
const skipped = []
// 케이스 하나를 돌리고 찍을 줄을 돌려준다. `control` 이면 대조군이 깨졌는지도 알린다.
async function runCase(c) {
  const lines = []
  const dir = copyRepo()
  // 사본에 로컬 비밀이 들어오면 그 자체가 F120 의 회귀다 — 게이트 결과와 따로 센다.
  const leaked = secretsIn(dir)
  if (leaked.length) {
    failures++
    lines.push(`BAD  ${c.id}  사본에 로컬 비밀이 들어왔다 (D56): ${leaked.join(', ')}`)
  }
  try {
    try {
      c.mutate(dir)
    } catch (e) {
      // 권한이 있어야 만들 수 있는 주입(심볼릭 링크)은 그 자리에서 건너뛴다.
      // 없는 권한을 BAD 로 적으면 다른 머신에서 늘 붉은불이고, 진짜 실패가 묻힌다 —
      // `tests/test_ingest.py` 가 같은 이유로 skip 한다 (Grok 재검토).
      if (c.optional) {
        lines.push(`SKIP ${c.id}  이 머신에서는 주입할 수 없다: ${e.code ?? e.message}`)
        skipped.push(c.id.split(' ')[0])
        return lines
      }
      // 주입이 실패하면 그 케이스만 BAD 로 두고 나머지는 계속 돌린다.
      failures++
      lines.push(`BAD  ${c.id}  주입 실패: ${e.message}`)
      return lines
    }
    const { code, out } = await run(dir, c.now)
    // 대조군이 깨지면 아래 "fail" 단언은 이미 실패하는 복사본에 얹히는 것이라
    // 아무것도 증명하지 못한다. 대조군은 다른 케이스보다 먼저 혼자 돌고, 깨지면 거기서 멈춘다.
    if (c.id.startsWith('00') && code !== 0) {
      lines.push('BAD  00 무손상 복사본이 이미 실패한다. 이후 케이스는 의미가 없다.', out)
      lines.controlBroken = true
      return lines
    }
    const got = code === 0 ? 'pass' : 'fail'
    let ok = got === c.expect
    const missing = []
    // 통과하면서 **무엇을 출력하는가**가 계약인 자리가 있다 (색인 제외 목록).
    // 종료 코드만 보면 그 줄을 지워도 초록이다.
    for (const m of c.expectOut || []) {
      if (!out.includes(m)) {
        ok = false
        missing.push(m)
      }
    }
    if (ok && c.expect === 'fail') {
      for (const m of c.mentions || []) {
        if (!out.includes(m)) {
          ok = false
          missing.push(m)
        }
      }
    }
    // 반대 방향. **다른 파일이 같은 이유로 울어도** 주입한 파일이 인용되면 안 되는 자리가 있다 (케이스 17).
    // Q 가 다 닫힌 뒤로는 Q 를 다시 열어야 게이트가 돌고, 그러면 진짜 src 가 먼저 운다 — 종료 코드로는 못 가른다.
    const present = (c.absent || []).filter((m) => out.includes(m))
    if (present.length) ok = false
    if (!ok) failures++
    lines.push(`${ok ? 'OK  ' : 'BAD '} ${c.id}  기대=${c.expect} 실제=${got}`)
    if (!ok) {
      if (missing.length) lines.push(`       메시지에 없음: ${missing.join(', ')}`)
      if (present.length) lines.push(`       메시지에 있으면 안 되는데 있음: ${present.join(', ')}`)
      for (const line of out.split('\n').filter((l) => l.trim().startsWith('-')).slice(0, 4)) {
        lines.push('       ' + line.trim())
      }
    }
    return lines
  } finally {
    dropDir(dir)
  }
}

async function runMeta(m) {
  const lines = []
  // **먼저 검사를 켠 채로 같은 주입이 실패하는지 본다** (감사 F114). 켜도 통과하면 `끄면 통과한다` 는 아무것도
  // 증명하지 못한다 — M1 이 그랬다. Q 가 다 닫힌 뒤로 그 주입(라우트 하나)은 검사 9 가 켜져 있어도 초록이었다.
  // `base` 는 두 실행 모두의 게이트에 먼저 건다 — 다른 검사가 같은 주입에 먼저 우는 것을 떼고, 켠 쪽이 대상 검사만으로
  // 실패하는지 본다(검사 29 와 낱 CR 메타, #154).
  const on = copyRepo()
  try {
    if (m.base) {
      try {
        edit(on, CHECKER, m.base)
      } catch (e) {
        throw new Error(`base 가 게이트를 바꾸지 못했다 — ${e.message}`)
      }
    }
    m.inject(on)
    if ((await run(on)).code === 0) {
      failures++
      lines.push(`BAD  ${m.id}  검사를 켠 채로도 주입이 통과한다 — 이 메타는 공허하다`)
      return lines
    }
  } catch (e) {
    failures++
    lines.push(`BAD  ${m.id}  ${e.message.startsWith('base ') ? '' : '주입 실패: '}${e.message}`)
    return lines
  } finally {
    dropDir(on)
  }
  const dir = copyRepo()
  try {
    // 검사를 끄는 것 자체가 실패하면(문구가 바뀌었으면) 조용히 넘어가면 안 된다.
    if (m.base) edit(dir, CHECKER, m.base)
    edit(dir, CHECKER, m.disable)
    m.inject(dir)
    const { code, out } = await run(dir)
    const ok = code === 0
    if (!ok) failures++
    lines.push(`${ok ? 'OK  ' : 'BAD '} ${m.id}`)
    if (!ok) {
      lines.push('       검사를 껐는데도 실패한다 — 그 케이스는 다른 검사에 걸리고 있었다.')
      for (const line of out.split('\n').filter((l) => l.trim().startsWith('-')).slice(0, 3)) {
        lines.push('       ' + line.trim())
      }
    }
  } catch (e) {
    failures++
    lines.push(`BAD  ${m.id}  검사를 끄지 못했다: ${e.message}`)
  } finally {
    dropDir(dir)
  }
  return lines
}

// 대조군(`00`)이 먼저 혼자 돈다 — 깨졌으면 나머지는 돌리지 않는다.
const controls = CASES.filter((c) => c.id.startsWith('00'))
let controlBroken = false
for (const c of controls) {
  const lines = await runCase(c)
  console.log(lines.join('\n'))
  if (lines.controlBroken) {
    controlBroken = true
    break
  }
}
if (controlBroken) process.exit(1)
await inOrder(CASES.filter((c) => !c.id.startsWith('00')), runCase)
await inOrder(META, runMeta)
dropDir(BASE)
// 건너뛴 케이스는 끝난 차례로 모였다 — 요약 줄은 케이스 순서로 적는다.
const caseOrder = new Map(CASES.map((c, k) => [c.id.split(' ')[0], k]))
skipped.sort((a, b) => caseOrder.get(a) - caseOrder.get(b))

// `전부` 는 건너뛴 것이 없을 때만 쓴다. 건너뛴 것이 있으면 몇 종이 돌았는지와 무엇이 안 돌았는지를 같은 줄에 적는다 —
// evidence.mjs 가 옮기는 것은 이 한 줄이다.
const skipNote = skipped.length
  ? ` — SKIP ${skipped.length}종 (${skipped.join(', ')}): 이 머신에서 주입할 수 없어 돌지 않았다`
  : ''
console.log(
  failures === 0
    ? skipped.length
      ? `\n고장 주입 ${CASES.length}종 중 ${CASES.length - skipped.length}종 + 메타 ${META.length}종 기대와 일치${skipNote}`
      : `\n고장 주입 ${CASES.length}종 + 메타 ${META.length}종 전부 기대와 일치`
    : `\n불일치 ${failures}건${skipNote}`
)
process.exit(failures === 0 ? 0 : 1)

#!/usr/bin/env node
// Sillok 저장소 배치 검증.
// 이 레포가 자기 색인 계약(D9: docs/**, 루트 README*, adr/**)을 지키는지 검사한다.
// "색인 0건이 정상인지 버그인지" 를 가르는 기준선이다 — 여기가 **기대**다.
// ingest 가 실제로 무엇을 집는지(**실측**)는 scripts/check-index-parity.mjs 가 이 목록과 대조한다.
// 사용: node scripts/check-layout.mjs

import { readFileSync as readOpened, readdirSync, realpathSync, statSync, lstatSync, existsSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { join, dirname, relative, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const DOC_TYPES = ['adr', 'api', 'runbook', 'readme', 'schema', 'other']
const STATUSES = ['current', 'draft', 'superseded', 'stale']

// 검사 3 과 검사 12 가 같은 것을 반대 방향으로 본다. 파서를 두 벌 두면 갈라진다.
// GitHub 이 front matter 로 **인정하는 것**을 기준으로 잡는다 — 좁게 잡으면 검사 12 가
// "게이트는 통과하는데 첫 화면에는 표가 뜨는" 변형을 놓친다.
//   - 여는 울타리 뒤의 공백·탭: micromark 의 fenceOpen 은 `sequenceOpen *spaceOrTab` 다
//   - 선행 BOM: comrak 의 구분자는 BOM 을 허용한다
// 반대로 GitHub 도 거부하는 것(빈 첫 줄, 선행 공백, 네 줄표, `...` 닫기)은 여기서도 안 잡는다.
// 일부러 안 잡는 둘: CR 만 쓰는 줄끝(git 이 통과시키지 않는다)과 빈 front matter (`---\n---`).
// 둘 다 "게이트는 초록인데 첫 화면에 표가 뜨는" 부류가 아니다 — 빈 것은 표로 그릴 행이 없다.
const FRONT_MATTER = /^﻿?---[ \t]*\r?\n([\s\S]*?)\r?\n---/
// front matter 값의 주석을 뗀다 — 공백 뒤에 오는 첫 `#` 앞의 공백 줄부터 끝까지.
// 옛 정규식 `\s+#.*$` 은 `#` 없는 긴 공백에서 자리마다 다시 시도해 제곱 시간이었다 (실측: 공백 10만 칸에 5.9초).
// **ingest 의 `_cut_comment` 와 같은 규칙이다** — 파서는 둘이 같아야 한다 (D30 §7). 그래서 공백 판정도 파이썬의
// `str.isspace()` 와 같은 집합으로 맞춘다: JS 의 `\s` 는 U+FEFF 를 넣고 U+001C–U+001F·U+0085 를 뺀다.
// 옛 JS 정규식과는 `#` 뒤에 \r·U+2028·U+2029 가 올 때 달랐다 — JS 의 `.` 가 그것을 넘지 못해 자르지 않았다.
const isSpace = (c) => (c !== '﻿' && /\s/.test(c)) || /[\x1c-\x1f\x85]/.test(c)
function cutComment(value) {
  for (let i = 1; i < value.length; i++) {
    if (value[i] === '#' && isSpace(value[i - 1])) {
      let start = i - 1
      while (start > 0 && isSpace(value[start - 1])) start--
      return value.slice(0, start)
    }
  }
  return value
}
// 루트 README* — D9 색인 대상이면서 front matter 를 갖지 **않는** 유일한 부류다 (D29).
const isRootReadme = (p) => /^README[^/]*$/i.test(p)   // D9 경로 판정은 확장자·대소문자를 가리지 않는다

// D9 색인 대상. 값을 바꾸려면 adr/0001-v1-stack-decisions.md 를 먼저 고친다.
const INCLUDE = [
  (p) => p.startsWith('docs/'),
  isRootReadme,
  (p) => p.startsWith('adr/'),
]
// 색인되면 안 되는 것. 에이전트 도구 설정이지 프로젝트 지식이 아니다.
const MUST_EXCLUDE = ['AGENTS.md', 'CLAUDE.md']
const basename = (p) => p.slice(p.lastIndexOf('/') + 1)

const problems = []
const fail = (m) => problems.push(m)

const rel = (p) => relative(ROOT, p).split(sep).join('/')
// **모든 읽기가 지나는 문 하나다.** FIFO·소켓·장치는 열지 않는다 (D70 ①) — `open` 이 FIFO 에서 쓰는 쪽을
// 영영 기다린다. walk 만 거르면 이름으로 여는 고정 경로(README·plan·ADR·SKILL …)가 남아
// `mkfifo README.md` 하나에 게이트가 멈췄다 (2026-09-26 Grok 리뷰, 실측 exit 124).
// `statSync` 는 열지 않고 본다. 링크는 지금처럼 따라간다 — 멈추는 것은 링크가 아니라 FIFO 를 여는 것이다.
function readFileSync(path, encoding) {
  if (!statSync(path).isFile()) {
    fail(`${rel(path)} : 정규 파일이 아니다 — 열지 않는다 (D70)`)
    return ''
  }
  return readOpened(path, encoding)
}
// D47. ingest 의 _SKIP_DIRS 와 **같은 목록**이어야 한다. 정본은 ADR 이다 —
// 게이트는 JS 이고 ingest 는 파이썬이라 코드로 공유할 수 없다.
const SKIP_DIRS = new Set(['.git', 'node_modules', '.venv', 'venv', '__pycache__', '.pytest_cache'])
// **심볼릭 링크는 따라가지 않는다 (D30).** ingest 가 그것을 `symlink` 으로 건너뛰므로
// 게이트도 같이 건너뛰어야 두 walk 이 같은 집합을 본다 — 안 그러면 `.md` 링크 하나가
// 게이트에서는 색인 대상이고 ingest 에서는 skipped 다 (Grok 적대 리뷰가 잡았다).
const symlinked = []
// FIFO·소켓·장치는 **읽지 않는다** — `readFileSync` 가 FIFO 에서 쓰는 쪽을 영영 기다렸다.
// ingest 는 이것을 `not-regular` 로 건너뛴다 (D70). 같은 사유로 출력한다.
const irregular = []
// 서브모듈(`.git` 을 품은 디렉터리)은 커밋 트리에서 모드 `160000` 이다 — ingest 는 그 아래를 읽지 않고 `submodule` 로 건너뛴다 (D88 ②).
// 게이트도 내려가지 않는다. 뿌리 자신의 `.git` 은 SKIP_DIRS 가 이미 거른다.
const submodules = []
function walk(dir, acc = []) {
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    if (SKIP_DIRS.has(e.name)) continue
    const p = join(dir, e.name)
    if (e.isSymbolicLink()) {
      symlinked.push(p)
      continue
    }
    if (e.isDirectory() && existsSync(join(p, '.git'))) submodules.push(p)
    else if (e.isDirectory()) walk(p, acc)
    else if (e.isFile()) acc.push(p)
    else irregular.push(p)
  }
  return acc
}

const all = walk(ROOT).map(rel)
const md = all.filter((p) => p.endsWith('.md'))
const indexed = md.filter((p) => INCLUDE.some((f) => f(p))).sort()

// 1. 색인 대상이 비어 있지 않은가 — 이전 배치의 실제 실패 모드다.
if (indexed.length === 0) fail('색인 대상이 0개다. D9 패턴에 걸리는 문서가 없다.')

// 2. 색인되면 안 되는 파일이 걸리지 않는가
for (const x of MUST_EXCLUDE) {
  if (!existsSync(join(ROOT, x))) fail(`${x} 가 없다.`)
  // 경로가 어디든, 이름이 같으면 색인되면 안 된다 (docs/CLAUDE.md 같은 사본 포함)
  for (const p of indexed) {
    if (basename(p) === x) fail(`${p} 는 색인 대상이 아니어야 하는데 D9 패턴에 걸렸다.`)
  }
}

// 3. 색인 대상 전부 front matter 를 갖고 값이 taxonomy 안에 있는가
//    루트 README* 만 예외다 — GitHub 이 최상단에 표로 렌더한다 (D29).
//    유도 규칙(경로 → readme/current/null, 첫 H1 → title)은 ingest 가 소유한다. 여기서 복제해
//    분포를 채우지 않는다 — 같은 규칙이 두 벌이면 그것이 곧 낡는 사본이다. 대신 면제 목록을 출력한다.
//    반대 방향(README 에 front matter 가 되살아나는 것)은 검사 12 가 본다.
const seen = { doc_type: {}, status: {} }
for (const p of indexed) {
  if (isRootReadme(p)) continue
  const s = readFileSync(join(ROOT, p), 'utf8')
  const m = s.match(FRONT_MATTER)
  if (!m) { fail(`${p} : front matter 없음`); continue }
  const fm = Object.fromEntries(
    m[1].split(/\r?\n/).filter((l) => l.includes(':'))
      .map((l) => [l.slice(0, l.indexOf(':')).trim(), cutComment(l.slice(l.indexOf(':') + 1)).trim()])
  )
  for (const k of ['title', 'doc_type', 'status']) if (!fm[k]) fail(`${p} : front matter 에 ${k} 없음`)
  if (!('module' in fm)) fail(`${p} : front matter 에 module 키 없음 (값은 null 가능)`)
  if (fm.doc_type && !DOC_TYPES.includes(fm.doc_type)) fail(`${p} : doc_type "${fm.doc_type}" 이 taxonomy 밖 (${DOC_TYPES.join('|')})`)
  if (fm.status && !STATUSES.includes(fm.status)) fail(`${p} : status "${fm.status}" 가 enum 밖 (${STATUSES.join('|')})`)
  if (fm.doc_type) seen.doc_type[fm.doc_type] = (seen.doc_type[fm.doc_type] || 0) + 1
  if (fm.status) seen.status[fm.status] = (seen.status[fm.status] || 0) + 1
}

// 검사 4(상대 링크)·5(도달성)는 블록 파서 뒤에서 돈다 — 링크 색인(linkIndex)이 scanBlocks 의 문단·펜스 경계를 쓴다.

// 6. 구 파일명 잔존 참조
for (const p of md) {
  const s = readFileSync(join(ROOT, p), 'utf8')
  for (const k of ['00-README', '01-SPEC', '02-STORAGE-RULES', '03-DATA-MODEL', '04-SERVICE-AND-MCP', '05-OPEN-DECISIONS']) {
    if (s.includes(k)) fail(`${p} : 구 파일명 "${k}" 잔존 참조`)
  }
}

// 7. 존재하지 않는 Q 번호를 가리키는 참조가 없는가.
//    전체 집합을 "Q1-QN" 으로 인용하면 Q 를 추가할 때마다 조용히 낡으므로,
//    전체 인용은 문서에서 없앴다. 남은 것은 Q1-Q5 같은 안정적인 부분집합 참조뿐이며
//    여기서는 그것들이 실재하는 Q 를 가리키는지만 본다.
const oqPath = 'docs/open-questions.md'
if (existsSync(join(ROOT, oqPath))) {
  const oq = readFileSync(join(ROOT, oqPath), 'utf8')
  const defined = new Set([...oq.matchAll(/\*\*Q(\d+)\./g)].map((m) => Number(m[1])))
  if (defined.size === 0) fail(`${oqPath} : Q 항목을 하나도 찾지 못했다.`)
  else {
    const maxQ = Math.max(...defined)
    for (let i = 1; i <= maxQ; i++) if (!defined.has(i)) fail(`${oqPath} : Q${i} 이 빠져 번호가 연속되지 않는다.`)
    for (const p of md) {
      const body = readFileSync(join(ROOT, p), 'utf8')
      for (const m of body.matchAll(/\bQ(\d+)\b/g)) {
        const n = Number(m[1])
        if (!defined.has(n)) fail(`${p} : 존재하지 않는 ${m[0]} 을 참조한다 (${oqPath} 는 Q1..Q${maxQ}).`)
      }
    }
  }
}

// 8. 머지되면 의미를 잃는 지시어.
//    diff 안에서만 해석되는 말은 머지된 뒤 어느 변경인지 가리키지 못한다.
//    실제 사고: Q25 는 #2 에서 작성되며 "이 PR" 이라 썼는데 그 작업은 #1(bfc047c) 의 것이었다.
//    머지 후에도 유효한 참조(커밋 해시, 날짜, PR 번호)로 고정한다.
//    코드 스팬·코드 블록은 제외한다. 규칙 자체를 인용하려면 그 표현을 적어야 하고,
//    백틱으로 감싼 인용까지 잡으면 이 검사를 문서화하는 순간 자기 자신을 잡는다.
//
//    조사가 붙는 자리(은/는/에서/의)까지 열거하면 반드시 빠지는 게 생기므로 어간만 본다.
//    "이 작업" 류는 일반 문장에서도 흔해 넣지 않았다 — 여기서 잡으려는 건 PR·커밋 참조다.
const DEICTIC = [
  '이 PR', '이번 PR', '본 PR', '해당 PR', '현재 PR', '이 MR',
  '이 커밋', '이번 커밋', '본 커밋', '해당 커밋', '현재 커밋',
  '이 변경', '이번 변경', '본 변경', '해당 변경',
  '이 브랜치', '이번 브랜치', '본 브랜치',
  '이 패치', '이번 패치',
]

// 펜스를 정규식으로 짝지으면 열린 펜스 하나가 다음 펜스까지의 본문을 통째로 먹어
// 그 사이의 위반이 사라진다(false negative). 줄 단위로 상태를 추적하고,
// 닫히지 않은 펜스는 그 자체를 결함으로 보고한다. ~~~ 펜스도 같이 처리된다.
// 펜스 한 줄 판정 — stripCode(검사 8 등)와 fencedLines(검사 24)가 같이 쓴다. CommonMark 대로:
//   여는 줄 = 백틱·물결 셋 이상(백틱 펜스의 정보 문자열에는 백틱이 없다).
//   닫는 줄 = 여는 펜스와 같은 문자, 같거나 긴 길이, **뒤가 공백뿐.**
// 길이를 무시하면 ```` 로 연 블록이 안쪽 예시의 ``` 에 닫혀 그 뒤가 산문으로 샌다.
// 뒤에 글이 붙은 줄(```` ``` 끝 ````)을 닫는 줄로 보면 거꾸로 그 뒤 산문이 펜스로 숨는다 (2026-12-09 리뷰, 하네스 140).
// 돌려주는 값: { fence: 다음 상태, mark: 이 줄이 펜스 줄인가(여는·닫는 줄) }
function fenceStep(fence, rawLine) {
  const line = rawLine.replace(/\r$/, '')
  if (fence === null) {
    // 물결 줄기는 앞보기 잡기로 한 번에 먹는다(`(?=(~{3,}))\2`, 되물리지 않음) — 뒤 글이 넘지 못하는 낱 CR 이 뒤에 오면 줄기를 한 칸씩
    // 되물려 그때마다 다시 훑어, 긴 물결 줄기에서 제곱 시간이었다(물결 8만 칸에 게이트 107초, 하네스 154i). 짧은 줄기도 같은 뒤를 넘어야
    // 해 답은 같다. 뒤 글은 `.` 가 아니라 `[^\n\r]` 다 — U+2028 · U+2029 는 GitHub 에서 줄 끝이 아닌 글자인데 `.` 가 넘지 못해, 정보
    // 문자열에 그것이 든 펜스를 펜스로 보지 않고 그 닫는 줄을 여는 줄로 읽어 뒤 글을 숨겼다(P11, 하네스 154zd)
    const m = /^ {0,3}(?:(`{3,})[^`]*|(?=(~{3,}))\2[^\n\r]*)$/.exec(line)
    if (!m) return { fence, mark: false }
    const run = m[1] ?? m[2]
    return { fence: { marker: run[0], len: run.length }, mark: true }
  }
  const m = /^ {0,3}(`{3,}|~{3,})[ \t]*$/.exec(line)
  if (m && m[1][0] === fence.marker && m[1].length >= fence.len) return { fence: null, mark: true }
  return { fence, mark: false }
}

// 한 줄의 코드 스팬 구간 [시작, 끝). CommonMark 대로 백틱 N 개로 열고 **정확히 N 개**의 다음 백틱 줄로 닫는다 —
// 그래서 `` `plan.md` §7 `` 처럼 안에 백틱을 품을 수 있다. 닫는 줄이 없는 백틱은 글자다.
// 스팬 **밖의** 역슬래시는 다음 글자를 글자로 만든다 — 이스케이프한 백틱은 스팬을 열지 않는다(하네스 124k·138).
// 스팬 **안의** 역슬래시는 글자다. 백틱 하나짜리만 보던 판은 132b 를, 이스케이프를 모르던 판은 138 을 놓쳤다.
// 헤딩 글·outsideSpans·링크 색인(linkIndex)이 쓴다 — 색인은 한 줄이 아니라 문단 하나를 넘긴다(줄을 건너는 스팬, 146c).
function codeSpans(line) {
  const spans = []
  const runAt = (k) => {
    let n = 0
    while (line[k + n] === '`') n++
    return n
  }
  let i = 0
  while (i < line.length) {
    if (line[i] === '\\') {
      i += 2
      continue
    }
    if (line[i] !== '`') {
      i++
      continue
    }
    const n = runAt(i)
    let close = -1
    for (let j = i + n; j < line.length; ) {
      if (line[j] !== '`') {
        j++
        continue
      }
      const k = runAt(j)
      if (k === n) {
        close = j
        break
      }
      j += k
    }
    if (close < 0) {
      i += n
      continue
    }
    spans.push([i, close + n])
    i = close + n
  }
  return spans
}
const outsideSpans = (line) => {
  let out = ''
  let from = 0
  for (const [a, b] of codeSpans(line)) {
    out += line.slice(from, a)
    from = b
  }
  return out + line.slice(from)
}


// ---- 블록 판정 — stripCode(검사 8·10 등)와 검사 23·24 가 같이 쓴다 ----
// 줄마다 펜스 안인지 · HTML 블록 안인지 · 문단 글인지를 CommonMark 차례대로 **한 번에** 가른다. 따로 가르면
// HTML 블록 안의 ``` 를 펜스로 읽어 뒤의 헤딩·산문이 숨는다 (2026-12-09 재리뷰, 하네스 129k·140d).
// 컨테이너(목록·인용)는 scanBlocks 머리말에 적은 만큼만 본다 — 그 밖에서 블록이 갈리는 꼴은 headingsOf 가 모르는 꼴로 센다.
//
// HTML 블록 일곱 꼴. 1–5 는 끝 표시가 든 줄에서, 6·7 은 빈 줄에서 끝난다. 7 은 문단을 끊지 못한다.
// 6 꼴의 태그 목록은 GitHub(cmark-gfm)을 따른다 — CommonMark 최신판과 달리 `source` 가 있고 `search` 가 없다
// (2026-12-09 GitHub 렌더로 확인, 하네스 129i·129j). 블록 안의 줄은 마크다운이 아니다 — `##` 도 헤딩이 아니다.
const HTML_BLOCK_TAGS =
  'address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|dd|details|dialog|dir|div|dl|dt|' +
  'fieldset|figcaption|figure|footer|form|frame|frameset|h1|h2|h3|h4|h5|h6|head|header|hr|html|iframe|legend|li|link|' +
  'main|menu|menuitem|nav|noframes|ol|optgroup|option|p|param|section|source|summary|table|tbody|td|tfoot|th|thead|' +
  'title|tr|track|ul'
const HTML_BLOCK = [
  [/^ {0,3}<(?:script|pre|style|textarea)(?:[ \t\v\f\r>]|$)/i, /<\/(?:script|pre|style|textarea)>/i],
  [/^ {0,3}<!--/, /-->/],
  [/^ {0,3}<\?/, /\?>/],
  [/^ {0,3}<![A-Z]/, />/],   // 대문자만 — GitHub(cmark-gfm, spec 0.29)은 `<!x` · `<!doctype` 를 문단으로 그린다(2026-12-16 렌더, 하네스 151o · 151v)
  [/^ {0,3}<!\[CDATA\[/, /\]\]>/],
  [new RegExp(`^ {0,3}</?(?:${HTML_BLOCK_TAGS})(?:[ \\t\\v\\f\\r>]|/>|$)`, 'i'), null],
]
// 태그 안 공백은 스페이스 · 탭 · `\v` · `\f` · 줄바꿈뿐이다 — NBSP 는 글자다. 위 1 · 6 꼴과 7 꼴이 `\s` 로 보던 동안 `<div NBSP>` 를
// 블록 머리로 보아 앞 문단을 끊어 끊긴 링크를 놓쳤다 (2026-12-14 #120 Claude 리뷰어 31차 부류 탐색 MAJOR-4, 146l279–146l279f).
// 태그 뒤 줄 끝은 스페이스 · 탭 · `\f` 만 받는다(`\v` · NBSP 가 들면 문단 — GitHub 렌더). `\f` 를 받지 않던 동안 `<a>\f` 를 문단으로 보아
// 뒤 `[참고 §1` · `다](plan.md)` 를 확실히 이어 GitHub 이 블록 날글로 그리는 § 를 밝혔다 (2026-12-14 #120 Claude 리뷰어 32차 회귀 리뷰
// 발견 1, 146l281–146l281d. 2829086 부터 밝히고 main 은 운다)
const HTML_TYPE7 =
  /^ {0,3}(?:<[A-Za-z][A-Za-z0-9-]*(?:[ \t\v\f\r]+[A-Za-z_:][\w.:-]*(?:[ \t\v\f\r]*=[ \t\v\f\r]*(?:[^ \t\v\f\r\n"'=<>`]+|'[^']*'|"[^"]*"))?)*[ \t\v\f\r]*\/?>|<\/[A-Za-z][A-Za-z0-9-]*[ \t\v\f\r]*>)[ \t\f]*$/
const ATX_LINE = /^ {0,3}#{1,6}(?:[ \t]|$)/
const UNDERLINE = /^ {0,3}(?:=+|-+)[ \t]*$/
// 링크 참조 정의 한 줄(`[a]: /u`, 제목 선택). 각주 정의(`[^1]:`)는 컨테이너라 아니다. 이것만으로 된 문단은 문단이 아니다 —
// 뒤 `===` 는 글이고 `---` 는 수평선이다(GitHub). 밑줄로 받으면 뒤 들여 쓴 이음 줄을 코드로 숨겼다 (4차 리뷰, 144zzr).
// 넓게 잡아도 밑줄을 받지 않는 쪽이라 틀려도 경보 쪽이다. 여러 줄에 걸친 정의는 모른다(밑줄로 받는다 — 전과 같다)
// 이름 덩이는 루프로 읽는다 — 정규식 `(?:[^[\]\\]|\\.)+` 로 두던 동안 아주 긴 이름에서 V8 의 되추적 스택이 넘쳐 게이트가 RangeError 로
// 죽었다 (#151 1차 Claude — readDef 와 같은 부류, main 부터). `\` 뒤는 `.` 처럼 줄 끝 글자(\n · \r · U+2028 · U+2029)가 아니어야 한다
const LINK_REF_DEF_REST = /^(?:<[^<>]*>|\S+)(?:[ \t]+(?:"[^"]*"|'[^']*'|\([^()]*\)))?[ \t]*$/
function isLinkRefDef(s) {
  let i = 0
  while (s[i] === ' ' || s[i] === '\t') i++
  if (s[i] !== '[') return false
  if (s[i + 1] === '^') return false
  let k = i + 1
  for (; k < s.length && s[k] !== ']'; k++) {
    if (s[k] === '[') return false
    if (s[k] === '\\') {
      if (k + 1 >= s.length || '\n\r\u2028\u2029'.includes(s[k + 1])) return false
      k++
    }
  }
  if (k >= s.length || k === i + 1 || s[k + 1] !== ':') return false
  let j = k + 2
  while (s[j] === ' ' || s[j] === '\t') j++
  return LINK_REF_DEF_REST.test(s.slice(j))
}
const CONTAINER_MARKS = /^(?:[ \t]*(?:>[ \t]?|(?:[-*+]|\d{1,9}[.)])(?:[ \t]+|$)))*/
// CONTAINER_MARKS 의 표지 하나씩 — 아래 scanBlocks 끝의 걸음(sureDepth)이 제자리에서 걷는다. 묶음: 앞 공백 · `>` · 순서 표지의 수
const MARK_AT = /([ \t]*)(?:(>)[ \t]?|(?:[-*+]|(\d{1,9})[.)])(?:[ \t]+|$))/y
const REST_BLANK = /[ \t]*$/y
const THEMATIC = /^ {0,3}(?:(?:\*[ \t]*){3,}|(?:_[ \t]*){3,}|(?:-[ \t]*){3,})$/
const LIST_ITEM = /^ {0,3}(?:[-*+]|\d{1,9}[.)])(?:[ \t]|$)/
// 문단 안에서 새 블록을 여는 줄. 그 밖의 줄 — 들여 쓴 줄 · 1 이 아닌 번호 목록 · 7 꼴 태그 줄 — 은 문단을 잇는다
// (하네스 124j·129j). 펜스와 HTML 1–6 꼴도 문단을 끊지만 scanBlocks 가 따로 가른다.
// 각주 정의(`[^z]: `)도 끊는다 — 맨 문단 · 항목 · 인용 · 게으른 자리 어디서나 새 각주를 연다(GitHub 렌더). 모르던 동안 `[참고 §1` ·
// `[^z]: 다](plan.md)` 를 한 문단으로 확실히 이어 GitHub 이 끊는 링크 글 안 § 를 밝혔다 (2026-12-14 #120 Claude 리뷰어 29차 부류
// 탐색 C, 146l273i–146l273m. 2829086 부터 밝히고 main 은 운다)
// 표지 뒤 글은 스페이스 · 탭이 아닌 글자로 본다 — NBSP · `\v` 로 시작해도 빈 항목이 아니라 GitHub 은 앞 문단을 끊는다. `\S` 로 보던 동안
// `[참고 §1` · `- NBSP다](plan.md)` 를 한 문단으로 확실히 이어 GitHub 이 끊는 링크 글 안 § 를 밝혔다 (2026-12-14 #120 Claude 리뷰어 31차
// 부류 탐색 MAJOR-2, 146l277–146l277c. 9665df9 부터 밝히고 main 은 운다)
const interruptsParagraph = (l) =>
  ATX_LINE.test(l) || /^ {0,3}>/.test(l) || THEMATIC.test(l) ||
  /^ {0,3}[-*+][ \t]+[^ \t\r]/.test(l) || /^ {0,3}0*1[.)][ \t]+[^ \t\r]/.test(l) || FOOTNOTE_DEF.test(l)
// GFM 의 빈 줄 — 스페이스 · 탭만 든 줄이다(줄 끝 `\r` 은 CRLF 의 몫). JS `trim()` 은 NBSP · U+3000 · `\v` · `\f` 같은 글자까지 떼어
// 그 줄을 빈 줄로 보았다 — GitHub 은 그 줄을 글로 그린다. 빈 줄로 보던 동안 `[참고` · NBSP 줄 · `다](nope.md)` 에서 문단을 끊어 끊긴
// 링크를 놓치고, NBSP 줄에서 HTML 블록 · 표를 닫아 뒤 `[참고 §1` · `다](plan.md)` 를 확실한 문단으로 이어 § 를 밝혔다 (2026-12-14 #120
// Claude 리뷰어 31차 부류 탐색 MAJOR-1, 146l276–146l276l. 9665df9 부터 놓치고 main 은 잡는다). scanBlocks · linkIndex 의 빈 줄 판정은 다 이것을 쓴다
const isBlank = (l) => /^[ \t\r]*$/.test(l)
// 문단을 시작하는 줄 — 들여 쓴 코드 · 헤딩 · 인용 · 목록 · 수평선이 아닌 글 줄. `<b>` 로 시작하는 줄도(129h),
// 표가 아닌 `|` 로 시작하는 줄도(129o) 글이다. 표는 scanBlocks 가 먼저 가른다.
const startsParagraph = (l) =>
  !isBlank(l) && !/^( {4}|\t)/.test(l) && !ATX_LINE.test(l) && !/^ {0,3}>/.test(l) &&
  !LIST_ITEM.test(l) && !THEMATIC.test(l)
// 목록 항목 머리 — 들여쓰기 · 표지 · 표지 뒤 공백(1–4) · 내용. 내용이 시작하는 칸이 그 항목의 들여쓰기 폭이다.
const LIST_HEAD = /^( {0,3})([-*+]|\d{1,9}[.)])(?:([ \t]{1,4})([^\n\r]*))?$/
// LIST_HEAD 를 `s.slice(o)` 에 돌린 것과 같은 답을 자르지 않고 낸다 — 앞 공백 수 · 표지 길이 · 표지 끝 자리. 그 꼴의 `([^\n\r]*)$` 는
// 표지 뒤가 글 끝이거나 공백 · 탭이고, 그 뒤 어디에도 줄 끝 글자(\n · \r)가 없다는 뜻이다 — 그 글자의 마지막 자리(lastEnd, lastLineEnd 가
// 한 번 잰다)와 견준다. U+2028 · U+2029 는 GitHub 에서 글자다 — `.` 로 쓰던 동안 그것이 든 항목을 항목으로 보지 않아 항목 안 네 칸
// 들여 쓴 문단을 코드로 숨기고 인용 문단의 게으른 이음으로 읽었다(P11, 하네스 154ze · 154zg). scanBlocks 가 표지마다 남은 줄 끝까지 다시 훑던 동안 맨 표지 줄기(`1. 1. 1. …`)에서
// 제곱 시간이었다 (하네스 154w)
const LIST_MARK_AT = /( {0,3})([-*+]|\d{1,9}[.)])/y
const lastLineEnd = (s) => Math.max(s.lastIndexOf('\n'), s.lastIndexOf('\r'))
function listHeadAt(s, o, lastEnd) {
  LIST_MARK_AT.lastIndex = o
  const m = LIST_MARK_AT.exec(s)
  if (!m) return null
  const end = o + m[0].length
  if (end < s.length && s[end] !== ' ' && s[end] !== '\t') return null
  return lastEnd >= end ? null : { lead: m[1].length, mark: m[2].length, end }
}
// THEMATIC 를 `s.slice(o)` 에 돌린 것과 같은 답을 내려고, 정규식을 돌릴 수 있는 꼬리의 시작을 한 번 잰다 — 그 꼴은 끝까지 한 글자
// (`*` · `_` · `-`)와 공백 · 탭뿐이고 그 글자는 꼬리의 마지막 공백 아닌 글자다. 이 자리보다 앞에서 시작하면 그 글자도 공백 · 탭도 아닌
// 글자를 품어 맞지 않는다(Infinity 는 어느 꼬리도 맞지 않는다). 표지마다 THEMATIC 을 남은 줄에 다시 돌리던 동안 `- - - … x` 에서 제곱
// 시간이었다 (하네스 154w)
function thematicFrom(s) {
  let k = s.length
  while (k > 0 && (s[k - 1] === ' ' || s[k - 1] === '\t')) k--
  const c = s[k - 1]
  if (c !== '*' && c !== '_' && c !== '-') return Infinity
  while (k > 0 && (s[k - 1] === c || s[k - 1] === ' ' || s[k - 1] === '\t')) k--
  return k
}
// GFM 각주 정의 머리 — 네 칸 들여 쓴 줄을 담는 컨테이너다 (GitHub 렌더, 144 계열).
// 이름은 `]` · 공백 · 탭 · 줄바꿈이 아닌 글자다 — NBSP · `\v` · `\f` · U+3000 같은 JS `\s` 도 이름에 든다(GitHub 렌더). `\s` 를 빼던 동안
// `[참고 §1` · `[^a␣b]: 다](plan.md)` 를 한 문단으로 확실히 이어 GitHub 이 끊는 링크 글 안 § 를 밝히고, 그 각주 몸 칸(+4)을 몰라
// 게으른 `-|-` 를 구분 줄로 받아 끊긴 링크를 놓쳤다 (2026-12-14 #120 Claude 리뷰어 30차 부류 탐색 MAJOR-1 · 회귀 리뷰 발견 1,
// 146l274–146l274d. 맨 꼴은 2829086 부터, 항목 안 각주의 표 꼴은 8856664 부터 놓치고 main 은 잡는다). 아래 scanBlocks 의 각주 여는
// 고리도 이 이름을 쓴다
const FOOTNOTE_NAME = '\\[\\^[^\\] \\t\\r\\n]+\\]:'
// 각주 머리 하나 — 위 MARK_AT 과 같이 제자리에서 걷는다
const NOTE_AT = new RegExp(`([ \\t]*)${FOOTNOTE_NAME}[ \\t]*`, 'y')
const FOOTNOTE_DEF = new RegExp(`^ {0,3}${FOOTNOTE_NAME}`)
const FOOTNOTE_HEAD = new RegExp(`^ {0,3}${FOOTNOTE_NAME}[ \\t]*`)   // 머리와 그 뒤 공백 — 몸이 시작하는 자리
const FOOTNOTE_HEAD_AT = new RegExp(` {0,3}${FOOTNOTE_NAME}[ \\t]*`, 'y')   // 같은 꼴을 lastIndex 자리에서 — scanBlocks 의 표지 걸음
// GFM 표의 구분 줄 꼴 — 들여쓰기는 아래 delimRow 가 떼고 칸은 부르는 자리(tableHead)가 잰다.
// 칸 사이 공백은 GFM 의 spacechar 다 — 탭 밖에 `\v`·`\f` 도 든다. 공백·탭만 받던 동안 `[참고 §1` · `다](plan.md)` · `:-:` + 폼피드를
// 한 문단으로 확실히 이어 GitHub 이 표 머리로 끊는 링크 글 안 § 를 밝혔다 (2026-12-13 #120 Grok 27차 회귀 리뷰, 146l271 · 146l271b.
// 1차 리뷰 판부터 밝히고 main 은 운다)
// 끝 공백은 부르는 자리(delimRow)가 먼저 뗀다 — 꼴 끝에 `[ \t\v\f]*\|?[ \t\v\f]*$` 를 두던 동안 같은 글자를 받는 별표 둘이 이어져
// `|---` 뒤 긴 공백과 글자 하나에서 자리마다 다시 시도해 제곱 시간이 들었다(공백 5만 칸에 게이트 22초. #130 5차 Claude 리뷰 MINOR, 하네스 154a)
const TABLE_DELIM = /^\|?[ \t\v\f]*:?-+:?[ \t\v\f]*(?:\|[ \t\v\f]*:?-+:?[ \t\v\f]*)*\|?$/
// 끝의 공백(스페이스 · 탭 · `\v` · `\f`)을 뗀 판 — 정규식 `[ \t\v\f]+$` 는 공백 줄기 가운데의 자리마다 다시 시도해 제곱 시간이다
const trimEndSpace = (x) => {
  let k = x.length
  while (k > 0 && ' \t\v\f'.includes(x[k - 1])) k--
  return x.slice(0, k)
}
// 구분 줄 — `|` 나 `:` 가 든 것만. `---` · `-` 는 setext 밑줄이 먼저다. 한 칸 표는 `|` 없이 `:-:` · `-:` 로도 연다 — `|` 가 든 것만
// 보던 동안 `글 [참고 §1` · `다](plan.md) 를 본다.` · `:-:` 를 한 문단으로 확실히 이어 GitHub 이 표 머리로 끊는 링크 글 안 § 를 밝혔다
// (2026-12-13 #120 26차 표 격자, 146l268b · 146l268c. 1차 리뷰 판부터 밝히고 main 은 운다). 들여쓰기는 떼고 꼴만 본다 — 몸 칸을 모르는
// 흉내 문단(mayEnd · ghostQuote)에서는 들여 쓴 줄도 구분 줄일 수 있다. `|` 앞 공백을 세 칸까지만 받던 동안 `> > [^b]: [참고 §1` ·
// `> >     |-|` 와 `- > [^b]: [참고 §1` · `  >     |-|` 를 한 문단으로 확실히 이어 GitHub 이 각주 안 표 머리로 끊는 링크 글 안 § 를
// 밝혔다 (2026-12-13 #120 28차 각주 격자, 146l272j · 146l272k. 앞 꼴은 f86c8af 가, 뒤 꼴은 1차 리뷰 판부터 밝혔고 main 은 운다)
const delimRow = (x) => {
  const t = x.replace(/^[ \t]+/, '')
  return /[|:]/.test(t) && TABLE_DELIM.test(trimEndSpace(t))
}
const indentOf = (l) => /^[ \t]*/.exec(l)[0].replace(/\t/g, '    ').length
// 줄 머리 공백이 끝나는 칸 — 탭은 다음 4 의 배수 칸까지다. `indentOf` 는 탭을 늘 네 칸으로 세어 `  \t` 를 6 칸으로 본다.
const colsOf = (l, from = 0) => {
  let col = from
  for (const ch of /^[ \t]*/.exec(l)[0]) col = ch === '\t' ? col + 4 - (col % 4) : col + 1
  return col - from
}
// 줄 머리에서 k 칸을 뗀다 — 남는 머리 공백은 칸 수만큼 공백으로 편다. 공백만 떼면 탭으로 들여 쓴 하위 항목(`⇥- b`)과
// 항목 안 탭 문단을 항목의 몸으로 읽지 못해, 그 뒤 들여 쓴 줄을 코드로 숨겼다 (E 리뷰, GitHub 렌더 — 144 계열).
const stripCols = (l, k) => {
  const ws = /^[ \t]*/.exec(l)[0]
  return ' '.repeat(Math.max(colsOf(l) - k, 0)) + l.slice(ws.length)
}
// 인용 줄의 몸이 `>` 뒤 선택 공백 한 칸을 빼고 몇 칸 들여 쓰였나 — 탭은 `>` 다음 칸부터 센다 (`>⇥` 는 두 칸, GitHub 렌더).
const quoteIndent = (l) => {
  const m = /^( {0,3})>/.exec(l)
  const rest = l.slice(m[0].length)
  const cols = colsOf(rest, m[0].length)
  return /^[ \t]/.test(rest) ? cols - 1 : cols
}
// 항목 안 인용(`{ kind: 'quote', offset }`)의 몸 들여쓰기 — `quoteIndent` 와 같되 탭은 항목 칸을 더한 절대 칸으로 센다.
// 항목 칸을 뗀 줄로 재면 `  >⇥` 의 탭을 0열 인용의 탭으로 보아 두 칸 많게 세고 인용 문단을 코드로 숨겼다 (3차 리뷰, 144zzg)
const quoteIndentIn = (c, l) => {
  const s = inQuoteOf(c, l)
  const m = /^( {0,3})>/.exec(s)
  const rest = s.slice(m[0].length)
  const cols = colsOf(rest, (c.offset ?? 0) + m[0].length)
  return /^[ \t]/.test(rest) ? cols - 1 : cols
}
// 인용 줄의 몸 — `>` 와 그 뒤 선택 공백 한 칸을 뗀다. 머리 공백은 칸으로 세어 한 칸을 먹고 남은 칸을 공백으로 편다(base 는
// s 첫 글자의 절대 칸). `> ?` 로 떼면 `>⇥```` 의 펜스를 네 칸 들여 쓴 줄로 보아 열지도 닫지도 못했다 (3차 리뷰, 144zzk).
// 공백 뒤 탭(`> ⇥`)도 같다 — 탭을 남기면 그 칸을 잃어 `> ⇥> 글`(두 칸 들여 쓴 안쪽 인용)을 이음 글로 읽고 그 인용의 링크를
// 놓쳤다 (2026-12-12 #120 Claude 9차 리뷰 MAJOR-2 의 짝, 146l165b)
const afterQuote = (s, base = 0) => {
  const m = /^( {0,3})>/.exec(s)
  if (!m) return s
  const rest = s.slice(m[0].length)
  const ws = /^[ \t]*/.exec(rest)[0]
  return ' '.repeat(Math.max(colsOf(rest, base + m[0].length) - 1, 0)) + rest.slice(ws.length)
}
// 표 줄의 칸 수 — 양끝 `|` 를 떼고 이스케이프하지 않은 `|` 로 가른다. 코드 스팬 안의 `|` 도 칸을 가른다 (GFM, 129y).
// 줄 앞뒤는 스페이스 · 탭만 뗀다. 마지막 `|` 바로 뒤의 `\v` · `\f` 는 그 `|` 의 몫이다(cmark-gfm 의 칸 끝 = `|` 와 뒤 spacechar) —
// `a|b|\v` 는 칸 둘이고 `\v` 만 든 행은 칸 하나다(GitHub 렌더). `trim()` 으로 떼던 동안 NBSP 칸을 지워 `NBSP|a` 를 칸 하나로 보아 표
// 머리를 놓쳐 § 를 밝히고, `a|b|NBSP` 를 칸 둘로 보아 표로 끊어 끊긴 링크를 놓쳤다 (2026-12-14 #120 Claude 리뷰어 31차 부류 탐색 MAJOR-3,
// 146l278–146l278e)
const cellCount = (l) => {
  // 끝 공백은 뒤에서 센다 — `/[ \t\r]+$/` 는 긴 공백 뒤에 글자가 오면 자리마다 다시 시도해 제곱 시간이라, 칸 사이에 긴 공백을 둔 표 머리에서
  // 게이트가 멈췄다(4차 Claude 리뷰 MINOR-C — main 도 맨 위 표에서 멈춘다)
  let t = l.replace(/^[ \t]+/, '')
  let e = t.length
  while (e > 0 && (t[e - 1] === ' ' || t[e - 1] === '\t' || t[e - 1] === '\r')) e--
  t = t.slice(0, e).replace(/(?<!\\)\|[ \t\v\f]+$/, '|')
  if (t.startsWith('|')) t = t.slice(1)
  if (t === '') return 0   // `|` 하나는 칸이 없다 — 표 머리가 아니다. `| |`·`||` 는 빈 칸 하나다 (GitHub 렌더, 143 계열)
  if (t.endsWith('|')) t = t.slice(0, -1)   // 끝이 이스케이프한 `\|` 여도 떼어 낸 몫은 칸을 가르지 않는다
  return t.split(/(?<!\\)\|/).length
}
// 컨테이너 — `{ kind: 'list', offset }` 이면 그만큼 들여 쓴 줄이, `{ kind: 'quote' }` 이면 `>` 로 시작한 줄이 그 안이다.
// `{ kind: 'quote', offset }` 은 목록 항목 안의 인용(`- > 인용`)이다 — 항목 칸만큼 들여 쓴 뒤 `>` 로 시작한 줄이 그 안이다.
// 몸 칸은 절대 칸으로 잰다 — `indentOf` 는 탭을 늘 네 칸으로 세어 `  ⇥>` 를 여섯 칸으로 본다 (재리뷰, 144zz)
const inQuoteOf = (c, l) => (c.offset ? (colsOf(l) >= c.offset ? stripCols(l, c.offset) : null) : l)
const fitsIn = (c, l) => {
  if (!c) return true
  if (c.kind === 'list') return colsOf(l) >= c.offset   // 절대 칸 — `  ⇥` 는 네 칸이다 (재리뷰, 144zzd)
  const q = inQuoteOf(c, l)
  return q !== null && /^ {0,3}>/.test(q)
}
const bodyIn = (c, l) =>
  // 몸 칸 밖의 줄(HTML 블록 뒤 빈 줄 등)은 빈 몸이다 — null 에서 죽었다 (재리뷰, 144zy)
  !c ? l : c.kind === 'list' ? stripCols(l, c.offset) : afterQuote(inQuoteOf(c, l) ?? '', c.offset ?? 0)
// 인용 컨테이너 c 의 몸이 그 줄에서 시작하는 칸 — c 의 칸(offset) 이후 첫 `>` 다음 칸, 뒤에 공백·탭이 있으면 선택 공백 한 칸 더.
// 표지를 세 칸까지 들여 쓰면 몸도 그만큼 옮긴다(GitHub 은 항목 몸 칸을 이 칸부터 센다). 줄 머리가 바깥 항목 표지인 줄(`- > 글`)도
// 같다 — 머리 공백만 보던 시안은 그 줄에서 0 을 내 바깥 목록 안 씨 칸을 틀리게 쟀다(146l227)
const quoteBodyCol = (c, l) => {
  const o = c.offset ?? 0
  let col = 0
  for (let k = 0; k < l.length; k++) {
    if (l[k] === '>' && col >= o) return col + 1 + (/[ \t]/.test(l[k + 1] ?? '') ? 1 : 0)
    col = l[k] === '\t' ? col + 4 - (col % 4) : col + 1
  }
  return 0
}
// HTML 블록 시작. 문단 안이면 7 꼴은 시작이 아니다.
const htmlStart = (l, inParagraph) => {
  const t = HTML_BLOCK.findIndex(([re]) => re.test(l))
  if (t >= 0) return { type: t + 1, end: HTML_BLOCK[t][1] }
  return !inParagraph && HTML_TYPE7.test(l) ? { type: 7, end: null } : null
}
// 컨테이너 밖 줄이 새 블록인가 — 아니면 컨테이너 안 문단을 게으르게 잇는다. 각주 정의도 새 블록이다(위 interruptsParagraph, 146l273l)
const isBlockStart = (l) =>
  ATX_LINE.test(l) || /^ {0,3}>/.test(l) || THEMATIC.test(l) || LIST_HEAD.test(l) ||
  fenceStep(null, l).mark || Boolean(htmlStart(l, false)) || FOOTNOTE_DEF.test(l)
// 돌려주는 값 (줄마다): fence(펜스 줄·펜스 안) · html(HTML 블록 꼴 1–7, 아니면 0) · para(문단 글 줄) ·
// setext(setext 밑줄이면 그 문단 첫 줄 번호 + 1, 아니면 0) · listCtx(목록 맥락 안인가) · paraId · literal(링크 색인용,
// 아래 선언에 적었다) · 그리고 unclosed.
// 펜스는 목록 항목 안의 것도 가른다 — 가장 안쪽 항목의 들여쓰기를 뗀 몸으로 열고 닫고, 항목이 끝나면 같이 닫힌다(142 계열).
// 인용 안의 펜스와 들여 쓴 코드는 한 겹까지 본다 — `>` 없는 줄이나 빈 줄에서 인용과 같이 끝난다. 그 밖의 블록은
// **컨테이너를 한 겹까지 본다** (2026-12-09 3차 리뷰). 목록 항목·인용에서 시작한 문단과 HTML 블록은 그 컨테이너에
// 맞는 줄로만 이어진다 — 맞지 않는 줄이 오면 HTML 블록은 닫히고, 문단은 글 줄이면 게으르게 잇고 새 블록이면 끊긴다.
// 그래서 목록 문단 뒤 0열의 태그 줄은 HTML 블록을 연다(129n). 두 겹 이상은 headingsOf 가 모르는 꼴로 센다(129p).
// **들여 쓴 코드는 아는 자리에서만 연다.** 두 겹째 컨테이너(`> - 항목`·`- > 인용`·`> > 인용`)의 몸은 열린 문단으로 치고,
// 항목 안의 인용(`- > …`, 항목 몸에서 0–3 칸 들여 쓴 `>`)은 그 항목 칸을 아는 인용(`{ kind: 'quote', offset }`)이다 —
// 첫 줄이 글이면 뒤의 `>` 줄이 그 문단을 잇고, 펜스면 펜스다. 인용 몸이 목록 항목이면 그 뒤에서 펜스를 열지 않는다.
// 인용 안에서 목록을 본 뒤에는 인용 안 들여 쓴 줄을 코드로 읽지 않는다 — 틀려도 경보 쪽으로만 틀린다 (E 리뷰, 144 계열).
// 목록 항목 줄의 글이 맨 문단인가 — 표지 뒤 다섯 칸 미만이고, 다시 인용·항목(startsParagraph 가 뺀다)·펜스·HTML 이 아니다. 몸을 모르는 컨테이너의
// 항목(`> - 글`)에 붙는 이음 줄이 반드시 그 문단의 이음인지 가른다 (146l75 · 아니면 approx — 146l80)
const plainItem = (l) => {
  const m = LIST_ITEM.exec(l)
  const mk = m[0].replace(/[ \t]$/, '').length
  const body = l.slice(mk).replace(/^[ \t]+/, '')
  return colsOf(l.slice(mk), mk) < 5 && startsParagraph(body) && !fenceStep(null, body).mark && !htmlStart(body, false)
}
// 인용 안 항목 줄의 몸이 그 줄에서 끝나지 않는 HTML 블록을 여는가 — 그 블록은 항목 몸 칸 이상의 줄을 빈 줄까지 날글로 삼킨다
// (아래 scanBlocks 의 qHtml). 항목 표지 하나만 뗀다 — 겹친 항목 · 각주 몸의 블록은 인용 몸 네 칸 이상이라 그 줄은 이미 흉내 문단으로
// 연다(인용 안 목록 뒤 qList 의 네 칸 갈래). 더 떼던 시안의 조각은 돌연변이 시험에 걸리지 않았다 (2026-12-14 #120 31차 고침).
// 몸이 인용이면 그 표지들도 뗀다 — 블록은 그 인용 안에 열리고 뒤 줄(`>   >`)도 항목 몸 칸 이상이다. 떼지 않던 동안 `> - > <textarea>`
// 뒤 `>   >` · `>   > [참고 §1` 을 확실한 문단으로 이어 GitHub 이 블록 날글로 그리는 § 를 밝혔다 (2026-12-14 #120 Claude 리뷰어 32차
// 부류 탐색 MAJOR-2, 146l283–146l283c. f86c8af 부터 밝히고 main 은 운다)
// 돌려주는 값은 그 블록(끝 표시 end 를 든다)이거나 null 이다
const itemHtml = (l) => {
  const b = l.replace(/^[ \t]+/, '').replace(LIST_ITEM, '').replace(/^[ \t]+/, '').replace(/^(?: {0,3}>[ \t]?)+/, '')
  const h = htmlStart(b, false)
  return h && !h.end?.test(b) ? h : null
}
// 흉내 표 등의 뒤를 잇다가 멈추는 줄 — 아래 scanBlocks 의 runs. 문단을 끊는 목록 줄(글 있는 `-`·`1.`)도 멈춘다 — 표였든
// 문단이었든 새 블록이다. 멈추지 않던 동안 그 뒤 목록 문단의 링크로 밝힌 § 가 헛경보였다 (2026-12-12 #120 Grok 9차 리뷰 MINOR, 146l164)
const runEnds = (l) => {
  const x = l.replace(/^(?: {0,3}>[ \t]?)+/, '')
  if (colsOf(x) >= 4) return false
  const t = x.replace(/^[ \t]+/, '')
  return interruptsParagraph(t) || !!fenceStep(null, t).mark || !!htmlStart(t, true)
}
// 인용 표지를 칸으로 뗀 몸과 표지 수 — afterQuote 를 표지마다 되풀이한다(남는 머리 공백은 칸 수만큼 공백으로 편다). 줄 끝 `\r` 도
// 뗀다 — 두면 `<a>\r` 을 HTML 블록으로 보지 못해 CRLF 파일에서만 거짓 초록이 났다 (2026-12-12 #120 Claude 10차 리뷰 MAJOR-1, 146l163r)
const quoteSplit = (l) => {
  let s = l.replace(/\r$/, '')
  let base = 0
  let depth = 0
  for (let m; (m = /^( {0,3})>/.exec(s)); depth++) {
    const sp = /^[ \t]/.test(s.slice(m[0].length))
    s = afterQuote(s, base)
    base += m[0].length + (sp ? 1 : 0)
  }
  return { body: s, depth }
}
const quoteBody = (l) => quoteSplit(l).body
// 그 줄(인용 표지를 칸으로 뗀 몸)이 HTML 블록을 열고 그 줄에서 닫지 않는가 — 6·7 꼴은 빈 줄에서만 닫힌다. 네 칸 들여 쓴 몸은
// HTML_BLOCK·HTML_TYPE7 의 머리(공백 셋까지)가 받지 않는다. 글자로 떼던 동안 `> > > ⇥<div>`(탭이 두 칸)의 탭이 남아 그 머리를
// 놓쳤다 (2026-12-12 #120 Grok 10차 리뷰 MAJOR-1, 146l173)
// loose — 몸의 머리 공백을 다 뗀다. 항목 몸 칸을 모르는 approx 줄에서 쓴다 — 인용 안 항목 몸으로 들여 쓴 `>      <div>` 는 인용
// 몸으로는 다섯 칸(코드)이지만 항목 몸으로는 세 칸이라 HTML 블록이다. 몸 칸을 모르니 HTML 로 본다 — 틀려도 경보 쪽이다
// (2026-12-12 #120 Claude 11차 리뷰 MAJOR-6, 146l192)
// 줄 머리의 공백과 `>` 를 다 뗀 몸 — 위 loose 가 쓴다. 표지 앞 들여쓰기도 뗀다 — 원 줄을 `^ {0,3}>` 로 보던 동안 바깥 항목 몸으로
// 네 칸 들여 쓴 approx 줄 `    > <a>` 의 HTML 을 몰라 뒤 줄을 확실히 잇고 링크 글 안 § 를 밝혔다 (2026-12-13 #120 Claude 리뷰어 23차
// 부류 탐색 B · B′, 146l248 · 146l248b. main 은 운다)
const looseBody = (l) => {
  let x = l.replace(/\r$/, '')
  for (;;) {
    x = x.replace(/^[ \t]+/, '')
    if (!x.startsWith('>')) return x
    x = x.slice(1)
  }
}
// 돌려주는 값은 그 블록(끝 표시 end 를 든다)이거나 null 이다 — 아래 scanBlocks 의 runs 가 끝 표시를 본다
const opensHtml = (l, loose = false) => {
  const x = loose ? looseBody(l) : quoteBody(l)
  const h = htmlStart(x, false)
  return h && !h.end?.test(x) ? h : null
}
// 줄 머리의 인용 표지들(s 는 `>` 로 시작, col 은 그 `>` 의 칸) — 표지 뒤 한 칸은 표지 몫이고, 다음 `>` 가 그 뒤 세 칸 들여쓰기
// 안이면 그것도 표지다. 칸으로 센다(탭은 다음 4 의 배수 칸까지). 글자로 세던 동안 `> > ⇥> 글` 의 `⇥>`(둘째 표지 뒤 공백·탭이
// 표지 몫 한 칸 + 들여쓰기 네 칸)를 표지로 세어 앞 문단의 이음 글을 새 인용으로 열었다 (2026-12-12 #120 Claude 9차 리뷰 MAJOR-2,
// 146l165). 돌려주는 것은 표지들과 마지막 표지 뒤 한 글자(공백·탭)다 — 아래 정규식 꼴과 같다
const quoteMarks = (s, col) => {
  let i = 0
  let len = 0
  while (s[i] === '>') {
    i++
    col++
    len = s[i] === ' ' || s[i] === '\t' ? i + 1 : i
    let pad = -1   // 표지 몫 한 칸을 뺀 들여쓰기
    let k = i
    for (; s[k] === ' ' || s[k] === '\t'; k++) {
      const w = s[k] === '\t' ? 4 - (col % 4) : 1
      pad += w
      col += w
    }
    if (s[k] !== '>' || pad > 3) break
    i = k
  }
  return s.slice(0, len)
}
// 줄 머리 글자들이 끝나는 칸 — 탭은 다음 4 의 배수 칸까지
const colAt = (s) => {
  let col = 0
  for (const ch of s) col = ch === '\t' ? col + 4 - (col % 4) : col + 1
  return col
}
// 표지 글(s, 줄의 lead 칸부터)의 `>` 마다 그 칸 — 표지마다 줄 머리부터 colAt 을 다시 세던 동안 `>` 줄기 한 줄에서 제곱 시간이라
// 게이트가 멈췄다(#131 이 남긴 S1 · 같은 꼴의 deepGhost). 한 번 걸으며 센다. 칸은 UTF-16 단위로 센다 — 표지 글은 `>` · 공백 · 탭뿐이라 colAt 과 같다
const marksCols = (s, lead) => {
  const out = []
  let col = lead
  for (let k = 0; k < s.length; k++) {
    if (s[k] === '>') out.push(col)
    col = s[k] === '\t' ? col + 4 - (col % 4) : col + 1
  }
  return out
}
function scanBlocks(lines, start = 0) {
  const n = lines.length
  const fence = new Array(n).fill(false)
  const html = new Array(n).fill(0)
  const para = new Array(n).fill(false)
  const setext = new Array(n).fill(0)
  const listCtx = new Array(n).fill(false)
  // 링크 색인(linkIndex)이 쓰는 둘 — 위의 판정은 바꾸지 않는다. paraId 는 문단마다 하나의 번호(문단 밖 0, 두 겹째 컨테이너의
  // 문단도 센다), literal 은 글자 그대로인 줄(펜스·들여 쓴 코드·HTML 블록)이다.
  const paraId = new Array(n).fill(0)
  const literal = new Array(n).fill(false)
  // hblock — HTML 블록마다 하나의 번호(블록 밖 0). 흉내(ghost) 블록도 센다. 위 판정에는 쓰지 않는다 — 검사 27 이 주석이 그 블록
  // 안에서 닫히는지 본다
  const hblock = new Array(n).fill(0)
  // rowOf(돌려줄 때 row) — 표의 머리 · 구분 줄 · 행이면 그 표 머리의 칸 수(밖 0). 흉내 표의 줄도 센다. 위 판정에는 쓰지 않는다 — 링크 색인의 셋째
  // 읽기(G)가 칸마다 따로 읽고 머리보다 많은 칸을 버린다(linkIndex 의 읽기 G)
  const rowOf = new Array(n).fill(0)
  let rowCols = 0
  let hid = 0
  // approx — 그 줄을 앞 줄의 문단에 이은 것이 흉내라 GitHub 과 다를 수 있다(아래 ghostQuote). 링크 색인이 그 줄을 건너는
  // 링크로는 § 를 밝히지 않는다 — 끊긴 링크 쪽은 이은 채로 본다.
  const approx = new Array(n).fill(false)
  // 항목 기억이 연 펜스 안이라고 아는 몸 안 줄(readGhostQuote 의 lit 갈래) — 그 줄의 펜스 표지는 그 펜스를 닫는 줄이거나 펜스 안
  // 글이다. 아래 펜스 runs 는 이 줄에서 시작하지 않는다
  const ghostFenced = new Array(n).fill(false)
  // 흉내 표(runs: 이을 첫 줄 · 그 문단 번호) — 흉내 컨테이너의 줄이 표 머리가 됐다. 구분 줄이 항목 글 칸·안쪽 인용 밖이면 GitHub 은
  // 그것을 게으른 이음 줄로 읽어 표가 아니고, 그러면 뒤 줄도 그 문단의 이음이다 — 위 판정은 표가 끝난 뒤 컨테이너를 닫아
  // 새 블록을 여니, 줄마다 고치면 그 뒤의 어느 줄에서든 main 이 잡던 링크를 놓쳤다(146l90 계열 · Grok 8차 리뷰 · Claude 8차 리뷰
  // MINOR-4a, 146l137). 그래서 구분 줄부터 GitHub 이 어느 쪽으로 읽든 문단이 끝나는 줄 전까지 그 문단에 approx 로 잇는다(끝은
  // 아래 runEnds). 인용 안 목록 뒤의 HTML 블록도 같다(146l136). 위 판정(fence 등)은 그대로 두고 링크 색인에서만 글자 그대로로
  // 치지 않는다(tail). 표·블록이었다면 더 이은 것이라 헛경보 쪽이다
  const runs = []
  const tail = new Array(n).fill(false)
  let pid = 0   // 마지막으로 매긴 번호
  let cur = 0   // 지금 문단의 번호 — 이음 줄이 물려받는다. 이어 붙인 인용 안 인용 문단(ghostQuote)에서는 pid 와 다르다
  let curGhost = false   // 지금 문단이 몸을 모르는 컨테이너의 문단인가 — 그 문단에 바깥 이음 줄이 붙는 것도 흉내다
  let curSure = true   // 그 흉내 문단이 반드시 열린 맨 문단인가 — 아니면 바깥 이음 줄은 approx 다
  // 몸 칸을 모르는 항목 글(curItem)의 몸이 여는 인용 깊이 — `> - > 글` 은 1, `> - 글` 은 0. 아래 joinNext 항목 줄 갈래가 본다
  let itemQD = -1
  const bodyQD = (qb) => {
    const q = qb.replace(/^[ \t]+/, '')
    const r = /^(?: {0,3}>[ \t]?)+/.exec(q.slice(LIST_ITEM.exec(q)[0].length).replace(/^[ \t]+/, ''))
    return r ? r[0].split('>').length - 1 : 0
  }
  // 항목인지 글인지 모르는 줄이 남긴 표시 — 그 컨테이너(off)와 깊이. 문단을 못 끊는 항목 줄(`2.`)을 approx 로 이은 줄(아래 joinNext 항목
  // 줄 갈래가 몸을 모르는 기억(wrap)으로 낮춘 줄도 approx 다)과 열린 블록 안일 수 있어 approx 로 둔 줄(outerUnsure)이 남긴다. 그 줄이 진짜 항목이면 뒤
  // 같은 깊이의 문단은 그 항목 안이고 그 뒤 `3.` 은 새 항목이다 — 글이면 `3.` 은 그 문단을 잇는다. 그래서 표시가 있는 동안 같은
  // 컨테이너·깊이의 확실한 문단 기억은 wrap 으로 둔다(뒤 줄은 approx). 빈 줄·가로줄·헤딩·펜스·HTML 처럼 문단이 아닌 줄과 더 깊은 줄은
  // 표시를 잇고, 더 얕은 줄·다른 컨테이너·맨 빈 줄·인용 밖 줄에서 지운다. 표시 없이 빈 줄이 그 wrap 기억(list 아님)을 지우던 동안 그
  // 뒤 문단을 확실히 열어 `3.` 을 확실히 잇고 링크 글 안 § 를 밝혔다 (2026-12-13 #120 Claude 리뷰어 23차 회귀 리뷰 MAJOR, 146l246 계열.
  // main 과 a97bcb3 은 운다). 첫 문단에서 표시를 지우던 시안은 같은 항목의 둘째 문단에서 다시 밝혔다(23차 Grok 확인 답, 146l246c)
  let soft = null
  // 항목 몸 안이라고 가른 마지막 줄 — 몸 칸 안의 같은 깊이 줄(inner)·몸으로 든 더 깊은 줄(deepIn)·기억을 새로 연 줄. 그 밖의 줄(몸 칸에
  // 못 미치는 같은 깊이 줄·더 얕은 인용 줄·인용 밖 게으른 줄)을 항목 기억의 문단에 approx 로 이었으면 그 항목은 거기서 닫혔을 수
  // 있다 — 다음 줄 머리에서 그 기억을 loose 로 둔다(아래 outerUnsure 가 더 깊은 줄을 approx 로 붙인다). 항목 안 진짜 표 뒤
  // `> > z | w`(GitHub 은 항목을 닫는다) 너머 `> >   > [참고` · `> > > 다](nope.md)` 를 열린 항목으로 읽어 끝 줄을 확실히 끊던 동안
  // 그 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어 24차 회귀 리뷰 MAJOR-2, 146l254 · 146l254b · 146l254c. 2829086 부터, main 은
  // 잡는다). 기억을 연 항목 줄 자신(`>   > -`)은 approx 여도 그 항목의 첫 줄이다 — 세던 시안은 그 항목 안 인용 링크 글의 § 를 울었다(146l254d)
  let bodyLine = -1
  // 흉내 표(runs 가 뒤를 잇는 표) 뒤 표지 없는 게으른 줄 — runs 가 그 줄을 흉내 문단에 잇는다면 기억의 사슬(gq.kept)과 인용 안 목록
  // 표시(qList)도 잇는다. 146l249 는 표 안의 행만 이었다. 표가 그 줄에서 닫혀도 runs 는 빈 줄·문단을 끝내는 줄까지 잇는다(ghostRun).
  // 끊던 동안 그 뒤 빈 인용 줄 너머 항목 안 인용을 항목 밖 확실한 문단으로 열어 다음 줄을 확실히 잇고 § 를 밝혔다
  // (2026-12-13 #120 Claude 리뷰어 24차 회귀 리뷰 MAJOR-3, 146l255 · 146l255b. 형제 꼴 146l255c–f. main 은 운다·잡는다).
  // 문단을 끊지 못하는 항목 줄(`2) 나` · `-`)은 그런 줄이 아니다 — GitHub 은 인용 안 문단 뒤 그 줄에서 새 목록을 연다(146l256 의 맨
  // 문단 꼴과 다르다). 사슬을 그 줄 너머로 잇던 동안 `> >` 너머 `> >   > [참고` 를 항목 몸에 붙이고 끝 줄을 확실히 끊어 그 끊긴
  // 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어 25차 회귀 리뷰 MAJOR-2, 146l262–146l262c. e02c015 가 낳았고 main 은 잡는다)
  let ghostRun = false
  // 항목 안 흉내 문단을 approx 로 이은 게으른 줄 뒤 — 앞 줄이 표 구분 줄이었으면 GitHub 은 표를 그리고 그 줄에서 항목을 닫는다. 위
  // 판정은 항목이 열린 채로 보니, 뒤에서 그 항목을 닫는 줄의 문단은 앞 문단에 approx 로 잇는다(146l258, 24차 고침 시안의 형제 꼴.
  // 7c0697e 도 놓치고 main 은 잡는다)
  let itemsUnsure = 0
  // 거꾸로 — 흉내 표 뒤 게으른 줄에서 위 판정이 항목을 닫았으면(표로 봤다) GitHub 이 표 아닌 게으른 이음으로 그려 항목이 열려 있을 수
  // 있다. 그 항목이 닫혔을 블록 줄(pendAlt)의 이음은 approx 다 — 다음 줄 머리(파일 끝이면 루프 뒤)에서 앞 줄을 본다. 확실히 잇던
  // 동안 그 줄로 맺은 링크 글 안 § 를 밝혔다 (146l258b · 146l258c, 24차 고침 시안의 형제 꼴. 7c0697e 도 밝히고 main 은 운다)
  let itemsMaybeOpen = null
  let pendAlt = -1
  // 이음으로 붙인 줄(joinNext — 아래 146l256 갈래 · itemsUnsure)의 번호. 그 줄이 readGhostQuote 를 지나지 않았으면(ghostRead) 앞 문단
  // 번호를 물려받았을 뿐이다 — 다음 줄 머리에서 그 번호의 묵은 기억을 끊는다. 두면 `paraId[i - 1] === gq.pid` 가 참이 되어 끊긴 기억이
  // 살아 보였다: `> - > - 가` · `> 나` · `2) 나` 뒤 `>   >` · `>   > [참고` 를 그 항목 안으로 붙이고 `> >     다](nope.md)` 를 확실히
  // 끊어 그 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어 25차 부류 탐색 발견 1 · 회귀 리뷰 MAJOR-1, 146l260–146l260d. e02c015 가
  // 낳았고 main 은 잡는다). 그 줄이 지났으면 그 기억은 그 줄이 새로 읽은 것이라 둔다 — 가리지 않던 시안은 그 너머 링크를
  // 놓치고 § 를 밝혔다(146l265 · 146l265b)
  let cutGq = -1
  let ghostRead = -1   // readGhostQuote 가 마지막으로 읽은 줄 — 위 cutGq 와 아래 lit 기억 버리기가 본다
  let curItem = false   // 그 흉내 문단이 몸 칸을 모르는 항목(`> - 글`)의 글인가 — 바깥 이음 줄의 머리 공백이 뜻을 잃는다
  // 이 줄에서 여는 문단을 이 번호의 문단에 approx 로 잇는다(줄마다 비운다) — 몸을 모르는 항목에 붙는 들여 쓴 `>` 줄은 위
  // 판정이 새 블록으로 열지만 GitHub 에서는 그 항목 속 인용의 이음일 수 있다(146l102). 위 판정은 바꾸지 않는다
  let joinNext = 0
  let f = null
  let h = null
  let ic = null   // 들여 쓴 코드 — `{ offset }`(항목 몸의 칸, 맨 위는 0) 또는 `{ quote: true, c }`(그 인용 컨테이너)
  let inPara = false
  let pc = null
  let paraStart = -1
  let table = null   // 표 — `{ c }`: 행은 그 컨테이너 안의 줄로만 이어진다. 게으른 이음이 없다 (GitHub 렌더, 143 계열)
  let list = false
  // 목록 항목의 들여쓰기 폭(내용이 시작하는 칸)을 깊어지는 차례로 쌓는다 — 펜스를 가른다 (142 계열).
  const items = []
  let emptyItem = false   // 앞 줄이 내용 없는 항목을 열었는가 — 바로 뒤 빈 줄이 그 항목을 닫는다 (142o)
  let qList = false   // 지금 인용 안에서 목록 항목을 봤는가 — 그 항목의 몸 칸을 모르므로 인용 안 들여 쓴 줄을 코드로 읽지 않는다
  // 인용 안 항목의 몸이 연 HTML 블록(`> - <div>`)이 이어질 수 있는가. 주 판정은 그 블록을 모른다(인용 안 항목의 몸 칸을 모른다) —
  // 그 뒤 들여 쓴 줄(`>   - [참고 §1` · `>   # h` 뒤 `>   [참고 §1`)을 확실한 새 문단으로 열고 `> 다](plan.md)` 를 확실히 이어 § 를
  // 밝혔다. GitHub 은 그 줄들을 블록의 날글로 그리고 맨 § 가 남는다 (2026-12-14 #120 Claude 리뷰어 30차 회귀 리뷰 발견 2, 146l275–
  // 146l275d · 146l275f. 2829086 부터 밝히고 main 은 운다). 들여 쓴 줄은 블록 안일 수 있어 흉내 문단으로 연다. 맨 빈 줄 · 빈 인용 줄 ·
  // 인용 밖 새 블록 · 들여 쓰지 않은 인용 줄(항목 밖이라 블록이 닫힌다)에서 끈다 — 늦게 끄는 쪽은 헛경보로만 틀린다(146l275e ·
  // 146l275h · 146l275i · 146l275k). 값은 그 블록이다 — 끝 표시가 있는 1–5 꼴(`<textarea>` · `<script>` · `<style>` · 주석 …)은 빈 인용
  // 줄을 넘어 이어지므로 빈 인용 줄에서는 6 · 7 꼴만 끈다. 꼴을 가리지 않고 끄던 동안 `> - <textarea>` · `>` 뒤 `>   - [참고 §1` 을
  // 확실한 문단으로 이어 § 를 밝혔다 (2026-12-14 #120 Claude 리뷰어 31차 회귀 리뷰 MAJOR-1, 146l280–146l280e. main 은 운다).
  // 끝 표시를 본 뒤에도 끄지 않는다 — 늦게 끄는 쪽이다
  let qHtml = null
  const openHtml = (i, hs, c, body) => {
    html[i] = hs.type
    hblock[i] = ++hid
    if (!hs.end || !hs.end.test(body)) h = { ...hs, c, id: hid }
  }
  // `ghost` — 몸을 모르는 두 겹째 컨테이너의 줄. 열린 문단으로 쳐 뒤의 들여 쓴 줄을 이음으로 읽는다. setext 밑줄은 받지 않는다.
  const startPara = (i, c, ghost = false, plain = false) => {
    if (!ghost) para[i] = true   // 문단 글 표시는 아는 문단만 — headingsOf 의 모르는 꼴 판정(129s)이 그것을 본다
    paraId[i] = cur = joinNext || ++pid
    if (joinNext) approx[i] = true
    curGhost = ghost
    // 이은 줄(joinNext)은 approx 다 — 그 뒤 줄은 ghostQuote 가 몸을 모르는 기억(wrap)으로 가른다(146l158). 주 판정의 문단도 그 뒤를
    // 확실히 두지 않는다 — 이은 줄이 GitHub 에서 앞 문단의 이음이면 그 뒤 줄도 그 문단의 이음이다. 확실히 두던 동안 펜스 항목 뒤
    // `  --- | ---` · `2) 나` 너머 `[참고` 를 확실히 잇고 `2) 다](nope.md)` 를 확실한 새 항목으로 끊어 그 끊긴 링크를 놓쳤다
    // (2026-12-13 #120 25차 고침 시안의 g2 표본, 146l266 · 146l266b. 7c0697e 도 놓치고 main 은 잡는다)
    curSure = (!ghost || plain) && !joinNext
    curItem = false
    inPara = true
    pc = c
    paraStart = ghost ? -1 : i
  }
  // 흉내 문단에 바깥 줄을 approx 로 이었다 — 그 뒤는 그 문단인지 모른다. 인용 안 인용의 기억(gq)도 몸을 모르는 것(wrap)으로
  // 바꾼다 — 두면 뒤의 `> > 글` 을 반드시 이었다(`<a>`·`2.` 가 연 블록 안이어도, 146l131)
  const unsure = () => {
    curSure = false
    if (gq?.state === 'para') gq.state = 'wrap'
  }
  // 흉내 문단의 줄이 표 머리가 됐다 — 위 판정(표)은 두고 링크 색인에는 그 문단에 approx 로 잇는다(146l92). 구분 줄이 글 칸 안이면
  // 그 줄은 표 머리라 앞 줄과 끊기니 머리 줄도 approx 다(146l98). 뒤는 runs 가 잇는다
  const ghostTable = (i) => {
    if (!curGhost) return
    paraId[i] = cur
    approx[i] = true
    runs.push([i + 1, cur])
    if (table) table.ghost = true   // 흉내 표 — 위 ghostRun
  }
  // 인용 안 인용(`> > 글`)의 문단 — 위 판정은 몸을 모르는 컨테이너라 다음 줄의 같은 `> > 글` 을 새 인용으로 읽어 새 문단을
  // 연다. 그 판정은 두고, 링크 색인이 쓰는 paraId 만 GitHub 처럼 이어 준다 — 줄마다 새 번호이던 동안 main 이 잡던 여러 줄
  // 링크를 놓쳤다(2026-12-11 #120 Claude·Grok 리뷰 네 차례, 146l4 계열). 기억(gq)은 같은 컨테이너·같은 `>` 깊이에서 그
  // 문단이 바로 앞 줄일 때만 쓴다 — 묵은 기억이 이음을 막았다(146l31). 문단을 끊지 않는 글이 이음 줄이고, 이어 붙은 줄 뒤의
  // 이음 줄도 그 번호를 물려받는다(cur, 146l13).
  // 줄마다 셋 중 하나로 가른다 — join(GitHub 이 반드시 잇는다)·break(반드시 끊는다)·approx(흉내가 모른다). 모르는 줄은
  // 잇고 approx 로 적는다: 끊긴 링크 쪽(검사 4·5·23)은 더 이은 쪽이 헛경보라 안전하고, § 쪽(검사 24)은 더 이은 링크로 § 를
  // 밝히면 거짓 초록이라 approx 줄을 건너는 링크로는 밝히지 않는다(맨 § — main 과 같다). 한 영역을 두 검사가 반대 방향으로
  // 읽어, 흉내를 조각마다 고치던 동안 한쪽을 메우면 다른 쪽이 샜다(2026-12-12 #120 GitHub 오라클 3,106꼴, 146l59 계열).
  // 기억(gq)의 state — para(열린 맨 문단), lit(항목 안 열린 펜스·HTML·들여 쓴 코드), closed(그 블록이 방금 닫혔다),
  // wrap(몸을 모른다 — 항목 글이 다시 인용·항목이거나 표 구분 줄이 끼었다). 글 칸(col)·몸 칸(base)은 `> > ` 뒤에서 센다 — qb 는 바깥 접두를 이미
  // 뗐으니 절대 칸을 모르고, 네 칸 접두면 탭 경계가 GitHub 과 같다(146l36·146l44).
  // · para — 글 칸 이상 들여 쓴 줄은 그 칸을 뗀 글이 문단을 끊지 않으면 잇는다(146l20·146l42–146l44). 하위 목록·헤딩·인용은
  //   끊는다 — 다 잇던 동안 링크 글 안의 § 가 거짓 초록이었다(Claude 6차 리뷰 MINOR-G, 146l52–146l55). 덜 들여 쓴 줄은 게으른
  //   이음 줄일 때만 잇는다: 항목 줄은 번호가 무엇이든 새 항목이다(146l25·146l27, 맨 문단 뒤의 `2.` 는 이음 줄 — 146l26).
  //   더 얕은 `>` 의 줄도 게으른 이음이다(146l68) — 맞은 컨테이너가 문단이 아니라 항목 줄은 끊는다(146l81). 머리 공백 뒤의
  //   `>` 는 열린 더 깊은 인용의 표지일 수 있어 approx 다(146l74). setext 밑줄(146l66·146l79)은 끊고, 표 구분 줄은 approx 로
  //   잇고 wrap 이 된다(146l67).
  // · lit — 글 칸 이상 줄은 블록 안이라 approx 로 잇는다(코드 안의 링크 꼴을 main 처럼 본다, 146l38–146l40·146l58). 덜 들여
  //   쓴 줄은 블록이 끝난 뒤다(146l28·146l29·146l37·146l41). 펜스의 닫는 줄(글 칸을 뗀 글로 본다 — 146l51)·HTML 의 끝 표시
  //   (첫 줄에서 닫히는 주석도 — 146l48)에서 closed 가 된다.
  // · closed — 다음 줄은 잇지 않는다. 항목의 몸 칸 이상이면 그 항목 안의 새 블록을 연다(146l47·146l49·146l50·146l56·146l57 —
  //   새 블록이 인용이면 wrap, 146l69 · 들여 쓴 코드면 lit, 146l65).
  // · wrap — 글 칸 이상 줄과 게으른 이음 줄을 approx 로 잇는다(146l34·146l35·146l43·146l61·146l62).
  // 새 항목의 첫 줄(fresh, 146l17)·더 깊은 `>`(146l7)·빈 줄은 끊는다. 맨 줄의 펜스는 GitHub 이 인용 안에서 이어 가므로 이음
  // 줄처럼 잇는다(146l30).
  let gq = null
  const blockish = (x) => interruptsParagraph(x) || !!htmlStart(x, true) || fenceStep(null, x).mark
  // 문단을 끝낼 수도 있는 줄 — 끊지 못하는 블록(번호가 1 이 아닌 항목·빈 항목·`<a>` 같은 HTML)도 게으른 자리에서는 연다.
  // setext 밑줄·표 구분 줄은 그 문단과 같은 컨테이너에서만 문단을 바꾼다. 흉내 문단은 어느 쪽인지 모른다 (146l83 계열)
  // 표 구분 줄은 `|` 없는 한 칸 꼴(`:-`)도 본다 — `|` 든 것만 보던 동안 `- > a` · `  > :-` 뒤 행에 걸친 링크를 확실히 이어 § 를 밝혔다
  // (2026-12-13 #120 Claude 리뷰어 27차 부류 탐색 발견 2, 146l270. 1차 리뷰 판부터 밝히고 main 은 운다)
  const mayEnd = (x) => blockish(x) || LIST_ITEM.test(x) || UNDERLINE.test(x) || !!htmlStart(x, false) || delimRow(x)
  // 항목 안 블록 하나를 연다 — x 는 항목의 몸 칸을 뗀 줄, code 면 들여 쓴 코드(글 칸 col 은 코드 몸 칸)다. 기억의 code 는 들여 쓴
  // 코드의 lit 를 펜스·HTML 블록의 lit 와 가른다: 항목 몸으로 든 더 깊은 줄은 코드를 끝내고 새 인용을 열지만 펜스·HTML 블록 안에서는
  // 블록 안 글이다 (아래 ghostQuote 의 deepIn)
  const openIn = (i, at, x, base, col, code) => {
    let body = x.replace(/^[ \t]+/, '')
    let wrap = false
    if (!code) for (let k; (k = /^ {0,3}>[ \t]?/.exec(body) || LIST_ITEM.exec(body)); wrap = true) body = body.slice(k[0].length).replace(/^[ \t]+/, '')
    const fs = code || wrap ? { mark: false } : fenceStep(null, body)
    const h = code || wrap || fs.mark ? null : htmlStart(body, false)
    // 몸이 문단·HTML·펜스가 아닌 항목(헤딩·구분선·빈 항목)도 항목이다 — closed 로 기억한다. 버리던 동안 `> > - 가` · `> >   # 나`
    // 뒤 `> >   > [글` 을 항목 밖 인용으로 읽어 다음 줄에 확실히 잇고 § 를 밝혔다 (2026-12-12 #120 Claude 14차 리뷰 MAJOR-3, 146l219 ·
    // 146l219c). 몸이 빈 인용·빈 하위 항목뿐인 줄(`> >   >`)도 항목 안이다 — 버리던 동안 같은 부류로 § 를 밝혔다 (Claude 15차 리뷰
    // MAJOR-1, 146l225)
    // 몸이 각주 정의면 그 몸 칸(+4)을 모른다 — 몸을 모르는 글(wrap)이다. 맨 문단으로 두던 동안 `> > - [^b]: [참고 §1` 뒤 각주 몸의
    // `> >       - 다](plan.md)` 를 확실히 이어 § 를 밝혔다 (2026-12-14 #120 29차 고침의 탐침, 146l273q. fad34e0 가 낳았고 main 은 운다)
    const state = wrap ? (!isBlank(body) ? 'wrap' : 'closed')
      : code || fs.mark || (h && !h.end?.test(body)) ? 'lit' : h ? 'closed' : UNDERLINE.test(body) || FOOTNOTE_DEF.test(body) ? 'wrap' : startsParagraph(body) ? 'para' : 'closed'
    return state && { ...at, pid: paraId[i], list: true, col, base, state, fence: fs.mark ? fs.fence : null, end: h?.end ?? null, code: !!code }
  }
  const readGhostQuote = (i, c, qb, fresh = false) => {
    const gq0 = gq   // 이 줄이 기억을 새로 열었는가 — 위 bodyLine
    ghostRead = i
    // 표지 사이에는 들여쓰기가 세 칸까지 낀다(표지 몫 한 칸 뒤) — `> >   > 글` 은 셋째 인용이다 (Claude 8차 리뷰 MINOR-4b,
    // 146l135 · 칸으로 센다, quoteMarks). 바로 앞 줄까지 이어 온 기억이 그 깊이의 열린 항목이면 그 공백은 항목의 몸 들여쓰기다 —
    // 붙은 표지만 센다 (146l138). 앞 줄과 끊긴 묵은 기억은 보지 않는다 — 보던 동안 파일 앞쪽의 항목이 뒤 인용의 표지 세기를
    // 바꿨다 (Claude 9차 리뷰 MINOR-3, 146l166)
    const raw = lines[i].replace(/\r$/, '')
    const lead = raw.length - qb.length   // 이 인용의 첫 표지 앞 글자 수(줄 머리부터)
    const leadCol = colAt(raw.slice(0, lead))   // 그 칸 — 탭은 다음 4 의 배수 칸까지
    const tight = /^(?:>[ \t]?)+/.exec(qb)
    const td = tight[0].split('>').length - 1
    // 붙은 표지 뒤 공백이 그 항목의 몸 칸에 못 미치면 항목 밖이다 — 그 뒤 `>` 는 새 인용 표지다. 붙은 표지만 세던 동안
    // `> > 1. 가` 뒤 `> >   > [글`(두 칸, 몸은 세 칸)을 끊어 그 인용의 링크를 놓쳤다 (2026-12-12 #120 탭 격자, 146l177).
    // 공백은 마지막 붙은 표지 바로 뒤부터 칸으로 세고 표지 몫 한 칸을 뺀다 — tight 가 삼킨 탭의 남는 칸을 버리던 동안 항목 몸 안
    // 인용 줄(`>>⇥ > 글`)을 몸 밖 더 깊은 인용으로 읽어, 다음 줄에 확실히 잇거나(2026-12-12 #120 Claude 11차 리뷰 MAJOR-1, 146l188 —
    // 아래 deepIn 도 approx 로 막는다) 앞 항목 문단에 잇고 그 너머를 링크로 보아 헛경보를 냈다(146l188c)
    const tg = tight[0].lastIndexOf('>')
    const inBody = () => colsOf(qb.slice(tg + 1), colAt(raw.slice(0, lead + tg + 1))) - 1 >= gq.col
    // 항목 몸 칸으로 표지를 세는 길(tight)은 그 항목 기억과 같은 컨테이너(off)의 줄에만 쓴다 — 바깥 목록 몸보다 덜 들여 쓴 맨 인용 줄
    // (`- > > -` 뒤 `> >   > [참고`)을 그 기억으로 세던 동안 깊이를 하나 적게 잡아 다음 줄을 끊고, GitHub 이 세 겹 새 인용의 한 링크로
    // 그리는 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어 23차 부류 탐색 A, 146l247. main 은 잡는다)
    const m = gq?.list && gq.depth === td && gq.off === (c.offset ?? 0) && paraId[i - 1] === gq.pid && inBody() ? tight : [quoteMarks(qb, leadCol)]
    // 줄 머리의 탭은 칸으로 센다 — 첫 표지 자리(leadCol)·표지(quoteMarks)·몸(아래 rest)이 모두 칸이다. 글자로 세던 동안은 탭 든
    // 항목 줄을 다 approx 로 두는 탭 규칙으로 막았는데(Claude 7차 리뷰 MINOR-3, 146l99·146l105·146l106), 몸을 칸으로 펴자 그 규칙이
    // 닫힌 블록 뒤 항목 안 문단의 이음을 헛경보로 만들고(146l126) inner 없이 이은 줄에서 게이트를 죽였다(146l179). 지웠다
    // (2026-12-12 #120 Claude 10차 리뷰 MAJOR-3·MAJOR-4). 그 규칙이 가리던 칸 셈의 틈 — 붙은 표지 뒤 탭의 남는 칸, 탭으로 시작한
    // 항목 안 인용 줄 — 은 Claude 11차 리뷰가 찾았고 칸으로 고쳤다 (146l188 · 146l189)
    // lead — 이 인용의 첫 표지 앞 칸(줄 머리부터). 같은 깊이여도 다르면 표지가 다른 컨테이너(항목 글 칸 안·밖)에 있다 (146l157).
    // 글자 수로 견주던 동안 `>⇥` 와 `> `(네 칸과 두 칸)를 같은 자리로 보았다 (2026-12-12 #120 탭 격자, 146l175b · 146l176)
    const at = { off: c.offset ?? 0, depth: m[0].split('>').length - 1, lead: leadCol }
    at.mcols = marksCols(m[0], leadCol)   // 표지마다 그 칸 — 아래 빈 줄 갈래의 same
    // 몸은 마지막 표지 뒤부터 afterQuote 처럼 칸으로 편다(표지 몫 한 칸을 빼고). 글자로 떼던 동안 탭이 남거나 표지 몫 탭의 남는
    // 칸을 잃어, `> > > ⇥<div>`·`> > > ⇥# 글`(탭이 두 칸)의 HTML·헤딩 머리를 놓치고(2026-12-12 #120 Grok 10차 리뷰 MAJOR-1,
    // 146l173) `>  >⇥ > [글`(네 칸 들여 쓴 이음 글)의 `>` 를 표지로 읽어 링크를 갈랐다(Claude 10차 리뷰 MAJOR-3, 146l178)
    const lastGt = m[0].lastIndexOf('>')
    const after = qb.slice(lastGt + 1)
    const gtCol = colAt(raw.slice(0, lead + lastGt + 1))
    const rest = ' '.repeat(Math.max(colsOf(after, gtCol) - 1, 0)) + after.replace(/^[ \t]*/, '')
    const restCol = /^[ \t]/.test(after) ? gtCol + 1 : gtCol   // rest 첫 글자의 칸 — 아래 항목 표지 뒤 탭을 그 칸에서 센다
    const item = LIST_ITEM.exec(rest)
    // 항목 기억은 그 깊이의 인용 빈 줄(`> >`)을 넘는다 — 빈 줄은 항목 안 문단을 끝낼 뿐 항목을 닫지 않는다. 아래 빈 줄 갈래가 그 줄
    // 번호(kept)를 기억에 적으니(문단은 closed 로 닫는다), 바로 앞 줄이 그런 빈 줄이면 그 기억을 쓴다. 앞 줄로만 잇던 동안
    // `> > - 가` · `> >` 뒤의 `> >   > [글` 을 항목 밖 인용으로 읽어 다음 줄에 확실히 잇고 § 를 밝혔고(146l195), `> >     [글` 을
    // 항목 밖 문단으로 읽어 그 끊긴 링크를 놓쳤다(146l195b) (2026-12-12 #120 Claude 12차 리뷰 MAJOR-C). 더 얕은 빈 줄(`>`)은 이
    // 길로 오지 않아 사슬이 끊긴다 — 항목을 닫는다(146l195d·146l195g). 원 줄의 인용 깊이로 견주던 시안은 네 칸 들여 쓴 목록
    // 안에서 그 깊이를 0 으로 재어 이 부류를 그대로 놓쳤다(146l195h)
    const afterBlank = !!gq?.list && gq.kept === i - 1
    let g = fresh || !gq || (paraId[i - 1] !== gq.pid && !afterBlank) || gq.off !== at.off || at.depth > gq.depth ? null : gq
    // 항목 기억 바로 뒤의 더 깊은 줄에서 첫 더한 표지가 그 항목의 몸 칸 안이면 그 인용은 항목 몸 안에 있다 — 앞 줄의 문단을
    // 이을 수 있다(항목 몸 안 인용의 게으른 이음). 모르니 approx 로 잇는다. 새 블록으로 끊던 동안 `> > - 가` · `> >   > [글` 뒤
    // `>⇥>⇥> 글](nope.md)` 의 끊긴 링크를 놓쳤다 (2026-12-12 #120 Claude 11차 리뷰 MAJOR-4, 146l190).
    // 몸 칸은 base 다 — 글이 들여 쓴 코드인 항목(`> > -     글`)의 col 은 코드 몸 칸이라, col 로 재던 동안 그 뒤 `> >   > [글` 을
    // 항목 밖 인용으로 읽고 다음 줄에 확실히 이어 § 를 밝혔다 (2026-12-12 #120 Claude 12차 리뷰 MAJOR-B, 146l196)
    let deepIn = false
    // 표지 앞이 들여 쓰인 항목(ind)은 기억하지 못하는 바깥 항목 안에 있을 수 있다 — 첫 더한 표지가 그 항목의 몸 칸에 못 미쳐도
    // 바깥 항목의 몸 안일 수 있어 확실히 끊었다고 하지 않는다(outerUnsure). 그 줄에 approx 를 적으면 아래 갈래가 그 문단을 몸을
    // 모르는 것(wrap)으로 기억해 다음 줄을 approx 로 잇는다. 하위 항목 `> >   - 나` 의 기억만 보던 동안 그 뒤 `> >   > [글` 을
    // 확실한 새 인용으로 열어 § 를 밝혔다 (2026-12-12 #120 Claude 12차 리뷰 MAJOR-D, 146l198). 들여 쓰지 않은 항목 뒤(146l205)나
    // 표지 사이가 표지 몫 한 칸뿐인 줄(146l206)은 어느 바깥 몸에도 들 수 없어 확실히 끊는다. 그 줄을 항목에 붙이면(deepIn)
    // 확실히 이어야 할 줄까지 approx 로 끊겨 리뷰어 오라클에서 링크를 놓쳤다(146l207)
    let outerUnsure = false
    if (!g && !fresh && gq?.list && (paraId[i - 1] === gq.pid || afterBlank) && gq.off === at.off && at.depth > gq.depth) {
      const gts = [...m[0].matchAll(/>/g)].map((x) => x.index)
      const a = gts[gq.depth - 1], b = gts[gq.depth]
      const d = b === undefined ? -1 : colsOf(qb.slice(a + 1, b), colAt(raw.slice(0, lead + a + 1))) - 1
      // 표지 자리가 다른 빈 줄을 넘은 기억(loose)은 그 사이 컨테이너가 닫혔는지 모른다 — 붙인 줄 바로 뒤의 더 깊은 줄도 몸 칸과
      // 상관없이 붙인다(approx). 끊던 동안 `> - x` · `>   > > - 가` · `> > >` 뒤 `>   > >   > [글` 에 붙인 기억이 다음 줄
      // `>   > > > 글](nope.md)` 을 확실히 끊어 그 끊긴 링크를 놓쳤다 (2026-12-12 #120 Claude 13차 리뷰 MAJOR-1, 146l210). loose 는 그
      // 기억이 사는 동안 남고(146l214), 빈 줄 바로 뒤의 줄은 몸 칸으로만 붙인다(146l216)
      // loose 기억이 펜스·HTML 블록이면 그 블록은 항목과 함께 닫혔을 수도 이어질 수도 있다 — 블록 안 글로 붙이지 않고 바깥 의심
      // (outerUnsure)으로 둔다 (Claude 14차 리뷰 MAJOR-2, 146l218 · 146l223)
      if (d >= gq.base) [g, deepIn] = [gq, true]
      else if (gq.loose && paraId[i - 1] === gq.pid) { if (gq.state === 'lit' && !gq.code) outerUnsure = true; else [g, deepIn] = [gq, true] }
      // 몸 칸을 모르는 기억(Infinity)이 몸을 모르는 글(wrap)이면 바로 뒤의 더 깊은 줄은 그 글 안 인용의 이음일 수 있다 — approx 로
      // 붙인다. 바깥 의심으로 끊던 동안 다음 줄을 확실히 끊어 그 끊긴 링크를 놓쳤다 (Claude 15차 리뷰, 146l226c)
      else if (gq.base === Infinity && gq.state === 'wrap' && paraId[i - 1] === gq.pid) [g, deepIn] = [gq, true]
      else if (gq.ind > 0 && d >= 1) outerUnsure = true
    }
    // 깊이를 모르는 문단의 기억(deep, 아래) 바로 뒤의 더 깊은 줄은 그 문단의 이음일 수 있다 — `> - > > [글` · `>   > 글`(게으른 이음)
    // 뒤 `>   > > 글](nope.md)` 를 GitHub 은 한 문단으로 잇는다. 끊던 동안 그 끊긴 링크를 놓쳤다 (2026-12-12 #120 14차 격자, 146l222)
    if (!g && !fresh && gq?.deep && paraId[i - 1] === gq.pid && gq.off === at.off && at.depth > gq.depth) [g, deepIn] = [gq, true]
    // nest — 표지 사이에 항목이 끼었을 수 있다: 인용 안 목록 뒤(qList)거나, 열린 항목 기억 바로 뒤의 더 깊은 줄이 연 기억과 그
    // 이음이다. 그때만 표지 자리가 다른 줄을 다른 컨테이너로 본다 — 항목이 없으면 그 차이는 표지 앞 들여쓰기(탭의 남는 칸 포함)일
    // 뿐이라 GitHub 은 잇는다 (2026-12-12 #120 탭 격자, 146l125·146l126)
    at.nest = qList || (g ? !!g.nest : !fresh && !!gq && paraId[i - 1] === gq.pid && at.depth > gq.depth && (gq.list || !!gq.nest))
    const inner = g?.list && at.depth === g.depth && colsOf(rest) >= g.col ? stripCols(rest, g.col) : null
    let v = 'break'
    if (deepIn) v = 'approx'
    else if (g && !isBlank(rest)) {
      if (at.depth < g.depth) {
        // 머리 공백 뒤의 `>` 는 그 얕은 깊이의 표지가 아니라 열린 더 깊은 인용의 표지일 수 있다 — 모른다
        if (/^ {1,3}>/.test(rest)) v = 'approx'
        // 끊지 못하는 HTML(`<a>`)도 얕은 자리에서는 블록을 연다 — 모른다 (146l88). 몸을 모르는 기억(wrap) 뒤에서는 문단을 끊지 못하는
        // 항목 줄(`2. 글`)도 이음일 수 있다 — 아래 같은 깊이 wrap 갈래와 같다. 얕은 자리의 항목 줄을 다 끊던 동안 들여 쓴 인용 줄
        // 기억(deepGhost)이나 씨 기억 뒤 `> > 2. 다](nope.md)` 를 끊어 GitHub 이 한 문단으로 그리는 끊긴 링크를 놓쳤다 (2026-12-13 #120
        // Claude 리뷰어 22차 MAJOR-1, 146l237 · 146l237b. 앞 꼴은 a97bcb3 이 낳았고 main 은 둘 다 잡는다)
        else if ((g.state === 'para' && !item || g.state === 'wrap') && !blockish(rest)) v = g.state === 'para' && !htmlStart(rest, false) ? 'join' : 'approx'
        // 첫 표지의 자리가 다르면 얕은 줄의 `>` 가 그 문단의 바깥 인용이 아니라 사이 항목 밖의 새 인용일 수 있다 — `>   > > - 글`
        // 뒤의 `> > 글` 은 GitHub 에서 항목이 끝나고 새 인용이다 (2026-12-12 #120 탭 격자, 146l175)
        if (v === 'join' && at.nest && at.lead !== g.lead) v = 'approx'
      } else if (g.state === 'para') {
        const tx = inner ?? rest
        // 표 구분 줄은 앞 줄을 표 머리로 만들 수 있다 — 칸 수를 견주지 않으니 모른다. 그 뒤는 표 행일 수 있어 몸을 모른다.
        // 앞 줄의 이음도 모른다(g 는 앞 줄까지 이어 온 기억이라 앞 줄은 그 문단의 줄이거나 빈 인용 줄이다). 구분 줄만 approx 로 두던 동안
        // `> > [참고 §1` · `> > 다](plan.md) 를 본다.` · `> > | - |` 를 확실히 이어 GitHub 이 표 머리로 끊는 링크 글 안 § 를 밝혔다 (2026-12-13 #120 Claude 리뷰어 26차 회귀 리뷰, 146l268.
        // 1차 리뷰 판부터 밝히고 main 은 운다)
        if (delimRow(tx)) {
          v = 'approx'
          g.state = 'wrap'
          approx[i - 1] = true
        // 같은 컨테이너의 `-`·`=` 줄은 setext 밑줄이라 문단이 헤딩이 된다 — 항목의 게으른 줄(글 칸 밖)은 밑줄이 아니다.
        // 항목의 게으른 줄이 끊지 못하는 HTML(`<a>`)이면 GitHub 은 블록을 연다 — 위 얕은 자리와 같이 모른다 (146l144)
        } else if (inner !== null ? !blockish(inner) && !UNDERLINE.test(inner) : !(g.list && item) && !blockish(rest) && !(!g.list && UNDERLINE.test(rest))) {
          v = inner === null && g.list && htmlStart(rest, false) ? 'approx' : 'join'
          // 첫 표지의 자리가 다르면 같은 깊이여도 같은 인용인지 모른다 — `>   >   글`(항목 안 인용) 뒤의 `> > 글` 은 GitHub 에서
          // 항목이 끝나고 새 인용이다. 잇던 동안 그 너머로 맺은 링크로 § 를 밝혔다 (2026-12-12 #120 항목 게으른 줄 격자, 146l157 ·
          // 탭 격자, 146l176). 더 깊은 표지의 자리까지 견주면 그 앞 공백만 다른 같은 인용(`> > > ⇥> 글` 뒤 `> > > > 글`)도 끊어
          // 헛경보가 된다 — 항목 안으로 든 더 깊은 표지는 이 길이 아니라 항목 몸(inner)으로 온다 (2026-12-12 #120 돌연변이 시험, 146l186).
          // 그러려면 붙은 표지 뒤 탭의 남는 칸까지 몸 칸으로 세어야 한다(inBody, 146l188)
          if (at.nest && at.lead !== g.lead) v = 'approx'
        }
      } else if (g.state === 'lit') {
        // 표지 칸이 어긋나 닫혔는지 모르는 펜스(loose) 뒤 덜 들여 쓴 글 줄은 게으른 이음일 수 있다 — 그 펜스 줄은 앞 펜스를 닫는 줄이었을
        // 수 있다. 끊던 동안 `>⇥>` 의 탭으로 칸이 어긋난 펜스 뒤 GitHub 이 항목 안 문단의 게으른 이음으로 그리는 끊긴 링크를 놓쳤다
        // (2026-12-13 #120 Claude 리뷰어 23차 부류 탐색 F, 146l252. main 은 잡는다)
        if (inner !== null || g.loose && g.fence && !blockish(rest)) v = 'approx'
      } else if (g.state === 'wrap') {
        // 몸 칸 안의 펜스 여는 줄은 문단에 붙지 않는다 — 끊어(break) 아래 openIn 이 항목 안에 펜스를 열게 한다. approx 로 잇기만
        // 하던 동안 그 펜스를 열지 않아 다음 펜스 줄을 여는 줄로 읽고(홀짝이 뒤집혀) 그 뒤 링크 첫 줄을 코드로 보아 끊긴 링크를
        // 놓쳤다 (2026-12-12 #120 Claude 16차 리뷰 MAJOR-B, 146l230 · 146l230b. main 은 잡는다)
        if (inner !== null && fenceStep(null, inner).mark) v = 'break'
        // 항목 기억이 아니면 항목 줄도 문단을 끊지 못하는 꼴(`2. 글`)이면 이음일 수 있다 — 맨 문단(para)과 같다. 항목 줄을 다 끊던 동안
        // 몸을 모르는 기억(wrap) 뒤 `> > 2. 글](nope.md)` 을 끊어 GitHub 이 한 문단으로 그리는 끊긴 링크를 놓쳤다 (2026-12-13 #120 Grok
        // 21차 리뷰 MAJOR 둘, 146l236 · 146l236b. main 은 잡는다). 항목 기억이어도 첫 표지 자리가 다른 줄(nest)은 그 항목 밖 문단의
        // 이음일 수 있다 — 위 para 갈래와 같다. 끊던 동안 표지 자리가 다른 줄을 approx 로 이은 항목 기억 뒤 `> > > 2. 다](nope.md)` 의
        // 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어 22차 MAJOR-3 의 변형, 146l239b. main 은 잡는다). 깊이를 모르는 기억(deep)도
        // 같다 — 문단이 그 기억보다 깊을 수 있다. 끊던 동안 씨 항목 기억 뒤 `>   > 2. 속` 을 새 항목으로 끊어 끊긴 링크를 놓쳤다
        // (22차 격자 g3, 146l245. a97bcb3 도 놓치고 main 은 잡는다)
        else if (inner !== null || !(g.list && item && !(at.nest && at.lead !== g.lead) && !g.deep) && !blockish(rest)) v = 'approx'
      }
    }
    // approx 로 이은 줄 뒤는 그 문단인지 모른다 — 맨 문단 기억을 몸을 모르는 것(wrap)으로 바꾼다. 두면 그 다음 줄을 반드시 이어,
    // 실은 끊긴 줄(항목 밖 새 인용일 수 있는 얕은 줄)에서 연 링크로 § 를 밝혔다 (2026-12-12 #120 Grok 10차 리뷰 MAJOR-2 의 부류, 146l181)
    // 항목 몸으로 든 더 깊은 줄(deepIn)이 닫힌 블록·들여 쓴 코드 뒤에 오면 그 줄은 항목 안의 새 블록(인용)을 연다 — 그 뒤 몸을
    // 모른다. closed 로 두던 동안 다음 게으른 줄을 끊어 `> > - <!-- 글 -->` · `>⇥>⇥> [글` · `> > 글](nope.md)` 의 끊긴 링크를
    // 놓쳤다 (2026-12-12 #120 Claude 12차 리뷰 MAJOR-A, 146l197 · 146l197b · 146l200). 펜스·HTML 블록이 열린 lit 는 둔다 — 그
    // 줄은 블록 안 글이다 (146l187). deepIn 이 아닌 approx 줄은 닫힌 블록·코드를 그대로 둔다 — 코드 속 줄이다 (146l208)
    // 몸 칸을 모르는 항목 기억(Infinity) 뒤 같은 깊이의 문단을 끊지 못하는 항목 줄(`3.`)은 이음일 수 있다 — 그 기억은 바깥 항목이
    // 있는지도 모르는 기억이라, 그 칸 이상의 그런 줄은 바깥 항목이 있든 없든 열린 문단의 이음이거나 새 항목이다. 항목 줄이라 확실히
    // 끊던 동안 `> >   - 나` · `> >` 뒤 `> >  글 [참고` · `> >  3. 다](nope.md)` 의 끊긴 링크를 놓쳤다
    // (2026-12-13 #120 Claude 리뷰어 24차 회귀 리뷰 MAJOR-1, 146l253. 61a59f9 부터, main 은 잡는다)
    if (v === 'break' && g && !deepIn && g.list && g.base === Infinity && at.depth === g.depth && item && !interruptsParagraph(rest) && (g.state === 'para' || g.state === 'wrap')) v = 'approx'
    if (v === 'approx' && (g.state === 'para' || deepIn && (g.state === 'closed' || g.state === 'lit' && g.code))) g.state = 'wrap'
    startPara(i, c, true)
    if (v === 'break' && outerUnsure) approx[i] = true
    if (v !== 'break') {
      paraId[i] = cur = g.pid
      approx[i] = v === 'approx'
      // 항목 몸으로 든 더 깊은 줄(deepIn)은 inner 가 없다 — 그 줄은 블록 안 글이지 닫는 펜스가 아니다. 보던 동안 게이트가 죽었다 (146l187)
      if (g.state === 'lit' && g.fence && inner !== null) ghostFenced[i] = true   // 위 ghostFenced
      if (g.state === 'lit' && (g.fence ? inner !== null && fenceStep(g.fence, inner).mark : g.end?.test(rest))) g.state = 'closed'
    // approx 로 이은 줄(joinNext)의 항목 표지가 문단을 끊지 못하면(`2.`) 그 줄은 앞 문단의 글일 수 있다 — 항목을 열지 않고 몸을
    // 모르는 기억(wrap)으로 둔다. 확실한 항목으로 열던 동안 그 문단을 확실한 것(curSure)으로 쳐 다음 `3.` 줄을 새 항목으로 끊고,
    // GitHub 이 한 문단으로 그리는 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어 22차 MAJOR-3, 146l239. main 은 잡는다). 깊이를
    // 모른다고(deep) 두지 않는다 — 그 표지가 글이 되는 것은 문단이 그 줄과 같은 깊이일 때뿐이라 더 깊은 다음 줄은 GitHub 도 끊는다
    // (붙였을 때 격자에서 놓침은 그대로이고 헛경보만 늘었다). 같은 까닭으로 그 줄의 인용 깊이가 이어 받을 항목 몸 속 인용 깊이(itemQD)와
    // 같을 때만 이 갈래로 온다 — 더 깊으면 새 인용을 연 줄이고, 더 얕으면 깊은 인용이 닫힌 줄이라 문단이 마지막으로 맞은 컨테이너가
    // 아니어서 그 표지는 진짜 항목이다. 깊이를 보지 않던 첫 시안은 `> - x` · `>   > > -` 의 빈 항목을 잊고 그 안 인용 줄을 확실한 새
    // 문단으로 열어 뒤 줄을 확실히 잇고 § 를 밝혔다 (2026-12-13 #120 23차 배터리 orc33 · orc39 · orc40, 146l243 · 146l243b. main 은 운다)
    } else if (item && joinNext && at.depth === itemQD && !interruptsParagraph(rest)) {
      gq = { ...at, pid: paraId[i], list: false, col: 0, base: 0, state: 'wrap' }
    } else if (item) {
      const mk = item[0].replace(/[ \t]$/, '').length   // 표지까지
      // 표지 뒤 공백 칸 — 다섯 칸 이상이면 글은 들여 쓴 코드다. 탭은 그 줄의 칸에서 센다 — rest 의 0 열부터 세던 동안 `>> -⇥[글` 의
      // 탭(4 열에서 8 열까지 네 칸)을 세 칸으로 보아 몸 칸을 한 칸 앞에 두고, 뒤 줄 `>>     > 글` 의 `>` 를 항목 몸 안 인용으로 읽어
      // 그 링크를 놓쳤다 (2026-12-12 #120 Claude 11차 리뷰 MAJOR-5, 146l191 · Grok 12차 리뷰 NIT)
      const ws = colsOf(rest.slice(mk), restCol + mk)
      // 빈 항목(`> > -`)의 몸 칸은 표지 다음 칸이다 — 표지 뒤 공백으로 재면 표지 칸이 되고, 공백이 많아도 코드가 아니다. 그 줄
      // 번호(emptyAt)는 아래 빈 줄 갈래가 본다 (Claude 14차 리뷰 MAJOR-3, 146l219c · 146l220 · 146l224)
      const empty = isBlank(rest.slice(mk))
      const code = !empty && ws >= 5
      gq = openIn(i, at, rest.slice(mk), empty || code ? mk + 1 : mk + ws, code ? mk + 5 : empty ? mk + 1 : mk + ws, code)
      if (gq && empty) gq.emptyAt = i
      if (gq) gq.ind = colsOf(rest.match(/^[ \t]*/)[0], restCol)   // 표지 앞 들여쓰기 — 위 outerUnsure
    } else if (g?.list && at.depth === g.depth && !isBlank(rest) && colsOf(rest) >= g.base) {
      const x = stripCols(rest, g.base)   // 항목 안이지만 이어지지 않는 줄 — 그 항목 안의 새 블록이다
      const code = colsOf(x) >= 4
      gq = openIn(i, at, x, g.base, code ? g.base + 4 : g.base, code)
      // 그 새 블록은 항목의 몸 칸(base)을 그대로 쓰니 그 항목의 몸 칸은 잊지 않는다 — 그 항목이 들여 쓴 항목이라 바깥 몸 칸을
      // 이미 잊었으면(ind) 그것만 물려준다. 버리던 동안 세 단 하위 항목 뒤에서 outerUnsure 가 꺼졌다 (146l198b). 새 블록이 하위
      // 항목이면 바깥 몸 칸을 잊게 하던 동안 `> >     - 다` 뒤 몸 밖 인용 `> >  > [글` 의 링크로 밝힌 § 를 울었다 (Claude 13차 리뷰, 146l211)
      // loose 항목 안에 연 새 블록도 loose 다 — 잃던 동안 그 블록 뒤 더 깊은 줄 다음의 줄을 확실히 끊어 끊긴 링크를 놓쳤다
      // (Claude 14차 리뷰 MAJOR-1, 146l217 · 146l217b)
      if (gq) [gq.ind, gq.loose] = [g.ind ?? 0, g.loose]
    } else if (g?.list && g.ind > 0 && at.depth === g.depth && !isBlank(rest) && colsOf(rest) >= 1 && !(htmlStart(rest, false) || fenceStep(null, rest).mark || UNDERLINE.test(rest))) {
      // 들여 쓴 항목(ind) 뒤 그 몸 칸에 못 미치는 줄은 그 항목을 끝내지만 기억하지 못하는 바깥 항목의 몸 안일 수 있다 — 몸 칸을
      // 모르는 기억(Infinity)으로 열어 그 뒤 더 깊은 줄은 바깥 의심(outerUnsure)으로만 둔다. 버리던 동안 `> >   - 나` 뒤 `> >   ***`
      // 다음의 `> >   > [글` 을 항목 밖 인용으로 읽어 다음 줄에 확실히 잇고 § 를 밝혔다 (Claude 14차 리뷰 MAJOR-3, 146l219b)
      const c0 = colsOf(rest)
      gq = openIn(i, at, stripCols(rest, c0), Infinity, Infinity, false)
      if (gq) [gq.ind, gq.loose] = [c0, g.loose]
    // 글이 HTML 블록·펜스를 열면 문단이 아니다 — startsParagraph 는 그 둘을 가르지 않는다. setext 밑줄도 앞 문단을 헤딩으로 끝낸
    // 것일 수 있다. 몸을 모르는 것(wrap)으로 기억한다: 맨 문단으로 두면 HTML 블록 안의 뒤 줄을 반드시 이어 링크 꼴로 § 를
    // 밝혔다 (146l132·146l134)
    // approx 로 이은 줄(joinNext)이 문단 글이 아니어도 그 문단의 이음일 수 있다 — 버리면 뒤 줄을 끊어 링크를 놓쳤다 (146l158)
    } else if (htmlStart(rest, false) || fenceStep(null, rest).mark || UNDERLINE.test(rest) || approx[i] && !isBlank(rest)) {
      // joinNext 로 이은 줄의 문단은 깊이를 모른다(deep) — 몸 칸을 모르는 항목 줄의 인용 표지(`> - > > [글`)는 깊이에 들지 않는다
      gq = { ...at, pid: paraId[i], list: false, col: 0, base: 0, state: 'wrap', deep: !!joinNext }
      // 들여 쓴 항목 뒤 그 몸 칸에 못 미치는 HTML 블록·펜스·밑줄도 위 갈래처럼 바깥 항목의 몸 안일 수 있다 (Claude 14차 리뷰 MAJOR-3, 146l219d)
      if (g?.list && g.ind > 0 && at.depth === g.depth && !isBlank(rest) && colsOf(rest) >= 1) Object.assign(gq, { list: true, col: Infinity, base: Infinity, ind: colsOf(rest), loose: g.loose })
      // 그 HTML 블록은 위 판정이 모른다 — 빈 줄까지 가며 그 안의 `> > - 글` 같은 줄을 삼키는데 위 판정은 새 블록으로 열어 확실한
      // 문단으로 친다. 빈 줄까지 approx 로 잇는다 (2026-12-12 #120 목록 줄 격자, 146l163). 원 줄이 항목 표지로 시작하면(`- > > <div>`)
      // opensHtml 은 그 HTML 을 보지 못한다 — 그 줄의 몸(rest)으로 보고, 깊이는 줄 머리 컨테이너 표지의 `>` 수로 센다(뒤 줄은 항목
      // 들여쓰기 뒤 같은 수의 표지로 온다). 원 줄만 보던 동안 뒤 줄을 확실히 이어 HTML 블록 안 링크 꼴 글의 § 를 밝혔다
      // (2026-12-13 #120 Claude 리뷰어 22차 MAJOR-5, 146l241. main 은 운다)
      // 다섯째 값은 그 블록의 끝 표시다 — 아래 runs (146l282)
      const ho = htmlStart(rest, false)
      const ob = opensHtml(lines[i])
      if (ob) runs.push([i + 1, 0, true, quoteSplit(lines[i]).depth, ob.end])
      else if (ho && !ho.end?.test(rest)) runs.push([i + 1, 0, true, (CONTAINER_MARKS.exec(raw)[0].match(/>/g) ?? []).length, ho.end])
    }
    // 바로 앞 줄까지 이어 온 항목 기억의 깊이인 인용 빈 줄은 그 항목 안 문단·몸을 모르는 글(146l203)·HTML 블록(6·7 꼴, 146l202)을
    // 끝내고 항목은 둔다 — 펜스(146l201)·끝 표시가 있는 HTML 블록(146l209)은 빈 줄을 넘어 이어진다. 더 깊은 빈 줄은 항목을 닫는다
    // (146l204). 기억을 버리던 동안 그 뒤 항목 안 줄을 항목 밖으로 읽었다 (위 afterBlank, 146l195). 들여 쓴 코드도 빈 줄을 넘지만
    // 닫아 둔다 — 다음 줄이 코드 칸이면 위 새 블록 갈래가 같은 코드를 다시 연다. 줄의 문단 번호는 달라질 수 있어도 §·링크 판정은
    // 같다 (2026-12-12 #120 돌연변이 시험 · Grok 13차 리뷰 NIT)
    // 빈 항목 바로 뒤의 빈 줄은 그 항목을 끝낸다(항목은 빈 줄 하나로 시작할 수 없다) — 들여 쓴 빈 항목이면 바깥 항목은 이어질 수
    // 있어 몸 칸을 모르는 기억으로 둔다. 빈 줄 사슬로 잇던 시안은 `> > -` · `> >` 뒤 `> >   > [글` 을 항목 안 인용으로 붙여 다음
    // 줄을 끊고 그 끊긴 링크를 놓쳤다 (Claude 14차 리뷰, 146l220)
    else if (isBlank(rest) && gq?.emptyAt === i - 1) gq = gq.ind > 0 ? { ...gq, base: Infinity, state: 'closed', kept: i, emptyAt: null } : null
    else if (isBlank(rest) && gq?.list && at.depth > gq.depth && gq.off === at.off && (paraId[i - 1] === gq.pid || gq.kept === i - 1)) {
      // 항목 기억 뒤의 더 깊은 빈 인용 줄 — 첫 더한 표지가 몸 칸 안이면 그 항목 안 인용이라 항목은 이어진다(closed, 표지 자리가
      // 다르면 loose). 몸 칸 밖이면 항목을 끝낸다 — 들여 쓴 항목이면 기억하지 못하는 바깥 항목이 이어질 수 있어 몸 칸을 모르는
      // 기억으로 둔다. 같은 깊이 빈 줄만 받던 동안 이 줄에서 기억을 버려 그 뒤 항목 안 인용의 § 를 밝혔다 (Claude 15차 리뷰
      // MAJOR-1, 146l225c · 146l226c)
      const gts = [...m[0].matchAll(/>/g)].map((x) => x.index)
      const a = gts[gq.depth - 1], b = gts[gq.depth]
      const d = colsOf(qb.slice(a + 1, b), colAt(raw.slice(0, lead + a + 1))) - 1
      const same = gq.mcols.every((x, k) => at.mcols[k] === x)
      const loose = !!gq.loose || !same
      if (d < gq.base) gq = gq.ind > 0 ? { ...gq, base: Infinity, col: Infinity, state: 'closed', kept: i, loose, emptyAt: null } : null
      else gq = { ...gq, state: gq.state === 'lit' ? (loose && !gq.code ? 'wrap' : 'lit') : 'closed', kept: i, loose, emptyAt: null }
    }
    else if (isBlank(rest) && gq?.list && at.depth === gq.depth && (paraId[i - 1] === gq.pid || gq.kept === i - 1)) {
      const close = gq.state === 'para' || gq.state === 'wrap' || gq.state === 'lit' && !gq.fence && !gq.end
      // 빈 줄의 표지가 항목 줄의 표지와 같은 칸에 있어야 같은 컨테이너라고 안다(same). 표지 사이에 목록이 끼면 몸 밖 표지의 빈 줄
      // (`>   > > - 가` 뒤 `> > >`)은 그 목록과 항목을 닫고, 표지는 세 칸까지 밀려도 같은 인용이라(` > >`) 닫혔는지 모른다. 사슬은
      // 잇되 기억을 loose 로 두고(위 deepIn), 항목과 함께 닫혔을 수 있는 펜스·HTML 블록은 몸을 모르는 것(wrap)으로 둔다 (146l210 ·
      // 146l210b · 146l210c · 146l213). 들여 쓴 코드는 위처럼 닫아 둔다(146l215). 그 빈 줄 뒤를 붙이지 않던 시안은 ` > >` 뒤 항목
      // 안 인용의 맨 § 를 놓쳤다 (Claude 13차 리뷰, 146l212)
      const same = gq.mcols.every((x, k) => at.mcols[k] === x)
      gq = { ...gq, state: !same && gq.state === 'lit' && !gq.code ? 'wrap' : close ? 'closed' : gq.state, kept: i, loose: !!gq.loose || !same }
    }
    // 각주 정의로 연 문단은 그 몸 칸(+4)을 몰라 몸을 모르는 글(wrap)로 둔다 — 맨 문단으로 두던 동안 `> > [^b]: [참고 §1` 뒤 각주 몸의
    // `> >     - 다](plan.md)` · 각주 몸 밖 `> > 2. 다](plan.md)` 를 확실히 이어 § 를 밝혔다 (2026-12-14 #120 Claude 리뷰어 29차 부류 탐색 B,
    // 146l273n · 146l273p. f86c8af 가 낳았고 main 은 운다)
    else gq = startsParagraph(rest) ? { ...at, pid: paraId[i], list: false, col: 0, base: 0, state: FOOTNOTE_DEF.test(rest) ? 'wrap' : 'para' } : null
    // 이 줄이 joinNext 로 연 문단이어도 따로 unsure 하지 않는다 — 위에서 approx 로 이은 기억은 wrap 이고, HTML 블록을 열었을 수
    // 있는 줄이면 runs 가 빈 줄까지 잇는다(146l163·146l167). 줄마다 두던 동안 오라클에서 거짓 초록 없이 헛경보만 냈다
    // (2026-12-12 #120 돌연변이, Claude 9차 리뷰 MINOR-4)
    // 열린 블록 안일 수 있어 approx 로 둔 줄(outerUnsure)에서 연 기억도 확실한 문단이 아니다 — 확실한 항목 문단으로 열던 동안 `<div>` 블록
    // 안일 수 있는 `\t> 3. [참고 §1` 뒤 줄을 확실히 이어 § 를 밝혔다 (2026-12-13 #120 Claude 리뷰어 23차 부류 탐색 D, 146l250. main 은 운다).
    // 아래는 위 soft 표시를 잇고·남기고·쓴다. outerUnsure 줄도 남긴다 — 그 기억이 빈 인용 줄에서 사라진 뒤 목록 안이라는 것을 잊고 다음
    // 문단을 확실히 열었다 (23차 부류 탐색 E · 격자 913, 146l251 · 146l251b. main 은 운다). 모든 표지 칸을 견주던 시안은 이 표시와 겹쳐
    // 케이스를 더 물지 못하고 헛경보만 늘었다
    if (outerUnsure && gq?.pid === paraId[i] && gq.state === 'para') gq.state = 'wrap'
    if (soft && (soft.off !== at.off || at.depth < soft.depth)) soft = null
    if (item && !interruptsParagraph(rest) && approx[i] || outerUnsure) soft = { off: at.off, depth: at.depth }
    else if (soft && at.depth === soft.depth && gq?.pid === paraId[i] && gq.state === 'para') gq.state = 'wrap'
    if (g && (inner !== null || deepIn) || gq && gq !== gq0 && gq !== g) bodyLine = i   // 위 bodyLine
    curSure = gq?.pid === cur && gq.state === 'para'
  }
  // 표 머리 — 다음 줄이 `|` 가 든 구분 줄이고 두 줄의 칸 수가 같다. 머리 줄에는 `|` 가 없어도 된다(한 칸 표, 129v).
  // 구분 줄은 머리 줄의 컨테이너 안에 있어야 한다 — 밖이면 게으른 이음 줄이다(129y). 문단의 마지막 줄도 표 머리가
  // 된다 (GFM, 129q). `head` 는 컨테이너 표지를 뗀 몸, `c` 는 그 컨테이너다.
  // 항목 몸이 목록을 품은 인용이면(`> - > - 가`) 그 인용을 따로 ghostQuote 에 씨로 넣어 안쪽 항목의 몸 칸을 기억한다 — 빈 인용 줄·
  // 빈 줄 너머로도 그 항목 안·밖을 가른다. 넣지 않던 동안 `>   >   >` 뒤 항목 안 인용을 항목 밖으로 읽어 § 를 밝히고(Claude 15차
  // 리뷰 MAJOR-2, 146l226 · 146l226d) 끊긴 링크를 놓쳤다(146l226b). 그 줄을 확실한 문단으로 바꾸지는 않는다(curSure 는 작은 쪽,
  // curItem 은 그대로). 바깥 목록 안 갈래(`- > - > - 가`)도 쓴다 — 인용 첫 줄 갈래에만 두던 시안은 그 꼴에서 같은 부류를 놓쳤다
  // (2026-12-12 #120 15차 격자, 146l227 · 146l227b). 씨는 기억만 남긴다 — ghostQuote 의 startPara 가 바꾼 문단 컨테이너(pc)는
  // 되돌린다. 목록 표시(list)를 잃은 동안 항목 글 칸의 펜스(`>   ```)를 열어 GitHub 이 닫는 그 뒤 항목 밖 줄의 § 를 밝혔다
  // (2026-12-12 #120 Grok 16차 리뷰 MAJOR, 146l228)
  const seedItemQuote = (i, c, qb) => {
    const qi = qb.replace(/^[ \t]+/, '')
    const ib = qi.slice(LIST_ITEM.exec(qi)[0].length).replace(/^[ \t]+/, '')
    if (!/^>/.test(ib) || !LIST_ITEM.test(ib.replace(/^(?: {0,3}>[ \t]?)+/, ''))) return
    const [sure, p0] = [curSure, pc]
    ghostQuote(i, c, ib, true)
    // 씨 인용의 첫 표지 칸을 컨테이너 몸 칸에서 잰 것 = 가운데 항목의 몸 칸. 그보다 왼쪽 줄에서는 아래 ghostQuote 가 버린다
    if (gq) gq.seedRel = gq.lead - quoteBodyCol(c, lines[i].replace(/\r$/, ''))
    curItem = true
    curSure = curSure && sure
    pc = p0
  }
  // 인용 안 목록 뒤 네 칸 넘게 들여 쓴 줄이 인용(`>      > [글`)이면 그 줄은 항목 안 인용의 첫 줄일 수 있다 — 위 갈래가 연 흉내
  // 문단을 몸을 모르는 기억(wrap)으로 남겨 뒤 인용 줄(`>   > 글`)을 approx 로 잇게 한다. 기억 없이 두던 동안 ghostQuote 가 그 뒤
  // 줄을 새 블록으로 끊어 `> - 가` · `>` 뒤 GitHub 이 항목 안 인용의 한 문단으로 그리는 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어
  // 19차 격자, 146l233 계열. main 은 잡는다). 확실한 문단(para)으로 두지 않는다 — 그 줄은 항목 몸 칸에 따라 코드일 수도 있다.
  // 흉내 문단에 approx 로 이은 들여 쓴 `>` 줄에도 쓴다 — 아래 문단 이음 갈래 (22차 MAJOR-2, 146l238)
  const deepGhost = (i, c, qb) => {
    if (!qb.startsWith('>') || gq?.pid === paraId[i]) return
    const raw = lines[i].replace(/\r$/, '')
    const lead = raw.length - qb.length
    const leadCol = colAt(raw.slice(0, lead))
    const m = quoteMarks(qb, leadCol)
    const mcols = marksCols(m, leadCol)   // 위 readGhostQuote 의 at.mcols 와 같다 — 표지마다 다시 세면 제곱 시간이다
    // 맨 문단(c 가 null)에서도 온다 — 흉내 표 뒤 게으른 줄이 연 맨 문단 뒤의 들여 쓴 `>` 줄. c 를 읽다 게이트가 죽었다
    // (2026-12-13 #120 Claude 리뷰어 25차 부류 탐색 발견 2, 146l261 · 146l261b. e02c015 가 낳았다)
    gq = { off: c?.offset ?? 0, depth: m.split('>').length - 1, lead: leadCol, mcols, pid: paraId[i], list: false, col: 0, base: 0, state: 'wrap' }
  }
  const tableHead = (i, head, c, loose = false) => {
    if (i + 1 >= n) return false
    const raw = lines[i + 1].replace(/\r$/, '')
    if (!fitsIn(c, raw)) return false
    const next = bodyIn(c, raw)
    // 문단을 끊는 항목 줄(`- | -`)은 표 구분 줄 꼴이어도 항목이다 — GitHub 은 표보다 목록을 먼저 본다. 표로 끊던 동안 `[참고` ·
    // `다](nope.md) | 본다.` · `- | -` 의 끊긴 링크를 놓쳤다 (2026-12-13 #120 26차 표 격자, 146l268d. 1차 리뷰 판부터 놓치고 main 은 잡는다)
    // 컨테이너 몸에서 네 칸 이상 들여 쓴 줄은 구분 줄이 아니다(문단의 이음이다). 칸을 재지 않던 동안 `[참고` · `다](nope.md) 를 본다.` ·
    // `    :-:` 의 머리 줄을 확실히 끊어 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어 27차 회귀 리뷰 MAJOR-1 · 부류 탐색 발견 1,
    // 146l269–146l269d. `|` 없는 꼴은 0afa9c6 이, `    - | -` 는 1차 리뷰 판부터 놓쳤고 main 은 잡는다). 흉내 문단(loose)은 c 가 가장
    // 안쪽 컨테이너가 아니라(인용 안 항목) 칸을 모른다 — 들여쓰기를 떼고 꼴만 본다. 그 표는 위 ghostTable 이 approx 로 잇는다.
    // 어디서나 칸을 재던 시안은 `> 1. [참고 §1` · `>    다](plan.md) 를 본다.` · `>     :-:` 의 머리 줄을 확실히 이어 § 를 밝혔고,
    // `|` 앞 공백을 세 칸까지만 받던 TABLE_DELIM 은 흉내 항목의 `>     |-|` 를 몰랐다 (27차 고침 시안의 격자 · 흉내 항목 탐침,
    // 146l269e · 146l269f · 146l269h · 146l269i. 1차 리뷰 판부터 밝혔고 main 은 운다). 항목 꼴 줄은 어느 칸에서도 표 구분 줄이 아니다 —
    // 세 칸까지면 항목, 넘으면 이음이다(146l269j)
    if (!(delimRow(next) && (loose || colsOf(next) < 4) && !LIST_ITEM.test(next.replace(/^[ \t]+/, '')) && cellCount(head) === cellCount(next))) return false
    rowOf[i] = rowCols = cellCount(head)   // 부르는 자리 다섯이 모두 이 줄에서 표를 연다
    return true
  }
  const itemC = () => (items.length ? { kind: 'list', offset: items.at(-1) } : null)
  // 씨 기억(seedRel)은 그 칸보다 왼쪽에서 시작하는 인용 줄에는 쓰지 않는다 — 그 줄은 가운데 항목 밖이라 GitHub 이 항목을 닫고
  // 새 인용을 연다. 칸 경계 없이 쓰던 동안 그 줄을 안쪽 항목 안 인용으로 읽어 다음 줄을 끊고 끊긴 링크를 놓쳤다 (2026-12-12 #120
  // Claude 16차 리뷰 MAJOR-A, 146l229 · 146l229b. 98cd942 가 낳았고 main 은 잡는다). 칸은 그 줄 컨테이너 몸 칸에서 잰다 — 절대 칸으로
  // 재던 동안 컨테이너 표지를 들여 쓴 줄(`   > > 글`)의 표지가 씨 칸과 같은 절대 칸에 와 항목 안으로 확실히 이어, 끊긴 링크를 놓치고
  // 항목 글의 맨 § 를 밝혔다 (2026-12-13 #120 Grok 18차 리뷰 MAJOR 둘, 146l231 · 146l231b). 씨 기억 아래에서 연 기억은 그 칸을 물려받는다 —
  // 같은 컨테이너(off)이고 그 기억이 바로 앞 줄까지 이어 왔을 때만. 목록이 닫힌 뒤 맨 인용의 새 기억에도, 빈 줄로 인용이 닫힌 뒤
  // 같은 칸의 새 인용 기억에도 옮기던 동안 그 인용의 둘째 줄에서 기억을 버려 한 링크를 끊었다 (2026-12-13 #120 Grok 19차 리뷰 MAJOR,
  // 146l232 · 146l232b · 19차 격자 orc47, 146l232c). 물려받지 않으면 씨 인용 안 새 블록 뒤가 헛경보로 는다(격자 orc48).
  // 씨 기억이 깊이를 모르는 것(deep — 앞 줄이 문단을 끝냈을 수 있는 줄이었다)이고 바로 앞 줄까지 이어 왔으면 버리지 않고 몸을 모르는
  // 기억(wrap)으로 바꾼다 — `> 2. 나` 처럼 씨 항목을 닫았을 수 있는 줄 뒤에서는 앞 줄도 항목 밖이었을 수 있어 그 칸 왼쪽 줄이 앞 줄의
  // 문단을 이을 수 있다. 버리던 동안 그 줄을 끊어 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어 22차 MAJOR-4, 146l240. main 은 잡는다).
  // 씨 칸을 지우던 첫 시안은 그 칸 왼쪽 줄을 항목 안으로 붙여 146l229 부류의 링크를 다시 놓쳤다(22차 격자 g2 · g3)
  const ghostQuote = (i, c, qb, fresh = false) => {
    const raw = lines[i].replace(/\r$/, '')
    const rel = colAt(raw.slice(0, raw.length - qb.length)) - quoteBodyCol(c, raw)
    if (gq?.seedRel !== undefined && gq.off === (c.offset ?? 0) && rel < gq.seedRel) gq = gq.deep && paraId[i - 1] === gq.pid ? { ...gq, list: false, col: 0, base: 0, state: 'wrap', seedRel: undefined } : null
    const [seed, seedOff] = [gq?.seedRel, gq?.off]
    const live = !!gq && (paraId[i - 1] === gq.pid || gq.kept === i - 1)
    readGhostQuote(i, c, qb, fresh)
    if (gq && seed !== undefined && gq.seedRel === undefined && !fresh && gq.off === seedOff && live) gq.seedRel = seed
  }
  // 문단 줄(from 부터 to 앞까지)이 모두 참조 정의인가 — 그런 문단 뒤의 `===` · `---` 는 setext 밑줄이 아니다. 줄마다 문단 머리부터
  // 복사해 다시 견주던 동안 긴 문단(참조 정의 · `[a` 줄 수만 줄)에서 제곱 시간이라 게이트가 멈췄다(#131 이 남긴 S2 · S4). 줄은
  // 바뀌지 않으니 머리(from)마다 처음 어긋난 줄(bad)까지만 한 번 견준다 — 같은 머리면 이어서 걷고, 답은 to 가 그 줄을 넘지 않는가다
  let refMemo = { from: -1, next: -1, bad: Infinity }
  const refsOnly = (from, to) => {
    if (refMemo.from !== from) refMemo = { from, next: from, bad: Infinity }
    for (; refMemo.bad === Infinity && refMemo.next < to; refMemo.next++) {
      if (!isLinkRefDef(lines[refMemo.next].replace(/\r$/, '').replace(CONTAINER_MARKS, ''))) refMemo.bad = refMemo.next
    }
    return to <= refMemo.bad
  }
  for (let i = start; i < n; i++) {
    const line = lines[i].replace(/\r$/, '')
    const blank = isBlank(line)
    joinNext = 0
    if (cutGq === i - 1 && ghostRead !== i - 1 && gq && gq.pid === paraId[i - 1]) gq = { ...gq, pid: -1, kept: -1 }   // 위 cutGq
    // 앞 줄이 readGhostQuote 를 지나지 않고(표지 없는 줄 · 기억보다 얕은 인용 줄) 펜스 · HTML · 들여 쓴 코드가 열린 기억(lit)의 문단에
    // 붙었으면 그 기억을 버린다. 그런 블록 안 줄은 게으른 이음이 될 수 없어 GitHub 은 그 줄에서 그 항목과 인용을 닫는다 — 주 판정은
    // 인용 안 목록에서 펜스를 열지 않아(144zzq) 그 줄을 문단의 게으른 이음으로 붙인다. 두던 동안 그 기억이 `> >` 에서 사슬(kept)을
    // 잇거나 아래 loose 로 뒤 인용 줄을 몸에 붙이고 끝 줄을 확실히 끊어 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어 25차 회귀 리뷰
    // 격자 · 25차 고침 시안의 lit 격자, 146l263–146l263e. 앞 꼴은 e02c015 가, 뒤 꼴은 그 전부터 낳았고 main 은 잡는다).
    // 펜스 기억에 loose 를 달지 않기만 하던 시안은 얕은 표 구분 줄(`> --- | ---`) 뒤에서 놓쳤다(146l263f · 146l263g).
    // 그 줄이 항목 줄(`> -` · `> 2. 나`)이면 GitHub 은 거기서 얕은 인용에 새 항목을 연다 — 위 판정은 그 줄을 게으른 이음으로 붙여 그
    // 항목을 모르니, 뒤는 빈 줄까지 그 문단에 approx 로 잇는다(빈 인용 줄은 항목 안일 수 있어 넘는다). 버리기만 하던 동안 `> -` 뒤
    // `>   > > [참고 §1` 을 확실한 새 문단으로 열고 `> > 다](plan.md)` 를 확실히 이어 § 를 밝혔다 (2026-12-13 #120 Claude 리뷰어 26차
    // 회귀 리뷰 MAJOR-1, 146l267. 2d15395 가 낳았고 main 은 운다). 빈 인용 줄이 낀 꼴은 그 전부터 링크를 놓치고 § 를 밝혔다
    // (26차 격자, 146l267b · 146l267c. main 은 잡는다). 대개 이 줄에서 그 블록이 닫히지만, 바깥 항목 몸 칸을 모르는 `>     >` 줄은
    // 아직 블록 안일 수 있다 — 그때 일찍 버리는 쪽은 헛경보로만 틀린다(26차 부류 탐색 NIT)
    if (gq?.state === 'lit' && i > 0 && paraId[i - 1] === gq.pid && ghostRead !== i - 1) {
      if (LIST_ITEM.test(quoteSplit(lines[i - 1]).body.replace(/^[ \t]+/, ''))) runs.push([i, paraId[i - 1], true, 0])
      gq = null
    }
    // 앞 줄이 열려 있었을 수 있는 항목을 닫았을 블록 줄이고 그 문단에 이어졌으면 approx — 위 pendAlt
    if (pendAlt === i - 1 && i >= 2 && paraId[i - 1] && paraId[i - 1] === paraId[i - 2]) approx[i - 1] = true
    // 앞 줄이 항목 기억의 문단에 approx 로 이은 몸 밖 줄이면 그 항목은 닫혔을 수 있다 — 위 bodyLine
    if (gq?.list && i > 0 && approx[i - 1] && paraId[i - 1] === gq.pid && bodyLine !== i - 1) gq.loose = true
    // 흉내 표 뒤 runs 가 이을 표지 없는 게으른 줄 — 위 ghostRun
    const ghostLazy = (!!table?.ghost || ghostRun) && !/^ {0,3}>/.test(line) && !/^[ \t>]*$/.test(line) && !runEnds(line) && !LIST_ITEM.test(line)
    ghostRun = ghostLazy
    if (ghostLazy && gq && (paraId[i - 1] === gq.pid || gq.kept === i - 1)) gq.kept = i
    const wasEmpty = emptyItem
    emptyItem = false
    listCtx[i] = list
    if (h) {
      // 인용은 `>` 없는 빈 줄에서 끝나고 그 안의 HTML 블록(1–5 꼴도)도 같이 닫힌다 — 펜스와 같은 규칙이다 (3차 리뷰, 144zzl)
      if (h.c && (blank ? h.c.kind === 'quote' : !fitsIn(h.c, line))) {
        h = null   // 컨테이너가 닫히면 그 안의 HTML 블록도 닫힌다 — 이 줄은 아래에서 새로 가른다
      } else {
        if (h.ghost) para[i] = literal[i] = true
        else html[i] = h.type
        hblock[i] = h.id
        const body = bodyIn(h.c, line)
        if (h.end ? h.end.test(body) : isBlank(body)) h = null
        continue
      }
    }
    if (f) {
      // 항목이 끝나면 그 안의 펜스도 닫힌다 — 이 줄은 아래에서 새로 가른다 (142e). 인용은 `>` 없는 빈 줄에서도 끝난다
      if (f.c && (blank ? f.c.kind === 'quote' : !fitsIn(f.c, line))) {
        f = null
      } else {
        fence[i] = true
        if (!fenceStep(f.fence, bodyIn(f.c, line)).fence) f = null
        continue
      }
    }
    if (ic) {
      // 들여 쓴 코드는 몸보다 네 칸 이상 들여 쓴 줄로 이어진다. 빈 줄은 사이에 낄 수 있다 — 인용 안에서는 `>` 만 있는 줄이다.
      if (ic.quote) {
        const inQuote = fitsIn(ic.c, line)
        if (inQuote && isBlank(bodyIn(ic.c, line))) continue
        if (inQuote && quoteIndentIn(ic.c, line) >= 4) {
          fence[i] = true
          continue
        }
        ic = null
      } else if (!blank) {
        if (colsOf(line) >= ic.offset + 4) {
          fence[i] = true
          continue
        }
        ic = null
      }
    }
    if (blank) {
      soft = null   // 맨 빈 줄은 인용을 다 닫는다 — 위 soft
      if (wasEmpty) items.pop()   // 빈 줄로 시작한 항목은 그 빈 줄에서 끝난다 (CommonMark: 항목은 빈 줄 하나까지만으로 시작한다)
      inPara = false   // 빈 줄은 문단·표를 끝내지만 내용이 있는 목록 항목은 닫지 않는다
      pc = null
      table = null
      qList = false
      qHtml = null
      continue
    }
    // 게으른 이음 줄이 아니면서 가장 안쪽 항목보다 덜 들여 쓴 줄은 그 항목을 닫는다.
    // 블록 시작인지는 그 줄이 들어가는 가장 깊은 항목의 몸으로 본다 — 원 줄로 보면 항목 몸 두 칸의 펜스·HTML 을
    // 인용 문단(`- > 인용`)의 이음으로 읽고 뒤 닫는 펜스를 여는 펜스로 읽었다 (3차 리뷰, 144zzj·144zzn)
    const relStart = isBlockStart(stripCols(line, items.filter((o) => colsOf(line) >= o).at(-1) ?? 0))
    const lazy = inPara && !fitsIn(pc, line) && !relStart
    // 열려 있었을 수 있는 항목을 이 줄이 닫았을 블록 줄이면 표시한다 — 위 pendAlt
    if (itemsMaybeOpen && !blank && colsOf(line) < itemsMaybeOpen.at(-1) && (relStart || !inPara)) {
      pendAlt = i
      itemsMaybeOpen = null
    }
    // 앞 줄을 흉내 문단에 approx 로 이었으면 이 줄이 그 문단을 끊지 못하는 항목 줄(`2)`)이어도 이음일 수 있다 — 위 판정은 몸 칸에
    // 못 미치는 그 줄을 게으른 줄이 아닌 새 항목으로 읽어 확실히 끊었다. 앞 줄이 GitHub 에서 맨 문단(빈 항목 뒤 `[참고`)이면 그 줄은
    // 그 문단을 잇는다(인용 안 문단의 게으른 이음 뒤에서는 새 목록을 연다). `> -` · `[참고` 뒤 `2) 나](nope.md)` 의 끊긴 링크를
    // 놓쳤다 (2026-12-13 #120 Claude 리뷰어 24차 부류 탐색 발견 1, 146l256. main 은 잡는다)
    if (!lazy && inPara && i > 0 && approx[i - 1] && paraId[i - 1] === cur && !fitsIn(pc, line) && LIST_ITEM.test(stripCols(line, items.filter((o) => colsOf(line) >= o).at(-1) ?? 0)) && !interruptsParagraph(stripCols(line, items.filter((o) => colsOf(line) >= o).at(-1) ?? 0))) {
      joinNext = cur
      cutGq = i   // 위 cutGq
    }
    // `>` 없는 새 블록이면 인용이 끝났다 — 항목 몸에서 본다. 원 줄을 보던 동안 `- > - 가` 뒤 `⇥>⇥> 글`(탭으로 시작한 항목 안 인용)에서
    // qList 를 꺼 첫 표지 자리 비교가 꺼졌다 (2026-12-12 #120 Claude 11차 리뷰 MAJOR-2, 146l189). 흉내 표 뒤 게으른 줄은 끄지 않는다 — 위 ghostRun
    if (!lazy && !ghostLazy && !/^ {0,3}>/.test(stripCols(line, items.filter((o) => colsOf(line) >= o).at(-1) ?? 0))) {
      qList = false
      qHtml = null
    }
    // 이 줄이 연 항목들(한 줄에 여럿이면 차례로)과 가장 안쪽 몸 — 아래 항목 분기도 쓴다
    let inner = items.at(-1) ?? 0
    let body = line
    const opened = []
    if (!lazy) {
      const itemsBefore = items.slice()
      while (items.length && colsOf(line) < items.at(-1)) items.pop()
      // 흉내 표 뒤 게으른 줄이 항목을 닫았다 — GitHub 은 열린 채일 수 있다. 위 itemsMaybeOpen
      if (ghostLazy && items.length < itemsBefore.length) itemsMaybeOpen = itemsBefore
      // 항목이 열려 있는지 모르는 동안(위 itemsUnsure) 그 항목을 닫는 줄의 문단은 앞 문단에 approx 로 잇는다
      if (itemsUnsure && items.length < itemsUnsure) {
        if (inPara) {
          joinNext = cur
          cutGq = i   // 위 cutGq
        }
        itemsUnsure = 0
      }
      // 펜스는 가장 안쪽 항목의 몸에서 열린다. 이 줄이 새 항목을 열면(한 줄에 표지가 여럿이면 차례로) 표지 뒤가 몸이다.
      // 문단을 잇는 자리에서는 문단을 끊는 표지만 새 항목이다 — `2.` 같은 번호는 문단의 글이다.
      inner = items.at(-1) ?? 0
      body = stripCols(line, inner)
      // body 첫 글자의 칸 — 항목 몸에서는 inner 와 같지만 각주 몸은 그 컨테이너 칸(+4)이 아니라 `]:` 와 공백 뒤에서 시작한다.
      // 표지 뒤 탭은 이 칸에서 센다 (GFM 은 줄의 칸으로 탭을 편다)
      let bcol = inner
      // 항목 표지와 각주 정의를 번갈아 더 열 것이 없을 때까지 연다 — 각주 몸도 블록을 연다(`[^a]: - 가` 는 각주 안 항목,
      // `[^a]: [^b]: 가` 는 각주 안 각주). 각주를 한 번 열고 멈추던 동안 그 몸의 항목 몸 칸을 몰라 게으른 `나](nope.md)` 를 확실한
      // 새 문단으로 끊고 몸 칸 줄 `글 §1` 을 코드로 숨겼으며(Claude 리뷰어 29차 부류 탐색 A), 항목 몸 칸에 못 미친 게으른 `-|-` 를
      // 각주 몸 칸의 구분 줄로 받아 표를 열어 끊긴 링크를 놓쳤다(29차 회귀 리뷰 발견 1). 항목 안 각주 꼴은 da5875a 가, 맨 위 각주 안
      // 항목 · 겹친 각주 · 표지 뒤 탭은 2829086 이, 각주 안 항목 둘째 문단의 표는 8856664 가 낳았다 (2026-12-14 #120, 146l273–146l273h ·
      // 146l273t. main 은 잡거나 운다)
      let more = !(inPara && fitsIn(pc, line) && !interruptsParagraph(body))
      // 표지 · 각주 머리를 떼는 동안 body 는 처음 body(whole)의 꼬리 `whole.slice(o)` 다 — 자르지 않고 자리(o)만 민다. 표지마다 남은
      // 줄을 다시 자르고 THEMATIC · LIST_HEAD 로 끝까지 다시 훑던 동안 맨 표지 줄기에서 제곱 시간이었다 (하네스 154w). 넓은 표지(아래)만
      // 꼬리가 아닌 body 를 만들고, 그 body 는 공백 넷 이상이나 공백뿐으로 시작해 표지 · 수평선 · 각주 머리 어느 것도 더 열지 못한다
      const whole = body
      let o = 0
      const lastEnd = more ? lastLineEnd(whole) : -1
      const thematicAt = more ? thematicFrom(whole) : Infinity
      while (more) {
        for (let m; !(o >= thematicAt && THEMATIC.test(whole.slice(o))) && (m = listHeadAt(whole, o, lastEnd)); ) {
          // 표지 뒤 공백이 들여쓰기 폭이다. 내용이 없거나 공백이 다섯 칸 이상이면 폭은 표지 + 1 이고, 다섯 칸 이상이면
          // 남은 공백째 내용이 들여 쓴 코드다 — 펜스가 아니다 (142q·142r·142s).
          let wsEnd = m.end
          while (whole[wsEnd] === ' ' || whole[wsEnd] === '\t') wsEnd++
          // 탭은 다음 4 의 배수 칸까지다 — 칸은 줄 머리부터 센다. 늘 네 칸으로 세면 `- ` 뒤 탭(두 칸)을 넓다고 본다 (142w·142x)
          const from = bcol + m.lead + m.mark
          let col = from
          for (let k = m.end; k < wsEnd; k++) col = whole[k] === '\t' ? col + 4 - (col % 4) : col + 1
          const width = col - from
          const narrow = wsEnd < whole.length && width < 5
          inner += m.lead + m.mark + (narrow ? width : 1)
          opened.push(inner)
          o = wsEnd
          if (narrow) {
            bcol = col
            continue
          }
          // 넓으면 표지 뒤 한 칸만 쓰고 남은 칸은 공백으로 남긴다 — 탭 글자를 통째로 떼면 탭의 남은 칸이 사라져
          // 들여 쓴 코드가 펜스로 열린다 (142wc·142wd)
          body = ' '.repeat(Math.max(width - 1, 0)) + whole.slice(o)
          bcol = from + 1
          more = false
          break
        }
        if (!more) break
        // 각주 정의는 문단 안에서도, 항목 표지 뒤(`- [^b]: `)에서도 연다 — 틀려도 코드를 산문으로 읽는 쪽(경보)으로만 틀린다. 항목 뒤에서
        // 열지 않던 동안 각주 몸 칸(+4)을 몰라 `- [^b]: [참고 §1 | y` · `        -|-` 의 표를 거절해 § 를 밝히고 게으른 `  -|-` 를 구분 줄로
        // 받아 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어 28차 부류 탐색 발견 3, 146l272e–146l272g. § 는 8856664 가 낳았고 링크는
        // 1차 리뷰 판부터 놓쳤다. main 은 잡는다)
        FOOTNOTE_HEAD_AT.lastIndex = o
        const fn = FOOTNOTE_HEAD_AT.exec(whole)
        more = !!fn
        // 각주 이름의 칸은 UTF-8 바이트로 센다 — cmark-gfm 은 블록 머리를 ASCII 로 여겨 글자마다 바이트만큼 칸을 민다. 칸을 달리 재던 동안
        // `[^가1]: -⇥` 뒤 탭 폭을 GitHub 과 달리 재 항목 몸 칸을 틀리고 끊긴 링크를 놓쳤다(2829086 부터, 146l273u). 거울 꼴의 § 는 글자로 센
        // 30차 시안만 밝혔다(146l273v) (2026-12-14 #120 30차 고침의 바이트 격자. main 은 잡는다)
        if (fn) {
          inner += 4
          opened.push(inner)
          for (const ch of fn[0]) bcol = ch === '\t' ? bcol + 4 - (bcol % 4) : bcol + Buffer.byteLength(ch)
          o += fn[0].length
        } else body = whole.slice(o)
      }
      for (const x of opened) items.push(x)   // 펼침 인자는 한 줄의 표지가 십몇만 개면 스택을 넘쳤다 (하네스 154w)
      emptyItem = opened.length > 0 && isBlank(body)
      const open = fenceStep(null, body)
      if (open.mark) {
        fence[i] = true
        f = { fence: open.fence, c: inner ? { kind: 'list', offset: inner } : null }
        if (opened.length) {
          list = true
          listCtx[i] = true
        }
        inPara = false
        pc = null
        table = null
        continue
      }
      // 들여 쓴 코드 — 문단을 잇지 않는 자리에서 몸(가장 안쪽 항목의 내용 칸, 없으면 줄 머리)보다 네 칸 이상 들여 쓴 줄
      // (CommonMark 4.4, GitHub 렌더로 확인 — 하네스 143 계열). **문단은 끊지 못한다** — 문단 뒤의 들여 쓴 줄은 이음이다.
      // 새 항목을 연 줄은 표지 뒤 넓은 공백째 몸이 코드다. 표는 문단이 아니라 표 바로 뒤의 들여 쓴 줄도 코드다.
      const rel = opened.length ? indentOf(body) : colsOf(line) - inner
      if ((!inPara || opened.length) && rel >= 4) {
        fence[i] = true
        ic = { offset: inner }
        table = null
        if (opened.length) {
          list = true
          listCtx[i] = true
        }
        inPara = false
        pc = null
        continue
      }
    }
    if (inPara && fitsIn(pc, line)) {
      const body = bodyIn(pc, line)
      if (pc?.kind === 'quote') {
        // 인용 안에서 `>` 만 있는 줄은 빈 줄이다 — 문단이 끝난다 (GitHub 렌더, 하네스 143 계열). 인용 안 항목이 연 HTML 블록도
        // 닫는다(위 qHtml) — 두던 동안 그 뒤 `>   - [참고 §1` 을 블록 안으로 보아 GitHub 이 그리는 링크 글 안 § 에 울었다(146l275e)
        if (isBlank(body)) {
          inPara = false
          pc = null
          if (!qHtml?.end) qHtml = null
          continue
        }
        // 인용 안의 펜스는 문단을 끊는다 — 항목 첫 줄의 인용 안 목록(`list`) 뒤는 몸 칸을 모르니 열지 않는다
        const qf = pc.list ? {} : fenceStep(null, body)
        if (qf.mark) {
          fence[i] = true
          f = { fence: qf.fence, c: pc }
          inPara = false
          pc = null
          continue
        }
      }
      if (UNDERLINE.test(body) && paraStart >= 0 && !refsOnly(paraStart, i)) {
        setext[i] = paraStart + 1   // setext 밑줄 — 위 문단이 헤딩이 된다 (headingsOf)
        inPara = false
        pc = null
        continue
      }
      const hs = htmlStart(body, true)
      if (hs) {
        openHtml(i, hs, pc, body)
        if (qList) runs.push([i, ++pid])   // 인용 안 목록 뒤 — 아래 인용 첫 줄의 HTML 과 같다 (146l136)
        inPara = false
        pc = null
        continue
      }
      // 문단을 끊는 줄(헤딩 등)은 문단의 마지막 줄이 아니므로 표 머리도 아니다 (129y)
      if (!interruptsParagraph(body) && tableHead(i, body, pc, curGhost)) {
        table = { c: pc }   // 표가 문단을 끊었다 — 다음 줄(구분 줄)부터 빈 줄·새 블록 전까지가 행이다
        ghostTable(i)
        inPara = false
        pc = null
        continue
      }
      // 몸 칸을 모르는 항목(`> - > 글`)에 붙는 들여 쓴 `>` 줄은 그 항목 속 인용의 이음일 수 있다 — 위 판정대로 새 블록을 열되
      // 그 문단을 approx 로 잇는다 (Claude 7차 리뷰 MINOR-2, 146l102)
      if (curItem && /^[ \t]+>/.test(body)) joinNext = cur
      if (!interruptsParagraph(body)) {
        para[i] = true
        paraId[i] = cur
        // 흉내 문단에 붙는 바깥 이음 줄 — 맞은 컨테이너가 그 문단이 아니라 항목 줄은 번호가 무엇이든 새 목록일 수 있다(146l59·
        // 146l60). 문단을 끝낼 수도 있는 줄(mayEnd)은 다 그렇다 — 흉내 문단은 위 갈래가 setext 밑줄로 받지 않고(paraStart -1),
        // 인용 속 항목 뒤에서는 펜스를 열지 않으며, 항목 글 칸 밖인지 모르니 네 칸 들여 쓴 `***`·`# 글` 도 모른다(146l83–146l87,
        // Grok 7차 리뷰 · GitHub 격자). 끊지 않고 approx 로 잇는다 — 항목 글 칸 밖의 `===` 는 GitHub 도 잇는다(144zm).
        // 흉내 문단이 반드시 열린 맨 문단이 아니면(curSure) 무엇이든 approx 다(146l80)
        // 항목 글이면 글 칸을 모르니 머리 공백을 다 뗀 글로 본다 — 인용의 글 칸은 알아서 들여 쓴 `# 글` 은 이음이다.
        // 인용 안 목록 뒤(qList)의 흉내 문단도 그렇다 — 위 몸은 바깥 인용에서 잰 것이라 사이 항목이 삼키는 들여쓰기를 못 뺀다.
        // 그 몸으로 재던 동안 `- > - > - 가` · `  >   > [글 §1` 뒤 `  >      > > 나](plan.md)` 의 `>` 를 이음 글로 읽어 확실히 잇고
        // § 를 밝혔다 — GitHub 은 그 줄에서 새 인용을 연다 (2026-12-13 #120 Claude 리뷰어 19차 격자, 146l235).
        // 인용 안 목록 뒤의 확실한 문단도 그렇다 — 빈 줄 뒤 `>   글` 처럼 위 판정이 확실히 연 문단도 사이 항목 안일 수 있다. 흉내 문단만
        // 보던 동안 `>     > 다](plan.md)` 를 이음 글로 읽어 확실히 잇고 § 를 밝혔다 — GitHub 은 그 줄에서 항목 안 새 인용을 연다
        // (2026-12-13 #120 Claude 리뷰어 22차 MAJOR-6, 146l242 · 146l242b. main 은 운다)
        const tb = curItem || qList ? body.replace(/^[ \t]+/, '') : body
        approx[i] = !curSure || (curGhost || qList) && mayEnd(tb)
        // 문단을 끝냈을 수도 있는 줄 뒤는 그 문단인지 모른다 — 표 구분 줄이었으면 뒤 줄은 표의 행(칸마다 따로)이다 (행 격자, 146l129)
        if (approx[i]) unsure()
        // 그 이음 줄이 들여 쓴 `>` 줄이거나 문단을 끝냈을 수 있는 줄이면 그 문단의 기억을 믿지 않는다.
        // · 깊이를 모른다(deep) — 항목 몸 안 인용이 더 깊은 인용을 열었을 수 있다(`>     > > 나`). 두던 동안 그 뒤 더 깊은 줄
        //   (`>    > > 글](nope.md)`)을 끊어 GitHub 이 한 문단으로 그리는 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어 19차 격자, 146l234)
        //   문단을 끝냈을 수 있는 줄(`> 2. 나` 는 씨 항목을 닫는 새 목록일 수 있다) 뒤도 그렇다 — 씨 기억이면 ghostQuote 가 그 칸 왼쪽
        //   줄에서 버리지 않고 몸을 모르는 기억으로 바꾼다 (2026-12-13 #120 Claude 리뷰어 22차 MAJOR-4, 146l240. main 은 잡는다)
        // · 빈 항목의 닫힌 기억(closed)은 몸을 모르는 기억(wrap)이 된다 — 이은 줄은 그 빈 항목 안 문단일 수 있다. 닫힌 채 두던 동안
        //   다음 줄을 끊어 끊긴 링크를 놓쳤다 (22차 격자 g3, 146l238c)
        // · 그 문단의 기억이 없으면 들여 쓴 `>` 줄로 몸을 모르는 기억을 세운다(deepGhost). 항목 글(curItem)의 기억에만 손대던 동안
        //   빈 인용(`>   >`) 뒤나 앞 줄이 항목 글 표시를 지운 뒤 그 다음 줄을 끊어 GitHub 이 항목 안 인용의 한 문단으로 그리는 끊긴
        //   링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어 22차 MAJOR-2, 146l238 · 146l238b. main 은 잡는다). 그 기억에 deep 은 두지 않는다
        //   — 붙였을 때 격자에서 놓침은 그대로이고 헛경보만 늘었다. 그렇게 이은 줄 사이의 백틱이 코드 스팬으로 짝지어 링크를 삼키는 일은
        //   링크 색인이 막는다(linkIndex 의 approx 를 건너는 스팬, 146l244)
        if (approx[i] && (/^[ \t]+>/.test(body) || mayEnd(tb))) {
          if (gq?.pid === cur) {
            gq.deep = true
            if (gq.state === 'closed') gq.state = 'wrap'
          } else if (/^[ \t]+>/.test(body)) deepGhost(i, pc, body.replace(/^[ \t]+/, ''))
        }
        continue
      }
    } else if (inPara && !relStart) {
      if (tableHead(i, line, pc, curGhost)) {
        table = { c: pc }   // 게으른 이음 줄도 문단의 마지막 줄이라 표 머리가 된다 — 구분 줄은 그 컨테이너 안이다 (129z)
        ghostTable(i)
        inPara = false
        pc = null
        continue
      }
      para[i] = true   // 게으른 이음 줄
      paraId[i] = cur
      // 게으른 줄은 블록을 열지 않는 글이라(relStart) 흉내 문단이 반드시 열린 맨 문단이면 반드시 잇는다 (146l72)
      approx[i] = !curSure
      if (approx[i] && items.length) itemsUnsure = Math.max(itemsUnsure, items.length)   // 위 itemsUnsure
      continue
    }
    inPara = false
    pc = null
    if (table && fitsIn(table.c, line)) {
      const row = bodyIn(table.c, line)
      // 인용 안에서 `>` 만 있는 줄은 빈 줄이라 표를 끝내고, 네 칸 이상 들여 쓴 줄은 코드다 (143 계열)
      if (isBlank(row)) {
        table = null
        continue
      }
      // `|` 하나뿐인 행은 칸이 없다 — GitHub 은 표를 끝내고 그 줄을 문단으로 그린다. 다음 들여 쓴 줄은 이음이다 (144o)
      if (cellCount(row) === 0) {
        startPara(i, table.c)
        table = null
        continue
      }
      if (table.c?.kind === 'quote' && quoteIndentIn(table.c, line) >= 4 && !qList) {
        fence[i] = true
        ic = { quote: true, c: table.c }
        table = null
        continue
      }
      // 표의 행도 앞 줄까지 이어 온 기억의 사슬을 잇는다 — 표든 게으른 글이든 그 항목은 이어진다. 행에서 사슬을 끊던 동안 `> > - 가` ·
      // `> | - |` 뒤 빈 인용 줄 너머 항목 안 인용을 항목 밖 확실한 문단으로 열어 다음 줄을 확실히 잇고 § 를 밝혔다
      // (2026-12-13 #120 Claude 리뷰어 23차 부류 탐색 C, 146l249. main 은 운다)
      if (!isBlockStart(row)) {
        if (gq && (paraId[i - 1] === gq.pid || gq.kept === i - 1)) gq.kept = i
        rowOf[i] = rowCols
        continue   // 표의 행
      }
    }
    table = null
    // 목록 항목·인용·헤딩 줄은 표 머리가 아니다 — 목록 항목의 내용은 표 머리일 수 있다 (아래, 129w·129x).
    // 블록 시작은 위의 이음 판정처럼 항목의 몸으로 본다 — 원 줄로 보면 깊이 들여 쓴 항목 줄을 표 머리로 읽었다 (4차 리뷰, 144zzo)
    // 표 머리의 칸은 가장 안쪽 항목(각주 정의도 든다)의 몸에서 잰다 — 항목 안 빈 줄·헤딩·펜스 뒤의 새 문단도 여기로 온다. 원 줄로
    // 재던 동안 `- a` · 빈 줄 · `  [참고 §1 | x` · `    -|-` 의 표를 거절해 § 를 밝혔고(8856664 가 낳았다), 항목 몸 칸에 못 미친 게으른
    // `-|-` 를 구분 줄로 받아 끊긴 링크를 놓쳤고 항목 몸 두 칸의 `| - |` 도 거절해 § 를 밝혔다(둘 다 1차 리뷰 판부터) (2026-12-13 #120
    // Claude 리뷰어 28차 회귀 리뷰 MAJOR-1 · 부류 탐색 발견 1·2 · Grok 28차 회귀 리뷰, 146l272–146l272d · 146l272l · 146l272m. main 은 잡는다)
    if (!relStart && tableHead(i, line, itemC())) {
      table = { c: itemC() }   // 표의 머리 — 다음 줄(구분 줄)부터 빈 줄·새 블록·컨테이너 밖 줄 전까지가 행이다
      if (indentOf(line) === 0) list = listCtx[i] = false
      continue
    }
    const hs = htmlStart(line, false)
    if (hs) {
      if (indentOf(line) === 0) list = false
      openHtml(i, hs, itemC(), line)   // 항목 안에서 열린 블록은 항목이 끝나면 같이 닫힌다 (143 계열)
      continue
    }
    // 이 줄이 연 항목(한 줄에 여럿이면 가장 안쪽)의 몸 — `- - 항목` 의 `항목` 도 문단이다 (144n)
    if (opened.length) {
      list = true
      listCtx[i] = true
      if (isBlank(body)) continue
      const c = { kind: 'list', offset: inner }
      const ih = htmlStart(body, false)
      if (ih) openHtml(i, ih, c, body)
      else if (tableHead(i, body, c)) {
        table = { c }   // 항목 첫 줄이 표 머리다 (129w)
        // 항목 글이 인용(`- > 글`)이면 그 표는 흉내다 — 아래 인용 첫 줄과 같다 (146l101)
        if (/^ {0,3}>/.test(body)) {
          paraId[i] = cur = ++pid
          runs.push([i + 1, cur])
          table.ghost = true   // 위 ghostRun
        }
      }
      else if (startsParagraph(body)) startPara(i, c)
      // `- > 인용` — 항목 안의 인용이다. 컨테이너를 목록으로 두면 뒤의 `  >     글` 을 문단을 끊는 새 인용으로 읽어
      // 그 몸을 코드로 숨겼다 — GitHub 은 인용 문단의 이음으로 그린다 (2026-12-10 교차검증 리뷰, 144m·144zr).
      // 첫 줄의 인용 몸도 가른다 — `- > ```` 는 펜스다. 그것을 문단으로 치면 닫는 줄이 펜스를 연다 (재리뷰, 144zw·144zx).
      // 인용 몸이 목록 항목(`- > - 항목`)이면 그 몸 칸을 모르므로 뒤에서 펜스를 열지 않는다 — 틀려도 경보 쪽이다
      else if (/^ {0,3}>/.test(body)) {
        const qc = { kind: 'quote', offset: inner }
        const qb = afterQuote(body, inner)
        const qf = fenceStep(null, qb)
        const qh = htmlStart(qb, false)   // `- > <div>` — 문단으로 치면 블록 안의 `>⇥```` 가 펜스를 열었다 (4차 리뷰, 144zzp)
        if (qf.mark) {
          fence[i] = true
          f = { fence: qf.fence, c: qc }
        } else if (qh) openHtml(i, qh, qc, qb)
        else if (LIST_ITEM.test(qb.replace(/^[ \t]+/, ''))) {
          qList = true
          qHtml = itemHtml(qb)   // 위 qHtml (`- > - <div>`, 146l275b · `- > - <style>`, 146l280b)
          startPara(i, { ...qc, list: true }, true)
          // 그 글도 몸 칸을 모르는 항목의 글이다(curItem) — 인용 첫 줄의 `> - 항목` 과 같다(146l102). 빠뜨린 동안 `- > - > [글` 뒤
          // `  >   > 글](nope.md)` 를 새 블록으로 끊어 그 끊긴 링크를 놓쳤다 (2026-12-12 #120 14차 격자, 146l221)
          curItem = true
          itemQD = bodyQD(qb)
          seedItemQuote(i, qc, qb)
        } else if (/^ {0,3}>/.test(qb)) ghostQuote(i, qc, qb.replace(/^ +/, ''), true)
        // 각주 정의로 연 흉내 문단은 맨 문단이 아니다 — `- > [^b]: [참고 §1` 뒤 각주 몸의 `  >     > 다](plan.md)` 를 확실히 이어 § 를
        // 밝혔다 (2026-12-14 #120 Claude 리뷰어 29차 부류 탐색 B, 146l273o. 2829086 부터 밝히고 main 은 운다)
        else startPara(i, qc, true, startsParagraph(qb) && !FOOTNOTE_DEF.test(qb))
      }
      continue
    }
    if (indentOf(line) === 0) list = false
    listCtx[i] = list
    // 인용인지는 항목의 몸으로 본다 — 원 줄의 `^ {0,3}>` 만 보면 네 칸 넘게 들여 쓴 항목 안 인용을 놓쳐
    // 그 뒤 게으른 이음 줄을 코드로 숨겼다 (3차 리뷰, 144zzi)
    const q0 = inner ? body : line
    const q = /^ {0,3}>/.test(q0) ? [q0, afterQuote(q0, inner)] : null
    if (q) {
      // 항목 안의 인용은 그 항목 칸을 안다 — 모르면 0열 `>` 줄(GitHub 에서는 새 인용)까지 펜스를 잇는다 (재리뷰, 144zza)
      const c = inner ? { kind: 'quote', offset: inner } : { kind: 'quote' }
      const qf = fenceStep(null, q[1])
      if (qf.mark) {
        fence[i] = true
        f = { fence: qf.fence, c }
        continue
      }
      if (!isBlank(q[1]) && (inner ? quoteIndentIn(c, line) : quoteIndent(line)) >= 4) {
        if (qList) {
          startPara(i, c, true)   // 인용 안 목록 뒤 — 항목의 몸 칸을 모르니 코드로 읽지 않는다 (144b)
          deepGhost(i, c, q[1].replace(/^[ \t]+/, ''))
          continue
        }
        fence[i] = true
        ic = { quote: true, c }
        continue
      }
      // 여기 온 몸의 머리 공백은 들여 쓴 코드가 아니다 — `>⇥글` 의 탭도 글의 머리다 (143r, 144j)
      const qb = q[1].replace(/^[ \t]+/, '')
      // 앞 항목이 연 HTML 블록 안일 수 있는 들여 쓴 줄 — 위 qHtml. 들여 쓰지 않은 줄은 그 항목 밖이라 블록이 닫혔다
      // 빈 인용 줄은 1–5 꼴 블록을 닫지 않는다 — 위 qHtml (`>` 둘, 146l280c)
      const inHtml = !!qHtml && /^[ \t]/.test(q[1])
      if (!inHtml && !(qHtml?.end && isBlank(q[1]))) qHtml = null
      if (LIST_ITEM.test(qb)) qList = true
      // 인용 몸의 각주 정의(`> [^b]: `)는 그 몸 칸(+4)을 들지 않는다 — 흉내 문단으로 둔다. 인용 몸에서 세 칸까지 들여 쓴 구분 줄은
      // 흉내 표로, 네 칸 이상은 흉내 문단의 mayEnd 가 approx 로 잇는다. 인용 몸 칸으로 재던 동안 `> [^b]: [참고 §1 | y` · `>     -|-` 의
      // 표를 거절해 § 를 밝히고 게으른 `> -|-` 를 구분 줄로 받아 끊긴 링크를 놓쳤다 (2026-12-13 #120 Claude 리뷰어 28차 부류 탐색 발견 3,
      // 146l272h · 146l272i · 146l272o. § 는 8856664 가 낳았고 링크는 1차 리뷰 판부터 놓쳤다. main 은 잡는다)
      const qfn = FOOTNOTE_DEF.test(qb)
      const qh = htmlStart(qb, false)
      if (qh) {
        openHtml(i, qh, c, qb)
        // 인용 안 목록 뒤의 HTML 블록은 그 항목 안일 수 있다 — 항목이 끝나는 줄에서 GitHub 은 블록을 닫는데 위 판정은 몸 칸을 몰라
        // 인용 끝까지 잇는다. 흉내 표처럼 그 줄부터 approx 로 잇는다 (Claude 8차 리뷰 MINOR-4c, 146l136)
        if (qList) runs.push([i, ++pid])
      }
      else if (tableHead(i, qb, c)) {
        table = { c }   // 인용 첫 줄의 표 — `>` 없는 줄은 행도 이음도 아니다 (143 계열)
        // 첫 줄이 항목·인용이면 그 표는 흉내다 (146l90·146l91, 뒤는 runs). 인용이면 그 줄도 앞 인용 안 인용 문단의 이음일 수
        // 있어 ghostQuote 로 가른다(146l104) — 그것이 연 문단 상태는 되돌린다: 위 판정은 표다
        if (qb.startsWith('>')) {
          ghostQuote(i, c, qb)
          inPara = false
          pc = null
          runs.push([i + 1, cur])
          table.ghost = true   // 위 ghostRun
        } else if (LIST_ITEM.test(qb) || qfn) {
          paraId[i] = cur = ++pid
          runs.push([i + 1, cur])
          table.ghost = true
        }
      }
      else if (startsParagraph(qb)) startPara(i, c, qfn || inHtml)
      // `> - 항목`·`> > 인용` (144a·144l). 인용 안 목록은 항목의 몸 칸을 모르므로 뒤에서 펜스를 열지 않는다 — `- > - 항목` 과
      // 같다. 열면 항목 안 펜스(GitHub 은 다음 줄에서 닫는다)를 뒤 산문까지 잇는다 (4차 리뷰, 144zzq)
      else if (LIST_ITEM.test(qb)) {
        startPara(i, { ...c, list: true }, true, plainItem(qb) && !inHtml)
        qHtml = itemHtml(qb) ?? qHtml   // 위 qHtml (`> - <div>`, 146l275)
        curItem = true
        itemQD = bodyQD(qb)
        seedItemQuote(i, c, qb)
      }
      else if (qb.startsWith('>')) {
        ghostQuote(i, c, qb)
        // 블록 안일 수 있는 `>   > [참고 §1` 도 확실한 인용 문단이 아니다 — 위 qHtml (`>   # h` 뒤, 146l275f)
        if (inHtml) unsure()
      }
      continue
    }
    // 항목 안의 문단은 항목의 몸으로 가른다 — 줄 머리 네 칸은 항목 안에서는 들여쓰기가 아니다 (144f·144g)
    soft = null   // 인용 밖 줄 — 위 soft
    const lc = itemC()
    const lb = bodyIn(lc, line)
    // 항목 안 깊이 들여 쓴 HTML 블록 — 블록의 끝은 따르되 줄은 HTML 로 표시하지 않는다(`ghost`). headingsOf 가 첫 줄을
    // 모르는 꼴로 센다(129s). 문단으로 치면 블록 안의 펜스 줄이 펜스를 열어 뒤 산문을 숨겼다 (3차 리뷰, 144zzm)
    const dh = lc && htmlStart(lb, false)
    if (dh) {
      literal[i] = true
      hblock[i] = ++hid
      if (!dh.end || !dh.end.test(lb)) h = { ...dh, c: lc, ghost: true, id: hid }
    } else if (startsParagraph(lb)) startPara(i, lc)
  }
  // 마지막 줄이 열려 있었을 수 있는 항목을 닫았을 블록 줄이다 — 위 pendAlt (146l258c)
  if (pendAlt === n - 1 && n >= 2 && paraId[n - 1] && paraId[n - 1] === paraId[n - 2]) approx[n - 1] = true
  // 흉내 표 뒤를 잇는다 — 빈 줄(`>` 만 있는 줄도, 146l168)이나, 컨테이너 표지를 뗀 몸이 세 칸 이하로 들여 쓴 헤딩·가로줄·펜스·
  // 문단을 끊는 HTML·문단을 끊는 항목 줄(글 있는 `-`·`1.`, 146l164)에서 멈춘다. 그런 줄은 GitHub 이 어느 컨테이너로 읽든(이어진
  // 자리든 게으른 자리든) 문단을 끝낸다. 그 밖의 줄(`2.`·빈 항목·`===`·네 칸 이상 들여 쓴 줄)은 읽기에 따라 이음일 수 있어
  // 잇는다 (146l115)
  // 확실하지 않게 이은 줄이 HTML 블록을 열었을 수 있다 — 게으른 자리의 `<a>` 는 GitHub 이 블록을 연다. 그 블록은 빈 줄까지 뒤
  // 줄(`> - 글` 등)을 삼키고, 위 판정은 그 줄에서 확실한 새 문단을 연다. 빈 줄까지 approx 로 잇는다 (runs 의 셋째 값, 146l163)
  for (let i = 0; i < n; i++) if (approx[i] && opensHtml(lines[i], true)) runs.push([i + 1, 0, true, quoteSplit(lines[i]).depth])
  // 펜스도 같다 — 위 판정이 펜스로 열지 않은 줄의 몸이 펜스 표지면(인용 속 항목 뒤 "> ```", 위 판정은 인용 안 목록에서 펜스를
  // 열지 않는다 — 144zzq) GitHub 에서는 그 줄이 펜스를 열었을 수 있다. 그 펜스는 뒤 줄(`> - 나`)을 삼키는데 위 판정은 그 줄에서
  // 확실한 새 문단을 열어 뒤 게으른 줄·새 인용 줄을 확실히 잇고 링크 글 안 § 를 밝혔다. 빈 줄까지 approx 로 잇는다
  // (`> - 가` · "> ```" · `> - 나` 뒤 `[참고 §1` · `> 다](plan.md)`, 2026-12-13 #120 Claude 리뷰어 24차 부류 탐색 발견 2,
  // 146l257 · 146l257b. main 은 운다). 그 줄이 approx 가 아니어도 같다 — 두 겹 인용의 항목 기억이 연 펜스 뒤 몸 밖 펜스 줄
  // (`> > - ```` · `> >   코드` 뒤 "> > ```")은 위 판정이 끊기만 하고 열지 않는다. approx 줄만 보던 시안은 그 뒤 `> > - 나` 를 확실한
  // 새 항목으로 열어 § 를 밝혔다 (24차 고침 시안의 펜스 격자, 146l259 · 146l259b. 7c0697e 도 밝히고 main 은 운다). 항목 기억이
  // 자기가 연 펜스 안으로 아는 줄(ghostFenced)은 뺀다 — 그 펜스를 닫는 줄에서 시작하던 시안은 그 뒤 항목 안 문단의 링크를 approx 로
  // 보아 § 를 울었다 (146l49 · 146l126)
  for (let i = 0; i < n; i++) if (!fence[i] && !html[i] && !literal[i] && !ghostFenced[i] && fenceStep(null, looseBody(lines[i])).mark) runs.push([i + 1, 0, true, quoteSplit(lines[i]).depth])
  // 끝 표시가 있는 블록(1–5 꼴, 다섯째 값)은 같은 깊이 빈 줄을 넘어 끝 표시까지 이어진다 — 그 블록이면 끝 표시를 본 뒤의 같은 깊이 빈
  // 줄이나 더 얕은 빈 줄(블록을 연 인용이 닫힌다)에서 멈춘다. 꼴을 가리지 않고 같은 깊이 빈 줄에서 멈추던 동안 `> > <textarea>` · `> >`
  // 뒤 `> > [참고 §1` 을 확실한 문단으로 이어 GitHub 이 블록 날글로 그리는 § 를 밝혔다 (2026-12-14 #120 Claude 리뷰어 32차 부류 탐색
  // MAJOR-1, 146l282–146l282e. f86c8af 부터 밝히고 main 은 운다). 끝 표시 전의 빈 줄에서 멈추지 않는 것은 그 줄이 블록이 아니라
  // 문단이었어도 경보 쪽이다. 다섯째 값은 흉내 인용의 HTML 갈래만 넘긴다 — 게으른 자리 HTML 줄과 runs 가 이은 줄이 연 블록에 넘기던
  // 시안은 돌연변이 시험 · 격자에서 판정을 바꾸지 않거나 헛경보만 더했다 (2026-12-14 #120 32차 고침)
  for (const [from, own, open, depth, end0] of runs) {
    // 앞 runs 가 이미 이은 줄에서 시작하면 그 문단에 잇는다 — 새 번호로 덮으면 흉내 표 뒤 링크가 그 줄에서 갈렸다 (146l143).
    // 번호가 0 이면 앞 줄의 문단이다 — 앞 runs 가 그 줄을 새로 이었을 수 있어 지금 읽는다
    const id = tail[from] ? paraId[from] : own || paraId[from - 1]
    let toBlank = open   // 빈 줄에서만 멈춘다 — HTML 블록(6·7 꼴)이 열렸을 수 있다
    let hd = depth   // 그 HTML 줄의 인용 깊이 — 그보다 깊은 표지만 있는 줄(`> >`)은 블록 안 글이지 빈 줄이 아니다
    let end = end0   // 아직 보지 못한 끝 표시 — 위
    for (let j = from; j < n; j++) {
      const l = lines[j].replace(/\r$/, '')
      // 표지만 있는 줄에서 멈추던 동안 `> <a>` 뒤 `> >` 너머를 확실한 문단으로 열었다 (2026-12-12 #120 Claude 10차 리뷰 MAJOR-2, 146l180).
      // 몸이 빈 줄만 빈 줄이다 — `>     >` 의 둘째 `>` 는 네 칸 들여 쓴 글이라 표지만 있어 보여도 글이다 (Claude 11차 리뷰 MAJOR-3, 146l193)
      const qs = quoteSplit(l)
      if (/^[ \t>]*$/.test(l) && (!toBlank || (end ? qs.depth < hd : qs.depth <= hd) && isBlank(qs.body)) || !toBlank && j > from && runEnds(l)) break
      paraId[j] = id
      approx[j] = tail[j] = true
      if (end?.test(l)) end = null
      // 이은 줄이 HTML 블록을 열었을 수 있으면 그 뒤도 빈 줄까지 잇는다 — 흉내 표 뒤 `<a>`(표의 행이거나 블록), 인용 안 목록 뒤 HTML
      if (opensHtml(l)) {
        // 이미 열린 블록 안의 더 깊은 HTML 줄은 블록 안 글이다 — 그 깊이로 올리던 동안 뒤 `> >` 에서 멈췄다 (Claude 11차 리뷰 MAJOR-3, 146l194)
        hd = toBlank ? Math.min(hd, qs.depth) : qs.depth
        toBlank = true
      }
    }
  }
  for (let i = 0; i < n; i++) if ((fence[i] || html[i]) && !tail[i]) literal[i] = true
  // 컨테이너 표지를 다 뗀 꼴의 표 — 위 판정은 두 겹 컨테이너(`> >` · `- >` · `> -`) 안의 표를 몰라 흉내 문단으로 잇고 rowOf 를 적지 않는다.
  // 표지(CONTAINER_MARKS)를 다 뗀 줄이 머리와 구분 줄이면 그 줄부터 표지를 뗀 몸이 빈 줄 전까지를 행으로 적는다. 읽기 G 만 쓰고 G 는 경보 쪽으로만
  // 합치니, 표가 아닌 줄을 적어도 헛경보만 는다. 적지 않던 동안 `> > | x | y |` · `> > |---|---|` · `> > | [가 §1 | 나](plan.md) |` 의 § 를 그
  // 링크로 밝히고 칸을 건너는 링크를 길로 셌다 (2026-12-17 이 PR 1차 Claude 리뷰 MAJOR-1 — main 부터, GitHub 렌더)
  // 각주 머리(`> [^a]: | x |`)도 뗀다 — 떼지 않던 동안 인용 안 각주 첫 줄의 표를 놓쳤다(2차 Claude 리뷰 MAJOR — main 부터). 행은 머리와 인용
  // 깊이(떼어 낸 표지의 `>` 수)가 같은 줄만 잇는다 — GitHub 의 표는 게으른 줄 · 바깥 인용의 줄을 잇지 않는다. 깊이를 보지 않던 동안 그런 줄을
  // 적어 헛경보를 냈고, 다음 표의 행에 앞 표의 칸 수를 적어 버릴 칸의 링크를 길로 셌다(2차 MINOR-1 · 2)
  // 깊이는 컨테이너 표지 안의 `>` 만 센다 — 각주 이름(`[^>]:`)의 `>` 를 세던 동안 그 각주의 표를 놓쳤다(3차 Claude 리뷰 MAJOR-2 — main 부터).
  // 표 안의 머리 · 구분 줄 꼴은 새 표가 아니라 그 표의 행이다(GitHub 은 표 안에서 표를 열지 않는다) — 그 자리에서 끊으면 바깥 걸음이 그 줄을 새
  // 머리로 잡아 더 많은 칸을 물려주어 GitHub 이 버리는 칸의 링크를 길로 셌다(3차 MAJOR-1 — 7f9def6 이 낳았다). 그래서 끊지 않고 칸 수를 작은
  // 쪽으로 줄인다 — 같은 깊이에서 컨테이너가 바뀌어 정말 새 표가 열린 자리(`> - > | a | b | c |` 뒤 `> > | x |`)도 칸을 더 버리는 쪽이라 경보 쪽이다
  const strip = (k) => {
    let b = lines[k].replace(/\r$/, '')
    let d = 0
    for (;;) {
      const m = CONTAINER_MARKS.exec(b)[0]
      d += m.split('>').length - 1
      b = b.slice(m.length)
      const h = FOOTNOTE_LEAD.exec(b)
      if (!h) return { b, d }
      b = b.slice(h[0].length)
    }
  }
  const bare = (k) => strip(k).b
  // 위 판정이 흉내로 이은 줄(approx)에서만 찾는다 — 위 판정이 확실히 가른 줄(항목 몸 칸에 못 미친 게으른 `-|-` 등)까지 표로 적던 동안 146l272d ·
  // 146l272g 가 헛경보로 울었다. 싼 조건(approx · 구분 줄 꼴)을 먼저 본다 — 줄마다 cellCount 를 부르던 동안 front matter 의 60만 칸 공백
  // 줄에서 끝 공백 떼기가 제곱 시간이 들어 게이트가 멈췄다(하네스 75)
  const pairAt = (k) => k + 1 < n && (approx[k] || approx[k + 1]) && !literal[k] && !literal[k + 1] && delimRow(bare(k + 1)) && cellCount(bare(k)) > 0 && cellCount(bare(k + 1)) === cellCount(bare(k))
  // 머리 줄의 문단이 열렸을 수 있는 깊이들 — 제 깊이와, 앞 줄이 이을 수 있는 문단(cont)의 깊이 중 이 줄보다 깊은 것(이 줄이 그 문단의
  // 게으른 이음일 수 있다). 게으른지는 묻지 않는다 — 후보가 많을수록 표를 더 적는 경보 쪽이다. 깊이 하나만 물려주던 시안은 문단을 끊고
  // 제 깊이에서 새 문단을 연 줄(`> > - item` · `> > [^a]: 글`)의 깊이를 잃어 그 뒤 게으른 머리의 표를 놓쳤다(2차 Claude 리뷰 MAJOR-1).
  // 이 집합은 늘 '이 줄보다 깊은 것만 남기고 제 깊이를 더한' 꼴이라 위가 가장 얕은 단조 스택이다(분할상환 상수). 빈 줄 · 헤딩 · 가로줄 ·
  // 펜스 뒤에는 이을 문단이 없다(얕은 줄이어도 문단을 끊는다 — GitHub 렌더). setext 밑줄 꼴과 주 판정의 표 행은 제 깊이의 문단만 끝낸다 —
  // 게으르면 깊은 문단의 글이다(1차 Claude 리뷰 MAJOR-3). 주 판정은 깊은 문단의 게으른 `> a | b` · `> -|-` 도 표로 읽어, 그 뒤 후보를 다
  // 지우던 시안은 이어진 게으른 머리의 표를 놓쳤다(3차 Claude 리뷰 MAJOR-1 — main 부터).
  // 표의 행은 걸음 전 주 판정의 것(mainRow)만 본다 — 걸음이 적는 행을 보던 시안은 답이 묻는 차례에 따라 갈렸다(2차 Claude 리뷰 MAJOR-2).
  // 아래 걸음의 물음은 줄이 늘기만 하니 앞에서부터 한 번만 걷는다
  // strip 이 떼는 표지 중 문단 안에서는 표지가 아닐 수 있는 것 — 문단을 끊지 못하는 목록 표지(1 이 아닌 순서 표지 · 빈 항목)와 앞
  // 공백이 네 칸 이상인 표지 · 각주 머리. 그 줄은 그 자리부터 글(게으른 이음)일 수 있다. 그 앞까지의 `>` 수(lo)와 의심 여부를 돌려준다 —
  // strip 의 깊이만 쓰던 동안 그 줄의 깊이를 부풀려 진짜 후보를 빼거나, 뗀 몸(빈 몸 · `# h` · `==`)으로 후보를 지워 표를 놓쳤다(3차
  // Claude 리뷰 MAJOR-2 — main 부터). 칸은 실제 열로 센다 — `>` 가 반쯤 먹은 탭의 남은 칸은 다음 표지의 앞 공백이다. 줄 끝 `\r` 은
  // strip 처럼 뗀다 — 남기면 줄 끝 빈 항목을 표지로 못 보아 CRLF 파일에서 놓쳤다(4차 Claude 리뷰 MAJOR-1 · 2). 줄 머리의 네 칸은
  // 의심하지 않는다 — 각주 · 목록 이음이라 의심하면 격자 헛경보가 135꼴 늘었다(남은 것은 PR #147 본문). 줄 길이에 선형이다(제자리 걸음)
  const sureDepth = (k) => {
    const l = lines[k].replace(/\r$/, '')
    let pos = 0
    let lo = 0
    let col = 0     // pos 의 실제 열
    let extra = 0   // `>` 의 선택 공백이 탭이었으면 그 탭의 남은 칸 — 다음 표지의 앞 공백으로 센다
    for (;;) {
      MARK_AT.lastIndex = pos
      const m = MARK_AT.exec(l)
      NOTE_AT.lastIndex = pos
      const h = m ? null : NOTE_AT.exec(l)
      if (!m && !h) return { lo, doubt: false }
      const t = m || h
      const lead = colsOf(t[1], col)
      if (pos > 0 && extra + lead >= 4) return { lo, doubt: true }
      col += lead
      extra = 0
      if (m && m[2]) {
        lo++
        col++
        const sp = l[m.index + t[1].length + 1]
        if (sp === ' ') col++
        else if (sp === '\t') {
          const w = 4 - (col % 4)
          col += w
          extra = w - 1
        }
      } else {
        if (m) {
          if (m[3] !== undefined && !/^0*1$/.test(m[3])) return { lo, doubt: true }
          REST_BLANK.lastIndex = m.index + m[0].length
          if (REST_BLANK.test(l)) return { lo, doubt: true }
        }
        for (let x = t.index + t[1].length; x < t.index + t[0].length; x++) col = l[x] === '\t' ? col + 4 - (col % 4) : col + 1
      }
      pos = t.index + t[0].length
    }
  }
  const mainRow = rowOf.slice()
  const open = []
  let next = 0
  let after = null   // 마지막으로 더한 줄 — 그 줄이 끝내는 문단은 다음 줄을 더하기 전에 뺀다
  // 깊이 v 를 후보에 넣는다 — v 보다 얕은 것은 위에 남아 있을 수 있어 자리를 찾아 끼운다(끼우는 비용은 그 사이 깊이 수 — 그 줄의 `>` 수 이하)
  const insert = (v) => {
    let lo = 0
    let hi = open.length
    while (lo < hi) {
      const mid = (lo + hi) >> 1
      if (open[mid] > v) lo = mid + 1
      else hi = mid
    }
    if (open[lo] !== v) open.splice(lo, 0, v)
  }
  const openAt = (k, d) => {
    for (; next <= k; next++) {
      if (after && !after.doubt) {
        const { x, b } = after
        if (isBlank(b) || ATX_LINE.test(b) || THEMATIC.test(b) || /^ {0,3}(?:```|~~~)/.test(b)) open.length = 0
        else if (mainRow[x] || UNDERLINE.test(b)) open.pop()
      }
      const { b, d: dx } = strip(next)
      const { lo, doubt } = sureDepth(next)
      if (doubt) {
        // 표지로 읽으면 dx, 글로 읽으면 lo 의 게으른 이음 — 둘 다 후보다(경보 쪽). 이 줄 뒤에 후보를 지우지도 않는다
        while (open.length && open.at(-1) <= lo) open.pop()
        insert(dx)
        if (lo !== dx) open.push(lo)
      } else if (isBlank(b)) open.length = 0
      else {
        while (open.length && open.at(-1) <= dx) open.pop()
        open.push(dx)
      }
      after = { x: next, b, doubt }
    }
    let lo = 0
    let hi = open.length
    while (lo < hi) {
      const mid = (lo + hi) >> 1
      if (open[mid] > d) lo = mid + 1
      else hi = mid
    }
    return lo < open.length && open[lo] === d
  }
  // 몸이 시작하는 실제 열 — 떼어 낸 표지의 탭까지 칸으로 센다. 떼어 낸 몸의 0열부터 세던 시안은 `>> ` 뒤 탭을 네 칸으로 보아 행 하한을
  // 높여 진짜 행에서 멈췄다(1차 Claude 리뷰 MAJOR-2)
  const bodyCol = (k) => {
    const raw = lines[k].replace(/\r$/, '')
    const b = strip(k).b
    let col = 0
    for (let x = 0; x < raw.length - b.length; x++) col = raw[x] === '\t' ? col + 4 - (col % 4) : col + 1
    return col + colsOf(b, col)
  }
  for (let i = 0; i + 1 < n; i++) {
    if (rowOf[i + 1] || !pairAt(i)) continue
    // 표의 깊이는 구분 줄의 것이다 — 구분 줄은 게으른 줄일 수 없어(GitHub 은 그 줄을 문단 글로 잇는다) 그 컨테이너 안에 있다. 머리는
    // 그보다 얕아도 그 깊이에서 열린 문단의 게으른 끝 줄이면 머리다. 머리가 더 깊거나 머리의 문단이 더 깊은 데서 열렸으면 구분 줄이 게으르고,
    // 더 얕은 데서 열렸으면 구분 줄이 새 인용을 연다 — 둘 다 표가 아니다. 머리 줄에서 재던 동안 게으른 · 얕은 머리 뒤 행을 잇지 않아 칸이
    // 갈린 링크 글의 § 가 초록이었고, 깊은 머리 뒤 얕은 구분 줄을 표로 적어 헛경보를 냈다 (#130 4차 Claude 리뷰 MAJOR-B — main 부터, GitHub 렌더)
    const d = strip(i + 1).d
    // 머리가 더 깊으면 후보는 모두 그보다 깊다. 제 깊이도 후보다 — 위 줄이 코드 · HTML 블록이면 GitHub 은 게으른 이음을 받지 않아 머리가
    // 제 깊이의 문단이다. 물려받은 깊이만 보던 시안은 그 표를 건너뛰었다(1차 Claude 리뷰 MAJOR-1)
    if (!openAt(i, d)) continue
    // 주 판정이 머리에만 칸 수를 적은 표(구분 줄부터는 들여 쓴 코드로 읽었다 — 인용 안 각주의 네 칸 이음)도 여기서 잇는다. 머리를 건너던
    // 동안 그 표의 행을 적지 않았다 (#130 4차 Claude 리뷰 MAJOR-A — main 부터). 이미 적힌 칸 수보다 넓히지 않는다
    let cols = cellCount(bare(i))
    if (rowOf[i]) cols = Math.min(cols, rowOf[i])
    rowOf[i] = rowOf[i + 1] = cols
    // 행은 구분 줄의 컨테이너 몸 칸에 있어야 한다 — 표는 게으른 줄을 받지 않는다. 몸 칸은 구분 줄 몸의 실제 열에서 세 칸 안쪽이니 그보다
    // 덜 들여 쓴 줄에서 멈춘다(그 사이는 잇는다 — 경보 쪽). 각주 몸(네 칸)에 못 미친 `> | 행 |` 을 잇던 동안 헛경보를 냈다
    const floor = bodyCol(i + 1) - 3
    for (let j = i + 2; j < n && !literal[j] && !rowOf[j] && !isBlank(bare(j)) && strip(j).d === d && bodyCol(j) >= floor; j++) {
      if (pairAt(j)) cols = Math.min(cols, cellCount(bare(j)))
      rowOf[j] = cols
    }
  }
  return { fence, html, para, setext, listCtx, paraId, literal, approx, hblock, row: rowOf, unclosed: f !== null }
}
// 줄마다 코드 펜스 안인지(펜스 줄 포함) — 검사 24 가 쓴다. 위 끝의 걸음이 표의 행으로 적은 줄(row)은 펜스로 보지 않는다 — 주 판정은 인용
// 안 각주(`> [^g]: 글` 뒤 `>     | x |`)의 몸 칸을 몰라 네 칸 들여 쓴 표를 들여 쓴 코드로 읽는다. 그 줄의 § 를 건너던 동안 GitHub 이 표로
// 그려 칸이 갈린 링크 글의 § 가 초록이었다(#130 4차 Claude 리뷰 MAJOR-A — main 부터). 코드였어도 § 를 더 보는 쪽이라 경보 쪽이다
const fencedLines = (lines) => {
  const b = scanBlocks(lines)
  return b.fence.map((f, k) => f && !b.row[k])
}

// 링크 색인 — 검사 4(파일)·5(도달성)·23(조각)·24(§ 앞의 링크와 링크 글 안의 §)가 같이 쓴다 (2026-12-11 Grok 설계 판정).
// 파일을 블록 영역으로 자른다 — scanBlocks 의 문단(paraId)마다 하나, 문단 밖의 글 줄(헤딩·표 행 등)은 줄마다 하나,
// 글자 그대로인 줄(literal: 펜스·들여 쓴 코드·HTML 블록)은 빈 줄로 끊은 뭉치마다 하나. **링크는 영역을 넘지 않는다** —
// 빈 줄에서만 멈추던 판은 펜스 안의 `[` 로 뒤 문단의 `](x)` 를 닫고(P3) 인용의 `>` 만 있는 줄을 넘어(P4) 맨 § 를 초록으로 넘겼다.
// 글 영역에서는 코드 스팬(줄을 건너도)의 대괄호를 세지 않는다 — ``[a `]` b](x)`` 는 GitHub 에서 링크다(P1: 끊긴 대상이 초록이었다).
// 스팬의 안쪽은 따로 글자 영역으로 걷는다 — `` `[a](x)` `` 처럼 코드로 쓴 링크 꼴도 예전처럼 확인한다. 펜스 안은 스팬을 가르지 않는다.
// 영역 안은 왼쪽부터 대괄호 스택이다(CommonMark 의 링크 찾기를 인라인 `](` 로 좁혔다): `\` 는 다음 글자를 글자로 만들고,
// `[` 는 쌓고(바로 앞이 `!` 면 이미지), `]` 는 가장 가까운 여는 것을 꺼낸다 — 죽은 것이거나 뒤가 `(대상)` 이 아니면 글자다.
// 링크가 맺히면 그 앞의 `[` 는 모두 죽는다 — 링크는 링크를 품지 못한다(P6). 이미지는 죽이지 않고 죽지도 않는다 —
// 배지 `[![…](…)](대상)` 가 링크다. 대상은 예전처럼 `(` 뒤 첫 `)` 앞까지다 — 제목·꺾쇠 대상·괄호 든 대상은 모른다.
// 참조식 링크(`[글][이름]`·`[이름][]`·`[이름]`)의 쓰임은 링크로 기록하지 않는다 — 대신 정의 줄(`[이름]: 대상`)의 대상을
// 검사 4 가 쓰임과 상관없이 직접 확인한다(defs). 이름이나 대상이 다음 줄로 넘어간 정의는 읽지 못해 실패한다(bad).
// 정의는 코드가 아닌 줄에서 인용·목록 표지와 각주 머리(`[^1]:`)를 떼고 본다 — GitHub 은 그 안의 정의도 파일 전체에 쓴다.
// 각주 이름은 FOOTNOTE_NAME(`^` 뒤가 `]`·공백·탭 없는 글자뿐)이다 — `[^ x]:`·`[^]:`·`[^a\]b]:` 는 GitHub 에서 참조 정의다. 문단을 끊지 못해
// GitHub 이 글로 그리는 줄(문단 이음·게으른 이음)이나 대상 뒤에 군말이 붙은 줄도 정의로 받는다 — 더 보는 쪽이라 헛경보다.
// 정의 줄부터 그 영역 끝까지(defZone)는 줄을 건너는 링크·코드 스팬을 확실하지 않은 것으로 본다(approx 줄처럼) — GitHub 은 정의와
// 다음 줄의 제목을 떼어 내 그 `[`·백틱이 다음 줄과 맺히지 않는다. 맺던 동안 그 뒤의 맨 § 가 초록이었다 (2026-12-14 #122 1차 리뷰 D).
// 정의된 이름과 맞는 `[이름]` 을 글에 품은 인라인 링크는 GitHub 에서 글자다(안쪽 참조식 링크가 맺혀 바깥 `[` 가 죽는다).
// `[글][이름](x)`·`[이름][](x)` 도 앞 대괄호와 참조식 링크가 맺혀 `(x)` 는 글자다. 둘 다 대상은 확인하되 § 를 밝히지 않는다
// (sure: false) — 기록하지 않던 동안 그 뒤의 맨 § 가 초록이었다 (2026-12-14 #120 의 남긴 것, Grok 설계 판정 25aa9a0, 하네스 147 계열).
// 앞선 판(closesLink, 오른쪽에서 짝을 세던 것)의 이력: 예전 정규식은 링크 글의 대괄호를 넘지 못해 배지의 바깥 대상을
// 보지 않았고(145 계열), 대상을 먹던 판은 짝 없는 `](` 가 뒤 링크를 삼켰다(145j 계열). 둘 다 이 색인이 그대로 잡는다.
// 정의 줄의 머리(`[이름]:` 과 그 뒤). 대상 뒤는 보지 않는다 — 제목이 다음 줄로 넘어가도 정의다. 각주 머리(FOOTNOTE_LEAD)는 먼저
// 떼므로 여기 오는 `[^…]:` 는 각주 이름이 아닌 것(`[^ x]:`·`[^]:`)이다. `\` 뒤의 어느 글자도, 줄 구분 글자 U+2028·U+2029(`.` 가
// 넘지 못한다)도 받는다 — `(?!\^)` 와 `.` 를 쓰던 동안 그런 정의를 놓쳤다 (2026-12-14 #122 1차 리뷰)
// 이름 덩이(`[`·`]`·`\` 아닌 글자, 또는 `\` 와 그 뒤 한 글자)를 from 부터 읽어 멈춘 자리를 돌려준다 — 짝 없는 `\` 나 `[` 에서는 -1.
// 정규식 `(?:[^[\]\\]|\\[^])+` 와 같은 답이다. 정규식으로 두던 동안 아주 긴 이름(수백만 글자)에서 V8 의 되추적 스택이 넘쳐
// 게이트가 판정 대신 RangeError 로 죽었다 (2026-12-18 감사 P9)
function labelRun(s, from) {
  let i = from
  while (i < s.length) {
    const c = s[i]
    if (c === ']') return i
    if (c === '[') return -1
    if (c === '\\') {
      if (i + 1 >= s.length) return -1
      i += 2
    } else i += 1
  }
  return -1
}
// DEF_HEAD — `^[ \t]*\[(이름 덩이+)\]:[ \t]*(나머지)$` 의 [전체, 이름, 나머지] 또는 null
function defHead(body) {
  let i = 0
  while (body[i] === ' ' || body[i] === '\t') i++
  if (body[i] !== '[') return null
  const close = labelRun(body, i + 1)
  if (close <= i + 1 || body[close + 1] !== ':') return null
  let j = close + 2
  while (body[j] === ' ' || body[j] === '\t') j++
  return [body, body.slice(i + 1, close), body.slice(j)]
}
// 각주 머리 — 정의 줄을 모을 때는 들여쓰기를 가리지 않는다. FOOTNOTE_HEAD 처럼 0–3칸만 받던 동안 목록 안 4칸·`>` 뒤 탭의 각주
// 머리를 떼지 못해 그 몸을 대상으로 보거나(헛경보) 이름에 `[` 가 든 머리 뒤의 정의를 놓쳤다 (2026-12-14 #122 2차 리뷰). 다만 들여 쓴
// 머리는 문단의 이음 줄일 수 있다 — 아래 정의 모으기
const FOOTNOTE_LEAD = new RegExp(`^[ \\t]*${FOOTNOTE_NAME}[ \\t]*`)
// 여러 줄 이름의 끝 줄(`x]: 대상`) — 줄에 `[` 없이 `]:` 가 온다. `\[`·`\]` 는 글자라 넘는다
// DEF_TAIL — `^(이름 덩이*)\]:` 인가 (위 labelRun 과 같은 까닭으로 루프다)
function defTail(body) {
  const close = labelRun(body, 0)
  return close >= 0 && body[close + 1] === ':'
}
// `[` 에서 시작하는 이름 — 1000 덩이에서 멈춘다(아래 refLike 의 접기 설명). 둘째 묶음이 비면 닫는 `]` 가 없다
const REF_LABEL_AT = /\[((?:[^[\]\\]|\\[^]){0,1000})(\]?)/y
const PREV_LABEL = /\[((?:[^[\]\\]|\\[^])*)\]$/
// 링크 글 안에서 앵커를 여는 것 — 자동 링크(`<scheme:…>`·`<a@b>`)와 raw `<a`. GitHub 은 겹친 앵커를 그 자리에서 닫아 바깥 링크가
// 일찍 끝난다 (2026-12-14 #122 4차 리뷰 — main 부터)
// 꼴마다 따로 두어 자리마다 붙여 본다 — 셋 다 끝이 하나로 정해진다(앞 둘은 처음 오는 `>`, 셋째는 세 글자)
const ANCHOR_IN_TEXT = [/<[A-Za-z][A-Za-z0-9+.-]{1,31}:[^<>\x00-\x20]*>/iy, /<[^\s<>@]+@[^\s<>]+>/iy, /<a[\s>/]/iy]
// 이름 비교 — 공백(줄바꿈도)을 하나로 접고 대소문자를 접는다(소문자 뒤 대문자 — ẞ 와 ss 가 같아진다). 인용 표지 `>` 는 자리를
// 가리지 않고 지운다 — 인용 이음 줄의 `>` 는 GitHub 이 떼는 표지다(넓게 맞추는 쪽이라 틀려도 경보 쪽이다). 목록 표지 꼴은 둔다 —
// 이름이 걸친 문단의 이음 줄 머리에 온 `2. c`·`+` 는 GitHub 에서 글자다(목록을 열면 문단이 끊겨 이름이 되지 않는다). 이음 줄 머리의
// 목록 표지까지 떼던 동안 `[b` / `2. c]` 가 정의 `[b 2. c]` 와 어긋나 그 뒤의 맨 § 가 초록이었다 (2026-12-14 #122 1차 리뷰 A)
const refKey = (s) => s.replace(/>/g, ' ').replace(/[ \t\r\n]+/g, ' ').trim().toLowerCase().toUpperCase()
// 각주 참조 `[^…]` 의 이름 — GitHub 은 `^` 뒤 첫 덩이(줄바꿈·코드 스팬·HTML·자동 링크 앞까지)를 앞뒤 공백을 다듬어 쓴다. 대괄호 안
// 전체로 맞추던 동안 `[^ fx]`·`[^fx`y`]` 가 각주 `fx` 와 어긋났다 (2026-12-14 #122 4차 리뷰)
const noteKey = (s) => refKey(s.slice(1).split(/[\n`<]/)[0])
// 읽기 B 의 낱말 — linkIndex 의 '읽기 B' 설명. 날 HTML 은 CommonMark 의 여섯 꼴(여는 · 닫는 태그, 주석, 처리 지시, 선언, CDATA)이다 —
// 주석은 ghRead 의 commentEnd 가 읽고 나머지 다섯을 GH_HTML 이 읽는다.
// 태그 안 공백은 스페이스 · 탭 · 줄바꿈 · `\v` · `\f` 뿐이다(NBSP 는 글자 — 위 HTML_TYPE7 설명)
const ASCII_PUNCT = /[!-/:-@[-`{-~]/
const GH_AUTOLINK = /<[A-Za-z][A-Za-z0-9+.-]{1,31}:[^<>\x00-\x20]*>|<[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*>/y
const TAG_WS = '[ \\t\\n\\v\\f\\r]'
const GH_HTML = new RegExp(
  [
    `<([A-Za-z][A-Za-z0-9-]*)(?:${TAG_WS}+[A-Za-z_:][A-Za-z0-9_.:-]*(?:${TAG_WS}*=${TAG_WS}*(?:[^ \\t\\n\\v\\f\\r"'=<>\`]+|'[^']*'|"[^"]*"))?)*${TAG_WS}*/?>`,
    `</([A-Za-z][A-Za-z0-9-]*)${TAG_WS}*>`,
    '<\\?[^]*?\\?>',
    '<![A-Za-z][^>]*>',
    '<!\\[CDATA\\[[^]*?\\]\\]>',
  ].join('|'),
  'y'
)
const GH_ENTITY = /&(?:#[xX][0-9a-fA-F]{1,6}|#[0-9]{1,7}|[A-Za-z][A-Za-z0-9]{1,31});/y
// 링크 글 안에서 GitHub 이 앵커를 일찍 닫는 태그 — 앵커(`<a>`·`</a>`)와 문단을 끊는 블록 태그. 그 뒤의 글은 링크 밖에 그려진다
const ANCHOR_BREAK = new RegExp(`^(?:a|${HTML_BLOCK_TAGS})$`, 'i')
const NAMED_ENTITY = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ', Hat: '^', sect: '§' }
const decodeEntity = (e) => {
  if (e[1] !== '#') return NAMED_ENTITY[e.slice(1, -1)] ?? e
  const n = e[2] === 'x' || e[2] === 'X' ? parseInt(e.slice(3, -1), 16) : parseInt(e.slice(2, -1), 10)
  return n > 0 && n <= 0x10ffff ? String.fromCodePoint(n) : '�'
}
// 각주 참조의 이름 — GitHub(cmark-gfm)은 대괄호 안을 인라인으로 읽은 뒤 이름을 본다: 이스케이프 · 엔티티를 풀고(`[\^fx]` · `[^f&#120;]` 가
// 각주 fx 다), 줄바꿈 · 코드 · HTML 앞에서 끊는다. 그 첫 덩이만 낸다 — 통째 이름으로 넓게 맞추는 것은 첫째 읽기(refLike)의 몫이다
const noteName = (t) => {
  let all = ''
  for (let k = 0; k < t.length; ) {
    const c = t[k]
    if (c === '\\' && ASCII_PUNCT.test(t[k + 1] || '')) {
      all += t[k + 1]
      k += 2
      continue
    }
    if (c === '&') {
      GH_ENTITY.lastIndex = k
      const m = GH_ENTITY.exec(t)
      if (m) {
        all += decodeEntity(m[0])
        k += m[0].length
        continue
      }
    }
    if (c === '\n' || c === '`' || c === '<' || (c === '\\' && t[k + 1] === '\n')) break
    all += c
    k++
  }
  return all
}
// GFM 확장 자동 링크가 s 의 i 에서 시작하면 그 끝, 아니면 i — GitHub 렌더로 잰 꼴이다 (2026-12-17):
// · `www.`(소문자만 — `WWW.` · `Www.` 는 아니다)는 글 머리 · 공백 · `*` · `_` · `~` · `(` 뒤에서만 연다(글자 · 숫자 · 한글 · 다른 구두점 뒤는 아니다)
// · `http://` · `https://` 는 바로 앞이 ASCII 글자가 아니면 연다. 대소문자를 가리지 않는다 — `HTTPS` 는 열고 `Https` 는 열지 않지만 넓게 잡는다.
//   `://` 바로 뒤가 `[` · `-` · `_` · `.` 이면 열지 않는다(잰 것만 뺀다 — 나머지는 넓게 연다). `ftp://` 는 열지 않는다
// · 끝은 스페이스 · 탭 · LF · CR · `<` 앞이다 — `\v` · `\f` · NBSP · 백틱 · `\` · `[` · `)` 는 먹는다. 끝 구두점을 되돌리는 규칙은 `[` 를
//   되돌리지 않아 보지 않는다
// · 전자우편 · `mailto:` · `xmpp:` 자동 링크는 뒤 `[` 를 먹지 않는다 — 보지 않는다
// 넓게 잡는 쪽은 읽기 G 의 링크를 줄일 뿐이라 헛경보로만 틀린다(linkIndex 의 읽기 G)
const extAutolink = (s, i) => {
  const p = s[i - 1] ?? ''
  const open = s.startsWith('www.', i) ? p === '' || /[ \t\n\r\v\f*_~(]/.test(p) : /^https?:\/\/(?![[\-_.])/i.test(s.slice(i, i + 9)) && !/[A-Za-z]/.test(p)
  if (!open) return i
  let e = i
  while (e < s.length && !/[ \t\n\r<]/.test(s[e])) e++
  return e
}
// 영역마다 컨테이너 표지를 뗀 글 s 와 그 글자의 원문 자리 at 를 만들어 왼쪽부터 읽는다. 문단 머리의 정의 줄(lead)은 넣지 않는다.
// rows 를 주면 읽기 G 다(linkIndex 의 읽기 G) — 표 줄을 칸마다 따로 읽고, 확장 자동 링크를 통째로 글자로 건너뛴다
function ghRead(raw, starts, regions, lead, labels, notes, lineAt, rows = null) {
  const links = []
  const holes = []
  for (const r of regions) {
    if (r.code) continue
    // 조각 — 따로 읽는 글. 읽기 B 는 영역 하나가 한 조각이고, 읽기 G 는 표 줄의 `|` 에서 끊는다
    const pieces = []
    let s = ''
    let at = []
    const cut = () => {
      if (at.length) pieces.push([s, at])
      s = ''
      at = []
    }
    const first = lineAt(r.from)
    for (let k = first, e = lineAt(r.to); k <= e; k++) {
      if (lead[k]) continue
      const l = raw[k].replace(/\r$/, '')
      let pre
      if (k === first) {
        let body = l.replace(CONTAINER_MARKS, '')
        for (let h; (h = FOOTNOTE_LEAD.exec(body)) !== null; ) body = body.slice(h[0].length).replace(CONTAINER_MARKS, '')
        pre = l.length - body.length
      } else pre = /^(?:[ \t]*>)*/.exec(l)[0].length
      if (at.length) {
        s += '\n'
        at.push(starts[k] - 1)
      }
      // 표 줄의 칸 — GitHub(cmark-gfm)은 `\` 가 바로 앞에 없는 `|` 마다 칸을 가르고(`\|` · `\\|` 는 가르지 않는다, 코드 스팬 · 태그
      // 속성 안의 `|` 도 가른다) 칸마다 따로 인라인을 읽는다. 첫 `|` 앞이 공백뿐이면 칸이 아니고(머리 `|`), 머리보다 많은 칸은 그리지
      // 않는다(그 안의 링크도 없다). 모두 GitHub 렌더로 쟀다 (2026-12-17). 칸을 모르던 동안 `| [가 §1 | 나](plan.md) |` 의 § 를 그
      // 링크로 밝혀 초록이었다 (#123 의 둔 발견 4 — main 부터)
      // 버린 칸의 글은 GitHub 에 보이지 않는데 그 안의 § 는 맨 § 로 운다 — 칸을 버려 링크가 없어진 탓이다. 경보 쪽이라 둔다(1차 Claude 리뷰 MINOR-1)
      const cols = rows ? rows[k] : 0
      const bars = []
      if (cols) for (let c = pre; c < l.length; c++) if (l[c] === '|' && l[c - 1] !== '\\') bars.push(c)
      const skip = bars.length && !/[^ \t\v\f]/.test(l.slice(pre, bars[0])) ? 1 : 0
      let seg = 0
      for (let c = pre; c < l.length; c++) {
        if (seg < bars.length && c === bars[seg]) {
          seg++
          cut()
          continue
        }
        if (cols && seg - skip >= cols) continue
        s += l[c]
        at.push(starts[k] + c)
      }
    }
    cut()
    for (const [s, at] of pieces) {
      // 공백 — cmark 의 scan_spacechars 처럼 스페이스 · 탭 · 줄바꿈 · `\v` · `\f` · `\r` (영역 안에는 빈 줄이 없다)
      const ws = (k) => {
        while (s[k] === ' ' || s[k] === '\t' || s[k] === '\n' || s[k] === '\v' || s[k] === '\f' || s[k] === '\r') k++
        return k
      }
      // 괄호 짝 대상의 끝 — 대상 걸음은 `\` + ASCII 문장 부호를 한 낱말로 넘고 `(` · `)` 로 깊이를 세며, 공백류에서나 시작 깊이 아래로
      // 내려가는 `)` 에서 멈춘다. 그 걸음을 `](` 마다 새로 하던 동안 공백 없는 긴 `[a](` 줄기에서 이차 시간이 들었다(하네스 154p).
      // 조각 전체를 한 번 걷어 둔다 — 걸음은 이스케이프 아닌 글자 뒤에서 늘 같은 낱말 경계에 서므로(그 글자는 혼자이거나 짝의 둘째다)
      // `(` · 공백류 바로 뒤인 대상 시작은 처음부터 걸은 걸음의 경계다. 경계 p 에서 시작한 걸음이 멈추는 곳은 p 부터(p 포함) 첫 공백류와,
      // p 의 앞 깊이와 같은 앞 깊이를 가진 p 부터 첫 `)` 낱말(깊이는 한 칸씩 변하므로 처음 시작 깊이 아래로 내려가는 자리)과, 조각 끝 중
      // 가장 이른 쪽이다(p 가 그 `)` 면 빈 대상).
      // 공백류는 문장 부호가 아니라 짝의 둘째가 되지 않는다 — 공백류 글자는 모두 경계다
      let dz = null
      const destEnd = (k) => {
        if (!dz) {
          const n = s.length
          const before = new Int32Array(n + 1) // 경계 자리의 앞 깊이
          const close = new Uint8Array(n) // 낱말인 `)` 는 1, 낱말인 `(` 는 2
          let d = 0
          for (let p = 0; p < n; ) {
            before[p] = d
            const c = s[p]
            if (c === '\\' && ASCII_PUNCT.test(s[p + 1] || '')) {
              p += 2
              continue
            }
            if (c === '(') {
              close[p] = 2
              d++
            } else if (c === ')') {
              close[p] = 1
              d--
            }
            p++
          }
          before[n] = d
          const stop = new Int32Array(n + 1).fill(n)
          const deep = new Int32Array(n + 1).fill(n)
          const nearest = new Map() // 앞 깊이 → 오른쪽에서 가장 가까운 `)` 낱말
          const opens = new Map() // 앞 깊이 → 오른쪽에서 가장 가까운 `(` 낱말
          let ws = n
          for (let p = n - 1; p >= 0; p--) {
            const c = s[p]
            if (c === ' ' || c === '\t' || c === '\n' || c === '\v' || c === '\f' || c === '\r') ws = p
            if (close[p] === 1) nearest.set(before[p], p)
            else if (close[p] === 2) opens.set(before[p], p)
            stop[p] = Math.min(ws, nearest.get(before[p]) ?? n)
            deep[p] = opens.get(before[p] + 32) ?? n
          }
          dz = { before, stop, deep }
        }
        const p = dz.stop[k]
        // cmark-gfm 은 대상 안의 괄호가 33 겹이 되면 대상을 버린다(manual_scan_link_url_2 의 `nb_p > 32`, GitHub 렌더로 잼 — 32 겹은 링크).
        // 모르던 동안 읽기 B · G 가 GitHub 이 글자로 그리는 링크를 맺어 그 대상을 검사 4 · 23 에 더했다(P8, 하네스 154zb). 도달 간선은 A 와
        // 같은 대상이어야 하는데 A 는 첫 `)` 에서 끊으니 생기지 않았다
        if (dz.deep[k] < p) return -1
        return dz.before[p] === dz.before[k] ? p : -1
      }
      // `(` 뒤의 대상과 제목 — 꺾쇠 대상, 괄호 짝을 맞춘 대상(빈 것도), 공백 뒤의 제목 `"…"` · `'…'` · `(…)`, 그리고 `)`
      const tail = (k) => {
        k = ws(k)
        let p = k
        let dest
        if (s[k] === '<') {
          p++
          while (p < s.length && s[p] !== '>' && s[p] !== '<' && s[p] !== '\n') p += s[p] === '\\' ? 2 : 1
          if (s[p] !== '>') return null
          dest = s.slice(k + 1, p++)
        } else {
          // 공백류(스페이스 · 탭 · 줄바꿈 · `\v` · `\f` · `\r`)에서만 끊는다 — cmark 처럼 제어 글자는 대상의 글자다(147zzo, GitHub 렌더).
          // 멈춘 자리의 깊이가 시작과 다르면(닫히지 않은 `(`) 대상이 아니다 — 걸음은 위 destEnd
          p = destEnd(k)
          if (p < 0) return null
          dest = s.slice(k, p)
        }
        let q = ws(p)
        if (q > p && (s[q] === '"' || s[q] === "'" || s[q] === '(')) {
          const close = s[q] === '(' ? ')' : s[q]
          let t = q + 1
          while (t < s.length && s[t] !== close) {
            if (close === ')' && s[t] === '(') return null
            t += s[t] === '\\' ? 2 : 1
          }
          if (t >= s.length) return null
          q = ws(t + 1)
        }
        return s[q] === ')' ? { dest, end: q + 1 } : null
      }
      // `]` 바로 뒤의 `[이름]` — 대괄호를 품지 않고 999 글자 안
      const label = (k) => {
        let p = k + 1
        while (p < s.length && s[p] !== ']') {
          if (s[p] === '[' || p - k > 1000) return null
          p += s[p] === '\\' ? 2 : 1
        }
        return p < s.length ? { text: s.slice(k + 1, p), end: p + 1 } : null
      }
      // `<!--` 에서 시작하는 주석의 끝(없으면 -1) — GitHub(cmark-gfm)의 꼴: `<!-->` · `<!--->`, 또는 몸을 `[^-]` · `-[^-]` · `--[^>]` 덩이로
      // 읽다가 덩이 경계에서 `-->` 를 만나면 닫힌다(`--` 뒤가 `>` 가 아니면 글자다). 안에 `--` 를 금하는 옛 꼴로 보던 동안
      // `<!-- a -- [가](x) -->` 를 주석으로 보지 않아 그 안의 링크로 고아를 숨겼다 (2026-12-15 #123 1차 리뷰 발견 2 — main 부터. 꼴은 GitHub
      // 렌더 대조로 정했다: 주석 몸을 전수 · 무작위로 만들어 어긋남이 없는 꼴). 대시 아닌 글자는 늘 덩이를 끝내므로 대시 줄은 덩이 경계에서
      // 시작한다 — 그 길이를 3 으로 나눈 나머지가 2 이고 `>` 가 이으면 닫힌다. 그 경계는 어디서 읽기 시작해도 같아, 닫히지 않은 주석의 첫
      // 경계(shut) 뒤로는 어느 주석도 닫히지 않는다 — 적어 두고 다시 훑지 않는다(닫히지 않은 `<!--` 가 많은 문단에서 이차 시간이 든다)
      let shut = Infinity
      const commentEnd = (i) => {
        if (s[i + 4] === '>') return i + 5
        if (s[i + 4] === '-' && s[i + 5] === '>') return i + 6
        let first = -1
        for (let k = i + 4; ; ) {
          let d = 0
          while (s[k + d] === '-') d++
          if (d % 3 === 2 && s[k + d] === '>') return k + d + 1
          const next = k + d + 1
          if (first < 0) first = next
          if (next > s.length || next >= shut) {
            shut = Math.min(shut, first)
            return -1
          }
          k = next
        }
      }
      // GH_HTML 의 처리 지시 · 선언 · CDATA 꼴은 끝(`?>` · `>` · `]]>`)이 뒤에 없으면 조각 끝까지 훑고서야 실패한다 — 그 자리마다 다시
      // 훑던 동안 닫히지 않은 `<?` · `<!a` · `<![CDATA[` 가 많은 문단에서 이차 시간이 들었다(하네스 154g). 끝의 마지막 자리를 한 번 재 두고
      // 그 앞에서만 부른다. GH_HTML 의 꼴은 머리(`<글자` · `</` · `<?` · `<!글자` · `<![CDATA[`)가 서로 겹치지 않아 맞는 꼴이 달라지지 않는다
      let lastEnd = null
      const htmlMayClose = (i) => {
        if (s[i + 1] !== '?' && s[i + 1] !== '!') return true
        lastEnd ??= { pi: s.lastIndexOf('?>'), gt: s.lastIndexOf('>'), cdata: s.lastIndexOf(']]>') }
        if (s[i + 1] === '?') return lastEnd.pi >= i + 2
        if (s.startsWith('<![CDATA[', i)) return lastEnd.cdata >= i + 9
        return lastEnd.gt >= i + 3
      }
      const stack = []
      let dead = 0 // stack[0..dead) 의 링크 여는 것은 죽었다 — 링크가 맺히면 그 아래가 모두 죽는다(이미지 여는 것은 살아 있다)
      let breaks = 0 // 지금까지 지난, 앵커를 일찍 닫는 낱말(자동 링크 · 앵커와 블록 태그 · 각주 참조)의 수
      for (let i = 0; i < s.length; ) {
        const c = s[i]
        if (c === '\\') {
          i += ASCII_PUNCT.test(s[i + 1] || '') ? 2 : 1
          continue
        }
        if (c === '`') {
          let n = 0
          while (s[i + n] === '`') n++
          let close = -1
          for (let j = i + n; j < s.length; ) {
            if (s[j] !== '`') {
              j++
              continue
            }
            let m = 0
            while (s[j + m] === '`') m++
            if (m === n) {
              close = j
              break
            }
            j += m
          }
          if (close < 0) {
            i += n
            continue
          }
          holes.push([at[i], at[close + n - 1] + 1])
          i = close + n
          continue
        }
        if (c === '<') {
          GH_AUTOLINK.lastIndex = i
          let m = GH_AUTOLINK.exec(s)
          if (m) breaks++
          else if (s.startsWith('<!--', i)) {
            // 자동 링크가 먼저다 — `<!--x@e.com>` 은 전자우편 자동 링크다 (GitHub 렌더)
            const e = commentEnd(i)
            i = e < 0 ? i + 1 : e
            continue
          } else {
            GH_HTML.lastIndex = i
            m = htmlMayClose(i) ? GH_HTML.exec(s) : null
            if (m && ANCHOR_BREAK.test(m[1] || m[2] || '')) breaks++
          }
          i += m ? m[0].length : 1
          continue
        }
        // 읽기 G — GFM 확장 자동 링크(`www.` · `http://` · `https://`). 여는 대괄호가 하나도 쌓여 있지 않을 때만(죽은 것도 쌓인 것이다)
        // 생기고, 공백 · 탭 · 줄바꿈 · CR · `<` 앞까지를 통째로 먹는다 — 그 안의 `[` · 백틱 · `\` 는 글자다. 먹던 동안 `https://e.com/a[가 §1
        // 나](plan.md)` 의 § 를 그 링크로 밝혀 초록이었다 (#123 의 둔 발견 3 — main 부터). 꼴은 extAutolink
        if (rows && !stack.length) {
          const e = extAutolink(s, i)
          if (e > i) {
            i = e
            continue
          }
        }
        if (c === '[' || (c === '!' && s[i + 1] === '[')) {
          const image = c === '!'
          stack.push({ at: image ? i + 1 : i, image, breaks, mark: links.length })
          i += image ? 2 : 1
          continue
        }
        if (c !== ']' || !stack.length) {
          i++
          continue
        }
        const o = stack.pop()
        const alive = o.image || stack.length >= dead
        if (dead > stack.length) dead = stack.length
        if (!alive) {
          i++
          continue
        }
        const link = s[i + 1] === '(' ? tail(i + 2) : null
        let end = i + 1
        let ref = false
        if (!link) {
          const L = s[i + 1] === '[' ? label(i + 1) : null
          const name = L && L.text.trim() ? L.text : s.slice(o.at + 1, i)
          if (labels.has(refKey(name))) {
            ref = true
            if (L) end = L.end
          } else if (!o.image && notes.size) {
            const f = noteName(s.slice(o.at + 1, i))
            if (f[0] === '^' && notes.has(refKey(f.slice(1)))) breaks++
          }
        }
        if (!link && !ref) {
          i++
          continue
        }
        // 이미지의 글은 alt 라는 글자다 — 그 안에서 맺힌 링크 · 이미지는 GitHub 에 링크로 나오지 않는다(이미지 alt 꼴, GitHub 렌더)
        if (o.image) links.length = o.mark
        if (link) links.push({ opener: at[o.at], closer: at[i], dest: link.dest, image: o.image, sure: breaks === o.breaks })
        if (!o.image) dead = stack.length
        i = link ? link.end : end
      }
    }
  }
  return { links, holes }
}
const linkIndexCache = new Map()
function linkIndex(text) {
  const hit = linkIndexCache.get(text)
  if (hit) return hit
  const raw = text.split('\n')
  const starts = []
  raw.reduce((o, l) => (starts.push(o), o + l.length + 1), 0)
  const blocks = scanBlocks(raw)
  const links = []
  const holes = []
  const labels = new Set()
  const defs = []
  const bad = []
  const defLine = []
  const defZone = []
  const defName = []
  const notes = new Set()
  const readDef = (body, i) => {
    const m = defHead(body)
    if (m) {
      defLine[i] = true
      labels.add(refKey(m[1]))
      defName[i] = refKey(m[1])
      const rest = m[2]
      const close = rest.indexOf('>')
      // 대상이 비었는지는 스페이스 · 탭으로만 본다 — NBSP · U+2028 뿐인 대상은 GitHub 에서 `%C2%A0` 로 가는 끊긴 링크다. JS trim 으로 보던
      // 동안 그런 정의를 '여러 줄 정의' 로 울었다 (2026-12-15 #122 10차 리뷰 NIT. 우는 것은 같고 까닭이 맞게 된다)
      // 줄 가운데의 낱 CR 은 GitHub 에서 줄 끝이다 — 그 앞이 비면 대상은 다음 줄이라 여러 줄 정의다. 줄 전체로 보던 동안 `[x]:` CR NBSP 를
      // 대상 CR 로 defs 에 넣어 검사 4 의 다듬기로 사라졌다 (2026-12-15 #123 1차 리뷰 발견 1 — 위 NIT 고침이 낳았다)
      if (!/[^ \t]/.test(rest.split('\r')[0])) { if (bad.at(-1) !== i) bad.push(i) }
      else defs.push(rest[0] === '<' && close > 0 ? rest.slice(1, close) : rest.split(/[ \t]/)[0])
    } else if (defTail(body) && bad.at(-1) !== i) bad.push(i)
  }
  raw.forEach((l, i) => {
    if (blocks.literal[i]) return
    const whole = l.replace(/\r$/, '').replace(CONTAINER_MARKS, '')
    let body = whole
    for (let f; (f = FOOTNOTE_LEAD.exec(body)); ) {
      notes.add(refKey(/\[\^([^\]]*)\]:/.exec(f[0])[1]))
      body = body.slice(f[0].length).replace(CONTAINER_MARKS, '')
    }
    readDef(body, i)
    // 앞 줄이 비지 않은 자리의 들여 쓴 각주 머리는 문단의 이음 줄일 수 있다 — 그러면 GitHub 은 각주를 열지 않고, 정의로 시작한
    // 문단이면 `[^x]: 대상` 이 이름 `^x` 의 정의다. 떼지 않은 줄도 읽어 둘 다 모은다(틀려도 헛경보 쪽). 떼기만 하던 동안
    // `[r0]: plan.md` / `    [^x]: nope.md` 를 놓쳤다 (2026-12-14 #122 3차 리뷰 — efe439a 가 낳았다. 79cef92 는 잡는다)
    if (body !== whole && i > 0 && !isBlank(raw[i - 1]) && /^[ \t]/.test(whole)) readDef(whole, i)
  })
  // [a, b] 의 인라인 링크가 GitHub 에서 참조식 링크에 밀려 글자일 수 있는가 — 글 안의 `[이름]`, 또는 여는 `[` 바로 앞이 `]` 일 때
  // 이 링크의 글과 앞 대괄호의 글이 정의된 이름과 맞으면 그렇다. 정의가 없으면 안쪽 대괄호는 글자라 바깥이 링크다(147s)
  // 글 안의 꼴은 글 전체에서 한 번만 찾는다 — 자리 p 에서 시작하는 꼴의 끝 가운데 가장 이른 것을 뒤에서부터 최솟값으로 접어 두면 [a+1, b)
  // 안에 든 꼴이 있는지는 접은 값[a + 1] <= b 다. 링크마다 그 글을 훑던 동안 정의가 있는 글에서 이미지를 수천 겹 겹치면 이차 시간이 들었다
  // (2026-12-15 #122 10차 리뷰 NIT). 이름은 `[` 마다 따로 맞추고 1000 글자를 넘는 이름은 맞은 것으로 친다 — 왼쪽부터 겹치지 않게 맞추던
  // 판보다 넓게 잡는 쪽이다(sure 만 더 낮아진다)
  let anchorEnd = null
  let labelEnd = null
  const fold = () => {
    anchorEnd = new Float64Array(text.length + 2).fill(Infinity)
    labelEnd = new Float64Array(text.length + 2).fill(Infinity)
    for (let p = text.indexOf('<'); p >= 0; p = text.indexOf('<', p + 1)) {
      for (const re of ANCHOR_IN_TEXT) {
        re.lastIndex = p
        const m = re.exec(text)
        if (m) anchorEnd[p] = Math.min(anchorEnd[p], p + m[0].length)
      }
    }
    for (let p = labels.size || notes.size ? text.indexOf('[') : -1; p >= 0; p = text.indexOf('[', p + 1)) {
      REF_LABEL_AT.lastIndex = p
      const m = REF_LABEL_AT.exec(text)
      const x = m[1]
      // 정의된 각주를 가리키는 `[^이름]` 을 글에 품으면 GitHub 은 링크를 그 앞에서 닫고 뒤를 글자로 남긴다 — 링크 바로 뒤가 아니게 된
      // § 가 맨 § 다. 참조 정의만 보던 동안 놓쳤다 (2026-12-14 #122 3차 리뷰 — main 부터). 앞 대괄호의 각주는 링크를 끊지 않는다
      // 첫 덩이로 자른 이름과 통째 이름 중 하나라도 맞으면 그렇다 — HTML 을 열지 않는 `<`·짝 없는 백틱은 GitHub 에서 이름의 글자다.
      // 자른 이름만 보던 동안 `[^a<b]` 를 놓쳤다 (2026-12-14 #122 5차 리뷰 — 4차 고침이 낳았다)
      if (!m[2]) {
        const c = text[p + m[0].length]
        if (c !== undefined && c !== '[') labelEnd[p] = p + m[0].length + 1
      } else if ((notes.size && x[0] === '^' && (notes.has(noteKey(x)) || notes.has(refKey(x.slice(1))))) || labels.has(refKey(x))) labelEnd[p] = p + m[0].length
    }
    for (const e of [anchorEnd, labelEnd]) for (let k = e.length - 2; k >= 0; k--) if (e[k + 1] < e[k]) e[k] = e[k + 1]
  }
  const refLike = (a, b) => {
    if (!anchorEnd) fold()
    if (anchorEnd[a + 1] <= b) return true
    if (!labels.size && !notes.size) return false
    if (labelEnd[a + 1] <= b) return true
    if (text[a - 1] !== ']') return false
    const prev = PREV_LABEL.exec(text.slice(Math.max(0, a - 1001), a))
    return labels.has(refKey(text.slice(a + 1, b))) || (prev !== null && labels.has(refKey(prev[1])))
  }
  // 링크가 approx 줄(흉내로 이은 줄)을 건너면 § 를 밝히는 데 쓰지 않는다 — scanBlocks 의 approx 설명
  const lineAt = (pos) => {
    let lo = 0
    let hi = starts.length - 1
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1
      if (starts[mid] <= pos) lo = mid
      else hi = mid - 1
    }
    return lo
  }
  // approx 줄을 건너지 않는 스팬 — main 의 판정 그대로다. 아래 덧붙인 걸음이 건너뛸 스팬은 이것으로만 고른다
  const approxSure = (a, b) => {
    for (let k = lineAt(a) + 1, e = lineAt(b); k <= e; k++) if (blocks.approx[k]) return false
    return true
  }
  // 정의 영역(defZone)으로 들어오는 링크·스팬도 — 위 링크 색인 설명
  const sureSpan = (a, b) => {
    const s = lineAt(a)
    const e = lineAt(b)
    if (s < e && defZone[e]) return false
    return approxSure(a, b)
  }
  const htmlSpan = (a, b) => {
    for (let k = lineAt(a), e = lineAt(b); k <= e; k++) if (blocks.html[k]) return true
    return false
  }
  // [from, to) 를 왼쪽부터 걷는다. spans 는 건너뛸 코드 스팬(절대 자리, 차례대로). code 면 코드(글자 그대로인 영역·코드 스팬)
  // 안의 링크 꼴이다 — GitHub 에서는 링크가 아니니 끊긴 링크로는 보되, § 는 한 줄 안에서 맺힌 꼴로만 밝힌다(main 과 같다).
  // 여러 줄 꼴로 밝히던 동안 HTML 블록 안의 맨 § 가 초록이었다 (2026-12-12 #120 8차 격자, 146l130)
  // extra — 아래 덧붙인 걸음이다. 그 자리(closer)에 이미 맺힌 링크가 없을 때만 더하고, 확실하지 않은 링크(sure: false)로 더한다
  // `]` 자리 i 의 대상 — 옛 LINK_DEST(`\]\(([^)]+)\)`)의 끝: `](` 뒤 첫 `)` 까지(한 글자 이상. 낸 대상은 겹치면 다음 `](` 까지 — 아래). 정규식이 `](` 마다 뒤 첫 `)` 를
  // (없으면 글 끝까지) 훑던 동안 닫히지 않은 `[a](` 줄기에서 이차 시간이 들었다(하네스 154q). 자리 p 부터(p 포함) 첫 `)` 의 자리를 글마다
  // 오른쪽부터 한 번 적어 둔다(없으면 글 길이)
  // 대상이 다음 링크의 `](` 를 품으면(겹친 대상) 다듬은 대상 안의 공백 여부를 글자마다 읽지 않고 표로 판다 — 공백 든 대상은 건너뛰지 않으니
  // `'[a](b'.repeat(N) + ' c)'` 의 `]` 마다 글 끝까지의 대상을 읽고 내어 이차 시간 · 이차 출력이 들었다(P7, 하네스 154za). nextBP[p] = p 부터
  // 첫 `](` 의 `]` 자리, nextWS[p] = p 부터 첫 공백(JS `\s` — trim 과 같은 모음), lastNon[p] = p 앞 마지막 공백 아닌 글자의 자리
  let nextClose = null
  let nextBP = null
  let nextWS = null
  let lastNon = null
  const destA = (i) => {
    if (text[i + 1] !== '(') return null
    if (!nextClose) {
      const n = text.length
      nextClose = new Int32Array(n + 1).fill(n)
      nextBP = new Int32Array(n + 1).fill(n)
      nextWS = new Int32Array(n + 1).fill(n)
      lastNon = new Int32Array(n + 1).fill(-1)
      for (let p = n - 1; p >= 0; p--) {
        nextClose[p] = text[p] === ')' ? p : nextClose[p + 1]
        nextBP[p] = text[p] === ']' && text[p + 1] === '(' ? p : nextBP[p + 1]
        nextWS[p] = /\s/.test(text[p]) ? p : nextWS[p + 1]
      }
      for (let p = 1; p <= n; p++) lastNon[p] = /\s/.test(text[p - 1]) ? lastNon[p - 1] : p - 1
    }
    const close = nextClose[i + 2]
    if (close >= text.length || close === i + 2) return null
    const ov = nextBP[i + 2]
    if (ov < close) {
      // 겹친 대상 — `](` 의 `(` 를 품어 늘 어림 못 하는 꼴(odd)이다. 공백은 다듬은 대상 [첫 공백 아닌 글자, 마지막 공백 아닌 글자] 안에서만 센다
      let a = i + 2
      while (a < close && /\s/.test(text[a])) a++
      const b = lastNon[close]
      const gap = nextWS[a] < b
      // 겹친 대상은 다음 `](` 까지만 낸다 — 공백은 어느 한 조각에 들어 그 조각의 대상으로 운다. 공백 없는 겹친 대상도 자른다 — 그 뒤로
      // 건너뛰어도 코드 스팬마다 따로 걷는 걸음이 스팬마다 먼 `)` 까지의 대상을 하나씩 냈다(1차 Claude 리뷰 MINOR — main 부터). 낸 대상은
      // `](` 로 끝나 있는 파일이 되지 않고 조각도 앵커가 되지 않으니 검사 4 · 23 은 옛 대상처럼 운다(경로가 `..` 로 되돌아 있는 파일이
      // 되던 꼴 `[a](x [b](y/../plan.md)` 는 이제 운다 — 경보 쪽)
      return { dest: text.slice(i + 2, ov + 2), end: close + 1, gap, odd: true }
    }
    return { dest: text.slice(i + 2, close), end: close + 1 }
  }
  const walk = (from, to, spans, end = to, code = false, extra = null) => {
    const stack = []
    // stack[0..deadBelow) 의 이미지 아닌 여는 것은 죽었고 stack[0..maybeBelow) 는 어림 못 하는 링크를 품었다 — 쌓인 것을 모두 고치던 동안
    // `[` 줄기 뒤 링크가 많으면 이차 시간이 들었다(하네스 154r · 154s · 154t). 꺼낼 때 제 자리로 보고, 꺼낸 깊이 아래로 줄인다
    let deadBelow = 0
    let maybeBelow = 0
    let h = 0
    let bang = -1
    for (let i = from; i < to; i++) {
      if (spans) {
        while (h < spans.length && spans[h][1] <= i) h++
        if (h < spans.length && spans[h][0] <= i) {
          i = spans[h][1] - 1
          continue
        }
      }
      const c = text[i]
      if (c === '\\') {
        i++
        continue
      }
      if (c === '!') bang = i
      else if (c === '[') stack.push({ at: i, image: bang === i - 1, alive: true })
      else if (c === ']' && stack.length) {
        const o = stack.pop()
        if (stack.length < deadBelow && !o.image) o.alive = false
        if (stack.length < maybeBelow) o.maybe = true
        if (deadBelow > stack.length) deadBelow = stack.length
        if (maybeBelow > stack.length) maybeBelow = stack.length
        if (!o.alive) continue
        const m = destA(i)
        // 대상이 영역(문단)을 넘으면 링크가 아니다 — `)` 앞에 빈 줄이 끼면 GitHub 은 글자로 그린다. 넘던 동안 링크 글 안의 § 가
        // 그 대상의 절로 확인돼 초록이었다 (2026-12-11 #120 Grok 리뷰, 하네스 146t5·146t7). 코드 스팬 안쪽을 걸을 때의 끝(end)은
        // 스팬이 아니라 그 문단의 끝이다 — 코드로 쓴 링크 꼴은 `)` 가 스팬 밖이어도 main 처럼 본다(146t8)
        // 걸음의 구조(어느 `[` 와 `]` 가 맺히고, 무엇을 죽이고 건너뛰는가)는 main 과 같고, 덧붙인 걸음이 건너뛸 스팬도 main 의 판정으로
        // 고른다 — 맺히는 링크가 main 과 같다. GitHub 이 다르게 읽을 수 있는 꼴은 `sure` 만 낮추고, 검사 24 는 sure 거짓인 링크에서 바깥으로
        // 넘어가지 않으므로 `§` 쪽은 경보만 는다. 구조를 고치던 동안 고칠 때마다 다음 리뷰가 그 고침의 회귀를 찾았다
        // (2026-12-14 #122 4·5·6차 리뷰 — 3·4·5차 고침이 낳았다)
        if (!m || m.end > end) {
          // 빈 대상 `]()` 는 GitHub 에서 링크(href="")일 수 있다(HTML 속성·주석·자동 링크 안이면 글자다) — 품은 링크를 `§` 에 쓰지
          // 않는다. 대상 꼴이 받지 않아 바깥 링크로 맨 § 를 밝혔다 (4차 리뷰 — main 부터). 빈 대상 이미지는 바깥을 끝내지 않는다
          if (!m && !o.image && text[i + 1] === '(' && text[i + 2] === ')') maybeBelow = stack.length
          continue
        }
        const t = m.odd ? '' : m.dest.trim()
        const gap = m.odd ? m.gap : /\s/.test(t)
        // GitHub 이 이 대상을 어떻게 읽을지 어림하지 못하는 꼴 — 괄호 짝·`\)` 를 넘어 읽고(첫 `)` 에서 멈추는 destA 와 다르다),
        // 꺾쇠 안 공백과 공백 뒤 제목(`"t"`·`'t'`·`(t)`)을 받고, NBSP·`\v`·`\f` 같은 공백 아닌 공백을 대상의 글자로 본다. 이 링크와 그것을
        // 품은 링크를 `§` 에 쓰지 않는다 (2026-12-14 #122 3·4차 리뷰 — main 부터: 바깥 링크로 맨 § 를 밝혔다)
        const odd = m.odd || /[(\\]/.test(t) || t[0] === '<' || /[^\S\t\n\r ]/.test(m.dest) || (gap && /["']/.test(t))
        if (odd) maybeBelow = stack.length
        if (extra) { if (!extra.has(i)) links.push({ opener: o.at, closer: i, dest: m.dest, image: o.image, sure: false }) }
        else links.push({ opener: o.at, closer: i, dest: m.dest, image: o.image, sure: !gap && !odd && !o.maybe && (code ? lineAt(o.at) === lineAt(i) : sureSpan(o.at, i)) && !refLike(o.at, i) })
        // 안에 공백(줄바꿈도)이 든 대상은 GitHub 에서 링크가 아니다(제목 `"…"` 만 예외). 예전처럼 대상으로는 내되(제목 붙은 링크가
        // 그 대상째 운다 — conventions) 링크로 치지 않는다: 바깥 `[` 를 죽이지 않고, 그 안을 건너뛰지 않는다. 건너뛰던 동안
        // `[a](https://… y [b](nope.md) z)` 의 안쪽 진짜 링크를 삼켰다 (2026-12-11 #120 Claude 리뷰 MINOR-2, 하네스 146t2 계열).
        // 앞뒤 공백(`)` 앞 줄바꿈 하나도)은 GitHub 에서도 링크다 — 그래서 다듬은 대상으로 본다 (146t6 이 지킨다. 146t4 는
        // main 과 갈리는 자리의 증인이다 — 다듬지 않아도 링크로 기록돼 § 는 그 대상에서 찾는다). 그 링크 자신은 `§` 에 쓰지 않는다
        if (gap) continue
        if (!o.image) deadBelow = stack.length
        i = m.end - 1
      }
    }
  }
  let reg = null
  const regions = []
  const flush = () => {
    if (!reg) return
    regions.push(reg)
    if (reg.code) walk(reg.from, reg.to, null, reg.to, true)
    else {
      const spans = codeSpans(text.slice(reg.from, reg.to)).map(([a, b]) => [reg.from + a, reg.from + b])
      reg.spans = spans
      // approx 줄을 건너는 스팬은 § 를 숨기지 않는다. HTML 줄(runs 가 이은 것)에 걸친 스팬도 — 블록이었다면 GitHub 은 백틱을 글자로
      // 그린다. 숨기던 동안 인용 안 목록 뒤 HTML 블록 속 백틱 § 가 초록이었다 (2026-12-12 #120 돌연변이, 146l140)
      // 펼침 인자(`push(...)`)로 넣지 않는다 — 한 문단의 스팬이 십몇만 개면 인자가 스택을 넘쳐 게이트가 죽었다 (하네스 154x)
      for (const [a, b] of spans) if (sureSpan(a, b) && !htmlSpan(a, b)) holes.push([a, b])
      walk(reg.from, reg.to, spans)
      for (const [a, b] of spans) walk(a, b, null, reg.to, true)
      // approx 줄을 건너는 스팬은 링크도 삼키지 않는다 — 흉내로 이은 줄들이 GitHub 에서 다른 블록이면 그 백틱은 짝을 이루지 않는다.
      // 그런 스팬을 건너뛰지 않는 걸음을 한 번 더 하고 새로 맺힌 링크만 더한다. 스팬을 통째로 건너뛰고 안쪽만 걷던 동안 스팬 안의
      // `[참고` 와 스팬 밖의 `](nope.md)` 가 어느 걸음에서도 맺히지 않아 그 끊긴 링크를 놓쳤다 (2026-12-13 #120 22차 격자 g3 를 23차
      // 첫 시안으로 잰 결과, 146l244 · 146l244b. main 은 잡는다)
      // 건너뛸 스팬은 정의 영역과 상관없이 고른다 — 맺히는 링크는 main 과 같아야 한다(검사 4·5·23 이 모두 읽는다). sureSpan 으로 고르던
      // 동안 정의를 더 모으면 이 걸음이 건너뛰는 스팬이 달라져 링크가 사라지거나 늘었다 (2026-12-14 #122 8차 리뷰 — 79cef92 부터)
      const sure = spans.filter(([a, b]) => approxSure(a, b))
      if (sure.length < spans.length) walk(reg.from, reg.to, sure, reg.to, false, new Set(links.map((l) => l.closer)))
    }
    reg = null
  }
  raw.forEach((l, i) => {
    const key = isBlank(l) ? null : blocks.literal[i] ? 'code' : blocks.paraId[i] ? `p${blocks.paraId[i]}` : `l${i}`
    if (!reg || reg.key !== key) {
      flush()
      if (key) reg = { key, code: key === 'code', from: starts[i] }
    }
    defZone[i] = defLine[i] === true || (reg !== null && reg.from < starts[i] && defZone[i - 1] === true)
    if (reg) reg.to = starts[i] + l.length
  })
  flush()
  // ---- 읽기 B — GitHub 처럼 읽는 둘째 걸음 (2026-12-15 #122 의 '둔 것', 걸음 구조 재설계) ----
  // 위 걸음(읽기 A)은 main 그대로 둔다. 구조를 고치던 동안 고칠 때마다 다음 리뷰가 그 고침의 회귀를 찾았다 (#122 3–9차).
  // 대신 같은 영역을 CommonMark 의 인라인 차례로 한 번 더 읽는다 — 코드 스팬과 날 HTML · 자동 링크는 먼저 시작한 쪽이 이기고
  // 통째로 글자다(안의 대괄호 · 백틱을 세지 않는다), 이스케이프는 글자 하나다(엔티티는 영숫자라 글자마다 읽어도 같다), 대상은 괄호 짝 ·
  // 꺾쇠 · 제목까지 읽고 빈 대상 `]()` 도 링크다, 줄마다 컨테이너 표지(`>`)를 떼고 읽는다, 문단 머리의 참조 정의 줄은 GitHub 처럼
  // 떼어 낸다, 이미지의 글(alt) 안에서 맺힌 링크는 링크가 아니다.
  // 두 읽기는 소비자마다 **경보가 느는 쪽으로만** 합친다 — 읽기 B 가 틀려도 main 이 울던 것을 침묵시키지 못하고 헛경보만 는다.
  //   검사 4 · 23(대상 확인) = A ∪ B 의 대상, 검사 5(도달) = A 와 B 가 같이 맺은 링크의 대상,
  //   검사 24 = A 의 링크 그대로 · sure 는 B 도 같은 링크를 확실히 맺을 때만 · 숨기는 스팬은 A ∩ B · 펜스는 A ∩ (정의 줄을 뗀 판)
  //   셋째 걸음 G(아래)도 B 와 같은 자리에서 같은 쪽으로 합친다 — 대상은 A ∪ B ∪ G, 도달 · sure · 숨기는 스팬은 G 도 함께일 때만
  // 코드 영역과 코드 스팬 안에서 맺힌 링크(main 이 예전처럼 확인하는 꼴)는 B 가 A 를 그대로 따른다.
  // 문단 머리의 정의 줄 — 앞 줄도 떼어 낸 정의거나 문단이 바뀐 자리(첫 줄 · 빈 줄 뒤도 paraId 가 바뀐다). 문단 중간의 정의 꼴 줄은 글이다
  const lead = []
  raw.forEach((l, i) => {
    lead[i] = defLine[i] === true && (lead[i - 1] === true || !blocks.paraId[i] || blocks.paraId[i] !== blocks.paraId[i - 1])
  })
  // 읽기 B 의 참조 이름은 떼어 낸 정의(lead)의 것뿐이다 — 문단 중간의 `[r1]: …` 는 GitHub 에서 글이라 `[r1]` 도 글자다. 모든 정의 꼴 줄의
  // 이름을 쓰던 동안 그 `[r1]` 을 참조식 링크로 보아 바깥 `[` 를 죽여 끊긴 링크를 놓쳤다(#122 8차의 여러 줄 코드 스팬 꼴)
  const labelsB = new Set(defName.filter((x, k) => x && lead[k]))
  const B = ghRead(raw, starts, regions, lead, labelsB, notes, lineAt)
  // ---- 읽기 G — 읽기 B 에 GFM 확장 둘을 더한 셋째 걸음 (2026-12-17, #123 의 둔 발견 3 · 4) ----
  // 표 줄은 `|` 마다 칸으로 끊어 따로 읽고 머리보다 많은 칸은 버린다(scanBlocks 의 row, 흉내 표의 줄도), 여는 대괄호가 쌓여 있지 않은
  // 자리의 확장 자동 링크(extAutolink)는 통째로 글자다. B 를 고치지 않고 따로 두어 B 와 똑같이 경보가 느는 쪽으로만 합친다 — sure 와 도달은
  // G 도 같은 링크를 맺을 때만, 숨기는 스팬은 G 도 볼 때만, 대상 확인은 G 에만 있는 링크도 더한다. 그래서 G 가 틀려도(넓게 잡은 꼴,
  // 표가 아닌 흉내 표) 헛경보만 늘고 A · B 가 울던 것을 침묵시키지 못한다. B 를 그 자리에서 고치면 B 에만 있던 대상 확인을 잃을 수 있다
  const G = ghRead(raw, starts, regions, lead, labelsB, notes, lineAt, blocks.row)
  const regionOf = (pos) => {
    let lo = 0
    let hi = regions.length - 1
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1
      if (regions[mid].from <= pos) lo = mid
      else hi = mid - 1
    }
    return regions[lo]
  }
  // 스팬은 차례대로 놓이고 겹치지 않는다 — pos 앞에서 시작한 마지막 스팬만 본다. 스팬마다 훑던 동안 링크마다 영역의 스팬을 다 밟아
  // 코드 스팬마다 링크 꼴이 든 문단에서 이차 시간이 들었다(#148 1차 Claude 리뷰 MINOR — main 부터, 하네스 154zc)
  const inCode = (pos) => {
    const r = regionOf(pos)
    if (r.code) return true
    let lo = 0
    let hi = r.spans.length - 1
    if (hi < 0 || r.spans[0][0] > pos) return false
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1
      if (r.spans[mid][0] <= pos) lo = mid
      else hi = mid - 1
    }
    return pos < r.spans[lo][1]
  }
  const keyOf = (l) => `${l.opener}|${l.closer}|${l.image ? 1 : 0}|${l.dest}`
  const bLinks = new Map(B.links.map((l) => [keyOf(l), l]))
  const gLinks = new Map(G.links.map((l) => [keyOf(l), l]))
  for (const l of links) {
    if (inCode(l.opener)) {
      l.edge = true
      continue
    }
    const key = keyOf({ ...l, dest: l.dest.trim() })
    const b = bLinks.get(key)
    const g = gLinks.get(key)
    l.edge = Boolean(b && g)
    if (!b || !b.sure || !g || !g.sure) l.sure = false
  }
  const aDests = new Set(links.map((l) => `${l.closer}|${l.dest.trim()}`))
  const extra = [...B.links, ...G.links].filter((l) => !aDests.has(`${l.closer}|${l.dest}`)).map((l) => l.dest)
  const gHoles = new Set(G.holes.map(([a, b]) => `${a}|${b}`))
  const bHoles = new Set(B.holes.map(([a, b]) => `${a}|${b}`).filter((k) => gHoles.has(k)))
  links.sort((a, b) => a.closer - b.closer)
  const index = { links, holes: holes.filter(([a, b]) => bHoles.has(`${a}|${b}`)), defs, bad, extra, lead, edges: links.filter((l) => l.edge).map((l) => l.dest), closers: new Set(links.map((l) => l.closer)), sureClosers: new Set(links.filter((l) => l.sure).map((l) => l.closer)) }
  linkIndexCache.set(text, index)
  return index
}
const linkTargets = (s) => linkIndex(s).links.map((l) => l.dest)

// 4. 상대 링크가 전부 해석되는가
let links = 0
for (const p of md) {
  const s = readFileSync(join(ROOT, p), 'utf8')
  const { defs, bad, extra } = linkIndex(s)
  for (const dest of [...linkTargets(s), ...extra, ...defs]) {
    // 앞뒤의 ASCII 공백만 다듬는다 — GitHub 은 NBSP·U+2028 같은 글자를 대상에 넣는다(href 의 %C2%A0). JS trim 으로 지우던 동안
    // `[가](plan.md<NBSP>)` 와 그런 정의를 있는 파일로 보고 놓쳤다 (2026-12-14 #122 2차 리뷰 — main 부터)
    // 끝 공백은 공백 아닌 글자 바로 뒤에서만 맞춘다 — 공백 덩이의 자리마다 끝까지 읽어 이차 시간이 들었다 (3차 리뷰 NIT)
    let t = dest.replace(/^[ \t\r\n]+|(?<![ \t\r\n])[ \t\r\n]+$/g, '')
    if (/^(https?:|mailto:|#)/.test(t)) continue
    t = t.split('#')[0]
    if (!t) continue
    links++
    if (!existsSync(resolve(ROOT, dirname(p), t))) fail(`${p} : 끊긴 링크 -> ${t}`)
  }
  for (const i of bad) fail(`${p}:${i + 1} : 여러 줄에 걸친 참조 정의 — 대상을 확인할 수 없다. 이름과 대상을 한 줄에 쓴다`)
}

// 5. 진입점에서 모든 색인 문서에 도달하는가 (고정점까지 확장)
const reach = new Set(['README.md'])
for (let n = -1; n !== reach.size;) {
  n = reach.size
  for (const p of [...reach]) {
    if (!p.endsWith('.md') || !existsSync(join(ROOT, p))) continue
    const s = readFileSync(join(ROOT, p), 'utf8')
    // 두 읽기가 같이 맺은 링크만 길로 센다 — GitHub 이 그리지 않을 수 있는 링크로 고아를 숨기지 않는다 (linkIndex 의 읽기 B)
    for (const dest of linkIndex(s).edges) {
      let t = dest.trim()
      if (/^(https?:|mailto:|#)/.test(t)) continue
      t = t.split('#')[0]
      if (!t) continue
      const abs = resolve(ROOT, dirname(p), t)
      if (existsSync(abs) && statSync(abs).isFile()) reach.add(rel(abs))
    }
  }
}
for (const p of indexed) if (!reach.has(p)) fail(`${p} : 진입점 README.md 에서 도달 불가 (고아 문서)`)

// 목록·인용 안의 ATX 헤딩. GitHub 은 이것에도 앵커를 만든다 (하네스 124g·124h).
const CONTAINED_HEADING = /^[ \t]*(?:>[ \t]?|(?:[-*+]|\d{1,9}[.)])[ \t]+)+#{1,6}(?:[ \t]|$)/
// 날 HTML 헤딩 태그. GitHub 은 이것에도 앵커를 만든다 (하네스 124i). 이스케이프한 `\<` 는 글자이고
// HTML 주석(2 꼴) 안은 렌더되지 않는다 (하네스 129l).
const RAW_HEADING_TAG = /<h[1-6](?:[\s>/]|$)/i
// scanBlocks 가 보지 않는 자리 — 두 겹 이상의 컨테이너 표지 뒤, 또는 목록 맥락에서 깊이(4칸 이상) 들여 쓴 줄.
// 거기서 HTML 블록이 열리면 GitHub 은 그 컨테이너 안의 `##` 를 숨긴다. 모르는 꼴로 센다 (하네스 129p).
// 표지 뒤 공백은 앞보기 잡기로 한 번에 먹는다(`(?=([ \t]+))\1`, 되물리지 않음) — 다음 표지 앞 `[ \t]*` 와 같은 글자를 받아, 되물리던 동안
// `- ` 뒤 긴 공백과 글자 하나에서 자리마다 다시 시도해 제곱 시간이었다. 다음 표지는 공백이 아니라 나누는 자리가 달라도 끝이 같다 (하네스 154d)
const NESTED_PREFIX = /^[ \t]*(?:>[ \t]?|(?:[-*+]|\d{1,9}[.)])(?=([ \t]+))\1)(?:[ \t]*(?:>[ \t]?|(?:[-*+]|\d{1,9}[.)])(?=([ \t]+))\2))+/
const opensHtmlBlock = (rest) => Boolean(htmlStart(rest, false))

// 글이 `](대상)` 과 끝 공백(스페이스 · 탭)으로 끝나면 그 `]` 의 자리(`index`)와 대상(`[1]`) — 정규식 `/\]\(([^)\s]+)\)[ \t]*$/.exec(left)`
// 와 같은 답(가장 왼쪽 `](`)을 걸음으로 낸다. 그 정규식은 `](` 마다 대상 꼴 줄기를 끝까지 다시 훑어, 닫히지 않은 `](` 가 많은 줄의
// § 에서 제곱 시간이었다(하네스 154j). 맞는 `](` 는 마지막 `)` 앞의 `[^)\s]` 줄기 안에 있어야 하고, 그중 가장 왼쪽이다
function linkBefore(left) {
  let t = left.length
  while (t > 0 && (left[t - 1] === ' ' || left[t - 1] === '\t')) t--
  const close = t - 1
  if (left[close] !== ')') return null
  let r = close
  while (r > 0 && !/[)\s]/.test(left[r - 1])) r--
  const q = left.indexOf('](', r)
  if (q < 0 || q + 2 >= close) return null
  const m = [left.slice(q), left.slice(q + 2, close)]
  m.index = q
  return m
}

// 한 줄 인라인 링크 `[글](대상)` · `![글](대상)` 을 글로 바꾼다 — `s.replace(/!?\[([^\]\n]*)\]\([^)\n]*\)/g, '$1')` 과 같은 답을 걸음으로
// 낸다. 그 정규식은 `[` 마다 줄 끝(또는 첫 `]`)까지 다시 훑어, 닫히지 않은 `[` 줄기에서 제곱 시간이었다(하네스 154e). 자리마다 다음 `]`
// · `)` · 줄바꿈을 미리 재 둔다. 같은 답인지는 옛 정규식과의 차등 대조로 쟀다(#131 본문)
function stripInlineLinks(s) {
  const n = s.length
  const nextClose = new Int32Array(n + 1)   // k 이후 첫 `]` 또는 줄바꿈의 자리 (없으면 n)
  const nextParen = new Int32Array(n + 1)   // k 이후 첫 `)` 또는 줄바꿈의 자리 (없으면 n)
  nextClose[n] = nextParen[n] = n
  for (let k = n - 1; k >= 0; k--) {
    nextClose[k] = s[k] === ']' || s[k] === '\n' ? k : nextClose[k + 1]
    nextParen[k] = s[k] === ')' || s[k] === '\n' ? k : nextParen[k + 1]
  }
  let out = ''
  let from = 0
  for (let i = 0; i < n; i++) {
    const open = s[i] === '!' && s[i + 1] === '[' ? i + 1 : s[i] === '[' ? i : -1
    if (open < 0) continue
    const close = nextClose[open + 1]
    if (s[close] !== ']' || s[close + 1] !== '(') continue
    const paren = nextParen[close + 2]
    if (s[paren] !== ')') continue
    out += s.slice(from, i) + s.slice(open + 1, close)
    from = paren + 1
    i = paren
  }
  return out + s.slice(from)
}

// 소스가 줄 머리(공백 뒤)에서 mcp 를 들여오나 — `/^\s*(?:from|import)\s+mcp\b/m.test(s)` 와 같은 답을 걸음으로 낸다. 그 정규식은
// 줄 머리마다 `\s*` 로 뒤 공백을 다시 훑어, 줄 끝 글자(`\r` 등) 줄기에서 제곱 시간이었다(하네스 154f). `from`·`import` 앞 공백 줄기를
// 거슬러 올라 문서 머리에 닿거나 그 줄기에 줄 끝 글자가 들면 줄 머리다 — 줄기는 들여오기마다 따로라 다 합쳐도 한 번 훑는다
function importsMcp(s) {
  for (const { index } of s.matchAll(/(?:from|import)\s+mcp\b/g)) {
    let k = index
    while (k > 0 && /\s/.test(s[k - 1])) k--
    if (k === 0 || /[\n\r\u2028\u2029]/.test(s.slice(k, index))) return true
  }
  return false
}

// 펜스 밖 줄만 남기고 코드 스팬을 지운 산문. 스팬은 codeSpans 로 가른다 — 백틱 하나짜리 정규식은 이스케이프한
// 백틱 사이와 백틱 여럿으로 연 스팬 사이의 산문까지 지웠다 (2026-12-09 재리뷰, 하네스 01b·23h).
function stripCode(src) {
  const lines = src.split('\n')
  const { fence, unclosed } = scanBlocks(lines)
  const out = []
  lines.forEach((line, i) => {
    if (!fence[i]) out.push(outsideSpans(line))
  })
  return { prose: out.join('\n'), unclosed }
}

for (const p of md) {
  const { prose, unclosed } = stripCode(readFileSync(join(ROOT, p), 'utf8'))
  if (unclosed) fail(`${p} : 닫히지 않은 코드 펜스 — 이후 본문이 코드로 먹혀 검사에서 빠진다.`)
  for (const d of DEICTIC) {
    if (prose.includes(d)) fail(`${p} : 머지 후 의미를 잃는 지시어 "${d}" — 커밋 해시·날짜·PR 번호로 고정한다.`)
  }
}

// 27. HTML 주석은 그 HTML 블록 안에서 닫는다 — 위 닫히지 않은 코드 펜스의 짝이다.
//     인용·목록 항목이 끝나면 그 안의 HTML 블록도 끝나지만(`> <!-- a` 뒤 `>` 없는 줄) GitHub 은 블록의 날 HTML 을 그대로 내보내고,
//     닫히지 않은 `<!--` 는 HTML 정화 단계에서 **문서의 나머지**를 다음 날 `-->` 까지 주석으로 삼킨다 — 헤딩 · 링크 · 문장이 다 사라진다.
//     블록 판정(scanBlocks)은 그 줄들을 새 블록으로 읽으니 조각 · 도달성 · 있어야 하는 문장 검사가 GitHub 에 없는 글로 초록이 된다
//     (2026-12-16 GitHub 렌더 실측: `> <!-- a` · 빈 줄 · `## 숨은 절` · `[a](#숨은-절)` 이 통과했다. 맨 위 `<div>` 뒤 `<!-- a` 와 빈 줄,
//     `- <!-- a`, `> > <!-- a` 도 같다). 삼킴을 소비자마다 흉내 내지 않고 그 꼴을 실패시킨다 — 파일 끝까지 열린 주석도 실패다.
//     - 주석은 HTML 의 차례로 읽는다: `<!--` 가 열고 `-->` · `--!>` 가 닫는다. `<!-->` · `<!--->` 는 그 자리에서 닫힌다.
//     - 같은 HTML 블록(scanBlocks 의 hblock)의 줄끼리만 열린 주석을 잇는다 — 블록이 바뀌는 줄에서 열려 있으면 실패다. 바로 붙은 다른
//       블록에서 닫혀도 실패다: 그 사이 GitHub 이 만든 `</blockquote>` 같은 태그가 삼켜진다.
//     - 확실한 문단 줄(para 이고 literal · approx 가 아님)은 이 읽기로 보지 않는다 — 인라인의 닫히지 않은 `<!--` 는 GitHub 이 글자로
//       그린다. 펜스 · 들여 쓴 코드 줄도 보지 않는다 — 다만 흉내로 이은 줄(approx)의 펜스 판정은 믿지 않는다(`> > <pre>` · `>   <a>` 뒤
//       "> ```" 를 펜스로 보아 GitHub 이 블록 날글로 내보내는 `  > 글 <!-- c` 를 건너뛰었다 — #126 3차 퍼지, GitHub 렌더).
//       그 밖의 줄(헤딩 · 표 · 흉내 문단 · approx 줄)은 그 줄 안에서 닫혀야 한다 — 블록인지
//       모르는 줄이라 경보 쪽으로 본다(헤딩 · 표 칸의 `<!--` 는 GitHub 이 글자로 그려 헛경보다).
//     - 예외 — 인라인 처리 지시 `<? … ?>` · CDATA `<![CDATA[ … ]]>` 는 cmark 가 날 HTML 로 내보내는데 GitHub 은 그 끝을 달리 읽는다.
//       처리 지시는 `<?` 만 지우고 몸을 글로 두어 몸 안의 `<!--` 가 어디서든 주석을 열고, CDATA 는 첫 `>` 까지만 지워 그 뒤 몸의 `<!--`
//       가 주석을 연다 — 뒤를 삼킨다(`글 <? a > <!-- b ?> 끝`, 2026-12-16 #126 Claude 리뷰어 1차 MAJOR-1 · 2차 MINOR-1, GitHub 렌더).
//       그래서 블록이 아닌 줄은 문단(paraId)마다 모아, 처리 지시는 `?>` 전에, CDATA 는 첫 `>` 뒤 `]]>` 전에 `<!--` 가 오면 실패다 —
//       그 표지들이 코드 스팬 안 글자여도 운다(경보 쪽). 선언 `<!X … >` 는 cmark 도 첫 `>` 에서 닫아 갈리지 않는다.
//       tagfilter 태그(`<xmp>` · `<script>` 등)의 속성값 안 `<!--` 도 같은 묶음에서 운다 — 아래 filteredTags.
//       묶음에는 흉내로 이은 줄(approx)의 펜스 줄도 그대로 빠진다 — 넣어 보아도 퍼지에서 막는 거짓 초록이 없고 헛경보만 늘었다(#126 3차).
//     - 낱 CR 은 GitHub 에서 줄 끝이다 — 게이트는 LF 로만 줄을 나누므로 **파일의 첫 낱 CR 부터 끝까지** 모든 줄(펜스 · 문단도)의 판정을
//       믿지 않고 그 줄 안에서 닫혀야 하며, 주석이 열린 채 낱 CR 을 만나면 실패다. 낱 CR 은 그 뒤 줄의 펜스 · 문단 판정까지 바꾼다
//       (`code` 낱 CR "```" 가 펜스를 닫아 뒤 `<!-- a` 가 맨 위 블록이 된다 — #126 1차 MAJOR-2, GitHub 렌더).
//     - 파일 머리의 BOM 은 떼고 읽는다 — GitHub 은 BOM 뒤 `<!--` 를 블록으로 연다(#126 1차 MINOR).
// 28. HTML 태그도 그 HTML 블록 안에서 닫는다 — 검사 27 의 짝이다. 블록이 태그 안(`<div` · `<div a=x` · `<?x` · `<!x`)에서 끝나면
//     GitHub 은 다음 `>` 까지, 속성값 따옴표 안(`<div a="x`)에서 끝나면 다음 같은 따옴표까지 뒤를 태그로 먹는다 — 맨 위 블록이면
//     다음 헤딩의 `<h2>` 가 먹혀 앵커가 사라지고, 따옴표면 본문이 통째로 사라진다(2026-12-16 GitHub 렌더 · cmark-gfm 원시 출력:
//     `<div a='x` · 빈 줄 · `## 숨은 절` · `[a](#숨은-절)` 이 통과했다. `> <div a="x` · `- <div a='x` 도 같다). 문단 · 표 · 헤딩의
//     닫히지 않은 태그는 cmark 가 글자로 내보내 무해하다. 인용 · 항목 끝의 따옴표 없는 꼴은 닫는 태그 하나만 먹어 보이는 차이가 없지만
//     같이 운다(경보 쪽 — 맨 위와 가르지 않는다).
//     - 줄은 검사 27 과 같은 자리에서 같은 규칙으로 본다(같은 블록끼리만 잇고 · 모르는 줄은 그 줄 안에서 닫고 · 낱 CR 뒤는 줄마다).
//       다만 컨테이너 밖 맨 위의 헤딩 · 표 줄은 보지 않는다(아래 루프).
//       인용 표지 `>` 는 태그 안에서 태그를 닫는 글자라 날 글과 줄머리 표지를 뗀 글을 둘 다 이어 읽고 어느 쪽이든 열려 있으면 운다.
//     - 드러난 몸(인라인 처리 지시 · CDATA · tagfilter 태그 — 위 예외, 그리고 HTML 이 cmark 보다 먼저 닫을 수 있는 인라인 주석)도 그 몸을 HTML 차례로 읽어
//       태그 안에서 끝나면 운다.
//     - 주석 안은 이 검사가 보지 않는다 — 검사 27 의 몫이다.
// HTML 차례(WHATWG 토크나이저)를 태그 · 주석의 경계만큼 흉내 낸다. 상태: data · comment · bogus(`<?` · `<!` · `</` 뒤 글자 아닌 것)
// · name(태그 이름) · before(속성 앞) · attr · after(속성 이름 뒤) · eq(`=` 뒤) · dq · sq · unq · raw. cr 은 태그 · 원시 글 안에서 낱 CR 을
// 만났는가다.
// - GitHub 의 tagfilter 는 아래 TAGFILTER_AT 의 이름 뒤가 탭 · LF · CR · 스페이스 · `>` · `/>` 일 때만 `<` 를 글자로 바꾼다 — `\f` · `\v` · `/` 뒤 `>` 아닌
//   것(`<xmp/x>` · `<xmp\f>`)은 거르지 않는다(2026-12-16 GitHub 렌더). 거르지 않은 여는 태그는 원시 글 원소(raw)를 열어 뒤 문서를 통째로
//   글로 삼키고, 거르지 않은 닫는 태그 `</이름` + `\f` · `/`(뒤가 `>` 아님) 만 닫는다(`</xmp >` · `</xmp>` 는 걸러져 닫지 못한다).
//   plaintext 는 닫히지 않는다. script 도 닫힌 것으로 보지 않는다 — 안의 `<!--<script/x>` 가 이중 이스케이프로 들어가 첫 닫는 태그를
//   무르는데(`<script/x><!--<script/x></script/x>-->` 는 뒤를 지운다, #128 Claude 리뷰어 1차 BLOCKER-2) 그 상태를 흉내 내지 않는 경보 쪽이다.
//   raw 는 열린 상태라 블록 끝에서 태그처럼 운다. 원시 글 원소를 흉내 내지 않던 동안 `<div>` · `<xmp/x>` 와 `글 <xmp\f> 끝` 이
//   통과했다(main 부터, GitHub 은 뒤 헤딩을 글로 삼킨다). 이 집합이 `\v` · `\f` 까지 거른다고 보면 `<div>` · `<xmp\f>` 가 다시 통과한다.
// - 이 읽기는 HTML 이름공간만 안다 — svg · math 안에서는 CDATA 가 `]]>` 까지 가고 위 이름들이 보통 원소다. 그 갈림은 아래 SVG_TAG 규칙이
//   파일 단위로 막는다(이름공간을 따라가지 않는다).
const TAGFILTER_AT = /^\/?(?:title|textarea|style|xmp|iframe|noembed|noframes|script|plaintext)(?:[\t\n\r >]|\/>)/i
const RAW_START = /^(?:title|textarea|style|xmp|iframe|noembed|noframes|script|plaintext)(?=[\t\n\f\r />])/i
const RAW_NAMES = ['', 'title', 'textarea', 'style', 'xmp', 'iframe', 'noembed', 'noframes', 'script', 'plaintext']
const TAG_STATES = { data: 0, comment: 1, bogus: 2, name: 3, before: 4, attr: 5, after: 6, eq: 7, dq: 8, sq: 9, unq: 10, raw: 11 }
const isTagSpace = (c) => c === ' ' || c === '\t' || c === '\n' || c === '\f' || c === '\r'
// 상태 글자는 `바탕|원시 이름` 이다 — 이름은 거르지 않은 여는 태그 안(그 태그가 `>` 로 닫히면 raw 로 간다)과 raw 안에서만 붙는다.
// from · memo 는 드러난 몸 · tagfilter 태그 몸(아래)용이다 — 같은 끝을 가진 몸들을 읽으며 지난 (자리, 상태) 마다 그 자리를 처음 지난
// 읽기의 번호를 memo 에 적어 두고, 다른 몸이 같은 자리에 같은 상태로 닿으면 거기서 멈춰 그 읽기의 끝 상태를 받는다. 차례는 결정적이라
// 끝이 같다 — 여는 표지마다 따로 읽는 일이 선형이 된다. 한 읽기는 자리가 앞으로만 가 제 표시를 다시 밟지 않고, 앞선 읽기는 다 끝나
// 끝 상태가 적혀 있다. 표는 상태마다 몸의 첫 자리부터 끝까지의 Int32Array 다 — (자리, 상태) 를 Map 키로 쌓던 판은 수백만 자 문단 하나에서
// V8 Map 의 항목 한계(2^24)를 넘어 게이트가 예외로 죽었다(#134 Claude 리뷰어 1차 MINOR-1 — 드러난 몸 길은 main 부터, 함수 수준 실측)
const htmlMemo = (starts) => {
  let base = Infinity
  for (const at of starts) if (at < base) base = at
  return { base, by: [], out: [] }
}
function htmlRead(s, state, from = 0, memo = null) {
  let [st, pend = ''] = state.split('|')
  let cr = false
  const id = memo ? memo.out.push('') : 0   // 이 읽기의 번호(1 부터)
  for (let i = from; i < s.length; i++) {
    if (memo) {
      const code = TAG_STATES[st] * 10 + RAW_NAMES.indexOf(pend)
      const by = (memo.by[code] ??= new Int32Array(s.length - memo.base))
      const k = by[i - memo.base]
      if (k) {
        ;[st, pend = ''] = memo.out[k - 1].split('|')
        break
      }
      by[i - memo.base] = id
    }
    const c = s[i]
    if (c === '\r' && st !== 'data' && st !== 'comment') cr = true
    if (st === 'raw') {
      if (c !== '<' || s[i + 1] !== '/' || pend === 'plaintext' || pend === 'script') continue
      if (s.slice(i + 2, i + 2 + pend.length).toLowerCase() !== pend) continue
      const e = s[i + 2 + pend.length]
      if (e === '\f' || (e === '/' && s[i + 3 + pend.length] !== '>')) {
        i += 1 + pend.length
        st = 'name'
        pend = ''
      }
    } else if (st === 'data') {
      if (c !== '<') continue
      // GitHub 의 tagfilter 는 이 태그들의 여는 `<` 를 글자로 바꾼다 — 블록 안에서도 그 뒤는 글이다
      if (TAGFILTER_AT.test(s.slice(i + 1, i + 14))) continue
      const d = s[i + 1]
      if (s.startsWith('!--', i + 1)) {
        if (s.startsWith('>', i + 4)) i += 4
        else if (s.startsWith('->', i + 4)) i += 5
        else {
          st = 'comment'
          i += 3
        }
      } else if (d === '!' || d === '?') {
        st = 'bogus'
        i += 1
      } else if (d === '/') {
        const e = s[i + 2]
        if (e === undefined) break
        if (/[A-Za-z]/.test(e)) {
          st = 'name'
          i += 2
        } else if (e === '>') i += 2
        else {
          st = 'bogus'
          i += 1
        }
      } else if (d !== undefined && /[A-Za-z]/.test(d)) {
        st = 'name'
        const m = RAW_START.exec(s.slice(i + 1, i + 11))
        if (m) pend = m[0].toLowerCase()
      }
    } else if (st === 'comment') {
      if (s.startsWith('-->', i)) {
        st = 'data'
        i += 2
      } else if (s.startsWith('--!>', i)) {
        st = 'data'
        i += 3
      }
    } else if (st === 'bogus') {
      if (c === '>') st = 'data'
    } else if (st === 'dq' || st === 'sq') {
      if (c === (st === 'dq' ? '"' : "'")) st = 'before'
    } else if (c === '>') st = pend ? 'raw' : 'data'   // 따옴표 밖 태그 안의 `>` 는 태그를 닫는다(값 앞이어도). 원시 글 원소는 raw 로
    else if (st === 'name') {
      if (isTagSpace(c) || c === '/') st = 'before'
    } else if (st === 'before') {
      if (!isTagSpace(c) && c !== '/') st = 'attr'
    } else if (st === 'attr') {
      if (isTagSpace(c)) st = 'after'
      else if (c === '/') st = 'before'
      else if (c === '=') st = 'eq'
    } else if (st === 'after') {
      if (c === '/') st = 'before'
      else if (c === '=') st = 'eq'
      else if (!isTagSpace(c)) st = 'attr'
    } else if (st === 'eq') {
      if (c === '"') st = 'dq'
      else if (c === "'") st = 'sq'
      else if (!isTagSpace(c)) st = 'unq'
    } else if (st === 'unq') {
      if (isTagSpace(c)) st = 'before'
    }
  }
  const out = pend ? `${st}|${pend}` : st
  if (memo) memo.out[id - 1] = out
  return { st: out, cr }
}
const inTag = (st) => st !== 'data' && st !== 'comment'
// svg · math 를 쓴 파일 — GitHub 은 `<svg>` · `<math>` 안에서 CDATA 를 `]]>` 까지 읽고 원시 글 이름을 보통 원소로 읽다가 `</svg>` ·
// foreignObject · mi 같은 자리에서 HTML 로 돌아간다. 이름공간을 따라가지 않는 위 읽기는 그 사이 어느 쪽으로 읽어도 틀릴 수 있어(HTML 로만
// 읽던 판도, foreign 으로 한 번 더 읽어 합치던 판도 `<div><svg><style/x></svg><![CDATA[ > <i a=" ]]></style/x>` ·
// `<div><svg><![CDATA[ > <b c=" ]]></svg><![CDATA[ > <i a=" ]]>` 같은 꼴을 통과시켰다 — #128 Claude 리뷰어 2차, GitHub 은 뒤를 삼킨다)
// 그 파일에서는 두 이름공간이 갈리는 꼴을 통째로 실패시킨다: 첫 `>` 가 `]]>` 보다 먼저 오는(또는 `]]>` 없이 `>` 가 있는) CDATA, 거르지 않은
// 원시 글 꼴. `>` 가 없는 CDATA 는 두 읽기의 끝이 같다. 펜스 · 들여 쓴 코드 줄은 보지 않는다(첫 낱 CR 부터는 본다) — 코드 스팬 안 글자는
// 본다(경보 쪽).
const SVG_TAG = /<(?:svg|math)(?=[\t\n\f\r />]|$)/im
// select · template 은 어디에 쓰든 실패시킨다(같은 live — 코드 스팬 안 글자도 본다, 경보 쪽). 닫혀 있어도 GitHub 이 두 태그를 지워(template 은
// 안 내용을 남기고 select 는 안 태그까지 버려 글만 남긴다) 태그로 보이는 쓸모가 없으므로 닫는 자리를 흉내 내지 않는다(2026-12-17 GitHub 렌더).
// - 닫히지 않은 select 는 `</select>` · `<select>` · `<input>` · `<keygen>` · 표 칸 끝 같은 자리까지 뒤 태그를 모두 버리고 글만 남겨 헤딩 · 링크 ·
//   목록 · 표가 납작해진다 — 그 헤딩을 가리키는 `#조각` 을 검사 23 이 통과시켰다(main 부터). 원소 이름(현행 · 폐기 · svg · math) 하나씩을
//   같은 꼴로 전수로 잰 가운데 뒤 구조를 버린 것은 select 뿐이었다. select 안에서는 원시 글 시작 태그(textarea · script 밖)도 무시되어
//   `<div><select><xmp/x><i c="</xmp/x></select></div>` 의 열린 따옴표를 위 읽기가 놓친다(#128 Claude 리뷰어 4차 BLOCKER-1).
// - template 안 첫 시작 태그가 col 이면(column group 모드) `</template>` 이나 겹쳐 연 `<template>` 까지 col 밖의 태그와 글을 모두 버린다 — `<div><template><col></div>` 뒤
//   헤딩이 글자째 사라지는데 main 은 통과시켰다(#129 Claude 리뷰어 1차 MAJOR-1). 그 안 원시 글 시작 태그도 무시되어
//   `<div><template><col><xmp/x><i c="</xmp/x>` 의 열린 따옴표를 놓친다(#128 Claude 리뷰어 5차 BLOCKER-1). col 로 좁히면 `<table><col>` 이 헛경보다.
// NUL · `\v` · 문자 참조로 쓴 이름은 select 를 열지 않았다. 문단 줄 끝의 `<select` 는 cmark 가 글자로 내보내 무해하지만 같이 운다(경보 쪽)
const HIDDEN_TAG = /<(?:select|template)(?=[\t\n\f\r />]|$)/im
// `text.search(/<!\[CDATA\[(?:(?!\]\]>)[^>])*>/)` 와 같은 답을 걸음으로 낸다 — 그 정규식은 `<![CDATA[` 마다 첫 `>` 까지 다시 훑어, `>`
// 없는 머리가 많은 글에서 제곱 시간이었다(하네스 154k). 머리 뒤 첫 `>` 가 `]]>` 의 끝이 아니면 걸린다. 첫 `>` 는 머리가 뒤로 갈수록
// 같거나 뒤라 한 번 잰 자리를 다음 머리에 쓴다
function svgCdataAt(text) {
  let r = -1
  for (let p = text.indexOf('<![CDATA['); p >= 0; p = text.indexOf('<![CDATA[', p + 1)) {
    if (r < p + 9) r = text.indexOf('>', p + 9)
    if (r < 0) return -1
    if (!(r - 2 >= p + 9 && text[r - 1] === ']' && text[r - 2] === ']')) return p
  }
  return -1
}
const SVG_RAW = /<(?:title|textarea|style|xmp|iframe|noembed|noframes|script|plaintext)(?:\f|\/(?!>))/i
function openComments(text) {
  const src = text.replace(/^\uFEFF/, '')
  const lines = src.split('\n').map((l) => l.replace(/\r$/, ''))
  const fm = src.match(FRONT_MATTER)
  const start = fm ? fm[0].split('\n').length : 0
  const { fence, para, literal, approx, hblock, paraId, listCtx } = scanBlocks(lines, start)
  const bad = []
  const crAt = lines.findIndex((l) => l.includes('\r'))
  const lost = (i) => crAt >= 0 && i >= crAt   // 첫 낱 CR 부터는 줄 판정을 믿지 않는다 — 위
  // svg · math 를 쓴 파일의 갈리는 꼴 — 위 SVG_TAG 의 설명. 처음 걸린 자리의 줄을 돌려준다. 첫 낱 CR 부터는 코드 줄도 본다 — 게이트가
  // 한 줄로 보는 `    code` 낱 CR `<div><svg><xmp/x><i c="</xmp/x>` 를 GitHub 은 코드 줄과 HTML 블록 줄로 나눠 뒤를 삼키는데, 코드 줄로 빼던
  // 동안 svg 를 못 보아 통과했다(main 이 잡던 것, #128 Claude 리뷰어 3차 BLOCKER-1 · MAJOR-1)
  // front matter 줄도 본다 — GitHub API 의 렌더는 그것을 구분선과 setext 헤딩으로 그려 그 안 `<svg>` 가 날 HTML 이 된다(Grok 3차 g2 [추론],
  // 파일 화면의 front matter 표가 어떻게 그리는지는 재지 않았다 — 경보 쪽으로 넣는다)
  const live = lines.map((l, i) => (i < start || lost(i) || !(fence[i] && !approx[i]) ? l : '')).join('\n')
  let mixed = 0
  if (SVG_TAG.test(live)) {
    const at = [svgCdataAt(live), live.search(SVG_RAW)].filter((k) => k >= 0)
    if (at.length) mixed = live.slice(0, Math.min(...at)).split('\n').length
  }
  const hidAt = live.search(HIDDEN_TAG)
  const hidden = hidAt >= 0 ? live.slice(0, hidAt).split('\n').length : 0
  // 인라인 처리 지시 · CDATA · tagfilter 태그 안 `<!--` — 위 예외. 블록이 아닌 줄을 문단마다(문단 밖 줄은 줄마다) 모은다. 첫 낱 CR 이 든 문단의 머리
  // (앞 빈 줄 다음)부터는 블록 판정을 믿지 않고 빈 줄 사이를 한 묶음으로 본다 — 줄마다 보던 동안 `a` 낱 CR `b` 뒤 `글 <? a >` ·
  // `b <!-- c ?> -->` 가 통과했다(2026-12-16 #126 Claude 리뷰어 2차 MAJOR-1, GitHub 은 삼킨다)
  let farFrom = crAt
  if (crAt >= 0) while (farFrom > start && !isBlank(lines[farFrom - 1])) farFrom--
  const groups = new Map()
  let seg = 0
  for (let i = start; i < lines.length; i++) {
    const far = crAt >= 0 && i >= farFrom
    if (far && isBlank(lines[i])) {
      seg++
      continue
    }
    if (!far && (fence[i] || hblock[i])) continue
    const key = far ? `c${seg}` : paraId[i] ? `p${paraId[i]}` : `l${i}`
    // 줄머리(와 낱 CR 뒤)의 `>` 를 뗀 글과 날 글을 둘 다 모아 어느 쪽이든 걸리면 운다(경보 쪽). 줄머리 `>` 는 대개 인용 표지라
    // 남기면 태그 끝 걸음(filteredTags)이 둘째 줄 표지를 태그 끝으로 읽어 `> 글 <xmp` · `> a="<!--"> 끝` 이 통과했고(Claude 리뷰어 4차 MAJOR-1,
    // 낱 CR 뒤는 5차 MAJOR-2), 들여 쓴 이음 · 게으른 이음 줄의 `>` 는 내용이라 떼기만 하면 CDATA 의 첫 `>` 를 잃어
    // `글 <![CDATA[ a` · `    > <!-- b ]]> 끝` 이 통과했다(5차 MAJOR-1) — 둘 다 2026-12-16 #126, GitHub 은 삼킨다
    const body = lines[i].replace(/(^|\r)(?:[ \t]*>)+/g, '$1')
    const g = groups.get(key)
    if (g) {
      g.text += '\n' + body
      g.raw += '\n' + lines[i]
    } else groups.set(key, { first: i, text: body, raw: lines[i] })
  }
  // 몸 안의 `<!--` 만 — 닫는 `?>` · `]]>` 뒤의 `<!--` 는 제 짝으로 닫히는 인라인 주석이거나 글자다. CDATA 의 첫 `>` 앞은 GitHub 이 지운다
  // 정규식 `/<\?(?:(?!\?>)[\s\S])*?<!--|<!\[CDATA\[(?:(?!\]\]>)[^>])*>(?:(?!\]\]>)[\s\S])*?<!--/.test(t)` 와 같은 답을 걸음으로 낸다 —
  // 그 정규식은 `<?` · `<![CDATA[` 마다 닫는 꼴이나 글 끝까지 다시 훑어, 닫히지 않은 머리가 많은 글에서 이차 시간이었다(하네스 154h).
  // 처리 지시는 몸(`<?` 뒤)에서 첫 `<!--` 가 첫 `?>` 보다 앞이면 걸린다. CDATA 는 머리 뒤 첫 `>` 가 `]]>` 의 끝이 아니어야 하고, 그 뒤에서
  // 첫 `<!--` 가 첫 `]]>` 보다 앞이면 걸린다. 같은 답인지는 옛 정규식과의 차등 대조로 쟀다(#131 본문)
  const bogusThenComment = (t) => {
    const occ = (pat) => {
      const a = []
      for (let k = t.indexOf(pat); k >= 0; k = t.indexOf(pat, k + 1)) a.push(k)
      return a
    }
    const next = (a, x) => {
      let lo = 0
      let hi = a.length
      while (lo < hi) {
        const mid = (lo + hi) >> 1
        if (a[mid] < x) lo = mid + 1
        else hi = mid
      }
      return lo < a.length ? a[lo] : Infinity
    }
    const comment = occ('<!--')
    if (!comment.length) return false
    const pi = occ('?>')
    for (const p of occ('<?')) if (next(comment, p + 2) < next(pi, p + 2)) return true
    const gt = occ('>')
    const cdataEnd = occ(']]>')
    for (const p of occ('<![CDATA[')) {
      const r = next(gt, p + 9)
      if (r === Infinity || (r - 2 >= p + 9 && t[r - 1] === ']' && t[r - 2] === ']')) continue
      if (next(comment, r + 1) < next(cdataEnd, r + 1)) return true
    }
    return false
  }
  // tagfilter 태그는 GitHub 이 여는 `<` 만 글자로 바꾼다 — 속성값의 `<!--` 가 태그 밖으로 드러나 주석을 연다. 따옴표 안 `>` 를 건너
  // 태그 끝까지 보고, 태그 안 `<!--` 는 닫혀 있어도 운다(경보 쪽). `<span a="<!--">` 는 삼키지 않는다 (2026-12-16 #126 Claude 리뷰어
  // 3차 MAJOR-1, GitHub 렌더)
  // 태그 이름이 나오는 자리마다 따로 읽는다 — 겹치지 않는 매치만 보면 앞 `<xmp x">` 의 따옴표가 뒤 `<script a=">" b="<!--">` 를
  // 먹고 `>` 에서 멈춰 그 태그를 건너뛴다 (Grok 4차 Q2, GitHub 은 삼킨다)
  const FILTERED_START = /<(?:title|textarea|style|xmp|iframe|noembed|noframes|script|plaintext)(?=[\s/>])/gi
  // 태그마다 { 여는 `<` 자리, 태그 끝 } — 끝은 정규식 `/<[A-Za-z]+(?:"[^"]*"|'[^']*'|[^"'>])*>?/y` 를 여는 자리에서 돌린 매치의 끝과 같은 답이다.
  // 그 정규식은 태그 이름이 나오는 자리마다 태그 끝까지 다시 훑어, 끝 `>` 없는 tagfilter 태그가 많은 글에서 제곱 시간이었다(하네스 154u).
  // 걸음은 따옴표 밖 `>` 를 넣고 끝나고, 따옴표는 같은 따옴표의 다음 자리까지 건너며, 짝 없는 따옴표 앞이나 글 끝에서 끝난다 — 끝은
  // 자리만으로 정해져 오른쪽부터 한 번에 채운다
  const filteredTags = (t) => {
    const at = [...t.matchAll(FILTERED_START)].map((m) => m.index)
    if (!at.length) return []
    const end = new Int32Array(t.length + 1)
    end[t.length] = t.length
    let dq = -1   // q 뒤 가장 가까운 `"`
    let sq = -1   // q 뒤 가장 가까운 `'`
    for (let q = t.length - 1; q >= 0; q--) {
      const c = t[q]
      if (c === '>') end[q] = q + 1
      else if (c === '"') {
        end[q] = dq < 0 ? q : end[dq + 1]
        dq = q
      } else if (c === "'") {
        end[q] = sq < 0 ? q : end[sq + 1]
        sq = q
      } else end[q] = end[q + 1]
    }
    return at.map((k) => ({ at: k, end: end[k + 1] }))
  }
  const filteredComment = (t) => {
    let c = -1   // 지금 태그 자리 뒤 첫 `<!--`(없으면 Infinity) — 태그 자리가 뒤로만 가니 한 번 찾은 자리를 다음 태그에 쓴다
    return filteredTags(t).some(({ at, end }) => {
      if (c < at) {
        c = t.indexOf('<!--', at)
        if (c < 0) c = Infinity
      }
      return c + 4 <= end
    })
  }
  const inline = []
  for (const g of groups.values()) {
    if ([g.text, g.raw].some((t) => bogusThenComment(t) || filteredComment(t))) inline.push(g.first + 1)
  }
  // 검사 28 의 드러난 몸 — 처리 지시 · CDATA · 주석은 통째로(여는 표지는 htmlRead 가 가짜 주석 · 주석으로 읽는다), tagfilter 태그는 여는 `<` 를 뺀
  // 글을 HTML 차례로 읽어 태그 안에서 끝나면 운다. `글 <? x > <b c="y ?>` · `<xmp a="<b c='">` 는 GitHub 에서 뒤를 삼킨다(2026-12-16 렌더)
  // 여는 표지가 나오는 자리마다 제 닫는 표지까지 따로 읽는다 — 겹치지 않는 매치만 보면 코드 스팬 안 앞 `<?` 가 진짜 처리 지시의 몸을
  // 같이 먹어 글 상태로 끝났다(`` `<? a >` <i j=" 글 <? x > <b c="y ?> 끝``, 2026-12-16 #127 Grok 1차 g2 Q1·Q2, GitHub 은 삼킨다).
  // 인라인 주석도 드러난 몸이다 — cmark 는 `-->` 까지를 주석 하나로 내보내는데 HTML 은 `--!>` 에서 닫아 그 뒤 `<b c="` 가 살아난다
  // (`글 <!-- a --!> <b c=" --> 끝`, #127 Claude 리뷰어 1차 MAJOR-2, GitHub 은 삼킨다)
  const EXPOSED_OPEN = /<\?|<!\[CDATA\[|<!--/g
  const EXPOSED_CLOSE = { '<?': '?>', '<![CDATA[': ']]>' }   // 주석의 끝은 아래 cmClose
  // 문단 · 헤딩 · 표 칸의 `<이름\f` — cmark 는 `<xmp\f>` 를 날 HTML 로 내보내고 tagfilter 는 거르지 않아 원시 글 원소가 열린다
  // (`글 <xmp\f> 끝` 은 뒤 문서를 글로 삼킨다, 2026-12-16 GitHub 렌더, main 부터 통과). 닫는 `</xmp\f>` 가 따라와도 운다 — 속성값 안의
  // 닫는 꼴을 가르지 않는 경보 쪽이다. `<xmp/x>` 는 cmark 가 글자로 내보내 무해하다
  const RAW_INLINE = /<(?:title|textarea|style|xmp|iframe|noembed|noframes|script|plaintext)\f/i
  const inlineTags = []
  for (const g of groups.values()) {
    for (const t of [g.text, g.raw]) {
      const ends = new Map()   // 몸의 끝 → 그 끝을 가진 여는 자리들
      // 닫는 표지 자리는 한 번만 모으고 여는 자리 차례로 짚는다 — 자리마다 indexOf 로 찾던 판은 한 문단의 `<?` 2만 개에 제곱이었다
      const closes = new Map(Object.values(EXPOSED_CLOSE).map((c) => [c, { at: [], j: 0 }]))
      for (const [c, x] of closes) for (let k = t.indexOf(c); k >= 0; k = t.indexOf(c, k + 1)) x.at.push(k)
      // 인라인 주석의 끝은 cmark 가 정한다 — `<!-->` · `<!--->` 는 그 자리에서 닫고, 그 밖에는 `<!--` 뒤에서 센 대시 줄기의 길이를 3 으로
      // 나눈 나머지가 2 인 `>` 에서 닫는다(`-->` 는 닫고 `--->` · `---->` 는 지나치고 `----->` 는 닫는다 — 로컬 cmark 로 `{-,>,x}` 위
      // 아홉 자 이하 전부를 재어 어긋남 없음, GitHub 렌더도 같다). 모르고 `-->` 마다 닫으면 HTML 이 `--->` 에서 닫은 뒤의 태그를 놓쳤다
      // (`글 <!--<!---> <b c=" --> 끝` · `글 <!-- a --!> <b c=" -----> 끝`, 2026-12-16 #127 Claude 리뷰어 2·3·4차)
      // cmClose[p * 3 + r] = p 에서 대시 줄기 나머지 r 로 읽기 시작했을 때 닫는 `>` 의 자리(없으면 -1) — 오른쪽부터 한 번에 채운다
      let cmClose = null
      if (t.includes('<!--')) {
        cmClose = new Int32Array((t.length + 1) * 3).fill(-1)
        for (let p = t.length - 1; p >= 0; p--) {
          for (let r = 0; r < 3; r++) {
            const c = t[p]
            cmClose[p * 3 + r] = c === '-' ? cmClose[(p + 1) * 3 + ((r + 1) % 3)] : c === '>' && r === 2 ? p : cmClose[(p + 1) * 3]
          }
        }
      }
      for (const m of t.matchAll(EXPOSED_OPEN)) {
        if (m[0] === '<!--') {
          // `<!-->` · `<!--->` 는 cmark 도 HTML 도 그 자리에서 닫는다 — 먼 `-->` 까지 읽으면 뒤 글자 태그로 헛경보였다(2차 MINOR-1)
          if (/^-?>/.test(t.slice(m.index + 4, m.index + 6))) continue
          const gt = cmClose[(m.index + 4) * 3]
          if (gt < 0) continue
          if (!ends.has(gt + 1)) ends.set(gt + 1, [])
          ends.get(gt + 1).push(m.index)
          continue
        }
        const close = EXPOSED_CLOSE[m[0]]
        const x = closes.get(close)
        while (x.j < x.at.length && x.at[x.j] < m.index + m[0].length) x.j++
        if (x.j === x.at.length) continue
        const k = x.at[x.j]
        if (!ends.has(k + close.length)) ends.set(k + close.length, [])
        ends.get(k + close.length).push(m.index)
      }
      let open = false
      for (const [end, starts] of ends) {
        const body = t.slice(0, end)
        const memo = htmlMemo(starts)
        for (const at of starts) if (inTag(htmlRead(body, 'data', at, memo).st)) open = true
      }
      // 드러난 몸 가운데 tagfilter 태그의 몸(여는 `<` 뒤부터 태그 끝까지)도 같은 끝끼리 메모를 나눠 읽는다 — 태그마다 몸을 잘라 따로 읽던 판은
      // 끝 `>` 없는 태그가 많은 글에서 제곱 시간이었다(하네스 154u)
      const tagEnds = new Map()   // 태그 끝 → 그 끝을 가진 몸의 첫 자리들
      for (const { at, end } of filteredTags(t)) {
        if (!tagEnds.has(end)) tagEnds.set(end, [])
        tagEnds.get(end).push(at + 1)
      }
      for (const [end, starts] of tagEnds) {
        const body = t.slice(0, end)
        const memo = htmlMemo(starts)
        for (const at of starts) if (inTag(htmlRead(body, 'data', at, memo).st)) open = true
      }
      if (open || RAW_INLINE.test(t)) {
        inlineTags.push(g.first + 1)
        break
      }
    }
  }
  // s 를 open(열려 있나)에서 시작해 읽고 끝 상태를 돌려준다. 열린 채 낱 CR 을 만나면 lone 이 참이다
  const scan = (s, open) => {
    let i = 0
    while (i < s.length) {
      if (!open) {
        const j = s.indexOf('<!--', i)
        if (j < 0) break
        if (s.startsWith('>', j + 4)) i = j + 5
        else if (s.startsWith('->', j + 4)) i = j + 6
        else {
          open = true
          i = j + 4
        }
        continue
      }
      const ends = [s.indexOf('-->', i), s.indexOf('--!>', i), s.indexOf('\r', i)].filter((k) => k >= 0)
      if (!ends.length) break
      const k = Math.min(...ends)
      if (s[k] === '\r') return { open, lone: true }
      open = false
      i = k + (s.startsWith('-->', k) ? 3 : 4)
    }
    return { open, lone: false }
  }
  let openAt = -1   // 열린 주석을 연 줄
  let openBlock = 0   // 그 주석이 든 블록
  const tags = []   // 검사 28
  let tagSt = ['data', 'data']   // 날 글 · 줄머리 표지를 뗀 글의 HTML 차례 상태
  let tagAt = -1   // 그 상태가 data 를 떠난 줄
  let tagBlock = 0
  for (let i = start; i < lines.length; i++) {
    const l = lines[i]
    const lone = lost(i)
    const code = fence[i] && !approx[i]   // 흉내로 이은 줄(approx)의 펜스 판정은 믿지 않는다 — 위
    // 흉내로 이은 줄(approx)의 HTML 블록 판정도 믿지 않는다 — 그 줄 안에서 닫혀야 한다. `> - ` · `>   <div> <!-- d` · `> > ` ·
    // `> 1. <!-->` 를 한 블록으로 보아 통과했는데 GitHub 은 그 사이 만든 태그를 삼킨다 (#126 3차 퍼지, GitHub 렌더)
    const blk = lone || fence[i] || approx[i] ? 0 : hblock[i]
    if (openAt >= 0 && blk !== openBlock) {
      bad.push(openAt + 1)
      openAt = -1
    }
    if (tagAt >= 0 && blk !== tagBlock) {
      if (tagSt.some(inTag)) tags.push(tagAt + 1)
      tagSt = ['data', 'data']
      tagAt = -1
    }
    if (!lone && (code || (para[i] && !literal[i] && !approx[i]))) continue
    // 검사 28 — 컨테이너 밖 맨 위의 헤딩 · 표 줄(인용 표지 없음 · 목록 맥락 아님 · HTML 블록 밖 · 흉내 아님 · 낱 CR 앞, 날 줄이 ATX 헤딩이거나
    // `|` 가 든 줄)은 보지 않는다. 그 안의 닫히지 않은 태그는 cmark 가 글자로 내보낸다(`## a<b` · `| x<y |`, 2026-12-16 렌더 — 검사 27 과
    // 달리 Grok 설계 판정 Q2 로 경보를 줄였다). 컨테이너 안은 블록 판정이 모르는 HTML 블록 줄일 수 있다 — 가드를 뺀 판은 두 겹 인용이 연
    // 블록 줄 `> > <div a='x | y` 를 표 줄로 보아 통과했다(#127 Claude 리뷰어 1차 MAJOR-1, GitHub 은 삼킨다)
    if (!lone && !approx[i] && !hblock[i] && !listCtx[i] && !/^[ \t]*>/.test(l) && (ATX_LINE.test(l) || l.includes('|'))) continue
    // 줄 끝은 `\n` 이다(`</` 뒤 줄 끝은 가짜 주석을 연다). 표지를 뗀 글은 줄머리의 `>` 만 뗀다 — 낱 CR 뒤는 cr 이 운다
    const reads = [l, l.replace(/^(?:[ \t]*>)+/, '')].map((t, v) => htmlRead(t + '\n', tagSt[v]))
    tagSt = reads.map((x) => x.st)
    const held = tagSt.some((s) => s !== 'data')
    const crossed = reads.some((x) => x.cr)
    if (crossed || (held && !blk)) {
      if (crossed || tagSt.some(inTag)) tags.push((tagAt >= 0 ? tagAt : i) + 1)
      tagSt = ['data', 'data']
      tagAt = -1
    } else if (held && tagAt < 0) {
      tagAt = i
      tagBlock = blk
    } else if (!held) tagAt = -1
    const r = scan(l, openAt >= 0)
    if (r.lone || (r.open && !blk)) {
      bad.push((openAt >= 0 ? openAt : i) + 1)
      openAt = -1
    } else if (r.open && openAt < 0) {
      openAt = i
      openBlock = blk
    } else if (!r.open) openAt = -1
  }
  if (openAt >= 0) bad.push(openAt + 1)
  if (tagAt >= 0 && tagSt.some(inTag)) tags.push(tagAt + 1)
  return { block: [...new Set(bad)].sort((a, b) => a - b), inline, tags: [...new Set(tags)].sort((a, b) => a - b), inlineTags, mixed, hidden }
}
for (const p of md) {
  const { block, inline, tags, inlineTags, mixed, hidden } = openComments(readFileSync(join(ROOT, p), 'utf8'))
  if (mixed) {
    fail(`${p}:${mixed} : 닫히지 않은 HTML 태그 — svg · math 를 쓴 파일에 \`>\` 를 품은 CDATA 나 tagfilter 가 거르지 않은 원시 글 원소 꼴(\`<xmp/x>\` · \`<xmp\\f>\`)이 있다. GitHub 은 \`</svg>\` · foreignObject · mi 에서 이름공간을 바꾸어 그 끝을 게이트가 정할 수 없다 — 섞지 않는다.`)
  }
  if (hidden) {
    fail(`${p}:${hidden} : select · template 태그 — GitHub 은 닫혀 있어도 두 태그를 지운다(template 은 안 내용을 남기고 select 는 안 태그까지 버려 글만 남긴다). 닫히지 않은 select 와 template 안 첫 시작 태그로 온 col 은 닫히는 자리까지 뒤 헤딩 · 링크 · 목록 · 표를 버려(template 은 글까지) 그 헤딩을 가리키는 \`#조각\` 이 끊긴다. 코드 스팬 안 글자도 운다(경보 쪽). 쓰지 않는다.`)
  }
  for (const n of tags) {
    fail(`${p}:${n} : 닫히지 않은 HTML 태그 — HTML 블록이 태그나 속성값 따옴표 안에서 끝나 GitHub 은 뒤 본문을 다음 \`>\`(따옴표면 다음 같은 따옴표)까지 태그로 먹는다. tagfilter 가 거르지 않은 원시 글 원소(\`<xmp/x>\` · \`<xmp\\f>\` 꼴)도 뒤를 글로 삼킨다. 태그는 그 블록 안에서 닫는다.`)
  }
  for (const n of inlineTags) {
    fail(`${p}:${n} : 닫히지 않은 HTML 태그 — 인라인 처리 지시 \`<?\` 안 · CDATA · tagfilter 태그(\`<xmp>\` 등) 속성 안에서 연 태그와 tagfilter 가 거르지 않는 \`<xmp\\f>\` 꼴 원시 글 원소를 GitHub 은 그대로 읽어 뒤 본문을 삼킨다(코드 스팬 안 글자여도 운다). 다른 문단에 쓴다.`)
  }
  for (const n of block) {
    fail(`${p}:${n} : 닫히지 않은 HTML 주석 — GitHub 은 그 HTML 블록이 끝난 뒤의 본문을 다음 \`-->\` 까지 주석으로 삼킨다. 주석은 그 블록 안에서 닫는다.`)
  }
  for (const n of inline) {
    fail(`${p}:${n} : 닫히지 않은 HTML 주석 — 인라인 처리 지시 \`<?\` 안 · CDATA 의 첫 \`>\` 뒤 · tagfilter 태그(\`<xmp>\` 등) 속성 안의 \`<!--\` 를 GitHub 은 주석으로 열어 뒤 본문을 다음 \`-->\` 까지 삼킨다(코드 스팬 안 글자여도 운다). 다른 문단에 쓴다.`)
  }
}

// 검사 14 가 쓸 값. Q 게이트가 이미 아는 것에서 유도한다 — 사실을 두 번 적지 않는다.
let verifiableThrough = null
let stageReason = ''

// 9. Q 게이트 — 단계를 막는 질문이 열려 있는데 그 단계의 표면이 코드에 있는가.
//    plan.md §7 이 "n단계 전에 Qx·Qy" 를 소유한다. 여기서는 그 문장을 읽어 강제만 한다.
//    문장을 고치면 검사가 따라온다 — 사실을 두 곳에 적지 않기 위해서다.
//
//    이 검사가 없으면 "먼저 결정한다" 는 강제되지 않는 산문이다.
const planPath = 'docs/plan.md'
if (existsSync(join(ROOT, planPath)) && existsSync(join(ROOT, oqPath))) {
  const plan = readFileSync(join(ROOT, planPath), 'utf8')
  const oq = readFileSync(join(ROOT, oqPath), 'utf8')

  // "4단계 전에 Q16·Q18·Q21" 에서 단계와 Q 목록을 뽑는다.
  const gates = new Map()
  // 쉼표·줄바꿈·한글 중 먼저 오는 것에서 끊는다.
  // 쉼표를 넣지 않으면 "…Q21**, 5" 처럼 **다음 단계의 숫자를 먹어** 그 단계가
  // 통째로 파싱되지 않는다. 실제로 그 상태로 4·6·8단계만 지키고 있었다 (고장 주입으로 발견).
  for (const m of plan.matchAll(/(\d+)단계 전에([^,\n가-힣]*)/g)) {
    const qs = [...m[2].matchAll(/Q(\d+)/g)].map((q) => Number(q[1]))
    if (qs.length) gates.set(Number(m[1]), qs)
  }

  // 파싱 실패를 조용히 넘기지 않는다. 문장은 있는데 못 읽으면 게이트가 비어도 통과한다.
  const declared = (plan.match(/\d+단계 전에/g) || []).length
  if (declared !== gates.size) {
    fail(
      `${planPath} §7 : "n단계 전에 Qx" ${declared}건 중 ${gates.size}건만 읽었다. ` +
        'Q 게이트가 조용히 비어 있게 된다.'
    )
  }
  // 문장을 통째로 바꾸거나 지우면 위 검사는 0 === 0 으로 통과한다. 그것도 막는다.
  if (gates.size === 0) {
    fail(`${planPath} §7 : "n단계 전에 Qx" 문장을 하나도 찾지 못했다. Q 게이트가 비어 있다.`)
  }

  // 해결된 Q. "**Q11. ..." 로 시작하는 덩어리 안에 "해결 →" 가 있으면 닫힌 것이다.
  const resolved = new Set()
  const blocks = oq.split(/(?=\*\*Q\d+\.)/)
  for (const block of blocks) {
    const head = /^\*\*Q(\d+)\./.exec(block)
    if (head && block.includes('해결 →')) resolved.add(Number(head[1]))
  }

  // 단계별 표면. 정본은 plan.md §5 와 docs/service-and-mcp.md 다.
  // 긴 접두사부터 본다 — /v1/events/{id}(7단계 get_event)가 /v1/events(4단계)보다 먼저다.
  // GET /v1/docs 는 만들지 않기로 정했다 (D64). SURFACE 에 넣을 것이 없다.
  const SURFACE = [
    ['/v1/search/docs', 6],
    ['/v1/search/events', 6],
    ['/v1/stats/events', 4],
    ['/v1/docs/proposals', 7],
    ['/v1/events/', 7],
    ['/v1/events', 4],
    ['/v1/ingest', 5],
    ['/v1/status', 4],
    ['/v1/files', 7],
  ]
  const CLI_STEP = { ingest: 5, mcp: 8 }
  // 9단계는 라우트도 CLI 도 아니다 — 표면은 `kb_query_logs` 에 **쓰는** SQL 이다 (D48–D52).
  // 읽는 쪽(`kb_status` 의 count)은 4단계라 INSERT 만 본다. 이것이 없는 동안
  // **9단계 게이트는 강제할 표면이 없어 조용히 비어 있었다.**
  const LEDGER_WRITE = /INSERT\s+INTO\s+kb_query_logs/i
  const TRACKED_STEPS = [
    ...new Set([...SURFACE.map((s) => s[1]), ...Object.values(CLI_STEP), 8, 9]),
  ]

  const stepOf = (path) => {
    for (const [prefix, step] of SURFACE) if (path.startsWith(prefix)) return step
    return null
  }

  // 우리가 표면을 추적하는 단계에 게이트 문장이 없으면, 그 단계는 무방비인데 조용히 통과한다.
  // Q 가 다 풀려도 §7 의 절을 지우지 않는다 — open-questions 가 항목을 지우지 않는 것과 같은 이유다.
  for (const step of TRACKED_STEPS.toSorted((a, b) => a - b)) {
    if (!gates.has(step)) {
      fail(
        `${planPath} §7 : ${step}단계 게이트 문장이 없다. ` +
          'Q 가 해결됐더라도 절을 지우지 말고 남긴다 (해결 표시는 open-questions.md 가 한다).'
      )
    }
  }

  // "1–N단계를 이제 검증할 수 있다" 의 N 은 여기서 나온다.
  // **막힌 가장 이른 단계 바로 앞**이 N 이다 — 7단계가 막혀 있으면 8단계 Q 가 다 풀려도 1–6 이다.
  // "Q 가 다 풀린 단계의 **개수**" 가 아니다: 1–N 은 1부터 이어지는 구간이지 세는 값이 아니고,
  // 뒤 단계만 열리는 것은 §7 이 금지하는 건너뛰기다.
  const blockedSteps = [...gates.keys()]
    .filter((step) => gates.get(step).some((q) => !resolved.has(q)))
    .toSorted((a, b) => a - b)

  // 막힌 단계가 없을 때는 §7 목록의 **마지막 단계**가 N 이다.
  // 여기서 유도를 멈추면(예전 코드) 마지막 Q 가 닫히는 순간 검사의 절반이 조용히 은퇴하고
  // "셋이 사이좋게 틀림" 이 다시 통과한다 — 그것이 이 검사의 존재 이유였다.
  // gates 의 최대값(8)을 쓰면 안 된다. Q 가 걸린 적 없는 9·10단계가 영원히 빠진다.
  // 제목은 **줄머리에 고정**한다. indexOf 로 찾으면 산문 속의 "## 7." 이나
  // "### 7." 에도 걸려, 실패하지 않은 채 엉뚱한 구간을 잘라 온다.
  // 줄 머리는 `\n` · `\r` 뒤만이다 — `/m` 의 `^` 는 U+2028 · U+2029 뒤에도 맞는데 GitHub 은 그것을 줄 끝으로 보지 않는다(P11, 하네스 154zk)
  const h7 = plan.search(/(?<![^\n\r])## 7\./)
  const h8 = plan.search(/(?<![^\n\r])## 8\./)
  // 펜스·코드 스팬은 뺀다 (검사 8·10·11·14 와 같은 규칙). 예시로 적은 "11. …" 한 줄이
  // 조용히 N 을 올리면, 아직 열지 않은 단계를 게이트가 요구하게 된다.
  const section7 = h7 >= 0 && h8 > h7 ? stripCode(plan.slice(h7, h8)).prose : ''
  const stepNos = [...section7.matchAll(/(?<![^\n\r])(\d+)\. /g)].map((m) => Number(m[1]))
  const lastStep = stepNos.length ? Math.max(...stepNos) : 0
  // **1,2,…,last 와 정확히 같아야 한다.** 최대값과 개수만 보면 마지막 항목이
  // 하나 내려간 경우(10 → 9 가 둘)가 빠져나가고 N 이 조용히 하나 작아진다.
  const expectedSteps = Array.from({ length: lastStep }, (_, i) => i + 1).join(',')
  if (!lastStep || stepNos.join(',') !== expectedSteps) {
    fail(
      `${planPath} §7 : 번호 목록을 읽지 못했다 (${stepNos.join(',') || '없음'}). ` +
        '검사 14 가 쓸 마지막 단계를 정할 수 없다.'
    )
  } else if (blockedSteps.length) {
    verifiableThrough = blockedSteps[0] - 1
    stageReason = `${blockedSteps[0]}단계를 막는 Q 가 아직 열려 있다`
  } else {
    verifiableThrough = lastStep
    stageReason = '§7 을 막는 Q 가 하나도 남지 않았다'
  }

  const py = all.filter((p) => p.startsWith('src/') && p.endsWith('.py'))
  const found = [] // { step, what, file }
  for (const p of py) {
    // 주석 줄은 지운다. 설명에 적은 경로까지 잡으면 "4단계에서 붙인다" 라는
    // 주석을 쓸 수 없다. 문자열 안의 # 는 건드리지 않으려고 줄 전체 주석만 본다.
    const s = readFileSync(join(ROOT, p), 'utf8')
      .split('\n')
      .filter((line) => !/^\s*#/.test(line))
      .join('\n')

    // 라우터에 붙은 prefix 를 모은다. FastAPI 의 기본 형태가
    //   router = APIRouter(prefix="/v1");  @router.get("/status")
    // 라서, 데코레이터의 경로만 보면 4단계 라우트가 그대로 통과한다.
    // 파일 안의 모든 prefix 를 상대 경로에 붙여 본다 — 어느 라우터인지 정확히 몰라도
    // 막는 쪽으로 틀리는 것이 낫다.
    const prefixes = ['']
    for (const m of s.matchAll(/prefix\s*=\s*["']([^"']*)["']/g)) prefixes.push(m[1])
    for (const m of s.matchAll(/\.mount\(\s*["']([^"']*)["']/g)) prefixes.push(m[1])

    const flag = (rawPath, what) => {
      for (const prefix of prefixes) {
        const step = stepOf(prefix + rawPath)
        if (step) {
          found.push({ step, what: `${what} ${prefix}${rawPath}`, file: p })
          return
        }
      }
    }

    // 데코레이터: @app.get("/x") / @router.post(path="/x")
    for (const m of s.matchAll(
      /@\w+\.(?:get|post|put|patch|delete)\(\s*(?:path\s*=\s*)?["']([^"']+)["']/g
    )) {
      flag(m[1], '라우트')
    }
    // 명시 등록: app.add_api_route("/x", ...)
    for (const m of s.matchAll(/add_api_route\(\s*["']([^"']+)["']/g)) flag(m[1], '라우트')
    // 마운트·include_router 의 첫 인자가 경로인 경우
    for (const m of s.matchAll(/\.(?:mount|include_router)\(\s*["']([^"']+)["']/g)) {
      flag(m[1], '마운트')
    }
    for (const m of s.matchAll(/add_parser\(\s*["']([^"']+)["']/g)) {
      const step = CLI_STEP[m[1]]
      if (step) found.push({ step, what: `CLI ${m[1]}`, file: p })
    }
    if (importsMcp(s)) {
      found.push({ step: 8, what: 'MCP SDK import', file: p })
    }
    if (LEDGER_WRITE.test(s)) {
      found.push({ step: 9, what: 'kb_query_logs 기록', file: p })
    }
  }

  for (const hit of found) {
    const open = (gates.get(hit.step) || []).filter((q) => !resolved.has(q))
    if (open.length) {
      const names = open.map((q) => 'Q' + q).join('·')
      fail(
        `${hit.file} : ${hit.what} 는 ${hit.step}단계인데 ${names} 가 아직 열려 있다 ` +
          `(${planPath} §7). 먼저 결정하고 ADR 에 기록한다.`
      )
    }
  }
}

// 10. 산문에 박힌 테스트 수치.
//     2026-08-31 감사: 잘못된 주장 9건이 **전부 숫자**였고 행위 주장은 하나도 틀리지 않았다.
//     숫자는 검사가 늘 때마다 낡는데 아무도 다시 세지 않는다 — 이번 세션에서만 세 번 고쳤다.
//     이력으로 인용하려면 백틱 안에 넣는다. 코드 스팬·펜스는 검사 8과 같은 이유로 제외한다.
const NUMBER_CLAIMS = [
  [/\d+\s*(tests?\s*)?passed/, 'N passed'],
  [/\d+\s*(tests?\s*)?skipped/, 'N skipped'],
  [/skip\s*0\b/, 'skip 0'],
  // 단위를 **필수**로 둔다. 선택으로 두면 "단계 2 통과", "2026-08-31 통과", "Q26 통과" 까지 잡는다.
  // 대신 단위 없는 "114 통과" 는 빠져나간다 — 이건 부분 문자열 목록이지 증명이 아니다 (AGENTS).
  [/\d+\s*(개|건|종|tests?)\s*통과/, 'N종 통과'],
  [/주입\s*\d+\s*종/, '주입 N종'],
]
for (const p of md) {
  const { prose } = stripCode(readFileSync(join(ROOT, p), 'utf8'))
  for (const [pattern, label] of NUMBER_CLAIMS) {
    const hit = pattern.exec(prose)
    if (hit) {
      fail(
        `${p} : 산문에 테스트 수치 "${hit[0].trim()}" (${label}) — 검사가 늘면 낡는다. ` +
          '규칙만 적거나, 이력이면 백틱 안에 넣는다.'
      )
    }
  }
}

// 11. 폐기된 문구.
//     감사에서 3위 부류였던 "수리 미전파" — 정본을 고치고 사본에 옛 문장을 남기는 것이다.
//     검사 6(구 파일명)과 같은 방식이다. 문구를 바꿔 고쳤으면 옛 문구를 여기 등록한다.
const RETIRED = [
  // 검사 19 는 모든 `## Dnn` 절을 보고 D62 의 면제만 뺀다 — `D30 이후만 본다` 는 옛 동작이다 (감사 F032)
  ['이후의 절만 보고', '검사 19 는 모든 ## Dnn 절을 보고 D62 의 면제만 뺀다'],
  ['—  이후의 절이 ', '검사 19 는 모든 ## Dnn 절을 보고 D62 의 면제만 뺀다'],
  ['D16–D29 가 그 안에 있고', 'D62 의 면제는 D26–D29 넷이다'],
  // 2026-12-10 교차검증 — #96 뒤로 게이트는 인용 안의 펜스·들여 쓴 코드를 한 겹까지 코드로 본다
  ['인용 안의 펜스는 보지 않는다', '게이트는 인용 안의 펜스와 들여 쓴 코드를 한 겹까지 코드로 본다'],
  // `열린 Q 는 없다` 같은 현재형은 여기 두지 않는다 — Q 가 열리고 닫힐 때마다 등록하고 빼기를 되풀이했다(2026-12-10 하루에 등록 · 뺌 · 다시 등록).
  // 검사 26 이 그 문장을 open-questions.md 의 열린 집합과 맞춰 본다.
  // 같은 날 리뷰 — `Authorization` 은 정확히 하나다(D16). 둘 이상도 401 인데 세 표가 빠뜨렸다
  ['헤더가 없거나 다를 때', '`UNAUTHORIZED` 는 헤더가 없거나 다르거나 둘 이상일 때다 (D16)'],
  ['헤더가 없거나 다르다 |', '`UNAUTHORIZED` 는 헤더가 없거나 다르거나 둘 이상일 때다 (D16)'],
  ['header is missing or wrong |', '`UNAUTHORIZED` covers a header sent more than once too (D16)'],
  // 같은 날 리뷰 — 줄 끝은 저장소가 아니라 `core.autocrlf=true` 인 작업 트리의 성질이다 (D30·D41)
  ['인덱스가 LF 이고 작업 트리가 CRLF 다', 'CRLF 는 `core.autocrlf=true` 인 Windows 작업 트리의 성질이다'],
  ['키가 있으면 벡터 팔만 남은', 'D65 의 조건은 키가 아니라 문서 벡터다'],
  ['키가 있으면 D33이 지정한', 'D65 의 조건은 키가 아니라 문서 벡터다'],
  ['키가 있으면 search_docs 는 필터가 집합을', 'D65 의 조건은 키가 아니라 문서 벡터다'],
  ['키가 있으면 search_docs 는 필터 없이 0건을', 'D65 의 조건은 키가 아니라 문서 벡터다'],
  ['키가 있으면 이 수의 뜻이 좁아진다', 'D65 의 조건은 키가 아니라 문서 벡터다'],
  ['키가 들어온 뒤에는 조건이 붙는다', 'D65 의 조건은 키가 아니라 문서 벡터다'],
  // 2026-12-16 — #124 리뷰가 README 의 `score` 문장 두 자리에서 찾았다. 이 목록에 없어 게이트가 못 잡았다.
  ['비교되고, 키가 있으면 달라집니다', 'score 가 달라지는 조건은 키가 아니라 문서 벡터다 (D65)'],
  ['and a key changes it', 'score 가 달라지는 조건은 키가 아니라 문서 벡터다 (D65)'],
  ['키가 있으면 값이 바뀝니다', 'score 가 달라지는 조건은 키가 아니라 문서 벡터다 (D65)'],
  ['answers one request at a time', '라우트를 def 로 바꿔 직렬성이 사라졌다'],
  ['한 번에 한 요청만 답한다', '라우트를 def 로 바꿔 직렬성이 사라졌다'],
  ['that instance stops answering until the run ends', 'ingest 는 이제 스레드풀에서 돌아 인스턴스를 막지 않는다'],
  ['그 인스턴스가 run 이 끝날 때까지 답하지 않는다', 'ingest 는 이제 스레드풀에서 돌아 인스턴스를 막지 않는다'],
  ['v1 확정 결정 D1–D65', 'ADR 제목에서 범위를 뺐다 — D 가 늘 때마다 낡는 구조다'],
  ['같은 구조다', 'D6 유추 (ingest 는 별도 프로세스다)'],
  ['업무 라우트는 아직 없다', '4단계에서 라우트가 생겼다'],
  ['업무 라우트가 없으므로', '4단계에서 라우트가 생겼다'],
  // "--wait" 까지 포함해야 한다. "고친 후 다시 돌린다" 같은 정상 문장을 잡으면 안 된다.
  ['--wait 후 다시 돌린다', '거짓 skip 사유 (그 명령은 5432 를 게시하지 않는다)'],
  ['이 오버라이드가 필요 없어진다', 'sillok ingest 가 아직 없다'],
  ['-p no:warnings', '증거 명령은 pytest -q 로 통일했다'],
  // 코드 스팬은 stripCode 가 지우므로 백틱 없는 조각을 고른다.
  ['front matter 존재와', 'D29 가 루트 README* 를 반대로 뒤집었다 (있으면 실패)'],
  ['변경 파일 목록 또는 repo 경로', 'D30 이 요청 본문을 CLI 인자와 같게 좁혔다'],
  ['해시 비교 후 변경분만 임베딩', 'D31 이 백필을 마지막 패스로 정했다'],
  ['예약. v1은 발신하지 않는다', 'D32 가 CONFLICT 의 첫 발신자를 만들었다'],
  ['권장 청크: 헤딩 우선', 'D30 이 청크 경계를 계약으로 정했다'],
  ['가능하면 RRF로 합친다', 'D33 이 병합을 계약으로 정했다'],
  ['병합 방식 미정', 'D33 이 Q8 을 닫았다'],
  ['남은 집합에 벡터/키워드', 'D34: v1 이벤트는 키워드만이다'],
  ['나중에 만들어도 된다', 'HNSW 를 만들지 않는 결정은 D33 이 소유한다'],
  // 순차 머지가 남긴 현재형 거짓말. 게이트가 초록인 채로 방문자 README 가 거짓을 말했다.
  ['is stage 6 and is not built yet', '6단계는 구현됐다'],
  ['검색 자체는 6단계이고 아직 없습니다', '6단계는 구현됐다'],
  ['1–5단계를 이제 검증할 수 있다', '1–6단계다'],
  ['지금은 그 명령이 없다', 'sillok ingest 는 5단계에서 생겼다'],
  ['Q9는 그대로 열려 있다', 'D34 가 닫았다'],
  ['v1의 유일한 발신자', 'D38 의 base_hash 불일치가 CONFLICT 의 둘째 발신자다'],
  // 7단계가 구현되면서 낡은 문장들. 같은 부류가 6단계에서 이미 한 번 났다 —
  // 게이트는 초록인데 방문자 문서가 현재형으로 거짓을 말한다.
  ['업무 라우트는 여섯이다', '7단계에서 셋이 늘어 아홉이다'],
  ['1–6단계까지 구현돼 있고', '7단계가 구현됐다'],
  ['아직이다 — 그 경로는 정직하게 404다', 'get_file·save_doc 은 7단계에서 생겼다'],
  ['those routes honestly return 404', 'get_file·save_doc 은 7단계에서 생겼다'],
  ['그 형태로 도는지는 실행해 보지 않았다', 'compose exec api sillok ingest 는 2026-09-02 에 확인했다'],
  // 8단계가 붙으면서 낡은 문장들.
  ['1–7단계까지 구현돼 있고', '8단계가 구현됐다'],
  ['MCP 경로는 정직하게 404다', 'POST /mcp 가 생겼다'],
  ['아직이다 — 도구 표면 자체가 없다', 'MCP 도구 여덟이 생겼다'],
  ['Not yet — the tool surface does not exist', 'MCP 도구 여덟이 생겼다'],
  ['MCP는 아직 없고', '8단계가 구현됐다'],
  // 9단계가 붙으면서 낡은 문장들.
  ['1–8단계까지 구현돼 있고', '9단계가 구현됐다'],
  ['9단계 전까지 0', 'kb_query_logs 에 이제 행이 쌓인다'],
  ['5·9단계 전이라', '9단계는 구현됐다'],
  // 10단계가 붙으면서 낡은 문장들.
  ['1–9단계까지 구현돼 있고', '10단계가 구현됐다'],
  ['이 블록은 **v1 목표**이지 현재 상태가 아니다', '2026-09-03 에 여섯 줄을 다 돌렸다'],
  // D48–D52 가 9단계 계약을 세우면서 낡은 문장들. 이번에도 정본을 고치고 사본이 남을 뻔했다
  // (Grok 적대 리뷰가 잡았다) — 고친 그 커밋에서 등록한다.
  // 문장 시작만 잡으면 `남은 단계 게이트는 없다` 같은 참인 문장도 문다 (Grok 재검토).
  // 취소선으로 남긴 `마지막 단계 게이트…` 는 등록할 수 없다 — 파일에 그대로 있어 자기가 자기를 문다.
  ['남은 단계 게이트는 **8단계의 Q17** 하나다', 'D52 가 9단계 게이트를 세웠다가 닫았다'],
  ['그 7단계를 검증하다 열렸고 아직 답이 없다', 'Q31 은 D47 이 닫았다'],
  ['ADR에 D42 이후로 기록한다', '다음 번호는 D54 이다'],
  ['D47 이후로 기록해야 할', '다음 번호는 D54 이다'],
  ['D33 이후로 기록하고', '다음 번호는 D54 이다'],
  ['D53 이후로', '다음 번호는 D54 이다'],
  ['구현이 다 됐다는 뜻이 아니다', '2026-09-03 에 열 단계가 다 구현됐다'],
  // (e) 드리프트 정리에서 바꾼 문장들. 전부 정본이 먼저 바뀌고 사본이 남아 있던 자리다.
  ['exposes the JSON API only', 'MCP 도구 여덟도 출구다'],
  ['JSON API만 있습니다', 'MCP 도구 여덟도 출구다'],
  // 접두사로 등록하면 참인 반대 문장(`… PATH 에 넣는다`)까지 문다 — 이 파일이 위에서
  // 경고하는 그 함정이다 (Grok 재검토). `넣지 않는다` 까지 포함한다.
  ['가상환경 경로를 PATH 에 넣지 않는다', '2026-09-02 에 고쳤고 지금은 그대로 돈다'],
  ['project -> 경로 매핑은 아직 미정이다', 'D37 이 Q20 을 닫았다 — 매핑은 만들지 않는다'],
  ['기준일 2026-08-30', 'SKILL 은 그 뒤로 두 번 더 고쳤다'],
  // 이 둘은 등록할 수 없다 — 취소선으로 ADR 에 그대로 남겨 두었고, RETIRED 는 코드 스팬만
  // 비켜 가므로 자기가 자기를 문다. D42–D46 의 `마지막 단계 게이트` 와 같은 자리다.
  // 날짜 자체는 참이다. 거짓인 것은 목록이 거기서 끝난다는 것이다 (Grok 재검토).
  ['D35–D41은 2026-09-02 확정. 임의로 뒤집지 않는다', 'D42–D46 도 같은 날이고 D47–D52 가 뒤에 있다'],
  // D58–D64 가 열린 Q 일곱을 닫으면서 낡은 문장들.
  ['v1은 삭제보다', 'D59: v1 은 수정도 삭제도 하지 않는다'],
  ['프로젝트별 문서 목록과 통계를', 'D58: 목록 API 는 v1 에 없다'],
  ['그래서 이 항목은 열려 있다', 'D61 이 Q23 을 닫았다'],
  ['잠금 파일을 조용히 되돌리므로', 'uv run 은 돌기 전에 잠금과 환경을 맞춘다 — 이유가 달랐다'],
  // `MCP에 노출하지 않는 HTTP: …` 의 옛 목록은 등록할 수 없다 — 구별되는 부분이
  // 전부 코드 스팬 안이라 stripCode 가 지운다. conventions.md 가 적어 둔 그 한계다.
  // Q33 이 열리면서 낡은 문장들 (2026-09-04). `열린 Q 가 없다` 는 이제 거짓이다.
  // 날짜가 붙은 `2026-09-03 기준 열린 항목은 하나도 없다` 류는 참이라 등록하지 않는다 (그 ADR 사본은 2026-12-11 감사 로드맵 9단계 ⑤ 가 걷었다, 감사 F040) —
  // 그래서 여기 넷은 전부 날짜 없는 현재형만 고른다.
  // Q33 이 D65 로 닫히면서 이 넷은 **다시 참이 됐다** (2026-09-05). 등록을 뺀다 —
  // RETIRED 는 `지금 거짓인 문구` 의 목록이고, 참인 문장을 물면 그것이 거짓 양성이다.
  // 2026-09-05: 감사가 찾은 현재형 거짓말들. 전부 고친 그 커밋에서 등록한다.
  // ADR 의 `…이 닫지 않는 것` 목록은 문장을 지우지 않고 주석을 붙이므로 등록할 것이 없다 —
  // 등록하면 일부러 남긴 그 문장을 자기가 문다. 아래는 전부 **고쳐 쓴** 문장이다.
  ['D54 이후로', '다음 번호는 D65 이다'],
  ['그 블록은 목표이고', '§9 의 여섯 줄은 2026-09-03 에 다 돌렸다'],
  ['증거 3종', '개수를 적지 않는다 — 셋이던 것이 여섯이 됐다'],
  ['5단계 전까지', '5단계는 구현됐다 — 성공한 run 이 없는 project 가 null 이다'],
  ['D47–D53은 2026-09-03 확정', 'D47–D64 가 같은 날이다'],
  ['MCP stdio 클라이언트', 'stdio 도 서버다 (D6·D45)'],
  // D64 가 지운 `GET /v1/docs` 스케치와 그 Q30 주장. 코드 쪽은 검사가 이미 막지만
  // **문서만 되살아나면 게이트가 초록이었다** (2026-09-05 주입으로 확인).
  ['인덱스 메타 + 원문이 있으면 excerpt', 'D64: GET /v1/docs 를 만들지 않는다'],
  ['그 표면을 건드리기 전에 답한다', 'D64 가 Q30 을 닫았다 — 답은 만들지 않는다 이다'],
  // 2026-09-06 문서 감사가 고친 넷은 **하나도 등록하지 않는다** (Grok 적대 리뷰가 두 번 잡았다).
  // 옮기기만 한 문장(plan.md §9 의 실측)은 참인 채로 자리를 옮긴 것이라 애초에 대상이 아니고,
  // 나머지 넷은 전부 **문맥에 따라 참이 된다** — RETIRED 는 `지금 거짓인 문구` 의 목록이다:
  //   `Open design questions are tracked` · `미해결 설계 질문은` — Q34 가 열리는 날 참이고,
  //     뒤의 것은 접두사라 `미해결 설계 질문은 없다` 라는 참인 문장까지 문다
  //   `기록은 [plan.md](../docs/plan.md) §9` — §9 가 여전히 소유하는 것(v1 완료 조건)에
  //     쓰면 참이다. **말줄임표로 줄여 적지 않는다** — 대조군이 무는 것은 이 글자 그대로다
  //   `이벤트 셋이 0 이 됐고 종료 코드는 전부` — `…전부 0 이 아니었다` 로 닫으면 참이다.
  //     완결된 명제가 아니라 접두사라, 정정 문장이 그대로 걸린다
  // Q33 이 닫히자 넷을 뺐던 그 자리와 같다. **이 부류는 게이트가 아니라 읽는 감사가 잡는다.**
  // 넷이 다시 등록되면 아래 대조군(주입 25g)이 붉어진다.
  // D72 가 D27 의 MIT 를 Apache-2.0 으로 개정하면서 낡은 README 두 벌의 선언 (2026-11-22).
  // ADR 의 D27 이력은 `**MIT**` 와 취소선으로 남아 있어 이 두 바늘에 걸리지 않는다.
  ['[MIT](LICENSE)', 'D72: 라이선스는 Apache-2.0 이다'],
  ['License-MIT', 'D72: 라이선스는 Apache-2.0 이다'],
  // 2026-12-08 문서 불일치 일괄 (감사 로드맵 7단계). 전부 고친 그 커밋에서 등록한다.
  // ADR 이 이력으로 남긴 옛 문장(D19 의 `프로세스 동일성`, D22 의 `pytest가 운영 이미지로`)은 등록하지 않는다 —
  // 자기가 자기를 문다. 펜스 안의 사본(AGENTS 의 DECIDED 블록)은 검사가 보지 않는다.
  // 거짓인 부분이 코드 스팬 안에 있던 것(F060 의 `migrations/`, F030 의 이벤트 번호)은 스팬을 빼고 남는 조각이
  // 참인 문장(스팬 안만 `data-model.md` 로 바꾼 같은 문장)이 남기는 조각과 같다 — 등록하면 참을 문다.
  ['MCP와 사람용 UI는 이 HTTP API만 호출한다', 'D45·D46: MCP 도구는 Service 함수를 인프로세스로 부른다 (F058)'],
  ['MCP와 사람용 UI는 HTTP만 호출한다', 'D45·D46: MCP 도구는 Service 함수를 인프로세스로 부른다 (F058)'],
  ['MCP and any human UI must go through the HTTP API', 'D45·D46: MCP 도구는 Service 함수를 인프로세스로 부른다 (F058)'],
  ['MCP와 사람용 UI는 HTTP API를 통해야', 'D45·D46: MCP 도구는 Service 함수를 인프로세스로 부른다 (F058)'],
  ['둘 다 Service의 HTTP API만 호출하고', 'D45·D46: MCP 도구는 Service 함수를 인프로세스로 부른다 (F058)'],
  ['Asking for a label you never indexed returns an empty result', 'D35: get_file 은 지목 조회라 404 다 (F057)'],
  ['색인하지 않은 라벨을 물으면 빈 결과가', 'D35: get_file 은 지목 조회라 404 다 (F057)'],
  ['documentation gate. Independent of the code', '게이트는 src/·migrations/ 도 읽는다 — Q 게이트와 pg_trgm 금지 (F086)'],
  ['문서 게이트. 코드와 무관하다', '게이트는 src/·migrations/ 도 읽는다 — Q 게이트와 pg_trgm 금지 (F086)'],
  ['64KB 헤더도 봉투로', '큰 헤더도 앱 앞에서 평문 400·끊긴 연결이 된다 (F053, 2026-12-08 실측)'],
  ['마지막 스테이지(test)', 'Dockerfile 의 마지막 스테이지는 runtime 을 잇는 default 다 (F031)'],
  ['D25 가 제안한', 'GET /v1/skill 을 제안한 것은 Q25 다 (F033)'],
  ['해결됐어도 지우지 않는다 (D22)', '절을 지우지 않는 규칙은 plan.md §7 의 것이다 (F033)'],
  ['409(D32: 같은 project 의 동시 ingest)', 'CONFLICT 의 발신자는 둘이다 — D32 ingest 락과 D38 base_hash (F085)'],
  // 런북이 `t_` 그물의 모양을 넷으로 베껴 두었다. 정본(`PROJECT_SHAPES`)이 늘어도 사본은 그대로였다 (2026-12-08 리뷰 N6).
  // 마크다운에서는 코드 스팬을 빈 글자로 지우고 보므로 바늘은 **지운 뒤의 글자**다 — `SQL `VALUES` 의` 가 `SQL  의`(빈칸 둘)가 된다.
  // `의 첫 칸을 본다` 만 등록하면 `표의 첫 칸을 본다` 같은 참인 문장을 물었다 (재검토 실측) — 옛 목록의 꼬리까지 넣는다. 대조군은 하네스 103b.
  ['인자, SQL  의 첫 칸을 본다', 't_ 그물의 모양은 tests/test_conventions.py 의 PROJECT_SHAPES 가 소유한다 — 런북은 가리키기만 한다'],
  // 2026-12-09: 7단계 이름에 없던 감사 잔여. 전부 고친 그 커밋에서 등록한다.
  ['유일한 데이터다 (D11)', 'D11 은 자동 승격 금지다 — 백업 대상의 근거는 D54 다 (F034)'],
  // 같은 문장이 굵게 쓰이면 `**` 가 위 바늘을 끊는다 — tests/test_conventions.py 의 docstring 이 그렇게 빠졌다 (리뷰 실측).
  ['데이터다** (D11)', 'D11 은 자동 승격 금지다 — 백업 대상의 근거는 D54 다 (F034)'],
  ['증거 6종', '개수를 적지 않는다 — 증거의 단계는 scripts/evidence-lib.mjs 가 갖는다 (F119)'],
  ['pytest 의 DB 검사를 돌릴 때만 이 오버라이드가', '호스트에서 DB 에 붙는 명령이면 다 필요하다 — pytest 의 DB 검사·sillok migrate·ingest·serve·mcp (F047)'],
  ['003 과 마찬가지로 **정본 DDL 의 컬럼 순서와', 'kb_events 는 정본도 tsv 가 마지막 컬럼이라 순서가 갈라지지 않는다 (F065)'],
  // 같은 거짓을 ADR D34 가 `004` 에 적으라고 지시하고 있었다 — 사본까지 고쳐야 닫힌다 (리뷰 실측).
  ['정본 DDL 과 실제 컬럼 순서가 갈라진다**는', 'kb_events 는 정본도 tsv 가 마지막 컬럼이라 순서가 갈라지지 않는다 (F065)'],
  // `도구를 부르기 전에 거절` 만 등록하면 D42 1 항의 같은 뜻 `도구 실행 전에 오류 결과로` 가 빠졌다 (리뷰 실측) — 앞머리만 본다.
  // D42 1 항은 이 앞머리를 취소선으로 남기므로 `~~` 가 바늘을 끊는다.
  ['값의 타입이 스키마와 다르면 SDK가', 'SDK 는 바꿀 수 있는 값을 넓혀 받는다 — 거절하는 것은 바꿀 수 없는 값뿐이다 (D42, F049)'],
  ['MCP 는 SDK 가 먼저 거절하고 문구가 다르다', 'SDK 는 거절하거나 넓혀 받는다 (D42, F049)'],
  // 2026-12-11 #117: README 표시폭 규칙의 예외에 코드 펜스 줄을 더하고 ADR D31 의 README 폭 문장을 고쳤다.
  // **옛 문구는 등록하지 않는다** — `표 행과 뱃지·URL 줄은 예외` · `표시폭 규칙과 산문 블록 대칭까지` 는 문맥을 떠나면
  // 참이라 참인 문장을 물었다(리뷰 2차 실측).
  // 2026-12-09: SKILL 결정 트리 1번 질문의 `없어도` 를 `없으면` 으로 고쳤다. **옛 문장은 등록하지 않는다** —
  // 결정 트리는 SKILL 의 `text` 코드 펜스 안이고 README 두 판의 그림도 mermaid 펜스 안이라 아래 루프가 보지 않는다.
  // 등록하고 펜스 안을 되돌린 사본은 검사 20(해시)만 울었다(사본 실측). 바늘은 산문과 .md 밖 파일에서만 물어 그 자리를 지키지 못한다.
  // 원본과 한국어 그림 사이는 검사 22 가 지킨다 — 둘 중 하나만 옛 문장으로 돌아가도 갈라진다.
  // 영문 그림은 번역이라 검사 22 도 질문 번호만 본다 — 영문의 같은 뜻 오기는 리뷰가 본다.
  // 2026-12-11 #116 — 도구 이름의 정본은 문서 지도대로 service-and-mcp 다. plan §5 의 표는 사본이고 `바꾸지 않는다` 규칙만 거기 있다
  // 바늘은 옛 문장의 `이름은 … plan.md … §5` 까지 붙인다 — 맨 `§5 가 소유한다` 는 D30·D33·D34 의 §5 나 plan §5 의
  // 금지 목록처럼 참인 문장도 물었다(리뷰 2차 실측).
  ['이름은 [plan.md](../docs/plan.md) §5가 소유한다', '도구 이름은 service-and-mcp.md 의 MCP 도구 절이 소유한다 — plan §5 의 표는 사본'],
  ['이름은 plan.md §5 가 소유한다', '도구 이름은 service-and-mcp.md 의 MCP 도구 절이 소유한다 — plan §5 의 표는 사본'],
  ['plan.md §5 가 이름을 소유한다', '도구 이름은 service-and-mcp.md 의 MCP 도구 절이 소유한다 — plan §5 의 표는 사본'],
  ['The names are fixed in [docs/plan.md]', 'tool names are owned by docs/service-and-mcp.md — plan §5 only says they never change'],
  ['이름은 [docs/plan.md](docs/plan.md) §5가 고정합니다', '도구 이름은 service-and-mcp.md 가 소유한다 — plan §5 는 바꾸지 않는다는 규칙만'],
  // 2026-12-23 — 문서 하나의 실패는 run 을 멈추지 않고 `partial` 이 다시 쓰인다
  ['은 D86 이전 run 의 행에만 있다', '`partial` 은 싣지 못한 문서가 있는 채 끝까지 간 run 이다 (D98)'],
  // 2026-12-24 — `project` 는 소문자로 접어 받는다. 옛 문장이 사본에 남으면 부르는 쪽이 철자를 맞추려 든다
  ['대소문자는 구분한다', '`project` 는 소문자로 접은 값이 라벨이다 (D108)'],
  ['디코드 실패·NUL·taxonomy 밖 값이면', 'taxonomy 밖의 값은 실패가 아니고, 문서 하나의 실패는 그 문서만 빠뜨린다 (D98)'],
]
// **런북의 로컬 산출물은 게이트의 것이 아니다.**
// `docs/operations.md` 는 덤프를 저장소 **밖**에 두라고 한다 (D37, 2026-09-27) — 그 전에는 여기 두라고 했으므로
// 옛 덤프가 남은 작업 트리가 있다. 밖에 두는 규칙은 tests/test_conventions.py 가 런북을 읽어 잠근다.
// `compose.override.yml` 은 D16 이 만든 로컬 예외다. 둘 다 `.gitignore` 에 있는데(`git add -f` 면 들어온다)
// walk 는 디렉터리만 거르므로(D47 이 ingest 와 같은 목록으로 못 박았다) 파일 수준에서 새어 들어왔다.
// 실측으로 둘 다 게이트를 붉게 만들었다 — 런북을 그대로 따른 결과가 종료 코드 1 이었다.
// `SKIP_DIRS` 에 넣지 않는다. 그러면 검사 15 가 ingest 와 갈라졌다고 운다.
const RUNBOOK_ARTIFACTS = (p) => /^kb_events.*\.sql/.test(p) || p === 'compose.override.yml'
// 목록 자체를 들고 있는 파일은 이 게이트와 그 주입 하네스뿐이다 — 둘은 일부러 없는 결정 번호(검사 25 의 주석·주입 바늘)도 든다.
// 예전에는 `scripts/` 를 통째로 비켜 가고
// `.mjs` 를 아예 보지 않아 evidence·smoke 같은 나머지 스크립트의 주석이 그물 밖이었다 (감사 F118).
const RETIRED_HOLDERS = new Set(['scripts/check-layout.mjs', 'scripts/check-layout.test.mjs'])
const textish = all.filter(
  (p) =>
    !RETIRED_HOLDERS.has(p) &&
    !RUNBOOK_ARTIFACTS(p) &&
    // `.gitignore`·`.gitattributes` 의 주석도 사실을 말한다 — 거기 남은 `(D11)`·낡은 미래형을
    // 확장자 정규식이 비켜 갔다 (리뷰 1·2차 실측).
    /\.(md|py|mjs|yml|yaml|toml|example|sql)$|(^|\/)(Dockerfile|\.gitignore|\.gitattributes|\.dockerignore)$/.test(p)
)
for (const p of textish) {
  // 문서에서는 폐기된 문구를 **인용**할 수 있어야 한다 — 왜 폐기했는지 적으려면 그 말을 써야 한다.
  // 검사 8·10 과 같은 규칙으로 코드 스팬 **과 코드 블록**을 제외한다.
  // 즉 펜스 안에 넣으면 잡히지 않는다. 옛 설정을 예시로 보여 주려면 그렇게 한다.
  // 코드 파일(.py 등)은 마크다운이 아니므로 그대로 본다.
  const raw = readFileSync(join(ROOT, p), 'utf8')
  const s = p.endsWith('.md') ? stripCode(raw).prose : raw
  for (const [phrase, why] of RETIRED) {
    if (s.includes(phrase)) fail(`${p} : 폐기된 문구 "${phrase}" — ${why}`)
  }
}

// 8b. 검사 8 의 지시어를 코드 파일에서도 본다 (감사 F119).
//     주석·docstring 도 머지 뒤에 남아 읽힌다 — tests 에 `이 PR 이 없애려는`·`이 변경이 없앤` 이 있었다 (리뷰 실측).
//     코드에는 지울 코드 스팬이 없어 조사 `이` 뒤의 낱말이 어간과 겹친다 —
//     `up` 이 커밋된 설정 · 그 사이 커밋된 (2026-12-09 실측). 어간 바로 뒤가 `되`·`된` 이면 지시어가 아니다.
//     남은 거짓 양성은 검사 8 과 같은 부류다 — 조사 `이` 뒤에 명사가 오는 자리(`DSN 이 변경 없이`·`main 이 브랜치`)와
//     줄어든 꼴(`커밋돼`)은 운다(리뷰 2차 실측). 그때는 조사를 바꿔 고쳐 쓴다(`DSN 은`). 공백 둘·줄 나눔은 못 본다.
const DEICTIC_IN_CODE = DEICTIC.map((d) => new RegExp(d.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(?![되된])'))
for (const p of textish.filter((q) => !q.endsWith('.md'))) {
  const s = readFileSync(join(ROOT, p), 'utf8')
  for (const re of DEICTIC_IN_CODE) {
    const m = re.exec(s)
    if (m) fail(`${p} : 머지 후 의미를 잃는 지시어 "${m[0]}" — 커밋 해시·날짜·PR 번호로 고정한다.`)
  }
}

// 12. 루트 README* 는 front matter 를 갖지 않는가 (D29).
//     GitHub 이 최상단 front matter 를 4행 표로 렌더해 제목보다 위에 얹는다 — 공개 얼굴에 잡음이다.
//     검사 3 이 이 부류를 건너뛰므로 반대 방향은 여기서만 지킨다. 예외만 뚫고 끝내면
//     누군가 되살렸을 때 게이트가 초록불로 통과시키고 첫 화면에 표가 돌아온다.
const readmes = indexed.filter(isRootReadme)
if (readmes.length === 0) fail('루트 README* 가 색인 대상에 없다. D9 패턴이 깨졌다.')
for (const p of readmes) {
  if (FRONT_MATTER.test(readFileSync(join(ROOT, p), 'utf8'))) {
    fail(`${p} : front matter 가 있다 — GitHub 이 최상단에 표로 렌더한다 (D29). 지운다.`)
  }
}

// 13. pg_trgm 을 쓰지 않는가 (D34).
//     확장은 선언돼 있지만 v1 은 쓰지 않기로 정했다 — `%` 는 기본 임계값에서 인덱스를 타고
//     전량을 recheck 로 버려 0건을 돌려주고, `%>` 는 경계를 SQL 이 아니라 세션 GUC 가 정한다.
//     **쓰지 않기로 한 선언은 검사가 없으면 다음 사람이 조용히 쓴다.**
//     인덱스가 실제로 들어올 자리는 migrations/ 다 — 거기를 안 보면 이 검사가 헛돈다.
//     스키마에 trgm 인덱스가 0개라는 것은 DB 검사가 따로 본다. 여기는 소스 쪽이다.
const TRGM = [
  ['gin_trgm_ops', 'trgm 인덱스 연산자 클래스'],
  ['gist_trgm_ops', 'trgm 인덱스 연산자 클래스'],
  ['similarity(', 'trgm 유사도 함수'],
  ['word_similarity(', 'trgm 유사도 함수'],
  ['pg_trgm.', 'trgm GUC'],
  // **D34 §4 가 이 셋을 이름으로 적어 두었는데 목록에 없었다** (2026-09-16 전수 대조).
  // `상시 게이트가 trgm 연산자(%·%>·<%)와 연산자 클래스를 찾는다` 가 그 문장이다.
  // 연산자가 더 나쁘다 — `%` 의 경계는 SQL 이 아니라 세션 GUC 라서 같은 질의가
  // 서버 설정에 따라 다른 집합을 돌려준다. 함수 이름과 달리 눈에도 안 띈다.
  //
  //
  // **형태가 둘이고, 나무마다 다르다.** psycopg 는 자리표시자가 있는 SQL 에서 리터럴 `%` 를
  // 이중으로 쓰게 강제한다. 살아 있는 DB 에 대고 쟀다:
  //   'ab' %  %(x)s  → ProgrammingError: incomplete placeholder
  //   'ab' %% %(x)s  → 돈다
  // 그래서 **`.py` 의 진짜 trgm 은 `%%`·`%%>`·`<%%` 이고 `.sql` 은 `%`·`%>`·`<%` 다.**
  // `%>`·`<%` 는 이중형을 부분문자열로 이미 잡으므로(`%%>` ⊃ `%>`, `<%%` ⊃ `<%`) 나무를 안 가린다.
  // `<<%`·`%>>`(엄격 교환자)도 같은 이유로 이 둘에 걸린다.
  //
  // **`%` 하나짜리는 나무를 가려야 한다.** `.py` 에서 ` % ` 를 찾으면 나머지 연산자
  // (`files_seen % 2`)와 옛 서식(`"%s" % x`)을 문다 — 오탐이 검사를 죽인다 (Grok 지적).
  // `.py` 에서 실행 가능한 형태는 `%%` 뿐이므로 각각 그쪽만 본다.
  //
  // 정규식이라 줄바꿈·탭도 공백으로 본다. 붙여 쓴 `title%'x'` 는 못 잡는다 — 그 구멍은
  // 남겨 둔다. 이 검사는 덫이지 증명이 아니고, 스키마 쪽은 DB 검사가 따로 문다 (D34).
  [/\s%\s/, 'trgm 유사도 연산자 (경계가 세션 GUC 다)', 'sql'],
  [/\s%%\s/, 'trgm 유사도 연산자 — psycopg 가 이중으로 쓰게 하는 그 형태', 'py'],
  ['%>', 'trgm word_similarity 연산자'],
  ['<%', 'trgm word_similarity 연산자 (교환자)'],
]
const trgmish = all.filter(
  (p) => (p.startsWith('src/') && p.endsWith('.py')) || (p.startsWith('migrations/') && p.endsWith('.sql'))
)
for (const p of trgmish) {
  const body = readFileSync(join(ROOT, p), 'utf8')
  const tree = p.endsWith('.py') ? 'py' : 'sql'
  for (const [needle, what, only] of TRGM) {
    // 001 은 확장을 설치하는 파일이다. 설치 자체는 D34 가 남기기로 한 것이라 세지 않는다.
    if (only && only !== tree) continue
    const hit = needle instanceof RegExp ? needle.test(body) : body.includes(needle)
    if (hit) fail(`${p} : ${what} "${needle}" — pg_trgm 은 v1 미사용이다 (D34)`)
  }
}

// 14. "1–N단계를 이제 검증할 수 있다" — 세 곳이 같은 N 을 말하고, 그 N 이 Q 게이트와 맞는가.
//     순차 머지가 남기는 부류다: 단계가 하나 늘 때 세 문서 중 하나만 고치면
//     게이트는 초록인 채로 방문자 문서가 옛 단계를 말한다. 실측으로 한 번 났다 —
//     plan 과 CLAUDE 는 1–5, open-questions 는 1–6 이었다.
//
//     **셋의 일치만 보는 것으로는 부족하다.** 단계가 늘 때는 셋을 한 번에 훑어 고치므로
//     셋이 같이 틀린 N 을 말하는 쪽이 오히려 흔하고, 그때 일치 검사는 초록불을 준다.
//     그래서 N 을 Q 게이트에서 **유도해** 맞춰 본다 (verifiableThrough). 사실은 한 곳에만 있다:
//     어떤 Q 가 어느 단계를 막는지는 plan.md §7 이, 그 Q 가 닫혔는지는 open-questions.md 가 소유한다.
//     이 검사는 그 둘에서 나오는 값을 세 문서의 문장과 대조할 뿐 자기 답을 갖지 않는다.
const STAGE_CLAIM = /1[–-](\d+)단계를 이제 검증할 수 있다/g
const STAGE_CLAIM_FILES = ['docs/plan.md', 'CLAUDE.md', 'docs/open-questions.md']
const stageClaims = []
for (const p of STAGE_CLAIM_FILES) {
  // 없는 파일에서 던지면 **앞선 검사들이 모은 보고가 통째로 사라진다** — 화면에는 스택만 남는다.
  // 게이트는 무엇이 틀렸는지 말하고 끝나야 한다 (고장 주입 34 가 이 자리를 드러냈다).
  if (!existsSync(join(ROOT, p))) { fail(`${p} : 없다 — 단계 주장을 대조할 수 없다.`); continue }
  // 펜스·코드 스팬은 검사 8·10·11 과 같은 이유로 뺀다 — 예시로 옛 문장을 보여 줄 수 있어야 한다.
  // 빼지 않으면 인용 하나가 N 을 정하고, 산문의 진짜 주장이 가려진다.
  const { prose } = stripCode(readFileSync(join(ROOT, p), 'utf8'))
  // 한 파일에 두 벌이 있을 수 있다. 첫 개만 보면 위만 고치고 아래를 잊는 길이 열린다.
  const claims = [...prose.matchAll(STAGE_CLAIM)].map((m) => Number(m[1]))
  if (!claims.length) {
    fail(`${p} : "1–N단계를 이제 검증할 수 있다" 문장이 없다 — 셋이 함께 움직여야 한다.`)
    continue
  }
  const distinct = [...new Set(claims)]
  if (distinct.length > 1) {
    fail(`${p} : 한 파일 안에서 단계 주장이 갈린다 — ${distinct.map((n) => '1–' + n).join(', ')}`)
    continue
  }
  stageClaims.push([p, distinct[0]])
}
if (
  stageClaims.length === STAGE_CLAIM_FILES.length && // 아래에서 늘어나기 **전**이다
  new Set(stageClaims.map((s) => s[1])).size !== 1
) {
  fail(
    '단계 주장이 어긋난다 — ' +
      stageClaims.map(([p, n]) => `${p}=1–${n}`).join(', ') +
      ' (정본은 docs/plan.md §7)'
  )
}
// 세 문서 **밖에서도** 같은 주장을 할 수 있다. 거기까지 보지 않으면
// "네 번째 파일이 옛 단계를 말한다" 가 그대로 남는다. 필수는 셋이고, 나머지는 발견되면 검사한다.
for (const p of md) {
  if (STAGE_CLAIM_FILES.includes(p)) continue
  const { prose } = stripCode(readFileSync(join(ROOT, p), 'utf8'))
  for (const n of new Set([...prose.matchAll(STAGE_CLAIM)].map((m) => Number(m[1])))) {
    stageClaims.push([p, n])
  }
}

// 셋이 같아도 그 값이 틀릴 수 있다. Q 게이트가 유도한 값과 맞춘다.
for (const [p, n] of stageClaims) {
  if (verifiableThrough !== null && n !== verifiableThrough) {
    fail(
      `${p} : 1–${n}단계라고 하는데 Q 게이트로는 1–${verifiableThrough}단계다 ` +
        `(${stageReason}). 문장이 아니라 Q 를 먼저 본다.`
    )
  }
}

// 15. 두 walk 이 같은 목록을 건너뛰는가 (D47).
//     게이트는 JS 이고 ingest 는 파이썬이라 코드로 공유할 수 없다. 정본은 ADR 이고
//     두 구현이 그것을 따르는데, **지금까지 그 둘을 대조하는 것이 아무것도 없었다.**
//     `check-index-parity.mjs` 는 D9 필터를 통과한 뒤의 목록을 비교하므로 원리상 이 갈라짐을 못 본다 —
//     건너뛴 디렉터리 안의 파일은 양쪽 모두에서 애초에 목록에 없다.
const ingestPath = 'src/sillok/ingest.py'
if (!existsSync(join(ROOT, ingestPath))) {
  // 파일이 없다고 넘어가면 D47 이 조용히 강제되지 않는다 (Grok 재검토).
  fail(`${ingestPath} : 없다 — D47 의 두 walk 을 대조할 수 없다.`)
} else {
  const py = readFileSync(join(ROOT, ingestPath), 'utf8')
  // 대입이 둘이면 어느 쪽이 사는지 여기서 알 수 없다 — 주석 처리된 옛 대입이 위에 있으면
  // 첫 개만 읽고 통과할 수 있다. 그 자체를 실패로 본다.
  const hits = [...py.matchAll(/_SKIP_DIRS\s*(?::[^=\n]*)?=\s*(?:frozenset\()?\{([^}]*)\}/g)]
  if (hits.length !== 1) {
    fail(
      `${ingestPath} : _SKIP_DIRS 대입을 ${hits.length}개 찾았다 (하나여야 한다) — ` +
        'D47 의 두 walk 을 대조할 수 없다.'
    )
  } else {
    const m = hits[0]
    const theirs = new Set([...m[1].matchAll(/"([^"]+)"|'([^']+)'/g)].map((x) => x[1] ?? x[2]))
    const mine = SKIP_DIRS
    const onlyMine = [...mine].filter((d) => !theirs.has(d))
    const onlyTheirs = [...theirs].filter((d) => !mine.has(d))
    if (onlyMine.length || onlyTheirs.length) {
      fail(
        `D47 두 walk 의 건너뛰기 목록이 갈라졌다 — 게이트만: [${onlyMine}] · ingest 만: [${onlyTheirs}]`
      )
    }
  }
}

// 16. 두 README 가 구조적으로 갈라지지 않는가 (D27 · D29).
//     영문이 정본이고 한국어가 사본인데 **그 둘을 대조하는 것이 아무것도 없었다.**
//     본문을 번역 대조할 수는 없으므로 *구조*를 본다 — `##`·`###` 수, 표 수, 표 행 수, 펜스 수.
//     **문단까지 세지는 않는다.** conventions.md 의 "산문 블록 수" 요구를 이 검사가 다 덮지는 못한다.
const READMES = ['README.md', 'README.ko.md']
if (READMES.every((p) => existsSync(join(ROOT, p)))) {
  const shape = (p) => {
    const s = readFileSync(join(ROOT, p), 'utf8')
    // 깊이를 눌러 세면 `###` 하나가 `##` 로 올라가고 다른 하나가 사라져도 총합이 같다.
    // 표의 **구분 행**(`|---|`)은 행 수가 아니라 표 개수를 세는 것이라 따로 뺀다.
    const lines = s.split(/\r?\n/)
    return {
      h2: lines.filter((l) => /^##\s/.test(l)).length,
      h3: lines.filter((l) => /^###\s/.test(l)).length,
      tables: lines.filter((l) => /^\|[\s\-:|]+\|\s*$/.test(l)).length,
      rows: lines.filter((l) => /^\|/.test(l) && !/^\|[\s\-:|]+\|\s*$/.test(l)).length,
      fences: lines.filter((l) => l.startsWith('```')).length,
    }
  }
  const [en, ko] = READMES.map(shape)
  for (const k of ['h2', 'h3', 'tables', 'rows', 'fences']) {
    if (en[k] !== ko[k]) {
      fail(
        `두 README 의 구조가 갈라졌다 — ${k}: README.md=${en[k]} vs README.ko.md=${ko[k]}. ` +
          '영문이 정본이다 (D27).'
      )
    }
  }
}


// 17. 비밀이 저장소에 들어오지 않았는가 (D56).
//     공개 저장소인데 지금까지 **1회성 실측**뿐이었다. 매번 보는 자리를 만든다.
//     모양만 본다 — 새로 발명되는 형식은 못 잡는다. `.env` 는 .gitignore 가 막고
//     예외로 새는 것은 D21 이 막는다. 셋이 겹쳐야 하는 것이지 하나가 다 하지 않는다.
// 비밀이 든 DSN 은 정규식 하나로 보지 않는다 — `redact_dsn` 과 같은 규칙으로 userinfo 를 자른다 (D21·D56, 2026-09-27).
// 한 줄 정규식은 `p@ssw0rd`(첫 `@` 앞이 두 글자), `app:sillok@RealSecret`, `${USER}:SuperSecret`,
// `postgresql+psycopg://` 를 놓쳤다 (Grok 재검토). userinfo 는 공백 전까지의 **마지막 `@`** 앞이고 암호는 첫 `:` 뒤다.
// 비켜 가는 것은 셋뿐이다 — D16 의 계약 값 `sillok`, 통째로 `${…}` 인 치환(compose), 이미 가린 `***`.
const DSN_START = /postgres(?:ql)?(?:\+[A-Za-z0-9]+)?:\/\//gi
// 사용자와 암호를 가르는 `:` 는 **닫힌** `${…}` 치환 밖의 첫 `:` 다 — `${POSTGRES_USER:-sillok}` 안의 `:` 가 아니다(compose).
// 닫히지 않은 `${` 는 치환이 아니라 글자다 — 그것을 치환으로 보면 뒤의 `:` 를 못 찾아 암호를 놓쳤다 (Grok 재검토).
function colonOutsideSubstitution(userinfo) {
  for (let i = 0; i < userinfo.length; i++) {
    if (userinfo.startsWith('${', i)) {
      const close = userinfo.indexOf('}', i + 2)
      if (close > 0) {
        i = close
        continue
      }
    }
    if (userinfo[i] === ':') return i
  }
  return -1
}
// 비켜 가는 암호 — D16 의 계약 값, 이미 가린 표시, 그리고 **기본값이 그 둘이거나 빈** `${…}` 치환(compose).
// 기본값에 진짜 암호를 적은 `${P:-진짜암호}` 는 비켜 가지 않는다 (Grok 재검토).
function harmlessPassword(password) {
  if (password === '' || password === 'sillok' || password === '***') return true
  const sub = /^\$\{[A-Za-z_][A-Za-z0-9_]*(?::?-(.*))?\}$/.exec(password)
  return sub !== null && (sub[1] === undefined || ['', 'sillok', '***'].includes(sub[1]))
}
function dsnSecret(body) {
  for (const m of body.matchAll(DSN_START)) {
    const rest = body.slice(m.index + m[0].length).split(/\s/, 1)[0]
    const hit = m[0] + rest
    const at = rest.lastIndexOf('@')
    if (at >= 0) {
      const userinfo = rest.slice(0, at)
      const colon = colonOutsideSubstitution(userinfo)
      if (colon >= 0 && !harmlessPassword(userinfo.slice(colon + 1))) return hit
    }
    // 질의의 암호도 본다 — 면제된 userinfo 뒤의 `?password=진짜암호` 가 숨었다. 키는 퍼센트 인코딩될 수 있다.
    const query = rest.indexOf('?')
    if (query < 0) continue
    for (const pair of rest.slice(query + 1).split('&')) {
      const eq = pair.indexOf('=')
      if (eq < 0) continue
      let key = pair.slice(0, eq)
      try {
        key = decodeURIComponent(key)
      } catch {
        // 풀 수 없는 키는 글자 그대로 본다
      }
      if (['password', 'sslpassword'].includes(key.toLowerCase()) && !harmlessPassword(pair.slice(eq + 1))) return hit
    }
  }
  return null
}
const SECRETS = [
  [/(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}/, 'OpenAI 키 모양', 'all'],
  [/-----BEGIN [A-Z ]*PRIVATE KEY-----/, '사설 키', 'all'],
  // **비밀번호가 든 DSN 은 `tests/` 를 보지 않는다.** 그 파일들은 `hunter2` 같은 가짜 비밀을
  // 일부러 담는다 — `redact_dsn` 이 그것을 가리는지 증명하는 것이 그 검사의 일이다.
  // 여기서 잡으면 "비밀을 가리는지 보는 검사"가 "비밀이 있다"로 붉어진다.
  // 기본 DSN 의 비밀번호는 `sillok` 이고 그것은 D16 이 정한 **계약 값**이다 — 비밀이 아니다.
  // 문서·설정이 그 값을 그대로 보여 주는 것이 계약이므로 그 하나만 비켜 간다.
  [dsnSecret, '비밀이 든 DSN', 'not-tests'],
]
// **주입 하네스만 비켜 간다.** 그 파일은 이 검사를 밀기 위해 needle 을 들고 있어야 한다 —
// 검사 11(폐기 문구)이 목록을 든 두 파일만 비켜 가는 것과 같은 이유다. 나머지 스크립트는 본다.
const SECRET_SCAN_EXEMPT = 'scripts/check-layout.test.mjs'
// 검사 11 과 같은 이유로 런북 산출물을 뺀다. D56 이 막는 것은 **저장소에 들어온** 모양이고,
// 그 둘은 `.gitignore` 가 이미 막는다 — 겹치는 세 층 중 첫 층이 그 파일들을 담당한다.
//
// **대상은 커밋될 수 있는 파일 전부다** (D56, 2026-09-27) — git 의 추적 파일과 무시되지 않은 미추적 파일.
// 확장자 허용 목록을 두었더니 `Dockerfile` 의 `ENV`, 확장자 없는 `id_rsa`, `.sh`·`.cfg`, `.env.production` 이
// 그물 밖이었다 (감사 F109). 무시된 파일은 커밋되지 않으므로 보지 않는다 — walk 로 전부 보면 키가 든 로컬 `.env`
// 하나가 매번 게이트를 붉힌다(실측). git 이 없는 나무(하네스 사본)는 walk 로 물러선다.
// walk 로 물러서는 것은 **git 이 없거나 이 나무가 자기 git 의 최상위가 아닐 때뿐**이다. 그 밖의 git 실패는 조용히
// walk 로 가지 않고 운다 — 미추적 경로가 1 MiB 를 넘자 기본 버퍼가 넘쳐 walk 로 갔고, walk 는 node_modules 를
// 건너뛰어 커밋될 수 있는 키를 못 봤다 (2026-09-27 리뷰 실측).
function commitCandidates() {
  // LC_ALL=C — 아래가 git 의 영어 문구(`not a git repository`)로 가르므로 현지화된 메시지가 판정을 빗나가게 두지 않는다.
  const git = (...args) =>
    execFileSync('git', ['-C', ROOT, ...args], {
      encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], maxBuffer: 1 << 28, env: { ...process.env, LC_ALL: 'C' },
    })
  let top
  try {
    top = git('rev-parse', '--show-toplevel').trim()
  } catch (e) {
    if (e.code === 'ENOENT') return { files: null, why: 'git 없음' }
    if (/not a git repository/i.test(String(e.stderr))) return { files: null, why: 'git 저장소가 아님' }
    // 소유권 의심(safe.directory)·읽을 수 없는 .git 은 walk 로 가면 런북 면제가 되살아난다 — 운다.
    fail(`검사 17 : git 이 이 나무를 읽지 못했다 — ${String(e.stderr).trim().split('\n')[0] || e.code} (D56)`)
    return { files: [], why: null }
  }
  // 이 나무가 **자기** git 의 최상위일 때만 믿는다 — 상위 디렉터리의 저장소를 빌려 쓰면 목록이 다른 나무의 것이다.
  if (realpathSync.native(top) !== realpathSync.native(ROOT)) return { files: null, why: 'git 최상위가 아님' }
  try {
    // 정규 파일만 본다 — 중첩 저장소·서브모듈은 디렉터리 항목으로, 링크는 링크로 나온다. walk 도 링크를 따라가지 않는다.
    const files = git('ls-files', '-z', '--cached', '--others', '--exclude-standard')
      .split('\0')
      .filter((p) => p && existsSync(join(ROOT, p)) && lstatSync(join(ROOT, p)).isFile())
    return { files, why: null }
  } catch (e) {
    fail(`검사 17 : git 이 커밋될 파일 목록을 주지 못했다 — ${e.code ?? e.message} (D56)`)
    return { files: [], why: null }
  }
}
const { files: committable, why: walkWhy } = commitCandidates()
const secretSource = committable ? `git ${committable.length}개` : `walk ${all.length}개 (${walkWhy})`
// 런북 산출물 면제는 walk 에서만 뜻이 있다 — git 원천에서는 무시된 것이 이미 빠지고, `git add -f` 로 강제
// 추적한 덤프·오버라이드는 커밋될 것이므로 **본다** (리뷰 실측).
const scanned = committable
  ? committable.filter((p) => p !== SECRET_SCAN_EXEMPT)
  : all.filter((p) => p !== SECRET_SCAN_EXEMPT && !RUNBOOK_ARTIFACTS(p))
// 이진·UTF-16 파일도 읽는다 — NUL 을 지운 뒤 본다. NUL 하나로 파일을 통째로 건너뛰면 키가 든 문서가 숨었고
// (Grok 리뷰), Windows PowerShell 5.1 의 `>` 가 쓰는 UTF-16 은 글자 사이의 NUL 때문에 모양이 보이지 않았다(리뷰 실측).
// 모양들은 ASCII 라 UTF-16 을 풀 것 없이 NUL 을 지우면 드러난다. 긴 ASCII 줄이라 이진 바이트가 우연히 맞기는 어렵다.
const secretText = (path) => readFileSync(path, 'utf8').replaceAll('\0', '')
for (const p of scanned) {
  const body = secretText(join(ROOT, p))
  for (const [pattern, what, scope] of SECRETS) {
    if (scope === 'not-tests' && p.startsWith('tests/')) continue
    const hit = typeof pattern === 'function' ? pattern(body) : pattern.exec(body)?.[0]
    if (hit) fail(`${p} : ${what} 이 보인다 — 공개 저장소다 (D56). 조각: ${hit.slice(0, 12)}…`)
  }
}


// D61·D63 이 쓰는 걸음 둘.
function frontMatterOf(p) {
  const m = readFileSync(join(ROOT, p), 'utf8').match(FRONT_MATTER)
  if (!m) return null
  return Object.fromEntries(
    m[1]
      .split(/\r?\n/)
      .filter((l) => l.includes(':'))
      .map((l) => [
        l.slice(0, l.indexOf(':')).trim(),
        // 따옴표를 벗긴다. 안 벗기면 `superseded_by: "docs/x.md"` 가 **참인데 실패한다** —
        // 여기는 YAML 파서가 아니므로 그 한 겹만 본다 (Grok 재검토).
        cutComment(l.slice(l.indexOf(':') + 1))
          .trim()
          .replace(/^(["'])(.*)\1$/, '$2'),
      ])
  )
}

// D63 · D85. 대상은 **파일 전체**이고 해시 값 12자리만 자리표시자 `000000000000` 으로 바꾼다 — front matter(`name`·`description`
// 포함) · H1 · 헤더 · 해시 줄의 나머지 글과 자리 · 본문이 모두 대상이다. 해시가 품을 수 없는 것은 제 값뿐이다.
// D63 의 처음 범위(헤더 인용 블록 다음부터)는 `description` 을 뜻이 반대인 문장으로 바꿔도, 기준일을 바꿔도 통과했다 (Q48).
// 해시 줄을 통째로 빼던 첫 판은 그 줄을 `description` 줄 끝으로 옮긴 뒤 description 을 바꿔도 통과했다 (#153 1차 리뷰).
// 자리표시자를 넣을 곳은 검사 20 이 틀의 해시 줄에서 읽은 값이다.
// D30 의 정규화를 쓴다 — 줄 끝을 LF 로 맞추고 BOM 을 지운다. 그래야 CRLF 작업 트리에서 값이 흔들리지 않는다.
// **홀로 있는 CR 도 LF 다** — ingest 의 `normalize` 가 그렇다. CRLF 만 바꾸던 동안 ingest 가 같다고 보는 본문을
// 여기서는 다르다고 했다 (감사 F081).
const SKILL_STAMP_HEAD = '> 본문 해시: sha256:'
const skillNormal = (text) => text.replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n')
function skillBodyDigest(all, lineAt) {
  const at = lineAt + SKILL_STAMP_HEAD.length
  const body = all.slice(0, at) + '0'.repeat(12) + all.slice(at + 12)
  return createHash('sha256').update(body, 'utf8').digest('hex').slice(0, 12)
}
// D85 ④ — 사본을 든 사람이 대조하는 그 한 줄이 게이트가 검사한 줄이어야 한다. 그래서 머리(front matter · H1 · 헤더 인용)는
// **정해진 틀**이고, 바뀌는 자리는 `description`(아래 글자만, `해시` 없이) · 기준일 · 해시 값 12자리뿐이다.
// 글자 허용 목록 · 백틱 · `해시` · 구조 판정으로 렌더 술수를 하나씩 막던 동안 리뷰마다 새 꼴이 나왔다 — HTML 주석 · 펜스 ·
// 참조 정의 title · 각주 · 수식과 TeX 주석 · 줄을 넘는 코드 스팬 · 백틱을 먹는 자동 링크 (#153 3–8차 리뷰 렌더 실측).
// 머리는 배포용 고정 글이라 틀로 맞춘다 (Grok 판정 T). **머리의 글을 고치려면 이 틀을 같은 커밋에서 고친다.**
const SKILL_HEAD = [
  /^---$/,
  /^name: sillok-storage$/,
  // 한글이 든 문장이고 한글 · 영숫자로 시작해 공백 아닌 글자로 끝난다 — `true` · `1_000` · 빈 값 · 앞 쉼표는 YAML 이 문자열로
  // 읽지 않거나 깨진다(#153 9차 리뷰). 사본을 싣는 로더가 읽는 것이 이 문자열이다.
  /^description: (?!.*해시)(?=.*[\uac00-\ud7a3])[\uac00-\ud7a3A-Za-z0-9](?:[\uac00-\ud7a3A-Za-z0-9 ,.()_\u00b7\u2014]*[\uac00-\ud7a3A-Za-z0-9,.()_\u00b7\u2014])?$/u,
  /^title: Sillok Skill — 저장 위치 규칙$/,
  /^doc_type: other$/,
  /^status: current$/,
  /^module: null$/,
  /^---$/,
  /^$/,
  /^# Sillok Skill — 저장 위치 규칙$/,
  /^$/,
  /^> \*\*배포용 산출물\.\*\* Claude Code 플러그인이 이 폴더를 싣는다\. 플러그인 없이 쓰면 대상 프로젝트로 복사한다\.$/,
  /^> 원본: `Sillok:docs\/skills\/sillok-storage\/SKILL\.md` · 기준일 \d{4}-\d{2}-\d{2}$/,
  /^> 본문 해시: sha256:[0-9a-f]{12} \(게이트가 지킨다, D63\)$/,
  /^> 사본을 고치지 말고 원본을 고친 뒤 다시 복사한다\.$/,
  /^> 상위 계약: `Sillok:docs\/plan\.md` §4$/,
  /^$/,
]
const SKILL_STAMP_ROW = 13

// 18. `status` 의 생애가 증거를 갖는가 (D61).
//     `superseded` 와 `stale` 은 **왜 그런지**를 front matter 로 남긴다.
//     이 둘은 **DB 로 가지 않는다** — ingest 는 D29 의 네 필드만 읽는다. 여기서만 검사한다.
// '오늘' 은 **어느 시간대의 오늘도 넘지 않는 날짜** — UTC+14 의 날짜다 (D61, 감사 F080).
// UTC 날짜였을 때 KST 00–09시에 그날 날짜로 쓴 stale_since 가 거절됐다. 손과 CI(UTC)가 같은 답을 낸다.
const TODAY = new Date(Date.now() + 14 * 3600 * 1000).toISOString().slice(0, 10)
for (const p of indexed) {
  if (isRootReadme(p)) continue
  const fm = frontMatterOf(p)
  if (!fm) continue
  if (fm.status === 'superseded') {
    const target = fm.superseded_by
    if (!target) {
      fail(`${p} : status 가 superseded 인데 superseded_by 가 없다 (D61)`)
    } else if (target === p) {
      fail(`${p} : superseded_by 가 자기 자신을 가리킨다 (D61)`)
    } else if (!indexed.includes(target)) {
      fail(`${p} : superseded_by "${target}" 이 색인 대상이 아니다 (D61)`)
    }
  }
  if (fm.status === 'stale') {
    const since = fm.stale_since
    if (!since || !/^\d{4}-\d{2}-\d{2}$/.test(since)) {
      fail(`${p} : status 가 stale 인데 stale_since 가 YYYY-MM-DD 가 아니다 (D61)`)
    } else if (since > TODAY) {
      fail(`${p} : stale_since "${since}" 가 오늘보다 뒤다 (D61)`)
    }
  }
}

// 19. 결정이 선택지 표를 갖는가 (D62).
//     D1–D15 의 선택지는 복원 불가다(그 절은 `## Dnn` 제목이 없다). 되풀이를 막는 것이 이 검사이고,
//     규칙보다 앞선 넷은 **이름으로** 면제한다 — 조용히 건너뛰지 않는다.
// 면제 목록은 **D62 의 그 문장에서 읽는다** — 코드에 사본을 두지 않는다. 예전에는 `n < 30` 이 D30 앞을
// 전부 건너뛰어, D62 가 `이미 표를 갖고 있다` 고 적은 D16–D25 의 표를 지워도 초록이었다 (감사 F032).
// 그 문장은 ADR 에 **하나**이고 D62 절 안(펜스 밖)이어야 한다. 첫 일치를 잡던 동안 펜스 속 사본이나 더한 같은 꼴의
// 문장이 목록을 가로챘고, 규칙 안의 절(D53)·없는 절을 면제에 더해도 초록이었다 (2026-12-09 리뷰 주입). 그래서 적힌 수와
// 이름 수, 이름마다 있는 절인지와 D62 가 적은 경계 앞인지, 면제된 절에 표가 생겼는지(낡은 면제)도 본다.
const adrPath = 'adr/0001-v1-stack-decisions.md'
// 검사 19 가 만든 ADR 렌더 본문(펜스·HTML 블록·주석은 빈 줄) — 검사 25 도 결정 번호를 같은 본문에서 읽는다.
let adrRendered = null
if (existsSync(join(ROOT, adrPath))) {
  const adr = readFileSync(join(ROOT, adrPath), 'utf8')
  // **세 문장도, 절 제목도, 표도 한 벌의 렌더 본문에서 읽는다.** 펜스·HTML 블록은 지우고, 문단 안의 주석(`<!-- -->`)과
  // 처리 지시(`<? ?>`)는 줄을 건너도 지운다 — 인라인 HTML 은 문단을 넘지 못한다. 코드 스팬 안의 `<!--` 는 글자다. 날 텍스트로 보던 동안 `### D53 선택지` 와 표를 주석·펜스로 감싸도 초록이었고, 여러 줄 주석
  // 속 문장이 진짜 문장을 가로챘다 (2026-12-10 재리뷰 주입). 틀려도 문장·표를 못 보는 쪽(경보)으로만 틀린다.
  const adrLines = adr.split('\n').map((l) => l.replace(/\r$/, ''))
  const adrBlocks = scanBlocks(adrLines)
  const rlines = adrLines.map((l, i) => (adrBlocks.fence[i] || adrBlocks.html[i] ? '' : l))
  // 문단(빈 줄·새 블록 줄에서 끊긴다)마다 주석·처리 지시를 지운다 — 닫는 짝이 **같은 문단 안**에 있을 때만.
  // 짝이 없으면 글자로 그려지고 다음 항목으로 넘어가지 않는다 (GitHub 렌더, 57zp).
  for (let i = 0; i < rlines.length; ) {
    // 빈 줄은 스페이스 · 탭뿐인 줄이다(isBlank) — trim 으로 보던 동안 U+2028 · NBSP 뿐인 줄에서 문단을 끊어 그 줄을 건너는 주석을 지우지
    // 않고, GitHub 이 주석으로 숨기는 문장을 찾았다고 쳤다(#149 1차 Claude 리뷰 MAJOR-2 — main 부터, 하네스 154zh)
    if (isBlank(rlines[i])) {
      i += 1
      continue
    }
    let j = i + 1
    while (j < rlines.length && !isBlank(rlines[j]) && !isBlockStart(rlines[j])) j += 1
    let k = i
    let pos = 0
    // 줄이 그대로인 동안 그 줄의 코드 스팬과 짝 없는 여는 꼴을 기억한다 — 짝이 없는 여는 꼴마다 스팬을 다시 세고 짝을 문단 끝까지 다시
    // 찾던 동안 닫히지 않은 `<!--` 가 많은 ADR 문단에서 제곱 시간이었다(하네스 154z). 한 여는 꼴 뒤 이 줄 · 뒤 줄에 짝이 없으면 같은 줄의
    // 더 뒤 같은 꼴에도 없다(찾는 자리가 그 안이다) — 옛 걸음이 그 꼴마다 `pos = m.index + 1` 로 넘던 것과 같은 답이다
    let seen = null
    let seenK = -1
    let spans = []
    const dead = new Set()
    const inSpan = (at) => {
      let lo = 0
      let hi = spans.length
      while (lo < hi) {
        const mid = (lo + hi) >> 1
        if (spans[mid][1] <= at) lo = mid + 1
        else hi = mid
      }
      return lo < spans.length && spans[lo][0] <= at
    }
    while (k < j) {
      const line = rlines[k]
      if (line !== seen || k !== seenK) {
        seen = line
        seenK = k
        spans = codeSpans(line)
        dead.clear()
      }
      const re = /<!--|<\?/g
      re.lastIndex = pos
      let m
      while ((m = re.exec(line)) && (inSpan(m.index) || dead.has(m[0])));
      if (!m) {
        k += 1
        pos = 0
        continue
      }
      const closer = m[0] === '<!--' ? '-->' : '?>'
      let k2 = k
      let c = line.indexOf(closer, m.index + m[0].length)
      while (c < 0 && ++k2 < j) c = rlines[k2].indexOf(closer)
      if (c < 0) {
        dead.add(m[0])
        pos = m.index + 1   // 짝이 없다 — 글자다
        continue
      }
      if (k2 === k) {
        rlines[k] = line.slice(0, m.index) + line.slice(c + closer.length)
        pos = m.index
      } else {
        rlines[k] = line.slice(0, m.index)
        for (let x = k + 1; x < k2; x++) rlines[x] = ''
        rlines[k2] = rlines[k2].slice(c + closer.length)
        k = k2
        pos = 0
      }
    }
    i = j
  }
  adrRendered = rlines
  // `## D30`, `## D35–D38` 처럼 묶인 제목도 한 절로 센다. 이름은 앞 번호, 표지는 제목에 적힌 그대로다.
  // 앞 공백 세 칸까지는 GitHub 이 h2 로 그린다 — ` ## Dnn` 도 절이다 (재리뷰 주입).
  // 묶음의 대시는 검사 21·24·25 와 같은 것(en·em·하이픈)을 읽는다. em dash 를 모르던 동안 `## D16—D20` 을 `D16` 으로 잘라 읽어
  // 검사 25 는 D16–D20 을 다 세는데 이 검사는 D62 의 `## D16` 과 맞춰 끝 번호 대조를 놓쳤다 (2026-12-11 Grok 판정, 하네스 M43).
  // 이 자리와 아래 ITEM 에 따로 적는다 — 묶음 상수로 두면 메타가 검사 25 까지 끈다.
  const dHeads = rlines.flatMap((l, i) => {
    const m = /^ {0,3}## (D(\d+)(?:[\u2013\u2014-]D\d+)?)\b/.exec(l)
    return m ? [{ i, label: m[1], name: `D${m[2]}` }] : []
  })
  // 끝은 **아무 `##`** 이다. D 제목만 보면 마지막 절이 뒤의 다른 장까지 삼킨다.
  const allHeads = rlines.flatMap((l, i) => (/^ {0,3}## /.test(l) ? [i] : []))
  // 면제와 표는 이름으로 절을 가린다 — 같은 번호의 절이 둘이면 둘째가 첫째의 면제를 얻는다 (재리뷰 주입).
  const named = new Map()
  for (const h of dHeads) {
    if (named.has(h.name)) fail(`${adrPath} : ## ${h.name} 절이 둘이다 — 면제와 표 검사가 이름으로 절을 가린다 (D62)`)
    else named.set(h.name, h.label)
  }
  const labels = new Set(dHeads.map((h) => h.label))
  // 제목은 `선택지`/`버린 안` **자체**여야 한다. `잃어버린 선택지` 같은 서술 제목이
  // 규칙을 만족시키면 **그 규칙을 정의한 절이 공허하게 통과한다** — 실제로 그랬다.
  // 제목만으로도 부족하다. D62 는 `표를 갖는다` 이지 `제목을 갖는다` 가 아닌데,
  // **표의 행을 전부 지워도 초록이었다** (2026-09-05 주입으로 확인). 몸통을 센다 —
  // 구분줄 하나와 데이터 행 하나가 있어야 하므로 헤더까지 최소 셋이다.
  const OPTIONS_HEAD = /^ {0,3}### (?:D\S*\s+)?(선택지|버린 안)\s*$/
  const hasOptionsTable = (from, to) => {
    const at = rlines.slice(from, to).findIndex((l) => OPTIONS_HEAD.test(l))
    if (at < 0) return false
    const after = rlines.slice(from + at + 1, to).map((l) => l.trimEnd())
    const stop = after.findIndex((l) => /^ {0,3}#{2,3} /.test(l))
    const body = stop < 0 ? after : after.slice(0, stop)
    const rows = body.filter((l) => l.startsWith('|') && l.endsWith('|'))
    return rows.length >= 3 && rows.some((l) => /^\|[\s:|-]+\|$/.test(l))
  }
  // D62 의 세 문장 — 경계·면제·나머지 — 은 렌더 본문의 **코드 스팬 밖**에서 센다. 줄 머리가 아니어도 센다 —
  // 목록 항목·인용 안의 둘째 문장도 둘째다 (재리뷰 주입). 셋 다 ADR 에 하나이고 D62 절 안이어야 한다.
  const d62From = rlines.findIndex((l) => /^ {0,3}### D62 /.test(l))
  const d62To = d62From < 0 ? -1 : rlines.findIndex((l, i) => i > d62From && /^ {0,3}#{2,3} /.test(l))
  const inD62 = (i) => d62From >= 0 && i > d62From && (d62To < 0 || i < d62To)
  const sentence = (what, re) => {
    const at = rlines.flatMap((l, i) => (re.test(outsideSpans(l)) ? [i] : []))
    if (at.length === 1 && inD62(at[0])) return rlines[at[0]]
    fail(`${adrPath} : D62 의 ${what} 문장이 D62 절 안에 하나여야 한다 — 본문(펜스·주석 밖)에서 ${at.length}개를 찾았다 (D62)`)
    return null
  }
  const BOUND = /\*\*면제는 D(\d+) 앞의 절만 될 수 있다\*\*/
  const EXEMPT_LINE = /면제는 정확히 (\S+?)이?다:(.*)$/
  const REST_LINE = /나머지\((.*)\)는 이미 표를 갖고 있다/
  const KO_COUNT = { 영: 0, 하나: 1, 둘: 2, 셋: 3, 넷: 4, 다섯: 5, 여섯: 6, 일곱: 7, 여덟: 8, 아홉: 9, 열: 10 }
  // 목록의 한 이름은 `## D26` 이나 `## D16–D20` — 절 제목에 적힌 표지와 **그대로** 같아야 한다.
  // 범위의 끝을 보지 않던 동안 나머지를 `## D23–D29` 로 적어 면제와 겹쳐도 몰랐다 (재리뷰 주입).
  const ITEM = /`## (D(\d+)(?:[\u2013\u2014-]D\d+)?)`/g
  // 대시만 다르면 그렇게 말한다 — 대조는 그대로 글자다(대시를 접어 맞추면 D62 의 `제목에 적힌 그대로` 가 무너진다).
  const foldDash = (x) => x.replace(/[\u2013\u2014-]/g, '-')
  const listed = (what, text) => {
    const items = [...text.matchAll(ITEM)].map((m) => ({ label: m[1], name: `D${m[2]}` }))
    if (new Set(items.map((x) => x.name)).size !== items.length) fail(`${adrPath} : D62 의 ${what}에 같은 이름이 두 번 있다 (D62)`)
    for (const x of items) {
      if (labels.has(x.label)) continue
      const who = what === '면제' ? '면제' : 'D62 의 나머지'
      const near = [...labels].find((l) => foldDash(l) === foldDash(x.label))
      fail(
        near
          ? `${adrPath} : ${who} ${x.label} — 대시만 다른 절 제목(## ${near})이 있다. 이름은 제목에 적힌 그대로다 (D62)`
          : `${adrPath} : ${who} ${x.label} 에 해당하는 ## 절이 없다 (D62)`
      )
    }
    return items
  }
  let exempt = new Set()
  if (d62From < 0) {
    fail(`${adrPath} : D62 절(\`### D62 …\`)을 찾지 못했다 — 면제 목록을 읽을 수 없다 (D62)`)
  } else {
    const boundText = sentence('경계', BOUND)
    const exemptText = sentence('면제', EXEMPT_LINE)
    const restText = sentence('나머지', REST_LINE)
    // 0 도 경계다 — 참·거짓으로 읽던 동안 `D0` 이 경계 검사와 나뉨 검사를 통째로 껐다 (재리뷰 주입)
    const bm = boundText === null ? null : BOUND.exec(outsideSpans(boundText))
    const bound = bm ? Number(bm[1]) : null
    // 묶음 제목은 그 이름(표지)에 적힌 번호 중 가장 큰 것으로 경계와 견준다 — `## D29–D30` 은 D30 을 품어 경계 앞이 아니다 (D62).
    // 이름 뒤의 제목 글(`라이선스는 D72`)에 든 번호는 세지 않는다 — 표지만 본다 (57zzf).
    // 앞 번호만 보던 동안 경계를 가로지르는 묶음을 면제나 나머지에 적어도 초록이었다 (2026-12-11 Grok 판정, 하네스 57zz 계열).
    // 거꾸로 된 묶음은 이 술어가 따로 가리지 않는다 — `## D20–D16` 은 경계 앞으로 읽힌다. 그 꼴은 검사 25 가 `범위가 거꾸로다` 로 운다.
    const topOf = (label) => Math.max(...[...label.matchAll(/D(\d+)/g)].map((m) => Number(m[1])))
    const before = (label) => topOf(label) < bound
    if (exemptText !== null) {
      const [, word, list] = EXEMPT_LINE.exec(exemptText)
      const names = listed('면제', list)
      exempt = new Set(names.map((x) => x.name))
      if (KO_COUNT[word] !== names.length) fail(`${adrPath} : D62 의 면제 수(${word})와 이름 수(${names.length})가 다르다 (D62)`)
      for (const x of names) {
        if (bound !== null && labels.has(x.label) && !before(x.label)) {
          fail(`${adrPath} : 면제 ${x.label} 는 D${bound} 앞의 절이 아니다 — 규칙 안의 결정은 표를 갖는다 (D62)`)
        }
      }
    }
    // 경계 앞의 절은 면제와 나머지에 하나씩 정확히 나뉜다 — `나머지는 이미 표를 갖고 있다` 가 검사되는 자리다.
    // 이것이 없던 동안 나머지에 든 절을 면제로 옮겨도(수만 고치면) 두 문장이 거짓인 채 초록이었다.
    if (exemptText !== null && restText !== null && bound !== null) {
      const restItems = listed('나머지', REST_LINE.exec(restText)[1])
      const rest = new Set(restItems.map((x) => x.name))
      for (const x of restItems) {
        if (exempt.has(x.name)) fail(`${adrPath} : D62 의 면제와 나머지에 같은 절 ${x.name} 이 있다 (D62)`)
        // 면제 쪽처럼 있는 절만 경계와 견준다 — 없는 이름은 위의 `해당하는 ## 절이 없다` 하나로 운다 (57zze).
        if (labels.has(x.label) && !before(x.label)) fail(`${adrPath} : 나머지 ${x.label} 는 D${bound} 앞의 절이 아니다 (D62)`)
      }
      // 나눔도 같은 술어다 — 경계를 품은 묶음은 경계 앞의 절이 아니므로 면제·나머지에 들지 않고 표를 갖는다.
      for (const [name, label] of named) {
        if (before(label) && !exempt.has(name) && !rest.has(name)) {
          fail(`${adrPath} : D${bound} 앞의 절 ${label} 이 D62 의 면제에도 나머지에도 없다 (D62)`)
        }
      }
    }
  }
  for (const head of dHeads) {
    const end = allHeads.find((at) => at > head.i) ?? rlines.length
    const has = hasOptionsTable(head.i, end)
    if (exempt.has(head.name)) {
      if (has) fail(`${adrPath} : 면제된 ## ${head.name} 에 표가 있다 — 면제가 낡았다, D62 의 목록에서 뺀다 (D62)`)
    } else if (!has) {
      fail(`${adrPath} : ## ${head.name} 절에 선택지(또는 버린 안) 표가 없다 (D62)`)
    }
  }
}

// 20. 배포되는 SKILL 의 헤더 해시가 본문과 맞는가 (D63).
//     사본은 이 한 줄을 공개 저장소와 대조한다. **원본이 낡은 해시를 들고 나갈 수 없어야**
//     그 대조에 뜻이 있다. 대상은 해시 값 12자리만 자리표시자로 바꾼 파일 전체다 (D85).
//     사본을 든 사람이 대조하는 그 한 줄이 검사한 줄이어야 한다 (D85 ④) — 머리는 `SKILL_HEAD` 의 틀과 줄마다 맞아야 하고,
//     해시는 틀의 해시 줄에서만 읽으며, `본문 해시: sha256:` 은 파일에 한 번만 나온다.
const skillPath = 'docs/skills/sillok-storage/SKILL.md'
if (existsSync(join(ROOT, skillPath))) {
  const all = skillNormal(readFileSync(join(ROOT, skillPath), 'utf8'))
  if (all.split('본문 해시: sha256:').length > 2) {
    fail(`${skillPath} : 해시 줄이 둘 이상이다 — \`본문 해시: sha256:\` 은 헤더 인용 한 줄에만 둔다 (D85)`)
  }
  const lines = all.split('\n')
  SKILL_HEAD.forEach((row, k) => {
    if (!row.test(lines[k] ?? '')) {
      fail(`${skillPath} : 머리 ${k + 1}행이 틀과 다르다 — 머리는 정해진 글이고 description · 기준일 · 해시 값만 바뀐다 (D85, 검사 20 의 SKILL_HEAD)`)
    }
  })
  const stamp = /^> 본문 해시: sha256:([0-9a-f]{12})/.exec(lines[SKILL_STAMP_ROW] ?? '')
  if (!stamp) {
    fail(`${skillPath} : 헤더에 본문 해시가 없다 — ${SKILL_STAMP_ROW + 1}행 (D63)`)
  } else {
    const lineAt = lines.slice(0, SKILL_STAMP_ROW).reduce((n, l) => n + l.length + 1, 0)
    const value = stamp[1]
    const digest = skillBodyDigest(all, lineAt)
    if (digest !== value) {
      fail(`${skillPath} : 본문 해시가 어긋난다 — 헤더 ${value} vs 파일 전체 ${digest} (D63 · D85)`)
    }
  }
}

// 21. `Dnn 이후로` 가 ADR 의 마지막 D 번호를 따라가는가.
//     **같은 자리가 다섯 번 낡았다.** RETIRED 에 D33·D42·D47·D53·D54 세대가 사후 등록돼 있다 —
//     사후 등록은 되살아나는 것만 막고 **다음에 또 낡는 것**은 막지 못한다. 앞을 보게 만든다.
//     사본은 셋이고(ADR 자신·open-questions·CLAUDE.md) 정본은 ADR 의 마지막 `## Dnn` 이다.
if (existsSync(join(ROOT, adrPath))) {
  const adrText = readFileSync(join(ROOT, adrPath), 'utf8')
  // 줄 머리는 `\n` · `\r` 뒤만이다 — `/m` 의 `^` 는 U+2028 · U+2029 뒤에도 맞아 GitHub 이 글로 그리는 `## D85` 를 마지막 결정으로 셌다
  // (P11, 하네스 154zf · 154zj)
  const nums = [...adrText.matchAll(/(?<![^\n\r])## D(\d+)/g)].map((m) => Number(m[1]))
  // 묶음 제목(`## D58–D64`)은 **끝 번호**가 마지막이다.
  for (const m of adrText.matchAll(/(?<![^\n\r])## D\d+[\u2013\u2014-]D(\d+)/g)) nums.push(Number(m[1]))
  if (nums.length) {
    const next = Math.max(...nums) + 1
    for (const p of [adrPath, oqPath, 'CLAUDE.md']) {
      if (!existsSync(join(ROOT, p))) continue
      const { prose } = stripCode(readFileSync(join(ROOT, p), 'utf8'))
      for (const m of prose.matchAll(/D(\d+)\s*이후로/g)) {
        if (Number(m[1]) !== next) {
          fail(`${p} : "D${m[1]} 이후로" 라는데 다음 번호는 D${next} 다 (ADR 의 마지막 + 1)`)
        }
      }
      // 같은 몰의 두 번째 굴. `D47–D53은 … 확정. 임의로 뒤집지 않는다` 처럼 **열거가 일찍 끊기면**
      // 그 뒤의 결정이 `임의로 뒤집지 않는다` 밖에 남는다. 이 모양도 이미 두 번 낡았다 —
      // RETIRED 에 D35–D41 세대가, 2026-09-05 에 D47–D53 세대가 있었다.
      // **문장 안의 가장 큰 D 가 마지막이어야 한다** — 앞의 범위들은 이력이라 그대로 둔다.
      //
      // **줄이 아니라 문단을 본다.** 한 줄만 보면 열거가 접히는 자리에 따라 마지막 D 가
      // 앞줄로 넘어가고, 그러면 걸린 줄에 D 가 하나도 없어 **검사가 조용히 통과한다**
      // (Grok 감사가 지적한 자리다 — 거짓 양성이 아니라 침묵이라 더 나쁘다).
      const CLOSER = '확정. 임의로 뒤집지 않는다'
      for (let at = prose.indexOf(CLOSER); at >= 0; at = prose.indexOf(CLOSER, at + 1)) {
        // 그 문단의 시작까지 거슬러 올라간다 — 빈 줄이나 목록 항목의 머리다.
        const head = Math.max(prose.lastIndexOf('\n\n', at), prose.lastIndexOf('\n- ', at))
        const sentence = prose.slice(head < 0 ? 0 : head, at + CLOSER.length)
        const mentioned = [...sentence.matchAll(/D(\d+)/g)].map((d) => Number(d[1]))
        if (mentioned.length && Math.max(...mentioned) !== next - 1) {
          fail(
            `${p} : "임의로 뒤집지 않는다" 열거가 D${Math.max(...mentioned)} 에서 끊긴다 — ` +
              `마지막은 D${next - 1} 다`
          )
        }
      }
    }
  }
}

// 22. README 두 판의 결정 트리 그림이 SKILL 의 질문을 옮기는가.
//     정본은 SKILL 의 결정 트리(`text` 펜스)이고 그림은 사본이다. 둘 다 코드 펜스 안이라 검사 11(폐기 문구)이
//     보지 못한다 — PR #86 2판(`6002c8d`)의 한국어 그림이 원본의 오기 `없어도` 를 그대로 옮겼고, 원본은 PR #87 이 고쳤다.
//     **대조 범위는 번호 붙은 육각형(`q1{{"1 · `)을 품은 mermaid 펜스 하나다.** 파일 전체를 보면 펜스 밖 주석이나
//     다른 그림의 같은 번호가 섞여 갈라진 그림을 가렸다(리뷰 실측). 그런 펜스가 하나가 아니면 실패다.
//     한국어 그림은 질문을 **글자로** 대조한다. `<br/>` 와 공백은 지운다 — 그림의 줄바꿈은 자유고 낱말은 아니다.
//     영문 그림은 번역이라 글자로 대조할 수 없어 **질문 번호**만 본다. 두 판 모두 펜스 안의 `qN` 노드를 다 센다.
//     **분기와 결과 노드는 보지 않는다.** 그림의 결과는 SKILL 을 줄여 옮긴 것이라 글자로 대조할 수 없다 —
//     `예`·`아니오` 를 뒤집거나 결과 문구를 바꾼 그림은 여기서 걸리지 않는다.
//     모르는 꼴에서 멈춘다 — 원본에서 질문을 못 찾거나, 질문(`N. `)도 들여 쓴 분기도 아닌 줄이 있으면 실패다.
if (existsSync(join(ROOT, skillPath)) && READMES.every((p) => existsSync(join(ROOT, p)))) {
  const skillText = readFileSync(join(ROOT, skillPath), 'utf8').replace(/\r\n/g, '\n')
  const tree = /(?<![^\n\r])## 결정 트리[ \t]*\n+```text\n([\s\S]*?)\n```/.exec(skillText)
  const asked = new Map()
  for (const line of (tree ? tree[1] : '').split('\n')) {
    const m = /^(\d+)\. (.+)$/.exec(line)
    if (m) asked.set(m[1], m[2])
    else if (line.trim() && !/^\s/.test(line)) {
      fail(`${skillPath} : 결정 트리에 모르는 꼴의 줄 "${line}" — 질문은 \`N. \` 으로 쓰고 분기는 들여 쓴다`)
    }
  }
  if (asked.size === 0) {
    fail(`${skillPath} : "## 결정 트리" 의 text 펜스에서 번호 붙은 질문을 찾지 못했다 — 그림과 대조할 원본이 없다`)
  }
  const squash = (s) => s.replace(/<br\s*\/?>/gi, '').replace(/\s+/g, '')
  const byNumber = (keys) => [...keys].sort((a, b) => a - b).join(',')
  for (const [p, literal] of [['README.ko.md', true], ['README.md', false]]) {
    const text = readFileSync(join(ROOT, p), 'utf8').replace(/\r\n/g, '\n')
    const figures = [...text.matchAll(/(?<![^\n\r])```mermaid\n([\s\S]*?)\n```/g)]
      .map((m) => m[1])
      .filter((f) => f.includes('q1{{"1 · '))
    if (figures.length !== 1) {
      fail(`${p} : 결정 트리 그림(번호 붙은 육각형 q1 을 품은 mermaid 펜스)이 ${figures.length}개다 — 하나여야 대조할 수 있다`)
      continue
    }
    const ids = new Set([...figures[0].matchAll(/\bq(\d+)\b/g)].map((m) => m[1]))
    const drawn = new Map()
    for (const [, n, label] of figures[0].matchAll(/\bq(\d+)\{\{"\1 · ([^"]+)"\}\}/g)) {
      if (drawn.has(n) && drawn.get(n) !== label) {
        fail(`${p} : 결정 트리 그림의 q${n} 라벨이 둘이다 — "${drawn.get(n)}" · "${label}"`)
      }
      drawn.set(n, label)
    }
    const want = byNumber(asked.keys())
    if (byNumber(drawn.keys()) !== want || byNumber(ids) !== want) {
      fail(
        `${p} : 결정 트리 그림의 질문 번호 [${byNumber(drawn.keys())}] (노드 [${byNumber(ids)}]) 가 ` +
          `${skillPath} 의 [${want}] 와 다르다 — 정본은 SKILL 이다`
      )
      continue
    }
    if (!literal) continue
    for (const [n, q] of asked) {
      if (squash(drawn.get(n)) !== squash(q)) {
        fail(`${p} : 결정 트리 그림의 ${n}번 질문 "${drawn.get(n)}" 이 ${skillPath} 의 "${q}" 와 다르다 — 정본은 SKILL 이다`)
      }
    }
  }
}

// GitHub 의 헤딩 앵커 — 렌더한 글자를 소문자로 바꾸고, 낱말 문자(Unicode 의 Word: Alphabetic·Mark·Nd·Pc·Join_Control)·
// `-`·공백 밖의 글자를 지우고, 공백을 `-` 로 바꾼다. `\p{L}` 만 보던 판은 Ⓐ 같은 Alphabetic 기호를 지웠다(하네스 127c).
// 이미 쓰인 앵커가 또 나오면 쓰이지 않은 `-1`·`-2`… 를 붙인다 (headingsOf, 하네스 128).
// 2026-12-09 에 GitHub 이 렌더한 이 저장소의 헤딩 460개(.md 열세 개)와 맞춰 봤고 전부 같았다.
// GitHub 은 **렌더한 글자**로 앵커를 만든다. 코드 스팬은 안쪽 글자가 되고 양끝 공백이 하나씩 빠진다(headingText,
// 하네스 127b). 백틱 밖의 `*`·`~`·역슬래시는 어차피 지워지는 글자다. 그 밖에 원문과 렌더 글자가 앵커에서 갈리는 꼴은
// UNMODELED 가 잡는다.
const githubAnchor = (text) =>
  text.toLowerCase().replace(/[^\p{Alphabetic}\p{M}\p{Nd}\p{Pc}\p{Join_Control}\- ]/gu, '').replace(/ /g, '-')
// 절 이름의 **모호성**은 표지를 접은 글로도 본다 — 헤딩 이름과 § 뒤 글을 같은 키로 접는다: 대개 보이지 않는 서식 글자(Cf — ZWSP · ZWJ ·
// 소프트 하이픈 · BOM 따위, 이모지를 잇는 ZWJ 처럼 모양을 바꾸는 것도 있다)와
// 강조 · 코드 표지(`*` `~` `_` 백틱)를 뺀다(역슬래시는 남긴다 — 이스케이프 아닌 `\` 는 글자다). 원문으로만 견주던 동안 `### 문서 검색` 과 `### 문서 검색<ZWSP>` ·
// `### *문서* 검색` 은 GitHub 에서 같은 이름인데 하나에만 맞아 `§문서 검색` 의 모호성이 울지 않았다(#149 4차 리뷰가 남긴 후보 F4).
// **키는 경보만 더하고 절을 찾지 않는다** — 표지를 빼는 것은 렌더의 흉내라 글자로 남는 `~` · `*` 도 뺀다. 키로 찾던 판은
// `## 1~3장` 을 `§13장` 에, `## \*9. x` 를 `§9` 에 맞췄다(#155 1차 Grok Q2 · Q3). 그래서 절은 원문으로 찾고(번호 · 결정 번호도),
// 원문으로 하나가 맞을 때 키로 가장 길게 맞는 절 가운데 그 절이 아닌 것이 있으면 여럿으로 센다. 키로만 맞는 이름은 예전처럼 `그런 절이 없다` 다(헛경보 쪽).
const SECTION_KEY_DROP = /[\p{Cf}*~_`]/u
const SECTION_KEY_DROP_ALL = new RegExp(SECTION_KEY_DROP.source, 'gu')
// **넓은 키**(wide)는 Cf 가 아닌 무시 가능 글자(이체 선택자 U+FE0F · 한글 채움 U+3164 · CGJ U+034F 따위)도 뺀다 — 손으로 고른 목록이 아니라
// Unicode 의 Default_Ignorable_Code_Point 다(F4 가 남긴 틈 H2). 위 키를 넓히지 않고 **따로 두어 둘 중 하나라도 여럿이면 여럿**으로 센다.
// 위 키를 넓히던 #156 1차는 main 의 실패를 통과시켰다 — 헤딩이 무시 가능 글자뿐이면 키가 비어 후보에서 빠지고, 그 글자 뒤 공백은
// trim 에 깎여 § 쪽(깎지 않는다)과 어긋났다(1차 Grok · Claude, 156q · 156r). 위 키는 main 그대로라 경보는 main 의 것을 다 품는다.
// 넓은 키는 앞을 깎지 않는다 — § 쪽 접은 글도 이름 앞 글자를 지운 자리의 공백을 그대로 두기 때문이다(앞 ZWSP 뒤 공백, 156t — main 부터).
const SECTION_WIDE_DROP = /[\p{Cf}\p{Default_Ignorable_Code_Point}*~_`]/u
const SECTION_WIDE_DROP_ALL = new RegExp(SECTION_WIDE_DROP.source, 'gu')
const sectionKey = (text, drop = SECTION_KEY_DROP_ALL) => text.replace(drop, '')
// § 뒤 글은 줄마다 한 번 접고 원문 자리 → 접은 자리 표를 둔다 — § 마다 줄 나머지를 접던 동안 한 줄의 많은 § 에서 제곱 시간이었다(하네스 154x).
function keyedLine(line, drop = SECTION_KEY_DROP) {
  const at = new Int32Array(line.length + 1)
  const parts = []
  let k = 0
  for (let i = 0; i < line.length; ) {
    const ch = String.fromCodePoint(line.codePointAt(i))
    for (let j = 0; j < ch.length; j++) at[i + j] = k
    if (!drop.test(ch)) {
      parts.push(ch)
      k += ch.length
    }
    i += ch.length
  }
  at[line.length] = k
  return { text: parts.join(''), at }
}
function headingText(raw) {
  let out = ''
  let from = 0
  for (const [a, b] of codeSpans(raw)) {
    let n = 0
    while (raw[a + n] === '`') n++
    let body = raw.slice(a + n, b - n)
    if (body.startsWith(' ') && body.endsWith(' ') && body.trim() !== '') body = body.slice(1, -1)
    out += raw.slice(from, a) + body
    from = b
  }
  return out + raw.slice(from)
}
// 코드 스팬 **밖에서** 렌더 글자가 원문과 갈리는 꼴: 링크·참조 링크, 태그·자동 링크, 엔티티, 이모지 약호, `_` 강조.
// `_` 는 낱말 문자 사이(`kb_events`)만 글자로 남는다고 보고 나머지를 다 모르는 꼴로 센다 — 넓게 잡는 쪽이 안전하다
// (모르는 꼴은 그 파일을 가리키는 조각을 울릴 뿐, 통과시키지 않는다).
const UNMODELED = /\]\(|\]\[|<[A-Za-z/!]|&(?:#\d+|#x[0-9a-f]+|[a-z][a-z0-9]*);|:[a-z0-9_+-]+:|(?<![\p{L}\p{N}])_|_(?![\p{L}\p{N}])/iu
const headingCache = new Map()
// ATX 헤딩 한 줄 — `[1]` 은 `#` 줄기, `[2]` 는 글(없으면 undefined). 정규식 `^ {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$` 과
// 같은 답을 걸음으로 낸다 — 그 정규식은 게으른 글이 한 칸씩 늘 때마다 뒤 공백 줄기를 다시 훑어, 글 가운데 긴 공백에서 제곱 시간이었다
// (공백 4만 칸에 3.5초. #130 5차 Claude 리뷰 MINOR, 하네스 154b). 같은 답인지는 옛 정규식과의 차등 대조로 쟀다(#131 본문).
// 글은 `#` 줄기 뒤 공백 줄기 다음부터, 끝 공백 · 닫는 `#` 줄기(글 안에서 앞이 공백일 때만 — 글 머리에서 시작하는 줄기는 글이다,
// `# ##` 의 글은 `##`)와 그 앞 공백 줄기를 뺀 곳까지다.
// 글에 U+2028 · U+2029 가 들어도 헤딩이다 — 옛 정규식의 `.` 가 넘지 못해 헤딩이 아니라고 보던 동안 GitHub 이 그리는 헤딩을 목록에서
// 빼 앞 절을 넓혀, 그 뒤 절을 가리킨 `아래 §X` · `Dnn §X` 가 통과했다(#149 1차 Claude 리뷰 MAJOR-1 — main 부터, 하네스 154zi).
// 낱 `\r` 은 GitHub 에서 줄 끝이라 줄을 거기서 자른다 — `### \r마` 는 빈 헤딩 뒤 문단 `마` 다(#149 2차 리뷰, GitHub 렌더). 그 뒤 글이
// 여는 블록은 게이트가 줄로 보지 않으니, 낱 `\r` 이 든 파일의 앵커 · 절은 headingsOf 가 모르는 꼴로 센다(하네스 154zl)
const atxHeading = (line) => {
  const cr = line.indexOf('\r')
  if (cr >= 0) line = line.slice(0, cr)
  const n = line.length
  const sp = (c) => c === ' ' || c === '\t'
  let k = 0
  while (k < n && line[k] === ' ') k++
  if (k > 3) return null
  let e = k
  while (e < n && line[e] === '#') e++
  if (e === k || e - k > 6) return null
  const level = line.slice(k, e)
  if (e === n) return [line, level, undefined]
  let b = e
  while (b < n && sp(line[b])) b++
  if (b === e) return null
  let t = n
  while (t > b && sp(line[t - 1])) t--
  let end = t
  let c = t
  while (c > b && line[c - 1] === '#') c--
  if (c < t && c > b && sp(line[c - 1])) {
    end = c
    while (end > b && sp(line[end - 1])) end--
  }
  return [line, level, line.slice(b, end)]
}

// 파일의 헤딩 목록·앵커·모르는 꼴. 검사 23(조각)과 24(§ 참조)가 같은 파서를 쓴다.
// front matter 는 건너뛴다 — 닫는 `---` 가 setext 밑줄로 읽히면 안 된다.
function headingsOf(p) {
  if (headingCache.has(p)) return headingCache.get(p)
  const text = readFileSync(join(ROOT, p), 'utf8')
  const lines = text.split('\n').map((l) => l.replace(/\r$/, ''))
  const fm = text.match(FRONT_MATTER)
  const start = fm ? fm[0].split('\n').length : 0
  const { fence, html, para, setext, listCtx } = scanBlocks(lines, start)
  const list = []
  const unknown = []
  // 줄 가운데의 낱 `\r` — GitHub 은 거기서 줄을 끊어 그 뒤에 헤딩을 열 수 있는데 게이트는 `\n` 으로만 줄을 나눈다. 그 파일의 앵커와
  // 절 목록을 믿지 않는다: 조각은 모르는 꼴로, 검사 24 는 확인할 수 없다로 운다(#149 2차 Claude 리뷰 MINOR — `### 나\r## 다` 뒤
  // `### 라` 를 `가` 절의 `아래 §라` 로 셌다, main 부터. 하네스 154zl)
  const lone = lines.some((l) => l.includes('\r'))
  if (lone) unknown.push('(줄 가운데 낱 CR 이 든 파일)')
  const used = new Set()
  const counts = new Map()
  for (let i = start; i < lines.length; i++) {
    if (fence[i]) continue
    const line = lines[i]
    if (html[i] !== 2 && RAW_HEADING_TAG.test(outsideSpans(line).split('\\<').join(''))) unknown.push(line.trim())
    if (html[i]) continue
    const nested = NESTED_PREFIX.exec(line)
    if (
      (nested && opensHtmlBlock(line.slice(nested[0].length))) ||
      // 문단을 잇는 줄은 HTML 블록을 열지 않는다 (129u)
      (listCtx[i] && !para[i] && /^(?: {4,}|\t)/.test(line) && opensHtmlBlock(line.trimStart()))
    ) {
      unknown.push(line.trim())
      continue
    }
    const h = atxHeading(line)
    if (h) {
      // 글은 깎지 않는다 — atxHeading 이 앞뒤 스페이스 · 탭을 이미 뺐고, GitHub 은 그 밖의 공백(NBSP · U+3000 · U+2028)을 글에 남겨
      // 앵커가 `마-` 다. trim 이 그것을 지우던 동안 `## 마 <U+2028>` 의 앵커를 `마` 로 셌다(#149 2차 Claude 리뷰 MAJOR, 하네스 154zm–154zo)
      const raw = h[2] ?? ''
      // U+2028 · U+2029 가 든 글은 앵커를 어림하지 않는다 — 절 경계는 지키되 앵커는 모르는 꼴이다(경보 쪽)
      if (UNMODELED.test(outsideSpans(raw)) || /[\u2028\u2029]/.test(raw)) unknown.push(raw)
      const base = githubAnchor(headingText(raw))
      let anchor = base
      if (used.has(anchor)) {
        let n = counts.get(base) ?? 0
        do anchor = `${base}-${++n}`
        while (used.has(anchor))
        counts.set(base, n)
      }
      used.add(anchor)
      // 절 이름(name)은 앞뒤 공백을 다 깎는다 — 눈에 같은 `문서 검색` 과 `문서 검색<NBSP>` 를 같은 이름으로 세야 `§문서` 의 모호성이 운다.
      // 깎지 않은 raw 로 대조하던 동안 NBSP 끝 헤딩이 후보에서 빠져 둘 중 하나에만 맞았다(#149 3차 Claude 리뷰 MAJOR-1, 하네스 154zp)
      // key · wide 는 sectionKey 로 접은 이름이다 — 위 sectionKey. 절은 name(원문)으로 찾고 key · wide 는 모호성 경보만 더한다.
      const wide = sectionKey(raw.trim(), SECTION_WIDE_DROP_ALL).trimEnd()
      list.push({ level: h[1].length, raw, name: raw.trim(), key: sectionKey(raw).trim(), wide, line: i + 1, anchor })
    } else if (CONTAINED_HEADING.test(line)) {
      unknown.push(line.trim())
    } else if (setext[i]) {
      // setext 헤딩 — 밑줄 위의 문단 전체가 제목이다 (문단·컨테이너 판정은 scanBlocks).
      unknown.push(lines.slice(setext[i] - 1, i).map((l) => l.trim()).join(' '))
    }
  }
  const found = { list, unknown, anchors: used, lone }
  headingCache.set(p, found)
  return found
}

// 23. 링크의 `#조각` 이 그 파일의 헤딩 앵커를 가리키는가 (감사 F045, 2026-12-09).
//     링크는 검사 4 와 같은 linkTargets 로 같은 자리(펜스 안 포함)에서 뽑는다 — 검사 4 가 파일을, 이 검사가 조각을 본다.
//     앵커는 githubAnchor 의 규칙이고 대소문자를 가린다(GitHub 의 앵커는 소문자다). 조각은 퍼센트 인코딩을 풀고 본다.
//     **모르는 꼴에서 멈춘다** — 원문과 렌더 글자가 갈리는 헤딩(UNMODELED)·setext 헤딩·인용 안의 헤딩이 든 파일을
//     가리키는 조각은 실패다. 그 헤딩의 앵커도, 그 뒤 같은 앵커의 `-N` 번호도 셀 수 없다.
//     `.md` 가 아닌 대상의 조각(`#L10` 같은 줄 앵커)도 확인할 수 없어 실패다.
let fragments = 0
for (const p of md) {
  const s = readFileSync(join(ROOT, p), 'utf8')
  for (const dest of [...linkTargets(s), ...linkIndex(s).extra]) {
    const t = dest.trim()
    const at = t.indexOf('#')
    if (at < 0 || /^(https?:|mailto:)/.test(t)) continue
    const target = at === 0 ? p : rel(resolve(ROOT, dirname(p), t.slice(0, at)))
    if (!existsSync(join(ROOT, target))) continue   // 파일이 없으면 검사 4 가 운다
    fragments++
    let frag
    try {
      frag = decodeURIComponent(t.slice(at + 1))
    } catch {
      fail(`${p} : 조각 링크 ${t} — 퍼센트 인코딩을 풀 수 없다`)
      continue
    }
    if (!target.endsWith('.md') || !statSync(join(ROOT, target)).isFile()) {
      fail(`${p} : 조각 링크 ${t} — .md 가 아닌 대상의 조각은 확인할 수 없다`)
      continue
    }
    const h = headingsOf(target)
    if (h.unknown.length) {
      fail(`${p} : 조각 링크 ${t} — ${target} 의 헤딩 "${h.unknown[0]}" 은 앵커를 계산할 줄 모르는 꼴이다`)
      continue
    }
    if (!h.anchors.has(frag)) fail(`${p} : 끊긴 조각 #${frag} — ${target} 의 헤딩 앵커에 없다`)
  }
}

// 24. `§` 참조가 무엇의 절인지 밝히고, 그 절이 있는가 (감사 F045, 2026-12-09).
//     **맨 `§N` 은 기계로 대상을 가릴 수 없다.** ADR 안의 `§9 완료 조건` 열한 곳은 plan.md 의 9절을 뜻했는데
//     ADR 에도 D33 의 `9. 코드 배치` 가 있어, 자기 파일에서 찾는 규칙이었다면 틀린 절에 맞고도 통과했다.
//     그래서 대상을 § 바로 앞에 밝힌다 — 넷 중 하나다:
//       [파일](링크) §X · `파일.md` §X(`저장소:경로.md` 도, 저장소의 .md 중 그 경로로 끝나는 하나) ·
//       Dnn §X(ADR 의 그 결정 헤딩 아래) ·
//       아래 §X(이 줄 뒤의 형제 절과 이 줄이 든 절 자신의 하위 절 — 형제의 하위 절은 남의 절이다, 하네스 137b)
//     바로 앞의 참조에 `·`·`,`·`과`·`와`·`및`·`and` 로 이어 쓴 § 는 앞의 대상을 물려받는다 (`§7·§9`).
//     X 는 절 번호(`N.` 으로 시작하는 헤딩) · 결정 번호(`Dnn` 으로 시작하는 헤딩) · 절 이름(그 제목으로 시작하는 글)이다.
//     절은 원문으로 찾고, 이름의 모호성은 sectionKey 로 접은 글로도 본다 — 위 sectionKey.
//     파일로 밝힌 **절 번호**는 그 파일의 `##` 이하 수준에서만 찾는다 — ADR 의 `### 9.` 는 D33 의 하위 절이라,
//     거기 맞으면 맨 §9 의 모호함이 그대로 돌아온다 (하네스 139). 하위 절은 `Dnn §N` 으로 밝힌다.
//     절 이름은 **앞머리만** 본다 — 조사가 붙어(`§색인의`) 낱말 끝을 가를 수 없다.
//     코드 펜스·코드 스팬 안의 § 는 참조로 세지 않는다. 링크 글 안의 § 는 따로 밝히지 않았으면 그 링크의 대상에서
//     찾는다(하네스 141). 바깥 링크(http·mailto)로 밝힌 § 는 확인할 수 없어 실패다(하네스 141b).
//     **가리지 못하는 것:** `Dnn §N` 의 Dnn 이 라벨일 뿐인 문장, 밝힌 대상이 뜻과 다른 문장. 이 검사는 밝힌 대상에
//     그 절이 있는지를 볼 뿐 그 대상이 맞는지는 모른다.
const DECISION_HEAD = (d) => new RegExp(`^D${d}(?![\\d\\u2013\\u2014-])`)
const NUMBER_HEAD = (n) => new RegExp(`^${n}\\.(?:\\s|$)`)
// 그 절에 맞는 헤딩들. 이름으로 가리킨 절은 **하나에만** 맞아야 한다 — ADR 에는 `조용히 틀리는 자리` 가 `###` 로
// 여럿이라, 하나라도 맞으면 통과시키던 판은 번호의 모호함(하네스 139)을 이름으로 다시 들였다 (2026-12-09 재리뷰, 139b).
// 이름은 **가장 길게** 맞는 헤딩만 남긴다 — `## 문서` 가 `### 문서 검색` 의 앞머리여도 `§문서 검색` 은 뒤엣것이다(139c).
const longest = (hits, by = 'name') => hits.filter((h) => h[by].length === Math.max(...hits.map((x) => x[by].length)))
const sectionMatches = (heads, op) =>
  op.kind === 'dec' ? heads.filter((h) => DECISION_HEAD(op.n).test(h.name))
    : op.kind === 'num' ? heads.filter((h) => NUMBER_HEAD(op.n).test(h.name))
      : nameMatches(heads, op)
function nameMatches(heads, op) {
  const raw = longest(heads.filter((h) => h.name && op.rest.startsWith(h.name)))
  if (raw.length !== 1) return raw
  // 키로 맞은 것은 **키 길이**로 가장 긴 것을 고른다 — 원문 길이로 고르던 동안 `### **API**` 가 `### API 키` 를 이겨 `§API 키` 가
  // 헛경보였고, `§*문서* 검색` · `§문서 검색<ZWSP>` 는 경보를 놓쳤다(#155 2차 Claude MINOR-1, 156k–156m)
  // 넓은 키(wide)도 같은 방식으로 따로 고르고 합친다 — 둘 중 하나라도 그 절이 아닌 것을 찾으면 여럿이다(위 SECTION_WIDE_DROP).
  const keyedBy = (key, line, from) => longest(heads.filter((h) => h[key] && line.startsWith(h[key], from)), key)
  const keyed = [...keyedBy('key', op.keyLine, op.keyFrom), ...keyedBy('wide', op.wideLine, op.wideFrom)]
  return keyed.some((h) => h !== raw[0]) ? [...new Set([...raw, ...keyed])] : raw
}
// § 와, GitHub 이 § 로 렌더하는 엔티티 — 숫자 엔티티는 앞의 0 과 x 의 대소문자를 가리지 않는다 (하네스 138b·138c).
// 역슬래시로 이스케이프한 엔티티는 글자다 (138d).
const SECTION_MARK = /§|&(?:sect|#0*167|#[xX]0*[aA]7);/g
const subtreeOf = (list, i) => {
  const out = []
  for (let j = i + 1; j < list.length && list[j].level > list[i].level; j++) out.push(list[j])
  return out
}
// § 앞 글(left)의 끝에서 거꾸로 읽는 세 꼴 — 옛 정규식 `\`(?:[A-Za-z][\w-]*:)?([^\`\s:]+\.md)\`[ \t]*$` · `(?:^|[^\w])D(\d+)[ \t]*$` ·
// `아래[ \t]*$` 와 같은 답이다. 끝에 걸린 정규식은 § 마다 left 의 처음부터 다시 훑어 한 줄의 많은 § 에서 제곱 시간이었다(하네스 154x).
// 거꾸로 읽는 걸음은 § 마다 겹치지 않는 구간만 밟는다 — 끝 공백 · 번호 걸음은 § 를 넘지 못하고(§ 는 공백 · 숫자가 아니다), 이름 걸음은
// § 를 넘지만 이 § 앞 닫는 백틱에서 시작해 그 앞 첫 백틱에서 멈춘다(§ 마다 닫는 백틱이 다르다). 접두 걸음([\w-])도 백틱을 넘지 못한다
const endOf = (left) => {
  let t = left.length
  while (t > 0 && (left[t - 1] === ' ' || left[t - 1] === '\t')) t--
  return t
}
const WORDISH = /[\w-]/
// `` `plan.md` `` · `` `doc:plan.md` `` 의 파일 이름(접두는 `[A-Za-z][\w-]*:`) — 여는 백틱은 닫는 백틱 앞 첫 백틱이다(이름 · 접두에 백틱이 없다)
function mdSpanBefore(left) {
  const close = endOf(left) - 1
  if (close < 0 || left[close] !== '`') return null
  let k = close
  while (k > 0 && left[k - 1] !== '`' && left[k - 1] !== ':' && !/\s/.test(left[k - 1])) k--
  const name = left.slice(k, close)
  if (name.length < 4 || !name.endsWith('.md')) return null
  if (left[k - 1] === '`') return name
  if (left[k - 1] !== ':') return null
  let s = k - 1
  while (s > 0 && WORDISH.test(left[s - 1])) s--
  return s > 0 && s < k - 1 && left[s - 1] === '`' && /[A-Za-z]/.test(left[s]) ? name : null
}
// `D30 ` 의 번호 — D 앞은 줄 머리이거나 낱말 글자(\w)가 아니다
function decisionBefore(left) {
  const t = endOf(left)
  let d = t
  while (d > 0 && left[d - 1] >= '0' && left[d - 1] <= '9') d--
  if (d === t || d === 0 || left[d - 1] !== 'D') return null
  return d - 1 === 0 || !/\w/.test(left[d - 2]) ? left.slice(d, t) : null
}
// 이름으로 가리킨 절의 글 끝 — 옛 `rest.split(/[\s—·,.()|]/)[0]` 과 같은 답이다(rest 는 from 부터의 줄). split 은 § 마다 줄 끝까지 조각을
// 만들었고, 첫 끊는 글자를 찾는 걸음도 끊는 글자가 없는 줄에서는 § 마다 줄 끝까지 간다 — 이름이 맞는 절로 풀리면 문구 없이 통과하는 채로
// 제곱 시간이었다(PR #146 2차 Claude 리뷰). 묻는 자리는 줄 안에서 줄 끝 쪽으로만 가므로(자리가 늘기만 한다) 찾은 자리를 다음 물음에도
// 쓴다: 앞 물음의 자리와 그 끊는 글자 사이에는 끊는 글자가 없다 (하네스 154x). **남긴 것**: 그런 줄에서 이름이 풀리지 않으면 실패 문구가
// § 마다 줄 끝까지의 이름을 실어 출력이 제곱이다(main 부터, PR #146 3차 Claude 리뷰 — 출력을 바꾸지 않는 이 고침의 범위 밖)
const NAME_BREAK = /[\s—·,.()|]/g
function nameEnds(line) {
  let brk = -1
  return (from) => {
    if (brk < from) {
      NAME_BREAK.lastIndex = from
      const m = NAME_BREAK.exec(line)
      brk = m ? m.index : line.length
    }
    return brk
  }
}
const belowBefore = (left) => {
  const t = endOf(left)
  return t >= 2 && left[t - 2] === '아' && left[t - 1] === '래'
}
// 이 자리를 품은 코드 스팬(holes)이 있는가 — 구간을 시작 순으로 놓고 앞 구간들의 가장 먼 끝과 견준다(이분 찾기). 구간마다 다
// 견주던 `some` 은 § 마다 파일의 스팬을 다 밟았다 (하네스 154x)
function insideHoles(holes) {
  const sorted = [...holes].sort((x, y) => x[0] - y[0])
  const reach = []
  for (const [, b] of sorted) reach.push(Math.max(reach.at(-1) ?? -Infinity, b))
  return (pos) => {
    let lo = 0
    let hi = sorted.length
    while (lo < hi) {
      const mid = (lo + hi) >> 1
      if (sorted[mid][0] < pos) lo = mid + 1
      else hi = mid
    }
    return lo > 0 && reach[lo - 1] > pos
  }
}
// 이 자리를 품은 가장 안쪽 링크(여는 자리가 가장 뒤 — 같으면 색인 순서의 첫 링크) — 옛 `links.reduce` 와 같은 답이다. 묻는 자리는 파일
// 안에서 뒤로만 가므로, 여는 자리가 지난 링크를 차례로 쌓고 닫는 자리가 지난 것을 위에서 버린다. 버린 링크는 뒤 자리에서도 품지 못하고,
// 남은 맨 위가 품는 링크 가운데 여는 자리가 가장 뒤다. § 마다 모든 링크를 다 밟던 동안 제곱 시간이었다 (하네스 154x)
function innermostLinks(links) {
  const order = links.map((l, k) => [l, k]).sort((x, y) => x[0].opener - y[0].opener || y[1] - x[1]).map(([l]) => l)
  const stack = []
  let next = 0
  return (pos) => {
    while (next < order.length && order[next].opener < pos) stack.push(order[next++])
    while (stack.length && stack.at(-1).closer <= pos) stack.pop()
    return stack.at(-1) ?? null
  }
}
const bareRefs = []
const unresolvedRefs = []
let sectionRefs = 0
for (const p of md) {
  const text = readFileSync(join(ROOT, p), 'utf8')
  const raw = text.split('\n')
  const starts = []
  raw.reduce((o, l) => (starts.push(o), o + l.length + 1), 0)
  const lines = raw.map((l) => l.replace(/\r$/, ''))
  // 첫 낱 CR 부터는 펜스 판정을 믿지 않는다 — GitHub 은 낱 CR 에서 줄을 끊어 `\`\`\`` CR `[plan](plan.md) §999` 의 앞을 닫는 펜스로,
  // 뒤를 문단으로 그리는데 게이트는 그 줄을 펜스 안으로 보아 § 를 건너뛰었다(#149 3차 Claude 리뷰 MINOR-1 — main 부터, 하네스 154zq)
  const crAt = lines.findIndex((l) => l.includes('\r'))
  const fenced = fencedLines(lines).map((f, k) => f && !(crAt >= 0 && k >= crAt))
  const idx = linkIndex(text)
  // 문단 머리의 참조 정의 줄을 뗀 판에서도 펜스·코드일 때만 건너뛴다 — GitHub 은 정의를 떼어 내 뒤 `===` 를 밑줄로 받지 않고 그 뒤
  // 들여 쓴 줄을 문단으로 그린다. 받던 동안 `[^ x]: plan.md` / `===` / `    §1` 의 § 가 초록이었다 (linkIndex 의 읽기 B)
  const fencedB = idx.lead.includes(true)
    ? fencedLines(lines.map((l, k) => (idx.lead[k] ? CONTAINER_MARKS.exec(l)[0] : l))).map((f, k) => f && !(crAt >= 0 && k >= crAt))
    : fenced
  const inHole = insideHoles(idx.holes)
  const innermostAt = innermostLinks(idx.links)
  lines.forEach((line, i) => {
    if ((fenced[i] && fencedB[i]) || !line.match(SECTION_MARK)) return
    let prev = null
    const nameEnd = nameEnds(line)
    let keyed = null
    let wided = null
    for (const { index: at, 0: mark } of line.matchAll(SECTION_MARK)) {
      // 개체 참조는 앞 백슬래시가 홀수 개일 때만 글자 그대로다 — `\\&sect;` 는 백슬래시 하나와 § 로 그려진다 (GitHub 렌더)
      // 백슬래시는 뒤에서 센다 — 정규식 `\\*$` 는 줄기의 자리마다 끝까지 다시 훑어 긴 백슬래시 줄기에서 제곱 시간이었다(하네스 154c)
      if (mark !== '§') {
        let bs = at
        while (bs > 0 && line[bs - 1] === '\\') bs--
        if ((at - bs) % 2 === 1) continue
      }
      // 코드 스팬 안의 § 는 참조가 아니다 — 링크 색인과 같은 스팬(줄을 건너는 것도)을 쓴다 (146u)
      const pos = starts[i] + at
      if (inHole(pos)) continue
      const where = `${p}:${i + 1}`
      const left = line.slice(0, at)
      const rest = line.slice(at + mark.length)
      // 링크 글 안의 § 는 그 링크(가장 안쪽)의 대상에서 찾는다 — 대괄호가 든 링크 글도(146m)
      // 흉내로 이은 줄(approx)을 건너는 링크로는 밝히지 않는다 — 맨 § 로 운다(main 과 같다, scanBlocks 의 approx)
      // 가장 안쪽 링크가 확실하지 않으면(sure 거짓) 바깥 링크로 넘어가지 않고 맨 § 로 운다 — 넘어가던 동안 안쪽 링크의 sure 를 낮추자
      // `[가 </a> [바 §7 사](https://e.com x) 다](plan.md)` 의 § 를 바깥 plan.md 로 밝혀 초록이었다 (2026-12-14 #122 7차 리뷰 — main 은
      // 안쪽 링크의 바깥 문서로 운다). 이렇게 하면 밝히는 § 는 main 이 같은 링크로 밝히던 것을 넘지 않는다
      const innermost = innermostAt(pos)
      const inLinkText = innermost && innermost.sure ? innermost : null
      const num = /^(D?)(\d+)/.exec(rest)
      if (!num && !keyed) {
        keyed = keyedLine(line)
        wided = keyedLine(line, SECTION_WIDE_DROP)
      }
      const op = num
        ? { kind: num[1] ? 'dec' : 'num', n: num[2], text: num[0], end: at + mark.length + num[0].length }
        : {
            kind: 'name',
            rest,
            keyLine: keyed.text,
            keyFrom: keyed.at[at + mark.length],
            wideLine: wided.text,
            wideFrom: wided.at[at + mark.length],
            text: rest.slice(0, nameEnd(at + mark.length) - (at + mark.length)) || rest.slice(0, 12),
            end: null,
          }
      let m
      let qual = null
      const linkQual = (target) => {
        const t = target.trim()
        if (/^(https?:|mailto:)/.test(t)) return { external: t }
        const path = t.split('#')[0]
        return { file: path ? rel(resolve(ROOT, dirname(p), path)) : p }
      }
      // 그 `]` 가 링크 색인의 확실한(sure) 닫는 자리일 때만 링크다 — 검사 4 의 판정에서 approx 줄을 건너는 링크를 뺀 것.
      // 아니면 아래 갈래를 지나 맨 § 로 운다 (146l82). 확실하지 않은 링크의 닫는 자리 바로 뒤면 그 링크를 품은 바깥 링크로도 밝히지
      // 않는다 — 가장 안쪽 링크와 같은 까닭이다(바깥으로 넘어가면 sure 를 낮춘 링크 뒤의 § 를 바깥 대상으로 밝힌다, 2026-12-14 #122 8차 Grok)
      if ((m = linkBefore(left)) && idx.closers.has(starts[i] + m.index)) {
        if (idx.sureClosers.has(starts[i] + m.index)) qual = linkQual(m[1])
      } else if ((m = mdSpanBefore(left))) {
        const cands = md.filter((q) => q === m || q.endsWith('/' + m))
        qual = cands.length === 1 ? { file: cands[0] } : { missing: m, count: cands.length }
      } else if ((m = decisionBefore(left))) {
        qual = { dec: m }
      } else if (belowBefore(left)) {
        qual = { below: true }
      } else if (prev && /^[ \t]*(?:·|,|과|와|및|and)[ \t]*$/.test(line.slice(prev.end, at))) {
        qual = prev.qual
      } else if (inLinkText) {
        qual = linkQual(inLinkText.dest)
      }
      prev = null
      if (!qual) {
        bareRefs.push(`${where} : 무엇의 절인지 밝히지 않은 §${op.text} — 앞에 [파일](링크) · \`파일.md\` · Dnn · 아래 중 하나를 둔다`)
        continue
      }
      // 대상을 밝혔으면 **확인하기 전에** 이어 쓴 § 에 물려준다. 확인에서 빠지는 자리(파일이 없다·바깥 문서다)에서
      // 물려주지 않던 동안 `[adr](없는 파일) §D21·§D25` 의 §D25 가 맨 § 로 울었다 — 이제 앞의 것과 같은 까닭으로 운다 (2026-12-11 실측).
      if (op.end) prev = { qual, end: op.end }
      if (qual.missing) {
        unresolvedRefs.push(`${where} : \`${qual.missing}\` §${op.text} — 그 이름의 .md 를 하나로 찾지 못했다 (${qual.count}개)`)
        continue
      }
      if (qual.external) {
        unresolvedRefs.push(`${where} : §${op.text} — 바깥 문서 ${qual.external} 의 절은 확인할 수 없다`)
        continue
      }
      let heads
      let place
      if (qual.dec) {
        // ADR 이 없으면 검사 25 가 한 줄로 운다. 여기서 읽으면 ENOENT 로 게이트가 멈춰 모아 둔 실패를 전부 삼켰다 (2026-12-11 실측).
        if (!adrRendered) continue
        if (headingsOf(adrPath).lone) {
          unresolvedRefs.push(`${where} : D${qual.dec} §${op.text} — ADR 에 낱 CR 이 있어 절을 확인할 수 없다`)
          continue
        }
        const adrHeads = headingsOf(adrPath).list
        const top = adrHeads.findIndex((h) => DECISION_HEAD(qual.dec).test(h.name))
        if (top < 0) {
          unresolvedRefs.push(`${where} : D${qual.dec} §${op.text} — ADR 에 D${qual.dec} 절이 없다`)
          continue
        }
        heads = subtreeOf(adrHeads, top)
        place = `ADR D${qual.dec} 에`
      } else if (qual.below) {
        // 이 줄 뒤의 형제 절(같은 수준)과, 첫 형제가 나오기 전까지 이 줄이 든 절 자신의 하위 절.
        if (headingsOf(p).lone) {
          unresolvedRefs.push(`${where} : 아래 §${op.text} — 이 파일에 낱 CR 이 있어 절을 확인할 수 없다`)
          continue
        }
        const list = headingsOf(p).list
        const level = list.filter((h) => h.line <= i + 1).at(-1)?.level ?? 0
        heads = []
        let own = true
        for (const h of list) {
          if (h.line <= i + 1) continue
          if (h.level < level) break
          if (h.level === level) own = false
          if (h.level === level || own) heads.push(h)
        }
        place = '이 줄 뒤 같은 절 안에'
      } else {
        // 링크의 파일이 없으면 여기서도 운다. 검사 4 에 맡기고 건너뛰던 동안, 그때 검사 4 가 보지 못하던 링크
        // (링크 글에 대괄호가 든 `[a [b]](없는 파일)`)로 밝힌 § 는 아무도 확인하지 않아 초록이었다 (2026-12-11 리뷰 전 실측, 하네스 141e).
        // 검사 4 가 linkTargets 로 그 꼴을 보게 된 뒤로는 둘이 같이 운다 — 이 갈래는 검사 24 가 자기 대상을 스스로 확인하는 자리다.
        if (!existsSync(join(ROOT, qual.file))) {
          unresolvedRefs.push(`${where} : §${op.text} — 링크의 파일 ${qual.file} 가 없다`)
          continue
        }
        if (!qual.file.endsWith('.md') || !statSync(join(ROOT, qual.file)).isFile()) {
          unresolvedRefs.push(`${where} : §${op.text} — ${qual.file} 은 .md 파일이 아니다`)
          continue
        }
        if (headingsOf(qual.file).lone) {
          unresolvedRefs.push(`${where} : §${op.text} — ${qual.file} 에 낱 CR 이 있어 절을 확인할 수 없다`)
          continue
        }
        heads = headingsOf(qual.file).list
        if (op.kind === 'num') heads = heads.filter((h) => h.level <= 2)
        place = `${qual.file} 에`
      }
      sectionRefs++
      const hits = sectionMatches(heads, op)
      if (!hits.length) {
        unresolvedRefs.push(`${where} : ${qual.below ? '아래 ' : ''}§${op.text} — ${place} 그런 절이 없다`)
      } else if (op.kind === 'name' && hits.length > 1) {
        unresolvedRefs.push(
          `${where} : §${op.text} — ${place} 그 이름으로 시작하는 절이 여럿이다 (${hits.length}개) — 결정 안의 절이면 Dnn 으로 밝힌다`
        )
      }
    }
  })
}
for (const b of bareRefs) fail(b)
for (const u of unresolvedRefs) fail(u)

// 25. 존재하지 않는 D 번호를 가리키는 참조가 없는가 — 검사 7 의 D 판이다.
//     `(D99)` 처럼 허공을 가리키는 인용이 통과했다 — 검사 24 는 `Dnn §N` 의 절만 보고, 검사 21 은 사본(ADR·open-questions·
//     CLAUDE.md)의 `Dnn 이후로` 와 확정 열거만 본다.
//     결정의 정본은 ADR 이다 — 렌더되는 `## Dnn` 제목, 묶음 제목(`## D58–D64`)의 범위 전부, 그리고 첫 `## D` 제목 **앞**
//     결정 표의 첫 칸 `| Dnn |`. 그 표는 제목 없는 결정(D1–D15)만 든다 — 제목 번호대(가장 작은 제목 번호부터)의 행은 실패다.
//     선택지 표의 행은 결정이 아니다 — 거기나 결정 표에 `| D81 |` 을 더하면 없는 D81 의 인용이 통과했다.
//     제목은 검사 19 의 렌더 본문에서 0 열만 읽는다(대시는 검사 21 과 같다) — 펜스·주석 속 `## D81` 이 결정을 만들어
//     통과했다 (2026-12-11 리뷰 실측). 검사 21 은 날 글을 보므로 날 글과 렌더 본문의 결정 제목을 줄마다 맞춘다.
//     결정은 구간으로 담는다 — 펼쳐 담던 동안 `## D16–D200000` 같은 오기에 게이트가 스택을 넘쳐 멈췄다 (같은 실측).
//     번호가 1 부터 끊기지 않는지도 본다 (검사 7 과 같다).
//     대상은 폐기 문구 검사와 같은 `textish` 이고 **날 글**을 본다 — 코드 스팬·펜스 안의 인용도 인용이다 (검사 7 과 같다).
//     예외는 다음 번호를 말하는 `Dnn 이후로` 뿐이다. 앞의 0 은 값에 들지 않는다 — `D08` 은 D8 이다 (검사 7 의 Q 와 같다).
//     **있는 결정의 낡은 `Dnn 이후로` 는 보지 않는다** — `D30 이후로 바뀐 것` 처럼 이력으로도 쓰는 말이라 사본 밖에서는 가릴 수 없다.
let decisionRefs = 0
let decisionMax = 0
// ADR 이 없으면 이 한 줄이 운다 — 검사 24 는 `Dnn §` 를 건너뛰고 이 줄에 맡긴다(하네스 08r). 조용히 건너뛰지 않는다.
if (!adrRendered) fail(`${adrPath} 가 없다 — 결정 번호를 대조할 수 없다.`)
else {
  const heads = []
  let firstHead = -1
  // 날 글과 렌더 본문의 0 열 결정 제목을 줄마다 맞춘다 — 검사 21 은 날 글을 보므로 갈라지면 두 검사가 다른 ADR 을 본다.
  // 날 글에만 있으면(펜스·HTML 블록·주석 안) 다음 번호만 대조해서는 최댓값을 움직이지 않는 `## D5–D3` 이 조용히 지나갔고
  // (2026-12-11 Grok 재판정), 렌더 본문에만 있으면(주석을 지운 자리에 붙은 `-->## D81`, 렌더로는 문단의 이음 줄이다)
  // 없는 D81 이 결정이 되어 사본의 `D81 이후로` 가 낡은 채 초록이었다 (2026-12-11 리뷰 실측).
  // 번호 뒤에 낱말 경계를 둔다 — `## D81a` 는 결정 제목이 아니다(검사 19 와 같다, 같은 리뷰).
  const DECISION_HEADING = /^## D(\d+)(?:[\u2013\u2014-]D(\d+))?\b/
  readFileSync(join(ROOT, adrPath), 'utf8').split('\n').forEach((line, i) => {
    const raw = DECISION_HEADING.exec(line.replace(/\r$/, ''))
    const shown = DECISION_HEADING.exec(adrRendered[i] ?? '')
    if (raw && shown?.[0] !== raw[0]) {
      fail(
        shown
          ? `${adrPath}:${i + 1} : 날 글의 "${raw[0]}" 이 렌더 본문에서는 "${shown[0]}" 이다(제목 안의 주석) — 결정 제목에 주석을 넣지 않는다.`
          : `${adrPath}:${i + 1} : "${raw[0]}" 이 렌더되지 않는다(펜스·HTML 블록·주석 안) — 결정 제목은 렌더돼야 한다.`,
      )
    } else if (shown && !raw) {
      fail(`${adrPath}:${i + 1} : "${shown[0]}" 은 날 글에서 제목이 아니다(주석을 지운 자리에 붙은 줄) — 결정 제목은 줄 머리에 둔다.`)
    }
  })
  adrRendered.forEach((line, i) => {
    const m = DECISION_HEADING.exec(line)
    if (!m) return
    if (firstHead < 0) firstHead = i
    const [from, to] = [Number(m[1]), Number(m[2] ?? m[1])]
    if (from < 1) fail(`${adrPath} : 결정 제목 "${m[0]}" — 결정 번호는 D1 부터다.`)
    else if (to < from) fail(`${adrPath} : 묶음 제목 "${m[0]}" 의 범위가 거꾸로다.`)
    else heads.push([from, to])
  })
  const headLow = heads.reduce((x, [a]) => Math.min(x, a), Infinity)
  const nextByHeading = heads.reduce((x, [, b]) => Math.max(x, b), 0) + 1
  const spans = [...heads]
  for (const line of firstHead < 0 ? adrRendered : adrRendered.slice(0, firstHead)) {
    const m = /^\| *D(\d+) *\|/.exec(line)
    if (!m) continue
    const n = Number(m[1])
    // `| D0 |` 은 연속 검사(1 부터)에도 걸리지 않고 결정이 되어 `(D0)` 인용이 통과했다 (2026-12-11 리뷰 실측).
    if (n < 1) fail(`${adrPath} : 결정 표의 D${n} — 결정 번호는 D1 부터다.`)
    else if (n >= headLow) fail(`${adrPath} : 결정 표의 D${n} 은 제목이 맡는 번호(D${headLow} 부터)다 — 결정 표는 제목 없는 결정만 든다.`)
    else spans.push([n, n])
  }
  if (spans.length === 0) fail(`${adrPath} : 결정(D 번호)을 하나도 찾지 못했다.`)
  else {
    decisionMax = spans.reduce((x, [, b]) => Math.max(x, b), 0)
    let covered = 0
    for (const [a, b] of [...spans].sort((x, y) => x[0] - y[0])) {
      if (a > covered + 1) fail(`${adrPath} : D${covered + 1} 이 빠져 결정 번호가 연속되지 않는다.`)
      covered = Math.max(covered, b)
    }
    const decided = (n) => spans.some(([a, b]) => a <= n && n <= b)
    for (const p of textish) {
      for (const m of readFileSync(join(ROOT, p), 'utf8').matchAll(/\bD(\d+)\b(\s*이후로)?/g)) {
        const n = Number(m[1])
        decisionRefs++
        if (decided(n) || (m[2] && n === nextByHeading)) continue
        fail(`${p} : 존재하지 않는 D${n} 을 참조한다 (${adrPath} 의 결정은 D1..D${decisionMax}).`)
      }
    }
  }
}

// 26. `열린 Q 는 …` 이라는 현재형이 open-questions.md 의 열린 집합과 맞는가 — 검사 21 의 Q 판이다.
//     CLAUDE.md 의 두 문장이 Q 가 열리고 닫힐 때마다 낡았고, 폐기 문구로 등록했다가 빼기를 되풀이했다
//     (2026-12-10 하루에 등록 · 뺌 · 다시 등록). 사후 등록은 다음에 또 낡는 것을 막지 못한다. 앞을 보게 만든다.
//     열린 집합 = 정의된 Q(검사 7 과 같은 `**Qnn.`) − 해결된 Q(Q 게이트와 같은 덩어리 안의 `해결 →`).
//     **정해진 두 꼴만 본다.** 산문에서 주장을 읽어 내는 검사는 거짓 양성 부류다 — #125 의 앞선 두 판이 과거형 · 조사 ·
//     맺음 꼴을 어림으로 가르다가 판마다 새 헛경보와 거짓 초록을 냈다. 다른 꼴로 쓴 현재 상태는 읽는 감사의 몫이다.
//     - 방아쇠: 주제 조사가 붙은 `열린 Q 는`·`열린 질문은`·`열린 항목은`. 문장은 그 뒤 첫 `다`(한글 바로 뒤, 뒤에 한글이 없는 것)까지다.
//     - 빈 꼴: 몸이 꼭 `(지금 )(다시 )(하나도 )없다` 또는 `…없습니다` — 열린 Q 가 없어야 한다.
//     - 목록 꼴: `… Q1·Q2 둘이다`(가운뎃점 앞뒤 공백 허용) · `… Q48 하나입니다` — 번호 앞의 글은 쉼표 · 마침표 · `없` · 다른 번호를
//       품지 않는다(`Q47 과 Q48`·`Q44–Q47` 은 꼴 밖이다). 수와 집합이 맞아야 한다.
//     읽기 전에 접는다: 낱 CR · HTML 주석 · 링크는 글만 · 강조 표시 · 공백(NBSP 포함) · 방아쇠 안의 줄 나눔(인용 표지 포함).
//     HTML 주석은 `<!--` 부터 첫 `-->` 까지로 걷는다 — GitHub 의 주석 범위와는 문단 경계와 `<!-->` · `--!>` 같은 HTML 의 닫힘 꼴에서
//     갈릴 수 있다(HTML 블록 안에서 닫히지 않은 주석은 검사 27 이 실패시킨다). 저장소 문서에 `<!--` 가 없는 동안(2026-12-16 실측)
//     이 차이는 닿지 않는다.
//     대상은 모든 `.md` 의 코드를 걷은 글이다 — 코드 스팬 안은 인용이라 보지 않는다(폐기 문구와 같다).
//     **닻:** CLAUDE.md 의 두 문장이 정해진 꼴을 벗어나면 이 검사가 조용히 비게 된다(검사 9 의 `0 === 0` 과 같다).
//     그래서 CLAUDE.md 에서는 방아쇠에 걸린 문장이 **모두** 정해진 꼴이어야 하고, 그런 문장이 하나도 없어도 실패다.
//     `하나 이상` 만 보던 판은 둘째 문장이 꼴 밖의 거짓으로 바뀌어도, 둘 다 바뀐 자리에 HTML 주석 속 문장이 있어도 통과했다
//     (#125 3차 리뷰 실측, Grok 재판정 ACCEPT). CLAUDE.md 에 예시를 적으려면 코드 스팬에 넣는다.
{
  const oqText = existsSync(join(ROOT, oqPath)) ? readFileSync(join(ROOT, oqPath), 'utf8') : ''
  const openQs = new Set([...oqText.matchAll(/\*\*Q(\d+)\./g)].map((m) => Number(m[1])))
  for (const block of oqText.split(/(?=\*\*Q\d+\.)/)) {
    const head = /^\*\*Q(\d+)\./.exec(block)
    if (head && block.includes('해결 →')) openQs.delete(Number(head[1]))
  }
  const openList = [...openQs].sort((a, b) => a - b)
  const said = openList.length ? openList.map((n) => `Q${n}`).join('·') : '없다'
  const COUNT = ['하나', '둘', '셋', '넷', '다섯', '여섯', '일곱', '여덟', '아홉', '열']
  const GAP = '(?:[ \\t]|\\n[ \\t]*(?:>[ \\t]*)*)+'
  const TRIGGER = new RegExp(`열린${GAP}(?:Q|질문|항목)(?:${GAP})?(?:은|는)(?![가-힣])`, 'g')
  const HEAD = /^열린 (?:Q|질문|항목) ?(?:은|는) /
  const offForm = (p, s) =>
    fail(
      `${p} : "${s}" — CLAUDE.md 의 열린 Q 현재형은 정해진 꼴("열린 Q 는 없다" · "열린 Q 는 … Q48 하나다")로 쓴다. ` +
        '현재형이 아닌 예시라면 코드 스팬에 넣는다.',
    )
  const EMPTY = /^(?:지금 )?(?:다시 )?(?:하나도 )?(?:없다|없습니다)$/
  const LIST = /^((?:(?![,.;]|없|Q\d).)*?)(Q\d+(?: ?[·ㆍ] ?Q\d+)*) ([가-힣]+?)(?:이)?(?:다|입니다)$/
  // 주석(`<!-- … -->`)을 줄바꿈만 남긴 공백으로 — 옛 `.replace(/<!--[\s\S]*?-->/g, …)` 와 같은 답이다. 그 정규식은 닫히지 않은 `<!--`
  // 마다 글 끝까지 다시 훑어 제곱 시간이었다(하네스 154y). 한 `<!--` 뒤에 `-->` 가 없으면 그 뒤 `<!--` 에도 없다 — 거기서 멈춘다
  const blankComments = (s) => {
    let out = ''
    let from = 0
    for (let a = s.indexOf('<!--'); a >= 0; a = s.indexOf('<!--', from)) {
      const z = s.indexOf('-->', a + 4)
      if (z < 0) break
      out += s.slice(from, a) + s.slice(a, z + 3).replace(/[^\n]/g, ' ')
      from = z + 3
    }
    return out + s.slice(from)
  }
  let anchored = 0
  for (const p of md) {
    const prose = stripInlineLinks(blankComments(stripCode(readFileSync(join(ROOT, p), 'utf8')).prose.replace(/\r/g, '')))
      .replace(/[*_]/g, '')
      .replace(/[ \t\u00a0]+/g, ' ')
    for (const m of prose.matchAll(TRIGGER)) {
      const rest = prose.slice(m.index, m.index + 400)
      const end = /(?<=[가-힣])다(?![가-힣])/.exec(rest)
      if (!end || /\n[ \t>]*\n/.test(rest.slice(0, end.index))) {
        if (p === 'CLAUDE.md') offForm(p, rest.split('\n')[0].trim())
        continue
      }
      const s = rest.slice(0, end.index + 1).replace(/\n[ \t]*(?:>[ \t]*)*/g, ' ').replace(/\s+/g, ' ').trim()
      const body = s.replace(HEAD, '')
      if (EMPTY.test(body)) {
        if (p === 'CLAUDE.md') anchored++
        if (openList.length) fail(`${p} : "${s}" — 열린 Q 가 없다는데 ${oqPath} 의 열린 Q: ${said}.`)
        continue
      }
      const list = LIST.exec(body)
      const n = list ? COUNT.indexOf(list[3]) + 1 : 0
      if (n === 0) {
        if (p === 'CLAUDE.md') offForm(p, s)
        continue
      }
      if (p === 'CLAUDE.md') anchored++
      const ids = [...list[2].matchAll(/Q(\d+)/g)].map((q) => Number(q[1]))
      const sorted = [...new Set(ids)].sort((a, b) => a - b)
      if (sorted.length !== ids.length) fail(`${p} : "${s}" — 같은 Q 를 두 번 적었다.`)
      else if (n !== ids.length) fail(`${p} : "${s}" — 적은 Q 는 ${ids.length}개, 센 수는 "${list[3]}".`)
      else if (sorted.join() !== openList.join()) fail(`${p} : "${s}" — ${oqPath} 의 열린 Q: ${said}.`)
    }
  }
  if (existsSync(join(ROOT, 'CLAUDE.md')) && anchored === 0) {
    fail(
      'CLAUDE.md : 정해진 꼴("열린 Q 는 없다" · "열린 Q 는 … Q48 하나다")의 열린 Q 현재형이 하나도 없다 — ' +
        '꼴을 벗어나면 검사 26 이 그 문장을 보지 못한다.',
    )
  }
}

// 29. `.md` 에 낱 CR(뒤에 LF 가 없는 CR — 줄 가운데든 파일 끝이든)이 없는가.
//     GitHub 은 낱 CR 에서 줄을 끊는데 게이트는 LF 로만 줄을 나눈다. 여러 검사(예컨대 8 · 10 · 11 · 14 · 20 · 23 · 24 · 26 · 27 · 28)와
//     링크 색인이 저마다 낱 CR 을 따로 다뤄 왔고, 그중 몇 길(링크 색인 · stripCode)은 아직 낱 CR 을 줄 끝으로 보지 않는다 (#149 리뷰가 남긴 후보).
//     파일 단위로 막으면 그 길들이 저장소의 실제 파일에서 낱 CR 을 만날 일이 없다. 다른 검사의 낱 CR 처리는 이중 방어로 둔다
//     (Grok 판정 A). 줄 끝은 LF 나 CRLF 로 맞춘다 — CRLF 작업 트리는 이 검사에 걸리지 않는다.
const hasLoneCr = (text) => text.replace(/\r\n/g, '').includes('\r')
for (const p of md) {
  const text = readFileSync(join(ROOT, p), 'utf8')
  if (hasLoneCr(text)) {
    fail(`${p} : 낱 CR(뒤에 LF 가 없는 CR)이 있다 — GitHub 은 거기서 줄을 끊고 게이트는 LF 로만 나눈다. 줄 끝을 LF 나 CRLF 로 맞춘다 (검사 29)`)
  }
}

console.log(`색인 대상 ${indexed.length}개`)
for (const p of indexed) console.log(`  ${p}`)
console.log(`제외 확인   ${MUST_EXCLUDE.join(', ')}`)
// D30 이 "다음 후보" 로 적어 둔 것: **D9 경로 안인데 먹지 않은 파일**을 사유와 함께 보인다.
// ingest 쪽에는 이미 있다 (`skipped[]`). 게이트에도 두어 두 벌이
// 갈라지지 않게 한다 — 여기는 실패가 아니라 출력이다. 무엇이 빠졌는지 사람이 보는 자리다.
// 사유는 ingest 와 같은 넷이다 — `not-md`·`symlink`·`not-regular`·`submodule` (D30 · D70 · D88). 하나라도 빠지면
// "같은 사실을 보인다" 는 주장이 거짓이 된다. `.md` 가 아닌 비정규 파일은 확장자 판정 그대로 `not-md` 다.
// 링크는 `이름 + '/'` 도 본다 — 최상위 `docs`·`adr` 자체가 링크면 `docs/` 접두에 걸리지 않아
// 조용히 빠졌다 (D30 §1, 2026-09-26).
// **이 줄이 지워져도 종료 코드는 0 이다.** 그래서 하네스가 출력까지 본다 (케이스 50·51·72·73).
const inD9 = (p) => INCLUDE.some((f) => f(p))
const excluded = [
  ...all.filter((p) => inD9(p) && !p.endsWith('.md')).map((p) => `${p} (not-md)`),
  ...irregular.map(rel).filter(inD9).map((p) => `${p} (${p.endsWith('.md') ? 'not-regular' : 'not-md'})`),
  ...symlinked.map(rel).filter((p) => inD9(p) || inD9(p + '/')).map((p) => `${p} (symlink)`),
  ...submodules.map(rel).filter((p) => inD9(p) || inD9(p + '/')).map((p) => `${p} (submodule)`),
].sort()
console.log(excluded.length ? `색인 제외   ${excluded.join(', ')}` : '색인 제외   없다')
console.log(`FM 없음     ${readmes.join(', ')}`)
console.log(`doc_type    ${JSON.stringify(seen.doc_type)}`)
console.log(`status      ${JSON.stringify(seen.status)}`)
console.log(`상대 링크   ${links}개`)
console.log(`조각 링크   ${fragments}개 · § 참조 ${sectionRefs}개`)
console.log(`결정 참조   ${decisionRefs}개 (${decisionMax ? `D1..D${decisionMax}` : '결정 없음'})`)
console.log(`비밀 검사   ${secretSource}`)

if (problems.length) {
  console.error(`\n실패 ${problems.length}건:`)
  for (const p of problems) console.error(`  - ${p}`)
  process.exit(1)
}
console.log('\n배치 검증 통과')

---
title: Sillok 명세
doc_type: other
status: current
module: null
---

# Sillok 명세

상위: [plan.md](plan.md) · [README](../README.md)

작업 순서·진행 상태·v1 완료 조건은 여기서 관리하지 않는다 — [plan.md](plan.md) §7·§9가 소유한다.

> 이 문서가 정본으로 갖는 것은 **문제·목표, 세 층 구조, 비목표·명시적으로 미룸, 은유**다 ([문서 지도](conventions.md#문서-지도)) —
> 무엇을 문제로 보고 무엇을 목표·비목표·미룸으로 꼽으며 층을 어떻게 나누는가. **꼽힌 항목이 ADR 이 정한 값이면 `Dnn` 을 달지 않았어도 그 값은 사본이다.**
> 그 밖의 값도 사본이다 — 다르면 지도에서 그 값을 소유한 문서가, 소유자가 없으면 [plan.md](plan.md)나
> [adr/0001-v1-stack-decisions.md](../adr/0001-v1-stack-decisions.md)가 이긴다.

## 문제

프로젝트 문서와 성공·실패 이력이 레포 안에 같이 쌓이면:

1. 현재 규칙과 과거 사건이 한 파일에서 섞인다.
2. AI가 큰 문서를 통째로 읽어 토큰을 쓰고 중간을 놓친다.
3. 횟수·재발·기간 통계를 글에서 뽑을 수 없다.

## 한 문장 정의

현재 문서는 Git에, 성공·실패 이력은 Postgres에 두고, AI는 MCP로 필요한 행만 읽게 하여 위키를 로그로 만들지 않는 지식 원장.

## 목표

- Git에는 *지금 무엇이 맞는가*만 남긴다.
- Postgres에는 *언제 무엇이 일어났는가*와, Git 문서의 검색용 인덱스를 남긴다.
- AI는 DB를 통째로 보지 않는다. 도구가 반환한 조각만 본다.
- 사람은 프로젝트별 **건수**를 `GET /v1/status`로 본다. 문서 목록 API는 v1에 없다 (D58).
  웹 UI도 v1 이후다 (D12).
- 적재량이 늘어도 질의당 토큰은 거의 고정된다.

## 비목표 (v1)

- 범용 RAG SaaS 를 만들지 않는다.
- SCAManager 또는 다른 품질 게이트를 이 안에 넣지 않는다.
- 전사 검색(슬랙, 드라이브, 위키 SaaS)을 대체하지 않는다.
- 공개 라이브러리 문서 서비스(Context7류)를 대체하지 않는다.
- 지식그래프, LangGraph 멀티에이전트를 전제로 하지 않는다.
- AI가 Git에 문서를 직접 커밋하지 않는다. `save_doc`는 제안만 (D3).

## 은유

조선왕조실록.  
일기는 매일 쌓이고, 실록은 가려 남긴다.  
Sillok의 이벤트 테이블이 기사 원장이고, Git 문서가 편찬된 현재본이다.

## 세 층

```text
[1] PostgreSQL + pgvector
      kb_documents, kb_chunks, kb_events, 로그

[2] Knowledge Service
      검색 / 저장 / 통계 / 색인
      DB를 만지는 유일한 문

[3] 출구
      MCP  — AI의 손
      Skill — skills/sillok-storage/SKILL.md (판단 기준)
      UI    — v1은 JSON 현황 API (같은 Service)
```

**`DB를 만지는 유일한 문`의 단위는 [2]의 함수이지 HTTP가 아니다 (D19).**
사람용 UI는 HTTP만 호출하고, MCP 도구는 [2] 함수를 인프로세스로 부른다 (D45·D46).
CLI `sillok ingest`도 같은 앱의 [2] 함수를 인프로세스로 호출한다. 금지되는 것은 CLI가 자기 SQL 계층을 갖는 것이다.
계약 전문은 [service-and-mcp.md](service-and-mcp.md), 결정은 [adr/0001](../adr/0001-v1-stack-decisions.md) §D19.

Plugin은 출구가 아니라 MCP와 Skill을 한 번에 까는 포장이다. Claude Code 것 하나만 둔다 (D97).

n8n은 색인·배치 보조로 쓸 수 있으나 v1에서는 만들지 않는다 ([ADR](../adr/0001-v1-stack-decisions.md#나중에-바꿔도-되는-것-v1-비범위)). AI 질의의 본체가 아니다.

## 저장 원칙

무엇이 문서가 되고 무엇이 이벤트가 되는가는 [skills/sillok-storage/SKILL.md](skills/sillok-storage/SKILL.md)의
결정 트리가 소유한다 — 여기에 요약을 두지 않는다.

## 토큰 전제

적재 ≠ 활용.

- 한 질의에 모델이 보는 양은 top-k 청크 + 이벤트 요약이다.
- 통계 질문은 집계 숫자만 반환한다.
- “관련 문서 전부”를 기본 반환하면 Sillok이 아니다 — 그 금지의 정본은 [plan.md](plan.md) §10이다.

## 명시적으로 미룸

자동 승격(D11), 다중 조직 권한, 다른 IDE의 Plugin, GitHub App, 복잡한 대시보드, PDF/스캔 ingest.

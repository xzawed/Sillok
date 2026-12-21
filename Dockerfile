# Sillok api (D13 의 두 서비스 중 하나, plan.md §7 3단계에서 붙었다)
#
# D18: CPython 3.12, uv. 이미지도 로컬도 3.12 다.

# 다단계다. runtime 이 제품 이미지이고 test 는 거기에 uv · tests/ · dev 의존성을 더한 것이다.
# **compose 의 api 는 target: runtime 을 명시해야 한다** (D22) — build 는 마지막 스테이지를 기본으로 쓴다.
# 맨 아래 default 가 runtime 을 그대로 이어 지금은 빠뜨려도 안전하지만, 그 안전은 스테이지 순서 하나에 기댄다.
# D18 (2026-09-27): 입력은 digest 로 고정한다. 태그는 사람이 읽으라고 남긴다 — 받는 것은 digest 가 정한다.
# 올리는 법은 판을 올리는 PR 하나에서 digest 를 바꾸고 다시 구워 증거를 내는 것이다. tests/test_image.py 가 모양을 잠근다.
FROM python:3.12-slim@sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f AS runtime

# PYTHONUTF8: cli 가 stdout 을 UTF-8 로 고정하지만 그 전에 죽는 경우까지 덮는다.
# PATH: plan.md §9 의 판정 명령이 `compose exec api sillok ingest` 다. 이것이 없으면
# 그 줄이 `executable file not found` 로 죽는다 (2026-09-02 실측). runtime 에는 uv 가 없다 — `uv run` 은 test 스테이지에서만 돈다.
# UV_NO_CACHE: 굽는 때의 uv 캐시가 runtime 이미지에 66 MB 로 구워지고 있었다.
# UV_COMPILE_BYTECODE: compose 의 api 는 읽기 전용 루트라 .pyc 를 쓰지 못한다 — 굽는 때 미리 만든다 (D18).
ENV PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    UV_COMPILE_BYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# D88 — ingest · get_file · save_doc 이 git 을 부른다. OS 패키지도 판을 고정한다: 베이스 이미지가 구워진 그날의 Debian snapshot
# (베이스의 debian.sources 주석이 적은 시각)에서 정확한 판을 받는다 — snapshot 은 지워지지 않아 같은 입력이 같은 이미지다.
# `/workspace` 는 호스트의 소유자로 마운트된다 — git 이 남의 저장소를 거절하지 않게 시스템 설정으로 건다. 코드는 걸지 않는다 (D88).
RUN printf '%s\n' \
      'Types: deb' \
      'URIs: http://snapshot.debian.org/archive/debian/20260918T000000Z' \
      'Suites: trixie trixie-updates' \
      'Components: main' \
      'Signed-By: /usr/share/keyrings/debian-archive-keyring.pgp' \
      '' \
      'Types: deb' \
      'URIs: http://snapshot.debian.org/archive/debian-security/20260918T000000Z' \
      'Suites: trixie-security' \
      'Components: main' \
      'Signed-By: /usr/share/keyrings/debian-archive-keyring.pgp' \
      > /etc/apt/sources.list.d/debian.sources \
 && apt-get -o Acquire::Check-Valid-Until=false update \
 && apt-get install -y --no-install-recommends git=1:2.47.3-0+deb13u1 \
 && rm -rf /var/lib/apt/lists/* \
 && git config --system --add safe.directory /workspace

# 의존성 레이어를 소스와 분리한다. src 는 패키지 빌드에 필요해서 함께 온다.
COPY pyproject.toml uv.lock ./
COPY src ./src
# uv 는 굽는 때만 마운트로 빌려 쓴다 — 제품 이미지에 남기지 않는다. 복사해 두던 동안 runtime 이 아무도 부르지 않는 uv · uvx 를
# 실었다(2026-12-18 감사 P3). test 스테이지는 아래에서 같은 digest 를 복사해 온다 (D18).
RUN --mount=type=bind,from=ghcr.io/astral-sh/uv:0.12.13@sha256:b485bd65cc2cf1c9a93b3554012c9c3778cf7b1b5fd3d3096ce9e1226c97e1e6,source=/uv,target=/bin/uv \
    uv sync --frozen --no-dev
# 앱 자신은 편집 설치라 UV_COMPILE_BYTECODE 가 닿지 않는다 — /app/src 의 .pyc 도 여기서 굽는다 (D18).
RUN python -m compileall -q src

# D17 러너가 읽는다. DDL 정본은 docs/data-model.md 다.
COPY migrations ./migrations

# serve 는 bind 전에 마이그레이션을 돌린다 (D17). host/port 는 환경변수 (D16).
# uv 를 거치지 않는다 — PATH 에 가상환경이 있고, compose 의 api 는 읽기 전용 루트다 (D18).
# USER 는 여기 두지 않는다. test 스테이지가 물려받아 uv sync 가 실패한다(실측) — compose 가 정한다.
CMD ["sillok", "serve"]


# D22: 커밋된 구성에서 DB 검사를 돌리는 스테이지.
# 내부 네트워크로 db:5432 에 붙으므로 5432 를 호스트에 게시할 필요가 없다.
FROM runtime AS test

# runtime 에는 uv 가 없다 — 테스트가 쓰는 uv 는 여기서 같은 digest 로 복사해 온다 (D18).
COPY --from=ghcr.io/astral-sh/uv:0.12.13@sha256:b485bd65cc2cf1c9a93b3554012c9c3778cf7b1b5fd3d3096ce9e1226c97e1e6 /uv /uvx /bin/
COPY tests ./tests
RUN uv sync --frozen

CMD ["uv", "run", "--no-sync", "pytest", "-q"]


# 마지막 스테이지를 다시 runtime 으로 돌려놓는다.
# docker build 는 --target 이 없으면 **마지막** 스테이지를 만든다. test 로 끝내면
# `docker build .` 한 줄이 pytest 를 실은 이미지를 뱉는다 — compose 를 거치지 않는 경로다.
# compose 의 api 는 target: runtime 을 명시하므로 여기에 기대지 않지만,
# 기본값이 안전한 쪽이어야 한다.
FROM runtime AS default

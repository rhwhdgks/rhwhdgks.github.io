#!/usr/bin/env bash
# 로컬 PC(국내 회선)에서 KOFIA 공고만 수집해 public/data/kofia.json을 갱신하고 main에 푸시한다.
# GitHub Actions 서버에서는 KOFIA 접속이 막혀(2026-11-27~), 자동 수집은 이 파일을 읽는다(KOFIA_FROM_FILE=1).
# 작업 전용 클론(기본 ~/.local/share/careerradar/kofia-runner)에서만 동작하므로 개발용 작업 폴더는 건드리지 않는다.
set -euo pipefail

REPO_URL="https://github.com/rhwhdgks/rhwhdgks.github.io.git"
RUNNER_DIR="${CAREERRADAR_KOFIA_REPO:-$HOME/.local/share/careerradar/kofia-runner}"
LOCK_FILE="${XDG_RUNTIME_DIR:-/tmp}/careerradar-kofia.lock"

exec 9>"$LOCK_FILE"
if ! flock -n 9; then
  echo "이미 실행 중입니다."
  exit 0
fi

if [ ! -d "$RUNNER_DIR/.git" ]; then
  mkdir -p "$(dirname "$RUNNER_DIR")"
  git clone -q "$REPO_URL" "$RUNNER_DIR"
fi
cd "$RUNNER_DIR"

# 전용 클론이라 항상 원격 main 기준으로 맞춘 뒤 수집
git fetch -q origin main
git reset -q --hard origin/main

if ! python3 scripts/crawler.py --kofia-only; then
  echo "KOFIA 수집 실패: kofia.json을 올리지 않습니다."
  exit 1
fi

git add public/data/kofia.json
if git diff --cached --quiet; then
  echo "변경 없음"
  exit 0
fi
git commit -q -m "chore(data): update KOFIA postings from local PC [skip ci]"

for attempt in 1 2 3; do
  if git push -q origin HEAD:main; then
    echo "푸시 완료"
    exit 0
  fi
  sleep 5
  git pull -q --rebase origin main
done
echo "푸시 실패"
exit 1

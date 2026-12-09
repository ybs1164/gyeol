#!/usr/bin/env bash
# 5×5 제한 없는 1장 시작 학습 한 묶음: 판 가운데 갈색 1장 → 초록부터 정규 진행(범위 제한 없음)으로 자가대국 학습.
# 범위 제한을 없애면 선후공 유불리가 어떻게 되는지 보는 실험이다. 배포 모델·매일 밤 학습 회차와 따로 돈다. 모델을 배포하지 않는다.
# gyeol-opening.service 가 gyeol-train 계정, 가장 낮은 CPU 우선순위로 실행하고, 매일 밤 회차가 시작되면 멈춘다.
# 2026-12-09 까지의 2장 배치 탐색 학습(facing-free-start)은 $DATA/opening 에 그대로 남아 있다.
set -euo pipefail
REPO=${REPO:-/opt/gyeol-training/repo}
DATA=${DATA:-/var/lib/gyeol-training}
VENV=${VENV:-/opt/gyeol-training/venv}
HOURS=${OPENING_HOURS:-3}                 # 한 번 실행에서 학습할 시간(회차 경계에서 끝남; 회차가 약 3시간이라 묶음당 1회차)
GAMES=${OPENING_GAMES:-100}               # 회차당 자가대국 수
SIMS=${OPENING_SIMS:-100}                 # 수당 MCTS
ARENA=${OPENING_ARENA:-40}                # 이전 모델과 비교 대국 수
HISTORY=${OPENING_HISTORY:-3}             # 학습에 쓰는 최근 자가대국 회차 수(21×21 판은 7×7보다 학습이 약 9배 느려 10에서 줄임)
KEEP=${OPENING_KEEP:-10}                  # 남길 후보·채택 체크포인트 수

export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TQDM_DISABLE=1
py="$VENV/bin/python"
run="$DATA/open-board/run"
log() { echo "[$(date -u +%FT%TZ)] $*"; }
cd "$REPO/gyeol_ai"

if [[ ! -f $run/best.pth.tar ]]; then
  # 처음 한 번만: 지금 학습 기준 체크포인트(배포 모델)의 7×7 가중치를 21×21 판으로 옮겨 시작
  log "initialize from $DATA/model/best.pth.tar"
  "$py" facing-open/main.py --checkpoint "$run" --init-from "$DATA/model/best.pth.tar" --init-only
fi

log "train ${HOURS}h: ${GAMES} games x ${SIMS} sims, history ${HISTORY}, arena ${ARENA}"
"$py" facing-open/main.py --checkpoint "$run" --hours "$HOURS" --games "$GAMES" --sims "$SIMS" \
  --history "$HISTORY" --arena-games "$ARENA" --threads 1

log "report"
"$py" facing-open/report_training.py --checkpoint "$run" --out "$DATA/open-board/report"

# 회차마다 쌓이는 후보(candidate_*)·채택(checkpoint_*) 파일은 최근 것만 남긴다. best.pth.tar 는 그대로.
for pattern in 'candidate_*.pth.tar' 'checkpoint_*.pth.tar'; do
  find "$run" -maxdepth 1 -name "$pattern" -printf '%T@ %p\n' | sort -rn | tail -n +$((KEEP + 1)) | cut -d' ' -f2- | xargs -r rm -f
done
log "done"

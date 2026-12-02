#!/usr/bin/env bash
# 1장 시작 배치 탐색 학습 한 묶음: 초록 1장 → 갈색이 두 번째 타일 위치·방향 선택 → 정규 진행으로 자가대국 학습.
# 어떤 2장 배치가 선후공 유불리가 가장 적은지 찾는 실험이다. 배포 모델·매일 밤 학습 회차와 따로 돈다. 모델을 배포하지 않는다.
# gyeol-opening.service 가 gyeol-train 계정, 가장 낮은 CPU 우선순위로 실행하고, 매일 밤 회차가 시작되면 멈춘다.
set -euo pipefail
REPO=${REPO:-/opt/gyeol-training/repo}
DATA=${DATA:-/var/lib/gyeol-training}
VENV=${VENV:-/opt/gyeol-training/venv}
HOURS=${OPENING_HOURS:-3}                 # 한 번 실행에서 학습할 시간(회차 경계에서 끝남)
GAMES=${OPENING_GAMES:-100}               # 회차당 자가대국 수(서버에서 판당 약 8초)
SIMS=${OPENING_SIMS:-100}                 # 수당 MCTS
SETUP_EXPLORE=${OPENING_SETUP_EXPLORE:-0.25}  # 갈색 두 번째 타일을 무작위로 놓는 대국 비율(모든 배치의 가치를 배우게)
ARENA=${OPENING_ARENA:-40}                # 이전 모델과 비교 대국 수(판당 약 10초)
KEEP=${OPENING_KEEP:-10}                  # 남길 후보·채택 체크포인트 수

export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TQDM_DISABLE=1
py="$VENV/bin/python"
run="$DATA/opening/run"
log() { echo "[$(date -u +%FT%TZ)] $*"; }
cd "$REPO/gyeol_ai"

if [[ ! -f $run/best.pth.tar ]]; then
  # 처음 한 번만: 지금 학습 기준 체크포인트(배포 모델)에서 정규 수·가치를 물려받고 배치 정책은 균등에서 시작
  log "initialize from $DATA/model/best.pth.tar"
  "$py" facing-free-start/main.py --checkpoint "$run" --init-from "$DATA/model/best.pth.tar" --init-only
fi

log "train ${HOURS}h: ${GAMES} games x ${SIMS} sims, random layout share ${SETUP_EXPLORE}, arena ${ARENA}"
"$py" facing-free-start/main.py --checkpoint "$run" --hours "$HOURS" --games "$GAMES" --sims "$SIMS" \
  --setup-explore "$SETUP_EXPLORE" --arena-games "$ARENA" --threads 1

log "report"
"$py" facing-free-start/report_training.py --checkpoint "$run" --out "$DATA/opening/report"

# 회차마다 쌓이는 후보(candidate_*)·채택(checkpoint_*) 파일은 최근 것만 남긴다. best.pth.tar 는 그대로.
for pattern in 'candidate_*.pth.tar' 'checkpoint_*.pth.tar'; do
  find "$run" -maxdepth 1 -name "$pattern" -printf '%T@ %p\n' | sort -rn | tail -n +$((KEEP + 1)) | cut -d' ' -f2- | xargs -r rm -f
done
log "done"

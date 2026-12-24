#!/usr/bin/env bash
# 5×5 제한 없는 학습 한 묶음: 판 가운데 갈색(백) 1장에서 초록(흑, 선공)부터, 총 29장으로 자가대국 학습.
# 선후공 유불리가 50%에 가까운 시작 배치·총 장수를 찾는 실험이다. 배포 모델·매일 밤 학습 회차와 따로 돈다. 모델을 배포하지 않는다.
# gyeol-opening.service 가 gyeol-train 계정, 가장 낮은 CPU 우선순위로 실행하고, 매일 밤 회차가 시작되면 멈춘다.
# 2026-12-09 까지의 2장 배치 탐색 학습(facing-free-start)은 $DATA/opening 에,
# 2026-12-24 까지의 갈색 1장·총 25장 학습은 $DATA/open-board 에 그대로 남아 있다.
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
export GYEOL_START=${OPENING_START:-one-brown} GYEOL_TOTAL_TILES=${OPENING_TOTAL:-29}
base="$DATA/open-board-$GYEOL_START-$GYEOL_TOTAL_TILES"  # 규칙마다 폴더를 나눠 기록이 섞이지 않게 한다
run="$base/run"
source_model="$DATA/open-board/run/best.pth.tar"
log() { echo "[$(date -u +%FT%TZ)] $*"; }
cd "$REPO/gyeol_ai"

if [[ ! -f $run/best.pth.tar ]]; then
  # 처음 한 번만: 갈색 1장·총 25장으로 학습한 21×21 모델의 가중치에서 시작(자가대국 기록은 가져오지 않는다)
  log "initialize $GYEOL_START/$GYEOL_TOTAL_TILES from $source_model"
  "$py" facing-open/main.py --checkpoint "$run" --init-from-open "$source_model" --init-only
fi

log "train $GYEOL_START, $GYEOL_TOTAL_TILES tiles, ${HOURS}h: ${GAMES} games x ${SIMS} sims, history ${HISTORY}, arena ${ARENA}"
"$py" facing-open/main.py --checkpoint "$run" --hours "$HOURS" --games "$GAMES" --sims "$SIMS" \
  --history "$HISTORY" --arena-games "$ARENA" --threads 1

log "report"
"$py" facing-open/report_training.py --checkpoint "$run" --out "$base/report"

# 회차마다 쌓이는 후보(candidate_*)·채택(checkpoint_*) 파일은 최근 것만 남긴다. best.pth.tar 는 그대로.
for pattern in 'candidate_*.pth.tar' 'checkpoint_*.pth.tar'; do
  find "$run" -maxdepth 1 -name "$pattern" -printf '%T@ %p\n' | sort -rn | tail -n +$((KEEP + 1)) | cut -d' ' -f2- | xargs -r rm -f
done
log "done"

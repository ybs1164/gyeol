# Facing open board

5×5 범위 제한을 없앤 facing 규칙 실험이다. 초록이 먼저 둔다(첫 수는 상대 타일을 돌려야 하므로 시작 타일은 갈색). 마주보기 놓기·포획·패스·종료는 정식 규칙과 같다. 시작 배치와 총 장수는 환경 변수로 고른다.

| 변수 | 기본값 | 서버(2026-12-24부터) |
|---|---|---|
| `GYEOL_START` | `one-brown`: 판 가운데 갈색 1장. `pinwheel`: 갈색 4장, 2×2(↑→ / ←↓) | `one-brown` |
| `GYEOL_TOTAL_TILES` | 25 | 29 |

보고서는 선공(초록, +1)을 **흑**, 후공(갈색, −1)을 **백**으로 적는다.

학습 폴더의 `initialization.json`에 규칙이 남고, 다른 규칙으로는 이어 학습하거나 보고서를 만들 수 없다. 다른 규칙으로 새로 시작할 때는 `--init-from-open <best.pth.tar>`로 기존 21×21 모델의 가중치를 가져온다.

- 판은 21×21이고 묶음은 한 방향으로 19칸까지 커질 수 있다. 이것은 규칙이 아니라 기술적 상한이다(정렬 뒤 바깥 한 칸이 비어 있어야 모든 타일 옆에 놓을 수 있다). 무작위 수로는 2,000판 중 12칸을 넘지 않았지만, 100회 탐색 자가대국은 줄처럼 길게 뻗어 15×15(상한 13)에서 12판 중 4판이 상한에 닿았고, 21×21에서는 18판 중 최대 18칸이었다. 어떤 대국도 담을 27×27은 7×7보다 학습이 약 15배 느려 서버에 맞지 않는다. 기록과 보고서가 상한에 닿은 판수를 센다.
- 판 크기는 `open_game.py`가 프로세스 시작 시 환경 변수 `GYEOL_BOARD_N`·`GYEOL_LIMIT`으로 `gyeol.GyeolLogic`에 넘긴다. 그래서 `open_game`을 `gyeol`·`facing`보다 먼저 import해야 한다. 이 변수가 없으면 정식 7×7·5×5다.
- 행동은 칸 441개 × 16 + 패스 = 7,057개. 신경망 구조는 facing과 같다.
- 정식 facing 체크포인트(7×7)에서 시작하면 합성곱·정책·패스 가중치는 그대로 쓰고, 가치·마진 헤드의 칸별 가중치는 21×21의 가운데 7×7에 두고 바깥은 0으로 둔다. 판 가장자리 밖이 0 패딩에서 빈 칸으로 바뀌므로 5×5 안 국면에서도 예측이 원래 모델과 같지는 않다(가치 상관 약 0.5). 출발점일 뿐이다.

## 학습

```powershell
python facing-open/main.py --checkpoint facing-open/temp --init-from facing/temp/best.pth.tar --init-only
python facing-open/main.py --checkpoint facing-open/temp --hours 3 --games 100 --sims 100 --history 3 --arena-games 40
python facing-open/report_training.py --checkpoint facing-open/temp --out facing-open/report
```

- `games.jsonl`: 자가대국마다 결과(초록 관점), 타일 차, 수·패스 수, 최대 범위(`extent`), 상한 도달 여부(`at_limit`), 수순.
- `--seed`: 생략하면 실행마다 새 seed를 뽑아 기록한다. 고정하면 재시작할 때 같은 모델이 같은 대국을 반복한다(2026-12-12~23 서버에서 실제로 일어나 학습이 멈췄다).
- `--history`: 학습에 쓰는 최근 자가대국 회차 수(기본 10). 21×21은 학습이 7×7보다 약 9배 느려 서버에서는 3을 쓴다.
- `report_training.py`: 수순이 같은 중복 기록을 뺀 최근 자가대국 흑(선공) 승률·95% 구간·타일 차·범위 분포, 500판 단위 추이, 시작 판과 첫 수 3종(대칭 제외)의 신경망 가치·정책. 학습 폴더는 읽기만 한다.

서버 운영은 [`gyeol-app/deploy/learning/README.md`](../../gyeol-app/deploy/learning/README.md#55-제한-없는-1장-시작-학습-gyeol-opening).

## 검증

```powershell
python facing-open/test_facing_open.py
```

시작 판과 첫 수 12개(대칭 제외 3종), 바람개비·총 29장 규칙, 5칸을 넘는 줄, 기술적 상한, 대칭, 가중치 옮기기, 초기화·한 회차 학습·기록 재생·보고서를 검사한다.

# 🎄 시험 망한 공대생의 크리스마스 트리

학점이 장식으로 걸린 트리 주위를 산타가 돌다가, `F` 시험지를 선물하고 갑니다.
Python과 pygame-ce로 그린 30초 무한 반복 애니메이션입니다.

<p align="center">
  <img src="assets/snapshot_p0_780.png" alt="미리보기" width="360">
</p>

## 실행 방법

Python 3.10 이상이 필요합니다. (macOS, Windows의 Python 3.14에서 확인)

초록색 **Code → Download ZIP**으로 내려받아 압축을 풀고, 그 폴더에서 터미널을 엽니다.

**Windows**

```
python -m pip install -r requirements.txt
python tree.py
```

**macOS / Linux**

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python tree.py
```

Ubuntu 등에서 가상환경 생성이 안 되면 `sudo apt install python3-venv`를 먼저 실행하세요.

> `pygame`이 이미 설치되어 있다면 `pygame-ce`와 충돌할 수 있습니다. 위처럼 가상환경을 쓰거나 `pygame`을 먼저 삭제하세요.

## 조작법

| 키 | 기능 |
|---|---|
| Space | 일시정지 / 재개 |
| ← → | 0.5초 이동 |
| R | 처음으로 |
| S | 현재 화면을 PNG로 저장 |
| H | FPS / 시간 표시 |
| P | 소품 켜기/끄기 |
| U | 트리 음영 켜기/끄기 |
| G | 안내선 켜기/끄기 |
| Q, Esc | 종료 |

키가 반응하지 않으면 입력기를 영문으로 바꿔 주세요.

## 추가 옵션

| 명령 | 기능 |
|---|---|
| `python tree.py --scale 0.5` | 창 크기 조절 |
| `python tree.py --snapshot 0.3,0.78 --out-dir shots` | 원하는 시점(0~1)을 이미지로 저장 |
| `python tree.py --export tree.mp4` | 영상으로 저장 (ffmpeg 필요) |
| `python tree.py --self-test` | 글꼴·투명도 자체 진단 |

ffmpeg 설치: macOS `brew install ffmpeg`, Windows `winget install Gyan.FFmpeg`

## 글꼴

어느 운영체제에서나 같은 글꼴로 보이도록 [D2Coding](https://github.com/naver/d2-coding-font)을 `fonts` 폴더에 함께 담았습니다. D2Coding은 NAVER의 글꼴이며 SIL Open Font License를 따릅니다(`fonts/OFL.txt`).

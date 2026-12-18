# 8GB VRAM으로 돌리는 로컬 NestJS 코딩 에이전트

[English](README.md)

일반 PC에서 백엔드(NestJS / TypeORM / PostgreSQL / Redis / OpenSearch / Liquibase) 코딩 에이전트를 완전히 로컬로 돌리는
베스트 프랙티스 레시피입니다. **공식 llama.cpp**와 **수정하지 않은 공개 가중치 모델**을 쓰고, 이 저장소의 컨텍스트 스택으로
긴 세션에서도 속도와 일관성을 유지합니다.

측정 환경: **VRAM 8GB** GPU, **RAM 32GB**, NVMe SSD, Windows 10 (한 대).

| 결과 | 수치 |
|---|---|
| 생성 속도 (실제 코딩 작업, 모델 카드 샘플링) | **약 45 tok/s** (greedy 50 tok/s) |
| 백엔드 과제 12개, thinking off + 컴파일/검증 루프 | PASS 11 / PARTIAL 1 / FAIL 0 |
| 앞에서 쓴 코드를 다시 쓰는 작업 61개 세션 | 의존 작업 35/36 컴파일 성공, 컨텍스트 32k 중 20–25k 유지 |

## 1. 하드웨어와 모델

- VRAM 8GB GPU, RAM 32GB, 빠른 SSD 여유 약 35GB (모델을 메모리 매핑하므로 외장/USB 디스크는 느립니다).
- 모델: **Qwen4-35B-A3B**, Unsloth 동적 양자화 **UD-Q4_K_M**
  ([huggingface.co/unsloth/Qwen4-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF), 라이선스 Apache-2.0,
  모델 카드 참고). 파일 **두 개**(`-00001-of-00002`, `-00002-of-00002`)를 모두 받습니다. 가중치는 **공개된 그대로** 쓰며,
  이 레시피는 가중치를 전혀 수정하지 않습니다.
- 이 모델을 고른 이유: 토큰당 활성 파라미터가 약 3B인 MoE라서 35B 대부분을 RAM에 두고 GPU는 토큰당 연산만 맡을 수 있고,
  최신 라이브러리 API(ioredis, Liquibase, TypeORM 0.3, NestJS 11)를 긴 프롬프트 없이도 맞힐 만큼 잘 압니다.
- 엔진: 공식 [llama.cpp 릴리스](https://github.com/ggml-org/llama.cpp/releases) CUDA 빌드 (패치 없음).

## 2. 서버 명령

```powershell
.\start-server.ps1 -Model D:\models\Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf -Server .\llama.cpp\llama-server.exe
```
```bash
MODEL=/models/Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf LLAMA_SERVER=./llama-server ./start-server.sh
```

실제로 실행되는 명령:

```
llama-server -m <model> -ngl 99 --n-cpu-moe 35 -c 32768 -fa on -ctk q8_0 -ctv q8_0 -np 1 --jinja --spec-type draft-mtp
```

| 옵션 | 이유 |
|---|---|
| `--spec-type draft-mtp` | 모델에 내장된 멀티토큰 예측(MTP) 헤드를 초안 생성기로 씁니다. 초안 토큰은 모두 본 모델이 검증하므로 품질은 그대로입니다. 실제 작업에서 **생성 속도 +42%** (31.5 → 44.7 tok/s), 초안 채택률 68%. 가장 큰 개선입니다. |
| `-ngl 99 --n-cpu-moe N` | 모든 레이어를 GPU에 올리되, 앞쪽 *N*개 레이어의 라우팅 expert 가중치만 RAM에 둡니다. 어텐션, 공유 expert, KV 캐시는 GPU에 남습니다. |
| `-c 32768` | 약 16k 토큰의 지식 문서 + 약 8k의 노트 + 현재 작업이 들어갈 공간. |
| `-ctk q8_0 -ctv q8_0`, `-fa on` | KV 캐시 크기를 절반으로. 위 expert 배치와 함께 32k를 넣으려면 필요합니다. |
| `-np 1` | 슬롯 하나 = 프롬프트 캐시 하나. 컨텍스트 스택은 서버가 직전 프롬프트의 KV 캐시를 유지하는 것에 의존합니다. |
| `--jinja` | 모델 자체 채팅 템플릿 (thinking 켜기/끄기 스위치 포함). |

### `--n-cpu-moe` 고르는 법

이 모델의 expert 레이어 하나는 약 560MB입니다. *N*이 작을수록 GPU에 expert가 더 올라가 빨라지지만, VRAM이 넘치면 공유
메모리로 새면서 속도가 무너집니다(예: 14 tok/s). 로드 시 GPU 사용량(바탕화면이 쓰는 약 0.8GB 포함):

| `--n-cpu-moe` | 99 (expert 전부 RAM) | 36 | 35 | 34 | 33 | ≤32 |
|---|---|---|---|---|---|---|
| MTP 없음 | 3.9 GB | 6.0 GB | – | 7.1 GB | 7.7 GB | 8GB 한계, 넘침 |
| MTP 사용 (권장) | – | – | **부하 중 최대 7.86 GB** | – | – | – |

규칙: 36에서 시작해서, 긴 답변 생성 중 `nvidia-smi`로 본 **부하 중 최대치**가 카드 용량보다 0.3GB 이상 여유가 있는 동안 하나씩
낮춥니다. 브라우저나 IDE 같은 다른 앱이 VRAM을 잡고 있으면 적정값이 하나 올라갑니다.

## 3. 에이전트 루프

[`agent_loop.py`](agent_loop.py)가 작은 완성형 에이전트입니다. 아래 규칙은 모두 측정으로 뒷받침됩니다.

1. **Thinking off.** `chat_template_kwargs: {enable_thinking: false}`에 모델 카드 샘플링(temperature 0.7, top_p 0.8,
   top_k 20, presence_penalty 1.5). Thinking on은 2.7배 느렸고 점수도 낮았습니다(두 답변이 생각하다 토큰 한도에 걸림).
   API 세부 실수도 막지 못했습니다.
2. **컴파일/검증 후 수정 (최대 3회).** [`checkers/`](checkers)가 NestJS 11, TypeORM, ioredis, class-validator의 실제
   타입으로 strict `tsc`를 돌리고, Liquibase 체인지로그 구조(YAML, XML)와 OpenSearch 요청 형태(JSON, 매핑 타입, 쿼리
   절)를 검사합니다. 오류는 그대로 모델에 돌려줍니다. 12개 과제에서 7/5/0이 11/1/0(PASS/PARTIAL/FAIL)이 되었고, 수정은
   모두 합쳐 2회였습니다. 검사는 객관적이어야 합니다(컴파일러, 파서, 스키마). 리뷰어가 볼 채점 기준을 흘리면 안 됩니다.
3. **긴 추론보다 짧고 정확한 문서 노트.** 정확한 호출 형태(예: ioredis `set` 인자 순서, rebase에서 ours/theirs가 어느 쪽인지)를
   담은 300–500 토큰의 참고 노트가 지식 오류를 한 번에 모두 고쳤습니다. 지식 문서([`kb/notes/`](kb/notes))에 넣으세요.
4. **의미 검토는 여전히 필요합니다.** 빠진 FK 인덱스나 선택 사항이 되어버린 `should` 절은 어떤 검사기도 못 잡습니다.

## 4. 컨텍스트 스택 규칙

컨텍스트는 하나의 채팅이고 항상 이 순서로 렌더링됩니다.

```
[ 지식 문서: 컨벤션 + 노트 + 문서 페이지 ]   절대 수정 안 함 -> 항상 프롬프트 캐시에서 재사용
[ 이전 작업 색인 (압축본) ]                  노트가 넘칠 때만 다시 씀
[ 최근 노트, 끝난 작업마다 하나 ]            뒤에 추가
[ 작업 프레임: 프롬프트, 답변 ]              끝에서 push / pop
[ 수정 서브프레임: 오류 ]                    수정할 때마다 push 후 pop
```

1. **지식 문서는 맨 앞, 수정 금지.** llama-server는 직전 프롬프트와 겹치는 가장 긴 앞부분을 재사용합니다. 중간을 하나라도
   고치면 그 뒤를 전부 다시 읽습니다. 약 16k 토큰의 지식 문서는 한 번(약 1.5분)만 읽고 이후 비용이 없습니다.
   [`kb/build_kb.py`](kb/build_kb.py)가 공식 문서 페이지를 내려받아 만듭니다.
2. **작업마다 프레임을 push하고, pop은 끝에서만.** 실패한 시도는 수정 서브프레임에 두었다가 pop하므로, 이후 작업은 틀린
   코드를 보지 않습니다.
3. **작업을 200 토큰 이하의 노트로 pop.** 정확한 상대 경로, export 이름, 정확한 시그니처, 엔티티/컬럼 이름을 담습니다.
   이후 작업에 필요한 건 설명이 아니라 이 사실들입니다. 노트 생성에는 300 토큰 이상을 잡으세요.
4. **창이 차기 전에 압축.** 노트는 작업당 약 250–290 토큰씩 늘어 약 60개 작업이면 32k 창에 닿습니다. 노트가 5.5k 토큰을
   넘으면 최근 5개를 빼고 색인으로 접습니다. **코드 색인**
   ([`contextstack/compact/dts_index.py`](../../contextstack/compact/dts_index.py))을 권장합니다. 정확한 경로가 담긴 파일
   트리와, 모델이 실제로 쓴 파일에서 뽑은 TypeScript 선언입니다. 모델 호출이 없고(10–20초), 시그니처를 잘못 기억할 수 없으며,
   최근에 쓴 모듈만 전체 선언을 남기고 나머지는 이름만 남겨 크기가 일정하게 유지됩니다.
5. **캐시를 측정하세요.** 호출마다 계산된 토큰과 캐시된 토큰이 기록됩니다(`stack.stats`). 건강한 세션은 95% 이상이
   캐시입니다. 떨어지면 무언가가 앞부분을 수정한 것입니다.

```python
from contextstack.backends.llamacpp import LlamaServerStack
from contextstack.compact.dts_index import CodeIndex, dts_compactor

index = CodeIndex(full=8, ts_dir="recipes/nestjs-8gb/checkers")
stack = LlamaServerStack(open("kb/kb.txt").read(), "http://127.0.0.1:8080", compactor=dts_compactor(index))
answer, note = stack.call("users.service.ts를 작성해 ...", name="users", check=my_checker)
index.register("users", answer, intent=note)
print(stack.totals())    # 호출 수, 계산/캐시 토큰, 캐시 적중률, 생성 tok/s, 압축 횟수
```

## 5. 결과

모든 수치: 위 서버 명령, thinking off, 모델 카드 샘플링, 한 대의 PC(VRAM 8GB / RAM 32GB). [`bench/`](bench)로 재현할 수 있습니다.

### 속도

| | MTP 없음 | `--spec-type draft-mtp` |
|---|---|---|
| 실제 과제 12개, 생성 속도(가중 평균) | 31.5 tok/s | **44.7 tok/s** |
| 짧은 greedy 답변 | 31.5 tok/s | 50.2 tok/s |
| 4k 토큰 프롬프트: 처리 / 생성 | 225 / 29.8 tok/s | 216 / 41.2 tok/s |
| 16k 토큰 프롬프트: 처리 / 생성 | 292 / 30.2 tok/s | 289 / 43.3 tok/s |
| VRAM 최대 | 6.96 GB | 7.86 GB |

### 품질: 백엔드 과제 12개

TypeScript 제네릭, 검증이 있는 NestJS 모듈, TypeORM 엔티티, PostgreSQL 키셋 페이지네이션, 락이 있는 Redis 캐시,
Dockerfile, Liquibase, OpenSearch, Spring 이체, git rebase, 사가/아웃박스, 한국어 오류 메시지.

| | PASS / PARTIAL / FAIL | 소요 시간 |
|---|---|---|
| thinking on | 8 / 2 / 2 | 32.5분 |
| thinking off | 7 / 5 / 0 | 12.1분 |
| **thinking off + 검사 루프** | **11 / 1 / 0** | 12.1분 |

MTP를 켜기 전(`--n-cpu-moe 33`)에 측정했습니다. MTP를 켠 뒤에도 검사 대상 과제는 모두 통과했고 속도만 42% 올랐습니다.

### 세션: 계속 늘어나는 채팅 vs 매번 새 채팅 vs 컨텍스트 스택

모든 작업에 검사 루프를 씁니다. *의존* 작업은 같은 세션에서 모델이 앞서 쓴 코드를 import해서 호출해야 하며, 모델이 앞서 쓴
실제 파일과 함께 컴파일해서 채점합니다.

**작업 24개 (의존 9개, 3–22개 전), 2회 평균**

| | 늘어나는 채팅 (오래된 것부터 자름) | 작업마다 새 채팅 | **컨텍스트 스택** |
|---|---|---|---|
| 소요 시간 | 22.2분 | 11.2분 | 15.9분 |
| 계산한 프롬프트 토큰 | 156k | 21k | 41k |
| 최대 컨텍스트 | 30–31k | 19k | 23k |
| 생성 속도 | 32 tok/s | 46 tok/s | 44 tok/s |
| 의존 작업 정답 | 17/18 | 11/18 | **18/18** |

늘어나는 채팅은 찰수록 느려지고(25–30k에서 약 50 → 약 20 tok/s) 자를 때마다 프롬프트를 다시 읽습니다. 새 채팅은 빠르지만
이름과 경로를 추측합니다.

**작업 61개 (의존 36개, 최대 58개 전)**

| | 소요 시간 | 61번째 작업 시점 컨텍스트 | 압축 비용 | 일반 작업 | 의존 작업 |
|---|---|---|---|---|---|
| 작업마다 새 채팅 | 30.8분 | – | – | 19/19 | 15/36 |
| 컨텍스트 스택, 압축 없음 | 31.5분 | 30.8k (창이 거의 참) | – | 18/19 | 34/36 |
| 컨텍스트 스택 + 모델이 쓴 색인 (2회) | 34.6–39.0분 | 19.6–22.9k | 회당 57–92초 | 19/19 | 35/36, 34/36 |
| **컨텍스트 스택 + 코드 색인** (2회) | **32.6–35.0분** | 24.0–24.5k | **회당 10–21초** | 19/19 | **35/36, 35/36** |

메모리가 없는 새 채팅 방식은 더 빠르지도 않았습니다. 메서드 이름을 추측하다(`findAll`, `getActive` 등) 수정 라운드를
썼고, 의존 작업의 58%가 여전히 실패했습니다. 스택에 남은 몇 안 되는 실패는 40개 이상 전에 쓴 파일의 import 경로였습니다.
그래서 이 저장소의 코드 색인에는 정확한 파일 트리를 넣었습니다(이 측정 이후 추가했으며 아직 재측정하지 않음).

## 6. 파일

| 경로 | 내용 |
|---|---|
| `start-server.ps1`, `start-server.sh` | 위 서버 명령 |
| `agent_loop.py` | 최소 에이전트: 스택 + 검사 루프 + 코드 색인 압축 |
| `checkers/` | `check.js` (tsc, Liquibase YAML, OpenSearch JSON), `check.py` (Python 진입점, Liquibase XML). 처음에 `npm install` 한 번 |
| `kb/` | `build_kb.py`가 공식 문서 페이지를 내려받음. `conventions.md`, `notes/` |
| `bench/` | `jobs.py` (작업 61개), `grade.py`, `run_bench.py` (LOG / FRESH / STACK / STACK-CLLM / STACK-CCODE), `analyze.py` |

```bash
cd recipes/nestjs-8gb
(cd checkers && npm install)
python kb/build_kb.py
python bench/run_bench.py STACK-CCODE --jobs xl      # 실행마다 서버를 새로 시작
python bench/analyze.py out/*/
```

결과는 실행마다 달라집니다(temperature 0.7 샘플링, 조건당 1–2회). ±1 작업 차이는 오차로 보세요.

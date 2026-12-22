# VRAM 6GB + RAM 16GB PC용 NestJS 코딩 모델

[English](README.md)

구형 PC에서 로컬 NestJS / TypeScript 백엔드 코딩 도우미를 돌리는 레시피입니다. 대상은 VRAM 6GB인
RTX 3060급 GPU, RAM 16GB, 6코어 CPU입니다. 세 부분으로 되어 있습니다.

- **모델:** Qwen4-35B-A3B(Apache-2.0)의 [Unsloth UD-IQ2_XXS 양자화본](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)을
  공개된 그대로 씁니다. 전문가 256개 전부를 약 2비트로 줄인 11.9GB 파일과 11.5GB n-gram 표 파일입니다.
  재학습은 하지 않았고, 우리 쪽 가중치도 필요 없습니다.
- **엔진:** 공식 llama.cpp 릴리스 b13398에 MTP 추측 디코딩을 씁니다. 전문가 층 대부분은 RAM에, 나머지는 GPU에 둡니다.
- **`fixloop`:** 모델이 실제 NestJS 프로젝트를 고치게 하는 명령줄 도구입니다. 결과를 그 프로젝트의
  `tsconfig.json`과 `node_modules`로 타입 검사하고, 컴파일 오류를 다시 모델에 보내 고치게 합니다.

GPU 8GB + RAM 32GB용 4비트 레시피는 [../nestjs-8gb](../nestjs-8gb/README.ko.md)에 있습니다.

## 결과

### 새 과제: 26/28

새 과제 14개는 수정 루프를 고정한 뒤에 따로 만들었습니다. 다루는 내용은 다음과 같습니다.
- NestJS 파이프·가드·인터셉터
- TypeORM 서비스
- Redis 속도 제한·락·캐시
- Liquibase changelog
- OpenSearch 매핑·쿼리

합격 기준은 두 가지입니다. 검사기(TypeScript / JSON / YAML)에 오류가 없어야 하고, **동시에** 숨은 동작 테스트를
통과해야 합니다. 동작 테스트는 sql.js, ioredis-mock 등으로 코드를 실제로 실행합니다. 모델마다 2회씩
돌렸습니다(과제 14개 × 2회).

| 모델 (같은 루프, 같은 과제) | 첫 답 합격 | 수정 루프 후 합격 | 컴파일 오류 없는 첫 답 → 루프 후 |
|---|---|---|---|
| **Unsloth UD-IQ2_XXS, 이 레시피** (6GB / 16GB 조건) | 20/28 | **26/28** (13 + 13) | 22/28 → 28/28 |
| Unsloth UD-Q4_K_M, 8GB 레시피 (8GB / 32GB PC) | 24/28 | 28/28 | – |

- 루프는 잘못된 API 시그니처, 빠진 import, 잘못된 TypeORM 옵션 같은 컴파일 오류를 고칩니다.
- 남은 실패 2건은 모두 같은 OpenSearch 과제입니다. 모델이 `query` 안에서 `multi_match` 옆에 `filter`를 넣었습니다.
  JSON으로는 문제가 없어 검사기가 잡지 못하지만, 쿼리로는 잘못된 형태입니다. **OpenSearch 쿼리 본문은 직접 확인하세요.**
- 이 폴더의 `bench/` 스크립트와 `start-server.ps1`로 한 번 더 돌린 결과는 14/14였습니다. 이 실행은 RAM 제한 없이
  돌렸기 때문에 위 대표 수치에는 넣지 않았습니다.
- 채점 답안이 28개뿐이라 표본이 작습니다. ±2문제 차이는 오차로 보세요.

### 속도와 메모리

RTX 4060 8GB와 i5-13600KF에서 측정했습니다.
- VRAM은 `--n-cpu-moe 31`로 5.5GB 이내로 맞췄습니다.
- 16GB PC는 RAM을 미리 점유해 남는 메모리를 약 11GB로 맞추는 방식으로 **흉내 냈습니다**.

| | 측정값 (16GB 흉내) |
|---|---|
| GPU 메모리 | 5.5GB |
| 서버 작업 집합 | 10.4GB, 페이징 거의 없음 |
| 짧은 코딩 답 생성 (MTP 켬) | 약 52 tok/s (MTP 끄면 40 tok/s) |
| 4k / 16k 토큰 프롬프트에서 생성 | 35 / 42 tok/s |
| 프롬프트 읽기 | 짧은 프롬프트 115~220 tok/s, 16k에서 약 600 tok/s |
| 새 과제 1회 (수정 포함 14개) | 약 3분 |

**대상 구형 PC 예상치**(i5 10세대, DDR4-2666, RTX 3060 6GB)는 MTP를 켰을 때 생성 약 **38~42 tok/s**입니다.
실측이 아니라 RAM 대역폭 차이로 환산한 **추정치**입니다. 이런 PC가 있으시면 아래 속도 측정을 돌려 결과를
이슈로 올려 주세요.

**긴 프롬프트는 처음 읽을 때 느립니다.** 전문가 대부분을 CPU가 RAM에서 읽기 때문에, 큰 파일이나 여러 파일을
넣으면 첫 토큰까지 수 초에서 수십 초가 걸립니다. 같은 프롬프트로 이어지는 요청은 캐시를 다시 쓰므로 빠릅니다.

전문가를 줄인 작은 모델은 어떨까요? 256개 중 84개만 남기고(6.8~8.4GB) 재학습해 봤지만, 같은 새 과제에서 12/28에
그쳤습니다. 전문가를 지우면 2비트 양자화보다 손실이 훨씬 큽니다.

## 필요 사양

- VRAM **6GB 이상** NVIDIA GPU, 드라이버 **551.61 이상**(CUDA 12.4). Linux용 릴리스는 CUDA 12.8을 씁니다.
- RAM **16GB 이상**. 서버를 돌리는 동안에는 브라우저 등 무거운 앱을 닫아 두세요.
- 디스크 여유 **약 25GB**: 모델 두 파일과 llama.cpp. SSD를 강하게 권합니다.
- Windows 10(1803 이상)/11, PowerShell 5.1 이상. Linux 스크립트(`setup.sh`, `start-server.sh`)는 작성만 했고 **시험하지 않았습니다**.
- `fixloop`과 bench에는 Python 3.9+, Node.js 18+, git이 필요합니다.

## 빠른 시작 (Windows)

```powershell
git clone https://github.com/k98co007/contextstack
cd contextstack\recipes\nestjs-6gb
powershell -ExecutionPolicy Bypass -File .\setup.ps1          # PC 확인, 약 24GB 다운로드, sha256 확인
powershell -ExecutionPolicy Bypass -File .\start-server.ps1   # http://127.0.0.1:8080 에 OpenAI 호환 서버
```

설치 스크립트가 하는 일:
- 모든 파일을 `%USERPROFILE%\contextstack-6gb`에 둡니다. 다른 드라이브에 두려면 `-Dir D:\llm`을 쓰세요.
- 다운로드가 끊기면 다시 실행할 때 이어받습니다.
- sha256이 맞지 않는 파일은 지우고 다시 받습니다.

편집기의 OpenAI 호환 플러그인을 `http://127.0.0.1:8080/v1`에 연결하면 됩니다. 모델 이름은 아무거나 써도 됩니다.

### `--n-cpu-moe` 조정

MTP를 켰을 때 기본값은 31입니다. 1 바꿀 때마다 전문가 가중치 약 0.23GB가 GPU와 RAM 사이로 옮겨갑니다.

| 이럴 때 | 이렇게 |
|---|---|
| GPU 메모리(nvidia-smi)가 가득 차기 0.3GB 전쯤이거나, 생성이 갑자기 약 35 tok/s보다 크게 느려짐 | 1 올리기: `-NCpuMoe 32` |
| GPU 메모리가 0.6GB 넘게 남음 | 1 내리면 생성이 조금 빨라짐 |
| MTP 없이 실행 (`-NoMtp`) | 2 낮게(29). MTP 초안 헤드가 그만큼 VRAM을 씀 |

스레드 수는 기본으로 물리 코어 수를 씁니다. P코어와 E코어가 섞인 CPU라면 `-Threads`를 P코어 수로 맞춰 보세요.

## fixloop: 모델에게 NestJS 프로젝트 고치게 하기

```powershell
cd your-nest-project            # git 저장소이고 커밋 안 된 변경이 없어야 함
python <recipe>\fixloop\fixloop.py . --task "GET /health 추가: { status: 'ok', uptimeSec } 반환"
python <recipe>\fixloop\fixloop.py . --task-file task.txt --context src/users/users.service.ts
python <recipe>\fixloop\fixloop.py .                 # 작업 없이: 지금 있는 TypeScript 오류만 고치기
python <recipe>\fixloop\fixloop.py . --check-only    # 컴파일 오류만 출력
```

1. 모델은 파일 목록과 작업에 나온 파일(`--context` 파일과 `app.module.ts` 포함)을 보고 SEARCH/REPLACE 형식의
   수정안을 냅니다.
2. 수정안은 **메모리에서** 적용하고, 그 프로젝트의 TypeScript, `tsconfig.json`, 설치된 패키지로 타입 검사합니다.
3. 새 오류가 생기면 최대 4번까지 고칩니다. API를 잘못 쓴 경우에는 `node_modules`의 실제 `.d.ts` 선언도 함께 줍니다.
4. 마지막에 unified diff를 보여 주고, 확인을 받은 뒤에만 파일을 씁니다. `--yes`는 확인을 건너뛰고,
   `--dry-run`은 절대 쓰지 않습니다.

안전장치:
- 커밋 안 된 변경이 있거나 git 저장소가 아니면 실행을 거부합니다(`--allow-dirty`로 무시 가능). 그래서 모든 변경을
  `git diff`로 보고 되돌릴 수 있습니다.
- 프로젝트 폴더 밖이나 `node_modules`, `dist`, `.git`에는 절대 쓰지 않습니다.
- `<<<<<<<` / `=======` / `>>>>>>>` 표시 줄이 남은 결과는 거부합니다.

이 모델로 새로 만든 `nest new` 프로젝트(NestJS 12, TypeScript 6, nodenext)에서 4가지 작업을 시험했습니다.
4건 모두 컴파일·빌드·실행에 성공했고, HTTP 응답·입력 검증·404는 직접 호출해서 확인했습니다.

| 작업 | 수정 횟수 | 시간 |
|---|---|---|
| users 모듈: 서비스, 컨트롤러, class-validator DTO, 전역 ValidationPipe | 0 | 20초 |
| 가동 시간을 돌려주는 `GET /health` | 0 | 7초 |
| ioredis JSON 캐시 서비스 + 모듈 | 1 (nodenext에서 `import Redis` → `import { Redis }`로 수정) | 21초 |
| 전역 `X-Response-Time` 인터셉터 | 0 | 10초 |

`fixloop`은 벤치마크 루프와 수정안 매칭 방식, 프롬프트, 수정 규칙이 같습니다. 다른 점은 세 가지입니다.
- 표시 줄 검사가 추가되어 있습니다.
- 답안 하나가 아니라 프로젝트 파일 단위로 작업합니다.
- 작업이 주어지면 *새로 생긴* 컴파일 오류만 봅니다.

위 26/28은 표시 줄 검사가 없는 `bench/loop.py`로 잰 값입니다.

## Bench: 내 PC에서 확인하기

```powershell
cd recipes\nestjs-6gb\bench
npm ci                                      # 채점용 sql.js, ioredis-mock, typeorm, @nestjs/* 타입
python speed.py                             # 약 2분: 프롬프트·생성 속도, MTP 채택률, GPU 메모리
python loop.py --set heldout --out ..\out\run1  # 약 3~6분: 새 과제 14개 + 수정 루프
python score.py ..\out\run1                 # 과제별 합격 여부, 첫 답 대 루프 후
node grade.js --selftest                    # 채점기 확인: 정답 예시는 모두 합격, 틀린 예시는 모두 불합격
```

GPU, CPU, RAM과 `speed.py` 출력 줄, `score.py` 요약을 이슈로 올려 주세요. 실제 구형 PC 수치가 모이면 위 추정치를 바꾸겠습니다.

## 파일

| 경로 | 내용 |
|---|---|
| `setup.ps1`, `setup.sh` | 사양 확인, sha256이 고정된 다운로드(`models.json`), `profile.json` 작성 |
| `start-server.ps1`, `start-server.sh` | 이 설정으로 llama-server 시작(`../nestjs-8gb/start-server.*` 사용) |
| `fixloop/` | CLI: `fixloop.py`, `edits.py`(수정안 해석·매칭), `tscheck.js`(메모리 타입 검사), `apilookup.js`(`.d.ts` 조회) |
| `bench/` | `loop.py`(벤치마크 루프), `heldout/`(과제, 숨은 테스트, 참고 답안), `grade.js`, `check.js`, `score.py`, `speed.py` |

## 라이선스

- 모델: Qwen4-35B-A3B(Apache-2.0). GGUF 양자화는 Unsloth가 했고, Unsloth의 Hugging Face 저장소에서 받습니다.
- 엔진: llama.cpp(MIT), 공식 릴리스 바이너리.
- 레시피 코드: 이 저장소의 나머지와 같은 MIT.

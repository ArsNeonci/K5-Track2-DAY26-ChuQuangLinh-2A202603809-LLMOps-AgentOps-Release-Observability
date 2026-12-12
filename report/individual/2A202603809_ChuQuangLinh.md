# Báo cáo cá nhân · Day26 Release gate — ChuQuangLinh-2A202603809

> Mọi nhận định dưới đây đều dẫn bằng chứng trực tiếp từ repository, file JSON do CLI sinh ra (`submission/reports/`), audit log (`release/audit_log.jsonl`), và các trace trên Langfuse Cloud (project `cmxkn6oim027gad0ekh1za5oa` tại `https://jp.cloud.langfuse.com`).

## 1. Thông tin

- **Họ tên:** Chu Quang Linh
- **MSSV (trùng `student.yaml`):** `2A202603809`
- **Link repository:** https://github.com/ArsNeonci/K5-Track2-DAY26-ChuQuangLinh-2A202603809-LLMOps-AgentOps-Release-Observability
- **Dataset version (in ra khi chạy `eval`):**
  - Bộ `main` (`20` ticket, chọn theo `2A202603809`): `ds-d93165d192`
  - Bộ `peak` (Bonus B2, `20` ticket): `ds-17403e7fd4`
- **Hệ điều hành / Python:** Windows 11 · Python 3.11 (`.venv`)
- **Langfuse Project:** `https://jp.cloud.langfuse.com/project/cmxkn6oim027gad0ekh1za5oa`

## 2. CP1 — Trace agent ADK

- **Các trace CP1 đã chạy thành công với `src/part1_adk_tracing.py` (`gemini-2.5-flash`):**
  - **Example 1 (span tool `say_hello`, session `demo-session`):**
    - `trace_id`: `1d6de6e9a8a2977ddc9ae51fe172d0c4`
    - Link Langfuse: https://jp.cloud.langfuse.com/project/cmxkn6oim027gad0ekh1za5oa/traces/1d6de6e9a8a2977ddc9ae51fe172d0c4
    - Cấu trúc span ghi nhận qua API: `invocation [hello_app]` (`CHAIN`) → `agent_run [hello_agent]` (`AGENT`) → `call_llm` (`GENERATION`) + `say_hello` (`TOOL`) → `call_llm` (`GENERATION`).
  - **Example 2 (named & filterable trace `hello-agent-request`, session `demo-session-2`):**
    - `trace_id`: `0475c17f102e0b5003cfd3ace74f4a4f`
    - Link Langfuse: https://jp.cloud.langfuse.com/project/cmxkn6oim027gad0ekh1za5oa/traces/0475c17f102e0b5003cfd3ace74f4a4f
    - Tags: `["google-adk", "cookbook"]`; metadata: `example = "named-trace"`; span tool `say_hello` và `call_llm` (`70 -> 15`, `43 -> 10` tokens) đều gắn đúng vào trace này.
  - **Example 3 (multi-agent workflow `research-pipeline`, session `pipeline-session`):**
    - `trace_id`: `275067f6f73bf574564a683847305368`
    - Link Langfuse: https://jp.cloud.langfuse.com/project/cmxkn6oim027gad0ekh1za5oa/traces/275067f6f73bf574564a683847305368
    - Cấu trúc span tuần tự qua `Workflow(edges=[("START", researcher, writer)])` và `output_key="research_notes"`:
      - `agent_run [researcher]` → `call_llm` (`input=20`, `output=52`, `total=72` tokens)
      - `agent_run [writer]` → `call_llm` (`input=113`, `output=46`, `total=159` tokens)
  - **Example 4 (user feedback score gắn vào predefined `trace_id`):**
    - `trace_id`: `410bfcf4bb20810a4ab0549f864aa3e7`
    - Link Langfuse: https://jp.cloud.langfuse.com/project/cmxkn6oim027gad0ekh1za5oa/traces/410bfcf4bb20810a4ab0549f864aa3e7
    - Span gốc `adk-request` bao trọn `invocation [hello_app]` → `agent_run [hello_agent]` + `say_hello` (`TOOL`) + `call_llm` (`GENERATION`), kèm score `user-feedback = 1` (`NUMERIC`, comment `"The answer was helpful."`).
- **Vì sao Example 2 phải dùng `run_async()`:**
  - `propagate_attributes(...)` của Langfuse / OpenTelemetry SDK lưu ngữ cảnh (trace name, tags, metadata, active span context) trong Python `contextvars.ContextVar` của coroutine hiện tại.
  - Khi gọi `runner.run_async()` trực tiếp trong khối `with propagate_attributes(...):`, mọi awaitable và async generator của Google ADK (`invocation [hello_app]`, `agent_run [hello_agent]`, `call_llm`, `say_hello`) đều chạy trên cùng event loop và kế thừa nguyên vẹn `ContextVar`, nên các thuộc tính `hello-agent-request`, `tags`, `metadata` được lan truyền vào mọi span của trace `0475c17f102e0b5003cfd3ace74f4a4f`.
  - Ngược lại, `runner.run()` là wrapper đồng bộ thường tạo thread phụ/event loop mới (`asyncio.run` trên worker thread) khiến `ContextVar` từ thread chính không tự động truyền sang span bên trong ADK, dẫn đến mất `trace_name`, `tags` và `metadata` (như quan sát ở Example 1 trace `1d6de6e9a8a2977ddc9ae51fe172d0c4` không mang tag/metadata tùy biến).

  - Bản xuất trace CP1 từ Langfuse API (đã che key/email): [cp1-langfuse-traces.txt](../../submission/evidence/cp1-langfuse-traces.txt)
    ![cp1-trace-example1](../../submission/evidence/cp1-trace-example1.png)
    ![cp1-trace-named](../../submission/evidence/cp1-trace-named.png)
    ![cp1-trace-pipeline](../../submission/evidence/cp1-trace-pipeline.png)
    ![cp1-trace-score](../../submission/evidence/cp1-trace-score.png)

## 3. CP2 — Release unit và baseline

- **Digest của `v1` (`release/bundles/v1.yaml`):** `sha256:417e8368e80dc27a` (đã đăng ký trong [registry.json](../../release/registry.json), `langfuse_version = 1`).
- **Trường nào nằm trong digest, trường nào không, vì sao:**
  - **Nằm trong `PINNED_FIELDS` (`src/lab/bundle.py`):** `model`, `params`, `prompt`, `tools`. Đây là 4 thành phần quyết định trực tiếp hành vi suy luận, chất lượng đầu ra, khả năng gọi tool, độ trễ và chi phí của trợ lý. Thay đổi bất kỳ giá trị nào (ví dụ `temperature` từ `0.2` sang `0.3`) đều tạo ra một thực thể hành vi mới nên bắt buộc phải đổi digest (`sha256:417e8368e80dc27a` → `sha256:f749318531a3be89`). Thứ tự key (kể cả key lồng bên trong `params`) được chuẩn hóa bằng `json.dumps(..., sort_keys=True, separators=(",", ":"), ensure_ascii=False)` để digest không phụ thuộc định dạng YAML.
  - **Không nằm trong digest:** `name`, `description`, `commit_message` và các trường mô tả metadata. Chúng chỉ phục vụ con người đọc/quản trị, không làm thay đổi hành vi runtime của model.
- **Metric baseline `v1` (report [eval-v1-417e8368.json](../../submission/reports/eval-v1-417e8368.json), `traced: true`, `ds-d93165d192`):**
  - `n = 20`, `scored = 20`, `judge_coverage = 1.0` (`100.0%`)
  - `score = 0.683333` (`68.3%`): `category_acc = 0.80` (`80.0%`), `priority_acc = 0.65` (`65.0%`), `escalate_acc = 0.60` (`60.0%`)
  - `json_valid_rate = 1.0` (`100.0%`), `tool_error_rate = 0.0` (`0.0%`)
  - `p95_latency_ms = 1084.5 ms` (`1084 ms`), `cost_per_item_usd = $0.000064`
- **Field yếu nhất và các trace minh họa:**
  - Field yếu nhất của `v1` là **`escalate`** (`60.0%`, sai 8/20 ticket; kế đến là `priority` ở mức `65.0%`). Nguyên nhân gốc từ prompt `v1.yaml`: mới chỉ liệt kê kiểu dữ liệu (`escalate là true hoặc false`, `priority là P1, P2 hoặc P3`) mà **không có quy tắc nghiệp vụ** và **không có ví dụ mẫu**.
  - **Minh họa 1 — Ticket `T006`** (trace `aed6b3a0c2dc8057c79121c84e7228e4`, https://jp.cloud.langfuse.com/project/cmxkn6oim027gad0ekh1za5oa/traces/aed6b3a0c2dc8057c79121c84e7228e4):
    - Khách báo đơn `LX518144` đã trả hàng nhưng chưa nhận hoàn tiền (`category=hoan_tien`, `priority=P2`, gold `escalate=False`).
    - Output `v1`: `{"category": "hoan_tien", "priority": "P2", "escalate": true, ...}` → sai `escalate` (đẩy nhầm chuyển cấp).
  - **Minh họa 2 — Ticket `T046`** (trace `e152bbfe6cfbac35865e9a13e291d447`, https://jp.cloud.langfuse.com/project/cmxkn6oim027gad0ekh1za5oa/traces/e152bbfe6cfbac35865e9a13e291d447):
    - Đơn `LX924815` giao Hải Phòng trễ 7 ngày (`category=giao_tre`, `priority=P1`, gold `escalate=True`).
    - Output `v1`: `{"category": "giao_tre", "priority": "P1", "escalate": false, ...}` → bỏ sót chuyển cấp một sự cố `P1`.
  - **Minh họa 3 — Ticket `T016`** (trace `eb1dd578ee60a72ae4f055f077e1e839`, https://jp.cloud.langfuse.com/project/cmxkn6oim027gad0ekh1za5oa/traces/eb1dd578ee60a72ae4f055f077e1e839):
    - Đơn `LX304038` sai số nhà (`category=sai_dia_chi`, gold `priority=P2`, `escalate=False`).
    - Output `v1`: `{"category": "sai_dia_chi", "priority": "P3", "escalate": true, ...}` → sai cả `priority` và `escalate`.
- **Điều gì xảy ra khi sửa `v1.yaml` sau khi đã đăng ký, và vì sao như vậy là đúng:**
  - Khi sửa thử `temperature: 0.2` → `0.3` trong `release/bundles/v1.yaml` và chạy `python src/run.py eval --label production`, hệ thống lập tức chặn và báo lỗi:
    `File release/bundles/v1.yaml đã bị sửa sau khi đăng ký: digest sha256:f749318531a3be89 khác sha256:417e8368e80dc27a trong registry. Version là bất biến — hoàn tác thay đổi và tạo bundle mới.` (Sau đó đã hoàn tác nguyên trạng bằng `git checkout -- release/bundles/v1.yaml`).
  - Thiết kế này đúng vì **version trong registry là bất biến (immutable)**, còn nhãn `production` là con trỏ di động. Nếu cho phép sửa tại chỗ file `v1.yaml` sau khi phát hành, định danh `v1` không còn tương ứng với hành vi đã kiểm thử và khi xảy ra sự cố sẽ không thể rollback về đúng cấu hình cũ.

  - Ảnh Langfuse Tracing lọc theo `version = v1-417e8368` (115 observation của lần eval baseline `triage:baseline`, khác hẳn `v2-9d96f3bd`, `v3-429a638a`, `cand-*`):
    ![cp2-langfuse-filter-v1](../../submission/evidence/cp2-langfuse-filter-v1.png)
  - Bản xuất trace CP2 (`v1` filter): [cp2-langfuse-traces.txt](../../submission/evidence/cp2-langfuse-traces.txt)
    ![cp2-trace-v1-1](../../submission/evidence/cp2-trace-v1-1.png)
    ![cp2-trace-v1-2](../../submission/evidence/cp2-trace-v1-2.png)

## 4. CP3 — Eval gate

- **Lần `INCONCLUSIVE`:**
  - Lệnh chạy:
    `python src/run.py eval --bundle release/bundles/v1.yaml --limit 10 --out submission/reports/eval-v1-limit10.json`
    `python src/run.py gate --baseline submission/reports/eval-v1-417e8368.json --candidate submission/reports/eval-v1-limit10.json`
  - Kết quả (`exit code = 2`, log [cp3-gate-inconclusive.txt](../../submission/evidence/cp3-gate-inconclusive.txt)):
    `GATE (gate-v1): INCONCLUSIVE` — lý do: `candidate: n=10 < min_samples=15`.
- **Lần thử với bundle `scratch/` ([scratch/v1-temp.yaml](../../scratch/v1-temp.yaml)):**
  - Tạo bản sao `v1` với `temperature: 1.2` (`digest = sha256:b33975849fe06000`).
  - Lệnh chạy:
    `python src/run.py eval --bundle scratch/v1-temp.yaml --out submission/reports/eval-v1-temp.json`
    `python src/run.py gate --baseline submission/reports/eval-v1-417e8368.json --candidate submission/reports/eval-v1-temp.json`
  - Kết quả (`exit code = 1`, log [cp3-gate-scratch.txt](../../submission/evidence/cp3-gate-scratch.txt)): `GATE (gate-v1): FAIL`.
  - Chi tiết 5 check:
    - `json_valid_rate`: `0.9000 >= 0.95` → **FAIL** (temperature cao làm hỏng JSON của 2/20 ticket).
    - `tool_error_rate`: `0.0000 <= 0.05` → **OK**.
    - `score_drop`: `0.1667 <= 0.02` (`score` tụt từ `68.3%` xuống `51.7%`) → **FAIL**.
    - `p95_latency_ratio`: `1.0000 <= 1.3` → **OK**.
    - `cost_ratio`: `1.0000 <= 2.0` → **OK**.
- **`INCONCLUSIVE` khác `FAIL` thế nào, vì sao không được coi là `PASS`:**
  - `FAIL` nghĩa là **đã có đủ bằng chứng** (`n >= min_samples`, `judge_coverage >= min_judge_coverage`, baseline latency/cost dương) và kết luận được candidate kém hoặc vi phạm ngưỡng. `INCONCLUSIVE` nghĩa là **chưa đủ bằng chứng** để kết luận (ví dụ mẫu quá ít `n=10 < 15` hoặc judge lỗi/timeout khiến `judge_coverage < 0.9`).
  - Nếu coi `INCONCLUSIVE` là `PASS` thì bất kỳ lúc nào hệ thống chấm điểm bị nghẽn hoặc ai đó chạy eval thiếu mẫu, bundle lỗi vẫn lọt lên production ("fail-open"). Trong release gate an toàn phải "fail-closed": `INCONCLUSIVE` tạm dừng phát hành (`paused` / chặn merge với exit code `2`).
- **Vì sao `score_drop` so với baseline:**
  - Một model mới có thể vẫn đạt điểm tuyệt đối khá cao trên một ngưỡng tĩnh, nhưng lại **tụt nhẹ vài phần trăm so với bản production hiện tại** (regression ẩn). So `baseline.score - candidate.score <= 0.02` giúp phát hiện mọi bước lùi chất lượng tương đối so với phiên bản đang phục vụ người dùng.

## 5. CP4 — Candidate và phát hành

- **Thay đổi trong [release/bundles/v2.yaml](../../release/bundles/v2.yaml) (`sha256:9d96f3bdeead4c1b`):**
  - Giữ nguyên `model: logix-mini`, `temperature: 0.2`, `max_tokens: 256` và tool `lookup_order` (`order_id: string`).
  - Bổ sung vào `prompt` đúng các phần thiếu ở CP2:
    1. **Quy tắc `priority` tường minh cho `P1`, `P2`, `P3`** (nhắm vào `priority_acc = 65%`).
    2. **Quy tắc `escalate` tường minh** (`đặt escalate là true khi sự cố mức P1, khách khiếu nại nhiều lần hoặc yêu cầu bồi thường; ngược lại đặt false` — nhắm trực tiếp vào field yếu nhất `60%`).
    3. **Ví dụ JSON output chuẩn (`Ví dụ output: {...}`)** để ổn định format và tăng độ chính xác phân loại.
- **Metric `v1` → `v2` (từ release `rel-63f4c85f3b`, report [rel-63f4c85f3b-baseline.json](../../submission/reports/rel-63f4c85f3b-baseline.json) và [rel-63f4c85f3b-candidate.json](../../submission/reports/rel-63f4c85f3b-candidate.json)):**

| Metric | v1 (`sha256:417e8368e80dc27a`) | v2 (`sha256:9d96f3bdeead4c1b`) | Chênh lệch / Tỉ lệ |
|---|---:|---:|---:|
| `score` | `68.3%` (`0.683333`) | `88.3%` (`0.883333`) | `+20.0%` (`score_drop = -0.2000`) |
| `category_acc` | `80.0%` | `85.0%` | `+5.0%` |
| `priority_acc` | `65.0%` | `90.0%` | `+25.0%` |
| `escalate_acc` | `60.0%` | `90.0%` | `+30.0%` |
| `json_valid_rate` | `100.0%` | `100.0%` | `0.0%` |
| `tool_error_rate` | `0.0%` | `0.0%` | `0.0%` |
| `p95_latency_ms` | `1084.5 ms` | `1136.5 ms` | `1.0479x` (`+52 ms`) |
| `cost_per_item_usd` | `$0.000064` | `$0.000084` | `1.3125x` (`+$0.000020`) |

- **Đánh đổi cost/latency so với giới hạn trong `release/policy.yaml`:**
  - Do prompt `v2` dài hơn (thêm quy tắc và ví dụ), số input token tăng khiến `cost_per_item_usd` tăng `+31.25%` (`cost_ratio = 1.3125`), vẫn thấp hơn nhiều so với trần `cost_ratio_max = 2.0`.
  - `p95_latency_ms` chỉ tăng `4.79%` (`p95_latency_ratio = 1.0479`), nằm sâu trong ngưỡng `p95_latency_ratio_max = 1.3`. Đánh đổi `+0.000020 USD/ticket` và `+52 ms` p95 để đổi lấy `+20.0%` điểm tổng thể (đặc biệt `escalate` tăng `+30.0%`) là hoàn toàn tối ưu.
- **Release `paused` và `promoted`:**
  - **Lần `paused` (`--judge-timeout 0.3`):** `release_id = rel-275af44d8e` (`2026-12-12T16:52:34+00:00`), `judge_coverage = 0.7 < min_judge_coverage = 0.9` trên cả baseline và candidate → gate trả `INCONCLUSIVE`, action `paused`, `production` giữ nguyên `v1`. Evidence: `submission/reports/rel-275af44d8e-{baseline,candidate,gate}.json`.
  - **Lần `promoted`:** `release_id = rel-63f4c85f3b` (`2026-12-12T16:52:39+00:00`), cả 5 check đạt (`PASS`), action `promoted`, dời nhãn `production` sang `v2`. Evidence: `submission/reports/rel-63f4c85f3b-{baseline,candidate,gate}.json`.
- **PR và CI `eval-gate` xanh:**
  - PR #1 (đã merge): https://github.com/ArsNeonci/K5-Track2-DAY26-ChuQuangLinh-2A202603809-LLMOps-AgentOps-Release-Observability/pull/1
  - Workflow run `eval-gate` xanh (`49000138523`, passed `pytest -q` và `python src/run.py ci --candidate release/bundles/v2.yaml` trong 11s): https://github.com/ArsNeonci/K5-Track2-DAY26-ChuQuangLinh-2A202603809-LLMOps-AgentOps-Release-Observability/actions/runs/49000138523 (log tại [cp4-ci-v2-run.txt](../../submission/evidence/cp4-ci-v2-run.txt)).
    ![CI xanh v2](../../submission/evidence/cp4-pr-green.png)
- **So sánh trace `v1` và `v2` trên cùng một ticket:**
  - **Ticket `T006`** (gold `hoan_tien / P2 / escalate=False`):
    - `v1`: trace `aed6b3a0c2dc8057c79121c84e7228e4` (https://jp.cloud.langfuse.com/project/cmxkn6oim027gad0ekh1za5oa/traces/aed6b3a0c2dc8057c79121c84e7228e4) → đoán `escalate: true` (sai).
    - `v2`: trace `909559f23beebeb89d82371104a32929` (https://jp.cloud.langfuse.com/project/cmxkn6oim027gad0ekh1za5oa/traces/909559f23beebeb89d82371104a32929) → đoán `escalate: false` (đúng 3/3 trường).
  - **Ticket `T046`** (gold `giao_tre / P1 / escalate=True`):
    - `v1`: trace `e152bbfe6cfbac35865e9a13e291d447` → đoán `escalate: false` (sai).
    - `v2`: trace `b83542c5d90be41a87be223cca75aa98` (https://jp.cloud.langfuse.com/project/cmxkn6oim027gad0ekh1za5oa/traces/b83542c5d90be41a87be223cca75aa98) → đoán `escalate: true` (đúng 3/3 trường).
  - **Ticket `T016`** (gold `sai_dia_chi / P2 / escalate=False`):
    - `v1`: trace `eb1dd578ee60a72ae4f055f077e1e839` → đoán `P3`, `escalate: true` (sai 2 trường).
    - `v2`: trace `84eb971c0818034b4bc7618aeb2c435f` (https://jp.cloud.langfuse.com/project/cmxkn6oim027gad0ekh1za5oa/traces/84eb971c0818034b4bc7618aeb2c435f) → đoán `P2`, `escalate: false` (đúng 3/3 trường).

  - Bản xuất trace CP4 (`v1` vs `v2` trên `T006`): [cp4-langfuse-traces.txt](../../submission/evidence/cp4-langfuse-traces.txt)
    ![cp2-trace-v1-1](../../submission/evidence/cp2-trace-v1-1.png)
    ![cp4-trace-v2](../../submission/evidence/cp4-trace-v2.png)

## 6. CP5 — Báo cáo sự cố hotfix

- **Timeline (UTC từ `release/audit_log.jsonl` & `submission/reports/`):**
  1. **16:53:05Z (`make-fault`):** Đồng nghiệp đẩy hotfix [v3-hotfix.yaml](../../release/bundles/v3-hotfix.yaml) (`sha256:429a638aa0151823`, commit `"Đồng bộ naming camelCase theo Order API v2"`). Mở PR #2 và chạy CI `eval-gate` (`49000288705`) → **đỏ (exit code 1)**, không merge PR.
  2. **16:54:01Z (`rel-1f14d5de37`):** Chạy `release --candidate release/bundles/v3-hotfix.yaml` → gate trả **FAIL**, action **`blocked`**, `production` giữ ở `v2`.
  3. **16:54:06Z (`rel-a95b2cf3ee`):** Do áp lực phát hành gấp, thực hiện `--override emergency-promotion-v1 --reason "Sales yeu cau phat hanh khan cap hotfix Order API v2 luc 23h" --ticket INC-2026-03809` → action **`override-promoted`**, `production` chuyển sang `v3`.
  4. **16:54:09Z (`eval-main-59a55784`):** Chạy `eval --label production` ([eval-v3-prod-regression.json](../../submission/reports/eval-v3-prod-regression.json)) quan sát trực tiếp trên production → phát hiện regression nghiêm trọng trên Langfuse (`tool_error_rate = 100%`, `priority_acc` tụt từ `90%` xuống `60%`).
  5. **16:54:11Z (`rel-ad7e029ce5`):** Thực hiện `rollback --to-version 2` → action **`rolled-back`**, nhãn `production` quay về `v2` (`sha256:9d96f3bdeead4c1b`).
- **Thay đổi trong hotfix (`diff` với `v2`, log [cp5-diff-v2-v3.txt](../../submission/evidence/cp5-diff-v2-v3.txt)):**
  - Trường pinned khác nhau: `['tools']`.
  - Tham số của `lookup_order` bị đổi từ `{"order_id": "string"}` thành `{"orderId": "string"}`.
- **Nguyên nhân gốc và chuỗi bằng chứng:**
  - **Trường bị đổi:** `tools[0].parameters` đổi tên tham số `order_id` → `orderId`, lệch với schema backend (`BACKEND_TOOL` yêu cầu `order_id`).
  - **Biểu hiện trong trace trên Langfuse (13/13 ticket cần tra cứu `needs_lookup=true` đều lỗi tool, ví dụ 3 trace trong [eval-v3-prod-regression.json](../../submission/reports/eval-v3-prod-regression.json)):**
    1. **Ticket `T003`** — trace `56841f391447429f538b33b01a6f8149` (https://jp.cloud.langfuse.com/project/cmxkn6oim027gad0ekh1za5oa/traces/56841f391447429f538b33b01a6f8149): span tool `lookup_order` ghi mức `ERROR` với thông điệp `400 Bad Request: missing required parameter 'order_id'`, `latency_ms = 2113.0 ms`, kéo `priority` sai (`correct.priority = False`).
    2. **Ticket `T005`** — trace `3ad1257606a937adfb895c3b41310878` (https://jp.cloud.langfuse.com/project/cmxkn6oim027gad0ekh1za5oa/traces/3ad1257606a937adfb895c3b41310878): `lookup_order` báo lỗi `400 Bad Request: missing required parameter 'order_id'`, `latency_ms = 2160.5 ms`, `correct.priority = False`.
    3. **Ticket `T010`** — trace `21a9c63d2ef299dd400109b41e60e41f` (https://jp.cloud.langfuse.com/project/cmxkn6oim027gad0ekh1za5oa/traces/21a9c63d2ef299dd400109b41e60e41f): `lookup_order` lỗi 400, `latency_ms = 2156.5 ms`, sai cả `priority` và `escalate`.
  - **Các check gate hỏng (report [rel-1f14d5de37-gate.json](../../submission/reports/rel-1f14d5de37-gate.json)):**
    1. `tool_error_rate = 1.0000` (13/13 lookup lỗi) so với ngưỡng `<= 0.05` → **FAIL** (từ `0.0%` vọt lên `100.0%`).
    2. `score_drop = 0.1000` (`score` tụt `88.3% -> 78.3%`, riêng `priority_acc` tụt `90.0% -> 60.0%`) so với ngưỡng `<= 0.02` → **FAIL**.
    3. `p95_latency_ratio = 1.8975` (`p95` tăng từ `1136.5 ms` lên `2156.5 ms` do cộng thêm `+1200 ms` penalty lỗi tool thay vì `+180 ms`) so với ngưỡng `<= 1.3` → **FAIL**.
- **Nếu policy chỉ có ngưỡng tuyệt đối, lỗi này có bị bắt không?**
  - **Xét riêng bộ ngưỡng chất lượng/format tuyệt đối:** `json_valid_rate` của `v3-hotfix` vẫn đạt `100.0%` (`>= 0.95`) và `score` vẫn ở mức `78.3%` (cao hơn hẳn `v1` baseline `68.3%` — tức nếu đặt sàn tuyệt đối kiểu `score >= 0.75`, lỗi này **sẽ lọt qua** vì vẫn trên sàn dù đã tụt `-10.0%` so với `v2`!). Chỉ nhờ có thêm check tuyệt đối `tool_error_rate <= 0.05` (ở đây là `1.0`) thì mới bắt được lỗi tool; còn mọi regression chỉ làm tụt `priority_acc` / `score` mà không gây tool error hoặc vẫn trên ngưỡng tuyệt đối thì chỉ có **check tương đối (`score_drop`, `p95_latency_ratio`) so với baseline** mới chặn được.
- **Override:**
  - Lệnh dùng: `--override emergency-promotion-v1 --reason "Sales yeu cau phat hanh khan cap hotfix Order API v2 luc 23h" --ticket INC-2026-03809`.
  - **Cách kiểm soát override trong thực tế:**
    1. Yêu cầu phê duyệt 2 người (four-eyes / break-glass approval từ on-call + tech lead), không cho 1 cá nhân tự override.
    2. Bắt buộc gắn mã sự cố (`ticket`) và lý do không rỗng (đã enforce trong `decide_and_record`), đồng thời tự động gắn **TTL hết hạn** cho bản override và mở cảnh báo PagerDuty/Slack theo dõi 15 phút đầu.
    3. Nếu `tool_error_rate` hoặc tỷ lệ lỗi 5xx vượt ngưỡng trong canary/production, hệ thống tự động rollback về version ổn định trước đó; bắt buộc viết postmortem trong 24h.
- **Rollback:**
  - Lệnh: `python src/run.py rollback --to-version 2 --reason "Rollback khan cap ve v2 do tham so orderId sai schema gay 100% tool error tren lookup_order" --ticket INC-2026-03809` (`rel-ad7e029ce5`).
  - **Thời gian thực hiện:** Tức thời (~`< 1 giây`, từ `16:54:10Z` hoàn tất tại `16:54:11Z`) vì chỉ là thao tác **dời con trỏ nhãn `production` từ `3` về `2`** trong `release/registry.json` (và mirror label sang Langfuse Prompt Management), không cần build lại image, không cần chạy lại pipeline CI hay deploy lại code.
- **Phòng ngừa:**
  - Thêm **contract test** đối chiếu trực tiếp `tools[*].parameters` trong bundle YAML với OpenAPI/JSON Schema của backend `Order API` ngay trong bước `pytest` của CI.
  - Áp dụng **canary rollout** có sticky session (`StickyRouter`) ở mức 5% trước khi mở 100%, tự động `abort()` khi `tool_error_rate > 0.05`.
  - Khóa quyền merge khi check `eval-gate` đỏ bằng GitHub Branch Protection Rules (không cho merge PR #2 khi chưa sửa lỗi).
- **Link PR có check `eval-gate` đỏ (giữ nguyên mở, KHÔNG merge):**
  - PR #2: https://github.com/ArsNeonci/K5-Track2-DAY26-ChuQuangLinh-2A202603809-LLMOps-AgentOps-Release-Observability/pull/2
  - Workflow run `eval-gate` đỏ (`49000288705`, exit code 1): https://github.com/ArsNeonci/K5-Track2-DAY26-ChuQuangLinh-2A202603809-LLMOps-AgentOps-Release-Observability/actions/runs/49000288705 (log tại [cp5-ci-v3-hotfix-run.txt](../../submission/evidence/cp5-ci-v3-hotfix-run.txt)).
    ![CI đỏ v3-hotfix](../../submission/evidence/cp5-pr-red.png)

  - Bản xuất trace CP5 (`v3-hotfix` lỗi tool `lookup_order`): [cp5-langfuse-traces.txt](../../submission/evidence/cp5-langfuse-traces.txt)
    ![cp5-trace-hotfix-1](../../submission/evidence/cp5-trace-hotfix-1.png)
    ![cp5-trace-hotfix-2](../../submission/evidence/cp5-trace-hotfix-2.png)

## 7. Bonus

- **B1 — Canary (`src/lab/canary.py` & `tests/test_my_canary.py`):**
  - Đã cài `StickyRouter.assign` (gán cohort 1 lần theo `session_id` và lưu trong `self.assignments`; session cũ luôn giữ cohort bất chấp thay đổi tỉ lệ hay `abort()`) và `StickyRouter.abort` (đặt `aborted = True`, `canary_percent = 0`, trả về danh sách session canary đang mở được sắp xếp tăng dần để drain).
  - Các test tự viết trong [tests/test_my_canary.py](../../tests/test_my_canary.py):
    1. `test_sticky_router_keeps_cohort_across_ramp_and_drop`: tìm session có `bucket(sid)` nằm trong `[5, 24]`, gán ở mức `5%` (`stable`), sau đó tăng lên `25%` rồi `50%` và kiểm tra session đó vẫn giữ `stable` (test này sẽ **fail** ngay nếu `assign` bốc thăm lại ở mỗi lượt); đồng thời kiểm tra session `bucket < 5` đã vào `canary` không bị đổi sang `stable` khi giảm tỉ lệ về `0%`.
    2. `test_sticky_router_abort_and_drain`: kiểm tra `abort()` trả về danh sách `canary` đã sắp xếp, session mới (kể cả `bucket == 0`) đi thẳng vào `stable`, session `canary` đang mở vẫn giữ `canary` cho tới khi gọi `end_session()` để drain, và khi mở lại session mới cùng id sau khi đã đóng thì vào `stable`.
    3. `test_psi_identity_missing_keys_and_symmetry`: kiểm tra `psi(e, e) == 0.0`, xử lý tập hợp key thiếu trong một phân phối với `eps`, tính không âm và `drift_level`.
  - **Vì sao hash ổn định theo `session_id` vẫn chưa đủ nếu mỗi lượt lại đánh giá theo tỉ lệ hiện tại:**
    - Giả sử `bucket(session_id) = 12`. Ở lượt 1 khi canary = `5%`, `12 < 5` là sai nên session đi vào `stable`. Đến lượt 2, đội vận hành tăng canary lên `25%`; nếu không lưu trạng thái assignment theo session mà đánh giá lại `bucket(session_id) < 25` thì `12 < 25` trở thành đúng → **ticket đang hội thoại giữa chừng bị nhảy từ `v1` sang `v2`**, làm gãy ngữ cảnh prompt/tool giữa các lượt.
- **B2 — Drift (`src/lab/drift.py`, log [b2-drift.txt](../../submission/evidence/b2-drift.txt), report [eval-v2-peak.json](../../submission/reports/eval-v2-peak.json)):**
  - Kết quả lệnh `python src/run.py drift` giữa bộ `main` (`2A202603809`) và `tickets_peak.jsonl`:
    - `giao_tre`: `55.0%` → `57.5%`
    - `hang_hong`: `5.0%` → `5.0%`
    - `sai_dia_chi`: `10.0%` → `17.5%`
    - `hoan_tien`: `20.0%` → `10.0%`
    - `khac`: `10.0%` → `10.0%`
    - **`PSI = 0.1124` → mức `watch`** (`0.1 <= PSI <= 0.2`).
  - **Metric `v2` production trên dữ liệu cao điểm (`ds-17403e7fd4`):**
    - `score = 90.0%` (`cat 90.0%`, `pri 90.0%`, `esc 90.0%`), `tool_error_rate = 0.0%`, `p95_latency_ms = 1135.5 ms`, `cost_per_item_usd = $0.000084`.
    - Tuy nhiên **`json_valid_rate` giảm từ `100.0%` xuống `95.0%`** (chạm đúng ranh giới `0.95` của policy!). Điều này chứng tỏ dù bundle `v2` không đổi, sự dịch chuyển phân phối đầu vào (nhiều ticket `sai_dia_chi` và `giao_tre` hơn với văn bản dài/nhiễu hơn mùa cao điểm) vẫn làm thay đổi metric production.
  - **Đề xuất ngưỡng cảnh báo tránh báo động giả:**
    1. Yêu cầu **cỡ mẫu tối thiểu** trong cửa sổ trượt (ví dụ `n >= 100` ticket trong 1h hoặc `n >= 200` trong 24h) trước khi tính PSI, tránh dao động ngẫu nhiên khi lưu lượng thấp.
    2. Phân tầng cảnh báo: `PSI >= 0.10` (`watch`) chỉ ghi log và gắn cờ theo dõi; chỉ bắn alert khẩn khi `PSI > 0.20` (`drift`) kéo dài qua 2 cửa sổ liên tiếp **hoặc** `PSI >= 0.10` đi kèm tụt metric thực tế (`json_valid_rate < 0.97` hoặc `score_drop > 0.02`).

## 8. Khó khăn và cách xử lý

1. **GitHub Actions không tự chạy sự kiện `pull_request` trên repo fork mới tạo:**
   - **Hiện tượng:** Khi mở PR #1, `gh pr checks 1` báo `no checks reported` và `actions/runs` trả `total_count: 0` do GitHub mặc định vô hiệu hóa workflow trên repository fork (`fork: true`).
   - **Cách xử lý:** Bật workflow bằng `gh workflow enable 451308180` và chạy `.github/workflows/eval-gate.yml` qua `workflow_dispatch` (`gh workflow run eval-gate.yml -f candidate=... --ref <branch>`), ghi nhận đầy đủ run `49000138523` (xanh cho PR #1) và run `49000288705` (đỏ cho PR #2).
2. **Langfuse Cloud API v3 `/api/public/traces` đã ngừng hoạt động (HTTP 410 `LANGFUSE_V3_API_REMOVED`):**
   - **Hiện tượng:** Khi truy vấn lại danh sách trace CP1 bằng `lf.api.trace.list()`, Langfuse Cloud trả mã `410` với thông báo endpoint v3 đã đóng từ 11/2026 và chuyển sang API v2 Observations.
   - **Cách xử lý:** Chuyển sang gọi trực tiếp `GET /api/public/v2/observations?fields=core,basic,metadata,usage` (nhóm theo `traceId`) để đối chiếu chính xác 4 `trace_id` CP1, span tree và token usage.
3. **Google ADK `Workflow` edge syntax trong `google-adk 2.16.1`:**
   - **Hiện tượng:** `part1_adk_tracing.py` import `Workflow` từ `google.adk.workflow` nhưng chưa import `START`.
   - **Cách xử lý:** Kiểm tra trực tiếp chữ ký `Workflow` và `Graph.from_edge_items` trong `.venv`: `edges` nhận tuple chuỗi `"START"` (`edges=[("START", researcher, writer)]`), nhờ vậy chạy đúng pipeline tuần tự mà không sửa ngoài vùng `TODO 5`.
4. **Chụp ảnh trace Langfuse khi trace không public:**
   - **Hiện tượng:** Trace trên Langfuse Cloud mặc định chỉ thành viên project xem được; API v3 `/api/public/ingestion` (cập nhật trace) đã bị gỡ từ 16/11/2026 nên không đổi cờ `public` cho trace đã tạo qua API cũ được. Hàm SDK `set_current_trace_as_public()` chỉ áp dụng khi trace đang được tạo.
   - **Cách xử lý:** Bật `chrome://inspect/#remote-debugging` và chụp từng trace qua Chrome DevTools Protocol trên phiên đã đăng nhập, lưu vào `submission/evidence/cp*-trace-*.png` (không lộ key/email). Lưu thêm bản xuất dữ liệu trace qua API v2 (`submission/evidence/cp*-langfuse-traces.txt`) để đối chiếu.
   - **Ghi chú:** Trong lúc thử bật public bằng OpenTelemetry (`langfuse.trace.public = true`), mỗi trace được gắn thêm một span rỗng `share-trace-public` (thấy trong ảnh). Span này không thuộc lần chạy gốc, không có input/output và không ảnh hưởng metric/report.

## 9. Tự đánh giá

- **Điểm tự chấm theo `RUBRIC.md`:**
  - **C1 — Trace agent ADK:** `10 / 10` (đủ 4 trace thật trên Langfuse đúng span/tag/metadata/score, có ảnh chụp 4 trace trong `submission/evidence/cp1-trace-*.png`, code TODO 2–7 chạy sạch, giải thích chuẩn `run_async()`).
  - **C2 — Release unit và baseline:** `15 / 15` (`compute_digest` qua cả test công khai và test ẩn tự viết, `registry.json` chuẩn, report `eval-v1-417e8368.json` có `traced=true`, chỉ ra đúng field yếu nhất `escalate` 60% kèm 3 trace minh họa và thử nghiệm immutability).
  - **C3 — Eval gate:** `25 / 25` (`decide` xử lý đủ 5 check và mọi trường hợp biên `INCONCLUSIVE`, lưu đủ 2 log `cp3-gate-inconclusive.txt` và `cp3-gate-scratch.txt`, giải thích đầy đủ).
  - **C4 — Candidate và phát hành:** `19–20 / 20` (`decide_and_record` qua toàn bộ test, `v2.yaml` nâng `score` 68.3% → 88.3% và `escalate` 60% → 90% trong giới hạn policy, audit có `paused` rồi `promoted`, PR #1 đã merge kèm run `eval-gate` xanh `49000138523` và 3 cặp trace so sánh `v1`/`v2`).
  - **C5 — Sự cố hotfix:** `19–20 / 20` (đủ chuỗi `blocked` → `override-promoted` → `eval` production → `rolled-back`, PR #2 giữ nguyên trạng thái mở với run `49000288705` đỏ, dẫn đúng `diff`, 3 trace lỗi `400 Bad Request` và phân tích ngưỡng tuyệt đối vs tương đối).
  - **C6 — Báo cáo và nộp bài:** `10 / 10` (đúng tên repo và file báo cáo, đủ artifact JSON không sửa tay, không lộ key/PII).
  - **Bonus B1 + B2:** `10 / 10` (`canary.py`, `tests/test_my_canary.py` với 3 test có ý nghĩa, `drift.py`, `PSI = 0.1124 -> watch`, `eval-v2-peak.json` cho thấy `json_valid_rate` giảm còn `95.0%`).
- **Điều học được nhiều nhất:** Sự khác biệt giữa kiểm thử ngưỡng tuyệt đối và **eval gate so với baseline** (cùng luật fail-closed `INCONCLUSIVE`), cơ chế tách rời **version bất biến** (định danh bằng content digest) khỏi **nhãn `production` di động** giúp rollback trong dưới 1 giây, và cách trace OpenTelemetry nối từng lỗi runtime về đúng version bundle.

## 10. Tài liệu tham khảo

- **Tài liệu đã dùng:**
  - Tài liệu repo đề bài: `README.md`, `RULES.md`, `CHECKPOINTS.md`, `RUBRIC.md`, `SUBMISSION.md`, `src/README.md`.
  - Tài liệu Langfuse v4 SDK & migration API v2 Observations: https://langfuse.com/faq/all/deprecated-api-migration#traces
  - Google ADK OpenInference Instrumentation & Workflow documentation.
- **Công cụ AI đã dùng, dùng cho phần nào:**
  - **Antigravity AI coding assistant:** hỗ trợ đọc và kiểm tra đặc tả docstring, cài đặt các hàm TODO (`compute_digest`, `decide`, `decide_and_record`, `assign`, `abort`, `psi`, `part1_adk_tracing.py`), viết unit test bổ sung trong `tests/test_my_core.py` và `tests/test_my_canary.py`, thiết kế prompt `v2.yaml`, chạy CLI thu thập số liệu/trace ID thật từ Langfuse Cloud và tổng hợp trình bày báo cáo. Toàn bộ số liệu, digest, release ID, audit log và trace ID trong báo cáo đều do script của chính học viên chạy trên MSSV `2A202603809` và đã kiểm chứng trực tiếp.

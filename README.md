# Model Cost Ledger

离线 AI/LLM 使用成本台账 CLI。它读取 usage JSONL/CSV、可配置 JSON 价格表和预算阈值，输出 Markdown/JSON/CSV/JUnit 报告，并支持按团队、项目、月份、模型等维度汇总。

它不会联网，不需要 API key，也不内置任何真实供应商价格。默认价格表只是占位示例，请替换为你自己审批过的价格。

## 快速开始

```bash
python -m pip install -e .
model-cost-ledger inspect --usage examples/usage.jsonl --prices examples/prices.json
model-cost-ledger report --usage examples/usage.jsonl --prices examples/prices.json --format markdown
model-cost-ledger report --usage examples/usage.jsonl --prices examples/prices.json --budget examples/budget.json --format junit --output reports/cost-ledger.xml
model-cost-ledger check --usage examples/usage.jsonl --prices examples/prices.json --budget examples/budget.json
```

生成示例价格表：

```bash
model-cost-ledger init-prices --output prices.json --include-budget
```

## 命令

- `report`: 计算成本并输出报告。
- `check`: 与 `report` 类似，但预算超限时返回退出码 `2`，适合 CI 或定时任务。
- `init-prices`: 写入示例价格表，可同时写入示例预算文件。
- `inspect`: 检查 usage 文件概况和价格表覆盖情况。

常用参数：

```bash
model-cost-ledger report \
  --usage examples/usage.jsonl \
  --usage examples/usage.csv \
  --prices examples/prices.json \
  --budget examples/budget.json \
  --group-by team,project,month \
  --format json \
  --output report.json
```

## Usage 输入格式

支持 `.jsonl` 和 `.csv`。字段：

- 必填：`provider`, `model`
- 可选数字：`input_tokens`, `output_tokens`, `cached_tokens`, `requests`
- 可选维度：`user`, `team`, `project`, `timestamp`

`timestamp` 会用于提取月份，例如 `2026-01-08T12:10:00Z` 会归入 `2026-01`。缺失或不可解析时月份为 `unknown`。

JSONL 示例：

```json
{"provider":"example-ai","model":"example-small","input_tokens":120000,"output_tokens":24000,"cached_tokens":30000,"requests":42,"user":"alice","team":"platform","project":"demo","timestamp":"2026-01-08T12:10:00Z"}
```

## 价格表格式

当前无第三方依赖，因此仅支持 JSON 价格表。YAML 暂不支持；如果需要 YAML，请先转换为 JSON。

```json
{
  "version": 1,
  "currency": "USD",
  "prices": [
    {
      "provider": "example-ai",
      "model": "example-small",
      "input_per_1m": 0.2,
      "output_per_1m": 0.6,
      "cached_input_per_1m": 0.05
    }
  ]
}
```

价格单位是每 100 万 token。`provider` 和 `model` 支持 `*` 作为兜底匹配；更具体的匹配优先。

## 预算和退出码

预算文件为 JSON：

```json
{
  "version": 1,
  "currency": "USD",
  "limits": [
    {
      "name": "platform january cap",
      "scope": {"team": "platform", "month": "2026-01"},
      "amount": 0.30
    }
  ]
}
```

`scope` 可使用 usage 维度字段：`provider`, `model`, `user`, `team`, `project`, `month`。

退出码：

- `0`: 成功，且 `check` 没有预算超限。
- `1`: 输入、价格表、预算文件或参数错误。
- `2`: `check` 成功完成，但至少一个预算超限。

## 报告格式

`--format markdown|json|csv|junit`。Markdown 和 JSON 包含汇总、分组明细、异常和预算超限；CSV 输出分组明细，适合再导入电子表格。

JUnit XML 会把每个预算超限和成本异常渲染成一个 failed testcase；没有超限或异常时会输出一个通过的 summary testcase。它适合上传到 CI 测试结果视图，或者作为 artifact 保留给 FinOps、SRE 和模型平台团队排查。

可用汇总维度：

```text
provider, model, user, team, project, month
```

## 异常检测

工具会标记：

- 单条成本超过均值加标准差倍数的 `cost_spike`。
- token 总量为 0 的 `zero_tokens`。
- 请求数很高但 token 数异常低的 `many_requests_low_tokens`。

可通过 `--anomaly-multiplier` 调整成本尖峰灵敏度。

## 测试和 CI

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

CI 使用 GitHub Actions 执行同样的安装和测试命令。

推荐在 CI 中先生成报告，再执行预算 gate，这样即使 `check` 返回 `2`，报告文件也已经存在：

```yaml
- name: Build cost reports
  run: |
    model-cost-ledger report \
      --usage reports/usage.jsonl \
      --prices config/model-prices.json \
      --budget config/model-budget.json \
      --format markdown \
      --output artifacts/model-cost-ledger.md
    model-cost-ledger report \
      --usage reports/usage.jsonl \
      --prices config/model-prices.json \
      --budget config/model-budget.json \
      --format junit \
      --output artifacts/model-cost-ledger.xml

- name: Enforce budget
  run: |
    model-cost-ledger check \
      --usage reports/usage.jsonl \
      --prices config/model-prices.json \
      --budget config/model-budget.json \
      --format json \
      --output artifacts/model-cost-ledger.json

- name: Upload cost reports
  if: always()
  uses: actions/upload-artifact@v4
  with:
    name: model-cost-ledger
    path: artifacts/model-cost-ledger.*
```

## 限制

- 不联网，不会自动获取最新模型价格。
- 示例价格不是实际价格，也不应作为财务依据。
- 目前只支持 JSON 价格表和预算文件。
- 成本计算依赖输入 usage 的准确性；工具不会验证供应商账单。

## 隐私说明

Model Cost Ledger 在本地读取文件并在本地输出报告。它不会上传 usage、价格表、预算或报告，也不读取任何 API key。

---

## English

Model Cost Ledger is an offline AI/LLM cost operations CLI. It reads usage JSONL/CSV files, a configurable JSON price table, and optional budget thresholds, then writes Markdown, JSON, CSV, or JUnit reports grouped by team, project, month, provider, model, or user.

It does not connect to the internet, does not need API keys, and does not hard-code live provider prices. The bundled prices are placeholders only; replace them with your own approved price table.

### Quick Start

```bash
python -m pip install -e .
model-cost-ledger inspect --usage examples/usage.jsonl --prices examples/prices.json
model-cost-ledger report --usage examples/usage.jsonl --prices examples/prices.json --format markdown
model-cost-ledger report --usage examples/usage.jsonl --prices examples/prices.json --budget examples/budget.json --format junit --output reports/cost-ledger.xml
model-cost-ledger check --usage examples/usage.jsonl --prices examples/prices.json --budget examples/budget.json
```

Generate starter files:

```bash
model-cost-ledger init-prices --output prices.json --include-budget
```

### Commands

- `report`: calculate costs and write a report.
- `check`: calculate costs and return exit code `2` when a budget is exceeded.
- `init-prices`: write an example JSON price table, optionally with an example budget file.
- `inspect`: summarize usage files and optional price coverage.

### Usage Format

Supported input files are `.jsonl` and `.csv`.

Required fields: `provider`, `model`.

Optional numeric fields: `input_tokens`, `output_tokens`, `cached_tokens`, `requests`.

Optional dimensions: `user`, `team`, `project`, `timestamp`.

Timestamps are converted into `YYYY-MM` months. Missing or invalid timestamps are grouped under `unknown`.

### Price Table

Only JSON price tables are supported without third-party dependencies. YAML is intentionally not implemented; convert YAML to JSON before use.

Prices are expressed per 1 million tokens:

```json
{
  "version": 1,
  "currency": "USD",
  "prices": [
    {
      "provider": "example-ai",
      "model": "example-small",
      "input_per_1m": 0.2,
      "output_per_1m": 0.6,
      "cached_input_per_1m": 0.05
    }
  ]
}
```

`provider` and `model` may be `*` fallback patterns. More specific entries take precedence.

### Budgets and Exit Codes

Budget limits use scoped dimensions:

```json
{
  "version": 1,
  "currency": "USD",
  "limits": [
    {"name": "platform january cap", "scope": {"team": "platform", "month": "2026-01"}, "amount": 0.30}
  ]
}
```

Exit codes:

- `0`: success and no budget breach in `check`.
- `1`: invalid input, price table, budget file, or CLI arguments.
- `2`: `check` completed and at least one budget was exceeded.

### Reports

Use `--format markdown|json|csv|junit`. Markdown and JSON include summary, grouped rows, anomalies, and budget breaches. CSV outputs grouped rows for spreadsheet import.

JUnit XML maps each budget breach and anomaly to a failed testcase. Clean reports still include one passing summary testcase, which keeps CI test views explicit instead of empty.

Supported group dimensions are `provider`, `model`, `user`, `team`, `project`, and `month`.

### Anomaly Detection

The CLI flags cost spikes, zero-token rows, and unusually high request counts with very low token counts. Adjust cost spike sensitivity with `--anomaly-multiplier`.

### Tests and CI

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

CI runs the same editable install and unittest discovery command.

For CI, generate artifacts before enforcing the budget so failure emails still have reports to inspect:

```bash
model-cost-ledger report --usage reports/usage.jsonl --prices config/model-prices.json --budget config/model-budget.json --format markdown --output artifacts/model-cost-ledger.md
model-cost-ledger report --usage reports/usage.jsonl --prices config/model-prices.json --budget config/model-budget.json --format junit --output artifacts/model-cost-ledger.xml
model-cost-ledger check --usage reports/usage.jsonl --prices config/model-prices.json --budget config/model-budget.json --format json --output artifacts/model-cost-ledger.json
```

### Limitations

- No network access and no automatic live price updates.
- Example prices are not real prices and should not be used as financial truth.
- JSON is the only supported price and budget file format.
- Cost accuracy depends on the usage data you provide.

### Privacy

Model Cost Ledger reads local files and writes local reports. It does not upload usage data, price tables, budgets, reports, or API keys.

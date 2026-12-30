# IPWhich Benchmark

> **IPWhich（[https://ipwhich.com](https://ipwhich.com)）开源家庭宽带代理实测引擎。**  
> 全部测试套餐均为纯自费购买，在真实中国大陆家庭宽带晚高峰（北京时间 20:00–23:00）窗口下运行；出口纯净度检测模型与购后一键自测工具由 [IPure.dev](https://ipure.dev/?utm_source=github&utm_medium=referral&utm_campaign=ipwhich-benchmark-readme) 提供。公开每一行盘点、测速、解锁核验与脱敏聚合代码，接受社区审计与独立复现。

*Open-source, reproducible home-broadband proxy benchmark engine powering [ipwhich.com](https://ipwhich.com). Zero sponsor bias, IP purity scoring powered by [IPure.dev](https://ipure.dev/?utm_source=github&utm_medium=referral&utm_campaign=ipwhich-benchmark-readme), strict SQLite budget ledger, and automated zero-IPv4 / zero-credential export sanitization.*

---

## 2026 家庭宽带晚高峰自费实测汇总表（6 家已实测 / 13 家收录）

> 统一测试条件：中国大陆家庭宽带、北京时间 `20:00–23:00` 晚高峰、25MB 固定二进制载荷每区连测 3 次取区中位；纯净度按去重独立出口抽样中位分计算（≥ 80 为高纯净区间）。完整脱敏原始数据（含失败项与 SHA-256 校验值）见 [CC-BY-4.0 原始数据集](https://ipwhich.com/data/benchmarks/latest.json)，7 家待实测候选可前往 [ipwhich.com](https://ipwhich.com/) 投票排期。

| 服务商（实测样本套餐） | 3 维等级（纯净/地区/网速） | 高纯净出口 (≥80分) | 纯净度中位（IPure 模型） | 实测连通地区 | 晚高峰实测网速 | Netflix 完整解锁 | ChatGPT / Claude 出口 | 起步实付 | 实测报告 |
|---|---|---|---|---|---|---|---|---|---|
| **TAG**（Special 年付 200GB） | **S / S / S** | 20 / 34（59%） | **96 / 100** | 127 地区 | **146 Mbps**（港198 / 新164 / 日77） | 5 / 5 完整解锁 | 5 / 5（香港分流日本） | ¥114 / 月付 | [完整报告](https://ipwhich.com/merchants/tag/) |
| **苏菲家宽 Sufe**（美国 AT&T 静态家宽 ¥30/月 420G） | **S / A / A** | 15 / 25（60%，9 个满分） | **84 / 100** | 12 地区 | **99 Mbps**（日133 / 新105 / 港家宽59） | 3 / 5（港/新/美完整） | 5 / 5（香港家宽分流台湾） | ¥5 / 月付（家宽 ¥30 起） | [完整报告](https://ipwhich.com/merchants/sufe/) |
| **IP Equal**（Max+ 月付 160GB 独享） | **S / 固定 / B** | 单出口独享 | **97 / 100**（24h 零漂移） | 美国固定 | **64 Mbps**（晚高峰 4 轮中位，0 超时） | 1 / 1 完整解锁 | 1 / 1（美国原生直出） | ¥76.8 / 月付 | [完整报告](https://ipwhich.com/merchants/ipequal/) |
| **OK云**（Premium-280G） | **B / B / A** | 3 / 34（9%） | 49 / 100 | 5 地区 | **106 Mbps**（新119 / 日114 / 港86） | 5 / 5 完整解锁 | 5 / 5（香港分流台湾） | ¥10 / 月付 | [完整报告](https://ipwhich.com/merchants/okyun/) |
| **魔戒**（420GB 一次性不限时） | **C / B / S** | 0 / 16（0%） | 26 / 100 | 10 地区 | **218 Mbps**（港236 / 日229 / 新189） | 1 / 5（仅美国完整） | 4 / 5（香港受限） | ¥19.9 / 一次性 | [完整报告](https://ipwhich.com/merchants/mojie/) |
| **狗狗加速**（标准月付 160GB） | **B / A / B** | 2 / 12（17%） | 37 / 100 | 17 地区 | **61 Mbps**（新161 / 日17 / 港5） | 1 / 5（仅香港完整） | 4 / 5（香港受限） | ¥16.9 / 月付 | [完整报告](https://ipwhich.com/merchants/doggygo/) |

- **热门两两实测 PK（15/15 全组合）**：[苏菲家宽 vs IP Equal](https://ipwhich.com/compare/sufe-vs-ipequal/) · [TAG vs 苏菲家宽](https://ipwhich.com/compare/tag-vs-sufe/) · [TAG vs IP Equal](https://ipwhich.com/compare/tag-vs-ipequal/) · [TAG vs OK云](https://ipwhich.com/compare/tag-vs-okyun/) · [OK云 vs 魔戒](https://ipwhich.com/compare/okyun-vs-mojie/)
- **晚高峰实时监测看板**：[ipwhich.com/live/](https://ipwhich.com/live/) · 公开只读 JSON：[`/api/live/status`](https://ipwhich.com/api/live/status)
- **按月流量自动算账**：[ipwhich.com/plans/](https://ipwhich.com/plans/)（覆盖 13 家服务商 141 条原币种真实报价）
- **买完套餐自测出口纯净度**：打开 [IPure.dev](https://ipure.dev/?utm_source=github&utm_medium=referral&utm_campaign=ipwhich-benchmark-readme) 一键核验当前真实出口纯净度、住宅/机房属性与 AI 适用性。

## 晚高峰实时监测每日战报（自动同步）

<!-- LIVE_RADAR_START -->
> 实时探针看板已上线：[ipwhich.com/live/](https://ipwhich.com/live/)（等待首批探针上报后每日 23:15 自动同步近 7 天晚高峰战报）。
<!-- LIVE_RADAR_END -->

---

## 为什么要开源评测代码？

代理评测最常见的信任痛点是「只给主观打分、不公开怎么测」或「在海外千兆机房跑脱离大陆家庭宽带的虚高速度」。开源 `ipwhich-benchmark` 后，任何用户或开发者都可以：

1. **审计每一项定级规则**：验证 [ipwhich.com](https://ipwhich.com) 上展示的高纯净 IP 数量、实测连通地区、晚高峰网速、Netflix 与 AI 出口探测均由固定脚本与公开阈值生成，不存在人为改分。
2. **在自己的家庭宽带复现**：只需准备好自购的订阅配置或代理凭据，即可在本地 `127.0.0.1` 回环端口复现同一套测试流程。
3. **验证隐私脱敏边界**：导出给前端展示的 JSON 经过内建防泄露校验，绝不包含单个出口 IPv4、订阅链接、节点明文或账号密码。

---

## 评测流水线（4 步公开流程）

```text
[1. 节点准备与本地回环隔离]
   读取本地订阅或单代理配置 -> 仅绑定 127.0.0.1 回环端口（不暴露公网）
   解析国家/地区代码（含国旗 Emoji / 中英文标签）并冻结测速与抽样目标
        │
        ▼
[2. 全量盘点 + 去重出口纯净度抽样]
   逐节点测试实际连通性与出口去重 -> 统计真实连通地区数与独立出口数
   对去重出口调用可插拔 IP 纯净度接口（IPure.dev 模型 + SQLite WAL 预算账本防超额）
        │
        ▼
[3. 家庭宽带晚高峰固定载荷测速]
   强制校验北京时间 20:00–23:00 晚高峰窗口
   对主力地区逐区连测 3 次 25MB 固定载荷（拒收错误 HTML 200），取区中位后算亚太 3 区均值
        │
        ▼
[4. 常用目标站与脱敏导出]
   实测 GitHub / YouTube / Netflix（校验正文非自制剧不可用提示）/ ChatGPT & Claude 边缘出口地区
   通过 scan_secrets.py 校验零 IPv4 / 零凭据后生成脱敏聚合 JSON
```

完整方法论与 S/A/B/C 分级口径请阅读：[docs/METHODOLOGY.md](docs/METHODOLOGY.md) 与 [https://ipwhich.com/about/#benchmark-spec](https://ipwhich.com/about/#benchmark-spec)。

---

## 快速开始

### 环境要求
- Python 3.10+
- `curl`
- `PyYAML`（`pip install -r requirements.txt`）
- 订阅模式需本地安装 `mihomo` 二进制（仅监听 `127.0.0.1` 回环端口）；静态住宅单代理模式无需 `mihomo`。

### 安装与运行单元测试

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 运行全套离线单元测试（无需网络、无需 API Key）
python3 -m unittest discover -s tests -p "test_*.py" -v
```

### 运行一次完整实测（示例）

```bash
# 1. 准备运行目录与冻结抽样目标（订阅文件与 .env 权限建议 0600，绝不提交到 Git）
python3 scripts/benchmark.py prepare \
  --merchant example-vendor \
  --sample-plan "Standard 200GB" \
  --subscription ./subs/example.yaml \
  --run-dir ./runs/example-vendor

# 2. 盘点连通节点与去重出口（如需纯净度评估，配置 PURITY_API_URL 与 PURITY_API_KEY）
export PURITY_API_URL="https://your-purity-api.example.com"
export PURITY_API_KEY="your-api-key"
python3 scripts/benchmark.py inventory --run-dir ./runs/example-vendor

# 3. 晚高峰（北京时间 20:00–23:00）执行 25MB 固定载荷测速
python3 scripts/benchmark.py speed --run-dir ./runs/example-vendor --evening-only

# 4. 运行 5 站连通、Netflix 解锁正文核验与 AI 边缘出口探测
python3 scripts/site_probes.py \
  --run-dir ./runs/example-vendor \
  --mihomo ~/.local/bin/mihomo

# 5. 生成脱敏聚合摘要并做零泄露扫描
python3 scripts/benchmark.py summary --run-dir ./runs/example-vendor
python3 scripts/scan_secrets.py --fail-on-match \
  ./runs/example-vendor/ipwhich-benchmark.json \
  ./runs/example-vendor/site-probes.json
```

### 运行多探针实时监测（Linux / Ubuntu / Windows 通用均衡版）

```bash
# 1. 复制配置模板为 monitor.yaml（已被 .gitignore 忽略，绝不提交）
cp monitor.example.yaml monitor.yaml

# 2. 保存上报令牌（权限 0600，绝不写进 YAML）
mkdir -p ~/.config/ipwhich
printf '%s' '你的LIVE_INGEST_TOKEN' > ~/.config/ipwhich/live_ingest_token
chmod 600 ~/.config/ipwhich/live_ingest_token

# 3. 演练检查脱敏载荷（不上报）
python3 scripts/monitor.py --config monitor.yaml --mode heartbeat --dry-run

# 4. 加入 crontab 每小时自动执行（auto 模式仅在配置的晚高峰小时测速，其余小时仅跑 ~0.5MB 轻量心跳+解锁，且内置月流量熔断保护）
# 15 * * * * cd ~/ipwhich-benchmark && .venv/bin/python scripts/monitor.py --config monitor.yaml --mode auto >> state/monitor.log 2>&1
```

---

## 目录结构

| 路径 | 说明 |
|---|---|
| `scripts/monitor.py` | 跨平台均衡版多探针实时监测脚本（支持云探针与家宽严格隔离、分层心跳/晚高峰测速、SQLite 月流量熔断与零泄露审计） |
| `scripts/sync_live_snapshot.py` | 每日脱敏战报同步脚本（拉取 `/api/live/status` 并自动更新 `live/` 与 `README.md`） |
| `monitor.example.yaml` | 推荐均衡版探针配置模板（含按量套餐自动减半与月流量上限示例） |
| `scripts/benchmark.py` | 3 维实测主引擎（准备、回环节点池、SQLite WAL 预算账本、去重纯净度统计、晚高峰测速与脱敏导出） |
| `scripts/site_probes.py` | 5 目标站探测脚本（GitHub / YouTube / Netflix 正文定级 / ChatGPT & Claude 出口地区与智能分流） |
| `scripts/scan_secrets.py` | 导出文件防泄露审计器（校验零明文 IPv4、零 Token、零凭据） |
| `docs/METHODOLOGY.md` | 完整测试方法论、分级阈值、防误判设计与合规边界 |
| `tests/` | 离线单元测试（覆盖去重、预算幂等、晚高峰时区校验、Netflix 假 200 拦截、AI 出口脱敏等） |

---

## 公开实测数据集与 AI / MCP 实时接入

本引擎在家庭宽带产出的脱敏汇总结果已实时发布在 [ipwhich.com](https://ipwhich.com)，并向开发者、大模型与 AI Agent 开放免费只读读取通道（均已通过零明文 IP / 零凭据脱敏审计）：

- **CC-BY-4.0 脱敏原始实测数据集**：[`https://ipwhich.com/data/benchmarks/latest.json`](https://ipwhich.com/data/benchmarks/latest.json)
- **LLM 直读文档**：[`https://ipwhich.com/llms.txt`](https://ipwhich.com/llms.txt) · [`https://ipwhich.com/llms-full.txt`](https://ipwhich.com/llms-full.txt)
- **结构化 JSON 快照**：[`https://ipwhich.com/catalog.json`](https://ipwhich.com/catalog.json)
- **OpenAPI 3.1 规范**：[`https://ipwhich.com/openapi.json`](https://ipwhich.com/openapi.json)（`/api/v1/recommend`、`/api/v1/merchants/{id}`、`/api/v1/plans`）
- **公开只读 MCP 端点**：`https://ipwhich.com/mcp`（别名 `https://ipwhich.com/api/mcp`，Streamable HTTP JSON-RPC 2.0，提供 `recommend_proxy`、`get_merchant_benchmark`、`search_plans` 三个工具）
- **实测横评报告与接口文档**：[`https://ipwhich.com/guides/2026-home-broadband-benchmark/`](https://ipwhich.com/guides/2026-home-broadband-benchmark/) · [`https://ipwhich.com/about/#ai-access`](https://ipwhich.com/about/#ai-access)

---

## 隐私与合规边界

- 本仓库仅包含中立的代理服务质量与可用性测试脚本，不包含任何客户端分发、订阅链接、付费节点或绕过风控/验证码的代码。
- 对启用自动化验证的网站前端，脚本严格遵守不绕过、不破解原则；AI 站点探测仅读取官方公开 `cdn-cgi/trace` 边缘节点识别的地区码（`loc=`），并立即丢弃任何出口 IP 字段。
- 协议：[MIT License](LICENSE) · 线上实测与比价：[ipwhich.com](https://ipwhich.com) · 出口纯净度一键自测：[ipure.dev](https://ipure.dev/?utm_source=github&utm_medium=referral&utm_campaign=ipwhich-benchmark-readme)。

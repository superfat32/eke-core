# EKE Core

**工程知识引擎 · Engineering Knowledge Engine**

EKE Core 是面向设备手册、技术规格书和维护指南的 Python 检索库。应用提供问题、子问和允许查询的文档版本，EKE Core 在本地逐项检索，把每个子问与原文记录和页码对应起来，再生成可交给语言模型的消息。例如，查询一台泵的额定入口压力和最大出口压力时，调用方可以分别查看两项参数的引文，并核对各自的运行条件。

EKE Core is a Python retrieval library for equipment manuals, specifications, and maintenance guides. An application supplies a question, its subquestions, and the document revisions it may use. The library searches those sources locally and prepares messages for the application's language model. For example, when asking for a pump’s nominal inlet pressure and maximum outlet pressure, the application can trace each value to its own passage, page, and operating conditions.

核心检索使用 SQLite FTS5 和 BM25。已有结构化事实或跨文档关系的应用，可以一并传入型号、版本、适用条件及对应引文。调用方可在发送前检查证据包，并自行选择作答模型。

Retrieval uses SQLite FTS5 and BM25. Applications with compiled facts or documented relationships can also supply model and version information, operating conditions, and supporting quotations. The caller can inspect the evidence packet before sending it to a model of its choice.

## 完整系统问答效果 · Full-system QA results

在同一批 45 道工程问答题上，基础 RAG 和完整 EKE 均使用 DeepSeek V4 Pro 普通模式作答，采用相同的源文档和评分规则。以下为两套系统在各自常规配置下的端到端成绩。公开的 EKE Core 库尚未单独参加这项问答评测。

Baseline RAG and the full EKE system answered the same 45 engineering questions using DeepSeek V4 Pro in standard mode, the same source documents, and the same scoring rules. The figures below are end-to-end results with each system’s standard configuration. The standalone EKE Core library has yet to be evaluated on this QA benchmark.

| 指标 / Metric | 基础 RAG / Baseline RAG | 完整 EKE / Full EKE |
|---|---:|---:|
| 整题内容正确率 / Whole-answer accuracy | 36/45 (80.0%) | 43/45 (95.6%) |
| 整题严格通过率 / Strict pass rate | 22/45 (48.9%) | 31/45 (68.9%) |
| 引用合格率 / Citation pass rate | 24/41 (58.5%) | 33/41 (80.5%) |

内容正确率和严格通过率按全部 45 题计算。引用合格率按其中适用引用评分的 41 题计算，每题计一次。在这批题上，完整 EKE 多答对 7 题，多严格通过 9 题。

Accuracy and strict passes are scored across all 45 questions. The citation metric counts each of the 41 citation-eligible questions once. On this set, full EKE answered seven more questions correctly and achieved nine more strict passes.

## 适用行业 · Industry applications

如果同一个问题的答案会随设备型号、手册版本或运行条件改变，而且工程师需要指出依据在哪一页，EKE Core 就值得考虑。下列例子说明它可以用在哪里；各行业的准确率仍需用本行业资料验证。

Consider EKE Core when the answer depends on the equipment model, manual revision, or operating conditions and an engineer needs to cite the relevant page. These examples illustrate potential applications. Accuracy should be evaluated on each industry's own documents.

| 行业 / Industry | 典型问题 / Example question | 所需资料 / Sources to supply |
|---|---|---|
| 工业制造与自动化 / Manufacturing and automation | 更换驱动器后，原来的编码器接口还兼容吗？ / Does the replacement drive support the existing encoder interface? | 新旧驱动器的接口表、编码器规格及版本说明 / Interface tables for both drives, encoder specifications, and revision notes |
| 通信与网络运维 / Telecom and network operations | 同一个告警码在两版固件中，触发和恢复条件有何变化？ / How did the trigger and clearing conditions for this alarm code change between firmware versions? | 两版告警手册、固件适用范围 / Alarm references for both releases and their firmware applicability |
| 能源与储能 / Energy and battery storage | 电池在两种环境温度下，允许的充电电流上限各是多少？ / What charge-current limit applies at each of two ambient temperatures? | 对应型号的降额表、表头及脚注 / Model-specific derating table, column headers, and footnotes |
| 数据中心与楼宇设施 / Data centers and building services | 同一台 UPS 在半载和满载时，厂家给出的后备时间分别是多少？ / What runtime does the manufacturer specify at half load and full load? | 对应电池配置的负载曲线或续航表 / Load curves or runtime tables for the specified battery configuration |
| 仪器仪表与测试 / Instrumentation and testing | 同一传感器不同量程的精度，是按读数还是按满量程计算？ / For each sensor range, is accuracy specified as a percentage of reading or of full scale? | 量程与精度表、定义和校准条件 / Range and accuracy tables, definitions, and calibration conditions |

例如，UPS 手册可以给出指定配置下的标称后备时间。要回答“这台 UPS 现在还能撑多久”，应用还需要当前负载、电池状态和测量时间。

A UPS manual can establish the specified runtime for a given configuration. Estimating how long an installed unit can run now also requires its current load, battery condition, and the time of measurement.

## 适用方向与实现效果 · Use cases and observed behavior

| 适用场景 / Use case | 可以看到的结果 / Observable result |
|---|---|
| 手册参数查询 / Specification lookup | 离线演示查询记录仪额定输入时，第 1 页的整机原文（12 V DC）排在第 2 页的选配传感器原文（5 V DC）之前。两条记录都保留页码和独立 ID。 / In the demo, the recorder’s 12 V DC specification ranks ahead of the optional sensor’s 5 V DC specification. Both passages retain their own page and ID. |
| 有多个修订版的技术资料库 / Revision-controlled documentation | 调用方可指定允许的文档版本。回归测试中，同一标题的两版资料分别给出 12 V 和 10 V，查询旧版仍然得到旧版原文。 / An application selects the allowed revisions. In the regression test, querying the earlier edition still returns its 12 V passage after a 10 V revision is indexed. |
| 台账与手册联合查询 / Inventory-to-manual lookup | 合成图谱从设备实例经过型号 S 定位到另一份文档中的 12 V DC 参数。查询返回一条两跳路径，两步各有出处；型号 T 的 5 V DC 记录未进入路径。 / The synthetic graph follows an inventory entry to model S and then to its 12 V DC manual entry. Each hop has a source. The 5 V DC entry for model T is excluded from the path. |
| 维护助手中的现场状态追问 / Current-state questions | 调用方标记 `live=True` 后，消息包含 `requires_live_data`，提示作答模型索取现场观察。手册仍可用于查询额定值。 / With `live=True`, the outgoing packet marks the need for a field observation. The manual remains available for specification lookup. |

适合已经有分页原文、需要逐条核查引用的技术文档应用。接入扫描件需先完成 OCR 和分页；判断设备此刻的状态需要应用提供观测数据。以下回归用例可以查看具体输入和预期输出。

This library fits documentation tools that already have page text and need auditable citations. Scans require upstream OCR and page mapping. Current equipment status requires observations supplied by the application. See the [handoff tests](tests/test_handoff.py) and [graph tests](tests/test_graph.py) for executable examples.

## 性能对比 · Performance comparison

同一请求内可能有多个子问查到相同检索词。下表比较公开 Core 的 `source_pages` 在关闭和开启查询内复用时的表现。每个请求做 4 次检索；端到端问答准确率和模型响应时间需要另行评测。

Several subquestions can issue identical searches within one request. This benchmark compares the public Core’s `source_pages` helper with request-local reuse off and on. Each request performs four lookups. The timings cover local retrieval only.

| 每个请求的检索词 / Queries per request | 复用 / Reuse | 后端查询总数 / Backend calls | 中位耗时 / Median | P95 |
|---|---|---:|---:|---:|
| 4 个不同 / 4 distinct | 关 / Off | 240 | 0.71 ms | 1.01 ms |
| 4 个不同 / 4 distinct | 开 / On | 240 | 0.93 ms | 1.50 ms |
| 2 个各查两次 / 2 repeated twice | 关 / Off | 240 | 0.70 ms | 1.18 ms |
| 2 个各查两次 / 2 repeated twice | 开 / On | 120 | 0.56 ms | 0.86 ms |

在重复查询组，后端查询次数减半，中位耗时降低 20%。四个词都不同时，缓存管理使中位耗时增加 0.22 ms。两组逐条比较了前八条返回记录的内容和顺序，均一致。

Reuse halved backend calls and reduced median latency by 20% on repeated queries. With four distinct queries, it added 0.22 ms to the median. The ordered top-eight records matched with reuse on and off for every lookup.

复现条件 / **Reproduction:** Intel Core i7-1360P · Python 3.12.14 · SQLite 3.53.1 · 60 synthetic manuals × 20 pages. Each configuration ran four warm-up requests and 60 measured requests, alternating execution order. After installation, run `python benchmarks/retrieval.py` from the repository root. [基准脚本 / Benchmark source](benchmarks/retrieval.py)

## 安装与运行 · Quick start

需要 Python 3.10 或更高版本，Python 自带的 SQLite 需要支持 FTS5。演示使用虚构的记录仪和传感器规格，可在本机离线运行。

Use Python 3.10 or later with FTS5 enabled in SQLite. The demo runs offline on synthetic recorder and sensor specifications.

```sh
python -m pip install .
eke-demo
```

终端会输出一组可供聊天模型使用的消息。用户消息包含原始问题、子问、对应的原文记录 ID 和引文所在页。演示本身无需 API Key。

The demo prints the messages without calling a model or requiring an API key. Inspect the user message to see the question, subquestions, record IDs, and source pages.

```python
from contextlib import closing
from eke_core.retrieval import PageIndex
from eke_core.handoff import prepare

with closing(PageIndex()) as index:
    edition = index.put_document("Example pump, revision 1", [
        "Nominal inlet pressure is 20 kPa at room temperature.",
        "Maximum outlet pressure is 75 kPa in continuous operation.",
    ])
    result = prepare(index, "What is the nominal inlet pressure?",
                     {"Q1": "nominal inlet pressure"}, sources=[edition])
    print(result["packet"]["evidence"])
```

## 架构 · Architecture

| 环节 | 公开实现 | 接入方式 |
|---|---|---|
| 原文检索 | SQLite FTS5、BM25、来源过滤、版本化记录 ID | 向 `PageIndex` 传入数据库路径可以持久化。相同标题和分页文本重复导入复用原记录。新版本由调用方选择允许的 source hash。 |
| 项目数据接口 | `Engine`、`ProjectAdapter`、检索回执与引文复核 | 有现成知识库的项目可以按协议提供结构化查询和原文定位。引用校验确认引文和出处，语义支持状态单独标记。 |
| 编译事实导航 | 读取已编译的 SQLite 事实，检查来源、字符位置、引文和子问范围 | 给 `prepare` 传入 `fact_db`。事实生成和文档解析由接入项目完成。 |
| 自适应证据选择 | S/G/U 路由、工程属性检查、证据预算约束 | 用 `relations` 传入带来源的关系。先按文档授权过滤，原文与结构化证据共同交付。 |
| 证据密度与计算复用 | 可逆的原文压缩、请求内缓存 | `packing.expand` 还原原文。使用自定义耗时检索后端时，可用 `request_reuse.request_scope` 包住只读快照查询。 |
| 可选图谱 | SQLite 图谱快照、NetworkX 有向关系、限定路径查询和 Personalized PageRank | 使用下方 graph 扩展。每条边保存出处、关系方向及适用条件。 |
| 模型交接 | `prepare` 返回 `messages`、原始证据包及路由记录 | 调用方负责最终模型、现场数据授权、输出与语义校验。 |

| Component | How to use it |
|---|---|
| Page retrieval | Give `PageIndex` a SQLite path to persist pages. Reimporting the same title and pages reuses their records. Pass the allowed source hashes to select revisions. |
| Project integration | Implement `ProjectAdapter` for an existing knowledge base. `Engine` can check a quotation against its source. Whether that quotation supports a particular conclusion is a separate judgment. |
| Compiled facts | Pass `fact_db` to `prepare` to attach facts with matching source records, character offsets, and quotations. The application supplies parsed pages and compiled facts. |
| Evidence selection | The router chooses standard retrieval, graph-assisted selection, or an uncertain route. Pass source-backed `relations` to supplement a subquestion within its evidence budget. |
| Packing and reuse | Use `packing.expand` to restore packed text and `request_reuse.request_scope` to reuse read-only retrieval work within a request. |
| Optional graph | The graph extra provides versioned SQLite snapshots, directed paths, and Personalized PageRank. Each edge carries its source and applicability conditions. |
| Model handoff | `prepare` returns the messages, evidence packet, routing decision, and trace. The application controls model calls, field-data access, and final answer validation. |

### 已编译事实接口 · Compiled facts

交给模型的事实字段为章节、参数、数值、单位、适用型号与版本、工况、例外和已绑定引文。调用方应当预先审核允许使用的文档和字段值。查询设备当前状态时，传入 `live=True` 会在模型消息中标记 `requires_live_data`，提示需要现场观察。

SQLite 文件使用 `PRAGMA user_version=1`，表为 `fact(id, source, data)` 和 `evidence(fact, record)`。`source` 是获准文档哈希，`data` 是包含 `section`、`parameter`、`value`、`spans` 的 JSON。每个 span 保存 `record_id`、`quote`、从零开始的字符位置 `start` 和不含在内的终点 `end`。参见 `tests/test_handoff.py` 中的可运行样例。

The handoff includes the section, parameter, value, unit, applicable model and version, conditions, exceptions, and bound quotations when available. Review the allowed documents and field values before sending them. For a question about current equipment state, pass `live=True` to mark the packet `requires_live_data` and request a field observation.

The SQLite format uses `PRAGMA user_version=1` with tables `fact(id, source, data)` and `evidence(fact, record)`. The source is an allowed document hash. The JSON data contains `section`, `parameter`, `value`, and `spans`. Each span records a `record_id`, a verbatim `quote`, and zero-based character offsets from `start` (inclusive) to `end` (exclusive). See the [working example](tests/test_handoff.py).

### 图谱与回归验证 · Graph demo and tests

```sh
python -m pip install ".[graph]"
python -m eke_core.graph_demo
python -m unittest discover -s tests -v
```

图谱演示覆盖跨文档追溯、相邻端口和方向；测试还覆盖修订回滚、缺失路径、条件冲突、证据预算和引文位置。图谱库和线性代数库通过可选依赖安装。核心检索和消息交接只用 Python 标准库。

关系 ID 由内容计算。更正引文后应使用 `graph.edge` 重新生成关系，再提交快照；旧 ID 与新内容不匹配时，导入会报错。

The graph demo traces relationships across documents and shows which ports connect in which direction. The tests cover revision rollback, missing paths, conflicting conditions, evidence budgets, and quotation offsets. Graph dependencies are optional. Core retrieval and model handoff use the Python standard library.

Relation IDs are derived from their contents. After correcting a quotation, rebuild the relation with `graph.edge` before publishing the snapshot. The importer rejects an ID that does not match the revised content.

## 许可 · License

本项目采用 MIT 许可证。EKE Core is released under the [MIT License](LICENSE).

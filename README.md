# EKE Core

EKE Core 把工程问题转成带原文出处的证据包，供调用方选择的大模型作答。原文、页码、型号和适用条件随证据一起传递。演示数据是虚构的记录仪和传感器规格，可在本机离线运行。

## 安装与运行

需要 Python 3.10 或更高版本，Python 自带的 SQLite 需要支持 FTS5。

```sh
python -m pip install .
eke-demo
```

终端会输出一组可供聊天模型使用的消息。用户消息包含原始问题、子问、对应的原文记录 ID 和引文所在页。演示本身无需 API Key。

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

## 架构

| 环节 | 公开实现 | 接入方式 |
|---|---|---|
| 原文检索 | SQLite FTS5、BM25、来源过滤、版本化记录 ID | 向 `PageIndex` 传入数据库路径可以持久化。相同标题和分页文本重复导入复用原记录。新版本由调用方选择允许的 source hash。 |
| 项目数据接口 | `Engine`、`ProjectAdapter`、检索回执与引文复核 | 有现成知识库的项目可以按协议提供结构化查询和原文定位。引用校验确认引文和出处，语义支持状态单独标记。 |
| 编译事实导航 | 读取已编译的 SQLite 事实，检查来源、字符位置、引文和子问范围 | 给 `prepare` 传入 `fact_db`。事实生成和文档解析由接入项目完成。 |
| 自适应证据选择 | S/G/U 路由、工程属性检查、证据预算约束 | 用 `relations` 传入带来源的关系。先按文档授权过滤，原文与结构化证据共同交付。 |
| 证据密度与计算复用 | 可逆的原文压缩、请求内缓存 | `packing.expand` 还原原文。使用自定义耗时检索后端时，可用 `request_reuse.request_scope` 包住只读快照查询。 |
| 可选图谱 | SQLite 图谱快照、NetworkX 有向关系、限定路径查询和 Personalized PageRank | 使用下方 graph 扩展。每条边保存出处、关系方向及适用条件。 |
| 模型交接 | `prepare` 返回 `messages`、原始证据包及路由记录 | 调用方负责最终模型、现场数据授权、输出与语义校验。 |


### 已编译事实接口

交给模型的事实字段为章节、参数、数值、单位、适用型号与版本、工况、例外和已绑定引文。调用方应当预先审核允许使用的文档和字段值。查询设备当前状态时，传入 `live=True` 会在模型消息中标记 `requires_live_data`，提示需要现场观察。

SQLite 文件使用 `PRAGMA user_version=1`，表为 `fact(id, source, data)` 和 `evidence(fact, record)`。`source` 是获准文档哈希，`data` 是包含 `section`、`parameter`、`value`、`spans` 的 JSON。每个 span 保存 `record_id`、`quote`、从零开始的字符位置 `start` 和不含在内的终点 `end`。参见 `tests/test_handoff.py` 中的可运行样例。

### 图谱与回归验证

```sh
python -m pip install ".[graph]"
python -m eke_core.graph_demo
python -m unittest discover -s tests -v
```

图谱演示覆盖跨文档追溯、相邻端口和方向；测试还覆盖修订回滚、缺失路径、条件冲突、证据预算和引文位置。图谱库和线性代数库通过可选依赖安装。核心检索和消息交接只用 Python 标准库。

关系 ID 由内容计算。更正引文后应使用 `graph.edge` 重新生成关系，再提交快照；旧 ID 与新内容不匹配时，导入会报错。

## 许可

本项目采用 [MIT 许可证](LICENSE)。

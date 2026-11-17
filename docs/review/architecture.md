# 现有项目架构

审查对象是分支 `Berminham`。`main` 上的自然语言顾问仍在这棵树里，批量实验不调用它。

## 模块

| 路径 | 职责 |
|---|---|
| `src/birmingham` | 四人伯明翰规则引擎。`new_game`、`player_view`、`apply`。局面只有 `apply` 能改 |
| `src/experiment/env.py` | 给实验用的环境。按座位给出视图和合法指令，再把选中的指令交给 `apply` |
| `src/experiment/legal.py` | 拼候选指令，只保留 `apply` 接受的那些。引擎里没有现成的合法行动列表 |
| `src/experiment/agents.py` | `random` 与 `heuristic`。只接收视图和合法指令 |
| `src/experiment/runner.py` | 读配置、按种子和座位开局、串行或最多 4 局并行、失败后继续 |
| `src/experiment/store.py` | SQLite 元数据，JSONL 行动轨迹 |
| `src/experiment/report.py` | 单次汇总，以及多次实验的对照表 |
| `src/board_game_agent` | 自然语言顾问。上传规则文本，追问缺失信息，给出建议 |

## 数据流

开局在 `BirminghamEnv` 里完成。每一步控制器读取当前座位的 `player_view` 和合法指令，交给该座位的代理。代理返回一条指令。指令不在合法集合里就记为非法并结束该局；在集合里则 `step`，也就是 `apply`。

行动轨迹写在 `actions.jsonl`，只含代理看到的视图。终局时的完整局面另写在 `controller/<game_id>.json`。元数据、种子、座位和胜负在 `meta.sqlite`。

## 依赖

规则引擎和实验运行只使用 Python 标准库。顾问另依赖 OpenAI 兼容客户端、Pydantic 和 Typer。实验没有引入 Parquet 或并行框架之外的库；有限并行用标准库进程池。

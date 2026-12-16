# 伯明翰实验跑法

实验控制器和规则引擎分开。控制器保存完整局面，用来结算和统计。代理每一步只收到当前座位的 `player_view`，以及这一步 `apply` 会接受的指令列表。

合法指令不是引擎原有的接口。`experiment.legal` 按手牌、钱、网络、煤铁来源和啤酒来源直接拼出当前座位能下的指令，不再逐条调用 `apply`，也不再在 400 次检查后截断。同一局面的列表是稳定的。一次出售会列出这些板块的各种顺序；前面一层的组合不超过 500 组时，再往下多卖一块，所以两块及以内的出售是齐的。

## 跑一批

在仓库根目录：

```powershell
py -3.12 -m experiment run experiments\baseline.json --run-dir experiments\runs\baseline
py -3.12 -m experiment report experiments\runs\baseline
```

`experiments/baseline.json` 跑 2 局：两个随机代理、两个启发式代理，座位每局轮换。同一条命令再执行一次会跳过已经完成或已经失败的对局。中途停在某一局时，该局状态是 `running`，续跑会重打这一局，并清掉它已经写下的行动记录。

目录里有：

- `meta.sqlite`：实验编号、代码版本、规则版本、运行环境、每局种子、座位、终局原因和失败原因
- `actions.jsonl`：代理实际看到的局面、合法指令和它的选择。这里不写别人的手牌，也不写牌堆顺序
- `steps.log`：给人读的逐步记录。每局开头写一次开局市场。每一步写下行动前四家的手牌，这一步的行动，以及行动后该座位的胜利分、收入和收入格、当前煤价和铁价。卖到免费研发的商人时，写明拿掉的产业和等级。这是控制器的副本，不会交给代理
- `report.md`：独胜、未获胜、胜利分、名次分布、座位、两两比较、失败率和决策耗时
- `summary.json`、`games.csv`、`players.csv`：和数据库里的对局记录对应，给后续统计用

完成不足 20 局时，报告只给出这批样本的比例，不写置信区间。`on_error` 只能是 `record`：一局失败会留下记录，后面的对局继续。

`experiments/runs/` 不进入 Git。

## 配置

`game` 目前只能是 `birmingham`。`agents` 要有 4 个，`name` 为 `random`、`heuristic` 或 `board`。`heuristic` 按固定顺序选。`board` 按当前座位看得见的局面给每条合法指令打分，同一局面选法不变。随机代理的 `params.seed` 会加上局号和座位，使每一席的序列可以复现。`concurrency` 默认 1，最大 4。`log_level` 可以是 `debug`、`info`、`warning`。`output` 可以指定结果目录；命令行的 `--run-dir` 优先。`on_error` 省略时按 `record` 处理。

几次实验放在一起看：

```powershell
py -3.12 -m experiment compare experiments\runs\baseline experiments\runs\other
```

`controller/` 里是每局结束时的完整局面，供控制器复盘。代理记录里没有这份文件，也没有别人的手牌。

启发式的固定顺序是：出售、建造（煤、铁优先）、连接、研发、侦查、贷款、跳过。它只提供对照，不代表较强水平。

煤铁价格轨和商人牌的组成见 `docs/goals-and-approach.md` 的「伯明翰的开局市场」。某一局的具体摆法写在该局 `steps.log` 开头，只写一次。

## 和 main 上顾问的关系

`main` 上的 `board_game_agent` 用自然语言给一名玩家建议，不驱动这套规则引擎。批量对局只调用 `src/birmingham`。

## 训练

训练代码在 `src/train`。它不读别人的手牌，也不读牌堆顺序。每一步把当前座位的 `player_view` 编成固定长度的局面，把这一步的每条合法指令编成固定长度的着法。网络给每条着法一个分数，再另给这个座位一个终局价值。

奖励在终局才有。四个人名次不同时，从先到后是 +1、+1/3、−1/3、−1。并列的座位平分这些名次所占的奖励，四个人的奖励加起来是 0。自我对弈用这个奖励减去价值做基线，更新刚才选过的着法。

本机确认链路：

```powershell
py -3.12 -m pip install -e ".[train]"
py -3.12 -m train smoke
```

带 NVIDIA 驱动的 Linux 机器先在仓库根目录执行 `bash scripts/deploy_train.sh`。它会装上训练依赖、确认 PyTorch 看得到 CUDA，并用 GPU 试跑一局。然后：

```bash
python3 -m train run --device auto --games 8 --iterations 5 --out train/runs/run
```

检查点是 `checkpoint.pt`。放进实验配置时写成：

```json
{"name": "net", "params": {"checkpoint": "train/runs/run/checkpoint.pt", "device": "cpu"}}
```

特征布局和规则版本记在检查点里。布局、长度或规则版本和当前代码不一致时，加载会拒绝这个文件。侦查按打出顺序记三张牌，研发按顺序记两项。一次出售只按顺序记下前四笔；煤、铁和修路用的啤酒各记下前两个来源。再往后的差别，着法向量里会并到一起。

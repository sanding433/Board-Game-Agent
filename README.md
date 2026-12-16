# Board Game Agent

目标是让代理从某一名玩家的座位选出较优着法，并用可复现的对局比较策略、座位和规则是否失衡。伯明翰是第一副用来检验的棋。追求的是该座位在合法信息下的好着。

当前做法是局面只由规则引擎修改。人和代理提交同一种 JSON 指令，引擎判定能否成立并完成结算。批量实验在引擎外面进行：代理每一步只看到自己的 `player_view` 和该步合法指令。

这条分支是 `Berminham`。`main` 上的自然语言顾问还在本分支里，它不驱动规则引擎。

## 安装

需要 Python 3.11+。

```powershell
py -3.12 -m pip install -e ".[dev]"
copy .env.example .env
```

`.env` 里的 `DEEPSEEK_API_KEY` 只给下面的顾问命令使用。规则引擎和批量实验不需要它。

## 规则引擎

热座命令行和代理走同一个 `apply`。指令里不写座位。非法指令会留下原来的局面。

```powershell
py -3.12 -m birmingham new --seed 1 甲 乙 丙 丁
py -3.12 -m birmingham show
py -3.12 -m birmingham play
```

对局中输入 `市场` 查看煤铁和商人，`quit` 退出。轮到下一位时清屏，回车后才显示该座位的手牌。

字段说明见 `docs/superpowers/specs/2026-11-06-birmingham-command-fields.md`。目标和调用约定见 `docs/goals-and-approach.md`。

## 批量实验

```powershell
py -3.12 -m experiment run experiments\baseline.json --run-dir experiments\runs\baseline
py -3.12 -m experiment report experiments\runs\baseline
```

`experiments/baseline.json` 用两个随机代理和两个启发式代理打 2 局，座位按局轮换。同一条命令再执行会跳过已结束的对局。`concurrency` 默认 1，最多 4。结果在 `experiments/runs/`，不进入 Git：

- `meta.sqlite`：实验编号、代码版本、种子、座位、终局和失败原因
- `actions.jsonl`：代理实际看到的局面和它的选择
- `report.md`、`summary.json`、`games.csv`、`players.csv`：胜负、分数、名次、座位和两两比较

完成不足 20 局时不写置信区间。配置和续跑见 `docs/experiment.md`。

## 训练

自我对弈学的是当前座位的策略和终局名次，只读 `player_view` 和合法指令。本机没有 GPU 时先把这条链路跑通：

```powershell
py -3.12 -m pip install -e ".[train]"
py -3.12 -m train smoke
```

`train smoke` 用 CPU 下一局、更新几次，并把检查点写到 `train/runs/smoke/checkpoint.pt`。这个目录不进入 Git。

租到带 NVIDIA 驱动的 Linux 机器后，在仓库根目录执行：

```bash
bash scripts/deploy_train.sh
```

脚本沿用当前环境里已经装好的 CUDA 版 PyTorch。没有的话，按 `nvidia-smi` 报告的 CUDA 版本安装，再用 GPU 试跑一局。试跑结果在 `train/runs/deploy-smoke/`，不进入 Git。驱动版本对不上安装包时，先设置 `TORCH_CUDA`（例如 `cu124`）再运行。确认环境后开始训练：

```bash
python3 -m train run --device auto --games 8 --iterations 5 --out train/runs/run
```

`--device auto` 有 CUDA 就用 GPU。训完可以让检查点坐 p0，对其余三个启发式评估：

```powershell
py -3.12 -m train run --device auto --eval 2 --games 4 --iterations 1
```

检查点也可以放进实验配置，`name` 为 `net`，`params.checkpoint` 指向该文件。规则版本、特征布局或长度和当前代码不一致时，加载会拒绝这个文件。桌面上那份 40 局的 `checkpoint.pt` 是旧结算，不能接着训。

## 自然语言顾问

顾问用 DeepSeek 阅读规则文本，并按玩家叙述给出建议。它维护自己的会话，不调用 `src/birmingham`。

```powershell
py -3.12 -m board_game_agent new --name toy
py -3.12 -m board_game_agent rules fixtures\toy_game\rules.md
py -3.12 -m board_game_agent say "进入 play，轮到我"
py -3.12 -m board_game_agent advise
py -3.12 -m board_game_agent status
```

缺手牌、资金、阶段或当前座位时会先追问。安装后也可以用入口 `bga`。

## 测试

```powershell
py -3.12 -m pytest -q
```

顾问测试默认 mock，不访问网络。

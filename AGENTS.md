# FlowPilot 开发协作指南

<a name="scope-and-security"></a>

## 范围与安全

- 首先检查工作树。保留与当前任务无关的修改，并将工作范围限制在当前 Issue。
- 将路线图中的条目视为计划。仅在当前 Issue 确有需要时添加依赖。
- 使用 Python 3.11 的 `flowpilot` Conda 环境。不要使用 venv、Poetry 或 uv 另建虚拟环境。
- 不要将密钥等机密信息写入代码、日志、测试或示例。在 `.env.example` 中使用占位符。
- 不要检查仓库外部的个人文件或凭据。
- 许可证相关决定由项目所有者作出。

<a name="code-and-verification"></a>

## 代码与验证

- 包代码保留在 `src/flowpilot` 中，测试保留在 `tests` 中。
- 优先采用小型、带类型标注的函数和显式错误处理。确保导入模块没有副作用。
- 对行为变更添加测试。使用确定性测试数据和模拟外部服务。
- 交付前执行 `python -m pytest`、`python -m ruff check .` 和 `python -m ruff format --check .`。
- 报告实际结果及任何未执行的检查。行为改变时，更新 README 和更新日志的 Unreleased 部分。

## Git

- 交付前检查 `git status --short` 及相关差异。
- 仅在明确要求时执行提交或推送。每次提交聚焦于一项变更。
- 使用 Conventional Commits 规范，例如 `chore: initialize Python package (#001)`。

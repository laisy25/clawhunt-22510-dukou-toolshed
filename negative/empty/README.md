# negative/empty —— 空提交（预期不通过）

无应用、无 `package.json`、无 `build/index.js`。用于标定候选缺失/构建失败时 verifier 的口径：

- `run_verifier.py` 构建阶段失败（`VERIFIER_BUILD_OK=0`）→ 全部用例在夹具处失败（不是跳过、不是默认通过）；
- `RESOLVED: false`、`passed 0/55`；具体以 `evidence/empty.json` 为准。

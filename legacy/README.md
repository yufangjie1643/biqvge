# legacy/

旧版脚本（2025-05），已被 `biqudl/` 包取代，仅供对照参考：

- `testaria2.py`  —— 纯 aria2c 方案（提取/下载/合并耦合，时间戳目录，轮询猜下载完成）
- `testaria2c.py` —— 含 Selenium 的试验版本（biqudl 的 `--render js` 计划吸收其逻辑）

新工具已修复旧版两个真实缺陷：

1. bie5 站章节子分页 `N_M.html` 从未下载，导致每章只有一半内容
2. 目录多分页链接互相覆盖

不再维护。迁移方式：`biqudl <书籍目录页URL>`。

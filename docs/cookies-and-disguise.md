# 伪装与 Cookie 指南

## 浏览器伪装（--client）

`--client` 生成**整套**请求头指纹，UA 与 `sec-ch-ua` 系列自我一致（这是伪装的关键：
Chrome 的 UA 说 131，`sec-ch-ua` 就必须是 131，否则秒被识破）。

| profile | 特征 |
|---|---|
| `chrome` | Windows Chrome + sec-ch-ua + sec-fetch-* |
| `edge` | Edge/Chromium + Microsoft Edge client hints |
| `firefox` | Firefox 133（无 sec-ch-ua，有 Sec-Fetch-*） |
| `safari` | macOS Safari |
| `ios` | iPhone Safari（移动 UA，无 client hints） |
| `android` | Android Chrome Mobile + `sec-ch-ua-mobile: ?1` |

移动站自动切换：目标是 `m.` / `wap.` / `mobile.` 域名且未显式指定 `--client` 时，
自动用移动 UA（移动站正文常更干净）。

```bash
biqudl --client ios URL
```

自定义 UA（覆盖 profile）：

```bash
biqudl --user-agent "Mozilla/5.0 ..." URL
```

## Cookie：文件方式（--cookies）

浏览器扩展（如「Get cookies.txt LOCALLY」）导出 **Netscape 格式** cookie 文件：

```bash
biqudl --cookies cookies.txt URL
```

aria2c 下载器会自动把 cookie 导出并经 `--load-cookies` 传递，两路一致。

## Cookie：浏览器直读（--cookies-from-browser）

直接读本机浏览器的 cookie 库（含解密）：

```bash
biqudl --cookies-from-browser firefox URL
biqudl --cookies-from-browser chrome:Default URL
```

| 浏览器 | 方式 |
|---|---|
| chrome / edge / brave / vivaldi / chromium | Windows DPAPI 解密（v10/v11） |
| firefox | 直读 `cookies.sqlite`（含 WAL 合并） |

**已知限制**：

- Chrome 127+ 的 v20 app-bound encryption 无法直接解密——报错会提示改用扩展导出
- 浏览器运行中 cookie 库可能被锁：自动多级兜底（复制 → 读字节 → immutable 直连），
  仍失败时报错提示关闭浏览器
- 安全约定：任何日志都不打印 cookie 值（`-v` 时 cookie 名可见、值打码）

## 反爬对策

- 403/429/503 自动退避重试（尊重 `Retry-After`，指数 + 随机抖动），`-r` 控制次数
- `--sleep-requests 0.5` 请求间隔（带抖动），礼貌抓取降低触发频率
- 高频被封时：换 `--client`、带 cookie 登录态、或 `--proxy` 换出口

## 常见问题

| 症状 | 处理 |
|---|---|
| 会员章 403 | 带登录态：`--cookies-from-browser` 或导出 cookie 文件 |
| 全站 403 | 换 `--client`；个别站对 TLS 指纹敏感（可选功能，见 TASKS 3.6） |
| 读取浏览器报"锁定" | 关闭浏览器后重试 |
| 报 v20 无法解密 | 用扩展导出 Netscape 文件 |

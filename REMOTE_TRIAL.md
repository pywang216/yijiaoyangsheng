# 远程体验说明

## 当前测试地址

小程序已配置为访问：

`https://involvement-elegant-ladies-may.trycloudflare.com`

该地址通过 Cloudflare Quick Tunnel 转发到本机 FastAPI 的 `127.0.0.1:8000`，已验证可通过 HTTPS 读取消息列表和消息详情。

这是比赛前联调用的临时地址：保持 Cloudflare Tunnel 进程运行时有效；进程停止或重启后会得到新地址。新地址生成后，只修改 `miniprogram/utils/request.js` 中唯一的 `BASE_URL` 常量并重新编译小程序。

## 远程体验前的启动顺序

1. 在 `backend` 目录启动后端，并只监听本机：

   ```powershell
   uvicorn main:app --host 127.0.0.1 --port 8000
   ```

2. 另开一个终端，启动临时 HTTPS 隧道：

   ```powershell
   & 'C:\Program Files (x86)\cloudflared\cloudflared.exe' tunnel --no-autoupdate --url http://127.0.0.1:8000
   ```

3. 从命令输出复制 `https://...trycloudflare.com` 地址，替换 `miniprogram/utils/request.js` 的 `BASE_URL`，然后在微信开发者工具重新编译。

`backend/.env` 中的 `DEEPSEEK_API_KEY` 只由后端进程读取，不能复制到小程序，也不应提交到代码仓库。

## 微信开发者工具远程联调

1. 导入 `miniprogram` 目录；项目已包含 AppID。
2. 重新编译后，在模拟器中分别打开“家长端”和“教师端”。
3. 家长端提交一条诉求；教师端点击“刷新任务”，处理后家长端点击“刷新结果”。
4. 需要队长在自己的微信中查看时，在开发者工具选择“预览”，用已加入项目成员的微信扫描二维码。

项目的本地配置已启用 `urlCheck: false`，用于开发者工具中的临时隧道联调。

## 体验版发布前必须完成的账户侧配置

临时 `trycloudflare.com` 地址会变化，且不应作为长期微信合法域名。要生成稳定的微信“体验版”，队长需要准备可控的 HTTPS 域名，并在微信公众平台的“服务器域名”中登记该域名为 request 合法域名。随后使用 Cloudflare Named Tunnel 或已开放 443 端口的反向代理将该固定域名转发到 FastAPI，并把 `BASE_URL` 改为该固定 HTTPS 地址。

这一步需要微信公众平台和域名/Cloudflare 账户权限，不能由项目代码替代。

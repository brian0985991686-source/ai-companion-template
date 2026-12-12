# AI 陪伴角色模板（Discord＋手機網頁＋Windows Live2D 桌寵）

> **本專案部分程式派生自以下作品，依其授權要求寫在第一屏：**
> - 記憶（會淡忘的長期記憶、記憶星圖）派生自 [dsh-fish-memory](https://github.com/Yuuyuko-uu/dsh-fish-memory)，原作者 **Yuuyuko-uu**
> - 心情派生自 [dsh-feiyu-mood](https://github.com/Yuuyuko-uu/dsh-feiyu-mood)，原作者 **Yuuyuko-uu**
> - 擲骰主動搭話派生自 [dsh-speak-up](https://github.com/Yuuyuko-uu/dsh-speak-up)，原作者 **Yuuyuko-uu**
> - 陪看（讀字幕）派生自 [dsh-fish-buddy](https://github.com/Yuuyuko-uu/dsh-fish-buddy)，原作者 **Yuuyuko-uu**
>
> 以上檔案依「Yuuyuko-uu 插件许可 1.2」使用（全文：[`LICENSES/Yuuyuko-uu-plugin-license-1.2.txt`](LICENSES/Yuuyuko-uu-plugin-license-1.2.txt)），
> 改了哪些見 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md#a-派生程式碼)。
> 身體系統改寫自 [dsh-fatfish-endocrine](https://github.com/shiliman/dsh-fatfish-endocrine)（shiliman，MIT）；
> Live2D 舞台程式來自 [大肥鱼 Live2D 桌宠](https://github.com/FULASKA/-live2d-)（FULASKA，MIT）。

養一隻屬於你自己的 AI 角色：她住在雲端（Render），在 Discord 跟你聊天、寫日記、提醒你、陪你玩遊戲；
手機打開網頁就能看到 Live2D 的她、跟她講話；電腦上還能讓她站在桌面上。三邊共用同一份記憶。

**這個倉庫不含**：任何 Live2D 模型、Live2D Cubism Core、API 金鑰、別人的貼圖或背景圖。
這些都要你自己依照各自的條款取得，說明書會一步一步帶你做。

## 先看這裡

| 想做什麼 | 看哪份 |
|---|---|
| 她會做哪些事 | [docs/01_功能清單.md](docs/01_功能清單.md) |
| 從零架起來（GitHub、Discord、Render、AI 金鑰） | [docs/02_從零部署.md](docs/02_從零部署.md) |
| 所有環境變數、開關 | [docs/03_設定總表.md](docs/03_設定總表.md) |
| 換名字、換個性、換外觀、換 Live2D 皮、換聲音 | [docs/04_換人設換皮換聲線.md](docs/04_換人設換皮換聲線.md) |
| 電腦桌面版 | [docs/05_桌面版.md](docs/05_桌面版.md) |
| 每個帳號、金鑰怎麼申請，條款要注意什麼 | [docs/06_帳號與金鑰申請.md](docs/06_帳號與金鑰申請.md) |
| **遇到問題、踩過的坑、未來可能壞掉的地方（症狀→原因→怎麼修）** | [docs/07_常見問題與踩過的坑.md](docs/07_常見問題與踩過的坑.md) |
| 用了誰的東西、授權、致謝 | [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) |

## 資料夾

```
cloud/      ← 部署到 Render 的程式（Discord bot＋手機網頁）。Render 的 Root Directory 設成 cloud
  persona/    ← 角色設定：character.json（名字、稱呼、聲線、模型位置）、persona.txt（個性）、look.txt（外觀）
  webapp/     ← 手機網頁（Live2D 舞台在 webapp/stage/，模型放 webapp/models/，不要推到公開倉庫）
desktop/    ← Windows 桌面版（放到 Live2D 桌寵程式 Demo.exe 旁邊）
  persona/    ← 桌面版離線時用的角色設定（跟 cloud/persona 保持一樣）
docs/       ← 說明書
LICENSES/   ← 第三方授權全文
```

## 授權

- 本倉庫**自己的程式碼**：MIT（見 [LICENSE](LICENSE)）。
- **例外**：派生自 Yuuyuko-uu 的檔案（`fish_memory.py`、`feiyu_mood.py`、`fish_cloud.py`、`body_cloud.py` 的心情部分、
  `desktop/extras.py`、`desktop/watch_along.py`、`desktop/import_memory.py`、`memory_map.html`）依
  「Yuuyuko-uu 插件许可 1.2」，**不是 MIT**。你再散布時要照那份許可的第 5 條做。
- `cloud/webapp/stage/`、`cloud/webapp/vendor8/` 是第三方程式，各自 MIT（見 THIRD_PARTY_NOTICES）。
- 這份說明不是法律意見。各服務條款會改，請以官方最新版為準。

## 公開分享你改過的版本之前

- [ ] 倉庫裡沒有 `.env`、任何金鑰（`settings.txt` 只能是金鑰空白的版本）
- [ ] 沒有 Live2D 模型（`.moc3`、`.model3.json`、貼圖）、PSD、Cubism Core（`live2dcubismcore.min.js`、`Live2DCubismCore.dll`）
- [ ] 沒有別人的貼圖、背景圖、音樂
- [ ] README 第一屏的派生聲明還在，`LICENSES/` 和 `LICENSE-fish-memory.txt` 沒刪沒改
- [ ] 你的人設裡沒有真實姓名、學校、住址等個資

## 免責

她的「身體」「生理期」「生病」「藥」都是**角色扮演用的行為刻度**，不是醫學資訊，不能拿來判斷你自己的身體狀況或用藥。

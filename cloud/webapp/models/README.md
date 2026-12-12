# Live2D 模型放這裡（不要推到公開倉庫）

資料夾結構：`webapp/models/<模型名>/<模型名>.model3.json`（加上 .moc3、貼圖、動作、物理檔）。
然後把 `persona/character.json` 的 `live2d.model_url` 改成 `/models/<模型名>/<模型名>.model3.json`。

模型的授權請照模型作者的規定。多數模型**禁止再散布**，所以：
- 公開倉庫：不要放模型，改用 Render 環境變數 `MODEL_ZIP_URL`（見 `setup_assets.py`）。
- 私人倉庫：可以放，但仍以作者規定為準。

網頁版會把 `/models/` 放在密碼（`WEB_ACCESS_TOKEN`）後面，避免別人從你的網址下載。
可選：`webapp/models/expressions.json` 可以放額外的表情配方（格式見 docs/04）。

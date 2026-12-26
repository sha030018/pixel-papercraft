# Pixel Papercraft

一个**离线、单文件、零依赖**的 Minecraft / LEGO 纸模（纸膜）图纸生成器，打开即可生成可打印的 A4 纸模图纸。

## 快速开始

| 方式 | 操作 |
| --- | --- |
| Windows 双击版 | 下载 `PixelPapercraft.exe`，双击运行（自动在默认浏览器打开） |
| 浏览器版 | 用 Chrome / Edge 直接打开 `pixel-papercraft.html` |

两种版本功能完全一致，**完全离线可用**，不需要安装任何依赖。

> `PixelPapercraft.exe` 未做代码签名，Windows SmartScreen 首次运行可能提示「Windows 保护了你的电脑」，点 **更多信息 → 仍要运行** 即可；若不想点，直接使用 HTML 版。

## 功能

- **Minecraft 角色**：64×64 / 64×32 皮肤 UV 映射，支持上传 PNG、按角色名从 **LittleSkin**（`littleskin.cn/skin/角色名.png`）或 **Mojang / mc-heads.net** 在线获取皮肤；Model 默认 Auto，**按角色名自动匹配 Slim / Wide**（自定义偏好记忆 > 内置角色名表 > 默认 Wide，Mojang 源额外读取官方档案 `metadata.model`），手动选一次即记住该角色名，点「重置」清除；Overlay 外层可点击开关
- **生物模板**：Creeper / Pig / Enderman，使用原版 64×32 皮肤
- **Minecraft 方块**：
  - 221 种 Minecraft 1.20.4 原版 16×16 贴图，中英文搜索 + 7 类分类筛选
  - 199 种整块预设（含草方块、原木、TNT、工作台、熔炉、烟熏炉等顶/侧/底差异方块）
  - 逐面贴图 / 全部面 / 四侧面 / 顶底批量贴面，旋转、翻转、染色、擦除、自定义贴图
  - Block / Slab / Stair / Fence 四种真实几何
- **LEGO 积木**：1×1 – 8×6 stud，Brick / Plate / Tile，20 种经典配色 + 自定义取色，可折起的独立凸点纸片
- **图纸输出**：A4 多页自动装箱分页、裁切线 / 折痕 / 粘口、方向标记、面片编号、SVG / PNG 导出与直接打印

## 文件说明

- `pixel-papercraft.html` — 完整生成器的源代码，单文件，可直接修改或双击用浏览器打开
- `PixelPapercraft.exe` — 约 212 KB 的 Windows 单文件启动器，内嵌了上面的 HTML，双击即用，可单独拷贝分发
- `littleskin_scraper.py` — 配套的 LittleSkin 批量皮肤下载器（Python 3 标准库，零依赖），仅调用 LittleSkin 官方公开只读 API，支持批量下载、披风、限速、PNG 完整性校验、`manifest.json` 清单、`--base64` data URI 导出，以及按角色名匹配模型（与生成器共用内置名单、自动读取当前目录 `models.json` / `--model-map` 自定义 JSON / `--model` 强制指定）

```bash
python littleskin_scraper.py Steve Notch --cape --json --base64
python littleskin_scraper.py MySkin --model-map models.json --json   # models.json: {"MySkin": "Slim"}
python littleskin_scraper.py MySkin --model Slim --json              # 强制指定模型
```

## 打印建议

打印时选择 **A4 实际大小（100%，不要缩放适应页面）**，使用 160–200 g 卡纸，按折痕压线后沿粘口组装。

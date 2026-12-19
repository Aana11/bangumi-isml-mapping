# Bangumi × ISML 角色映射

Independent, bidirectional International Saimoe League → Bangumi character index. Python 3.12+, no account or API key required.

将[国际最萌大会](https://internationalsaimoe.moe/)的参赛身份与 [Bangumi](https://bgm.tv/) 角色 ID 关联。非官方项目。第三方可以直接消费 [索引](data/mapping.json)、[待核队列](data/unmatched.json) 和 [统计](data/stats.json)，无需运行采集器。

## 使用边界

代码和文档适用 [MIT](LICENSE)。本项目对自制映射编排中有权许可的部分采用 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)，请注明 Aana11/bangumi-isml-mapping、版本和修改。代码许可不覆盖数据。

- [Bangumi Archive](https://github.com/bangumi/Archive) 的 Wiki 由用户贡献，遵循 [Bangumi 版权声明](https://bgm.tv/about/copyright) 的 CC BY-SA 与第三方权利限制，版本按来源适用。本项目用姓名及出演关系计算 ID 关联，未转载 Wiki 正文。
- [ISML 宪章](https://internationalsaimoe.moe/rules/2026/constitution)未明确授予批量转载。仅发布自行计算的身份指纹、ID 关系、状态和汇总，不发布原始名单、姓名、作品文本、头像、票数或网页。指纹可由公开信息重算，不能当成保密技术。未获得 ISML 对原始资料的再分发许可，项目许可也不授予此类权利。请按来源条款使用，有异议可提交 Issue。

## 第一次全量验证

2026-12-19，使用 2026-12-15 的 Archive。此表是首次实验记录。后续覆盖见 [stats.json](data/stats.json)，逐年数字在 groups 下。

|范围|去重身份|自动|维护者校正|待核|关联率|
|---|---:|---:|---:|---:|---:|
|2008–2026 画廊|260|239|8|13|95.00%|
|2026 提名及结果|837|792|11|34|95.94%|
|其中结果页|692|649|10|33|95.23%|
|其中提名表|671|644|8|19|97.17%|
|合并去重|904|856|13|35|96.13%|

各行重叠。自动关联率 94.69%，关联到 869 个不同 Bangumi 角色。35 个保留项中，19 个有多位候选，12 个缺少充分的作品证据，4 个姓名未命中。组合荣誉 8 组，16 个成员全部有独立映射。按 SHA-256 排序抽取 64 个自动关联，复核姓名、异名和出演作品，64 个相符，其中 10 个存在同名或别名候选。此为同源抽查，不能推出全库准确率。见[验证记录](VALIDATION.md)。

## 直接使用

下载同一 Git commit 下的 [mapping.json](data/mapping.json) 和 [manifest.json](data/manifest.json)，校验文件 SHA-256。稳定地址格式为
`https://raw.githubusercontent.com/Aana11/bangumi-isml-mapping/<commit>/data/mapping.json`。也可下载 [Releases](https://github.com/Aana11/bangumi-isml-mapping/releases) 中的版本快照。没有任何运行时上游依赖。

```sh
python -m scripts.query asset 1506
python -m scripts.query bgm 35615
python -m scripts.query team 457
python -m scripts.query key i-b34d240a81b86019f52a14e09e9c82e2
```

上述第一条返回角色 35615，第二条返回其身份列表。第三条按画廊编号查询组合成员，依次为 74255、74254。还可使用 `python -m scripts.query label "姓名" "系列"`，传入同一语种页面的主名和作品名。asset 是页面资源线索，不是官方保证的永久编号。歧义时返回全部候选，不能默认取第一项。

```python
import json
from pathlib import Path
from scripts.match import identity

index = json.loads(Path("data/mapping.json").read_bytes())
assert index["schema"] == 1
for key in index["lookup"].get(identity("asset", "1506"), []):
    print(key, index["forward"].get(key))  # None 表示待核
print(index["reverse"].get("35615", []))
```

## 本地运行

在仓库根目录执行，建议单独虚拟环境。query 仅需标准库。完整更新需访问上游，预留至少 1 GB 磁盘和足够内存。优先使用已发布索引，避免重复抓取。

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m scripts.update
python -m scripts.update --offline
```

首次读取主站导航、历届画廊及当届中日双语页面，校验 [Archive 最新描述](https://raw.githubusercontent.com/bangumi/Archive/master/aux/latest.json) 的文件名、大小和摘要。只用公开统计，不访问投票和账号。遵守 robots 和来源限频。网络失败不更新公开结果。中断后可在确认同一批次时用 `python scripts/sources.py 2026 --resume` 恢复页面收集，再在已有本地 Archive 目录的情况下离线重建。离线模式要求上次成功的本机缓存。

## 更新和版本

[GitHub Actions](.github/workflows/update.yml) 每周三 UTC 01:27（北京 09:27）检查周更，手动 Run workflow 可随时补跑。校正文件推入 main 也触发。PR 只跑离线测试。在线任务只在 main 执行，不保存上游缓存为 Actions 产物，写权限仅交给独立发布任务。只提交四个指定 JSON，输出相同则不产生提交。

同一工作目录以 Archive 摘要、匹配代码、姓名和作品证据决定增量重算。新 runner 首次全量构建，之后离线重放。周更 Archive 变化时全库重新核验，手工确认优先，不因新候选改写已确认 ID。换届时先验证新页面与上一届留存身份，按贡献指南迁移。不能把缺页当成角色退赛或删除。

只核验已提交快照时勾选 snapshot_only，跳过上游采集。发布时手动勾选 publish，或设置仓库变量 PUBLISH_DATA_RELEASES=true。版本标签为 mapping-v1-加最近一次清单变更的完整提交哈希。标签指向首次发布该份数据的已验证 main 提交，可能包含数据生成后的文档与工具改进。同版不重复发布。兼容字段新增保持主版本，不兼容调整升级 schema 和标签前缀。旧提交与 Release 可供回滚。

[字段与算法](FORMAT.md) · [贡献指南](CONTRIBUTING.md) · [首次验证](VALIDATION.md)

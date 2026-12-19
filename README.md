# Bangumi × ISML 角色映射

Independent, bidirectional International Saimoe League → Bangumi character index. Python 3.12+, no account or API key required.

将[国际最萌大会](https://internationalsaimoe.moe/)的参赛身份与 [Bangumi](https://bgm.tv/) 角色 ID 关联。非官方项目。第三方可以直接消费 [索引](data/mapping.json)、[待核队列](data/unmatched.json) 和 [统计](data/stats.json)，无需运行采集器。

## 使用边界

代码和文档适用 [MIT](LICENSE)。本项目对自制映射编排中有权许可的部分采用 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)，请注明 Aana11/bangumi-isml-mapping、版本和修改。代码许可不覆盖数据。

- [Bangumi Archive](https://github.com/bangumi/Archive) 的 Wiki 由用户贡献，遵循 [Bangumi 版权声明](https://bgm.tv/about/copyright) 的 CC BY-SA 与第三方权利限制，版本按来源适用。本项目用姓名及出演关系计算 ID 关联，未转载 Wiki 正文。
- [ISML 宪章](https://internationalsaimoe.moe/rules/2026/constitution)未明确授予批量转载。仅发布自行计算的身份指纹、ID 关系、状态和汇总，不发布原始名单、姓名、作品文本、头像、票数或网页。指纹可由公开信息重算，不能当成保密技术。未获得 ISML 对原始资料的再分发许可，项目许可也不授予此类权利。请按来源条款使用，有异议可提交 Issue。

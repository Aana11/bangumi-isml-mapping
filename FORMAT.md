# Schema 1

所有公开文件为 UTF-8 JSON，取自相同提交。映射为自行生成的跨站关系，资源号仅用于定位，不能将项目指纹作为 ISML 官方 ID。下游须允许一对多、待核和键迁移。

## 数据文件

|文件|内容|
|---|---|
|manifest.json|schema、files，下列三份 JSON 的原始字节 SHA-256。不要重新格式化后再校验。|
|mapping.json|schema、forward、reverse、lookup、teams、quarantine、seasons、checks。|
|unmatched.json|schema、entries。键为项目身份，值为 reason 和可选 previous。|
|stats.json|schema、algorithm、archive、archiveSha256、season、awardCards、pages、emptyPages、distinctBangumi 和 groups。|
|overrides.json|版本控制的输入数组，不是下游 API。|

- forward 为身份键到 {id: 正整数, method: auto 或 manual} 的字典。reverse 使用十进制字符串形式的 Bangumi 角色 ID，值为身份键数组。官方详情链接使用 https://bgm.tv/character/ 加数字。
- lookup 用 label 或 asset 指纹查询身份键列表。teams 用 team 指纹查询按展示顺序排列的成员身份列表。空列表表示未知。存在身份但没有 forward 时查询 unmatched，不要猜测 ID。
- quarantine 留存冲突前的 ID，不参与反向查询。unmatched 原因包括 name（无姓名候选）、work（无出演证据）、ambiguous（多解）、blocked（主动禁配）、conflict（既有自动关联与新证据不符）。冲突恢复原证据或完成校正前不接受新 ID。
- groups 按身份去重计数。all 为并集，honors 为获奖身份，各四位年份为当年获奖身份，current 为当季 results 与 nominations 并集，未出现的状态视为 0。自动率分子为 auto，覆盖率分子为 auto + manual，分母为组内全部状态之和。

## 键的生成

以 [identity](scripts/match.py) 为准。字段分别执行 Unicode NFKC、casefold，只保留 Python isalnum 为真的字符。按顺序以单个 LF 连接，不加尾换行。取 UTF-8 的 SHA-256 前 32 个小写十六进制字符，前置类型及连字符。

|类型|输入顺序|
|---|---|
|i|日文页主名、日文页作品、中文页主名、中文页作品|
|label|同一语种主名、作品名，中文或日文|
|asset|公开 avatar/main 的数字文件名去扩展名，或画廊文件名中对应的成员数字|
|team|画廊原编号，例如 NO.457|

不含赛季，完全相同的双语身份跨年复用。官方修正标签时，仅当同一唯一资源号和至少一个未变的完整主名+作品标签均唯一指向同一个既有身份、且仅有一个新键接续该身份时，保留既有身份键及历史标签，补充当前标签；匹配仍须按 Archive 校验原 ID。其余相同资源线索指向多个身份或同一身份出现不同资源号会阻止更新，须人工核对。无资源线索时无法区分四字段完全同形的两个参赛者。别名仅参与匹配，外部查询用页面主名。团队 ID 对应特定荣誉记录，不能把两位成员合并为一个角色。

## 匹配与留存

1. 官网双语页面以画廊编号和成员位置、擂台与席位或提名表序号和名次票数核对。画廊和组合提名按成员拆分；组合提名保留原始记录数，有成对头像时校验双语成员顺序。页面错位、核心字段缺失或格式无法识别时中止；原始文案和候选证据仅供本地复核。
2. 用 Bangumi Archive 的 character.jsonlines、subject.jsonlines、subject-characters.jsonlines 构建倒排索引。取主名、中文名、可解析的别名及斜线分隔的并列名。只用未标记 nsfw 的动画与游戏作为作品证据。此筛选不替代使用方的内容审核。
3. 角色名称须精确规范化命中，再核对该角色真实出演过的作品。保留多个出演关系，标题去除开头剧场版标记，赛事标题可去掉系列后缀。完整相等或长度至少四字符的系列前缀才支持。仅一个有作品支持的角色才能自动通过。简称、跨媒体或别名碰撞仍可能产生误差，未做模糊强配。
4. 校正要求档案中有相应角色和作品关联。校正优先于自动推断。自动匹配改变时隔离，不能静默切换。旧身份丢失、组合变化、校正失效、来源页数或荣誉数下降均阻断发布。追溯可用 git log -p -- data/overrides.json 及 git log -S 身份键 -- data/mapping.json。

## 跨季留存与跨任务复用（算法 1.1）

- mapping.seasons 以赛季字符串为键，值为该季提名及结果身份键的去重有序数组。同一身份可出现在多季。画廊按年度另计。groups.current 只计当前赛季，historicalOnly 只计当前名单和画廊中均不可见的历史身份。all 为累计去重并集。不能将年度画廊数量当成当年参赛数。
- mapping.checks 为当前可见身份的证据指纹。stats.receipt 覆盖规则、上游页面投影、赛季、Archive 版本与摘要、校正表。stats.pageSizes 以页面路径摘要记录当前季结果席位数或原始提名行数。同季拒绝丢页、行数减少及身份消失；相邻换届独立建立新基线，继续检查旧荣誉和组合成员。
- 纯历史身份即使没有原始姓名也保留 lookup、正反向关联、待核和冲突。旧自动角色号从 Archive 消失时隔离，不自动改选；旧人工校正仍需有效出演关系。重返当前来源时重算证据。历史校正可以提交新的显式决定。
- 任务间不共享未授权输入。完整命中时先核对 manifest，无须下载大包。部分命中时，规则及 Archive 均未变、证据指纹相同且旧 ID 仍存在的自动项可复用，待核项和冲突重新计算，人工项重新校验。原始 ZIP 及中间候选仅留在本机或临时 runner。

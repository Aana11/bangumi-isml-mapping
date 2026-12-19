# 参与维护

1. 在独立分支安装 requirements.txt 并运行测试。使用已发布的身份键报告问题，不上传网页、图片、Wiki 正文或批量名单。
2. 本地构建后查看 .cache/review.json。每项依次为中日姓名与作品、所属集合、状态、当前角色 ID、姓名候选和候选出演作品。该文件不能提交。
3. 编辑 data/overrides.json。每个 key 只能有一条记录，id 为 Bangumi 角色号，subject 为已核验的出演作品号。reason 用小写字母和短横线说明原因。PR 附可公开复核的来源链接、身份键和选择理由。禁止发布原始页面。若确需禁止关联，同时设置 id 和 subject 为 null，reason 填 blocked。不要直接删除已确认条目，改为新记录或显式禁配。
4. 先执行 python -m scripts.update --offline，再跑 python -m unittest discover -s tests -v。检查两向索引、冲突和覆盖变化。通常只提交校正文件，合并后工作流重建数据。维护者可用 git show 提取历史快照，不强推或改写历史。
5. 修改匹配器须补测试，升级算法版本；变更 Archive 投影时同时改变本地 catalog 缓存版本。原始来源结构变化、语言错位、跨届重命名或同资源号复用时不要关闭检查。先确认来源，提供旧键到新键的迁移及索引往返测试。相邻换届自动留存旧赛季。若确实跳过了整届或来源改版，先核对缺口，再补迁移和回归样本。
6. 公开 JSON 仅允许项目指纹、关联 ID、状态、摘要和统计。新增字段须审查数据来源及授权，运行前检查 git diff --cached。网络错误先检查来源条款和访问状态，403、429 时停止，禁止绕过。修订错误发布时新增修复版本并在 Release 说明影响。

提交代码表示接受本仓库代码许可，数据贡献应具有合法授权并遵循 README 的数据条件。

## 本地完整复核

如果新工作目录命中已发布的输入摘要，在线步骤已将当前页面投影放入 .cache。要生成本地档案及复核明细，执行下面的命令。Archive 只从官方地址下载，离线重放仍会检查既有索引清单。

```sh
python -c "from scripts.sources import archive,CACHE; import json; p,h=archive(); (CACHE/'active.json').write_text(json.dumps([p.name,h]))"
python -m scripts.update --offline
```

旧季不再显示的身份可按键校正，复核时应引用历史证据和当前有效的出演作品。禁止为补齐覆盖率绕过作品内容筛选。发布失败时先检查 main 的清单，在确认完整后用 snapshot_only 重试，并核验四份附件。

# 引擎关键版本封存清单

> 每个版本在 `engine\lineage\` 各存一份**只读**副本（`ninfer-serve-<代号>-<sha8>.exe`）。
> 校验：`powershell -File scripts\check_engine_versions.ps1`
> 规则：**任何脚本不得覆盖 lineage**；新版本追加新文件，不替换旧的。

| RC | 原代号 | 文件 | 大小 (MB) | SHA256 |
|---|---|---|---|---|
| **RC1** | S13 / I3b_step13 | `ninfer-serve-RC1.exe` | 1272 | `322A972D6596A16D384A7565F2071978F98CBF7EBA52F32B85546E247F9E9495` |
| **RC2** | SYM3 | `ninfer-serve-RC2.exe` | 1313.2 | `9453FFC6FF077252C6102EE43A77F684A25294E937C1A3420A30A93B1995E89B` |
| **RC3** | OFFI | `ninfer-serve-RC3.exe` | 1314 | `3543AD189D2F7A763F69125CE9E67DFE0781EA4BDCC420754A8F6F13A8FACE91` |

## 代号含义

| 代号 | 含义 |
|---|---|
| S13 | 生产件（`test-run\ninfer-serve.exe`，10-15 构建） |
| SYM3 | 第三代 sym 实验件（`variants\ninfer-serve-sym.exe`，10-18） |
| OFFI | 官方对照件（`variants\ninfer-serve-sym-official.exe`，10-19） |
| PG1 | 加 P-f/P-g 打点（demote `step=`、restore 四字段），10-26 21:01 |
| PG2 | 再加 P-g2 事件计时（`dev=`/`submitted=`），10-26 23:59 |

## 历史事故

- 2026-10-18：SYM3 覆盖生产件约 30 分钟（`engine_ctl` 注释有记）。
- 2026-10-27：`engine_ctl` 旧逻辑每次起服都整份备份（不查哈希），累积 29 份重复备份 36 GB；已加哈希查重并把 `test-run` 去重到 3 份。

## RC 对照（2026-10-30 改名）

| RC | 原代号 | 说明 |
|---|---|---|
| RC1 | S13 | 旧生产件（10-15） |
| RC2 | SYM3 | 带符号实验件（10-18，当前现役） |
| RC3 | OFFI | 官方链对照件（10-19） |
| RC4 | PG1 | 打点件① demote/restore（10-26） |
| RC5 | PG2 | 打点件② P-g2 计时（10-26） |

## 档案件（步级仪表 · 已归档，不进 RC 序列）

> 这些不是发布候选，是谷攻关期的观测/复现入口。删除前必须先改掉依赖方（见末列）。

| 代号 | 文件 | 大小 (MB) | SHA256 | 用途 / 依赖方 |
|---|---|---|---|---|
| G2_default_depth1 | `G2_default_depth1.exe` | 1272.4 | `0BCF764682AC236425EC5D37E02F8EDE1A76500BB22DB87DB663FD393CF12647` | depth=1 默认件（曾被同 sha 逐字节恢复）（依赖方：纪律记录） |

## patch23 验收候选件（2026-10-31 提取归档）

> 来源：`BUILD_LEDGER` L24 `status=candidate` / L25 `status=parked`；`source=engine-src p23 @ 641ea18`；`preset=sym-120a`
> 原件位置：`.temp\build-sym120a\apps\ninfer-serve.exe`（p23 编译现场，冻结中）

| 代号 | 文件 | 大小 (MB) | SHA256 | 用途 / 来源 |
|---|---|---|---|---|

## 谱系快照件（2026-10-31 从 safety_backups 封存）

> 来源：`safety_backups\exe_lineage_2026101[3/4/5]\`；五件 sha 均未在旧台账出现，属 10-13~15 当时的现役件快照。

| 代号 | 文件 | 大小 (MB) | SHA256 | 说明 |
|---|---|---|---|---|

## B2 件（2026-10-31 从 .temp\build-1208a 提取封存）

> 10-27 07:33 构建；patch23 回退前状态。唯一副本原在 `.temp\build-1208a\apps\ninfer-serve.exe`（该树已于 2026-10-31 07:0x 移入 `_quarantine\20261031\A2\`，7 天观察期）。

| 代号 | 文件 | 大小 (MB) | SHA256 | 说明 |
|---|---|---|---|---|


### 保留裁决（2026-10-31，用户令）

- **结论：这 11 件保留，不动。**
- 理由：谷的现象学判定至今未闭合（构建史 §136 一带：卡死已定性，**谷本身未结案**）；这 11 件是谷攻关的测量基础设施，自带打点（decode 四分解 / 提交段五分 / 图内事件 / rtpdl / GDN 驻留 / 四层拆分），**重建不出来**（源码已推进到 7e14453，打点代码不在主线）。
- **禁止的做法**：不得把脚本 `-Exe` 改指 RC 系件来代替——RC 件没有这些打点，跑出来的数是假复现（看似有效、实则不可比），比删掉更危险。
- **重提条件**：只有当谷正式结案（书面结论 + 引用点改毕）后，才可以按删除纪律重新提案；仅以「占空间」为由不得再提（本机磁盘 free 已 126.65 GB，空间不是约束）。

## 现役件封存（2026-10-31）

| 代号 | 文件 | 大小 (MB) | SHA256 | 说明 |
|---|---|---|---|---|
| RC6 | `ninfer-serve-RC6.exe` | 1272.2 | `35D9E6B1915837597207EDBD71AD17A3E83C7004F4C6A71668B904900A428838` | 主线 s6-1208a-release，source engine-src 7e14453（p23 未包含）；四环验证：arch 384/384 sm_120a、listen@57344、推理 838ms、ninja -n 7；现役件封存副本 |
| RC7 | `ninfer-serve-RC7.exe` | 1272.2 | `442DF90635347D201B0F844A432DE0904CE894EB731119E265F5E6B181C67DE4` | P-g3 插桩（`ensure_ring_room` 分段计时 retire/demote/settle/total），source 7e14453；2026-10-31 10:27 封存，§191/§192 夜班实验件 |
| PG3-20261031 | `ninfer-serve-PG3-20261031.exe` | 1272.2 | `90FB3869D43127566171E08064EF72126B16BD5C8D2087E554FB936BD2FA287C` | P3-20 step-gap 插桩（`mtp step` 打点 + `ensure_ring_room` 分段），source 2336ba3（2026-11-01 订正：原登记 7e14453；依据=PG3 二进制命中 NINFER_MTP_FIXED_W 字面量 + PE 编译戳 10-31 13:05:53 晚于 2336ba3 提交 13:05:41）；2026-11-01 补档（与 RC7 442DF906 为不同字节） |
| RC8 | `ninfer-serve-RC8.exe` | 1272.2 | `B93B179176A0DC239C2C2EB158E8CDAE8264F1DBA6149D13B9D1E8E2FC6291C0` | **主线现役件（2026-11-04 用户令转正）**：2026-11-03 23:23 编（s6_1208a 管线），source 2336ba3 + 6 文件未提交 conv/draft/startup 扩展（非 Q8 conv 投影 workspace 修正，22:52 改/23:23 编）。DFlash2 唯一起服实证件：swift15_dflash2.ninfer + --spec dflash2 接受率 17.3%/19.9%、decode 87-93 tok/s（构建史 §203）；二进制标记 NINFER_MTP_FIXED_W/STEP_PROFILE/DEMOTE_PROFILE 全 HIT；ARCH-GATE 384/384 sm_120a、0 sm_86、0 PTX（work\draft\arch_gate_B93B.log）。现役位 self-built-20261008 已同步部署同 sha |
| FIXA-20261105 | `ninfer-serve-FIXA-20261105.exe` | 1272.2 | `F814B07A2B71ED4E91CC709E4C06B3972852650C7C55229F17D7CDADDC8AE9AB` | 修法 A：`spare_prefix_pages` 保护待发布 capture 前缀（source = 2336ba3 + 本次 `program_impl.h`/`context.cpp` 未提交改动 `+31/-9`）；2026-11-05 07:22 编，ARCH-GATE 384/384 sm_120a、0 sm_86、0 PTX；起服 57344 / 推理 0.8 s；现役位已换装同 sha |


## 2026-12 封存（在役历史，2026-12-11 审计补登）

| 代号 | 原代号 | 文件 | 大小 (MB) | SHA256 |
|---|---|---|---|---|
| 20261128-fix123D | - | `ninfer-serve-20261128-fix123D-7E1618F8.exe` | 659.4 | `7E1618F8F7C50DAD6038DBD1F1DDC79CBC6D899F7771A7CE3CD68E201A50A818` |
| A03182D0-pre5C976DFB | 在役位 A03182D0 | `ninfer-serve-A03182D0-pre5C976DFB-20261211.exe` | 659.5 | `A03182D04738CF44597BE70D01329EDD4A17C01303C236A33E10B7A2CC7ACC83` |
| 5C976DFB-pre9F21AE87 | 在役位 5C976DFB | `ninfer-serve-5C976DFB-pre9F21AE87-20261212.exe` | 659.3 | `5C976DFBBDB7E8E15A6278992457C21C7E0CAF511A50115DA1CCD11B628B5CDE` |
| 9F21AE87（2026-12-12 转正，2026-12-14 退位） | 在役位 9F21AE87（退位；备份 `_safety_backups\ninfer-serve_20261214_201205_pre-schema-promote-20261214.exe`） | `self-built-20261008\ninfer-serve.exe`（现役；归档副本 `_safety_backups\exe_lineage_20261212\ninfer-serve.exe.20261212_102525`，台账 MANIFEST.txt:143） | 659.3 | `9F21AE87158F7B538AFE0E70CBBAF9FA81CC48A27EDF32B0E81FF521943D357E` |
| 0A85319C（2026-12-14 转正，2026-12-18 退位） | 在役位 0A85319C（退位；备份 `_safety_backups\ninfer-serve_20261218_235538_pre-E1752405-promote-20261218.exe`） | `ninfer-serve-0A85319C-20261214.exe` | 659.3 | `0A85319C09466A4F4905CE46AAE0143173B68C1FE0E166D958C163CC126CB192` |
| E1752405（2026-12-18 转正，2026-12-22 退位） | 在役位 E1752405（退位；备份 `_safety_backups\ninfer-serve_20261222_105830_pre-5E8D15D1-promote-20261222.exe`） | `ninfer-serve-E1752405-20261218.exe` | 659.5 | `E17524050F24D16676864A3A68798301E219AD5F15554DEB0E920CD165A6777D` |
| 5E8D15D1（2026-12-22 转正，2026-12-23 退位） | 在役位 5E8D15D1（退位；备份 `engine\self-built-20261008\ninfer-serve.exe.bak_20261223_072324`） | `ninfer-serve-5E8D15D1-20261222.exe` | 659.5 | `5E8D15D1A72582D07FB4668B20FBCA5FC3B5B3246D6E8167BEF8855BB897E37D` |
| FACF1D19（现役 2026-12-23） | 在役位 FACF1D19 | `self-built-20261008\ninfer-serve.exe`（现役；归档副本 `ninfer-serve-FACF1D19-20261223.exe`） | 659.3 | `FACF1D190DF9BA3316E5666B4598BA9C898D1B681205CD6353636CCFD8EF7ED4` |
| 767A5A9D（候选封存 2026-12-16） | 现役位 0A85319C（未动；转正待批次 3） | `ninfer-serve-767A5A9D-20261216.exe` | 659.3 | `767A5A9D330CF33782C8C207AB24F63D652D4F7368C7112D7F023D19C48BEF68` |
| FACF1D19（2026-12-23 转正，2026-12-24 退位） | 在役位 FACF1D19（退位；备份 `_safety_backups\ninfer-serve_20261224_053005_pre-906C1419-promote-20261224.exe`） | `ninfer-serve-FACF1D19-20261223.exe` | 659.3 | `FACF1D190DF9BA3316E5666B4598BA9C898D1B681205CD6353636CCFD8EF7ED4` |
| 906C1419（2026-12-24 转正，2026-12-26 退位） | 在役位 906C1419（退位；备份 `_safety_backups\ninfer-serve_20261226_030236_pre-DDBBB3E8-promote-20261226.exe`） | `self-built-20261008\ninfer-serve.exe`（构建产物 `build-out\build-1208a\apps\ninfer-serve.exe`） | 659.3 | `906C14192D6006437457DC1AB1BE249880715479BD8EC389CEBE05FEEB92EDB1` |
| DDBBB3E8（2026-12-26 转正） | 在役位 DDBBB3E8 | `self-built-20261008\ninfer-serve.exe`（现役；构建产物 `build-out\build-1208a\apps\ninfer-serve.exe`） | 659.3 | `DDBBB3E8ECA7F12884FAFF05D2EFD398C35C6A536081FD7F7571109AF68FA0AA` |

## 附录 A：全量 sha 底账（2026-10-31 实测）

> 用途：lineage 建库以来第一次全件 sha 实测底账；今后任何改名/替换/删除都以本表为对照基准。
> 纪律：同一字节只许一个名义（一字节一名字），禁止双名义并存。

| # | 文件 | 大小 (MB) | SHA256 |
|---|---|---|---|
| 1 | `G2_default_depth1.exe` | 1272.4 | `0BCF764682AC236425EC5D37E02F8EDE1A76500BB22DB87DB663FD393CF12647` |
| 2 | `H1_54fix_20261013.exe` | 1272.5 | `F8267B60286AEF011E30092E0CAB8A9DF4A4CF58DFA03A3D0136570FA274844F` |
| 3 | `I3b_step1_20261013.exe` | 1272 | `C5BE13603A88D3326C051900B19D07EBB2921A29A84C84C37623C413F419BDAA` |
| 4 | `I3b_step10_rtpdl_20261015.exe` | 1272 | `888316002BDABB4B4DA2B7D3046EEEB7CB3AF6DD869268DAC07826AA8FCB5A36` |
| 5 | `I3b_step11_gdn_residency_20261015.exe` | 1272 | `4CC934701291D94E3892A858F77D73F4FE5D7E1FB49B6512FAB89E1484F37A6D` |
| 6 | `I3b_step2_20261013.exe` | 1272 | `AE81E9FC5D02C880AAF2ECD389BE2EDD3AF4895A2E7007B3E13C06E8ABE014DE` |
| 7 | `I3b_step3b_20261014.exe` | 1272 | `E8FEE6B63D5A745185237D73BEB62A6EB1A7FE38F91605F11FFA29B24468A01B` |
| 8 | `I3b_step4_debug_20261014.exe` | 1272 | `DAC82A481D1B8976CD6C2718DC6B9FE9CBA68101B0C3F6E6D812AB63A1BFB745` |
| 9 | `I3b_step7_split_20261014.exe` | 1272 | `8EA8F08B9D9D0591C01E5474E4728D50C438C54B3F22B5BB276195748C711591` |
| 10 | `I3b_step9_verifysplit_20261014.exe` | 1272 | `CFE36B75ABA559E57323C6419E6B245DDDCC4CB8FBB328250703397A72137F6E` |
| 11 | `ninfer-serve-legacy-20261013_025429.exe` | 1272.5 | `A070A62D420CFFA830065B7F31A087FF3E63B353DF8FF8F8B3E6FA7413D44E86` |
| 12 | `ninfer-serve-legacy-20261013_085713.exe` | 1272 | `0B4D1B65121E933B0FC26520A64113E409DBAF04B47483100AC5EBCDA11C236E` |
| 13 | `ninfer-serve-legacy-20261014_000017.exe` | 1272.5 | `174F4DEF6332C5EC38B57F2D0421131F0A21EFE3ED69073F02BC5068D88FD581` |
| 14 | `ninfer-serve-legacy-20261015_191745.exe` | 1272 | `CA364B1B1566AB7288080FA33F8A598306A5A6EEDE98F0CC79C950BC12A0BAE3` |
| 15 | `ninfer-serve-legacy-20261015_234626.exe` | 1272 | `7D7B9489124CE5F2FE6278B708389DF400042C95292EBA517EE3BFAD5FB0772F` |
| 16 | `ninfer-serve-p23-candidate.exe` | 1313.2 | `DC54AE08BE88ECBF52D38AF5EC90165AD53C497CA22204C4521D2D9E58BD9DB4` |
| 17 | `ninfer-serve-RC1.exe` | 1272 | `322A972D6596A16D384A7565F2071978F98CBF7EBA52F32B85546E247F9E9495` |
| 18 | `ninfer-serve-RC2.exe` | 1313.2 | `9453FFC6FF077252C6102EE43A77F684A25294E937C1A3420A30A93B1995E89B` |
| 19 | `ninfer-serve-RC3.exe` | 1314 | `3543AD189D2F7A763F69125CE9E67DFE0781EA4BDCC420754A8F6F13A8FACE91` |
| 20 | `ninfer-serve-RC4.exe` | 1272.2 | `1000EAAA486F2A52569098ED8C90B201614726583DB195164092A93919FBB0D9` |
| 21 | `ninfer-serve-RC5.exe` | 1272.2 | `5B34F211D7C6990931C823B1FC5D52A16B8E6CDA5C6874B9F0F2B0833BEEA5D0` |
| 22 | `ninfer-serve-B2-20261027.exe` | 1272.2 | `A81C843F5256E669C8FE9E0DAA3786C26A19805966CCE3A5E2EB3238587645C4` |
| 23 | `ninfer-serve-RC6.exe` | 1272.2 | `35D9E6B1915837597207EDBD71AD17A3E83C7004F4C6A71668B904900A428838` |
| 24 | `ninfer-serve-RC7.exe` | 1272.2 | `442DF90635347D201B0F844A432DE0904CE894EB731119E265F5E6B181C67DE4` |
| 25 | `ninfer-serve-PG3-20261031.exe` | 1272.2 | `90FB3869D43127566171E08064EF72126B16BD5C8D2087E554FB936BD2FA287C` |

合计：25 件。生成时刻：2026-10-31 01:40:45（24-25 于 2026-11-01 补登，见正文「现役件封存」RC 表）

### 判决（2026-10-31）：判废弃

- 依据：串行四工况零收益（§182，差 ≤0.71% 且方向有正有负）+ **多路并发零收益**（conc4/conc8 三件冷启 TTFT 极差 <2%）+ host CPU 无差异
- §182 唯一未验场景（并发 host CPU 瓶颈）已验：无差异
- 状态：`parked` → **`abandoned`**；编译现场 `.temp\build-sym120a` 随之解冻

> 订正（2026-11-01）：原节此处登记的 RC7（`ninfer-serve-RC7.exe`, `442DF906…`）已并入正文「现役件封存」RC 表（L99）；本行删除，避免双处登记与代号双义（原代号列写「PG3」，与今晨 `PG3-20261031`（`90FB3869…`）冲突）。
- 引擎树发布机械化 20261106_035456：line-coder390@2755b24 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261107_190812：line-coder390@c5f48a8 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261114_093158：line-coder390@352f27a 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261126_201849：line-coder390@7865d17 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261127_185002：line-coder390@5185faf 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。

## 判决件封存（2026-11-28）

| # | 文件 | MiB | sha256 |
|---|---|---|---|
| J1 | `ninfer-serve-20261128-fix123D-7E1618F8.exe` | 659.4 | `7E1618F8F7C50DAD6038DBD1F1DDC79CBC6D899F7771A7CE3CD68E201A50A818` |

- 来源：`build-out\build-1208a\apps\ninfer-serve.exe`（09:16 冷编，691,408,384 B）。
- 性质：四处修法（1/2/3/D）判决件；40% 必崩已消除，3,100 页零 500（v31）；11:25:42 进程死为独立第 5 缺陷。
- 封存原因：改 `host_kv_store.h` 触发 header_guard 全清 `build-out\build-1208a`，此件为唯一副本。
- 备份位：`engine\lineage\`（gitignored，永久只读）；test-run 为空，self-built 现役为 8E437B71（11-23）。
- 引擎树发布机械化 20261130_222046：line-coder390@1354531 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261201_080528：line-coder390@00db30d 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261202_070943：line-coder390@c0add99 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。

- 2026-12-02 注记：件 `8E437B71`（2026-11-23 自建件，size 1,334,855,680）的可用副本为 `engine\self-built-20261008\ninfer-serve.exe`，sha256 实测一致（8E437B712AC06CDF...）。lineage 目录内无该件独立副本，引用时以上述路径为准。
- 引擎树发布机械化 20261203_204204：line-coder390@eaeeab7 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261204_040250：line-coder390@5266006 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261209_205046：line-coder390@3413ad8 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261210_152959：line-coder390@6bf45c4 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261210_222233：line-coder390@d87a2b3 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261211_133755：line-coder390@d11d0fe 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
| **A03182D0-pre5C976DFB-20261211** | 在役位 A03182D0 | `ninfer-serve-A03182D0-pre5C976DFB-20261211.exe` | 659.5 | `A03182D04738CF44597BE70D01329EDD4A17C01303C236A33E10B7A2CC7ACC83` |

## 附录 B：已无实体件的封存记录（2026-12-11 资产审计）

以下条目在正文表登记过，但文件已不在 `engine\lineage`（历史清理/未保留）；保留原始行备追溯，不计入 `engine_assets.ps1 gate` 的「文件数==行数」判定。

| **RC4** | PG1 | `ninfer-serve-RC4.exe` | 1272.2 | `1000EAAA486F2A52569098ED8C90B201614726583DB195164092A93919FBB0D9` |
| **RC5** | PG2 | `ninfer-serve-RC5.exe` | 1272.2 | `5B34F211D7C6990931C823B1FC5D52A16B8E6CDA5C6874B9F0F2B0833BEEA5D0` |
| I3b_step1_20261013 | `I3b_step1_20261013.exe` | 1272 | `C5BE13603A88D3326C051900B19D07EBB2921A29A84C84C37623C413F419BDAA` | 步级仪表 · decode 轮 wall 四分解（submit/wait/post/rest），NINFER_STEP_PROFILE=1（依赖方：registry 档案） |
| I3b_step2_20261013 | `I3b_step2_20261013.exe` | 1272 | `AE81E9FC5D02C880AAF2ECD389BE2EDD3AF4895A2E7007B3E13C06E8ABE014DE` | 步级仪表 · 提交段五分（rows/pre/launch/sync/harvest）（依赖方：registry 档案） |
| I3b_step3b_20261014 | `I3b_step3b_20261014.exe` | 1272 | `E8FEE6B63D5A745185237D73BEB62A6EB1A7FE38F91605F11FFA29B24468A01B` | 图内事件四区间 + capture 节点计数（1107）（依赖方：ablate_run / bisect_env 默认件） |
| I3b_step4_debug_20261014 | `I3b_step4_debug_20261014.exe` | 1272 | `DAC82A481D1B8976CD6C2718DC6B9FE9CBA68101B0C3F6E6D812AB63A1BFB745` | 谷态实测调试件（依赖方：registry 档案） |
| I3b_step7_split_20261014 | `I3b_step7_split_20261014.exe` | 1272 | `8EA8F08B9D9D0591C01E5474E4728D50C438C54B3F22B5BB276195748C711591` | 拆分件（谷监视起服）（依赖方：valley_watch 写死） |
| I3b_step9_verifysplit_20261014 | `I3b_step9_verifysplit_20261014.exe` | 1272 | `CFE36B75ABA559E57323C6419E6B245DDDCC4CB8FBB328250703397A72137F6E` | 校验拆分件（PDL A-B-A）（依赖方：pdl_aba 写死） |
| I3b_step10_rtpdl_20261015 | `I3b_step10_rtpdl_20261015.exe` | 1272 | `888316002BDABB4B4DA2B7D3046EEEB7CB3AF6DD869268DAC07826AA8FCB5A36` | rtpdl 件（夜班 / 谷发生率）（依赖方：night_shift / valley_incidence / valley_load_incidence 默认） |
| I3b_step11_gdn_residency_20261015 | `I3b_step11_gdn_residency_20261015.exe` | 1272 | `4CC934701291D94E3892A858F77D73F4FE5D7E1FB49B6512FAB89E1484F37A6D` | GDN 驻留件（S13 谷实验）（依赖方：valley_s13 / valley_s13_v2 默认） |
| H1_54fix_20261013 | `H1_54fix_20261013.exe` | 1272.5 | `F8267B60286AEF011E30092E0CAB8A9DF4A4CF58DFA03A3D0136570FA274844F` | 首轮极快 / 谷深 / 超池 500 风险约 11%（v2 已修）；仅回滚锚（依赖方：registry 档案） |
| p23-candidate | `ninfer-serve-p23-candidate.exe` | 1313 | `DC54AE08BE88ECBF52D38AF5EC90165AD53C497CA22204C4521D2D9E58BD9DB4` | patch23 验收候选（配套 pdb 同目录） |
| legacy-20261013_025429 | `ninfer-serve-legacy-20261013_025429.exe` | 1273 | `A070A62D420CFFA830065B7F31A087FF3E63B353DF8FF8F8B3E6FA7413D44E86` | 10-13~15 谱系快照（原 safety_backups\exe_lineage_*），2026-10-31 封存 |
| legacy-20261013_085713 | `ninfer-serve-legacy-20261013_085713.exe` | 1272 | `0B4D1B65121E933B0FC26520A64113E409DBAF04B47483100AC5EBCDA11C236E` | 10-13~15 谱系快照（原 safety_backups\exe_lineage_*），2026-10-31 封存 |
| legacy-20261014_000017 | `ninfer-serve-legacy-20261014_000017.exe` | 1273 | `174F4DEF6332C5EC38B57F2D0421131F0A21EFE3ED69073F02BC5068D88FD581` | 10-13~15 谱系快照（原 safety_backups\exe_lineage_*），2026-10-31 封存 |
| legacy-20261015_191745 | `ninfer-serve-legacy-20261015_191745.exe` | 1272 | `CA364B1B1566AB7288080FA33F8A598306A5A6EEDE98F0CC79C950BC12A0BAE3` | 10-13~15 谱系快照（原 safety_backups\exe_lineage_*），2026-10-31 封存 |
| legacy-20261015_234626 | `ninfer-serve-legacy-20261015_234626.exe` | 1272 | `7D7B9489124CE5F2FE6278B708389DF400042C95292EBA517EE3BFAD5FB0772F` | 10-13~15 谱系快照（原 safety_backups\exe_lineage_*），2026-10-31 封存 |
| B2-20261027 | `ninfer-serve-B2-20261027.exe` | 1272.2 | `A81C843F5256E669C8FE9E0DAA3786C26A19805966CCE3A5E2EB3238587645C4` | 唯一副本，已从 .temp 树提取 |

## 清理记录（2026-12-12）

> 2026-12-12 经用户批准 + TELE 前置审核，清理 `_safety_backups\exe_lineage_20261202..20261211`（10 目录 / 35 文件 / 15.04 GiB）：
> 全部为缺陷件（9F21AE87 前均含 req#160 scatter 500 缺陷）/ 过程件 / 重复件；逐文件 sha 已核对本台账登记行（含 6 个 .7z 解压验 sha，行 117/118/121/122/123/127）。
> 逐项证据：`_safety_backups\DELETE_LEDGER.jsonl` + `work\data\CODE报告\20261212-清理删除清单与sha快照.json`（删除前逐文件 sha 快照）。
> 保留未动：本目录 12 个实体、现役位 9F21AE87、`exe_lineage_20261212`（现役灾备）、`exe_lineage_20261202\MANIFEST.txt`（1 件不在台账，防误伤保留）。
> 本注记即「行留文件不在」惯例的台账落点：上述删除范围内 sha 的登记行（含 L84-89 等）全部保留作历史溯源，重建路径 = tag 内 git 短 hash 检出源码 + `build\s6_1208a.bat` 配方。
- 引擎树发布机械化 20261212_124920：line-coder390@87b65b3 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261215_012951：line-coder390@07ad913 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261215_231223：line-coder390@1ead1df 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261218_234901：line-coder390@c57438c 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261222_110704：line-coder390@7d6af46 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261223_074018：line-coder390@81b90cf 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261224_013505：line-coder390@8349acf 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261224_024353：line-coder390@b69da79 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。
- 引擎树发布机械化 20261226_030853：line-coder390@3ce2392 已物化至 origin/engine-main，补丁链入库（publish_engine.ps1）。

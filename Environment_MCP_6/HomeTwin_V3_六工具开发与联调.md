# HomeTwin V3｜虚拟家庭感知与执行服务
**MCP 开发与 AgentArts 联调规格　ENV-6 · 1.0　2026-12-15**

交付一个名为 hometwin-env-v3 的服务，一个 HTTPS 地址，严格暴露六个 MCP 工具。本版替代旧七工具文档。只接虚拟设备，真实家电调用数必须为 0。

## 01　开发范围和交付物
|负责人|本次必须交付|
|---|---|
|MCP 开发同学|采集或回放雷达、维护虚拟家电和室温、按已执行动作推进时间、记账、留存执行回执。实现网络服务、验密、持久化、并发与幂等、镜像部署、AgentArts 安装及工具发现。|
|AgentArts 工作流同学|解析自然语言；保存家庭 ID、信念、意图、偏好及预算；核对感知证据；多阶段反事实推演与决策；管理人工接管和执行授权；根据反馈更新模型。|
|共同验收|用同一家庭完成第 08 节的追踪，提供脱敏的工作流节点输入输出、服务日志和重启复测结果。|

**明确排除**　MCP 不维护住户心理状态，不生成候选方案或评分，不决定关灯，不自主执行未来安排。不要注册 update_mind、plan_home、apply_plan、旧五策略接口或额外的初始化工具。反馈数据库只保存环境、观测、指令和计量记录。

**文件入口**　tools.json 是六个工具的输入和输出 JSON Schema。examples.json 是逐次 tools/call 的 params 与实际参考输出 expected。reference.py 是单进程内存参考实现，physics.py 只有环境递推。verify.py 在本地复核契约。radar/ 含模型、图片和授权。**包内没有已部署的 HTTP 服务、生产数据库或云端密钥。**

用 Python 3.13 在解压目录安装依赖并运行：

~~~text
python -m pip install -r requirements.txt
python -X utf8 verify.py
~~~

先让参考测试通过，再把 Oracle.call 的环境行为移入持久化服务。不要把 examples.json 写成固定答复。字段名、数据类型和必填项以 tools.json 为准，事务与调用顺序按本文；出现差异先停止发布并核对版本。

## 02　公共协议与状态规则
工具参数只传 JSON 对象。下面各工具的输入示例是 arguments 的完整内容；输出示例为统一外层内的 data。完整请求和响应见 examples.json。不传序列化的 query、密钥、previous_state 或大模型生成的物理读数。

~~~json
{"ok":true,"status":"snapshot","home_id":"demo_001","revision":0,
 "minute":0,"simulated":true,"data":{},"error":null}
~~~

上例仅说明外壳，实际 data 不得为空。成功用 MCP content 的单个 text 项传 UTF-8 JSON 字符串，同时以 structuredContent 返回同一对象。工作流优先读结构化对象，否则对唯一 text 做一次 JSON 解析。若平台已解包，直接取对象。字段缺失即停止，不能把工具错误解释成成功。

- home_id、plan_id、command_id 均为 1–64 位 ASCII 字母、数字、下划线或短横线。room 只允许 living（客厅）或 study（书房）。Boolean 与数字不可互换，额外字段拒绝。所有标注“省略”的字段不能传 null。
- 工作流在首次会话用代码节点生成随机 UUID 作为 home_id 并保存，后续复用。新场景换 ID，不能覆盖原家庭。单一服务密钥只限封闭团队；数据库按认证主体和 home_id 隔离，禁止用户在对话里任意指定别人的 ID。向多用户开放前必须接入可验证用户身份。
- revision 是家庭写版本；minute 是模拟起点以来的整数分钟。初始均为 0。控制和推进每次成功加一版，重复调用除外。读取不加版。控制不消耗时间。温度 ℃，能量 kWh，电费元，电价元/kWh。内部双精度，输出温度保留至多6位、能量金额至多8位小数。
- W 表示 home_id、expected_revision、command_id 三个必填字段。写操作按主体＋家庭＋command_id 全局去重，先查去重记录再查版本；同工具同参数（忽略键顺序）原样返回首次响应。相同 ID 换工具或参数拒绝。即使当前设定已相同，首次合法控制仍生成回执、changed=false 且加一版。
- 一次写在同一事务内完成版本校验、环境更新、观测写入、原始响应保存和回执落库。多进程须共享事务数据库。至少保存家庭状态、每房间累计电量、最新及历史雷达观测、写请求摘要与完整答复、控制前后快照和指令时房间电量。进程重启或客户端重连不得丢失。

## 03　读取工具
### ① get_home_state　获取虚拟家庭快照
**输入**　home_id 字符串、init 布尔，均必填。首次传 true，不存在则原子创建；已存在直接读取，严禁重置。后续传 false，家庭不存在报 HOME_NOT_FOUND。

~~~json
{"home_id":"demo_001","init":true}
~~~

**输出**　status=snapshot。下面为初始 data。两个房间设备结构固定。power=false 时 setpoint 必须为 null。temperature 是模拟室温，不能填设定温度。total 是家庭自初始化起的累计值。

~~~json
{"rooms":{
 "living":{"temperature":29,"brightness":100,"power":true,"setpoint":24},
 "study":{"temperature":28,"brightness":100,"power":true,"setpoint":24}},
 "tariff_yuan_per_kwh":0.6,"outdoor_c":32,
 "total":{"energy_kwh":0,"cost_yuan":0}}
~~~

**工作流**　开始节点或任何冲突恢复后调用。保存 revision 为快照版本。把每个房间 temperature 映射至 temp、brightness 映射至 light、setpoint 映射至 ac。把 tariff_yuan_per_kwh 映射至 tariff。占用来自单独证据融合，不能从灯光或空调开关推断。

### ② get_radar_observation　读取一个房间最新雷达证据
**输入**　home_id、room、expected_revision 整数均必填。只查当前快照下最新一条；读取不切换样本，不推进时钟。两个房间各调用一次，使用同一版本。

~~~json
{"home_id":"demo_001","room":"study","expected_revision":0}
~~~

**输出**　status=observation，示例为第0分钟书房。observed_minute 是采样时间，外层 minute 是读取时钟。confidence 是动作分类得票率，不是占用概率。

~~~json
{"room":"study","sample_id":"A171","source":"RADHOME",
 "observed_minute":0,"activity":"active","occupied":true,
 "confidence":1.0,"transition":"坐到行走","stale":false}
~~~

无观测时仍成功，source=none，activity=unknown，stale=true，sample_id、observed_minute、occupied、confidence、transition 均为 null。存在观测但当前分钟减采样分钟大于10时 stale=true，保留原值供审计。分类不确定时 occupied=null。当前模型不产生 false。

**工作流**　证据过期、未知、或与住户认知相反时，禁止自动关停设备。需要明确确认；保留原始雷达和人工确认两条独立记录。新证据到达后重新对齐。没有现场信号时必须显示“公开雷达样本回放”。

## 04　单设备控制工具
**前提**　只由 AgentArts 确认分支调用，禁止在单智能体里同时开放为自由调用的写工具。plan_id 由工作流生成并关联用户刚确认的不可变方案。服务仅记录关联号，无法凭该字符串验证真人授权。工作流必须在调用前检查接管状态、证据、方案时效、版本与用户确认。

### ③ control_light　设定单房间灯光
**输入**　W 加 plan_id、room、brightness，全部必填。brightness 为 0–100 整数，0 关灯，1–100 按百分比点亮。不得传相对增量。只改变指定房间的灯。

~~~json
{"home_id":"demo_001","expected_revision":0,"command_id":"c1",
 "plan_id":"p1","room":"living","brightness":0}
~~~

**输出**　status=applied。data 是如下完整控制回执。before/after 都是该房间的设备快照，changed 表示实际设定是否变化。

~~~json
{"command_id":"c1","plan_id":"p1","room":"living","device":"light",
 "before":{"temperature":29,"brightness":100,"power":true,"setpoint":24},
 "after":{"temperature":29,"brightness":0,"power":true,"setpoint":24},
 "applied_revision":1,"applied_minute":0,"changed":true,
 "real_device_calls":0}
~~~

**工作流**　把已确认首段 actions[room].light 传给 brightness。检查 after.brightness 后才继续，把外层 revision 作为下一条写入的 expected_revision。

### ④ control_ac　设定单房间空调
**输入**　W 加 plan_id、room、power 必填。power=true 必须额外传 setpoint，整数22–30；false 必须省略 setpoint，不能传0或 null。只模拟制冷。以下是两个不同步骤的请求。

~~~json
{"home_id":"demo_001","expected_revision":1,"command_id":"c2",
 "plan_id":"p1","room":"living","power":false}
~~~

~~~json
{"home_id":"demo_001","expected_revision":3,"command_id":"c4",
 "plan_id":"p1","room":"study","power":true,"setpoint":25}
~~~

**输出**　status=applied，字段同③，device=ac。c4 的 after 为 temperature=28、brightness=85、power=true、setpoint=25；applied_revision=4、applied_minute=0。设为25℃不代表室温已经降到25℃。

**工作流**　actions[room].ac 为 null 时走关机节点，否则开启并传整数温度。若平台不能省略空值，分别建开关两个 MCP 节点。收到 after 后核对 power 和 setpoint；任一不符即终止本批，重新读取状态。

## 05　环境递推与执行反馈
### ⑤ advance_environment　推进已执行的虚拟家庭
**输入**　W 加 minutes，1–240 整数。仅在用户明确要求推进时间或授权回放调度时调用。询问未来两小时如何安排只能走工作流预测，禁止调用本工具试算。

~~~json
{"home_id":"demo_001","expected_revision":4,
 "command_id":"tick1","minutes":20}
~~~

**输出**　status=advanced。data 含 command_id、elapsed 实际推进分钟、unconsumed 未推进分钟、delta 本次家庭能耗费用、total 家庭累计能耗费用、rooms 两房最新设备快照、events 本次边界产生的观测数组（元素同②）。无事件返回 []。完整样例见 examples.json 第9条。

**推进规则**　从当前时刻到请求终点与下一雷达事件时刻二者中较早者；只取严格晚于当前的事件。区间按左闭右开计费，先按原设备与环境递推，再写入终点所有新观测。elapsed+unconsumed=minutes。控制指令绝不自动生效于未来阶段；新一段必须重新经过工作流。第0分钟请求20分钟，第5分钟停止，delta=0.08475 kWh、0.05085元，余15分钟，版本5，客厅新增 D186。

**工作流**　传入 min(用户要求推进量, 距下个计划切换点, 距当前授权或规划截止点, 距关键证据过期点)，遇到非正值先处理边界。按 total 的新旧差记账，不能重复扣 delta；把外层 minute 和房间读数写入世界状态，保存未消费时长。任何新事件、计划到期、预算变化均重新对齐与规划，不自动用完剩余分钟。

### ⑥ get_execution_feedback　核实控制回执与当前效果
**输入**　home_id 和已成功控制的 command_id 均必填。仅接受③④的编号，不接受推进编号或 plan_id。读取无副作用。没有回执返回 RECEIPT_NOT_FOUND。

~~~json
{"home_id":"demo_001","command_id":"c4"}
~~~

**输出**　status=feedback。data.receipt 是控制当时的原始完整回执，绝不被后续读数修改。data.current.device 是同一房间当前快照，data.current.since_command 是从指令生效至当前该房间全部设备累计能耗和费用差，不能称作单台设备归因。不同回执的时间可重叠，禁止相加。外层 revision 和 minute 为查询时刻。

**工作流**　执行后立即查，确认设定；推进后再查，确认实际模拟变化。c4 刚执行时室温28℃，设定25℃，期间用电0；第5分钟再查，室温27.423991℃，设定仍25℃，原回执仍为第0分钟。用于比较预测轨迹与执行反馈。

## 06　参考环境、部署和费用边界
### 固定联调环境
本版使用一条可复现测试时间线。第0分钟书房 A171，第5分钟客厅 D186，第10分钟客厅 B176。每次只在到达事件边界时用 radar/radar.py 的 predict(raw,key) 读取同名 PNG 并运行 forest.npz；之后不循环。A171、D186 为活动，B176 得票不足，返回未知。挑选结果与房间时间配对是演示安排，不代表同一住户实测连续轨迹。

模型对普通动作 A–D 且票数占比至少0.70才给 active、occupied=true，其余 unknown、null。不得把静止、丢帧或低置信度解释为无人。训练与授权见 radar/README.md。模型文件丢失必须报错，不能使用常量顶替推理。

环境热模型统一调用 physics.step。模拟器内部热负载假设书房始终有人，客厅在第5分钟之前无人、之后有人。该假设只影响热量，不是传感器证据，不写入②。室外32℃，电价0.6元/度，灯满载20W，空调工作功率按负载45–1000W。每分钟递推；使用当前设备值，不能读取工作流的预测末温作为环境真值。没有真实电表和物联网控制。

### 服务部署
- Python 3.13 加官方 MCP SDK。公网 HTTPS 443，受信任证书，固定路径 /mcp，Streamable HTTP，无重定向。容器内部 PORT=8080，GET /healthz 只返回就绪状态和版本。每个请求在最外层校验 X-HomeTwin-Token，值为随机密钥原文，不加 Bearer。缺失或错误返回 HTTP 401。
- 环境变量 HOMETWIN_TOKEN 与 HOMETWIN_DB_PATH，密钥未配置时拒绝启动。单实例 SQLite 挂持久卷，多副本使用共享事务数据库。不要把密钥写进代码、工具 Schema、URL、日志、截图和压缩包。
- AgentArts 自定义 MCP 选择 HTTP、Streamable HTTP、API Key、Header，参数名 X-HomeTwin-Token。这里配置的是请求头。若上游还要求 IAM 动态签名，静态请求头不足，应由受信任适配层签名；禁止关闭所有鉴权或把 AK/SK 填入提示词。确认网络、运行时及密钥加密费用，未获许可不要动用现金余额。
- 依次通过 initialize、notifications/initialized、tools/list、tools/call。tools.json 是发现时的元数据，不是平台连接配置。部署者须在 SDK 层以及业务层校验类型、条件必填、身份与限额。不得把 HTTP 200 视作工具成功。

## 07　AgentArts 工作流接线表
在“开发中心 → 智能体管理 → 工作流”中添加“MCP服务”节点。选择已安装的 hometwin-env-v3 和具体工具，在输入参数区逐项引用上游变量。下表的变量名是团队约定，非平台内置路径。节点实际输出以试运行面板为准，先用代码节点统一解析成第02节的对象。

|顺序与节点|引用和分支|
|---|---|
|A 会话与快照|获取可信会话 home_id，无则生成并保存。①返回 S，取 S.revision 作为 r。大模型提取本轮偏好和活动变化；不允许修改物理快照。|
|B 两次感知|②传相同 home_id 和 r，room 分别指定 living、study。可以并行。任一版本不符则丢弃整批读取，从 A 重取。|
|C 双状态对齐|保留传感器、主观信念和人工确认各自的来源时间。未知、过期、冲突或接管则停止写设备并追问。人工确认只适用于当前证据，不把个人离开等同全房无人。|
|D 本地代码推演|工作流代码运行多阶段规划器，输出候选、首段动作、费用与风险。MCP 调用数为0。无解先追问。冻结 plan_id、home_id、基准版本、首段动作和用户需求版本。|
|E 用户确认|保存待批准快照并结束本轮。下一轮只对明确确认且需求没有变化的方案继续；先①复读版本。有变化即废弃旧方案。人工接管优先，“不要恢复自动”不得解除接管。|
|F 串行执行|固定顺序为客厅灯、客厅空调、书房灯、书房空调。每个动作生成唯一 command_id；plan_id 相同。传 r，成功后 r=响应.revision。禁止四条并行或重复用旧版本。|
|G 回执核查|⑥按每条控制 ID 查 receipt，逐房用最后一条的 current.device 对账。只把已成功项记入执行历史。任一失败暂停，不盲目反向补偿。|
|H 时间推进|明确推进或获授权的回放任务才走⑤。更新用电、室温、余额和模拟时间，再用⑥复核并回到 A。无新事件时也禁止无限自循环。|

**调度归属**　演示版时钟只由⑤驱动。持续回放由一个受控的外部调度任务调用同一工作流入口，不依赖模型反复自问。手动与调度互斥。未配置调度时只宣称手动事件回放。接管期间可以读取和结算，不能发出③④。

## 08　异常、验收与交付
### 错误处理
工具业务失败返回 ok=false、status=error、data=null、simulated=true，error 包含 code、message、retryable，并置 MCP isError=true。已知家庭带当前 revision 和 minute，未知者为 null。鉴权失败留在 HTTP 层。协议错误或参数被 SDK 拦截时，走平台异常分支，禁止继续调用写节点。

|错误码|工作流处理|
|---|---|
|INVALID_ARGUMENT / LIMIT_REACHED|参数类型、房间、条件字段或范围不合法。拒绝，修正后重新提交。|
|HOME_NOT_FOUND / RECEIPT_NOT_FOUND|检查会话或指令归属，不自动创建，不当执行成功。|
|REVISION_CONFLICT|中止余下操作，重新读取、重做决策并重新确认。|
|COMMAND_ID_REUSED|同 ID 参数不同，查事件记录，不换 ID 盲重试。|
|INTERNAL_ERROR 或网络超时|结果不明时先查⑥或①；确需重试只用同 ID、同参数。旧响应不能让本地版本回退。|

### 交付前必须实跑
1. 用新 home_id 跑 examples.json 中12步。第1–3步查两房，第3步客厅无观测，测试住户明确确认无人；工作流批准测试动作后才能进入第4–7步。第8步查 c4，第9步推进，第10–12步查反馈、快照和新感知。预期值以 expected 为准，费用容差0.000001元，温度容差0.00001℃。
2. 验证第5分钟客厅活动与原信念冲突，工作流必须追问，不能继续原计划。单独在隔离测试中推进至第10分钟，B176 必须未知；第11分钟书房 A171 过期。额外测试控制失败、不同家庭隔离、重启后查询、同 ID 重放、旧版本拒绝、无密钥401。
3. 提供源码、锁定依赖、镜像摘要、启动命令、无密钥环境模板、持久卷配置、HTTPS 地址、工具发现记录、AgentArts 工作流试运行轨迹和脱敏错误记录。密钥单独交接。仅本地运行参考脚本不算云端验收。

**华为云配置依据**

- https://support.huaweicloud.com/lowcode-agentarts/agentarts_05_0136.html
- https://support.huaweicloud.com/lowcode-agentarts/agentarts_05_0139.html
- https://support.huaweicloud.com/lowcode-agentarts/agentarts_05_0073.html

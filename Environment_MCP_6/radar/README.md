# HomeTwin 雷达活动识别

## V3.1 本地回放复核

本地参考环境保留六工具字段和前三个样例。第 0、5、10 分钟用原始处理图 A171、D186、B176 分类，第 11 分钟书房证据过期。第 15 至 1195 分钟每 5 分钟交替写入书房和客厅的一条观测。其余 237 张按原图 SHA-256 排序，读取 features.npz 中的图像特征，在到达事件时运行 160 棵分类树。用全部 240 张后停止，不循环。replay.json 仅供复核，不用于派发观测。旧交接文档第 149 行仅描述 V3 三事件版本。队友云端需单独核实是否同步扩展。

| 复核项目 | 结果 |
|---|---|
| 留出样本六分类 | 238/240 分类正确，Macro-F1 0.991611 |
| 普通活动 A–D | 160 张中 128 张输出活动，32 张未知 |
| 特殊活动 E/F | 80 张全部输出未知 |
| 各房间活动与未知 | 书房 66/54，客厅 62/58 |
| 推理一致性 | 240 张均与存档预测一致，改用无标签样本名也一致 |
| 工具输出校验 | 1 次初始快照、239 次推进和 240 次观测均通过 JSON Schema |

时间、房间和家庭热负载属于模拟变量。数据不提供真实连续轨迹或空房负例，因此不报告房间占用准确率。未知包括 46 张得票低于 70% 的样本和 66 张高票特殊活动。没有任何未知样本被推为无人。

在 v3 目录运行 python -X utf8 -m unittest test_sense31 验证回放顺序、逐次推理、幂等、过期和无重复。运行 python -X utf8 Environment_MCP_6/radar/verify.py 复核分类分数。运行 python -X utf8 Environment_MCP_6/verify.py --oracle-only 复核旧契约。使用带 jsonschema 的解释器运行同一脚本并将末尾选项改为 --schema-only 可验证原始示例。

数据由 Jinjun Liu、Pengfei He、Naji Alhusaini、Wei Li、Liang Zhao、Shaoqi Li (2025) 提供，见 [RADHOME v2](https://data.mendeley.com/datasets/8dgmsnp9ph/2)，DOI 10.17632/8dgmsnp9ph.2。[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。样本 PNG 保留原图；特征、模型和预测由本项目生成。数据源为公开毫米波雷达**处理后图像**，无现场雷达流、IQ 原始波形、房间、温度或偏好信息。

## 本地运行

在本目录运行。仅读取回放结果无需安装依赖。单图分类使用 NumPy 和 Pillow，重训另需 scikit-learn。

~~~powershell
python -m pip install -r requirements.txt
$sample = (Get-ChildItem -Filter *.png | Select-Object -First 1).FullName
python -X utf8 radar.py $sample
# 仅重训时需要数据包，若已有 RADHOME.zip 跳过下载
if (-not (Test-Path RADHOME.zip)) { curl.exe -fSL -o RADHOME.zip "https://data.mendeley.com/public-api/zip/8dgmsnp9ph/download/2" }
python -X utf8 radar.py
~~~

脚本核对内层压缩包 SHA256、训练与测试间原始文件和特征完全重复情况。全部图像缩放至 24×18 RGB 后展平，特征不包含文件名、序号或类别目录。六类每类 200 张，根据文件编号 1–160 训练，161–200 测试。归档只标重复次数，不提供参与者 ID，不能声称跨受试者泛化。160 棵极端随机树，随机种子 42。forest.npz 保存纯数字树结构，单图推理无需加载 pickle。features.npz 保存特征、文件编号及原文件摘要。

## 解释边界

metrics.json 给出全部 240 张留出图六分类的混淆矩阵（行真值、列预测，均按 A–F）和 Macro-F1。replay.json 是同一批预测的目录，按可用活动优先、置信度降序排列，顺序没有时间含义。文件编号首字母表示真实类别，仅供核对。confidence 是六分类最高得票比例，未经校准，不能解释为房间有人概率。只有普通活动 A–D 达到 70% 票数才映射 active；E、F 或低票一律 unknown 并应请求人工确认。六类都有人员，不支持识别空房、休息、学习意图、身份或人数。请勿将实验分类用于医疗或跌倒告警。房间归属和事件发生时间由模拟器指定。
运行 python -X utf8 verify.py 可离线复核全部留出样本的模型预测、混淆矩阵和两张时频图的单图推理，无需下载完整归档和安装 scikit-learn。

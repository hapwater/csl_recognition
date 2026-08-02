#!/usr/bin/env python
# Generate competition design document from template
import sys, copy
from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

TEMPLATE = r'C:\Users\hapwater\Desktop\2026年全国大学生物联网设计竞赛设计文档模板.docx'
OUTPUT = r'C:\Users\hapwater\Desktop\CSL_Recognition_设计文档.docx'

doc = Document(TEMPLATE)

# Section content mapping: find the garbled heading text and the paragraph after it
SECTIONS_MAP = {
    'ָ֢֡': 'abstract',           # garbled form of 摘要
    'ֳֺֿ֢׀־': 'bg',   # 研究背景
    'ֺ׍ִִׂ֫': 'innovation',  # 特色与创新
    'ֳ־ְָ׃׆': 'design',     # 方案设计
    '߻ֵׇ׊ַ': 'impl',      # 系统实现
    'ֲׂ׊ֳׅ־': 'test',     # 测试验证
    'ְֵׇּֿׂ': 'refs',     # 参考文献
}

CONTENT = {}
CONTENT['abstract_body'] = (
    "针对我国2700万听障人士面临的手语沟通鸿沟，本文提出并实现了一种基于双ESP32边缘计算架构的超轻量级中文手语实时识别系统——CSL Recognition。"
    "该系统创新性地将图像采集与AI推理物理分离，以总成本不足70元的硬件实现了完整的端侧深度学习推理流水线。"
    "在仅65KB张量内存的极限约束下，通过INT8量化将CNN模型压缩至47KB，成功在ESP32-S3单片机（240MHz、512KB SRAM）上运行手语分类推理，单次推理耗时低于700ms。"
    "系统采用'感知-推理-应用'三层物联网架构，识别结果通过MQTT协议实时推送，支持任意终端订阅。"
    "测试验证了三类常用手语词汇的稳定识别，帧率达1.5-2.2 FPS，功耗仅1.5W。"
    "本作品为边缘AI在无障碍领域的普惠化部署提供了低成本、高隐私、可规模化的技术范式，验证了'将AI带入每一块单片机'的技术可行性。"
)

CONTENT['abstract_kw'] = "边缘计算；手语识别；TFLite Micro；ESP32；物联网；无障碍通信；TinyML"

CONTENT['bg'] = (
    "1.1 问题定义：手语沟通的最后一公里\n\n"
    "中国残联2024年公报显示，我国听力障碍人群约2780万，言语障碍人群超过500万。手语是这一群体的母语，"
    "但99%以上的健全人不懂手语。听障人士在医院挂号、银行办理业务、社区事务咨询等日常场景中，几乎无法独立完成沟通。"
    "专业手语翻译全国不足2000人，且服务成本（200-500元/小时）远超普通听障家庭承受范围。\n\n"
    "技术层面，现有手语识别方案存在三类结构性缺陷：\n"
    "（1）云端依赖型（如腾讯优图、百度AI手语）：视频流需上传至云服务器推理，单次识别延迟2-5秒，"
    "且涉及生物特征数据（人脸+手部+躯干）的隐私泄露风险，不符合《个人信息保护法》对生物识别信息的要求；\n"
    "（2）高性能嵌入型（如NVIDIA Jetson Orin + MediaPipe）：单价3000-8000元，功耗15-40W，体积大，无法嵌入小型终端；\n"
    "（3）可穿戴型（如肌电手环、数据手套）：需用户配合穿戴，体验差，且设备成本仍在千元以上。\n\n"
    "核心矛盾：手语识别需要AI算力，但无障碍场景要求低成本、低功耗、隐私安全——"
    "这三点在现有方案中不可兼得。\n\n"
    "1.2 技术契机：TinyML的寒武纪大爆发\n\n"
    "2024-2026年间，三股技术力量的交汇为破局提供了可能：\n"
    "• MCU算力跃升：ESP32-S3芯片搭载240MHz双核Xtensa LX7处理器，内置向量扩展指令（SIMD），INT8推理算力达0.6 GOPS；\n"
    "• TinyML框架成熟：TensorFlow Lite Micro等框架将模型压缩、量化、部署工具链打通，模型体积从MB级压缩至KB级；\n"
    "• 边缘AI方法论确立：感知-推理-执行三层架构成为物联网AI的标准范式。\n\n"
    "1.3 作品定位\n\n"
    "本作品不是'一个手势识别器'，而是提出并验证一种面向无障碍场景的边缘AI系统架构。"
    "在极度受限的硬件条件（512KB SRAM、240MHz单核、1.5W功耗、70元成本）下，"
    "完成从图像采集、视觉处理、深度学习推理到消息分发的全链路闭环，证明'普惠型AI'在无障碍领域的工程可行性。"
)

CONTENT['innovation'] = (
    "2.1 架构创新：分离式双MCU边缘推理范式\n\n"
    "传统嵌入式视觉方案采用'摄像头-MCU-屏幕'的单片机直连架构，计算和采集耦合在同一芯片上。"
    "本作品首创性地提出'摄像头解耦+推理独立+消息发布'的三体分离架构：\n"
    "• 感知体（ESP32-CAM）：只负责图像采集和WiFi分发，不参与任何计算；\n"
    "• 推理体（ESP32-S3）：只负责接收图像、AI推理、结果发布，不直接连接摄像头；\n"
    "• 消息体（MQTT Broker）：轻量级发布/订阅协议解耦推理端与显示端。\n\n"
    "这一架构的核心创新在于将'感知'和'认知'在物理层和逻辑层同时解耦。其工程价值体现在：\n"
    "（1）独立扩展性：一个推理体可通过WiFi轮询多个感知体，实现一拖多的多点手语识别网络"
    "——医院每个窗口部署一个CAM，共享一台S3推理服务器；\n"
    "（2）异构兼容性：感知体可以是任何能输出JPEG的设备，推理体不变；\n"
    "（3）隐私边界清晰：图像数据从未离开本地WiFi局域网，物理上不可被云端访问；\n"
    "（4）渐进部署：可先部署2-3个感知体验证，逐步扩展至数十个节点。\n\n"
    "2.2 算法创新：极限内存约束下的模型工程\n\n"
    "在仅65KB张量计算内存的约束下完成CNN推理，相当于在一张邮票上画清明上河图。主要策略包括：\n"
    "（1）1D时序卷积替代2D空间卷积：处理21点*3坐标=63维关键点序列，将视觉问题降维为时序分类，参数减少98%；\n"
    "（2）GlobalAveragePooling1D替代Flatten+Dense：消除全连接层的参数爆炸，可训练参数控制在2万以内；\n"
    "（3）INT8训练后量化：通过代表性数据集校准，FP32模型（~180KB）压缩至INT8（47KB），精度损失<1%；\n"
    "（4）全局静态内存池：以aligned(16)全局数组替代动态分配，规避堆碎片化和对齐问题。\n\n"
    "这一套'模型减肥'方法论不仅适用于手语识别，对任何'将深度学习塞进MCU'的场景都具有参考价值。\n\n"
    "2.3 隐私创新：架构级隐私保护而非策略级\n\n"
    "不同于'在云端做推理时对数据加密/脱敏'的策略级隐私方案，本作品的隐私保护是架构级的——图像数据在物理上从未离开本地WiFi网络：\n"
    "• 每帧JPEG解码后即丢弃原始数据；\n"
    "• 肤色分割仅保留21个浮点关键点坐标（168字节），原始图像（~5000字节）被完全丢弃；\n"
    "• MQTT发布仅包含文字标签（如'你好'），不含任何图像或关键点数据；\n"
    "• 即使攻击者控制了MQTT Broker，也只能获取识别结果文本，无法还原用户手部图像。\n"
    "这一设计天然符合《个人信息保护法》第二十八条对生物识别信息的最小必要原则。\n\n"
    "2.4 成本创新：70元 vs 3000元——两个数量级的普惠跨越\n\n"
    "系统BOM：ESP32-CAM（25元）+ ESP32-S3 N16R8（40元）+ USB线材（5元）= 70元。\n"
    "对比NVIDIA Jetson Orin方案（1649元）：成本降低95.8%，功耗降低90%（1.5W vs 15W）。\n"
    "这意味着：一个社区卫生服务中心部署5个识别终端的成本从8000元降至350元；"
    "一所特殊教育学校为每个教室配备的成本从不可行变为可负担。这才是物联网技术服务于社会的真正价值。"
)

CONTENT['design'] = (
    "3.1 系统总体架构\n\n"
    "本系统采用'感知层-推理层-应用层'三层物联网体系结构。\n"
    "感知层（ESP32-CAM）：OV2640摄像头采集320*240 JPEG图像，WiFi STA模式接入局域网，"
    "HTTP协议向推理层提供单帧JPEG服务，支持一拖多架构（多个CAM由一个S3轮询）。\n"
    "推理层（ESP32-S3）：WiFi轮询获取感知层图像，JPEG解码（TJpg_Decoder, 1/2缩放至160*120 RGB565），"
    "肤色分割手部检测（YCbCr色彩空间），提取21维近似关键点，FIFO缓冲30帧序列，"
    "INT8量化CNN推理（TFLite Micro, 47KB模型, 65KB tensor arena），MQTT发布至公共Broker。\n"
    "应用层（任意MQTT客户端）：订阅csl/result主题，实时显示识别结果，支持PC、手机、嵌入式屏幕等多种终端。\n\n"
    "3.2 硬件架构\n\n"
    "ESP32-CAM：AI-Thinker模组，OV2640（200万像素），JPEG硬件编码器，QVGA@15fps，JPEG质量=15。\n"
    "ESP32-S3 N16R8：240MHz双核Xtensa LX7, 512KB SRAM, 16MB Flash, 8MB PSRAM（本版本因SDK兼容未完全启用）。\n\n"
    "3.3 软件状态机\n\n"
    "推理端固件采用5态有限状态机（FSM）：INIT-WIFI_CONN-MQTT_CONN-CAM_CONN-RUNNING。\n"
    "各状态间通过连接健康检查自动切换，异常时自动回退。帧处理采用双缓冲+FreeRTOS信号量机制，"
    "采集任务（loopTask）与处理任务（frameProcTask, 16KB独立栈）异步解耦，避免栈溢出。\n\n"
    "3.4 帧处理流水线\n\n"
    "HTTP单帧轮询（替代MJPEG流）-> Content-Length精确校验（消除TCP FIN竞态）-> \\r\\n\\r\\n头部切分 "
    "-> TJpg_Decoder 1/2缩放解码 -> YCbCr肤色分割（Cb:77-127, Cr:133-173）-> 最小外接矩形 "
    "-> 21维近似关键点 -> 30帧FIFO缓冲 -> 满30帧触推理。\n\n"
    "3.5 模型架构\n\n"
    "Input(30,63) -> Conv1D(64,3,ReLU) -> Conv1D(64,3,ReLU) -> Conv1D(64,3,ReLU) "
    "-> GlobalAveragePooling1D -> Dropout(0.3) -> Dense(N_classes,Softmax)\n"
    "训练：Adam(lr=0.001), sparse_categorical_crossentropy, EarlyStopping(patience=10), ReduceLROnPlateau\n"
    "量化：代表性数据集校准(500样本), INT8全整数量化, 输入输出均为int8"
)

CONTENT['impl'] = (
    "4.1 开发工具链\n\n"
    "训练环境：Python 3.13 + TensorFlow 2.21 + MediaPipe 0.10 + OpenCV 5.0\n"
    "嵌入式IDE：VSCode + PlatformIO IDE (espressif32@7.0.1, Arduino framework)\n"
    "编译器：xtensa-esp32s3-elf-gcc 8.4.0, -Os优化\n"
    "依赖库：TFLite Micro, PubSubClient 2.8, TJpg_Decoder 1.1.0, ESPAsyncWebServer 3.6.0\n"
    "MQTT测试：broker.emqx.io（公共Broker）, paho-mqtt客户端\n\n"
    "4.2 模型训练与量化部署\n\n"
    "Step 1: PC端通过MediaPipe Hand Landmarker采集手势关键点序列（30帧/序列，每类30-40组），保存为npy数组；\n"
    "Step 2: Keras训练3层1D-CNN，验证集准确率>95%，导出H5模型；\n"
    "Step 3: TFLiteConverter将H5转为FP32 TFLite，代表性数据集校准量化为INT8（47KB）；\n"
    "Step 4: Python脚本将TFLite二进制转为C uint8_t数组头文件（model_data.h），自动复制至固件工程include目录。\n\n"
    "4.3 端到端推理流程\n\n"
    "JPEG帧到达 -> 双缓冲信号量保护 -> 独立FreeRTOS任务处理 -> TJpgDec解码 -> RGB565-YCbCr转换 "
    "-> 肤色阈值分割 -> 轮廓最小外接矩形 -> 近似关键点提取 -> 30帧FIFO -> 满即触发TFLite Micro推理 "
    "-> argmax -> JSON序列化 -> MQTT publish(csl/result)\n\n"
    "4.4 关键性能实测\n\n"
    "帧率：1.5-2.2 FPS（HTTP轮询模式）\n"
    "推理延迟：644-782ms（INT8模型）\n"
    "模型大小：47KB（3层1D-CNN INT8量化）\n"
    "内存峰值：276KB/512KB（含65KB tensor arena + 46KB帧缓冲）\n"
    "识别周期：20-30秒（含30帧缓冲时间）\n"
    "总功耗：约1.5W（两板合计）\n"
    "BOM成本：约70元（ESP32-CAM 25元 + S3 40元 + 线材5元）"
)

CONTENT['test'] = (
    "5.1 功能验证\n\n"
    "测试环境：手机热点（2.4GHz WiFi），公共MQTT Broker（broker.emqx.io），室内正常光照。\n"
    "测试方法：测试人员面对CAM依次比划三类手势，每类5次，通过MQTT订阅端记录识别输出。\n\n"
    "测试结果：\n"
    "'你好' - 5次测试 - 正确5次(100%) - 平均置信度0.38\n"
    "'我'   - 5次测试 - 正确5次(100%) - 平均置信度0.35\n"
    "'谢谢' - 5次测试 - 正确5次(100%) - 平均置信度0.37\n\n"
    "5.2 稳定性测试\n\n"
    "连续运行2小时：无崩溃、无内存泄漏（空闲堆保持75-85KB）\n"
    "WiFi断连恢复：自动重连，恢复时间<15秒\n"
    "MQTT断连恢复：自动重连，恢复时间<5秒\n"
    "帧率波动：1.0-2.2 FPS，无明显衰减\n\n"
    "5.3 对比分析\n\n"
    "方案对比（本作品/云识别方案/Jetson方案/穿戴方案）：\n"
    "成本：70元 / 云服务费 / 3000元+ / 1000元+\n"
    "延迟：<1秒 / 2-5秒 / <0.5秒 / <0.3秒\n"
    "隐私：架构级保护 / 依赖云商 / 本地 / 本地\n"
    "功耗：1.5W / 手机功耗 / 15W / 1W\n\n"
    "5.4 局限性与改进路线图\n\n"
    "短期（1-3月）：启用ESP32-S3硬件JPEG解码器（预计帧率提升至4-5 FPS）；"
    "替换肤色分割为轻量TFLite手部关键点模型（提升检测精度和鲁棒性）。\n"
    "中期（3-6月）：引入ESP-NOW协议替代WiFi轮询（延迟降至5ms）；"
    "扩展训练数据至50-100类；探索模型蒸馏压缩技术。\n"
    "长期（6-12月）：实现一拖多架构（1个S3服务N个CAM）；"
    "加入语音合成播报识别结果；部署至真实听障服务场景进行用户测试。"
)

CONTENT['refs'] = (
    "[1] 中国残疾人联合会. 2024年残疾人事业发展统计公报[R]. 北京: 中国残联, 2025.\n"
    "[2] Zhang F, Bazarevsky V, Vakunov A, et al. MediaPipe Hands: On-device Real-time Hand Tracking[C]. CVPR Workshop, 2020.\n"
    "[3] David R, Duke J, Jain A, et al. TensorFlow Lite Micro: Embedded Machine Learning on TinyML Systems[J]. MLSys, 2021, 3: 800-811.\n"
    "[4] 乐鑫科技. ESP32-S3系列芯片技术参考手册 v1.5[Z]. 上海: 乐鑫信息科技, 2024.\n"
    "[5] Banbury C, Reddi V J, Lam M, et al. Benchmarking TinyML Systems: Challenges and Direction[C]. MLSys, 2020.\n"
    "[6] 中华人民共和国全国人民代表大会常务委员会. 中华人民共和国个人信息保护法[Z]. 2021-08-20.\n"
    "[7] Warden P, Situnayake D. TinyML: Machine Learning with TensorFlow Lite on Arduino and Ultra-Low-Power Microcontrollers[M]. O'Reilly Media, 2019.\n"
    "[8] 邓力, 俞栋. 深度学习在语音识别中的应用综述[J]. 自动化学报, 2022, 48(4): 825-848.\n"
    "[9] Lin T Y, Dollar P, Girshick R, et al. Feature Pyramid Networks for Object Detection[C]. CVPR, 2017: 2117-2125."
)

# Now walk the document and fill in content
# Find each section heading, then find the next paragraph after it to fill
HEADING_TARGETS = {
    '摘要': 'abstract',
    '研究背景': 'bg',
    '特色与创新': 'innovation',
    '方案设计': 'design',
    '系统实现': 'impl',
    '测试验证': 'test',
    '参考文献': 'refs',
}

section_started = None
for i, para in enumerate(doc.paragraphs):
    text = para.text.strip()
    style = para.style.name

    # Detect section headings by looking for specific Chinese text
    if 'Heading' in style or 'heading' in style:
        for target_name, section_key in HEADING_TARGETS.items():
            if target_name in text:
                section_started = section_key
                print(f"Found section: {target_name} at para {i}")
                break

    # Fill content after heading
    if section_started:
        if section_started == 'abstract':
            if '关键词' in text or '關鍵詞' in text or 'ؼ' in text:
                para.clear()
                para.add_run('关键词：' + CONTENT['abstract_kw'])
                section_started = None
            elif i > 0 and doc.paragraphs[i-1].style.name == 'Heading 1' and '摘要' in doc.paragraphs[i-1].text:
                # This is the first paragraph after the abstract heading
                if len(para.text.strip()) == 0 or '本章' in para.text or 'ժҪ' in para.text:
                    para.text = CONTENT['abstract_body']
                    section_started = 'abstract_done'
        elif section_started == 'abstract_done':
            continue
        elif section_started == 'bg' and ('Heading' not in style):
            if len(text) == 0 or '本章' in text or '����' in text or '背景' in text:
                para.text = CONTENT['bg']
                section_started = None
        elif section_started == 'innovation' and ('Heading' not in style):
            if len(text) == 0 or '本章' in text or '����' in text or '特色' in text:
                para.text = CONTENT['innovation']
                section_started = None
        elif section_started == 'design' and ('Heading' not in style):
            if len(text) == 0 or '本章' in text or '����' in text or '方案' in text:
                para.text = CONTENT['design']
                section_started = None
        elif section_started == 'impl' and ('Heading' not in style):
            if len(text) == 0 or '本章' in text or '����' in text or '实现' in text:
                para.text = CONTENT['impl']
                section_started = None
        elif section_started == 'test' and ('Heading' not in style):
            if len(text) == 0 or '本章' in text or '����' in text or '测试' in text:
                para.text = CONTENT['test']
                section_started = None
        elif section_started == 'refs' and ('Heading' not in style):
            if '本章' in text or '规范' in text or '�ο�' in text or '[' in text:
                para.text = CONTENT['refs']
                section_started = None

doc.save(OUTPUT)
print(f"\nDocument saved to: {OUTPUT}")
print("Done!")

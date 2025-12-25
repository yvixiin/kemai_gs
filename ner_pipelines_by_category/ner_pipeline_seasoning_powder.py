#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
调味粉/干调味料NER识别 - DeepSeek V3 优化版 (高并发单条模式)
模型: Pro/deepseek-ai/DeepSeek-V3 (SiliconFlow)
"""

import csv
import json
import os
import sys
import asyncio
import aiohttp
import time
import random
import re
from typing import Dict, List, Any

# --- 用户指定配置 ---
MODEL_NAME = "Pro/deepseek-ai/DeepSeek-V3"
API_KEY = "sk-rxtfeeajhzggovvqowryvuresvyceokafnsfkuvfrojabyot"
API_BASE = "https://api.siliconflow.cn/v1"
CHAT_ENDPOINT = f"{API_BASE}/chat/completions"

# --- 运行配置 ---
CONCURRENCY = 15      # 并发请求数
INPUT_FILE = "test_seasoning_powder.csv"
OUTPUT_FILE = "ner_results_seasoning_powder.csv"
CACHE_FILE = "ner_cache_seasoning_powder.json"

if len(sys.argv) > 3:
    INPUT_FILE = sys.argv[1]
    OUTPUT_FILE = sys.argv[2]
    CACHE_FILE = sys.argv[3]
    print(f"Using command line args:\nInput: {INPUT_FILE}\nOutput: {OUTPUT_FILE}\nCache: {CACHE_FILE}")


# --- 进度可视化 ---
class ProgressMonitor:
    def __init__(self, total):
        self.total = total
        self.processed = 0
        self.start_time = time.time()
        self.lock = asyncio.Lock()
    
    async def update(self, count=1):
        async with self.lock:
            self.processed += count
            elapsed = time.time() - self.start_time
            speed = self.processed / elapsed if elapsed > 0 else 0
            percent = self.processed / self.total * 100 if self.total > 0 else 0
            remaining = (self.total - self.processed) / speed if speed > 0 else 0
            if self.processed % 5 == 0 or self.processed == self.total:
                print(f"[Progress] {percent:.1f}% ({self.processed}/{self.total}) | Time: {elapsed:.1f}s | Speed: {speed:.2f}it/s | ETA: {remaining:.1f}s")

# --- 优化后的提示词 (调味粉/干调味料专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【调味粉/干调味料】类商品标题进行NER识别，严格提取关键属性。

商品标题：{product_name}

核心原则（必须严格遵守）：
1. **全覆盖原则（宁滥勿缺）**：
   - 名称中**所有**具有语义的实体词汇都**必须**被识别并填入对应的标签中。
   - **严禁**出现“觉得不合适就不填”的情况。
   - **实体词归类阶梯（防丢失）**：
     - **第一优先级**：优先填入 **[品牌]**（若该字段为空）。
     - **第二优先级**：如果[品牌]已被占用，则填入 **[子品牌/系列]**（若该字段为空）。
     - **第三优先级（兜底）**：如果[品牌]和[子品牌/系列]**都已被占用**，则**必须强制**将该词填入 **[功能特性]** 或 **[附加功能特性]**。
     - **绝对确保信息不丢失**。

2. **一词一用（严禁重复）**：
   - 同一个词（或字符片段）只能归属到一个实体标签中，禁止在多个字段中重复出现。
   - **核心冲突规避**：如果“鸡”、“牛肉”、“孜然”等词汇已经是 **[品类]**（如“鸡精”、“牛肉粉”、“孜然粉”）的一部分，则 **严禁** 再将其单独提取为 **[口味]**。

3. **保持完整语义（避免拆分）**：
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念拆分成无关的碎片。

4. **原文提取**：
   - 所有提取的内容必须是标题中原有的词汇，禁止无中生有。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
     - 常见：莲花、家乐、豪吉、太太乐、蔬之鲜、王守义、十三香、南街村、翠宏、单山、六婆、桥头、秋霞、德庄、小肥羊、草原红太阳、极美滋、味好美(McCormick)、蒂安、吉得利、红梅、双桥、西湖、罗星塔、天字牌、江花、蜜蜂牌、菱花、安记、百味佳。
     - **特殊说明**：“十三香”如果是品牌（如王守义十三香），“王守义”是品牌，“十三香”是子品牌或品类（视情况而定，通常王守义是品牌）。如果“十三香”单独出现且无其他品牌，可视为品牌或品类（优先品类）。
   - **[子品牌/系列]**：产品系列名。
     - 常见：南德、加倍鲜、金奖、纯味、麻辣鲜、三鲜、特鲜、宴会。
   - **[品类]**：核心产品形态。
     - 常见：味精、鸡精、鸡粉、蘑菇精、蔬菜精、椒盐、孜然粉、辣椒面、辣椒粉、五香粉、十三香、咖喱粉、蒸肉粉、蒸肉米粉、炸鸡粉、嫩肉粉、生粉、淀粉、酵母、小苏打、碱面、糖霜、糖粉、调味料、调料、蘸料、腌料。
     - **单一原则**：只填入**一个**最具体的产品形态词，**严禁**使用“|”分隔多个词，另外一个可以被识别为功能特性中，如果功能能特性被占用则填入额外功能特性中 遵循不丢失原则。
   - **[口味]**：**指具体风味描述**。
     - 常见：麻辣、香辣、原味、黑椒、孜然味、藤椒、奥尔良、蒜香、微辣、特辣、变态辣、牛肉味、海鲜味。
     - 提取规则：
       1. **唯一性**：只填入**一个**最核心或最先出现的口味。
       2. **原文提取**：如果标题中包含“XX味”，提取整个“XX味”。
       3. **避让原则**：如果风味词（如“孜然”）包含在 **[品类]**（如“孜然粉”）中，则 **[口味]** 必须留空，**严禁**重复提取。
   - **[附加口味]**：
     - 如果标题中包含多个口味描述（如“麻辣珍味”、“蟹黄泰式原味”），将**第一个**填入[口味]，**其余所有**填入此处（用|分隔）。
     - 示例：“麻辣珍味” -> [口味]: 麻辣, [附加口味]: 珍味
     - 示例：“蟹黄泰式原味” -> [口味]: 蟹黄, [附加口味]: 泰式|原味
   - **[加工工艺]**：
     - 常见：纯粮、酿造、研磨、烘焙。
   - **[功能特性]**：**第一优先级的功能属性**（优先提取核心特征）。
     - 常见：无盐、加碘、99%、纯度、无添加、有机、特级、优级、雪花型、结晶、粉状、颗粒。
   - **[附加功能特性]**：**第二优先级的功能属性**。
   - **[包装类型]**：如袋装、瓶装、盒装、罐装、桶装。
   - **[包装数量]**：如*6、x6、6袋、整箱、2瓶装。
   - **[包装单位]**：如箱、瓶、罐、袋、桶、盒、包。
   - **[规格]**：净含量（200g、100g、400g、908g、454g、150g、120g、2kg、2.5kg）。
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：通常留空。
   - **[等级]**：如特级、一级。
   - **[场景]**： 常见：家庭装、实惠装、餐饮装、替换装、量贩装、小包装。
   - **[型号]**：通常留空。

参考示例（Few-Shot）：
1. 「南街村南德麻辣珍调料150g」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "南街村", "子品牌/系列": "南德", "品类": "调料", "口味": "麻辣", "附加口味": "珍", 
       "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", 
       "规格": "150g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「乐惠蟹黄泰式咖喱原味100g」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "乐惠", "子品牌/系列": "", "品类": "咖喱", "口味": "蟹黄", "附加口味": "泰式|原味", 
       "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", 
       "规格": "100g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

3. 「大喜大新奥尔良腌料调味料70g」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "大喜大", "子品牌/系列": "", "品类": "腌料", "口味": "新奥尔良", "附加口味": "", 
       "加工工艺": "", "功能特性": "调味料", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", 
       "规格": "70g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

4. 「莲花味精200g/袋」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "莲花", "子品牌/系列": "", "品类": "味精", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "袋", 
       "规格": "200g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}
"""

# 字段映射
FIELD_MAP = {
    "企业": "enterprise",
    "品牌": "brand",
    "子品牌/系列": "sub_brand",
    "品类": "category",
    "口味1": "flavor_1",
    "口味2": "flavor_2",
    "口味3": "flavor_3",
    "加工工艺": "process",
    "认证/标准": "certification",
    "特性1": "attribute_1",
    "特性2": "attribute_2",
    "特性3": "attribute_3",
    "功能1": "function_1",
    "功能2": "function_2",
    "功能3": "function_3",
    "设计类型": "design_type",
    "套装/组合": "bundle_type",
    "包装类型": "pack_type",
    "包装材质": "pack_material",
    "包装数量": "pack_quantity",
    "包装单位": "pack_unit",
    "规格": "spec",
    "容量": "capacity",
    "尺寸": "size",
    "颜色": "color",
    "材质": "material",
    "产地": "origin",
    "等级": "grade",
    "纯度": "purity",
    "适用人群/对象": "target_user",
    "场景": "scene",
    "型号": "model"
}

OUTPUT_HEADER = ["barcode", "product_name"] + list(FIELD_MAP.values())

# --- 缓存管理 ---
def get_cache_key(item: Dict) -> str:
    b = str(item.get('barcode', '')).strip()
    n = str(item.get('product_name', '')).strip() 
    if not n:
        n = str(item.get('name', '')).strip()
    return f"{b}_{n}"

def load_cache() -> Dict[str, Any]:
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except json.JSONDecodeError:
            print("缓存文件损坏，重新开始...")
            return {}
    return {}

def save_cache(cache: Dict[str, Any]):
    with open(CACHE_FILE, 'w', encoding='utf-8') as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)

# --- 核心处理逻辑 ---
async def process_item_impl(session: aiohttp.ClientSession, item: Dict, cache: Dict, monitor: ProgressMonitor):
    key = get_cache_key(item)
    
    # 检查缓存
    if key in cache:
        await monitor.update()
        return {**item, **cache[key]}
    
    product_name = item.get('product_name', '') or item.get('name', '')
    barcode = item.get('barcode', '')
    
    if not product_name:
        await monitor.update()
        return item
        
    prompt = PROMPT_TEMPLATE.format(product_name=product_name, barcode=barcode)
    
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.1,
        "max_tokens": 512,
        "response_format": {"type": "json_object"}
    }
    
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    
    retry_count = 0
    max_retries = 3
    
    while retry_count < max_retries:
        try:
            async with session.post(CHAT_ENDPOINT, json=payload, headers=headers) as response:
                if response.status == 200:
                    data = await response.json()
                    content = data['choices'][0]['message']['content']
                    try:
                        result = json.loads(content)
                        # 标准化结果
                        processed_res = {}
                        for k, v in FIELD_MAP.items():
                            val = result.get(k, '')
                            if isinstance(val, list):
                                val = '|'.join(str(x) for x in val)
                            processed_res[v] = str(val).strip()
                        
                        # 更新缓存
                        cache[key] = processed_res
                        await monitor.update()
                        return {**item, **processed_res}
                    except json.JSONDecodeError:
                        print(f"JSON Parse Error for {product_name}: {content}")
                        break
                elif response.status == 429:
                    retry_count += 1
                    wait_time = random.uniform(1, 3) * retry_count
                    print(f"Rate limit hit for {product_name}, retrying in {wait_time:.1f}s...")
                    await asyncio.sleep(wait_time)
                else:
                    print(f"API Error {response.status}: {await response.text()}")
                    break
        except Exception as e:
            print(f"Request failed: {e}")
            retry_count += 1
            await asyncio.sleep(1 * retry_count)
            
    await monitor.update()
    return item

async def process_item(session: aiohttp.ClientSession, item: Dict, cache: Dict, monitor: ProgressMonitor, sem: asyncio.Semaphore):
    async with sem:
        return await process_item_impl(session, item, cache, monitor)

async def main():
    # 读取输入
    items = []
    # Try reading with utf-8-sig (for standard csv) or gbk (for potential legacy csv)
    try:
        with open(INPUT_FILE, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            items = list(reader)
    except UnicodeDecodeError:
         with open(INPUT_FILE, 'r', encoding='gbk') as f:
            reader = csv.DictReader(f)
            items = list(reader)
    
    print(f"共加载 {len(items)} 条数据")
    
    # 加载缓存
    cache = load_cache()
    monitor = ProgressMonitor(len(items))
    
    # 并发处理
    print("Starting processing...")
    sem = asyncio.Semaphore(CONCURRENCY)
    async with aiohttp.ClientSession() as session:
        print("Session created.")
        tasks = [process_item(session, item, cache, monitor, sem) for item in items]
        print(f"Created {len(tasks)} tasks.")
        results = await asyncio.gather(*tasks)
    print("Processing finished.")
    
    # 保存缓存
    save_cache(cache)
    
    # 写入结果
    with open(OUTPUT_FILE, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_HEADER)
        writer.writeheader()
        for res in results:
            # 展平结果
            row = {
                "barcode": res.get('barcode', ''),
                "product_name": res.get('product_name', '') or res.get('name', ''),
            }
            # 填充提取字段
            for k, v in FIELD_MAP.items():
                row[v] = res.get(v, '')
            writer.writerow(row)
            
    print(f"\n完成! 结果已保存至 {OUTPUT_FILE}")

if __name__ == "__main__":
    # Windows下aiohttp可能需要此策略
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
    asyncio.run(main())

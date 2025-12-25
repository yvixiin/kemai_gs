#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
膨化食品NER识别 - DeepSeek V3 优化版 (高并发单条模式)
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
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_FILE = os.path.join(BASE_DIR, "ner_results_膨化食品.csv")
OUTPUT_FILE = os.path.join(BASE_DIR, "ner_results_puffed_food_full.csv")
CACHE_FILE = os.path.join(BASE_DIR, "ner_cache_puffed_food_full.json")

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

# --- 优化后的提示词 (膨化食品专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【膨化食品】类商品标题进行NER识别，严格提取关键属性。

商品标题：{product_name}

核心原则（必须严格遵守）：
1. **全覆盖原则（宁滥勿缺）**：
   - 名称中**所有**具有语义的实体词汇都**必须**被识别并填入对应的标签中。
   - **严禁**出现“觉得不合适就不填”的情况。

2. **一词一用（严禁重复）**：
   - 同一个词（或字符片段）只能归属到一个实体标签中，禁止在多个字段中重复出现。
   - **特别注意**：如果“袋”、“盒”、“桶”等词已经被提取为 **[包装单位]**，则 **绝不能** 再填入 **[包装类型]**。

3. **保持完整语义（避免拆分）**：
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念（如“创意花式”）拆分成无关的碎片。

4. **原文提取**：
   - 所有提取的内容必须是标题中原有的词汇，禁止无中生有。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
     - 常见：旺旺、乐事、可比克、上好佳、太阳、小王子、好丽友、盼盼、达利园、天使、禾乃、阿婆家的、董小姐、单身粮。
   - **[子品牌/系列]**：产品系列名。
     - 常见：浪味仙、大礼包、鲜切、薯愿、好多鱼、粟一烧、虾条、小小酥、芝士条、田园、丽丽。
   - **[品类]**：核心产品形态。
     - 常见：薯片、薯卷、锅巴、虾条、洋葱圈、爆米花、米果、仙贝、雪饼、麦烧、脆角、粟米条、土豆片。
   - **[口味1]** / **[口味2]** / **[口味3]**：(如有多个口味，依次填入) 
     - 常见：原味、番茄味、烧烤味、海苔味、香辣味、麻辣味、芝士味、黄瓜味、青柠味、五香牛肉味、椒香麻辣味、蔬菜味、烤肉味。
   - **[加工工艺]**：明确的工艺描述，如"焙烤"、"油炸"、"非油炸"、"烘焙"、"膨化"等。
   - **[认证/标准]**：认证/标准，如有机认证、ISO 9001。
   - **[特性1]** / **[特性2]** / **[特性3]**：(如有多个特性，依次填入)
     - 包含产品的口感、形状或特殊属性。
     - 常见：脆、薄、大波浪、厚切、手工、网红、怀旧、儿童、创意、花式、特级。
   - **[功能1]** / **[功能2]** / **[功能3]**：(如有多个功能，依次填入)
     - 膨化食品通常功能较少，如非必要可留空，或填入如“饱腹”、“解馋”等明确功能描述。
   - **[设计类型]**：设计类型，如换头装、折叠式、伸缩式、分体式、磁吸式、卡扣式、插拔式
   - **[套装/组合]**：套装/组合，如礼盒、套装、组合装、大礼包。
   - **[包装类型]**：如罐装、听装、袋装、盒装、桶装等。
     - **注意**：单字“袋”、“盒”、“桶”通常是[包装单位]，**严禁**填入此字段。
   - **[包装材质]**：如“玻璃瓶”、“铝罐”、“可降解纸盒”。
   - **[包装数量]**：如*12、x6等只提取相应的数字即可（表示包装数量）。
   - **[包装单位]**：如桶、瓶、袋、罐、盒、包等。
   - **[规格]**：如130g、70g、100g等（重量/体积）。
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：通常留空。
   - **[产地]**：产地。
   - **[等级]**：如特级、一级等。
   - **[纯度]**：如100%、纯、纯正等。
   - **[适用人群/对象]**：如儿童、成人等。
   - **[场景]**：如休闲、聚会、看剧、家庭装、旅行装。
   - **[型号]**：通常留空。

参考示例（Few-Shot）：
1. 「太阳豆香锅巴麻辣味130g」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "太阳", "子品牌/系列": "豆香", "品类": "锅巴", 
       "口味1": "麻辣味", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "130g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

2. 「旺旺浪味仙创意花式薯卷蔬菜味70g」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "旺旺", "子品牌/系列": "浪味仙", "品类": "薯卷", 
       "口味1": "蔬菜味", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "创意", "特性2": "花式", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "70g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

3. 「禾乃丽丽特级薯片烤肉袋100g」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "禾乃", "子品牌/系列": "丽丽", "品类": "薯片", 
       "口味1": "烤肉", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "袋", 
       "规格": "100g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "特级", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

请返回单个JSON对象：
{{
    "id": "{barcode}",
    "企业": "", "品牌": "", "子品牌/系列": "", "品类": "", 
    "口味1": "", "口味2": "", "口味3": "", 
    "加工工艺": "", "认证/标准": "", 
    "特性1": "", "特性2": "", "特性3": "", 
    "功能1": "", "功能2": "", "功能3": "", 
    "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
    "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
    "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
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
async def process_item(session: aiohttp.ClientSession, item: Dict, cache: Dict, monitor: ProgressMonitor):
    key = get_cache_key(item)
    
    # 检查缓存
    if key in cache:
        await monitor.update()
        return {**item, **cache[key]}

    product_name = str(item.get('product_name', '')).strip()
    if not product_name:
        product_name = str(item.get('name', '')).strip()
        
    if not product_name:
        await monitor.update()
        return item

    # 构造Prompt
    prompt = PROMPT_TEMPLATE.format(product_name=product_name, barcode=item.get('barcode', ''))
    
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.0,
        "max_tokens": 512,
        "response_format": {"type": "json_object"}
    }

    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }

    retry_count = 0
    max_retries = 5
    
    while retry_count < max_retries:
        try:
            async with session.post(CHAT_ENDPOINT, json=payload, headers=headers, timeout=30) as response:
                if response.status == 200:
                    result = await response.json()
                    content = result['choices'][0]['message']['content']
                    try:
                        parsed = json.loads(content)
                        # 结果写入缓存
                        cache[key] = parsed
                        await monitor.update()
                        return {**item, **parsed}
                    except json.JSONDecodeError:
                        print(f"JSON解析失败: {content}")
                        break
                elif response.status == 429:
                    retry_count += 1
                    wait_time = random.uniform(1, 3) * retry_count
                    print(f"Rate limit hit, retrying in {wait_time:.1f}s...")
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

async def main():
    # 读取输入
    items = []
    with open(INPUT_FILE, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        items = list(reader)
    
    print(f"共加载 {len(items)} 条数据")
    
    # 加载缓存
    cache = load_cache()
    monitor = ProgressMonitor(len(items))
    
    # 并发处理
    async with aiohttp.ClientSession() as session:
        tasks = [process_item(session, item, cache, monitor) for item in items]
        results = await asyncio.gather(*tasks)
    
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
                "product_name": res.get('product_name', '') or res.get('name', '')
            }
            # 填充提取字段
            for k, v in FIELD_MAP.items():
                row[v] = res.get(k, '')
            writer.writerow(row)
            
    print(f"\n完成! 结果已保存至 {OUTPUT_FILE}")

if __name__ == "__main__":
    # Windows下aiohttp可能需要此策略
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
    asyncio.run(main())

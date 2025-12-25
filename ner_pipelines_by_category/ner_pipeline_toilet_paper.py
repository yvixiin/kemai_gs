#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
卫生纸/生活用纸NER识别 - DeepSeek V3 优化版 (高并发单条模式)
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
CONCURRENCY = 5      # 并发请求数
INPUT_FILE = "test_toilet_paper.csv"
OUTPUT_FILE = "ner_results_toilet_paper.csv"
CACHE_FILE = "ner_cache_toilet_paper.json"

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

# --- 优化后的提示词 (卫生纸专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【卫生纸/生活用纸】类商品标题进行NER识别，严格提取关键属性。

商品标题：{product_name}

核心原则（必须严格遵守）：
1. **全覆盖原则（宁滥勿缺）**：
   - 名称中**所有**具有语义的实体词汇都**必须**被识别并填入对应的标签中。
   - **严禁**出现“觉得不合适就不填”的情况。

2. **一词一用（严禁重复）**：
   - 同一个词（或字符片段）只能归属到一个实体标签中，禁止在多个字段中重复出现。
   - **特别注意**：如果“卷”、“包”、“提”等词已经被提取为 **[包装单位]** 或 **[包装数量]** 的一部分，则 **绝不能** 再填入 **[包装类型]**。

3. **保持完整语义（避免拆分）**：
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念拆分成无关的碎片。

4. **原文提取**：
   - 所有提取的内容必须是标题中原有的词汇，禁止无中生有。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
     - 常见：维达(Vinda)、心相印、清风(Breeze)、洁柔(C&S)、斑布(BABO)、丽邦、泉林本色、舒洁(Kleenex)、得宝(Tempo)、妮飘(Nepia)、银鸽、双灯、柔影、大肥象、小肥象、思景、港兴。
   - **[子品牌/系列]**：产品系列名。
     - 常见：蓝色经典、棉韧、立体美、原木纯品、金装、Face、Lotion、青春校园、茶语、超质感、黑Face、太阳、柔滑。
   - **[品类]**：核心产品形态。
     - 常见：卫生纸、卷纸、无芯卷纸、有芯卷纸、抽纸、软抽、面巾纸、手帕纸、湿厕纸、平板纸、皱纹纸、厕纸。
   - **[口味1]** / **[口味2]** / **[口味3]**：
     - **严禁填入**。卫生纸属于非食品类，没有“口味”属性。所有类似“薰衣草”、“绿茶”等香型描述，**必须**填入 **[特性]** 字段。
   - **[加工工艺]**：
     - 常见：压花、印花。
   - **[认证/标准]**：认证/标准，如有机认证、ISO 9001。
   - **[特性1]** / **[特性2]** / **[特性3]**：(如有多个特性，依次填入)
     - 包含产品的香型、质地、层数或成分特点。
     - 常见：3层、4层、5层、双层、加厚、超柔、柔韧、原木浆、竹浆、薰衣草香、古龙水味、无香、绿茶香、蜜桃香。
   - **[功能1]** / **[功能2]** / **[功能3]**：(如有多个功能，依次填入)
     - 常见：无芯、有芯、长卷、大卷、喷浆、湿水不易破、亲肤、吸水。
   - **[设计类型]**：设计类型，如卷筒式、抽取式、平铺式。
   - **[套装/组合]**：套装/组合，如家庭装、实惠装、促销装、量贩装、旅行装、餐饮装。
   - **[包装类型]**：如卷装、抽装、提装、箱装、包。
     - **注意**：单字“卷”、“包”、“提”通常是[包装单位]，**严禁**填入此字段。
   - **[包装材质]**：如“塑料包装”。
   - **[包装数量]**：如*12、x6等只提取相应的数字即可（表示包装数量）。
   - **[包装单位]**：如桶、瓶、袋、罐、卷、包、提、箱。
   - **[规格]**：如12g、50g、5L、200抽、180张等（重量/体积/张数）。
   - **[容量]**：通常留空。
   - **[尺寸]**：如160mm×200mm等（纸张尺寸）。
   - **[颜色]**：**必须**包含颜色描述。
     - 常见：本色、白色、黄色。
   - **[材质]**：如原生木浆、竹浆、纯棉。
   - **[产地]**：产地。
   - **[等级]**：如一级、特级、优等品。
   - **[纯度]**：通常留空。
   - **[适用人群/对象]**：如婴儿、母婴、通用。
   - **[场景]**：如酒店、厕所、厨房、家庭、旅行。
   - **[型号]**：如FS928等。

参考示例（Few-Shot）：
1. 「心相印薰衣草四层无芯卫生纸18卷2kg」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "心相印", "子品牌/系列": "薰衣草", "品类": "卫生纸", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "四层", "特性2": "薰衣草香", "特性3": "", 
       "功能1": "无芯", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "18", "包装单位": "卷", 
       "规格": "2kg", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

2. 「纬度28本色卫生纸无芯5层12卷1.8kg」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "纬度", "子品牌/系列": "28", "品类": "卫生纸", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "5层", "特性2": "本色", "特性3": "", 
       "功能1": "无芯", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "12", "包装单位": "卷", 
       "规格": "1.8kg", "容量": "", "尺寸": "", "颜色": "本色", "材质": "", "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

3. 「雪亮家庭实惠装卫生纸5kg」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "雪亮", "子品牌/系列": "", "品类": "卫生纸", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "家庭实惠装", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "5kg", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "家庭", "型号": ""
   }}

4. 「维达蓝色经典有芯卷纸200g*10」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "维达", "子品牌/系列": "蓝色经典", "品类": "有芯卷纸", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "", "特性2": "", "特性3": "", 
       "功能1": "有芯", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "10", "包装单位": "", 
       "规格": "200g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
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
    with open(INPUT_FILE, 'r', encoding='utf-8-sig') as f:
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
